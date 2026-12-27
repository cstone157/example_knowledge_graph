# Knowledge Graph Platform — Task List

## Phase 1: Foundation (Infrastructure & Data Layer)

### Task 1.1: Create PostgreSQL init SQL schema
- [X] `task-1-1-1` Design `users` table (id, username, email, password_hash, role, created_at, updated_at)
- [X] `task-1-1-2` Design `files` table (id, filename, size, mimetype, upload_date, user_id, status, source_path, progress_pct)
- [X] `task-1-1-3` Design `parse_tasks` table (id, file_id, status, schedule_id, started_at, finished_at, error_msg, metadata_json)
- [X] `task-1-1-4` Design `schedules` table (id, name, cron_expression, share_dir, enabled, last_run, next_run, created_by, created_at)
- [X] `task-1-1-5` Create `/sql/init.sql` with all CREATE TABLE statements and indexes
- [X] `task-1-1-6` Add full-text index on entity names for Neo4j

### Task 1.2: Set up Neo4j graph schema & indexes
- [X] `task-1-2-1` Define labels: File, Document, Entity, Relation (Cypher CREATE statements)
- [X] `task-1-2-2` Create uniqueness constraints on File.id and Entity.name+type
- [X] `task-1-2-3` Create indexes on Entity.name (full-text), Entity.type, Relation.type
- [X] `task-1-2-4` Write Neo4j migration scripts in `/conf/neo4j/conf.d/custom.conf`

### Task 1.3: Set up Postgres vector collections
- [X] `task-1-3-1` Define `document_vectors` collection schema (dimension=768, HNSW config)
- [X] `task-1-3-2` Define `entity_vectors` collection schema (dimension=768, HNSW config)

### Task 1.4: Create Docker Compose skeleton
- [X] `task-1-4-1` Write top-level `docker-compose.yml` with postgres, neo4j services
- [X] `task-1-4-2` Add redis service (task queue backend)
- [X] `task-1-4-3` Add ollama service with volume mount for model persistence
- [X] `task-1-4-4` Add health checks for all services
- [x] `task-1-4-5` Define Docker volumes (pg_data, neo4j_data, ollama_data)

### Task 1.5: Secrets & environment setup
- [X] `task-1-5-1` Create `.env.example` with all required env vars and defaults
- [X] `task-1-5-2` Create `/secrets/` directory with instructions in README
- [ ] `task-1-5-3` Add openssl commands to generate db_password and jwt_secret
- [X] `task-1-5-4` Update `.gitignore` to exclude secrets/ and .env

---

## Phase 2: API Server (Core Backend)

### Task 2.1: FastAPI app scaffold
- [X] `task-2-1-1` Create `/src/api-service/app/__init__.py` with app factory
- [X] `task-2-1-2` Create `/src/api-service/app/core/config.py` (env vars)
- [X] `task-2-1-3` Create `/src/api-service/app/core/database.py` (async SQLAlchemy engine & session)
- [X] `task-2-1-4` Add middleware: CORS, request logging (structlog), exception handler
- [X] `task-2-1-5` Write FastAPI main entry at `/src/api-service/app/main.py` with /health endpoint

### Task 2.2: Auth service
- [X] `task-2-2-1` Create `/src/api-service/app/models/user.py` (SQLAlchemy ORM for users table)
- [X] `task-2-2-2` Create `/src/api-service/app/services/auth_service.py` (JWT generation/validation, bcrypt hashing)
- [X] `task-2-2-3` Create `/src/api-service/app/api/auth.py` routes: /api/auth/login, /api/auth/register
- [X] `task-2-2-4` Create Pydantic schemas: UserCreate, UserLogin, TokenResponse
- [X] `task-2-2-5` Write tests `/src/api-service/tests/test_auth.py`

### Task 2.3: File upload endpoints
- [ ] `task-2-3-1` Create `/src/api-service/app/models/file.py` (SQLAlchemy ORM for files table)
- [ ] `task-2-3-2` Create `/src/api-service/app/services/file_service.py` (upload logic, metadata persist, task enqueue)
- [ ] `task-2-3-3` Create `/src/api-service/app/api/files.py` routes: /api/files/upload, /api/files/<id>, /api/files, /api/files/<id>/cancel
- [ ] `task-2-3-4` Add file validation: magic bytes (%PDF), size limit, content-type check
- [ ] `task-2-3-5` Write tests `/src/api-service/tests/test_files.py`

### Task 2.4: Task queue integration
- [ ] `task-2-4-1` Add RQ (or Celery) worker registration in app lifecycle startup/shutdown
- [ ] `task-2-4-2` Create task enqueue function: push parse job to Redis queue
- [ ] `task-2-4-3` Create `/src/api-service/app/api/schedules.py` routes: /api/schedule/list, /api/schedule/create, /api/schedule/<id>/delete
- [ ] `task-2-4-4` Write tests `/src/api-service/tests/test_schedules.py`

### Task 2.5: API server requirements & Dockerfile
- [ ] `task-2-5-1` Create `/src/api-service/requirements.txt` (FastAPI, uvicorn, sqlalchemy, pydantic, python-jose, passlib, bcrypt, httpx, sse-starlette, structlog)
- [ ] `task-2-5-2` Create `/src/api-service/dockerfile` (python:3.12-slim base, COPY, pip install)
- [ ] `task-2-5-3` Add `.dockerignore` for api-service

---

## Phase 3: Worker Service (PDF → Knowledge Graph)

### Task 3.1: PDF parsing module
- [ ] `task-3-1-1` Create `/src/worker-service/app/parser/__init__.py`
- [ ] `task-3-1-2` Create `/src/worker-service/app/parser/text_extractor.py` (pdfplumber + PyMuPDF, page-by-page extraction)
- [ ] `task-3-1-3` Create `/src/worker-service/app/parser/layout_parser.py` (tables, headers, images detection)
- [ ] `task-3-1-4` Implement text chunking strategy (~2000 words with overlap)
- [ ] `task-3-1-5` Write tests `/src/worker-service/tests/test_parser.py`

### Task 3.2: Hybrid entity/relation extraction
- [ ] `task-3-2-1` Create `/src/worker-service/app/extraction/__init__.py`
- [ ] `task-3-2-2` Create `/src/worker-service/app/extraction/spacy_entity_extractor.py` (load the configured spaCy model and return span, name, coarse type, and confidence candidates)
- [ ] `task-3-2-3` Create `/src/worker-service/app/extraction/llm_relation_normalizer.py` (send text plus spaCy candidates to Ollama for relation extraction and canonical schema normalization)
- [ ] `task-3-2-4` Implement prompt and JSON contract for canonical entities, aliases, allowed entity/relation types, strengths, context, and descriptions
- [ ] `task-3-2-5` Validate LLM output: reject unsupported types, unresolved source/target names, and malformed JSON; merge aliases and normalize names
- [ ] `task-3-2-6` Merge chunk-level entity/relation results, deduplicate across overlapping chunks, and preserve source context
- [ ] `task-3-2-7` Add exponential backoff and jitter for Ollama API failures
- [ ] `task-3-2-8` Write tests `/src/worker-service/tests/test_extraction.py` for spaCy candidates, normalized relations, invalid JSON/types, aliases, and retries

### Task 3.3: Neo4j graph writer
- [ ] `task-3-3-1` Create `/src/worker-service/app/graph_writer/__init__.py`
- [ ] `task-3-3-2` Create `/src/worker-service/app/graph_writer/neo4j_client.py` (upsert canonical entities, upsert normalized relations, batch transactions)
- [ ] `task-3-3-3` Implement merge logic using Entity.name+Entity.type: create missing entities or update canonical metadata and alias information
- [ ] `task-3-3-4` Merge relations by source, target, and normalized relation type without overwriting source text context
- [ ] `task-3-3-5` Add transaction batching for bulk writes (>100 ops/batch)

### Task 3.4: Embedding generation & vector store
- [ ] `task-3-4-1` Create `/src/worker-service/app/graph_writer/pgvector_client.py` (connection, create_collection if missing, upsert vectors)
- [ ] `task-3-4-2` Create embedding service using sentence-transformers or Ollama `/api/embeddings`
- [ ] `task-3-4-3` Implement document + entity vector indexing with metadata payloads

### Task 3.5: Worker task queue & result reporting
- [ ] `task-3-5-1` Create `/src/worker-service/app/worker/__init__.py`
- [ ] `task-3-5-2` Create `/src/worker-service/app/worker/task_queue.py` (consume from Redis, handle job lifecycle)
- [ ] `task-3-5-3` Implement status transitions: pending → processing → complete/error
- [ ] `task-3-5-4` Update file metadata with spaCy candidate count, canonical entity count, relation count, and merge/deduplication counts on completion

### Task 3.6: Worker requirements & Dockerfile
- [ ] `task-3-6-1` Create `/src/worker-service/requirements.txt` (rq/celery, pdfplumber, PyMuPDF, spacy, sentence-transformers, py2neo, pgvector-client, ollama)
- [ ] `task-3-6-2` Create `/src/worker-service/dockerfile` (python:3.12-slim base with libmagic for file detection; download/configure the selected spaCy NER model)
- [ ] `task-3-6-3` Add `.dockerignore` for worker-service

---

## Phase 4: Query Service (RAG Pipeline)

### Task 4.1: Vector search integration
- [ ] `task-4-1-1` Create `/src/api-service/app/services/rag_service.py` — query embedding via Ollama/sentence-transformers
- [ ] `task-4-1-2` Query pgvector for top-K similar entities/documents
- [ ] `task-4-1-3` Implement score-based filtering & deduplication

### Task 4.2: Graph subgraph extraction
- [ ] `task-4-2-1` Add `/src/api-service/app/services/graph_service.py` — Cypher traversal from retrieved anchors
- [ ] `task-4-2-2` Implement configurable depth (1–2 hop neighborhood) and edge type filtering
- [ ] `task-4-2-3` Serialize subgraph to list of triples + text snippets

### Task 4.3: Context assembly & LLM chat integration
- [ ] `task-4-3-1` Create prompt template: "You are an expert analyst answering questions from a knowledge graph..."
- [ ] `task-4-3-2` Assemble context JSON: retrieved triples, text chunks, metadata headers
- [ ] `task-4-3-3` Implement streaming response to frontend via SSE using sse-starlette
- [ ] `task-4-3-4` Add timeout (60s default) and rate limiting middleware

### Task 4.4: Graph exploration endpoint
- [ ] `task-4-4-1` Add `/src/api-service/app/api/graph.py` route: GET /api/graph/explore with filters
- [ ] `task-4-4-2` Neo4j queries for: list all entities, get connected nodes, search by type/name
- [ ] `task-4-4-3` Add Pydantic response schemas for graph data

### Task 4.5: Query service routes
- [ ] `task-4-5-1` Add POST /api/graph/query endpoint with async processing + polling
- [ ] `task-4-5-2` Add GET /api/graph/query/<id> for result retrieval (long-running queries)
- [ ] `task-4-5-3` Register graph routes in app main.py

---

## Phase 5: Frontend Dashboard

### Task 5.1: React app scaffold + auth flow
- [ ] `task-5-1-1` Create `/src/frontend/` with package.json, tsconfig.json, vite.config.ts
- [ ] `task-5-1-2` Write `/src/frontend/index.html` entry point
- [ ] `task-5-1-3` Create React app: App.tsx, main.tsx, index.css
- [ ] `task-5-1-4` Create `/src/frontend/src/stores/authStore.ts` (JWT token management via httpOnly cookie or localStorage)
- [ ] `task-5-1-5` Create login/register forms with form validation (React Hook Form + Zod)
- [ ] `task-5-1-6` Write `/src/frontend/Dockerfile` (multi-stage: build → nginx serve)

### Task 5.2: Upload panel
- [ ] `task-5-2-1` Create `/src/frontend/src/components/UploadPanel.tsx` with drag-and-drop zone
- [ ] `task-5-2-2` Add progress indicators (upload % + parse queue status)
- [ ] `task-5-2-3` Create file list table component with status badges
- [ ] `task-5-2-4` Create `/src/frontend/src/lib/api.ts` — API client wrapper with auth token injection

### Task 5.3: Graph explorer
- [ ] `task-5-3-1` Install Cytoscape.js + @cytoscape/cose-bilkent layout plugin
- [ ] `task-5-3-2` Create `/src/frontend/src/components/GraphExplorer.tsx` with force-directed visualization
- [ ] `task-5-3-3` Implement node/edge click handlers → show detail panel
- [ ] `task-5-3-4` Create `/src/frontend/src/lib/graph-renderer.ts` — Cytoscape instance management, pan/zoom/search

### Task 5.4: Query chat UI
- [ ] `task-5-4-1` Create `/src/frontend/src/components/QueryChat.tsx` with message bubbles + input field
- [ ] `task-5-4-2` Implement streaming response display (markdown rendering for code blocks)
- [ ] `task-5-4-3` Create `/src/frontend/src/hooks/useQuerySSE.ts` — SSE hook for real-time query results
- [ ] `task-5-4-4` Add chat history panel (last 20 queries)

### Task 5.5: Schedule manager
- [ ] `task-5-5-1` Create `/src/frontend/src/components/ScheduleManager.tsx` — table of schedules
- [ ] `task-5-5-2` Add CRUD forms with cron expression input (react-cron-expression)
- [ ] `task-5-5-3` Wire to /api/schedule endpoints

### Task 5.6: Settings / admin panel
- [ ] `task-5-6-1` Create `/src/frontend/src/components/AdminPanel.tsx` — user management table
- [ ] `task-5-6-2` Add LLM config form (model name, Ollama URL, embedding model)
- [ ] `task-5-6-3` Add health check display (service status cards)

---

## Phase 6: Scheduling & Integration

### Task 6.1: APScheduler integration in worker
- [ ] `task-6-1-1` Create `/src/worker-service/app/worker/scheduler.py` — APScheduler polling loop
- [ ] `task-6-1-2` Implement schedule evaluation against cron expressions (APScheduler)
- [ ] `task-6-1-3` Generate parse tasks for new files matching schedule's share_dir

### Task 6.2: SFTP watcher service
- [ ] `task-6-2-1` Create `/src/sftp-watcher/` directory with main.py, requirements.txt, dockerfile
- [ ] `task-6-2-2` Implement file-system watch using watchfiles on shared PDF directory
- [ ] `task-6-2-3` Auto-detect new PDFs → enqueue parse tasks to Redis via RQ client
- [ ] `task-6-2-4` Add `.dockerignore` for sftp-watcher

### Task 6.3: Extend SFTP server with watch-based auto-enqueue
- [ ] `task-6-3-1` Modify `/src/fileshare/main.py` to integrate watchfiles on SFTP_DIR (non-blocking)
- [ ] `task-6-3-2` Add env var `SFTP_AUTO_ENQUEUE=true` to enable auto-enqueue mode

### Task 6.4: Nginx reverse proxy configuration
- [ ] `task-6-4-1` Create `/conf/nginx/conf.d/default.conf` with routing rules
- [ ] `task-6-4-2` Configure `/api/*` → api-service:8000 (proxy_pass)
- [ ] `task-6-4-3` Configure `/*` → frontend /usr/share/nginx/html (static files)
- [ ] `task-6-4-4` Add TLS termination config (self-signed cert for dev, Let's Encrypt ready)

### Task 6.5: End-to-end smoke tests
- [ ] `task-6-5-1` Write `/tests/smoke/test_upload_and_query.sh` — docker-compose up, curl upload, wait for parse, query
- [ ] `task-6-5-2` Add sample PDF to `/tests/smoke/sample.pdf` (or generate via script)
- [ ] `task-6-5-3` Verify graph creation: check Neo4j node count > 0 after processing

---

## Phase 7: Hardening & Documentation

### Task 7.1: Input validation & rate limiting
- [ ] `task-7-1-1` Add middleware to api-service for file size limits (max 500MB per upload)
- [ ] `task-7-1-2` Add content-type validation (application/pdf, magic bytes %PDF check)
- [ ] `task-7-1-3` Implement API rate limiting (slowapi or built-in sliding window)

### Task 7.2: Error handling & retry logic
- [ ] `task-7-2-1` Add dead-letter queue for failed parse tasks in worker-service
- [ ] `task-7-2-2` Implement exponential backoff with jitter on Ollama API retries
- [ ] `task-7-2-3` Add retry count tracking to parse_tasks table

### Task 7.3: Logging & monitoring
- [ ] `task-7-3-1` Configure structured logging (structlog) across all services → JSON to stdout
- [ ] `task-7-3-2` Add /health and /metrics endpoints to api-service (Prometheus-compatible format)
- [ ] `task-7-3-3` Create `/conf/prometheus/prometheus.yml` if enabling Prometheus scraping

### Task 7.4: User guide & documentation
- [ ] `task-7-4-1` Write comprehensive README.md (build, run, configure steps)
- [ ] `task-7-4-2` Add first-run wizard script (/scripts/first_run.sh) for secrets generation
- [ ] `task-7-4-3` Create troubleshooting doc in `/docs/Troubleshooting.md`
- [ ] `task-7-4-4` Add API reference (OpenAPI/Swagger docs auto-generated by FastAPI)

### Task 7.5: CI/CD pipeline
- [ ] `task-7-5-1` Create `.github/workflows/ci.yml` for linting (ruff, mypy) and testing (pytest)
- [ ] `task-7-5-2` Add docker-compose config validation in CI
- [ ] `task-7-5-3` Add Docker build + push workflow to GitHub Actions
