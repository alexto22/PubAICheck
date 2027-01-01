"""Run all reader-only passes, preserve individual ledgers and disclose failures."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from hashlib import sha256


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("reader", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--trials", type=int, default=0)
    a = p.parse_args()
    root, reader = a.out.resolve(), a.reader.resolve()
    if not reader.is_dir() or root.exists() or reader in root.parents or a.trials < 0:
        p.error("Use an isolated reader directory, a fresh external output and nonnegative trials")
    root.mkdir(parents=True)
    stages = {}
    env = dict(os.environ, PYTHONUTF8="1", OPENBLAS_NUM_THREADS="1",
               MKL_NUM_THREADS="1", OMP_NUM_THREADS="1", VECLIB_MAXIMUM_THREADS="1")

    def call(script, args, log):
        cmd = [sys.executable, "-X", "utf8", "-B", Path(__file__).with_name(script+".py"), *args]
        with log.open("wb") as stream:
            return subprocess.run(cmd, stdout=stream, stderr=subprocess.STDOUT, env=env).returncode

    from concurrent.futures import ThreadPoolExecutor
    from threading import Lock
    from tempfile import TemporaryDirectory
    lock=Lock()
    def progress(stage,entry):
        with lock:
            stages[stage]=entry.copy()
            write_progress()

    def write_progress():
        pending = root/"coverage.tmp"
        pending.write_text(json.dumps(stages,indent=2),encoding="utf8")
        pending.replace(root/"coverage.json")

    def scan_stage(stage):
        start = time.monotonic()
        out = root/stage
        args = [reader if stage=="audit" else root/"audit", "--out", out]
        if stage=="fields" and prefetch is not None and prefetch.result()==0:
            args += ["--preliminary",preview]
        if stage=="extensions":
            args += ["--trials", str(a.trials)]
        entry = {"state":"running"}
        progress(stage,entry)
        rc = call(stage, args, root/(stage+".log"))
        entry["seconds_to_output"] = time.monotonic()-start
        if not rc:
            entry["state"] = "awaiting verification"
            progress(stage,entry)
        entry["state"] = "failed"
        if not rc and not call("verify", [out], root/(stage+".check")):
            doc = json.loads((out/(stage+".json")).read_text(encoding="utf8"))
            scope = doc.get("scope", {})
            entry.update(state="verified", checksum=sha256((out/"checksums.json").read_bytes()).hexdigest(),
                         raw=len(doc.get("signals",doc.get("records",[]))),
                         gaps=doc.get("gaps",scope.get("gaps",[])),
                         limits={k:v for k,v in scope.items() if k in
                                 ("manual","omitted","omitted_long","unsupported","truncated","low_resolution","omitted_windows","omitted_proposals","omitted_records","excluded_blocks") and v})
            if stage in ("extensions","approximate"):
                entry["limits"]["reader"] = {k:v for k,v in doc["coverage"].items()
                                              if k in ("manual","omitted","omitted_long","gaps") and v}
                if not entry["limits"]["reader"]:
                    del entry["limits"]["reader"]
                entry["context"] = sum(r["context"] for r in doc["records"])
            if stage=="fields":
                entry["sample_size_reviews"]=len(doc.get("group_sizes",{}).get("review",[]))
                entry["mean_in_test"]=len(doc.get("formula_checks",{}).get("review",[]))
                entry["panel_matches"]=len(doc["panel_matches"])
                entry["panel_groups"]=doc["images"].get("triage",{}).get("field_pairs",0)
                entry["context_only"]=len(doc["images"].get("context",[]))
                entry["printed_count_review"]=len(doc["published_counts"]["review"])
                entry["adjacent_triplet_groups"]=len(doc["repetitions"]["adjacent_triplets"]["blocks"])
                entry["repeated_data_review"]=len(doc["repetitions"]["review"])
                entry["repeated_data_retained"]=doc["repetitions"]["retained"]
                entry["limits"]["repeated_data"]=doc["repetitions"]["omitted"]
                entry["limits"]["fields"]={s:doc.get(s,{})for s in ("coverage","scope","profiles")}
                entry["limits"]["images"]={k:v for k,v in doc["images"].items()if k not in ("boxes","context")}
            if stage=="audit":
                entry["layout_warnings"] = sum(bool(r["details"].get("shared_layout_risk"))
                                                for r in doc["signals"])
        if stage=='fields' and entry.get('state')=='verified':
            entry['pdf_panels']=doc.get('images',{}).get('pdf_panels',{})
            entry['source_warnings']=doc.get('source',{}).get('source_warnings',[])
        entry["seconds_with_check"] = time.monotonic()-start
        progress(stage,entry)
    large=any(p.is_file() and not p.is_symlink() and p.stat().st_size>16000000
              for p in reader.rglob("*") if p.suffix.lower() in (".xlsx",".xlsm"))
    prefetch=None
    with TemporaryDirectory() as tmp, ThreadPoolExecutor(max_workers=4 if large else 1) as pool:
        if large:
            preview=Path(tmp)/"preliminary.json"
            prefetch=pool.submit(call,"field_preview",[reader,preview],root/"field-preview.log")
        scan_stage("audit")
        if stages["audit"]["state"]=="verified":
            order=("fields","sweep","extensions","approximate","patterns") if large else ("sweep","patterns","extensions","approximate","fields")
            list(pool.map(scan_stage,order))
    if any(s["state"]=="failed" for s in stages.values()):
        sys.exit("Incomplete run. Inspect stage logs and coverage.json")
    import evidence_levels
    evidence_levels.save(root)
    evidence_levels.check(root)
    for name, info in stages["fields"]["limits"]["fields"]["scope"].items():
        if isinstance(info, dict) and isinstance(info.get("omitted"), str):
            print("Skipped field check", name, "-", info["omitted"])
    print("Numerical evidence is indexed by stage in numerical-evidence.json.")
    print("Checks passed. Inspect coverage.json and separate ledgers before interpretation.")


if __name__=="__main__":
    main()
