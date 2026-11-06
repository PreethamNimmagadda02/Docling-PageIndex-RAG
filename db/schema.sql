CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS documents (
  doc_id      text PRIMARY KEY,
  title       text NOT NULL,
  s3_key      text NOT NULL,            -- original PDF (local path in this build)
  num_pages   int,
  description text,                     -- written by Haiku during ingestion
  tree        jsonb NOT NULL,           -- PageIndex-format tree from the adapter
  created_at  timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE documents ADD COLUMN IF NOT EXISTS created_at timestamptz NOT NULL DEFAULT now();
ALTER TABLE documents ADD COLUMN IF NOT EXISTS category text;   -- the user's own grouping in the library; null: none

CREATE TABLE IF NOT EXISTS pages (
  doc_id    text REFERENCES documents,
  page_no   int,                        -- 1-based, as Docling numbers pages
  markdown  text NOT NULL,              -- block-tagged text served by get_page_content
  image_key text,                       -- pages/{doc_id}/{page_no}.png
  PRIMARY KEY (doc_id, page_no)
);

CREATE TABLE IF NOT EXISTS blocks (
  doc_id  text REFERENCES documents,
  ref     text,                         -- Docling item reference, e.g. '#/texts/42'
  page_no int NOT NULL,
  bbox    real[] NOT NULL,              -- [x0, y0, x1, y1] as fractions of the page, origin top-left
  PRIMARY KEY (doc_id, ref)
);

CREATE TABLE IF NOT EXISTS chunks (
  chunk_id  bigserial PRIMARY KEY,
  doc_id    text REFERENCES documents,
  node_id   text,                       -- tree section of the chunk's first item
  pages     int[],
  refs      text[],                     -- Docling item refs in the chunk (block-level citations)
  text      text NOT NULL,              -- contextualize() output
  embedding vector(384),                -- bge-small-en-v1.5
  tsv       tsvector GENERATED ALWAYS AS (to_tsvector('english', text)) STORED
);
CREATE INDEX IF NOT EXISTS chunks_embedding_hnsw ON chunks USING hnsw (embedding vector_cosine_ops);
CREATE INDEX IF NOT EXISTS chunks_tsv_gin ON chunks USING gin (tsv);
CREATE INDEX IF NOT EXISTS chunks_doc ON chunks (doc_id);

-- Saved chat conversations: the messages (with their citations) are one JSON document, since a conversation is only
-- ever read and written whole. doc_ids are the documents that were pinned; there is no foreign key, so removing a
-- document never touches a conversation (the pin is dropped when it is opened).
CREATE TABLE IF NOT EXISTS conversations (
  conv_id    text PRIMARY KEY,          -- 32 hex characters, made by the UI
  title      text NOT NULL,             -- the first question, shortened, until the chat is named
  named      boolean NOT NULL DEFAULT false,  -- the title was written by Haiku or the user; saving keeps it
  system     text NOT NULL,             -- A, B or C
  doc_ids    text[] NOT NULL DEFAULT '{}',
  messages   jsonb NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS conversations_updated ON conversations (updated_at DESC);
ALTER TABLE conversations ADD COLUMN IF NOT EXISTS named boolean NOT NULL DEFAULT false;  -- tables made before naming
