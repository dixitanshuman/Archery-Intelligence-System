"""The five narrative reports from the Senior Nationals at Shillong, marked up.

The words are the authors' own and are reproduced unedited. What is added here
is structure: running prose from two PDFs and three Word documents becomes
headings, tables and lists the report stylesheet already knows how to set, so
that the narrative parts and the generated analysis read as one document rather
than as six attachments in four different typefaces.

Two kinds of change are made to the characters themselves, and both are
mechanical:

*Hyphenation and line breaks introduced by the original layout are removed.*
``higher-\\nstakes`` in a two-column PDF is one word, and keeping the break
would be reproducing the page rather than the text.

*Tables flattened by extraction are set back into columns.* The physiotherapy
record is a two-column form; extracted to a single line it reads as nonsense,
so it is restored to the shape its author built.

One structural decision is worth naming, because it is the only place a table
is *not* restored. The psychology report is one three-column table with a row
per archer, and its third column runs to five bullets of prose. At A4 width
that column sets four words to a line for two pages per archer. The part
therefore gives each archer a heading, prints the author's own "obtained
result" cell as the first line under it, and keeps her bullets as bullets. No
word, figure or judgement is altered, and nothing is dropped.

Where two authors state different figures for the same thing, both statements
stand as written and the disagreement is recorded on the contents page instead.

Each part opens with a provenance block naming the author, the period covered
and the file it came from. That block is the reason a reader can trust a
restyled document: it says plainly that the text was moved, not rewritten, and
where the original lives.
"""

from __future__ import annotations

from typing import Final

from hpd_report.profile import Part

__all__ = ["PART_A", "PART_B", "PART_C", "PART_D", "PART_E", "PART_F"]


#: Named on every provenance block so a reader can go back to an original
#: rather than taking this document's word for it.
_DRIVE_NOTE: Final[str] = (
    "Reproduced unedited from the author's own report. The original is held in "
    "the shared Drive folder for the Senior Nationals."
)


# --------------------------------------------------------------------------- #
# Part A - the Sports Manager's tour report
# --------------------------------------------------------------------------- #

_PART_A_BODY: Final[str] = f"""
<p class="provenance"><strong>Mayank Chaurasia</strong>, Sports Manager,
Vijayi Bharat Foundation. Covering travel, accommodation and logistics for the
whole tour, 10 to 18 November 2026. Source:
<code>VBF_Tour_Report_Senior_Nationals_Shillong_Nov2026_.pdf</code>.
{_DRIVE_NOTE}</p>

<h3>A.1&ensp;The tour at a glance</h3>

<table>
  <tbody>
    <tr><td class="strong">Event</td><td>NTPC Senior National Archery
        Championships 2026 &mdash; 46th Recurve, 33rd Indian Round and 22nd
        Compound</td></tr>
    <tr><td class="strong">Competition venue</td><td>Parade Ground cum Centre
        of Excellence for Archery, Mawdiangdiang, New Shillong</td></tr>
    <tr><td class="strong">Practice venue</td><td>STC, SAI NEHU,
        Shillong</td></tr>
    <tr><td class="strong">Contingent</td><td>13 athletes and 6 staff</td></tr>
    <tr><td class="strong">Tour window</td><td>10 &ndash; 18 November
        2026</td></tr>
    <tr><td class="strong">Scope of this report</td><td>Travel, accommodation
        and logistics.</td></tr>
  </tbody>
</table>

<h3>A.2&ensp;Outward travel &mdash; 10 November</h3>

<ul>
  <li>The contingent departed VBF Pavan Hostel at 03:00 hrs for Ahmedabad
      Airport and flew Ahmedabad &ndash; Guwahati with a layover at Lucknow.
      The Sports Manager travelled Raipur &ndash; Guwahati the same day.</li>
  <li>A pre-arranged road transfer was taken from Guwahati Airport to
      Shillong.</li>
  <li>On the athletes' request, a sightseeing stop was made at Umiam Lake. The
      halt pushed the convoy into heavy traffic at the entry to Shillong and
      the contingent arrived later than expected. Unscheduled stops on a
      transfer leg should not be permitted on future tours.</li>
</ul>

<h3>A.3&ensp;Accommodation</h3>

<ul>
  <li><strong>Athletes, night of 10 November.</strong> A 5-BHK Airbnb was
      arranged with dinner pre-ordered. No problems were reported.</li>
  <li><strong>Athletes, 11 &ndash; 18 November.</strong> Athletes shifted to
      the accommodation provided by the Local Organising Committee. Each State
      team was placed in a different hotel, as Shillong has few large hotels
      and occupancy was limited by the peak Cherry Blossom season. This split
      the contingent across the city and made daily coordination harder. The
      LOC arranged daily transport for all States.</li>
  <li><strong>Vickey Ruhal.</strong> Separate accommodation near the venue was
      arranged for one night on the advice of the on-ground physiotherapist, as
      he was affected by motion sickness on the Shillong roads.</li>
  <li><strong>Staff, 10 &ndash; 18 November.</strong> No hotel was available
      for the full window, so two Airbnbs were used: 2 &times; 3-BHK from 10
      &ndash; 14 November, an older property in acceptable condition; and 1
      &times; 2-BHK and 1 &times; 3-BHK from 14 &ndash; 18 November, of a
      better standard. Both had working kitchens.</li>
</ul>

<h3>A.4&ensp;Transport and venue access</h3>

<ul>
  <li><strong>11 November.</strong> A 25-seater was arranged to take the
      athletes from the Airbnb to practice at STC, SAI NEHU. Several roads in
      Shillong are narrow and some carry no-entry restrictions for large
      vehicles; the resulting detour delayed arrival to 10:30 hrs.</li>
  <li><strong>Distance to the venue.</strong> 7 &ndash; 9 km from the staff
      Airbnbs &mdash; about 25 minutes in the morning and 45 minutes on the
      return. For athletes it was about 30 minutes from most State hotels and
      10 &ndash; 15 minutes from a few.</li>
  <li>The venue is on the outskirts of the city with no restaurants
      nearby.</li>
  <li>A dedicated vehicle was arranged for the staff's daily commute.</li>
</ul>

<h3>A.5&ensp;Training and competition</h3>

<ul>
  <li><strong>11 November.</strong> Practice was delayed by rain and the
      session was held from 13:00 to 15:00 hrs.</li>
  <li>Competition days were followed as per the organiser's official
      schedule.</li>
  <li>Vickey Ruhal was knocked out on the first day of the event. His return
      flight of 18 November was cancelled and rebooked for 12 November, and
      road transport from Shillong to Guwahati was arranged for him.</li>
</ul>

<h3>A.6&ensp;Return travel &mdash; 18 November</h3>

<ul>
  <li>A 25-seater was arranged from the staff Airbnb to Guwahati Airport.
      Athletes were asked to assemble at a central point at Police Bazar and
      travel there from their respective hotels, as a large vehicle cannot
      reach the individual hotels through the narrow lanes.</li>
  <li>The movement was planned in advance and executed on time. There were no
      delays on the return leg.</li>
</ul>

<h3>A.7&ensp;Observations and recommendations</h3>

<ol>
  <li><strong>No unscheduled stops on transfer legs.</strong> The Umiam Lake
      halt was the only avoidable delay of the tour.</li>
  <li><strong>Match the vehicle to the city.</strong> In hill cities a
      25-seater cannot reach many hotels and is barred from several roads.
      Tempo travellers or multiple smaller vehicles should be used, and route
      restrictions confirmed before booking.</li>
  <li><strong>Central assembly points work.</strong> The Police Bazar pick-up
      should be the standard method whenever the contingent is spread across
      hotels.</li>
  <li><strong>Book early for peak-season venues.</strong> The Cherry Blossom
      season left no hotel able to take the staff group for the full 10 &ndash;
      18 November window.</li>
  <li><strong>Specify kitchen-equipped accommodation.</strong> It allowed
      breakfast to be prepared on site, which mattered because the venue has no
      food outlets nearby. Packed food and water should be carried to the
      venue.</li>
  <li><strong>Identify motion-sensitive athletes before departure</strong>,
      seat them at the front of the vehicle and, where needed, house them close
      to the venue. This was managed on the ground for one athlete and can be
      planned earlier.</li>
  <li><strong>Keep flexibility for early exits.</strong> An eliminated athlete
      required flight rebooking and a separate road transfer at short
      notice.</li>
</ol>

<p class="note">Prepared by Mayank Chaurasia, Sports Manager &mdash; Vijayi
Bharat Foundation &middot; Archery. The original closes with four captioned
photographs &mdash; the competition venue at Mawdiangdiang, a competition day
at the venue, the practice venue at STC, SAI NEHU, and a practice session there
&mdash; which are in the source PDF in the folder beside this document.</p>
"""


# --------------------------------------------------------------------------- #
# Part B - the Performance Manager's observations
# --------------------------------------------------------------------------- #

_PART_B_BODY: Final[str] = f"""
<p class="provenance"><strong>Arnab Das</strong>, Performance Manager &mdash;
Archery, Vijayi Bharat Foundation. Observations on the championship as a whole.
Source: <code>2026 Junior National Archery Championships Report.docx</code>.
{_DRIVE_NOTE} The file name and the document's own heading both name the wrong
championship; the report is of the Senior Nationals at Shillong and is
reproduced here as written.</p>

<h3>B.1&ensp;Logistics and operations</h3>

<p>The logistics associated with the championship presented several challenges
due to the location of the event. Despite these constraints, operational
planning and execution were effectively managed by the Sports Manager, ensuring
smooth participation and support for VBF athletes throughout the
competition.</p>

<p>Athletes were provided access to training facilities prior to the
commencement of competition, allowing adequate preparation before the event. As
the primary competition venue underwent final preparations, an alternative
training venue at SAI Shillong was identified and organized to ensure athletes
could complete their scheduled pre-competition training sessions without
disruption.</p>

<p>VBF arranged one night's accommodation for athletes, while the respective
States/Units were responsible for accommodation for the remainder of the
tournament. The competition venue was located on the outskirts of the city with
limited accommodation options in proximity. Most athletes were housed either
within the city or at SAI facilities, requiring daily travel of approximately
30 minutes or more to reach the venue.</p>

<h3>B.2&ensp;Athlete support and welfare</h3>

<p>Coaches and support staff were proactive in addressing athlete requirements
throughout the event and remained consistently available to provide timely
support and assistance. The cold weather conditions posed challenges for
several athletes; however, most were adequately prepared and adapted
effectively.</p>

<p>One notable exception was Vickey Ruhal, who experienced difficulties
adjusting to the environmental conditions due to a prior history of
altitude-related nausea that had not been disclosed before travel. Despite
intervention and support from the Head Physiotherapist, adaptation remained
challenging. To improve his competition readiness and reduce travel-related
discomfort, VBF arranged alternative accommodation closer to the competition
venue for both the athlete and a coach.</p>

<h3>B.3&ensp;Performance observations</h3>

<p>Environmental conditions appeared to have influenced performance levels
during the ranking rounds, particularly in the recurve category, where scores
were generally lower than those typically recorded at major domestic
competitions.</p>

<p>Among the recurve athletes, Paras recorded a strong ranking round score,
while most other VBF archers delivered moderate performances that positioned
them within the upper half of the field. In the compound event, Muskan and
Mahek performed well during the ranking rounds, while Akshita posted a moderate
score relative to expectations.</p>

<p>During the elimination rounds, Dyanesh, Amit, and Ujjwal emerged as the
standout performers among VBF athletes. Dyanesh delivered a commendable
performance considering his age and experience level, progressing successfully
through the earlier rounds before being eliminated by a more experienced
opponent. His overall performance demonstrated positive competitive potential
and resilience.</p>

<p>Amit performed well in the individual event, advancing through multiple
rounds before eventual elimination. His contribution to the Madhya Pradesh team
was particularly noteworthy, where he played a leading role in helping the team
secure a medal despite entering the competition with relatively modest
expectations.</p>

<p>Special recognition is reserved for Ujjwal, who demonstrated exceptional
composure and fighting spirit throughout the elimination rounds. On multiple
occasions, he recovered from difficult positions to secure victories and
ultimately achieved VBF's highest individual placing with a Top 8 finish. Paras
was the next best-performing athlete, achieving a Top 16 finish.</p>

<p>The compound athletes were unable to replicate their ranking round
performances during the elimination phase, with none progressing as expected.
The performances of Saloni, Juyel, and Mahesh fell below expectations relative
to their demonstrated capabilities and training standards. While expectations
for Saloni's overall result were measured, both Juyel and Mahesh underperformed
compared to their potential.</p>

<h3>B.4&ensp;Athlete behaviours</h3>

<h4>Mahesh</h4>

<p>Mahesh demonstrated inconsistent adherence to established warm-up protocols
throughout the competition period. Additionally, his overall approach to
preparation and competition appeared below the standards expected within a
high-performance environment. A discussion with the athlete regarding
competition habits, preparation standards, and professional expectations is
recommended.</p>

<h4>Vishnu</h4>

<p>Vishnu chose to accompany members of the Railways team on a visit to a
tourist location the day before his elimination event. The excursion required
2:30am-3am travel, with departure occurring in the early hours of the morning
to facilitate sunrise viewing. Given the potential implications for recovery,
sleep quality, and competition readiness, this decision is a matter of concern
and should be discussed with the athlete.</p>

<h4>Juyel</h4>

<p>Juyel appeared to be significantly affected by competitive pressure,
resulting in performances that were below his usual standard in both the
ranking and elimination rounds. There also appears to be an increasing focus on
employment opportunities outside sport, with several missed training sessions
potentially impacting his preparation and performance. Should this trend
continue, a review of his long-term commitment and suitability within the
programme may be required in consultation with the coaching staff.</p>

<h4>Preparation for environmental conditions</h4>

<p>Although most VBF athletes adapted effectively to the cold weather
conditions, a small number arrived at pre-competition training sessions without
adequate cold-weather clothing or rain protection. Improved pre-travel guidance
from coaches and support staff, combined with greater athlete accountability
for competition preparation, would help mitigate similar issues in future
events. Continued athlete education in this area is recommended.</p>

<h3>B.5&ensp;Key takeaways</h3>

<p>Athlete preparation for major competitions requires further improvement,
particularly regarding environmental readiness, recovery planning, and personal
accountability. Ongoing education should be provided to reinforce
high-performance behaviours and expectations. Athletes who consistently
demonstrate limited commitment to these standards should be subject to review
regarding their continued participation in the programme.</p>

<p>The ability to deliver peak performances during key competitions remains an
area requiring attention. Competition consistency continues to be a challenge
across several athletes and warrants further evaluation by coaches and support
staff.</p>

<p>A detailed assessment of the factors influencing performance outcomes should
be conducted to identify athletes with the greatest potential for sustained
success at both domestic and international levels. This will support more
effective allocation of coaching, support services, and programme
resources.</p>

<p class="note">Filed by Arnab Das, Performance Manager &mdash; Archery, Vijayi
Bharat Foundation. Spellings of athletes' names are the author's.</p>
"""


# --------------------------------------------------------------------------- #
# Part C - the coach's competition report
# --------------------------------------------------------------------------- #

_PART_C_BODY: Final[str] = f"""
<p class="provenance"><strong>Kokkula Sandeep</strong>, Archery Coach, Vijayi
Bharat Foundation. Covering the three archers he worked with at the
championship, 11 to 18 November 2026. Source:
<code>Competition Report Senior National Archery Championship-2026.docx</code>.
{_DRIVE_NOTE}</p>

<table>
  <tbody>
    <tr><td class="strong">Name of the Competition</td><td>NTPC Senior National
        Archery Championship</td></tr>
    <tr><td class="strong">Venue of the Competition</td><td>Shillong,
        Meghalaya.</td></tr>
    <tr><td class="strong">Date of Competition</td><td>11/11/2026 to
        18/11/2026.</td></tr>
    <tr><td class="strong">Name of the Coach</td><td>Kokkula Sandeep, Archery
        coach.</td></tr>
  </tbody>
</table>

<h3>C.1&ensp;Amit Kumar (Recurve)</h3>

<ul>
  <li>Athlete readiness is as per the practice in both physically and
      psychologically, In qualification event in early rounds he has shown
      little bit of doubt in technique which changed a little earlier in
      practice but later he coped up with the technique and scored the base
      score which is 330 &amp; 334 with 19th Rank, but the scores in practice
      sessions are high and he can improve it.</li>
  <li>In elimination event, In 1/32 he won with 7-1 by maintaining the score of
      each round about 30,28,28,28, after advancing in to 1/16 round he was
      unable to maintain his previous score atleast and lost to opponent.</li>
  <li>The appreciable aspect in Amit kumar is he has shown a confident behavior
      and leadership during his matches during team fights which made him to
      gain Team bronze Medal.</li>
  <li><strong>Conclusion:</strong> More to be precised in technique by
      explaining how things work during competition, improving decision making
      and should train to be strong and consistent in elimination matches.</li>
</ul>

<h3>C.2&ensp;Akshitha (Compound)</h3>

<ul>
  <li>She has a good ritual of preparing for competition and she does all her
      routine for competition.</li>
  <li>In Qualification event, she should have done better atleast to the target
      of reaching 700 by scoring 350 &amp; 350 in double 50mtrs, but the
      performance was not up to the mark. Earlier she scored 350 in
      precompetition period and there is little bit of confusion in technique
      about what, how &amp; when in competition.</li>
  <li>In elimination, from beginning she have given lead to opponent and that
      made her to give up and lost to opponent in 1/64 elimination.</li>
  <li>In team event she has given a good support to team and reached upto
      bronze medal match but lost in bronze medal match but still she kept her
      hard work to reach the target.</li>
  <li><strong>Conclusion:</strong> Need clarity in technique and I got little
      time to work with her before competition, but that too helped me like
      what I need to work on her to improve her performance in future. Need to
      improve technique and make her into consistency.</li>
</ul>

<h3>C.3&ensp;Mahesh Kumawat (Recurve)</h3>

<ul>
  <li>The competition readiness in not up to the mark for his level of player,
      he must have done better, his attitude towards competition does not show
      a good sign for performance.</li>
  <li>He has talent &amp; potential to achieve the podium but he has shown poor
      performance in all events like qualification, elimination, mixed &amp;
      team.</li>
  <li>He has been prepared in terms of technique, equipment etc etc before the
      competition in precompetition period but the result was not up to the
      mark.</li>
  <li>Technique correction and if possible low poundage for alignment of
      shoulder.</li>
  <li><strong>Conclusion:</strong> He needs to be counselled and given target
      in future to prove himself consistent in future.</li>
</ul>

<p class="note">Signed Kokkula Sandeep, Archery Coach. Round naming is the
author's: the 1/32 and 1/16 matches are the round of 64 and the round of 32 in
the result sheets analysed in Part F.</p>
"""


# --------------------------------------------------------------------------- #
# Part D - the sport psychologist's report
# --------------------------------------------------------------------------- #

_PART_D_BODY: Final[str] = f"""
<p class="provenance"><strong>Kalna Shukla</strong>, Sport Psychologist, Vijayi
Bharat Foundation. Post-tournament psychological performance feedback, 12 to 18
November 2026. Source:
<code>Archery Senior Nationals 2026 - Data team.pdf</code>. {_DRIVE_NOTE} The
file name in the folder does not describe the document; the report is the
psychological performance feedback and is reproduced here as written.</p>

<p class="lead"><strong>Objective.</strong> This report reviews the
psychological behaviours and performance-related factors observed among VBF
archers during the Senior National Championships. It highlights athletes'
preparation, attentional and emotional regulation, between-round behaviours,
responses to competitive setbacks, and application of mental skills. The
observations are based on direct competition-day observations, athlete feedback
and the results available at the time of reporting.</p>

<h3>D.1&ensp;Competition-wide observations</h3>

<ol>
  <li><strong>Mental warm-up:</strong> Across training and competition,
      athletes undertook their mental warm-up before beginning their physical
      warm-up. Athletes were briefed on the mental warm-up process and its
      purpose, supporting a consistent sequence of preparation.</li>
  <li><strong>Pre-competition readiness:</strong> On the recurve scoring day,
      athletes generally reported adequate sleep and acceptable accommodation
      conditions. They had breakfast at the venue and were observed setting up
      at their assigned targets. Initial body language among the group was
      generally relaxed and composed.</li>
  <li><strong>Use of self-regulation strategies:</strong> Breathing, pre-shot
      routines, self-talk and individual reset behaviours were visible in a
      number of athletes. The degree to which these strategies remained
      effective under increasing competitive pressure varied between
      athletes.</li>
  <li><strong>Between-round management:</strong> Athletes displayed different
      approaches to managing time between ends and matches, including quiet
      individual preparation, rest, nutrition and social interaction. The value
      of protecting preparation time and maintaining readiness between rounds
      was particularly evident.</li>
</ol>

<h3>D.2&ensp;Individual mental performance</h3>

<p>The table below summarizes observations, strengths and challenges of our
recurve &amp; compound athletes that participated in the Senior Nationals.</p>

<h4>Paras (Recurve)</h4>

<p class="tight"><strong>Obtained result.</strong> Scoring: 672; Rank 7. Won
first two individual matches. Mixed team: won first match; lost second.</p>

<ul>
  <li><strong>Preparation and readiness:</strong> Paras appeared ready at the
      start of the scoring day. He spent periods by himself before matches and
      maintained a purposeful preparation approach. This appeared to support
      his readiness and should be retained as a deliberate part of his
      competition routine.</li>
  <li><strong>Self-regulation under pressure:</strong> During the scoring
      round, Paras used breathing between shots and continued to apply his
      routine despite reporting elevated heart rate, heightened nerves and
      periods when breathing did not feel as effective. He was able to describe
      these experiences calmly and continue competing. This reflects developing
      awareness and willingness to regulate himself in real time.</li>
  <li><strong>Response to performance difficulty:</strong> As the scoring
      rounds progressed, his body language occasionally shifted towards visible
      disappointment or questioning after difficult arrows. However, he
      continued to return to the task and did not show a complete loss of
      composure. He also communicated his experience calmly after the round,
      identifying which ends had felt difficult.</li>
  <li><strong>Individual match performance:</strong> Paras managed himself well
      in his first two individual matches. His preparation and time spent
      independently appeared helpful. He reported that the individual-match day
      had gone well. The transition into later, higher-stakes rounds requires
      further attention: he may benefit from a more deliberate reset and
      preparation period before entering the next match.</li>
  <li><strong>Mixed-team performance and expectations:</strong> Paras
      contributed to Haryana's first mixed-team win, showing commitment and
      composure, including on occasions when he had limited time to shoot.
      Following the second-match loss, he reported that he had felt unusually
      confident, was not nervous and had expected a strong result. This
      suggests an opportunity to help him distinguish task-focused confidence
      from outcome expectations, so that positive feelings do not inadvertently
      increase performance pressure.</li>
</ul>

<h4>Mahesh (Recurve)</h4>

<p class="tight"><strong>Obtained result.</strong> Scoring: 664; Rank 18. Lost
individual match in a tie-break. Rajasthan mixed team lost first match.</p>

<ul>
  <li><strong>Readiness and engagement:</strong> Mahesh appeared generally well
      on arrival and during the initial walk back from arrow collection. During
      practice ends, however, he was observed mentally engaged elsewhere,
      suggesting that his attention was not consistently directed towards
      settling into the competition environment. A clearer transition into
      competition mode may support readiness. Although, post scoring rounds
      intervention was made to ensure mental preparedness showed especially
      before individual matches.</li>
  <li><strong>Scoring-round experience:</strong> During the second scoring
      session, Mahesh appeared to be struggling to find satisfaction in his
      shooting and his overall demeanour suggested difficulty sustaining a
      constructive competitive approach. Although he continued to make an
      effort, his engagement and body language warrant attention.</li>
  <li><strong>Matches outcome:</strong> Prior to his individual rounds, during
      his warm-up he looked ready to go with his approach to the day fixed and
      asserted. Unfortunately, Mahesh's individual match was decided by a
      tie-break. His Rajasthan mixed team also exited in its first match.
      Further athlete-led reflection would help identify what he experienced
      and what support would be useful.</li>
</ul>

<h4>Tamnna (Recurve)</h4>

<p class="tight"><strong>Obtained result.</strong> Scoring: 316 in first round
and 330 in second round; ranked 12th after scoring.</p>

<ul>
  <li><strong>Pre-shot routine and preparation:</strong> Tamnna showed clear
      use of her pre-shot routine, including breathing before shooting. During
      the first scoring round, she had a laydown on the first arrow of the
      second end and released another arrow soon after bringing it to anchor.
      She subsequently appeared more self-aware in her management and continued
      to use her preparation behaviours.</li>
  <li><strong>Response across scoring rounds:</strong> Her first scoring round
      was below her subsequent performance, with a score of 316. She did not
      appear overtly panicked or visibly distressed. In the second scoring
      round, she improved to 330, indicating an ability to re-engage and
      produce a stronger performance following a difficult start.</li>
  <li><strong>Reset and self-awareness during 1-1 matches:</strong> Tamnna's
      preparedness for matches was satisfactory but still needs a bit of
      cleaning up. Throughout the matches, she maintained her pre-shot routine
      well. For instance, following a laydown, she nodded, used a brief
      exhalation and returned to shooting. This was a useful observable reset
      behaviour.</li>
  <li><strong>Post-performance independence:</strong> A detailed post-scoring
      discussion was intentionally not initiated, allowing observation of how
      she independently regulated after performance and approached preparation
      for individual matches. This remains an important area to monitor,
      particularly how she evaluates a performance without becoming overly
      focused on the score.</li>
</ul>

<h4>Muskan (Compound)</h4>

<p class="tight"><strong>Obtained result.</strong> Scoring: 697; Rank 9. Madhya
Pradesh mixed team lost its first match.</p>

<ul>
  <li><strong>Preparation and attentional readiness:</strong> Muskan appeared
      ready to compete and maintained good focus during free practice. She
      completed her mental warm-up and physical preparation. During the break,
      she was observed socialising and relaxing; she also had access to food
      and hydration. Her between-round behaviour appeared relatively
      comfortable.</li>
  <li><strong>Competitive clarity:</strong> Muskan demonstrated greater clarity
      in how she wanted to shoot compared with the previous occasion on which
      she was observed at the Asian Games trials. This was a positive
      development in her competitive approach.</li>
  <li><strong>Performance:</strong> Her scoring-round total was 697. The
      available observations suggest a comparatively settled and clear
      approach, although her Madhya Pradesh mixed team did not progress beyond
      its first match.</li>
</ul>

<h4>Dnyanesh (Recurve)</h4>

<p class="tight"><strong>Obtained result.</strong> Scoring: 664; Rank 16. AAI
mixed team won its first match and lost its second.</p>

<ul>
  <li><strong>Readiness and routine:</strong> Dnyanesh appeared close to his
      usual, settled presentation before the first scoring round, with some
      visible excitement. He completed the first round with a 330 and later
      recorded a 6&ndash;0 individual-match win.</li>
  <li><strong>Team-event application:</strong> In the AAI mixed-team event with
      Tamnna, Dnyanesh appeared to maintain confidence and contributed to the
      team's first-match win. The team was unable to progress in its second
      match. Continued attention to maintaining the same task focus across
      successive matches is recommended.</li>
</ul>

<h4>Vishnu (Recurve)</h4>

<p class="tight"><strong>Obtained result.</strong> Scoring: 660; Rank 22.
Individual match: lost.</p>

<ul>
  <li><strong>Competition readiness:</strong> Vishnu appeared focused and ready
      during the initial scoring round. He moved through the early ends without
      any specific behavioural concern being recorded.</li>
  <li><strong>Response during elimination:</strong> During his elimination
      rounds, Vishnu was unable to progress post the 2nd match and exited the
      individual event. Further athlete feedback would be useful to understand
      his experience of the match and identify whether attentional, technical
      or emotional factors affected execution.</li>
</ul>

<h4>Juyel (Recurve)</h4>

<p class="tight"><strong>Obtained result.</strong> Scoring: 657; Rank 27. Lost
first individual match.</p>

<ul>
  <li><strong>Initial composure:</strong> During the first recorded individual
      match, Juyel appeared settled from the beginning. His match progressed
      from 0&ndash;2 to 0&ndash;4 and then 2&ndash;4 and 4&ndash;4 before he
      lost.</li>
  <li><strong>Response to match progression:</strong> Although he was able to
      bring the match level, he was unable to sustain the recovery through to a
      win. Future observation should focus on how he responds after conceding
      early points and how effectively he resets between sets. But there were
      no behavioural concerns observed throughout the competition.</li>
</ul>

<h4>Amit (Recurve)</h4>

<p class="tight"><strong>Obtained result.</strong> Scoring: 664; Rank 19.
Individual match: lost 0&ndash;6 to Dnyanesh. Bronze medal in men's team
event.</p>

<ul>
  <li><strong>Match response:</strong> Amit's recorded individual match
      progressed 0&ndash;2, 0&ndash;4 and 0&ndash;6. A short post-match
      reflection would help clarify his preparation, response to early setbacks
      and ability to remain task-focused. Although in the team event, showed
      leadership and drove the team towards a medal.</li>
</ul>

<h4>Akshita (Compound)</h4>

<p class="tight"><strong>Obtained result.</strong> Scoring: 688; Rank 23. Lost
first individual match; participated in the women's team bronze-medal match but
lost.</p>

<ul>
  <li><strong>Routine and self-talk:</strong> Akshita was observed using
      non-verbal self-talk and maintaining a pre-shot routine. She also used a
      step-back-and-reset behaviour before returning to the shooting line
      during the second scoring round.</li>
  <li><strong>Response to pressure and fatigue:</strong> She contributed strong
      arrows, including multiple 10s during the team-match sequence, but
      appeared increasingly tired and frustrated by the third fight. The
      following morning, she reported leg pain and described becoming angry
      with herself when arrows did not meet her expectations. This points to a
      need to strengthen acceptance of an imperfect arrow and the ability to
      disengage from the previous shot.</li>
</ul>

<h4>Mahek (Compound)</h4>

<p class="tight"><strong>Obtained result.</strong> Scoring: 691; Rank 17
(identified as the Mahek entry on the result sheet). Lost first individual
match.</p>

<ul>
  <li><strong>Performance experience:</strong> Mahek reported enjoying her
      shooting after the first scoring round. Her final three ends in that
      round were particularly strong (59, 60 and 60), following a less
      consistent opening sequence.</li>
  <li><strong>Adaptation to conditions:</strong> In the second scoring round,
      the coach reported considerable movement attributed to the wind. Mahek
      recorded 342. The observations suggest that confidence and enjoyment were
      present, while consistency and response to changing conditions remain
      relevant areas for development.</li>
</ul>

<h4>Saloni (Compound)</h4>

<p class="tight"><strong>Obtained result.</strong> Scoring: 681; Rank 40. Lost
first individual match.</p>

<ul>
  <li><strong>Emotional response:</strong> After the first scoring round,
      Saloni appeared somewhat disappointed with her performance. No
      intervention was made at that point, allowing space for her to practise
      independently recovering from a difficult performance.</li>
  <li><strong>Individual-match confidence:</strong> On the day of her
      individual match, Saloni appeared quite confident despite not progressing
      to the next round. She was able to follow and guide herself using the
      instructions she had given herself. This is a positive indication of
      self-directed preparation and should be reinforced.</li>
</ul>

<h4>Vickey (Recurve)</h4>

<p class="tight"><strong>Obtained result.</strong> First scoring round: 329.
Final rank 66.</p>

<ul>
  <li><strong>Initial readiness:</strong> Vickey appeared settled on the
      scoring day. His accommodation was relatively close to the venue,
      reducing the need for extensive travel up and down the hills as he has
      severe motion sickness. He reported sleeping well and appeared
      comfortable during the initial check-in.</li>
  <li><strong>Observation limits:</strong> The available notes contain limited
      further detail about his shooting behaviour and match performance. A more
      specific assessment would require additional observation or athlete
      feedback.</li>
</ul>

<h3>D.3&ensp;Team-event observations</h3>

<p>The mixed-team matches provided an opportunity to observe athletes applying
their individual preparation and regulation strategies in a shared performance
context.</p>

<p><strong>Haryana &ndash; Paras:</strong> The team won its first match
(2&ndash;0, 2&ndash;2, 3&ndash;3). Paras held his composure, with no laydowns
recorded. He managed several arrows despite limited time. The team lost its
second match against Services (0&ndash;2, 0&ndash;4, 0&ndash;6).</p>

<p><strong>AAI &ndash; Dnyanesh and Tamnna:</strong> The pair showed confidence
and performed well in their first match, winning after the score progressed
0&ndash;2, 2&ndash;2, 4&ndash;2 and 4&ndash;4. They lost their second match
against Maharashtra (0&ndash;2, 0&ndash;4, 2&ndash;4, 2&ndash;6).</p>

<p><strong>Other VBF representation:</strong> Muskan's Madhya Pradesh team and
Mahesh's Rajasthan team both lost their first mixed-team matches.</p>

<p class="note">Prepared by Kalna Shukla. The author's athlete table is set
here as one block per archer: her "obtained result" column is the first line
under each name and her observations follow as she wrote them.</p>
"""


# --------------------------------------------------------------------------- #
# Part E - the physiotherapist's record
# --------------------------------------------------------------------------- #

_PART_E_BODY: Final[str] = f"""
<p class="provenance"><strong>Dr. Hardik Patel</strong>, Sports
Physiotherapist, Vijayi Bharat Foundation. The tournament medical record, dated
23 November 2026. Source:
<code>Sr. National Archery Championship - Shillong Report.docx</code>.
{_DRIVE_NOTE}</p>

<table>
  <tbody>
    <tr><td class="strong">Competition Name</td><td>Senior National Archery
        Championship 2026</td></tr>
    <tr><td class="strong">Duration</td><td>10th November to 18th November
        2026</td></tr>
    <tr><td class="strong">Place</td><td>Shillong; Meghalaya</td></tr>
    <tr><td class="strong">Number of Athletes</td><td>13 (Compound: 4 +
        Recurve: 9)</td></tr>
    <tr><td class="strong">Physiotherapist Name</td><td>Dr. Hardik
        Patel</td></tr>
    <tr><td class="strong">Date</td><td>23-11-2026</td></tr>
  </tbody>
</table>

<h3>E.1&ensp;Physiotherapist note</h3>

<p>I accompanied with the athletes during the tournament; oversee the routine
process. No any injuries/ illness was reported during the tournaments.</p>

<ul>
  <li><strong>Vickey Ruhal:</strong> Motion Sickness &ndash; Medicine was given
      during the travel;</li>
  <li><strong>Paras:</strong> Abdominal discomfort; Acidity : T. Pantop D
      (16-11-2026)</li>
  <li><strong>Amit:</strong> Cold &amp; Cough: T. Cetcor ; T. Azithromycin ; T.
      Pantop &ndash; D (18-11-2026)</li>
</ul>

<p class="note">Submitted by Dr. Hardik Patel, Sports Physiotherapist. The
original is on Vijayi Bharat letterhead and carries no other content.</p>
"""


# --------------------------------------------------------------------------- #
# The parts
# --------------------------------------------------------------------------- #

PART_A: Final[Part] = Part(
    letter="A",
    title="Tour report &mdash; travel, accommodation and logistics",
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
    title="Competition report &mdash; Amit, Akshitha and Mahesh",
    short_title="Coach's competition report",
    author="Kokkula Sandeep, Archery Coach",
    body=_PART_C_BODY,
)

PART_D: Final[Part] = Part(
    letter="D",
    title="Post-tournament psychological performance feedback",
    short_title="Sport psychology report",
    author="Kalna Shukla, Sport Psychologist",
    body=_PART_D_BODY,
)

PART_E: Final[Part] = Part(
    letter="E",
    title="Sports physiotherapist report",
    short_title="Physiotherapy record",
    author="Dr. Hardik Patel, Sports Physiotherapist",
    body=_PART_E_BODY,
)

#: The generated analysis, appended as the generator produced it rather than
#: rendered from markup here - which is why it alone carries no body.
PART_F: Final[Part] = Part(
    letter="F",
    title="VBF Squad Performance Report &mdash; overall",
    short_title="Squad performance analysis",
    author="Anshuman Dixit, Sports Data Scientist &mdash; Archery",
)
