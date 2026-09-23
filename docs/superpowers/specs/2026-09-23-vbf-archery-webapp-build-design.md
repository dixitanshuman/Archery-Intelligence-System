# VBF Archery: how the staff webapp is built and hosted

**Status:** design approved section by section on 2026-09-23. This document is
waiting for review.
**Part 2 of 3.** Part 1, [what the site shows](2026-09-23-vbf-archery-webapp-design.md),
decides the pages, rating, analytics, data rules, access rules and themes. This
part decides how they are built, where they run, and how the operator keeps them
current. Part 3 is the implementation plan.

## Decisions (2026-09-23, operator)

| Decision | Choice |
| --- | --- |
| Host | **Netlify**, Free plan, in the existing team "dixit-anshuman's team" (created 2026-09-23, no sites yet) |
| Data path | **Python publishes finished page data to Postgres. Data Singh mirrors it to Neon, and Netlify functions read it** |
| Code sender | **The operator's own account**, `dixit.anshuman@vijayibharat.org`, through the Gmail API with send-only scope |
| Session | **30 days from sign-in, fixed**, changed from the 8 hours in Part 1. No sign-out button |
| Revocation | **Per person**: the operator ends one person's sessions and blocks the address with one command |

## Platform facts (checked 2026-09-23)

**Netlify**

- Functions run JavaScript/TypeScript natively, plus Go and Rust. **Python is
  not supported** ([functions overview](https://docs.netlify.com/build/functions/overview/)).
  That is the reason every number is computed on the operator's machine.
- The Free plan allows commercial use. It includes 300 credits a month as a
  hard cap: roughly 15 GB of bandwidth, roughly 20 production deploys at 15
  credits each, and function compute at 10 credits per GB-hour with a 10-second
  timeout. Edge functions have a separate allowance of 1,000,000 invocations
  ([pricing](https://www.netlify.com/pricing/),
  [credits](https://docs.netlify.com/manage/accounts-and-billing/billing/billing-for-credit-based-plans/how-credits-work/)).

**Neon**, project `archery-intelligence` (`autumn-frost-60560217`), database
`archery_analysis`, PG 18, Singapore, plan `free_v3`:

| Limit | Free plan | Now |
| --- | --- | --- |
| Storage | 0.5 GB per project | **172 MB**, of which `wa_match_arrows` is 118 MB |
| Compute | 100 CU-hours a month | Fixed at 0.25 CU, so about 400 awake-hours a month |
| Egress | 5 GB a month | small |
| Scale to zero | after 5 minutes idle, cannot be disabled | adds about a second to the first request after an idle spell |
| Restore history | 6 hours | |

Running out of compute or egress **suspends the project until the next month**:
connections drop and the site cannot read data or sign anyone in. Running out
of storage blocks writes but keeps reads working
([free plan limits](https://neon.com/faqs/free-plan-limits-and-quotas)).

## Architecture

```
YOUR MACHINE                                                   CLOUD
National Hero / International Superstar
      │
local Postgres ──► Analyzer ──► webapp publisher ──► webapp.* (local)
                                                           │ Data Singh
                                                           ▼
                                       Neon: public.*   webapp.*   webapp_auth.*
                                                           ▲ read       ▲ read/write
                                     Netlify function `data` │  `auth`  │
                                                           │            │── Gmail API (send only)
                                          React app on Netlify's CDN ◄──┘
```

**Rules the layout enforces:**

1. **Every number is computed in Python, once per publish**, by the same code
   that produces the performance workbooks. The site only displays numbers and
   chooses which pre-computed ones to show.
2. **The website's database role reads `webapp.*` and writes `webapp_auth.*`,
   and nothing else.** A bug in the site cannot touch a result.
3. **A data update is never a deploy.** Deploys are for code only.

## Repository layout

```
webapp_publisher/          Python package, like rita_reporter/ and analyzer/
  __main__.py              python -m webapp_publisher [--status | --dry-run]
                           python -m webapp_publisher sessions | revoke <email> | unblock <email>
  runner.py                builds every document, applies the guards, writes one transaction
  filters.py               the 14 filter values and their mapping
  names.py                 display-name tidying
  documents/               archer, leaderboard, analytics/*, competition, world, states, pages
  sessions.py              revoke / unblock / list, run against Neon
db/migrations/
  0025_webapp.sql          schema webapp: publish_runs, documents
  0026_webapp_auth.sql     schema webapp_auth: login_codes, sessions, blocked, sign_ins
webapp/                    Node project (React + Vite + TypeScript)
  netlify.toml             build, functions, security headers
  netlify/functions/       auth.mts, data.mts
  netlify/lib/             session, db, mail, address check
  src/                     the app: routes, components, charts, theme
  tests/                   Vitest
tests/test_webapp_publisher.py
```

## The publisher

`python -m webapp_publisher` reads local Postgres and reuses, unchanged:

- `analysis/scoring.py` for Potential, Average, Form and Final Points;
- `archery_intel/analytics/metrics.py` for level, form, trend, consistency and
  match play;
- `archery_intel/analytics/talent.py` for the talent index;
- the benchmark tables for anchors and reference lines;
- `rita_reporter.selection.vbf_roster` for the squad.

It runs as a new **Analyzer stage, "publish webapp"**, after the database refresh
and before the cloud mirror, and also on its own. `--dry-run` builds everything,
applies the guards and reports sizes without writing. `--status` shows the last
publish, its counts and as-of dates, **whether Neon holds the same publish as
local**, and Neon's size against its 512 MB limit.

### Schema `webapp` (migration 0025, additive)

```sql
create schema webapp;

create table webapp.publish_runs (
  run_id          bigserial primary key,
  started_at      timestamptz not null default now(),
  finished_at     timestamptz,
  national_as_of  timestamptz,   -- max(source_documents.extracted_at), never loaded_at
  world_as_of     date,          -- newest world competition in the archive
  documents       integer,
  bytes           bigint,
  notes           jsonb          -- counts per kind, guard results
);

create table webapp.documents (
  kind    text   not null,
  key     text   not null,
  filter  text   not null default 'all',
  doc     jsonb  not null,
  run_id  bigint not null references webapp.publish_runs,
  primary key (kind, key, filter)
);
```

**A single documents table is deliberate.** Data Singh copies one table in one
step, so the live site sees either the old publish or the new one, never a mix.
The API also has a single query shape. Both tables are far below Data Singh's
100,000-row checksum limit, so every change is detected.

### Document kinds

| Kind | Key | Filter | Contents |
| --- | --- | --- | --- |
| `archer` | AAI id (including `PROV-`) | `all` | Header, rating with P/A/F, talent index, pathway series, every result and match as rows tagged with their filter values, opponent records for Compare, and **the headline numbers for every filter value where the archer has results**, all in one document so switching the filter needs no fetch |
| `leaderboard` | category (`RM70`, `RW70`, `RM60`, `RW60`, `CM50`, `CW50`) | each value | Every row with every column. Sorting and the age and state filters are applied in the browser, which only chooses rows |
| `analytics` | `<chart>:<category>` | each value the chart accepts | Ready-to-draw data and its counts |
| `competition` | competition id | `all` | Events, qualification tables, brackets, podiums, round robins and trial standings |
| `world_event` | world competition id | `all` | India at that event |
| `state` | state association | `all` | The state page |
| `talent` | category | `all` | The Talent ID list |
| `page` | `home`, `method`, `squad`, `world`, `states`, `search` | `all` | Single pages and the search index |

About 3,600 rows. **Estimated at 20–60 MB**, to be measured by `--dry-run`
during the build.

### The filter

Single-select, 14 values:

| Value | Includes |
| --- | --- |
| `all` | everything |
| `national` | every national type |
| `nrt` | NRT |
| `trial` | Selection Trial |
| `nationals` | National Championship |
| `final_nrt` | Final NRT, Final Women NRT |
| `khelo` | Khelo India Games |
| `national_games` | National Games |
| `international` | every world level |
| `olympics` | Olympic Games |
| `world_ch` | World Championships (senior and youth) |
| `world_cup` | World Cup |
| `continental` | Continental Championships, Multisport Continental Event |
| `other_intl` | International Event Circuits, Other International Event, Multisport World Event |

**The browser never computes a statistic.** It chooses a pre-computed block, or
hides chart points outside the filter. Charts comparing national with world
apply the filter to the national side only, and each chart document lists the
values it accepts, so the others are greyed out.

### Guards: the publisher refuses to write when

- the number of archer documents falls by more than 2% against the last publish;
- any archer's Final Points differs from the performance pipeline's for the
  same archer and window;
- a document fails its shape check;
- the total size would take Neon past 80% of 512 MB.

A refusal writes nothing and exits non-zero, which stops the Analyzer chain
before the cloud mirror. Writing is one transaction: delete the old documents,
insert the new ones, record the run.

### Display names

Title case, with runs of spaces collapsed: "BOMMADEVARA DHIRAJ" becomes
"Bommadevara Dhiraj", and "OJAS  PRAVIN DEOTALE" becomes "Ojas Pravin Deotale".
Only the document carries the tidied name. The archive's spelling does not
change.

## The API

Netlify Functions (v2, TypeScript). There are two functions, so there are few
cold starts. Neon is reached through `@neondatabase/serverless` over HTTP, which
has no pool to exhaust. A connection error from a waking compute is retried
once.

### `data`: `GET /api/doc/:kind/:key?filter=`

One query both checks the session and fetches the document:

```sql
select exists (select 1 from webapp_auth.sessions s
               where s.session_id = $4 and s.revoked_at is null
                 and s.expires_at > now())                         as ok,
       (select json_build_object('doc', d.doc, 'run', d.run_id)
          from webapp.documents d
         where d.kind = $1 and d.key = $2 and d.filter = $3)       as hit
```

- Not `ok` → **401**. `ok` but no `hit` → **404**. Only the kinds listed above
  are accepted; anything else is **400**.
- The response carries `Cache-Control: private, max-age=300` and
  `ETag: "<run_id>"`, and `If-None-Match` returns **304**.

### `auth`

| Route | Does |
| --- | --- |
| `POST /api/auth/request-code` | Address check → block check → rate limit → code → mail |
| `POST /api/auth/verify` | Attempt count → comparison → session and cookie |
| `GET /api/auth/session` | `{email, expires_at}` for the top bar, or 401 |

There is no sign-out route.

## Sign-in

**Address check.** Trim, lowercase, then require exactly one `@` with the domain
exactly `vijayibharat.org`. Refused addresses get "Only @vijayibharat.org
addresses can sign in." `name+tag@vijayibharat.org` is accepted, because it is
the same mailbox.

**Requesting a code.** This runs in one transaction under an advisory lock on
the address, so two simultaneous requests cannot both slip past the limits.
Because it branches on what it reads, it uses the driver's WebSocket client,
which supports interactive transactions, rather than the one-shot HTTP query.

1. A blocked address is refused.
2. A code sent less than 60 seconds ago, or 5 codes in the last hour, gives
   **429** with the wait time.
3. The code is 6 digits from `crypto.randomInt`. The stored value is
   `HMAC-SHA256(CODE_SECRET, email + ":" + code)`, it expires in 10 minutes,
   and any earlier unused code for the address is voided.
4. The code is mailed through the Gmail REST API: the refresh token is swapped
   for an access token, cached until it expires, then
   `users/me/messages/send` is called. No Google library is used. The subject
   is "VBF Archery sign-in code: 123456", and the body gives the code, its
   10-minute life, and "if you didn't ask for this, ignore it".
5. If sending fails, the code is voided and the response is **502**.
6. Codes older than 7 days are deleted along the way.

**Verifying.**

1. The newest unused, unexpired code for the address has its attempt counter
   raised **before** the comparison, in one `update … returning`.
2. More than 5 attempts voids the code.
3. The hash is compared in constant time.
4. On success the code is marked used, a session row is created, and the site
   sets:

   ```
   vbf_session=<session_id>.<expires_unix>.<HMAC-SHA256(SESSION_SECRET, id.expires)>
   HttpOnly; Secure; SameSite=Lax; Path=/; Max-Age=2592000
   ```

5. Messages distinguish a wrong code (with tries left), an expired code, and a
   locked code.

**Every outcome is logged** to `sign_ins`: `code_sent`, `signed_in`,
`wrong_code`, `expired`, `locked`, `refused_domain`, `blocked`, `rate_limited`,
`send_failed`. Codes and cookie values are never logged anywhere.

### Schema `webapp_auth` (migration 0026, additive)

```sql
create schema webapp_auth;

create table webapp_auth.login_codes (
  code_id    bigserial primary key,
  email      text        not null,
  code_hash  text        not null,
  created_at timestamptz not null default now(),
  expires_at timestamptz not null,
  attempts   smallint    not null default 0,
  used_at    timestamptz,
  voided_at  timestamptz,
  ip         inet
);
create index on webapp_auth.login_codes (email, created_at desc);

create table webapp_auth.sessions (
  session_id uuid        primary key default gen_random_uuid(),
  email      text        not null,
  created_at timestamptz not null default now(),
  expires_at timestamptz not null,
  revoked_at timestamptz
);
create index on webapp_auth.sessions (email);

create table webapp_auth.blocked (
  email      text        primary key,
  blocked_at timestamptz not null default now(),
  reason     text
);

create table webapp_auth.sign_ins (
  sign_in_id bigserial   primary key,
  email      text        not null,
  at         timestamptz not null default now(),
  outcome    text        not null check (outcome in ('code_sent','signed_in','wrong_code',
               'expired','locked','refused_domain','blocked','rate_limited','send_failed')),
  ip         inet,
  user_agent text
);
```

### Revocation

Run from the operator's machine against Neon with the owner role:

- `revoke <email> [--reason]` stamps `revoked_at` on every active session for
  the address and adds it to `blocked`;
- `unblock <email>` removes it from `blocked`;
- `sessions` lists who is signed in and until when.

Changing `SESSION_SECRET` and redeploying ends every session at once, as a last
resort.

### Database role `webapp_site`

- **On Neon,** it is created in the Neon console, which shows its password
  once. The operator pastes that password into Netlify and never into chat.
- **Grants:** usage on `webapp` and `webapp_auth`; select on
  `webapp.documents` and `webapp.publish_runs`; select, insert, update and
  delete on `login_codes`; **select and insert only** on `sessions`, so the
  site can never un-revoke; insert on `sign_ins`; select on `blocked`; usage on
  the sequences. **No privilege on `public`.** `revoked_at` and `blocked` are
  written only by the owner role.
- **Locally,** the same role is created with a password read from `.env`
  (`WEBAPP_SITE_PASSWORD`), so `netlify dev` runs with the production
  privileges.

### Netlify environment variables (marked secret)

`DATABASE_URL` (the `webapp_site` role, pooled host) · `SESSION_SECRET` ·
`CODE_SECRET` · `GMAIL_CLIENT_ID` · `GMAIL_CLIENT_SECRET` ·
`GMAIL_REFRESH_TOKEN` · `GMAIL_SENDER`.

`MAIL_MODE=console` prints the code to the terminal instead of sending it. It is
honoured **only when Netlify's `CONTEXT` is `dev`**; the production function
refuses to start with it.

### Gmail

The client is the existing OAuth client (`credentials/google_client_secret.json`,
shared with Drive). The operator authorises Gmail once through
`integrations/gmail.py`, with the scope `gmail.send` only.

**Prerequisite:** the Google Cloud OAuth consent screen must be **Internal**
(possible because vijayibharat.org is a Workspace domain) or published. An
External app in Testing mode has its refresh tokens expire after 7 days, which
would stop sign-in every week. This is checked before the first deploy.

Codes are sent as the operator, so bounces from a mistyped address land in the
operator's inbox.

## Front end

**Stack.** React + Vite + TypeScript, with React Router. The runtime
dependencies beyond React are `d3-scale` and `d3-shape`, for chart arithmetic
only. There is no chart library, so both themes match the mockups exactly.

**Routes.** Filters, categories and sorting live in the URL, so a shared link
opens exactly what was seen.

| Route | Page |
| --- | --- |
| `/signin` | Email step, then code step (`autocomplete="one-time-code"`) |
| `/` | Home |
| `/archer/:aai?cat=&filter=` | Archer |
| `/leaderboards/:category?filter=&age=&state=&sort=` | Leaderboards |
| `/competitions`, `/competitions/:id/:event` | Competitions |
| `/world`, `/world/event/:id` | India vs the World |
| `/states`, `/states/:name` | States |
| `/compare?a=&b=` | Compare |
| `/analytics/:chart?cat=&filter=` | Analytics |
| `/talent/:category`, `/squad`, `/method` | Talent ID, Squad, Method |

**Data loading.**

- `useDoc(kind, key, filter)` fetches a document once and keeps it for the
  visit.
- **Any 401 goes to `/signin`, then back to the page.**
- The search index loads once after sign-in and drives type-ahead search.
- Each route is its own code-split bundle.

**Themes.**

- `html[data-theme="night" | "light"]` switches one set of design tokens taken
  from the mockups ([2026-09-23-vbf-archery-webapp-mockups.html](2026-09-23-vbf-archery-webapp-mockups.html)): night is
  A · Night Range, light is B · Broadcast.
- The default follows the device, and the switch is remembered in
  `localStorage` inside try/catch.
- **The fonts are served by the site itself** through `@fontsource` (Barlow
  Condensed, Inter, Saira Condensed, Titillium Web), with no request to Google.

**Components.**

- App bar: navigation, search, theme switch, "Session ends 23 Oct".
- Filter bar with its greyed-out states.
- Stat tile: value, count, and "—" with the reason.
- Leaderboard table, qualification table, bracket view.
- About 17 SVG charts. Each has tooltips on hover and on keyboard focus, and
  states its counts.
- **India and World use one colour pair throughout.** It is checked for
  contrast in both themes against the dataviz skill during the build.

**Phones and accessibility.**

- The hero stacks, and wide tables scroll inside their own box with no
  horizontal page scroll.
- Keyboard navigation, visible focus, AA contrast in both themes, and reduced
  motion when requested.

**Security headers** (`netlify.toml`):

- `Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'`
- `X-Content-Type-Options: nosniff`
- `Referrer-Policy: strict-origin-when-cross-origin`
- a restrictive `Permissions-Policy`

The static app contains no data and is served without a session. Everything
with a number in it sits behind `/api/doc`.

## Changes to existing tools

| Tool | Change |
| --- | --- |
| Analyzer | A new stage, "publish webapp", between the database refresh and the cloud mirror. A refusal stops the chain |
| Data Singh | Mirrors `webapp.publish_runs` then `webapp.documents`, parents first. **Never reads or writes `webapp_auth`** |
| `migrate_to_cloud.py` | Leaves `webapp_auth` out of both the dump and the restore. The documented cloud rebuild drops `public` and `webapp` only, so sign-ins and the log survive |
| `database.migrate --cloud` | Applies 0025 and 0026 to Neon. Both are additive |

## Testing

**Python (pytest).** These pin judgements rather than arithmetic:

- Final Points equals the performance pipeline's (Bommadevara Dhiraj, Recurve
  Men: 87.7);
- the minimums: provisional below 3 competitions, and "—" for win % below 6
  matches, for trend below 6 rounds over 12 months, and for consistency below
  4 rounds;
- the exclusions: scores under 400, single-distance rounds, byes and walkovers,
  and shoot-off arrows;
- each filter block against a direct calculation over the same results;
- the Seed-to-finish rules: trials and Final NRTs excluded, NRTs in their own
  row;
- chart cells below the minimum count are empty;
- each guard refuses what it should;
- name tidying.

**TypeScript (Vitest):**

- the address check, including case, spaces, `vijayibharat.org.evil.com`,
  `notvijayibharat.org`, two `@`, and plus-addressing;
- code hashing, expiry, the fifth-attempt lock, both rate limits, blocked
  addresses;
- cookie signing, tampering and expiry, and revoked sessions;
- the data function: 401, 404, 400 on an unknown kind, ETag and 304;
- `MAIL_MODE=console` refused outside `dev`.

**Before every production deploy:**

- `netlify dev` against local Postgres in console mail mode;
- click through Home, an archer, a leaderboard, a competition, two analytics
  charts and Method, in both themes and at phone width, with screenshots kept
  as proof.

## Deployment

- **Site:** `vbf-archery` in the Free team, served at `vbf-archery.netlify.app`.
  A custom domain (e.g. `archery.vijayibharat.org`) is optional, later, and
  needs a DNS record.
- **Deploys:** the Netlify CLI from the operator's machine, with no Git-linked
  auto-deploy, because each production deploy costs 15 of 300 monthly credits.
  `netlify deploy` gives a preview, and `netlify deploy --prod` releases.
- **One-time setup, done by the operator with a walkthrough. No secret passes
  through chat.**
  1. Apply 0025 and 0026, locally and to Neon.
  2. Create `webapp_site` in the Neon console and put its URL into Netlify.
  3. Confirm the Google consent screen is Internal, then authorise Gmail once.
  4. Generate `SESSION_SECRET` and `CODE_SECRET`, and enter every variable in
     the Netlify UI.
  5. First publish, first mirror, first deploy.

## Running it

- **After an ingest:** `python -m analyzer`, which runs the existing stages,
  then publish webapp, then the cloud mirror. The site shows the new data
  within minutes (a 5-minute browser cache plus the ETag), with no deploy.
- **Status:** `python -m webapp_publisher --status`.
- **Access:** `python -m webapp_publisher sessions | revoke <email> | unblock <email>`.

**Budgets.**

| | Limit | Expected use |
| --- | --- | --- |
| Neon storage | 512 MB | 172 MB now plus 20–60 MB of documents, about 200–230 MB. `wa_match_arrows` (118 MB) is not needed by the site and could leave the mirror if room is ever needed |
| Neon compute | 100 CU-hours ≈ 400 awake-hours at 0.25 CU | Every burst of use keeps the compute awake 5 minutes past the last request. Working-hours staff use fits comfortably; round-the-clock traffic would not. **Keep the compute fixed at 0.25 CU**, because raising the maximum burns the allowance faster |
| Neon egress | 5 GB | A page document is tens of kilobytes, so tens of thousands of page views |
| Netlify bandwidth | about 15 GB | Thousands of visits |
| Netlify deploys | about 20 a month | Code releases only |

Exhausting Neon's compute or egress suspends the site's data and sign-in until
the next month. That is the failure to watch for, on the Neon console's usage
page.

## Documentation

A webapp section in `README.md`, and an entry in `HANDOFF.md` covering the
commands, the setup and the budgets.

## Out of scope

Anything that writes results. Per-page analytics or telemetry. A custom domain.
CI. Git-linked deploys. Languages other than English. A mobile app.

## Risks

| Risk | Handling |
| --- | --- |
| Gmail refresh token expires weekly | Consent screen Internal or published. Checked before the first deploy |
| Neon compute allowance exhausted | Fixed 0.25 CU; working-hours usage; watch the usage page |
| Deploy budget | CLI deploys, previews for checking, releases batched |
| A bad publish reaches the site | The guards refuse it before the mirror; the previous documents stay live |
| A re-extract renumbers archive ids | Documents are keyed by AAI id and category, not surrogate ids, and a publish replaces them wholesale |
