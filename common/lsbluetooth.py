"""Bluetooth through BlueZ, without a window: parsing what `bluetoothctl` and the kernel log say, and the one
interactive `bluetoothctl` session pairing needs. Came from the kapo-Toolkits/bluetooth-setup tool."""
import os
import re
import subprocess
import threading

LMP = {0: "1.0b", 1: "1.1", 2: "1.2", 3: "2.0 + EDR", 4: "2.1 + EDR", 5: "3.0 + HS", 6: "4.0", 7: "4.1",
       8: "4.2", 9: "5.0", 10: "5.1", 11: "5.2", 12: "5.3", 13: "5.4", 14: "6.0"}


# ---------------------------------------------------------------- pure parsing (unit-tested)
ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|[\x01\x02\r]")
PROMPT = re.compile(r"^\[[^\]]*\]#\s*")


def clean(line):
    return PROMPT.sub("", ANSI.sub("", line)).rstrip()


def parse_mgmt_info(text):
    """`bluetoothctl mgmt.info` -> [{index, addr, version, manufacturer, supported:set, current:set}]"""
    res, cur = [], None
    for line in text.splitlines():
        m = re.match(r"^(hci\d+):", line.strip())
        if m:
            cur = {"index": m.group(1), "addr": "", "version": None, "manufacturer": None,
                   "supported": set(), "current": set()}
            res.append(cur)
            continue
        if cur is None:
            continue
        line = line.strip()
        m = re.match(r"addr (\S+) version (\d+) manufacturer (\d+)", line)
        if m:
            cur["addr"], cur["version"], cur["manufacturer"] = m.group(1).upper(), int(m.group(2)), int(m.group(3))
        elif line.startswith("supported settings:"):
            cur["supported"] = set(line.split(":", 1)[1].split())
        elif line.startswith("current settings:"):
            cur["current"] = set(line.split(":", 1)[1].split())
    return res


def parse_devices(text):
    """`bluetoothctl devices` -> {mac: name}"""
    res = {}
    for line in text.splitlines():
        m = re.match(r"^\s*Device\s+([0-9A-Fa-f:]{17})\s*(.*)$", clean(line))
        if m:
            res[m.group(1).upper()] = m.group(2) or m.group(1)
    return res


def parse_info(text):
    """`bluetoothctl info MAC` -> dict of fields (+ 'uuids' list)"""
    d = {"uuids": []}
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("UUID:"):
            d["uuids"].append(line.split(":", 1)[1].strip())
        elif ":" in line and not line.startswith("Device "):
            k, _, v = line.partition(":")
            d[k.strip()] = v.strip()
    return d


def device_kind(info):
    icon = info.get("Icon", "")
    uu = " ".join(info.get("uuids", []))
    if "keyboard" in icon:
        return "keyboard"
    if "mouse" in icon or "pointing" in icon:
        return "mouse"
    if "audio" in icon or "Audio Sink" in uu or "Headset" in uu or "Handsfree" in uu:
        return "audio"
    if "phone" in icon:
        return "phone"
    if "Human Interface" in uu:
        return "keyboard"
    return "other"


def parse_bt_line(line):
    """One line of `bluetoothctl` output -> event tuple or None (agent prompts, discoveries, results)."""
    s = clean(line)
    m = re.match(r"^\[NEW\] Device ([0-9A-F:]{17}) ?(.*)$", s, re.I)
    if m:
        return ("new", m.group(1).upper(), m.group(2))
    m = re.match(r"^\[CHG\] Device ([0-9A-F:]{17}) ([A-Za-z ]+): ?(.*)$", s, re.I)
    if m:
        key, val = m.group(2), m.group(3)
        if key == "RSSI":
            mm = re.search(r"\((-?\d+)\)", val) or re.match(r"^(-?\d+)$", val)
            return ("chg", m.group(1).upper(), "RSSI", mm.group(1) if mm else val)
        return ("chg", m.group(1).upper(), key, val)
    m = re.match(r"^\[DEL\] Device ([0-9A-F:]{17})", s, re.I)
    if m:
        return ("del", m.group(1).upper())
    m = re.search(r"Confirm passkey (\d+)", s)
    if m:
        return ("confirm", m.group(1))
    m = re.search(r"\[agent\] Passkey: (\d+)", s)
    if m:
        return ("show_code", m.group(1))
    m = re.search(r"\[agent\] PIN code: (\S+)", s)
    if m:
        return ("show_code", m.group(1))
    if re.search(r"Enter PIN code|Enter passkey", s):
        return ("enter_pin",)
    if re.search(r"Authorize service|Request authorization", s):
        return ("authorize",)
    if s.startswith("Pairing successful"):
        return ("result", "pair", True, "")
    m = re.match(r"^Failed to pair: ?(.*)$", s)
    if m:
        return ("result", "pair", False, m.group(1))
    if s.startswith("Connection successful"):
        return ("result", "connect", True, "")
    m = re.match(r"^Failed to connect: ?(.*)$", s)
    if m:
        return ("result", "connect", False, m.group(1))
    return None


def kernel_hints(text):
    """dmesg/journal text -> {'hci1': {'failed': 'command 0x1004 tx timeout', 'clone': bool}, '_usb_errors': n}"""
    res = {"_usb_errors": 0}
    for line in text.splitlines():
        m = re.search(r"Bluetooth: (hci\d+): (.*)$", line)
        if m:
            h = res.setdefault(m.group(1), {"failed": "", "clone": False})
            msg = m.group(2)
            if "tx timeout" in msg or re.search(r"Opcode 0x[0-9a-f]+ failed: -\d+", msg):
                h["failed"] = msg
            if "Unbranded CSR clone" in msg:
                h["clone"] = True
        elif re.search(r"usb \S+: (device not accepting address|Device not responding to setup address|"
                       r"device descriptor read/\w+, error -\d+)", line):
            res["_usb_errors"] += 1
    return res


def features_of(c):
    sup = c["supported"]
    return ["BR/EDR"] * ("br/edr" in sup) + ["LE"] * ("le" in sup) + ["SSP"] * ("ssp" in sup)


def usb_info(hci, root="/sys/class/bluetooth"):
    """-> (usb 'vid:pid product', sysfs usb device dir) of <root>/<hci>; ('', '') for adapters that are not USB."""
    def read(folder, name):
        with open(os.path.join(folder, name)) as f:
            return f.read().strip()

    usb = os.path.dirname(os.path.realpath(os.path.join(root, hci, "device")))
    try:
        ids = f"{read(usb, 'idVendor')}:{read(usb, 'idProduct')}"
    except OSError:
        return "", ""
    try:
        product = read(usb, "product")
    except OSError:
        product = ""
    return f"{ids} {product}".strip(), usb


class BtSession:
    """`bluetoothctl --agent KeyboardDisplay` as a child process: send() commands, lines arrive via callback
    (from a reader thread)."""

    def __init__(self, on_line, env=None):
        self.p = subprocess.Popen(["bluetoothctl", "--agent", "KeyboardDisplay"], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace",
                                  bufsize=1, env=env)
        self.on_line = on_line
        self.reader = threading.Thread(target=self._read, daemon=True)
        self.reader.start()

    def _read(self):
        try:
            for line in self.p.stdout:
                self.on_line(line)
        except (OSError, ValueError):                    # closed under our feet
            pass

    def send(self, cmd):
        try:
            self.p.stdin.write(cmd + "\n")
            self.p.stdin.flush()
        except (OSError, ValueError):
            pass

    def close(self):
        self.send("quit")
        try:
            self.p.wait(timeout=2)
        except subprocess.TimeoutExpired:
            self.p.kill()
            self.p.wait()
        self.reader.join(timeout=2)
        for pipe in (self.p.stdin, self.p.stdout):      # no file handles left behind
            try:
                pipe.close()
            except (OSError, ValueError):
                pass
