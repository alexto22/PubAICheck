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

def screen(audit):
    require_reader(audit)
    inputs={k:v['sha256']for k,v in audit['inputs'].items() if v.get('sha256')}
    for name in inputs:require_source(name)
    copies=repeated_data.Index()
    short=[];context=[];duplicates=field_copies.Review()
    seq,coverage=field_read.collect(audit,copies,short,context,duplicates)
    z,bank=field_series.search(seq) if seq else ([],{})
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
    short_hits,bank['short_pairs']=field_pairs.search(short)
    prof.extend(short_hits)
    neighbours,bank['short_families']=field_adjacent.search(short)
    prof.extend(neighbours)
    hits,images=panels(inputs)
    for item in hits:item.update(field_triage.rank(item))
    for name,digest in inputs.items():
        if sha(Path(name))!=digest:raise ValueError('Source changed during search')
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
    return dict(series_checks=duplicates.finish(),formula_checks=formula_means.compare(inputs),group_sizes=legend_counts.compare(inputs),repetitions=copies.finish(),inputs=inputs,coverage=coverage,scope=bank,profiles=info,images=images,
                records=list(distinct.values())+rest,panel_matches=hits,
                caution='Screening only. Compare data provenance, plotting, model outputs, shared controls, channels, intentional reuse and all exceptions with the originals. Fitted and fluctuation leads cannot establish the origin of raw observations.')

def compute(scan):
    audit,source=pinned(scan)
    return dict(source=source,**screen(audit))

def main():
    cmd=argparse.ArgumentParser(description=__doc__)
    cmd.add_argument('scan',type=Path)
    cmd.add_argument('--out',type=Path,required=True)
    args=cmd.parse_args()
    result=compute(args.scan)
    args.out.mkdir(parents=True)
    (args.out/'fields.json').write_text(json.dumps(result,indent=1,allow_nan=False),encoding='utf-8')
    seal(args.out)
    print(len(result['records']),'numerical leads,',len(result['repetitions']['review'])+len(result['series_checks']['review']),'repeated data leads,',len(result['formula_checks']['review']),'formula leads,',len(result['panel_matches']),'local image comparisons. Check scope and limits.')
if __name__=='__main__':main()
