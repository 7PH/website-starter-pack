#!/bin/bash
# ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack.

if [ -z "$APP_DB_NAME" ] || [ -z "$APP_DB_USER" ] || [ -z "$APP_DB_PASSWORD" ]; then
  echo "Database configuration is missing in .env file"
  exit 1
fi

if [ -z "$1" ]; then
  echo "Usage: $0 <path_to_backup_file>"
  exit 1
fi

BACKUP_FILE="$1"

if [ ! -f "$BACKUP_FILE" ]; then
  echo "Backup file '$BACKUP_FILE' not found"
  exit 1
fi

# Use project name to find the exact db container
DB_CONTAINER_NAME="${COMPOSE_PROJECT_NAME:-starterpack}-db"
DB_CONTAINER=$(docker container list --filter "name=^${DB_CONTAINER_NAME}$" --format "{{.ID}}" 2>/dev/null)
if [ -z "$DB_CONTAINER" ]; then
  DB_CONTAINER=$(docker inspect --format '{{.Id}}' "$DB_CONTAINER_NAME" 2>/dev/null)
fi

if [ -z "$DB_CONTAINER" ]; then
  echo "Database container '$DB_CONTAINER_NAME' is not running"
  exit 1
fi

echo "Restoring database '$APP_DB_NAME' from $BACKUP_FILE..."
echo "⚠️  This will DROP all existing tables and data!"
echo ""

set -o pipefail
# A cut or empty file would otherwise restore what it holds and pass for a success
if ! gunzip -c "$BACKUP_FILE" | tail -n 20 | grep "^-- PostgreSQL database dump complete" > /dev/null; then
  echo "✗ Backup file incomplete or unreadable, nothing was changed"
  exit 1
fi

# In one transaction, committed only once the whole file went through: on an error or an interruption, the current data stays.
# The whole schema goes, not only its tables: a type or a sequence left behind would make the restore fail.
RESET_SQL="BEGIN; SET client_min_messages = warning; DROP SCHEMA public CASCADE; CREATE SCHEMA public AUTHORIZATION pg_database_owner; GRANT USAGE ON SCHEMA public TO PUBLIC;"

# The database users that own things or have rights in the backup may not exist here (eg a production backup). Created without login.
create_roles() {
  gunzip -c "$BACKUP_FILE" | LC_ALL=C grep -E '^(ALTER .* OWNER TO|ALTER DEFAULT PRIVILEGES|GRANT|REVOKE) ' \
    | LC_ALL=C grep -oE ' (TO|FROM|ROLE) ("[^"$]+"|[a-z_][a-z0-9_]*)' | sed -E 's/^ [A-Z]+ //' | sort -u \
    | sed 's/.*/DO $$ BEGIN EXECUTE $r$CREATE ROLE &$r$; EXCEPTION WHEN OTHERS THEN NULL; END $$;/' || true
}

# Lines newer versions of pg_dump write around the dump, that an older psql or server refuses. Not needed to restore.
SKIP_LINES='
  NR <= 30 && (/^\\restrict / || /^SET transaction_timeout = /) { next }
  /^-- PostgreSQL database dump complete/ { ended = 1 }
  ended && /^\\unrestrict / { next }
  { print }'

{ echo "$RESET_SQL" && create_roles && gunzip -c "$BACKUP_FILE" | LC_ALL=C awk "$SKIP_LINES" && echo "COMMIT;"; } \
  | docker exec -i "$DB_CONTAINER" sh -c "PGPASSWORD=$APP_DB_PASSWORD psql -q -v ON_ERROR_STOP=1 -U $APP_DB_USER -d $APP_DB_NAME" > /dev/null

if [ $? -eq 0 ]; then
  echo ""
  echo "✓ Database successfully restored from $BACKUP_FILE"
else
  echo ""
  echo "✗ Database restore failed, nothing was changed"
  exit 1
fi
