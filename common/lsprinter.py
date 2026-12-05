"""Finding printers and drivers (CUPS), looking into a downloaded driver package, and the fixed script that shares a
queue with phones. No window code: the Tk tool and Linux Toolkit 2.0 both use this."""
import hashlib
import os
import re
import shutil
import tempfile
import urllib.parse

from lscommon import run

# vendor (lowercase, first word of the make) -> apt packages worth trying first
APT_HINTS = {
    "epson": ["printer-driver-escpr"],
    "hp": ["hplip"],
    "brother": ["printer-driver-brlaser"],
    "samsung": ["printer-driver-splix"],
    "canon": ["printer-driver-gutenprint"],
}
GENERIC_APT = ["printer-driver-gutenprint"]

def detect_printers(run=run):
    """[{uri, make, model, kind}] from `lpinfo -v` (USB direct + network dnssd/ipp)."""
    rc, out = run(["lpinfo", "-v"])
    found, seen = [], set()
    for line in out.splitlines():
        parts = line.split(None, 1)
        if len(parts) != 2 or "://" not in parts[1]:
            continue
        uri = parts[1].strip()
        u = urllib.parse.urlparse(uri)
        if u.scheme == "usb":
            make, model = urllib.parse.unquote(u.netloc), urllib.parse.unquote(u.path.lstrip("/"))
        elif u.scheme in ("dnssd", "ipp", "ipps"):
            name = urllib.parse.unquote(u.netloc).split("._")[0]
            make, model = (name.split(" ", 1) + [""])[:2] if " " in name else ("", name)
        else:
            continue
        key = (make, model)
        if not model or key in seen:
            continue
        seen.add(key)
        found.append({"uri": uri, "make": make, "model": model,
                      "kind": "usb" if u.scheme == "usb" else "network"})
    return found


def model_token(model):
    m = re.search(r"[A-Za-z]*[- ]?\d{2,}[A-Za-z0-9-]*", model)
    return re.sub(r"[\s-]", "", m.group(0)).lower() if m else re.sub(r"\W", "", model).lower()


def token_regex(tok):
    """'l1250' -> matches l1250 / l-1250 / l_1250, but not hl1250 or l12500."""
    chunks = re.findall(r"[a-z]+|\d+", tok)
    return re.compile(r"(?<![a-z0-9])" + r"[^a-z0-9]?".join(chunks) + r"(?![0-9])")


def search_ppds(make, model, run=run):
    """Installed PPDs matching the model (word-bounded, so 'hl1250' != 'l1250')."""
    rc, out = run(["lpinfo", "-m"], timeout=180)
    rx = token_regex(model_token(model))
    vendor = (make.split()[0].lower() if make else "")
    hits = []
    for line in out.splitlines():
        ppd, _, desc = line.partition(" ")
        if rx.search(line.lower()) and (not vendor or vendor in line.lower()):
            hits.append((ppd, desc.strip()))
    return hits


def vendor_url(make, model):
    if make.lower().startswith("epson"):
        q = urllib.parse.quote_plus(model)
        return f"https://download-center.epson.com/download/?device_id={q}&os=DEBX64&region=US&language=en"
    q = urllib.parse.quote_plus(f"{make} {model} linux driver deb")
    return f"https://duckduckgo.com/?q={q}"


def queue_name(model):
    return re.sub(r"[^A-Za-z0-9_-]+", "_", model.strip()).strip("_") or "Printer"


# ---- sharing a queue with phones (Android Default Print Service / Mopria, iPhone AirPrint) over IPP + mDNS
QUEUE_RE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,126}")

# One fixed script run through pkexec; the queue name and on/off arrive as positional arguments ("$1", "$2"),
# never pasted into the script text.
SHARE_SH = r"""set -eu
Q="$1"; MODE="$2"
# lpadmin -p would CREATE a missing queue: only touch one that exists
lpstat -p "$Q" >/dev/null 2>&1 || { echo "no such printer queue: $Q" >&2; exit 1; }
if [ "$MODE" = off ]; then
  lpadmin -p "$Q" -o printer-is-shared=false
  echo "queue $Q: not shared"
  exit 0
fi
lpadmin -p "$Q" -o printer-is-shared=true
echo "queue $Q: shared"
cupsctl --share-printers          # restarts cupsd: wait until it answers again
n=0
until lpstat -r >/dev/null 2>&1 || [ "$n" -ge 50 ]; do n=$((n + 1)); sleep 0.2; done
echo "CUPS: printer sharing on (local network only)"
if command -v systemctl >/dev/null 2>&1; then
  if systemctl enable --now avahi-daemon >/dev/null 2>&1; then echo "avahi-daemon: running"
  else echo "avahi-daemon: could not be started (install the avahi-daemon package)"; fi
fi
if command -v ufw >/dev/null 2>&1 && ufw status 2>/dev/null | grep -q '^Status: active'; then
  ufw allow 631/tcp >/dev/null && ufw allow 5353/udp >/dev/null && echo "ufw: 631/tcp and 5353/udp allowed"
fi
if command -v firewall-cmd >/dev/null 2>&1 && firewall-cmd --state >/dev/null 2>&1; then
  firewall-cmd --permanent --add-service=ipp --add-service=mdns >/dev/null && firewall-cmd --reload >/dev/null \
    && echo "firewalld: ipp and mdns allowed"
fi
"""


def valid_queue(q):
    return bool(q) and QUEUE_RE.fullmatch(q) is not None


def share_command(q, on):
    """argv for pkexec; raises ValueError for a queue name CUPS would not accept (or that looks like an option)."""
    if not valid_queue(q):
        raise ValueError(q)
    return ["pkexec", "sh", "-c", SHARE_SH, "sh", q, "on" if on else "off"]


def parse_queue_shared(lpoptions_out):
    return re.search(r"(?:^|\s)printer-is-shared=(?:true|1)(?:\s|$)", lpoptions_out) is not None


def parse_server_shared(cupsctl_out):
    return re.search(r"^_share_printers=1\s*$", cupsctl_out, re.M) is not None


def lan_ipv4(hostname_i_out):
    """IPv4 addresses from `hostname -I` a phone on the same network could reach (no loopback/docker/link-local)."""
    ips = []
    for a in hostname_i_out.split():
        m = re.fullmatch(r"(\d{1,3})\.(\d{1,3})\.\d{1,3}\.\d{1,3}", a)
        if not m:
            continue
        o1, o2 = int(m.group(1)), int(m.group(2))
        if o1 == 127 or (o1 == 169 and o2 == 254) or (o1 == 172 and o2 == 17):   # 172.17.x = docker0
            continue
        ips.append(a)
    return ips


def phone_urls(q, hostname, ips):
    quoted = urllib.parse.quote(q)
    hosts = ([f"{hostname}.local"] if hostname and re.fullmatch(r"[A-Za-z0-9-]{1,63}", hostname) else []) + list(ips)
    return [f"ipp://{h}:631/printers/{quoted}" for h in hosts]


def share_status(q, run=run):
    """Read-only, no password: is the queue shared, is CUPS sharing on, is avahi (mDNS discovery) running."""
    _, opts = run(["lpoptions", "-p", q])
    _, srv = run(["cupsctl"])
    rc, _ = run(["systemctl", "is-active", "--quiet", "avahi-daemon"])
    return {"queue": parse_queue_shared(opts), "server": parse_server_shared(srv), "avahi": rc == 0}


def deb_report(path, model, run=run):
    """What a downloaded driver package would do, read without installing it: control information, the SHA-256, the
    files (and which mention the model), and the install scripts."""
    tok = model_token(model)
    rc, info = run(["dpkg-deb", "-I", path])
    _, contents = run(["dpkg-deb", "-c", path])
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    names = [ln.split()[-1] for ln in contents.splitlines() if ln.split()]
    mentions = [n for n in names if tok in re.sub(r"[\s-]", "", n.lower())]
    ppds = [n for n in names if n.lower().endswith((".ppd", ".ppd.gz"))]
    tmp = tempfile.mkdtemp()
    scripts = ""
    if run(["dpkg-deb", "-e", path, tmp])[0] == 0:
        for s in ("preinst", "postinst", "prerm", "postrm"):
            fp = os.path.join(tmp, s)
            if os.path.isfile(fp) and not os.path.islink(fp):      # a package must not make us read another file
                with open(fp, errors="replace") as f:
                    scripts += f"\n===== {s} =====\n" + f.read()
    shutil.rmtree(tmp, ignore_errors=True)
    return {"readable": rc == 0, "info": info, "contents": contents, "sha256": digest.hexdigest(), "names": names,
            "mentions": mentions, "ppds": ppds, "scripts": scripts}
