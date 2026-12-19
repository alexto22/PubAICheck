"""Check for a summary value included in a literal Excel t-test range."""
import math,re,zipfile
from pathlib import Path
from defusedxml import ElementTree
import openpyxl
from openpyxl.utils import range_boundaries,get_column_letter
from raw import archive_ok
from reader_access import require_source
from read_series import sha
REF=r'([a-z]{1,3}\d+:[a-z]{1,3}\d+)'
TEST=re.compile(r'=(?:_xlfn\.)?t\.?test\('+REF+','+REF+r',([12]),([123])\)',re.I)

def compare(inputs):
    result=dict(review=[],coverage=dict(files=0,formulas=0,eligible=0,skipped=[]))
    scope=result['coverage']
    for name,h in inputs.items():
        f=Path(name)
        if f.suffix.lower()not in ('.xlsx','.xlsm'):continue
        require_source(name)
        if f.is_symlink()or sha(f)!=h:raise ValueError('Workbook changed')
        try:
            archive_ok(f)
            selected=set()
            with zipfile.ZipFile(f)as archive:
                for it in archive.infolist():
                    if not re.fullmatch(r'xl/worksheets/sheet[0-9]+[.]xml',it.filename):continue
                    if it.file_size>20_000_000:
                        scope['skipped'].append([name,it.filename,'XML size cap']);continue
                    data=archive.read(it)
                    if re.search(rb'\bT\.?TEST\s*\(',data,re.I):selected.add(it.filename)
            scope['files']+=1
            if not selected:continue
            wb=openpyxl.load_workbook(f,read_only=True,data_only=False,keep_links=False)
            try:
                for sh in wb:
                    if sh.sheet_state!='visible' or sh._worksheet_path.lstrip('/')not in selected:continue
                    sh.reset_dimensions()
                    cells={};tests=[]
                    for ri,row in enumerate(sh.iter_rows(max_col=192,max_row=5000,values_only=True),1):
                        for j,v in enumerate(row,1):
                            if type(v) in (float,int) and math.isfinite(v):cells[j,ri]=v
                            if not isinstance(v,str)or not v.startswith('='):continue
                            m=TEST.fullmatch(v.replace('$','').replace(' ',''))
                            if m:tests.append((get_column_letter(j)+str(ri),v,m))
                    scope['formulas']+=len(tests)
                    for loc,formula,m in tests[:2000]:
                        groups=[]
                        for area in m.groups()[:2]:
                            l,t,r,b=range_boundaries(area)
                            if (l!=r and t!=b)or min(b-t,r-l)<0 or not 3<=max(b-t,r-l)<=199:break
                            nums=[cells.get((x,y))for y in range(t,b+1)for x in range(l,r+1)]
                            if None in nums or len(set(nums[:-1]))<3:break
                            mean=math.fsum(nums[:-1])/(len(nums)-1)
                            if abs(mean-nums[-1])>max(1e-13,abs(mean)*1.e-10):break
                            groups.append(dict(cells=area,observations=len(nums)-1,mean=mean,final_cell=nums[-1]))
                        if len(groups)!=2:continue
                        scope['eligible']+=1
                        if groups[0]['cells']==groups[1]['cells']or not any(g['mean']!=round(g['mean']) for g in groups):continue
                        result['review'].append(dict(source=name,sheet=sh.title,formula_cell=loc,formula=formula,
                            groups=groups,reason='Each input ends at the arithmetic mean of the preceding numbers. Check the formula ranges and units.'))
            finally:wb.close()
            if sha(f)!=h:raise ValueError('Workbook changed during comparison')
        except Exception as e:scope['skipped'].append([name,str(e)[:90]])
    return result
