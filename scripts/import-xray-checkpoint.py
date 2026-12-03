"""Reassemble the supplied extracted PyTorch archive, then inspect with safe loading."""
from pathlib import Path
import zipfile
import torch
source=Path('../pneumonia_resnet18').resolve()
target=Path('ai-service/models/pneumonia_resnet18.pth')
if not (source/'data.pkl').is_file() or not (source/'data').is_dir():
    raise SystemExit('Expected an extracted PyTorch checkpoint directory.')
target.parent.mkdir(parents=True,exist_ok=True)
if not target.exists():
    with zipfile.ZipFile(target,'w',compression=zipfile.ZIP_STORED) as archive:
        for file in source.rglob('*'):
            if file.is_file():
                archive.write(file,'pneumonia_resnet18/'+file.relative_to(source).as_posix())
checkpoint=torch.load(target,map_location='cpu',weights_only=True)
print('Checkpoint reconstructed and safely loaded.')
print('Top-level fields:',list(checkpoint)[:15])
print('Classes:',checkpoint.get('classes','not supplied'))
print('Normalization metadata:',{'mean':checkpoint.get('mean'),'std':checkpoint.get('std')})
state=checkpoint.get('model_state_dict',checkpoint.get('state_dict',checkpoint))
print('Classifier tensor shape:', tuple(state['fc.weight'].shape) if 'fc.weight' in state else 'not found')
