"""USB / removable disks and who is using them. No window code: the Tk tool and Linux Toolkit 2.0 both use this."""
import json
import os

from lscommon import run

SYSTEM_MOUNTS = ("/", "/boot", "/boot/efi", "/efi", "/usr", "/var", "/home", "[SWAP]")


def mountpoints(node):
    mps = node.get("mountpoints") or [node.get("mountpoint")]
    return [m for m in mps if m]


def walk(node):
    yield node
    for ch in node.get("children") or []:
        yield from walk(ch)


def list_usb_disks(run=run):
    """Removable/USB disks: [{path, label, size, system, parts:[(path, mounts)]}]. ``system``: the running system lives
    on it (booted from USB), so it must not be ejected."""
    cols = "NAME,SIZE,MODEL,TRAN,HOTPLUG,TYPE,LABEL,MOUNTPOINTS"
    rc, out = run(["lsblk", "-J", "-o", cols])
    if rc != 0:  # old lsblk has no MOUNTPOINTS
        rc, out = run(["lsblk", "-J", "-o", cols.replace("MOUNTPOINTS", "MOUNTPOINT")])
    if rc != 0:
        raise RuntimeError(out)
    disks = []
    for d in json.loads(out)["blockdevices"]:
        if d.get("type") != "disk":
            continue
        hotplug = str(d.get("hotplug")).lower() in ("1", "true")
        if d.get("tran") != "usb" and not hotplug:
            continue
        parts = [(("/dev/mapper/" if n.get("type") in ("crypt", "lvm") else "/dev/") + n["name"], mountpoints(n))
                 for n in walk(d) if n is not d or mountpoints(n)]
        label = " ".join((d.get("model") or "").split())  # empty -> translated at display time
        disks.append({"path": "/dev/" + d["name"], "label": label, "size": d.get("size", ""), "parts": parts,
                      "system": any(m in SYSTEM_MOUNTS for _p, mps in parts for m in mps)})
    return disks


def find_blockers(mps):
    """Processes with their cwd, an open file or their executable inside the given mount points.
    Reads /proc, so no extra tools are needed; without root only your own processes are visible.
    -> [(pid, name, user, what, path)]"""
    import pwd
    pre = [m.rstrip("/") for m in mps if m]

    def inside(p):
        return any(p == m or p.startswith(m + "/") for m in pre)
    out = []
    for pid in (d for d in os.listdir("/proc") if d.isdigit()):
        base = f"/proc/{pid}"
        hit = None
        for what, link in (("cwd", base + "/cwd"), ("exe", base + "/exe")):
            try:
                tgt = os.readlink(link)
            except OSError:
                continue
            if inside(tgt):
                hit = (what, tgt)
                break
        if not hit:
            try:
                for fd in os.listdir(base + "/fd"):
                    try:
                        tgt = os.readlink(f"{base}/fd/{fd}")
                    except OSError:
                        continue
                    if inside(tgt):
                        hit = ("open", tgt)
                        break
            except OSError:
                pass
        if hit:
            try:
                with open(base + "/comm") as fh:
                    name = fh.read().strip()
                user = pwd.getpwuid(os.stat(base).st_uid).pw_name
            except (OSError, KeyError):
                name, user = "?", "?"
            out.append((int(pid), name, user, hit[0], hit[1]))
    return sorted(out)
