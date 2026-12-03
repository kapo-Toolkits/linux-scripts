# shellcheck shell=sh
# shellcheck disable=SC2034  # the variables are used by the scripts that source this file
# The Debian "installation disc" package source (deb cdrom:...): a system installed from a DVD / USB image keeps it, and then
# `apt-get update` fails or apt waits for the disc - so every installation fails or seems to hang. This file finds such lines
# and (only after the caller got a yes) comments them out. Sourced by install.sh and installer/start.sh (POSIX sh).
#   LS_APT_DIR   another /etc/apt (tests)

apt_cdrom_dir() { printf '%s\n' "${LS_APT_DIR:-/etc/apt}"; }

# an active one-line entry:  deb [options] cdrom:...
APT_CDROM_RE='^[[:space:]]*deb(-src)?[[:space:]]+(\[[^]]*\][[:space:]]+)?cdrom:'

# the list files that have an active disc entry (nothing printed = no problem)
apt_cdrom_files() {
  for f in "$(apt_cdrom_dir)/sources.list" "$(apt_cdrom_dir)"/sources.list.d/*.list; do
    [ -f "$f" ] && grep -Eq "$APT_CDROM_RE" "$f" 2>/dev/null && printf '%s\n' "$f"
  done
  return 0
}

apt_cdrom_found() { command -v apt-get >/dev/null 2>&1 && [ -n "$(apt_cdrom_files)" ]; }

# is there a network (or other non-disc) source besides security updates? Without one, switching the disc off would leave apt with
# nothing to install from.
apt_cdrom_has_mirror() {
  for f in "$(apt_cdrom_dir)/sources.list" "$(apt_cdrom_dir)"/sources.list.d/*.list; do
    [ -f "$f" ] && grep -E '^[[:space:]]*deb[[:space:]]' "$f" 2>/dev/null | grep -Ev 'cdrom:|security' | grep -q . && return 0
  done
  for f in "$(apt_cdrom_dir)"/sources.list.d/*.sources; do
    [ -f "$f" ] && grep -E '^URIs:[[:space:]]*(https?|ftp|file|mirror)' "$f" 2>/dev/null | grep -v security | grep -q . && return 0
  done
  return 1
}

# The fixed script that runs as administrator. $1 = the apt folder. It only puts "# " in front of disc lines; the file as it was
# is kept once as <file>.linux-scripts.bak (apt silently ignores *.bak).
APT_CDROM_FIX='set -eu
re="^([[:space:]]*deb(-src)?[[:space:]]+(\[[^]]*\][[:space:]]+)?cdrom:)"
for f in "$1/sources.list" "$1"/sources.list.d/*.list; do
  [ -f "$f" ] && grep -Eq "$re" "$f" || continue
  [ -e "$f.linux-scripts.bak" ] || cp -p "$f" "$f.linux-scripts.bak"
  sed -i -E "s/$re/# disabled by linux-scripts: \1/" "$f"
  echo "installation disc source switched off in $f (copy: $f.linux-scripts.bak)"
done'

APT_CDROM_WHY="The Debian installation disc is still listed as a package source (deb cdrom:). While it is there, installing programs
fails or waits for the disc.
Debian-ის საინსტალაციო დისკი ჯერ კიდევ პაკეტების წყაროდ არის მითითებული; სანამ ის სიაშია, პროგრამების დაყენება ვერ ხერხდება."

APT_CDROM_NOMIRROR="No network package source was found, so it is left as it is. Add a Debian mirror to /etc/apt/sources.list first.
ქსელური წყარო ვერ მოიძებნა, ამიტომ დისკის წყარო არ შეიცვალა. ჯერ დაამატეთ Debian-ის mirror /etc/apt/sources.list-ში."
