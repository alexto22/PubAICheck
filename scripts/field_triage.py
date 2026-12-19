"""Sort image leads by support across two-dimensional fields without discarding any."""
def rank(item):
    props=item.get('context_profiles',[])
    diagnostics=item.get('alignment',{})
    reason=[]
    # Local texture and band matchers already apply their own evidence gates.
    if item.get("method")!="corresponding field detail":
        return {"priority":"first","review_reasons":[]}
    if len(props)!=2:reason.append('missing background context')
    elif (any(p.get('paper',1)>.08 or p.get('constant',1)>.20 or p.get('flat',1)>.32 for p in props)
        or any(p.get('entropy',0)<6 or p.get('texture',0)<3 for p in props)):
        reason.append('limited texture, diagram or uniform areas')
    scales=diagnostics.get('scales')or []
    if any(s<.8 or s>1.25 for s in scales):reason.append('check for a zoomed inset')
    if item.get('sequence_context')or any(x.get('channels') or x.get('timing') for x in item.get('words',[])):
        reason.append('check shared channels and time points')
    if (item.get('fine')or 0)<.72:reason.append('weaker fine detail')
    return {'priority':'context' if reason else 'first','review_reasons':reason}
