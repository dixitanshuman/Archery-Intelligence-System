/**
 * /api/auth/session, /api/auth/password, /api/auth/request-code, /api/auth/verify.
 *
 * One segment, named rather than a catch-all: the first deploy showed `[...rest]`
 * matching exactly one segment here, so it bought nothing and hid the real shape.
 * The handler reads the full pathname itself and branches on it.
 */
import { acceptsEither } from "../../server/node-web.js";
import handler from "../../server/routes/auth.js";

export default acceptsEither(handler);
