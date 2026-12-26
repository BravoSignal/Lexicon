"""Run the German sentences through LanguageTool. Start from backend/."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import languagetool  # noqa: E402

data = json.loads(
    (Path(__file__).parent / "fixtures" / "german_sentences.json").read_text("utf-8")
)
found = 0
for case in data["errors"]:
    matches = languagetool.check_text(case["text"], "de-DE")
    fixes = []
    for match in matches:
        start, end = match["offset"], match["offset"] + match["length"]
        for value in match["replacements"][:1]:
            fixes.append(case["text"][:start] + value + case["text"][end:])
    if any(case["expected"] in fix for fix in fixes):
        found += 1
    else:
        print("missed:", case["text"])
flagged = 0
for text in data["clean"]:
    matches = languagetool.check_text(text, "de-DE")
    if matches:
        flagged += 1
        print("false flag:", text, [m["rule"]["id"] for m in matches])
languagetool.close_tool()
print(f"found {found}/{len(data['errors'])}, false flags {flagged}/{len(data['clean'])}")
