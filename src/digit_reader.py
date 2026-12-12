"""Read small numbers by sliding grayscale digit templates along the image.

Pipeline:
1. gray: brightness per pixel (brightest colour channel), no threshold.
2. score maps: for each digit template, normalised correlation at every
   position (cv2.matchTemplate). 1.0 = same shape, ~0 = unrelated.
   Normalised means overall brightness/contrast does not matter, only shape,
   so anti-aliased edges at 147 vs 152 barely move the score.
3. decode: choose left-to-right, non-overlapping digits (1px overlap allowed)
   that cover every column containing text, maximising width x (score - floor).
4. safety: every digit must score high and beat the best other digit at the
   same spot by a margin; text left unexplained means "unknown"; and the
   answer, redrawn from its digit variants, must resemble the image.

Templates are learned from labelled samples (see learn_templates).
"""

import json
import os
from dataclasses import dataclass

import cv2
import numpy as np

from src.screen_reader import BASE_DIR, split_digits

MODEL_DIR = os.path.join(BASE_DIR, "digit_models")

# Brightness that counts as "text" when checking which columns hold ink and
# when cutting samples apart for learning. Only used for those two jobs.
INK = {"soul": 150, "mana": 150, "capacity": 150, "food": 175}
MIN_SCORE = 0.80      # weakest acceptable digit match
MIN_MARGIN = 0.04     # best digit must beat the runner-up by this much
CANDIDATE = 0.55      # matches below this are not considered at all
MIN_INK_SHARE = 0.5   # a candidate's window must hold half the text pixels its template has
MIN_FIT = 0.72        # redrawn answer vs. image; measured: wrong combinations <= 0.60, correct unseen soul numbers >= 0.78


@dataclass
class Reading:
    value: int | None
    details: str
    digits: list          # [(digit, x, score, margin)]
    has_text: bool = True # False when the area shows no text at all


def to_gray(image):
    """Average of R, G and B. Sub-pixel anti-aliasing tints text edges blue on
    one side and orange on the other; the average treats both edges alike."""
    pixels = np.asarray(image.convert("RGB"), dtype=np.float32)
    return pixels.mean(axis=2)


# How far apart R, G and B may be for a pixel to count as white/grey text.
# Text and its anti-aliased edges stay close to grey; item icons are colourful.
MAX_TINT = 60


def text_pixels(image, font):
    """Bright, colourless pixels: what the digits are drawn with."""
    pixels = np.asarray(image.convert("RGB"), dtype=np.float32)
    tint = pixels.max(axis=2) - pixels.min(axis=2)
    return (pixels.mean(axis=2) > INK[font]) & (tint < MAX_TINT)


# --- learning ---------------------------------------------------------------

def cut_glyphs(gray, font, label):
    """Cut a sample into one grayscale crop per digit, or None if unsure.

    Learning only trusts samples whose ink splits into exactly as many
    blobs as the label has digits; merged or broken samples are skipped.
    """
    mask = gray > INK[font]
    boxes = split_digits(mask, max_inner_gap=1 if font == "food" else 0)
    if len(boxes) != len(label):
        return None
    tops = [b[1] for b in boxes]
    bottoms = [b[3] for b in boxes]
    top, bottom = min(tops), max(bottoms)
    glyphs = []
    for digit, (x0, _, x1, _) in zip(label, boxes):
        # One column of margin keeps the anti-aliased edge in the template.
        x0, x1 = max(0, x0 - 1), min(gray.shape[1], x1 + 1)
        glyphs.append((digit, gray[top:bottom, x0:x1]))
    return glyphs


# Soul, mana and capacity use the same font, so they share what is learned.
MODEL_FONT = {"soul": "stats", "mana": "stats", "capacity": "stats", "food": "food"}


def align(gray, label, templates, max_overlap=2):
    """Find where each digit of a known label sits: [(digit, x, y, w, h, score)].

    Like read(), but the digit sequence is given, so touching digits can still
    be located. Returns None when a digit has no variant or the fit is poor.
    """
    if any(d not in templates for d in label):
        return None
    gray = np.pad(gray, 1, mode="edge")
    maps = _score_maps(gray, {d: templates[d] for d in set(label)})
    # Per digit: best (score, width, y, height) at each x over its variants
    best = {}
    for digit, scores, w, ys, template in maps:
        for x, score in enumerate(scores):
            if score > best.get((digit, x), (-1,))[0]:
                best[digit, x] = (float(score), w, int(ys[x]), template.shape[0])
    width = gray.shape[1]
    # table[i][x]: best total placing label[:i+1] with digit i starting at x
    table = [dict() for _ in label]
    for i, digit in enumerate(label):
        for x in range(width):
            if (digit, x) not in best:
                continue
            score, w, y, h = best[digit, x]
            if i == 0:
                table[i][x] = (score, None)
                continue
            options = [(total, px) for px, (total, _) in table[i - 1].items()
                       if px + best[label[i - 1], px][1] - max_overlap <= x and px < x]
            if options:
                total, px = max(options)
                table[i][x] = (total + score, px)
    if not table[-1]:
        return None
    x = max(table[-1], key=lambda k: table[-1][k][0])
    placed = []
    for i in range(len(label) - 1, -1, -1):
        score, w, y, h = best[label[i], x]
        placed.append((label[i], x - 1, y - 1, w, h, score))   # undo the padding
        x = table[i][x][1]
    placed.reverse()
    return placed


def learn_templates(samples, rounds=3, min_fit=0.75):
    """Clean cuts first, then rounds of forced alignment on every sample."""
    models = _learn_from_cuts(samples)
    for _ in range(rounds):
        crops = {}
        for font, label, gray in samples:
            model = MODEL_FONT[font]
            placed = align(gray, label, models.get(model, {}))
            if not placed or min(p[5] for p in placed) < min_fit:
                continue
            for digit, x, y, w, h, _ in placed:
                if x < 0 or y < 0 or x + w > gray.shape[1] or y + h > gray.shape[0]:
                    continue
                crops.setdefault(model, {}).setdefault(digit, []).append(gray[y:y + h, x:x + w])
        for model, digits in crops.items():
            for digit, glyphs in digits.items():
                _add_variants(models.setdefault(model, {}).setdefault(digit, []), glyphs)
    return models


def _add_variants(kept, glyphs):
    for glyph in glyphs:
        if glyph.std() == 0:
            continue
        if any(k.shape == glyph.shape and
               cv2.matchTemplate(glyph.astype(np.float32), k, cv2.TM_CCOEFF_NORMED)[0, 0] > 0.99 for k in kept):
            continue
        kept.append(glyph.astype(np.float32))


def _learn_from_cuts(samples):
    """samples: [(font, label_str, gray)] -> {model font: {digit: [variants]}}.

    The same digit renders differently depending on where it falls between
    two pixels (anti-aliasing). Averaging would blur those versions together,
    so every distinct version is kept as its own variant; near-duplicates
    (correlation above 0.99 with a kept one) are dropped.
    """
    crops = {}
    for font, label, gray in samples:
        for digit, glyph in cut_glyphs(gray, font, label) or []:
            crops.setdefault(MODEL_FONT[font], {}).setdefault(digit, []).append(glyph)
    models = {}
    for model, digits in crops.items():
        # All digits of a font share one height; other heights are bad cuts
        # (an icon edge or a neighbouring number joined the digit).
        heights = [g.shape[0] for glyphs in digits.values() for g in glyphs]
        height = max(set(heights), key=heights.count)
        for digit, glyphs in digits.items():
            kept = []
            _add_variants(kept, [g for g in glyphs if g.shape[0] == height])
            if kept:
                models.setdefault(model, {})[digit] = kept
    return models


def scale_name(scale):
    """Digit pixels differ per screen scale (1x monitor, 2x Retina): one model each."""
    return f"{scale:g}x"


def model_folder(scale=1, folder=None):
    return os.path.join(folder or MODEL_DIR, scale_name(scale))


def save_models(models, scale=1, folder=None):
    base = model_folder(scale, folder)
    for model, digits in models.items():
        os.makedirs(os.path.join(base, model), exist_ok=True)
        for digit, variants in digits.items():
            for i, variant in enumerate(variants):
                np.save(os.path.join(base, model, f"{digit}_{i}.npy"), variant)


def load_models(font, scale=1, folder=None):
    path = os.path.join(model_folder(scale, folder), MODEL_FONT[font])
    models = {}
    if os.path.isdir(path):
        for name in sorted(os.listdir(path)):
            if name.endswith(".npy"):
                models.setdefault(name[0], []).append(np.load(os.path.join(path, name)))
    return models


# --- reading ----------------------------------------------------------------

def _score_maps(gray, templates):
    """[(digit, score per x, width, best y per x, variant)], one per variant that fits."""
    maps = []
    for digit, variants in templates.items():
        for template in variants:
            h, w = template.shape
            if h > gray.shape[0] or w > gray.shape[1]:
                continue
            result = cv2.matchTemplate(gray, template, cv2.TM_CCOEFF_NORMED)
            result = np.nan_to_num(result, nan=0.0)   # flat image patches give NaN
            maps.append((digit, result.max(axis=0), w, result.argmax(axis=0), template))
    return maps


def read(image, font, templates=None):
    templates = load_models(font) if templates is None else templates
    if not templates:
        return Reading(None, "no digit model learned yet", [])
    missing = sorted(set("0123456789") - set(templates))
    if missing:
        # A digit never seen cannot be told apart from the closest known one
        # (an unknown 8 reads as a confident 0), so refuse to read at all.
        return Reading(None, f"digits not learned yet: {' '.join(missing)}", [])
    gray = to_gray(image)
    # A digit touching the area's edge still needs room to slide: pad with background.
    gray = np.pad(gray, 1, mode="edge")
    ink = (np.pad(text_pixels(image, font), 1) ).any(axis=0)
    if not ink.any():
        return Reading(None, "no digits found", [], has_text=False)
    maps = _score_maps(gray, templates)
    width = gray.shape[1]

    # Best score of each digit at each x (over all its variants), for margins.
    best_at = {}
    for digit, scores, *_ in maps:
        row = best_at.setdefault(digit, np.full(width, -1.0))
        row[:len(scores)] = np.maximum(row[:len(scores)], scores)

    # How many text pixels each column holds, to check that a candidate digit
    # actually sits on text. Correlation only compares shape, so a faint
    # background texture can resemble a digit (a phantom "5" next to a lone
    # "2" at low mana); a real digit covers about as much text as its template.
    column_ink = np.pad(text_pixels(image, font), 1).sum(axis=0)

    # Candidates: (start x, end x, digit, score, margin over other digits here)
    candidates = []
    for digit, scores, w, ys, template in maps:
        template_ink = max(1, int((template > INK[font]).sum()))
        for x, score in enumerate(scores):
            if score < CANDIDATE:
                continue
            if column_ink[x:x + w].sum() < MIN_INK_SHARE * template_ink:
                continue
            others = [row[x] for d, row in best_at.items() if d != digit]
            margin = score - max(others, default=0.0)
            candidates.append((x, x + w, digit, float(score), float(margin), int(ys[x]), template))

    # Dynamic programming over columns: best[c] = best total for columns [0, c).
    # Skipping a column is only allowed when it holds no ink; a digit may
    # start one column early (adjacent digits share an anti-aliased column).
    best = [-np.inf] * (width + 1)
    back = [None] * (width + 1)
    best[0] = 0.0
    by_start = {}
    for candidate in candidates:
        by_start.setdefault(candidate[0], []).append(candidate)
    for c in range(width):
        if best[c] == -np.inf:
            continue
        if not ink[c] and best[c] > best[c + 1]:
            best[c + 1], back[c + 1] = best[c], (c, None)
        for start in (c, c - 1):
            for candidate in by_start.get(start, []):
                end = candidate[1]
                if end <= c:
                    continue
                # Count only the part of a match above the candidate floor, so a
                # wide poor match cannot outweigh a narrow good one.
                total = best[c] + (candidate[3] - CANDIDATE) * (end - start)
                if total > best[end]:
                    best[end], back[end] = total, (c, candidate)

    if best[width] == -np.inf:
        return Reading(None, "text could not be explained by known digits", [])
    chosen, c = [], width
    while c > 0:
        previous, candidate = back[c]
        if candidate is not None:
            chosen.append(candidate)
        c = previous
    chosen.reverse()
    digits = [(d, x, s, m) for x, _, d, s, m, *_ in chosen]
    if not digits:
        return Reading(None, "no digits found", [])
    weakest = min(digits, key=lambda d: d[2])
    closest = min(digits, key=lambda d: d[3])
    text = "".join(d for d, *_ in digits)
    if weakest[2] < MIN_SCORE:
        return Reading(None, f"'{text}': digit {weakest[0]} only matches {weakest[2]:.2f}", digits)
    if closest[3] < MIN_MARGIN:
        return Reading(None, f"'{text}': digit {closest[0]} is ambiguous (margin {closest[3]:.2f})", digits)
    fit = redraw_fit(gray, chosen)
    if fit < MIN_FIT:
        return Reading(None, f"'{text}': redrawn digits do not resemble the image (fit {fit:.2f})", digits)
    return Reading(int(text), f"lowest match {weakest[2]:.2f}, smallest margin {closest[3]:.2f}, "
                              f"fit {fit:.2f}", digits)


def redraw_fit(gray, chosen):
    """Draw the chosen digit variants where they were found, compare with the image.

    Each digit can match well on its own while the combination is nonsense
    (five narrow 1s on the strokes of "100"). Drawing the whole answer and
    correlating it with the whole text span catches that.
    """
    x0 = min(c[0] for c in chosen)
    x1 = max(c[1] for c in chosen)
    drawing = np.full_like(gray[:, x0:x1], -1.0)
    for x, end, _, _, _, y, template in chosen:
        h, w = template.shape
        region = drawing[y:y + h, x - x0:end - x0]
        # Light text on a dark background: where neighbouring digits overlap,
        # keep the brighter pixel. Averaging let one digit's dark border dim
        # the next digit's stroke in tightly spaced fonts (soul's "77").
        np.maximum(region, template, out=region)
    covered = drawing >= 0
    background = float(np.median(gray[:, x0:x1][~covered])) if (~covered).any() else float(gray.min())
    drawing = np.where(covered, drawing, background)
    actual = gray[:, x0:x1]
    drawing = drawing.astype(np.float32)
    if drawing.std() == 0 or actual.std() == 0:
        return 0.0
    return float(cv2.matchTemplate(actual, drawing, cv2.TM_CCOEFF_NORMED)[0, 0])
