import type { AgeBand, ChampionBand, ChampionMedallist, ChampionsDoc } from "../src/types";

const medallist = (name: string, born = "2005-03-01"): ChampionMedallist => ({
  name, noc: "KOR", medal: "Gold", born, rounds: 4,
  curve: [{ age: 18, score: 660, n: 2 }, { age: 19, score: 670, n: 2 }],
});
export const EMPTY: ChampionBand = {
  band: "U-18", label: "Sub Junior", year: null, source: null, olympic: false,
  coverage: { medallists: 0, rounds: 0, ages: null }, medallists: [],
};
export const JUNIOR: ChampionBand = {
  band: "U-21", label: "Junior", year: 2025, source: "Winnipeg 2025 World Archery Youth Championships", olympic: false,
  coverage: { medallists: 1, rounds: 25, ages: [17.52, 20.36] }, medallists: [medallist("Junior Gold")],
};
export const SENIOR: ChampionBand = {
  band: "21 or above", label: "Senior", year: 2024, source: "Paris 2024 Olympic Games", olympic: true,
  coverage: { medallists: 1, rounds: 113, ages: [20.55, 37.58] }, medallists: [medallist("Senior Gold")],
};
// The event's own fields are the senior band's, as published.
export const RM70: ChampionsDoc[string] = {
  year: 2024, source: SENIOR.source as string, olympic: true, medallists: SENIOR.medallists,
  bands: { "U-18": EMPTY, "U-21": JUNIOR, "21 or above": SENIOR },
};
export const age = (band: AgeBand | null) =>
  ({ band, curve: [{ age: 18, score: 650, n: 1 }], points: [{ age: 18, score: 650 }] });

