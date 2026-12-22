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
# Optional second copy, for a disk or share outside this machine. Old copies there are never deleted.
if [ -n "${COPY:-}" ]; then
  if cp -R "$dir" "/copy/$stamp.part" && (cd "$dir" && sha256sum *) | (cd "/copy/$stamp.part" && sha256sum -c - > /dev/null) \
    && mv "/copy/$stamp.part" "/copy/$stamp"; then
    echo "Second copy complete: $stamp"
  else
    echo "SECOND COPY FAILED: $stamp"
    exit 1
  fi
fi
