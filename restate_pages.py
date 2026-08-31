"""Pages of the scanned document, read by hand and written out.

The February 2025 ranking tournament is a scan, and its OCR merges the two
lines of a match: one row ends up carrying both archers' names - ``Deepak Kumar
Prince Rajput``, ``MANROOP KAUR Maya Bishnoi`` - and the two real matches behind
it are gone. A score correction cannot repair that and neither can an
identification, because what is wrong is the *pairing*.

So these pages were read off the rendered image and written down. Each entry
below is one match exactly as the chart prints it. Writing them to the ``Page
Matches`` sheet of ``Elimination ID Decisions.xlsx`` makes them survive
re-extraction, and a row for a page replaces **every** match read from that
page, so no mis-paired row is left beside a corrected one.

Two rules of the operator's are applied while transcribing:

*Recurve walkovers are not written.* Page 31 M#3 has ``MAYANK KUMAR`` marked AB
against vishu, so that match is simply absent below.

*Compound walkovers are written, with the absentee on 0.* Page 53 M#3 has Raj
Aditi Kumari on a bye against Samiksha Manaktala's 0, and it is kept.

    python restate_pages.py --dry-run
    python restate_pages.py
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

from openpyxl import load_workbook

from extractors.archery.elimination.decisions import PAGE_COLUMNS, PAGE_SHEET

DECISIONS = Path("Results/Elimination ID Decisions.xlsx")

#: The documents these pages belong to, matched on the start of the file name.
DEHRADUN = "2nd NTPC National Ranking Archery Tournament - 2025"
INDORA = "4rd NTPC National Ranking Archery Tournament - 2025 16st"
VIJAYAWADA = "3rd NTPC Khelo India National Ranking for Women Archery Tournament held at Vijayawada"
JAIPUR = "1st NTPC National Ranking Archery Tournament - 2026 at Jagatpura"
ERNAKULAM = "3rd NTPC National Ranking Archery Tournament held at Ernakulam"

#: page -> [(column heading, Main/Placement, archer1, unit1, score1,
#:           archer2, unit2, score2, winner)]
#:
#: The round is the *true* one, not the column heading: an NRT prints its
#: placement matches in the same column as the main draw, so M#19 and M#20 sit
#: under "Semi Final" and are lower bracket, and the finals column holds the
#: medal match with the place deciders beneath it.
DEHRADUN_PAGES: dict[int, list[tuple[str, ...]]] = {
    # ---- page 23, SENIOR COMPOUND MEN ----------------------------------
    23: [
        ("1/8 EL", "Main", "Uday kamboj", "Punjab", "147",
         "Prathamesh bhalchandra fuge", "Maharashtra", "149", "Prathamesh bhalchandra fuge"),
        ("1/8 EL", "Main", "Deepak Kumar", "Jharkhand", "146",
         "Prince Rajput", "ESIC CSCB", "144", "Deepak Kumar"),
        ("1/8 EL", "Main", "Abhishek Verma", "Delhi", "148",
         "Harpreet Singh", "Punjab", "147", "Abhishek Verma"),
        ("1/8 EL", "Main", "Mihir Nitin Apar", "Maharashtra", "146(10)*",
         "Aman saini", "Delhi", "146(10)", "Mihir Nitin Apar"),
        ("1/8 EL", "Main", "Hritik Sharma", "Jammu & Kashmir", "147",
         "Rittik chahal", "Delhi", "144", "Hritik Sharma"),
        ("1/8 EL", "Main", "Abhishek Tiwari", "Uttar Pradesh", "146",
         "Aditya Dnyandev Gadadhe", "Maharashtra", "143", "Abhishek Tiwari"),
        ("1/8 EL", "Main", "PRIYANSH", "Delhi", "148",
         "Sahil Rajesh jadhav", "Maharashtra", "146", "PRIYANSH"),
        ("1/8 EL", "Main", "Jasmeet Singh", "Rajasthan", "146",
         "Rishabh Yadav", "Haryana", "147", "Rishabh Yadav"),
        ("1/4 EL", "Main", "Prathamesh bhalchandra fuge", "Maharashtra", "147(10)*",
         "Deepak Kumar", "Jharkhand", "147(10)", "Prathamesh bhalchandra fuge"),
        ("1/4 EL", "Main", "Abhishek Verma", "Delhi", "149",
         "Mihir Nitin Apar", "Maharashtra", "146", "Abhishek Verma"),
        ("1/4 EL", "Main", "Hritik Sharma", "Jammu & Kashmir", "147",
         "Abhishek Tiwari", "Uttar Pradesh", "142", "Hritik Sharma"),
        ("1/4 EL", "Main", "PRIYANSH", "Delhi", "146",
         "Rishabh Yadav", "Haryana", "147", "Rishabh Yadav"),
        ("Semi Final", "Main", "Prathamesh bhalchandra fuge", "Maharashtra", "149",
         "Abhishek Verma", "Delhi", "148", "Prathamesh bhalchandra fuge"),
        ("Semi Final", "Main", "Hritik Sharma", "Jammu & Kashmir", "147",
         "Rishabh Yadav", "Haryana", "148", "Rishabh Yadav"),
        ("Semi Final", "Placement", "Deepak Kumar", "Jharkhand", "145(10)*",
         "Mihir Nitin Apar", "Maharashtra", "145(10)", "Deepak Kumar"),
        ("Semi Final", "Placement", "Abhishek Tiwari", "Uttar Pradesh", "145",
         "PRIYANSH", "Delhi", "149", "PRIYANSH"),
        ("Finals", "Main", "Prathamesh bhalchandra fuge", "Maharashtra", "148",
         "Rishabh Yadav", "Haryana", "149", "Rishabh Yadav"),
        ("Finals", "Placement", "Abhishek Verma", "Delhi", "144(10)",
         "Hritik Sharma", "Jammu & Kashmir", "144(10)*", "Hritik Sharma"),
        ("Finals", "Placement", "Deepak Kumar", "Jharkhand", "147",
         "PRIYANSH", "Delhi", "148", "PRIYANSH"),
        ("Finals", "Placement", "Mihir Nitin Apar", "Maharashtra", "146",
         "Abhishek Tiwari", "Uttar Pradesh", "147", "Abhishek Tiwari"),
    ],
    # ---- page 31, SUB JUNIOR RECURVE BOYS -------------------------------
    # M#3 (MAYANK KUMAR, AB, against vishu) is a recurve walkover and by the
    # operator's rule is not written at all.
    31: [
        ("1/8 EL", "Main", "Agastay singh", "Haryana", "6",
         "RAIROTH SAI MOURYA", "Andhra Pradesh", "2", "Agastay singh"),
        ("1/8 EL", "Main", "ANSH TANWAR", "Delhi", "6",
         "HONEY KUMAWAT", "Rajasthan", "4", "ANSH TANWAR"),
        ("1/8 EL", "Main", "GITESH YADAV", "Chhattisgarh", "4",
         "Chetan", "Haryana", "6", "Chetan"),
        ("1/8 EL", "Main", "TANMAY SINGHATIYA", "Rajasthan", "6",
         "Shreeyansh Verma", "Chhattisgarh", "4", "TANMAY SINGHATIYA"),
        ("1/8 EL", "Main", "Ishan", "Haryana", "5(10)*",
         "Aryan Rana", "Uttar Pradesh", "5(10)", "Ishan"),
        ("1/8 EL", "Main", "KESHAV RAJORIA", "Punjab", "5(8)",
         "Nischay Nandal", "Haryana", "5(9)", "Nischay Nandal"),
        ("1/8 EL", "Main", "Ritesh", "Haryana", "7",
         "AARAV PUNIA", "Haryana", "3", "Ritesh"),
        ("1/4 EL", "Main", "Agastay singh", "Haryana", "4",
         "ANSH TANWAR", "Delhi", "6", "ANSH TANWAR"),
        ("1/4 EL", "Main", "vishu", "Uttar Pradesh", "6",
         "Chetan", "Haryana", "2", "vishu"),
        ("1/4 EL", "Main", "TANMAY SINGHATIYA", "Rajasthan", "2",
         "Ishan", "Haryana", "6", "Ishan"),
        ("1/4 EL", "Main", "Nischay Nandal", "Haryana", "3",
         "Ritesh", "Haryana", "7", "Ritesh"),
        ("Semi Final", "Main", "ANSH TANWAR", "Delhi", "2",
         "vishu", "Uttar Pradesh", "6", "vishu"),
        ("Semi Final", "Main", "Ishan", "Haryana", "6",
         "Ritesh", "Haryana", "0", "Ishan"),
        ("Semi Final", "Placement", "Agastay singh", "Haryana", "5(10)",
         "Chetan", "Haryana", "5(8)", "Agastay singh"),
        ("Semi Final", "Placement", "TANMAY SINGHATIYA", "Rajasthan", "6",
         "Nischay Nandal", "Haryana", "0", "TANMAY SINGHATIYA"),
        ("Finals", "Main", "vishu", "Uttar Pradesh", "2",
         "Ishan", "Haryana", "6", "Ishan"),
        # The chart prints ANSH TANWAR's unit as Uttar Pradesh in M#26 alone;
        # every other row of his says Delhi, so Delhi is recorded.
        ("Finals", "Placement", "ANSH TANWAR", "Delhi", "6",
         "Ritesh", "Haryana", "4", "ANSH TANWAR"),
        ("Finals", "Placement", "Agastay singh", "Haryana", "6",
         "TANMAY SINGHATIYA", "Rajasthan", "2", "Agastay singh"),
        ("Finals", "Placement", "Chetan", "Haryana", "0",
         "Nischay Nandal", "Haryana", "6", "Nischay Nandal"),
    ],
    # ---- page 53, JUNIOR COMPOUND WOMEN ---------------------------------
    53: [
        ("1/8 EL", "Main", "Deepshikha", "Haryana", "149",
         "DRISHTI", "Delhi", "139", "Deepshikha"),
        ("1/8 EL", "Main", "Somanshi Medatwal", "Rajasthan", "146",
         "Kumud Saini", "Delhi", "144", "Somanshi Medatwal"),
        # A compound walkover: the chart gives Raj Aditi Kumari a bye and
        # Samiksha Manaktala a 0, which the operator's rule keeps.
        ("1/8 EL", "Main", "Raj Aditi Kumari", "Jharkhand", "",
         "Samiksha Manaktala", "Delhi", "0", "Raj Aditi Kumari"),
        ("1/8 EL", "Main", "MANROOP KAUR", "Punjab", "144",
         "Maya Bishnoi", "RSPB", "145", "Maya Bishnoi"),
        ("1/8 EL", "Main", "Taniparthi Chikitha", "Telangana", "145",
         "B MANASA NAYANA", "Telangana", "147", "B MANASA NAYANA"),
        ("1/8 EL", "Main", "Asmat", "Punjab", "140",
         "Purva Bokade", "Maharashtra", "144", "Purva Bokade"),
        ("1/8 EL", "Main", "Ekta Rani", "Haryana", "141",
         "TANIA RANI", "Haryana", "142", "TANIA RANI"),
        ("1/8 EL", "Main", "Saloni Kirar", "Madhya Pradesh", "141",
         "Tejal Rajendra Salve", "Maharashtra", "148", "Tejal Rajendra Salve"),
        ("1/4 EL", "Main", "Deepshikha", "Haryana", "146",
         "Somanshi Medatwal", "Rajasthan", "144", "Deepshikha"),
        ("1/4 EL", "Main", "Raj Aditi Kumari", "Jharkhand", "142",
         "Maya Bishnoi", "RSPB", "146", "Maya Bishnoi"),
        ("1/4 EL", "Main", "B MANASA NAYANA", "Telangana", "143",
         "Purva Bokade", "Maharashtra", "147", "Purva Bokade"),
        ("1/4 EL", "Main", "TANIA RANI", "Haryana", "141",
         "Tejal Rajendra Salve", "Maharashtra", "147", "Tejal Rajendra Salve"),
        ("Semi Final", "Main", "Deepshikha", "Haryana", "146",
         "Maya Bishnoi", "RSPB", "144", "Deepshikha"),
        ("Semi Final", "Main", "Purva Bokade", "Maharashtra", "139",
         "Tejal Rajendra Salve", "Maharashtra", "146", "Tejal Rajendra Salve"),
        ("Semi Final", "Placement", "Somanshi Medatwal", "Rajasthan", "141",
         "Raj Aditi Kumari", "Jharkhand", "140", "Somanshi Medatwal"),
        ("Semi Final", "Placement", "B MANASA NAYANA", "Telangana", "143",
         "TANIA RANI", "Haryana", "145", "TANIA RANI"),
        ("Finals", "Main", "Deepshikha", "Haryana", "144",
         "Tejal Rajendra Salve", "Maharashtra", "143", "Deepshikha"),
        ("Finals", "Placement", "Maya Bishnoi", "RSPB", "141",
         "Purva Bokade", "Maharashtra", "147", "Purva Bokade"),
        ("Finals", "Placement", "Somanshi Medatwal", "Rajasthan", "144",
         "TANIA RANI", "Haryana", "145", "TANIA RANI"),
        ("Finals", "Placement", "Raj Aditi Kumari", "Jharkhand", "143(9)",
         "B MANASA NAYANA", "Telangana", "143(9)*", "B MANASA NAYANA"),
    ],
    # ---- page 25, SENIOR COMPOUND WOMEN ---------------------------------
    25: [
        ("1/8 EL", "Main", "Risha Rathi", "Uttar Pradesh", "147",
         "ANJANI KUMARI", "Jharkhand", "145", "Risha Rathi"),
        ("1/8 EL", "Main", "Krati Swami", "Rajasthan", "140",
         "Raj kaur", "AIPSCB", "143", "Raj kaur"),
        ("1/8 EL", "Main", "Dnyaneshwari Dnyandev Gadadhe", "Maharashtra", "141",
         "PATHAN MAHEK JAKIRKHAN", "Maharashtra", "148", "PATHAN MAHEK JAKIRKHAN"),
        ("1/8 EL", "Main", "Subbiksha V K", "Goa", "143",
         "Kumud Saini", "Delhi", "147", "Kumud Saini"),
        ("1/8 EL", "Main", "Tejal Rajendra Salve", "Maharashtra", "146",
         "SAMIKSHA MANAKTALA", "Delhi", "144", "Tejal Rajendra Salve"),
        ("1/8 EL", "Main", "PRAGATI", "Delhi", "146(10)",
         "Sakshi chaudhary", "Uttar Pradesh", "146(9)", "PRAGATI"),
        ("1/8 EL", "Main", "Maya Bishnoi", "RSPB", "148",
         "Srishti Singh", "Madhya Pradesh", "131", "Maya Bishnoi"),
        ("1/8 EL", "Main", "B MANASA NAYANA", "Telangana", "142",
         "DEEPSHIKHA", "Haryana", "145", "DEEPSHIKHA"),
        ("1/4 EL", "Main", "Risha Rathi", "Uttar Pradesh", "143(9)",
         "Raj kaur", "AIPSCB", "143(10)*", "Raj kaur"),
        ("1/4 EL", "Main", "PATHAN MAHEK JAKIRKHAN", "Maharashtra", "149",
         "Kumud Saini", "Delhi", "146", "PATHAN MAHEK JAKIRKHAN"),
        ("1/4 EL", "Main", "PRAGATI", "Delhi", "146",
         "Tejal Rajendra Salve", "Maharashtra", "142", "PRAGATI"),
        ("1/4 EL", "Main", "Maya Bishnoi", "RSPB", "141",
         "DEEPSHIKHA", "Haryana", "147", "DEEPSHIKHA"),
        ("Semi Final", "Main", "Raj kaur", "AIPSCB", "144(10)*",
         "PATHAN MAHEK JAKIRKHAN", "Maharashtra", "144(8)", "Raj kaur"),
        ("Semi Final", "Main", "PRAGATI", "Delhi", "146(10)*",
         "DEEPSHIKHA", "Haryana", "146(8)", "PRAGATI"),
        ("Semi Final", "Placement", "Risha Rathi", "Uttar Pradesh", "147(9)*",
         "Kumud Saini", "Delhi", "147(9)", "Risha Rathi"),
        ("Semi Final", "Placement", "Tejal Rajendra Salve", "Maharashtra", "138",
         "Maya Bishnoi", "RSPB", "143", "Maya Bishnoi"),
        ("Finals", "Main", "Raj kaur", "AIPSCB", "141",
         "PRAGATI", "Delhi", "144", "PRAGATI"),
        ("Finals", "Placement", "PATHAN MAHEK JAKIRKHAN", "Maharashtra", "144",
         "DEEPSHIKHA", "Haryana", "143", "PATHAN MAHEK JAKIRKHAN"),
        ("Finals", "Placement", "Risha Rathi", "Uttar Pradesh", "146",
         "Maya Bishnoi", "RSPB", "145", "Risha Rathi"),
        ("Finals", "Placement", "Kumud Saini", "Delhi", "142",
         "Tejal Rajendra Salve", "Maharashtra", "141", "Kumud Saini"),
    ],
    # ---- page 33, SUB JUNIOR RECURVE GIRLS -------------------------------
    # This bracket reported *no final at all*: M#25, the medal match, was never
    # read, so the category had a champion in its ranking column and nothing
    # that decided it.
    33: [
        ("1/8 EL", "Main", "Punam Singh", "Bihar", "6",
         "Divyanshi Bhandari", "Uttarakhand", "0", "Punam Singh"),
        ("1/8 EL", "Main", "Lavanya", "Haryana", "6",
         "DHRITI SHARMA", "Rajasthan", "0", "Lavanya"),
        ("1/8 EL", "Main", "Surabhi pal", "Jharkhand", "0",
         "Tamanna gulia", "Haryana", "6", "Tamanna gulia"),
        ("1/8 EL", "Main", "ANJALI KUMARI", "West Bengal", "5(7)",
         "PRANJAL THOLIYA", "Rajasthan", "5(8)", "PRANJAL THOLIYA"),
        ("1/8 EL", "Main", "PADHIYAR MAITRIBEN ARVINDBHAI", "Gujarat", "6",
         "Ananya Bisht", "Uttarakhand", "0", "PADHIYAR MAITRIBEN ARVINDBHAI"),
        ("1/8 EL", "Main", "Megha Oraon", "Jharkhand", "2",
         "Jannat", "Haryana", "6", "Jannat"),
        ("1/8 EL", "Main", "Jiana Kumar", "Chandigarh", "7",
         "Annu", "Haryana", "3", "Jiana Kumar"),
        ("1/8 EL", "Main", "Siya Sisodia", "Madhya Pradesh", "0",
         "Vaishnavi Mahesh Kulkarni", "Maharashtra", "6", "Vaishnavi Mahesh Kulkarni"),
        ("1/4 EL", "Main", "Punam Singh", "Bihar", "6",
         "Lavanya", "Haryana", "0", "Punam Singh"),
        ("1/4 EL", "Main", "Tamanna gulia", "Haryana", "6",
         "PRANJAL THOLIYA", "Rajasthan", "0", "Tamanna gulia"),
        ("1/4 EL", "Main", "PADHIYAR MAITRIBEN ARVINDBHAI", "Gujarat", "6",
         "Jannat", "Haryana", "4", "PADHIYAR MAITRIBEN ARVINDBHAI"),
        ("1/4 EL", "Main", "Jiana Kumar", "Chandigarh", "2",
         "Vaishnavi Mahesh Kulkarni", "Maharashtra", "6", "Vaishnavi Mahesh Kulkarni"),
        ("Semi Final", "Main", "Punam Singh", "Bihar", "4",
         "Tamanna gulia", "Haryana", "6", "Tamanna gulia"),
        ("Semi Final", "Main", "PADHIYAR MAITRIBEN ARVINDBHAI", "Gujarat", "6",
         "Vaishnavi Mahesh Kulkarni", "Maharashtra", "4", "PADHIYAR MAITRIBEN ARVINDBHAI"),
        ("Semi Final", "Placement", "Lavanya", "Haryana", "1",
         "PRANJAL THOLIYA", "Rajasthan", "7", "PRANJAL THOLIYA"),
        ("Semi Final", "Placement", "Jannat", "Haryana", "2",
         "Jiana Kumar", "Chandigarh", "6", "Jiana Kumar"),
        ("Finals", "Main", "Tamanna gulia", "Haryana", "7",
         "PADHIYAR MAITRIBEN ARVINDBHAI", "Gujarat", "3", "Tamanna gulia"),
        ("Finals", "Placement", "Punam Singh", "Bihar", "6",
         "Vaishnavi Mahesh Kulkarni", "Maharashtra", "2", "Punam Singh"),
        ("Finals", "Placement", "PRANJAL THOLIYA", "Rajasthan", "6",
         "Jiana Kumar", "Chandigarh", "2", "PRANJAL THOLIYA"),
        ("Finals", "Placement", "Lavanya", "Haryana", "6",
         "Jannat", "Haryana", "2", "Lavanya"),
    ],
    # ---- page 42, JUNIOR RECURVE MEN ------------------------------------
    42: [
        ("1/8 EL", "Main", "Bishal changmai", "Assam", "6",
         "Navneet", "Haryana", "2", "Bishal changmai"),
        ("1/8 EL", "Main", "Ujjwal dhama", "Uttar Pradesh", "4",
         "Paras hooda", "Haryana", "6", "Paras hooda"),
        ("1/8 EL", "Main", "Yaman Kumar", "Haryana", "4",
         "ROHIT KUMAR", "Uttar Pradesh", "6", "ROHIT KUMAR"),
        ("1/8 EL", "Main", "heman jasuja", "Haryana", "6",
         "Nitin Kumar Yadav", "Madhya Pradesh", "4", "heman jasuja"),
        ("1/8 EL", "Main", "GITESH YADAV", "Chhattisgarh", "4",
         "Aditya wadhwa", "Punjab", "6", "Aditya wadhwa"),
        ("1/8 EL", "Main", "Harshit Kumar", "Uttarakhand", "5(10)*",
         "Krish", "Haryana", "5(9)", "Harshit Kumar"),
        ("1/8 EL", "Main", "Aryan Rana", "Uttar Pradesh", "6",
         "Krish Kumar", "Rajasthan", "0", "Aryan Rana"),
        ("1/8 EL", "Main", "SHANTANU", "Uttar Pradesh", "5(9)",
         "Chetan", "Haryana", "5(10)*", "Chetan"),
        ("1/4 EL", "Main", "Bishal changmai", "Assam", "5(10)*",
         "Paras hooda", "Haryana", "5(10)", "Bishal changmai"),
        # The chart's label for this one is the date "Jan-00", which is what a
        # small number in a mmm-yy cell renders as. It is M#10.
        ("1/4 EL", "Main", "ROHIT KUMAR", "Uttar Pradesh", "6",
         "heman jasuja", "Haryana", "0", "ROHIT KUMAR"),
        ("1/4 EL", "Main", "Aditya wadhwa", "Punjab", "2",
         "Harshit Kumar", "Uttarakhand", "6", "Harshit Kumar"),
        ("1/4 EL", "Main", "Aryan Rana", "Uttar Pradesh", "0",
         "Chetan", "Haryana", "6", "Chetan"),
        ("Semi Final", "Main", "Bishal changmai", "Assam", "5(10)*",
         "ROHIT KUMAR", "Uttar Pradesh", "5(9)", "Bishal changmai"),
        ("Semi Final", "Main", "Harshit Kumar", "Uttarakhand", "3",
         "Chetan", "Haryana", "7", "Chetan"),
        ("Semi Final", "Placement", "Paras hooda", "Haryana", "4",
         "heman jasuja", "Haryana", "6", "heman jasuja"),
        ("Semi Final", "Placement", "Aditya wadhwa", "Punjab", "2",
         "Aryan Rana", "Uttar Pradesh", "6", "Aryan Rana"),
        # The chart prints 4 against Bishal changmai and 6 against Chetan, but
        # its own ranking box places Bishal 1st and Chetan 2nd. The operator's
        # decision of 2026-08-19 is that the two are transposed and Bishal won
        # 6-4, which is what is recorded here.
        ("Finals", "Main", "Bishal changmai", "Assam", "6",
         "Chetan", "Haryana", "4", "Bishal changmai"),
        ("Finals", "Placement", "ROHIT KUMAR", "Uttar Pradesh", "6",
         "Harshit Kumar", "Uttarakhand", "0", "ROHIT KUMAR"),
        ("Finals", "Placement", "heman jasuja", "Haryana", "6",
         "Aryan Rana", "Uttar Pradesh", "2", "heman jasuja"),
        ("Finals", "Placement", "Paras hooda", "Haryana", "7",
         "Aditya wadhwa", "Punjab", "1", "Paras hooda"),
    ],
    # ---- page 15, SUB JUNIOR COMPOUND GIRLS ------------------------------
    # M#1 and M#8 are bye lines with nobody on the other side - Tejal Rajendra
    # Salve and Varenya Rana walked into the quarter-finals - so there is no
    # match to write for either.
    15: [
        ("1/8 EL", "Main", "Manpreet kaur", "Haryana", "136",
         "Nishtha gupta", "Uttar Pradesh", "138", "Nishtha gupta"),
        ("1/8 EL", "Main", "Minal", "Delhi", "138",
         "R Hansika rao", "Telangana", "136", "Minal"),
        ("1/8 EL", "Main", "BIDESHA RAI", "West Bengal", "126",
         "Manika Bishnoi", "Rajasthan", "142", "Manika Bishnoi"),
        # A compound walkover: JIYA GUGNANI is marked AB, so she is scored 0.
        ("1/8 EL", "Main", "MANROOP KAUR", "Punjab", "140",
         "JIYA GUGNANI", "Uttarakhand", "0", "MANROOP KAUR"),
        ("1/8 EL", "Main", "Padma sahu", "Chhattisgarh", "139",
         "Mokshada Poharkar", "Delhi", "145", "Mokshada Poharkar"),
        ("1/8 EL", "Main", "Ekta Rani", "Haryana", "144",
         "Sazia Quraishi", "West Bengal", "137", "Ekta Rani"),
        ("1/4 EL", "Main", "Tejal Rajendra Salve", "Maharashtra", "145",
         "Nishtha gupta", "Uttar Pradesh", "144", "Tejal Rajendra Salve"),
        ("1/4 EL", "Main", "Minal", "Delhi", "139",
         "Manika Bishnoi", "Rajasthan", "145", "Manika Bishnoi"),
        ("1/4 EL", "Main", "MANROOP KAUR", "Punjab", "140",
         "Mokshada Poharkar", "Delhi", "141", "Mokshada Poharkar"),
        ("1/4 EL", "Main", "Ekta Rani", "Haryana", "143",
         "Varenya Rana", "Uttar Pradesh", "138", "Ekta Rani"),
        ("Semi Final", "Main", "Tejal Rajendra Salve", "Maharashtra", "146",
         "Manika Bishnoi", "Rajasthan", "142", "Tejal Rajendra Salve"),
        ("Semi Final", "Main", "Mokshada Poharkar", "Delhi", "140",
         "Ekta Rani", "Haryana", "141", "Ekta Rani"),
        ("Semi Final", "Placement", "Nishtha gupta", "Uttar Pradesh", "142",
         "Minal", "Delhi", "141", "Nishtha gupta"),
        ("Semi Final", "Placement", "MANROOP KAUR", "Punjab", "138",
         "Varenya Rana", "Uttar Pradesh", "143", "Varenya Rana"),
        ("Finals", "Main", "Tejal Rajendra Salve", "Maharashtra", "145",
         "Ekta Rani", "Haryana", "144", "Tejal Rajendra Salve"),
        ("Finals", "Placement", "Manika Bishnoi", "Rajasthan", "143",
         "Mokshada Poharkar", "Delhi", "140", "Manika Bishnoi"),
        ("Finals", "Placement", "Nishtha gupta", "Uttar Pradesh", "143",
         "Varenya Rana", "Uttar Pradesh", "142", "Nishtha gupta"),
        ("Finals", "Placement", "Minal", "Delhi", "141",
         "MANROOP KAUR", "Punjab", "140", "Minal"),
    ],
    # ---- page 5, SENIOR RECURVE MEN --------------------------------------
    5: [
        ("1/8 EL", "Main", "BOMMADEVARA DHIRAJ", "SSCB", "6",
         "Mrinal Chauhan", "Uttar Pradesh", "2", "BOMMADEVARA DHIRAJ"),
        ("1/8 EL", "Main", "Sukhchain Singh", "SSCB", "2",
         "Atul Verma", "Uttarakhand", "6", "Atul Verma"),
        ("1/8 EL", "Main", "Rampal choudhary", "Rajasthan", "4",
         "Paras hooda", "Haryana", "6", "Paras hooda"),
        ("1/8 EL", "Main", "Bishal changmai", "Assam", "4",
         "Atanu Das", "PSPB", "6", "Atanu Das"),
        ("1/8 EL", "Main", "Yashdeep Bhoge", "RSPB", "6",
         "Bharat Kumar Singh", "Uttar Pradesh", "4", "Yashdeep Bhoge"),
        ("1/8 EL", "Main", "Neeraj chauhan", "AIPSCB", "4",
         "Tushar shelke", "Maharashtra", "6", "Tushar shelke"),
        ("1/8 EL", "Main", "Chingakham Achanba Singh", "Arunachal Pradesh", "0",
         "Shukmani Babrekar", "RSPB", "6", "Shukmani Babrekar"),
        ("1/8 EL", "Main", "Divyansh Kumar", "Chandigarh", "2",
         "Tarundeep Rai", "Sikkim", "6", "Tarundeep Rai"),
        ("1/4 EL", "Main", "BOMMADEVARA DHIRAJ", "SSCB", "6",
         "Atul Verma", "Uttarakhand", "2", "BOMMADEVARA DHIRAJ"),
        ("1/4 EL", "Main", "Paras hooda", "Haryana", "0",
         "Atanu Das", "PSPB", "6", "Atanu Das"),
        ("1/4 EL", "Main", "Yashdeep Bhoge", "RSPB", "6",
         "Tushar shelke", "Maharashtra", "4", "Yashdeep Bhoge"),
        ("1/4 EL", "Main", "Shukmani Babrekar", "RSPB", "5(9)",
         "Tarundeep Rai", "Sikkim", "5(10)", "Tarundeep Rai"),
        ("Semi Final", "Main", "BOMMADEVARA DHIRAJ", "SSCB", "6",
         "Atanu Das", "PSPB", "2", "BOMMADEVARA DHIRAJ"),
        ("Semi Final", "Main", "Yashdeep Bhoge", "RSPB", "0",
         "Tarundeep Rai", "Sikkim", "6", "Tarundeep Rai"),
        ("Semi Final", "Placement", "Atul Verma", "Uttarakhand", "3",
         "Paras hooda", "Haryana", "7", "Paras hooda"),
        ("Semi Final", "Placement", "Tushar shelke", "Maharashtra", "7",
         "Shukmani Babrekar", "RSPB", "3", "Tushar shelke"),
        ("Finals", "Main", "BOMMADEVARA DHIRAJ", "SSCB", "7",
         "Tarundeep Rai", "Sikkim", "3", "BOMMADEVARA DHIRAJ"),
        ("Finals", "Placement", "Atanu Das", "PSPB", "4",
         "Yashdeep Bhoge", "RSPB", "6", "Yashdeep Bhoge"),
        ("Finals", "Placement", "Paras hooda", "Haryana", "6",
         "Tushar shelke", "Maharashtra", "4", "Paras hooda"),
        ("Finals", "Placement", "Atul Verma", "Uttarakhand", "6",
         "Shukmani Babrekar", "RSPB", "2", "Atul Verma"),
    ],
    # ---- page 7, SENIOR RECURVE WOMEN ------------------------------------
    # Read as no R16 at all, eight quarter-finals and four semi-finals: the
    # whole page was shifted one column left.
    7: [
        ("1/8 EL", "Main", "Deepika kumari", "PSPB", "7",
         "Prachi Singh", "Rajasthan", "1", "Deepika kumari"),
        ("1/8 EL", "Main", "Monika saren", "RSPB", "6",
         "Ishita", "Uttar Pradesh", "0", "Monika saren"),
        ("1/8 EL", "Main", "Riya tewatia", "Haryana", "7",
         "Anisha das", "Assam", "3", "Riya tewatia"),
        ("1/8 EL", "Main", "Laxmi Hembrom", "RSPB", "3",
         "RUMA BISWAS", "West Bengal", "7", "RUMA BISWAS"),
        ("1/8 EL", "Main", "Avni", "Haryana", "6",
         "BHAGORA BHARGAVI VARGISHKUMAR", "Gujarat", "4", "Avni"),
        ("1/8 EL", "Main", "BHAJAN KAUR", "Haryana", "6",
         "TISHA PUNIA", "RSPB", "2", "BHAJAN KAUR"),
        ("1/8 EL", "Main", "Tamnna Deshwal", "Haryana", "3",
         "Aditi Jaiswal", "RSPB", "7", "Aditi Jaiswal"),
        ("1/8 EL", "Main", "Sangeeta", "SSCB", "4",
         "Madhu vedwan", "RSPB", "6", "Madhu vedwan"),
        ("1/4 EL", "Main", "Deepika kumari", "PSPB", "6",
         "Monika saren", "RSPB", "2", "Deepika kumari"),
        ("1/4 EL", "Main", "Riya tewatia", "Haryana", "3",
         "RUMA BISWAS", "West Bengal", "7", "RUMA BISWAS"),
        ("1/4 EL", "Main", "Avni", "Haryana", "2",
         "BHAJAN KAUR", "Haryana", "6", "BHAJAN KAUR"),
        ("1/4 EL", "Main", "Aditi Jaiswal", "RSPB", "6",
         "Madhu vedwan", "RSPB", "2", "Aditi Jaiswal"),
        ("Semi Final", "Main", "Deepika kumari", "PSPB", "6",
         "RUMA BISWAS", "West Bengal", "2", "Deepika kumari"),
        ("Semi Final", "Main", "BHAJAN KAUR", "Haryana", "7",
         "Aditi Jaiswal", "RSPB", "1", "BHAJAN KAUR"),
        ("Semi Final", "Placement", "Monika saren", "RSPB", "5(8)",
         "Riya tewatia", "Haryana", "5(10)", "Riya tewatia"),
        ("Semi Final", "Placement", "Avni", "Haryana", "6",
         "Madhu vedwan", "RSPB", "2", "Avni"),
        ("Finals", "Main", "Deepika kumari", "PSPB", "6",
         "BHAJAN KAUR", "Haryana", "0", "Deepika kumari"),
        ("Finals", "Placement", "RUMA BISWAS", "West Bengal", "6",
         "Aditi Jaiswal", "RSPB", "2", "RUMA BISWAS"),
        ("Finals", "Placement", "Riya tewatia", "Haryana", "3",
         "Avni", "Haryana", "7", "Avni"),
        ("Finals", "Placement", "Monika saren", "RSPB", "2",
         "Madhu vedwan", "RSPB", "6", "Madhu vedwan"),
    ],
    # ---- page 8, SENIOR RECURVE WOMEN, places 9 to 16 --------------------
    8: [
        ("1/4 EL", "Placement", "Prachi Singh", "Rajasthan", "6",
         "Ishita", "Uttar Pradesh", "2", "Prachi Singh"),
        ("1/4 EL", "Placement", "Anisha das", "Assam", "2",
         "Laxmi Hembrom", "RSPB", "6", "Laxmi Hembrom"),
        ("1/4 EL", "Placement", "BHAGORA BHARGAVI VARGISHKUMAR", "Gujarat", "6",
         "TISHA PUNIA", "RSPB", "2", "BHAGORA BHARGAVI VARGISHKUMAR"),
        ("1/4 EL", "Placement", "Tamnna Deshwal", "Haryana", "6",
         "Sangeeta", "SSCB", "2", "Tamnna Deshwal"),
        ("Semi Final", "Placement", "Prachi Singh", "Rajasthan", "5(9)*",
         "Laxmi Hembrom", "RSPB", "5(9)", "Prachi Singh"),
        ("Semi Final", "Placement", "BHAGORA BHARGAVI VARGISHKUMAR", "Gujarat", "6",
         "Tamnna Deshwal", "Haryana", "2", "BHAGORA BHARGAVI VARGISHKUMAR"),
        ("Semi Final", "Placement", "Ishita", "Uttar Pradesh", "5(4)",
         "Anisha das", "Assam", "5(10)", "Anisha das"),
        ("Semi Final", "Placement", "TISHA PUNIA", "RSPB", "6",
         "Sangeeta", "SSCB", "0", "TISHA PUNIA"),
        ("Finals", "Placement", "Prachi Singh", "Rajasthan", "7",
         "BHAGORA BHARGAVI VARGISHKUMAR", "Gujarat", "1", "Prachi Singh"),
        ("Finals", "Placement", "Laxmi Hembrom", "RSPB", "3",
         "Tamnna Deshwal", "Haryana", "7", "Tamnna Deshwal"),
        ("Finals", "Placement", "Anisha das", "Assam", "4",
         "TISHA PUNIA", "RSPB", "6", "TISHA PUNIA"),
        ("Finals", "Placement", "Ishita", "Uttar Pradesh", "2",
         "Sangeeta", "SSCB", "6", "Sangeeta"),
    ],
    # ---- page 16, SUB JUNIOR COMPOUND GIRLS, places 9 to 16 --------------
    # The whole page is the placement half. Four of its twelve lines have
    # nobody on one side - M#13, M#16, M#24 and M#32 are fed by byes - so
    # there is no match to write for those.
    #
    # This page produced the two duplicated matches the validator kept
    # reporting: ``Manpreet kaur 133 v R Hansika rao 133`` and ``Padma sahu 137
    # v Sazia Quraishi 140`` are pairings read straight across a match
    # boundary. The 133 and 137 belong to M#14 and M#15, whose real opponents
    # are BIDESHA RAI and an absent JIYA GUGNANI.
    16: [
        ("1/4 EL", "Placement", "R Hansika rao", "Telangana", "133",
         "BIDESHA RAI", "West Bengal", "128", "R Hansika rao"),
        ("1/4 EL", "Placement", "JIYA GUGNANI", "Uttarakhand", "0",
         "Padma sahu", "Chhattisgarh", "137", "Padma sahu"),
        ("Semi Final", "Placement", "Manpreet kaur", "Haryana", "131",
         "R Hansika rao", "Telangana", "123", "Manpreet kaur"),
        ("Semi Final", "Placement", "Padma sahu", "Chhattisgarh", "138",
         "Sazia Quraishi", "West Bengal", "145", "Sazia Quraishi"),
        ("Semi Final", "Placement", "BIDESHA RAI", "West Bengal", "133",
         "JIYA GUGNANI", "Uttarakhand", "0", "BIDESHA RAI"),
        ("Finals", "Placement", "Manpreet kaur", "Haryana", "137",
         "Sazia Quraishi", "West Bengal", "138", "Sazia Quraishi"),
        ("Finals", "Placement", "R Hansika rao", "Telangana", "139",
         "Padma sahu", "Chhattisgarh", "138", "R Hansika rao"),
        ("Finals", "Placement", "BIDESHA RAI", "West Bengal", "135",
         "JIYA GUGNANI", "Uttarakhand", "0", "BIDESHA RAI"),
    ],
    # ---- page 43, JUNIOR RECURVE MEN, places 9 to 16 ---------------------
    43: [
        ("1/4 EL", "Placement", "Navneet", "Haryana", "4",
         "Ujjwal dhama", "Uttar Pradesh", "6", "Ujjwal dhama"),
        ("1/4 EL", "Placement", "Yaman Kumar", "Haryana", "3",
         "Nitin Kumar Yadav", "Madhya Pradesh", "7", "Nitin Kumar Yadav"),
        ("1/4 EL", "Placement", "GITESH YADAV", "Chhattisgarh", "6",
         "Krish", "Haryana", "2", "GITESH YADAV"),
        ("1/4 EL", "Placement", "Krish Kumar", "Rajasthan", "6",
         "SHANTANU", "Uttar Pradesh", "2", "Krish Kumar"),
        ("Semi Final", "Placement", "Ujjwal dhama", "Uttar Pradesh", "4",
         "Nitin Kumar Yadav", "Madhya Pradesh", "6", "Nitin Kumar Yadav"),
        ("Semi Final", "Placement", "GITESH YADAV", "Chhattisgarh", "7",
         "Krish Kumar", "Rajasthan", "1", "GITESH YADAV"),
        ("Semi Final", "Placement", "Navneet", "Haryana", "4",
         "Yaman Kumar", "Haryana", "6", "Yaman Kumar"),
        ("Semi Final", "Placement", "Krish", "Haryana", "2",
         "SHANTANU", "Uttar Pradesh", "6", "SHANTANU"),
        ("Finals", "Placement", "Nitin Kumar Yadav", "Madhya Pradesh", "5(9)*",
         "GITESH YADAV", "Chhattisgarh", "5(7)", "Nitin Kumar Yadav"),
        ("Finals", "Placement", "Ujjwal dhama", "Uttar Pradesh", "6",
         "Krish Kumar", "Rajasthan", "0", "Ujjwal dhama"),
        ("Finals", "Placement", "Yaman Kumar", "Haryana", "4",
         "SHANTANU", "Uttar Pradesh", "6", "SHANTANU"),
        ("Finals", "Placement", "Navneet", "Haryana", "3",
         "Krish", "Haryana", "7", "Krish"),
    ],
    # ---- page 54, JUNIOR COMPOUND WOMEN, places 9 to 16 ------------------
    # M#14 is a compound walkover with no score on either side: Samiksha
    # Manaktala is marked AB and MANROOP KAUR has a bye. The absentee is
    # scored 0 by the operator's rule and the other side left blank, which is
    # what the chart says.
    54: [
        ("1/4 EL", "Placement", "DRISHTI", "Delhi", "145",
         "Kumud Saini", "Delhi", "143", "DRISHTI"),
        ("1/4 EL", "Placement", "Samiksha Manaktala", "Delhi", "0",
         "MANROOP KAUR", "Punjab", "", "MANROOP KAUR"),
        ("1/4 EL", "Placement", "Taniparthi Chikitha", "Telangana", "145",
         "Asmat", "Punjab", "142", "Taniparthi Chikitha"),
        ("1/4 EL", "Placement", "Ekta Rani", "Haryana", "147",
         "Saloni Kirar", "Madhya Pradesh", "144", "Ekta Rani"),
        ("Semi Final", "Placement", "DRISHTI", "Delhi", "142",
         "MANROOP KAUR", "Punjab", "141", "DRISHTI"),
        ("Semi Final", "Placement", "Taniparthi Chikitha", "Telangana", "147",
         "Ekta Rani", "Haryana", "148", "Ekta Rani"),
        ("Semi Final", "Placement", "Kumud Saini", "Delhi", "144",
         "Samiksha Manaktala", "Delhi", "0", "Kumud Saini"),
        ("Semi Final", "Placement", "Asmat", "Punjab", "147",
         "Saloni Kirar", "Madhya Pradesh", "145", "Asmat"),
        ("Finals", "Placement", "DRISHTI", "Delhi", "143(9)*",
         "Ekta Rani", "Haryana", "143(9)", "DRISHTI"),
        ("Finals", "Placement", "MANROOP KAUR", "Punjab", "137",
         "Taniparthi Chikitha", "Telangana", "141", "Taniparthi Chikitha"),
        ("Finals", "Placement", "Kumud Saini", "Delhi", "145(10)*",
         "Asmat", "Punjab", "145(10)", "Kumud Saini"),
        ("Finals", "Placement", "Samiksha Manaktala", "Delhi", "0",
         "Saloni Kirar", "Madhya Pradesh", "146", "Saloni Kirar"),
    ],
    # ---- page 44, JUNIOR RECURVE WOMEN -----------------------------------
    44: [
        ("1/8 EL", "Main", "Avni", "Haryana", "6",
         "Shikha", "Uttar Pradesh", "0", "Avni"),
        ("1/8 EL", "Main", "Samruddhi Shetty", "Maharashtra", "0",
         "Pranjal Tholiya", "Rajasthan", "6", "Pranjal Tholiya"),
        ("1/8 EL", "Main", "Bhagora Bhargavi Vargishkumar", "Gujarat", "6",
         "SRISHTI JAISWAL", "Chandigarh", "4", "Bhagora Bhargavi Vargishkumar"),
        ("1/8 EL", "Main", "JASMEET KAUR", "Punjab", "2",
         "Punam Singh", "Bihar", "6", "Punam Singh"),
        ("1/8 EL", "Main", "Jannat", "Haryana", "4",
         "Kirtika", "Haryana", "6", "Kirtika"),
        ("1/8 EL", "Main", "Srushti Balaji Johdand", "Maharashtra", "1",
         "Aishwarya Rajinikanth", "Tamilnadu", "7", "Aishwarya Rajinikanth"),
        ("1/8 EL", "Main", "Tamnna Deshwal", "Haryana", "6",
         "Manvi Sharma", "Punjab", "4", "Tamnna Deshwal"),
        ("1/8 EL", "Main", "Anuradha kumari", "Jharkhand", "2",
         "Anisha das", "Assam", "6", "Anisha das"),
        ("1/4 EL", "Main", "Avni", "Haryana", "6",
         "Pranjal Tholiya", "Rajasthan", "4", "Avni"),
        ("1/4 EL", "Main", "Bhagora Bhargavi Vargishkumar", "Gujarat", "4",
         "Punam Singh", "Bihar", "6", "Punam Singh"),
        ("1/4 EL", "Main", "Kirtika", "Haryana", "2",
         "Aishwarya Rajinikanth", "Tamilnadu", "6", "Aishwarya Rajinikanth"),
        ("1/4 EL", "Main", "Tamnna Deshwal", "Haryana", "6",
         "Anisha das", "Assam", "4", "Tamnna Deshwal"),
        ("Semi Final", "Main", "Avni", "Haryana", "6",
         "Punam Singh", "Bihar", "2", "Avni"),
        ("Semi Final", "Main", "Aishwarya Rajinikanth", "Tamilnadu", "2",
         "Tamnna Deshwal", "Haryana", "6", "Tamnna Deshwal"),
        ("Semi Final", "Placement", "Pranjal Tholiya", "Rajasthan", "2",
         "Bhagora Bhargavi Vargishkumar", "Gujarat", "6", "Bhagora Bhargavi Vargishkumar"),
        ("Semi Final", "Placement", "Kirtika", "Haryana", "2",
         "Anisha das", "Assam", "6", "Anisha das"),
        ("Finals", "Main", "Avni", "Haryana", "5(9)*",
         "Tamnna Deshwal", "Haryana", "5(8)", "Avni"),
        ("Finals", "Placement", "Punam Singh", "Bihar", "7",
         "Aishwarya Rajinikanth", "Tamilnadu", "3", "Punam Singh"),
        ("Finals", "Placement", "Bhagora Bhargavi Vargishkumar", "Gujarat", "3",
         "Anisha das", "Assam", "7", "Anisha das"),
        ("Finals", "Placement", "Pranjal Tholiya", "Rajasthan", "4",
         "Kirtika", "Haryana", "6", "Kirtika"),
    ],
    # ---- page 52, JUNIOR COMPOUND MEN, places 9 to 16 --------------------
    # The whole page is the placement half: everybody on it lost their first
    # match, so there is no main-draw row here at all.
    52: [
        ("1/4 EL", "Placement", "Mohit Bhati", "Haryana", "145",
         "Prajjawal", "Rajasthan", "147", "Prajjawal"),
        ("1/4 EL", "Placement", "Vishesh Vaidwan", "Uttar Pradesh", "145",
         "Ayush Rao", "Haryana", "148", "Ayush Rao"),
        ("1/4 EL", "Placement", "Nishant Patel", "Chhattisgarh", "147",
         "Gurnoor Singh", "Punjab", "147*", "Gurnoor Singh"),
        ("1/4 EL", "Placement", "Harsh Kumar", "Chandigarh", "150",
         "Ragahv Patidar", "Madhya Pradesh", "146", "Harsh Kumar"),
        ("Semi Final", "Placement", "Prajjawal", "Rajasthan", "145",
         "Ayush Rao", "Haryana", "143", "Prajjawal"),
        ("Semi Final", "Placement", "Gurnoor Singh", "Punjab", "147",
         "Harsh Kumar", "Chandigarh", "147*", "Harsh Kumar"),
        ("Semi Final", "Placement", "Mohit Bhati", "Haryana", "148",
         "Vishesh Vaidwan", "Uttar Pradesh", "146", "Mohit Bhati"),
        ("Semi Final", "Placement", "Nishant Patel", "Chhattisgarh", "144",
         "Ragahv Patidar", "Madhya Pradesh", "146", "Ragahv Patidar"),
        ("Finals", "Placement", "Prajjawal", "Rajasthan", "146(10)",
         "Harsh Kumar", "Chandigarh", "146(10)*", "Harsh Kumar"),
        ("Finals", "Placement", "Ayush Rao", "Haryana", "144",
         "Gurnoor Singh", "Punjab", "147", "Gurnoor Singh"),
        ("Finals", "Placement", "Mohit Bhati", "Haryana", "148(10)*",
         "Ragahv Patidar", "Madhya Pradesh", "148(10)", "Mohit Bhati"),
        ("Finals", "Placement", "Vishesh Vaidwan", "Uttar Pradesh", "149",
         "Nishant Patel", "Chhattisgarh", "146", "Vishesh Vaidwan"),
    ],
}


#: The Indora tournament, March 2025. Its compound women's chart fuses both
#: archers of every first-round match into one row - four rows where there are
#: eight matches - and the shoot-off arrow of M#4 ends up on M#3's names.
INDORA_PAGES: dict[int, list[tuple[str, ...]]] = {
    # ---- page 32, JR. COMPOUND WOMEN -------------------------------------
    # M#1, M#5 and M#8 are byes. Ekta Rani won M#4 143-139 and was recorded
    # against the wrong opponent, so she appeared to lose and then play on.
    # M#28 is decided on an X: 143(x) beats 143(10).
    32: [
        ("1/8 Elimination", "Main", "Raj Aditi Kumari", "Jharkhand", "139",
         "TANIA RANI", "Haryana", "141", "TANIA RANI"),
        ("1/8 Elimination", "Main", "Saloni Kirar", "Madhya Pradesh", "143",
         "Sanjana Rani Kujur", "Odisha", "127", "Saloni Kirar"),
        ("1/8 Elimination", "Main", "Sazia Quraishi", "West Bengal", "139",
         "Ekta Rani", "Haryana", "143", "Ekta Rani"),
        ("1/8 Elimination", "Main", "Somanshi Medatwal", "Rajasthan", "139",
         "Nibedita Ghosh", "Jharkhand", "140", "Nibedita Ghosh"),
        ("1/8 Elimination", "Main", "Maya Bishnoi", "RSPB", "144",
         "NIdhi yadav", "Rajasthan", "143", "Maya Bishnoi"),
        ("1/4 Elimination", "Main", "Kumud Saini", "Delhi", "146(10)*",
         "TANIA RANI", "Haryana", "146(10)", "Kumud Saini"),
        ("1/4 Elimination", "Main", "Saloni Kirar", "Madhya Pradesh", "147",
         "Ekta Rani", "Haryana", "146", "Saloni Kirar"),
        ("1/4 Elimination", "Main", "Kasal Rutuja parmeshwar", "Maharashtra", "144",
         "Nibedita Ghosh", "Jharkhand", "139", "Kasal Rutuja parmeshwar"),
        ("1/4 Elimination", "Main", "Maya Bishnoi", "RSPB", "145(9)",
         "DEEPSHIKHA", "Haryana", "145(10)", "DEEPSHIKHA"),
        ("Semifinals", "Main", "Kumud Saini", "Delhi", "146",
         "Saloni Kirar", "Madhya Pradesh", "140", "Kumud Saini"),
        ("Semifinals", "Main", "Kasal Rutuja parmeshwar", "Maharashtra", "139",
         "DEEPSHIKHA", "Haryana", "144", "DEEPSHIKHA"),
        ("Semifinals", "Placement", "TANIA RANI", "Haryana", "140",
         "Ekta Rani", "Haryana", "145", "Ekta Rani"),
        ("Semifinals", "Placement", "Nibedita Ghosh", "Jharkhand", "141",
         "Maya Bishnoi", "RSPB", "146", "Maya Bishnoi"),
        ("finals", "Main", "Kumud Saini", "Delhi", "143",
         "DEEPSHIKHA", "Haryana", "145", "DEEPSHIKHA"),
        ("finals", "Placement", "Saloni Kirar", "Madhya Pradesh", "141",
         "Kasal Rutuja parmeshwar", "Maharashtra", "140", "Saloni Kirar"),
        ("finals", "Placement", "Ekta Rani", "Haryana", "141",
         "Maya Bishnoi", "RSPB", "145", "Maya Bishnoi"),
        ("finals", "Placement", "TANIA RANI", "Haryana", "143(10)",
         "Nibedita Ghosh", "Jharkhand", "143(x)", "Nibedita Ghosh"),
    ],
    # ---- page 15, COMPOUND WOMEN ----------------------------------------
    # M#4 and M#20 are decided on an **X** - an inner ten, which beats a plain
    # 10 and any 9. The chart writes it as ``145(x)``, and that is recorded
    # here as printed rather than converted to a number.
    15: [
        ("1/8 Elimination", "Main", "Avneet Kaur", "Punjab", "148",
         "Subbiksha V K", "Goa", "144", "Avneet Kaur"),
        ("1/8 Elimination", "Main", "Sakshi chaudhary", "Uttar Pradesh", "146",
         "Riya Dagar", "RSPB", "141", "Sakshi chaudhary"),
        ("1/8 Elimination", "Main", "Jasveer Kaur", "RSPB", "147",
         "Taniparthi Chikitha", "Telangana", "143", "Jasveer Kaur"),
        ("1/8 Elimination", "Main", "Shruti jadaun", "Rajasthan", "145(9)",
         "PRAGATI", "Delhi", "145(x)", "PRAGATI"),
        ("1/8 Elimination", "Main", "ANSHU", "AIPSCB", "143",
         "Risha Rathi", "Uttar Pradesh", "147", "Risha Rathi"),
        ("1/8 Elimination", "Main", "Maya Bishnoi", "RSPB", "143",
         "Kumud Saini", "Delhi", "146", "Kumud Saini"),
        ("1/8 Elimination", "Main", "Raj kaur", "AIPSCB", "141",
         "Jaswinder Kaur", "Punjab", "139", "Raj kaur"),
        ("1/8 Elimination", "Main", "Mamataj khatun", "AIPSCB", "139",
         "DEEPSHIKHA", "Haryana", "145", "DEEPSHIKHA"),
        ("1/4 Elimination", "Main", "Avneet Kaur", "Punjab", "145",
         "Sakshi chaudhary", "Uttar Pradesh", "146", "Sakshi chaudhary"),
        ("1/4 Elimination", "Main", "Jasveer Kaur", "RSPB", "147",
         "PRAGATI", "Delhi", "143", "Jasveer Kaur"),
        ("1/4 Elimination", "Main", "Risha Rathi", "Uttar Pradesh", "142",
         "Kumud Saini", "Delhi", "143", "Kumud Saini"),
        ("1/4 Elimination", "Main", "Raj kaur", "AIPSCB", "137",
         "DEEPSHIKHA", "Haryana", "145", "DEEPSHIKHA"),
        ("Semifinals", "Main", "Sakshi chaudhary", "Uttar Pradesh", "148",
         "Jasveer Kaur", "RSPB", "146", "Sakshi chaudhary"),
        ("Semifinals", "Main", "Kumud Saini", "Delhi", "145",
         "DEEPSHIKHA", "Haryana", "148", "DEEPSHIKHA"),
        ("Semifinals", "Placement", "Avneet Kaur", "Punjab", "145",
         "PRAGATI", "Delhi", "146", "PRAGATI"),
        ("Semifinals", "Placement", "Risha Rathi", "Uttar Pradesh", "144(x)",
         "Raj kaur", "AIPSCB", "144(10)", "Risha Rathi"),
        ("finals", "Main", "Sakshi chaudhary", "Uttar Pradesh", "148",
         "DEEPSHIKHA", "Haryana", "144", "Sakshi chaudhary"),
        ("finals", "Placement", "Jasveer Kaur", "RSPB", "142",
         "Kumud Saini", "Delhi", "144", "Kumud Saini"),
        ("finals", "Placement", "PRAGATI", "Delhi", "148",
         "Risha Rathi", "Uttar Pradesh", "147", "PRAGATI"),
        ("finals", "Placement", "Avneet Kaur", "Punjab", "145",
         "Raj kaur", "AIPSCB", "147", "Raj kaur"),
    ],
}


#: Vijayawada, February 2026. Only eight archers entered the junior compound
#: women's sixteen draw, so **every** first-round match is a bye - and the
#: reader paired the eight real archers with each other instead of with the
#: byes, inventing three matches and sending three archers into the
#: quarter-finals having "lost".
VIJAYAWADA_PAGES: dict[int, list[tuple[str, ...]]] = {
    # ---- page 14, JUNIOR RECURVE WOMEN -----------------------------------
    # Six of the eight first-round lines are byes and a seventh is a recurve
    # walkover (VARSHA JATRANA, AB), so only M#2 and M#7 were shot. The reader
    # paired the survivors with each other instead.
    14: [
        ("1\8 Elimination", "Main", "Samala Akshara Reddy", "Telangana", "4",
         "SATYABHAMA SAHOO", "Chhattisgarh", "6", "SATYABHAMA SAHOO"),
        ("1\8 Elimination", "Main", "Archisha Rana", "Uttar Pradesh", "6",
         "KAVALI POOJITHA", "Andhra Pradesh", "2", "Archisha Rana"),
        ("Quarter Final", "Main", "Nikita", "Haryana", "6",
         "SATYABHAMA SAHOO", "Chhattisgarh", "0", "Nikita"),
        ("Quarter Final", "Main", "Mohika Mathur", "Delhi", "4",
         "Chesta", "Uttar Pradesh", "6", "Chesta"),
        ("Quarter Final", "Main", "kshma pisda", "Chhattisgarh", "7",
         "Bhawana santosh sattegiri", "Maharashtra", "3", "kshma pisda"),
        ("Quarter Final", "Main", "Archisha Rana", "Uttar Pradesh", "0",
         "Sayali Ujwal Mane", "Maharashtra", "6", "Sayali Ujwal Mane"),
        ("Semi Final", "Main", "Nikita", "Haryana", "6",
         "Chesta", "Uttar Pradesh", "4", "Nikita"),
        ("Semi Final", "Main", "kshma pisda", "Chhattisgarh", "6",
         "Sayali Ujwal Mane", "Maharashtra", "4", "kshma pisda"),
        ("Semi Final", "Placement", "SATYABHAMA SAHOO", "Chhattisgarh", "2",
         "Mohika Mathur", "Delhi", "6", "Mohika Mathur"),
        ("Semi Final", "Placement", "Bhawana santosh sattegiri", "Maharashtra", "6",
         "Archisha Rana", "Uttar Pradesh", "3", "Bhawana santosh sattegiri"),
        ("Final", "Main", "Nikita", "Haryana", "6",
         "kshma pisda", "Chhattisgarh", "0", "Nikita"),
        ("Final", "Placement", "Chesta", "Uttar Pradesh", "1",
         "Sayali Ujwal Mane", "Maharashtra", "7", "Sayali Ujwal Mane"),
        ("Final", "Placement", "Mohika Mathur", "Delhi", "6",
         "Bhawana santosh sattegiri", "Maharashtra", "4", "Mohika Mathur"),
        ("Final", "Placement", "SATYABHAMA SAHOO", "Chhattisgarh", "2",
         "Archisha Rana", "Uttar Pradesh", "6", "Archisha Rana"),
    ],
    # ---- page 20, JUNIOR COMPOUND WOMEN, places 9 to 16 ------------------
    # This document writes a narrow **1 / 0** flag after every score - 1 for
    # the winner, 0 for the loser - so a cell reads "Andhra Pradesh 1" or
    # "Telangana 1381" once the flag runs into the unit or the score. Those
    # digits are not part of either, and are dropped here.
    #
    # Six of the twelve lines are byes. The rank column prints AAI ids, which
    # is where the identifications for this bracket come from: Mandaluru
    # Harini Reddy AAI-010622, ALLURU KANISHKA AAI-6366, KOPPARTHI A.S. LEHYA
    # REDDY AAI-017074, YANAMADALA MEGHANA AAI-014017, SHAIK HUSNA TASLEEM
    # AAI-9512.
    20: [
        ("Quarter Final", "Placement", "YANAMADALA MEGHANA", "Telangana", "",
         "SHAIK HUSNA TASLEEM", "Andhra Pradesh", "", "YANAMADALA MEGHANA"),
        ("Semi Final", "Placement", "ALLURU KANISHKA", "Andhra Pradesh", "144",
         "YANAMADALA MEGHANA", "Telangana", "122", "ALLURU KANISHKA"),
        ("Semi Final", "Placement", "Mandaluru Harini Reddy", "Telangana", "143",
         "KOPPARTHI A.S. LEHYA REDDY", "Andhra Pradesh", "140", "Mandaluru Harini Reddy"),
        ("Final", "Placement", "ALLURU KANISHKA", "Andhra Pradesh", "137",
         "Mandaluru Harini Reddy", "Telangana", "138", "Mandaluru Harini Reddy"),
        ("Final", "Placement", "YANAMADALA MEGHANA", "Telangana", "130",
         "KOPPARTHI A.S. LEHYA REDDY", "Andhra Pradesh", "144", "KOPPARTHI A.S. LEHYA REDDY"),
    ],
    # ---- page 16, JUNIOR COMPOUND WOMEN ---------------------------------
    # The first round is absent entirely: all eight of its lines are an archer
    # against a BYE, which is nobody, so there is no match to record. M#9,
    # M#19 and M#28 are byes too.
    16: [
        ("Quarter Final", "Main", "BANAVATH PRIYA VAISHNAVI", "Andhra Pradesh", "134",
         "Kamini Rawat", "Uttar Pradesh", "133", "BANAVATH PRIYA VAISHNAVI"),
        ("Quarter Final", "Main", "KAMINENI RISHI KEERTHANA", "Andhra Pradesh", "139",
         "aarya mahobia", "Chhattisgarh", "137", "KAMINENI RISHI KEERTHANA"),
        ("Quarter Final", "Main", "PUSHPANJALI", "Rajasthan", "131",
         "Aarya Atul Prasad", "Maharashtra", "143", "Aarya Atul Prasad"),
        ("Semi Final", "Main", "Sandiya", "Uttar Pradesh", "144",
         "BANAVATH PRIYA VAISHNAVI", "Andhra Pradesh", "139", "Sandiya"),
        ("Semi Final", "Main", "KAMINENI RISHI KEERTHANA", "Andhra Pradesh", "142",
         "Aarya Atul Prasad", "Maharashtra", "137", "KAMINENI RISHI KEERTHANA"),
        ("Semi Final", "Placement", "aarya mahobia", "Chhattisgarh", "139",
         "PUSHPANJALI", "Rajasthan", "135", "aarya mahobia"),
        ("Final", "Main", "Sandiya", "Uttar Pradesh", "145",
         "KAMINENI RISHI KEERTHANA", "Andhra Pradesh", "131", "Sandiya"),
        ("Final", "Placement", "BANAVATH PRIYA VAISHNAVI", "Andhra Pradesh", "136",
         "Aarya Atul Prasad", "Maharashtra", "135", "BANAVATH PRIYA VAISHNAVI"),
        ("Final", "Placement", "Kamini Rawat", "Uttar Pradesh", "133",
         "aarya mahobia", "Chhattisgarh", "137", "aarya mahobia"),
    ],
}


#: Jaipur, July 2026. PRIYANSH's 148 in M#4 was not read, so he was recorded
#: as losing a match he won and then turning up in the quarter-finals.
JAIPUR_PAGES: dict[int, list[tuple[str, ...]]] = {
    # ---- page 12, COMPOUND MEN -------------------------------------------
    # M#28 is decided on an X: 146(x) beats 146(10).
    12: [
        ("1/8 Elimination", "Main", "Sahil Rajesh jadhav", "RSPB", "148",
         "Paramjeet Singh", "Haryana", "141", "Sahil Rajesh jadhav"),
        ("1/8 Elimination", "Main", "KUSHAL DALAL", "Haryana", "147",
         "Harsh kumar", "Chandigarh", "145", "KUSHAL DALAL"),
        ("1/8 Elimination", "Main", "Prathamesh Bhalchandra Fuge", "Maharashtra", "149(10)*",
         "Rishabh Yadav", "Haryana", "149(10)", "Prathamesh Bhalchandra Fuge"),
        ("1/8 Elimination", "Main", "PRIYANSH", "Delhi", "148",
         "OJAS PRAVIN DEOTALE", "Maharashtra", "146", "PRIYANSH"),
        ("1/8 Elimination", "Main", "Mitul", "Haryana", "139",
         "Sangampreet singh bisla", "Punjab", "145", "Sangampreet singh bisla"),
        ("1/8 Elimination", "Main", "Aman saini", "Delhi", "149",
         "Sukhmandeep Singh", "Punjab", "141", "Aman saini"),
        ("1/8 Elimination", "Main", "Shivshankar Sakharam Landkar", "AIPSCB", "147",
         "Abhishek Verma", "Delhi", "148", "Abhishek Verma"),
        ("1/8 Elimination", "Main", "Aditya Mittal", "Delhi", "145",
         "RAJAT CHAUHAN", "AIPSCB", "148", "RAJAT CHAUHAN"),
        ("1/4 Elimination", "Main", "Sahil Rajesh jadhav", "RSPB", "150",
         "KUSHAL DALAL", "Haryana", "148", "Sahil Rajesh jadhav"),
        ("1/4 Elimination", "Main", "Prathamesh Bhalchandra Fuge", "Maharashtra", "148",
         "PRIYANSH", "Delhi", "149", "PRIYANSH"),
        ("1/4 Elimination", "Main", "Sangampreet singh bisla", "Punjab", "148",
         "Aman saini", "Delhi", "149", "Aman saini"),
        ("1/4 Elimination", "Main", "Abhishek Verma", "Delhi", "149",
         "RAJAT CHAUHAN", "AIPSCB", "148", "Abhishek Verma"),
        ("SEMIFINALS", "Main", "Sahil Rajesh jadhav", "RSPB", "147",
         "PRIYANSH", "Delhi", "146", "Sahil Rajesh jadhav"),
        ("SEMIFINALS", "Main", "Aman saini", "Delhi", "146",
         "Abhishek Verma", "Delhi", "144", "Aman saini"),
        ("SEMIFINALS", "Placement", "KUSHAL DALAL", "Haryana", "145(10)",
         "Prathamesh Bhalchandra Fuge", "Maharashtra", "145(10)*", "Prathamesh Bhalchandra Fuge"),
        ("SEMIFINALS", "Placement", "Sangampreet singh bisla", "Punjab", "148",
         "RAJAT CHAUHAN", "AIPSCB", "145", "Sangampreet singh bisla"),
        ("FINALS", "Main", "Sahil Rajesh jadhav", "RSPB", "148",
         "Aman saini", "Delhi", "147", "Sahil Rajesh jadhav"),
        ("FINALS", "Placement", "PRIYANSH", "Delhi", "149",
         "Abhishek Verma", "Delhi", "148", "PRIYANSH"),
        ("FINALS", "Placement", "Prathamesh Bhalchandra Fuge", "Maharashtra", "145",
         "Sangampreet singh bisla", "Punjab", "147", "Sangampreet singh bisla"),
        ("FINALS", "Placement", "KUSHAL DALAL", "Haryana", "146(10)",
         "RAJAT CHAUHAN", "AIPSCB", "146(x)", "RAJAT CHAUHAN"),
    ],
}


#: Ernakulam, February 2026. Four of the eight first-round lines are byes, and
#: the reader paired Sandiya and Kumud Saini - both of whom had one - against
#: real archers, so each appeared to lose and then play on.
#:
#: This document writes a shoot-off with a comma, ``142,9`` and ``142,X``.
#: Recorded here in the corpus's own bracket form so the shoot-off columns
#: fill; the value and the winner are unchanged.
ERNAKULAM_PAGES: dict[int, list[tuple[str, ...]]] = {
    # ---- page 32, JUNIOR COMPOUND WOMEN ----------------------------------
    32: [
        ("1/8 ELIMINATION", "Main", "TANVEE VIKRANT DESHMUKH", "Maharashtra", "141",
         "Minal", "Delhi", "144", "Minal"),
        ("1/8 ELIMINATION", "Main", "Raj Aditi kumari", "Jharkhand", "144",
         "Ambika Bhattacharya", "Uttar Pradesh", "143", "Raj Aditi kumari"),
        ("1/8 ELIMINATION", "Main", "AKSHATA SUMIT SAWARKAR", "Maharashtra", "145",
         "K. S. Vhenisa Sree", "Tamilnadu", "143", "AKSHATA SUMIT SAWARKAR"),
        ("1/8 ELIMINATION", "Main", "Ovi Ritesh Dhore", "Maharashtra", "144",
         "PRASHYA S PRADEEP", "Kerala", "139", "Ovi Ritesh Dhore"),
        ("1/4 ELIMINATION", "Main", "Sandiya", "Uttar Pradesh", "144",
         "Minal", "Delhi", "140", "Sandiya"),
        ("1/4 ELIMINATION", "Main", "Raj Aditi kumari", "Jharkhand", "142",
         "Jiya yadav", "Haryana", "143", "Jiya yadav"),
        ("1/4 ELIMINATION", "Main", "Varuni", "Haryana", "140",
         "AKSHATA SUMIT SAWARKAR", "Maharashtra", "138", "Varuni"),
        ("1/4 ELIMINATION", "Main", "Ovi Ritesh Dhore", "Maharashtra", "143",
         "Kumud Saini", "Delhi", "149", "Kumud Saini"),
        ("SEMI FINAL", "Main", "Sandiya", "Uttar Pradesh", "148",
         "Jiya yadav", "Haryana", "138", "Sandiya"),
        ("SEMI FINAL", "Main", "Varuni", "Haryana", "144",
         "Kumud Saini", "Delhi", "147", "Kumud Saini"),
        ("SEMI FINAL", "Placement", "Minal", "Delhi", "142(9)",
         "Raj Aditi kumari", "Jharkhand", "142(x)", "Raj Aditi kumari"),
        ("SEMI FINAL", "Placement", "AKSHATA SUMIT SAWARKAR", "Maharashtra", "142(10)",
         "Ovi Ritesh Dhore", "Maharashtra", "142(9)", "AKSHATA SUMIT SAWARKAR"),
        ("FINAL", "Main", "Sandiya", "Uttar Pradesh", "143",
         "Kumud Saini", "Delhi", "145", "Kumud Saini"),
        ("FINAL", "Placement", "Jiya yadav", "Haryana", "140",
         "Varuni", "Haryana", "144", "Varuni"),
        ("FINAL", "Placement", "Raj Aditi kumari", "Jharkhand", "142",
         "AKSHATA SUMIT SAWARKAR", "Maharashtra", "141", "Raj Aditi kumari"),
        ("FINAL", "Placement", "Minal", "Delhi", "139",
         "Ovi Ritesh Dhore", "Maharashtra", "137", "Minal"),
    ],
}

NOTE = ("Read off the page image by hand on 2026-08-20: the scan's OCR merged "
        "two archers' lines, so the pairings read from this page were wrong.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true",
                        help="report what would be written, write nothing")
    args = parser.parse_args()

    book = load_workbook(DECISIONS)
    if PAGE_SHEET in book.sheetnames:
        sheet = book[PAGE_SHEET]
        header = [str(c.value or "").strip().casefold() for c in sheet[1]]
    else:
        sheet = book.create_sheet(PAGE_SHEET)
        sheet.append(list(PAGE_COLUMNS))
        header = list(PAGE_COLUMNS)
        print(f"created the {PAGE_SHEET!r} sheet")

    at = {name: position for position, name in enumerate(header)}
    already = {
        (str(row[at["source_file"]].value or "").strip(), row[at["page"]].value)
        for row in sheet.iter_rows(min_row=2)
        if row[at["page"]].value is not None
    }

    written = 0
    for source, pages in ((DEHRADUN, DEHRADUN_PAGES), (INDORA, INDORA_PAGES),
                          (VIJAYAWADA, VIJAYAWADA_PAGES),
                          (JAIPUR, JAIPUR_PAGES),
                          (ERNAKULAM, ERNAKULAM_PAGES)):
      for page, matches in sorted(pages.items()):
        if (source, page) in already:
            print(f"  page {page}: already restated, skipped")
            continue
        for round_name, bracket, a, ua, sa, b, ub, sb, winner in matches:
            row = [None] * len(header)
            row[at["source_file"]] = source
            row[at["page"]] = page
            row[at["round"]] = round_name
            row[at["bracket"]] = bracket
            row[at["archer1"]], row[at["unit1"]], row[at["score1"]] = a, ua, sa
            row[at["archer2"]], row[at["unit2"]], row[at["score2"]] = b, ub, sb
            row[at["winner"]] = winner
            row[at["note"]] = NOTE
            if not args.dry_run:
                sheet.append(row)
            written += 1
        print(f"  page {page}: {len(matches)} match(es)")

    if args.dry_run:
        print(f"\nDry run: {written} match(es) would be written.")
        return 0
    if written:
        shutil.copy(DECISIONS, DECISIONS.with_suffix(".xlsx.bak"))
        book.save(DECISIONS)
    print(f"\n{written} match(es) written. Re-run main.py to apply them.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
