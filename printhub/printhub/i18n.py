"""Tiny in-process translation table (English + Georgian).

English is the default. Strings are looked up by key; missing keys fall back
to English, then to the key itself. Kept as a plain dict rather than Qt .ts/.qm
files so contributors can edit translations without the lupdate/lrelease
toolchain.
"""
from __future__ import annotations

LANGUAGES = ("en", "ka")


def _toolkit():
    """The linux-scripts helper (shared language file), when PrintHub runs inside that toolkit; else None."""
    import importlib
    import os
    import sys
    if os.environ.get("PRINTHUB_STANDALONE"):
        return None
    here = os.path.dirname(os.path.abspath(__file__))
    for d in (os.path.join(here, "..", "..", "common"),               # repository layout
              os.path.join(here, "..", "..", "linux-scripts"),        # <prefix>/lib/printhub + <prefix>/lib/linux-scripts
              "/usr/local/lib/linux-scripts", "/usr/lib/linux-scripts"):
        if os.path.isfile(os.path.join(d, "lscommon.py")):
            if d not in sys.path:
                sys.path.append(d)
            try:
                return importlib.import_module("lscommon")
            except Exception:  # noqa: BLE001 - never let the optional helper break the app
                return None
    return None


def initial_language(saved) -> str:
    """The language PrintHub itself saved; on the very first run the one chosen in the other toolkit apps; else English."""
    if saved in LANGUAGES:
        return saved
    tk = _toolkit()
    try:
        lang = tk.load_lang() if tk else "en"
    except Exception:  # noqa: BLE001
        lang = "en"
    return lang if lang in LANGUAGES else "en"


def share_language(lang: str) -> None:
    """Tell the other toolkit apps which language was picked here (no-op outside the toolkit)."""
    tk = _toolkit()
    try:
        if tk and lang in LANGUAGES:
            tk.save_lang(lang)
    except Exception:  # noqa: BLE001
        pass

TR: dict[str, dict[str, str]] = {
    'menu_printers': {'en': 'Printers', 'ka': 'პრინტერები'},
    'bk_backup': {'en': 'Back up printers…', 'ka': 'პრინტერების ბექაფი…'},
    'bk_restore': {'en': 'Restore printers…', 'ka': 'პრინტერების აღდგენა…'},
    'bk_nothing': {'en': 'There is no printer to back up.', 'ka': 'ბექაფისთვის პრინტერი არ არის.'},
    'bk_saved': {'en': 'Saved to {path}. Driver programs are not included, only the setup:', 'ka': 'შენახულია: {path}. შედის მხოლოდ აწყობა, დრაივერის პროგრამა არა:'},
    'bk_will_add': {'en': 'will be added', 'ka': 'დაემატება'},
    'bk_exists': {'en': 'already exists, left as it is', 'ka': 'უკვე არსებობს, უცვლელი რჩება'},
    'bk_no_driver': {'en': 'the driver is not installed.', 'ka': 'დრაივერი არ არის დაყენებული.'},
    'bk_missing': {'en': 'Missing: {files} (on the other computer it came from the package: {packages}).', 'ka': 'აკლია: {files} (მეორე კომპიუტერზე პაკეტიდან იყო: {packages}).'},
    'bk_unsafe': {'en': 'refused: the file has something unsafe for this printer', 'ka': 'უარყოფილია: ფაილში ამ პრინტერისთვის სახიფათო რამეა'},
    'bk_commands': {'en': '(its driver runs commands: restore only a backup you made yourself)', 'ka': '(მისი დრაივერი ბრძანებებს უშვებს: აღადგინეთ მხოლოდ თქვენ მიერ გაკეთებული ბექაფი)'},
    'bk_confirm': {'en': 'Add these printers? The administrator password may be asked.', 'ka': 'დაემატოს ეს პრინტერები? შესაძლოა ადმინისტრატორის პაროლი მოგთხოვოთ.'},
    'bk_restored': {'en': 'Added: {names}', 'ka': 'დაემატა: {names}'},
    'bk_bad_file': {'en': 'This is not a printer backup file.', 'ka': 'ეს პრინტერების ბექაფის ფაილი არ არის.'},
    'bk_no_admin': {'en': 'pkexec is not installed, so printers cannot be added from here.', 'ka': 'pkexec არ არის დაყენებული, ამიტომ პრინტერს აქედან ვერ დაამატებთ.'},
    'bk_failed': {'en': 'No printer was added. Was the password given, and is CUPS running?', 'ka': 'არც ერთი პრინტერი არ დაემატა. შეიყვანეთ პაროლი და მუშაობს CUPS?'},
    'jobs': {'en': 'Jobs', 'ka': 'დავალებები'},
    'sys_jobs': {'en': 'System queue', 'ka': 'სისტემური რიგი'},
    'tt_jobs': {'en': 'Your print jobs: pause, resume, cancel (Ctrl+J)', 'ka': 'თქვენი დავალებები: გაჩერება, გაგრძელება, გაუქმება (Ctrl+J)'},
    'job_pause': {'en': 'Pause', 'ka': 'გაჩერება'},
    'job_resume': {'en': 'Resume', 'ka': 'გაგრძელება'},
    'job_retry': {'en': 'Retry', 'ka': 'თავიდან'},
    'job_cancel': {'en': 'Cancel', 'ka': 'გაუქმება'},
    'jobs_pause_all': {'en': 'Pause all', 'ka': 'ყველას გაჩერება'},
    'jobs_resume_all': {'en': 'Resume all', 'ka': 'ყველას გაგრძელება'},
    'jobs_cancel_all': {'en': 'Cancel all', 'ka': 'ყველას გაუქმება'},
    'jobs_confirm_cancel': {'en': 'Cancel all {n} jobs?', 'ka': 'გაუქმდეს ყველა დავალება ({n})?'},
    'jobs_empty': {'en': 'No jobs waiting.', 'ka': 'რიგში დავალებები არ არის.'},
    'jobs_unreadable': {'en': 'The print queue could not be read.', 'ka': 'ბეჭდვის რიგი ვერ წაიკითხა.'},
    'job_state_3': {'en': 'Waiting', 'ka': 'რიგშია'},
    'job_state_4': {'en': 'Paused', 'ka': 'გაჩერებული'},
    'job_state_5': {'en': 'Printing', 'ka': 'იბეჭდება'},
    'job_state_6': {'en': 'Stopped', 'ka': 'შეჩერდა შეცდომით'},
    'col_document': {'en': 'Document', 'ka': 'დოკუმენტი'},
    'col_state': {'en': 'State', 'ka': 'მდგომარეობა'},
    'close': {'en': 'Close', 'ka': 'დახურვა'},
    'conflict_text': {'en': 'The printer driver cannot print with this combination:\n\n{pairs}', 'ka': 'პრინტერის დრაივერი ამ კომბინაციით ვერ ბეჭდავს:\n\n{pairs}'},
    'conflict_print': {'en': 'Print without that setting', 'ka': 'ამ პარამეტრის გარეშე დაბეჭდვა'},
    # window / actions / menu
    "app_subtitle": {"en": "Universal Print", "ka": "უნივერსალური ბეჭდვა"},
    "open": {"en": "Open…", "ka": "გახსნა…"},
    "preview": {"en": "Print Preview", "ka": "წინასწარი ნახვა"},
    "print": {"en": "Print…", "ka": "ბეჭდვა…"},
    "print_all": {"en": "Print All", "ka": "ყველას ბეჭდვა"},
    "menu_view": {"en": "View", "ka": "ხედი"},
    "menu_language": {"en": "Language", "ka": "ენა"},
    "menu_theme": {"en": "Theme", "ka": "თემა"},
    "lang_en": {"en": "English", "ka": "English"},
    "lang_ka": {"en": "ქართული", "ka": "ქართული"},
    "theme_light": {"en": "Light", "ka": "ღია"},
    "theme_dark": {"en": "Dark", "ka": "მუქი"},
    # settings panel
    "settings": {"en": "Print settings", "ka": "ბეჭდვის პარამეტრები"},
    "printer": {"en": "Printer", "ka": "პრინტერი"},
    "resolution": {"en": "Quality (DPI)", "ka": "ხარისხი (DPI)"},
    "no_printer": {"en": "(no printer)", "ka": "(პრინტერი არ არის)"},
    "pages": {"en": "Pages", "ka": "გვერდები"},
    "ph_all": {"en": "all", "ka": "ყველა"},
    "copies": {"en": "Copies", "ka": "ასლები"},
    "collate": {"en": "Collate copies", "ka": "ასლების დახარისხება"},
    "paper_size": {"en": "Paper size", "ka": "ფურცლის ზომა"},
    "orientation": {"en": "Orientation", "ka": "ორიენტაცია"},
    "per_sheet": {"en": "Pages / sheet", "ka": "გვ. / ფურცელზე"},
    "two_sided": {"en": "Two-sided", "ka": "ორმხრივი"},
    "color": {"en": "Color", "ka": "ფერი"},
    "image_scaling": {"en": "Image scaling", "ka": "სურათის მასშტაბი"},
    # combo items
    "dup_off": {"en": "Off", "ka": "გამორთ."},
    "dup_long": {"en": "Long edge", "ka": "გრძელი კიდე"},
    "dup_short": {"en": "Short edge", "ka": "მოკლე კიდე"},
    "col_color": {"en": "Color", "ka": "ფერადი"},
    "col_gray": {"en": "Grayscale", "ka": "შავ-თეთრი"},
    "scale_fit": {"en": "Fit", "ka": "მორგება"},
    "scale_fill": {"en": "Fill", "ka": "შევსება"},
    "scale_actual": {"en": "Actual size", "ka": "რეალური ზომა"},
    "ori_portrait": {"en": "Portrait", "ka": "ვერტიკალ."},
    "ori_landscape": {"en": "Landscape", "ka": "ჰორიზონტ."},
    # photo mode
    "photo_group": {"en": "Photo mode", "ka": "ფოტო-რეჟიმი"},
    "photo_size": {"en": "Print size", "ka": "ბეჭდვის ზომა"},
    "photo_dims": {"en": "Width × height (cm)", "ka": "სიგანე × სიმაღლე (სმ)"},
    "photo_margin": {"en": "Margin (mm)", "ka": "ველი (მმ)"},
    "photo_pos": {"en": "Position", "ka": "მდებარეობა"},
    "ps_fill": {"en": "Fill the paper (edges are cropped)", "ka": "ფურცლის შევსება (კიდეები იჭრება)"},
    "ps_fit": {"en": "Whole photo (white margins)", "ka": "მთელი ფოტო (თეთრი ველებით)"},
    "ps_9x13": {"en": "9 × 13 cm", "ka": "9 × 13 სმ"},
    "ps_10x15": {"en": "10 × 15 cm  (4×6″)", "ka": "10 × 15 სმ  (4×6″)"},
    "ps_13x18": {"en": "13 × 18 cm  (5×7″)", "ka": "13 × 18 სმ  (5×7″)"},
    "ps_15x21": {"en": "15 × 21 cm  (A5)", "ka": "15 × 21 სმ  (A5)"},
    "ps_20x25": {"en": "20 × 25 cm  (8×10″)", "ka": "20 × 25 სმ  (8×10″)"},
    "ps_20x30": {"en": "20 × 30 cm  (8×12″)", "ka": "20 × 30 სმ  (8×12″)"},
    "ps_custom": {"en": "Custom size…", "ka": "საკუთარი ზომა…"},
    "ps_actual": {"en": "Actual size (from the file's dpi)", "ka": "რეალური ზომა (ფაილის dpi-დან)"},
    "pos_center": {"en": "Centre", "ka": "ცენტრი"},
    "pos_top_left": {"en": "Top-left corner", "ka": "ზედა მარცხენა კუთხე"},
    "photo_rotate": {"en": "Turn the photo to suit the paper", "ka": "ფოტოს შემობრუნება ფურცელზე მოსარგებად"},
    "photo_crop": {"en": "Crop the photo to the print size", "ka": "ფოტოს მოჭრა ბეჭდვის ზომაზე"},
    "photo_repeat": {"en": "Fill the sheet with copies", "ka": "ფურცლის შევსება ასლებით"},
    "tt_photo_size": {
        "en": "The paper size above is the print for 'Fill'. For a smaller print on a bigger sheet pick a size here.",
        "ka": "'შევსებისას' ბეჭდვის ზომა ზემოთ არჩეული ფურცლის ზომაა. პატარა ფოტოსთვის დიდ ფურცელზე აირჩიეთ ზომა აქ.",
    },
    "tt_photo_margin": {"en": "Empty border around the photo", "ka": "ცარიელი ველი ფოტოს გარშემო"},
    "tt_photo_rotate": {
        "en": "A landscape photo on portrait paper (or the other way round) is turned instead of cropped or shrunk",
        "ka": "ჰორიზონტალური ფოტო ვერტიკალურ ფურცელზე (და პირიქით) ბრუნდება და არ იჭრება და არ მცირდება",
    },
    "tt_photo_crop": {
        "en": "On: the photo fills the print size and the overflow is cut. Off: the whole photo sits inside it.",
        "ka": "ჩართული: ფოტო ზომას ავსებს და ზედმეტი იჭრება. გამორთული: მთელი ფოტო ზომაში ეტევა.",
    },
    "tt_photo_repeat": {
        "en": "Print as many copies of this size as fit on the sheet (e.g. two 10×15 on an A4)",
        "ka": "დაიბეჭდება ამ ზომის იმდენი ასლი, რამდენიც ფურცელზე ეტევა (მაგ. ორი 10×15 A4-ზე)",
    },
    "photo_na": {"en": "Photo mode works for images - open a photo.", "ka": "ფოტო-რეჟიმი სურათებისთვისაა - გახსენით ფოტო."},
    "photo_size_line": {"en": "Prints at {w} × {h} cm", "ka": "დაიბეჭდება {w} × {h} სმ-ზე"},
    "photo_dpi_good": {"en": "{dpi} dpi - sharp", "ka": "{dpi} dpi - მკვეთრი"},
    "photo_dpi_ok": {"en": "{dpi} dpi - fine for prints", "ka": "{dpi} dpi - ბეჭდვისთვის კარგია"},
    "photo_dpi_low": {"en": "{dpi} dpi - will look soft (small photo or big print)", "ka": "{dpi} dpi - ბუნდოვანი იქნება (პატარა ფოტო ან დიდი ბეჭდვა)"},
    "photo_cropped": {"en": "{pct}% of the photo is cut off at the edges", "ka": "ფოტოს {pct}% კიდეებზე იჭრება"},
    "photo_shrunk": {"en": "That size does not fit the paper - reduced to fit.", "ka": "ეს ზომა ფურცელზე არ ეტევა - შემცირდა."},
    "sent_photo": {"en": "Photo sent to the printer × {c}.", "ka": "ფოტო გაიგზავნა პრინტერზე × {c}."},
    # placeholder
    "placeholder": {
        "en": "Open files  or  drag & drop them here",
        "ka": "გახსენი ფაილები  ან  ჩააგდე აქ",
    },
    "formats": {
        "en": "PDF   ·   PNG / JPG / TIFF   ·   DOCX / XLSX / ODT",
        "ka": "PDF   ·   PNG / JPG / TIFF   ·   DOCX / XLSX / ODT",
    },
    # tooltips
    "tt_pages": {
        "en": "Pages to print, e.g. 1-3, 5, 8-10 (blank = all)",
        "ka": "დასაბეჭდი გვერდები, მაგ. 1-3, 5, 8-10 (ცარიელი = ყველა)",
    },
    "tt_collate": {
        "en": "Print 1,2,3 · 1,2,3 rather than 1,1 · 2,2 · 3,3",
        "ka": "ბეჭდე 1,2,3 · 1,2,3 და არა 1,1 · 2,2 · 3,3",
    },
    "tt_queue": {
        "en": "Files to print (Delete removes the selected one)",
        "ka": "დასაბეჭდი ფაილები (Delete შლის მონიშნულს)",
    },
    "tt_print_all": {"en": "Print the whole queue as one job", "ka": "მთელი რიგი ერთ დავალებად"},
    # status / dialogs
    "ready": {"en": "Ready", "ka": "მზადაა"},
    "loading": {"en": "Loading {name}…", "ka": "{name} იტვირთება…"},
    "loaded": {"en": "{name}  ·  {n} page(s)", "ka": "{name}  ·  {n} გვერდი"},
    "sent": {
        "en": "Sent to printer — {p} page(s), {nup}-up × {c} {cw}.",
        "ka": "გაიგზავნა პრინტერზე — {p} გვერდი, {nup}-up × {c} ასლი.",
    },
    "copy_word": {"en": "copy", "ka": "ასლი"},
    "copies_word": {"en": "copies", "ka": "ასლი"},
    "sent_batch": {
        "en": "Printed {f} file(s), {p} page(s).",
        "ka": "დაიბეჭდა {f} ფაილი, {p} გვერდი.",
    },
    "print_failed": {"en": "Print failed.", "ka": "ბეჭდვა ვერ მოხერხდა."},
    "cannot_open": {"en": "Cannot open", "ka": "ვერ გაიხსნა"},
    "load_failed": {"en": "Failed to load the PDF.", "ka": "PDF ვერ ჩაიტვირთა."},
    "bad_range_title": {"en": "Invalid page range", "ka": "მცდარი გვერდების დიაპაზონი"},
    "bad_range_msg": {
        "en": "Use formats like:  1-3, 5, 8-10\nLeave blank to print all pages.",
        "ka": "გამოიყენე ფორმატი:  1-3, 5, 8-10\nცარიელი = ყველა გვერდი.",
    },
    "no_pages_title": {"en": "No pages selected", "ka": "გვერდები არ არის არჩეული"},
    "no_pages_msg": {
        "en": "That range has no pages in 1–{n}.",
        "ka": "ამ დიაპაზონში 1–{n} გვერდი არ არის.",
    },
    "batch_error": {"en": "Batch error", "ka": "სერიული ბეჭდვის შეცდომა"},
    "nothing_title": {"en": "Nothing to print", "ka": "დასაბეჭდი არაფერია"},
    "nothing_msg": {
        "en": "No pages selected across the queue.",
        "ka": "რიგში არცერთი გვერდი არ არის არჩეული.",
    },
    # the print properties window
    "props_button": {"en": 'Print properties…', "ka": 'ბეჭდვის პარამეტრები…'},
    "props_title": {"en": 'Print properties', "ka": 'ბეჭდვის პარამეტრები'},
    "tt_props": {"en": 'Page, job and driver settings (paper type, quality, borderless, colour …)', "ka": 'გვერდის, დავალების და დრაივერის პარამეტრები (ქაღალდის ტიპი, ხარისხი, უჩარჩოო, ფერი …)'},
    "driver_none": {"en": 'Page settings. This printer offers no driver settings here (Linux / macOS with a driver is needed).', "ka": 'გვერდის პარამეტრები. ამ პრინტერს აქ დრაივერის პარამეტრები არ აქვს (საჭიროა Linux / macOS და დრაივერი).'},
    "tab_page": {"en": 'Page', "ka": 'გვერდი'},
    "tab_job": {"en": 'Job options', "ka": 'დავალება'},
    "tab_driver": {"en": 'Driver (advanced)', "ka": 'დრაივერი (დამატებითი)'},
    "driver_note": {"en": "The list comes from the printer's driver. It is remembered for this printer.", "ka": 'სია პრინტერის დრაივერიდან მოდის. ამ პრინტერისთვის დამახსოვრდება.'},
    "driver_other": {"en": 'Other', "ka": 'სხვა'},
    "props_reset": {"en": 'Defaults', "ka": 'საწყისი'},
    "cancel": {"en": 'Cancel', "ka": 'გაუქმება'},
    "custom_paper": {"en": 'Custom paper size', "ka": 'საკუთარი ქაღალდის ზომა'},
    "width": {"en": 'Width', "ka": 'სიგანე'},
    "height": {"en": 'Height', "ka": 'სიმაღლე'},
    "own_margins": {"en": 'Own margins', "ka": 'საკუთარი ველები'},
    "margin_left": {"en": 'Left', "ka": 'მარცხენა'},
    "margin_top": {"en": 'Top', "ka": 'ზედა'},
    "margin_right": {"en": 'Right', "ka": 'მარჯვენა'},
    "margin_bottom": {"en": 'Bottom', "ka": 'ქვედა'},
    "margins_note": {"en": 'For documents. Photo mode has its own margin.', "ka": 'დოკუმენტებისთვის. ფოტო რეჟიმს საკუთარი ველი აქვს.'},
    "page_layout": {"en": 'Page layout', "ka": 'გვერდების განლაგება'},
    "page_order": {"en": 'Order on a sheet', "ka": 'რიგი ფურცელზე'},
    "order_lrtb": {"en": 'Left to right, top to bottom', "ka": 'მარცხნიდან მარჯვნივ, ზემოდან ქვემოთ'},
    "order_rltb": {"en": 'Right to left, top to bottom', "ka": 'მარჯვნიდან მარცხნივ, ზემოდან ქვემოთ'},
    "order_tblr": {"en": 'Top to bottom, left to right', "ka": 'ზემოდან ქვემოთ, მარცხნიდან მარჯვნივ'},
    "order_tbrl": {"en": 'Top to bottom, right to left', "ka": 'ზემოდან ქვემოთ, მარჯვნიდან მარცხნივ'},
    "page_set": {"en": 'Page set', "ka": 'გვერდები'},
    "set_all": {"en": 'All pages', "ka": 'ყველა'},
    "set_odd": {"en": 'Odd pages', "ka": 'კენტი'},
    "set_even": {"en": 'Even pages', "ka": 'ლუწი'},
    "reverse": {"en": 'Reverse order', "ka": 'უკუღმა რიგით'},
    "job_control": {"en": 'Job control', "ka": 'დავალების მართვა'},
    "scheduled": {"en": 'Scheduled printing', "ka": 'ბეჭდვის დრო'},
    "hold_now": {"en": 'Print immediately', "ka": 'მაშინვე'},
    "hold_hold": {"en": 'Hold until released', "ka": 'შეჩერებული, სანამ არ გავუშვებ'},
    "hold_time": {"en": 'At this time', "ka": 'მითითებულ დროს'},
    "billing": {"en": 'Billing information', "ka": 'საბილინგო ინფორმაცია'},
    "priority": {"en": 'Job priority', "ka": 'პრიორიტეტი'},
    "banners": {"en": 'Banner pages', "ka": 'ბანერის გვერდები'},
    "banner_first": {"en": 'Start', "ka": 'დასაწყისში'},
    "banner_last": {"en": 'End', "ka": 'ბოლოში'},
    "banner_none": {"en": 'None', "ka": 'არცერთი'},
    "banner_standard": {"en": 'Standard', "ka": 'სტანდარტული'},
    "banner_unclassified": {"en": 'Unclassified', "ka": 'არაგასაიდუმლოებული'},
    "banner_confidential": {"en": 'Confidential', "ka": 'კონფიდენციალური'},
    "banner_classified": {"en": 'Classified', "ka": 'გასაიდუმლოებული'},
    "banner_secret": {"en": 'Secret', "ka": 'საიდუმლო'},
    "banner_topsecret": {"en": 'Top secret', "ka": 'სრულიად საიდუმლო'},
    "save_pdf": {"en": 'Save as PDF…', "ka": 'PDF-ად შენახვა…'},
    "pdf_saved": {"en": 'Saved: {path}', "ka": 'შენახულია: {path}'},
    "pdf_same": {"en": 'Choose another file: this one is the original.', "ka": 'აირჩიეთ სხვა ფაილი: ეს ორიგინალია.'},
    "driver_confirm": {"en": "Print on {printer}?\n\nCopies: {c}\nPaper: {paper}\n\n{settings}",
                       "ka": "დაიბეჭდოს {printer}-ზე?\n\nასლები: {c}\nქაღალდი: {paper}\n\n{settings}"},
}


class I18n:
    def __init__(self, lang: str = "en") -> None:
        self.lang = lang if lang in LANGUAGES else "en"

    def set_language(self, lang: str) -> None:
        if lang in LANGUAGES:
            self.lang = lang

    def t(self, key: str, **fmt) -> str:
        entry = TR.get(key)
        if not entry:
            return key
        text = entry.get(self.lang) or entry.get("en") or key
        return text.format(**fmt) if fmt else text
