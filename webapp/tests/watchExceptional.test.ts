import { describe, expect, it } from "vitest";
import { byArcher, splitGood } from "../src/components/WatchList";
import type { WatchItem } from "../src/types";

const w = (kind: WatchItem["kind"], id: string): WatchItem => ({ kind, id, name: id, category: "RM70", label: null });

describe("the watch-list's cards", () => {
  it("puts each archer on one card, their notes in a fixed order", () => {
    const cards = byArcher([w("in_form", "D"), w("near_level", "D"), w("in_form", "T"), w("pb", "D")]);
    expect(cards.map((c) => c.map((x) => `${x.id}:${x.kind}`))).toEqual([["D:pb", "D:near_level", "D:in_form"], ["T:in_form"]]);
  });

  it("splits good news into the exceptional (a recent personal best) and the rest, each archer in one only", () => {
    const g = splitGood([w("near_level", "D"), w("in_form", "T"), w("pb", "A"), w("in_form", "A"), w("pb", "D"), w("in_form", "D")]);
    expect(g.exceptional.map((c) => c[0].id)).toEqual(["D", "A"]);
    expect(g.exceptional[0].map((x) => x.kind)).toEqual(["pb", "near_level", "in_form"]);
    expect(g.rest.map((c) => c.map((x) => x.id))).toEqual([["T"]]);
  });
});
