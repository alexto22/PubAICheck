"""Recover candidate marker centres, separately from numerical source measurements.

PDF units follow the page content stream. SVG coordinates follow the root user space.
Never assume either drawing order or axis semantics is experimental order.
"""

import ctypes as ct
import math
import re
from collections import defaultdict, Counter
from defusedxml import ElementTree as ET
import numpy as np


def identity():
    return np.eye(3)


def matrix(a, b, c, d, e, f):
    return np.array([[a, c, e], [b, d, f], [0.0, 0.0, 1.0]], float)


def transformed(T, x, y, w, h):
    a, b, _ = T @ [x, y, 1.0]
    u, v = np.abs(T[:2, :2]) @ [w, h]
    return float(a), float(b), float(u), float(v)


def pdf_paths(a, page, label):
    """Account for form matrices outside leaf object bounds."""
    import pypdfium2.raw as p

    def collect():
        for i, obj in enumerate(
            page.get_objects(filter=[p.FPDF_PAGEOBJ_PATH], max_depth=12), 1
        ):
            if i > 90000:
                a.skip("marker geometry", label, "Path limit reached.")
                break
            count = p.FPDFPath_CountSegments(obj)
            if count < 3 or count > 42:
                continue
            fill, stroke = ct.c_int(), ct.c_int()
            if not p.FPDFPath_GetDrawMode(
                obj, ct.byref(fill), ct.byref(stroke)
            ) or not (fill.value or stroke.value):
                continue
            color = [ct.c_uint() for _ in range(4)]
            get = (
                p.FPDFPageObj_GetFillColor
                if fill.value
                else p.FPDFPageObj_GetStrokeColor
            )
            if not get(obj, *[ct.byref(x) for x in color]) or not color[3].value:
                continue
            x, y, r, t = obj.get_bounds()
            T = identity()
            parent = obj.container
            while parent is not None:
                T = matrix(*parent.get_matrix().get()) @ T
                parent = parent.container
            cx, cy, w, h = transformed(T, (x + r) * 0.5, (y + t) * 0.5, r - x, t - y)
            l, b, rr, tt = page.get_bbox()
            if not l <= cx <= rr or not b <= cy <= tt:
                continue
            yield (
                i,
                cx,
                cy,
                w,
                h,
                "path-" + str(count),
                ",".join(str(x.value) for x in color),
            )

    register(
        a, label, collect(), 0.002, "PDF points, drawing order, path number (1-based)"
    )


NUMBER = r"[-+]?(?:\d*\.?\d+|\d+\.?)(?:[eE][-+]?\d+)?"


def scalar(s):
    if s is None:
        return 0.0
    if not re.fullmatch(NUMBER + r"(?:px)?", s.strip()):
        raise ValueError("unsupported length")
    return float(s.strip().removesuffix("px"))


def transform(s):
    T = identity()
    while s.strip(" ,\n\t"):
        m = re.match(r"[\s,]*([A-Za-z]+)\s*\(([^)]*)\)", s)
        if not m:
            raise ValueError("unsupported transform")
        v = [float(x) for x in re.findall(NUMBER, m[2])]
        if re.sub(NUMBER, "", m[2]).strip(" ,\n\t"):
            raise ValueError("malformed transform")
        name = m[1]
        if name == "translate" and len(v) in (1, 2):
            t = matrix(1, 0, 0, 1, v[0], v[1] if len(v) > 1 else 0)
        elif name == "scale" and len(v) in (1, 2):
            t = matrix(v[0], 0, 0, v[-1], 0, 0)
        elif name == "matrix" and len(v) == 6:
            t = matrix(*v)
        elif name == "rotate" and len(v) in (1, 3):
            th = math.radians(v[0])
            c = math.cos(th)
            d = math.sin(th)
            x, y = v[1:] or (0.0, 0.0)
            t = matrix(c, d, -d, c, x - x * c + y * d, y - x * d - y * c)
        else:
            raise ValueError("unsupported transform")
        T = T @ t
        s = s[m.end() :]
    if not np.isfinite(T).all() or np.max(abs(T)) > 1.0e8:
        raise ValueError("invalid transform")
    return T


def svg(a, p, label):
    if p.stat().st_size > 16 * 10**6:
        raise ValueError("SVG over 16 MB")
    root = ET.parse(p, forbid_entities=True, forbid_external=True).getroot()
    nodes = list(root.iter())
    if len(nodes) > 150000:
        raise ValueError("SVG over 150,000 nodes")
    ids = {e.get("id"): e for e in nodes if e.get("id")}

    def kind(e):
        return e.tag.rsplit("}", 1)[-1]

    if kind(root) != "svg":
        raise ValueError("expected SVG")
    counts = Counter()
    positions = {id(e): i for i, e in enumerate(nodes, 1)}

    def walk(e, T, style, depth=0, reuse=None):
        if depth > 64:
            counts["depth"] += 1
            return
        tag = kind(e)
        if tag in {
            "defs",
            "symbol",
            "clipPath",
            "mask",
            "pattern",
            "marker",
            "title",
            "desc",
            "metadata",
            "text",
        }:
            return
        if tag == "style":
            counts["external or stylesheet rules not resolved"] += 1
            return
        attrs = {
            **style,
            **e.attrib,
            **{
                k.strip(): v.strip()
                for k, _, v in (s.partition(":") for s in e.get("style", "").split(";"))
                if k
            },
        }
        if attrs.get("display") == "none" or attrs.get("visibility") in (
            "hidden",
            "collapse",
        ):
            return
        try:
            if scalar(attrs.get("opacity", "1")) <= 0:
                return
            T = T @ transform(e.get("transform", ""))
            inherited = {
                k: v
                for k, v in attrs.items()
                if k in ("fill", "stroke", "fill-opacity", "stroke-opacity", "opacity")
            }
            if tag == "g" or (tag == "svg" and not depth):
                if reuse:
                    counts["group references"] += 1
                    return
                for child in e:
                    yield from walk(child, T, inherited, depth + 1)
                return
            idx = reuse or positions[id(e)]

            def value(x):
                return scalar(e.get(x))

            if tag == "use" and not reuse:
                ref = e.get("href", e.get("{http://www.w3.org/1999/xlink}href", ""))
                if not ref.startswith("#") or ref[1:] not in ids:
                    counts["unresolved or external reference"] += 1
                    return
                U = matrix(1, 0, 0, 1, value("x"), value("y"))
                yield from walk(ids[ref[1:]], T @ U, inherited, depth + 1, idx)
                return
            if tag == "circle":
                x, y, w, h = value("cx"), value("cy"), value("r") * 2, value("r") * 2
            elif tag == "ellipse":
                x, y, w, h = value("cx"), value("cy"), value("rx") * 2, value("ry") * 2
            elif tag == "rect":
                w, h = value("width"), value("height")
                x, y = value("x") + w / 2, value("y") + h / 2
            elif tag == "path" and reuse:
                # Matplotlib-style point symbols with absolute, paired coordinates.
                q = e.get("d", "")
                if (
                    len(q) > 2048
                    or re.sub(NUMBER, "", q)
                    .translate(str.maketrans("", "", "MLCQZz,"))
                    .strip()
                ):
                    counts["unsupported marker symbol"] += 1
                    return
                v = np.asarray([float(z) for z in re.findall(NUMBER, q)]).reshape(-1, 2)
                if len(v) < 3:
                    raise ValueError("short definition")
                w, h = np.ptp(v, axis=0)
                x, y = (v.min(axis=0) + v.max(axis=0)) / 2
                tag = "use-" + e.get("id", "")[:70]
            else:
                counts["other elements"] += 1
                return
            ink = attrs.get("fill", "black")
            if ink in ("none", "transparent") or not scalar(
                attrs.get("fill-opacity", "1")
            ):
                ink = attrs.get("stroke", "none")
                if ink in ("none", "transparent") or not scalar(
                    attrs.get("stroke-opacity", "1")
                ):
                    return
            if w <= 0 or h <= 0:
                return
            yield idx, *transformed(T, x, y, w, h), tag, ink[:100]
        except (ValueError, OverflowError):
            counts["length, symbol or transform"] += 1

    register(
        a,
        label,
        walk(root, identity(), {}),
        0.001,
        "SVG root user units, drawing order, XML element number (1-based)",
    )
    if counts:
        a.cover["marker geometry"][label]["unsupported"] = dict(counts)
        a.skip(
            "marker geometry",
            label,
            "Partial SVG coverage. Inspect styling, clipping, visibility and unsupported elements.",
        )
    a.meta[label]["role"] = "SVG marker geometry only"


def register(a, label, objects, precision, units):
    if a.args.mode == "quick":
        return
    stats = a.cover.setdefault("marker geometry", {}).setdefault(
        label, dict(small_objects=0, groups=0, grouped_points=0)
    )
    groups = defaultdict(list)
    for i, x, y, w, h, shape, ink in objects:
        if not (
            0.3 <= min(w, h)
            and max(w, h) <= 32
            and 0.55 <= w / h <= 1.85
            and abs(x) + abs(y) < 1e6
        ):
            continue
        # Partition coarsely by size and fill. An axis or colour cannot identify a sample.
        key = (shape, ink, round(w * 4) / 4, round(h * 4) / 4)
        if stats["small_objects"] >= 25000:
            a.skip("marker geometry", label, "Small object limit reached.")
            break
        groups[key].append((i, x, y))
        stats["small_objects"] += 1
    for (shape, ink, w, h), pts in groups.items():
        if len(pts) < 6:
            continue
        if stats["groups"] >= 256 or getattr(a, "marker_count", 0) + len(pts) > 70000:
            a.skip(
                "marker geometry",
                label,
                "Marker inventory limit. Inspect panels separately.",
            )
            break
        xy = np.array([[x, y] for i, x, y in pts])
        if len(np.unique(xy, axis=0)) < 6:
            continue
        ext = np.ptp(xy, axis=0)
        if max(ext) < max(w, h) * 1.5:
            continue
        stats["groups"] += 1
        stats["grouped_points"] += len(pts)
        a.marker_count = getattr(a, "marker_count", 0) + len(pts)
        idx = stats["groups"]
        labels = ["Uncalibrated graphic coordinate"] * 2
        for k in (0, 1):
            if ext[k] < max(3 * (w, h)[k], 0.15 * ext[1 - k]):
                labels[k] = "Possible jitter or layout spacing"
        ids = [i for i, x, y in pts]
        a.marker_inventory.append(
            dict(
                source=label,
                group=idx,
                shape=shape,
                ink=ink,
                size=[w, h],
                roles=labels,
                geometry_tolerance=precision,
                coordinates=xy.tolist(),
                indices=ids,
                units=units,
                caution="Confirm the visible panel, clipping, series, order, calibrated axes and any plotting jitter.",
            )
        )
        a.discovery.markers(label, idx, xy, ids, precision, labels)
