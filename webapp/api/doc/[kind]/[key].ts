/**
 * /api/doc/<kind>/<key> -- two segments, which is why this is not a catch-all.
 *
 * `api/doc/[...rest].ts` matched only one segment on Vercel, so /api/doc/page/home
 * never reached a function and returned the platform's 404. Two named segments
 * match the shape `server/data.ts` already parses out of the pathname.
 */
import { acceptsEither } from "../../../server/node-web.js";
import handler from "../../../server/routes/doc.js";

export default acceptsEither(handler);
