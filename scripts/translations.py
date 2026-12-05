#!/usr/bin/env python3
"""Update the .ts files from linux_toolkit/app/texts.py and compile them to .qm (needs PySide6's lupdate / lrelease).

    python3 scripts/translations.py            update and compile
    python3 scripts/translations.py --check    fail when a sentence is untranslated, or the .ts or .qm is out of date
"""
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FOLDER = ROOT / "linux_toolkit" / "resources" / "translations"
SOURCE = ROOT / "linux_toolkit" / "app" / "texts.py"
LANGUAGES = ("ka_GE",)                         # en_US is the source language


def tool(name):
    beside = Path(sys.executable).parent / ("pyside6-" + name)
    found = str(beside) if beside.exists() else shutil.which("pyside6-" + name) or shutil.which(name)
    if not found:
        sys.exit(name + " not found")
    return found


def messages(path):
    """{(context, source): (translation, type)}"""
    out = {}
    for context in ET.parse(path).getroot().iter("context"):
        name = context.findtext("name")
        for message in context.iter("message"):
            translation = message.find("translation")
            out[name, message.findtext("source")] = (translation.text or "", translation.get("type", ""))
    return out


def update(path, language):
    subprocess.run([tool("lupdate"), str(SOURCE), "-source-language", "en_US", "-target-language", language,
                    "-no-obsolete", "-locations", "none", "-ts", str(path)], check=True, stdout=subprocess.DEVNULL)


def compile_(source, target):
    subprocess.run([tool("lrelease"), str(source), "-qm", str(target)], check=True, stdout=subprocess.DEVNULL)


def check():
    problems = []
    for language in LANGUAGES:
        ts = FOLDER / f"linux_toolkit_{language}.ts"
        have = messages(ts)
        with tempfile.TemporaryDirectory() as folder:
            fresh = Path(folder) / ts.name
            fresh.write_bytes(ts.read_bytes())
            update(fresh, language)
            if set(messages(fresh)) != set(have):
                problems.append(f"{ts.name}: out of date, run scripts/translations.py")
            qm = Path(folder) / "built.qm"
            compile_(ts, qm)
            if qm.read_bytes() != (FOLDER / f"linux_toolkit_{language}.qm").read_bytes():
                problems.append(f"{ts.name}: the .qm file is out of date, run scripts/translations.py")
        problems += [f"{language}: untranslated: {key[1]!r}" for key, (text, kind) in have.items() if not text or kind]
    print("\n".join(problems) or "translations complete")
    return 1 if problems else 0


def main(argv):
    if "--check" in argv:
        return check()
    FOLDER.mkdir(parents=True, exist_ok=True)
    for language in LANGUAGES:
        ts = FOLDER / f"linux_toolkit_{language}.ts"
        update(ts, language)
        compile_(ts, ts.with_suffix(".qm"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
