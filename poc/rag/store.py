"""The vector store: PostgreSQL with the pgvector extension.

One table, chunk, with the text and its embedding. An HNSW index makes "the k nearest
embeddings to this one" fast; <=> is pgvector's cosine distance (0 = same direction,
larger = less alike). PG_DSN says where the database is; the default is the container
of the Stage 2 steps on 127.0.0.1:5433.
"""
import os
from dataclasses import dataclass

import psycopg
from pgvector.psycopg import register_vector

from .chunk import Chunk
from .embed import DIMS

DEFAULT_DSN = "host=127.0.0.1 port=5433 user=postgres password=poc dbname=postgres"


@dataclass(frozen=True)
class Hit:
    id: str
    section_key: str
    text: str
    distance: float


def connect() -> psycopg.Connection:
    conn = psycopg.connect(os.environ.get("PG_DSN", DEFAULT_DSN), autocommit=True)
    conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
    register_vector(conn)  # lets psycopg send and receive numpy vectors
    return conn


def rebuild(conn: psycopg.Connection, chunks: list[Chunk], vectors: list) -> None:
    """Replace the whole table: the manuals are small, so a full rebuild is simpler than updates."""
    conn.execute("DROP TABLE IF EXISTS chunk")
    conn.execute(f"""CREATE TABLE chunk (
        id text PRIMARY KEY, section_key text NOT NULL, body text NOT NULL,
        embedding vector({DIMS}) NOT NULL)""")
    with conn.cursor() as cur:
        cur.executemany("INSERT INTO chunk VALUES (%s, %s, %s, %s)",
                        [(c.id, c.section_key, c.text, v) for c, v in zip(chunks, vectors)])
    conn.execute("CREATE INDEX ON chunk USING hnsw (embedding vector_cosine_ops)")


def search(conn: psycopg.Connection, query_vector, k: int) -> list[Hit]:
    rows = conn.execute(
        "SELECT id, section_key, body, embedding <=> %s AS d FROM chunk ORDER BY d LIMIT %s",
        (query_vector, k)).fetchall()
    return [Hit(r[0], r[1], r[2], float(r[3])) for r in rows]
