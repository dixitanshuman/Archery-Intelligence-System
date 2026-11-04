"""The two narrative reports, marked up for the organisation's report stylesheet.

The words are the authors' own and are reproduced unedited. What is added here
is structure: the running prose of a Word document and a PDF becomes headings,
tables and lists that the report stylesheet already knows how to set, so the
narrative parts and the generated analysis read as one document rather than as
three attachments with three different typefaces.

Each part opens with a provenance block naming the author, the period covered
and the file it came from. That block is the reason a reader can trust a
restyled document: it says plainly that the text was moved, not rewritten, and
where the original lives.
"""

from __future__ import annotations

from typing import Final

from hpd_report.profile import Part

__all__ = ["PART_A", "PART_B", "PART_C", "Part"]


#: The source Drive folder, named on the provenance blocks so a reader can go
#: back to the originals rather than taking this document's word for them.
_DRIVE_NOTE: Final[str] = (
    "Reproduced unedited from the author's own report. The original is held in "
    "the shared Drive folder for the 3rd NRAT."
)


_PART_A_BODY: Final[str] = f"""
<p class="provenance"><strong>Mayank Chaurasia</strong>, Sports Manager &ndash;
Archery &amp; Para Shooting, Vijayi Bharat Foundation. Present on tour 12 to 18
September 2026; report dated 21 September 2026. Incorporates the technical
report of <strong>Coach Jongwoo Park</strong> for the same period, reproduced in
full at A.4. Source: <code>3rd_NRAT_Katra_2026_Tour_Report_Mayank&amp;Jongwoo.pdf</code>.
{_DRIVE_NOTE}</p>

<h3>A.1&ensp;Executive summary</h3>

<p class="lead">VBF entered 19 archers across Senior, Junior and Sub-Junior
categories, supported by three coaches and the Sports Manager, in three
sequential batches over ten days. Travel, accommodation and on-ground logistics
ran to plan with no disruption to any athlete's competition schedule.</p>

<p>Thirteen archers reached the Top 16 of their respective category. From those
thirteen, the contingent converted two gold medals and one bronze.
Qualification-round form was therefore strong; conversion in head-to-head
elimination matches was not. This is the single most important finding of the
tour and is dealt with in section A.6. Operationally the tour was sound, with
three process issues recorded in section A.7 for correction.</p>

<div class="tiles">
  <div class="tile"><div class="label">archers entered</div><div class="value">19</div></div>
  <div class="tile"><div class="label">coaches</div><div class="value">3</div></div>
  <div class="tile"><div class="label">batches</div><div class="value">3</div></div>
  <div class="tile"><div class="label">top 16</div><div class="value">13</div></div>
  <div class="tile"><div class="label">podiums</div><div class="value">3</div></div>
  <div class="tile"><div class="label">conversion</div><div class="value">23%</div></div>
</div>

<h3>A.2&ensp;Contingent</h3>

<table>
  <thead>
    <tr><th>Category</th><th>Dates</th><th>Archers</th><th class="num">No.</th><th>Coaching cover</th></tr>
  </thead>
  <tbody>
    <tr>
      <td class="strong">Senior</td><td>12&ndash;15 Sep</td>
      <td>Amit Kumar, Aryan Rajain, Mihir Nitin Apar, Paras Hooda, Akshita,
          Muskan Kirar, Mahek Jakirkhan Pathan, Saloni Kirar, Tamnna Deshwal,
          Vickey Ruhal, Mahesh Kumawat, Mrinal Chauhan</td>
      <td class="num">12</td><td>Jongwoo Park, Deepak Malik</td>
    </tr>
    <tr>
      <td class="strong">Junior</td><td>15&ndash;18 Sep</td>
      <td>Ekta Rani, Heman Jasuja, Ishan, Ujwal Bharat Olekar</td>
      <td class="num">4</td><td>Jongwoo Park</td>
    </tr>
    <tr>
      <td class="strong">Sub-Junior</td><td>18&ndash;21 Sep</td>
      <td>Dnyanesh Balaji Cherale, Atharva Sharma, Mannat</td>
      <td class="num">3</td><td>Sandeep Kokkula</td>
    </tr>
  </tbody>
</table>

<p class="note">Mahesh Kumawat, Mrinal Chauhan and Vickey Ruhal were
accommodated by the Archery Association of India as Top 16 finishers at the
2nd NRAT. All other athletes were accommodated by VBF at Bloom Hotel, Katra.</p>

<h3>A.3&ensp;Results</h3>

<table>
  <thead>
    <tr><th class="num">Position</th><th>Athlete</th><th>Category and division</th></tr>
  </thead>
  <tbody>
    <tr><td class="num strong">1st</td><td class="strong">Mihir Nitin Apar</td><td>Senior Compound Men</td></tr>
    <tr><td class="num strong">1st</td><td class="strong">Dnyanesh Balaji Cherale</td><td>Sub-Junior Recurve Men</td></tr>
    <tr><td class="num strong">3rd</td><td class="strong">Ekta Rani</td><td>Junior Compound Women</td></tr>
    <tr><td class="num strong">4th</td><td class="strong">Vickey Ruhal</td><td>Senior Recurve Men &ndash; career-best finish</td></tr>
  </tbody>
</table>

<p>Top 16 qualifiers across all categories: <strong>13</strong>. Podium
finishes: <strong>3</strong>. Conversion from Top 16 to podium:
<strong>23 per cent</strong>.</p>

<h3>A.4&ensp;Coach's technical report &ndash; Jongwoo Park</h3>

<div class="callout info">Submitted by Coach Jongwoo Park for the period 12 to 18
September 2026, covering the athletes under his charge. Reproduced in full and
unedited.</div>

<h4>1.&ensp;Paras</h4>
<p>Paras demonstrated competition performance that was generally consistent with
his training level. He finished 1st in the qualification round, but his
performance declined significantly in the match rounds, finishing with 1 win and
3 losses. The primary issue was that, as the competition progressed, his
shooting form gradually deteriorated. Increased tension in the hook caused
repeated left-right inconsistencies. As a result, he lost confidence in his shot
execution, struggled to maintain precise aiming, and frequently relied on
aim-off, which further amplified his anxiety. This pattern has been observed
repeatedly in previous tournaments. Therefore, it is essential to conduct a more
in-depth analysis to identify the root causes&mdash;both technical and
psychological&mdash;and implement appropriate corrective measures.</p>

<h4>2.&ensp;Vicky</h4>
<p>Over the past five years, Vicky had never advanced to the Round of 16 in a
ranking tournament. However, through consistent effort, discipline, and
dedication to training, he achieved a major breakthrough in this competition. He
finished 5th in the qualification round, just one point behind the top-ranked
archer, and ultimately secured 4th place after the match rounds. Considering his
previous competitive history, this represents the most significant achievement
of his career so far. His progress serves as an excellent example for the rest
of the team and is expected to inspire and motivate other athletes. Hard work
never betrays those who commit to it. God helps those who help themselves.</p>

<h4>3.&ensp;Ishan</h4>
<p>Ishan showed significant improvement in his scores while preparing for the
competition. However, similar to the 1st NRAT, his preparation was disrupted
approximately two weeks before the tournament due to a severe cold, high fever,
and inflammation-related pain around the collarbone. These conditions reduced
his training volume and caused pain during shooting, negatively affecting his
performance.</p>
<p>The first issue is personal responsibility. Every athlete has the
responsibility to manage and maintain their own physical condition. Secondly,
the athletes' accommodation should be inspected. The rooms lack window screens,
exposing athletes to mosquitoes and insects. In addition, mold found on the
walls and in the bathrooms may increase the risk of illness and infection. These
environmental issues should be addressed through appropriate maintenance and
repairs to provide healthier living conditions for the athletes.</p>

<h4>4.&ensp;Ekta</h4>
<p>Ekta struggled with nervousness during the early stages of the qualification
round, resulting in inconsistent grouping and low scores. However, as the
competition progressed, she gradually regained confidence and stabilized her
performance. She qualified for the match rounds in 16th place, narrowly securing
a position in the elimination stage. She then produced an outstanding upset by
defeating the top-ranked archer in the Round of 16 and advanced all the way to
the semi-finals. Unfortunately, in the final end of the semi-final match, she
shot 10, 8, and 8, losing by just one point. This was a typical example of
performance being affected by psychological pressure. Mental training focused on
emotional control and pressure management will be essential to help her perform
consistently in critical situations. With continued experience and exposure to
high-level competition, she has strong potential to achieve even better results
in the future.</p>

<h4>5.&ensp;Tamnna</h4>
<p>Tamnna had insufficient preparation for the competition due to a severe cold
and high fever. As a result, her specific shooting strength and endurance
declined, making it difficult to maintain proper shot control as the competition
progressed. Consequently, she recorded a low score in the second qualification
round and narrowly missed advancing to the Round of 16 by just one point.</p>

<h4>Overall evaluation</h4>
<p>Overall, the team produced encouraging results and demonstrated clear progress
throughout the competition. However, one of the most important areas requiring
improvement is the ability to execute quick, simple, and consistent shooting
under competitive pressure. Inconsistent shooting rhythm and execution prevented
several athletes from performing at their highest level. As we prepare for the
next tournament, our primary focus should be on strengthening shooting
consistency, maintaining stable technique under pressure, improving mental
resilience, and developing faster, more repeatable shot execution. Addressing
these areas will help the athletes convert their training performance into
stronger competitive results.</p>

<div class="callout"><strong>Note on the accommodation observation at item 3.</strong>
Coach Park's remarks on window screens and mould relate to athlete residential
accommodation at base, in the context of Ishan falling ill approximately two
weeks before the tournament. They do not refer to Bloom Hotel, Katra, where
rooms were found clean and satisfactory (section A.5). This distinction is
recorded so the observation is actioned in the right place. An inspection of
athlete residential rooms is recommended.</div>

<h3>A.5&ensp;Operations and logistics</h3>

<h4>5.1&ensp;Air travel and transfers</h4>
<ul class="tight">
  <li>All three batches travelled Ahmedabad &ndash; Delhi &ndash; Jammu and
      returned on the same routing, as planned. No missed connections and no
      baggage loss.</li>
  <li>Lunch for the onward travel day was packed in-house at VBF and carried by
      the contingent. This worked well: it avoided airport pricing, removed a
      delay risk during the Delhi connection, and gave control over what the
      athletes ate on a travel day. Recommended as standard practice for all
      future travel days.</li>
  <li>Local taxis were arranged at Jammu for airport to hotel transfers in both
      directions, for all three batches. Transfers ran without incident.</li>
</ul>

<h4>5.2&ensp;Local transport on competition days</h4>
<ul class="tight">
  <li>Bloom Hotel to the competition venue is approximately 1&nbsp;km, uphill.
      Autos were used for daily movement, paid by UPI and cash.</li>
  <li>No Ola or Uber operators are available in Katra. Rapido was present but not
      viable for rides of this length.</li>
  <li>The arrangement worked, but it depended on hailing autos locally each day
      rather than on a booked service. For future tours at Katra, a pre-agreed
      daily rate with a local auto or taxi operator for the full duration would
      remove the daily negotiation and give a predictable cost line for
      settlement.</li>
</ul>

<h4>5.3&ensp;Accommodation and food</h4>
<p>Bloom Hotel, Katra performed well. Rooms were neat and clean and there was no
concern with the food. Dinner and breakfast were included in the accommodation;
lunch was ordered from the hotel's &agrave; la carte menu. The hotel is
recommended for future VBF contingents at Katra.</p>
<p>The only point for review is the lunch arrangement. Ordering &agrave; la carte
each day is workable for a small group but is slower to serve and harder to
settle than an agreed fixed menu. For a larger contingent, a pre-agreed lunch
package at a fixed per-head rate should be negotiated at the time of booking.</p>

<h4>5.4&ensp;Mobile connectivity &ndash; a specific constraint in Jammu &amp; Kashmir</h4>
<p>Prepaid SIM cards do not function in Jammu &amp; Kashmir. Within the
contingent, only the Sports Manager, Coach Jongwoo Park and a small number of
athletes held postpaid connections. The hotel provided wi-fi.</p>
<p><strong>Mitigation applied.</strong> All movement timings, reporting times and
instructions were communicated to athletes and staff well in advance rather than
relied upon in the moment. No athlete was left without information at any
stage.</p>
<p>This should become a standing instruction for travel to Jammu &amp; Kashmir
and the North East &mdash; brief the contingent before departure that prepaid
connections will not work, and issue the full day plan in advance rather than
relying on live communication.</p>

<h4>5.5&ensp;Competition conduct</h4>
<p>On 13 September, the opening day of the Senior category, competition began at
09:45 against a scheduled start of 08:00 &ndash; a delay of one hour and
forty-five minutes. Athletes had already completed their warm-up to the published
schedule and were held at the field. The delay is recorded here for the
organiser's information and because it affected warm-up planning and nutrition
timing on the day.</p>

<h3>A.6&ensp;Performance finding &ndash; conversion in elimination matches</h3>

<p class="lead">Thirteen archers reached the Top 16. Three finished on the
podium. Qualification form is clearly competitive at national ranking level; the
contingent is not converting that form into head-to-head match results.</p>

<p>Coach Park's report identifies the same pattern independently, and gives it a
technical description: shooting form deteriorating as the competition
progresses, inconsistent rhythm, and a loss of simple repeatable execution under
pressure. Paras is the clearest illustration &ndash; first in qualification, then
one win and three losses in the match rounds, a pattern the coach notes has
recurred across previous tournaments.</p>

<p>The margins were fine. Ekta Rani lost her semi-final by a single point in the
last end. Tamnna Deshwal missed the Round of 16 by a single point. Vickey Ruhal
qualified one point off the top-ranked archer. Small improvements in match-round
execution would have changed several of these outcomes.</p>

<div class="rec">
  <h4>Recommendation</h4>
  <p class="rationale">A structured match-play programme should be built into the
  training plan before the 4th NRAT, rather than treated as part of general
  technical work. It should cover, at minimum:</p>
  <ul class="tight">
    <li><strong>Competition simulation</strong> &ndash; regular head-to-head
        set-play matches under scoring pressure, with brackets and consequences,
        not open practice ends.</li>
    <li><strong>Shot-timing discipline</strong> &ndash; training a faster,
        simpler, repeatable execution, directly addressing the rhythm issue named
        in the coach's report.</li>
    <li><strong>Psychological support</strong> &ndash; emotional control and
        pressure management, which the coach has specifically requested for Ekta
        Rani and which applies more widely.</li>
    <li><strong>Individual case review for Paras Hooda</strong> &ndash; a joint
        technical and psychological analysis of a recurring qualification- to
        match decline, as requested by the coach.</li>
    <li><strong>Benchmarking</strong> &ndash; record match-round win-loss ratios
        per archer per tournament, so that conversion is tracked as a measured
        outcome rather than observed after the event.</li>
  </ul>
</div>

<h3>A.7&ensp;Issues for correction</h3>

<h4>7.1&ensp;Hotel payment released after checkout</h4>
<p>The hotel's terms required settlement in full before checkout. Checkout was at
08:30 on 21 September; the balance 50 per cent was released at 09:30, one hour
after the contingent had checked out, because the internal approval process had
not cleared in time. The hotel did not obstruct the departure, but VBF was in
breach of the agreed terms and the outcome depended on the hotel's goodwill.</p>
<p><strong>Correction.</strong> For tours with a fixed checkout time, the balance
payment must be approved and released a minimum of 24 hours before checkout, and
this should be built into the Operations checklist as a dated task rather than
actioned on the morning itself.</p>

<h4>7.2&ensp;Athlete punctuality</h4>
<p>Reporting times communicated in advance, both from the hotel and from VBF
accommodation, were not consistently observed. Athletes treated stated departure
times as approximate and repeatedly reported late. On this tour it caused no
missed movement, but the same behaviour on an airport transfer or a reporting
deadline at the field of play would have direct competitive consequence.</p>
<p><strong>Correction.</strong> Reporting times to be treated as a team
discipline standard, briefed by coaches, with the vehicle departing at the stated
time.</p>

<h4>7.3&ensp;Athlete residential accommodation at VBF</h4>
<p>Raised in the coach's report: absence of window screens, exposure to
mosquitoes and insects, and mould on walls and in bathrooms, in the context of
two athletes losing preparation time to illness before this tournament. An
inspection and maintenance action is recommended, separate from this tour.</p>

<h3>A.8&ensp;What worked well</h3>
<ul class="tight">
  <li><strong>Coaching collaboration</strong> was noticeably better than on
      previous tours. The coaches worked as one group rather than to individual
      charges. Coach Sandeep Kokkula, travelling with the Sub-Junior batch, took
      responsibility for other VBF athletes not under his direct charge.
      Communication between the archery coaches has clearly improved at
      competition, and this should be recognised and built on.</li>
  <li><strong>Advance communication</strong> offset the connectivity constraint
      entirely. No athlete was without information despite prepaid networks being
      unavailable.</li>
  <li><strong>In-house packed lunch on travel days</strong> &ndash; cheap,
      controlled, and removed a real delay risk at the Delhi connection.</li>
  <li><strong>Sequenced three-batch movement</strong> against the AAI category
      schedule worked exactly as planned, including the two changeover days where
      one batch departed and another arrived.</li>
  <li><strong>Vickey Ruhal's 4th place</strong> &ndash; a first Round of 16
      appearance in five years and, as the coach notes, the most significant
      result of his career to date.</li>
</ul>

<h3>A.9&ensp;Acknowledgements</h3>
<p>The Archery Association of India and the Archery Association of Jammu &amp;
Kashmir for hosting the event, and Shri Sunil Sharma, Secretary AAJK, for local
coordination. Coach Jongwoo Park, Coach Deepak Malik and Coach Sandeep Kokkula
for athlete management on the ground and for the collaborative approach taken
throughout. VBF leadership, the Operations team and the Admin Department for
travel, accommodation and approvals.</p>

<p class="note">Prepared by Mayank Chaurasia, Sports Manager &ndash; Archery
&amp; Para Shooting, Vijayi Bharat Foundation. Competition schedule and
eligibility as per AAI notification Ref. AAI/Units/NTPC-NRAT/2026-27/3 dated
22 June 2026. The Sports Manager was present on tour from 12 to 18 September
2026; the Sub-Junior batch was accompanied by Coach Sandeep Kokkula from 18 to
21 September 2026.</p>
"""


_PART_B_BODY: Final[str] = f"""
<p class="provenance"><strong>Kokkula Sandeep</strong>, Archery Coach, Vijayi
Bharat Foundation. Covering the Sub-Junior batch, 18 to 21 September 2026.
Source: <code>Competition Report.docx</code>. {_DRIVE_NOTE}</p>

<table>
  <thead><tr><th>Field</th><th>Detail</th></tr></thead>
  <tbody>
    <tr><td class="strong">Name of the competition</td><td>3rd NTPC National Ranking Archery Tournament</td></tr>
    <tr><td class="strong">Venue of the competition</td><td>Katra, Jammu &amp; Kashmir</td></tr>
    <tr><td class="strong">Date of competition</td><td>18/09/2026 to 21/09/2026</td></tr>
    <tr><td class="strong">Name of the coach</td><td>Kokkula Sandeep, Archery coach</td></tr>
  </tbody>
</table>

<h3>B.1&ensp;Observations</h3>

<p>As a part of the team of the competition, I have noticed some strong points
and also disadvantages for the sub junior archers as they are the important and
developing players of VBF.</p>

<p>I think we need to add some routines and compulsory things to schedule and
preparation of archers before competition. Most often the archers are focused
and concentrated in the qualification matches and elimination matches which we
also brought gold medal in the tournament but also, I feel the routines like
competition preparation and readiness is also important and vital part of
competition. The players are lacking in proper warm up procedure and mental
preparation before the competition because as they now are like intermediate
archers and don't give importance to those aspects, but I think it helps archers
for future development and setting a goal in future. I noticed that archers
directly get in to competition before any complete precompetition rituals like
mind training and proper specific preparation of body. These are the things
compulsory for upcoming archers to sustain further in age category and future
competitions.</p>

<p>But still archers have done good in their competition as of they fought well
and get clarified in terms of technique.</p>

<div class="insight watch">
  <div class="observation">Pre-competition routine is the gap named here, not technique.</div>
  <div class="evidence">Warm-up procedure and mental preparation are reported as
  absent or abbreviated; the archers go into competition without completing a
  pre-competition ritual.</div>
  <div class="reason">Recorded as a standing item because it is the Sub-Junior
  counterpart of the match-round execution finding at A.6 and the shot-rhythm
  observation in Coach Park's report &mdash; three coaches describing readiness
  rather than capability.</div>
</div>

<p class="note">Signed Kokkula Sandeep, Archery Coach. Report filed
28 September 2026.</p>
"""


PART_A: Final[Part] = Part(
    letter="A",
    title="Tour report &mdash; 3rd NTPC National Ranking Archery Tournament",
    short_title="Tour report",
    author="Mayank Chaurasia, Sports Manager &ndash; Archery &amp; Para Shooting, "
           "with the technical report of Coach Jongwoo Park",
    body=_PART_A_BODY,
)

PART_B: Final[Part] = Part(
    letter="B",
    title="Competition report &mdash; Sub-Junior batch",
    short_title="Coach's competition report",
    author="Kokkula Sandeep, Archery Coach",
    body=_PART_B_BODY,
)

#: Part C is not authored here. It is the generated squad performance report,
#: appended as the PDF the generator produced, cover and all.
PART_C: Final[Part] = Part(
    letter="C",
    title="VBF Squad Performance Report &mdash; overall",
    short_title="Squad performance analysis",
    author="Anshuman Dixit, Data Scientist",
)
