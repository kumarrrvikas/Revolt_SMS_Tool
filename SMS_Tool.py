from tkinter import PhotoImage
import tkinter as tk
from tkinter import ttk, scrolledtext, messagebox
import serial.tools.list_ports
from serial import Serial
import threading
import datetime
import subprocess
import re


AUTHORIZED_MACS = [
    "C0-25-A5-16-0A-D9",
    "28-D0-EA-DB-48-95",
    "28-D0-EA-DB-48-99",
    "0A-00-27-00-00-03",
]
EXPIRY_DATE = datetime.date(2026, 5, 31)


def normalize_mac(mac):
    if not mac:
        return ""
    normalized = mac.strip().upper()
    normalized = re.sub(r"[^0-9A-F]", "-", normalized)
    normalized = re.sub(r"-+", "-", normalized).strip("-")
    return normalized


def get_mac_addresses():
    addresses = []
    try:
        output = subprocess.check_output(["getmac", "/fo", "csv", "/nh"], encoding="utf-8", errors="ignore")
        for line in output.splitlines():
            parts = [p.strip('" ') for p in line.split(",")]
            if not parts:
                continue
            mac = parts[0]
            if mac and mac.upper() != "N/A":
                addresses.append(normalize_mac(mac))
    except Exception:
        pass

    if not addresses:
        try:
            import uuid
            mac = uuid.getnode()
            if mac and (mac >> 40) % 2 == 0:
                addresses.append("-".join(f"{(mac >> i) & 0xFF:02X}" for i in range(40, -1, -8)))
        except Exception:
            pass

    return addresses


def is_authorized_mac():
    macs = get_mac_addresses()
    normalized_allowed = {normalize_mac(mac) for mac in AUTHORIZED_MACS}
    return any(mac in normalized_allowed for mac in macs)


def is_expired():
    return datetime.date.today() > EXPIRY_DATE


def authenticate_laptop():
    if is_expired():
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror(
            "Application Expired",
            f"This application expired on {EXPIRY_DATE.strftime('%Y/%m/%d')}.")
        root.destroy()
        return False

    if is_authorized_mac():
        return True

    root = tk.Tk()
    root.withdraw()
    messagebox.showerror(
        "Authentication Failed",
        "Laptop authentication failure.\nUse authorized Revolt laptop only."
    )
    root.destroy()
    return False


# ================= LOGIN WINDOW =================
class LoginWindow:
    def __init__(self, root):
        self.root = root
        self.root.title("Login")

        self.root.geometry("300x150")
        self.root.resizable(False, False)

        ttk.Label(root, text="Enter Password").pack(pady=10)

        self.password_entry = tk.Entry(root, show="*", width=25)
        self.password_entry.pack(pady=5)
        self.password_entry.focus()

        ttk.Button(root, text="Login", command=self.check_login).pack(pady=10)

        self.password_entry.bind("<Return>", lambda e: self.check_login())

    def check_login(self):
        if self.password_entry.get() == "admin@123":
            self.root.destroy()
            self.open_main_app()
        else:
            messagebox.showerror("Error", "Invalid Password")

    def open_main_app(self):
        main_root = tk.Tk()

        try:
            icon = PhotoImage(file=r"E:\Vikas\01_Projects\07_Service_Tool_GUI\revolt.png")
            main_root.iconphoto(False, icon)
        except:
            pass

        app = SerialMonitor(main_root)
        main_root.mainloop()


# ================= MAIN APP =================
class SerialMonitor:
    def __init__(self, master):
        self.master = master
        self.master.title("REVOLT SMS Application")

        self.master.geometry("500x600")
        self.master.resizable(True, True)

        self.connection_active = False
        self.create_widgets()

    def create_widgets(self):

        # ===== TOP BAR =====
        top = ttk.Frame(self.master)
        top.pack(fill="x", padx=5, pady=3)

        ttk.Label(top, text="Port").grid(row=0, column=0)
        self.port_combobox = ttk.Combobox(top, width=10, state="readonly")
        self.port_combobox.grid(row=0, column=1, padx=3)

        ttk.Label(top, text="Baud").grid(row=0, column=2)
        self.baud_combobox = ttk.Combobox(
            top, width=8, values=["9600", "115200"], state="readonly"
        )
        self.baud_combobox.set("115200")
        self.baud_combobox.grid(row=0, column=3, padx=3)

        ttk.Button(top, text="Refresh", width=8,
                   command=self.populate_ports).grid(row=0, column=4, padx=3)

        self.connect_button = ttk.Button(
            top, text="Connect", width=12, command=self.toggle_connection
        )
        self.connect_button.grid(row=0, column=5, padx=3)

        self.populate_ports()

        # ===== MOBILE =====
        mob = ttk.Frame(self.master)
        mob.pack(fill="x", padx=5, pady=3)

        ttk.Label(mob, text="Mobile:").pack(side="left")
        vcmd = (self.master.register(self.validate_mobile), '%P')

        self.mobile_entry = tk.Entry(
            mob, width=20, validate='key', validatecommand=vcmd
        )
        self.mobile_entry.pack(side="left", padx=5)

        # ===== COMMANDS =====
        cmd = ttk.LabelFrame(self.master, text="SMS Commands")
        cmd.pack(fill="x", padx=5, pady=3)

        v4 = (self.master.register(self.validate_4digit), '%P')
        vodo = (self.master.register(self.validate_numeric), '%P')

        ttk.Button(cmd, text="Run", width=12,
                   command=lambda: self.send_sms("SET,VEHICLE RUN#"))\
            .grid(row=0, column=0, padx=5, pady=3)

        ttk.Button(cmd, text="Stop", width=12,
                   command=lambda: self.send_sms("SET,VEHICLE STOP#"))\
            .grid(row=0, column=1, padx=5)

        ttk.Button(cmd, text="Erase Key", width=12,
                   command=lambda: self.send_sms("ERASE PAIR KEY#"))\
            .grid(row=0, column=2, padx=5)

        ttk.Button(cmd, text="ERSIMMO", width=12,
                   command=lambda: self.send_sms("ERSIMMO#"))\
            .grid(row=0, column=3, padx=5)

        ttk.Label(cmd, text="FW").grid(row=1, column=0)
        self.fw_entry = tk.Entry(cmd, width=8,
                                validate='key', validatecommand=v4)
        self.fw_entry.grid(row=1, column=1)

        ttk.Button(cmd, text="FW Update", width=12,
                   command=self.send_fw)\
            .grid(row=1, column=2, padx=5)

        ttk.Label(cmd, text="ODO").grid(row=2, column=0)
        self.odo_entry = tk.Entry(cmd, width=10,
                                 validate='key', validatecommand=vodo)
        self.odo_entry.grid(row=2, column=1)

        ttk.Button(cmd, text="Write ODO", width=12,
                   command=self.send_odo)\
            .grid(row=2, column=2, padx=5)

        ttk.Button(cmd, text="Restart GSM", width=12,
                   command=self.send_restart)\
            .grid(row=2, column=3, padx=5)

        # ===== LOG =====
        log_frame = ttk.Frame(self.master)
        log_frame.pack(fill="both", expand=True, padx=5, pady=3)

        self.log_text = scrolledtext.ScrolledText(log_frame)
        self.log_text.pack(fill="both", expand=True)

        # ===== BOTTOM =====
        bottom = ttk.Frame(self.master)
        bottom.pack(fill="x", padx=5, pady=3)

        ttk.Button(bottom, text="Clear", command=self.clear_log)\
            .pack(side="left")

        ttk.Button(bottom, text="Exit", command=self.on_exit)\
            .pack(side="right")

    # ===== LOGIC =====

    def populate_ports(self):
        ports = [p.device for p in serial.tools.list_ports.comports()]
        self.port_combobox['values'] = ports
        if ports:
            self.port_combobox.set(ports[0])

    def toggle_connection(self):
        if self.connection_active:
            self.disconnect()
        else:
            self.connect()

    def connect(self):
        try:
            self.ser = Serial(
                self.port_combobox.get(),
                int(self.baud_combobox.get()),
                timeout=0.1
            )
            self.connection_active = True

            self.connect_button.config(text="Disconnect")
            self.port_combobox.config(state="disabled")
            self.baud_combobox.config(state="disabled")

            self.log("Connected")
            threading.Thread(target=self.read_port, daemon=True).start()

        except Exception as e:
            self.log(f"Error: {e}")

    def disconnect(self):
        self.connection_active = False

        if hasattr(self, 'ser'):
            self.ser.close()

        self.connect_button.config(text="Connect")
        self.port_combobox.config(state="readonly")
        self.baud_combobox.config(state="readonly")

        self.log("Disconnected")

    def read_port(self):
        while self.connection_active:
            try:
                d = self.ser.readline().decode(errors='ignore')
                if d:
                    self.log(d.strip(), "RX")
            except:
                break

    def send_restart(self):
        if hasattr(self, 'ser') and self.ser.is_open:
            msg = "ST,MOB,1234567890,RESTART#\r\n"
            self.ser.write(msg.encode('ascii'))
            self.log(msg.strip(), "TX")
        else:
            self.log("Serial not connected")

    def validate_mobile(self, v):
        return (v.isdigit() and len(v) <= 13) or v == ""

    def validate_4digit(self, v):
        return (v.isdigit() and len(v) <= 4) or v == ""

    def validate_numeric(self, v):
        return (v.isdigit() and len(v) <= 6) or v == ""

    def get_mobile(self):
        m = self.mobile_entry.get().strip()
        if len(m) not in [10, 13]:
            messagebox.showerror("Error", "Mobile must be 10 or 13 digits")
            return None
        return m

    def send_sms(self, cmd):
        m = self.get_mobile()
        if not m:
            return

        if hasattr(self, 'ser') and self.ser.is_open:
            msg = f"ST,MOB,{m},{cmd}\r\n"
            self.ser.write(msg.encode('ascii'))
            self.log(msg.strip(), "TX")
        else:
            self.log("Serial not connected")

    def send_fw(self):
        d = self.fw_entry.get().strip()
        if len(d) != 4:
            messagebox.showerror("Error", "Enter 4 digit FW")
            return
        self.send_sms(f"SET,FIRMWARE UPDATE,{d}#")

    def send_odo(self):
        d = self.odo_entry.get().strip()
        if not d:
            messagebox.showerror("Error", "Enter ODO")
            return
        self.send_sms(f"WRODO,{d}#")

    def clear_log(self):
        self.log_text.delete(1.0, tk.END)

    def log(self, msg, direction=None):
        timestamp = datetime.datetime.now().strftime("%d-%m-%Y %H:%M:%S.%f")[:-3]
        if direction in ("TX", "RX"):
            line = f"{timestamp} [{direction}] > {msg}"
        else:
            line = f"{timestamp} [INFO] {msg}"

        self.log_text.insert(tk.END, line + "\n")
        self.log_text.see(tk.END)

    def on_exit(self):
        self.disconnect()
        self.master.destroy()


# ================= START APP =================
if __name__ == "__main__":
    if authenticate_laptop():
        root = tk.Tk()
        LoginWindow(root)
        root.mainloop()
