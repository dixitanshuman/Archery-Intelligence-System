import { describe, expect, it } from "vitest";
import { exceptional } from "../src/components/WatchList";
import type { WatchItem } from "../src/types";

const w = (kind: WatchItem["kind"], id: string): WatchItem => ({ kind, id, name: id, category: "RM70", label: null });

describe("the watch-list's exceptional good news", () => {
  it("keeps only archers with a recent personal best, each with the rest of their good news, the best first", () => {
    const good = [w("near_level", "D"), w("in_form", "T"), w("pb", "A"), w("in_form", "A"), w("pb", "D"), w("in_form", "D")];
    expect(exceptional(good).map((x) => `${x.id}:${x.kind}`)).toEqual(["A:pb", "A:in_form", "D:pb", "D:near_level", "D:in_form"]);
    expect(exceptional([w("in_form", "T")])).toEqual([]);
  });
});
