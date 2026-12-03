"""Report AI configuration without printing secrets or sending patient data."""
from pathlib import Path
import importlib.util
import sys
import argparse
from dotenv import load_dotenv
root=Path(__file__).resolve().parents[1]
load_dotenv(root/'ai-service/.env')
sys.path.insert(0,str(root/'ai-service'))
from app.llm.integrated_client import configuration,generate
provider,key,model=configuration()
print('Generation mode:',provider)
print('External API key present:',bool(key))
print('Model identifier configured:',bool(model))
for module in ('langgraph','sentence_transformers','sklearn','rapidocr','onnxruntime','torchvision'):
    print(module + ':', 'installed' if importlib.util.find_spec(module) else 'missing')
print('X-ray checkpoint:', 'present' if (root/'ai-service/models/pneumonia_resnet18.pth').is_file() else 'missing')
parser=argparse.ArgumentParser()
parser.add_argument('--live',action='store_true',help='Send only a synthetic sample to the configured external provider.')
args=parser.parse_args()
if args.live:
    if provider=='extractive':
        raise SystemExit('Set LLM_PROVIDER=openrouter or gemini and configure its key/model first.')
    try:
        result=generate('What glucose value is recorded?',[{'source_type':'analysis','source_id':'00000000-0000-0000-0000-000000000001','title':'Synthetic lab','text':'Synthetic software-test report: Glucose 95 mg/dL. No reference range supplied.'}],[])
        print('Synthetic live generation check: PASS')
    except Exception as error:
        print('Synthetic live generation check: FAILED')
        print(getattr(error,'detail','Provider check failed; inspect local settings.'))
        raise SystemExit(1)
