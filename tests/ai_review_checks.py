"""Exercise private review accounting, including invalid and interrupted reviews."""
import json,sys,subprocess,tempfile
from pathlib import Path
from openpyxl import Workbook
from reportlab.pdfgen.canvas import Canvas
tool=Path(__file__).resolve().parents[1]/'scripts'/'ai_review.py'
with tempfile.TemporaryDirectory() as tmp:
    out=Path(tmp)
    root=out/'inputs'
    root.mkdir()
    dest=out/'review.json'
    book=Workbook()
    book.active.title='Visible'
    book.create_sheet('Hidden').sheet_state='hidden'
    book.save(root/'data.xlsx')
    pdf=Canvas(str(root/'test.pdf'))
    pdf.drawString(10,10,'A')
    pdf.showPage()
    pdf.drawString(10,10,'B')
    pdf.save()
    (root/'broken.xlsx').write_text('unreadable')
    (root/'note.txt').write_text('original')
    def run(what,success,path=dest):
        r=subprocess.run([sys.executable,'-B',str(tool),what,str(root),str(path)],capture_output=True,text=True)
        assert (r.returncode==0)==success,(r.stderr,r.stdout)
    run('init',False,root/'bad.json')
    run('init',True)
    run('init',False)
    doc=json.loads(dest.read_text())
    assert [x['location'] for x in doc['items']]==['unreadable document','worksheet Visible','file','page 1','page 2']
    def save():
        dest.write_text(json.dumps(doc))
    doc.update(mode='blind',exposure='None',gaps='Corrupt workbook',inventory_checked=True)
    save()
    run('check',True)
    run('seal',False)
    for item in doc['items']:
        item.update(state='reviewed',evidence='Test entry')
    save()
    run('seal',False)
    doc['items'][0].update(state='unreadable',limits='bad format')
    part=dict(location='panel A',state='deferred',limits='')
    doc['items'][-1]['parts']=[part]
    save()
    run('seal',False)
    part['limits']='resolution'
    doc['items'][-1]['parts'].append(part)
    save()
    run('seal',False)
    doc['items'][-1]['parts'].pop()
    save()
    run('seal',True)
    sealed=Path(str(dest)+'.sealed.json')
    assert json.loads(sealed.read_bytes())==doc
    run('seal',False)
    (root/'note.txt').write_text('modified')
    run('check',False)
    (root/'note.txt').write_text('original')
    (root/'other.txt').touch()
    run('check',False)
    (root/'other.txt').unlink()
    (root/'native.prism').touch()
    run('init',False,out/'second.json')
    print('PASS inventory, hidden sheet, PDF pages, unreadable, pending, duplicate, evidence limits, seal, overwrite, changed files, added files, exclusions')
