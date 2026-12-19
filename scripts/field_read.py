"""Bounded extraction of visible numerical series from published data."""
from pathlib import Path
from zipfile import ZipFile
import csv
from dataclasses import dataclass
import numpy as np
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter
from sweep_inputs import columns_and_rows
from fingerprints import numeric
from linkage import spans, coord
from raw import archive_ok
from reader_access import require_reader, require_source
from read_series import sha
from discovery import round_robin

@dataclass
class Range:
    path:str
    sheet:str
    axis:str
    line:int
    start:int
    y:np.ndarray

    def ref(self,off=0,length=None):
        n=length if length is not None else len(self.y)-off
        return dict(source=self.path,sheet=self.sheet,axis=self.axis,
                    cells=coord(self.axis,self.line,self.start+off,n),length=n)

def numbers(path,title,rows,hide,scope,copies=None,cell_limit=6_000_000,short=None,context=None,duplicates=None):
    """Process complete chunks, explicitly recording any cap or broken span."""
    hidden_r,hidden_c=hide
    batch=[];size=0;first=1;kept=0
    def series():
        if duplicates is not None:duplicates.add_block(path,title,batch,first)
        if copies is not None:copies.add_block(path,title,batch,first)
        for axis,line,start,x in spans(batch):
            if copies is not None:
                vertical=axis=='column'
                copies.line(path,title,axis,line+(0 if vertical else first-1),start+(first-1 if vertical else 0),x)
            if len(x)==5 and short is not None:
                if len(short)>=24000:
                    scope['short_omitted']=scope.get('short_omitted',0)+1
                else:
                    vertical=axis=='column'
                    short.append(Range(path,title,axis,line+(0 if vertical else first-1),start+(first-1 if vertical else 0),x))
            if len(x)<6:continue
            dx=np.diff(x)
            if not (np.any(dx<0)and np.any(dx>0)):
                if context is not None and 128<=len(x)<=4096 and x[0]!=x[-1]:
                    if scope.get("covariate_values",0)+len(x)<=2_000_000:
                        vertical=axis=="column"
                        context.append(Range(path,title,axis,line+(0 if vertical else first-1),start+(first-1 if vertical else 0),x))
                        scope["covariate_values"]=scope.get("covariate_values",0)+len(x)
                    else:scope["omitted_covariates"]=scope.get("omitted_covariates",0)+1
                continue
            if kept+len(x)>3_200_000:
                scope['range_overflow']+=1
                continue
            vertical=axis=='column'
            yield Range(path,title,axis,line+(0 if vertical else first-1),start+(first-1 if vertical else 0),x)
    for i,row in enumerate(rows,1):
        if i>1_048_576 or len(row)>16384 or scope['cells']+len(row)>cell_limit:
            scope['limits'].append([title,i,'Reader budget reached'])
            break
        if size+len(row)>600000:
            for r in series():
                kept+=len(r.y);yield r
            batch=[];size=0;first=i
            scope['breaks'].append([title,i,'Split across row boundary'])
        if copies is not None:copies.labels(path,title,i,row,hide)
        rr=[]
        for j,v in enumerate(row,1):
            e=None if i in hidden_r or j in hidden_c else numeric(v)
            rr.append(e if e is not None and abs(e)<1.e60 else None)
        while rr and rr[-1] is None:rr.pop()
        batch.append(rr)
        size+=len(row);scope['cells']+=len(row)
    for r in series():
        kept+=len(r.y);yield r

def collect(audit,copies=None,short=None,context=None,duplicates=None):
    require_reader(audit)
    scope=dict(cells=0,sheets=0,hidden_sheets=0,limits=[],breaks=[],range_overflow=0,
               ranges=0,other_files=0,sheet_range_cap=0,range_cap=0,additional_sheets=0)
    banks=[]
    def add(name,title,rows,hide,limit=6_000_000):
        scope['sheets']+=1
        keep=[]
        for r in numbers(name,title,rows,hide,scope,copies,limit,short,context,duplicates):
            if len(keep)>=16000:
                scope['sheet_range_cap']+=1
            else:keep.append(r)
        if keep:banks.append(keep)
    for name,meta in audit['inputs'].items():
        p=Path(name);require_source(name)
        ext=p.suffix.lower()
        if ext not in ('.xlsx','.xlsm','.csv','.tsv'):
            scope['other_files']+=1;continue
        if p.is_symlink() or not p.is_file() or sha(p)!=meta['sha256']:raise ValueError('Source changed')
        try:
            if ext in ('.csv','.tsv'):
                with p.open(encoding='utf-8-sig',newline='')as f:
                    add(name,'',csv.reader(f,delimiter=',' if ext=='.csv'else '\t'),(set(),set()))
                continue
            archive_ok(p)
            w=load_workbook(p,read_only=True,data_only=True,keep_links=False)
            try:
                with ZipFile(p)as z:
                    remaining=sum(sh.sheet_state=='visible'for sh in w)
                    for sh in w:
                        if sh.sheet_state!='visible':
                            scope['hidden_sheets']+=1;continue
                        # Keep the original budget for the beginning. After it is
                        # spent, divide a bounded reserve across remaining sheets.
                        limit=6_000_000
                        if scope['cells']>=limit-16384:
                            room=(7_500_000-scope['cells'])//max(1,remaining)
                            limit=max(limit,scope['cells']+min(150000,room))
                            scope['additional_sheets']+=1
                        remaining-=1
                        if scope['cells']>=limit:
                            scope['limits'].append([sh.title,0,'Reader budget exhausted']);continue
                        try:
                            hide=columns_and_rows(sh,z)
                            sh.reset_dimensions()
                            add(name,sh.title,sh.iter_rows(values_only=True),hide,limit)
                        except Exception as exc:scope['limits'].append([sh.title,0,str(exc)[:180]])
            finally:w.close()
        except Exception as exc:scope['limits'].append([p.name,0,str(exc)[:180]])
    seq=[]
    for r in round_robin(banks):
        if len(seq)>=45000:
            scope['range_cap']+=1;continue
        seq.append(r)
    scope['ranges']=len(seq)
    return seq,scope
