"""Replay saved generations through the app's final checks without loading weights."""

import json
from pathlib import Path

from question_model import fits_card


def grade(report):
    count = 0
    for item in report["predictions"]:
        fields = dict(line.split(": ", 1) for line in item["input"].splitlines())
        earlier = fields["Earlier questions"]
        accepted = fits_card(
            item["prediction"],
            fields["Topic"],
            fields["Difficulty"],
            fields["Reference"],
            [] if earlier == "None" else earlier.split(" | "),
        )
        item["checks"]["eligible_for_display"] = accepted
        count += int(accepted)
    report["passing"]["eligible_for_display"] = count


if __name__ == "__main__":
    for name in ("baseline", "evaluation"):
        file = Path("artifacts") / (name + ".json")
        report = json.loads(file.read_text(encoding="utf-8"))
        grade(report)
        print(name, report["passing"])
        file.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
