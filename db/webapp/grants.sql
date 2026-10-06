-- What the website's own role may do. Idempotent; applied after the role exists.
-- Sessions are select + insert only, so the site can never un-revoke one.
grant usage on schema webapp, webapp_auth to webapp_site;
grant select on webapp.documents, webapp.publish_runs to webapp_site;
grant select, insert, update, delete on webapp_auth.login_codes to webapp_site;
grant select, insert on webapp_auth.sessions to webapp_site;
grant insert on webapp_auth.sign_ins to webapp_site;
grant select on webapp_auth.blocked to webapp_site;
grant usage on sequence webapp_auth.login_codes_code_id_seq,
                         webapp_auth.sign_ins_sign_in_id_seq to webapp_site;

-- The password gate counts its own failures, and prunes them as it writes.
grant select, insert, delete on webapp_auth.password_attempts to webapp_site;
grant usage on sequence webapp_auth.password_attempts_attempt_id_seq to webapp_site;
