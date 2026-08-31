"""Fill in answers to the clarification questions the last run recorded.

``main.py --no-interactive`` writes its questions to
``Logs/state/clarification_answers.json`` with an empty ``answer`` field, and a
later run picks up whatever has been filled in. This fills in the two kinds
that are settled, and leaves every other question alone for a person.

*Unreadable-column pages.* "... could not be read with confidence - the '1/8
EL' column has 13 archer(s) ... record this page as unread?" Answering ``yes``
does not delete anything: the column that could not be paired already yielded
no matches, and the rest of the page keeps its own. It records the problem as a
warning and lets the document finish, which is how the twenty-one questions of
this kind already on file were answered.

*Three scores read straight off page 42.* The chart prints 6 where OCR read 9 -
the same digit confusion three times in one document.

Nothing here is guessed: run with ``--dry-run`` first to see what it would do.
"""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

ANSWERS = Path("Logs/state/clarification_answers.json")

#: Score questions settled by reading the page, keyed by their question field.
#: All on 2nd NTPC National Ranking Archery Tournament - 2025, whose scan turns
#: a 6 into a 9 - three times on page 42 (Junior Recurve Men) and once on page
#: 6 (Senior Recurve Men). Each was checked against the chart and against who
#: went on to win: M#24 on page 6 reads "Neeraj chauhan 4 / Divyansh Kumar 6",
#: and Divyansh then wins M#31 to finish 13th.
SCORES: dict[str, str] = {
    "elimination_score_42_d5fc6101f467": "6",  # Bishal changmai v Navneet, M#1
    "elimination_score_42_19523c5aac44": "6",  # Aryan Rana v Krish Kumar, M#7
    "elimination_score_42_11efe8a266bf": "6",  # heman jasuja v Aryan Rana, M#27
    "elimination_score_6_abfcef8254ad": "6",   # Divyansh Kumar v Neeraj chauhan, M#24
    # Page 15, Sub Junior Compound Girls. Not a bad score but an invented
    # match: the row fuses Manpreet kaur's name, the 0 the chart prints for
    # Tejal Rajendra Salve's bye in M#1, Tejal's name and Nishtha gupta's 138.
    # The real M#2 is "Manpreet kaur 136 v Nishtha gupta 138", and M#9 confirms
    # it - Nishtha, not Manpreet, is the one who came through.
    "elimination_score_15_4e7e3b5b0ab4": "delete",
    # Page 32 of the July 2026 ranking tournament, Jr. Compound Women. M#27
    # prints "Chetnaben Sakara Rabari 12|53" against "Kumud Saini 7|148" - the
    # ranks are 12 and 7, the scores 53 and 148. Every other total in that
    # column is 143-146, so the 53 is not a total she shot. The operator's
    # decision is to take it as an absentee under the bye rule: her score is
    # not counted, and is recorded as 0.
    "elimination_score_32_78de29cca6a3": "0",
    # Page 10 of the April 2026 Khelo India final, Senior Recurve Women. M#2
    # prints "Charuta Mohan Kamalapur 6" over "Harpreet Kaur 32"; a set-point
    # match runs to 7, so the 32 is a misprint. The operator reads it as 2,
    # making the match 6-2 to Charuta, who goes on to finish 2nd.
    #
    # This answer only lands on Harpreet once _confirm stops exchanging the two
    # scores - it used to hand Charuta the 32 because it was the higher number.
    "elimination_score_10_98e72e86e420": "2",
    # Page 54 of the February 2025 ranking tournament, Junior Compound Women.
    # M#23 prints "Kumud Saini 144" over "Samiksha Manaktala 0", and Samiksha
    # is marked AB either side of it. By the operator's bye rule a compound
    # absentee is kept and scored 0, so the printed 0 stands.
    "elimination_score_54_acf3a81251d9": "0",
}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true",
                        help="report what would be answered, write nothing")
    parser.add_argument("--since", default="2026-08-19",
                        help="only answer questions first asked on this date")
    args = parser.parse_args()

    data = json.loads(ANSWERS.read_text(encoding="utf-8"))

    pages: list[str] = []
    scores: list[str] = []
    for value in data.values():
        if not isinstance(value, dict) or str(value.get("answer") or "").strip():
            continue
        if str(value.get("first_asked_at") or "")[:10] != args.since:
            continue
        field = str(value.get("field") or "")
        if field.startswith("elimination_page_"):
            pages.append(field)
            if not args.dry_run:
                value["answer"] = "yes"
        elif field in SCORES:
            scores.append(f"{field} -> {SCORES[field]}")
            if not args.dry_run:
                value["answer"] = SCORES[field]

    print(f"{len(pages)} unreadable-column page question(s) answered 'yes'")
    for field in pages:
        print(f"    {field}")
    print(f"{len(scores)} score question(s) answered from the chart")
    for line in scores:
        print(f"    {line}")

    still_open = sum(
        1
        for v in data.values()
        if isinstance(v, dict)
        and not str(v.get("answer") or "").strip()
        and str(v.get("first_asked_at") or "")[:10] == args.since
    )

    if args.dry_run:
        print("\n--dry-run: nothing written")
        return 0

    shutil.copy(ANSWERS, ANSWERS.with_suffix(".json.bak"))
    ANSWERS.write_text(
        json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"\nwritten; {still_open} question(s) from {args.since} left for a person")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
