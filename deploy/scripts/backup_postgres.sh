#!/usr/bin/env bash
set -euo pipefail

BACKUP_DIR="${BACKUP_DIR:-./deploy/backups}"
CONTAINER_NAME="${POSTGRES_CONTAINER:-erp_postgres_prod}"
DB_NAME="${POSTGRES_DB:-university_erp}"
DB_USER="${POSTGRES_USER:-erp_app}"
RETENTION_DAYS="${RETENTION_DAYS:-14}"

mkdir -p "$BACKUP_DIR"
STAMP="$(date -u +%Y%m%d_%H%M%S)"
DUMP_FILE="$BACKUP_DIR/university_erp_${STAMP}.dump"

echo "[backup] Dumping PostgreSQL database '$DB_NAME' -> $DUMP_FILE"
docker exec -t "$CONTAINER_NAME" pg_dump -U "$DB_USER" -d "$DB_NAME" -Fc -f "/backups/university_erp_${STAMP}.dump"
sha256sum "$DUMP_FILE" > "${DUMP_FILE}.sha256"

echo "[backup] Pruning backups older than $RETENTION_DAYS days"
find "$BACKUP_DIR" -name "university_erp_*.dump*" -mtime +"$RETENTION_DAYS" -delete
echo "[backup] Backup complete and checksummed."
