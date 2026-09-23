-- Sign-in: emailed codes, 30-day sessions, per-person blocks, and the log.
create schema if not exists webapp_auth;

create table webapp_auth.login_codes (
    code_id    bigserial   primary key,
    email      text        not null,
    code_hash  text        not null,
    created_at timestamptz not null default now(),
    expires_at timestamptz not null,
    attempts   smallint    not null default 0,
    used_at    timestamptz,
    voided_at  timestamptz,
    ip         inet
);
create index login_codes_email_created on webapp_auth.login_codes (email, created_at desc);

create table webapp_auth.sessions (
    session_id uuid        primary key default gen_random_uuid(),
    email      text        not null,
    created_at timestamptz not null default now(),
    expires_at timestamptz not null,
    revoked_at timestamptz
);
create index sessions_email on webapp_auth.sessions (email);

create table webapp_auth.blocked (
    email      text        primary key,
    blocked_at timestamptz not null default now(),
    reason     text
);

create table webapp_auth.sign_ins (
    sign_in_id bigserial   primary key,
    email      text        not null,
    at         timestamptz not null default now(),
    outcome    text        not null check (outcome in (
                   'code_sent', 'signed_in', 'wrong_code', 'expired', 'locked',
                   'refused_domain', 'blocked', 'rate_limited', 'send_failed')),
    ip         inet,
    user_agent text
);
