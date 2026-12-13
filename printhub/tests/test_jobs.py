"""The queue: reading CUPS jobs, the commands behind the buttons, and the jobs window. No CUPS and no printer needed."""
from __future__ import annotations

import os
import plistlib
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("PRINTHUB_SETTINGS", "PrintHubTestJobs")
os.environ.setdefault("PRINTHUB_STANDALONE", "1")

from PySide6.QtWidgets import QApplication, QPushButton

from printhub import jobs
from printhub.i18n import I18n
from printhub.jobsdialog import JobsDialog
from printhub.mainwindow import MainWindow

ok_all = True


def check(name, cond, detail=""):
    global ok_all
    print(f"  [{'OK' if cond else 'FAIL'}] {name}" + (f"   {detail}" if detail and not cond else ""))
    ok_all &= bool(cond)


def answer(*found) -> bytes:
    groups = [{"attributes-charset": "utf-8"}]
    for i, state, printer, title, msg in found:
        groups.append({"job-id": i, "job-state": state, "job-printer-uri": "ipp://localhost:631/printers/" + printer,
                       "job-name": title, "job-printer-state-message": msg})
    return plistlib.dumps({"Tests": [{"ResponseAttributes": groups}], "Successful": True})


def runner(code=0, out=b""):
    calls = []

    def run(cmd, **kw):
        calls.append((list(cmd), kw))
        return types.SimpleNamespace(returncode=code, stdout=out if not kw.get("text") else "", stderr="nope" if code else "")
    return run, calls


def main() -> int:
    _app = QApplication.instance() or QApplication([])  # must stay alive for the whole test

    found = jobs.parse_jobs(answer((83, 6, "EPSON-L1250", 'ანგარიში, "ბ".pdf', "Filter failed"), (84, 4, "P%20x", "b", "")))
    check("jobs are read with their titles", [(j.id, j.state, j.title) for j in found]
          == [(83, 6, 'ანგარიში, "ბ".pdf'), (84, 4, "b")], str(found))
    check("the queue name comes from the job's printer", [j.ref for j in found] == ["EPSON-L1250-83", "P x-84"], str(found))
    check("garbage is not a job list", jobs.parse_jobs(b"not xml") is None)

    run, calls = runner(out=answer((1, 3, "p", "t", "")))
    check("listing asks ipptool for this user's jobs", len(jobs.list_jobs(run)) == 1 and calls[0][0][0] == "ipptool"
          and calls[0][1].get("timeout"))
    run, _ = runner(code=1)
    check("a failed listing is not an empty queue", jobs.list_jobs(run) is None)

    job = found[0]
    for action, want in (("pause", [["lp", "-i", job.ref, "-H", "hold"]]),
                         ("resume", [["lp", "-i", job.ref, "-H", "resume"]]),
                         ("retry", [["lp", "-i", job.ref, "-H", "hold"], ["lp", "-i", job.ref, "-H", "resume"]]),
                         ("cancel", [["cancel", job.ref]])):
        run, calls = runner()
        ok, _ = jobs.act(action, job, run)
        check(f"{action}: the command", ok and [c for c, _ in calls] == want, str(calls))
    run, calls = runner(code=1)
    ok, said = jobs.act("retry", job, run)
    check("a refused command is reported and stops there", not ok and said == "nope" and len(calls) == 1)
    run, calls = runner()
    ok, _ = jobs.act("cancel", jobs.Job("-x", 1, "t", 3, ""), run)
    check("a queue name that looks like an option is refused", not ok and not calls)

    queue = [jobs.Job("p", 1, "waiting", 3, ""), jobs.Job("p", 2, "kept", 4, ""), jobs.Job("p", 3, "bad", 6, "Filter failed")]
    done = []
    dlg = JobsDialog(I18n("en"), None, source=lambda: list(queue), act=lambda a, j: (done.append((a, j.id)) or (True, "")))
    check("one row per job", dlg.table.rowCount() == 3)
    buttons = lambda row: {b.property("act"): b for b in dlg.table.cellWidget(row, 2).findChildren(QPushButton)}
    check("each state has its own buttons", [sorted(buttons(r)) for r in range(3)]
          == [["cancel", "pause"], ["cancel", "resume"], ["cancel", "retry"]])
    check("a stopped job says why", "Filter failed" in dlg.table.item(2, 1).text())
    buttons(1)["resume"].click()
    check("one click does it", done == [("resume", 2)], str(done))
    done.clear()
    dlg.pause_all.click()
    check("pause all leaves held and stopped jobs alone", done == [("pause", 1)], str(done))
    done.clear()
    dlg.resume_all.click()
    check("resume all resumes the held ones", done == [("resume", 2)], str(done))
    done.clear()
    dlg.confirm = lambda text: False
    dlg.cancel_all.click()
    check("cancel all asks first", done == [])
    dlg.confirm = lambda text: True
    dlg.cancel_all.click()
    check("cancel all cancels every job", done == [("cancel", 1), ("cancel", 2), ("cancel", 3)], str(done))
    queue.clear()
    dlg.refresh()
    check("an empty queue says so", dlg.table.rowCount() == 0 and dlg.note.text() == I18n("en").t("jobs_empty"))

    win = MainWindow()
    win._jobs_source = lambda: [jobs.Job("p", 1, "a", 3, ""), jobs.Job("p", 2, "b", 4, "")]
    win._update_job_count()
    check("the toolbar button counts the jobs", "(2)" in win.act_jobs.text(), win.act_jobs.text())
    win.close()

    print("\nALL OK" if ok_all else "\nFAILED")
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
