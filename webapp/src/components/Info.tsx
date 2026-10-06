import { Link } from "react-router";
import { methodHref, methodTitle, type MethodId } from "../lib/method";

/** The (i) beside a number or chart: opens How we measure at the part that explains it.
 *  Drawn, not typed: a letter "i" sits off-centre in its circle in one font or another. */
export function Info({ id }: { id: MethodId }) {
  const title = methodTitle(id);
  return (
    <Link className="info" to={methodHref(id)} aria-label={`How we measure: ${title}`} title={`How we measure: ${title}`}>
      <svg viewBox="0 0 16 16" width="15" height="15" aria-hidden="true" focusable="false">
        <circle cx="8" cy="8" r="7.25" fill="none" stroke="currentColor" strokeWidth="1.3" />
        <circle cx="8" cy="4.9" r="1.05" fill="currentColor" />
        <rect x="7.1" y="6.9" width="1.8" height="5.1" rx="0.9" fill="currentColor" />
      </svg>
    </Link>
  );
}
