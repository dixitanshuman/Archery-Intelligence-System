import { describe, expect, it } from "vitest";
import { chosenCards, findCards } from "../src/components/PlayerCards";
import type { PlayerCardRow } from "../src/types";

function card(id: string, name: string, vbf = false): PlayerCardRow {
  return { id, name, state: null, age: null, vbf, photo: null, category: "RM70", label: "Recurve Men · 70 m", rating: 80,
    overall: 80, tier: "silver", provisional: false, rank: null, potential: null, average: null, form: null, best: null, arrow: null, win: null };
}

const CARDS = [card("AAI-2416", "Bommadevara Dhiraj", true), card("AAI-0366", "Ujwal Bharat Olekar", true), card("AAI-9", "Dhiraj Kumar")];

describe("player cards", () => {
  it("finds cards by every word of a name, or by AAI id", () => {
    expect(findCards(CARDS, "dhiraj").map((c) => c.id)).toEqual(["AAI-2416", "AAI-9"]);
    expect(findCards(CARDS, "dhiraj bomma").map((c) => c.id)).toEqual(["AAI-2416"]);
    expect(findCards(CARDS, "0366").map((c) => c.id)).toEqual(["AAI-0366"]);
    expect(findCards(CARDS, "  ")).toEqual([]);
  });

  it("opens with the VBF squad, and otherwise shows the chosen cards in their order", () => {
    expect(chosenCards(CARDS, null).map((c) => c.id)).toEqual(["AAI-2416", "AAI-0366"]);
    expect(chosenCards(CARDS, ["AAI-9", "AAI-2416", "GONE"]).map((c) => c.id)).toEqual(["AAI-9", "AAI-2416"]);
    expect(chosenCards(CARDS, [])).toEqual([]);
  });
});
