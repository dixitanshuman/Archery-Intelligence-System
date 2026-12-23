import type { MethodDoc, RatingConstants } from "../types";

/** Every section of How we measure, in page order. An (i) link names one of these ids, so a
 *  link to a section that doesn't exist fails the typecheck rather than landing nowhere. */
export const METHOD_GROUPS = [
  { title: "The rating", sections: [
    { id: "rating", title: "Rating · Final Points" },
    { id: "points", title: "Benchmark points and world levels" },
    { id: "provisional", title: "Ranked and provisional" },
    { id: "rating-history", title: "Rating over time" },
  ] },
  { title: "Scores", sections: [
    { id: "counted", title: "Which scores count" },
    { id: "best", title: "Best · 12 months and best ever" },
    { id: "recent-average", title: "Recent average and form" },
    { id: "trend", title: "Trend" },
    { id: "standard-deviation", title: "Standard deviation" },
    { id: "arrow-average", title: "Arrow averages" },
    { id: "score-history", title: "Score history chart" },
    { id: "age-curve", title: "Age and the champions" },
  ] },
  { title: "Against the field", sections: [
    { id: "gap-to-leader", title: "Gap to the leader" },
    { id: "vs-top-8", title: "Against the top 8" },
    { id: "leader-lines", title: "Score and the leader chart" },
    { id: "tough-day", title: "How tough the day was" },
    { id: "venues", title: "Venues and the wind" },
    { id: "standing", title: "Where they stand" },
    { id: "qualification-finish", title: "Qualification → finish" },
  ] },
  { title: "Matches", sections: [
    { id: "elimination", title: "Elimination record" },
    { id: "round-robin", title: "Round robin" },
    { id: "match-play", title: "Match play and close matches" },
    { id: "head-to-head", title: "Head to head and Compare" },
    { id: "abroad", title: "Abroad" },
  ] },
  { title: "Pages, filters and people", sections: [
    { id: "competition-filter", title: "The competition filter" },
    { id: "leaderboards", title: "Leaderboards" },
    { id: "national-ranking", title: "National ranking" },
    { id: "ages", title: "Age and age groups" },
    { id: "medals", title: "Medals" },
    { id: "medal-race", title: "Medal race" },
    { id: "player-cards", title: "Player cards" },
    { id: "results", title: "Results and matches tables" },
    { id: "home", title: "Home: podiums, top rated, risers" },
    { id: "squad", title: "The VBF squad" },
    { id: "squad-range", title: "The squad on the range" },
    { id: "watch", title: "The squad watch-list" },
    { id: "talent", title: "Talent ID" },
    { id: "identity", title: "Archers not on the AAI roster" },
  ] },
] as const;

export type MethodId = (typeof METHOD_GROUPS)[number]["sections"][number]["id"];

const TITLES: Record<string, string> = Object.fromEntries(
  METHOD_GROUPS.flatMap((g) => g.sections.map((s) => [s.id, s.title])),
);

export function methodTitle(id: MethodId): string {
  return TITLES[id];
}

export function methodHref(id: MethodId): string {
  return `/method#${id}`;
}

/** The rating model's numbers from the published constants. They arrive in the same flat document as the
 *  numeric thresholds, so the document is typed Record<string, number> and the object-valued keys are
 *  read through here. tests/test_webapp_method.py checks every key the page reads is published. */
export function ratingConstants(constants: MethodDoc["constants"]): RatingConstants {
  return constants as unknown as RatingConstants;
}
