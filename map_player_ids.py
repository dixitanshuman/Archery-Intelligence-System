"""Map World Archery player ids to AAI ids, then apply the mapping.

The international workbook stores each athlete's World Archery player id in the
``AAI_ID`` column, because that is the only identifier that feed publishes. This
walks the distinct player ids, asks you for the AAI number of each, records the
answers in their own workbook, and can then rewrite the international master so
both datasets key on the same id.

    python map_player_ids.py              # ask about anything unmapped, then apply
    python map_player_ids.py --list       # just show what is mapped and what is not
    python map_player_ids.py --apply-only # skip the questions, apply what is known

Type the digits only - ``AAI-`` is added for you. Where the player profile
roster holds exactly one athlete of that name, it is offered as a default you
can accept with Enter. The mapping workbook is saved after every answer, so
stopping half way never loses work.
"""

from __future__ import annotations

import argparse
import re
import shutil
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

from openpyxl import Workbook, load_workbook

from config import Settings
from utils.paths import long_path, path_exists

MAP_FILENAME = "player_id_map.xlsx"
ROSTER_FILENAME = "player_profile_master.xlsx"
INTERNATIONAL_FILENAME = "Master_Results_International.xlsx"

MAP_COLUMNS = ("player_id", "player_name", "aai_id", "source", "mapped_at")

_PUNCTUATION = re.compile(r"[^a-z0-9 ]+")
_WHITESPACE = re.compile(r"\s+")


def normalise_name(name: object) -> str:
    """Lowercase, punctuation-free, single-spaced - for comparing names."""
    text = _PUNCTUATION.sub(" ", str(name or "").strip().lower())
    return _WHITESPACE.sub(" ", text).strip()


def as_aai(value: str) -> str | None:
    """Turn typed digits into ``AAI-<digits>``, or ``None`` if unusable."""
    digits = re.sub(r"\D", "", value)
    return f"AAI-{digits}" if digits else None


# --- storage ---------------------------------------------------------------


def load_map(path: Path) -> dict[str, dict[str, Any]]:
    """Existing player_id -> record. Missing file means nothing mapped yet."""
    if not path_exists(path):
        return {}
    workbook = load_workbook(long_path(path), read_only=True)
    sheet = workbook.active
    rows = sheet.iter_rows(values_only=True)
    header = [str(h or "") for h in next(rows)]
    index = {name: header.index(name) for name in MAP_COLUMNS if name in header}
    mapping = {}
    for row in rows:
        pid = str(row[index["player_id"]] or "").strip()
        if pid:
            mapping[pid] = {k: row[i] for k, i in index.items()}
    workbook.close()
    return mapping


def save_map(path: Path, mapping: dict[str, dict[str, Any]]) -> None:
    """Write the mapping workbook, ordered by name for readability."""
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "PlayerIdMap"
    sheet.append(list(MAP_COLUMNS))
    for record in sorted(mapping.values(), key=lambda r: str(r.get("player_name") or "")):
        sheet.append([record.get(c) for c in MAP_COLUMNS])
    workbook.save(long_path(path))


def name_key(name: object) -> str:
    """A name reduced to its sorted words.

    World Archery and the domestic PDFs disagree on name order - "Dhiraj
    Bommadevara" against "Bommadevara Dhiraj" - so comparing sorted words
    matches the same athlete either way round.
    """
    return " ".join(sorted(normalise_name(name).split()))


def load_domestic(path: Path) -> tuple[dict[str, set[str]], dict[str, set[str]]]:
    """AAI ids from the domestic master, keyed by name and by sorted words."""
    if not path_exists(path):
        return {}, {}
    workbook = load_workbook(long_path(path), read_only=True)
    sheet = workbook["Master"]
    rows = sheet.iter_rows(values_only=True)
    header = [str(h or "") for h in next(rows)]
    try:
        id_at, name_at = header.index("AAI_ID"), header.index("Name")
    except ValueError:
        return {}, {}

    exact: dict[str, set[str]] = defaultdict(set)
    loose: dict[str, set[str]] = defaultdict(set)
    for row in rows:
        aai = str(row[id_at] or "").strip().upper()
        name = row[name_at]
        if not aai.startswith("AAI-") or not name:
            continue
        exact[normalise_name(name)].add(aai)
        loose[name_key(name)].add(aai)
    workbook.close()
    return exact, loose


def auto_map(
    unmapped: dict[str, dict[str, Any]],
    sources: list[tuple[str, dict[str, set[str]], bool]],
    mapping: dict[str, dict[str, Any]],
) -> tuple[int, dict[str, set[str]]]:
    """Fill in every player whose name matches exactly one AAI id.

    *sources* are tried in order, each as (label, index, use_sorted_words). A
    name matching several ids is never guessed at - it is returned for the
    operator to settle.
    """
    matched = 0
    ambiguous: dict[str, set[str]] = {}

    for pid, info in sorted(unmapped.items(), key=lambda kv: kv[1]["name"]):
        for label, index, loose in sources:
            key = name_key(info["name"]) if loose else normalise_name(info["name"])
            candidates = index.get(key, set())
            if len(candidates) == 1:
                mapping[pid] = {
                    "player_id": pid,
                    "player_name": info["name"],
                    "aai_id": next(iter(candidates)),
                    "source": label,
                    "mapped_at": datetime.now().isoformat(timespec="seconds"),
                }
                matched += 1
                break
            if len(candidates) > 1:
                ambiguous[info["name"]] = candidates
                break

    return matched, ambiguous


def load_roster(path: Path) -> dict[str, set[str]]:
    """normalised player name -> AAI ids, from the profile roster."""
    if not path_exists(path):
        return {}
    workbook = load_workbook(long_path(path), read_only=True)
    sheet = workbook[workbook.sheetnames[0]]
    rows = sheet.iter_rows(values_only=True)
    header = [str(h or "").strip().lower() for h in next(rows)]
    try:
        id_at, name_at = header.index("aai_member_id"), header.index("player_name")
    except ValueError:
        return {}
    by_name: dict[str, set[str]] = defaultdict(set)
    for row in rows:
        aai = str(row[id_at] or "").strip().upper()
        name = normalise_name(row[name_at])
        if aai and name:
            by_name[name].add(aai)
    workbook.close()
    return by_name


# --- the international workbook -------------------------------------------


def read_players(path: Path) -> dict[str, dict[str, Any]]:
    """Distinct player ids in the international master, with a name and count."""
    workbook = load_workbook(long_path(path), read_only=True)
    sheet = workbook["Master"]
    rows = sheet.iter_rows(values_only=True)
    header = [str(h or "") for h in next(rows)]
    id_at, name_at = header.index("AAI_ID"), header.index("Name")

    players: dict[str, dict[str, Any]] = {}
    for row in rows:
        pid = str(row[id_at] or "").strip()
        name = str(row[name_at] or "").strip()
        if not pid or not name:
            continue  # marker rows carry no athlete
        entry = players.setdefault(pid, {"name": name, "rows": 0})
        entry["rows"] += 1
    workbook.close()
    return players


def apply_mapping(path: Path, mapping: dict[str, dict[str, Any]]) -> tuple[int, int]:
    """Rewrite AAI_ID from player id to AAI id. Returns (changed, unmapped)."""
    workbook = load_workbook(long_path(path))
    sheet = workbook["Master"]
    rows = [list(r) for r in sheet.iter_rows(values_only=True)]
    header = rows[0]
    id_at, name_at = header.index("AAI_ID"), header.index("Name")

    # Keep the World Archery id rather than losing it.
    if "wa_player_id" not in header:
        header.append("wa_player_id")
        for row in rows[1:]:
            row.append(None)
    wa_at = header.index("wa_player_id")

    changed = unmapped = 0
    for row in rows[1:]:
        pid = str(row[id_at] or "").strip()
        if not pid or not row[name_at]:
            continue
        if pid.upper().startswith("AAI-"):
            continue  # already mapped by an earlier run
        record = mapping.get(pid)
        if not record or not record.get("aai_id"):
            unmapped += 1
            continue
        row[wa_at] = pid
        row[id_at] = record["aai_id"]
        changed += 1

    backup = path.with_name(path.stem + ".before-idmap.xlsx")
    shutil.copy2(long_path(path), long_path(backup))
    sheet.delete_rows(1, sheet.max_row)
    for row in rows:
        sheet.append(row)
    workbook.save(long_path(path))
    print(f"   backed up to {backup.name}")
    return changed, unmapped


# --- asking ----------------------------------------------------------------


def ask(
    pending: list[tuple[str, dict[str, Any]]],
    hints: list[tuple[str, dict[str, set[str]], bool]],
    mapping: dict[str, dict[str, Any]],
    map_path: Path,
) -> int:
    """Walk the unmapped players, one at a time."""
    print(
        f"\n{len(pending)} player ids need an AAI id.\n"
        "Type the number only - AAI- is added for you.\n"
        "Enter accepts a suggestion when shown, otherwise skips. 'q' stops.\n"
    )

    answered = 0
    for position, (pid, info) in enumerate(pending, start=1):
        # Gather every id anyone knows for this name, so an ambiguous case
        # shows its options rather than just refusing to guess.
        candidates: set[str] = set()
        label = ""
        for source_label, index, loose in hints:
            key = name_key(info["name"]) if loose else normalise_name(info["name"])
            found = index.get(key, set())
            if found:
                candidates |= found
                label = label or source_label

        suggestion = next(iter(candidates)) if len(candidates) == 1 else None
        hint = ""
        if suggestion:
            hint = f"   [Enter = {suggestion} from {label}]"
        elif candidates:
            hint = f"   [{label} has {', '.join(sorted(candidates))} - pick one]"

        print(f"\n{position}/{len(pending)}  player {pid}  {info['name']}  "
              f"({info['rows']} rows){hint}")

        try:
            reply = input("   AAI- ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break

        if reply.lower() in {"q", "quit", "stop"}:
            print("   Stopping; the rest stay unmapped.")
            break

        if not reply:
            if not suggestion:
                continue
            aai, source = suggestion, "roster"
        else:
            aai, source = as_aai(reply), "manual"
            if not aai:
                print("   Not a number; skipped.")
                continue

        mapping[pid] = {
            "player_id": pid,
            "player_name": info["name"],
            "aai_id": aai,
            "source": source,
            "mapped_at": datetime.now().isoformat(timespec="seconds"),
        }
        save_map(map_path, mapping)  # saved immediately, so nothing is lost
        answered += 1
        print(f"   -> {aai}")

    return answered


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--list", action="store_true", help="show status, ask nothing")
    parser.add_argument("--apply-only", action="store_true", help="skip the questions")
    args = parser.parse_args(argv)

    settings = Settings.from_env()
    results = settings.paths.master_excel_path.parent
    international = results / INTERNATIONAL_FILENAME
    map_path = results / MAP_FILENAME

    if not path_exists(international):
        print(f"No international workbook at {international}")
        return 1

    players = read_players(international)
    mapping = load_map(map_path)
    roster = load_roster(results / ROSTER_FILENAME)

    exact: dict[str, set[str]] = {}
    loose: dict[str, set[str]] = {}
    unmapped = {p: i for p, i in players.items() if p not in mapping}
    print(f"{len(players)} distinct player ids in {international.name}")
    print(f"{len(mapping)} already mapped, {len(unmapped)} to go")
    if roster:
        print(f"roster loaded: {len(roster)} distinct names available as suggestions")

    # Match against the domestic master first - those AAI ids came from the same
    # federation's own documents, so they are the strongest evidence available.
    if unmapped and not args.apply_only:
        exact, loose = load_domestic(settings.paths.master_excel_path)
        if exact:
            print(f"\nAuto-matching against {settings.paths.master_excel_path.name} "
                  f"({len(exact)} names)...")
            matched, ambiguous = auto_map(
                unmapped,
                [("domestic-name", exact, False), ("domestic-name-reordered", loose, True)],
                mapping,
            )
            if matched:
                save_map(map_path, mapping)
            unmapped = {p: i for p, i in players.items() if p not in mapping}
            print(f"   matched {matched}; {len(unmapped)} still unmapped")
            if ambiguous:
                print(f"   {len(ambiguous)} name(s) matched several ids and were left "
                      "for you:")
                for name, ids in list(ambiguous.items())[:6]:
                    print(f"      {name[:30]:32s} {sorted(ids)}")

    if args.list:
        for pid, info in sorted(unmapped.items(), key=lambda kv: kv[1]["name"]):
            print(f"   {pid:>8}  {info['name'][:34]:36s} {info['rows']:3d} rows")
        return 0

    if unmapped and not args.apply_only:
        pending = sorted(unmapped.items(), key=lambda kv: kv[1]["name"])
        hints = [
            ("domestic master", exact, False),
            ("domestic master", loose, True),
            ("roster", roster, False),
        ]
        answered = ask(pending, hints, mapping, map_path)
        print(f"\nMapped this session: {answered}")
        print(f"Mapping saved to {map_path.name}")

    if not mapping:
        print("\nNothing mapped yet - nothing to apply.")
        return 0

    reply = input(f"\nApply the mapping to {international.name}? [yes/no]: ").strip().lower()
    if reply not in {"y", "yes"}:
        print("Left unchanged.")
        return 0

    changed, still = apply_mapping(international, mapping)
    print(f"   {changed} rows now carry an AAI id; {still} rows still unmapped")
    print("   the World Archery id is preserved in the wa_player_id column")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
