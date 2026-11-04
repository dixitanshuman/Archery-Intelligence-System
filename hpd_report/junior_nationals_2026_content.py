"""The six narrative reports from the 46th Junior Nationals, marked up.

The words are the authors' own and are reproduced unedited. What is added here
is structure: running prose from six Word and PDF documents becomes headings,
tables and lists the report stylesheet already knows how to set, so that the
narrative parts and the generated analysis read as one document rather than as
seven attachments in five different typefaces.

Two kinds of change are made to the characters themselves, and both are
mechanical:

*Hyphenation and line breaks introduced by the original layout are removed.*
``qualification-to-\\nknockout`` in a two-column PDF is one word, and keeping
the break would be reproducing the page rather than the text.

*Tables flattened by extraction are set back into columns.* The sports science
report's heart-rate tables carry one ``n / range / mean`` header spanning both
the qualification and elimination groups; extracted to a single line they read
as nonsense, so they are restored to the shape the author built.

No word, figure or judgement is altered in any part. Where two authors state
different figures for the same thing, both statements stand as written and the
disagreement is recorded in the summary section instead.

Each part opens with a provenance block naming the author, the period covered
and the file it came from. That block is the reason a reader can trust a
restyled document: it says plainly that the text was moved, not rewritten, and
where the original lives.
"""

from __future__ import annotations

from typing import Final

from hpd_report.profile import Part

__all__ = ["PART_A", "PART_B", "PART_C", "PART_D", "PART_E", "PART_F", "PART_G"]


#: Named on every provenance block so a reader can go back to an original
#: rather than taking this document's word for it.
_DRIVE_NOTE: Final[str] = (
    "Reproduced unedited from the author's own report. The original is held in "
    "the shared Drive folder for the 46th Junior Nationals."
)


# --------------------------------------------------------------------------- #
# Part A - the Sports Manager's tour report
# --------------------------------------------------------------------------- #

_PART_A_BODY: Final[str] = f"""
<p class="provenance"><strong>Mayank Chaurasia</strong>, Sports Manager,
Vijayi Bharat Foundation. Covering the recurve phase, 20 to 23 October 2026;
submitted 1 November 2026 to the HPD, the Performance Manager and the
Performance team. Source:
<code>VBF_Tour_Report_Junior_Nationals_Jaipur_2026.pdf</code>. {_DRIVE_NOTE}</p>

<h3>A.1&ensp;Summary</h3>

<p class="lead">Six VBF recurve archers competed, five men and one woman.
Qualification was strong in the men's event &mdash; four of the five finished
inside the top eleven, with Atharva Sharma 2nd on 673. None of the six reached
the round of sixteen. Two medals came in the recurve mixed team, a gold for
Atharva Sharma and a bronze for Ujwal Bharat Olekar.</p>

<p>Logistics and LOC arrangements worked well. The issues worth the Performance
team's attention are the qualification-to-knockout gap, a coaching attendance
failure on the training and first competition days, no clarity for athletes on
the T-1 training plan, and one athlete who travelled but could not compete
because his entry was filed by another unit.</p>

<p>This report covers the recurve phase only, to 23 October. The compound phase
and Varuni's competition fall after the handover and are for the Performance
Manager to report.</p>

<h3>A.2&ensp;Competition outcomes</h3>

<h4>Individual recurve &mdash; qualification and knockout</h4>

<table>
  <thead>
    <tr><th>Archer</th><th>Event</th><th class="num">Qual. rank</th>
        <th class="num">Score</th><th>Knockout exit</th></tr>
  </thead>
  <tbody>
    <tr><td class="strong">Atharva Sharma</td><td>Recurve Men</td><td class="num strong">2nd</td><td class="num strong">673</td><td>Lost 1st match, R64</td></tr>
    <tr><td class="strong">Dnyanesh Balaji Cherale</td><td>Recurve Men</td><td class="num">4th</td><td class="num">669</td><td>Lost 2nd match, R32</td></tr>
    <tr><td class="strong">Tharuneesh Jathya Kodandapani</td><td>Recurve Men</td><td class="num">5th</td><td class="num">669</td><td>Lost 2nd match, R32</td></tr>
    <tr><td class="strong">Ujwal Bharat Olekar</td><td>Recurve Men</td><td class="num">11th</td><td class="num">666</td><td>Lost 2nd match, R32</td></tr>
    <tr><td class="strong">Heman Jasuja</td><td>Recurve Men</td><td class="num">30th</td><td class="num">654</td><td>Lost 1st match, R64</td></tr>
    <tr><td class="strong">Srashti Vyas</td><td>Recurve Women</td><td class="num">34th</td><td class="num">606</td><td>Lost 2nd match, R32</td></tr>
    <tr><td class="strong">Vishnu Choudhary</td><td>Recurve Men</td><td class="num">&mdash;</td><td class="num">&mdash;</td><td>Did not participate</td></tr>
  </tbody>
</table>

<h4>Medals</h4>

<table>
  <thead><tr><th>Archer</th><th>Event</th><th>Medal</th></tr></thead>
  <tbody>
    <tr><td class="strong">Atharva Sharma</td><td>Recurve mixed team</td><td class="strong">Gold</td></tr>
    <tr><td class="strong">Ujwal Bharat Olekar</td><td>Recurve mixed team</td><td class="strong">Bronze</td></tr>
  </tbody>
</table>

<p>Both medals were won in mixed team.</p>

<h3>A.3&ensp;The finding that matters &mdash; qualification does not transfer</h3>

<table>
  <thead>
    <tr><th>Stage</th><th class="num">Entered</th><th class="num">Advanced</th>
        <th class="num">Conversion</th></tr>
  </thead>
  <tbody>
    <tr><td>Into the knockout bracket</td><td class="num">6</td><td class="num">6</td><td class="num strong">100%</td></tr>
    <tr><td>R64 &rarr; R32</td><td class="num">6</td><td class="num">4</td><td class="num strong">67%</td></tr>
    <tr><td>R32 &rarr; R16</td><td class="num">4</td><td class="num">0</td><td class="num strong">0%</td></tr>
    <tr><td>R16 &rarr; quarter-final</td><td class="num">0</td><td class="num">0</td><td class="num">&mdash;</td></tr>
  </tbody>
</table>

<p>All six archers reached the knockout bracket, four of them won a match, and
not one reached the last sixteen. Four of the five men qualified inside the top
eleven of the field. The scores are not the problem: 673, 669, 669, 666 and 654
are competitive junior numbers, and a 2nd seed is in the strongest possible
position going into a bracket. The problem is what happens when the format
changes.</p>

<p>Four separate archers lost at the round of thirty-two. One archer falling at
that stage is a draw; four is a pattern, and it is the same stage every time.</p>

<p>Three things change between qualification and a head-to-head match, and we
currently train for only the first:</p>

<ul>
  <li><strong>Scoring.</strong> Qualification rewards a high aggregate over 72
      arrows, where one weak arrow is diluted. The set system rewards winning
      three-arrow blocks &mdash; a single poor set costs two points regardless
      of how well the rest is shot. Consistency over distance is not the same
      skill as winning short blocks.</li>
  <li><strong>Rhythm.</strong> Alternating shooting on a 20-second clock
      removes an archer's self-paced routine. In qualification they shoot six
      arrows to their own tempo; in a match they shoot one arrow, wait, and
      shoot again under someone else's rhythm.</li>
  <li><strong>Presence.</strong> A named opponent, a scoreboard and a crowd
      change arousal. Qualification is an individual task against a target; a
      match is a contest against a person. Atharva Sharma is the clearest case.
      Second in qualification on 673, out in his first knockout match.</li>
</ul>

<h3>A.4&ensp;Recommended training strategy for head-to-head</h3>

<p>These build on Strategic Priority 3 of the Archery Performance Plan, which
already commits the programme to weekly match-play sessions, pressure protocols
and situation-based training. The results above suggest those commitments are
not yet landing in practice.</p>

<h4>A&ensp;Make match-play a scored, standing fixture</h4>
<ul class="tight">
  <li>Weekly internal ladder under the full set system, alternating shoot,
      20-second clock, with results recorded and published to the squad. Not a
      casual shoot-off at the end of a session &mdash; a fixture with
      standings.</li>
  <li>Log a knockout win rate per archer alongside the qualification average.
      The programme currently measures only the number that did not predict the
      outcome. What is measured is what improves.</li>
</ul>

<h4>B&ensp;Train the situations that actually decide matches</h4>
<ul class="tight">
  <li><strong>Start matches from a deficit.</strong> Begin at 0&ndash;2 or
      0&ndash;4 down. Archers must learn to win from behind rather than only to
      protect a lead.</li>
  <li><strong>Start matches from in front.</strong> Begin at 4&ndash;0 up and
      require the close. Losing a won position is a distinct failure mode and
      needs its own reps.</li>
  <li><strong>Shoot-off as a daily close.</strong> Every session ends with a
      single arrow, closest to centre, recorded. Shoot-offs decide matches and
      are almost never practised under consequence.</li>
  <li><strong>First-arrow drill.</strong> A high proportion of matches are lost
      in the opening set. Train the first arrow cold, with a fixed pre-match
      routine, at the start of a session rather than after fifty warm-up
      arrows.</li>
</ul>

<h4>C&ensp;Add consequence</h4>
<ul class="tight">
  <li>Stakes on the result &mdash; the losing archer runs the kit collection,
      or the session extends. Pressure that is merely described is not
      pressure.</li>
  <li>Bracket simulation against their real seed. An archer who qualified 2nd
      should practise carrying the expectation of being 2nd, including the
      first-match-against-a-lower-seed scenario that caught Atharva.</li>
</ul>

<h4>D&ensp;Fix the T-1 day</h4>
<ul class="tight">
  <li>A written T-1 protocol issued to every archer before departure: arrow
      count, intensity, equipment checks, sight marks, timings and reporting.
      The athletes on this tour had no clarity on what T-1 training was for,
      and that is a planning gap rather than an athlete failure.</li>
</ul>

<h3>A.5&ensp;Travel, accommodation and LOC arrangements</h3>

<h4>What worked</h4>
<ul class="tight">
  <li><strong>Airport transfers</strong> &mdash; Ola / Uber used in Jaipur.
      Straightforward and cost-effective for a small group.</li>
  <li><strong>Local transport</strong> &mdash; a taxi engaged for the full day,
      which gave the staff flexibility across venue, hotel and station.</li>
  <li><strong>LOC accommodation</strong> &mdash; all archers were moved to
      Urban Suites Hotel, provided by the LOC, on the morning of 21 October at
      08:30. The hotel was good, meals were timely, and the LOC organised
      transport to the venue and back. This should be recorded as a positive
      against the Rajasthan Archery Association.</li>
</ul>

<h4>Venue change on the training day</h4>
<ul class="tight">
  <li>The competition venue was occupied by the Rajasthan Senior State trials
      on 21 October, so training took place at the archery ground of Sawai
      Mansingh Stadium instead.</li>
  <li>Training on T-1 therefore happened at a different field of play from the
      competition. For future tours, confirm T-1 venue availability with the
      LOC at the point of entry confirmation, so that any substitute venue is
      known before travel.</li>
</ul>

<h3>A.6&ensp;Issues for the Performance team</h3>

<p><strong>Coaching attendance.</strong> Coach Deepak Malik did not attend
training on 21 October and arrived late on 22 October, after the competition had
started.</p>

<p><strong>Entry for Vishnu Choudhary</strong> was filed by the Railways team,
and he was therefore unable to compete. He travelled with the contingent and
incurred full travel and accommodation cost for no competitive outcome, and lost
a competition from his season. A root-cause note is needed, and an
entry-ownership check for every athlete against the AAI entry deadline must
become a standing pre-tour action.</p>

<h3>A.7&ensp;Handover</h3>

<ul class="tight">
  <li>The Sports Manager departed Jaipur with the recurve archers on the evening
      of 23 October, by train, as planned.</li>
  <li>Responsibility for the remaining contingent was handed to Arnab Das,
      Performance Manager, covering the compound phase on 24&ndash;25 October
      and the return on 26 October.</li>
  <li>The compound phase outcome, including Varuni's result, is to be reported
      separately by the Performance Manager.</li>
</ul>

<p class="note">Prepared by Mayank Chaurasia, Sports Manager, Vijayi Bharat
Foundation &mdash; Archery. Submitted 1 November 2026. Covers the recurve phase
of the 46th NTPC Junior National Archery Championship at Jaipur, Rajasthan, 20
to 23 October 2026.</p>
"""


# --------------------------------------------------------------------------- #
# Part B - the Performance Manager's observations
# --------------------------------------------------------------------------- #

_PART_B_BODY: Final[str] = f"""
<p class="provenance"><strong>Arnab Das</strong>, Performance Manager &mdash;
Archery, Vijayi Bharat Foundation. Observations across the championship,
including the compound phase after the handover of 23 October 2026; filed
3 November 2026. Source:
<code>2026 Junior National Archery Championships Report.docx</code>.
{_DRIVE_NOTE}</p>

<h3>B.1&ensp;Logistics and operations</h3>

<p class="lead">The overall logistics for the championship were well planned and
effectively managed by the Sports Manager. Arrangements ensured that athletes
were able to access training facilities prior to the commencement of
competition, facilitating adequate preparation.</p>

<p>As the primary competition venue was unavailable on the day preceding the
event due to the conduct of the Rajasthan Senior State Selection Trials, an
alternative training venue was identified and organized. This ensured that
athletes were still able to complete their pre-competition training session as
scheduled.</p>

<h3>B.2&ensp;Athlete support and welfare</h3>

<p>Support staff were proactive in addressing athlete requirements throughout
the event. This included timely management of illness-related issues and
responsiveness to other athlete concerns during the competition period,
contributing positively to athlete welfare and participation.</p>

<h3>B.3&ensp;Coaching support</h3>

<p>Coach Sandeep demonstrated strong commitment and availability throughout the
championship, attending all scheduled training sessions and competition days.</p>

<p>Coach Deepak was absent during the training session held on the day prior to
competition. Additionally, he arrived late on at least two competition days,
which impacted the consistency of coaching support available to athletes.</p>

<h3>B.4&ensp;Competition participation</h3>

<p>Athlete Atharva participated in the Rajasthan Senior State Selection Trials
in addition to the Junior National Championships. This was an unplanned
competition activity that occurred immediately prior to the main event.</p>

<h3>B.5&ensp;Performance observations</h3>

<p>Several athletes delivered strong performances during the ranking round.
Atharva, Dyanesh, Tharuneesh, and Ujjwal each secured top-five finishes in
qualification. However, despite their strong ranking-round performances, all
four athletes were eliminated in the head-to-head rounds by opponents they were
expected to defeat based on prior assessments and performance standards.</p>

<p>In contrast, Heman, Varuni, and Srashti recorded below-expected scores in the
ranking round and were subsequently eliminated in the early stages of the
head-to-head competition.</p>

<h3>B.6&ensp;Key takeaways</h3>

<ul>
  <li>Competition logistics and athlete support arrangements were effectively
      managed.</li>
  <li>Alternative training arrangements mitigated venue availability
      constraints.</li>
  <li>Coaching support from Coach Sandeep was consistent and reliable
      throughout the event.</li>
  <li>Variability in coach attendance and punctuality should be reviewed to
      ensure optimal athlete support.</li>
  <li>A notable gap was observed between ranking-round performance and
      head-to-head match performance for several athletes, indicating a need
      for greater focus on match-play execution, decision-making under
      pressure, and competition readiness.</li>
  <li>Early eliminations of some athletes were linked to lower qualification
      scores, highlighting the need for improved consistency in ranking-round
      performance.</li>
</ul>

<div class="insight negative">
  <div class="observation">Two reports name the same coaching attendance
  failure independently.</div>
  <div class="evidence">B.3 records Coach Deepak absent from the T-1 training
  session and arriving late on at least two competition days; A.6 records the
  same absence on 21 October and a late arrival on 22 October after competition
  had started.</div>
  <div class="reason">The Sports Manager and the Performance Manager were
  reporting separately, on different parts of the championship, and agree. It
  is carried here because it is the one issue in this pack raised twice.</div>
</div>

<p class="note">Filed by Arnab Das, Performance Manager &mdash; Archery,
Vijayi Bharat Foundation. Covers the 2026 Junior National Archery
Championships, Jaipur.</p>
"""


# --------------------------------------------------------------------------- #
# Part C - the coach's competition report
# --------------------------------------------------------------------------- #

_PART_C_BODY: Final[str] = f"""
<p class="provenance"><strong>Deepak Malik</strong>, Archery Coach, Vijayi
Bharat Foundation High Performance Centre. Covering the whole contingent,
21 to 26 October 2026. Source:
<code>VBF_Junior_National_Archery_Report_Jaipur_2026 2.pdf</code>.
{_DRIVE_NOTE}</p>

<div class="tiles">
  <div class="tile"><div class="label">archers</div><div class="value">7</div></div>
  <div class="tile"><div class="label">medals</div><div class="value">3</div></div>
  <div class="tile"><div class="label">disciplines</div><div class="value">3</div></div>
</div>

<h3>C.1&ensp;Overview</h3>

<p class="lead">Vijayi Bharat Foundation participated in the Junior National
Archery Championship held in Jaipur, Rajasthan, from 21 to 26 October 2026.
Seven archers competed across Recurve Men, Recurve Women, and Compound Women
events. The team returned with three medals: one gold, one silver, and one
bronze.</p>

<h3>C.2&ensp;Athlete-wise performance</h3>

<table>
  <thead>
    <tr><th>Category</th><th>Archer</th><th class="num">Qual. score</th>
        <th class="num">Rank</th><th>Qual. medal</th><th>Team medal</th>
        <th>Elimination result</th></tr>
  </thead>
  <tbody>
    <tr><td>Recurve Men</td><td class="strong">Athrava</td><td class="num strong">673</td><td class="num strong">2nd</td><td class="strong">Silver (qualification)</td><td class="strong">Gold (Mixed Team)</td><td>Lost in 1st match</td></tr>
    <tr><td>Recurve Men</td><td class="strong">Dnyanesh</td><td class="num">669</td><td class="num">4th</td><td>&mdash;</td><td>&mdash;</td><td>Lost in 2nd match</td></tr>
    <tr><td>Recurve Men</td><td class="strong">Tharuneesh</td><td class="num">669</td><td class="num">5th</td><td>&mdash;</td><td>&mdash;</td><td>Lost in 2nd match</td></tr>
    <tr><td>Recurve Men</td><td class="strong">Ujwal</td><td class="num">666</td><td class="num">11th</td><td>&mdash;</td><td class="strong">Bronze (Mixed Team)</td><td>Lost in 2nd match</td></tr>
    <tr><td>Recurve Men</td><td class="strong">Heman</td><td class="num">654</td><td class="num">30th</td><td>&mdash;</td><td>&mdash;</td><td>Lost in 1st match</td></tr>
    <tr><td>Recurve Women</td><td class="strong">Srashti Vyas</td><td class="num">606</td><td class="num">34th</td><td>&mdash;</td><td>&mdash;</td><td>Lost in 2nd match</td></tr>
    <tr><td>Compound Women</td><td class="strong">Varuni</td><td class="num">686</td><td class="num">18th</td><td>&mdash;</td><td>&mdash;</td><td>Lost in 3rd match</td></tr>
  </tbody>
</table>

<h3>C.3&ensp;Medal summary</h3>

<table>
  <thead><tr><th>Medal</th><th>Athlete / event</th><th class="num">Count</th></tr></thead>
  <tbody>
    <tr><td class="strong">Gold</td><td>Athrava &ndash; Mixed Team</td><td class="num">1</td></tr>
    <tr><td class="strong">Silver</td><td>Athrava &ndash; Qualification Round</td><td class="num">1</td></tr>
    <tr><td class="strong">Bronze</td><td>Ujwal &ndash; Mixed Team</td><td class="num">1</td></tr>
  </tbody>
</table>

<h3>C.4&ensp;Positive observations</h3>

<ul>
  <li>Qualification-round scores were encouraging, with Athrava finishing second
      on 673 points and Dnyanesh and Tharuneesh scoring 669 points each.</li>
  <li>Athletes generally matched their established ground/practice scores in the
      competition environment.</li>
  <li>The team secured three medals, including a Mixed Team gold and bronze,
      alongside Athrava's qualification-round silver.</li>
</ul>

<h3>C.5&ensp;Areas for improvement</h3>

<ul>
  <li>Pre-competition routine was not followed consistently.</li>
  <li>More exposure to one-versus-one (1v1) match situations is required.</li>
  <li>Executing process and good shot when required to hit 10 for winning.</li>
  <li>Some archers changed their shooting style when facing difficult or
      high-pressure situations.</li>
</ul>

<h3>C.6&ensp;Preparation plan for the next competition</h3>

<ul>
  <li>Follow a consistent pre-match routine at the competition, including
      meditation and a structured warm-up just like we do in practice.</li>
  <li>Increase the number of 1v1 matches during practice and deliberately
      create challenging, pressure-based situations on the practice field.</li>
  <li>Simulate the atmosphere and demands of national championships and
      selection trials during training.</li>
  <li>Reinforce technical and shot-process consistency under pressure, so
      athletes rely on their trained shooting style rather than making reactive
      changes.</li>
</ul>

<h3>C.7&ensp;Conclusion</h3>

<p>The Junior National Archery Championship in Jaipur provided valuable
competitive exposure for the seven Vijayi Bharat Foundation archers. The
three-medal return and encouraging qualification scores were positive outcomes.
The next phase of preparation will prioritise reliable pre-match routines,
pressure simulation, and stronger 1v1 match performance to help athletes convert
qualification-round potential into elimination-round success.</p>

<p class="note">Submitted by Deepak Malik, Archery Coach, Vijayi Bharat
Foundation High Performance Centre.</p>
"""


# --------------------------------------------------------------------------- #
# Part D - a coach's single-athlete competition report
# --------------------------------------------------------------------------- #

_PART_D_BODY: Final[str] = f"""
<p class="provenance"><strong>Kokkula Sandeep</strong>, Archery Coach, Vijayi
Bharat Foundation. A single-athlete report on Tharuneesh, covering
21 to 28 October 2026. Source:
<code>Competition Report 46th ntpc Junior National.docx</code>. {_DRIVE_NOTE}</p>

<table>
  <thead><tr><th>Field</th><th>Detail</th></tr></thead>
  <tbody>
    <tr><td class="strong">Name of the competition</td><td>46th NTPC Junior National Archery Championship</td></tr>
    <tr><td class="strong">Venue of the competition</td><td>Jaipur, Rajasthan.</td></tr>
    <tr><td class="strong">Date of competition</td><td>21/10/2026 to 28/10/2026.</td></tr>
    <tr><td class="strong">Name of the coach</td><td>Kokkula Sandeep, Archery coach.</td></tr>
    <tr><td class="strong">Name of the athlete</td><td>Tharuneesh</td></tr>
  </tbody>
</table>

<h3>D.1&ensp;Readiness</h3>

<p>Athlete has done his protocols and got ready for competition. No symptoms of
illness etc.</p>

<h3>D.2&ensp;Qualification event</h3>

<p>In the qualification event he showed improvement compared than practice
scores in 70 x 2 i.e., 669 and stood in 5th position. But consistency is
lacking.</p>

<h3>D.3&ensp;Team event</h3>

<p>In the Team event archer showed his best performance by maintaining his score
by 10,9&hellip;. Rather than that the remaining team members have shown more
supportiveness.</p>

<h3>D.4&ensp;Mixed event</h3>

<p>In the mixed event the archer entered in to arena with confidence and
expectations but was unable to perform as per requirement but still tried to
maintain his best score with in the limits but the match was lost and archer got
little bit upset.</p>

<p>In mean while I asked the psychologist support available to have a chat with
archer. so that he might let it go what happened and get prepared for upcoming
elimination matches which is important.</p>

<h3>D.5&ensp;Elimination matches</h3>

<p>In 1/32 elimination match the athlete performed with no competition pressure
and won the set with 7-1 but did not reach the expectations which was to win set
with 6-0.</p>

<p>In 1/16 elimination match the athlete started the set with 0 -2. But still
performed well and scored 4 &ndash; 4, In the last set the archer shot well for
first two arrows and the last arrow required is &lsquo;9&rsquo; to win the set
but archer shot &lsquo;7&rsquo; instead, where the score has become
&lsquo;4-6&rsquo; and opponent won the match. The archer did not show any
negative pressure, anxiety or hesitation but due to his lack of experience in
the elimination matches he was unable to keep up his mark as per
expectations.</p>

<h3>D.6&ensp;Conclusion</h3>

<p>The archer is lacking experience in one-to-one fight which need to be
developed in practice by making some drills and making him to play round robin
fights with his fellow archers, and need to analysis his performance in upcoming
competition. Also, the archer is lacking in consistency in qualification event
where one to two rounds in 12 rounds (70 x 2) is getting low than benchmark
which is &lsquo;55&rsquo; for every round.</p>

<div class="insight watch">
  <div class="observation">The only arrow-level account of a lost match in this
  pack.</div>
  <div class="evidence">Trailing 0&ndash;2, level at 4&ndash;4, a 9 needed on
  the last arrow of the last set and a 7 shot &mdash; 4&ndash;6. The coach
  attributes it to inexperience in one-to-one matches rather than to anxiety or
  hesitation, neither of which he observed.</div>
  <div class="reason">Carried because it is the mechanism behind the conversion
  figure in A.3, described at the level of a single arrow by the coach standing
  behind the athlete.</div>
</div>

<p class="note">Signed Kokkula Sandeep, Archery Coach. Round naming is the
author's: the 1/32 and 1/16 matches are the round of 64 and the round of 32 in
the result sheets reproduced in Part G.</p>
"""


# --------------------------------------------------------------------------- #
# Part E - the sports science report
# --------------------------------------------------------------------------- #

_PART_E_BODY: Final[str] = f"""
<p class="provenance"><strong>Kiran Mondal</strong>, Ph.D., AEP, Sports
Scientist, Vijayi Bharat Foundation High Performance Center. Heart rate at draw,
anchor and release for every arrow, with arrow score, for two archers; dated
30 October 2026. Source:
<code>Sports Science Report_HR_Dnyanesh &amp; Varuni_Junior National 2026_v2.docx</code>.
{_DRIVE_NOTE}</p>

<table>
  <thead><tr><th>Item</th><th>Details</th></tr></thead>
  <tbody>
    <tr><td class="strong">Archers</td><td>Dnyanesh (Seed 4) &ndash; Scoring 22/10/2026, Eliminations 23/10/2026<br/>Varuni (Seed 18) &ndash; Scoring 24/10/2026, Eliminations 25/10/2026</td></tr>
    <tr><td class="strong">Data</td><td>Heart rate (HR) at Draw, Anchor and Shooting (release) for every arrow, with arrow score</td></tr>
    <tr><td class="strong">Prepared by</td><td>Kiran Mondal, Ph.D., AEP &ndash; Sports Scientist, Vijay Bharat Foundation High Performance Center</td></tr>
  </tbody>
</table>

<h3>E.1&ensp;Executive summary</h3>

<p class="lead"><strong>Logistics:</strong> travel and accommodation were good.
Athlete education, pre-competition briefings from every service provider,
mandatory warm-up/cool-down and food-habit education are required.</p>

<p><strong>Dnyanesh:</strong> 669 in qualification; won 6&ndash;0 vs Seed 61 and
lost 4&ndash;6 vs Seed 36 in eliminations. His 10/X arrows came mostly at
shooting HR below ~140 bpm, and HR built up across each end with lower scores on
later arrows.</p>

<p><strong>Dnyanesh &ndash; qualification vs elimination:</strong> shooting HR
was lower in eliminations at every score level, except the deciding end of the
4&ndash;6 loss (HR up to 158 bpm; scores 9, 9, 8).</p>

<p><strong>Varuni:</strong> 687 in qualification; won two matches and lost
143&ndash;146 to Seed 2. In qualification, high HR (up to 166 bpm) did not
affect her scores; in eliminations, her 10/X rate fell from 69% (&lt;140 bpm) to
43% (&ge;150 bpm).</p>

<p><strong>Priorities:</strong> between-arrow HR recovery for Dnyanesh, arousal
regulation under match pressure for Varuni, and continuous HR recording for
both.</p>

<h3>E.2&ensp;General observations</h3>

<table>
  <thead><tr><th>Area</th><th>Observation</th><th>Action</th></tr></thead>
  <tbody>
    <tr><td class="strong">Travel arrangements</td><td>Good</td><td>Continue current arrangements.</td></tr>
    <tr><td class="strong">Accommodation</td><td>Good</td><td>Continue current standards.</td></tr>
    <tr><td class="strong">Athlete education</td><td>Required</td><td>Education sessions before the next competition.</td></tr>
    <tr><td class="strong">Pre-competition briefing</td><td>Required from every service provider</td><td>Each service provider to brief archers before competition.</td></tr>
    <tr><td class="strong">Warm-up and cool-down</td><td>Enforcement required</td><td>Make warm-up and cool-down mandatory and supervised.</td></tr>
    <tr><td class="strong">Food habits</td><td>Education required</td><td>Nutrition education on competition-day food and hydration.</td></tr>
  </tbody>
</table>

<h3>E.3&ensp;Heart rate analysis &mdash; Dnyanesh (Seed 4)</h3>

<p><strong>Results:</strong> Qualification 669 (338 + 331, 12 X). Eliminations
&ndash; won 6&ndash;0 vs Adarsh Prasad (Seed 61); lost 4&ndash;6 vs Kantariya
Abhaybhai Jagadishbhai (Seed 36).</p>

<h4>Shooting HR by score</h4>

<table>
  <thead>
    <tr><th rowspan="2">Score</th><th colspan="3">Qualification</th>
        <th colspan="3">Elimination</th><th rowspan="2" class="num">Elim &minus; Qual</th></tr>
    <tr><th class="num">n</th><th>Range (bpm)</th><th class="num">Mean (bpm)</th>
        <th class="num">n</th><th>Range (bpm)</th><th class="num">Mean (bpm)</th></tr>
  </thead>
  <tbody>
    <tr><td class="strong">X</td><td class="num">11</td><td>126&ndash;151</td><td class="num">135.5</td><td class="num">4</td><td>99&ndash;141</td><td class="num">126.8</td><td class="num strong">&minus;8.7</td></tr>
    <tr><td class="strong">10</td><td class="num">17</td><td>124&ndash;153</td><td class="num">138.8</td><td class="num">7</td><td>110&ndash;139</td><td class="num">128.6</td><td class="num strong">&minus;10.2</td></tr>
    <tr><td class="strong">9</td><td class="num">36</td><td>130&ndash;156</td><td class="num">141.3</td><td class="num">10</td><td>124&ndash;153</td><td class="num">134.9</td><td class="num strong">&minus;6.4</td></tr>
    <tr><td class="strong">8</td><td class="num">6</td><td>127&ndash;156</td><td class="num">141.8</td><td class="num">3</td><td>105&ndash;158</td><td class="num">132.3</td><td class="num strong">&minus;9.5</td></tr>
    <tr><td class="strong">&lt;8</td><td class="num">1</td><td>127</td><td class="num">127.0</td><td class="num">0</td><td>&ndash;</td><td class="num">&ndash;</td><td class="num">&ndash;</td></tr>
  </tbody>
</table>

<p><strong>Lower HR, better arrows:</strong> 10/X on 50% of arrows below 140 bpm
vs 29% at &ge;140 bpm in qualification (53% vs 20% in eliminations).</p>

<p><strong>Qualification vs elimination:</strong> shooting HR was 6&ndash;10 bpm
lower in eliminations for every score (partly due to unusually low Match 2,
Ends 1&ndash;2 readings of 99&ndash;110 bpm). Exception: deciding end of Match 2
(trailing 3&ndash;5) &ndash; HR 141 &rarr; 153 &rarr; 158 bpm, scores 9, 9, 8;
the tied end lost the match 4&ndash;6.</p>

<p><strong>HR builds up within an end:</strong> shooting HR rose from 134 bpm
(arrow 1) to ~142 bpm (arrows 5&ndash;6); 10/X on 58% of arrows 1&ndash;3 vs 22%
of arrows 4&ndash;6.</p>

<p><strong>HR rising during aiming:</strong> when HR rose from anchor to
release, 10/X dropped to 30% (vs 50% when HR was steady or falling).</p>

<h3>E.4&ensp;Heart rate analysis &mdash; Varuni (Seed 18)</h3>

<p><strong>Results:</strong> Qualification 687 (340 + 347, 21 X). Eliminations
&ndash; won 145&ndash;139 vs Lavanya (Seed 47); won 140&ndash;135 vs M.S. Nehaa
Sri (Seed 15); lost 143&ndash;146 vs Prithika Pradeep (Seed 2).</p>

<h4>Shooting HR by score</h4>

<table>
  <thead>
    <tr><th rowspan="2">Score</th><th colspan="3">Qualification</th>
        <th colspan="3">Elimination</th><th rowspan="2" class="num">Elim &minus; Qual</th></tr>
    <tr><th class="num">n</th><th>Range (bpm)</th><th class="num">Mean (bpm)</th>
        <th class="num">n</th><th>Range (bpm)</th><th class="num">Mean (bpm)</th></tr>
  </thead>
  <tbody>
    <tr><td class="strong">X</td><td class="num">19</td><td>123&ndash;161</td><td class="num">145.1</td><td class="num">11</td><td>132&ndash;157</td><td class="num">144.3</td><td class="num strong">&minus;0.8</td></tr>
    <tr><td class="strong">10</td><td class="num">21</td><td>126&ndash;163</td><td class="num">141.9</td><td class="num">14</td><td>134&ndash;154</td><td class="num">142.9</td><td class="num strong">+1.0</td></tr>
    <tr><td class="strong">9</td><td class="num">27</td><td>120&ndash;166</td><td class="num">143.5</td><td class="num">18</td><td>130&ndash;158</td><td class="num">146.1</td><td class="num strong">+2.6</td></tr>
    <tr><td class="strong">8</td><td class="num">3</td><td>144&ndash;153</td><td class="num">147.7</td><td class="num">2</td><td>141&ndash;153</td><td class="num">147.0</td><td class="num strong">&minus;0.7</td></tr>
    <tr><td class="strong">&lt;8</td><td class="num">0</td><td>&ndash;</td><td class="num">&ndash;</td><td class="num">0</td><td>&ndash;</td><td class="num">&ndash;</td><td class="num">&ndash;</td></tr>
  </tbody>
</table>

<p><strong>Qualification:</strong> HR did not affect her score &ndash; 10/X on
54&ndash;62% of arrows in every HR band, including 160+ bpm. Scoring 2 was shot
at ~5 bpm higher HR yet scored higher (347 vs 340).</p>

<p><strong>Elimination:</strong> 10/X rate fell as HR rose &ndash; 69%
(&lt;140 bpm), 56% (140&ndash;149 bpm), 43% (&ge;150 bpm). Her 9s were shot
~2.6 bpm higher than in qualification.</p>

<p><strong>HR rose with opponent strength:</strong> match mean 138 &rarr; 146
&rarr; 150 bpm (Seeds 47 &rarr; 15 &rarr; 2). In the loss to Seed 2, both lost
ends were shot at 152&ndash;158 bpm.</p>

<h3>E.5&ensp;Recommendations</h3>

<ul>
  <li><strong>Dnyanesh:</strong> between-arrow reset and breathing control
      during the hold; practise 6-arrow ends with HR monitoring; preliminary
      release target &le;140 bpm.</li>
  <li><strong>Varuni:</strong> pressure-simulation match play and a pre-end
      arousal-regulation routine; preliminary release target &le;150 bpm in
      matches.</li>
  <li><strong>Monitoring:</strong> use continuous HR recording (chest strap with
      arrow time markers) &ndash; the anchor was not the lowest HR point in most
      arrows.</li>
  <li><strong>Data check:</strong> verify Dnyanesh's Match 2, Ends 1&ndash;2 HR
      (99&ndash;110 bpm) against the device record.</li>
</ul>

<p class="note">Note: 8 and &lt;8 categories have few arrows and are indicative
only. Detailed data: <code>HR_Dnynesh &amp; Varuni_Junior National 2026.xlsx</code>.
Kiran Mondal, Ph.D., AEP, Sports Scientist, Vijay Bharat Foundation High
Performance Center.</p>
"""


# --------------------------------------------------------------------------- #
# Part F - the physiotherapist's day-wise report
# --------------------------------------------------------------------------- #

_PART_F_BODY: Final[str] = f"""
<p class="provenance"><strong>Yash V Sutaria</strong>, Sports Physiotherapist,
Vijayi Bharat Foundation. Day-wise record for seven archers, 20 to 26 October
2026 at the Jagatpura Shooting Range, Jaipur. Source:
<code>Sports Physiotherapist Report- Archery Junior Nationals.docx</code>.
{_DRIVE_NOTE}</p>

<table>
  <thead><tr><th>Field</th><th>Detail</th></tr></thead>
  <tbody>
    <tr><td class="strong">Competition name</td><td>46th NTPC Archery Junior Nationals</td></tr>
    <tr><td class="strong">Competition duration</td><td>20th October to 26th October 2026</td></tr>
    <tr><td class="strong">Venue</td><td>Jagatpura Shooting Range, Jaipur, Rajasthan</td></tr>
    <tr><td class="strong">Number of athletes</td><td>7 (6 Recurve, 1 compound)</td></tr>
    <tr><td class="strong">Physiotherapist name</td><td>Yash V Sutaria</td></tr>
  </tbody>
</table>

<h3>F.1&ensp;Day-wise summary</h3>

<h4>21st October 2026</h4>
<p>Practice sessions were conducted a day prior to competition at SMS stadium
Jaipur on</p>
<p>Supervised warm up sessions and cool down sessions were conducted for all the
athletes as per the warm up protocol already conducted at the VBF campus.</p>
<p>Vishnu and Heman complained of soreness in the Rt Trapezius and Shoulder
hence MFR sessions were conducted on the ground.</p>
<p>All the athletes were given electrolytes and advised on maintaining a proper
warm up/ cool down program and to maintain adequate hydration</p>
<p>The night prior to the competition, I got a call from Atharva around 11 pm
with complaints of fever and headache. Hence I reached his hotel around 11:30
pm, assessed for s/o fever and appropriate medicines were given.</p>

<h4>22nd October 2026</h4>
<p>The next morning on the competition day, athletes were watched and frequently
asked if they were feeling well and whether they needed any supportive treatment
or any oral rehydration solutions.</p>
<p>Atharva did not have fever, however another dose was given on the ground
itself as he was complaining of headache. He was feeling better in the
afternoon.</p>

<h4>23rd October 2026</h4>
<p>In the afternoon, Varuni had c/o blocked nose and sore throat. Appropriate
medicines and electrolytes were given to her at her Hotel's reception area and
was advised warm turmeric milk, salt water gargles.</p>

<h4>24th October 2026</h4>
<p>The next day proper warm up sessions were taken for Varuni, and she had no
s/o cold/cough.</p>
<p>However, post her match on day 1, she had issues with vomiting and nausea in
the evening around 8 pm. Hence she was called in the reception area of her hotel
and, Ondansetron 4 mg was given to her for the same.</p>

<h4>25th October 2026</h4>
<p>On the last day of competition, she had no c/o vomiting or nausea, proper
warm up was conducted for her and she had c/o mild niggles and soreness in B/L
trapezius which was managed on the field.</p>

<div class="insight watch">
  <div class="observation">Two of the seven archers carried an illness through
  their competition days.</div>
  <div class="evidence">Atharva was treated for fever and headache at 23:30 the
  night before his qualification, and again on the ground the next morning;
  Varuni was treated for a sore throat on 23 October and for vomiting and
  nausea on the evening of 24 October, between her two competition days.</div>
  <div class="reason">Recorded because no other report in this pack mentions it,
  and both archers' results are discussed at length in Parts A to E without
  it. Association only &mdash; this pack does not claim the illness caused the
  results.</div>
</div>

<p class="note">Submitted by Yash V Sutaria, Sports Physiotherapist, Vijayi
Bharat Foundation. The sentence closing the first paragraph of 21 October is
incomplete in the original and is reproduced as written.</p>
"""


# --------------------------------------------------------------------------- #
# The parts
# --------------------------------------------------------------------------- #

PART_A: Final[Part] = Part(
    letter="A",
    title="Tour report &mdash; recurve phase",
    short_title="Tour report",
    author="Mayank Chaurasia, Sports Manager",
    body=_PART_A_BODY,
)

PART_B: Final[Part] = Part(
    letter="B",
    title="Observations report &mdash; the championship",
    short_title="Performance Manager's observations",
    author="Arnab Das, Performance Manager &mdash; Archery",
    body=_PART_B_BODY,
)

PART_C: Final[Part] = Part(
    letter="C",
    title="Competition report &mdash; the contingent",
    short_title="Coach's competition report",
    author="Deepak Malik, Archery Coach",
    body=_PART_C_BODY,
)

PART_D: Final[Part] = Part(
    letter="D",
    title="Competition report &mdash; Tharuneesh",
    short_title="Coach's report on Tharuneesh",
    author="Kokkula Sandeep, Archery Coach",
    body=_PART_D_BODY,
)

PART_E: Final[Part] = Part(
    letter="E",
    title="Sports science report &mdash; heart rate analysis",
    short_title="Sports science: heart rate",
    author="Kiran Mondal, Ph.D., AEP, Sports Scientist",
    body=_PART_E_BODY,
)

PART_F: Final[Part] = Part(
    letter="F",
    title="Sports physiotherapist report",
    short_title="Physiotherapy report",
    author="Yash V Sutaria, Sports Physiotherapist",
    body=_PART_F_BODY,
)

#: Part G is not authored here. It is the generated squad performance report,
#: appended as the PDF the generator produced, cover and all.
PART_G: Final[Part] = Part(
    letter="G",
    title="VBF Squad Performance Report &mdash; overall",
    short_title="Squad performance analysis",
    author="Anshuman Dixit, Sports Data Scientist &mdash; Archery",
)
