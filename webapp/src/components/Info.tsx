import { Link } from "react-router";
import { methodHref, methodTitle, type MethodId } from "../lib/method";

/** The (i) beside a number or chart: opens How we measure at the part that explains it. */
export function Info({ id }: { id: MethodId }) {
  const title = methodTitle(id);
  return (
    <Link className="info" to={methodHref(id)} aria-label={`How we measure: ${title}`} title={`How we measure: ${title}`}>
      i
    </Link>
  );
}
