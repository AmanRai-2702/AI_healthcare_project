"""Patient/approved-doctor overview of source-preserving multimodal evidence."""
from uuid import UUID
from fastapi import APIRouter,Depends
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.deps import get_current_user
from app.db.session import get_db
from app.models import Analysis,Document,User
from app.services.access_service import patient_access
from app.services.audit_service import audit_read

router=APIRouter(tags=['Evidence overview'])


@router.get('/patients/{patient_id}/overview')
def overview(patient_id:UUID,user:User=Depends(get_current_user),db:Session=Depends(get_db)):
    patient_access(db,user,patient_id)
    rows=list(db.execute(select(Analysis,Document).join(Document).where(Document.patient_id==patient_id,Analysis.status=='completed').order_by(Analysis.created_at.desc()).limit(100)))
    measurements,imaging,sources=[],[],[]
    for analysis,document in rows:
        reference={'analysis_id':str(analysis.id),'document_id':str(document.id),'filename':document.original_filename,
                   'date':document.clinical_date.isoformat() if document.clinical_date else None}
        data=analysis.result_data or {}
        sources.append({**reference,'model':analysis.model_name,'summary':analysis.summary})
        for finding in data.get('findings',[]):
            if isinstance(finding,dict):
                measurements.append({**finding,**reference})
        if data.get('predicted_class'):
            imaging.append({**reference,'label':data['predicted_class'],'confidence':data.get('confidence'),'experimental':True})
    audit_read(db,user.id,'overview.read','patient',patient_id)
    return {'method':'evidence_level_aggregation','measurements':measurements,'imaging':imaging,'sources':sources,
            'notice':'Source-preserving evidence summary, not trained multimodal fusion. Different values may refer to different dates. No diagnosis or reference range is inferred.'}
