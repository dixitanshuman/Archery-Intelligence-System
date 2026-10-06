import { Link } from "react-router";

export function NotFound() {
  return (
    <div className="problem">
      <h2>Not found</h2>
      <p>There's nothing at this address. The archer may have no result on record.</p>
      <Link to="/">Back to search</Link>
    </div>
  );
}
