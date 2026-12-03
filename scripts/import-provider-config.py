"""Copy only required provider settings into the integrated checkout, without printing keys."""
from pathlib import Path
from dotenv import dotenv_values,set_key
source=Path('../AI_healthcare_project-integration/.env')
target=Path('ai-service/.env')
config=dotenv_values(source)
for name in ('OPENROUTER_API_KEY','OPENROUTER_MODEL'):
    if config.get(name):
        set_key(target,name,config[name])
if config.get('OPENROUTER_API_KEY') and config.get('OPENROUTER_MODEL'):
    set_key(target,'LLM_PROVIDER','openrouter')
    print('OpenRouter configuration connected to the integrated AI service. No key displayed.')
else:
    print('Source file is missing required OpenRouter settings.')
