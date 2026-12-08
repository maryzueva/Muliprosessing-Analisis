"""Prepare private local credentials and run the dedicated Postman demo server."""
from pathlib import Path
import json
import os
import secrets
import sys

ROOT=Path(__file__).resolve().parents[2]
PRIVATE=ROOT/'.mlt-web'/'postman'
PRIVATE.mkdir(parents=True,exist_ok=True)
path=PRIVATE/'local.environment.json'
if not path.exists():
    env={'name':'MLT Postman local private','values':[
        {'key':'base_url','value':'http://127.0.0.1:8010','enabled':True,'type':'default'},
        {'key':'username','value':'operator','enabled':True,'type':'default'},
        {'key':'password','value':secrets.token_urlsafe(24),'enabled':True,'type':'secret'}],
        '_postman_variable_scope':'environment'}
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'w') as stream:json.dump(env,stream)
env=json.loads(path.read_text())
values={v['key']:v['value'] for v in env['values']}
os.environ['MLT_API_USERNAME']=values['username']
os.environ['MLT_API_PASSWORD']=values['password']
if __name__=='__main__':
    os.chdir(ROOT)
    print('Private environment: .mlt-web/postman/local.environment.json',flush=True)
    os.execv(sys.executable,[sys.executable,'-m','web_ui','--port','8010','--data-dir',str(PRIVATE/'data')])
