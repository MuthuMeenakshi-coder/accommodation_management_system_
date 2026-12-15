#!/bin/bash
# Ensure the application user password matches POSTGRES_PASSWORD
# even when the data volume already existed from a previous run.
set -e
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<-EOSQL
    ALTER USER "$POSTGRES_USER" WITH PASSWORD '$POSTGRES_PASSWORD';
EOSQL
