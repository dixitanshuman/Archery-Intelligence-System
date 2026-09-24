import { SearchBox } from "../components/SearchBox";

export function Home() {
  return (
    <section className="home">
      <h1>Find an archer</h1>
      <p>Every Indian archer with a result on record, national and international: their rating, their numbers and every competition.</p>
      <SearchBox big />
    </section>
  );
}
