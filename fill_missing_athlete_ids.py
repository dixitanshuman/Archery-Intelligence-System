"""Identify the archers no rule inside the workbooks could.

Every id here comes from a document, not from a resemblance. Three documents in
this corpus print no AAI number at all - the 38th National Games, the two Khelo
India games - and the round robin sheets print none either, so an archer who
appears only in one of them has nothing to join on. The fix is to look them up
somewhere that *does* print a number: their own competition's start list where
there is one, and the rest of the corpus where there is not.

The evidence recorded against each decision is one of four kinds.

**Its own start list.** The strongest. The round robin archers and the one
unidentified elimination slot were all settled this way: the pool sheet says
``Pawan RSPB`` and page 4 of the same PDF says ``AAI-5528 Pawan RSPB``. The unit
matches, so there is nothing to weigh up.

**The corpus, unanimously.** Where the archer's own document prints no numbers,
every other document that names them does. ``Purvasha Sudhir Shende`` is printed
against ``AAI-1386`` on 59 lines of 14 documents and against nothing else, so
the name is unique in the corpus and the id is not a guess.

**Name, gender and birth year.** The rule ``map_kid_ids.py`` already uses. A
Khelo India code carries the archer's gender and birth year, and a candidate is
only accepted when the roster agrees on both.

**Name, state and date of birth.** For the five National Games archers nothing
else prints. Worth recording *why* the existing date-of-birth matcher missed
them: every roster date of birth in this set is exactly one day earlier than the
document's - ``Ansh Singh Tanwar 26.02.2008`` against a roster ``2008-02-25`` -
across all nine that could be checked. That is a systematic off-by-one in the
roster, not nine coincidences, and it is why an exact date match found nothing.

Names are repaired alongside, where a scan damaged them badly enough that
nothing could match: ``S h e kh er Vai d wan`` is Shekher Vaidwan and the
document says so. One score is corrected for the same reason - the row read
``2`` for a first half of ``352`` and totalled 351 against a printed 701.

    python fill_missing_athlete_ids.py --dry-run
    python fill_missing_athlete_ids.py
"""

from __future__ import annotations

import argparse
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

from openpyxl import load_workbook

from database.loader import clean_text, name_key


@dataclass(frozen=True)
class Decision:
    """One archer, in one document, and the id the evidence gives them."""

    document: str          #: a fragment of the source file name
    printed: str           #: the name as the workbook holds it
    aai_id: str
    corrected: str | None  #: a repaired spelling, where the scan damaged one
    evidence: str


#: The 38th National Games prints no AAI numbers. Every id below is the one the
#: rest of the corpus prints against this name, and no other.
NATIONAL_GAMES = "38th National Games"
KHELO_UNIVERSITY = "KHELO INDIA UNIVERSITY GAMES"
KHELO_YOUTH = "KHELO INDIA YOUTH GAMES"
ASSESSMENT = "Assessment Trail"

DECISIONS: list[Decision] = [
    # -- 38th National Games ------------------------------------------------
    Decision(NATIONAL_GAMES, "Ansh Singh Tanwar", "AAI-8979", None,
             "printed against this name on 42 lines of 12 documents, and no other id"),
    Decision(NATIONAL_GAMES, "Bhagora Bhargaviben Vargishkuma22.09.2004 Gujarat",
             "AAI-4003", "Bhagora Bhargaviben Vargishkumar",
             "68 lines of 16 documents; the start list gives the full name and date"),
    Decision(NATIONAL_GAMES, "Madhura Shailendra Dhamangaonkar", "AAI-0051", None,
             "69 lines of 13 documents, roster 'Madhura Dhamangaonkar', Maharashtra"),
    Decision(NATIONAL_GAMES, "MadhuravarshiniMuruganantham", "AAI-4226",
             "Madhuravarshini Muruganantham",
             "63 lines of 15 documents; roster Madhuravarshini, Tamilnadu, born 2007"),
    Decision(NATIONAL_GAMES, "Mdh a uravars hii Mn uruganan th am", "AAI-4226",
             "Madhuravarshini Muruganantham",
             "the same archer as the qualification row above, shredded differently "
             "by the same scan; the bracket names her opponent Pragati"),
    Decision(NATIONAL_GAMES, "P u r v ashaS u dhirShende e", "AAI-1386",
             "Purvasha Sudhir Shende",
             "59 lines of 14 documents; the start list prints the undamaged name"),
    Decision(NATIONAL_GAMES, "ParneetKaur", "AAI-2068", "Parneet Kaur",
             "three Parneet Kaurs are registered; only AAI-2068 is Punjab and born "
             "2005-04-10, a day off the document's 11.04.2005"),
    Decision(NATIONAL_GAMES, "Premilaben Baria", "AAI-5687", None,
             "roster 'Baria premilaben', Gujarat, born 1999-03-31 against the "
             "document's 01.04.1999"),
    Decision(NATIONAL_GAMES, "Production Borgoyari", "AAI-4166", None,
             "roster 'Production Borgoyary', Assam, born 2002-09-10 against 11.09.2002"),
    Decision(NATIONAL_GAMES, "Rairoth Saimourya", "AAI-3889", None,
             "roster 'RAIROOTH SAIMOURYA', Andhra Pradesh, born 2007-04-26 "
             "against 27.04.2007"),
    Decision(NATIONAL_GAMES, "S h e kh er Vai d wan", "AAI-4022", "Shekher Vaidwan",
             "33 lines of 10 documents, one of them a start list reading "
             "'AAI-4022 Shekher Vaidwan SSCB'"),
    Decision(NATIONAL_GAMES, "Sharanya Shailesh Ambre", "AAI-3768", None,
             "23 lines of 8 documents; roster 'Sharanya ambre', Goa, born 2006-03-23 "
             "against 24.03.2006"),
    Decision(NATIONAL_GAMES, "SiddharthDudhwal", "AAI-3564", "Siddharth Dudhwal",
             "18 lines of 7 documents; roster 'Siddharth dudhwal', Rajasthan"),
    Decision(NATIONAL_GAMES, "Taviya Nitinbhai Bhanabhai", "AAI-012342", None,
             "roster 'TAVIYA NITIN', Gujarat, born 2006-07-03 against 04.07.2006"),
    Decision(NATIONAL_GAMES, "TejbeersinghCharankamaljeetsinghJ 17.06.2004 Maharashtra",
             "AAI-5219", "Tejbeersingh Charankamaljeetsingh Jahagirdar",
             "61 lines of 13 documents; roster 'Tejbeer Singh Jahagirdar', "
             "Maharashtra, born 2004-06-16 against 17.06.2004"),
    Decision(NATIONAL_GAMES, "V Sharada", "AAI-4420", None,
             "roster 'Vemunuri sharada' - the V is the surname - Telangana, born "
             "1993-01-22 against 23.01.1993"),

    # -- Khelo India University Games ---------------------------------------
    # These print a Khelo India code instead of a number. The code carries the
    # archer's gender and birth year, so every match below is checked against
    # both rather than taken on the name.
    Decision(KHELO_UNIVERSITY, "Aditya Jadhav", "AAI-0265", None,
             "roster 'ADITYA MAHADEV JADHAV'; KID ARAA306M04 says Male, born 2004, "
             "and the roster agrees"),
    Decision(KHELO_UNIVERSITY, "Akhilesh Rajesh Bhosale", "AAI-7057", None,
             "roster 'Akhilesh Bhosale', Maharashtra; ARAA040M01 Male 2001 agrees"),
    Decision(KHELO_UNIVERSITY,
             "Bhagora Bhargavi Vargishkumar Hemchandracharya North University, Gujarat",
             "AAI-4003", "Bhagora Bhargavi Vargishkumar",
             "68 lines of 20 documents; ARAA162F04 Female 2004 agrees with the roster"),
    Decision(KHELO_UNIVERSITY,
             "dnyaneshwari dnyandev gadadhe Savitribai Phule Pune University, MS",
             "AAI-0331", "dnyaneshwari dnyandev gadadhe",
             "76 lines of 20 documents; ARAA282F06 Female 2006 agrees"),
    Decision(KHELO_UNIVERSITY, "HarpreetSingh Maan", "AAI-4766", "Harpreet Singh Maan",
             "ARAA298M03 Male 2003 agrees with the roster's Harpreet Singh Maan"),
    Decision(KHELO_UNIVERSITY, "Harshwardh Ramesh Ingle", "AAI-8614", None,
             "roster 'Harshawardhan Ramesh Ingle', Maharashtra; ARAA399M06 agrees"),
    Decision(KHELO_UNIVERSITY, "Madhuravarshini .M", "AAI-4226", None,
             "roster Madhuravarshini, Tamilnadu; ARAA130F07 Female 2007 agrees"),
    Decision(KHELO_UNIVERSITY, "Mahek Pathan", "AAI-0339", None,
             "roster 'PATHAN MAHEK JAKIRKHAN', Maharashtra; ARAA113F01 agrees"),
    Decision(KHELO_UNIVERSITY,
             "Prathamesh Bhalchandra Fuge Savitribai Phule Pune University, MS",
             "AAI-0053", "Prathamesh Bhalchandra Fuge",
             "53 lines of 14 documents; ARAA285M02 Male 2002 agrees"),
    Decision(KHELO_UNIVERSITY, "Pruthviraj", "AAI-3789", None,
             "roster 'Rathod pruthviraj Hardevsinh', Gujarat; ARAA400M06 agrees, and "
             "his brother Parthivraj is the next entry on the same sheet"),
    Decision(KHELO_UNIVERSITY, "Rathod Parthivraj", "AAI-3788", None,
             "roster 'Rathod parthivrajsinh hardevsinh', Gujarat; ARAA401M06 agrees"),
    Decision(KHELO_UNIVERSITY, "Riddhi Vinodrao Pote", "AAI-1840", None,
             "roster 'Riddhi vinod pote'; her sister 'Siddhi Vinod pote' AAI-1841 "
             "shares the birthday, and the first name separates them"),
    Decision(KHELO_UNIVERSITY, "SAKSHEE SUNIL EDAKE", "AAI-8783", None,
             "13 lines of 5 documents; roster 'Sakshee sunil edakde', ARAA163F05 agrees"),
    Decision(KHELO_UNIVERSITY, "Tejbeersingh Singh Jahagirdar", "AAI-5219", None,
             "roster 'Tejbeer Singh Jahagirdar', Maharashtra; ARAA059M04 agrees"),
    Decision(KHELO_UNIVERSITY,
             "Vaishnavee Vishwambhar UbaleSavitribai Phule Pune University, MS",
             "AAI-5998", "Vaishnavee Vishwambhar Ubale",
             "roster 'UBALE VAISHNAVEE VISHWAMBHAR'; ARAA137F02 Female 2002 agrees"),
    Decision(KHELO_UNIVERSITY, "YADAV PREETI PARASNATH", "AAI-3734", None,
             "33 lines of 13 documents as 'YADAV PREETI'; ARAA124F01 agrees"),
    Decision(KHELO_UNIVERSITY, "ZALA RAJPALSINH DEVENDRAASINH", "AAI-3746", None,
             "roster 'Zala Rajpalsinh devendrasinh', Gujarat; ARAA402M06 agrees"),

    # -- Khelo India Youth Games --------------------------------------------
    Decision(KHELO_YOUTH, "Dhron T Gupta", "AAI-014667", None,
             "roster 'Dhron gupta', Daman & Diu; ARAA265M10 Male 2010 agrees"),
    Decision(KHELO_YOUTH, "Unnati Patel", "AAI-014666", None,
             "roster 'Unnati Jagdish Patel', Daman & Diu - the next number along "
             "from the same contingent; ARAA107F12 Female 2012 agrees"),

    # -- Assessment Trail ---------------------------------------------------
    # The id column bled into the name column: the page reads
    # '48 C AAI-55.8 Aman 10.04.2005 Jainder Haryana 314 314 628'.
    Decision(ASSESSMENT, "AAI-55.8", "AAI-5508", "Aman",
             "'AAI-55.8' is AAI-5508 with the middle zero read as a full stop; the "
             "roster holds Aman, Haryana, born 2005-04-09 against the page's 10.04.2005"),
    Decision(ASSESSMENT, "C AAI-55.8", "AAI-5508", "Aman",
             "the same archer read a second time off the two-round table, where the "
             "target letter came through as well; a reprint of the row above"),

    # -- Round robin, from each competition's own start list -----------------
    Decision("Selection Trial for the Asian Archery Championship", "Pawan",
             "AAI-5528", None, "the start list reads 'AAI-5528 Pawan RSPB'"),
    Decision("Selection Trial for the Indian Compound Archery Team", "Rajat Chauhan",
             "AAI-1488", None, "'AAI-1488 Rajat Chauhan Rajasthan' on the start list"),
    Decision("Selection Trial for the Junior & Cadet", "Aman Singh yadav",
             "AAI-8802", None, "'AAI-8802 Aman Singh yadav Uttar Pradesh'"),
    Decision("Selection Trial for the Junior & Cadet", "Rampal Choudhary",
             "AAI-3220", None, "'AAI-3220 Rampal Choudhary Rajasthan'"),
    Decision("Selection Trial for the Senior Archery Team", "Amandeep Kaur",
             "AAI-3327", None, "'AAI-3327 Amandeep Kaur Rajasthan'"),
    Decision("Selection Trial for the Senior Archery Team", "Hritik Sharma Jammu",
             "AAI-0595", "Hritik Sharma",
             "'AAI-0595 Hritik Sharma Jammu & Kashmir' - the pool sheet split his "
             "state across the name and unit columns"),
    Decision("Selection Trial for the Senior Archery Team", "Kulwinder Singh",
             "AAI-6536", None, "'AAI-6536 Kulwinder Singh RSPB'"),
    Decision("Selection Trial for the Senior Archery Team", "Rahul",
             "AAI-3508", None,
             "'AAI-3508 Rahul SSCB' - six Rahuls shot this trial and only this one "
             "is SSCB, which is the unit the pool table gives"),
    Decision("Selection Trial for the Senior Archery Team", "Rajat Chauhan",
             "AAI-1488", None, "'AAI-1488 Rajat Chauhan Rajasthan'"),
    Decision("Selection Trial for the Senior Archery Team", "Sachin Vedwan",
             "AAI-6542", None, "'AAI-6542 Sachin Vedwan Mizoram'"),
    Decision("Selection Trial for the Senior Archery Team", "Sahil Rajesh Jadhav",
             "AAI-0137", None, "'AAI-0137 Sahil Rajesh Jadhav Maharashtra'"),
    Decision("Selection Trial for the World Cup Stage - 4", "Sahil Rajesh Jadhav",
             "AAI-0137", None, "'AAI-0137 Sahil Rajesh Jadhav Maharashtra'"),
    Decision("Selection Trials for Junior & Sub-Junior", "Drishti",
             "AAI-0870", None, "'AAI-0870 Drishti Delhi'"),
    Decision("Selection Trials for Junior & Sub-Junior", "Jagdish Dipak Bhitade",
             "AAI-019213", None, "'AAI-019213 Jagdish Dipak Bhitade Maharashtra'"),
    Decision("Selection Trials for Junior & Sub-Junior", "Rahul Meena",
             "AAI-020808", None,
             "'AAI-020808 Rahul Meena Rajasthan' - not the AAI-6803 or AAI-5785 the "
             "roster offers, both of them different Rahul Meenas"),

    # -- The one unidentified elimination slot -------------------------------
    # Two archers of this name shot this competition and the roster cannot
    # separate them. The bracket can: it prints the state.
    Decision("1st NTPC National Ranking Archery Tournament - 2026", "Harsh kumar",
             "AAI-3118", None,
             "the R16 line reads '8 Harsh kumar Chandigarh 8 145', and the ranking "
             "page reads '11A AAI-3118 Harsh kumar 04.01.2007 Anil Kumar Chandigarh "
             "12'. The other Harsh Kumar at this competition is AAI-4844, Rajasthan"),
    Decision("4th NTPC National Ranking Archery Tournament - 2026", "Harsh kumar",
             "AAI-3118", None,
             "'3A AAI-3118 Harsh kumar 04.01.2007 Anil Kumar Chandigarh 5' on the "
             "junior compound ranking page"),

    # -- The senior nationals' one unidentified VBF archer --------------------
    # The Shillong result sheet prints no AAI number for the recurve women and
    # spells her a letter short. Everything else about the row is hers: the
    # start list on page 9 enters 'TAMNNA DESHWA AAISCB', the team sheet on
    # page 30 gives her state, and the roster has exactly one Tamnna Deshwal.
    # The spelling is deliberately left as the sheet prints it. The report
    # generator re-reads this PDF and adopts the master's identifiers by
    # matching name, event, distance and total together, so repairing the name
    # here would break that join and leave her unidentified in the report -
    # which is the one thing this decision exists to fix.
    Decision("33rd_NTPC_Senior_Indian_Round", "TAMNNA DESHWA",
             "AAI-0995", None,
             "page 30 reads 'TAMNNA DESHWA Haryana' and the roster has one "
             "Tamnna Deshwal, AAI-0995, Haryana; she is on the VBF squad that "
             "travelled to Shillong and the tour and physiotherapy reports both "
             "count 13 athletes against the 12 this document could identify"),
]

#: A score the same scan damage got wrong. Both the ranking page and the
#: two-round table print 352 349 701; the workbook read the first half as 2.
SCORE_FIX = (NATIONAL_GAMES, "S h e kh er Vai d wan", (352, 349, 701))

SHEETS: list[tuple[str, str, list[tuple[str, str]]]] = [
    ("Results/Master_Results.xlsx", "Master", [("AAI_ID", "Name")]),
    ("Results/Master_Results_Elimination.xlsx", "Matches",
     [("aai-id1", "archer1"), ("aai-id2", "archer2"), ("aai-winner", "winner")]),
    ("Results/Master_Results_Elimination.xlsx", "Final Ranks",
     [("AAI ID", "Athlete Name")]),
    ("Results/Master_Results_RoundRobin.xlsx", "Round Robin", [("AAI_ID", "Name")]),
    ("Results/Master_Results_RoundRobin.xlsx", "Round Robin Standings",
     [("AAI_ID", "Name")]),
]

SUFFIX = ".before-idfill.xlsx"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    # (document fragment, name key) -> decision. A name is only ever filled in
    # the document the evidence came from.
    lookup: dict[tuple[str, str], Decision] = {
        (d.document, name_key(d.printed)): d for d in DECISIONS
    }
    used: set[tuple[str, str]] = set()
    filled = renamed = scores = 0
    touched: dict[str, int] = {}

    for path_text, sheet_name, columns in SHEETS:
        path = Path(path_text)
        if not path.exists():
            continue
        book = load_workbook(path)
        sheet = book[sheet_name]
        head = [str(c.value).strip() if c.value is not None else "" for c in sheet[1]]
        at = {name: i for i, name in enumerate(head)}
        if "source_file" not in at:
            book.close()
            continue

        changed = 0
        for row in sheet.iter_rows(min_row=2):
            source = clean_text(row[at["source_file"]].value) or ""
            for id_column, name_column in columns:
                if id_column not in at or name_column not in at:
                    continue
                printed = clean_text(row[at[name_column]].value)
                if not printed:
                    continue
                key = name_key(printed)
                found = next(
                    (lookup[(fragment, k)] for fragment, k in lookup
                     if k == key and fragment in source),
                    None,
                )
                if found is None:
                    continue
                used.add((found.document, key))
                if not clean_text(row[at[id_column]].value):
                    row[at[id_column]].value = found.aai_id
                    filled += 1
                    changed += 1
                if found.corrected and printed != found.corrected:
                    row[at[name_column]].value = found.corrected
                    renamed += 1
                    changed += 1
                if (found.document, name_key(SCORE_FIX[1])) == (SCORE_FIX[0], key) \
                        and "Total" in at:
                    one, two, total = SCORE_FIX[2]
                    row[at["Score 1"]].value = one
                    row[at["Score 2"]].value = two
                    row[at["Total"]].value = total
                    scores += 1
                    changed += 1
        if changed:
            touched[f"{path.name}::{sheet_name}"] = changed
            if not args.dry_run:
                backup = path.with_name(path.stem + SUFFIX)
                if not backup.exists():
                    shutil.copy(path, backup)
                book.save(path)
        book.close()

    if args.dry_run:
        for (document, _), decision in sorted(
            lookup.items(), key=lambda item: (item[0][0], item[1].printed)
        ):
            print(f"   {decision.printed[:44]:46} -> {decision.aai_id:11} "
                  f"{decision.evidence}")
        print()
    for where, count in touched.items():
        print(f"   {where:52} {count:>5} cell(s)")
    # A decision that matches nothing is either already applied - the name was
    # repaired on an earlier run and no longer reads as the damaged form - or
    # aimed at a row that does not exist. Both are worth naming; neither is an
    # error on a second run.
    missed = [k for k in lookup if k not in used]
    for document, key in sorted(missed):
        print(f"   NO MATCHING ROW (already applied?)  {document[:32]:34} "
              f"{lookup[(document, key)].printed[:36]}")

    print(f"\n   {filled} id(s) filled, {renamed} name(s) repaired, "
          f"{scores} score(s) corrected")
    if args.dry_run:
        print("\n--dry-run: nothing written")
        return 0
    print("\nnow run: python build_database.py --refresh")
    return 0


if __name__ == "__main__":
    sys.exit(main())
