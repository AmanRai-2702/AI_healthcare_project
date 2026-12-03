"""Synthetic end-to-end verification through real HTTP endpoints and AI processing."""
import hashlib
import secrets
import subprocess
import sys
import json
from io import BytesIO
from uuid import uuid4

import httpx


def smoke(base_url, service_env=None, project_root=None):
    with httpx.Client(base_url=base_url, timeout=70, trust_env=False) as client:
        def call(method, path, expected=200, **kwargs):
            response = client.request(method, path, **kwargs)
            if response.status_code != expected:
                # Do not include clinical records, account data, or tokens in failures.
                raise AssertionError(f'{method} {path}: expected {expected}, got {response.status_code}')
            return response

        def account():
            credentials = {'email': f'showcase-{uuid4().hex[:14]}@example.com', 'password': secrets.token_urlsafe(24)}
            call('POST', '/api/v1/auth/register', expected=201, json=credentials)
            login = call('POST', '/api/v1/auth/login', json=credentials).json()
            return login['access_token']

        assert '<div id="root">' in call('GET', '/').text
        call('GET', '/api/v1/patients/me', expected=401)
        print('PASS portal and anonymous-access protection', flush=True)
        token = account()
        headers = {'Authorization': 'Bearer ' + token}
        patient = call('GET', '/api/v1/patients/me', headers=headers).json()
        prefix = f'/api/v1/patients/{patient["id"]}'
        print('PASS registration, login and authenticated patient profile', flush=True)
        sample = call('GET', '/demo/sample-lab-report.pdf').content
        document = call('POST', prefix + '/documents', expected=201, headers=headers,
                        data={'document_type': 'lab_report'}, files={'file': ('synthetic-lab.pdf', sample, 'application/pdf')}).json()
        doc_id = document['id']
        downloaded = call('GET', f'/api/v1/documents/{doc_id}/download', headers=headers).content
        assert hashlib.sha256(sample).digest() == hashlib.sha256(downloaded).digest()
        print('PASS document persistence and byte-identical authenticated download', flush=True)
        analysis = call('POST', f'/api/v1/documents/{doc_id}/analyses', expected=201, headers=headers, json={'analysis_type': 'nlp'}).json()
        assert analysis['status'] == 'completed'
        assert any(f['name'] == 'glucose' and f['value'] == 95 for f in analysis['result_data']['findings'])
        stored = call('GET', f'/api/v1/analyses/{analysis["id"]}', headers=headers).json()
        assert stored['result_data'] == analysis['result_data']
        print('PASS real PDF extraction, structured measurement extraction and saved analysis retrieval', flush=True)
        overview=call('GET',prefix+'/overview',headers=headers).json()
        assert any(f['name']=='glucose' and f['value']==95 for f in overview['measurements'])
        print('PASS authorized combined evidence overview',flush=True)
        if project_root is not None:
            from PIL import Image,ImageDraw,ImageFont
            image=Image.new('RGB',(1400,400),'white')
            draw=ImageDraw.Draw(image)
            try:
                font=ImageFont.truetype('arial.ttf',38)
            except OSError:
                font=ImageFont.load_default(size=38)
            draw.text((40,40),'SYNTHETIC SOFTWARE TEST - NOT A PATIENT REPORT',fill='black',font=font)
            draw.text((40,140),'Hemoglobin: 13.5 g/dL',fill='black',font=font)
            draw.text((40,240),'Glucose: 95 mg/dL',fill='black',font=font)
            content=BytesIO(); image.save(content,format='PNG')
            scanned=call('POST',prefix+'/documents',expected=201,headers=headers,data={'document_type':'lab_report'},files={'file':('synthetic-scanned-lab.png',content.getvalue(),'image/png')}).json()
            extracted=call('POST',f'/api/v1/documents/{scanned["id"]}/analyses',expected=201,headers=headers,json={'analysis_type':'ocr'}).json()
            assert any(f['name']=='glucose' and f['value']==95 for f in extracted['result_data']['findings'])
            print('PASS real image OCR and saved structured findings',flush=True)
            if (project_root/'ai-service/models/pneumonia_resnet18.pth').is_file():
                gray=BytesIO(); Image.new('RGB',(224,224),'gray').save(gray,format='PNG')
                xray=call('POST',prefix+'/documents',expected=201,headers=headers,data={'document_type':'chest_xray'},files={'file':('synthetic-execution-test-NOT-real-xray.png',gray.getvalue(),'image/png')}).json()
                inferred=call('POST',f'/api/v1/documents/{xray["id"]}/analyses',expected=201,headers=headers,json={'analysis_type':'xray'}).json()
                assert inferred['status']=='completed' and set(inferred['result_data']['probabilities'])=={'normal','pneumonia'}
                print('PASS actual X-ray checkpoint through HTTP; synthetic input verifies execution only',flush=True)
        chat = call('POST', '/api/v1/chat', headers=headers, json={'message': 'What is my glucose value?'}).json()
        assert '95' in chat['message']['content']
        known_analyses=call('GET',prefix+'/documents',headers=headers).json()
        valid_ids=set()
        for doc in known_analyses:
            valid_ids.update(a['id'] for a in call('GET',f'/api/v1/documents/{doc["id"]}/analyses',headers=headers).json())
        assert chat['message']['source_references'] and all(s['source_id'] in valid_ids for s in chat['message']['source_references'])
        history = call('GET', f'/api/v1/chat/conversations/{chat["conversation_id"]}', headers=headers).json()
        assert len(history['messages']) == 2
        print('PASS evidence-linked chat and persisted conversation', flush=True)
        call('POST', prefix + '/history', expected=201, headers=headers, json={'patient_id':patient['id'], 'record_type':'other', 'structured_data':{'note':'Synthetic follow-up note'}})
        assert call('GET', prefix + '/history', headers=headers).json()['total_records'] >= 1
        report = call('POST', prefix + '/reports', expected=201, headers=headers).json()
        assert call('GET', f'/api/v1/reports/{report["id"]}/download', headers=headers).content.startswith(b'%PDF')
        print('PASS medical history persistence and generated PDF download', flush=True)
        if service_env is not None and project_root is not None:
            credentials = {'email':f'doctor-{uuid4().hex[:14]}@example.com', 'password':secrets.token_urlsafe(24)}
            bootstrap = ('import sys,json; from app.db.session import SessionLocal; from app.models import User,Doctor; '
                         'from app.core.security import hash_password; c=json.load(sys.stdin); '
                         'db=SessionLocal(); u=User(email=c["email"],password_hash=hash_password(c["password"]),role="doctor"); '
                         'db.add(u); db.flush(); db.add(Doctor(user_id=u.id)); db.commit(); db.close()')
            subprocess.run([sys.executable,'-c',bootstrap],input=json.dumps(credentials),text=True,cwd=project_root/'backend',env=service_env,check=True)
            doctor_token=call('POST','/api/v1/auth/login',json=credentials).json()['access_token']
            doctor={'Authorization':'Bearer '+doctor_token}
            relation=call('POST','/api/v1/doctors/me/patient-requests',expected=201,headers=doctor,json={'patient_id':patient['id']}).json()
            call('GET',f'/api/v1/documents/{doc_id}/download',expected=404,headers=doctor)
            call('PUT',f'/api/v1/patients/me/doctor-requests/{relation["id"]}',headers=headers,json={'status':'active'})
            assert call('GET','/api/v1/doctors/me/patients',headers=doctor).json()['total']>=1
            call('GET',f'/api/v1/documents/{doc_id}/download',headers=doctor)
            call('PUT',f'/api/v1/patients/me/doctor-requests/{relation["id"]}',headers=headers,json={'status':'revoked'})
            call('GET',f'/api/v1/documents/{doc_id}/download',expected=404,headers=doctor)
            print('PASS real doctor login, patient approval and access revocation',flush=True)
        other_token = account()
        other = {'Authorization': 'Bearer ' + other_token}
        call('GET', f'/api/v1/documents/{doc_id}/download', expected=404, headers=other)
        call('GET', f'/api/v1/analyses/{analysis["id"]}', expected=404, headers=other)
        call('GET', f'/api/v1/chat/conversations/{chat["conversation_id"]}', expected=404, headers=other)
        call('GET',prefix+'/overview',expected=404,headers=other)
        empty = call('POST', '/api/v1/chat', headers=other, json={'message': 'What is my glucose?'}).json()
        assert not empty['message']['source_references']
        print('PASS isolation between patients for documents, analyses, conversations and evidence', flush=True)
        print('ALL SHOWCASE HTTP CHECKS PASSED', flush=True)
