export interface RatingPart { score: number | null; points: number | null }
export interface Rating {
  final_points: number | null;
  potential: RatingPart;
  average: RatingPart;
  form: RatingPart;
  competitions: number;
  provisional: boolean;
  benchmark: string | null;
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
}
export interface ResultRow {
  day: string; competition: string; competition_id: string; archive: "national" | "international";
  filters: string[]; score: number | null; rounds: number; rank: number | null; rank_calculated: boolean;
  finish: number | null; medal: string | null; source: string | null; page: number | null;
  single_distance: boolean; first_distance: number | null; below_floor: boolean;
  gap_leader: number | null; gap_top8: number | null;
  best_other: number | null; top8_mean: number | null;
}
export interface WorldLine { label: string; score: number }
export interface ArcherCategory {
  key: string; label: string; rating: Rating | null; filters: string[];
  stats: Record<string, Stats>; world_lines: WorldLine[]; results: ResultRow[];
}
export interface ArcherDoc {
  aai_id: string; name: string; state: string | null; gender: string | null;
  date_of_birth: string | null; age: number | null; age_category: string | null;
  provisional_id: boolean; vbf: boolean;
  world_rank: { category: string; rank: number; points: number; issued_on: string } | null;
  medals: { gold: number; silver: number; bronze: number };
  last_competed: string | null;
  categories: ArcherCategory[];
}
export interface SearchEntry { id: string; name: string; state: string | null; cats: string[]; vbf: boolean; prov: boolean }
export interface SearchIndex { archers: SearchEntry[] }
