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

# A cut file would otherwise restore up to the cut and pass for a success
if ! gunzip -t "$BACKUP_FILE"; then
  echo "✗ Backup file unreadable, nothing was changed"
  exit 1
fi

# In one transaction: if anything fails, the current data stays.
# The whole schema goes, not only its tables: a type or a sequence left behind would make the restore fail.
RESET_SQL="SET client_min_messages = warning; DROP SCHEMA public CASCADE; CREATE SCHEMA public AUTHORIZATION pg_database_owner; GRANT USAGE ON SCHEMA public TO PUBLIC;"
# Lines newer versions of pg_dump write, that an older psql or server refuses. Not needed to restore.
SKIPPED_LINES='/^\\(un)?restrict /d; /^SET transaction_timeout = /d'
set -o pipefail
{ echo "$RESET_SQL"; gunzip -c "$BACKUP_FILE" | sed -E "$SKIPPED_LINES"; } \
  | docker exec -i "$DB_CONTAINER" sh -c "PGPASSWORD=$APP_DB_PASSWORD psql -q -v ON_ERROR_STOP=1 --single-transaction -f - -U $APP_DB_USER -d $APP_DB_NAME" > /dev/null

if [ $? -eq 0 ]; then
  echo ""
  echo "✓ Database successfully restored from $BACKUP_FILE"
else
  echo ""
  echo "✗ Database restore failed, nothing was changed"
  exit 1
fi
