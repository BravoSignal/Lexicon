# Lexicon overlay (first version, tested in a Chrome text field and in Notepad)

German proofreading in other Windows programs: red lines, a badge and a card.
Uses LanguageTool only, no AI model yet.

Needs Python 3 and Java 17 or newer. Start `start-overlay.bat`.

- Hover over the badge for the list, "Alle annehmen" and "Rückgängig".
- Ctrl+Alt+K corrects the selected text (one paragraph) where no lines appear.
- Password fields are never read. Excluded programs and the dictionary are in
  `%APPDATA%\Lexicon\overlay.json`.
- Programs with administrator rights cannot be reached.
