"""Read-only, advisory English headline checks for PubAICheck issues JSON."""
import json
from pathlib import Path
import re
import sys

PROCESS = re.compile(
    r"\b(?:i|we) (?:can |could |was able to |were able to )?(?:reproduce[ds]?|replicate[ds]?|confirm(?:ed)?|verify|verified)\b"
    r"|\b(?:reproduces|is reproducible|checks? out)\b|\b(?:reproduce|replicate|reproducible|calculations? match(?:es)?)\s*[.!]?$", re.I)
VAGUE = re.compile(r"^(?:results?|numbers?|statistics?|images?|test|analysis|comparison|data) (?:check|review|results?|concerns?|reproduce[ds]?)\s*[.!]?$", re.I)
ACCUSATION = re.compile(r"\b(?:fake|faked|fraudulent|fabricated|deliberately manipulated)\b", re.I)


def warnings(title):
    t = " ".join(title.split())
    if not t or VAGUE.search(t):
        yield "Name the specific observation or gap."
    if PROCESS.search(t):
        yield "Check whether a successful calculation hides the real concern."
    if ACCUSATION.search(t):
        yield "Describe the evidence and avoid inferring intent."
    if t.endswith("?"):
        yield "State the finding directly."


if __name__ == "__main__":
    obj = json.loads(Path(sys.argv[1]).read_bytes())
    items = obj["issues"]
    for i, item in enumerate(items, 1):
        for message in warnings((item.get("decision") or {}).get("headline") or ""):
            print(f"Issue {i} — {message}")
    print(f"Reviewed {len(items)} titles for wording only. Check meaning against each finding.")
