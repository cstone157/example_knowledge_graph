#!/bin/bash
set -euo pipefail

MIGRATIONS_DIR="/migrations"
BOLT_URI="bolt://localhost:7687"
MARKER_FILE="/tmp/.migrations-complete"

rm -f "$MARKER_FILE"

# Build authentication flags from NEO4J_AUTH
AUTH_ARGS=()
if [[ "${NEO4J_AUTH:-}" == "none" ]]; then
  AUTH_ARGS=()
elif [[ -n "${NEO4J_AUTH:-}" && "${NEO4J_AUTH}" == */* ]]; then
  NEO4J_USER="${NEO4J_AUTH%%/*}"
  NEO4J_PASS="${NEO4J_AUTH#*/}"
  AUTH_ARGS=(-u "$NEO4J_USER" -p "$NEO4J_PASS")
else
  AUTH_ARGS=(-u "neo4j" -p "${NEO4J_PASSWORD:-neo4j}")
fi

echo "[migrations] Waiting for Neo4j at $BOLT_URI..."
until cypher-shell -a "$BOLT_URI" "${AUTH_ARGS[@]}" "RETURN 1;" >/dev/null 2>&1; do
  sleep 2
done
echo "[migrations] Neo4j is ready."

# Ensure the migration history constraint exists
cypher-shell -a "$BOLT_URI" "${AUTH_ARGS[@]}" \
  "CREATE CONSTRAINT _schema_migration_version IF NOT EXISTS FOR (m:_SchemaMigration) REQUIRE m.version IS UNIQUE;"

# Run *.cypher files in lexical order (V001__, V002__, V003__)
for file in "$MIGRATIONS_DIR"/*.cypher; do
  [ -e "$file" ] || continue
  filename="$(basename "$file")"

  applied=$(cypher-shell -a "$BOLT_URI" "${AUTH_ARGS[@]}" --format plain \
    "MATCH (m:_SchemaMigration {version: '$filename'}) RETURN count(m);" \
    | tail -n 1 | tr -d '[:space:]')

  if [[ "$applied" == "0" ]]; then
    echo "[migrations] Applying $filename..."
    cypher-shell -a "$BOLT_URI" "${AUTH_ARGS[@]}" -f "$file"
    cypher-shell -a "$BOLT_URI" "${AUTH_ARGS[@]}" \
      "MERGE (m:_SchemaMigration {version: '$filename'}) SET m.appliedAt = datetime();"
    echo "[migrations] Successfully applied $filename."
  else
    echo "[migrations] Skipping $filename (already applied)."
  fi
done

touch "$MARKER_FILE"
echo "[migrations] All migrations complete."