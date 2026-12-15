import subprocess,tempfile
from pathlib import Path
run=Path(__file__).resolve().parents[1]/'scripts/run'
with tempfile.TemporaryDirectory()as t:
 p=Path(t);folder=p/'packet';folder.mkdir()
 data=folder/'data.csv';data.write_text('Time,Reading\n1,3\n')
 for i,ext in enumerate(['.PrIsM','.pzfx','.pzf']):
  q=folder/('private'+ext);q.write_bytes(b'nonparseable')
  for src in [q,folder]:
   out=p/'blocked'
   x=subprocess.run([run,src,'--out',out,'--mode','deep'],capture_output=True,text=True)
   assert x.returncode==2 and 'Reader access excludes' in x.stderr and not out.exists()
  q.unlink()
 subprocess.run([run,data,'--out',p/'accepted'],check=True)
 print('PASS reader access, directory, explicit native input, deep mode, ordinary source file')
with tempfile.TemporaryDirectory() as tmp:
    import json, sys
    sys.path.insert(0, str(run.parent))
    from reader_access import require_reader
    dest=Path(tmp)
    data=dest/'data.csv'
    data.write_text('Time,Reading\n1,3\n')
    scan=dest/'internal'
    subprocess.run([run,data,'--internal','--out',scan],check=True)
    review=dest/'issues.json'
    subprocess.run([run.parent/'check',scan,'--init-issues',review],check=True)
    obj=json.loads(review.read_text())
    obj['issues']=[]
    review.write_text(json.dumps(obj))
    for args in ([run.parent/'check',scan,'--issues',review,'--reader',dest/'report.md'],
                 [run.parent/'present',scan,'--issues',review,'--init-plan',dest/'layout.json']):
        result=subprocess.run(args,capture_output=True,text=True)
        assert result.returncode and 'Internal scan excluded' in result.stdout+result.stderr and not args[-1].exists(),result
    for source in [{'local':'test.prism'},{'record':'https://example.org/test.pzfx?x=1'},{'access':'internal'}]:
        try:require_reader({}, {'issues':[{'sources':{'s':source}}]})
        except ValueError:continue
        raise AssertionError(source)
    print('PASS internal scan excluded from Markdown and slide export, linked source guard')
