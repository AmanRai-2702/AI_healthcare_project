"""An actual LangGraph for indexing, retrieval, evidence fusion and generation."""
from functools import lru_cache
from typing import TypedDict
from fastapi import HTTPException
from app.rag.integrated_index import sync_snapshot, retrieve
from app.multimodal_fusion.evidence import aggregate
from app.llm.integrated_client import generate


class State(TypedDict, total=False):
    patient_id: str
    context: dict
    question: str
    messages: list
    rows: list
    matches: list
    fusion: dict
    result: dict


@lru_cache(maxsize=1)
def graph():
    from langgraph.graph import END, START, StateGraph
    builder = StateGraph(State)
    builder.add_node('index', lambda s:{'rows':sync_snapshot(s['patient_id'],s['context'])})
    builder.add_node('retrieve', lambda s:{'matches':retrieve(s['rows'],s['question'],s.get('messages',[]))})
    builder.add_node('fuse', lambda s:{'fusion':aggregate(s['context'])})
    builder.add_node('generate', lambda s:{'result':generate(s['question'],s['matches'],s.get('messages',[]))})
    builder.add_edge(START,'index')
    builder.add_edge('index','retrieve')
    builder.add_edge('retrieve','fuse')
    builder.add_edge('fuse','generate')
    builder.add_edge('generate',END)
    return builder.compile()


def run(request):
    try:
        state = graph().invoke({'patient_id':str(request.patient_id), 'context':request.context,
                                'question':request.question,'messages':request.messages})
        return {**state['result'], 'workflow':['index','retrieve','fuse','generate'], 'fusion':state['fusion']}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(503, 'RAG processing unavailable. Check requirements-rag.txt, embedding configuration and local index permissions.') from exc
