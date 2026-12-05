"""The Wi-Fi hotspot profile (NetworkManager) and the devices connected to it. Reading only; no window code: the
Tk tool and Linux Toolkit 2.0 both use this."""
import os

from lscommon import run

CON = "Hotspot"


def wifi_iface(run=run):
    rc, out = run(["nmcli", "-t", "-f", "DEVICE,TYPE", "device"])
    for line in out.splitlines():
        dev, _, typ = line.partition(":")
        if typ == "wifi":
            return dev
    return ""


def profile_iface(run=run):
    """The adapter the saved profile is bound to ('' when there is none)."""
    rc, out = run(["nmcli", "-g", "connection.interface-name", "con", "show", CON])
    return out.strip() if rc == 0 else ""


def pick_adapter(adapters, saved=""):
    """The adapter to preselect: the one the profile already uses, else the first that can host a hotspot, else the first."""
    for a in adapters:
        if saved and a["dev"] == saved:
            return a
    return next((a for a in adapters if a.get("ap")), adapters[0] if adapters else None)


def profile_exists(run=run):
    return CON in run(["nmcli", "-t", "-f", "NAME", "con", "show"])[1].splitlines()


def is_active(run=run):
    return CON in run(["nmcli", "-t", "-f", "NAME", "con", "show", "--active"])[1].splitlines()


def get_prop(prop, secrets=False, run=run):
    cmd = ["nmcli", "-e", "no"] + (["-s"] if secrets else []) + ["-g", prop, "con", "show", CON]
    rc, out = run(cmd)
    return out if rc == 0 else ""


def valid_psk(s):
    return 8 <= len(s) <= 63 and s.isascii() and s.isprintable()


def parse_station_dump(text):
    """`iw dev X station dump` -> [{mac, signal, connected, rx, tx}] (connected in seconds, rx/tx in bytes)."""
    out, cur = [], None
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("Station "):
            cur = {"mac": line.split()[1].lower(), "signal": None, "connected": None, "rx": 0, "tx": 0}
            out.append(cur)
        elif cur is not None and ":" in line:
            k, _, v = line.partition(":")
            v = v.split()
            if not v:
                continue
            if k == "signal" and v[0].lstrip("-").isdigit():
                cur["signal"] = int(v[0])
            elif k == "connected time" and v[0].isdigit():
                cur["connected"] = int(v[0])
            elif k == "rx bytes" and v[0].isdigit():
                cur["rx"] = int(v[0])
            elif k == "tx bytes" and v[0].isdigit():
                cur["tx"] = int(v[0])
    return out


def parse_neigh(text):
    """`ip neigh show dev X` -> {mac: ip} (IPv4 preferred)."""
    res = {}
    for line in text.splitlines():
        f = line.split()
        if "lladdr" in f and len(f) > 2:
            mac, ip = f[f.index("lladdr") + 1].lower(), f[0]
            if mac not in res or ":" in res[mac]:      # keep IPv4 over IPv6
                res[mac] = ip
    return res


def parse_leases(text):
    """dnsmasq lease file lines `expiry mac ip hostname clientid` -> {mac: (ip, hostname)}."""
    res = {}
    for line in text.splitlines():
        f = line.split()
        if len(f) >= 4:
            res[f[1].lower()] = (f[2], "" if f[3] == "*" else f[3])
    return res


def human_bytes(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024


def human_secs(s):
    if s is None:
        return "-"
    h, rem = divmod(int(s), 3600)
    m, sec = divmod(rem, 60)
    return f"{h}h {m}m" if h else (f"{m}m {sec}s" if m else f"{sec}s")


def list_clients(iface, run=run):
    """Devices associated to the hotspot, merged with IP (ARP table) and name (dnsmasq leases if readable)."""
    if not iface:
        return []
    rc, dump = run(["iw", "dev", iface, "station", "dump"], timeout=5)
    if rc != 0:
        return []
    neigh = parse_neigh(run(["ip", "neigh", "show", "dev", iface], timeout=5)[1])
    leases = {}
    for path in (os.environ.get("HOTSPOT_LEASES") or f"/var/lib/NetworkManager/dnsmasq-{iface}.leases",
                 "/var/lib/misc/dnsmasq.leases"):
        try:
            with open(path) as f:
                leases.update(parse_leases(f.read()))
        except OSError:
            pass
    res = []
    for st in parse_station_dump(dump):
        ip, host = leases.get(st["mac"], (neigh.get(st["mac"], ""), ""))
        st.update({"ip": ip or neigh.get(st["mac"], ""), "name": host})
        res.append(st)
    return res
