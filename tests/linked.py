from pathlib import Path
import json,subprocess,tempfile,copy,hashlib
check=Path(__file__).resolve().parents[1]/'scripts/check'
with tempfile.TemporaryDirectory() as tmp:
 root=Path(tmp)
 run=root/'run';run.mkdir()
 audit=run/'audit.json'
 audit.write_text(json.dumps(dict(inputs={},gaps=[],signals=[dict(id='E1',test='fixture')])))
 (run/'checksums.json').write_text(json.dumps({'audit.json':hashlib.sha256(audit.read_bytes()).hexdigest()}))
 (run/'review.json').write_text(json.dumps([dict(id='E1',status='unresolved',claim='a',verification='b',alternative='c',impact='d',resolution='e')]))
 path=root/'issues.json'
 def call(success,*args):
  p=subprocess.run([check,run,*args],capture_output=True,text=True)
  assert (p.returncode==0)==success and bool(json.loads(p.stdout)['errors'])!=success,p
 call(True,'--complete')
 call(True,'--init-issues',path)
 call(False,'--init-issues',path)
 call(False,'--init-issues',run/'bad.json')
 doc=json.loads(path.read_text())
 x=doc['issues'][0]
 x.update(signals=['E1'],claim='independent',location='panel A',observation='same bar',verification='recalculated',limits='no export',resolution='inspect records')
 x['sources']['S1'].update(record='source',locator='A')
 x['causes'][0].update(mechanism='legend error',state='plausible',refs=['S1'],support='fits',against='no data',test='replay')
 def test(d,ok):
  path.write_text(json.dumps(d));call(ok,'--issues',path,'--complete')
 test(doc,True)
 for change in [dict(signals=[]),dict(signals=['bad']),dict(related=['missing']),dict(impact={}),dict(formal_decision={}),dict(fabrication=dict(state='evidence for review',basis='test',refs=[])),dict(falsification=dict(state='evidence for review',basis='test',refs=['bad'])),dict(causes=[dict(x['causes'][0],state='demonstrated')])]:
  d=copy.deepcopy(doc);d['issues'][0].update(change);test(d,False)
 test(dict(doc,audit_sha256='bad'),False)
 x['causes'][0].update(state='demonstrated',reproduction='replayed mapping')
 test(doc,True)
 print('PASS linked review CLI and legacy compatibility')
