"""Isolated tests of the time-label review step. No paper inputs."""
import sys
from pathlib import Path
import tempfile
import numpy as np
from PIL import Image

if __name__=='__main__':
    root=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else Path(__file__).resolve().parents[1]
    sys.path.insert(0,str(root/'scripts'))
    from field_fluorescence import recheck
    from field_triage import rank
    from copy import deepcopy
    rng=np.random.default_rng(173)
    n=96
    def colour():
        return rng.integers([8,10,168],[51,150,256],size=(n,n,3),dtype=np.uint8)
    a=colour()
    def run(x,y,reason='Matching background across labelled times. Check the time series',copies=1):
        with tempfile.TemporaryDirectory() as d:
            path=str(Path(d)/'panels.png')
            Image.fromarray(np.hstack([x,y])).save(path)
            boxes=[[0,0,n,n],[n,0,2*n,n]]
            row=dict(labels=[path,path],fields=boxes,regions=boxes,reason=reason,
                     method='corresponding field detail',anchors=50,accepted=True,
                     source_to_target=[[1,0,n],[0,1,0]],preview_scales=[1.,1.],
                     fine=.74,detail=.9,alignment=dict(shared=.95,stable=.95))
            scope={'context':[deepcopy(row) for _ in range(copies)],'triage':{'field_pairs':0}}
            kept=[]
            recheck(kept,scope)
            assert len(kept)+len(scope['context'])==copies
            for h in kept:
                assert rank(h)['priority']=='first' and h['initial_deferral']==reason
            return len(kept)
    altered=a.copy();altered[20:70,20:70]=colour()[20:70,20:70]
    changed=a.copy();changed[:,:,1]=colour()[:,:,1]
    gray=a[:,:,:1].repeat(3,axis=2)
    flat=np.full_like(a,[8,15,192])
    sparse=gray.copy();sparse[35:56,35:56]=a[35:56,35:56]
    stripe=flat.copy();stripe[:,::6,1]=120
    noise=np.clip(a.astype(int)+rng.integers(-5,6,a.shape),0,255).astype('uint8')
    negatives=[run(a,colour()),run(a,altered),run(a,changed),run(gray,gray),
               run(flat,flat),run(sparse,sparse),run(stripe,stripe),
               run(a,a,'Check source view against a labelled composite or inset')]
    positives=[run(a,a,copies=2),run(a,noise)]
    print('positive checks',positives,'negative checks',negatives)
    assert not any(negatives)
    if (root/'scripts/field_time.py').exists():
        assert positives==[1,1]
    else:
        assert positives==[0,0]
