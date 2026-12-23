"""Split review alerts from descriptive observations after all evidence is collected."""
from collections import Counter
from hashlib import sha256
from math import isfinite, comb
from pathlib import Path
from openpyxl import load_workbook
from openpyxl.utils import range_boundaries

DESCRIPTIVE = {
    'table / digit_distribution': 'Digit frequencies alone lack a validated reference distribution.',
    'table / decimal_endings': 'Decimal frequencies depend on reporting precision.',
    'table / missing_last_digits': 'Absent terminal digits alone do not establish unexpected precision.',
    'table / identical_after_rounding': 'Distinct values coincide only after rounding.',
}

def reason(hit, read):
    kind, d = hit['test'], hit['details']
    if kind in DESCRIPTIVE:
        return DESCRIPTIVE[kind]
    if kind == 'table / block_value_duplication':
        block = d.get('block') or {}
        if not block.get('cols') or not block.get('rows'):
            return
        path, sheet = hit['locations']
        a, b = map(int, block['cols'].split('-'))
        i, j = map(int, block['rows'].split('-'))
        values = read(path, sheet, (a,i,b,j))
        if len(values) < 2:
            return
        # A continuous null is inappropriate if the range spans few export steps.
        scale = max(map(abs, values))
        if scale and max(values)-min(values) <= len(values)*scale*1e-15:
            return 'Variation near spreadsheet precision. Continuous collision model unreliable.'
    if kind == 'repeated block in a series' and 1 < d.get('n',0) <= 6 and d.get('context'):
        path, loc = d['context'].rsplit('::',1)
        sheet, region = loc.rsplit('!',1)
        bounds = range_boundaries(region)
        values = read(path, sheet, bounds)
        n = d['n']
        if len(values)<2*n or not all(float(x).is_integer() for x in values):
            return
        # Expected disjoint matches under independent draws from empirical counts.
        # Screening heuristic, not a calibrated p-value. Keep longer matches.
        collision = sum((c/len(values))**2 for c in Counter(values).values())
        expected = comb(len(values)-2*n+2,2) * collision**n
        if expected >= 0.001:
            return f'Short discrete repeat. Expected matching pairs under independent draws ≈ {expected:.4g}.'

def partition(hits, inputs):
    books, cache, alerts, context = {}, {}, [], []
    def read(name, sheet, bounds):
        key = (name,sheet,bounds)
        if key in cache:
            return cache[key]
        a,i,b,j = bounds
        if not (1 <= a <= b <= 16384 and 1 <= i <= j <= 100000 and (b-a+1)*(j-i+1)<=50000):
            return []
        if len(cache)>=32 or name not in inputs or not name.lower().endswith(('.xlsx','.xlsm')):
            return []
        cache[key]=[]
        if name not in books:
            path = Path(name)
            if len(books)>=8 or path.stat().st_size>32*1024**2 or sha256(path.read_bytes()).hexdigest()!=inputs[name].get('sha256'):
                return []
            books[name]=load_workbook(path,read_only=True,data_only=True)
        rows = books[name][sheet].iter_rows(min_row=i,max_row=j,min_col=a,max_col=b,values_only=True)
        vals = [x for row in rows for x in row]
        if all(type(x) in (float,int) and isfinite(x) for x in vals):
            cache[key]=vals
        return cache[key]
    try:
        for h in hits:
            try:
                why = reason(h,read)
            except Exception as exc:
                # Keep the alert whenever its source cannot be confirmed.
                alerts.append(dict(h, context_unavailable=type(exc).__name__))
                continue
            if why:
                context.append(dict(h,context_reason=why))
            else:
                alerts.append(h)
    finally:
        for book in books.values():
            book.close()
    return alerts,context
