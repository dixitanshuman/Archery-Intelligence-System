import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { AgeChampions } from "../src/components/AgeChampions";
import { EMPTY, RM70, age } from "./championFixtures";

const render = (band: Parameters<typeof age>[0], set = RM70) =>
  renderToStaticMarkup(createElement(AgeChampions, { name: "Test Archer", eventKey: "RM70", age: age(band), champions: set }));
const text = (html: string) => html.replace(/<[^>]*>/g, " ").replace(/&#x27;/g, "'").replace(/\s+/g, " ");

describe("Age and the champions, item 7: it names which champions it shows", () => {
  it("says the champions are the archer's own band's, with their championship and what the curves rest on", () => {
    const html = render("U-21");
    const t = text(html);
    expect(t).toContain("Archer is in the Junior (U-21) age band, so the champions shown are the Junior (U-21) medallists of Winnipeg 2025 World Archery Youth Championships");
    expect(t).toContain("1 medallist, 25 rounds, ages 17.5–20.4");
    expect(html).toContain("<svg");
  });

  it("draws only the band's medallists, not the event's senior ones", () => {
    const t = text(render("U-21"));
    expect(t).toContain("Junior Gold");
    expect(t).not.toContain("Senior Gold");
    expect(t).toContain("World Youth gold 2025");
    const senior = text(render("21 or above"));
    expect(senior).toContain("Senior Gold");
    expect(senior).not.toContain("Junior Gold");
    expect(senior).toContain("Olympic gold 2024");
    expect(senior).toContain("Senior (21 or above) medallists of Paris 2024 Olympic Games");
  });

  it("with no U-18 medallists at 70 m, says so and why, draws no chart, and falls back to nothing", () => {
    const html = render("U-18");
    const t = text(html);
    expect(t).toContain("No Sub Junior (U-18) champions to compare with at 70 m.");
    expect(t).toContain("Sub Junior recurve is shot at 60 m, so the archive holds no Sub Junior medallists at 70 m.");
    expect(t).toContain("are not used in its place");
    expect(html).not.toContain("<svg");
    expect(t).not.toContain("Junior Gold");
    expect(t).not.toContain("Senior Gold");
  });

  it("gives an empty band with another cause a plain statement, not the recurve reason", () => {
    const t = text(renderToStaticMarkup(createElement(AgeChampions, {
      name: "Test Archer", eventKey: "CM50", age: age("U-18"), champions: { ...RM70, bands: { "U-18": { ...EMPTY } } },
    })));
    expect(t).toContain("No Sub Junior (U-18) champions to compare with at 50 m.");
    expect(t).toContain("The archive holds none for this age band at 50 m.");
    expect(t).not.toContain("60 m");
  });

  it("when the data says the band is borrowed, states the archer's real band and that these are not its champions", () => {
    const borrowed = { ...age("U-21"), band_label: "Junior", fallback_from: "U-18" as const, fallback_from_label: "Sub Junior", fallback_distance_m: 70 };
    const html = renderToStaticMarkup(createElement(AgeChampions, { name: "Test Archer", eventKey: "RM70", age: borrowed, champions: RM70 }));
    const t = text(html);
    expect(t).toContain("Archer is Sub Junior (U-18), and these are not Sub Junior champions.");
    expect(t).toContain("Sub Junior recurve is shot at 60 m");
    expect(t).toContain("Archer is set against the Junior (U-21) champions instead.");
    expect(t).toContain("Champions shown: the Junior (U-21) medallists of Winnipeg 2025");
    expect(t).not.toContain("Archer is in the Junior (U-21) age band");
    expect(html).toContain("<svg");
  });

  it("says nothing of borrowing when the data does not carry it", () => {
    expect(text(render("U-21"))).not.toContain("not Sub Junior champions");
  });

  it("says plainly when the archer's band is not known, rather than choosing a set", () => {
    const html = render(null);
    expect(text(html)).toContain("their age band is not on record for this event");
    expect(html).not.toContain("<svg");
  });
});
