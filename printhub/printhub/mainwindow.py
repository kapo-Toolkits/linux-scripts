"""Main window: open/drop a file, preview it, and print with native settings."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile

from PySide6.QtCore import QMarginsF, QSizeF, Qt, QSettings, QTimer
from PySide6.QtGui import QAction, QActionGroup, QKeySequence, QPageLayout, QPageSize
from PySide6.QtPdf import QPdfDocument
from PySide6.QtPdfWidgets import QPdfView
from PySide6.QtPrintSupport import (
    QAbstractPrintDialog,
    QPrintDialog,
    QPrintPreviewDialog,
    QPrinter,
    QPrinterInfo,
)
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDockWidget,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QStackedWidget,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from . import driveropts, jobs, jobsettings
from .convert import (
    IMAGE_EXTS,
    SCALE_ACTUAL,
    SCALE_FILL,
    SCALE_FIT,
    to_pdf,
)
from .i18n import I18n, initial_language, share_language
from .jobsettings import JobSettings, arrange_pages
from . import backup
from .jobsdialog import JobsDialog
from .photo import (
    ACTUAL, CENTER, FILL, FIT, PRESETS_CM, SIZE, TOP_LEFT,
    PhotoLeaf, PhotoSettings, photo_to_pdf, quality,
)
from .printing import (
    NUP_GRID,
    parse_page_range,
    render_leaves_to_printer,
    render_pdf_to_printer,
)
from .propsdialog import PropsDialog
from .theme import apply_theme

# Combo entries as (i18n-key, data). Labels are translated at build/retranslate.
_DUPLEX_MODES = [
    ("dup_off", QPrinter.DuplexMode.DuplexNone),
    ("dup_long", QPrinter.DuplexMode.DuplexLongSide),
    ("dup_short", QPrinter.DuplexMode.DuplexShortSide),
]
_SCALE_MODES = [
    ("scale_fit", SCALE_FIT),
    ("scale_fill", SCALE_FILL),
    ("scale_actual", SCALE_ACTUAL),
]
# Photo mode: print size entries (i18n-key, (mode, size in cm or None)); the presets are photo-lab sizes.
_PHOTO_SIZES = (
    [("ps_fill", (FILL, None)), ("ps_fit", (FIT, None))]
    + [(f"ps_{int(w)}x{int(h)}", (SIZE, (w, h))) for w, h in PRESETS_CM]
    + [("ps_custom", (SIZE, None)), ("ps_actual", (ACTUAL, None))]
)
_PHOTO_POS = [("pos_center", CENTER), ("pos_top_left", TOP_LEFT)]
_ORIENTATIONS = [
    ("ori_portrait", QPageLayout.Orientation.Portrait),
    ("ori_landscape", QPageLayout.Orientation.Landscape),
]
_COLOR_MODES = [
    ("col_color", QPrinter.ColorMode.Color),
    ("col_gray", QPrinter.ColorMode.GrayScale),
]

# Paper sizes keep their proper names (not translated) -> QPageSize.PageSizeId.
_PAPER_SIZES = [
    ("A4", QPageSize.PageSizeId.A4),
    ("A3", QPageSize.PageSizeId.A3),
    ("A5", QPageSize.PageSizeId.A5),
    ("Letter", QPageSize.PageSizeId.Letter),
    ("Legal", QPageSize.PageSizeId.Legal),
]

_OPEN_FILTER = (
    "All supported (*.pdf *.png *.jpg *.jpeg *.bmp *.gif *.tif *.tiff *.webp "
    "*.doc *.docx *.odt *.rtf *.txt *.xls *.xlsx *.ods *.csv *.ppt *.pptx *.odp)"
    ";;All files (*.*)"
)


def _reverse_files(leaves: list) -> list:
    """The files of a batch in reverse order, the pages inside each as they are."""
    groups: list = []
    for leaf in leaves:
        key = leaf.path if isinstance(leaf, PhotoLeaf) else id(leaf[0])
        if not groups or groups[-1][0] != key:
            groups.append((key, []))
        groups[-1][1].append(leaf)
    return [leaf for _, g in reversed(groups) for leaf in g]


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.resize(960, 720)
        self.setAcceptDrops(True)

        # Persisted preferences (language + theme). Defaults: English, light.
        self._settings = QSettings(os.environ.get("PRINTHUB_SETTINGS", "PrintHub"), "PrintHub")
        self.i18n = I18n(initial_language(self._settings.value("lang", None)))
        self._dark = self._settings.value("dark", False, type=bool)
        apply_theme(QApplication.instance(), self._dark)

        # Combos whose item labels are translated: (combo, [i18n keys]).
        self._i18n_combos: list[tuple[QComboBox, list[str]]] = []
        self._form_labels: dict[str, QLabel] = {}
        # Duplex modes the selected printer supports (None = show all).
        self._duplex_supported = None
        # The driver's own settings of the selected printer (CUPS) and the paper names it knows.
        self._driver_options: list = []
        self._driver_papers: tuple = ()
        try:
            saved = json.loads(self._settings.value("job", "{}"))
        except (TypeError, ValueError):
            saved = {}
        self._job = JobSettings.from_dict(saved)

        # Temp workspace for converted PDFs; cleaned up on exit.
        # ignore_cleanup_errors: on Windows a still-open PDF handle must not
        # turn teardown into a traceback.
        self._tmp = tempfile.TemporaryDirectory(
            prefix="printhub_", ignore_cleanup_errors=True
        )
        self.doc = QPdfDocument(self)
        self.current_pdf: str | None = None
        self.current_source: str | None = None
        self.queue: list[str] = []  # source paths, in print order

        self.view = QPdfView(self)
        self.view.setPageMode(QPdfView.PageMode.MultiPage)
        self.view.setZoomMode(QPdfView.ZoomMode.FitInView)
        self.view.setDocument(self.doc)

        self.placeholder = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        self.placeholder.setStyleSheet("color:#888; font-size:16px;")

        self.stack = QStackedWidget()
        self.stack.addWidget(self.placeholder)  # index 0
        self.stack.addWidget(self.view)         # index 1

        # Queue panel (left): the batch of files to print, in order.
        self.queue_list = QListWidget()
        self.queue_list.setMinimumWidth(180)
        self.queue_list.setMaximumWidth(360)
        self.queue_list.currentRowChanged.connect(self._on_queue_selected)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(self.queue_list)
        splitter.addWidget(self.stack)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([220, 720])
        self.setCentralWidget(splitter)

        self._build_settings_dock()  # creates the parameter widgets
        self._build_toolbar()        # actions only
        self._build_menu()           # language + theme
        self._populate_printers()            # driver list
        self._populate_from_printer()        # driver capabilities
        self._set_print_enabled(False)
        self._update_photo_ui()  # scaling / photo settings come alive only once an image loads
        self.retranslate()

    # ------------------------------------------------------------------ UI
    def _combo(self, entries, tooltip):
        """Build a combo whose labels are i18n keys; track it for retranslate."""
        c = QComboBox()
        keys = []
        for key, data in entries:
            c.addItem(self.i18n.t(key), data)
            keys.append(key)
        c.setToolTip(tooltip)
        self._i18n_combos.append((c, keys))
        return c

    def _build_photo_group(self) -> None:
        """Photo mode: print size, margin, position ... what a photo needs that a document does not."""
        st = self._settings
        self.photo_box = QGroupBox()
        self.photo_box.setCheckable(True)
        self.photo_box.setChecked(st.value("photo/on", True, type=bool))

        self.pscombo = self._combo(_PHOTO_SIZES, "Print size")
        idx = st.value("photo/size", 0, type=int)
        self.pscombo.setCurrentIndex(idx if 0 <= idx < self.pscombo.count() else 0)
        self.photo_w = QDoubleSpinBox()
        self.photo_h = QDoubleSpinBox()
        for sp, key, default in ((self.photo_w, "photo/w", 10.0), (self.photo_h, "photo/h", 15.0)):
            sp.setRange(0.5, 100.0)
            sp.setDecimals(1)
            sp.setSingleStep(0.5)
            sp.setValue(st.value(key, default, type=float))
        self.photo_margin = QDoubleSpinBox()
        self.photo_margin.setRange(0.0, 50.0)
        self.photo_margin.setDecimals(1)
        self.photo_margin.setSingleStep(1.0)
        self.photo_margin.setValue(st.value("photo/margin", 0.0, type=float))
        self.pos_combo = self._combo(_PHOTO_POS, "Position")
        pidx = st.value("photo/pos", 0, type=int)
        self.pos_combo.setCurrentIndex(pidx if 0 <= pidx < self.pos_combo.count() else 0)
        self.photo_rotate = QCheckBox()
        self.photo_rotate.setChecked(st.value("photo/rotate", True, type=bool))
        self.photo_crop = QCheckBox()
        self.photo_crop.setChecked(st.value("photo/crop", True, type=bool))
        self.photo_repeat = QCheckBox()
        self.photo_repeat.setChecked(st.value("photo/repeat", False, type=bool))
        self.photo_info = QLabel()
        self.photo_info.setWordWrap(True)

        dims = QWidget()
        hb = QHBoxLayout(dims)
        hb.setContentsMargins(0, 0, 0, 0)
        hb.addWidget(self.photo_w)
        hb.addWidget(QLabel("×"))
        hb.addWidget(self.photo_h)
        self._photo_dims = dims

        pf = QFormLayout(self.photo_box)
        pf.setSpacing(6)
        self._photo_labels: dict[str, QLabel] = {}
        for key, widget in (("photo_size", self.pscombo), ("photo_dims", dims), ("photo_margin", self.photo_margin),
                            ("photo_pos", self.pos_combo)):
            lbl = QLabel()
            self._photo_labels[key] = lbl
            pf.addRow(lbl, widget)
        pf.addRow(self.photo_rotate)
        pf.addRow(self.photo_crop)
        pf.addRow(self.photo_repeat)
        pf.addRow(self.photo_info)

        # Any change re-lays the preview (debounced: typing in a spin box must not re-render per key) and is remembered.
        self._photo_timer = QTimer(self)
        self._photo_timer.setSingleShot(True)
        self._photo_timer.setInterval(250)
        self._photo_timer.timeout.connect(self._relay_photo)
        for sig in (self.photo_box.toggled, self.pscombo.currentIndexChanged, self.photo_w.valueChanged,
                    self.photo_h.valueChanged, self.photo_margin.valueChanged, self.pos_combo.currentIndexChanged,
                    self.photo_rotate.toggled, self.photo_crop.toggled, self.photo_repeat.toggled,
                    self.papersize_combo.currentIndexChanged, self.orient_combo.currentIndexChanged):
            sig.connect(self._photo_changed)

    def _photo_settings(self) -> PhotoSettings:
        mode, size = self.pscombo.currentData()
        if mode == SIZE and size is None:
            size = (self.photo_w.value(), self.photo_h.value())
        return PhotoSettings(
            mode=mode, size_cm=size or (10.0, 15.0), margin_mm=self.photo_margin.value(),
            anchor=self.pos_combo.currentData(), auto_rotate=self.photo_rotate.isChecked(),
            crop_to_size=self.photo_crop.isChecked(), repeat=self.photo_repeat.isChecked(),
        )

    def _photo_on(self) -> bool:
        """Photo mode is switched on (it applies to the image files, not to documents)."""
        return self.photo_box.isChecked()

    def _photo_changed(self) -> None:
        st = self._settings
        st.setValue("photo/on", self.photo_box.isChecked())
        st.setValue("photo/size", self.pscombo.currentIndex())
        st.setValue("photo/w", self.photo_w.value())
        st.setValue("photo/h", self.photo_h.value())
        st.setValue("photo/margin", self.photo_margin.value())
        st.setValue("photo/pos", self.pos_combo.currentIndex())
        st.setValue("photo/rotate", self.photo_rotate.isChecked())
        st.setValue("photo/crop", self.photo_crop.isChecked())
        st.setValue("photo/repeat", self.photo_repeat.isChecked())
        self._update_photo_ui()
        if self.current_source and self._is_image(self.current_source):
            self._photo_timer.start()

    def _relay_photo(self) -> None:
        if self.current_source and self._is_image(self.current_source):
            self.load(self.current_source)

    def _update_photo_ui(self) -> None:
        """Enable only what means something for the chosen print size, and say so when photo mode does not apply."""
        mode, size = self.pscombo.currentData()
        applies = self._is_image(self.current_source) or any(self._is_image(q) for q in self.queue)
        for w in (self.pscombo, self.photo_margin, self.photo_rotate):
            w.setEnabled(applies)
        self._photo_dims.setEnabled(applies and mode == SIZE and size is None)
        self.pos_combo.setEnabled(applies and mode in (FIT, SIZE, ACTUAL))
        self.photo_crop.setEnabled(applies and mode == SIZE)
        self.photo_repeat.setEnabled(applies and mode == SIZE)
        self.photo_box.setToolTip("" if applies else self.i18n.t("photo_na"))
        # the old image-scaling choice only matters when photo mode is off
        self.scale_combo.setEnabled(self._is_image(self.current_source) and not self._photo_on())
        if not applies:
            self.photo_info.setText(self.i18n.t("photo_na"))

    def _show_photo_info(self, lay) -> None:
        """One line under the settings: the print size, the resolution it gives, what is cropped."""
        t = self.i18n.t
        q = quality(lay.dpi)
        color = {"good": "#2a8f3c", "ok": "#b7791f", "low": "#c53030"}[q]
        bw, bh = lay.box_mm
        n = len(lay.placements)
        lines = [t("photo_size_line", w=f"{bw / 10:.1f}", h=f"{bh / 10:.1f}") + (f"  ×  {n}" if n > 1 else ""),
                 f"<span style='color:{color}'>{t('photo_dpi_' + q, dpi=round(lay.dpi))}</span>"]
        if lay.cropped > 0.005:
            lines.append(t("photo_cropped", pct=round(lay.cropped * 100)))
        if lay.shrunk:
            lines.append(t("photo_shrunk"))
        self.photo_info.setTextFormat(Qt.TextFormat.RichText)
        self.photo_info.setText("<br>".join(lines))

    def _build_settings_dock(self) -> None:
        """Right-hand panel with every print parameter (like a print dialog)."""
        # Page-range field: e.g. "1-3, 5, 8-10"; blank = all pages.
        # Printer picker — its capabilities drive the paper/quality/duplex lists.
        self.printer_combo = QComboBox()
        self.printer_combo.currentIndexChanged.connect(self._on_printer_changed)

        self.pages_edit = QLineEdit()
        self.pages_edit.returnPressed.connect(self.print_file)

        self.copies_spin = QSpinBox()
        self.copies_spin.setRange(1, 999)
        self.copies_spin.setValue(1)

        self.collate_check = QCheckBox()
        self.collate_check.setChecked(True)

        # Dynamic (filled from the driver): paper size, resolution, duplex.
        self.papersize_combo = QComboBox()
        self.resolution_combo = QComboBox()
        self.duplex_combo = QComboBox()

        # Static, translated combos.
        self.orient_combo = self._combo(_ORIENTATIONS, "Orientation")
        self.nup_combo = self._combo([(str(n), n) for n in sorted(NUP_GRID)], "Pages per sheet")
        self.color_combo = self._combo(_COLOR_MODES, "Color / grayscale")

        # Image scaling (images only). Changing it re-lays the page.
        self.scale_combo = self._combo(_SCALE_MODES, "Image scaling")
        self.scale_combo.currentIndexChanged.connect(self._on_scale_changed)

        self._build_photo_group()

        form = QFormLayout()
        form.setContentsMargins(12, 12, 12, 12)
        form.setSpacing(8)
        rows = [
            ("printer", self.printer_combo),
            ("pages", self.pages_edit),
            ("copies", self.copies_spin),
            ("", self.collate_check),
            ("paper_size", self.papersize_combo),
            ("orientation", self.orient_combo),
            ("per_sheet", self.nup_combo),
            ("two_sided", self.duplex_combo),
            ("color", self.color_combo),
            ("resolution", self.resolution_combo),
            ("image_scaling", self.scale_combo),
        ]
        for key, widget in rows:
            lbl = QLabel()
            if key:
                self._form_labels[key] = lbl
            form.addRow(lbl, widget)

        self._panel_title = QLabel()
        self._panel_title.setStyleSheet("font-weight:600; padding:8px 0 0 4px;")

        panel = QWidget()
        v = QVBoxLayout(panel)
        v.setContentsMargins(0, 0, 0, 0)
        v.addWidget(self._panel_title)
        v.addLayout(form)
        self.driver_btn = QPushButton()
        self.driver_btn.clicked.connect(self.edit_properties)
        self.driver_info = QLabel()
        self.driver_info.setWordWrap(True)
        dv = QVBoxLayout()
        dv.setContentsMargins(12, 0, 12, 8)
        dv.addWidget(self.driver_btn)
        dv.addWidget(self.driver_info)
        v.addLayout(dv)
        v.addWidget(self.photo_box)
        v.addStretch(1)

        self._settings_dock = QDockWidget(self)
        self._settings_dock.setObjectName("settings")
        self._settings_dock.setAllowedAreas(
            Qt.DockWidgetArea.RightDockWidgetArea | Qt.DockWidgetArea.LeftDockWidgetArea
        )
        scroll = QScrollArea()                    # the photo group makes the panel tall: it scrolls on small screens
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setWidget(panel)
        self._settings_dock.setWidget(scroll)
        self._settings_dock.setMinimumWidth(290)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self._settings_dock)

    def _build_toolbar(self) -> None:
        tb = QToolBar("Main")
        tb.setMovable(False)
        self.addToolBar(tb)

        self.act_open = QAction(self)
        self.act_open.setShortcut(QKeySequence.StandardKey.Open)
        self.act_open.triggered.connect(self.open_file)

        self.act_preview = QAction(self)
        self.act_preview.triggered.connect(self.print_preview)

        self.act_print = QAction(self)
        self.act_print.setShortcut(QKeySequence.StandardKey.Print)
        self.act_print.triggered.connect(self.print_file)

        self.act_print_all = QAction(self)
        self.act_print_all.triggered.connect(self.print_all)

        self.act_pdf = QAction(self)
        self.act_pdf.triggered.connect(lambda: self.save_pdf())

        tb.addAction(self.act_open)
        tb.addSeparator()
        tb.addAction(self.act_preview)
        tb.addAction(self.act_print)
        tb.addAction(self.act_print_all)
        tb.addAction(self.act_pdf)

        # the queue: our own window, and the desktop's (system-config-printer) where there is one
        self._jobs_source = jobs.list_jobs
        self._jobs_dialog = None
        self.act_jobs = QAction(self)
        self.act_jobs.setShortcut(QKeySequence("Ctrl+J"))
        self.act_jobs.triggered.connect(self.show_jobs)
        self.act_sys_jobs = QAction(self)
        self.act_sys_jobs.triggered.connect(self.show_system_jobs)
        self.act_jobs.setVisible(jobs.available())
        self.act_sys_jobs.setVisible(shutil.which("system-config-printer") is not None)
        tb.addSeparator()
        tb.addAction(self.act_jobs)
        tb.addAction(self.act_sys_jobs)
        self._job_count = 0
        self._jobs_timer = QTimer(self)
        self._jobs_timer.setInterval(5000)
        self._jobs_timer.timeout.connect(self._update_job_count)
        if jobs.available():
            self._jobs_timer.start()
            QTimer.singleShot(0, self._update_job_count)

    # ---------------------------------------------------------------- queue
    def _update_job_count(self) -> None:
        found = self._jobs_source()
        self._job_count = len(found or [])
        self._label_jobs()

    def _label_jobs(self) -> None:
        n = self._job_count
        self.act_jobs.setText(self.i18n.t("jobs") + (f" ({n})" if n else ""))

    def show_jobs(self) -> None:
        if self._jobs_dialog is None:
            self._jobs_dialog = JobsDialog(self.i18n, self, source=self._jobs_source)
            self._jobs_dialog.finished.connect(lambda _: self._update_job_count())
        self._jobs_dialog.show()
        self._jobs_dialog.raise_()
        self._jobs_dialog.activateWindow()

    def show_system_jobs(self) -> None:
        name = self.printer_combo.currentData()
        if not name or name.startswith("-"):
            self.statusBar().showMessage(self.i18n.t("no_printer"))
            return
        try:
            subprocess.Popen(["system-config-printer", "--show-jobs", name], start_new_session=True)
        except OSError as exc:
            self.statusBar().showMessage(str(exc))

    # ---------------------------------------------------------------- backup
    def backup_printers(self) -> None:
        t = self.i18n.t
        printers = backup.collect()
        if not printers:
            QMessageBox.information(self, t("bk_backup"), t("bk_nothing"))
            return
        start = os.path.join(os.path.expanduser("~"), "printers" + backup.SUFFIX)
        path, _ = QFileDialog.getSaveFileName(self, t("bk_backup"), start, f"*{backup.SUFFIX}")
        if not path:
            return
        if not path.endswith(backup.SUFFIX):
            path += backup.SUFFIX
        try:
            backup.save(printers, path)
        except (OSError, backup.BackupError) as exc:
            QMessageBox.warning(self, t("bk_backup"), str(exc))
            return
        names = "\n".join(p.name + (f"  ({', '.join(p.packages)})" if p.packages else "") for p in printers)
        QMessageBox.information(self, t("bk_backup"), t("bk_saved", path=path) + "\n\n" + names)

    def restore_summary(self, items: list) -> str:
        """One line per printer: what will happen to it."""
        t, lines = self.i18n.t, []
        for item in items:
            p = item.printer
            line = f"{p.name}: {t(item.problem or 'bk_will_add')}"
            if item.problem == "bk_no_driver":
                line += " " + t("bk_missing", files=", ".join(item.missing), packages=", ".join(p.packages) or "?")
            if item.commands and not item.problem:
                line += " " + t("bk_commands")
            lines.append(line)
        return "\n".join(lines)

    def restore_printers(self) -> None:
        t = self.i18n.t
        path, _ = QFileDialog.getOpenFileName(self, t("bk_restore"), os.path.expanduser("~"), f"*{backup.SUFFIX}")
        if not path:
            return
        try:
            items = backup.plan(path)
            summary = self.restore_summary(items)
            if all(i.problem for i in items):
                QMessageBox.information(self, t("bk_restore"), summary)
                return
            answer = QMessageBox.question(self, t("bk_restore"), summary + "\n\n" + t("bk_confirm"))
            if answer != QMessageBox.StandardButton.Yes:
                return
            added = backup.restore(items)
        except backup.BackupError as exc:
            QMessageBox.warning(self, t("bk_restore"), t(exc.args[0]))
            return
        self._populate_printers()
        QMessageBox.information(self, t("bk_restore"), t("bk_restored", names=", ".join(added)))

    def _build_menu(self) -> None:
        self._menu_printers = self.menuBar().addMenu("")
        self.act_backup = QAction(self)
        self.act_backup.triggered.connect(self.backup_printers)
        self.act_restore = QAction(self)
        self.act_restore.triggered.connect(self.restore_printers)
        self._menu_printers.addActions([self.act_backup, self.act_restore])
        self._menu_printers.menuAction().setVisible(backup.available())

        self._menu_view = self.menuBar().addMenu("")

        self._menu_lang = self._menu_view.addMenu("")
        lang_group = QActionGroup(self)
        lang_group.setExclusive(True)
        self.act_lang_en = QAction(self, checkable=True)
        self.act_lang_ka = QAction(self, checkable=True)
        for act, code in ((self.act_lang_en, "en"), (self.act_lang_ka, "ka")):
            act.setData(code)
            act.setChecked(self.i18n.lang == code)
            act.triggered.connect(lambda _=False, c=code: self._set_language(c))
            lang_group.addAction(act)
            self._menu_lang.addAction(act)

        self._menu_theme = self._menu_view.addMenu("")
        theme_group = QActionGroup(self)
        theme_group.setExclusive(True)
        self.act_theme_light = QAction(self, checkable=True)
        self.act_theme_dark = QAction(self, checkable=True)
        for act, is_dark in ((self.act_theme_light, False), (self.act_theme_dark, True)):
            act.setChecked(self._dark == is_dark)
            act.triggered.connect(lambda _=False, d=is_dark: self._set_theme(d))
            theme_group.addAction(act)
            self._menu_theme.addAction(act)

    # ------------------------------------------------------ printer capabilities
    def _populate_printers(self) -> None:
        """Fill the printer picker from the installed printers."""
        self.printer_combo.blockSignals(True)
        self.printer_combo.clear()
        names = QPrinterInfo.availablePrinterNames()
        for name in names:
            self.printer_combo.addItem(name, name)
        if not names:
            self.printer_combo.addItem(self.i18n.t("no_printer"), None)
        default = QPrinterInfo.defaultPrinterName()
        idx = self.printer_combo.findData(default) if default else -1
        self.printer_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self.printer_combo.blockSignals(False)

    @staticmethod
    def _printer_info(name):
        if not name:
            return None
        for info in QPrinterInfo.availablePrinters():
            if info.printerName() == name:
                return info
        return None

    def _on_printer_changed(self) -> None:
        self._populate_from_printer()

    def _populate_from_printer(self) -> None:
        """Refresh paper size / quality / duplex from the selected driver.

        This is the whole point: the lists reflect what the chosen printer can
        actually do, instead of a hardcoded guess. Falls back to sensible
        defaults when no printer (or a capability) is reported.
        """
        info = self._printer_info(self.printer_combo.currentData())

        sizes = list(info.supportedPageSizes()) if info else []
        if not sizes:
            sizes = [QPageSize(sid) for _, sid in _PAPER_SIZES]
        self._rebuild_paper(sizes)

        res = list(info.supportedResolutions()) if info else []
        if not res:
            res = [300, 600]
        self._rebuild_resolution(sorted(set(res)))

        self._duplex_supported = set(info.supportedDuplexModes()) if info else None
        self._rebuild_duplex()

        self._driver_options, self._driver_papers = driveropts.load(self.printer_combo.currentData())
        self._update_driver_ui()

    # -------------------------------------------------- the driver's own settings
    def _driver_key(self) -> str:
        return "driver/" + (self.printer_combo.currentData() or "")

    def _driver_values(self) -> dict:
        """The saved settings of this printer that differ from the driver's defaults."""
        try:
            saved = json.loads(self._settings.value(self._driver_key(), "{}"))
        except (TypeError, ValueError):
            saved = {}
        return driveropts.changed(self._driver_options, saved if isinstance(saved, dict) else {})

    def _driver_summary(self, values: dict | None = None) -> list[str]:
        values = self._driver_values() if values is None else values
        return [f"{o.label}: {dict(o.choices)[values[o.key]]}" for o in self._driver_options if o.key in values]

    def _job_summary(self) -> list[str]:
        t, s, usual = self.i18n.t, self._job, JobSettings()
        out = []
        if s.custom_paper:
            out.append(f"{t('custom_paper')}: {s.paper_w:g} × {s.paper_h:g} mm")
        if s.own_margins:
            out.append(f"{t('own_margins')}: {s.margin_left:g} / {s.margin_top:g} / {s.margin_right:g} / {s.margin_bottom:g} mm")
        if s.order != usual.order:
            out.append(f"{t('page_order')}: {t('order_' + s.order)}")
        if s.page_set != "all":
            out.append(f"{t('page_set')}: {t('set_' + s.page_set)}")
        if s.reverse:
            out.append(t("reverse"))
        if s.hold != "now":
            out.append(f"{t('scheduled')}: {t('hold_' + s.hold)}" + (f" {s.hold_time}" if s.hold == "time" else ""))
        if s.billing:
            out.append(f"{t('billing')}: {s.billing}")
        if s.priority != usual.priority:
            out.append(f"{t('priority')}: {s.priority}")
        if s.banner_start != "none" or s.banner_end != "none":
            out.append(f"{t('banners')}: {t('banner_' + s.banner_start)} / {t('banner_' + s.banner_end)}")
        return out

    def _update_driver_ui(self) -> None:
        self.driver_btn.setText(self.i18n.t("props_button"))
        self.driver_btn.setToolTip(self.i18n.t("tt_props" if self._driver_options else "driver_none"))
        self.driver_info.setText("\n".join(self._job_summary() + self._driver_summary()))
        self.driver_info.setVisible(bool(self.driver_info.text()))

    def edit_properties(self) -> None:
        dlg = PropsDialog(self.i18n, self.printer_combo.currentData(), self._driver_options, self._driver_values(), self._job,
                          driveropts.available() and bool(self.printer_combo.currentData()), self)
        if dlg.exec() == PropsDialog.DialogCode.Accepted:
            self.apply_properties(dlg.job(), dlg.values())

    def apply_properties(self, job: JobSettings, values: dict) -> None:
        paper_changed = (job.custom_paper, job.paper_w, job.paper_h) != (self._job.custom_paper, self._job.paper_w, self._job.paper_h)
        self._job = job
        self._settings.setValue("job", json.dumps(job.saved()))
        if self._driver_options:
            self._settings.setValue(self._driver_key(), json.dumps(values))
        if paper_changed:
            self._populate_from_printer()
            if self._photo_job():
                self.load(self.current_source)
        self._update_driver_ui()

    def _needs_lp(self) -> bool:
        """Some settings cannot travel through Qt's print dialog."""
        return driveropts.available() and bool(self.printer_combo.currentData()) and (bool(self._driver_values()) or self._job.needs_lp())

    def _confirm_driver_print(self, text: str) -> bool:
        return QMessageBox.question(self, self.i18n.t("print").rstrip("… "), text) == QMessageBox.StandardButton.Yes

    def _job_title(self, files: list | None = None) -> str:
        """What the queue calls the job: the file (for the whole batch, the first one and how many follow)."""
        if files and len(files) > 1:
            return f"{os.path.basename(files[0])} +{len(files) - 1}"
        return os.path.basename((files or [self.current_source or ""])[0]) or "PrintHub"

    def _conflict_text(self, bad: list, values: dict, paper_name: str) -> str:
        by_key = {o.key: o for o in self._driver_options}

        def named(key):
            o = by_key.get(key)
            if o is None:
                return f"{self.i18n.t('paper_size')}: {paper_name}" if key == "PageSize" else key
            return f"{o.label}: {dict(o.choices).get(values.get(key, o.default), '')}"
        return self.i18n.t("conflict_text", pairs="\n".join(f"{named(a)}  +  {named(b)}" for a, b in bad))

    def _ask_fix_conflicts(self, text: str) -> bool:
        box = QMessageBox(QMessageBox.Icon.Warning, self.i18n.t("print").rstrip("… "), text, parent=self)
        go = box.addButton(self.i18n.t("conflict_print"), QMessageBox.ButtonRole.AcceptRole)
        box.addButton(self.i18n.t("cancel"), QMessageBox.ButtonRole.RejectRole)
        box.exec()
        return box.clickedButton() is go

    def _lp_paper(self) -> str:
        paper = self.papersize_combo.currentData()
        if not isinstance(paper, QPageSize):
            return ""
        if self._job.custom_paper and self.papersize_combo.currentIndex() == self.papersize_combo.count() - 1:
            return jobsettings.custom_paper(self._job)
        return paper.key()

    def _print_with_driver(self, paint, done: str, files: list | None = None) -> None:
        """Changed driver settings cannot travel through Qt's print dialog: render the job to a PDF and hand it to lp
        with the settings. `paint(printer)` draws the job; `done` is the status text when CUPS took it."""
        t = self.i18n.t
        name = self.printer_combo.currentData()
        copies = self.copies_spin.value()
        paper = self.papersize_combo.currentData()
        paper_name = paper.name() if isinstance(paper, QPageSize) else "-"
        values = self._driver_values()
        bad = driveropts.conflicts(driveropts.load_constraints(name), self._driver_options, values, self._lp_paper()) if values else []
        if bad:
            # the driver would fail on this and leave a stopped job: offer to print without it (the saved setting stays)
            if not self._ask_fix_conflicts(self._conflict_text(bad, values, paper_name)):
                return
            values = {k: v for k, v in values.items() if k not in [key for key, _ in bad]}
        elif not self._confirm_driver_print(t("driver_confirm", printer=name, c=copies, paper=paper_name,
                                              settings="\n".join(self._job_summary() + self._driver_summary()))):
            return
        native = self._make_printer()                      # only asked for the page layout (paper and hardware margins)
        self._configure_printer(native, with_copies=False)
        out = os.path.join(self._tmp.name, "job.pdf")
        pdf = self._make_printer()
        pdf.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
        pdf.setOutputFileName(out)
        pdf.setResolution(int(self.resolution_combo.currentData() or 600))
        pdf.setPageLayout(native.pageLayout())
        pdf.setColorMode(self.color_combo.currentData())
        if not paint(pdf):
            self.statusBar().showMessage(t("print_failed"))
            return
        duplex = {QPrinter.DuplexMode.DuplexLongSide: "two-sided-long-edge",
                  QPrinter.DuplexMode.DuplexShortSide: "two-sided-short-edge"}
        cmd = driveropts.lp_command(
            name, out, self._driver_options, values, copies=copies, collate=self.collate_check.isChecked(),
            paper=self._lp_paper(), papers=self._driver_papers, job=tuple(jobsettings.lp_options(self._job)),
            sides=duplex.get(self.duplex_combo.currentData(), "one-sided"),
            gray=self.color_combo.currentData() == QPrinter.ColorMode.GrayScale, title=self._job_title(files))
        ok, said = driveropts.send(cmd)
        if ok:
            self.statusBar().showMessage(done)
        else:
            self.statusBar().showMessage(t("print_failed"))
            QMessageBox.critical(self, t("print_failed"), said or t("print_failed"))

    def _rebuild_paper(self, sizes) -> None:
        prev = self.papersize_combo.currentData()
        prev_name = prev.name() if isinstance(prev, QPageSize) else None
        self.papersize_combo.blockSignals(True)
        self.papersize_combo.clear()
        for ps in sizes:
            self.papersize_combo.addItem(ps.name(), ps)
        target = prev_name or "A4"
        if self._job.custom_paper:
            target = "{:g} × {:g} mm".format(self._job.paper_w, self._job.paper_h)
            self.papersize_combo.addItem(target, QPageSize(QSizeF(self._job.paper_w, self._job.paper_h), QPageSize.Unit.Millimeter,
                                                           target, QPageSize.SizeMatchPolicy.ExactMatch))
        idx = next(
            (i for i in range(self.papersize_combo.count())
             if self.papersize_combo.itemText(i) == target), 0
        )
        self.papersize_combo.setCurrentIndex(idx)
        self.papersize_combo.blockSignals(False)

    def _rebuild_resolution(self, resolutions) -> None:
        prev = self.resolution_combo.currentData()
        self.resolution_combo.blockSignals(True)
        self.resolution_combo.clear()
        for dpi in resolutions:
            self.resolution_combo.addItem(f"{dpi} dpi", dpi)
        idx = self.resolution_combo.findData(prev)
        # Default to the highest available quality.
        self.resolution_combo.setCurrentIndex(
            idx if idx >= 0 else self.resolution_combo.count() - 1
        )
        self.resolution_combo.blockSignals(False)

    def _rebuild_duplex(self) -> None:
        """Rebuild the duplex combo (translated labels, filtered to support)."""
        prev = self.duplex_combo.currentData()
        self.duplex_combo.blockSignals(True)
        self.duplex_combo.clear()
        for key, mode in _DUPLEX_MODES:
            if (self._duplex_supported is None
                    or mode in self._duplex_supported
                    or mode == QPrinter.DuplexMode.DuplexNone):
                self.duplex_combo.addItem(self.i18n.t(key), mode)
        idx = self.duplex_combo.findData(prev)
        self.duplex_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self.duplex_combo.blockSignals(False)

    # ---------------------------------------------------------- language/theme
    def _set_language(self, code: str) -> None:
        self.i18n.set_language(code)
        share_language(code)
        self._settings.setValue("lang", code)
        self.retranslate()

    def _set_theme(self, dark: bool) -> None:
        self._dark = dark
        self._settings.setValue("dark", dark)
        apply_theme(QApplication.instance(), dark)

    def retranslate(self) -> None:
        """Apply the current language to every visible string."""
        t = self.i18n.t
        base = f"PrintHub — {t('app_subtitle')}"
        if self.current_source:
            self.setWindowTitle(f"PrintHub — {os.path.basename(self.current_source)}")
        else:
            self.setWindowTitle(base)

        self.act_open.setText(t("open"))
        self.act_preview.setText(t("preview"))
        self.act_print.setText(t("print"))
        self.act_print_all.setText(t("print_all"))
        self.act_pdf.setText(t("save_pdf"))
        self.act_print_all.setToolTip(t("tt_print_all"))

        self._menu_printers.setTitle(t("menu_printers"))
        self.act_backup.setText(t("bk_backup"))
        self.act_restore.setText(t("bk_restore"))
        self._menu_view.setTitle(t("menu_view"))
        self._menu_lang.setTitle(t("menu_language"))
        self._menu_theme.setTitle(t("menu_theme"))
        self.act_lang_en.setText(t("lang_en"))
        self.act_lang_ka.setText(t("lang_ka"))
        self.act_theme_light.setText(t("theme_light"))
        self.act_theme_dark.setText(t("theme_dark"))

        self._settings_dock.setWindowTitle(t("settings"))
        self._panel_title.setText("  " + t("settings"))
        for key, lbl in self._form_labels.items():
            lbl.setText(t(key))
        self.photo_box.setTitle(t("photo_group"))
        for key, lbl in self._photo_labels.items():
            lbl.setText(t(key))
        self.photo_rotate.setText(t("photo_rotate"))
        self.photo_crop.setText(t("photo_crop"))
        self.photo_repeat.setText(t("photo_repeat"))
        self.pscombo.setToolTip(t("tt_photo_size"))
        self.photo_margin.setToolTip(t("tt_photo_margin"))
        self.photo_rotate.setToolTip(t("tt_photo_rotate"))
        self.photo_crop.setToolTip(t("tt_photo_crop"))
        self.photo_repeat.setToolTip(t("tt_photo_repeat"))
        self._update_driver_ui()
        self.collate_check.setText(t("collate"))
        self.collate_check.setToolTip(t("tt_collate"))
        self.pages_edit.setPlaceholderText(t("ph_all"))
        self.pages_edit.setToolTip(t("tt_pages"))
        self.queue_list.setToolTip(t("tt_queue"))

        self._label_jobs()
        self.act_jobs.setToolTip(t("tt_jobs"))
        self.act_sys_jobs.setText(t("sys_jobs"))
        if self._jobs_dialog:
            self._jobs_dialog.retranslate()

        self.placeholder.setText(f"{t('placeholder')}\n\n{t('formats')}")

        for combo, keys in self._i18n_combos:
            for i, key in enumerate(keys):
                combo.setItemText(i, t(key))
        self._rebuild_duplex()  # duplex labels are translated
        self._update_photo_ui()
        if self.current_source and self._is_image(self.current_source) and self._photo_on():
            self._photo_timer.start()  # the info line is words: say it in the new language

        # Refresh the status line for the current state.
        if self.current_source and self.doc.pageCount():
            self.statusBar().showMessage(
                t("loaded", name=os.path.basename(self.current_source), n=self.doc.pageCount())
            )
        else:
            self.statusBar().showMessage(t("ready"))

    def _set_print_enabled(self, on: bool) -> None:
        self.act_preview.setEnabled(on)
        self.act_print.setEnabled(on)
        self.act_pdf.setEnabled(on)
        for w in (
            self.printer_combo, self.pages_edit, self.copies_spin,
            self.collate_check, self.papersize_combo, self.orient_combo,
            self.nup_combo, self.duplex_combo, self.color_combo,
            self.resolution_combo,
        ):
            w.setEnabled(on)
        self.act_print_all.setEnabled(len(self.queue) > 0)

    def _is_image(self, path: str | None) -> bool:
        return bool(path) and os.path.splitext(path)[1].lower() in IMAGE_EXTS

    # -------------------------------------------------------------- loading
    def open_file(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(
            self, self.i18n.t("open").rstrip("… "), "", _OPEN_FILTER
        )
        if paths:
            self.add_files(paths)

    def add_files(self, paths: list[str]) -> None:
        """Append files to the queue; preview the first newly added one."""
        added = []
        for path in paths:
            if path and os.path.exists(path):
                self.queue.append(path)
                self.queue_list.addItem(QListWidgetItem(os.path.basename(path)))
                added.append(path)
        if added:
            self.act_print_all.setEnabled(True)
            # Selecting the row triggers _on_queue_selected -> load().
            first_row = len(self.queue) - len(added)
            self.queue_list.setCurrentRow(first_row)

    def _on_queue_selected(self, row: int) -> None:
        if 0 <= row < len(self.queue):
            self.load(self.queue[row])

    def load(self, path: str) -> None:
        if not path or not os.path.exists(path):
            return
        t = self.i18n.t
        name = os.path.basename(path)
        self.statusBar().showMessage(t("loading", name=name))
        QApplication.processEvents()

        # Release any previously loaded PDF *before* conversion: converting an
        # image re-writes image_<mode>.pdf, and Windows locks open files.
        self.doc.close()
        photo_layout = None
        try:
            if self._is_image(path) and self._photo_on():
                # the preview is the chosen paper with the photo laid out by the same code that prints it
                self._photo_seq = getattr(self, "_photo_seq", 0) + 1
                pdf = os.path.join(self._tmp.name, f"photo_{self._photo_seq}.pdf")
                photo_layout = photo_to_pdf(path, pdf, self.papersize_combo.currentData() or QPageSize(QPageSize.PageSizeId.A4),
                                            self.orient_combo.currentData(), self._photo_settings())
            else:
                pdf = to_pdf(path, self._tmp.name, self.scale_combo.currentData())
        except Exception as exc:  # conversion/format errors are expected
            QMessageBox.critical(self, t("cannot_open"), str(exc))
            self._reset_empty()
            return

        self.doc.load(pdf)
        if self.doc.pageCount() == 0:
            QMessageBox.critical(self, t("cannot_open"), t("load_failed"))
            self._reset_empty()
            return

        old_pdf = self.current_pdf
        self.current_pdf = pdf
        self.current_source = path
        if old_pdf and old_pdf != pdf and os.path.basename(old_pdf).startswith("photo_"):
            try:
                os.remove(old_pdf)                       # the earlier preview of this photo (the document no longer holds it)
            except OSError:
                pass
        self.stack.setCurrentIndex(1)
        self._set_print_enabled(True)
        self._update_photo_ui()
        if photo_layout is not None:
            self._show_photo_info(photo_layout)
        self.setWindowTitle(f"PrintHub — {name}")
        self.statusBar().showMessage(t("loaded", name=name, n=self.doc.pageCount()))

    def _reset_empty(self) -> None:
        self.current_pdf = None
        self.current_source = None
        self.stack.setCurrentIndex(0)
        self._set_print_enabled(False)
        self._update_photo_ui()
        self.setWindowTitle(f"PrintHub — {self.i18n.t('app_subtitle')}")
        self.statusBar().showMessage(self.i18n.t("ready"))

    def _on_scale_changed(self) -> None:
        # Re-lay the current image with the newly chosen scaling mode.
        if self.current_source and self._is_image(self.current_source):
            self.load(self.current_source)

    # ----------------------------------------------------------- drag & drop
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if paths:
            self.add_files(paths)

    # -------------------------------------------------------- queue management
    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Delete and self.queue_list.hasFocus():
            self._remove_selected()
        else:
            super().keyPressEvent(e)

    def _remove_selected(self) -> None:
        row = self.queue_list.currentRow()
        if not (0 <= row < len(self.queue)):
            return
        self.queue.pop(row)
        self.queue_list.takeItem(row)
        if not self.queue:
            self.doc.close()
            self._reset_empty()
        self.act_print_all.setEnabled(len(self.queue) > 0)

    # -------------------------------------------------------------- printing
    @staticmethod
    def _make_printer() -> QPrinter:
        return QPrinter(QPrinter.PrinterMode.HighResolution)

    def _configure_printer(self, printer: QPrinter, with_copies: bool = True) -> None:
        """Apply the settings-panel parameters to a QPrinter before printing.

        These seed the native print dialog too, so the user can still adjust
        them there. `with_copies` is False for preview (one copy shown).
        """
        # Printer name first — it can reset page size / resolution defaults.
        name = self.printer_combo.currentData()
        if name:
            printer.setPrinterName(name)

        ps = self.papersize_combo.currentData()
        if isinstance(ps, QPageSize):
            printer.setPageSize(ps)
        res = self.resolution_combo.currentData()
        if res:
            printer.setResolution(int(res))
        printer.setPageOrientation(self.orient_combo.currentData())
        if self._job.own_margins:
            s = self._job
            printer.setPageMargins(QMarginsF(s.margin_left, s.margin_top, s.margin_right, s.margin_bottom), QPageLayout.Unit.Millimeter)
        printer.setColorMode(self.color_combo.currentData())
        printer.setDuplex(self.duplex_combo.currentData())
        if with_copies:
            printer.setCopyCount(self.copies_spin.value())
            printer.setCollateCopies(self.collate_check.isChecked())

    def _resolve_pages(self) -> list[int] | None:
        """Parse the page-range field; warn and return None if it's invalid."""
        t = self.i18n.t
        try:
            pages = parse_page_range(self.pages_edit.text(), self.doc.pageCount())
        except ValueError:
            QMessageBox.warning(self, t("bad_range_title"), t("bad_range_msg"))
            return None
        pages = arrange_pages(pages, self._job.page_set, self._job.reverse)
        if not pages:
            QMessageBox.warning(
                self, t("no_pages_title"), t("no_pages_msg", n=self.doc.pageCount())
            )
            return None
        return pages

    def _photo_job(self) -> bool:
        """The file on screen is a photo and photo mode is on: it is printed from the file by the photo layout."""
        return bool(self.current_source) and self._is_image(self.current_source) and self._photo_on()

    def print_file(self) -> None:
        if not self.current_pdf:
            return
        if self._photo_job():
            return self._print_photo()
        pages = self._resolve_pages()
        if pages is None:
            return

        nup = self.nup_combo.currentData()
        if self._needs_lp():
            n = self.copies_spin.value()
            cw = self.i18n.t("copy_word" if n == 1 else "copies_word")
            return self._print_with_driver(lambda p: render_pdf_to_printer(self.doc, p, pages, nup, self._job.order),
                                           self.i18n.t("sent", p=len(pages), nup=nup, c=n, cw=cw))
        printer = self._make_printer()
        self._configure_printer(printer)

        dlg = QPrintDialog(printer, self)
        dlg.setWindowTitle(self.i18n.t("print").rstrip("… "))
        # The app owns page selection, so hide the dialog's own range control.
        dlg.setOption(QAbstractPrintDialog.PrintDialogOption.PrintPageRange, False)
        if dlg.exec() == QPrintDialog.DialogCode.Accepted:
            self.copies_spin.setValue(printer.copyCount())  # reflect dialog change
            ok = render_pdf_to_printer(self.doc, printer, pages, nup, self._job.order)
            n = printer.copyCount()
            cw = self.i18n.t("copy_word" if n == 1 else "copies_word")
            self.statusBar().showMessage(
                self.i18n.t("sent", p=len(pages), nup=nup, c=n, cw=cw)
                if ok else self.i18n.t("print_failed")
            )

    def _print_photo(self) -> None:
        if self._needs_lp():
            leaves, ps = [PhotoLeaf(self.current_source)], self._photo_settings()
            return self._print_with_driver(lambda p: render_leaves_to_printer(leaves, p, 1, ps),
                                           self.i18n.t("sent_photo", c=self.copies_spin.value()))
        printer = self._make_printer()
        self._configure_printer(printer)
        dlg = QPrintDialog(printer, self)
        dlg.setWindowTitle(self.i18n.t("print").rstrip("… "))
        dlg.setOption(QAbstractPrintDialog.PrintDialogOption.PrintPageRange, False)
        if dlg.exec() == QPrintDialog.DialogCode.Accepted:
            self.copies_spin.setValue(printer.copyCount())
            # whatever paper the dialog ended up with is the one the photo is laid out on
            ok = render_leaves_to_printer([PhotoLeaf(self.current_source)], printer, 1, self._photo_settings())
            n = printer.copyCount()
            self.statusBar().showMessage(
                self.i18n.t("sent_photo", c=n) if ok else self.i18n.t("print_failed"))

    def save_pdf(self, out: str | None = None) -> None:
        """What would be printed, as a PDF file (the print dialog's "output file")."""
        if not self.current_pdf:
            return
        t = self.i18n.t
        photo = self._photo_job()
        pages = None if photo else self._resolve_pages()
        if not photo and pages is None:
            return
        if out is None:
            base = os.path.splitext(self.current_source)[0] + "-print.pdf"
            out = QFileDialog.getSaveFileName(self, t("save_pdf").rstrip("… "), base, "PDF (*.pdf)")[0]
        if not out:
            return
        if os.path.abspath(out) == os.path.abspath(self.current_source):
            QMessageBox.warning(self, t("print_failed"), t("pdf_same"))
            return
        printer = self._make_printer()
        self._configure_printer(printer, with_copies=False)
        layout = printer.pageLayout()
        printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
        printer.setOutputFileName(out)
        printer.setPageLayout(layout)
        if photo:
            ok = render_leaves_to_printer([PhotoLeaf(self.current_source)], printer, 1, self._photo_settings())
        else:
            ok = render_pdf_to_printer(self.doc, printer, pages, self.nup_combo.currentData(), self._job.order)
        self.statusBar().showMessage(t("pdf_saved", path=out) if ok else t("print_failed"))

    def print_preview(self) -> None:
        if not self.current_pdf:
            return
        if self._photo_job():
            printer = self._make_printer()
            self._configure_printer(printer, with_copies=False)
            dlg = QPrintPreviewDialog(printer, self)
            leaves, ps = [PhotoLeaf(self.current_source)], self._photo_settings()
            dlg.paintRequested.connect(lambda p: render_leaves_to_printer(leaves, p, 1, ps))
            dlg.exec()
            return
        pages = self._resolve_pages()
        if pages is None:
            return
        nup = self.nup_combo.currentData()
        printer = self._make_printer()  # preview shows one copy of the selected pages
        self._configure_printer(printer, with_copies=False)
        dlg = QPrintPreviewDialog(printer, self)
        dlg.paintRequested.connect(
            lambda p: render_pdf_to_printer(self.doc, p, pages, nup, self._job.order)
        )
        dlg.exec()

    def _build_batch_leaves(self):
        """Convert every queued file and build the (docs, leaves) for one job.

        `docs` must be kept alive (and closed by the caller) while the leaves
        are painted. `leaves` is a flat [(doc, page_index), ...] in queue order,
        honoring the page-range field per file and the image scaling mode.
        """
        mode = self.scale_combo.currentData()
        page_text = self.pages_edit.text()
        photos = self._photo_on()
        docs: list[QPdfDocument] = []
        leaves: list = []
        for i, path in enumerate(self.queue):
            if photos and self._is_image(path):
                leaves.append(PhotoLeaf(path))         # a photo is painted from its file, one sheet each
                continue
            sub = os.path.join(self._tmp.name, f"batch_{i}")
            os.makedirs(sub, exist_ok=True)
            pdf = to_pdf(path, sub, mode)
            d = QPdfDocument(self)
            d.load(pdf)
            if d.pageCount() == 0:
                d.close()
                continue
            docs.append(d)
            for p in arrange_pages(parse_page_range(page_text, d.pageCount()), self._job.page_set, self._job.reverse):
                leaves.append((d, p))
        if self._job.reverse:                      # the queue backwards too (each file's pages already are)
            leaves = _reverse_files(leaves)
        return docs, leaves

    def print_all(self) -> None:
        """Print every queued file as a single job, in queue order."""
        if not self.queue:
            return
        t = self.i18n.t
        nup = self.nup_combo.currentData()
        try:
            docs, leaves = self._build_batch_leaves()
        except Exception as exc:  # a bad file shouldn't lose the whole batch silently
            QMessageBox.critical(self, t("batch_error"), str(exc))
            return

        if not leaves:
            QMessageBox.warning(self, t("nothing_title"), t("nothing_msg"))
            for d in docs:
                d.close()
            return

        if self._needs_lp():
            try:
                self._print_with_driver(lambda p: render_leaves_to_printer(leaves, p, nup, self._photo_settings(), self._job.order),
                                        t("sent_batch", f=len(self.queue), p=len(leaves)), files=list(self.queue))
            finally:
                for d in docs:
                    d.close()
            return

        printer = self._make_printer()
        self._configure_printer(printer)
        dlg = QPrintDialog(printer, self)
        dlg.setWindowTitle(t("print_all"))
        dlg.setOption(QAbstractPrintDialog.PrintDialogOption.PrintPageRange, False)
        try:
            if dlg.exec() == QPrintDialog.DialogCode.Accepted:
                ok = render_leaves_to_printer(leaves, printer, nup, self._photo_settings(), self._job.order)
                self.statusBar().showMessage(
                    t("sent_batch", f=len(self.queue), p=len(leaves))
                    if ok else t("print_failed")
                )
        finally:
            for d in docs:
                d.close()

    # ---------------------------------------------------------------- teardown
    def closeEvent(self, e):
        # Free the PDF handle before the temp dir is removed.
        self.doc.close()
        self._tmp.cleanup()
        super().closeEvent(e)
