from pathlib import Path
import sys
import tempfile
import math
from PIL import Image
sys.path.insert(0,str(Path('ai-service').resolve()))
from app.xray_analysis.model_loader import load_model
from app.xray_analysis.inference import predict_xray
model=load_model(Path('ai-service/models/pneumonia_resnet18.pth'),device='cpu')
with tempfile.TemporaryDirectory() as d:
    path=Path(d)/'synthetic.png'
    Image.new('RGB',(224,224),'gray').save(path)
    result=predict_xray(model,path)
    assert result['predicted_class'] in ('normal','pneumonia')
    assert all(math.isfinite(v) for v in result['probabilities'].values())
    assert abs(sum(result['probabilities'].values())-1)<1e-5
print('PASS actual checkpoint loads, inference returns finite normalized probabilities.')
print('This synthetic-image check verifies execution only, not medical accuracy.')
