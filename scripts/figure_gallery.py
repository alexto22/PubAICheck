"""Screen complete figures without access to reports or expected locations."""
import itertools
from pathlib import Path
from PIL import Image
import multipanel as mp
import local_texture as local
import stacked
import bands
import figure_data
import field_context
import field_quality
import field_registration
import field_edges
import field_correspondence as fc
import lane_detail
import blot_rows
import field_detail
import well_detail
import field_routes
from read_series import sha


def panels(inputs):
    mp.cv.setNumThreads(1)
    mp.cv.setRNGSeed(27)
    scope=mp.empty()
    wells=[]
    short_rows=[]
    scope["blot_rows"]=blot_rows.empty()
    scope['well_detail']=dict(tested=0,added=0)
    scope.update(data=figure_data.empty(),gaps=[],context=[],samples=0,feature_pairs=0,band_scan=bands.empty())
    scope.update(landmarks=field_registration.empty(),object_strips=lane_detail.empty(),edge_overlap=field_edges.empty())
    frames={};strata=[];narrow=[];textures=[]
    scope['correspondence']=fc.empty()
    images=[];hits=[];views=[];strips=[];locals_=[];parts={};plots=[]
    scope["local_detail"] = field_detail.empty()
    proposals = []
    routes = []
    scope["regional_detail"] = field_routes.empty()
    for name in sorted(inputs):
        path=Path(name)
        if path.suffix.lower() not in ('.jpg','.jpeg','.png','.tiff','.tif','.bmp','.webp'):continue
        if len(images)>=24:
            scope['gaps'].append([name,'24 figure limit']);continue
        if path.is_symlink() or sha(path)!=inputs[name]:raise ValueError('Image changed')
        try:
            with Image.open(path)as im:
                a=mp.rgb(im)
                if getattr(im,'n_frames',1)>1:scope['gaps'].append([name,'First frame only'])
            frame=mp.fingerprint(a,name,scope)
            images.append(frame)
            for _,i,(x,y,r,b),_ in frame:
                crop=a[y:b,x:r]
                # Only store panel copies at the scale needed to distinguish
                # channel context, or to verify individual rows of a stack.
                lim=max(crop.shape[:2])/540
                parts[name,i]=mp.cv.resize(crop,None,fx=1/lim,fy=1/lim,interpolation=mp.cv.INTER_AREA) if lim>1 else crop.copy()
            plots.extend(figure_data.extract(a,name,scope["data"]))
            strips.extend(bands.extract(a,name,scope['band_scan']))
            short_rows.extend(blot_rows.collect(a,name,scope["blot_rows"],blot_rows.MAX_ROWS-len(short_rows)))
            desc=local.describe(a,name)
            locals_.extend(local.pair(desc,desc))
            scope['feature_pairs']+=1
            if scope['samples']+desc['lum'].size<=29_000_000:
                views.append(desc)
                scope['samples']+=int(desc['lum'].size)
            else:scope['gaps'].append([name,'Local texture checked within this figure only. Across-figure pixel budget reached.'])
            # Compare fine strip texture using the full image. All bounds
            # remain in the original pixel coordinate system.
            boxes=scope['boxes'].get(name,[])
            frames[name]=boxes+field_quality.rects(a)
            textures.extend(fc.extract(a,name,frames[name],scope['correspondence']))
            strata.extend(lane_detail.collect(a,name,scope['band_scan']['strips'].get(name,[]),scope['object_strips']))
            narrow.extend(field_edges.screen(a,name,boxes,scope['edge_overlap']))
            proposals.extend(field_detail.extract(a,name,frames[name],scope["local_detail"]))
            routes.append(field_routes.extract(a,name,frames[name],scope["regional_detail"]))
            available=200-len(wells)
            batch=well_detail.tiles(a,name) if available else []
            if not available or len(batch)>=72 or len(batch)>available:
                scope['gaps'].append([name,'Well interior candidate limit reached'])
            wells.extend(batch[:available])
            del a,desc
        except Exception as exc:
            scope['gaps'].append([name,str(exc)[:180]])
    for frame in images:hits.extend(mp.match(frame,frame,scope,limit=10000))
    for one,two in itertools.combinations(images,2):hits.extend(mp.match(one,two,scope,limit=20000))
    final=[]
    for hit in hits:
        clips=[parts[l,i]for l,i in zip(hit['labels'],hit['indices'])]
        if stacked.context(*clips):
            scope['context'].append(dict(**hit,reason='Possible shared channel or composite. Check figure legend.'))
            continue
        final.extend([hit,*stacked.split(hit,clips)])
    for one,two in itertools.combinations(views,2):
        locals_.extend(local.pair(one,two))
        scope['feature_pairs']+=1
    # Do not present a registered geographical background as an independent
    # observation when site-specific values were tested. Retain the raw log.
    aligned={h['labels'][0]for h in plots if h['method']=='matching colours at registered sites'}
    aligned.update(h['source']for h in scope['data']['different_values'])
    for h in locals_:
        if h['labels'][0]in aligned and h['labels'][0]==h['labels'][1]:
            def near_plot(sites):
                def inside(x,roi):
                    l,t,r,b=x
                    return roi[0]<=(l+r)/2<=roi[2] and roi[1]<=(t+b)/2<=roi[3]
                return any(all(inside(a,b)for a,b in zip(h['regions'],rs))for rs in (sites,sites[::-1]))
            if any(near_plot(r['regions']) for r in plots if r['method']=='matching colours at registered sites'and r['labels']==h['labels']) or any(near_plot(r['regions'])for r in scope['data']['different_values']if r['source']==h['labels'][0]):
                scope['context'].append(dict(**h,reason='Check plotted colours instead of the shared map design.'))
                continue
        if h.get('channel_context'):
            scope['context'].append(dict(**h,reason='Possible shared channel or composite. Check figure legend.'))
        else:final.append(h)
    final.extend(bands.match(strips,scope['band_scan']))
    final.extend(plots)
    del parts,images,views,strips,locals_,plots,hits
    def full_images():
        for path in frames:
            if sha(Path(path))!=inputs[path]:raise ValueError('Figure changed in registration')
            with Image.open(path)as im:
                yield path,mp.rgb(im)
    final.extend(field_registration.screen(full_images(),scope['landmarks']))
    for name,v in scope['landmarks']['views'].items():
        frames[name].extend(v.get('scattered',[]))
    final.extend(lane_detail.match(strata,scope['object_strips']))
    for row in strata:final.extend(lane_detail.within(row,scope['object_strips']))
    final.extend(narrow)
    final.extend(fc.search(textures,scope['correspondence']))
    del textures
    if scope['correspondence']['omitted']:
        scope['gaps'].append(['correspondence','Field count limit reached'])
    if scope['landmarks']['limit'] or scope['landmarks']['omitted']:
        scope['gaps'].append(['landmarks','Article size or proposal limit reached'])
    if scope['edge_overlap']['omitted']:
        scope['gaps'].append(['narrow overlaps','Candidate limit reached'])
    kept=field_context.screen(final,frames,inputs,scope)
    import field_fluorescence
    field_fluorescence.recheck(kept,scope)
    additional = field_detail.search(proposals,scope["local_detail"])
    additional.extend(field_routes.search(routes,scope["regional_detail"]))
    field_detail.merge(kept,additional,scope)
    well_detail.screen(wells,kept,scope)
    if scope["regional_detail"]["omitted"]:
        scope["gaps"].append(["regional detail","Check regional_detail for proposal and alignment limits."])
    for name in frames:
        if sha(Path(name))!=inputs[name]:raise ValueError('Figure changed while scanning')
    kept.extend(blot_rows.search(short_rows,scope["blot_rows"],kept))
    if scope["blot_rows"]["omitted"]:
        scope["gaps"].append(["blot rows","Row or comparison budget reached."])
    import field_rescue
    field_rescue.review(kept,scope,inputs)
    import image_followup
    image_followup.scan(list(frames),kept,scope)
    return kept,scope
