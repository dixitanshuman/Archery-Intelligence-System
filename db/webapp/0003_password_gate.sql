-- Failed guesses at the shared password, which is all the lockout needs to count.
-- Not a new outcome on webapp_auth.sign_ins: that column's CHECK would have to be
-- dropped and replaced, and `migrate --site` refuses `drop constraint` on purpose
-- (database/migrate.py). Successful entry still logs to sign_ins as 'signed_in'.
create table if not exists webapp_auth.password_attempts (
    attempt_id bigserial   primary key,
    at         timestamptz not null default now(),
    ip         inet
);

-- The lockout asks "how many from this address in the last hour", every attempt.
create index if not exists password_attempts_ip_at
    on webapp_auth.password_attempts (ip, at desc);
