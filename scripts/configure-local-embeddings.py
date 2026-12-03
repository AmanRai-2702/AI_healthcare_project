from pathlib import Path
import sys
sys.path.insert(0,str(Path('ai-service').resolve()))
from sentence_transformers import SentenceTransformer
root=Path.home()/'.cache/huggingface/hub/models--sentence-transformers--all-MiniLM-L12-v2/snapshots'
snapshots=list(root.iterdir()) if root.is_dir() else []
if not snapshots:
    raise SystemExit('No complete cached embedding model found.')
model=SentenceTransformer(str(snapshots[0]),local_files_only=True)
vectors=model.encode(['Glucose 95 mg/dL','blood glucose result'],normalize_embeddings=True)
assert vectors.shape[0]==2
print('PASS cached MiniLM-L12 semantic embeddings:',vectors.shape)
from dotenv import set_key
config=Path('ai-service/.env')
set_key(config,'RAG_EMBEDDING_MODE','sentence_transformer')
set_key(config,'EMBEDDING_MODEL',str(snapshots[0]))
print('Configured existing local embedding model; no model download required.')
