# Languages

One file per language: English on the left, the translation on the right. German is in `src/i18n.py`.

The translations in this folder were made with the help of AI and not yet checked by native speakers. Corrections are
very welcome, as a pull request or an issue: change only the text on the right.

- Keep `%s`, `%d` and the like, in the same order, and `\\n` for a new line.
- Names of the fields in the editor (Mute, Hold, Volume …) have room for about 10 letters.
- A missing text stays English. `python src/i18n.py` checks all files.

A new language: copy a file, translate it and add it to `LANGUAGES` in `src/i18n.py`.
