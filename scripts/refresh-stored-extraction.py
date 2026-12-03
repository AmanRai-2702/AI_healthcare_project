"""Re-parse stored extraction text locally. Preserve original derived outputs before correction."""
from pathlib import Path
import subprocess
import sys
import json
from datetime import datetime,timezone
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'backend'))
from sqlalchemy import select
from app.db.session import SessionLocal
from app.models import Analysis
worker='''
import json,sys
from pathlib import Path
sys.path.insert(0,str(Path.cwd()/'ai-service'))
from app.document_processing.medical_extraction import extract_medical_findings
texts=json.load(sys.stdin)
print(json.dumps([extract_medical_findings(t) for t in texts]))
'''
with SessionLocal() as db:
    rows=[row for row in db.scalars(select(Analysis).where(Analysis.status=='completed')) if (row.result_data or {}).get('method')=='rule_based' and (row.result_data or {}).get('extraction_version',1)<2 and (row.result_data or {}).get('text')]
    if not rows:
        raise SystemExit('No older parser results require correction.')
    parsed=subprocess.run([sys.executable,'-c',worker],input=json.dumps([r.result_data['text'] for r in rows]),text=True,encoding='utf-8',capture_output=True,cwd=root,check=True)
    findings=json.loads(parsed.stdout)
    backup=root/'.demo-private'/('parser-v1-backup-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
    backup.parent.mkdir(exist_ok=True)
    backup.write_text(json.dumps([{'analysis_id':str(r.id),'model_name':r.model_name,'summary':r.summary,'result_data':r.result_data} for r in rows],ensure_ascii=False),encoding='utf-8')
    for row,result in zip(rows,findings):
        row.result_data={**row.result_data,'findings':result,'extraction_version':2}
        row.summary=f'Document text available; {len(result)} explicit measurement(s) recognized by parser v2. Non-patient documents do not establish patient results.'
    db.commit()
    print('Corrected older automatic extraction outputs:',len(rows))
    print('Original outputs were backed up locally. Source documents and accounts were unchanged.')
