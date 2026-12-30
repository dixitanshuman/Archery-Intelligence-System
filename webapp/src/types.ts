export interface RatingPart { score: number | null; points: number | null }
/** The competition movement is measured across: the latest national one unless the publish named another. */
export interface MovementSince { competition: string; day: string }
/** Each number's change across that competition, one decimal; null where either side had no value. */
export interface RatingChange {
  final_points: number | null;
  peak: RatingPart; consistency: RatingPart; form: RatingPart;
}
export interface Rating {
  final_points: number | null;
  peak: RatingPart;
  consistency: RatingPart;
  form: RatingPart;
  /** Share of the model that could be computed, 0-1. Below 1 when a measure is absent. */
  coverage: number;
  competitions: number;
  provisional: boolean;
  benchmark: string | null;
  /** Absent in a publish from before movement existed; null when the latest competition made this rating new. */
  change?: RatingChange | null;
  /** The same scores rated as each older age level this distance has, youngest first (forward only).
   *  Absent in a publish from before projections existed; empty for a senior. */
  projections?: RatingProjection[];
}
/** What the rating would be today if the archer were rated as an older age level: its rules and its benchmarks. */
export interface RatingProjection {
  level: string; final_points: number | null;
  peak: RatingPart; consistency: RatingPart; form: RatingPart;
  coverage: number; benchmark: string | null;
  /** How many competitions it rests on (absent in older publishes). */
  competitions?: number;
  /** Set when the scores come from another distance than the card's: a 60 m recurve sub-junior rated from their 70 m. */
  distance?: string;
}
export interface BestScore { score: number; day: string; competition: string }
export interface Elimination {
  matches: number; wins: number; losses: number; win_pct: number | null;
  shoot_offs: number; shoot_off_wins: number;
  arrow_avg: { value: number; arrows: number } | null;
  set_points_only: number;
}
export interface RoundRobin {
  matches: number; wins: number; losses: number; win_pct: number | null;
  arrow_avg: { value: number; arrows: number } | null;
}
export interface FormPoint { day: string; value: number }
/** One calendar year's counted scores: the mean, the rounds behind it, and the change from the previous year that had
 *  rounds (`since`). Both are null for the first year. */
export interface YearMean { year: number; mean: number; rounds: number; change: number | null; since: number | null }
export interface Trend { per_year: number | null; observed: number; rounds: number; months: number }
export interface Consistency { sd: number; cv: number; rounds: number }
export interface Conversion { n: number; better: number; same: number; worse: number; median_move: number }
export interface RoundRecord { round: string; wins: number; losses: number; win_pct: number | null }
export interface Opponent { name: string; id: string | null; noc: string | null; wins: number; losses: number }
export interface MatchPlay {
  by_round: RoundRecord[];
  close: { matches: number; wins: number; losses: number; win_pct: number | null };
  opponents: Opponent[];
}
export interface Abroad {
  events: number; median_rank: number | null; best_rank: number | null; best_finish: number | null;
  matches: number; wins: number; losses: number; win_pct: number | null;
  nations: { noc: string; wins: number; losses: number }[];
}
export interface SeasonStanding { season: string; best: number; rank: number; of: number }
export interface Standing { seasons: SeasonStanding[]; bins: { lo: number; n: number }[]; bin: number; mine: number }
export interface MatchRow {
  day: string; competition: string; competition_id: string; archive: "national" | "international";
  filters: string[]; round: string; opponent: string | null; opponent_id: string | null;
  opponent_noc: string | null; score_for: number | null; score_against: number | null;
  sets: boolean; won: boolean; shoot_off: boolean; walkover: boolean;
}
export interface Stats {
  competitions: number;
  best_12m: BestScore | null;
  best_all: BestScore | null;
  recent_avg: { value: number; n: number } | null;
  qual_arrow_avg: { value: number; rounds: number } | null;
  elimination: Elimination | null;
  round_robin: RoundRobin | null;
  gap: { leader: number | null; top8: number | null; led: number; n: number } | null;
  form_line: FormPoint[];
  /** Per calendar year with a counted round, oldest first. */
  yearly: YearMean[];
  trend: Trend | null;
  consistency: Consistency | null;
  conversion: Conversion | null;
  match_play: MatchPlay | null;
  abroad: Abroad | null;
  standing: Standing | null;
}
export interface ResultRow {
  day: string; competition: string; competition_id: string; archive: "national" | "international";
  /** The event's own age level -- Senior, Junior or Sub Junior -- which is the field the score was shot in,
   *  not the archer's age today. Null on a document published before it was carried through. */
  age: string | null;
  filters: string[]; score: number | null; rounds: number; rank: number | null; rank_calculated: boolean;
  finish: number | null; medal: string | null; source: string | null; page: number | null;
  single_distance: boolean; first_distance: number | null; below_floor: boolean;
  gap_leader: number | null; gap_top8: number | null;
  best_other: number | null; top8_mean: number | null;
  /** National only: the field's day against its usual level, its word, and this score against the archer's usual. */
  day_index?: number | null; day_band?: DayBand | null; vs_usual?: number | null;
}
export type DayBand = "Very tough" | "Tough" | "Typical" | "Kind" | "Very kind";
export interface Weather {
  place: string; temperature: number | null; humidity: number | null; wind: number | null; gust: number | null;
  rain: number | null; wind_band: string;
  days: { day: string; wind: number | null; gust: number | null; direction: string; temperature: number | null; rain: number | null }[];
}
export interface CompetitionRow {
  id: string; name: string; state: string | null; vbf: boolean; score: number | null; rounds: number;
  rank: number | null; finish: number | null; medal: string | null; vs_usual: number | null;
}
export interface CompetitionEvent {
  event_id: string; category: string; age: string | null; label: string; field: number; leader: number | null;
  top8: number | null; index: number | null; band: DayBand | null; measured: number;
  podium: { medal: string; id: string; name: string; vbf: boolean }[]; rows: CompetitionRow[];
}
export interface CompetitionDoc {
  id: number; name: string; day: string; date_to: string | null; type: string | null; venue: string | null;
  weather: Weather | null; index: number | null; band: DayBand | null; events: CompetitionEvent[];
  squad: (CompetitionRow & { event: string; category: string; event_index: number | null })[];
  squad_medals: { gold: number; silver: number; bronze: number };
}
export interface CompetitionIndex {
  competitions: { id: number; name: string; day: string; type: string | null; venue: string | null; index: number | null;
    band: DayBand | null; events: number; archers: number; squad: number; squad_medals: { gold: number; silver: number; bronze: number };
    wind: number | null; wind_band: string | null }[];
  cuts: number[]; event_cuts: number[];
  venues?: VenueRow[];
  wind_points?: { id: number; name: string; day: string; wind: number; index: number; band: DayBand | null }[];
  wind_fit?: { r: number; slope: number; intercept: number; n: number; wind_min: number; wind_max: number } | null;
}
/** A venue: its competitions, how tough it plays (the median day index), and its weather. */
export interface VenueRow {
  place: string; competitions: number; first: string; last: string; index: number | null; band: DayBand | null;
  measured: number; toughest: number | null; kindest: number | null; wind: number | null; gust: number | null;
  temperature: number | null; rain: number | null; squad_medals: { gold: number; silver: number; bronze: number };
  list: { id: number; name: string; day: string; index: number | null; band: DayBand | null }[];
}
export interface WorldLine { label: string; score: number }
/** The rating as it stood on one day: a quarter end, or today for the last point. Points, not scores. */
export interface RatingHistoryPoint {
  day: string; final_points: number | null; peak: number | null; consistency: number | null; form: number | null;
  /** The 720 score each part's points were drawn from; absent from documents published before they were added. */
  peak_score?: number | null; consistency_score?: number | null; form_score?: number | null;
  /** Their age level on that day: Sub Junior, Junior or Senior; null without a date of birth. */
  level?: string | null;
  competitions: number | null;
}
export interface ArcherCategory {
  key: string; label: string; rating: Rating | null; filters: string[];
  stats: Record<string, Stats>; world_lines: WorldLine[]; results: ResultRow[];
  matches: MatchRow[];
  /** Peak, Consistency and Form at each quarter end, oldest first; absent from documents published before it existed. */
  rating_history?: RatingHistoryPoint[];
  h2h: Record<string, { national: [number, number]; international: [number, number]; total?: [number, number] }>;
  /** Olympic distances only: their scores by age and per year of age. */
  age_curve?: {
    curve: AgePoint[]; points: { age: number; score: number }[];
    /** The age band whose champions to set it against: "U-18", "U-21" or "21 or above". */
    band: AgeBand | null;
    /** Present only when `band` is not the archer's own: their own band has no medallists at this distance, so the
     *  publisher set the curve against another band's, and says which, here. */
    band_label?: string; fallback_from?: AgeBand; fallback_from_label?: string; fallback_distance_m?: number;
  } | null;
}
export type AgeBand = "U-18" | "U-21" | "21 or above";
export interface AgePoint { age: number; score: number; n: number }
/** Page "arrow-benchmarks": per event, each championship's medallists' arrow averages there. */
export interface ArrowBenchmark {
  short: "OG" | "WC"; olympic: boolean; label: string; year: number; qual: number | null; elim: number | null;
  medallists: { name: string; medal: string; qual: number | null; elim: number | null }[];
}
export type ArrowBenchmarksDoc = Record<string, ArrowBenchmark[]>;
/** Page "champions": each Olympic-distance event's latest medallists and their age curves. The event's own fields are the
 *  senior band's; `bands` holds all three age bands in one shape, a band with no medallists published empty. */
export interface ChampionMedallist { name: string; noc: string; medal: string; born: string; rounds: number; curve: AgePoint[] }
export interface ChampionBand {
  band: AgeBand; label: string; year: number | null; source: string | null; olympic: boolean;
  /** What the band's curves rest on: medallists, their rounds, and the ages those reach (null when there are none). */
  coverage: { medallists: number; rounds: number; ages: [number, number] | null };
  medallists: ChampionMedallist[];
}
export type ChampionsDoc = Record<string, {
  source: string; year: number; olympic: boolean;
  medallists: ChampionMedallist[];
  bands?: Record<string, ChampionBand>;
}>;
export interface ArcherDoc {
  aai_id: string; name: string; state: string | null; gender: string | null;
  date_of_birth: string | null; age: number | null; age_category: string | null;
  provisional_id: boolean; vbf: boolean; photo?: string | null;
  world_rank: { category: string; rank: number; points: number; issued_on: string } | null;
  medals: { gold: number; silver: number; bronze: number };
  last_competed: string | null;
  categories: ArcherCategory[];
  movement_since?: MovementSince | null;
}
export interface SearchEntry { id: string; name: string; state: string | null; cats: string[]; vbf: boolean; prov: boolean }
export interface SearchIndex { archers: SearchEntry[] }
export interface LeaderRow {
  id: string; name: string; state: string | null; age: number | null; vbf: boolean; prov_id: boolean;
  rating: number; provisional: boolean; rank: number | null;
  /** Counted qualification ROUNDS in the rating's 2-year window, not tournaments. */
  competitions: number;
  /** The rating's own measures, in points. Any may be null: Consistency needs enough rounds. */
  peak: number | null; consistency: number | null; form: number | null;
  /** The scores those points were drawn from, shown beside them: 674.1 is what earned 98.6 peak points. */
  peak_score: number | null; consistency_score: number | null; form_score: number | null;
  medals: { gold: number; silver: number; bronze: number };
  /** Head to head: both count elimination and round robin, and never qualification.
   *  `h2h_arrow_avg` is null for nearly every recurve archer, because recurve elimination is set play. */
  win_pct: number | null; h2h_arrow_avg: number | null;
  /** Qualification only. */
  qual_arrow_avg: number | null; gap: number | null;
  /** How the rating and each measure moved with the latest competition; null when it made the rating new. */
  change?: RatingChange | null;
}
export interface Leaderboard {
  category: string; label: string; filter: string; ranked: LeaderRow[]; provisional: LeaderRow[]; states: string[];
  movement_since?: MovementSince | null;
}
/** One score in an archer's rating window, and which of the three measures it fed. */
export interface CountedScore {
  competition: string; day: string; level: string; score: number | null;
  peak: boolean; consistency: boolean; form: boolean;
}
/** The scores behind every rating on a category's whole-field board, by AAI id. */
export interface LeaderWorkings { category: string; label: string; archers: Record<string, CountedScore[]> }
export interface LeaderIndex { categories: { key: string; label: string; filters: string[]; ranked: number; provisional: number }[] }
export interface SquadMember {
  id: string; name: string; state: string | null; age: number | null; category: string; label: string;
  rating: number | null; provisional: boolean; rank: number | null;
  form: { score: number | null; points: number | null } | null;
  last_competed: string | null; latest: ResultRow | null; others: string[];
  /** Age level today (Sub Junior, Junior, Senior) and bow, for grouping; absent before they were published. */
  level?: string | null; bow?: string | null;
}
/** The squad watch-list: what needs attention and what is good news. */
export interface WatchItem {
  kind: "dipping" | "inactive" | "pb" | "near_level" | "in_form"; id: string; name: string;
  category: string | null; label: string | null; rise?: number; rating?: number; days?: number; last?: string;
  score?: number; competition?: string; day?: string; level?: number; level_label?: string; short?: number;
}
export interface WatchList {
  attention: WatchItem[]; good: WatchItem[];
  thresholds: { dip: number; in_form: number; inactive_days: number; near: number; pb_days: number };
}
/** One of the six events on the squad board: its members best rated first, with the world level each reaches. */
export interface SquadEvent {
  key: string; label: string;
  rows: { id: string; name: string; rating: number | null; band: "world3" | "world8" | "world32" | "below" | "unrated";
    provisional: boolean; rank: number | null; form: number | null; consistency: number | null; rise: number | null }[];
}
export interface SquadDoc {
  members: SquadMember[];
  events?: SquadEvent[];
  watch?: WatchList;
  lineup?: Lineup;
  no_results?: { id: string; name: string }[];
  roster?: number;
  latest: { competition: string; competition_id: string; day: string;
    rows: { id: string; name: string; label: string; category: string; score: number | null; rounds: number;
      rank: number | null; finish: number | null; medal: string | null }[] } | null;
}
export interface HomeDoc {
  latest: { competition: string; day: string; type: string | null;
    events: { category: string; label: string; podium: { medal: string; id: string | null; name: string; vbf?: boolean }[] }[] } | null;
  top: { key: string; label: string; rows: { rank: number; id: string; name: string; state: string | null; rating: number; vbf?: boolean }[] }[];
  risers: { id: string; name: string; category: string; label: string; rating: number; form: number; consistency: number; rise: number; vbf?: boolean }[];
}
/** Talent ID: every rated archer under 21 in each category they are rated in. */
export type TalentFlag = "world" | "top_for_age" | "rising";
export interface TalentRow {
  id: string; name: string; state: string | null; age: number; vbf: boolean; category: string; label: string;
  rating: number; benchmark: string | null; provisional: boolean; best: number | null; age_pct: number | null;
  age_rank: number | null; peers: number;
  trend: number | null; rise: number | null; flags: TalentFlag[];
}
export interface TalentDoc {
  rows: TalentRow[]; max_age: number; min_age?: number;
  suspect_dob?: { id: string; name: string; age: number; dob: string | null }[];
  thresholds: { top_for_age: number; top_share: number; rising: number; world: number; min_peers: number };
}
/** Page "cards": a player card per rated archer, in their main event. */
export interface PlayerCardRow {
  id: string; name: string; state: string | null; age: number | null; vbf: boolean; photo: string | null;
  category: string; label: string; rating: number; overall: number; tier: "gold" | "silver" | "bronze" | "iron"; provisional: boolean;
  rank: number | null; peak: number | null; consistency: number | null; form: number | null;
  best: number | null; arrow: number | null; win: number | null;
}
export interface CardsDoc { cards: PlayerCardRow[]; tiers: { from: number; tier: string }[] }
/** The squad on the range: each event's team of three, reserves, and the overall rating. */
export interface Lineup {
  /** Each event's squad archers best first; team_ratings[k - 1] is the team rating at team size k. */
  lanes: { key: string; label: string; distance: number; ranked: PlayerCardRow[]; team_ratings: (number | null)[];
    /** Shown at the target in place of the distance, for lanes that are not one distance (a level's lane). */
    tag?: string;
    /** The age level a lane belongs to, when the range is laid out by level. */
    level?: string }[];
  /** Every rated member's card at their main event, best first: the bench is those not on the line. */
  mains: PlayerCardRow[]; unrated: string[]; team_size: number; max_team: number;
  /** Per team size k at index k - 1. */
  overall: (number | null)[]; on_line: number[]; members: number;
}
/** The medal race: one frame per medal-awarding competition, the running table after it. */
export interface RaceRow { id: string; gold: number; silver: number; bronze: number; total: number }
export interface RaceFrame {
  day: string; competition: string; scope: "national" | "international"; medals: number; winners: string[]; rows: RaceRow[];
}
export interface RaceDoc {
  scope: string; event: string; label: string; frames: RaceFrame[]; medals: number; archers: number;
  champion: RaceRow | null; archers_shown: Record<string, { name: string; state: string | null; vbf: boolean }>;
}
export interface PerCategory { senior: number; u21: number; u18: number }
/** The rating model's own numbers, read from the code that applies them. A rule the model switches off
 *  (v1 has no Form window and no zero span) is published as null: read it through lib/ratingProse. */
export interface RatingConstants {
  rating_model: string;
  /** Best scores in Peak, scores in Form, and scores that must survive the Consistency trim, by age category. */
  peak_n: PerCategory; form_n: PerCategory; min_kept: PerCategory;
  /** "best" takes the highest scores in the window, "latest" the most recent. */
  form_selects: "best" | "latest";
  form_window_days: number | null;
  trim_pct: number;
  /** How points behave below the lowest anchor. */
  tail: "to-zero" | "extend" | "floor-below";
  zero_below: number | null;
  weights: { peak: number; consistency: number; form: number };
}
/** How we measure: the code's own thresholds, and the world lines per benchmark row. */
export interface MethodDoc {
  /** Flat numbers, plus the rating model's own object-valued keys (see RatingConstants). */
  constants: Record<string, number>;
  anchors: { label: string; lines: { label: string; score: number }[] }[];
}

/** One event the national ranking counts, with everyone who entered matchplay. */
export interface RankingEvent {
  competition_id: string; competition: string; short: string;
  /** Bow and gender: "RM", "RW", "CM" or "CW". */
  category: string;
  level: string; group: number; ended: string;
  /** Positions 5 to 8 put in order from quarter-final set scores, because the results don't print them. */
  estimated: boolean;
  /** [id, position]: 1 to 8, then 9, 17 or 33 for those who lost in the last 16, 32 or 64. */
  places: [string, number][];
}
export interface NationalRankingDoc {
  rule: {
    base: Record<string, number>; pct: number[];
    /** [months since the event ended, multiplier]. */
    periods: [number, number][];
    best_of: number; aai_since: string;
  };
  events: RankingEvent[];
  /** Events the rule counts whose bracket isn't in the archive, so nobody has points from them. */
  missing: Omit<RankingEvent, "estimated" | "places">[];
  /** id -> [name, state association]. An id starting with "?" is an archer with no AAI id on record. */
  people: Record<string, [string, string | null]>;
  vbf: string[];
}
/** The day each squad member joined VBF. Kept in the site database only. */
export interface VbfJoinedDoc { joined: Record<string, string> }
