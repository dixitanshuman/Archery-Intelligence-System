"""Re-apply every identity correction to the masters, in the order they depend on.

    python rebuild_identities.py             run the whole chain
    python rebuild_identities.py --dry-run   show what each step would do

Extraction writes what the document prints. Everything known about *who an
archer is* lives outside the documents - in four editable files - and has to be
re-applied whenever a document is re-extracted, because a fresh read carries
none of it.

Running the steps by hand went wrong twice: once when a re-extraction silently
reverted eight id corrections, and once when the leading zeros repaired by
``fix_ids`` came back. This runs them in the one order that works:

1. ``clean_master``    drop junk rows, fill an id from a matching name
2. ``fix_ids``         repair misread ids - dropped zeros, transposed digits
3. ``fix_athlete_ids`` reassign results filed under another archer's id
4. ``fill_blank_ids``  apply the operator's per-category identifications
5. ``map_kid_ids``     resolve Khelo India codes to AAI ids and fill them in

The order matters. ``clean_master`` fills ids by name and must run before the
repairs, or it fills from a name that is about to be corrected. ``fill_blank_ids``
runs after the repairs because its bracket veto checks the ids that are there by
then. ``map_kid_ids`` runs last because it only fills what is still blank.

Each step is the same tool you would run by hand; nothing is reimplemented here.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

_RULE = "=" * 78

PROJECT_ROOT = Path(__file__).resolve().parent

#: (script, arguments, what to type at its prompts, one line each).
#: ``clean_master`` asks three questions: whether to identify the remaining
#: names by hand (no - that is what blank_id_fills.csv is for), whether to
#: delete rows that still have no id (never - they are real results), and
#: whether to write.
STEPS: tuple[tuple[str, tuple[str, ...], str], ...] = (
    ("clean_master.py", (), "q\nno\nyes\n"),
    ("fix_ids.py", (), "yes\n"),
    ("fix_athlete_ids.py", (), ""),
    ("fill_blank_ids.py", (), ""),
    ("map_kid_ids.py", ("--apply",), ""),
)

#: Lines worth showing from each step's output. The tools are chatty and most of
#: it is per-row detail that belongs in the log rather than in a summary.
KEEP = (
    "Result:", "Wrote", "Repaired", "reassigned", "rows filled", "REFUSED",
    "resolved on three agreements", "unresolved", "master rows filled",
    "backed up", "NOTHING TO DO", "Left unchanged",
)


def run(script: str, arguments: tuple[str, ...], answers: str, *, dry_run: bool) -> int:
    """Run one tool, echoing the lines that matter. Returns its exit code."""
    command = [sys.executable, script, *arguments]
    if dry_run:
        command.append("--dry-run")
        answers = ""  # a dry run asks nothing

    print(f"\n{_RULE}\n  {' '.join([script, *arguments])}\n{_RULE}")
    completed = subprocess.run(
        command,
        input=answers,
        capture_output=True,
        text=True,
        cwd=PROJECT_ROOT,
        timeout=1800,
    )
    for line in (completed.stdout or "").splitlines():
        if any(marker in line for marker in KEEP):
            print(f"  {line.strip()}")
    if completed.returncode != 0:
        print(f"  ** exit code {completed.returncode}")
        for line in (completed.stderr or "").splitlines()[-6:]:
            print(f"  ** {line}")
    return completed.returncode


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument(
        "--dry-run", action="store_true", help="report each step, write nothing"
    )
    args = parser.parse_args(argv)

    failed: list[str] = []
    for script, arguments, answers in STEPS:
        if not (PROJECT_ROOT / script).exists():
            print(f"\n  {script}: not present, skipped")
            continue
        if run(script, arguments, answers, dry_run=args.dry_run) != 0:
            failed.append(script)

    print(f"\n{_RULE}")
    if failed:
        print(f"  CHAIN FINISHED WITH {len(failed)} FAILURE(S): {', '.join(failed)}")
    else:
        print("  CHAIN COMPLETE" + (" (dry run)" if args.dry_run else ""))
    print(_RULE)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
