"""Inspect public workbooks and full figures for additional source-based leads."""
import argparse
import json
from pathlib import Path
from PIL import Image
from read_series import sha
from reader_access import require_reader,require_source
from sweep import pinned
from verify import seal
import formula_means,legend_counts,field_recurrence,field_adjacent,field_octets,field_whole,field_brief,field_curves,field_local_curves,field_maps
import field_pairs,field_contrasts,repeated_data,field_ordinal,field_spacing,field_extended,field_fragments,field_ranges
import field_triage,field_copies,field_conditional,field_read,field_profiles,field_series,multipanel,field_segments

from figure_gallery import panels

def screen(audit, checkpoint=None):
    require_reader(audit)
    inputs={k:v['sha256']for k,v in audit['inputs'].items() if v.get('sha256')}
    for name in inputs:require_source(name)
    copies=repeated_data.Index()
    short=[];context=[];duplicates=field_copies.Review()
    seq,coverage=field_read.collect(audit,copies,short,context,duplicates)
    embedded = []
    relationships = duplicates.finish()
    if audit.get("skill_version") in ("0.8.0-dev", "0.10.0-dev", "0.10.0-alpha", "0.10.1-alpha", "0.11.0-dev"):
        import embedded_streams, field_groups
        tails, tail_scope = field_groups.shared_tails(seq)
        relationships["review"].extend(tails)
        groups, group_scope = field_groups.search(seq, short)
        if checkpoint is not None:
            checkpoint("group screening", groups, tails)
        embedded, stream_scope = embedded_streams.search(seq)
        if checkpoint is not None:
            checkpoint("stream screening", groups + embedded, tails)
    z,bank=field_series.search(seq) if seq else ([],{})
    if audit.get("skill_version") in ("0.8.0-dev", "0.10.0-dev", "0.10.0-alpha", "0.10.1-alpha", "0.11.0-dev"):
        bank["embedded_streams"] = stream_scope
        bank["linked_groups"] = group_scope
        bank["shared_tails"] = tail_scope
    import field_reordered
    reordered,bank["reordered_batches"]=field_reordered.search(seq)
    batches,segments=field_segments.search(seq) if seq else ([],{})
    z.extend(batches)
    bank["separate_groups"]=segments
    prof,info=field_profiles.search(seq)
    for label,searcher in [('rounded_response',lambda data:field_conditional.search(data,context)),('recurrent',field_recurrence.search),('contrasts',field_contrasts.search),('extended_R',field_extended.search),('R_prefix',field_ranges.search),('ordinal',field_ordinal.search),
                           ('precise_short',field_brief.search),('whole_blocks',field_whole.search),
                           ('paired_octets',field_octets.search),('filtered_traces',field_curves.search),
                           ('local_traces',field_local_curves.search),('maps',field_maps.search),
                           ('signed_profiles',field_spacing.linear),('spaced_profiles',field_spacing.strides)]:
        if not seq:continue
        try:
            newer,bank[label]=searcher(seq)
            prof.extend(newer)
        except (OSError,ValueError,RuntimeError)as exc:
            bank[label]=dict(omitted=str(exc)[:180])
    linked,bank['gapped_blocks']=field_fragments.gaps(seq,z+prof)
    prof.extend(linked)
    prof.extend(reordered)
    short_hits,bank['short_pairs']=field_pairs.search(short)
    prof.extend(short_hits)
    neighbours,bank['short_families']=field_adjacent.search(short)
    prof.extend(neighbours)
    distinct={}
    for row in z:
        k=(row['sheet'],row['source'],row['cells'],row['grade'],
           round(row['intercept'],12),round(row['scale'],12),tuple(row['exceptions']))
        if k in distinct:
            distinct[k].setdefault('other_parameterizations',[]).append({t:row[t]for t in ('model','seed','offset')})
        else:distinct[k]=row
    known={(r['source'],r['sheet'],r['cells'],r['model'],r['seed'])for r in distinct.values()}
    rest=[]
    for r in prof:
        key=(r['source'],r['sheet'],r['cells'],r['model'],r['seed'])
        if key in known:continue
        known.add(key)
        rest.append(r)
    records=list(distinct.values())+rest
    if audit.get("skill_version") in ("0.8.0-dev", "0.10.0-dev", "0.10.0-alpha", "0.10.1-alpha", "0.11.0-dev"):
        import field_prefix
        more, short_scope = field_prefix.search(seq)
        bank["checked_prefixes"] = short_scope
        short_scope["additional_records"] = 0
        short_scope["confirming_checks"] = 0
        keys = ("source", "sheet", "cells", "model", "seed", "offset")
        original = {tuple(r.get(k) for k in keys): r for r in records
                    if isinstance(r.get("offset"), int)}
        for r in more:
            previous = original.get(tuple(r[k] for k in keys))
            if previous is None:
                records.append(r)
                short_scope["additional_records"] += 1
            else:
                previous.setdefault("prefix_checks", []).append(r)
                short_scope["confirming_checks"] += 1
        for r in embedded:
            prior = original.get(tuple(r[k] for k in keys))
            if prior is None or r["stride"] != 1 or r["transform"] != "linear":
                records.append(r)
            else:
                prior.setdefault("stream_checks", []).append(r)
        # Retain an existing match and attach the second line of evidence.
        by_draw = {tuple(r.get(k) for k in keys): r for r in records
                   if isinstance(r.get("offset"), int) and r.get("stride",1)==1
                   and r.get("transform","linear")=="linear"}
        for r in groups:
            prior = by_draw.get(tuple(r[k] for k in keys)) if r["stride"] == 1 else None
            if prior is None:
                records.append(r)
            else:
                prior.setdefault("group_checks", []).append(r)
    if audit.get("skill_version")=="0.11.0-dev":
        import local_windows
        windows,bank["local_windows"]=local_windows.search(seq)
        known={(r.get("source"),r.get("sheet"),r.get("cells"),r.get("model"),r.get("seed")) for r in records}
        records.extend(r for r in windows if (r["source"],r["sheet"],r["cells"],r["model"],r["seed"]) not in known)
    import field_related
    extra,bank["related_series"]=field_related.search(seq,records)
    records.extend(extra)
    if checkpoint is not None:
        checkpoint("numerical screening", records, relationships["review"])
    import published_counts
    arith=published_counts.scan(inputs)
    hits,images=panels(inputs)
    import pdf_pairs
    extra,images['pdf_panels']=pdf_pairs.search(inputs)
    hits.extend(extra)
    for item in hits:item.update(field_triage.rank(item))
    for name,digest in inputs.items():
        if sha(Path(name))!=digest:raise ValueError('Source changed during search')
    return dict(published_counts=arith,series_checks=relationships,formula_checks=formula_means.compare(inputs),group_sizes=legend_counts.compare(inputs),repetitions=copies.finish(),inputs=inputs,coverage=coverage,scope=bank,profiles=info,images=images,
                records=records,panel_matches=hits,
                caution='Screening only. Compare data provenance, plotting, model outputs, shared controls, channels, intentional reuse and all exceptions with the originals. Fitted and fluctuation leads cannot establish the origin of raw observations.')

def compute(scan, partial=None):
    audit,source=pinned(scan)
    def save(stage, records, relationships=()):
        # Separate from the sealed result. A cutoff cannot leave a truncated
        # ledger looking like a verified final-stage output.
        tmp = partial.with_suffix(".tmp")
        with tmp.open("x", encoding="utf-8") as fp:
            json.dump(dict(state="unverified partial", stage=stage, source=source,
                           candidates=records, relationships=relationships), fp, allow_nan=False)
        tmp.replace(partial)
    return dict(source=source,**screen(audit, save if partial else None))

def main():
    cmd=argparse.ArgumentParser(description=__doc__)
    cmd.add_argument('scan',type=Path)
    cmd.add_argument('--out',type=Path,required=True)
    cmd.add_argument("--preliminary",type=Path,help=argparse.SUPPRESS)
    args=cmd.parse_args()
    args.out.mkdir(parents=True)
    partial=args.out/"unverified-partial.json"
    result=None
    if args.preliminary:
        audit,source=pinned(args.scan)
        preview=json.loads(args.preliminary.read_bytes())
        if (preview['inputs']==source['inputs'] and len(source['inputs'])==len(audit['inputs'])
                and list(preview['inputs'])==list(audit['inputs'])
                and audit['skill_version']=='0.11.0-dev'
                and all(sha(Path(k))==v for k,v in source['inputs'].items())):
            result=dict(source=source,**preview)
    if result is None:
        result=compute(args.scan, partial)
    (args.out/'fields.json').write_text(json.dumps(result,indent=1,allow_nan=False),encoding='utf-8')
    (args.out/'panels.html').write_text(field_triage.panel_worklist(result['panel_matches']),encoding='utf-8')
    if "embedded_streams" in result["scope"]:
        import embedded_streams
        (args.out/"streams.html").write_text(
            embedded_streams.worklist(result["records"], result["scope"]["embedded_streams"]),
            encoding="utf-8")
        import field_groups
        (args.out/"groups.html").write_text(field_groups.worklist(result),encoding="utf-8")
        print("Open groups.html for linked sequences, shared tails and review checks.")
        print("Open streams.html for sampled cells and repeated draws.")
    partial.unlink(missing_ok=True)
    seal(args.out)
    print('Open panels.html for grouped image matches and informational items.')
    print(len(result['records']),'numerical leads,',len(result['repetitions']['review'])+len(result['series_checks']['review']),'repeated data leads,',len(result['formula_checks']['review']),'formula leads,',len(result['panel_matches']),'local image comparisons. Check scope and limits.')
if __name__=='__main__':main()
