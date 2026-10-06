# The webapp on Vercel, behind one shared password

**Plan 2a design — 2026-10-05.** Supersedes the hosting and access decisions of
`2026-09-23-vbf-archery-webapp-build-design.md`. Everything that spec says about
the pages, the documents, the rating and the publisher still holds.

## What changed, and why

The operator asked for two things on 2026-10-05: the site on **Vercel**, and a
link that **anyone they share it with can open on their own device**.

That reverses two decisions from 2026-09-23. The host moves from Netlify to
Vercel. Entry stops being an emailed code to an `@vijayibharat.org` address and
becomes **one fixed password, which the operator alone hands out**. Asked whether
the link should instead be fully open, the operator chose the password.

The reason the question was put at all: the archive holds names, dates of birth
and ages for 12,512 archers, Junior and Cadet minors among them. An ungated URL
makes that readable by anyone who comes across it, and cacheable beyond anyone's
reach. The password keeps the archive off the open internet; `noindex` and a
`robots.txt` deny keep it out of search results.

## Decisions

| | |
|---|---|
| Host | **Vercel, Hobby plan**, personal account `dixitanshuman-9541` (`dixit.anshuman@vijayibharat.org`), no teams, 1 concurrent build |
| Deploys | **Git-linked.** Branch `webapp` is pushed to the **private** repo `Anshumanmahan/archery-intelligence-system`; the Vercel project builds it with Root Directory `webapp` |
| Function region | **`sin1` (Singapore)** if Hobby permits region selection, else `iad1`. Settled *before* the site database is created, because the database follows the functions |
| Site database | **A new Neon project `vbf-archery-site`**, PG 18, holding only `webapp.*` and `webapp_auth.*`, in whichever region the line above settles on — `aws-ap-southeast-1` if the functions run in `sin1`, `aws-us-east-2` if they are pinned to `iad1` |
| Who may enter | **One fixed password**, set by the operator, verified server-side, exchanged for the existing 30-day session cookie |
| Indexing | `X-Robots-Tag: noindex, nofollow` and a `robots.txt` that denies everything |
| Email codes | Kept in the tree behind `AUTH_MODE=email`, unused. Going staff-only later is a configuration change, not a rewrite |
| Out of scope | A custom domain; the Plan 2b hardening list; photos; any change to the Singapore archive mirror or Data Singh |

## Why Vercel improves the region story

The 2026-09-23 design put the site's database in **AWS US East (Ohio)** for one
reason only: Netlify's free plan runs functions nowhere else, and a Singapore
database would have cost about 0.2 s per round trip. Choosing a region needed
Netlify Pro.

Vercel takes a `regions` key in `vercel.json`, documented with no plan caveat.
If Hobby honours it, the functions run in Singapore, next to `archery-intelligence`
and close to the staff who use the site — so the US East detour disappears and
the site database is created in `ap-southeast-1` instead. This is the one place
where the move to Vercel makes the architecture better rather than merely
different.

It is **not assumed**. The region is confirmed on a throwaway deployment before
the Neon project exists; if Hobby pins us to `iad1`, the site project is created
in `us-east-2` exactly as originally specified, and this document is corrected.

## What is already built

More of Plan 2 exists than the plan list suggests. Standing and reused:

- `webapp_publisher migrate --site` applies `db/webapp/` to `SITE_DATABASE_URL`,
  **additively only** — it refuses destructive statements, as `database.migrate
  --cloud` does — and records each version with a checksum in
  `webapp.schema_migrations`.
- `db/webapp/0001_webapp.sql`, `0002_webapp_auth.sql` and `grants.sql` define the
  site's schemas and the `webapp_site` role's privileges.
- `netlify/lib/*` is already platform-neutral: all state goes through the
  `AuthStore` / `DocStore` interfaces in `store.ts`, over `pg`. **No Netlify
  Blobs, no Netlify-only service anywhere.**
- Both functions are already Web-standard: `export default async (req: Request):
  Promise<Response>`.
- The session machinery — HMAC-signed cookie, fixed 30-day expiry that activity
  never extends, `createSession` / `findSession` — is independent of how someone
  proved who they are.

Three gaps, and they are this plan's work:

1. **`push`.** The comment at the top of `0001_webapp.sql` promises that "`push`
   copies the latest publish, whole, to the site project". It was never written.
   `publish` writes locally only.
2. **The password gate.** No such mode exists.
3. **The Vercel surface.** Routing, headers, region, local dev.

## The platform surface

`netlify/lib/` moves to `server/` unchanged — the name was always the only
Netlify thing about it. Imports follow; nothing inside changes.

Routing uses **catch-all routes**, `api/auth/[...rest].ts` and
`api/doc/[...rest].ts`, each re-exporting the handler it already has. Not
`vercel.json` rewrites: both handlers branch on `new URL(req.url).pathname`, and
a rewrite would replace the path they read. The `config.path` exports, which were
Netlify's way of declaring routes, go.

The client's address comes from `x-forwarded-for`'s first hop instead of
Netlify's `context.ip`. It is validated with **`net.isIP`**, not the current
`/^[0-9a-fA-F:.]{2,45}$/`, which accepts strings that are not addresses and then
fails the `inet` cast with a 500; IPv6 is bucketed by **/64** so a single host
cannot walk a rate limit by changing its suffix. Both were already on the Plan 2
carry-over list and the move forces them.

`scripts/headers.ts` stays the single source of the CSP. It stops writing
`dist/_headers` and emits the `headers` block of `vercel.json`, with a build-time
assertion that the CSP reached the file — the carry-over list's "pre-deploy check
that `dist/_headers` exists", in the form Vercel needs. The two new headers are
`X-Robots-Tag` and the `robots.txt` deny.

`vercel.json` also carries the single-page fallback, after the API routes, and
`regions`. Node is pinned in `package.json` `engines` and in the project's
settings, closing another carry-over.

Local development becomes `vercel dev`. The guard in `server/testing.ts` keys off
`VERCEL_ENV === "development"` in place of `NETLIFY_DEV`, and **keeps its
behaviour exactly**: `AUTH_MODE=off` still throws anywhere else, so a
misconfigured deploy fails every request loudly instead of serving the archive to
anyone. That guard is the reason an open deployment cannot happen by accident,
and it survives this plan untouched in spirit.

`netlify.toml`, `netlify/`, `netlify-cli` and `@netlify/functions` go. Nothing
was ever deployed there, so nothing is lost; keeping two host configurations in
step would cost more than it could pay back.

## The password gate

A third mode joins the two that exist: `AUTH_MODE` becomes `password`, `email` or
`off`.

**Storage.** `SITE_PASSWORD_HASH` holds a **scrypt** hash with its own random
salt, in `salt:hash` form, via `node:crypto` — no new dependency. Comparison is
`timingSafeEqual`, as `sameHash` already does for codes. The plaintext password
exists in exactly two places: the operator's head, and whatever they tell people.
It is never in git, never in the database, and **never typed into chat** — the
same rule `.env` passwords already follow in this project.

**Setting it.** `node scripts/set-password.mjs` **generates** a password by
default — the operator asked on 2026-10-05 to be able to read it back and to
rotate it by asking, so it is generated rather than dictated, and no password of
theirs is ever spoken in chat. It writes the plaintext to
`webapp/.env.site-password` (git-ignored, added to `.gitignore` by this plan) and
the `salt:hash` to `webapp/.env` as `SITE_PASSWORD_HASH`, printing only the hash.
`--from-file` re-hashes a password the operator typed into that file themselves.

The plaintext lives in exactly one place on disk and **never in a memory file**:
those are plaintext, load into context in later sessions, and reach transcripts.
What memory records is the path and the rotation command, nothing more.

**Rotating it.** The same script with `--rotate`, then the new hash into Vercel.
Every existing session stays valid, because sessions are rows in
`webapp_auth.sessions`, not signatures over the password — so a rotation locks out
nobody who is already in, and the next new device needs the new password. To end
the old sessions too, `--rotate --revoke-sessions` stamps `revoked_at` on all of
them; that one needs the owner connection, since `webapp_site` deliberately holds
no `update` on that table.

**The exchange.** `POST /api/auth/password` takes `{ password }`, checks it, and
on success calls the **existing** `store.createSession` and sets the **existing**
cookie through `signSession` / `setCookieHeader`. So the shared-password path
inherits 30-day sessions, the session chip, `findSession` and per-session revoke
without new code. The session row's `email` column takes the sentinel
`shared@link` — honest about what it is, and it keeps the column's not-null
contract.

**Abuse.** With no address to key on, wrong guesses are counted **per IP**: more
than ten failures in an hour locks that address out for the rest of it.

The obvious home for the count is `webapp_auth.sign_ins`, which already carries
`ip` and `at` — but it cannot be. Its `outcome` column has a **CHECK constraint**
admitting nine values, none of which honestly describes a wrong password, and
`migrate --site` is **additive-only**: `_DESTRUCTIVE` in `database/migrate.py`
refuses `drop constraint` outright, so the constraint cannot be replaced on the
site project without disabling a guard that exists for good reason. Reusing
`wrong_code` for a password would dodge that at the cost of a log that lies.

So migration `0003_password_gate.sql` **creates a table** instead, which is
additive and needs no permission from the old constraint:

```sql
create table webapp_auth.password_attempts (
    attempt_id bigserial   primary key,
    at         timestamptz not null default now(),
    ip         inet
);
create index password_attempts_ip_at on webapp_auth.password_attempts (ip, at desc);
```

Failed attempts land there and are counted from there, with `ip <<= $1::inet` so
one IPv6 host cannot walk the limit by changing its suffix — the /64 is computed
in TypeScript and passed as a network, while the row stores the real address.
Old rows are pruned on the same path that writes them, as `deleteCodesBefore`
already does for codes, since a retention migration would need `delete from` and
meet the same refusal.

**Successful** entry still logs to `sign_ins`, as `signed_in` with email
`shared@link` — an outcome the existing constraint already allows. So entry stays
visible in the log it has always been visible in, and only the failures live in
the new table.

`grants.sql` gains `select, insert, delete on webapp_auth.password_attempts` and
its sequence. `AuthStore` gains two methods, `recentFailedPasswords(network,
since)` and `recordFailedPassword(ip, prune)`; everything else in the interface
is untouched, so `PgAuthStore` and the test double stay in step. A request with no
usable IP is not exempt: it is refused rather than allowed through uncounted.

**The page.** `src/pages/SignIn.tsx` shows one password field in `password` mode
and the email-and-code pair in `email` mode. `/api/auth/session` gains a `mode`
field so the client knows which to render; it currently answers `{email,
expires_at}`, or `{testing: true}` when sign-in is off, and `useSession` reads
both already.

## The site database

A new Neon project, `vbf-archery-site`, in the region the functions turned out to
run in. A separate project rather than two more schemas inside
`archery-intelligence`, for two reasons that both still hold now the link travels
past staff: Neon's free-plan limits are **per project**, so the site's compute
cannot eat the archive's; and the site's credentials then cannot reach the
archive at all.

The `webapp_site` role is created **by SQL, not in the Neon console** — the
console grants it `neon_superuser`, which would hand the site's own connection
far more than it needs. `migrate.grant()` is changed to **refuse a role that
carries elevated memberships**, so the wrong role cannot be granted quietly; its
present error message, which tells the operator to create the role in the
console, is wrong and is corrected.

The owner connection string goes into `SITE_DATABASE_URL` in `.env`. The site's
own, narrower string goes into Vercel as `DATABASE_URL`. Neither is ever pasted
into chat.

## The publisher's push

`python -m webapp_publisher push` copies the newest local publish to the site
project, whole: the `publish_runs` row and every `documents` row for it, in one
transaction, so the site never serves a half-written set. It is a copy, not a
rebuild — the numbers on the site are the ones that were checked locally.

`push --dry-run` reports what would move and how much. The daily 05:30 task gains
the push after its publish; without it the live site's ages freeze while local
ones stay current, which is precisely what that task was created to prevent.

## Testing

The existing `vitest` suite must stay green, and gains:

- the password path: right password, wrong password, lockout, and that a session
  minted by password is indistinguishable downstream from one minted by code;
- `net.isIP` extraction from `x-forwarded-for`, including the /64 bucketing and a
  spoofed multi-hop header;
- that `vercel.json`'s CSP equals `scripts/headers.ts`'s, so the two cannot drift;
- that `AUTH_MODE=off` still throws outside development.

Python side: `push` round-trips a publish into a scratch database and compares
document counts and bytes against the source run.

Verification before the link is shared: sign in with the password on a device
that has never seen the site, confirm a wrong password is refused and rate
limited, confirm `/api/doc/*` returns 401 without the cookie, and confirm the
response carries the CSP and `noindex`.

## Risks accepted

**Vercel Hobby is licensed for non-commercial personal use.** This site carries
the foundation's name, and Netlify Free — which permits commercial use — was
chosen partly for that. The operator was told and chose Vercel. If Vercel ever
objects, the fix is Pro, or a return to Netlify: because `server/` is
platform-neutral and the gate is ours, that return is a routing-and-headers
change, not a rebuild.

**One secret for everyone.** There is no record of *who* opened the site, and no
way to revoke one person without changing the password for all. The email-code
design had per-person revoke; this trades it for shareability, which is what was
asked for. `sign_ins` still logs every attempt, so entry is auditable in
aggregate even though it is not attributable.

**A password travels.** Shared links and shared passwords leak by being
forwarded. Rotation is cheap by design — one script run and one environment
variable — so rotating it periodically, and after any staff change, is the
mitigation.

## Deferred to Plan 2b

From the carry-over list, nothing here blocks a working shared link: the Gmail
daily and hourly send caps (the email path is unused in `password` mode), a
`sign_ins` retention job, refusing raw addresses over ~320 characters,
`useSession` treating a 500 as signed out, `default=str` on Decimal, the TS
`FILTERS` test, the "Mixed" gender label, `withRetry`'s missing timeout, weak
ETags, `doc::text` double encoding, the session chip on phones, and the
site-wide accessibility pass. The match-row size win (about 55% of document
bytes) also waits, since 10.8 MB sits well inside Neon's free 0.5 GB.
