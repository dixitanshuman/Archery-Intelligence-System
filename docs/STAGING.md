# Testing URL and "go live" for BullsAi

Every change is seen on a **testing URL** first. Nothing reaches BullsAi until someone
says **go live**. This covers both halves of the site: the **code** (the webapp on
Vercel) and the **data** (the documents the publisher copies into Neon).

```
                code                                   data
  change ──► staging branch                 python -m webapp_publisher
               │  Vercel preview build                │
               ▼                                       ▼
        TESTING URL  ◄──── reads ──── Neon branch "staging"   (push --to staging)
               │
           "go live"
               │
               ▼
  main branch (fast-forward) ──► Vercel production ──► BULLSAI ◄── reads ── Neon "main"  (push)
```

| | Testing | Live (BullsAi) |
| --- | --- | --- |
| Git branch | `staging` | `main` |
| Vercel environment | Preview (branch `staging`) | Production |
| Neon branch (project `vbf-archery-site`) | `staging` | `main` |
| Publisher target | `push --to staging` | `push` |
| Env var in `.env` | `STAGING_SITE_DATABASE_URL` | `SITE_DATABASE_URL` |

## Day to day

**Make a change.** Commit it to `staging` (or merge a PR into `staging`). Vercel builds
it in about a minute at the testing URL, and the *Site checks* workflow runs the webapp
tests and build on the same commit.

**Change the data.** On the Windows machine:

```bat
python -m webapp_publisher                 :: build and check every document locally
python -m webapp_publisher push --to staging
```

Look at the testing URL. Repeat until it is right.

**Go live.**

1. Code: GitHub → *Actions* → *Go live* → *Run workflow*, type `go live`. It re-runs the
   checks, then fast-forwards `main` to exactly the `staging` commit you looked at and
   tags it `live-YYYYMMDD-HHMM`. Vercel deploys `main` to BullsAi.
2. Data (only if the data changed): `python -m webapp_publisher push`. It copies the same
   local publish you pushed to staging, in one transaction.

Or just tell Claude "go live" in the project and it runs step 1 for you, and asks before
step 2.

The 05:30 daily publish (`scripts/daily_publish.cmd`) still pushes to live, because it
only rolls ages and windows forward. It now also refreshes staging, so the testing site
never shows stale ages.

## Joining dates

The Squad and archer pages mark the day each member joined VBF. Those dates are personal, so they are not in
this repository or the archive: they sit in the site database as the document `page / vbf-joined`, shaped
`{"joined": {"<AAI id>": "YYYY-MM-DD"}}`. A push leaves that document alone (`KEPT` in `webapp_publisher/push.py`).
When someone joins, edit it in the Neon console, on staging first. The pages work without it and show no marker.

## Documents held back from live

A new document can be on the testing site while the live site waits for its go-live. `HELD` in
`webapp_publisher/push.py` names those documents: `push --to staging` sends them, `push` leaves them out. Remove the
name from `HELD` as part of the go-live, then push the data.

## Rolling back

* Code: in Vercel, *Deployments* → the previous production deployment → *Promote*.
  This is instant. Then point `main` back to the previous `live-*` tag so the next go-live
  starts from the right place.
* Data: re-run `python -m webapp_publisher push` from the last good local publish, or
  restore the Neon `main` branch to a point in time (6-hour history on this plan).

## Guard rails

* Go live is a fast-forward only. If `main` has commits `staging` lacks, it stops and
  says so instead of overwriting them.
* `push --to staging` refuses to run if `STAGING_SITE_DATABASE_URL` equals
  `SITE_DATABASE_URL`, so a staging push can never change the live site.
* An unset `STAGING_SITE_DATABASE_URL` is an error, never a silent fallback to live.
* `AUTH_MODE` defaults to `email` when missing, so a Preview deployment without its
  variables locks people out rather than opening the archive. That is the failure seen
  before with preview login; the setup below sets every variable on Preview.

## One-time setup

### Neon

In project `vbf-archery-site`, create a branch `staging` from `main`. Copy its owner
connection string into `.env` as `STAGING_SITE_DATABASE_URL`, and its `webapp_site`
(read-only) connection string for Vercel below. Then:

```bat
python -m webapp_publisher migrate --site --to staging --grants
python -m webapp_publisher push --to staging
```

### Vercel (BullsAi project)

1. *Settings → Git*: connect `dixitanshuman/Archery-Intelligence-System`, Root Directory
   `webapp`. Keep the Production Branch on `webapp` until the first go-live has moved
   `main` up to `staging`; then set it to **`main`**. Switching before that would deploy
   an older `main` and roll the live site back.
2. *Settings → Environment Variables*: add each variable below for **Preview**, scoped to
   the branch `staging`. Production keeps its current values.

   | Variable | Preview (`staging`) value |
   | --- | --- |
   | `DATABASE_URL` | the Neon **staging** branch, `webapp_site` role |
   | `AUTH_MODE` | `password` |
   | `SITE_PASSWORD_HASH` | from `npm run password` (may match live, or a separate testing password) |
   | `SESSION_SECRET` | a new random value, **different** from production, so a testing sign-in never works on live |
   | mail variables | only if `AUTH_MODE` is `email` on staging |

3. *Settings → Domains*: optionally add `staging.<bullsai domain>` and assign it to the
   Git branch `staging`. Without it, the testing URL is Vercel's stable branch URL,
   `<project>-git-staging-<team>.vercel.app`.
4. *Settings → Deployment Protection*: Vercel Authentication on Preview means only
   Vercel team members can open the testing URL. Keep it on if only you check it; turn
   it off for Preview if coaches should check it (the site's own password still applies).
5. Redeploy `staging` after adding the variables. Variables apply only to new builds.
