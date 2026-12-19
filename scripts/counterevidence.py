"""Require traceable counterevidence before releasing a decision from private review."""
import hashlib
import re
import unicodedata
from pathlib import Path


def words(value):
    if not isinstance(value,str):
        return ""
    text=unicodedata.normalize("NFKC",value).casefold()
    return " ".join(re.findall(r"[^\W_]+",text))


def substantive(value):
    text=words(value)
    return (len(text.split())>=2 and not re.fullmatch(
        r"(?:not (?:yet )?(?:applicable|tested|checked|available|done|assessed|verified)|"
        r"see (?:above|below|prior|previous|report|attachment).*|no (?:test|data|evidence|benign .*|alternative.*)|"
        r"(?:none|nothing|unknown|pending|tbd|n a|not sure)(?: .*)?|"
        r"(?:ok|done|checked|tested|verified|reviewed|passed)(?: (?:ok|units|it|this|everything|manually|all|again|above|the data|the source))*|"
        r"(?:i |we )?(?:have )?(?:completed|performed|did) (?:the )?(?:necessary |required |all )*checks?)",text))


def validate_check(item, folder=None):
    q=item["decision"]
    c=q.get("challenge")
    if not isinstance(c,dict):
        raise ValueError("Supply structured counterevidence before export")
    parts=["alternative","test","expected","observed"]
    for name in parts:
        if not substantive(c.get(name)):
            raise ValueError("Describe the countercheck "+name)
    for name,value in (("countercheck",q["countercheck"]),("verification",item["verification"]),
                       ("consequence",q["why"]),("observation",item["observation"])):
        if not substantive(value):
            raise ValueError("Insufficient "+name)
    if len({words(c[k]) for k in ("alternative","test","expected")})<3:
        raise ValueError("Distinguish explanation, method and prediction")
    if words(c["observed"]) in (words(c["test"]),words(c["alternative"])):
        raise ValueError("Record a separate observation")
    outcome={"conflict":"contradicted","compatible":"supported","uncertain":"inconclusive"}
    if not q["alternative_checked"] or c.get("disposition")!=outcome[q["compatibility"]]:
        raise ValueError("Counterevidence does not support this routing")
    if c["disposition"]=="contradicted" and words(c["expected"])==words(c["observed"]):
        raise ValueError("Identical expectation and observation cannot show a conflict")
    key=c.get("source")
    src=item["sources"].get(key)
    if not src or not any(key in x["refs"] for x in item["causes"]):
        raise ValueError("Link counterevidence to a cited alternative")
    loc=c.get("locator")
    if (not isinstance(loc,str) or loc!=src["locator"] or
            not re.search(r"(?i)(?:\b[A-Z]{1,3}\$?\d+\b|\b(?:fig(?:ure)?|table|panel|sheet|page|row|line|section|p)\.?\s*\d+[a-z]?\b)",loc)):
        raise ValueError("Give the precise source locator")
    mode=c.get("method")
    if mode not in ("manual","automated"):
        raise ValueError("Specify manual or automated check")
    if mode=="automated" or "local" in src or "sha256" in src:
        if not src.get("local") or not src.get("sha256"):
            raise ValueError("File-backed counterchecks need a local source and its SHA-256")
        p=Path(src["local"])
        if not p.is_absolute():
            if folder is None:
                raise ValueError("Resolve evidence relative to the review")
            p=Path(folder)/p
        if p.is_symlink() or not p.is_file():
            raise ValueError("Missing or linked countercheck source")
        with p.open("rb") as stream:
            if hashlib.file_digest(stream,"sha256").hexdigest()!=src["sha256"]:
                raise ValueError("Countercheck source changed")
    return c


def summary(item):
    c=item["decision"]["challenge"]
    return (f'{c["source"]} · {c["locator"]}. {c["alternative"]} {c["test"]} '
            f'Expected {c["expected"]}. Observed {c["observed"]}. '
            f'Alternative {c["disposition"]}.')
