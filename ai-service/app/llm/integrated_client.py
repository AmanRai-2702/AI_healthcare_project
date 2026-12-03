"""Explicit provider configuration and bounded, sanitized HTTP failures."""
import json
import os
import re
import httpx
from fastapi import HTTPException
from app.rag.prompts import SYSTEM_PROMPT


def configuration():
    provider = os.getenv('LLM_PROVIDER', 'extractive').lower()
    if provider not in ('extractive', 'openrouter', 'gemini'):
        raise ValueError('LLM_PROVIDER must be extractive, openrouter or gemini.')
    prefix = provider.upper()
    return provider, os.getenv(prefix + '_API_KEY', ''), os.getenv(prefix + '_MODEL', '')


def generate(question, matches, history):
    provider, key, model = configuration()
    sources = [{'source_type':r['source_type'], 'source_id':r['source_id'], 'title':r['title'], 'excerpt':r['text']} for r in matches]
    if not matches:
        return {'answer':'No supporting evidence was found in your available analyzed records. Upload/analyze the relevant report or ask about a recorded measurement.', 'sources':[], 'mode':provider}
    if provider == 'extractive':
        answer = 'Retrieved evidence (TF-IDF/embedding search; no generative model):\n\n' + '\n\n'.join(f'[{i+1}] {r["text"]}' for i,r in enumerate(matches))
        return {'answer':answer + '\n\nExtracted records require clinician review; this is not a diagnosis.', 'sources':sources, 'mode':'extractive'}
    if not key or not model:
        raise HTTPException(503, f'Configure {provider.upper()}_API_KEY and {provider.upper()}_MODEL in ai-service/.env. No generated answer was produced.')
    evidence = [{'citation':i+1, 'date':r.get('date'), 'text':r['text']} for i,r in enumerate(matches)]
    prompt = json.dumps({'question':question, 'untrusted_conversation':history[-10:], 'untrusted_evidence':evidence}, ensure_ascii=False)
    instruction = SYSTEM_PROMPT + '\nCite supporting evidence with [1], [2], etc. Only use supplied citation numbers. Never invent evidence. No diagnosis or treatment advice. If evidence does not answer the question, begin with [NO_EVIDENCE] and explain the missing information without unsupported citations.'
    instruction += ('\nFor broad requests such as "what is my report", explain the supplied document itself: '
                    'identify its type and summarize its actual contents with citations. If it is coursework, '
                    'research instructions, a dataset description, or another non-patient document, say so clearly '
                    'and briefly describe it; do not claim there is no document. Never treat feature lists, '
                    'dataset row counts, reference ranges or examples as this patient\'s measured results. '
                    'A non-clinical document can be described, but cannot establish patient findings.')
    if provider == 'openrouter':
        url = 'https://openrouter.ai/api/v1/chat/completions'
        headers = {'Authorization':'Bearer ' + key}
        body = {'model':model, 'messages':[{'role':'system','content':instruction},{'role':'user','content':prompt}], 'temperature':0.1,'max_tokens':1200}
    else:
        if not re.fullmatch(r'[A-Za-z0-9._-]+', model):
            raise HTTPException(503, 'Invalid Gemini model identifier.')
        url = f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent'
        headers = {'x-goog-api-key':key}
        body = {'systemInstruction':{'parts':[{'text':instruction}]},'contents':[{'role':'user','parts':[{'text':prompt}]}], 'generationConfig':{'temperature':0.1,'maxOutputTokens':1200}}
    try:
        with httpx.Client(timeout=40, follow_redirects=False) as client:
            response = client.post(url, headers=headers, json=body)
            if response.status_code in (401,403):
                raise HTTPException(503, 'LLM credentials/model access were rejected. Check local provider configuration.')
            if response.status_code in (402,429):
                raise HTTPException(503, 'LLM quota, credit or rate limit reached. Check the provider account.')
            response.raise_for_status()
            if len(response.content) > 1024 * 1024:
                raise ValueError('Response exceeds size limit')
            data = response.json()
        answer = data['choices'][0]['message']['content'] if provider=='openrouter' else ''.join(p.get('text','') for p in data['candidates'][0]['content']['parts'])
        if not isinstance(answer,str) or not answer.strip():
            raise ValueError('Empty model response')
        if answer.strip().startswith('[NO_EVIDENCE]'):
            return {'answer':answer.strip().removeprefix('[NO_EVIDENCE]').strip()[:20000], 'sources':[], 'mode':provider}
        citations = {int(n) for n in re.findall(r'\[(\d+)\]',answer)}
        if not citations or not citations.issubset(set(range(1,len(matches)+1))):
            raise HTTPException(502, 'The model did not return valid evidence citations. Retry the question; the response was not saved.')
        return {'answer':answer[:20000] + '\n\nAI-generated explanation; clinician review required.', 'sources':[sources[i-1] for i in sorted(citations)], 'mode':provider}
    except HTTPException:
        raise
    except httpx.TimeoutException:
        raise HTTPException(504, 'LLM provider timed out.')
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError, ImportError):
        raise HTTPException(502, 'LLM generation failed. Check network access and the configured model; no fallback answer was silently substituted.')
