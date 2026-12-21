"""Supabase pgvector policy retrieval and thread-isolated semantic memory. No offline fallback."""
import hashlib
from functools import lru_cache
from app.config import settings
from app.db import connect
DIM = 1024

@lru_cache(maxsize=1)
def gemini_client():
    from google import genai
    if not settings.gemini_api_key:
        raise RuntimeError('GEMINI_API_KEY is required')
    return genai.Client(api_key=settings.gemini_api_key)

def embedding(text):
    from google.genai import types
    r = gemini_client().models.embed_content(model=settings.gemini_embed_model, contents=text,
        config=types.EmbedContentConfig(output_dimensionality=DIM))
    vector = list(r.embeddings[0].values)
    if len(vector) != DIM:
        raise RuntimeError('Embedding dimension mismatch')
    return vector

def _lit(vector):
    return '[' + ','.join(f'{x:.8f}' for x in vector) + ']'

@lru_cache(maxsize=1)
def ensure_schema():
    with connect() as c:
        # Serialize schema creation across cold-start instances (same key as db.init).
        c.execute('SELECT pg_advisory_xact_lock(778811)')
        c.execute('CREATE EXTENSION IF NOT EXISTS vector')
        c.execute(f'''CREATE TABLE IF NOT EXISTS vector_memories(
            id TEXT PRIMARY KEY,
            namespace TEXT NOT NULL,
            thread_id TEXT,
            text TEXT NOT NULL,
            embedding vector({DIM}) NOT NULL,
            updated_at TIMESTAMPTZ DEFAULT now())''')
        c.execute('CREATE INDEX IF NOT EXISTS vector_memories_lookup ON vector_memories(namespace, thread_id)')
    return True

def seed_policies(docs):
    ensure_schema()
    with connect() as c:
        rows = c.execute('SELECT id, text FROM vector_memories WHERE namespace=%s',
                         ('company-policy',)).fetchall()
    existing = {r['id']: r['text'] for r in rows}
    pending = []
    for doc in docs:
        content = f"{doc['title']}\n{doc['body']}"
        if existing.get(f"policy:{doc['id']}") != content:
            pending.append((f"policy:{doc['id']}", content))
    if not pending:
        return {'indexed': 0, 'skipped': len(docs), 'namespace': 'company-policy'}
    vectors = [(pid, content, embedding(content)) for pid, content in pending]
    with connect() as c:
        for pid, content, vector in vectors:
            c.execute('INSERT INTO vector_memories(id,namespace,text,embedding) VALUES(%s,%s,%s,%s::vector) '
                      'ON CONFLICT(id) DO UPDATE SET text=EXCLUDED.text, embedding=EXCLUDED.embedding, updated_at=now()',
                      (pid, 'company-policy', content, _lit(vector)))
    return {'indexed': len(pending), 'skipped': len(docs) - len(pending), 'namespace': 'company-policy'}

def search_policies(question, top_k=4):
    ensure_schema()
    with connect() as c:
        rows = c.execute('SELECT text FROM vector_memories WHERE namespace=%s '
                         'ORDER BY embedding <=> %s::vector LIMIT %s',
                         ('company-policy', _lit(embedding(question)), top_k)).fetchall()
    return [r['text'] for r in rows]

def upsert_fact(thread_id, key, value):
    """Stable vector ID overwrites old preference when updated; scoped by thread."""
    ensure_schema()
    text = f'{key}: {value}'
    vector_id = hashlib.sha256(f'{thread_id}:{key}'.encode()).hexdigest()
    with connect() as c:
        c.execute('INSERT INTO vector_memories(id,namespace,thread_id,text,embedding) VALUES(%s,%s,%s,%s,%s::vector) '
                  'ON CONFLICT(id) DO UPDATE SET text=EXCLUDED.text, embedding=EXCLUDED.embedding, updated_at=now()',
                  (vector_id, 'customer-memory', thread_id, text, _lit(embedding(text))))

def search_memories(thread_id, question, top_k=5):
    ensure_schema()
    with connect() as c:
        rows = c.execute('SELECT text FROM vector_memories WHERE namespace=%s AND thread_id=%s '
                         'ORDER BY embedding <=> %s::vector LIMIT %s',
                         ('customer-memory', thread_id, _lit(embedding(question)), top_k)).fetchall()
    return [r['text'] for r in rows]
