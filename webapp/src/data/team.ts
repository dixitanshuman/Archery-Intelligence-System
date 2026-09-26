/** The people behind the site and the VBF archery team, top of the hierarchy first.
 *  A portrait is webapp/public/team/<slug>.jpg (kept out of git); until it is there the card
 *  shows initials. A favourite archer with an AAI id links to their page. */
export interface FavouriteArcher { name: string; id?: string }
export interface Person { name: string; role: string; favourites?: FavouriteArcher[] }
export interface Tier { label: string; people: Person[] }

export const CREATORS: Person[] = [
  { name: "Anshuman Dixit", role: "Sports Data Scientist · built this site" },
];

export const TEAM: Tier[] = [
  { label: "Leadership", people: [
    { name: "Eric Hollingsworth", role: "High Performance Director" },
  ] },
  { label: "Management", people: [
    { name: "Arnab Das", role: "Performance Manager" },
    { name: "Sulabh Jain", role: "Procurement Manager" },
  ] },
  { label: "Coaches", people: [
    { name: "Deepak Malik", role: "Coach" },
    { name: "Jong Woo Park", role: "Coach" },
    { name: "Sandeep Kokkula", role: "Coach" },
  ] },
  { label: "Performance support", people: [
    { name: "Mayank Chaurasiya", role: "Sports Manager" },
    { name: "Anshuman Dixit", role: "Sports Data Scientist" },
    { name: "Tamal Chatterjee", role: "Talent Identification Co-ordinator" },
    { name: "Krishna Vala", role: "Sports Nutritionist" },
    { name: "Kalna Shukla", role: "Sports Psychologist" },
    { name: "Nandish Hiremath", role: "Sports Integrative Medicine" },
    { name: "Yash Sutaria", role: "Sports Physiotherapist" },
    { name: "Pranjal Joshi", role: "Sports Physiotherapist" },
    { name: "Giriraj Chaudhary", role: "Sports Masseur" },
    { name: "Roshan Tiwari", role: "Admin Operations" },
  ] },
];

/** "Jong Woo Park" -> "jong-woo-park": the portrait's file name. */
export function slug(name: string): string {
  return name.trim().toLowerCase().normalize("NFKD").replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
}

/** "Jong Woo Park" -> "JP": first and last initials. */
export function initials(name: string): string {
  const words = name.trim().split(/\s+/).filter(Boolean);
  if (words.length === 0) return "";
  const first = words[0][0];
  const last = words.length > 1 ? words[words.length - 1][0] : "";
  return (first + last).toUpperCase();
}
