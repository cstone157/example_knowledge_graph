#!/usr/bin/env bash
set -euo pipefail

QDRANT_URL="${QDRANT_URL:-http://localhost:6333}"
QDRANT_API_KEY="${QDRANT_API_KEY:-}"
WAIT_TIMEOUT="${WAIT_TIMEOUT:-60}"

AUTH_HEADER=()
if [[ -n "$QDRANT_API_KEY" ]]; then
  AUTH_HEADER=(-H "api-key: ${QDRANT_API_KEY}")
fi

wait_for_qdrant() {
  local elapsed=0
  echo "Waiting for Qdrant at ${QDRANT_URL}..."
  until curl -fsS "${AUTH_HEADER[@]}" "${QDRANT_URL}/readyz" >/dev/null 2>&1; do
    if (( elapsed >= WAIT_TIMEOUT )); then
      echo "Error: Qdrant did not become ready within ${WAIT_TIMEOUT}s." >&2
      exit 1
    fi
    sleep 2
    elapsed=$((elapsed + 2))
  done
  echo "Qdrant is ready."
}

collection_exists() {
  local name="$1"
  local status
  status=$(curl -s -o /dev/null -w "%{http_code}" "${AUTH_HEADER[@]}" "${QDRANT_URL}/collections/${name}")
  [[ "$status" == "200" ]]
}

create_collection() {
  local name="$1"
  local payload="$2"

  if collection_exists "$name"; then
    echo "Collection '${name}' already exists; skipping creation."
    return 0
  fi

  echo "Creating collection '${name}'..."
  curl -fsS -X PUT "${QDRANT_URL}/collections/${name}" \
    "${AUTH_HEADER[@]}" \
    -H "Content-Type: application/json" \
    -d "$payload" >/dev/null
  echo "Created collection '${name}'."
}

create_payload_index() {
  local collection="$1"
  local field_name="$2"
  local field_schema="$3"

  echo "Ensuring payload index '${collection}.${field_name}' (${field_schema})..."
  curl -fsS -X PUT "${QDRANT_URL}/collections/${collection}/index" \
    "${AUTH_HEADER[@]}" \
    -H "Content-Type: application/json" \
    -d "{\"field_name\": \"${field_name}\", \"field_schema\": \"${field_schema}\"}" >/dev/null
}

wait_for_qdrant

DOCUMENT_VECTORS_SCHEMA='{
  "vectors": {
    "size": 768,
    "distance": "Cosine",
    "on_disk": false
  },
  "hnsw_config": {
    "m": 16,
    "ef_construct": 128,
    "full_scan_threshold": 10000,
    "max_indexing_threads": 0,
    "on_disk": false
  },
  "optimizers_config": {
    "default_segment_number": 2,
    "indexing_threshold": 20000
  }
}'

ENTITY_VECTORS_SCHEMA='{
  "vectors": {
    "size": 768,
    "distance": "Cosine",
    "on_disk": false
  },
  "hnsw_config": {
    "m": 24,
    "ef_construct": 200,
    "full_scan_threshold": 10000,
    "max_indexing_threads": 0,
    "on_disk": false
  },
  "optimizers_config": {
    "default_segment_number": 2,
    "indexing_threshold": 20000
  }
}'

# Create collections
create_collection "document_vectors" "$DOCUMENT_VECTORS_SCHEMA"
create_collection "entity_vectors" "$ENTITY_VECTORS_SCHEMA"

# Create payload indexes for document_vectors
create_payload_index "document_vectors" "document_id" "keyword"
create_payload_index "document_vectors" "chunk_index" "integer"
create_payload_index "document_vectors" "source" "keyword"
create_payload_index "document_vectors" "title" "text"
create_payload_index "document_vectors" "created_at" "datetime"

# Create payload indexes for entity_vectors
create_payload_index "entity_vectors" "entity_id" "keyword"
create_payload_index "entity_vectors" "entity_type" "keyword"
create_payload_index "entity_vectors" "name" "text"
create_payload_index "entity_vectors" "document_id" "keyword"
create_payload_index "entity_vectors" "created_at" "datetime"

echo "Qdrant initialization complete."