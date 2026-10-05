export const FILTERS = [
  "all", "national", "nrt", "trial", "nationals", "final_nrt", "khelo", "national_games",
  "international", "olympics", "world_ch", "world_cup", "continental", "other_intl",
] as const;

export type Filter = (typeof FILTERS)[number];

export const FILTER_LABELS: Record<Filter, string> = {
  all: "All",
  national: "All national",
  nrt: "NRT",
  trial: "Selection Trial",
  nationals: "National Championship",
  final_nrt: "Final NRT",
  khelo: "Khelo India",
  national_games: "National Games",
  international: "All international",
  olympics: "Olympics",
  world_ch: "World Championships",
  world_cup: "World Cup",
  continental: "Continental",
  other_intl: "Other international",
};
