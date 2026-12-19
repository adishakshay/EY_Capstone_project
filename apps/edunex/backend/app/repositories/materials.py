"""Course material content store + RAG corpus bridge.

Typed or uploaded material text is stored verbatim in
smart_education.education.app_material_content (the readable copy for
students), and chunked into rag_catalog.documents.document_chunks so the
existing delta-sync vector index (rag_catalog.documents.document_index)
learns it — the AI Learning Assistant then retrieves it through the
unchanged rag.py pipeline, matching file_name = document_name.
"""

from __future__ import annotations

import hashlib
import logging
from datetime import datetime, timezone

from app.core import db

log = logging.getLogger("edunex.materials")

CONTENT_TABLE = "smart_education.education.app_material_content"
CHUNKS_TABLE = "rag_catalog.documents.document_chunks"
MAX_WORDS = 10_000_000
CHUNK_CHAR_SIZE = 1800
MAX_INDEX_CHUNKS = 500  # guard: index at most ~900 KB per material


def ensure_content_table() -> None:
    """Idempotently create the content table (lazy, like the log tables)."""
    db.execute(
        f"CREATE TABLE IF NOT EXISTS {CONTENT_TABLE} ("
        "material_id STRING NOT NULL, content STRING NOT NULL, "
        "word_count BIGINT, created_by STRING, created_at TIMESTAMP)"
    )


def count_words(content: str) -> int:
    return len(content.split())


def save_content(material_id: str, content: str, created_by: str) -> int:
    """Store the full text; returns the word count."""
    ensure_content_table()
    words = count_words(content)
    db.execute(
        f"INSERT INTO {CONTENT_TABLE} "
        "(material_id, content, word_count, created_by, created_at) "
        "VALUES (?, ?, ?, ?, ?)",
        (material_id, content, words, created_by, datetime.now(timezone.utc)),
    )
    return words


def get_content(material_id: str) -> dict | None:
    ensure_content_table()
    rows = db.execute(
        f"SELECT material_id, content, word_count, created_by, created_at "
        f"FROM {CONTENT_TABLE} WHERE material_id = ?",
        (material_id,),
    )
    keys = ("material_id", "content", "word_count", "created_by", "created_at")
    return dict(zip(keys, rows[0])) if rows else None


def index_for_rag(material_id: str, file_name: str, content: str) -> bool:
    """Chunk the material and insert the chunks into the delta-sync corpus.

    The vector index picks the rows up automatically. Soft-fails (returns
    False) when the app principal lacks INSERT rights on the chunks table
    so material creation still succeeds; retrieval catches up once the
    grant exists.
    """
    file_hash = hashlib.md5(content.encode("utf-8")).hexdigest()
    chunks = [
        content[i : i + CHUNK_CHAR_SIZE]
        for i in range(0, len(content), CHUNK_CHAR_SIZE)
    ] or [content]
    if len(chunks) > MAX_INDEX_CHUNKS:
        log.warning(
            "material %s: indexing first %s of %s chunks",
            material_id, MAX_INDEX_CHUNKS, len(chunks),
        )
        chunks = chunks[:MAX_INDEX_CHUNKS]
    now = datetime.now(timezone.utc)
    statements = [
        (
            f"INSERT INTO {CHUNKS_TABLE} (chunk_id, document_id, document_name, "
            "file_hash, page_number, chunk_number, chunk_text, chunk_length, "
            "source_path, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                f"{material_id}_c{n}", material_id, file_name, file_hash,
                None, n, chunk, len(chunk), f"edunex/{file_name}", now,
            ),
        )
        for n, chunk in enumerate(chunks, start=1)
    ]
    try:
        db.execute_all(statements)
        return True
    except Exception:
        log.exception("RAG chunk insert failed for material %s", material_id)
        return False
