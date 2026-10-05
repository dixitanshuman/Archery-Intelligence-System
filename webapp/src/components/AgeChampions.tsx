import { AgeCurve } from "../charts/AgeCurve";
import type { ArcherCategory, ChampionBand, ChampionsDoc } from "../types";

type Curve = NonNullable<ArcherCategory["age_curve"]>;

/** The distance an event key shoots at: RM70 is 70 m. */
const distance = (key: string) => key.replace(/\D/g, "");

/** Why an age band can have no medallists at an event, when the data does not say. Sub Junior recurve is shot at 60 m. */
function emptyReason(key: string, band: string): string {
  return key.startsWith("R") && band === "U-18"
    ? `Sub Junior recurve is shot at 60 m, so the archive holds no Sub Junior medallists at ${distance(key)} m.`
    : `The archive holds none for this age band at ${distance(key)} m.`;
}

/** "Age and the champions": the archer's scores by age against the medallists of their own age band, said in words.
 *  A band with no medallists says so and shows no chart: it is never filled from another band. */
export function AgeChampions({ name, eventKey, age, champions }: {
  name: string; eventKey: string; age: Curve; champions: ChampionsDoc[string];
}) {
  const surname = name.split(" ").slice(-1)[0];
  const set: ChampionBand | undefined = age.band ? champions.bands?.[age.band] : undefined;

  if (!age.band || !set) {
    return (
      <p className="empty" role="status">
        No champions are set beside {surname}: their age band is not on record for this event, so there is no set of medallists to compare
        with.
      </p>
    );
  }
  if (set.medallists.length === 0) {
    return (
      <div className="empty-band" role="status">
        <p><b>No {set.label} ({set.band}) champions to compare with at {distance(eventKey)} m.</b></p>
        <p className="sub">
          {surname} is in the {set.label} ({set.band}) age band. {emptyReason(eventKey, set.band)} No curve is drawn, and the senior or junior
          champions are not used in its place.
        </p>
      </div>
    );
  }
  const { medallists, rounds, ages } = set.coverage;
  const borrowed = age.fallback_from !== undefined;
  return (
    <>
      {borrowed && (
        <p className="band-note" role="note">
          <b>{surname} is {age.fallback_from_label} ({age.fallback_from}), and these are not {age.fallback_from_label} champions.</b>{" "}
          {emptyReason(eventKey, age.fallback_from as string)} {surname} is set against the {set.label} ({set.band}) champions instead.
        </p>
      )}
      <p className="sub">
        {borrowed
          ? `Champions shown: the ${set.label} (${set.band}) medallists of `
          : `${surname} is in the ${set.label} (${set.band}) age band, so the champions shown are the ${set.label} (${set.band}) medallists of `}
        {set.source} · {medallists} medallist{medallists === 1 ? "" : "s"}, {rounds} rounds
        {ages ? `, ages ${ages[0].toFixed(1)}–${ages[1].toFixed(1)}` : ""} · qualification score by age, averaged per year of age ·
        faint dots are {surname}'s single rounds · click a medallist to hide or show them
      </p>
      <AgeCurve name={name} curve={age.curve} points={age.points} champions={set} />
    </>
  );
}
