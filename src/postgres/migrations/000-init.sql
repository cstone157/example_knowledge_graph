-- Users table
CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    username VARCHAR(255) NOT NULL,
    email VARCHAR(255) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role VARCHAR(255) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Files table
CREATE TABLE IF NOT EXISTS files (
    id SERIAL PRIMARY KEY,
    filename VARCHAR(255) NOT NULL,
    size BIGINT NOT NULL,
    mimetype VARCHAR(255) NOT NULL,
    upload_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    user_id INT NOT NULL,
    status VARCHAR(255) NOT NULL,
    source_path VARCHAR(255) NOT NULL,
    progress_pct INT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id)
);

-- Parse tasks table
CREATE TABLE IF NOT EXISTS parse_tasks (
    id SERIAL PRIMARY KEY,
    file_id INT NOT NULL,
    status VARCHAR(255) NOT NULL,
    schedule_id INT NOT NULL,
    started_at TIMESTAMP,
    finished_at TIMESTAMP,
    error_msg TEXT,
    metadata_json JSONB,
    FOREIGN KEY (file_id) REFERENCES files(id)
);

-- Schedules table
CREATE TABLE IF NOT EXISTS schedules (
    id SERIAL PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    cron_expression VARCHAR(255) NOT NULL,
    share_dir VARCHAR(255) NOT NULL,
    enabled BOOLEAN NOT NULL,
    last_run TIMESTAMP,
    next_run TIMESTAMP,
    created_by INT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (created_by) REFERENCES users(id)
);


-- Add tsvector column for full-text search on files table
ALTER TABLE files ADD COLUMN IF NOT EXISTS search_vector tsvector
GENERATED ALWAYS AS (
    to_tsvector('english', coalesce(filename, '') || ' ' || coalesce(mimetype, ''))
) STORED;

-- Create GIN index on the search_vector column for efficient full-text search
CREATE INDEX IF NOT EXISTS idx_files_search_vector ON files USING GIN (search_vector);

CREATE TABLE IF NOT EXISTS entity_embeddings (
    id SERIAL PRIMARY KEY,
    entity_id INT NOT NULL,
    vector FLOAT8[] NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (entity_id) REFERENCES files(id)
);

CREATE TABLE IF NOT EXISTS document_vectors (
    id SERIAL PRIMARY KEY,
    document_id INT NOT NULL,
    vector FLOAT8[] NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (document_id) REFERENCES files(id)
);

CREATE TABLE IF NOT EXISTS entity_vectors (
    id SERIAL PRIMARY KEY,
    entity_id INT NOT NULL,
    vector FLOAT8[] NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (entity_id) REFERENCES files(id)
);
