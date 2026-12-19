from tempfile import TemporaryDirectory
from pathlib import Path
import sys
from openpyxl import Workbook
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from separate import sha,check,stage,seal
with TemporaryDirectory() as temp:
    p=Path(temp)
    root=p/'reader'
    f=root/'P0000FA01/source.xlsx'
    f.parent.mkdir(parents=True)
    Workbook().save(f)
    m=root/'manifest.txt'
    m.write_text(sha(f)+'  P0000FA01/source.xlsx\n')
    h=sha(m)
    stage(root,h,p/'sessions')
    leaked=p/'sessions/discovery'
    (leaked/'report.md').write_text("prior answer")
    try: check(leaked,h)
    except ValueError:pass
    else:raise AssertionError("Unlisted report accepted")
    assert check(p/'sessions/replication',h)==['P0000FA01']
    answers=[p/(k+'.md') for k in ('first','second','scanner')]
    for a in answers:a.write_text('No lead')
    seal(root,h,answers,p/'lock')
    try:seal(root,h,[answers[0]]*3,p/'bad')
    except ValueError:pass
    else:raise AssertionError("Duplicate evidence accepted")
    f.write_bytes(b'changed')
    try:check(root,h)
    except ValueError:pass
    else:raise AssertionError("Changed input accepted")
print("PASS separate roots, report leakage, repeated output path and source mutation")
