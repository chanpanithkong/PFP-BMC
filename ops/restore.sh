#!/bin/sh
# Loads the newest backup into the empty database named by the PG* variables.
set -eu
latest=$(ls -d /backups/*Z | tail -n 1)
echo "Restoring $latest"
pg_restore --exit-on-error --no-owner -d "$PGDATABASE" "$latest/database.dump"
