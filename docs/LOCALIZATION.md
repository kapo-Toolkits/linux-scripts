# Localization

English (`en_US`) is the source language and the fallback. Georgian (`ka_GE`) is in
`linux_toolkit/resources/translations/linux_toolkit_ka_GE.ts` (Qt Linguist), compiled to `.qm`. On first start the system
language decides; the choice in Settings is remembered.

## Changing or adding sentences

1. Add the English sentence to `linux_toolkit/app/texts.py`; use it with `t("key", name=...)`.
2. `python3 scripts/translations.py` (updates `.ts`, compiles `.qm`).
3. Translate in Qt Linguist (`pyside6-linguist file.ts`), run the script again.
4. `python3 scripts/translations.py --check` must pass (CI).

## A new language

Add its code to `LANGUAGES` in `scripts/translations.py` and `core/settings.py`, its own name to `app/i18n.py`, translate
the new `.ts`, and add the language key to catalog names and descriptions.

## Not translated

Command output of package managers; publisher notes shown by some recipes (English); GIS program names; the v1 tools and
PrintHub use their own English / Georgian texts and their own language setting.
