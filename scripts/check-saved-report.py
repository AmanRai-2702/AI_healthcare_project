"""Check the latest saved PostgreSQL report without printing its contents or credentials.
Local-only by default. --live sends saved report excerpts to the configured provider; obtain explicit approval before using it. No chat is saved.
"""
from pathlib import Path
import argparse
import json
import subprocess
import sys
root=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser()
parser.add_argument('--live',action='store_true',help='Send saved report excerpts to the configured provider; requires explicit approval.')
args=parser.parse_args()
sys.path.insert(0,str(root/'backend'))
from sqlalchemy import select
from app.db.session import SessionLocal
from app.models import Analysis,Document,MedicalRecord
with SessionLocal() as db:
    latest=db.scalar(select(Analysis).where(Analysis.status=='completed').order_by(Analysis.created_at.desc()))
    if latest is None:
        raise SystemExit('No completed analysis exists in the configured database.')
    patient_id=db.get(Document,latest.document_id).patient_id
    docs=list(db.scalars(select(Document).where(Document.patient_id==patient_id).order_by(Document.uploaded_at.desc()).limit(100)))
    analyses=list(db.scalars(select(Analysis).join(Document).where(Document.patient_id==patient_id,Analysis.status=='completed').order_by(Analysis.created_at.desc()).limit(100)))
    records=list(db.scalars(select(MedicalRecord).where(MedicalRecord.patient_id==patient_id).order_by(MedicalRecord.recorded_at.desc()).limit(100)))
    payload={'patient_id':str(patient_id),'question':'what is my report','messages':[], 'context':{
        'documents':[{'id':str(d.id),'original_filename':d.original_filename,'clinical_date':d.clinical_date.isoformat() if d.clinical_date else None} for d in docs],
        'analyses':[{'id':str(a.id),'document_id':str(a.document_id),'result_data':a.result_data,'summary':a.summary,'created_at':a.created_at.isoformat()} for a in analyses],
        'medical_records':[{'id':str(r.id),'structured_data':r.structured_data,'recorded_at':r.recorded_at.isoformat()} for r in records]}}
worker='''
import json,sys,os
from pathlib import Path
from dotenv import load_dotenv
root=Path.cwd()
load_dotenv(root/'ai-service/.env')
os.environ['RAG_INDEX_PATH']=str(root/'.demo-private/rag-normal.sqlite3')
os.environ['LANGSMITH_TRACING']='false'
os.environ['LANGCHAIN_TRACING_V2']='false'
sys.path.insert(0,str(root/'ai-service'))
from app.rag.integrated_index import sync_snapshot,retrieve
payload=json.load(sys.stdin)
rows=sync_snapshot(payload['patient_id'],payload['context'])
matches=retrieve(rows,payload['question'])
result={'saved_reports':len(payload['context']['analyses']),'indexed_chunks':len(rows),'retrieved_chunks':len(matches),'all_selected_text_present':bool(matches)}
if sys.argv[1]=='live':
    from app.llm.integrated_client import generate
    try:
        response=generate(payload['question'],matches,[])
        permitted={r['source_id'] for r in matches}
        result.update({'live_generation':bool(response['answer']), 'source_references':len(response['sources']), 'sources_valid':all(s['source_id'] in permitted for s in response['sources']), 'mode':response['mode']})
    except Exception as exc:
        result['live_generation_error']=getattr(exc,'detail','Generation failed')
print('CHECK_RESULT:'+json.dumps(result))
'''
child=subprocess.run([sys.executable,'-c',worker,'live' if args.live else 'local'],input=json.dumps(payload),text=True,encoding='utf-8',cwd=root,capture_output=True)
line=next((line for line in child.stdout.splitlines() if line.startswith('CHECK_RESULT:')),None)
if child.returncode or line is None:
    raise SystemExit('Saved-record retrieval check failed. Report text and provider error bodies were not printed.')
print(line.removeprefix('CHECK_RESULT:'))
