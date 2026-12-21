#!/usr/bin/env bash
# Portability matrix in throwaway containers (needs docker): unit tests, install.sh round-trip, and that the
# package names we suggest for missing tools really exist in each distribution.
set -u
root="$(cd "$(dirname "$0")/.." && pwd)"
rc=0
probe='
. /etc/os-release; echo "### $PRETTY_NAME"
if   command -v apt-get >/dev/null; then apt-get update -qq >/dev/null 2>&1; apt-get install -y -qq python3 >/dev/null 2>&1
elif command -v dnf     >/dev/null; then dnf install -y -q python3 >/dev/null 2>&1
elif command -v pacman  >/dev/null; then pacman -Syu --noconfirm python >/dev/null 2>&1
elif command -v zypper  >/dev/null; then zypper -q --non-interactive refresh >/dev/null 2>&1; zypper -q --non-interactive install python3 >/dev/null 2>&1
elif command -v apk     >/dev/null; then apk add -q python3 bash >/dev/null 2>&1
fi
command -v python3 >/dev/null || { echo "PREP: python3 could not be installed - package mirror problem"; exit 1; }
python3 --version
cp -r /repo /work && cd /work
suite() {  # $1 label, $2 test file; one run, so that what failed is what gets printed
  python3 "$2" >/tmp/suite.log 2>&1; code=$?
  if [ "$code" = 0 ] && grep -q "^OK" /tmp/suite.log; then
    echo "PASS $1"
    tail -n 1 /tmp/suite.log | grep -q "^OK" || echo "note: output after the result: $(tail -n 1 /tmp/suite.log | cut -c1-200)"
    return
  fi
  echo "FAIL $1 (exit $code)"
  grep -E "^(FAIL|ERROR|Traceback|AssertionError|Ran |OK)|Error:" /tmp/suite.log | head -30
  echo "--- last lines"; tail -n 15 /tmp/suite.log | cut -c1-200
  exit 1
}
suite "unit tests" tests/test_units.py
suite "qgis distribution tests" tests/test_qgis_distros.py
suite "qgis-installer tests" tests/test_qgis_installer.py
bash ./install.sh --prefix /tmp/pfx all >/dev/null 2>&1 || { echo "FAIL install.sh"; exit 1; }
n=$(python3 -c "import os;print(sum(len([x for x in f if x != \"mimeinfo.cache\"]) for _,_,f in os.walk(\"/tmp/pfx\")))"); [ "$n" = 63 ] && echo "PASS install.sh ($n files)" || { echo "FAIL install.sh ($n files)"; exit 1; }
bash ./install.sh --prefix /tmp/pfx --uninstall all >/dev/null 2>&1
n=$(python3 -c "import os;print(sum(len([x for x in f if x != \"mimeinfo.cache\"]) for _,_,f in os.walk(\"/tmp/pfx\")))"); [ "$n" = 0 ] && echo "PASS uninstall" || { echo "FAIL uninstall ($n left)"; exit 1; }
python3 tests/pkgnames_check.py
'
for img in debian:12 ubuntu:22.04 ubuntu:24.04 fedora:latest archlinux:latest opensuse/tumbleweed alpine:latest; do
  "$root/tests/retry-on-network.sh" docker run --rm -v "$root":/repo:ro "$img" sh -c "$probe" 2>&1 || rc=1
done
exit $rc
