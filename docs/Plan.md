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
| **Embedding Store**| Vector embeddings for semantic similarity search  | postgres/pg_vector    |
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

| Task | Description | Estimated Time |
|------|-------------|----------------|
| PDF text extraction | pdfplumber + PyMuPDF pipeline; chunking strategy | 2 days |
| Hybrid entity/relation extraction | spaCy NER first pass; Ollama relation extraction and schema normalization; JSON validation and retries | 3 days |
| Neo4j graph writer | Upsert logic for entities/relations; transaction batching | 1.5 days |
| Embedding generation & vector store | sentence-transformers or Ollama `/embeddings`; pg_vector indexing | 2 days |
| Task result reporting | Update file metadata with extraction counts, status transitions | 0.5 day |

```text
# worker-service/requirements.txt
celery[redis]==5.4.0
pdfplumber==0.11.3
PyMuPDF==1.24.0
spacy==3.8.0
sentence-transformers==3.2.0
py2neo==2021.2.4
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

Embeddings table (PostgreSQL `pgvector` extension):
- `entity_embedding(entity_id, vector)`

#### pgvector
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
 Text      Layout    Input
 (pdfp-    (tables,  Schema
 lum-      headers,  (chunk
 ber)      images)   boundaries)
    │         │         │
    └─────────┼─────────┘
              ▼
    spaCy Named-Entity Recognition
      (first-pass candidate entities)
              │
              ▼
      Ollama LLM Processing
  (relations + schema normalization)
              │
              ▼
  Merge, Canonicalize, Validate & Deduplicate
              │
              ▼
     Generate Embeddings
    (sentence-transformers
        / Ollama)
              │
              ▼
   Write to Neo4j + postgres/pg_vector
   (triples, nodes, edges,
     vector indices)
              │
              ▼
         [Queue: Complete]
```

### Hybrid Extraction Process

Each text chunk follows a two-stage extraction process:

1. **spaCy first pass** — Run a supported spaCy model (for example, `en_core_web_sm` or a domain-fine-tuned model) over the chunk to identify and span-mark candidates such as people, organizations, locations, dates, products, and concepts. spaCy supplies deterministic candidate names and coarse types without calling the LLM.
2. **LLM relation and normalization pass** — Send the original chunk plus the spaCy candidate entities to Ollama. The LLM identifies supported relationships between the candidates, discovers any entities missed by spaCy, and maps names and types to the project's canonical schema.
3. **Validation and merge** — Validate the JSON response, reject unsupported relation types or source/target references not present in the normalized entity set, merge aliases and duplicate entities, and assign a final confidence score.
4. **Graph write** — Persist canonical entities and relations to Neo4j. Chunk-level results are merged and deduplicated across the document and across prior documents.

### Graph Extraction Prompt Template (for the local LLM)

The worker sends the extracted text and spaCy first-pass candidates to the local Ollama instance. The LLM must not perform unconstrained entity discovery only: it uses spaCy candidates as anchors and is responsible for relation extraction and schema normalization.

```
You are an expert knowledge graph builder. Using the text and candidate entities below:
1. Extract relations supported by the text.
2. Normalize entity names and aliases to canonical names.
3. Map entity and relation types to the allowed schema.
4. Add entities missed by the first-pass extractor when their type is clear and supported by the text.
5. Do not invent facts that are not present in the text.

Respond ONLY as JSON in the following schema:
{
  "entities": [
    {"name": "canonical name", "aliases": ["..."], "type": "PERSON|ORGANIZATION|LOCATION|CONCEPT|EVENT|PRODUCT|DATE|...", "confidence": 0.0-1.0, "description": "...}
  ],
  "relations": [
    {"source": "canonical entity name", "target": "canonical entity name", "type": "UPPER_SNAKE_CASE relation type", "strength": 0.0-1.0, "context": "...}
  ]
}

spaCy first-pass candidates:
---
{spaCy_entities_with_spans_and_coarse_types}
---

Text to process:
---
{extracted_text_chunk}
---
```

For complex documents, text is chunked by page or ~2000-word windows with overlap. Results are merged by canonical name and aliases, then deduplicated in Neo4j. spaCy provides the low-latency baseline; the LLM call is the smaller, schema-constrained semantic pass for ambiguous entities and relationships.

---

## 5. Implementation Phases

### 5.1 Phase 1: Core Upload & Parsing

- **API:** File upload, status, and query endpoints
- **Worker:** PDF text extraction and parsing
- **DB:** PostgreSQL schema + Neo4j graph model
- **Frontend:** Basic upload form + status dashboard

### 5.2 Phase 2: Knowledge Graph & Querying

- **API:** Graph query endpoint, schedule management
- **Worker:** Entity/relation extraction, graph construction
- **DB:** pg_vector integration for semantic search
- **Frontend:** Graph explorer, query chat interface

### 5.3 Phase 3: RAG Pipeline & LLM Integration

- **API:** Enhanced query endpoint for RAG
- **Worker:** Ollama LLM integration for query understanding
- **LLM:** Fine-tuning and prompt engineering
- **Frontend:** Interactive query builder, results visualization

### 5.4 Phase 4: Monitoring, Admin, & Optimization

- **API:** Admin endpoints for user and task management
- **Worker:** Performance monitoring, error handling
- **DB:** Query optimization, indexing strategies
- **Frontend:** Admin dashboard, usage analytics

---

## 6. Technology Summary

- **Frontend:** React, TypeScript, Vite, Nginx
- **API Server:**
  - Python, FastAPI, Uvicorn
  - PostgreSQL, SQLAlchemy
  - Redis (for task queuing)
- **Worker Service:**
  - Python, Celery (or RQ)
  - pdfplumber, PyMuPDF, spaCy
  - sentence-transformers, py2neo
  - Ollama (for LLM access)
- **Databases:**
  - PostgreSQL (with pg_vector)
  - Neo4j (graph database)
- **Other:**
  - Docker, Docker Compose
  - SFTP (for file transfers)
  - JWT (for authentication)

| Extraction NLP  | spaCy NER + Ollama relation/schema pass | Fast, deterministic candidate entities plus an LLM for semantic relations and normalization |

---

## Architectural Decisions

1. **Entity extraction approach** — Decided: use spaCy named-entity recognition for the first pass and the local LLM for relation extraction and schema normalization. spaCy candidates reduce LLM cost and provide stable anchors; Ollama resolves relationships, canonical names, types, and aliases.