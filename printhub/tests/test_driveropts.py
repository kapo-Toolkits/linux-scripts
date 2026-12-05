"""The driver's own settings: reading a PPD, the lp command, and a print from the window with a changed setting."""
from __future__ import annotations

import datetime
import io
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("PRINTHUB_SETTINGS", "PrintHubTestDriver")
os.environ.setdefault("PRINTHUB_STANDALONE", "1")

from PySide6.QtCore import QSettings
from PySide6.QtGui import QColor, QImage
from PySide6.QtPdf import QPdfDocument
from PySide6.QtWidgets import QApplication

from printhub import driveropts, jobsettings
from printhub.jobsettings import JobSettings
from printhub.propsdialog import PropsDialog
from printhub.mainwindow import MainWindow

PPD = """*PPD-Adobe: "4.3"
*DefaultMediaType: PLAIN
*OpenGroup: *GroupPaper/Paper & Quality Options
*OpenUI *MediaType/Type: PickOne
*DefaultMediaType: PLAIN
*MediaType PLAIN/plain papers: "a"
*MediaType PHOTOGLOSSY/Photo Paper Glossy: "b"
*CloseUI: *MediaType
*OpenUI *PageSize/Size: PickOne
*DefaultPageSize: A4
*PageSize A4/A4 210 x 297 mm: "c"
*PageSize 4x6in/4 x 6 in: "d"
*CloseUI: *PageSize
*OpenUI *Color/Color: PickOne
*DefaultColor: Color
*Color Color/Color: "e"
*Color Grayscale/Grayscale: "f"
*CloseUI: *Color
*CloseGroup: *GroupPaper
*OpenGroup: *GroupColor/Color Management
*OpenUI *BrightnessValue/Brightness: PickOne
*DefaultBrightnessValue: 0
*BrightnessValue -1/-1: "g"
*BrightnessValue 0/0: "h"
*BrightnessValue bad value;rm/no: "i"
*CloseUI: *BrightnessValue
*CloseGroup: *GroupColor
"""

ok_all = True


def check(name, cond, detail=""):
    global ok_all
    print(f"  [{'OK' if cond else 'FAIL'}] {name}" + (f"   {detail}" if detail and not cond else ""))
    ok_all &= bool(cond)


def main() -> int:
    opts, papers = driveropts.parse_ppd(PPD)
    check("the driver's settings are listed in its order; the paper size stays with the panel",
          [o.key for o in opts] == ["MediaType", "Color", "BrightnessValue"] and papers == ("A4", "4x6in"), (opts, papers))
    check("groups, names and defaults are the driver's",
          opts[0].group == "Paper & Quality Options" and opts[0].label == "Type" and opts[0].default == "PLAIN"
          and dict(opts[0].choices)["PHOTOGLOSSY"] == "Photo Paper Glossy" and opts[2].group == "Color Management")
    check("a value that is not a plain word is not offered", [v for v, _ in opts[2].choices] == ["-1", "0"])
    saved = {"MediaType": "PHOTOGLOSSY", "BrightnessValue": "0", "Color": "Purple", "Other": "x"}
    check("only listed, non-default values count", driveropts.changed(opts, saved) == {"MediaType": "PHOTOGLOSSY"})
    cmd = driveropts.lp_command("P", "/tmp/j.pdf", opts, saved, copies=2, paper="4x6in", papers=papers, gray=True)
    check("the lp command is an argument list with only what is meant",
          cmd == ["lp", "-d", "P", "-n", "2", "-t", "PrintHub", "-o", "print-scaling=none", "-o", "sides=one-sided",
                  "-o", "collate=true", "-o", "PageSize=4x6in", "-o", "print-color-mode=monochrome",
                  "-o", "MediaType=PHOTOGLOSSY", "-o", "Color=Grayscale", "--", "/tmp/j.pdf"], cmd)
    try:
        driveropts.lp_command("-oraw", "x", opts, {})
        check("a printer name that looks like an option is refused", False)
    except ValueError:
        check("a printer name that looks like an option is refused", True)
    check("no PPD, no settings (an error page is not a PPD)",
          driveropts.fetch_ppd("P", opener=lambda url, timeout: io.BytesIO(b"<html>404")) == "")
    asked = []
    driveropts.fetch_ppd("a/../b ?", opener=lambda url, timeout: asked.append(url) or io.BytesIO(b""))
    check("the printer name cannot change the address asked", asked == ["http://localhost:631/printers/a%2F..%2Fb%20%3F.ppd"], asked)

    check("odd / even / reverse", jobsettings.arrange_pages([0, 1, 2, 3, 4], "odd") == [0, 2, 4]
          and jobsettings.arrange_pages([0, 1, 2, 3, 4], "even", True) == [3, 1])
    cells = {o: [jobsettings.cell_of(i, 2, 2, o) for i in range(4)] for o in jobsettings.ORDERS}
    check("each page order fills every cell once, starting where it says",
          all(len(set(c)) == 4 for c in cells.values())
          and [cells[o][:2] for o in jobsettings.ORDERS] == [[(0, 0), (1, 0)], [(1, 0), (0, 0)], [(0, 0), (0, 1)], [(1, 0), (1, 1)]], cells)
    bad = JobSettings.from_dict({"priority": 900, "order": "x", "banner_start": "a,b", "billing": 'a"b\\\nc', "hold_time": "99:99", "reverse": "yes"})
    check("saved settings are validated",
          (bad.priority, bad.order, bad.banner_start, bad.billing, bad.hold_time, bad.reverse) == (100, "lrtb", "none", "abc", "12:00", False), bad)
    now = datetime.datetime(2026, 1, 1, 10, 0, tzinfo=datetime.timezone(datetime.timedelta(hours=4)))
    job = JobSettings(hold="time", hold_time="18:30", billing="client 7", priority=80, banner_end="secret")
    check("job settings become lp words, the time in UTC",
          jobsettings.lp_options(job, now) == ["job-hold-until=14:30", 'job-billing="client 7"', "job-priority=80", "job-sheets=none,secret"],
          jobsettings.lp_options(job, now))
    check("usual settings add nothing and need no lp", jobsettings.lp_options(JobSettings()) == [] and not JobSettings().needs_lp())
    check("a held job is not remembered", "hold" not in job.saved())

    app = QApplication.instance() or QApplication(sys.argv)
    QSettings(os.environ["PRINTHUB_SETTINGS"], "PrintHub").clear()
    tmp = tempfile.mkdtemp()
    photo = os.path.join(tmp, "p.png")
    img = QImage(1800, 1200, QImage.Format.Format_RGB32)
    img.fill(QColor("#3060c0"))
    img.save(photo, "PNG")

    driveropts.load = lambda name: (opts, papers)            # a printer with a driver, whatever this machine has
    driveropts.available = lambda: True                      # ... and lp: without it the window would open Qt's dialog and wait
    sent = []

    def send(cmd):
        d = QPdfDocument(None)
        d.load(cmd[-1])
        sent.append((cmd, d.pageCount()))
        d.close()
        return True, ""

    driveropts.send = send
    w = MainWindow()
    w.printer_combo.setItemData(0, "TestPrinter")
    w._on_printer_changed()
    check("nothing changed, nothing listed", w.driver_info.text() == "")
    dlg = PropsDialog(w.i18n, "TestPrinter", opts, {}, JobSettings(), True)
    c = dlg.combos["MediaType"]
    c.setCurrentIndex(c.findData("PHOTOGLOSSY"))
    dlg.priority.setValue(70)
    check("the window returns what was changed", dlg.values() == {"MediaType": "PHOTOGLOSSY"} and dlg.job().priority == 70, dlg.values())
    dlg.reset()
    check("'defaults' clears the changes", dlg.values() == {} and dlg.job() == JobSettings())
    w._settings.setValue(w._driver_key(), '{"MediaType": "PHOTOGLOSSY"}')
    w._update_driver_ui()
    check("the panel names the changed setting", w.driver_info.text() == "Type: Photo Paper Glossy", w.driver_info.text())
    w.add_files([photo])
    app.processEvents()
    w._confirm_driver_print = lambda text: False
    w.print_file()
    check("nothing is sent without the confirmation", sent == [])
    w._confirm_driver_print = lambda text: True
    w.print_file()
    check("a photo goes to lp as a one-page PDF with the setting",
          len(sent) == 1 and sent[0][1] == 1 and "MediaType=PHOTOGLOSSY" in sent[0][0] and sent[0][0][2] == "TestPrinter", sent)
    w.print_all()
    check("so does the whole queue", len(sent) == 2 and sent[1][1] == 1, sent)
    w.apply_properties(JobSettings(custom_paper=True, paper_w=100, paper_h=148, priority=70), {})
    app.processEvents()
    w.print_file()
    cmd = sent[-1][0]
    check("custom paper and priority reach lp", "PageSize=Custom.100x148mm" in cmd and "job-priority=70" in cmd, cmd)
    out = os.path.join(tmp, "out.pdf")
    w.save_pdf(out)
    d = QPdfDocument(None)
    d.load(out)
    size = d.pagePointSize(0)
    check("save as PDF writes the chosen paper", d.pageCount() == 1 and abs(size.width() - 283.5) < 2 and abs(size.height() - 419.5) < 2,
          (d.pageCount(), size))
    d.close()
    w._set_language("ka")
    check("Georgian button", w.driver_btn.text() == "ბეჭდვის პარამეტრები…")
    QSettings(os.environ["PRINTHUB_SETTINGS"], "PrintHub").clear()
    w.close()
    print("\nALL PASS" if ok_all else "\nFAILURES ABOVE")
    return 0 if ok_all else 1


if __name__ == "__main__":
    raise SystemExit(main())
