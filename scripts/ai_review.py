"""Inventory a cleared reader packet. Keep review decisions outside detector output."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from reader_access import require_source
from raw import archive_ok

STATES = {'pending', 'reviewed', 'unresolved', 'unreadable', 'deferred'}

def require(ok, why):
    if not ok:
        raise ValueError(why)

def labels(path):
    ext = path.suffix.lower()
    try:
        if ext in ('.xlsx', '.xlsm'):
            import openpyxl
            archive_ok(path)
            wb = openpyxl.load_workbook(path, read_only=True, data_only=True, keep_links=False)
            try:
                titles = ['worksheet ' + s.title for s in wb.worksheets if s.sheet_state == 'visible']
                titles += ['chart ' + s.title for s in wb.chartsheets if s.sheet_state == 'visible']
            finally:
                wb.close()
            return titles or ['unreadable document']
        if ext == '.pdf':
            import pdfplumber
            with pdfplumber.open(path) as pdf:
                return ['page '+str(i+1) for i in range(len(pdf.pages))] or ['unreadable document']
    except (ImportError, OSError, ValueError, KeyError, RuntimeError, TypeError, SyntaxError):
        return ['unreadable document']
    except Exception as err:
        if type(err).__module__.startswith(('zipfile','pdfminer','openpyxl','lxml','defusedxml')):
            return ['unreadable document']
        raise
    return ['file']

def inventory(root):
    result = []
    for path in sorted(root.rglob('*')):
        require(not path.is_symlink(), 'Use a packet without symbolic links')
        if path.is_dir():
            continue
        require(path.is_file(), 'Unexpected filesystem entry')
        require_source(path)
        h = sha256()
        with path.open('rb') as f:
            for block in iter(lambda:f.read(1048576), b''):
                h.update(block)
        for location in labels(path):
            result.append(dict(file=path.relative_to(root).as_posix(), sha256=h.hexdigest(), location=location))
    require(result, 'No reader files')
    return result

def filled(v):
    return isinstance(v, str) and bool(v.strip())

def check_pairs(doc,final):
    """Require explicit disposition of each pair in declared comparison sets."""
    from itertools import combinations
    for plan in doc.get('comparisons',[]):
        require(filled(plan['purpose']), 'Explain which data should be independent')
        ids=set()
        for member in plan['members']:
            for field in ('id','location','condition','time','readout','unit','n','source'):
                require(filled(member[field]), 'Missing comparison field '+field)
            name=member['id'].strip()
            require(name not in ids,'Duplicate member')
            ids.add(name)
        require(2<=len(ids)<=100,'Declare 2 to 100 comparable members per set')
        missing=set(combinations(sorted(ids),2))
        for pair in plan['pairs']:
            key=tuple(sorted(pair['ids']))
            require(key in missing,'Unknown or duplicate pair')
            missing.remove(key)
            state=pair['state']
            require(state in STATES,'Unknown pair state')
            if state=='pending':
                require(not final,'Pending comparison')
            elif state=='reviewed':
                require(filled(pair['evidence']),'Record direct pair evidence')
            else:
                require(filled(pair['limits']),'Explain the untested comparison')
        if missing:
            message=f'{len(missing)} missing comparisons, starting with {min(missing)}'
            require(not final,message)
            print(message)


def validate(doc, expected, final):
    check_pairs(doc,final)
    items = doc['items']
    require([{k:i[k] for k in ('file','sha256','location')} for i in items] == expected,
            'Inventory changed. Preserve original records and reconcile inputs.')
    require(doc['mode'] in ('blind','informed','undecided'), 'Invalid review mode')
    if final:
        require(doc['mode']!='undecided' and filled(doc['exposure']), 'Describe prior exposure, including none')
        require(doc['inventory_checked'] is True and filled(doc['gaps']), 'Account for scope and gaps')
    count = Counter()
    for item in items:
        names = set()
        for x in [item, *item['parts']]:
            status = x['state']
            require(status in STATES, 'Invalid review state')
            if x is not item:
                name = x['location']
                require(filled(name) and name.strip() not in names, 'Invalid or duplicate panel')
                names.add(name.strip())
            if x['location']=='unreadable document':
                require(status in ('unreadable','pending','deferred'), 'Cannot claim inspection without inventory')
            if status == 'pending':
                require(not final, 'Pending entries cannot be sealed')
            elif status=='reviewed':
                require(filled(x['evidence']), 'Record the direct observation')
            else:
                require(filled(x['limits']), 'Describe the coverage gap')
            count[status]+=1
    return dict(count)

def write(path, doc):
    raw = (json.dumps(doc, indent=2, ensure_ascii=False)+'\n').encode()
    with path.open('xb') as f:
        f.write(raw)
    print(path.name, sha256(raw).hexdigest())

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=['init','check','seal'])
    p.add_argument('reader',type=Path)
    p.add_argument('ledger',type=Path)
    args=p.parse_args()
    root=args.reader.resolve()
    target=args.ledger.resolve()
    require(root.is_dir() and not target.is_relative_to(root), 'Keep the review outside the input directory')
    entries=inventory(root)
    if args.action=='init':
        items=[dict(**e,state='pending',evidence='',limits='',parts=[]) for e in entries]
        write(target,dict(mode='undecided',exposure='',inventory_checked=False,gaps='',comparisons=[],items=items))
        return
    doc=json.loads(target.read_bytes())
    counts=validate(doc,entries,args.action=='seal')
    print('Coverage states including parts',counts)
    if args.action=='seal':
        write(target.with_name(target.name+'.sealed.json'),doc)

if __name__=='__main__':
    try:
        main()
    except (ValueError, OSError, KeyError, TypeError) as e:
        raise SystemExit(str(e))
