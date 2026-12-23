#!/bin/sh
# Runs once, as superuser, when the PostgreSQL volume is first created.
# app_owner owns the schema and runs migrations. app_user is what the API and
# worker use: it owns nothing and cannot bypass row-level security. Table
# privileges are granted explicitly in the migration that creates each table.
set -eu

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  -v owner_password="$APP_OWNER_PASSWORD" \
  -v user_password="$APP_USER_PASSWORD" <<'SQL'
CREATE EXTENSION IF NOT EXISTS vector;

CREATE ROLE app_owner LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS
  PASSWORD :'owner_password';
CREATE ROLE app_user LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS
  PASSWORD :'user_password';

ALTER DATABASE :"DBNAME" OWNER TO app_owner;
REVOKE ALL ON DATABASE :"DBNAME" FROM PUBLIC;
GRANT CONNECT ON DATABASE :"DBNAME" TO app_user;

REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO app_user;
SQL
