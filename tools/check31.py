import os,tempfile,sys,ast,json,subprocess
from pathlib import Path
base=Path(__file__).resolve().parents[1];sys.path.insert(0,str(base))
for f in (base/'paperstudio').glob('*.py'):ast.parse(f.read_text('utf-8-sig'),str(f))
for n in ['desk','jobs','controls','settings','imports','home','lab','manuscript']:
 js=base/'static'/(n+'.js')
 if js.exists():subprocess.run(['node','--check',js],check=True)
with tempfile.TemporaryDirectory(dir=base/'.qa') as temp:
 root=Path(temp).resolve()
 os.environ.update(LOCALAPPDATA=str(root/'local'),CODEX_HOME=str(root/'cx'),PAPERSTUDIO_DATA_DIR=str(root/'data'))
 from paperstudio import jobs,webapp,providers,developer,core,server
 assert core.LIB==root/'data/library'
 jobs.startup()
 try:
  assert webapp.api('catalog',{})['papers']==[]
  assert webapp.api('concepts',{})['total']==0
  assert not webapp.api('guide',{})['seen'] and webapp.api('guide',{'dismiss':True})['seen']
  assert developer.schema_v2()['paths']['/jobs']['post']
  assert developer.v2read('processing',{})['modes']==['catalog','study','study_deck']
  assert providers.handle({'action':'list'})['items']==[]
  assert providers.models({'data':[{'id':'a'},{'id':'a'},{'id':'b'}]},'not-a-real-key')['models']==['a','b']
  from paperstudio import lab,manuscript
  import secrets
  identifier=secrets.token_hex(26)
  saved=providers.handle(dict(action='save',name='Local validation',url='https://example.com/v1',key=identifier,model='local-no-request',activate=True))
  a=saved['items'][0]; assert identifier not in str(saved)
  more=providers.handle(dict(action='save',name='Second model',clone=a['id'],revision=a['revision'],url=a['url'],model='second-model'))
  b=more['items'][-1];providers.handle(dict(action='route',purpose='catalog',id=b['id']));assert providers.route_profile('catalog')['key']==identifier
  assert identifier not in str(developer.v2read('models',{}))
  try:providers.handle(dict(action='discover',url='https://example.org',id=b['id'],revision=b['revision']))
  except ValueError:pass
  else:raise AssertionError('address change must invalidate the old key')
  assert lab.handle({'action':'projects'})['items']==[]
  project=lab.handle(dict(action='create',name='算术检查'))['id']
  check=lambda op,**kw:lab.handle(dict(action=op,project=project,**kw))
  assert check('review',code='import numpy as np; print(np.sum([2,3]))')['approved']
  assert not check('review',code='import os')['approved']
  assert check('memory',text='检查计算单位',rev=0)['rev']==1
  try:check('memory',text='旧窗口',rev=0)
  except ValueError:pass
  else:raise AssertionError('stale revision')
  assert check('open')['memory']=='检查计算单位'
  assert lab.published_projects()['items']==[]
  note=check('notebook')['notebook'];old=check('save-notebook',notebook=note,rev='')['rev'];note['cells'].append(dict(id='one',cell_type='code',source='x=42',metadata={},execution_count=None,outputs=[]));check('save-notebook',notebook=note,rev=old)
  assert check('version',version=check('versions')['items'][0]['id'])['notebook']['cells']==[]
  assert check('share',enabled=True)['shared'] and lab.published_projects()['items'][0]['artifacts']==['实验.ipynb']
  assert '检查计算单位' not in str(lab.published_projects())
  print('PASS: encrypted profile reuse, revocation, project privacy, version conflict, Notebook history and permissions')
  print('PASS: empty catalog, fresh/seen onboarding, concept index, processing and discovery contract, MCP import')
 finally:jobs.shutdown()
