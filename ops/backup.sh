#!/bin/sh
# Daily copy of the database and private files. Keeps 14 days. A failed copy never replaces a good one.
set -eu
stamp=$(date -u +%Y%m%dT%H%M%SZ)
dir=/backups/$stamp
mkdir -p "$dir.part"
# Counted before the dump. Rows are never deleted, so a good restore holds at least this many.
psql -XAt -F ' ' -v ON_ERROR_STOP=1 -c "select 'account', count(*) from account union all select 'listing', count(*) from listing
  union all select 'offer', count(*) from offer union all select 'media', count(*) from media
  union all select 'event', count(*) from event" > "$dir.part/counts.txt"
pg_dump -Fc -f "$dir.part/database.dump"
pg_restore --list "$dir.part/database.dump" > /dev/null
tar -C /objects -czf "$dir.part/objects.tar.gz" .
mv "$dir.part" "$dir"
find /backups -mindepth 1 -maxdepth 1 -type d -mtime +14 -exec rm -rf {} +
echo "Backup complete: $stamp"
