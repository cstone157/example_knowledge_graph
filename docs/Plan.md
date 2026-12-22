# Knowledge Graph Platform — Architecture Plan

## 1. Overview

A self-hosted, containerized platform that enables users to upload PDF documents, convert them into structured knowledge graphs, and then query those graphs via a RAG (Retrieval-Augmented Generation) pipeline backed by an on-premise LLM. The entire system runs in Docker containers orchestrated with `docker-compose`.

### Key Objectives
- Accept PDF uploads via REST API and SFTP
- Extract text and structured data from PDFs on a scheduling basis
- Build, store, and maintain a knowledge graph (entity-relation triples)
- Serve queries through a RAG pipeline using the local LLM and the graph as context
- Provide a web dashboard for management, monitoring, and exploration

---

## 2. System Architecture

```
┌──────────────┐     ┌─────────────────┐     ┌──────────────────┐
│   Frontend    │────▶│  API Gateway /   │────▶│  Worker Pool     │
│  (React)      │◀────│  Task Scheduler  │◀───│  (Celery/RQ)     │
└──────────────┘     └────────┬────────┘     └────────┬─────────┘
                               │                        │
                    ┌──────────▼──────────┐     ┌──────▼───────┐
                    │   PostgreSQL +      │     │  PDF Parser  │
                    │   Neo4j (Graph DB)  │     │   & Embedder │
                    └─────────────────────┘     └──────────────┘
                               │
                    ┌──────────▼──────────┐
                    │  Ollama (Local LLM)  │
                    └─────────────────────┘
```

### Components at a Glance

| Component          | Role                                              | Container |
|--------------------|---------------------------------------------------|-----------|
| **API Server**     | REST API for uploads, status, queries, auth       | Yes       |
| **Frontend**       | Dashboard: upload panel, graph explorer, chat UI  | Nginx     |
| **Worker Pool**    | PDF parsing → KG construction async jobs          | Yes       |
| **PostgreSQL**     | Relational data: users, files, metadata, tasks    | Yes       |
| **Neo4j**          | Graph database storing entities, relations, props | Yes       |
| **Embedding Store**| Vector embeddings for semantic similarity search  | Qdrant    |
| **Ollama**         | Host a local LLM (Llama 3, Mistral, etc.)        | Yes       |
| **Nginx**          | Reverse proxy, TLS termination, static hosting    | Yes       |
| **SFTP Server**    | Existing SFTP for bulk file drops                 | Yes (existing) |

---

## 3. Service Details

### 3.1 API Server (`api-service`)

A FastAPI application that exposes:

| Endpoint                | Method | Description                                      |
|-------------------------|--------|--------------------------------------------------|
| `/api/auth/login`       | POST   | JWT-based authentication                         |
| `/api/auth/register`    | POST   | User registration (admin-controlled)             |
| `/api/files/upload`     | POST   | Upload PDF (multipart); enqueues a parse task    |
| `/api/files/<id>`       | GET    | File metadata & processing status                |
| `/api/files/<id>/cancel`| DELETE | Cancel an in-progress or queued parse task       |
| `/api/files`            | GET    | List uploaded files with filters                 |
| `/api/graph/query`      | POST   | Submit a natural-language query                  |
| `/api/graph/query/<id>` | GET    | Retrieve query result & context (for long runs)  |
| `/api/graph/explore`    | GET    | Browse graph topology: nodes, edges, subgraphs   |
| `/api/schedule/list`    | GET    | List scheduled parse jobs                        |
| `/api/schedule/create`  | POST   | Create a recurring parse schedule                |
| `/api/schedule/<id>`    | DELETE | Delete a schedule                                |
| `/api/admin/users`      | GET/POST| User management                                  |

**Features:**
- JWT auth via `python-jose` / `passlib` with bcrypt password hashing
- File upload size limits, content-type validation (PDF only)
- Task queuing via Redis (or PostgreSQL backend with `sqlalchemy`)
- Streaming response for long-running queries (Server-Sent Events or WebSocket)

**Dependencies (additions to existing):**
```text
# api-service/requirements.txt
fastapi==0.115.0
uvicorn[standard]==0.32.0
pydantic==2.9.0
sqlalchemy[asyncio]==2.0.35
aiosqlite==0.20.0          # or psycopg[binary]==3.2.0 for pg
python-jose[cryptography]==3.3.0
passlib[bcrypt]==1.7.4
httpx==0.27.2
sse-starlette==2.1.3
structlog==24.4.0
```

### 3.2 Worker Pool (`worker-service`)

Background workers that consume parse jobs from a task queue and execute:

1. **PDF Text Extraction** — `pdfplumber` / `pypdf` for layout-aware text + `PyMuPDF` (fitz) for embedded metadata
2. **Entity/Relation Extraction** — Run via prompt to the local LLM or use a specialized NLP pipeline (`spaCy`, `snorkel`, `flare-architect`)
3. **Embedding Generation** — Sentence transformers (`sentence-transformers` or Ollama `/api/embeddings`)
4. **Graph Writing** — Write triples/relations into Neo4j via `py2neo` or Bolt driver
5. **Vector Indexing** — Store embeddings in Qdrant for semantic retrieval

```text
# worker-service/requirements.txt
celery[redis]==5.4.0
pdfplumber==0.11.3
PyMuPDF==1.24.0
spacy==3.8.0
flare-architect==2.0.0    # or custom extraction pipeline
sentence-transformers==3.2.0
py2neo==2021.2.4
qdrant-client==1.9.0
ollama==0.3.0             # HTTP client for Ollama
```

### 3.3 Frontend (`frontend`)

React + TypeScript application:

| Section        | Description                                           |
|----------------|-------------------------------------------------------|
| **Upload**     | Drag-and-drop PDF upload; show queue status           |
| **Graph Explorer** | Force-directed graph view (Cytoscape.js / Sigma.js) |
| **Query Chat**  | Conversational interface for natural-language queries  |
| **Schedules**   | Create/manage cron-like parse schedules               |
| **Settings**    | Admin: user management, LLM config, connection URIs  |

Built with Vite, served by Nginx.

### 3.4 Database Services

#### PostgreSQL
- `users` — id, username, email, password_hash, role, created_at
- `files` — id, filename, size, mimetype, upload_date, user_id, status (pending/processing/complete/error), source_path
- `parse_tasks` — id, file_id, status, schedule_id, started_at, finished_at, progress_pct
- `schedules` — id, name, cron_expression, enabled, last_run, next_run

#### Neo4j
Schema:
```cypher
(:File {id, filename, source_url, uploaded_at})
(:Document {id, title, page_count, text_chunk_id, chunk_index})
(:Entity {name, type, description, confidence, metadata_json})
(:Relation {type, strength, context})

(:File)-[:CONTAINS]->(:Document)
(:Document)-[:HAS_ENTITY]->(:Entity)
(:Entity)-[:RELATED_TO {type, strength}]->(:Entity)
```

Embeddings table (PostgreSQL `pgvector` extension or Qdrant):
- `entity_embedding(entity_id, vector)`

#### Qdrant (or pgvector)
- Collections: `document_vectors`, `entity_vectors`
- Payloads carry document/file ID, entity name/type for filtering

### 3.5 LLM Service (`ollama`)

Hosted via the official Ollama Docker image. Supports:
- `/api/chat` — Chat completions (RAG query generation)
- `/api/embeddings` — Embedding generation for new documents/entities
- Model flexibility: user picks model (Llama 3.1 8B, Mistral Small 3, Phi-3, etc.)

Recommended model for knowledge graph tasks: **Mistral-Small-24B-Instruct-2501** or **Llama-3.1-70B** (if hardware permits).

### 3.6 SFTP Service (`sftp-server`)

Reuses and extends the existing codebase in `src/fileshare/main.py`:
- Adds watch-based file discovery (watchfiles) to auto-enqueue new PDFs from the share directory
- Maintains backward compatibility with the current env-var-driven config

---

## 4. Knowledge Graph Construction Pipeline

```
PDF Upload ──▶ SFTP / API
              │
              ▼
         [Queue: Parse Task]
              │
    ┌─────────┼─────────┐
    ▼         ▼         ▼
 Extract   Parse     Validate
 Text      Layout    Schema
 (pdfp-    (tables,  (entity
 lum-      headers,  name/
 ber)      images)   type/conf.)
    │         │         │
    └─────────┼─────────┘
              ▼
       Extract Entities
        & Relations
      (LLM or NLP pip.)
              │
              ▼
     Generate Embeddings
    (sentence-transformer
        s / Ollama)
              │
              ▼
   Write to Neo4j + Qdrant
   (triples, nodes, edges,
     vector indices)
              │
              ▼
         [Queue: Complete]
```

### Graph Extraction Prompt Template (for local LLM)

The worker service sends an extraction prompt to the local Ollama instance. A typical template:

```
You are an expert knowledge graph builder. Extract all entities and their relations from this text.
Respond ONLY as JSON in the following schema:
{
  "entities": [
    {"name": "...", "type": "Person|Organization|Location|Concept|Event|...", "confidence": 0.0-1.0, "description": "..."}
  ],
  "relations": [
    {"source": "entity_name", "target": "entity_name", "type": "...", "strength": 0.0-1.0, "context": "..."}
  ]
}

Text to process:
---
{extracted_text_chunk}
---
```

For complex documents, text is chunked by page or ~2000-word windows with overlap. Each chunk's entities/relations are merged and deduplicated in Neo4j.

### Scheduling System

- Workers use `APScheduler` (or cron via systemd/cron) to poll schedules from PostgreSQL
- Each schedule checks for new files in the share directory (via watch or glob)
- Creates parse tasks and pushes them to the queue with priority/frequency options
- Supports one-time, daily, weekly, monthly, and custom cron expressions

---

## 5. RAG Query Pipeline

When a user submits a natural-language query:

1. **Query Understanding** — Optional LLM call to reformat/enrich the query (entity disambiguation, keyword extraction)
2. **Vector Retrieval** — Embed the query via Ollama; search Qdrant/pgvector for top-K similar entities/documents
3. **Graph Traversal** — Use Cypher queries on Neo4j to pull connected subgraph from retrieved anchors (e.g., 1–2 hop neighborhood)
4. **Context Assembly** — Format the subgraph + text snippets into a prompt with the original query
5. **LLM Generation** — Send to Ollama `/api/chat` for final answer
6. **Response Streaming** — SSE or WebSocket back to the frontend

Prompt template:
```
You are an expert analyst answering questions from a knowledge graph.
Use ONLY the facts provided below. If the answer is not fully supported, state that clearly.

=== Knowledge Graph Context ===
{retrieved_triples and text}

=== Question ===
{user_query}
```

---

## 6. Docker Compose Orchestration

```yaml
# docker-compose.yml (top-level)
services:
  # ─── Infrastructure ────────────────────────────────
  postgres:
    image: postgres:16-alpine
    environment:
      POSTGRES_DB: kg_platform
      POSTGRES_USER: kgadmin
      POSTGRES_PASSWORD_FILE: /run/secrets/db_password
    volumes:
      - pg_data:/var/lib/postgresql/data
      - ./sql/init.sql:/docker-entrypoint-initdb.d/init.sql
    ports: ["5432:5432"]
    secrets: [db_password]
    healthcheck: …

  neo4j:
    image: neo4j:5.21
    environment:
      NEO4J_AUTH: neo4j/kgsecret
      NEO4LABS_PLUGINS: '["graph-data-science"]'
    volumes:
      - neo4j_data:/data
      - ./conf/neo4j/conf.d/:/var/lib/neo4j/conf/import
    ports: ["7474:7474", "7687:7687"]
    healthcheck: …

  qdrant:
    image: qdrant/qdrant:1.9.1
    volumes:
      - qdrant_data:/qdrant/storage
    ports: ["6333:6333"]

  redis:
    image: redis:7-alpine
    command: redis-server --requirepass ${REDIS_PASSWORD}
    ports: ["6379:6379"]

  ollama:
    image: ollama/ollama:latest
    volumes:
      - ollama_data:/root/.ollama
    ports: ["11434:11434"]
    healthcheck: …
    # Pre-load model in post-create hook:
    command: ["ollama", "serve"]

  # ─── Application ───────────────────────────────────
  api-service:
    build: ./src/api-service
    environment:
      DATABASE_URL: postgresql+asyncpg://kgadmin:${DB_PASSWORD}@postgres:5432/kg_platform
      NEO4J_URI: bolt://neo4j:7687
      NEO4J_USER: neo4j
      NEO4J_PASSWORD: kgsecret
      QDRANT_URL: http://qdrant:6333
      REDIS_URL: redis://:${REDIS_PASSWORD}@redis:6379/0
      OLLAMA_URL: http://ollama:11434
      JWT_SECRET_FILE: /run/secrets/jwt_secret
      EMBEDDING_MODEL: ${EMBEDDING_MODEL:-nomic-embed-text}
    depends_on:
      postgres: { condition: service_healthy }
      neo4j:   { condition: service_healthy }
      qdrant:  { condition: service_healthy }
    ports: ["8000:8000"]

  worker-service:
    build: ./src/worker-service
    environment:
      DATABASE_URL: postgresql+asyncpg://kgadmin:${DB_PASSWORD}@postgres:5432/kg_platform
      NEO4J_URI: bolt://neo4j:7687
      NEO4J_USER: neo4j
      NEO4J_PASSWORD: kgsecret
      QDRANT_URL: http://qdrant:6333
      REDIS_URL: redis://:${REDIS_PASSWORD}@redis:6379/0
      OLLAMA_URL: http://ollama:11434
    depends_on:
      postgres: { condition: service_healthy }
      neo4j:   { condition: service_healthy }
      qdrant:  { condition: service_healthy }
      redis:   { condition: service_healthy }
      ollama:  { condition: service_healthy }

  sftp-server:
    build: ./src/fileshare
    environment:
      SFTP_USER: ${SFTP_USER:-kguser}
      SFTP_PASS: ${SFTP_PASS}
      SFTP_DIR: /app/files
    volumes:
      - ./data/shared:/app/files
    ports: ["2222:2222"]

  # Watch new files in shared dir → enqueue parse tasks
  sftp-watcher:
    build: ./src/sftp-watcher
    environment:
      SHARE_DIR: /app/files
      QUEUE_HOST: redis
      QUEUE_PORT: "6379"
      QUEUE_PASSWORD: ${REDIS_PASSWORD}
    volumes:
      - ./data/shared:/app/files

  nginx:
    image: nginx:alpine
    volumes:
      - ./conf/nginx/conf.d/:/etc/nginx/conf.d/
      - frontend_dist:/usr/share/nginx/html
    ports: ["80:80", "443:443"]
    depends_on: [api-service]

  frontend:
    build:
      context: ./src/frontend
      args:
        - VITE_API_URL=/api
    volumes:
      - frontend_dist:/usr/share/nginx/html
```

### Secrets Management

All secrets stored in `./secrets/` (gitignored) and mounted as Docker secrets or passed via `.env`:

| Secret       | Generated By              |
|--------------|---------------------------|
| `db_password`  | `openssl rand -hex 32`   |
| `jwt_secret`   | `openssl rand -hex 32`   |
| `SFTP_PASS`    | Admin-set on first run   |

---

## 7. Directory Structure

```
example_knowledge_graph/
├── docker-compose.yml
├── .env.example
├── .env
├── .gitignore
├── secrets/
│   ├── db_password
│   └── jwt_secret
├── conf/
│   ├── nginx/
│   │   └── conf.d/
│   │       └── default.conf
│   └── neo4j/
│       └── conf.d/
│           └── custom.conf
├── sql/
│   └── init.sql              # DB migrations (init only)
│
├── src/
│   ├── api-service/
│   │   ├── main.py
│   │   ├── requirements.txt
│   │   ├── dockerfile
│   │   ├── app/
│   │   │   ├── __init__.py
│   │   │   ├── main.py             # FastAPI entry point
│   │   │   ├── api/                # Route modules
│   │   │   │   ├── __init__.py
│   │   │   │   ├── auth.py
│   │   │   │   ├── files.py
│   │   │   │   ├── graph.py
│   │   │   │   └── schedules.py
│   │   │   ├── core/               # Config, deps
│   │   │   │   ├── __init__.py
│   │   │   │   ├── config.py
│   │   │   │   └── database.py
│   │   │   ├── models/             # SQLAlchemy ORM
│   │   │   │   ├── __init__.py
│   │   │   │   ├── user.py
│   │   │   │   ├── file.py
│   │   │   │   └── schedule.py
│   │   │   ├── services/           # Business logic
│   │   │   │   ├── __init__.py
│   │   │   │   ├── auth_service.py
│   │   │   │   ├── file_service.py
│   │   │   │   ├── graph_service.py
│   │   │   │   └── rag_service.py
│   │   │   └── utils/
│   │   │       ├── __init__.py
│   │   │       └── pdf_utils.py
│   │   └── tests/
│   │       ├── test_auth.py
│   │       ├── test_files.py
│   │       └── test_graph.py
│   │
│   ├── worker-service/
│   │   ├── main.py
│   │   ├── requirements.txt
│   │   ├── dockerfile
│   │   ├── app/
│   │   │   ├── __init__.py
│   │   │   ├── parser/             # PDF parsing logic
│   │   │   │   ├── __init__.py
│   │   │   │   ├── text_extractor.py
│   │   │   │   └── layout_parser.py
│   │   │   ├── extraction/         # Entity/relation extraction
│   │   │   │   ├── __init__.py
│   │   │   │   ├── entity_extractor.py
│   │   │   │   └── llm_prompter.py
│   │   │   ├── graph_writer/       # Neo4j + Qdrant writes
│   │   │   │   ├── __init__.py
│   │   │   │   ├── neo4j_client.py
│   │   │   │   └── qdrant_client.py
│   │   │   └── worker/
│   │   │       ├── __init__.py
│   │   │       ├── task_queue.py
│   │   │       └── scheduler.py
│   │   └── tests/
│   │       ├── test_parser.py
│   │       └── test_extraction.py
│   │
│   ├── sftp-watcher/              # File-system watcher (new)
│   │   ├── main.py
│   │   ├── requirements.txt
│   │   └── dockerfile
│   │
│   ├── frontend/
│   │   ├── package.json
│   │   ├── tsconfig.json
│   │   ├── vite.config.ts
│   │   ├── index.html
│   │   ├── src/
│   │   │   ├── App.tsx
│   │   │   ├── main.tsx
│   │   │   ├── components/
│   │   │   │   ├── UploadPanel.tsx
│   │   │   │   ├── GraphExplorer.tsx
│   │   │   │   ├── QueryChat.tsx
│   │   │   │   └── ScheduleManager.tsx
│   │   │   ├── hooks/
│   │   │   │   ├── useAuth.ts
│   │   │   │   └── useQuerySSE.ts
│   │   │   ├── lib/
│   │   │   │   ├── api.ts
│   │   │   │   └── graph-renderer.ts
│   │   │   └── stores/
│   │   │       ├── authStore.ts
│   │   │       └── graphStore.ts
│   │   └── Dockerfile
│   │
│   └── fileshare/                 # Existing SFTP server (unchanged core)
│       ├── main.py
│       ├── requirements.txt
│       ├── dockerfile
│       ├── .dockerignore
│       ├── files/
│       └── keys/
│
├── data/                          # Persistent volumes mount point
│   └── shared/                    # SFTP share directory
│
├── docs/
│   ├── Plan.md
│   ├── Tasks.md
│   └── Architecture.md
│
└── Readme.md
```

---

## 8. Implementation Phases

### Phase 1 — Foundation (Infrastructure & Data Layer)

| Task | Details | Estimate |
|------|---------|----------|
| Set up PostgreSQL init SQL | Tables for users, files, parse tasks, schedules | 2 days |
| Neo4j graph schema & indexes | Node labels, property indexes, full-text index on entity names | 1 day |
| Qdrant collection setup | `document_vectors` and `entity_vectors` collections with HNSW config | 0.5 day |
| Docker Compose skeleton | Compose file with postgres, neo4j, qdrant, redis, ollama services + health checks | 1 day |
| `.env.example` / secrets setup | Template env vars; instructions for generating secrets | 0.5 day |

### Phase 2 — API Server (Core Backend)

| Task | Details | Estimate |
|------|---------|----------|
| FastAPI app scaffold | App factory, middleware (CORS, logging), config via pydantic-settings | 1 day |
| Auth service | JWT registration/login, password hashing with bcrypt | 1.5 days |
| File upload endpoints | Multipart upload, validation, metadata persistence, enqueue parse task | 2 days |
| File listing & status | Query files by user/status; cancellation support | 1 day |
| Task queue integration | Redis-backed Celery/RQ worker registration & result backend | 1.5 days |

### Phase 3 — Worker Service (PDF → Knowledge Graph)

| Task | Details | Estimate |
|------|---------|----------|
| PDF text extraction | pdfplumber + PyMuPDF pipeline; chunking strategy | 2 days |
| Entity/relation extraction with LLM | Prompt templates, streaming to Ollama, error handling & retries | 3 days |
| Neo4j graph writer | Upsert logic for entities/relations; transaction batching | 1.5 days |
| Embedding generation & vector store | sentence-transformers or Ollama `/embeddings`; Qdrant indexing | 2 days |
| Task result reporting | Update file metadata with extraction counts, status transitions | 0.5 day |

### Phase 4 — Query Service (RAG Pipeline)

| Task | Details | Estimate |
|------|---------|----------|
| Vector search integration | Query embedding + Qdrant/pgvector retrieval; top-K selection | 1.5 days |
| Graph subgraph extraction | Cypher traversal from retrieved anchors; configurable depth/radius | 2 days |
| Context assembly | Format triples, text chunks, and metadata into prompt | 0.5 day |
| LLM chat integration | SSE streaming to frontend; timeout & rate limiting | 1.5 days |
| Graph exploration endpoint | Browse nodes/edges/filters without generating an answer | 1 day |

### Phase 5 — Frontend Dashboard

| Task | Details | Estimate |
|------|---------|----------|
| React app scaffold + auth flow | Login/register, JWT token management (httpOnly cookie or localStorage) | 2 days |
| Upload panel | Drag-and-drop, progress indicators, file list table | 1.5 days |
| Graph explorer | Cytoscape.js force-directed graph; node/edge click handlers | 3 days |
| Query chat UI | Message bubbles, streaming response display, history | 2 days |
| Schedule manager | Table of schedules; CRUD forms with cron input | 1 day |
| Settings / admin | User management, LLM config panel, health check display | 1.5 days |

### Phase 6 — Scheduling & Integration

| Task | Details | Estimate |
|------|---------|----------|
| APScheduler integration in worker | Poll schedules, generate parse tasks for new files | 2 days |
| SFTP watcher service | watchfiles-based hook to auto-detect new PDFs → enqueue | 1.5 days |
| Nginx reverse proxy config | Route `/api/*` → api-service, `/*` → frontend; TLS termination | 0.5 day |
| End-to-end smoke tests | Docker Compose up, upload a test PDF, verify graph creation and query | 2 days |

### Phase 7 — Hardening & Documentation

| Task | Details | Estimate |
|------|---------|----------|
| Input validation & rate limiting | File size limits, content-type checks, API rate limiting middleware | 1 day |
| Error handling & retry logic | Dead-letter queue for failed tasks; exponential backoff | 1.5 days |
| Logging & monitoring | Structured logs, health endpoints, Prometheus metrics (optional) | 1.5 days |
| User guide | README, compose setup instructions, first-run wizard, troubleshooting | 2 days |
| CI/CD pipeline | GitHub Actions for linting, testing, docker build validation | 1 day |

---

## 9. Technology Stack Summary

| Layer           | Choice                            | Rationale                              |
|-----------------|-----------------------------------|----------------------------------------|
| API framework   | FastAPI (Python 3.12+)            | Async-native, auto OpenAPI docs        |
| ORM             | SQLAlchemy 2.x + asyncpg          | Async DB access with type safety       |
| Graph database  | Neo4j 5.x                         | Native graph queries; mature Cypher    |
| Vector store    | Qdrant                            | High-performance ANN; Python SDK       |
| Task queue      | Redis + RQ (or Celery)            | Lightweight, reliable job persistence  |
| LLM host        | Ollama                            | Zero-config local model serving        |
| PDF parsing     | pdfplumber + PyMuPDF              | Layout-aware extraction; metadata      |
| Extraction NLP  | spaCy + flare-architect or LLM prompt | Hybrid: NLP pipelines for speed, LLM for complex reasoning |
| Embeddings      | sentence-transformers (nomic-embed-text) or Ollama built-in models | Open-weight, local, no API dependency |
| Auth            | python-jose + passlib (bcrypt)    | Stateless JWT; bcrypt password hashing  |
| Frontend        | React 18 + TypeScript + Vite      | Modern, fast dev experience             |
| Graph viz       | Cytoscape.js                      | Force-directed rendering with plugins   |
| SSE streaming   | sse-starlette                     | Native async SSE for query results     |
| Reverse proxy   | Nginx                             | Static serving, routing, TLS           |
| Containerization| Docker Compose                    | Single-command orchestration            |

---

## 10. Security Considerations

1. **All services communicate over Docker internal network** — no unnecessary port exposure to host.
2. **Secrets via Docker secrets or `.env` file** (gitignored) — never in environment variables at build time.
3. **PDF validation** — validate magic bytes (`%PDF`), size limits, and use `pdfplumber`'s built-in sanitization before processing to prevent malicious payloads.
4. **SFTP server** — read-only root with chroot-like containment via the existing `ReadOnlySFTPServer`; SSH host key auto-generation.
5. **JWT tokens** — httpOnly cookies for the frontend; short expiration (15 min) with refresh tokens.
6. **Neo4j/Qdrant auth** — enabled in production; at minimum, password-protected bolt and HTTP endpoints.
7. **Ollama model access control** — restrict to authorized models only; prevent prompt injection by sanitizing user inputs before embedding generation.
8. **CORS policies** — configured explicitly for the frontend origin only.

---

## 11. Operational Notes

### Hardware Requirements (minimum)

| Resource     | Minimum      | Recommended    |
|--------------|-------------|----------------|
| CPU          | 4 cores      | 8+ cores       |
| RAM          | 8 GB         | 16–32 GB       |
| Disk         | 20 GB        | 50+ GB (SSD)   |

Ollama's memory needs depend on model size: a 7B model needs ~4 GB VRAM, while 70B needs ~40 GB.

### Scaling Considerations

- **Workers**: Add more `worker-service` replicas; Redis queue handles distribution automatically.
- **API server**: Multiple replicas behind Nginx; stateless design (sessions in JWT, not memory).
- **Neo4j**: Upgrades to Enterprise cluster if write volume exceeds a single instance's throughput.
- **Qdrant**: Use persistent storage mode; scale with read replicas for large vector sets.

### Backup Strategy

| Asset         | Backup Approach                      |
|---------------|--------------------------------------|
| PostgreSQL    | `pg_dump` cron job → object storage  |
| Neo4j         | `neo4j-admin backup` or APOC graph export |
| Qdrant        | Mount a volume for persistent storage; periodic snapshots |
| Shared files  | Existing SFTP share — replicate via rsync |

---

## 12. Open Questions & Decisions Needed

1. **Entity extraction approach** — Use a pre-trained NLP pipeline (spaCy + flare) for speed, or rely entirely on the local LLM for accuracy? Hybrid approach recommended: spaCy for named-entity recognition as a first pass, LLM for relation extraction and schema normalization.
2. **Vector store choice** — Qdrant is the default recommendation; if hardware is constrained, `pgvector` can replace it to reduce dependencies.
3. **Auth model** — Open registration (users self-sign up) vs. admin-provisioned accounts only? Admin-controlled default with an "open mode" toggle.
4. **Multi-tenancy** — Should users have isolated knowledge graphs? Phase 1 supports single tenant; schema adds `tenant_id` for future multi-tenancy.
5. **Model management** — How will models be updated/reloaded in Ollama? Admin API via `curl` or a dedicated admin UI endpoint?