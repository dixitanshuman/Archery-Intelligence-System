"""A Korean edition of the qualification report.

The squad reports are read by the coaching staff, and one of the coaches reads
Korean. Rather than a second report with different content, this produces the
*same* report in Korean: same figures, same charts, same page order, so the two
editions can be put side by side and any number checked across them.

**The translation is applied to the finished HTML, not to the code that builds
it.** That is a deliberate choice and worth explaining, because threading a
language through :mod:`reporting.render` would be the textbook answer.

The report's prose is assembled from fragments around numbers - "the squad's
mean performance rating was", then a figure, then "out of 100, the best being".
Translating at the point each fragment is written means every sentence has to
be reassembled in Korean word order at the call site, which would rewrite most
of the renderer and leave two layouts to keep in step. Translating the rendered
document instead keeps one layout, puts every Korean string in one file where a
speaker can review them together, and degrades safely: a phrase that is not in
the catalogue stays in English and is visible as such, rather than vanishing.

Two rules keep the substitution honest:

*Only text is touched.* Replacement runs between ``>`` and ``<`` and never
inside a tag, so class names, URLs and alt attributes cannot be altered.

*The longest phrase wins.* "Mean rating" is replaced before "rating", so a
short entry can never eat a longer one it is contained in.
"""

from __future__ import annotations

import re
from typing import Final

__all__ = [
    "ENGLISH",
    "KOREAN",
    "LANGUAGES",
    "language_suffix",
    "localise",
    "PHRASES",
    "PATTERNS",
]

ENGLISH: Final[str] = "en"
KOREAN: Final[str] = "ko"
LANGUAGES: Final[tuple[str, ...]] = (ENGLISH, KOREAN)

#: What each language adds to a report's filename, so the two editions sit
#: beside each other in the folder and are told apart without opening them.
_SUFFIX: Final[dict[str, str]] = {ENGLISH: "", KOREAN: " (Korean)"}

#: A font stack that can draw Hangul. Malgun Gothic ships with Windows and is
#: what the rendering browser will find; the rest are fallbacks for other hosts.
_KOREAN_FONTS: Final[str] = (
    '"Malgun Gothic", "Apple SD Gothic Neo", "Noto Sans KR", '
    '"Nanum Gothic", "Segoe UI", system-ui, sans-serif'
)

#: English to Korean, for every phrase the qualification report can print.
#: Ordered by meaning rather than alphabetically so a reviewer can check a
#: section at a time. Anything missing stays in English on the page, which is
#: the signal to add it here.
PHRASES: Final[dict[str, str]] = {
    # -- cover and editions --------------------------------------------
    "VBF Squad Performance Report": "VBF 선수단 경기력 보고서",
    "Overall report": "종합 보고서",
    "Full analytical report": "종합 분석 보고서",
    "Squad performance analysis": "선수단 경기력 분석",
    # -- section headings ----------------------------------------------
    "Executive Summary": "요약",
    "Team Analysis": "팀 분석",
    "Athlete Details": "선수 상세",
    "Performance Targets": "경기력 목표",
    "Recommendations": "권고 사항",
    "Appendix": "부록",
    "Method": "산출 방법",
    "Method note": "산출 방법 안내",
    # -- summary tiles --------------------------------------------------
    "Mean rating": "평균 평점",
    "Best rating": "최고 평점",
    "Entries": "출전 기록",
    "Improved / decl.": "향상 / 하락",
    "Improved / declined": "향상 / 하락",
    "World top-32": "세계 32위권",
    "Highest score": "최고 점수",
    "Lowest score": "최저 점수",
    "Squad average": "선수단 평균",
    "Current score": "현재 점수",
    "Potential": "잠재력",
    "Potential score": "잠재 점수",
    "Form": "폼",
    "Form score": "폼 점수",
    "Career average": "통산 평균",
    "One-year average": "1년 평균",
    "Two-year average": "2년 평균",
    "Last season average": "지난 시즌 평균",
    "Best in last 2 years": "최근 2년 최고",
    "Benchmark points": "기준 점수",
    "Average": "평균",
    "2-year bests": "2년 최고 기록",
    "2-year bests beaten": "2년 최고 기록 경신",
    "2-yr bests beaten": "2년 최고 경신",
    # -- status words ----------------------------------------------------
    "Excellent": "우수",
    "Improved": "향상",
    "Declined": "하락",
    "Stable": "유지",
    "Requires attention": "주의 필요",
    "Sustained improvement": "지속적 향상",
    # -- captions and narrative fragments ---------------------------------
    "Every entry, best-rated first. The rating is the lead column.":
        "평점이 높은 순서의 전체 출전 기록입니다. 평점이 기준 항목입니다.",
    "Every entry as a compact card, strongest score first.":
        "점수가 높은 순서로 각 출전 기록을 카드로 정리했습니다.",
    "No VBF athletes were identified in this competition.":
        "이 대회에서 VBF 소속 선수가 확인되지 않았습니다.",
    "The squad's mean performance rating was": "선수단 평균 경기력 평점은",
    "out of 100, the best being": "점(100점 만점)이며, 최고 평점은",
    "out of 100, all entries": "100점 만점, 전체 출전 기록 기준",
    "VBF athletes shot": "VBF 선수 출전",
    "VBF athletes": "VBF 선수",
    "entries shot": "출전 기록",
    "qualification round(s) at": "예선 라운드, 대회:",
    "archer(s) beat their best score of the last two years.":
        "명의 선수가 최근 2년 최고 점수를 경신했습니다.",
    "improved on their one-year average": "1년 평균 대비 향상",
    "at world top-32": "세계 32위권 기준",
    "meet the standard": "기준 충족",
    "beaten here": "이번 대회 경신",
    "at this competition": "이번 대회",
    "across all entries": "전체 출전 기록 기준",
    "vs one-year average": "1년 평균 대비",
    "vs one-year avg": "1년 평균 대비",
    "prior scores, the latest": "이전 점수, 최근",
    "the earliest competition held": "최초 대회 개최일",
    "the present": "현재",
    "matched it": "동일",
    "fell below it": "미달",
    # The executive summary names the baseline on whichever clause comes first,
    # so any of the three can open the sentence.
    "fell below their one-year average": "1년 평균 미달",
    "matched their one-year average": "1년 평균과 동일",
    # The squad scatter's legend, which now splits three ways.
    "Improved on the one-year average": "1년 평균 대비 향상",
    "In line with the one-year average": "1년 평균과 동일 수준",
    "Below the one-year average": "1년 평균 미달",
    "Equal to the one-year average": "1년 평균과 동일",
    "no prior results in this window": "해당 기간의 이전 기록 없음",
    "not rated": "평점 없음",
    "not read from the document": "문서에서 읽지 못함",
    "not recorded in the document": "문서에 기록 없음",
    "venue not recorded": "장소 기록 없음",
    "date not read": "날짜를 읽지 못함",
    "an unread date": "읽지 못한 날짜",
    "competition(s)": "개 대회",
    "and run to": "기간:",
    "pages,": "페이지,",
    "round(s) averaged": "라운드 평균",
    # -- chart axis and series labels -------------------------------------
    "Bench": "기준",
    "vs season": "시즌 대비",
    "vs form": "폼 대비",
    "vs potential": "잠재력 대비",
    "2yr best": "2년 최고",
    # -- rating bands ------------------------------------------------------
    "Outstanding": "탁월",
    "Strong": "우수",
    "Solid": "양호",
    "Fair": "보통",
    "Weak": "미흡",
    # -- event vocabulary, which also builds the category labels -----------
    "Recurve": "리커브",
    "Compound": "컴파운드",
    "Indian Round": "인디언 라운드",
    "Men": "남자",
    "Women": "여자",
    "Senior": "시니어",
    "Sub Junior": "유소년",
    "Junior": "주니어",
    "Cadet": "카데트",
    # -- verdict sentences --------------------------------------------------
    "Demonstrates excellent consistency.": "매우 안정적인 기복 없는 경기력을 보였습니다.",
    "Long-term trajectory is improving.": "장기 추세가 상승하고 있습니다.",
    "Best score in the last two years at this distance.":
        "이 거리에서 최근 2년 중 최고 점수입니다.",
    "Improvement compared with the athlete's one-year average.":
        "선수의 1년 평균 대비 향상되었습니다.",
    "Within reach of the archer's two-year best.":
        "선수의 2년 최고 기록에 근접했습니다.",
    "Below last season's standard.": "지난 시즌 수준에 미치지 못했습니다.",
    # -- closing page --------------------------------------------------------
    "Executive summary": "요약",
    "Team analysis": "팀 분석",
    "Athlete details": "선수 상세",
    "Analysed and prepared by": "분석 및 작성",
    "Data Scientist": "데이터 사이언티스트",
    "Prepared for coaching staff, the High Performance Director and management.":
        "코칭스태프, 경기력향상 총괄 및 경영진을 위해 작성되었습니다.",
    "Best finishing position": "최고 순위",
    "athletes": "명의 선수",
    "mean rating": "평균 평점",
    "Category-wise summary": "부문별 요약",
    "squad member(s) did not appear;": "명의 선수단 소속 선수가 출전하지 않았습니다;",
    "could not be identified unambiguously and were excluded rather than guessed":
        "신원을 확정할 수 없어 추정하지 않고 제외했습니다",
    "entries met or exceeded the world top-32 qualification standard for their category":
        "건의 출전 기록이 해당 부문의 세계 32위권 예선 기준을 충족하거나 상회했습니다",
    "entries show a sustained upward trajectory across their whole record, not one good day":
        "건의 출전 기록이 하루의 호조가 아니라 전체 기록에 걸친 지속적 상승세를 보였습니다",
    "entries require attention: materially below the athlete's own standard, or a fitness or form concern":
        "건의 출전 기록에 주의가 필요합니다: 선수 자신의 기준을 크게 밑돌거나 체력 또는 폼에 우려가 있습니다",
    "entries came from archers who shot more than one age section; each section is reported separately":
        "건의 출전 기록은 두 개 이상의 연령 부문에 출전한 선수의 것이며, 각 부문은 따로 집계했습니다",
    "entry/entries came from athletes who shot more than one age section. Each section is reported separately":
        "건의 출전 기록은 두 개 이상의 연령 부문에 출전한 선수의 것입니다. 각 부문은 따로 집계했습니다",
    # -- the last gaps the rendered report showed -------------------------
    "Bow": "활 종류",
    "Gender": "성별",
    "Section": "부문",
    "Dist": "거리",
    "Highest": "최고",
    "Highest score in the last twelve months.": "최근 12개월 중 최고 점수입니다.",
    "entries require attention: materially below the athlete's own standard, "
    "or a fitted decline.":
        "건의 출전 기록에 주의가 필요합니다: 선수 자신의 기준을 크게 밑돌거나 "
        "추세선이 하락하고 있습니다.",
    "Each entry against its own twelve-month standard. Distance above the line is":
        "각 출전 기록을 해당 선수의 12개월 기준과 비교했습니다. 선 위쪽의 거리는",
    "the improvement on that standard; below it, the shortfall.":
        "그 기준 대비 향상폭이며, 아래쪽은 부족분입니다.",
    "Best VBF archer": "VBF 최고 선수",
    "Mean": "평균",
    "Lowest": "최저",
    "Impr.": "향상",
    "Squad results &mdash; every entry, level by level":
        "선수단 성적 &mdash; 부문별 전체 출전 기록",
    "Squad results": "선수단 성적",
    "every entry, level by level": "부문별 전체 출전 기록",
    "Decl.": "하락",
    "Entry (level-wise)": "출전 기록 (부문별)",
    "vs pot.": "잠재력 대비",
    # -- table headers ----------------------------------------------------
    "Athlete": "선수",
    "Rating": "평점",
    "Score": "점수",
    "Level": "부",
    "Event": "종목",
    "Rank": "순위",
    "Status": "상태",
    "Change": "변화",
    "Competition": "대회",
    "Date": "날짜",
    "Venue": "장소",
    "Generated": "작성일",

    # -- Rita Reporter: the full-competition report ----------------------
    # These cover the sections the qualification report does not have -
    # eliminations, round robin, final placings and the conditions the
    # competition was shot in. Anything not listed stays English, which is
    # visible to the reader rather than silently wrong.
    "Squad Performance Report": "선수단 경기력 보고서",
    "Athlete detail": "선수 상세",
    "Coach recommendations": "코치 권고 사항",
    "Elimination brackets": "결선 토너먼트",
    "Final placings": "최종 순위",
    "Conditions": "경기 환경",
    "Entries in the bracket": "본선 진출 기록",
    "Matches shot": "총 경기 수",
    "Decided by two points or less": "2점 차 이내 경기",
    "Shoot-offs": "슛오프",
    "Finished above seeding": "시드보다 높은 순위",
    "Movement": "순위 변동",
    "Event": "종목",
    "Final": "최종",
    "Peak gust": "최대 순간풍속",
    "Temperature": "기온",
    "Humidity": "습도",
    "Wind": "풍속",
    "Rain": "강수량",
    "first place": "1위",
    "second place": "2위",
    "third place": "3위",
    "top three": "상위 3위",
    "of those placed": "순위 기록 중",
    "across all rounds": "전 라운드",
    "the swing matches": "승부를 가른 경기",
    "single deciding arrow": "단발 결정 화살",
    "of the squad's entries": "선수단 출전 기록 중",
    "Every match the squad shot, round by round, with the opponent and the "
    "scoreline as published.":
        "선수단이 치른 모든 경기를 라운드별로, 상대와 공식 기록 점수와 함께 "
        "정리했습니다.",
    "Did not shoot an elimination match.": "결선 토너먼트 경기를 치르지 않았습니다.",
    "Podium finishes": "입상 횟수",
    "Matches won": "승리 수",
    "Gold": "금메달",
    "Silver": "은메달",
    "Bronze": "동메달",
    "Athlete": "선수",
    "Category": "종목",
    "Seed": "시드",
    "Final rank": "최종 순위",
    "Medal": "메달",
    "Opponent": "상대",
    "Wind from": "풍향",
    "Gust km/h": "돌풍 km/h",
    "Wind km/h": "풍속 km/h",
    "Rain mm": "강수량 mm",
    "Day": "날짜",
    "Match won": "승리",
    "Match lost": "패배",
    "shoot-off": "슛오프",
    "Won gold.": "금메달을 획득했습니다.",
    "Won silver.": "은메달을 획득했습니다.",
    "Won bronze.": "동메달을 획득했습니다.",
    "No squad athlete entered this competition.":
        "이 대회에 출전한 선수단 소속 선수가 없습니다.",
    "This report therefore makes no environmental observations.":
        "따라서 본 보고서는 기상 관련 분석을 포함하지 않습니다.",
    "Conditions were calm, so scores can be read with little environmental "
    "allowance.":
        "기상 조건이 안정적이었으므로 점수는 환경 보정 없이 해석할 수 있습니다.",
    "Wind was noticeable but within the range archers at this level shoot in "
    "regularly.":
        "바람이 다소 있었으나 이 수준의 선수들이 통상적으로 경기하는 범위였습니다.",
    "Wind at this strength moves arrows at distance and is the condition most "
    "likely to widen scoring across the whole field. It applied equally to "
    "every archer on the line.":
        "이 정도의 바람은 장거리에서 화살을 밀어내며 전체 참가자의 점수 편차를 "
        "키우는 가장 큰 요인입니다. 모든 선수에게 동일하게 적용되었습니다.",
    "Heat at this level is a stamina factor over a full qualification round.":
        "이 정도의 더위는 예선 전 라운드에 걸쳐 체력에 영향을 주는 요인입니다.",
    "Rank movement reflects the draw as well as the shooting.":
        "순위 변동은 경기력뿐 아니라 대진 상황도 반영합니다.",
    "Did not shoot an elimination match at this competition.":
        "이 대회에서는 결선 토너먼트 경기를 치르지 않았습니다.",
    "No squad athlete entered, so there is nothing to work from.":
        "출전한 선수단 소속 선수가 없어 분석할 자료가 없습니다.",
    "No consistent weakness stands out in this competition's figures. The next "
    "report will have more to work with as results accumulate.":
        "이번 대회 기록에서는 일관된 약점이 드러나지 않았습니다. 기록이 쌓이면 "
        "다음 보고서에서 더 많은 분석이 가능합니다.",
    "The source document does not print the rounds that decided the top "
    "four, so the matches listed above do not by themselves account for this "
    "placing. The placing itself is as published.":
        "원본 문서에 상위 4위를 결정한 라운드가 기재되어 있지 않아, 위에 표시된 "
        "경기만으로는 이 순위가 설명되지 않습니다. 순위 자체는 공식 발표와 "
        "동일합니다.",
    "Half-to-half consistency": "전·후반 일관성",
    "Close-match conversion": "접전 경기 승률",
    "Shoot-off preparation": "슛오프 대비",
    "Qualification cut": "예선 통과",
    "Wind training": "바람 적응 훈련",
}

#: Phrases with a number inside them, which no plain key can match. The number
#: is carried through, so "from 21 archers" reads "선수 21명" rather than losing
#: the figure or the sentence.
PATTERNS: Final[tuple[tuple[re.Pattern[str], str], ...]] = (
    (re.compile(r"\bfrom (\d+) archers?\b"), r"선수 \1명"),
    (re.compile(r"(\d+)\+ pts\b"), r"\1점 이상"),
    (re.compile(r"\bbest (\d+) of\b"), r"상위 \1개"),
    (re.compile(r"\blatest (\d+)\b"), r"최근 \1개"),
    (re.compile(r"(\d+) round\(s\) averaged"), r"\1개 라운드 평균"),
    # -- Rita Reporter --------------------------------------------------
    (re.compile(r"(\d+) athletes entered and won (\d+) medals"),
     r"선수 \1명이 출전하여 메달 \2개를 획득했습니다"),
    (re.compile(r"(\d+) athletes entered\. No medals were won\."),
     r"선수 \1명이 출전했으며 메달은 없습니다."),
    (re.compile(r"Qualified (\d+)(?:st|nd|rd|th) of (\d+) with (\d+)\."),
     r"예선 \2명 중 \1위, \3점."),
    (re.compile(r"Won (\d+) and lost (\d+) in the eliminations"),
     r"결선 토너먼트에서 \1승 \2패"),
    (re.compile(r"The two halves were even \((\d+) and (\d+)\)\."),
     r"전·후반이 고르게 나왔습니다 (\1점, \2점)."),
    (re.compile(r"([\d.]+) mm of rain fell during shooting hours\."),
     r"경기 시간 중 \1mm의 비가 내렸습니다."),
    (re.compile(r"(\d+) eligible squad members did not enter"),
     r"출전 자격이 있는 선수단 구성원 \1명이 출전하지 않았습니다"),
    (re.compile(r"(\d+) entrants won (\d+) medals?"),
     r"출전 선수 \1명이 메달 \2개를 획득했습니다"),
    (re.compile(r"(\d+) entrants won no medals\."),
     r"출전 선수 \1명, 메달 없음."),
    (re.compile(r"(\d+) gold"), r"금메달 \1개"),
    (re.compile(r"(\d+) silver"), r"은메달 \1개"),
    (re.compile(r"(\d+) bronze"), r"동메달 \1개"),
)


#: Text nodes: everything between a ``>`` and the next ``<``. Substitution runs
#: only inside these, so nothing in a tag can be rewritten.
_TEXT_NODE: Final[re.Pattern[str]] = re.compile(r">([^<>]+)<")


def language_suffix(language: str) -> str:
    """What this language adds to a report filename."""
    return _SUFFIX.get(language, "")


#: Text wrapped in ``<span translate="no">`` is held out of the substitution.
#: Proper nouns need this: "1ST NTPC National Ranking Archery Tournament" is
#: the name of a competition, and translating the word "Ranking" inside it
#: produces "National 순위ing", which is neither language. The attribute is the
#: standard HTML one, so a browser and a screen reader read it the same way.
#: ``<title>`` is held whole. It names the document after the competition, and
#: markup is not allowed inside it, so the span above cannot be used there.
_PROTECTED: Final[re.Pattern[str]] = re.compile(
    r'<span translate="no">.*?</span>|<title>.*?</title>', re.S)

#: A private-use character, so a placeholder can never collide with a phrase.
_HOLD: Final[str] = ""


def localise(html: str, language: str) -> str:
    """*html* with its text translated into *language*.

    English is returned untouched, so the ordinary path costs nothing.
    """
    if language == ENGLISH or not html:
        return html

    # Lift protected spans out before anything is substituted, and put them
    # back at the end. The placeholder holds no letters, so no catalogue entry
    # and no pattern can match it in between.
    held: list[str] = []

    def hold(match: re.Match[str]) -> str:
        held.append(match.group(0))
        return f"{_HOLD}{len(held) - 1}{_HOLD}"

    html = _PROTECTED.sub(hold, html)

    ordered = sorted(PHRASES.items(), key=lambda pair: -len(pair[0]))

    def render(match: re.Match[str]) -> str:
        # The renderer escapes apostrophes, so "the athlete&#x27;s average"
        # would never match a catalogue key written with a plain one. A literal
        # apostrophe is valid in HTML text, so normalising is safe.
        text = match.group(1).replace("&#x27;", "'").replace("&#39;", "'")
        for english, translated in ordered:
            if english in text:
                text = text.replace(english, translated)
        for pattern, replacement in PATTERNS:
            text = pattern.sub(replacement, text)
        return f">{text}<"

    localised = _TEXT_NODE.sub(render, html)
    localised = localised.replace('<html lang="en"', f'<html lang="{language}"')
    # The report's own font stack has no Hangul in it, so Korean would render
    # as empty boxes without this.
    localised = localised.replace(
        '"Segoe UI", system-ui, -apple-system, sans-serif', _KOREAN_FONTS
    )
    for index, original in enumerate(held):
        localised = localised.replace(f"{_HOLD}{index}{_HOLD}", original)
    return localised
