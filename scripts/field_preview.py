"""Compute fields in parallel. The final verifier independently repeats every check."""
import json,sys
from pathlib import Path
from read_series import sha
from reader_access import require_source
import fields

if __name__=='__main__':
    root,dest=map(Path,sys.argv[1:])
    inputs={}
    for f in sorted(root.rglob('*')):
        if f.is_symlink():raise ValueError('Linked input')
        if f.is_file() and f.name!='.DS_Store':
            require_source(f)
            if f.stat().st_size>200000000:raise ValueError('Oversized input')
            inputs[str(f)]=dict(sha256=sha(f))
    result=fields.screen(dict(inputs=inputs,args={},skill_version='0.11.0-dev'))
    with dest.open('x',encoding='utf8')as fp:
        json.dump(result,fp,allow_nan=False)
