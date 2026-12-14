"""Estimate the scan-to-template affine of a whole-card scan.

The affine is (sx, sy, tx, ty): template = (sx * scan_x + tx, sy * scan_y + ty),
in the 747 x 1038 PSD template space (same convention as proxy_calibration).

Method. For each card family ("Pokemon", "Trainer") the module averages the
edge maps (|dI/dx| and |dI/dy|) of the reviewed reference scans, each warped
into template space with its reviewed registration. Card frame edges (border,
header strip, art-window frame, panel edges, footer) line up in every card and
survive the average. Art and body text differ per card and blur away.
A new scan is registered in three steps:
  1. Separable 1-D search: column profiles fit (sx, tx), row profiles fit
     (sy, ty), each by normalized cross-correlation with the reference. The
     median registration of the family's reviewed scans, scaled to the scan's
     size, is one more start: on some holo ex scans every profile candidate
     is a false peak about 20 px off (ex10-106, ex14-92).
  2. A 2-D pattern search over all four parameters, at half resolution, then at
     full template resolution, maximizing masked normalized cross-correlation of
     the edge maps. Several profile candidates are refined, the best score wins.
  3. A parabolic sub-grid step on the final score.
The reference is built once per family and cached in memory. Nothing is written
to disk and nothing runs on import.
"""

import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

TEMPLATE_SIZE = (747, 1038)
ROOT = Path(__file__).resolve().parents[1]
FAMILIES = {"Pokemon": "Pokemon", "Trainer": "Trainer"}
# Plausible affine range for scans of unknown crop: (sx, sy) and offsets.
SX_RANGE = (1.12, 1.30)
SY_RANGE = (1.14, 1.32)
TX_RANGE = (-30.0, 40.0)
TY_RANGE = (-30.0, 40.0)
SEARCH_SCALE = 0.5   # coarse search resolution relative to the template
STRONG_PCT = 30
CONS_POW = 1
SIGMA = 1.2          # edge-map blur in template pixels

_cache = {}


# --------------------------------------------------------------------------
# Edge maps
# --------------------------------------------------------------------------

def _gray(image):
    return np.asarray(image.convert("RGB").convert("L"), dtype=np.float32)


def _edge_maps(image):
    """Return (|dI/dx|, |dI/dy|) of a PIL image in its own pixel grid."""
    gray = Image.fromarray(_gray(image).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(1.0))
    a = np.asarray(gray, dtype=np.float32)
    gx = np.zeros_like(a)
    gy = np.zeros_like(a)
    gx[:, 1:-1] = np.abs(a[:, 2:] - a[:, :-2]) * 0.5
    gy[1:-1, :] = np.abs(a[2:, :] - a[:-2, :]) * 0.5
    return gx, gy


def _warp(array, affine, size):
    """Warp a float array (scan grid) into a template-space grid of `size`.

    `affine` maps scan px to template px. `size` is (w, h) and covers the
    template at scale size[0] / 747. Out-of-scan pixels become 0.
    """
    sx, sy, tx, ty = affine
    k = size[0] / TEMPLATE_SIZE[0]
    coeffs = (1 / (k * sx), 0, -tx / sx, 0, 1 / (k * sy), -ty / sy)
    img = Image.fromarray(np.ascontiguousarray(array, dtype=np.float32), "F")
    out = img.transform(size, Image.Transform.AFFINE, coeffs, Image.Resampling.BILINEAR)
    return np.asarray(out, dtype=np.float32)


def _warp_pair(maps, affine, size):
    out = [_warp(m, affine, size) for m in maps]
    cover = _warp(np.ones_like(maps[0]), affine, size)
    return out, cover


def _blur(array, sigma):
    """Separable Gaussian blur in numpy (Pillow cannot blur float images)."""
    if sigma <= 0:
        return array
    radius = max(1, int(3 * sigma + 0.5))
    kernel = np.exp(-0.5 * (np.arange(-radius, radius + 1) / sigma) ** 2)
    kernel = (kernel / kernel.sum()).astype(np.float32)
    out = array.astype(np.float32)
    for axis in (0, 1):
        padded = np.pad(out, [(radius, radius) if a == axis else (0, 0) for a in (0, 1)], mode="edge")
        acc = np.zeros_like(out)
        for i, weight in enumerate(kernel):
            acc += weight * (padded[i:i + out.shape[0]] if axis == 0 else padded[:, i:i + out.shape[1]])
        out = acc
    return out


# --------------------------------------------------------------------------
# Family reference
# --------------------------------------------------------------------------

def _reviewed():
    with open(ROOT / "data" / "print-measurements.json", encoding="utf-8") as handle:
        return json.load(handle)


# Category of each reviewed printing, so the reference build needs no subprocess.
REVIEWED_CATEGORIES = {
    "ex7-15": "Pokemon", "ex12-83": "Pokemon", "ex8-107": "Pokemon", "ex12-48": "Pokemon",
    "ex12-49": "Pokemon", "ex12-52": "Pokemon", "ex12-53": "Pokemon", "ex12-59": "Pokemon",
    "ex12-65": "Pokemon",
    "ex5-84": "Trainer", "ex7-84": "Trainer", "ex7-87": "Trainer", "ex7-89": "Trainer",
    "ex8-92": "Trainer", "ex9-84": "Trainer", "ex12-79": "Trainer",
}


def _per_card_maps(card_id):
    """Template-space edge maps and coverage of one reviewed scan (cached)."""
    key = ("card", card_id)
    if key not in _cache:
        reg = _reviewed()[card_id]["registration"]
        with Image.open(ROOT / "assets" / "reference" / f"{card_id}.png") as source:
            maps = _edge_maps(source)
        _cache[key] = _warp_pair(maps, reg, TEMPLATE_SIZE)
    return _cache[key]


class Reference:
    """Average template-space edge maps of one card family."""

    def __init__(self, ids):
        gx = np.zeros(TEMPLATE_SIZE[::-1], np.float32)
        gy = np.zeros_like(gx)
        count = np.zeros_like(gx)
        total = np.zeros_like(gx)
        squares = np.zeros_like(gx)
        for card_id in ids:
            (mx, my), cover = _per_card_maps(card_id)
            full = cover > 0.99
            gx += np.where(full, mx, 0)
            gy += np.where(full, my, 0)
            count += full
            e = np.where(full, mx + my, 0)
            total += e
            squares += e * e
        n = len(ids)
        self.ids = list(ids)
        # Use only pixels every reference scan covers.
        safe = np.maximum(count, 1)
        # Consistency: 1 where every card has the same edge strength (frame),
        # near 0 where edges come and go (art, text).
        mean_e = total / safe
        consistency = mean_e ** 2 / np.maximum(squares / safe, 1e-6)
        strong = mean_e > np.percentile(mean_e[count >= n], STRONG_PCT)
        weight = ((count >= n) * strong * consistency ** CONS_POW).astype(np.float32)
        weight = _blur(weight, 2.0)
        weight *= (count >= n)
        gx = _blur(gx / safe, SIGMA)
        gy = _blur(gy / safe, SIGMA)
        self.full = self._pack(gx, gy, weight)
        half = (round(TEMPLATE_SIZE[0] * SEARCH_SCALE), round(TEMPLATE_SIZE[1] * SEARCH_SCALE))
        self.half = self._pack(*(np.asarray(Image.fromarray(a, "F").resize(half, Image.Resampling.BILINEAR))
                                 for a in (gx, gy)),
                               np.asarray(Image.fromarray(weight, "F").resize(half, Image.Resampling.BILINEAR)))

    def __getitem__(self, level):
        return getattr(self, level)

    @staticmethod
    def _pack(gx, gy, weight):
        w = weight.astype(np.float32)
        total = w.sum()
        out = {"w": w, "n": total, "size": (gx.shape[1], gx.shape[0])}
        for name, g in (("x", gx), ("y", gy)):
            mean = (g * w).sum() / total
            out[name] = ((g - mean) * w).astype(np.float32)
            out[name + "norm"] = float(np.sqrt((out[name] ** 2).sum()))
        return out


def reference(category, exclude=None):
    """Return the cached family Reference, optionally leaving one id out."""
    if category not in FAMILIES:
        raise ValueError(f"No reference family for category {category!r}; "
                         "supported categories are Pokemon and Trainer.")
    ids = tuple(i for i, c in REVIEWED_CATEGORIES.items() if c == category and i != exclude)
    key = ("ref", ids)
    if key not in _cache:
        _cache[key] = Reference(ids)
    return _cache[key]


# --------------------------------------------------------------------------
# Scoring
# --------------------------------------------------------------------------

def _score(ref, maps, affine, level):
    """Normalized cross-correlation (average of x and y maps) of one affine."""
    pack = ref[level]
    size = pack["size"]
    w = pack["w"]
    total = 0.0
    for name, m in zip("xy", maps):
        s = _warp(m, affine, size)
        mean = (s * w).sum() / pack["n"]
        centered = (s - mean) * w
        denom = pack[name + "norm"] * np.sqrt((centered ** 2).sum())
        total += float((pack[name] * centered).sum() / denom) if denom > 0 else 0.0
    return total / 2


def _profile_ncc(ref_profile, ref_w, scan_profile, s, t, k):
    """NCC of a template-axis profile against a scan profile mapped by u = s*x + t."""
    n = len(ref_profile)
    u = np.arange(n) / k  # template coordinate of each ref sample
    x = (u - t) / s
    valid = (x >= 0) & (x <= len(scan_profile) - 1) & (ref_w > 0)
    if valid.sum() < 0.5 * (ref_w > 0).sum():
        return -1.0
    sampled = np.interp(x[valid], np.arange(len(scan_profile)), scan_profile)
    r = ref_profile[valid]
    r = r - r.mean()
    sampled = sampled - sampled.mean()
    denom = np.sqrt((r ** 2).sum() * (sampled ** 2).sum())
    return float((r * sampled).sum() / denom) if denom > 0 else -1.0


def _axis_candidates(ref, maps, axis, count=3):
    """1-D search for (scale, offset) on one axis. axis 0 = x, 1 = y."""
    pack = ref["half"]
    k = SEARCH_SCALE
    gx, gy = maps
    if axis == 0:
        rmap, smap = pack["x"], gx
        # Rows of the scan that hold frame edges: skip the art window interior.
        rows = slice(int(smap.shape[0] * 0.02), int(smap.shape[0] * 0.98))
        ref_profile = rmap.sum(axis=0)
        ref_w = pack["w"].max(axis=0)
        scan_profile = smap[rows].sum(axis=0)
        srange, trange = SX_RANGE, TX_RANGE
    else:
        rmap, smap = pack["y"], gy
        cols = slice(int(smap.shape[1] * 0.02), int(smap.shape[1] * 0.98))
        ref_profile = rmap.sum(axis=1)
        ref_w = pack["w"].max(axis=1)
        scan_profile = smap[:, cols].sum(axis=1)
        srange, trange = SY_RANGE, TY_RANGE
    results = []
    for s in np.arange(srange[0], srange[1] + 1e-9, 0.004):
        for t in np.arange(trange[0], trange[1] + 1e-9, 0.5):
            results.append((_profile_ncc(ref_profile, ref_w, scan_profile, s, t, k), s, t))
    results.sort(reverse=True)
    picked = []
    for score, s, t in results:
        if all(abs(s - ps) > 0.012 or abs(t - pt) > 2.5 for _, ps, pt in picked):
            picked.append((score, s, t))
        if len(picked) == count:
            break
    return picked


def _prior(ref, size):
    """Median reviewed registration of the reference's scans, scaled to `size`."""
    key = ("prior", tuple(ref.ids))
    if key not in _cache:
        fits = []
        for card_id in ref.ids:
            with Image.open(ROOT / "assets" / "reference" / f"{card_id}.png") as source:
                width, height = source.size
            sx, sy, tx, ty = _reviewed()[card_id]["registration"]
            fits.append((sx * width, sy * height, tx, ty))
        _cache[key] = np.median(np.array(fits), axis=0)
    span_x, span_y, tx, ty = _cache[key]
    return (span_x / size[0], span_y / size[1], tx, ty)


def _refine(ref, maps, start, level, steps):
    """Pattern search over (sx, sy, tx, ty) with shrinking steps."""
    best = tuple(start)
    best_score = _score(ref, maps, best, level)
    for step in steps:
        deltas = np.array([step[0], step[1], step[2], step[3]])
        improved = True
        while improved:
            improved = False
            for i in range(4):
                for sign in (1, -1):
                    cand = list(best)
                    cand[i] += sign * deltas[i]
                    score = _score(ref, maps, cand, level)
                    if score > best_score + 1e-7:
                        best, best_score, improved = tuple(cand), score, True
    return best, best_score


def _parabolic(ref, maps, affine, level, deltas):
    """Sub-grid peak by a 3-point parabola on each parameter independently."""
    affine = list(affine)
    center = _score(ref, maps, affine, level)
    for i in range(4):
        lo, hi = list(affine), list(affine)
        lo[i] -= deltas[i]
        hi[i] += deltas[i]
        a, c = _score(ref, maps, lo, level), _score(ref, maps, hi, level)
        denom = a - 2 * center + c
        if denom < -1e-9:
            offset = 0.5 * (a - c) / denom
            if abs(offset) <= 1:
                affine[i] += offset * deltas[i]
    return tuple(affine)


# --------------------------------------------------------------------------
# Public API
# --------------------------------------------------------------------------

def estimate_registration(image, category, _exclude=None, _details=False):
    """Estimate (sx, sy, tx, ty) mapping a whole-card scan into template space.

    image: PIL image of a whole card (any mode); category: "Pokemon" or "Trainer".
    Raises ValueError for any other category, such as "Energy".
    """
    ref = reference(category, exclude=_exclude)
    maps = _edge_maps(image)
    x_cands = _axis_candidates(ref, maps, 0)
    y_cands = _axis_candidates(ref, maps, 1)
    starts = [(sx, sy, tx, ty) for _, sx, tx in x_cands for _, sy, ty in y_cands]
    starts.append(_prior(ref, image.size))
    results = []
    for start in starts:
        # Coarse in half-res units of template px: steps are in template px.
        fit, score = _refine(ref, maps, start, "half",
                             [(0.004, 0.004, 1.0, 1.0), (0.002, 0.002, 0.5, 0.5)])
        results.append((score, fit))
    results.sort(reverse=True)
    top = results[:2]
    final = []
    for _, start in top:
        fit, score = _refine(ref, maps, start, "full",
                             [(0.001, 0.001, 0.25, 0.25), (0.0005, 0.0005, 0.1, 0.1)])
        fit = _parabolic(ref, maps, fit, "full", (0.0005, 0.0005, 0.1, 0.1))
        final.append((_score(ref, maps, fit, "full"), fit))
    final.sort(reverse=True)
    score, fit = final[0]
    fit = tuple(float(v) for v in fit)
    return (fit, score) if _details else fit
