#!/usr/bin/env python3
"""Linux Toolkit 2.0 printer plans against a REAL cupsd and dpkg in a throw-away Ubuntu container: find a driver, add a
printer, print a test page to a dead port, share it, and install a driver package that was checked first (and refuse one
that changed afterwards). Needs docker. Run: python3 tests/real_printer_v2_container_test.py"""
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

INSIDE = r'''
import os, subprocess, sys
sys.path.insert(0, "/repo")
from linux_toolkit.core import runner
from linux_toolkit.core.platform import detect
from linux_toolkit.integrations import printer_setup as ps

fails = []
def check(label, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + label + ("" if ok else "   " + str(detail)[-600:]), flush=True)
    if not ok: fails.append(label)

def run(plan):
    return runner.execute(plan, elevator=lambda argv, env=(): (["env", *[f"{k}={v}" for k, v in env]] if env else []) + list(argv))

driver = next((d for d, _ in ps.drivers("Generic", "PostScript", ps.ask)), "") or "drv:///sample.drv/generic.ppd"
uri = "ipp://127.0.0.1:9/ipp/print"
r = run(ps.add_plan(uri, "V2_Test", driver))
check("add a printer", r.ok and "V2_Test" in ps.queues(), r.tail)
try:
    ps.add_plan(uri, "V2_Test", driver); check("an existing name is refused", False)
except Exception as e:
    check("an existing name is refused", getattr(e, "code", "") == "queue_exists", e)
r = run(ps.test_plan("V2_Test"))
check("test page is accepted by CUPS", r.ok, r.tail)
r = run(ps.share_plan("V2_Test", True))
state = ps.phone_state("V2_Test")
check("share with phones", r.ok and state.shared and state.server, (r.tail, state))
r = run(ps.share_plan("V2_Test", False))
check("stop sharing", r.ok and not ps.phone_state("V2_Test").shared, r.tail)

def build(path, note):
    top = "/tmp/pkg-" + note
    os.makedirs(top + "/DEBIAN"); os.makedirs(top + "/usr/share/ppd/test")
    open(top + "/usr/share/ppd/test/test-l1250.ppd", "w").write(note)
    open(top + "/DEBIAN/control", "w").write("Package: lt-test-driver\nVersion: 1.0\nArchitecture: all\nMaintainer: t <t@invalid>\nDescription: test " + note + "\n")
    open(top + "/DEBIAN/postinst", "w").write("#!/bin/sh\necho postinst-ran\n")
    os.chmod(top + "/DEBIAN/postinst", 0o755)
    subprocess.run(["dpkg-deb", "--build", "--root-owner-group", top, path], check=True, capture_output=True)

build("/tmp/driver.deb", "one")
report = ps.inspect_deb("/tmp/driver.deb", "L1250 Series")
check("the package is read before installing", report.mentions_model and "postinst-ran" in report.text, report.text)
build("/tmp/other.deb", "two")
original = open("/tmp/driver.deb", "rb").read()
shutil_copy = open("/tmp/other.deb", "rb").read()
open("/tmp/driver.deb", "wb").write(shutil_copy)
r = run(ps.deb_plan(report, detect()))
installed = subprocess.run(["dpkg-query", "-W", "lt-test-driver"], capture_output=True).returncode == 0
check("a file that changed after the check is not installed", not r.ok and not installed and "changed after" in r.tail, r.tail)
open("/tmp/driver.deb", "wb").write(original)
r = run(ps.deb_plan(report, detect()))
installed = subprocess.run(["dpkg-query", "-W", "lt-test-driver"], capture_output=True).returncode == 0
check("the checked file is installed", r.ok and installed and "postinst-ran" in r.tail, r.tail)
sys.exit(1 if fails else 0)
'''

SETUP = ("export DEBIAN_FRONTEND=noninteractive; apt-get update -qq >/dev/null && "
         "apt-get install -y -qq --no-install-recommends cups cups-client cups-bsd python3 python3-jsonschema hostname >/dev/null && "
         "cupsd && for i in $(seq 50); do lpstat -r >/dev/null 2>&1 && break; sleep 0.2; done; "
         "cd /tmp && PYTHONDONTWRITEBYTECODE=1 timeout 300 python3 -c \"$INSIDE\"; echo rc=$?")

if not shutil.which("docker"):
    print("SKIP: docker is not installed")
    sys.exit(0)
name = "lt-printer-v2-%d" % os.getpid()
done = subprocess.run(["docker", "run", "--rm", "--name", name, "-e", "INSIDE=" + INSIDE, "-v", ROOT + ":/repo:ro",
                       "ubuntu:24.04", "bash", "-c", SETUP], capture_output=True, text=True, timeout=900)
print(done.stdout + done.stderr)
sys.exit(0 if done.stdout.rstrip().endswith("rc=0") else 1)
