#!/usr/bin/env python3
"""Other programs the toolkit can install straight from their publishers (not part of install.sh). No UI.

balenaEtcher (https://etcher.balena.io, Apache-2.0): writes an OS image to a USB stick / SD card.  Linux is offered as
the publisher's own .deb and .rpm on GitHub releases.  Nothing is bundled here: the installer looks up the latest release,
downloads the package over HTTPS from github.com/balena-io/etcher, **checks its SHA-256** against the digest GitHub
publishes for that exact asset, and only then installs it with the system package manager (administrator password).
Other systems get the publisher's download page instead of a guess.

    python3 installer/extras.py etcher plan [--json]      # what would run (looks up the release, runs nothing)
    python3 installer/extras.py etcher installed          # the installed version, if any

Brasero, Xfburn and K3b (CD/DVD burners) come from the distribution's own repositories: package_steps("brasero", pm).
"""
import json
import os
import platform
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import urllib.request

ETCHER_REPO = "balena-io/etcher"
ETCHER_API = f"https://api.github.com/repos/{ETCHER_REPO}/releases/latest"
ETCHER_PAGE = "https://etcher.balena.io/#download-etcher"
ETCHER_PACKAGE = "balena-etcher"
CACHE = os.path.join("~", ".cache", "linux-scripts", "downloads")
X86 = ("amd64", "x86_64")

# ---- the list of "other programs" lives in programs.json next to this file ----
PROGRAMS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "programs.json")
KINDS = {"claude", "vscode", "virtualbox", "filee", "ventoy", "androidstudio", "tern", "raven", "codex", "flutter", "flutterlinux", "dart", "discord", "brave", "etcher", "github", "package"}      # the recipe that installs it
NEEDED = {"github": ("display", "repo", "package", "cmd", "asset"), "package": ("display", "cmd")}


def load_programs(path=None):
    """The programs.json entries, checked: a typo there must say what is wrong, not crash later in a dialog."""
    with open(path or PROGRAMS_FILE, encoding="utf-8") as f:
        data = json.load(f)
    seen = set()
    for p in data["programs"]:
        i = p.get("id", "?")
        if i in seen:
            raise ValueError(f"programs.json: {i} appears twice")
        seen.add(i)
        if p.get("kind") not in KINDS:
            raise ValueError(f"programs.json: {i}: kind must be one of {sorted(KINDS)}")
        if p.get("group") not in data["groups"]:
            raise ValueError(f"programs.json: {i}: group must be one of {data['groups']}")
        for lang in ("en", "ka"):
            if not p.get("name", {}).get(lang) or not p.get("info", {}).get(lang):
                raise ValueError(f"programs.json: {i}: name and info need both en and ka")
        for key in NEEDED.get(p["kind"], ()):
            if not p.get(key):
                raise ValueError(f"programs.json: {i}: kind {p['kind']} needs '{key}'")
        if "aur" in p and not re.fullmatch(r"[a-z0-9][a-z0-9@._+-]*", str(p["aur"])):
            raise ValueError(f"programs.json: {i}: 'aur' must be an AUR package name ({p['aur']})")
        for d in p.get("data", []):
            if not d.startswith("~/") or ".." in d:
                raise ValueError(f"programs.json: {i}: data paths must start with ~/ and stay inside it ({d})")
    return data


PROGRAMS = load_programs()["programs"]
GITHUB_APPS = {p["id"]: {"name": p["display"], "repo": p["repo"], "package": p["package"], "cmd": p["cmd"], "asset": p["asset"],
                         "notes": p.get("notes", {})}
               for p in PROGRAMS if p["kind"] == "github"}
PACKAGE_APPS = {p["id"]: {"cmd": p["cmd"], "name": p["display"], "fallback": p.get("fallback", {})}
                for p in PROGRAMS if p["kind"] == "package"}
FLATPAK_IDS = {p["id"]: p["flatpak"] for p in PROGRAMS if p.get("flatpak")}
AUR_IDS = {p["id"]: p["aur"] for p in PROGRAMS if p.get("aur")}
DATA_DIRS = {p["id"]: p.get("data", []) for p in PROGRAMS}



def fetch_json(url, timeout=20, opener=urllib.request.urlopen):
    req = urllib.request.Request(url, headers={"User-Agent": "linux-scripts-installer", "Accept": "application/vnd.github+json"})
    with opener(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def parse_release(data, version=None):
    """GitHub's `releases/latest` JSON -> {'tag', 'version', 'assets': {name: {'url', 'size', 'sha256'}}}.
    sha256 is the digest GitHub publishes for that exact file ('' when there is none: such a file is never installed).
    version defaults to the tag without a leading 'v'; pass a function for tags like 'rust-v0.166.0'."""
    assets = {}
    for a in data.get("assets", []):
        digest = a.get("digest") or ""
        assets[a["name"]] = {"url": a["browser_download_url"], "size": int(a.get("size", 0)),
                             "sha256": digest.split(":", 1)[1] if digest.startswith("sha256:") else ""}
    tag = data["tag_name"]
    return {"tag": tag, "version": version(tag) if version else tag.lstrip("v"), "assets": assets}


def etcher_release(fetch=fetch_json):
    """-> {'tag', 'version', 'assets': {name: {'url', 'size', 'sha256'}}} for the latest published release."""
    data = fetch(ETCHER_API)
    return parse_release(data)


def etcher_asset(release, pm, arch):
    """The publisher's package for this system, or None: .deb for apt, .rpm for dnf / zypper, x86-64 only."""
    if arch not in X86:
        return None
    v = release["version"]
    name = {"apt-get": f"balena-etcher_{v}_amd64.deb", "dnf": f"balena-etcher-{v}-1.x86_64.rpm",
            "zypper": f"balena-etcher-{v}-1.x86_64.rpm"}.get(pm)
    a = release["assets"].get(name) if name else None
    return dict(a, name=name) if a and a["sha256"] else None


def download_script(asset, cache_dir=None, proto="=https", limit=False):
    """POSIX sh: download over HTTPS to a private cache folder and refuse to go on unless the SHA-256 matches.
    limit=True also stops the download at the size the asset is known to have."""
    d = os.path.expanduser(cache_dir or CACHE)
    q = shlex.quote
    name = asset["name"]
    cap = " --max-filesize " + str(int(asset["size"])) if limit else ""
    return f"""set -eu
command -v curl >/dev/null 2>&1 || {{ echo "curl is not installed (Debian/Ubuntu: sudo apt install curl)" >&2; exit 1; }}
command -v sha256sum >/dev/null 2>&1 || {{ echo "sha256sum is not installed (package coreutils)" >&2; exit 1; }}
mkdir -p {q(d)}
cd {q(d)}
trap 'rm -f {q(name)}.part' EXIT
curl -fL --progress-bar --proto '{proto}' --tlsv1.2{cap} -o {q(name)}.part {q(asset['url'])}
echo "{asset['sha256']}  {name}.part" | sha256sum -c - >/dev/null || {{ echo "CHECKSUM MISMATCH - the download is not what the publisher published; nothing was installed" >&2; exit 1; }}
echo "SHA-256 verified: {asset['sha256']}"
mv {q(name)}.part {q(name)}
"""


def etcher_steps(release, pm, arch, cache_dir=None):
    """-> (steps, info). steps = [{'root': bool, 'sh': str}]; info = what the user is asked to agree to.
    steps is [] and info['manual'] holds the publisher's page when this system has no official package."""
    asset = etcher_asset(release, pm, arch)
    if not asset:
        return [], {"manual": ETCHER_PAGE, "version": release["version"]}
    d = os.path.expanduser(cache_dir or CACHE)
    path = os.path.join(d, asset["name"])
    install = {"apt-get": f"apt-get install -y {shlex.quote(path)}", "dnf": f"dnf install -y {shlex.quote(path)}",
               "zypper": f"zypper --non-interactive install --allow-unsigned-rpm {shlex.quote(path)}"}[pm]
    steps = [{"root": False, "sh": download_script(asset, cache_dir)},
             {"root": True, "sh": f"set -eu\n{install}\n"},
             {"root": False, "sh": f"rm -f {shlex.quote(path)}\n"}]
    return steps, {"version": release["version"], "file": asset["name"], "mb": round(asset["size"] / 1048576),
                   "url": asset["url"], "sha256": asset["sha256"], "source": "github.com/" + ETCHER_REPO}


def etcher_remove_steps(pm):
    cmd = {"apt-get": f"apt-get purge -y {ETCHER_PACKAGE}", "dnf": f"dnf remove -y {ETCHER_PACKAGE}",
           "zypper": f"zypper --non-interactive remove {ETCHER_PACKAGE}"}.get(pm)
    return [{"root": True, "sh": f"set -u\n{cmd}\n"}] if cmd else []


def etcher_installed(run=subprocess.run, which=shutil.which):
    """The installed version string, or None."""
    for cmd in (["dpkg-query", "-W", "-f=${Status} ${Version}", ETCHER_PACKAGE],
                ["rpm", "-q", "--qf", "install ok installed %{VERSION}", ETCHER_PACKAGE]):
        if which(cmd[0]):
            try:
                r = run(cmd, capture_output=True, text=True, timeout=20)
            except Exception:  # noqa: BLE001
                continue
            if r.returncode == 0 and r.stdout.startswith("install ok installed"):
                return r.stdout.split()[-1]
    return None


# ---- Brave Browser: the publisher's own install script (BSD-3-Clause, https://github.com/brave/install.sh) ----
# It adds Brave's package repository (signing key + source file, fetched over HTTPS from brave.com) and installs
# brave-browser with the system package manager (apt / dnf / zypper / yum / pacman + AUR helper / rpm-ostree / eopkg).
# It is never piped blindly into a shell: it is downloaded first, its SHA-256 and full text are shown, and it runs as the
# administrator only after the user agrees.
BRAVE_SCRIPT_URL = "https://dl.brave.com/install.sh"
BRAVE_SOURCE = "https://github.com/brave/install.sh"
BRAVE_MAX_BYTES = 200 * 1024


def brave_fetch_script(opener=urllib.request.urlopen, timeout=20):
    """-> {'text', 'sha256', 'bytes'}; refuses anything that is not a small shell script served over HTTPS."""
    import hashlib
    req = urllib.request.Request(BRAVE_SCRIPT_URL, headers={"User-Agent": "linux-scripts-installer"})
    with opener(req, timeout=timeout) as r:
        if not r.geturl().startswith("https://"):
            raise ValueError("the download was redirected away from HTTPS")
        raw = r.read(BRAVE_MAX_BYTES + 1)
    if len(raw) > BRAVE_MAX_BYTES:
        raise ValueError("the script is much larger than expected")
    text = raw.decode("utf-8")
    if not text.startswith("#!/bin/sh") or "<html" in text[:2000].lower() or "brave" not in text.lower():
        raise ValueError("this does not look like Brave's install script (a web page or an error was received)")
    return {"text": text, "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}


def brave_steps(script_path):
    """The script runs as the administrator (so it needs no sudo of its own and asks for the password once), then is deleted."""
    q = shlex.quote(script_path)
    return [{"root": True, "sh": f"set -eu\nsh {q}\n"}, {"root": False, "sh": f"rm -f {q}\n"}]


def brave_remove_steps(pm):
    """Package plus the repository files the script added (apt); rpm distributions keep their repo file."""
    cmds = {"apt-get": "apt-get purge -y brave-browser\nrm -f /etc/apt/sources.list.d/brave-browser-release.sources "
                       "/usr/share/keyrings/brave-browser-archive-keyring.gpg\napt-get update || true",
            "dnf": "dnf remove -y brave-browser", "yum": "yum remove -y brave-browser",
            "zypper": "zypper --non-interactive remove brave-browser",
            "pacman": "pacman -R --noconfirm brave-browser || pacman -R --noconfirm brave-bin"}
    cmd = cmds.get(pm)
    return [{"root": True, "sh": f"set -u\n{cmd}\n"}] if cmd else []


def brave_installed(which=shutil.which):
    return bool(which("brave-browser") or which("brave"))


# ---- Claude Desktop (beta) for Debian-based Linux: Anthropic's own apt repository ----
# https://code.claude.com/docs/en/desktop-linux  (Ubuntu 22.04+ / Debian 12+, x86_64 or arm64)
CLAUDE_PAGE = "https://code.claude.com/docs/en/desktop-linux"
CLAUDE_KEY_URL = "https://downloads.claude.ai/claude-desktop/key.asc"
CLAUDE_FPR = "31DDDE24DDFAB679F42D7BD2BAA929FF1A7ECACE"          # printed by `gpg --show-keys` in the vendor's instructions
CLAUDE_KEYRING = "/usr/share/keyrings/claude-desktop-archive-keyring.asc"
CLAUDE_LIST = "/etc/apt/sources.list.d/claude-desktop.list"
CLAUDE_REPO = "https://downloads.claude.ai/claude-desktop/apt/stable stable main"
CLAUDE_NOTES = ("Sign in with your claude.ai account (not an API key). For Cowork: turn on hardware virtualization in the "
                "firmware, then add your user to the kvm group:  sudo usermod -aG kvm $USER  and log out and in.")


def claude_steps(pm, arch, proto="=https", keyring=None, listfile=None, fpr=None, url=None):
    """One administrator step: the key is downloaded, its fingerprint is compared with the one Anthropic publishes (abort on
    a mismatch, nothing is written), the repository is registered, then apt installs claude-desktop.
    -> (steps, info); steps is [] with info['manual'] when this system is not Debian-based x86_64 / arm64."""
    if pm != "apt-get" or arch not in ("amd64", "arm64", "x86_64", "aarch64"):
        return [], {"manual": CLAUDE_PAGE}
    q = shlex.quote
    keyring, listfile, fpr, url = keyring or CLAUDE_KEYRING, listfile or CLAUDE_LIST, fpr or CLAUDE_FPR, url or CLAUDE_KEY_URL
    line = f"deb [arch=amd64,arm64 signed-by={keyring}] {CLAUDE_REPO}"
    sh = f"""set -eu
export DEBIAN_FRONTEND=noninteractive
apt-get install -y curl gnupg ca-certificates || (apt-get update && apt-get install -y curl gnupg ca-certificates)
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
curl -fsSL --proto '{proto}' --tlsv1.2 -o "$TMP/key.asc" {q(url)}
mkdir -m700 "$TMP/gnupg"
FPR=$(gpg --homedir "$TMP/gnupg" --show-keys --with-colons "$TMP/key.asc" | awk -F: '$1=="fpr"{{print $10; exit}}')
if [ "$FPR" != "{fpr}" ]; then echo "KEY FINGERPRINT MISMATCH: $FPR - nothing was installed" >&2; exit 1; fi
echo "Key fingerprint OK: $FPR"
install -D -m644 "$TMP/key.asc" {q(keyring)}
printf '%s\\n' {q(line)} > {q(listfile)}
apt-get update
apt-get install -y claude-desktop
"""
    return [{"root": True, "sh": sh}], {"fingerprint": fpr, "url": url, "repo": line, "key": keyring}


def claude_remove_steps(pm, keyring=None, listfile=None):
    """Purge the package, then drop the repository entry and key this installer registered (the package's own removal does
    the same per the vendor docs; removing the files again is harmless)."""
    if pm != "apt-get":
        return []
    q = shlex.quote
    return [{"root": True, "sh": f"set -u\napt-get purge -y claude-desktop\nrm -f {q(listfile or CLAUDE_LIST)} {q(keyring or CLAUDE_KEYRING)}\n"
                                 "apt-get update || true\n"}]


def claude_installed(which=shutil.which):
    return bool(which("claude-desktop"))


# ---- programs published as a .deb on GitHub releases: RustDesk, Tabby, WinBoat, ArtCraft Launcher ----
# Same safety as balenaEtcher: HTTPS download from the project's own GitHub release, SHA-256 checked against the digest
# GitHub publishes for that exact asset, then apt installs it.  Debian-based systems only; elsewhere the project page is shown.


def github_release(app_id, fetch=fetch_json):
    """-> {'tag', 'version', 'assets'} like etcher_release, for the project behind app_id."""
    data = fetch(f"https://api.github.com/repos/{GITHUB_APPS[app_id]['repo']}/releases/latest")
    return parse_release(data)


def github_pm_kind(app, pm):
    """('deb'|'rpm', asset-key prefix) for the package manager, or None: .deb for apt, .rpm for dnf / zypper (only when the
    project publishes one: an 'rpm_x86' / 'rpm_arm' entry in programs.json)."""
    if pm == "apt-get":
        return "deb", ""
    if pm in ("dnf", "zypper") and any(k.startswith("rpm_") for k in app["asset"]):
        return "rpm", "rpm_"
    return None


def github_steps(app_id, release, pm, arch, cache_dir=None):
    """-> (steps, info) as etcher_steps; steps is [] with info['manual'] when there is no checked package for this system."""
    app = GITHUB_APPS[app_id]
    page = "https://github.com/" + app["repo"] + "/releases/latest"
    cpu = "x86" if arch in X86 else "arm" if arch in ARM else None
    how = github_pm_kind(app, pm)
    pattern = app["asset"].get(how[1] + cpu) if cpu and how else None
    a = release["assets"].get(pattern.format(v=release["version"])) if pattern else None
    if not a or not a["sha256"]:
        return [], {"manual": page, "version": release["version"]}
    asset = dict(a, name=pattern.format(v=release["version"]))
    path = os.path.join(os.path.expanduser(cache_dir or CACHE), asset["name"])
    q = shlex.quote(path)
    install = {"apt-get": f"export DEBIAN_FRONTEND=noninteractive\napt-get install -y {q}", "dnf": f"dnf install -y {q}",
               "zypper": f"zypper --non-interactive install --allow-unsigned-rpm {q}"}[pm]
    steps = [{"root": False, "sh": download_script(asset, cache_dir)},
             {"root": True, "sh": f"set -eu\n{install}\n"},
             {"root": False, "sh": f"rm -f {q}\n"}]
    return steps, {"version": release["version"], "file": asset["name"], "mb": round(asset["size"] / 1048576),
                   "url": asset["url"], "sha256": asset["sha256"], "source": "github.com/" + app["repo"], "app_notes": app["notes"]}


def github_remove_steps(package, pm):
    cmd = {"apt-get": f"apt-get purge -y {package}", "dnf": f"dnf remove -y {package}",
           "zypper": f"zypper --non-interactive remove {package}"}.get(pm)
    return [{"root": True, "sh": f"set -u\n{cmd}\n"}] if cmd else []


def rpm_version(package, run=subprocess.run, which=shutil.which):
    """The rpm version of an installed package (e.g. '5.9.0-1'), or None."""
    if not which("rpm"):
        return None
    try:
        r = run(["rpm", "-q", "--qf", "%{VERSION}-%{RELEASE}", package], capture_output=True, text=True, timeout=20)
    except Exception:  # noqa: BLE001
        return None
    return r.stdout.strip() if r.returncode == 0 and r.stdout.strip() else None


def deb_installed(package, cmd=None, run=subprocess.run, which=shutil.which):
    """True when the dpkg package is installed (or, for other systems, its command is on PATH)."""
    if which("dpkg-query"):
        try:
            r = run(["dpkg-query", "-W", "-f=${Status}", package], capture_output=True, text=True, timeout=20)
            if r.returncode == 0 and r.stdout.startswith("install ok installed"):
                return True
        except Exception:  # noqa: BLE001
            pass
    if rpm_version(package, run=run, which=which):
        return True
    return bool(cmd and which(cmd))


def installed_version(package, run=subprocess.run, which=shutil.which):
    """The dpkg (or rpm) version string of an installed package, or None."""
    if which("dpkg-query"):
        try:
            r = run(["dpkg-query", "-W", "-f=${Status} ${Version}", package], capture_output=True, text=True, timeout=20)
        except Exception:  # noqa: BLE001
            r = None
        if r is not None and r.returncode == 0 and r.stdout.startswith("install ok installed"):
            return r.stdout.split()[-1]
    return rpm_version(package, run=run, which=which)


def version_key(v):
    """'1:2.1.7-3' / 'v0.4.1' -> (2, 1, 7): the upstream numbers only, for comparing a dpkg version with a release tag."""
    v = str(v).strip().lstrip("v")
    if ":" in v.split(".")[0]:
        v = v.split(":", 1)[1]
    v = v.split("-", 1)[0].split("+", 1)[0].split("~", 1)[0]
    return tuple(int(x) for x in v.split(".") if x.isdigit())


def outdated(installed=installed_version, github=None, etcher=None, codex=None, codex_have=None, ventoy=None, ventoy_have=None,
             astudio=None, astudio_have=None, raven=None, raven_have=None):
    """Programs installed from a publisher's GitHub release whose newest release is newer than what is installed.
    -> ([{'id', 'name', 'installed', 'latest'}], [ids that could not be looked up]).  Nothing is downloaded or installed."""
    github = github or github_release
    etcher = etcher or etcher_release
    found, failed = [], []
    checks = [("etcher", "balenaEtcher", ETCHER_PACKAGE, etcher)] + [
        (i, a["name"], a["package"], (lambda i=i: github(i))) for i, a in GITHUB_APPS.items()]
    for app_id, name, package, get in checks:
        have = installed(package)
        if not have:
            continue
        try:
            latest = get()["version"]
        except Exception:  # noqa: BLE001 - offline, rate limit: say so, do not guess
            failed.append(app_id)
            continue
        if version_key(latest) > version_key(have):
            found.append({"id": app_id, "name": name, "installed": have, "latest": latest})
    have = (codex_have or codex_version)()                         # Codex is a plain binary: ask it for its version
    if have:
        try:
            latest = (codex or codex_release)()["version"]
            if version_key(latest) > version_key(have):
                found.append({"id": "codex", "name": "Codex", "installed": have, "latest": latest})
        except Exception:  # noqa: BLE001
            failed.append("codex")
    have = (ventoy_have or ventoy_version)()                     # Ventoy: the version file inside its own folder
    if have:
        try:
            latest = (ventoy or ventoy_release)()["version"]
            if version_key(latest) > version_key(have):
                found.append({"id": "ventoy", "name": "Ventoy", "installed": have, "latest": latest})
        except Exception:  # noqa: BLE001
            failed.append("ventoy")
    have = (astudio_have or astudio_version)()                   # Android Studio: the version this installer wrote into its marker
    if have:
        try:
            latest = (astudio or astudio_release)()["version"]
            if version_key(latest) > version_key(have):
                found.append({"id": "android-studio", "name": "Android Studio", "installed": have, "latest": latest})
        except Exception:  # noqa: BLE001
            failed.append("android-studio")
    have = (raven_have or raven_version)()                       # Raven's "nightly" has no version number: the revision is compared
    if have:
        try:
            latest = (raven or raven_release)()["revision"][:7]
            if latest and latest != have:
                found.append({"id": "raven", "name": "Raven", "installed": have, "latest": latest})
        except Exception:  # noqa: BLE001
            failed.append("raven")
    return found, failed


def apt_remove_steps(package, pm):
    return [{"root": True, "sh": f"set -u\napt-get purge -y {package}\n"}] if pm == "apt-get" else []


# ---- Visual Studio Code: Microsoft's apt repository, key fingerprint checked ----
VSCODE_PAGE = "https://code.visualstudio.com/docs/setup/linux"
VSCODE_KEY_URL = "https://packages.microsoft.com/keys/microsoft.asc"
VSCODE_FPR = "BC528686B50D79E339D3721CEB3E94ADBE1229CF"          # Microsoft (Release signing); also in the system's microsoft.gpg
VSCODE_KEYRING = "/usr/share/keyrings/microsoft.gpg"
VSCODE_LIST = "/etc/apt/sources.list.d/vscode.sources"


def vscode_steps(pm, arch, proto="=https", keyring=None, listfile=None, fpr=None, url=None):
    if pm != "apt-get" or arch not in ("amd64", "arm64", "x86_64", "aarch64"):
        return [], {"manual": VSCODE_PAGE}
    q = shlex.quote
    keyring, listfile, fpr, url = keyring or VSCODE_KEYRING, listfile or VSCODE_LIST, fpr or VSCODE_FPR, url or VSCODE_KEY_URL
    sh = f"""set -eu
export DEBIAN_FRONTEND=noninteractive
apt-get install -y curl gnupg ca-certificates || (apt-get update && apt-get install -y curl gnupg ca-certificates)
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
curl -fsSL --proto '{proto}' --tlsv1.2 -o "$TMP/key.asc" {q(url)}
mkdir -m700 "$TMP/gnupg"
FPR=$(gpg --homedir "$TMP/gnupg" --show-keys --with-colons "$TMP/key.asc" | awk -F: '$1=="fpr"{{print $10; exit}}')
if [ "$FPR" != "{fpr}" ]; then echo "KEY FINGERPRINT MISMATCH: $FPR - nothing was installed" >&2; exit 1; fi
echo "Key fingerprint OK: $FPR"
gpg --homedir "$TMP/gnupg" --dearmor < "$TMP/key.asc" > "$TMP/key.gpg"
install -D -m644 "$TMP/key.gpg" {q(keyring)}
cat > {q(listfile)} <<'EOF'
Types: deb
URIs: https://packages.microsoft.com/repos/code
Suites: stable
Components: main
Architectures: amd64,arm64,armhf
Signed-By: {keyring}
EOF
apt-get update
apt-get install -y code
"""
    return [{"root": True, "sh": sh}], {"fingerprint": fpr, "url": url, "key": keyring}

def vscode_remove_steps(pm, sources_dir="/etc/apt/sources.list.d", keyring=None, listfile=None):
    """Purge `code`, then remove Microsoft's source file for it (and the key when nothing else in apt's sources uses it):
    a system without VS Code should not keep checking Microsoft's repository."""
    if pm != "apt-get":
        return []
    q = shlex.quote
    keyring, listfile = keyring or VSCODE_KEYRING, listfile or VSCODE_LIST
    sh = f"""set -u
apt-get purge -y code
if ! dpkg -s code-insiders >/dev/null 2>&1; then
  rm -f {q(listfile)} {q(sources_dir)}/vscode.list
  if ! grep -rqs {q(os.path.basename(keyring))} {q(sources_dir)} /etc/apt/sources.list 2>/dev/null; then rm -f {q(keyring)}; fi
fi
apt-get update || true
"""
    return [{"root": True, "sh": sh}]

# ---- the user's own data of these programs: only ever offered, never removed silently ----


def _size(path):
    total = 0
    for dirpath, _dirs, files in os.walk(path):
        for f in files:
            try:
                total += os.lstat(os.path.join(dirpath, f)).st_size
            except OSError:
                pass
    return total


def data_paths(app_ids, home=None):
    """-> [(path, bytes)]: the folders / files of these programs that really exist in the home folder (nothing is touched)."""
    home = os.path.realpath(home or os.path.expanduser("~"))
    out, seen = [], set()
    for app_id in app_ids:
        flatpak_data = [f"~/.var/app/{FLATPAK_IDS[app_id]}"] if app_id in FLATPAK_IDS else []
        for p in DATA_DIRS.get(app_id, []) + flatpak_data:
            path = os.path.join(home, p[2:])
            if path in seen or not os.path.lexists(path):
                continue
            seen.add(path)
            out.append((path, os.lstat(path).st_size if os.path.isfile(path) or os.path.islink(path) else _size(path)))
    return out


def remove_data(paths, home=None):
    """Delete the given paths, but only those that lie inside the home folder (a symlink is removed itself, never followed).
    -> (removed, [(path, error)])"""
    home = os.path.realpath(home or os.path.expanduser("~"))
    done, failed = [], []
    for path in paths:
        parent = os.path.realpath(os.path.dirname(path))
        if not (parent == home or parent.startswith(home + os.sep)):      # inside the home folder only (so never the folder itself)
            failed.append((path, "outside the home folder - not touched"))
            continue
        try:
            if os.path.islink(path) or os.path.isfile(path):
                os.unlink(path)
            elif os.path.isdir(path):
                shutil.rmtree(path)
            else:
                continue
            done.append(path)
        except OSError as e:
            failed.append((path, str(e)))
    return done, failed


# ---- VirtualBox: Oracle's own apt repository (https://www.virtualbox.org/wiki/Linux_Downloads), key fingerprint checked ----
VBOX_PAGE = "https://www.virtualbox.org/wiki/Linux_Downloads"
VBOX_KEY_URL = "https://download.virtualbox.org/virtualbox/debian/oracle_vbox_2016.asc"   # www.virtualbox.org has answered "410 Gone"
VBOX_FPR = "B9F8D658297AF3EFC18D5CDFA2F683C52980AECF"            # "Oracle Corporation (VirtualBox archive signing key)"
VBOX_KEYRING = "/usr/share/keyrings/oracle-virtualbox-2016.gpg"
VBOX_LIST = "/etc/apt/sources.list.d/virtualbox.list"
VBOX_PACKAGE = "virtualbox-7.2"
VBOX_CODENAMES = ("resolute", "questing", "plucky", "noble", "jammy", "trixie", "bookworm", "bullseye")   # what Oracle publishes
VBOX_NOTES = ("Log out and in once: your user was added to the vboxusers group (needed for USB). With Secure Boot on, the "
              "kernel modules must be signed: the installer of the dkms package offers to enrol a key on the next reboot.")


def virtualbox_steps(pm, arch, proto="=https", keyring=None, listfile=None, fpr=None, url=None, codenames=None, osrelease="/etc/os-release"):
    """One administrator step: Oracle's key is downloaded, its fingerprint compared (abort on a mismatch, nothing written), the
    repository for THIS release (Linux Mint counts as its Ubuntu base) registered, then apt installs virtualbox-7.2 with dkms and
    kernel headers, and the user who asked is added to vboxusers. x86-64 Debian / Ubuntu / Mint only; elsewhere the page."""
    if pm != "apt-get" or arch not in X86:
        return [], {"manual": VBOX_PAGE}
    q = shlex.quote
    keyring, listfile, fpr, url = keyring or VBOX_KEYRING, listfile or VBOX_LIST, fpr or VBOX_FPR, url or VBOX_KEY_URL
    names = " ".join(codenames or VBOX_CODENAMES)
    sh = f"""set -eu
export DEBIAN_FRONTEND=noninteractive
. {q(osrelease)}
CN="${{UBUNTU_CODENAME:-${{VERSION_CODENAME:-}}}}"
case " {names} " in *" $CN "*) ;; *) echo "VirtualBox is not published for '$CN' ({names}) - see {VBOX_PAGE}" >&2; exit 1;; esac
apt-get install -y curl gnupg ca-certificates || (apt-get update && apt-get install -y curl gnupg ca-certificates)
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
curl -fsSL --proto '{proto}' --tlsv1.2 -o "$TMP/key.asc" {q(url)}
mkdir -m700 "$TMP/gnupg"
FPR=$(gpg --homedir "$TMP/gnupg" --show-keys --with-colons "$TMP/key.asc" | awk -F: '$1=="fpr"{{print $10; exit}}')
if [ "$FPR" != "{fpr}" ]; then echo "KEY FINGERPRINT MISMATCH: $FPR - nothing was installed" >&2; exit 1; fi
echo "Key fingerprint OK: $FPR"
gpg --homedir "$TMP/gnupg" --dearmor < "$TMP/key.asc" > "$TMP/key.gpg"
install -D -m644 "$TMP/key.gpg" {q(keyring)}
printf 'deb [arch=amd64 signed-by=%s] https://download.virtualbox.org/virtualbox/debian %s contrib\n' {q(keyring)} "$CN" > {q(listfile)}
apt-get update
apt-get install -y dkms "linux-headers-$(uname -r)" || echo "(kernel headers for $(uname -r) not installed: install them, then run: sudo dpkg-reconfigure {VBOX_PACKAGE})"
apt-get install -y {VBOX_PACKAGE}
if [ -n "${{PKEXEC_UID:-}}" ]; then
  U=$(getent passwd "$PKEXEC_UID" | cut -d: -f1)
  [ -n "$U" ] && usermod -aG vboxusers "$U" && echo "Added $U to the vboxusers group (log out and in once)."
fi
"""
    return [{"root": True, "sh": sh}], {"fingerprint": fpr, "url": url, "key": keyring, "package": VBOX_PACKAGE, "notes": VBOX_NOTES}


def virtualbox_remove_steps(pm, keyring=None, listfile=None):
    """Purge the package (it also stops running VMs' services), then drop the repository entry and key this installer added.
    Virtual machines and settings in your home folder are never touched here (the window asks about them separately)."""
    if pm != "apt-get":
        return []
    q = shlex.quote
    return [{"root": True, "sh": f"set -u\napt-get purge -y {VBOX_PACKAGE}\nrm -f {q(listfile or VBOX_LIST)} {q(keyring or VBOX_KEYRING)}\n"
                                 "apt-get update || true\n"}]


# ---- Filee (https://github.com/KnifeLemon/Filee, MIT): file converter, installed for the user by the project's own install.sh ----
# The release package (Linux x64 / ARM64 .tar.gz) is downloaded from GitHub, its SHA-256 is checked against the digest GitHub
# publishes for that exact file, and the package's own install.sh runs as the USER (no administrator password at all):
# files go to ~/.local/share/filee/application, the `filee` command to ~/.local/bin, a launcher to ~/.local/share/applications,
# and on GNOME a Shell extension (the "donut at the cursor" on Wayland). Filee updates itself afterwards.
FILEE_REPO = "KnifeLemon/Filee"
FILEE_API = f"https://api.github.com/repos/{FILEE_REPO}/releases/latest"
FILEE_PAGE = f"https://github.com/{FILEE_REPO}/releases/latest"
FILEE_NOTES = ("Hold Ctrl and drag files to open the donut of formats at the cursor (needs X11; on Wayland use the drop zone or the "
               "file manager's right-click menu). Command line: filee convert photo.heic --to jpg. Filee updates itself.")


def filee_release(fetch=fetch_json):
    """-> {'tag', 'version', 'assets': {name: {'url', 'size', 'sha256'}}} for Filee's latest GitHub release."""
    data = fetch(FILEE_API)
    return parse_release(data)


def filee_asset(release, arch):
    """The Linux package for this CPU (x64 / arm64) with a published SHA-256, or None."""
    kind = "x64" if arch in X86 else "arm64" if arch in ("arm64", "aarch64") else None
    if not kind:
        return None
    name = f"Filee-{release['version']}-linux-{kind}.tar.gz"
    a = release["assets"].get(name)
    return dict(a, name=name) if a and a["sha256"] else None


def filee_steps(release, arch, cache_dir=None):
    """-> (steps, info). Both steps run as the user. 1: download + SHA-256 gate. 2: unpack, check it is Filee, run its install.sh
    (--upgrade when an installation is already there), always remove the download and the unpacked copy afterwards."""
    asset = filee_asset(release, arch)
    if not asset:
        return [], {"manual": FILEE_PAGE, "version": release["version"]}
    d = os.path.expanduser(cache_dir or CACHE)
    q = shlex.quote
    tar, work = os.path.join(d, asset["name"]), os.path.join(d, "filee-unpacked")
    install = f"""set -eu
trap 'rm -rf {q(work)} {q(tar)}' EXIT
rm -rf {q(work)}
mkdir -p {q(work)}
tar -xzf {q(tar)} -C {q(work)}
PKG=$(ls -d {q(work)}/*/ | head -n 1)
[ -f "${{PKG}}install.sh" ] && [ -f "${{PKG}}Filee" ] && [ -f "${{PKG}}filee-cli" ] || {{ echo "the download does not look like Filee - nothing was installed" >&2; exit 1; }}
DATA="${{XDG_DATA_HOME:-$HOME/.local/share}}"
# the upgrade asks the running copy to quit (a .NET program): the invariant-culture switch keeps that working where ICU is missing
if [ -f "$DATA/filee/application/.filee-package" ]; then DOTNET_SYSTEM_GLOBALIZATION_INVARIANT=1 sh "${{PKG}}install.sh" --upgrade; else sh "${{PKG}}install.sh"; fi
"""
    steps = [{"root": False, "sh": download_script(asset, cache_dir)}, {"root": False, "sh": install}]
    return steps, {"version": release["version"], "file": asset["name"], "mb": round(asset["size"] / 1048576), "url": asset["url"],
                   "sha256": asset["sha256"], "source": "github.com/" + FILEE_REPO, "notes": FILEE_NOTES}


def filee_remove_steps():
    """The package's own uninstall.sh (as the user): removes the application, the `filee` link, the launcher and the GNOME extension;
    settings and results are kept (the window asks about personal data separately). If that script fails (its cleanup stops on
    a missing Thunar 'send to' folder), the same four things are removed here, each only when it carries Filee's own marker."""
    sh = """set -u
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
APP="$DATA/filee/application"
if [ ! -x "$APP/uninstall.sh" ]; then echo "Filee is not installed."; exit 0; fi
if DOTNET_SYSTEM_GLOBALIZATION_INVARIANT=1 sh "$APP/uninstall.sh"; then exit 0; fi
echo "Filee's own uninstaller stopped; removing what it installed (only items carrying Filee's marker)." >&2
[ -f "$APP/.filee-package" ] && [ "$(tr -d '\r\n' < "$APP/.filee-package")" = "com.filee.app" ] || { echo "not a Filee installation - left alone" >&2; exit 1; }
EXT="$DATA/gnome-shell/extensions/filee-donut@filee.sh"
if [ -f "$EXT/.filee-package" ] && [ "$(tr -d '\r\n' < "$EXT/.filee-package")" = "com.filee.app" ]; then
  command -v gnome-extensions >/dev/null 2>&1 && gnome-extensions disable filee-donut@filee.sh >/dev/null 2>&1
  rm -rf -- "$EXT"
fi
[ -L "$HOME/.local/bin/filee" ] && [ "$(readlink "$HOME/.local/bin/filee")" = "$APP/filee-cli" ] && rm -- "$HOME/.local/bin/filee"
DESK="$DATA/applications/com.filee.app.desktop"
[ -f "$DESK" ] && grep -q '^X-Filee-Managed=true$' "$DESK" && rm -- "$DESK"
rm -rf -- "$APP"
echo "Filee was removed. Your settings and conversion results were kept."
"""
    return [{"root": False, "sh": sh}]


def filee_installed(data_home=None):
    """True when Filee's own install marker is in place."""
    data = data_home or os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return os.path.isfile(os.path.join(data, "filee", "application", ".filee-package"))


# ---- Ventoy (https://github.com/ventoy/Ventoy, GPL-3.0): makes a USB stick bootable with many ISO files ----
# The project ships one Linux tarball (x86_64, aarch64 ...) with its own GUI. It is unpacked for the user into
# ~/.local/share/ventoy (no administrator password); the program asks for it itself (pkexec) when it writes to a stick.
# A marker file records that THIS installer put it there, so removal and upgrade never touch anything else.
VENTOY_REPO = "ventoy/Ventoy"
VENTOY_API = f"https://api.github.com/repos/{VENTOY_REPO}/releases/latest"
VENTOY_PAGE = "https://www.ventoy.net/en/download.html"
VENTOY_MARKER = ".linux-scripts-ventoy"
VENTOY_NOTES = ("Start it from the applications menu (Ventoy) or with the command: ventoy. Installing Ventoy on a stick ERASES the whole stick "
                "(its own window warns you and asks for the administrator password); after that you just copy ISO files onto the stick. "
                "It needs GTK 3 or Qt 5 (present on most desktops).")


def ventoy_release(fetch=fetch_json):
    """-> {'tag', 'version', 'assets'} for Ventoy's latest GitHub release."""
    data = fetch(VENTOY_API)
    return parse_release(data)


def ventoy_asset(release, arch):
    """The Linux tarball with a published SHA-256 (one file for all CPUs; its GUI exists for x86_64 and aarch64), or None."""
    if arch not in (*X86, *ARM):
        return None
    name = f"ventoy-{release['version']}-linux.tar.gz"
    a = release["assets"].get(name)
    return dict(a, name=name) if a and a["sha256"] else None


def ventoy_dir(data_home=None):
    return os.path.join(data_home or os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "ventoy")


def ventoy_steps(release, arch, cache_dir=None):
    """-> (steps, info); both steps run as the user. 1: download + SHA-256 gate. 2: unpack, check it is Ventoy, replace the old
    copy, write the marker, the `ventoy` command and the menu launcher; the download and the unpacked copy are always removed."""
    asset = ventoy_asset(release, arch)
    if not asset:
        return [], {"manual": VENTOY_PAGE, "version": release["version"]}
    d = os.path.expanduser(cache_dir or CACHE)
    q = shlex.quote
    tar, work = os.path.join(d, asset["name"]), os.path.join(d, "ventoy-unpacked")
    install = f"""set -eu
trap 'rm -rf {q(work)} {q(tar)}' EXIT
rm -rf {q(work)}
mkdir -p {q(work)}
tar -xzf {q(tar)} -C {q(work)}
PKG=$(ls -d {q(work)}/*/ | head -n 1)
[ -f "${{PKG}}Ventoy2Disk.sh" ] && [ -f "${{PKG}}ventoy/version" ] && [ -d "${{PKG}}tool" ] || {{ echo "the download does not look like Ventoy - nothing was installed" >&2; exit 1; }}
DATA="${{XDG_DATA_HOME:-$HOME/.local/share}}"
APP="$DATA/ventoy"
mkdir -p "$DATA"
if [ -e "$APP" ] && [ ! -f "$APP/{VENTOY_MARKER}" ]; then echo "$APP exists and was not installed by this installer - left alone" >&2; exit 1; fi
rm -rf "$APP.new"
mv "${{PKG%/}}" "$APP.new"
printf 'ventoy\\n' > "$APP.new/{VENTOY_MARKER}"
rm -rf "$APP"
mv "$APP.new" "$APP"
mkdir -p "$HOME/.local/bin" "$DATA/applications"
BIN="$HOME/.local/bin/ventoy"
if [ -e "$BIN" ] && ! grep -q '^# linux-scripts ventoy launcher$' "$BIN" 2>/dev/null; then echo "$BIN exists and is not ours - left alone" >&2; else
cat > "$BIN" <<EOF
#!/bin/sh
# linux-scripts ventoy launcher
cd "$APP" || exit 1
exec ./VentoyGUI.\\$(uname -m) "\\$@"
EOF
chmod 755 "$BIN"
fi
cat > "$DATA/applications/ventoy.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Ventoy
Comment=Make a USB stick bootable with many ISO files
Exec=$HOME/.local/bin/ventoy
Icon=$APP/WebUI/static/img/VentoyLogo.png
Terminal=false
Categories=System;Utility;
X-Linux-Scripts-Managed=true
EOF
echo "Ventoy installed: $APP"
"""
    steps = [{"root": False, "sh": download_script(asset, cache_dir)}, {"root": False, "sh": install}]
    return steps, {"version": release["version"], "file": asset["name"], "mb": round(asset["size"] / 1048576), "url": asset["url"],
                   "sha256": asset["sha256"], "source": "github.com/" + VENTOY_REPO, "notes": VENTOY_NOTES}


def ventoy_remove_steps():
    """Remove the application folder, the command and the launcher - each only when it carries this installer's marker."""
    sh = f"""set -u
DATA="${{XDG_DATA_HOME:-$HOME/.local/share}}"
APP="$DATA/ventoy"
if [ -f "$APP/{VENTOY_MARKER}" ]; then rm -rf -- "$APP"; else echo "Ventoy was not installed by this installer - folder left alone" >&2; fi
BIN="$HOME/.local/bin/ventoy"
[ -f "$BIN" ] && grep -q '^# linux-scripts ventoy launcher$' "$BIN" && rm -- "$BIN"
DESK="$DATA/applications/ventoy.desktop"
[ -f "$DESK" ] && grep -q '^X-Linux-Scripts-Managed=true$' "$DESK" && rm -- "$DESK"
echo "Ventoy was removed."
exit 0
"""
    return [{"root": False, "sh": sh}]


def ventoy_installed(data_home=None):
    return os.path.isfile(os.path.join(ventoy_dir(data_home), VENTOY_MARKER))


def ventoy_version(data_home=None):
    """The installed version from its own ventoy/version file, or None."""
    if not ventoy_installed(data_home):
        return None
    try:
        with open(os.path.join(ventoy_dir(data_home), "ventoy", "version"), encoding="utf-8") as f:
            return f.read().strip() or None
    except OSError:
        return None


# ---- Android Studio (https://developer.android.com/studio): Google's IDE for Android apps ----
# Google publishes ONE Linux tarball (x86-64 only) on its download page, with the SHA-256 printed next to it. The page is read
# (only the Linux row: link on Google's download host, version, size, SHA-256), the tarball is downloaded and checked, then
# unpacked for the user into ~/.local/share/android-studio (no administrator password; Studio updates itself there). A marker
# file records that THIS installer put it there, so removal and upgrade never touch an Android Studio installed another way.
ASTUDIO_PAGE = "https://developer.android.com/studio"
ASTUDIO_INSTALL_PAGE = "https://developer.android.com/studio/install#linux"
ASTUDIO_TERMS = "https://developer.android.com/studio/terms"
ASTUDIO_MARKER = ".linux-scripts-android-studio"
ASTUDIO_MIN_FREE_GB = 8                       # the docs' minimum for Studio (download + unpacked IDE + the first SDK)
ASTUDIO_PAGE_MAX = 4 << 20
ASTUDIO_LINK_RE = re.compile(r'https://(?:edgedl\.me\.gvt1\.com|dl\.google\.com|redirector\.gvt1\.com)(?:/edgedl)?'
                             r'/android/studio/ide-zips/(\d+(?:\.\d+){2,4})/(android-studio-[a-z0-9.-]+-linux\.tar\.gz)')
ASTUDIO_NOTES = ("Start it from the applications menu (Android Studio) or with the command: android-studio. The first start runs Google's "
                 "Setup Wizard, which downloads the Android SDK (several GB) into ~/Android/Sdk. Studio updates itself (Help > Check for Updates). "
                 "The emulator needs CPU virtualization (VT-x / AMD-V) switched on in the BIOS.")
ASTUDIO_KVM_NOTE = ("This computer's /dev/kvm is not usable by you, so the emulator would be very slow or not start. Switch on "
                    "virtualization in the BIOS; then, if it still is not usable: sudo usermod -aG kvm $USER and log out and in.")


def fetch_page(url, limit, timeout=30, opener=urllib.request.urlopen):
    """A web page as text, refusing anything bigger than limit bytes."""
    req = urllib.request.Request(url, headers={"User-Agent": "linux-scripts-installer"})
    with opener(req, timeout=timeout) as r:
        data = r.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f"{url}: page larger than {limit} bytes")
    return data.decode("utf-8", "replace")


def astudio_parse(page):
    """Google's download page -> {'title', 'version', 'name', 'url', 'sha256', 'size'} for the Linux tarball. Raises ValueError when
    the Linux row is not there exactly as expected (no link on Google's host, or no SHA-256 printed for that file): nothing to install."""
    tag = re.search(r'<a\b[^>]*data-category="studio_linux_bundle_download"[^>]*>', page)
    links = {m.group(0) for m in ASTUDIO_LINK_RE.finditer(tag.group(0) if tag else page)}
    if len(links) != 1:
        raise ValueError("the Linux download link was not found on the Android Studio page" if not links else
                         "the Android Studio page offers more than one Linux download: " + ", ".join(sorted(links)))
    url = links.pop()
    m = ASTUDIO_LINK_RE.fullmatch(url)
    version, name = m.group(1), m.group(2)
    text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", page))
    rows = set(re.findall(re.escape(name) + r" (\d+(?:\.\d+)?) ?(GB|MB) ([0-9a-f]{64})\b", text))
    if len(rows) != 1:
        raise ValueError(f"no single SHA-256 is printed for {name} on the Android Studio page")
    num, unit, sha = rows.pop()
    t = re.search(r"Download (Android Studio [^<>]{2,80}?) for Linux", text)
    return {"title": t.group(1).strip() if t else "Android Studio " + version, "version": version, "name": name, "url": url,
            "sha256": sha, "size": int(float(num) * (10 ** 9 if unit == "GB" else 10 ** 6))}   # the page uses decimal units


def astudio_release(fetch=None):
    return astudio_parse((fetch or (lambda url: fetch_page(url, ASTUDIO_PAGE_MAX)))(ASTUDIO_PAGE))


def astudio_dir(data_home=None):
    return os.path.join(data_home or os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "android-studio")


def astudio_kvm(path="/dev/kvm"):
    return os.path.exists(path) and os.access(path, os.R_OK | os.W_OK)


def astudio_steps(release, arch, cache_dir=None, kvm=None):
    """-> (steps, info); every step runs as the user. 1: free-space check. 2: download + SHA-256 gate. 3: unpack, check it is
    Android Studio, replace an older copy of OURS, write the marker, the `android-studio` command and the menu launcher."""
    if arch not in X86:
        return [], {"manual": ASTUDIO_INSTALL_PAGE, "version": release["version"]}
    d = os.path.expanduser(cache_dir or CACHE)
    q = shlex.quote
    tar, work = os.path.join(d, release["name"]), os.path.join(d, "android-studio-unpacked")
    space = f"""set -eu
DATA="${{XDG_DATA_HOME:-$HOME/.local/share}}"
mkdir -p {q(d)} "$DATA"
need={ASTUDIO_MIN_FREE_GB}
for dir in {q(d)} "$DATA"; do
  set -- $(df -Pk "$dir" | tail -n 1)
  free=$(( $4 / 1048576 ))
  [ "$free" -ge "$need" ] || {{ echo "only ${{free}} GB free where $dir is - Android Studio needs about $need GB (download, the program, the first SDK). Free some space and try again." >&2; exit 1; }}
done
echo "free space OK"
"""
    install = f"""set -eu
trap 'rm -rf {q(work)} {q(tar)}' EXIT
rm -rf {q(work)}
mkdir -p {q(work)}
tar -xzf {q(tar)} --no-same-owner -C {q(work)}
PKG={q(work)}/android-studio
[ -f "$PKG/product-info.json" ] && {{ [ -x "$PKG/bin/studio" ] || [ -x "$PKG/bin/studio.sh" ]; }} || {{ echo "the download does not look like Android Studio - nothing was installed" >&2; exit 1; }}
DATA="${{XDG_DATA_HOME:-$HOME/.local/share}}"
APP="$DATA/android-studio"
if [ -e "$APP" ] && [ ! -f "$APP/{ASTUDIO_MARKER}" ]; then echo "$APP exists and was not installed by this installer - left alone" >&2; exit 1; fi
mkdir -p "$DATA"
rm -rf "$APP.new"
mv "$PKG" "$APP.new"
printf '%s\\n%s\\n' {q(release['version'])} {q(release.get('title', ''))} > "$APP.new/{ASTUDIO_MARKER}"
rm -rf "$APP"
mv "$APP.new" "$APP"
mkdir -p "$HOME/.local/bin" "$DATA/applications"
BIN="$HOME/.local/bin/android-studio"
if [ -e "$BIN" ] && ! grep -q '^# linux-scripts android-studio launcher$' "$BIN" 2>/dev/null; then echo "$BIN exists and is not ours - left alone" >&2; else
cat > "$BIN" <<EOF
#!/bin/sh
# linux-scripts android-studio launcher
if [ -x "$APP/bin/studio" ]; then exec "$APP/bin/studio" "\\$@"; fi
exec "$APP/bin/studio.sh" "\\$@"
EOF
chmod 755 "$BIN"
fi
ICON="$APP/bin/studio.svg"
[ -f "$ICON" ] || ICON="$APP/bin/studio.png"
cat > "$DATA/applications/android-studio.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Android Studio
Comment=Build apps for Android
Exec=$HOME/.local/bin/android-studio %f
Icon=$ICON
Terminal=false
Categories=Development;IDE;
StartupWMClass=jetbrains-studio
X-Linux-Scripts-Managed=true
EOF
echo "Android Studio installed: $APP"
"""
    steps = [{"root": False, "sh": space}, {"root": False, "sh": download_script(release, cache_dir)}, {"root": False, "sh": install}]
    kvm = astudio_kvm() if kvm is None else kvm
    return steps, {"version": release["version"], "title": release.get("title", ""), "file": release["name"],
                   "mb": round(release["size"] / 1048576), "url": release["url"], "sha256": release["sha256"],
                   "source": "developer.android.com/studio (" + release["url"].split("/")[2] + ")", "min_gb": ASTUDIO_MIN_FREE_GB,
                   "terms": ASTUDIO_TERMS, "kvm": kvm, "notes": ASTUDIO_NOTES + ("" if kvm else "\n\n" + ASTUDIO_KVM_NOTE)}


def astudio_remove_steps():
    """Remove the program folder, the command and the launcher - each only when it carries this installer's marker. The SDK
    (~/Android), emulators (~/.android) and settings are personal data: the window asks about them separately."""
    sh = f"""set -u
DATA="${{XDG_DATA_HOME:-$HOME/.local/share}}"
APP="$DATA/android-studio"
if [ -f "$APP/{ASTUDIO_MARKER}" ]; then rm -rf -- "$APP"; else echo "Android Studio was not installed by this installer - folder left alone" >&2; fi
BIN="$HOME/.local/bin/android-studio"
[ -f "$BIN" ] && grep -q '^# linux-scripts android-studio launcher$' "$BIN" && rm -- "$BIN"
DESK="$DATA/applications/android-studio.desktop"
[ -f "$DESK" ] && grep -q '^X-Linux-Scripts-Managed=true$' "$DESK" && rm -- "$DESK"
echo "Android Studio was removed. The Android SDK (~/Android) and your projects were kept."
exit 0
"""
    return [{"root": False, "sh": sh}]


# ---- Tern (https://stencil.so/tern, MIT): a terminal with the workspace wired in, by Stencil Labs ----
# There is no GitHub release: the builds come from the publisher's build service, and what makes them trustworthy is the
# release's MANIFEST, signed with a key the program itself pins (copied below from its own install.sh; a rotation adds a key
# there). The signature is checked with `openssl`, the manifest names the SHA-256 and size of each file, and the archive is
# downloaded only to be checked against those - the service's own answer is not trusted for the checksum. Installed for the user in
# ~/.local/share/tern/build (the folder Tern itself updates), the `tern` command linked in ~/.local/bin. Tern updates itself.
TERN_PAGE = "https://stencil.so/tern"
TERN_BUILD_URL = "https://build.stencil.so"
TERN_FLOOR = "0.9.60"                          # the oldest release a fresh install accepts (the publisher's own installer says the same)
TERN_KEYS = [
    """-----BEGIN PUBLIC KEY-----
MIIBojANBgkqhkiG9w0BAQEFAAOCAY8AMIIBigKCAYEA2TicY6aI2WCeyXRkWzQi
GpiMU4R7kFR0bF2oj1zlZaG8zlftHHxmlAuJix+AUsalrkBKrJhmsjI3nr1c9aWb
vVhDJsiSh7z9u3BEoiGjgqFOp9XwkcCjKeG8MkkoMlWXLEsAk0XqeI3U+7j1CU+0
nKabtTHUM1yF/gh2MAOW1p/4Gi1JH+GaB+RR6u0WfxRDxvdNNlgeZ6GW/xGDn/9N
eEzFcf6ZH40E4NYrlxDsQrxJvX3Q6pwA47MH1k0cbzOMWp5JK/UC6wDDPtZoCgkS
KM3+qMdfOJS5J0CoALTRm4caW5iecqPB/CA+aTY+MM9iRGvcWbWndcUZnMr9Ux+1
K94E5/tVkTnCsPUwaYHEpB2tsXjfqLldV4XTeEzI1RXt0xf7cgdmDOyvze49ub6Q
DpC9u9oPwOa+sAeydeYpBuFPC9PL53xMtmrsfYCTo0OgJJaDdNxM1tLPf4BPxGoQ
c6riTAkyoC9llu8ohDNiAp5oZsvM+cAk/3QK/ZsLUD97AgMBAAE=
-----END PUBLIC KEY-----""",
]
TERN_MIN_FREE_MB = 1024
TERN_NOTES = ("Start it from the applications menu (Tern) or with the command: tern. Tern updates itself, so this installer does "
              "not offer updates for it. Browser blocks need a web engine (optional): WPE WebKit 2.0 or WebKitGTK 4.1 from your "
              "distribution. Quit Tern before installing over it. Its settings and sessions are kept when it is removed.")


def fetch_bytes(url, limit, timeout=30, opener=urllib.request.urlopen):
    """What a URL serves, refusing anything bigger than limit bytes."""
    req = urllib.request.Request(url, headers={"User-Agent": "linux-scripts-installer"})
    with opener(req, timeout=timeout) as r:
        data = r.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f"{url}: more than {limit} bytes")
    return data


def tern_is_musl():
    if os.path.exists("/etc/alpine-release"):
        return True
    try:
        out = subprocess.run(["ldd", "--version"], capture_output=True, text=True, timeout=5)
        return "musl" in (out.stdout + out.stderr).lower()
    except (OSError, subprocess.SubprocessError):
        return False


def tern_target(arch, musl=None):
    """The build service's name for this computer ('linux-x86_64', 'linux-musl-arm64' ...), None when there is no build."""
    cpu = {"amd64": "x86_64", "x86_64": "x86_64", "arm64": "arm64", "aarch64": "arm64"}.get(arch)
    if cpu is None:
        return None
    return ("linux-musl-" if (tern_is_musl() if musl is None else musl) else "linux-") + cpu


def tern_glibc_ok():
    """The glibc build needs glibc 2.28 (True when this is not glibc or it cannot be told)."""
    try:
        name, _, version = os.confstr("CS_GNU_LIBC_VERSION").partition(" ")
    except (OSError, ValueError, AttributeError):
        return True
    return name != "glibc" or version_key(version) >= (2, 28)


def tern_verify(manifest, signature, run=subprocess.run, keys=None):
    """True when one of the pinned keys signed this manifest (openssl dgst, an argument list; nothing else is believed)."""
    if len(manifest) > 65536 or not 0 < len(signature) <= 1024:
        return False
    with tempfile.TemporaryDirectory(prefix="tern-verify-") as d:
        for name, data in (("message", b"stencil.build-manifest.v1\n" + manifest), ("signature", signature)):
            with open(os.path.join(d, name), "wb") as f:
                f.write(data)
        for i, pem in enumerate(TERN_KEYS if keys is None else keys):
            key = os.path.join(d, f"key{i}.pem")
            with open(key, "w", encoding="ascii") as f:
                f.write(pem + "\n")
            try:
                r = run(["openssl", "dgst", "-sha256", "-verify", key, "-signature", os.path.join(d, "signature"),
                         os.path.join(d, "message")], capture_output=True, timeout=30)
            except OSError as exc:
                raise ValueError("openssl is needed to check Tern's signature (package openssl)") from exc
            if r.returncode == 0:
                return True
    return False


def tern_manifest_file(text, version, target, name):
    """(sha256, size) the signed manifest lists for this file. ValueError when it is not exactly one file of this release."""
    one, sha, size = {}, None, None
    for line in text.split("\n"):
        parts = line.split(" ")
        if parts[0] in ("product", "version", "channel", "source"):
            if parts[0] in one:
                raise ValueError(f"the manifest names {parts[0]} twice")
            one[parts[0]] = parts[1] if len(parts) > 1 else ""
        elif parts[0] == "file" and len(parts) == 5 and parts[3] == target and parts[4] == name:
            if sha is not None:
                raise ValueError(f"the manifest lists {name} twice")
            sha, size = parts[1], parts[2]
    if one.get("product") != "tern" or one.get("version") != version or one.get("channel") != "stable":
        raise ValueError("the manifest is not for the stable release of Tern " + version)
    if not (sha and re.fullmatch(r"[0-9a-f]{64}", sha) and size and re.fullmatch(r"[0-9]+", size)):
        raise ValueError(f"the signed manifest does not list {name}")
    return sha, int(size)


def tern_release(fetch=None, run=subprocess.run, arch=None, keys=None, musl=None):
    """The newest stable Tern for this computer -> {'title', 'version', 'name', 'url', 'sha256', 'size', 'target'}.
    Raises ValueError unless the manifest's signature is good and agrees with what the build service answered."""
    fetch = fetch or fetch_bytes
    target = tern_target(arch or platform.machine(), musl)
    if not target:
        raise ValueError("Tern has no Linux build for this processor")
    answer = json.loads(fetch(f"{TERN_BUILD_URL}/api/products/tern/latest/{target}?channel=stable", 1 << 20))
    version, name, url = str(answer["build"]["version"]), str(answer["file"]["name"]), str(answer["download"])
    if not re.fullmatch(r"\d+\.\d+\.\d+(-[0-9A-Za-z.-]+)?", version):
        raise ValueError("unexpected version from the build service: " + version[:40])
    if name != f"Tern-{version}-{target}.tar.gz" or not re.fullmatch(r"https://[^\s'\"\\]+", url):
        raise ValueError("unexpected answer from the build service")
    if version_key(version) < version_key(TERN_FLOOR):
        raise ValueError(f"the build service answered {version}, older than this installer accepts ({TERN_FLOOR})")
    base = f"{TERN_BUILD_URL}/web/tern/{version}/tern-build-manifest.txt"
    manifest, signature = fetch(base, 65536), fetch(base + ".sig", 1024)
    if not tern_verify(manifest, signature, run, keys):
        raise ValueError(f"Tern {version} has no valid release signature - refusing it")
    sha, size = tern_manifest_file(manifest.decode("utf-8", "replace"), version, target, name)
    return {"title": "Tern " + version, "version": version, "name": name, "url": url, "sha256": sha, "size": size, "target": target}


def tern_dir(data_home=None):
    return os.path.join(data_home or os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "tern", "build")


def tern_steps(release, arch, cache_dir=None):
    """-> (steps, info); every step runs as the user. 1: free-space check. 2: download, stopped at the signed size, SHA-256 gate.
    3: unpack, check it is Tern and that it starts here, replace the installed entries the way Tern's own updater does
    (the old one aside, the new one renamed in), link `tern`, let Tern add itself to the applications menu."""
    target = release.get("target") or tern_target(arch)
    if not target or (not target.startswith("linux-musl-") and not tern_glibc_ok()):
        return [], {"manual": TERN_PAGE, "version": release["version"]}
    d = os.path.expanduser(cache_dir or CACHE)
    q = shlex.quote
    tar, work = os.path.join(d, release["name"]), os.path.join(d, "tern-unpacked")
    need = max(TERN_MIN_FREE_MB, 3 * release["size"] // 1048576)
    space = f"""set -eu
DATA="${{XDG_DATA_HOME:-$HOME/.local/share}}"
mkdir -p {q(d)} "$DATA"
need={need}
for dir in {q(d)} "$DATA"; do
  set -- $(df -Pk "$dir" | tail -n 1)
  free=$(( $4 / 1024 ))
  [ "$free" -ge "$need" ] || {{ echo "only ${{free}} MB free where $dir is - Tern needs about $need MB. Free some space and try again." >&2; exit 1; }}
done
echo "free space OK"
"""
    install = f"""set -eu
trap 'rm -rf {q(work)} {q(tar)}' EXIT
DATA="${{XDG_DATA_HOME:-$HOME/.local/share}}"
DIR="$DATA/tern/build"
BIN="$HOME/.local/bin"
if [ -d "$DIR" ] && [ ! -x "$DIR/tern" ] && [ -n "$(ls -A "$DIR")" ]; then echo "$DIR holds files but no Tern - left alone" >&2; exit 1; fi
rm -rf {q(work)}
mkdir -p {q(work)}
tar -xzf {q(tar)} --no-same-owner -C {q(work)}
NEW={q(work)}/tern
[ -x "$NEW/tern" ] || {{ echo "the download does not hold tern/tern - nothing was installed" >&2; exit 1; }}
"$NEW/tern" --version >/dev/null 2>&1 || {{ echo "Tern was downloaded but cannot start here:" >&2; "$NEW/tern" --version 2>&1 | head -n 5 >&2; exit 1; }}
mkdir -p "$DIR"
STAMP=$(date +%s)
for entry in "$NEW"/*; do
  name="${{entry##*/}}"
  aside=""
  if [ -e "$DIR/$name" ] || [ -L "$DIR/$name" ]; then aside="$DIR/.$name.old-$STAMP"; mv "$DIR/$name" "$aside"; fi
  if ! mv "$entry" "$DIR/$name"; then
    [ -z "$aside" ] || mv "$aside" "$DIR/$name"
    echo "could not move $name into $DIR" >&2; exit 1
  fi
  [ -z "$aside" ] || rm -rf "$aside"
done
mkdir -p "$BIN"
if [ -L "$BIN/tern" ] || [ ! -e "$BIN/tern" ]; then ln -sfn "$DIR/tern" "$BIN/tern"; else echo "$BIN/tern exists and is not a link - left alone" >&2; fi
"$DIR/tern" register >/dev/null 2>&1 || echo "Tern could not be added to the applications menu now; it does that at its first start" >&2
echo "Tern installed: $DIR"
"""
    steps = [{"root": False, "sh": space}, {"root": False, "sh": download_script(release, cache_dir, limit=True)},
             {"root": False, "sh": install}]
    return steps, {"version": release["version"], "title": release["title"], "file": release["name"],
                   "mb": round(release["size"] / 1048576), "url": release["url"], "sha256": release["sha256"],
                   "source": "stencil.so/tern (signed manifest, " + release["url"].split("/")[2] + ")", "min_mb": need, "notes": TERN_NOTES}


def tern_remove_steps():
    """Remove Tern's program folder and the `tern` link that points into it (Tern's own `unregister` takes back its menu entry).
    Settings, sessions and logs (~/.local/state/tern ...) are personal data: the window asks about them separately."""
    sh = """set -u
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
DIR="$DATA/tern/build"
BIN="$HOME/.local/bin"
if [ -x "$DIR/tern" ]; then
  "$DIR/tern" unregister >/dev/null 2>&1 || echo "Tern's menu entry could not be removed; delete $DATA/applications/so.stencil.tern*.desktop by hand" >&2
  if [ -L "$BIN/tern" ]; then case "$(readlink "$BIN/tern")" in "$DIR"/*) rm -- "$BIN/tern" ;; esac; fi
  rm -rf -- "$DIR"
  rmdir "$DATA/tern" 2>/dev/null || true
  echo "Tern was removed. Its settings and sessions were kept."
else
  echo "Tern is not installed in $DIR - nothing was removed" >&2
fi
exit 0
"""
    return [{"root": False, "sh": sh}]


def tern_installed(data_home=None):
    return os.access(os.path.join(tern_dir(data_home), "tern"), os.X_OK)


def tern_version(data_home=None):
    """What `tern --version` says ('' when it does not answer in time), None when Tern is not installed here."""
    exe = os.path.join(tern_dir(data_home), "tern")
    if not os.access(exe, os.X_OK):
        return None
    try:
        out = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    m = re.search(r"\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?", out.stdout + out.stderr)
    return m.group(0) if m else None


# ---- Raven (https://github.com/mirkobrombin/raven, GPL-3.0-or-later): runs Windows programs on Linux, without Wine ----
# Experimental software. The project publishes a binary archive (x86_64) as the pre-release tagged "nightly"; GitHub shows no digest for it, so the
# SHA-256 comes from the SHA256SUMS file of the SAME release (it catches a damaged or swapped file, not a compromised release: said so in the window).
# Installed for the user in ~/.local/share/raven-runtime (NOT ~/.local/share/raven: the project's examples keep Windows prefixes there, and
# an upgrade or removal must never touch them), with a `raven` command in ~/.local/bin.
RAVEN_REPO = "mirkobrombin/raven"
RAVEN_API = f"https://api.github.com/repos/{RAVEN_REPO}/releases/tags/nightly"
RAVEN_PAGE = "https://useraven.org"
RAVEN_ASSET, RAVEN_SUMS = "raven-nightly-linux-x86_64.tar.gz", "SHA256SUMS"
RAVEN_URL_PREFIX = f"https://github.com/{RAVEN_REPO}/releases/download/"
RAVEN_MARKER = ".linux-scripts-raven"
RAVEN_LIBS = ("libz.so.1", "libfreetype.so.6", "libvulkan.so.1", "libEGL.so.1", "libGLU.so.1", "libGL.so.1", "libwayland-egl.so.1", "libpixman-1.so.0",
              "libxcb.so.1", "libxcb-xkb.so.1", "libxcb-xfixes.so.0", "libxcb-xinput.so.0", "libxkbcommon-x11.so.0", "libxkbcommon.so.0", "libwayland-client.so.0")
RAVEN_DEB = ("zlib1g libfreetype6 libvulkan1 libegl1 libglu1-mesa libgl1 libwayland-egl1 libpixman-1-0 libxcb1 libxcb-xkb1 libxcb-xfixes0 "
             "libxcb-xinput0 libxkbcommon-x11-0 libxkbcommon0 libwayland-client0")
RAVEN_NOTES = ("Experimental: the project's own words are that complete Windows process initialisation is not finished yet. Use it like this: "
               "RAVEN_PREFIX=~/.local/share/raven/my-app raven --run-process --execution=native --desktop=wayland setup.exe  (see useraven.org). "
               "Keep your Windows prefixes in ~/.local/share/raven/<name>: the installer never touches that folder.")


def fetch_small_text(url, limit=65536, timeout=20, opener=urllib.request.urlopen):
    """A small text file over HTTPS from the project's own release downloads (anything else is refused)."""
    if not url.startswith(RAVEN_URL_PREFIX):
        raise ValueError("unexpected download address")
    req = urllib.request.Request(url, headers={"User-Agent": "linux-scripts-installer"})
    with opener(req, timeout=timeout) as r:
        return r.read(limit + 1)[:limit].decode("utf-8", "replace")


def raven_release(fetch=fetch_json, fetch_text=fetch_small_text):
    """-> {'tag', 'name', 'revision', 'version', 'assets', 'sums': {file name: sha256}} for the project's 'nightly' release."""
    data = fetch(RAVEN_API)
    rel = parse_release(data)
    sums = {}
    a = rel["assets"].get(RAVEN_SUMS)
    if a:
        for line in fetch_text(a["url"]).splitlines():
            parts = line.split()
            if len(parts) == 2 and re.fullmatch(r"[0-9a-f]{64}", parts[0]):
                sums[parts[1].lstrip("./").lstrip("*")] = parts[0]
    m = re.search(r"\b([0-9a-f]{7,40})\b", data.get("name") or "")
    rel.update(sums=sums, name=data.get("name") or "", revision=m.group(1) if m else "")
    rel["version"] = rel["revision"][:7] or rel["tag"]
    return rel


def raven_asset(release, arch):
    """The x86_64 archive with a SHA-256 from SHA256SUMS (and, if GitHub ever shows one, equal to it), or None."""
    if arch not in X86:
        return None
    a = release["assets"].get(RAVEN_ASSET)
    want = release.get("sums", {}).get(RAVEN_ASSET)
    if not a or not want or not a["url"].startswith(RAVEN_URL_PREFIX):
        return None
    if a["sha256"] and a["sha256"] != want:
        return None                                              # two sources that disagree: install nothing
    return dict(a, name=RAVEN_ASSET, sha256=want)


def raven_dir(data_home=None):
    return os.path.join(data_home or os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "raven-runtime")


def raven_steps(release, arch, cache_dir=None):
    """-> (steps, info); both run as the user. 1: download + SHA-256 gate. 2: list the archive and refuse links / absolute / '..' names, unpack,
    check it is Raven, replace the old copy (only one this installer made), write the marker and the `raven` command; the download and the
    unpacked copy are always removed."""
    asset = raven_asset(release, arch)
    if not asset:
        return [], {"manual": RAVEN_PAGE, "version": release.get("version", "")}
    d = os.path.expanduser(cache_dir or CACHE)
    q = shlex.quote
    tar, work = os.path.join(d, asset["name"]), os.path.join(d, "raven-unpacked")
    install = f"""set -eu
trap 'rm -rf {q(work)} {q(tar)}' EXIT
tar -tzf {q(tar)} > {q(work)}.names 2>/dev/null || {{ echo "the download is not a valid archive" >&2; exit 1; }}
trap 'rm -rf {q(work)} {q(tar)} {q(work)}.names' EXIT
if grep -Eq '^/|(^|/)\\.\\.(/|$)' {q(work)}.names; then echo "the archive has unsafe file names - nothing was installed" >&2; exit 1; fi
if tar -tvzf {q(tar)} 2>/dev/null | grep -Eq '^[lh]| -> | link to '; then echo "the archive contains links - nothing was installed" >&2; exit 1; fi
rm -rf {q(work)}
mkdir -p {q(work)}
tar -xzf {q(tar)} -C {q(work)}
[ -x {q(work)}/runtime/raven ] && [ -x {q(work)}/runtime/raven-runtime ] || {{ echo "the download does not look like Raven - nothing was installed" >&2; exit 1; }}
DATA="${{XDG_DATA_HOME:-$HOME/.local/share}}"
APP="$DATA/raven-runtime"
mkdir -p "$DATA"
if [ -e "$APP" ] && [ ! -f "$APP/{RAVEN_MARKER}" ]; then echo "$APP exists and was not installed by this installer - left alone" >&2; exit 1; fi
printf 'raven\n%s\n%s\n' {q(asset['sha256'])} {q(release.get('revision', ''))} > {q(work)}/{RAVEN_MARKER}
rm -rf "$APP.new"
mv {q(work)} "$APP.new"
rm -rf "$APP"
mv "$APP.new" "$APP"
mkdir -p "$HOME/.local/bin"
BIN="$HOME/.local/bin/raven"
if [ -e "$BIN" ] && ! grep -q '^# linux-scripts raven launcher$' "$BIN" 2>/dev/null; then echo "$BIN exists and is not ours - left alone" >&2; else
cat > "$BIN" <<EOF
#!/bin/sh
# linux-scripts raven launcher
exec "$APP/runtime/raven" "\\$@"
EOF
chmod 755 "$BIN"
fi
echo "Raven installed: $APP"
"""
    steps = [{"root": False, "sh": download_script(asset, cache_dir)}, {"root": False, "sh": install}]
    return steps, {"version": release.get("version", ""), "file": asset["name"], "mb": round(asset["size"] / 1048576), "url": asset["url"],
                   "sha256": asset["sha256"], "source": "github.com/" + RAVEN_REPO, "notes": RAVEN_NOTES, "deb": RAVEN_DEB,
                   "missing": raven_missing_libs()}


def raven_remove_steps():
    """Remove the runtime folder, the command - each only when it carries this installer's marker. Your Windows prefixes
    (~/.local/share/raven/...) are never touched."""
    sh = f"""set -u
DATA="${{XDG_DATA_HOME:-$HOME/.local/share}}"
APP="$DATA/raven-runtime"
if [ -f "$APP/{RAVEN_MARKER}" ]; then rm -rf -- "$APP"; else echo "Raven was not installed by this installer - folder left alone" >&2; fi
BIN="$HOME/.local/bin/raven"
[ -f "$BIN" ] && grep -q '^# linux-scripts raven launcher$' "$BIN" && rm -- "$BIN"
echo "Raven was removed (your Windows prefixes were kept)."
exit 0
"""
    return [{"root": False, "sh": sh}]


def astudio_installed(data_home=None):
    return os.path.isfile(os.path.join(astudio_dir(data_home), ASTUDIO_MARKER))


def astudio_version(data_home=None):
    try:
        with open(os.path.join(astudio_dir(data_home), ASTUDIO_MARKER), encoding="utf-8") as f:
            return f.readline().strip() or None
    except OSError:
        return None


def raven_installed(data_home=None):
    return os.path.isfile(os.path.join(raven_dir(data_home), RAVEN_MARKER))


def raven_version(data_home=None):
    """The revision this installer put in place (7 characters), or None."""
    if not raven_installed(data_home):
        return None
    try:
        with open(os.path.join(raven_dir(data_home), RAVEN_MARKER), encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError:
        return None
    return (lines[2][:7] if len(lines) > 2 and lines[2] else None) or "installed"


def raven_missing_libs(run=subprocess.run, which=shutil.which, libs=RAVEN_LIBS):
    """The shared libraries Raven needs that this system's loader cache does not list ([] when it cannot tell)."""
    ldconfig = which("ldconfig") or next((p for p in ("/sbin/ldconfig", "/usr/sbin/ldconfig") if os.access(p, os.X_OK)), None)
    if not ldconfig:
        return []
    try:
        out = run([ldconfig, "-p"], capture_output=True, text=True, timeout=20).stdout or ""
    except (OSError, subprocess.SubprocessError):
        return []
    have = {ln.split()[0] for ln in out.splitlines() if ln.strip() and "=>" in ln}
    return [lib for lib in libs if lib not in have] if have else []


# ---- Codex CLI (https://github.com/openai/codex, Apache-2.0): OpenAI's coding agent for the terminal ----
# One static Linux binary from the project's GitHub release. Installed for the user (no administrator password) as
# ~/.local/bin/codex after the SHA-256 of the download matches GitHub's digest for that exact file. A small marker file
# records that THIS installer put it there, so removal and upgrade never touch a codex that came from npm / brew / a package.
CODEX_REPO = "openai/codex"
CODEX_API = f"https://api.github.com/repos/{CODEX_REPO}/releases/latest"
CODEX_PAGE = "https://github.com/openai/codex#installing-and-running-codex-cli"
CODEX_MARKER = os.path.join("~", ".local", "share", "linux-scripts", "codex.installed")
CODEX_NOTES = ("Start it in a terminal (the \"Codex\" shortcut, or the command: codex). First start: sign in with your ChatGPT account "
               "or an API key - you type that into Codex itself, this installer never sees it. Codex works in the folder you start it in.")


def codex_release(fetch=fetch_json):
    """-> {'tag', 'version', 'assets'}; the tag is 'rust-v0.166.0', the version '0.166.0'."""
    data = fetch(CODEX_API)
    return parse_release(data, version=lambda tag: re.sub(r"^(rust-)?v", "", tag))


def codex_asset(release, arch):
    """codex-<cpu>-unknown-linux-musl.tar.gz (a static binary, any distribution) with a published SHA-256, or None."""
    cpu = "x86_64" if arch in X86 else "aarch64" if arch in ("arm64", "aarch64") else None
    if not cpu:
        return None
    name = f"codex-{cpu}-unknown-linux-musl.tar.gz"
    a = release["assets"].get(name)
    return dict(a, name=name, cpu=cpu) if a and a["sha256"] else None


def codex_steps(release, arch, cache_dir=None, bin_dir=None, marker=None):
    """-> (steps, info); both steps run as the user. 1: download + SHA-256 gate. 2: unpack, expect exactly the one binary, check
    it answers --version, install it as ~/.local/bin/codex and write the marker. Refuses to replace a codex this installer
    did not install (no marker) - remove or rename that one first."""
    asset = codex_asset(release, arch)
    if not asset:
        return [], {"manual": CODEX_PAGE, "version": release["version"]}
    d = os.path.expanduser(cache_dir or CACHE)
    q = shlex.quote
    tar, work = os.path.join(d, asset["name"]), os.path.join(d, "codex-unpacked")
    target = os.path.join(os.path.expanduser(bin_dir or os.path.join("~", ".local", "bin")), "codex")
    mark = os.path.expanduser(marker or CODEX_MARKER)
    inner = f"codex-{asset['cpu']}-unknown-linux-musl"
    install = f"""set -eu
trap 'rm -rf {q(work)} {q(tar)}' EXIT
if [ -e {q(target)} ] || [ -L {q(target)} ]; then
  [ -f {q(mark)} ] || {{ echo "{target} already exists and was not installed by this installer - remove or rename it first" >&2; exit 1; }}
fi
rm -rf {q(work)}; mkdir -p {q(work)}
tar -xzf {q(tar)} -C {q(work)}
[ "$(ls -A {q(work)} | wc -l)" = 1 ] && [ -f {q(work)}/{inner} ] || {{ echo "the download does not look like Codex - nothing was installed" >&2; exit 1; }}
chmod 755 {q(work)}/{inner}
{q(work)}/{inner} --version | grep -q codex || {{ echo "the downloaded program does not answer like Codex - nothing was installed" >&2; exit 1; }}
mkdir -p {q(os.path.dirname(target))} {q(os.path.dirname(mark))}
cp {q(work)}/{inner} {q(target)}.new && mv -f {q(target)}.new {q(target)}
printf '%s\\n' {q(release['version'])} > {q(mark)}
echo "Installed $({q(target)} --version) at {target}"
"""
    steps = [{"root": False, "sh": download_script(asset, cache_dir)}, {"root": False, "sh": install}]
    return steps, {"version": release["version"], "file": asset["name"], "mb": round(asset["size"] / 1048576), "url": asset["url"],
                   "sha256": asset["sha256"], "source": "github.com/" + CODEX_REPO, "notes": CODEX_NOTES, "target": target}


def codex_remove_steps(bin_dir=None, marker=None):
    """Remove ~/.local/bin/codex and the marker - only when the marker says this installer installed it."""
    target = os.path.join(os.path.expanduser(bin_dir or os.path.join("~", ".local", "bin")), "codex")
    mark = os.path.expanduser(marker or CODEX_MARKER)
    q = shlex.quote
    sh = f"""set -u
if [ -f {q(mark)} ]; then rm -f {q(target)} {q(mark)}; echo "Codex was removed. Your Codex settings, sign-in and history (~/.codex) were kept."
elif [ -e {q(target)} ] || command -v codex >/dev/null 2>&1; then echo "Codex is installed another way (npm, brew, a package) - remove it the same way; nothing was changed here."
else echo "Codex is not installed."; fi
"""
    return [{"root": False, "sh": sh}]


def codex_version(run=subprocess.run, which=shutil.which, path=None):
    """'0.166.0' from `codex --version` ('codex-cli 0.166.0'), or None when codex is not installed / does not answer."""
    exe = path or which("codex") or os.path.expanduser("~/.local/bin/codex")
    if not os.path.isfile(exe):
        return None
    try:
        r = run([exe, "--version"], capture_output=True, text=True, timeout=20)
    except Exception:  # noqa: BLE001
        return None
    m = re.search(r"(\d+(?:\.\d+)+)", r.stdout) if r.returncode == 0 else None
    return m.group(1) if m else None


def codex_installed(which=shutil.which):
    return bool(which("codex") or os.path.isfile(os.path.expanduser("~/.local/bin/codex")))


# ---- Flutter SDK (includes Dart) and a standalone Dart SDK ----
# Flutter: Google's own release archive (flutter_linux_<version>-stable.tar.xz, ~1.6 GB, with its prebuilt Dart SDK and engine
# artifacts). Its SHA-256 comes from Google's release manifest (releases_linux.json) and is checked before anything is unpacked.
# Prerequisites from https://docs.flutter.dev (curl git unzip xz zip + GLU) are installed from the distribution's repositories,
# in ONE administrator step, only when something is missing. The SDK itself goes into ~/development/flutter (the docs' place; the
# SDK must be writable by you: it updates itself with `flutter upgrade`) and `flutter` / `dart` are linked into ~/.local/bin, so no
# shell startup file is edited. The Dart that ships inside Flutter is the full Dart SDK, so that is the "Dart" most people want.
FLUTTER_MANIFEST = "https://storage.googleapis.com/flutter_infra_release/releases/releases_linux.json"
FLUTTER_PAGE = "https://docs.flutter.dev/install/manual"
FLUTTER_TOOLS = ("curl", "git", "unzip", "xz", "zip")                           # commands the docs list (xz-utils provides xz)
FLUTTER_PREREQ = {                                                              # package names checked in real distributions
    "apt-get": ["curl", "git", "unzip", "xz-utils", "zip", "libglu1-mesa"],
    "dnf": ["curl", "git", "unzip", "xz", "zip", "mesa-libGLU"],
    "pacman": ["curl", "git", "unzip", "xz", "zip", "glu"],
    "zypper": ["curl", "git", "unzip", "xz", "zip", "libGLU1"]}
FLUTTER_MIN_FREE_GB = 6
FLUTTER_NOTES = ("Open a NEW terminal, then run: flutter doctor. Checkmarks are needed only for the platforms you target (Chrome = web, "
                 "Linux desktop); ignore warnings about Android Studio / Xcode until you need them. The Dart commands (dart, dart pub) "
                 "are included. Update later with: flutter upgrade. If VS Code is installed, the Flutter extension (it brings the Dart "
                 "extension) is added too.")


def flutter_release(fetch=fetch_json, size=None):
    """-> {'version', 'dart', 'name', 'url', 'sha256', 'size'} for the current STABLE Linux release in Google's manifest."""
    data = fetch(FLUTTER_MANIFEST)
    cur = data["current_release"]["stable"]
    r = next(x for x in data["releases"] if x["hash"] == cur and x["channel"] == "stable")
    url = data["base_url"].rstrip("/") + "/" + r["archive"]
    n = 0
    try:
        n = int((size or _head_size)(url))
    except Exception:  # noqa: BLE001 - the size is only for the dialog
        pass
    return {"version": r["version"], "dart": r.get("dart_sdk_version", ""), "name": os.path.basename(r["archive"]), "url": url,
            "sha256": r["sha256"], "size": n, "arch": r.get("dart_sdk_arch", "x64")}


def _head_size(url, timeout=20):
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "linux-scripts-installer"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.headers.get("Content-Length", 0)


def flutter_missing(which=shutil.which, glu=None):
    """The prerequisites that are not there: command names, plus 'GLU' when libGLU is not known to the linker."""
    out = [c for c in FLUTTER_TOOLS if not which(c)]
    if glu is None:
        try:
            glu = "libGLU.so.1" in subprocess.run(["ldconfig", "-p"], capture_output=True, text=True, timeout=20).stdout
        except Exception:  # noqa: BLE001
            glu = False
    if not glu:
        out.append("GLU")
    return out


def flutter_steps(release, arch, pm, missing, cache_dir=None, dev_dir=None, bin_dir=None):
    """-> (steps, info). [root: prerequisites, only when 'missing' is not empty and this package manager is known] +
    [user: disk-space check] + [user: download + SHA-256 gate] + [user: unpack to ~/development/flutter, link flutter and dart into
    ~/.local/bin, first start (it fetches nothing more: the archive carries its Dart SDK), VS Code extension when VS Code is there]."""
    if arch not in X86 or release.get("arch", "x64") != "x64":
        return [], {"manual": FLUTTER_PAGE, "version": release["version"]}
    q = shlex.quote
    d = os.path.expanduser(cache_dir or CACHE)
    dev = os.path.expanduser(dev_dir or os.path.join("~", "development"))
    binp = os.path.expanduser(bin_dir or os.path.join("~", ".local", "bin"))
    sdk, tar = os.path.join(dev, "flutter"), os.path.join(d, release["name"])
    mark = os.path.join(sdk, ".linux-scripts-flutter")
    steps, prereq = [], None
    names = FLUTTER_PREREQ.get(pm)
    if missing and names:
        fmt = _INSTALL[pm]
        prereq = " ".join(names)
        steps.append({"root": True, "sh": "set -eu\nexport DEBIAN_FRONTEND=noninteractive\n" + fmt.format(p=prereq) + "\n"})
    steps.append({"root": False, "sh": f"""set -eu
mkdir -p {q(d)} {q(dev)}
need={FLUTTER_MIN_FREE_GB}
for dir in {q(d)} {q(dev)}; do
  set -- $(df -Pk "$dir" | tail -n 1)
  free=$(( $4 / 1048576 ))
  [ "$free" -ge "$need" ] || {{ echo "only ${{free}} GB free where $dir is - Flutter needs about $need GB (download + unpacked SDK). Free some space and try again." >&2; exit 1; }}
done
echo "free space OK"
"""})
    steps.append({"root": False, "sh": download_script({"name": release["name"], "url": release["url"], "sha256": release["sha256"]}, cache_dir)})
    install = f"""set -eu
trap 'rm -f {q(tar)}' EXIT
SDK={q(sdk)}
MARK={q(mark)}
if [ -e "$SDK" ] || [ -L "$SDK" ]; then
  [ -f "$MARK" ] || {{ echo "$SDK already exists and was not installed by this installer - rename it first (or use that one)" >&2; exit 1; }}
  echo "Flutter is already installed here ($(cat "$MARK")): keeping it - update it with: flutter upgrade"
else
  mkdir -p {q(dev)}
  tar -xJf {q(tar)} --no-same-owner -C {q(dev)}
  [ -x "$SDK/bin/flutter" ] || {{ echo "the archive did not contain flutter/bin/flutter - nothing was installed" >&2; rm -rf "$SDK"; exit 1; }}
  printf '%s\n' {q(release['version'])} > "$MARK"
fi
mkdir -p {q(binp)}
for c in flutter dart; do
  L={q(binp)}/$c
  if [ -L "$L" ] && [ "$(readlink "$L")" = "$SDK/bin/$c" ]; then continue; fi
  if [ -e "$L" ] || [ -L "$L" ]; then echo "$L exists and is something else - left alone (use $SDK/bin/$c)" >&2; continue; fi
  ln -s "$SDK/bin/$c" "$L"
done
"$SDK/bin/flutter" --version || echo "(flutter --version did not finish - run: flutter doctor)"
if command -v code >/dev/null 2>&1; then code --install-extension Dart-Code.flutter || echo "(the VS Code extension could not be added now - add 'Flutter' in VS Code's Extensions view)"; fi
echo "Flutter is ready in $SDK"
"""
    steps.append({"root": False, "sh": install})
    return steps, {"version": release["version"], "dart": release["dart"], "file": release["name"], "mb": round(release["size"] / 1048576),
                   "sha256": release["sha256"], "source": "storage.googleapis.com/flutter_infra_release", "sdk": sdk,
                   "prereq": prereq, "missing": missing, "min_gb": FLUTTER_MIN_FREE_GB, "notes": FLUTTER_NOTES}


def flutter_remove_steps(dev_dir=None, bin_dir=None):
    """Remove ~/development/flutter and the two links - only when the SDK carries this installer's marker. The prerequisites
    (curl, git, ...) stay: other programs use them. ~/.pub-cache and ~/.config/flutter are personal data (asked separately)."""
    q = shlex.quote
    sdk = os.path.join(os.path.expanduser(dev_dir or os.path.join("~", "development")), "flutter")
    binp = os.path.expanduser(bin_dir or os.path.join("~", ".local", "bin"))
    sh = f"""set -u
SDK={q(sdk)}
if [ ! -f "$SDK/.linux-scripts-flutter" ]; then
  if [ -e "$SDK" ] || command -v flutter >/dev/null 2>&1; then echo "Flutter is installed another way - remove it the same way; nothing was changed here."; else echo "Flutter is not installed."; fi
  exit 0
fi
for c in flutter dart; do
  L={q(binp)}/$c
  [ -L "$L" ] && [ "$(readlink "$L")" = "$SDK/bin/$c" ] && rm -f "$L"
done
rm -rf -- "$SDK"
rmdir {q(os.path.dirname(sdk))} 2>/dev/null || true
echo "Flutter was removed. The prerequisites (curl, git, ...), ~/.pub-cache and your projects were kept."
"""
    return [{"root": False, "sh": sh}]


def flutter_installed(dev_dir=None):
    return os.path.isfile(os.path.join(os.path.expanduser(dev_dir or os.path.join("~", "development")), "flutter", ".linux-scripts-flutter"))


def flutter_version(dev_dir=None):
    try:
        with open(os.path.join(os.path.expanduser(dev_dir or os.path.join("~", "development")), "flutter", ".linux-scripts-flutter")) as f:
            return f.read().strip() or None
    except OSError:
        return None


# ---- Flutter: the tools for building LINUX DESKTOP apps (not needed for web / Android / the Dart commands) ----
# docs.flutter.dev/platform-integration/linux/install-linux-on-linux: clang, cmake, ninja, pkg-config, GTK 3 and liblzma headers
# (+ libstdc++ headers); package names checked in real distributions by tests/pkgnames_check.py
FLUTTER_LINUX = {
    "apt-get": ["clang", "cmake", "ninja-build", "pkg-config", "libgtk-3-dev", "liblzma-dev", "libstdc++-12-dev"],
    "dnf": ["clang", "cmake", "ninja-build", "pkgconf-pkg-config", "gtk3-devel", "xz-devel", "libstdc++-devel"],
    "pacman": ["clang", "cmake", "ninja", "pkgconf", "gtk3", "xz"],
    "zypper": ["clang", "cmake", "ninja", "pkg-config", "gtk3-devel", "xz-devel", "libstdc++-devel"]}
FLUTTER_LINUX_HAS = {"apt-get": 'dpkg -s "$p" >/dev/null 2>&1', "dnf": 'rpm -q "$p" >/dev/null 2>&1',
                     "zypper": 'rpm -q "$p" >/dev/null 2>&1', "pacman": 'pacman -Q "$p" >/dev/null 2>&1'}


def flutter_linux_marker(marker=None):
    """The packages THIS installer added (they were missing before): only these are removed again."""
    return os.path.expanduser(marker or os.path.join("~", ".local", "share", "linux-scripts", "flutter-linux.packages"))


def flutter_linux_ready(which=shutil.which, run=subprocess.run):
    """True when the desktop toolchain is there: clang, cmake, ninja, pkg-config and the GTK 3 headers."""
    if not all(which(c) for c in ("clang", "cmake", "ninja", "pkg-config")):
        return False
    try:
        return run(["pkg-config", "--exists", "gtk+-3.0", "liblzma"], timeout=20).returncode == 0
    except Exception:  # noqa: BLE001
        return False


def flutter_linux_steps(pm, marker=None):
    """-> (steps, info) installing only what is missing: [user: write the missing package names to the marker (merged with an
    earlier one)] + [administrator: install the ones of our own list that the marker names].  [] for an unknown package manager."""
    names = FLUTTER_LINUX.get(pm)
    if not names:
        return [], {"manual": FLUTTER_PAGE}
    q = shlex.quote
    mark = flutter_linux_marker(marker)
    known = " ".join(q(n) for n in names)
    has = FLUTTER_LINUX_HAS[pm]
    record = f"""set -eu
M={q(mark)}
mkdir -p "$(dirname "$M")"
touch "$M"
for p in {known}; do
  if ! {has}; then grep -qx "$p" "$M" || printf '%s\\n' "$p" >> "$M"; fi
done
echo "missing before: $(tr '\\n' ' ' < "$M")"
"""
    install = f"""set -eu
export DEBIAN_FRONTEND=noninteractive
M={q(mark)}
want=""
for p in {known}; do
  if grep -qx "$p" "$M" 2>/dev/null && ! {has}; then want="$want $p"; fi
done
if [ -z "$want" ]; then echo "everything was already installed"; exit 0; fi
{_INSTALL[pm].format(p="$want")}
"""
    return [{"root": False, "sh": record}, {"root": True, "sh": install}], {"packages": names, "pm": pm}


def flutter_linux_remove_steps(pm, marker=None):
    """Removes the packages this installer added (the marker, limited to our own list), then the marker. Nothing else."""
    names = FLUTTER_LINUX.get(pm)
    if not names:
        return []
    q = shlex.quote
    mark = flutter_linux_marker(marker)
    known = " ".join(q(n) for n in names)
    remove = f"""set -u
M={q(mark)}
[ -f "$M" ] || {{ echo "nothing was installed by this installer"; exit 0; }}
gone=""
for p in {known}; do
  grep -qx "$p" "$M" && gone="$gone $p"
done
[ -z "$gone" ] || {_REMOVE[pm].format(p="$gone")}
"""
    return [{"root": True, "sh": remove}, {"root": False, "sh": f"rm -f {q(mark)}\n"}]


# standalone Dart SDK (for Dart without Flutter): Google's apt repository; ONLY the one signing key that is checked is put in the keyring
DART_KEY_URL = "https://dl-ssl.google.com/linux/linux_signing_key.pub"
DART_FPR = "EB4C1BFD4F042F6DDDCCEC917721F63BD38B4796"                 # "Google Inc. (Linux Packages Signing Authority)"
DART_KEYRING = "/usr/share/keyrings/dart-archive-keyring.gpg"
DART_LIST = "/etc/apt/sources.list.d/dart_stable.list"
DART_PAGE = "https://dart.dev/get-dart"


def dart_steps(pm, arch, proto="=https", keyring=None, listfile=None, fpr=None, url=None):
    """One administrator step: Google's key file is downloaded, imported into a temporary keyring, the fingerprint of the key
    we trust is compared (abort on mismatch), and only THAT key is exported into the apt keyring (the file carries several).
    Then the repository is registered and apt installs `dart`. Debian / Ubuntu / Mint on x86-64 or ARM64."""
    if pm != "apt-get" or arch not in (*X86, "arm64", "aarch64"):
        return [], {"manual": DART_PAGE}
    q = shlex.quote
    keyring, listfile, fpr, url = keyring or DART_KEYRING, listfile or DART_LIST, fpr or DART_FPR, url or DART_KEY_URL
    sh = f"""set -eu
export DEBIAN_FRONTEND=noninteractive
apt-get install -y curl gnupg ca-certificates || (apt-get update && apt-get install -y curl gnupg ca-certificates)
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
curl -fsSL --proto '{proto}' --tlsv1.2 -o "$TMP/key.pub" {q(url)}
mkdir -m700 "$TMP/gnupg"
gpg --homedir "$TMP/gnupg" --batch --import "$TMP/key.pub" 2>/dev/null || true
if ! gpg --homedir "$TMP/gnupg" --with-colons --list-keys {fpr} 2>/dev/null | grep -q "^fpr:::::::::{fpr}:"; then
  echo "KEY FINGERPRINT MISMATCH: {fpr} is not in the downloaded file - nothing was installed" >&2; exit 1
fi
echo "Key fingerprint OK: {fpr}"
gpg --homedir "$TMP/gnupg" --export {fpr} > "$TMP/dart.gpg"
install -D -m644 "$TMP/dart.gpg" {q(keyring)}
printf 'deb [signed-by=%s arch=%s] https://storage.googleapis.com/download.dartlang.org/linux/debian stable main\\n' {q(keyring)} "$(dpkg --print-architecture)" > {q(listfile)}
apt-get update
apt-get install -y dart
"""
    return [{"root": True, "sh": sh}], {"fingerprint": fpr, "url": url, "key": keyring}


def dart_remove_steps(pm, keyring=None, listfile=None):
    if pm != "apt-get":
        return []
    q = shlex.quote
    return [{"root": True, "sh": f"set -u\napt-get purge -y dart\nrm -f {q(listfile or DART_LIST)} {q(keyring or DART_KEYRING)}\napt-get update || true\n"}]


# ---- Discord: the publisher's own .deb (https://discord.com/download).  Discord publishes no checksum, so only HTTPS protects it ----
DISCORD_URL = "https://discord.com/api/download?platform=linux&format=deb"
DISCORD_PAGE = "https://discord.com/download"


def discord_steps(pm, arch, cache_dir=None, proto="=https", url=None):
    if pm != "apt-get" or arch not in X86:
        return [], {"manual": DISCORD_PAGE}
    d = os.path.expanduser(cache_dir or CACHE)
    path = os.path.join(d, "discord.deb")
    q = shlex.quote
    dl = f"""set -eu
command -v curl >/dev/null 2>&1 || {{ echo "curl is not installed (Debian/Ubuntu: sudo apt install curl)" >&2; exit 1; }}
mkdir -p {q(d)}
trap 'rm -f {q(path)}.part' EXIT
curl -fL --progress-bar --proto '{proto}' --proto-redir '{proto}' --tlsv1.2 -o {q(path)}.part {q(url or DISCORD_URL)}
dpkg-deb -f {q(path)}.part Package | grep -qx discord || {{ echo "the download is not the Discord package - nothing was installed" >&2; exit 1; }}
mv {q(path)}.part {q(path)}
"""
    return [{"root": False, "sh": dl},
            {"root": True, "sh": f"set -eu\nexport DEBIAN_FRONTEND=noninteractive\napt-get install -y {q(path)}\n"},
            {"root": False, "sh": f"rm -f {q(path)}\n"}], {"url": DISCORD_URL, "source": "discord.com"}


# programs that simply come from the distribution's own repositories (no download, nothing to verify by hand)
_INSTALL = {"apt-get": "apt-get install -y {p}", "dnf": "dnf install -y {p}", "yum": "yum install -y {p}",
            "pacman": "pacman -S --noconfirm {p}", "zypper": "zypper --non-interactive install {p}",
            "apk": "apk add {p}", "xbps-install": "xbps-install -y {p}"}
_REMOVE = {"apt-get": "apt-get purge -y {p}", "dnf": "dnf remove -y {p}", "yum": "yum remove -y {p}",
           "pacman": "pacman -R --noconfirm {p}", "zypper": "zypper --non-interactive remove {p}",
           "apk": "apk del {p}", "xbps-install": "xbps-remove -y {p}"}


def package_name(app, pm):
    """The distribution's package for this program under this package manager (lscommon.PKG_FOR), or None."""
    here = os.path.dirname(os.path.abspath(__file__))
    for d in (os.path.join(here, "..", "common"), os.path.join(here, "..", "lib", "linux-scripts"),
              "/usr/local/lib/linux-scripts", "/usr/lib/linux-scripts"):
        if os.path.isfile(os.path.join(d, "lscommon.py")) and d not in sys.path:
            sys.path.append(d)
    from lscommon import PKG_FOR
    return PKG_FOR.get(PACKAGE_APPS[app]["cmd"], {}).get(pm)


def package_steps(app, pm, remove=False):
    """[{'root': True, 'sh': ...}] installing (or removing) the distribution's package, [] when unknown here.
    A program can name a fallback package for a package manager (programs.json 'fallback'): tried when the first is not in
    this distribution's repositories (Debian has unrar only in non-free: unrar-free instead); removal takes whichever is installed."""
    pkg = package_name(app, pm)
    fmt = (_REMOVE if remove else _INSTALL).get(pm)
    if not pkg or not fmt:
        return []
    other = PACKAGE_APPS[app].get("fallback", {}).get(pm)
    if other and pm == "apt-get":
        names = f"{shlex.quote(pkg)} {shlex.quote(other)}"
        if remove:
            sh = (f"set -u\npk=\"\"\nfor p in {names}; do dpkg -s \"$p\" >/dev/null 2>&1 && pk=\"$pk $p\"; done\n"
                  f"[ -n \"$pk\" ] && {fmt.format(p='$pk')} || true\n")
        else:
            sh = f"set -u\n{fmt.format(p=shlex.quote(pkg))} || {fmt.format(p=shlex.quote(other))}\n"
        return [{"root": True, "sh": sh}]
    return [{"root": True, "sh": "set -eu\n" + fmt.format(p=shlex.quote(pkg)) + "\n"}]


def package_installed(app, which=shutil.which):
    return bool(which(PACKAGE_APPS[app]["cmd"]))


# ---- GIS catalogue (installer/gis.json): OSGeo projects and community projects ----
GIS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "gis.json")
GIS_PMS = {"apt-get", "dnf", "pacman", "zypper"}                       # the package managers the names were checked for


def load_gis(path=None):
    """gis.json, checked: every entry needs id, category (known), name and url; packages only for known package managers."""
    with open(path or GIS_FILE, encoding="utf-8") as f:
        data = json.load(f)
    seen = set()
    for sec in data["sections"]:
        if not all(sec.get("title", {}).get(lang) for lang in ("en", "ka")):
            raise ValueError(f"gis.json: section {sec.get('id')}: title needs en and ka")
        for p in sec["programs"]:
            i = p.get("id", "?")
            if i in seen:
                raise ValueError(f"gis.json: {i} appears twice")
            seen.add(i)
            if p.get("category") not in data["categories"]:
                raise ValueError(f"gis.json: {i}: category must be one of {sorted(data['categories'])}")
            if not p.get("name") or not str(p.get("url", "")).startswith("https://"):
                raise ValueError(f"gis.json: {i}: needs a name and an https url")
            fp = p.get("flatpak")
            if fp is not None and not (isinstance(fp, dict) and re.fullmatch(r"[A-Za-z0-9_.-]+", str(fp.get("id", "")))
                                       and re.fullmatch(r"[A-Za-z0-9_.-]+", str(fp.get("branch", "stable")))):
                raise ValueError(f"gis.json: {i}: 'flatpak' needs an id (and optionally a branch)")
            for pm, names in p.get("packages", {}).items():
                if pm not in GIS_PMS or not names or not all(isinstance(n, str) and n and " " not in n for n in names):
                    raise ValueError(f"gis.json: {i}: bad packages for '{pm}'")
    return data


def gis_programs(data=None):
    """Flat {id: entry} over both sections."""
    data = data or load_gis()
    return {p["id"]: p for sec in data["sections"] for p in sec["programs"]}


def gis_packages(item, pm):
    """The distribution packages for this system, or None (link-only entry, or no package under this package manager)."""
    return item.get("packages", {}).get(pm) or None


def gis_flatpak(item):
    """('org.qgis.qgis', 'lts') for an entry that comes from Flathub, else None."""
    fp = item.get("flatpak")
    return (fp["id"], fp.get("branch", "stable")) if fp else None


def gis_available(item, pm):
    """True when this entry can be ticked here: a distribution package, or Flathub (flatpak present or installable)."""
    return bool(gis_packages(item, pm) or (gis_flatpak(item) and (shutil.which("flatpak") or pm in _INSTALL)))


def gis_label(item, pm):
    """What gets installed, for the confirmation list."""
    names = gis_packages(item, pm)
    if names:
        return " ".join(names)
    fp = gis_flatpak(item)
    return f"flathub: {fp[0]}//{fp[1]}" if fp else ""


def gis_steps(item, pm, remove=False, have_flatpak=None):
    """[{'root': ..., 'sh': ...}] installing / removing the packages (or the Flathub app, for you only), [] when there is
    nothing to install here."""
    names = gis_packages(item, pm)
    fmt = (_REMOVE if remove else _INSTALL).get(pm)
    if names and fmt:
        return [{"root": True, "sh": "set -u\n" + fmt.format(p=" ".join(names)) + "\n"}]
    fp = gis_flatpak(item)
    if not fp:
        return []
    q = shlex.quote
    ref = f"{fp[0]}//{fp[1]}"
    if remove:
        return [{"root": False, "sh": f"set -u\nflatpak uninstall -y --user {q(ref)}\n"}]
    have = bool(shutil.which("flatpak")) if have_flatpak is None else have_flatpak
    steps = []
    if not have:
        cmd = _INSTALL.get(pm)
        if not cmd:
            return []
        steps.append({"root": True, "sh": "set -eu\n" + cmd.format(p="flatpak") + "\n"})
    steps.append({"root": False, "sh": f"set -eu\nflatpak remote-add --user --if-not-exists flathub {q(FLATHUB_REPO)}\n"
                                       f"flatpak install -y --user flathub {q(ref)}\n"})
    return steps


def gis_installed(item, pm, run=subprocess.run, which=shutil.which):
    """True when every package of this entry is installed (dpkg / rpm / pacman) - or its Flathub app is - False otherwise or
    when unknown."""
    names = gis_packages(item, pm)
    if not names:
        fp = gis_flatpak(item)
        if not fp or not which("flatpak"):
            return False
        try:
            return run(["flatpak", "info", "--user", f"{fp[0]}//{fp[1]}"], capture_output=True, text=True, timeout=30).returncode == 0
        except Exception:  # noqa: BLE001
            return False
    for n in names:
        if pm == "apt-get" and which("dpkg-query"):
            cmd, ok = ["dpkg-query", "-W", "-f=${Status}", n], lambda r: r.stdout.startswith("install ok installed")
        elif pm in ("dnf", "zypper") and which("rpm"):
            cmd, ok = ["rpm", "-q", n], lambda r: True
        elif pm == "pacman" and which("pacman"):
            cmd, ok = ["pacman", "-Q", n], lambda r: True
        else:
            return False
        try:
            r = run(cmd, capture_output=True, text=True, timeout=30)
        except Exception:  # noqa: BLE001
            return False
        if r.returncode != 0 or not ok(r):
            return False
    return True


# ---- Flatpak (Flathub) for systems where the publisher's .deb / apt repository does not apply (Fedora, openSUSE, Arch ...) ----
# Flathub's own signed remote; installed for the user (no administrator password) once flatpak itself is there.
FLATHUB_REPO = "https://dl.flathub.org/repo/flathub.flatpakrepo"
FLATPAK_SETUP = "https://flatpak.org/setup/"


def flatpak_scopes(app_id, run=subprocess.run, which=shutil.which):
    """{'user', 'system'}: where this program is installed as a flatpak (empty when not, or when flatpak is missing)."""
    fid = FLATPAK_IDS.get(app_id)
    if not fid or not which("flatpak"):
        return set()
    out = set()
    for scope in ("user", "system"):
        try:
            if run(["flatpak", "info", f"--{scope}", fid], capture_output=True, text=True, timeout=30).returncode == 0:
                out.add(scope)
        except Exception:  # noqa: BLE001
            pass
    return out


def flatpak_steps(app_id, pm, have_flatpak, remove_scopes=None):
    """-> (steps, info). Install: [flatpak from the system's own repositories if missing (administrator)] + add Flathub for
    the user + install for the user.  Remove (remove_scopes given): uninstall in each scope it is installed in.
    steps is [] with info['manual'] when this program has no Flathub entry or flatpak cannot be installed here."""
    fid = FLATPAK_IDS.get(app_id)
    if not fid:
        return [], {"manual": FLATPAK_SETUP}
    q = shlex.quote
    if remove_scopes is not None:
        steps = []
        if "user" in remove_scopes:
            steps.append({"root": False, "sh": f"set -u\nflatpak uninstall -y --user {q(fid)}\n"})
        if "system" in remove_scopes:
            steps.append({"root": True, "sh": f"set -u\nflatpak uninstall -y --system {q(fid)}\n"})
        return steps, {"id": fid}
    steps = []
    if not have_flatpak:
        cmd = _INSTALL.get(pm)
        if not cmd:
            return [], {"manual": FLATPAK_SETUP}
        steps.append({"root": True, "sh": "set -eu\n" + cmd.format(p="flatpak") + "\n"})
    steps.append({"root": False, "sh": f"set -eu\nflatpak remote-add --user --if-not-exists flathub {q(FLATHUB_REPO)}\n"
                                       f"flatpak install -y --user flathub {q(fid)}\n"})
    return steps, {"id": fid, "needs_flatpak": not have_flatpak, "source": "flathub.org"}


# ---- what can be installed on THIS system, and how ----
ARM = ("arm64", "aarch64")
# the recipe of each kind: (package managers it works with, None = any; CPUs it works on, None = any) - tests/test_units.py
# checks this table against the recipes themselves
NATIVE = {
    "claude": ({"apt-get"}, (*X86, *ARM)), "vscode": ({"apt-get"}, (*X86, *ARM)), "virtualbox": ({"apt-get"}, X86),
    "dart": ({"apt-get"}, (*X86, *ARM)), "discord": ({"apt-get"}, X86), "etcher": ({"apt-get", "dnf", "zypper"}, X86),
    "brave": ({"apt-get", "dnf", "yum", "zypper", "pacman"}, None), "filee": (None, (*X86, *ARM)), "ventoy": (None, (*X86, *ARM)), "androidstudio": (None, X86), "tern": (None, (*X86, *ARM)), "raven": (None, X86),
    "codex": (None, (*X86, *ARM)), "flutter": (None, X86), "flutterlinux": ({"apt-get", "dnf", "pacman", "zypper"}, None), "github": ({"apt-get", "dnf", "zypper"}, None), "package": (None, None)}


def os_release(path="/etc/os-release"):
    """/etc/os-release as a dict ({} when unreadable)."""
    out = {}
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                k, sep, v = line.strip().partition("=")
                if sep:
                    out[k] = v.strip().strip('"').strip("'")
    except OSError:
        pass
    return out


def system_summary(pm, arch, osr=None):
    """'Manjaro Linux - pacman, x86_64' for the window."""
    osr = os_release() if osr is None else osr
    return f"{osr.get('PRETTY_NAME') or osr.get('NAME') or 'Linux'} - {pm.replace('-get', '') or '?'}, {arch}"


def is_arch_family(osr=None):
    osr = os_release() if osr is None else osr
    return "arch" in (osr.get("ID", "") + " " + osr.get("ID_LIKE", "")).split()


def native_route(program, pm, arch):
    """True when the program's own recipe can install it with this package manager on this CPU."""
    kind = program["kind"]
    pms, cpus = NATIVE[kind]
    if kind == "package":
        return bool(package_name(program["id"], pm))
    if kind == "github":
        how = github_pm_kind(program, pm)
        if not how:
            return False
        pms = None
        cpus = tuple(c for k, group in (("x86", X86), ("arm", ARM)) if how[1] + k in program["asset"] for c in group)
    return (pms is None or pm in pms) and (cpus is None or arch in cpus)


def route(program, pm, arch):
    """-> (how, why).  how: 'native' (the program's own recipe), 'flatpak' (Flathub, for you only), 'aur' (Arch User Repository,
    built here) or 'none'; why (only for 'none'): 'cpu' = not offered for this processor, 'pm' = the publisher serves other
    distributions only."""
    if native_route(program, pm, arch):
        return "native", ""
    if program.get("flatpak") and arch in (*X86, *ARM) and (shutil.which("flatpak") or pm in _INSTALL):
        return "flatpak", ""
    if program.get("aur") and pm == "pacman" and arch in X86:
        return "aur", ""
    pms, cpus = NATIVE[program["kind"]]
    if program["kind"] == "github":
        return "none", "cpu" if github_pm_kind(program, pm) else "pm"
    return "none", "cpu" if program["kind"] != "package" and (pms is None or pm in pms) else "pm"


# ---- the Arch User Repository (Arch, Manjaro, EndeavourOS ...): packages written by users, built on this computer ----
AUR_HOST = "https://aur.archlinux.org"
AUR_INFO = AUR_HOST + "/rpc/v5/info?arg[]={p}"
AUR_SNAPSHOT = AUR_HOST + "/cgit/aur.git/snapshot/{p}.tar.gz"
AUR_MAX_BYTES = 8 * 1024 * 1024


def aur_workdir(cache_dir=None):
    return os.path.join(os.path.expanduser(cache_dir or CACHE), "aur")


def aur_extract(data, dest, pkg):
    """Unpack an AUR snapshot (.tar.gz bytes) into dest/<pkg>: plain files and folders only, nothing outside the folder."""
    import io
    import tarfile
    shutil.rmtree(dest, ignore_errors=True)
    os.makedirs(dest)
    root = os.path.realpath(dest)
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
        members = tar.getmembers()
        for m in members:
            target = os.path.realpath(os.path.join(dest, m.name))
            if not (m.isfile() or m.isdir()) or not (target == root or target.startswith(root + os.sep)):
                raise ValueError(f"unsafe entry in the AUR archive: {m.name}")
            if not (m.name == pkg or m.name.startswith(pkg + "/")):
                raise ValueError(f"unexpected entry in the AUR archive: {m.name}")
            m.mode = 0o755 if m.isdir() else 0o644
        try:
            tar.extractall(dest, members=members, filter="data")      # every member was checked above; this is the second belt
        except TypeError:                                              # Python without extraction filters
            tar.extractall(dest, members=members)  # noqa: S202
    return os.path.join(dest, pkg)


def aur_fetch(pkg, cache_dir=None, opener=urllib.request.urlopen):
    """Download the AUR snapshot of a package and read what the user must see before anything is built.
    -> {'dir', 'meta', 'files': {'PKGBUILD': text, 'x.install': text}, 'sha256'}.  Raises on anything unexpected."""
    import hashlib

    def get(url, limit):
        with opener(urllib.request.Request(url, headers={"User-Agent": "linux-scripts"}), timeout=30) as r:
            data = r.read(limit + 1)
        if len(data) > limit:
            raise ValueError("the AUR answer is larger than expected")
        return data
    if not re.fullmatch(r"[a-z0-9][a-z0-9@._+-]*", pkg):
        raise ValueError(f"not an AUR package name: {pkg}")
    info = json.loads(get(AUR_INFO.format(p=pkg), 1 << 20).decode())
    found = [r for r in info.get("results", []) if r.get("Name") == pkg]
    if not found:
        raise ValueError(f"{pkg} is not in the AUR (any more)")
    folder = aur_extract(get(AUR_SNAPSHOT.format(p=pkg), AUR_MAX_BYTES), aur_workdir(cache_dir), pkg)
    files = {}
    for name in sorted(os.listdir(folder)):
        if name == "PKGBUILD" or name.endswith(".install"):
            with open(os.path.join(folder, name), encoding="utf-8", errors="replace") as f:
                files[name] = f.read()
    if "PKGBUILD" not in files:
        raise ValueError("the AUR package has no PKGBUILD")
    digest = hashlib.sha256("".join(files[n] for n in sorted(files)).encode()).hexdigest()
    return {"dir": folder, "meta": found[0], "files": files, "sha256": digest}


def aur_steps(pkg, folder):
    """Build the package as the user (makepkg refuses root) and install it: dependencies come through pacman with the password
    asked by pkexec (PACMAN_AUTH in a private copy of makepkg.conf), then the built file is installed as administrator."""
    q = shlex.quote
    work = os.path.dirname(folder)
    conf = os.path.join(work, "makepkg-aur.conf")
    build = f"""set -eu
cd {q(folder)}
{{ cat /etc/makepkg.conf; echo 'PACMAN_AUTH=(pkexec)'; }} > {q(conf)}
makepkg --config {q(conf)} --syncdeps --rmdeps --noconfirm
"""
    install = f"""set -eu
cd {q(folder)}
files=""
for f in *.pkg.tar.*; do
  case "$f" in *.sig|*-debug-*) ;; *) files="$files $f" ;; esac
done
[ -n "$files" ] || {{ echo "no package was built" >&2; exit 1; }}
pacman -U --noconfirm $files
"""
    return [{"root": True, "sh": "set -eu\npacman -S --needed --noconfirm base-devel\n"},
            {"root": False, "sh": build}, {"root": True, "sh": install},
            {"root": False, "sh": f"rm -rf {q(work)}\n"}]


def aur_remove_steps(pkg):
    return [{"root": True, "sh": f"set -u\npacman -R --noconfirm {shlex.quote(pkg)}\n"}]


def aur_installed(pkg, run=subprocess.run, which=shutil.which):
    """The installed version of an AUR (or any pacman) package, None when not installed."""
    if not which("pacman"):
        return None
    try:
        r = run(["pacman", "-Q", pkg], capture_output=True, text=True, timeout=30)
    except Exception:  # noqa: BLE001
        return None
    return (r.stdout.split() + [""])[1] if r.returncode == 0 else None


def main(argv):
    if len(argv) < 2 or argv[0] != "etcher":
        print(__doc__)
        return 2
    if argv[1] == "installed":
        v = etcher_installed()
        print(v or "not installed")
        return 0 if v else 1
    if argv[1] == "plan":
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
        from lscommon import detect_pm
        arch = subprocess.run(["uname", "-m"], capture_output=True, text=True).stdout.strip()
        steps, info = etcher_steps(etcher_release(), detect_pm(), arch)
        if "--json" in argv:
            print(json.dumps({"info": info, "steps": steps}, indent=2))
        else:
            print(f"balenaEtcher {info.get('version')}: " + (info.get("manual") and f"no official package for this system - {info['manual']}"
                  or f"{info['file']} ({info['mb']} MB) from {info['source']}, SHA-256 {info['sha256']}"))
            for s in steps:
                print("# " + ("as administrator" if s["root"] else "as you"))
                print(s["sh"])
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
