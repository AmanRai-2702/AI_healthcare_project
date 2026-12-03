from uuid import uuid4
import json
import sqlite3
import httpx
import pytest
from fastapi import HTTPException
from app.rag.integrated_index import sync_snapshot,retrieve
from app.llm import integrated_client as llm
from app.multimodal_fusion.evidence import aggregate


def context(source,text):
    return {'analyses':[{'id':source,'result_data':{'text':text}}]}


@pytest.fixture(autouse=True)
def isolate(monkeypatch,tmp_path):
    monkeypatch.setenv('RAG_INDEX_PATH',str(tmp_path/'index.sqlite3'))
    monkeypatch.setenv('RAG_EMBEDDING_MODE','tfidf')
    monkeypatch.setenv('LLM_PROVIDER','extractive')


def test_snapshot_updates_deletions_and_tenant_isolation(monkeypatch,tmp_path):
    p1,p2,s1,s2=map(str,[uuid4(),uuid4(),uuid4(),uuid4()])
    sync_snapshot(p1,context(s1,'Glucose 95 mg/dL'))
    sync_snapshot(p2,context(s2,'Potassium 4.0 mmol/L'))
    rows=sync_snapshot(p1,context(s1,'Glucose 105 mg/dL'))
    hits=retrieve(rows,'glucose')
    assert '105' in hits[0]['text'] and hits[0]['source_id']==s1
    assert retrieve(rows,'potassium')==[]
    assert sync_snapshot(p1,{})==[]
    with sqlite3.connect(tmp_path/'index.sqlite3') as db:
        assert db.execute('select count(*) from chunks where patient_id=?',(p1,)).fetchone()[0]==0
        assert db.execute('select count(*) from chunks where patient_id=?',(p2,)).fetchone()[0]==1


@pytest.mark.parametrize('question',['what is my report','Explain my report','What does my report mean?','Show my results','Summarize my findings'])
def test_broad_report_requests_retrieve_all_report_sections(question):
    patient,source=map(str,[uuid4(),uuid4()])
    text=('First section: Hemoglobin 13.5 g/dL. ' * 40) + 'Last section: Glucose 95 mg/dL.'
    rows=sync_snapshot(patient,context(source,text))
    matches=retrieve(rows,question)
    assert matches
    assert any('Glucose 95' in m['text'] for m in matches)
    assert all(m['source_id']==source for m in matches)


def test_broad_report_request_does_not_create_evidence():
    assert retrieve([], 'what is my report')==[]


def test_report_followup_uses_previous_user_request_not_assistant_claims():
    patient,source=map(str,[uuid4(),uuid4()])
    rows=sync_snapshot(patient,context(source,'Glucose: 95 mg/dL'))
    messages=[{'role':'user','content':'what is my report'},{'role':'assistant','content':'No supporting evidence'}]
    assert retrieve(rows,'What does it mean?',messages)


def test_missing_llm_key_fails_explicitly(monkeypatch):
    monkeypatch.setenv('LLM_PROVIDER','openrouter')
    monkeypatch.delenv('OPENROUTER_API_KEY',raising=False)
    monkeypatch.delenv('OPENROUTER_MODEL',raising=False)
    matches=[{'source_type':'analysis','source_id':str(uuid4()),'title':'Lab','text':'Glucose 95 mg/dL'}]
    with pytest.raises(HTTPException) as error:
        llm.generate('glucose?',matches,[])
    assert error.value.status_code==503


@pytest.mark.parametrize('answer,status', [('Recorded glucose is 95 mg/dL [1].',200),('Something unsupported [99].',502)])
def test_real_provider_transport_with_mock_http(monkeypatch,answer,status):
    monkeypatch.setenv('LLM_PROVIDER','openrouter')
    monkeypatch.setenv('OPENROUTER_API_KEY','synthetic-key-not-real')
    monkeypatch.setenv('OPENROUTER_MODEL','synthetic-model')
    real_client=httpx.Client
    def handler(request):
        body=json.loads(request.content)
        assert body['model']=='synthetic-model'
        assert '95' in body['messages'][1]['content']
        return httpx.Response(200,json={'choices':[{'message':{'content':answer}}]})
    monkeypatch.setattr(llm.httpx,'Client',lambda **kwargs:real_client(transport=httpx.MockTransport(handler)))
    matches=[{'source_type':'analysis','source_id':str(uuid4()),'title':'Lab','text':'Glucose 95 mg/dL'}]
    if status==200:
        result=llm.generate('glucose?',matches,[])
        assert result['mode']=='openrouter' and result['sources'][0]['source_id']==matches[0]['source_id']
    else:
        with pytest.raises(HTTPException) as error:
            llm.generate('glucose?',matches,[])
        assert error.value.status_code==status


def test_multimodal_evidence_is_preserved_without_invented_diagnosis():
    data={'analyses':[{'id':str(uuid4()),'result_data':{'findings':[{'name':'glucose','value':95,'unit':'mg/dL'}]}},
                      {'id':str(uuid4()),'result_data':{'predicted_class':'pneumonia','confidence':0.8}}]}
    result=aggregate(data)
    assert result['method']=='evidence_level_aggregation'
    assert result['measurements'][0]['value']==95
    assert result['imaging'][0]['experimental'] is True
    assert 'diagnosis' not in result
