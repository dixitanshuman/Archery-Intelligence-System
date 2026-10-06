/** The VBF archery team, top of the hierarchy first.
 *  A portrait is webapp/public/team/<slug>.jpg (kept out of git); until it is there the card
 *  shows an archery avatar drawn from their role. A favourite archer with an AAI id links to their page. */
export interface FavouriteArcher { name: string; id?: string }
/** `builder` marks the person who built this site, whose card carries a highlight. */
export interface Person { name: string; role: string; favourites?: FavouriteArcher[]; builder?: boolean }
export interface Tier { label: string; people: Person[] }

export const TEAM: Tier[] = [
  { label: "Leadership", people: [
    { name: "Eric Hollingsworth", role: "High Performance Director" },
  ] },
  { label: "Management", people: [
    { name: "Arnab Das", role: "Performance Manager" },
    { name: "Sulabh Jain", role: "Procurement Manager" },
  ] },
  { label: "Coaches", people: [
    { name: "Deepak Malik", role: "Coach", favourites: [{ name: "Kim Woojin" }] },
    { name: "Jong Woo Park", role: "Coach" },
    { name: "Sandeep Kokkula", role: "Coach", favourites: [{ name: "Dhiraj Bommadevara", id: "AAI-2416" }] },
  ] },
  { label: "Performance staff", people: [
    { name: "Mayank Chaurasiya", role: "Sports Manager", favourites: [{ name: "Dhiraj Bommadevara", id: "AAI-2416" }] },
    { name: "Anshuman Dixit", role: "Sports Data Scientist", favourites: [{ name: "Mete Gazoz" }], builder: true },
    { name: "Tamal Chatterjee", role: "Talent Identification Co-ordinator", favourites: [{ name: "Dhiraj Bommadevara", id: "AAI-2416" }] },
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

