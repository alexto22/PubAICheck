"""Inventory vector primitives. Shared geometry is only a lead for graph review."""

import ctypes as c
import hashlib

import numpy as np
import pypdfium2.raw as lib


def paths(a, page, label):
    stats = a.cover.setdefault("vector paths", {})
    count = eligible = 0
    for n, obj in enumerate(page.get_objects(filter=[lib.FPDF_PAGEOBJ_PATH])):
        count += 1
        m = lib.FPDFPath_CountSegments(obj)
        if m < 25 or m > 100000:
            continue
        coords = []
        types = []
        for i in range(m):
            seg = lib.FPDFPath_GetPathSegment(obj, i)
            x = c.c_float()
            y = c.c_float()
            if not seg or not lib.FPDFPathSegment_GetPoint(seg, c.byref(x), c.byref(y)):
                break
            coords.append([x.value, y.value])
            types.append(lib.FPDFPathSegment_GetType(seg))
        if len(coords) != m:
            continue
        xy = np.array(coords)
        extent = np.ptp(xy, axis=0)
        if min(extent) <= 0 or min(len(np.unique(v)) for v in xy.T) < 10:
            continue
        eligible += 1
        key = hashlib.sha256(
            ((xy - xy.min(0)) / extent * 1e4).round().astype("<i4").tobytes()
            + np.asarray(types, dtype="<i4").tobytes()
        ).hexdigest()
        loc = dict(
            page=label,
            path=n + 1,
            bounds=list(obj.get_bounds()),
            segments=m,
            shape_digest=key,
        )
        if key in a.curves:
            other = a.curves[key]
            a.hit(
                "repeated vector path",
                [other["page"], label],
                dict(
                    first=other,
                    second=loc,
                    review="Check repeated graphical elements, fonts, logos and legitimate replots before interpreting as data.",
                ),
            )
        else:
            a.curves[key] = loc
    stats[label] = dict(paths=count, eligible=eligible)
