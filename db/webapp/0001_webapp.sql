-- The site's page documents. webapp_publisher builds them; `push` copies the
-- latest publish, whole, to the site project. Outside db/migrations on purpose:
-- see docs/superpowers/specs/2026-09-23-vbf-archery-webapp-build-design.md.
create schema if not exists webapp;

create table webapp.publish_runs (
    run_id          bigserial primary key,
    started_at      timestamptz not null default now(),
    finished_at     timestamptz,
    national_as_of  timestamptz,   -- max(source_documents.extracted_at), never loaded_at
    world_as_of     date,          -- newest world competition in the archive
    documents       integer,
    bytes           bigint,
    notes           jsonb
);

create table webapp.documents (
    kind    text   not null,
    key     text   not null,
    filter  text   not null default 'all',
    doc     jsonb  not null,
    run_id  bigint not null references webapp.publish_runs (run_id),
    primary key (kind, key, filter)
);
