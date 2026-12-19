"""Prepare two source-only workspaces or seal predictions before informed review."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
from zipfile import ZipFile


def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def check(root, digest):
    manifest=root/"manifest.txt"
    if root.is_symlink() or manifest.is_symlink() or sha(manifest)!=digest:
        raise ValueError("Manifest differs from the curator commitment")
    allowed={manifest}
    hashes=set()
    cases=[]
    for line in manifest.read_text(encoding="utf8").splitlines():
        m=re.fullmatch(r"([a-f0-9]{64})  (P[A-F0-9]{8})/source.xlsx",line)
        if not m:
            raise ValueError("Use neutral IDs and a source workbook only")
        h,case=m.groups()
        p=root/case/"source.xlsx"
        if (case in cases or h in hashes or p.parent.is_symlink() or p.is_symlink()
                or p.resolve().parent.parent!=root.resolve() or sha(p)!=h):
            raise ValueError("Duplicate, linked or changed source")
        with ZipFile(p) as z:
            if "xl/workbook.xml" not in z.namelist():
                raise ValueError("Not a workbook")
        cases.append(case)
        hashes.add(h)
        allowed.update([p,p.parent])
    if not cases or set(root.rglob("*"))!=allowed:
        raise ValueError("Unexpected prior answer, folder or file in packet")
    return cases


def stage(root,digest,out):
    cases=check(root,digest)
    if out.exists() or root.resolve() in out.resolve().parents:
        raise ValueError("Use a new external destination")
    out.mkdir(parents=True)
    for role in ("discovery","replication","scanner"):
        target=out/role
        shutil.copytree(root,target)
        check(target,digest)
    return cases


def seal(root,digest,outputs,destination):
    cases=check(root,digest)
    if len(set(p.resolve() for p in outputs))!=3:
        raise ValueError("Require three independent artifacts")
    result=dict(manifest=digest,order=cases,predictions={})
    for role,p in zip(("discovery","replication","scanner"),outputs,strict=True):
        if p.is_symlink() or not p.is_file() or not p.stat().st_size or root.resolve() in p.resolve().parents:
            raise ValueError("Missing or linked prediction")
        result["predictions"][role]=sha(p)
    if root.resolve() in destination.resolve().parents:
        raise ValueError("Never place a lock in reader inputs")
    with destination.open("x",encoding="utf8") as f:
        json.dump(result,f,indent=2)
    return sha(destination)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    parser.add_argument("manifest_sha256")
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--predictions",type=Path,nargs=3)
    a=parser.parse_args()
    if a.predictions:
        print(seal(a.source,a.manifest_sha256,a.predictions,a.out))
    else:
        print(stage(a.source,a.manifest_sha256,a.out))
