"""Persistent, patient-isolated snapshot index for the authorized backend context."""
import json
import os
import sqlite3
import hashlib
from pathlib import Path
from uuid import UUID

from app.rag.chunking import chunk_text


def index_path():
    default = Path(__file__).resolve().parents[3] / '.demo-private' / 'rag-index.sqlite3'
    return Path(os.getenv('RAG_INDEX_PATH', str(default)))


def records_from_context(context):
    records = []
    documents = {str(d['id']): d for d in context.get('documents', [])}
    for kind, key in [('analysis', 'analyses'), ('medical_record', 'medical_records')]:
        for item in context.get(key, [])[:100]:
            source_id = str(UUID(str(item['id'])))
            data = item.get('result_data', {}) if kind == 'analysis' else item.get('structured_data', {})
            doc = documents.get(str(item.get('document_id')), {})
            text = data.get('text', '') if isinstance(data, dict) else ''
            if text and data.get('method') == 'rule_based' and data.get('extraction_version',1) < 2:
                from app.document_processing.medical_extraction import extract_medical_findings
                data = {**data, 'findings':extract_medical_findings(text), 'extraction_version':2}
            metadata_text = json.dumps({k:v for k,v in data.items() if k != 'text'}, ensure_ascii=False) if isinstance(data, dict) else str(data)
            text = '\n'.join(filter(None, [text, metadata_text if metadata_text != '{}' else '', item.get('summary', '')]))
            if not text.strip():
                continue
            for i, chunk in enumerate(chunk_text(text[:100000], chunk_size=1000, overlap=100)):
                records.append({'source_type': kind, 'source_id': source_id, 'chunk': i,
                                'text': chunk, 'date': doc.get('clinical_date') or item.get('recorded_at') or item.get('created_at'),
                                'title': doc.get('original_filename') or item.get('record_type') or 'Saved analysis'})
    return records


def sync_snapshot(patient_id, context):
    """Replace only this patient's bounded snapshot; removed records cannot linger."""
    patient_id = str(UUID(str(patient_id)))
    rows = records_from_context(context)
    for row in rows:
        row['patient_id'] = patient_id
    path = index_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path, timeout=15) as db:
        db.execute('CREATE TABLE IF NOT EXISTS chunks (patient_id TEXT NOT NULL, source_type TEXT NOT NULL, source_id TEXT NOT NULL, ordinal INTEGER NOT NULL, data TEXT NOT NULL, PRIMARY KEY(patient_id,source_type,source_id,ordinal))')
        db.execute('CREATE TABLE IF NOT EXISTS vectors (patient_id TEXT NOT NULL, model TEXT NOT NULL, digest TEXT NOT NULL, vector TEXT NOT NULL, PRIMARY KEY(patient_id,model,digest))')
        db.execute('BEGIN IMMEDIATE')
        db.execute('DELETE FROM chunks WHERE patient_id=?', (patient_id,))
        db.executemany('INSERT INTO chunks VALUES(?,?,?,?,?)', [(patient_id,r['source_type'],r['source_id'],r['chunk'],json.dumps(r)) for r in rows])
        live = {hashlib.sha256(r['text'].encode()).hexdigest() for r in rows}
        stale = [r[0] for r in db.execute('SELECT DISTINCT digest FROM vectors WHERE patient_id=?',(patient_id,)) if r[0] not in live]
        db.executemany('DELETE FROM vectors WHERE patient_id=? AND digest=?',[(patient_id,digest) for digest in stale])
        snapshot = [json.loads(r[0]) for r in db.execute('SELECT data FROM chunks WHERE patient_id=? ORDER BY rowid', (patient_id,))]
    return snapshot


def semantic_vectors(rows, query):
    import numpy as np
    from app.rag.embeddings import create_embeddings
    model = os.getenv('EMBEDDING_MODEL', 'sentence-transformers/all-MiniLM-L6-v2')
    patient_id = rows[0]['patient_id']
    hashes = [hashlib.sha256(r['text'].encode()).hexdigest() for r in rows]
    with sqlite3.connect(index_path(),timeout=15) as db:
        cache = {digest:json.loads(vector) for digest,vector in db.execute('SELECT digest,vector FROM vectors WHERE patient_id=? AND model=?',(patient_id,model))}
    missing = {digest:r['text'] for digest,r in zip(hashes,rows) if digest not in cache}
    if missing:
        encoded = create_embeddings(list(missing.values()))
        cache.update(dict(zip(missing,encoded)))
        with sqlite3.connect(index_path(),timeout=15) as db:
            # A concurrent snapshot may have changed. Store only still-live texts.
            live = {hashlib.sha256(json.loads(r[0])['text'].encode()).hexdigest() for r in db.execute('SELECT data FROM chunks WHERE patient_id=?',(patient_id,))}
            db.executemany('INSERT OR REPLACE INTO vectors VALUES(?,?,?,?)',[(patient_id,model,d,json.dumps(cache[d])) for d in missing if d in live])
    return np.array([cache[d] for d in hashes]), np.array(create_embeddings([query])[0])


def retrieve(rows, question, history=(), top_k=4):
    if not rows:
        return []
    import re
    import numpy as np
    query = question
    # A short follow-up can reuse a prior USER question; assistant text is not evidence.
    if re.search(r'\b(it|that|those|these|its)\b', question, re.I):
        previous = next((m.get('content','') for m in reversed(history) if m.get('role') == 'user'), '')
        query += ' ' + previous[:1000]
    # Broad report requests select available report evidence instead of requiring
    # vocabulary similarity between "my report" and its clinical contents.
    words = re.findall(r'[a-z]+', question.lower())
    generic = {'what','is','are','my','the','this','that','a','an','of','in','on','to','for',
               'please','can','you','tell','me','about','show','explain','read','understand',
               'report','reports','result','results','record','records','latest','recent',
               'medical','lab','blood','test','tests','uploaded','document','documents',
               'say','says','mean','means','does','do','it','give','information','health'}
    general = bool(re.search(r'\b(summarize|summarise|summary|overview|findings|all records)\b', question, re.I))
    general = general or bool(set(words) & {'report','reports','results','records','document','documents'}) and not (set(words) - generic)
    if not general and re.search(r'\b(it|that|those|these|its)\b',question,re.I) and not (set(words)-generic-{'those','these','its'}):
        previous = next((m.get('content','') for m in reversed(history) if m.get('role')=='user'),'')
        general = bool(re.search(r'\b(report|reports|results|records|document|summary|findings)\b',previous,re.I))
    mode = os.getenv('RAG_EMBEDDING_MODE', 'tfidf')
    if mode == 'sentence_transformer':
        matrix, query_vector = semantic_vectors(rows,query)
        scores = matrix @ query_vector
        threshold = float(os.getenv('RAG_SIMILARITY_THRESHOLD', '0.25'))
    elif mode == 'tfidf':
        from sklearn.feature_extraction.text import TfidfVectorizer
        vectorizer = TfidfVectorizer(stop_words='english', ngram_range=(1,2), sublinear_tf=True)
        try:
            matrix = vectorizer.fit_transform([r['text'] for r in rows])
        except ValueError:
            return []
        scores = (matrix @ vectorizer.transform([query]).T).toarray().ravel()
        threshold = 0.001
    else:
        raise ValueError('RAG_EMBEDDING_MODE must be tfidf or sentence_transformer.')
    ordered = list(np.argsort(-scores, kind='stable'))
    if general:
        # Select up to top_k source records, then include their chunks in original
        # reading order. Previously deduplication discarded later report pages.
        source_keys = []
        by_date = sorted(range(len(rows)),key=lambda i: rows[i].get('date') or '',reverse=True)
        for i in by_date:
            key = (rows[i]['source_type'], rows[i]['source_id'])
            if key not in source_keys:
                source_keys.append(key)
            if len(source_keys) == top_k:
                break
        if re.search(r'\b(latest|recent|this)\b',question,re.I):
            source_keys = source_keys[:1]
        candidates = [i for i in range(len(rows)) if (rows[i]['source_type'],rows[i]['source_id']) in source_keys]
        # Round-robin sources so a long report cannot crowd out all other records.
        candidates.sort(key=lambda i:(rows[i]['chunk'],source_keys.index((rows[i]['source_type'],rows[i]['source_id']))))
        return [{**rows[i],'score':float(scores[i])} for i in candidates[:12]]
    if re.search(r'\blatest\b', question, re.I):
        ordered.sort(key=lambda i: rows[i].get('date') or '', reverse=True)
    selected, seen = [], set()
    for i in ordered:
        row = rows[i]
        key = (row['source_type'], row['source_id'], row['chunk'])
        if key in seen or (not general and scores[i] < threshold):
            continue
        selected.append({**row, 'score': float(scores[i])})
        seen.add(key)
        if len(selected) == top_k:
            break
    return selected
