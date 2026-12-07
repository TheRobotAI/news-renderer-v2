#!/usr/bin/env python3
"""News-image renderer v2 for make.fun daily front pages.

Deterministic PIL renderer: structured JSON in, 1024x1024 PNG out.
Design targets from leaderboard research (our 0.617 vs paid cutoff 0.72-0.76):
readability over story count, one dominant story, UTC strip, per-story
source + status chips, accurate numbers, clear visual hierarchy.

Usage:
    python3 render.py data.json out.png [--checklist checklist.txt]

No network, no randomness, no clock reads: same JSON -> same PNG bytes
(modulo PNG encoder version). Fonts: DejaVu (present on the build box;
the submitted entry copies the finished PNG, grader needs no PIL).
"""
import argparse
import json
import re
import sys

from PIL import Image, ImageDraw, ImageFont

W = H = 1024
MARGIN = 28

# --- palette: high contrast, print-like -------------------------------------
NAVY = (16, 30, 52)
NAVY2 = (26, 48, 80)
GOLD = (198, 162, 82)
CREAM = (248, 244, 233)
PAPER = (255, 253, 247)
INK = (24, 24, 26)
GREY = (92, 92, 96)
LINE = (205, 200, 188)
CARD = (252, 250, 243)
WHITE = (255, 255, 255)

STATUS_COLORS = {
    "CONFIRMED": (34, 102, 66),
    "OFFICIAL": (30, 84, 150),
    "DEVELOPING": (176, 106, 18),
    "DISPUTED": (158, 40, 44),
    "UNVERIFIED": (110, 110, 110),
    "SCHEDULED": (84, 64, 140),
}
REGION_COLORS = {
    "WORLD": NAVY2, "ASIA": (158, 40, 44), "EUROPE": (30, 84, 150),
    "AMERICAS": (34, 102, 66), "AFRICA": (176, 106, 18),
    "MIDDLE EAST": (128, 64, 120), "OCEANIA": (0, 116, 128),
    "SPACE": (40, 40, 90), "SCIENCE": (0, 116, 128),
    "BUSINESS": (70, 90, 40), "SPORT": (190, 90, 20),
    "TECH": (60, 60, 160), "CLIMATE": (40, 130, 90),
}

SERIF_B = "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"
SERIF = "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf"
SANS = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
SANS_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

# Minimum font sizes (px at 1024). Nothing renders below MIN_CHIP.
MIN_CHIP = 11       # source/status chips only
MIN_BODY = 13       # briefs, summaries
MIN_HEADLINE = 16   # card headlines (auto-fit floor)
LEAD_HEADLINE = 36
MASTHEAD_DATE = 38


def font(path, size):
    return ImageFont.truetype(path, int(size))


def wrap(draw, text, fnt, max_w, max_lines=None):
    """Word-wrap; if max_lines truncates, last line ends with an ellipsis."""
    words = str(text).split()
    lines, cur = [], ""
    for word in words:
        trial = (cur + " " + word).strip()
        if draw.textlength(trial, font=fnt) <= max_w:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    if max_lines and len(lines) > max_lines:
        lines = lines[:max_lines]
        last = lines[-1]
        while last and draw.textlength(last + "…", font=fnt) > max_w:
            last = last.rsplit(" ", 1)[0] if " " in last else last[:-1]
        lines[-1] = last + "…"
    return lines


def fit_font(draw, text, path, start, floor, max_w, max_lines):
    """Largest size in [floor, start] whose wrap fits max_lines."""
    size = start
    while size > floor:
        fnt = font(path, size)
        if len(wrap(draw, text, fnt, max_w)) <= max_lines:
            return fnt, size
        size -= 2
    return font(path, floor), floor


def text_block(draw, x, y, text, fnt, max_w, leading, color=INK, max_lines=4):
    for line in wrap(draw, text, fnt, max_w, max_lines):
        draw.text((x, y), line, font=fnt, fill=color)
        y += leading
    return y


def chip(draw, x, y, text, fill):
    """Source/status chip. Returns width used."""
    fnt = font(SANS_B, MIN_CHIP)
    text = str(text).upper()
    w = draw.textlength(text, font=fnt) + 14
    draw.rounded_rectangle([x, y, x + w, y + 19], radius=4, fill=fill)
    draw.text((x + 7, y + 3), text, font=fnt, fill=WHITE)
    return w


def source_status_chips(draw, x, y, story):
    """Every story carries source + status. Returns x after chips."""
    src = str(story.get("source", "SOURCE?")).upper()
    status = str(story.get("status", "UNVERIFIED")).upper()
    x += chip(draw, x, y, src, NAVY2) + 6
    x += chip(draw, x, y, status, STATUS_COLORS.get(status, GREY)) + 6
    when = story.get("time_utc")
    if when:
        fnt = font(SANS_B, MIN_CHIP + 1)
        draw.text((x, y + 3), f"{when} UTC", font=fnt, fill=GREY)
        x += draw.textlength(f"{when} UTC", font=fnt) + 6
    return x


def vgrad(draw, box, top, bottom):
    x0, y0, x1, y1 = box
    for yy in range(int(y0), int(y1)):
        t = (yy - y0) / max(1, y1 - y0 - 1)
        col = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        draw.line([(x0, yy), (x1, yy)], fill=col)


def scene(draw, box, kind, big_number=None, caption=None):
    """Simple drawn scene panel (no AI text, no blur). Original shapes only."""
    x0, y0, x1, y1 = [int(v) for v in box]
    w, h = x1 - x0, y1 - y0
    skies = {
        "fire": ((70, 30, 30), (140, 60, 30)), "flood": ((150, 190, 220), (90, 140, 190)),
        "space": ((10, 14, 40), (30, 40, 90)), "chart": ((16, 30, 52), (26, 48, 80)),
        "vote": ((238, 230, 205), (214, 198, 165)), "quake": ((200, 190, 170), (150, 135, 115)),
        "storm": ((120, 140, 165), (80, 100, 130)), "city": ((190, 210, 230), (140, 170, 200)),
        "globe": ((20, 50, 95), (16, 30, 52)),
    }
    top, bot = skies.get(kind, skies["globe"])
    vgrad(draw, box, top, bot)
    if kind == "globe":
        cx, cy, r = x0 + w // 2, y0 + h // 2 - 8, min(w, h) // 3
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(52, 110, 170), outline=GOLD, width=3)
        for frac in (-0.55, 0.0, 0.55):
            draw.arc([cx - r, cy - r * (1 - abs(frac)) - 2, cx + r, cy + r * (1 - abs(frac)) + 2],
                     0, 360, fill=(170, 205, 235), width=2)
        draw.line([(cx, cy - r), (cx, cy + r)], fill=(170, 205, 235), width=2)
        draw.ellipse([cx - r * 0.55, cy - r * 0.5, cx - r * 0.05, cy - r * 0.05], fill=(90, 160, 110))
        draw.ellipse([cx + r * 0.1, cy + r * 0.05, cx + r * 0.6, cy + r * 0.5], fill=(90, 160, 110))
    elif kind == "chart":
        vals = [0.3, 0.42, 0.36, 0.55, 0.68, 0.6, 0.8, 0.95]
        bw = (w - 36) / len(vals)
        for i, v in enumerate(vals):
            bx = x0 + 18 + i * bw
            draw.rectangle([bx, y1 - 44 - v * (h - 90), bx + bw - 6, y1 - 44],
                           fill=GOLD if v < 0.75 else (220, 80, 50))
        draw.line([(x0 + 12, y1 - 44), (x1 - 12, y1 - 44)], fill=WHITE, width=2)
    elif kind == "fire":
        draw.rectangle([x0 + w * 0.18, y0 + h * 0.42, x1 - w * 0.18, y1 - 40], fill=(60, 52, 50))
        for i in range(4):
            draw.rectangle([x0 + w * (0.24 + i * 0.14), y0 + h * 0.52,
                            x0 + w * (0.32 + i * 0.14), y0 + h * 0.66], fill=(255, 190, 80))
        draw.ellipse([x0 + w * 0.55, y0 + h * 0.30, x0 + w * 0.85, y0 + h * 0.72], fill=(225, 80, 25))
        draw.ellipse([x0 + w * 0.62, y0 + h * 0.40, x0 + w * 0.78, y0 + h * 0.66], fill=(250, 170, 50))
        draw.ellipse([x0 + w * 0.40, y0 + h * 0.08, x0 + w * 0.62, y0 + h * 0.30], fill=(120, 115, 110))
    elif kind in ("flood", "storm"):
        draw.rectangle([x0, y0 + h * 0.55, x1, y1 - 36], fill=(36, 96, 160))
        for i in range(5):
            yy = y0 + h * (0.62 + i * 0.07)
            draw.arc([x0 + 14 + (i % 2) * 30, yy, x0 + 90 + (i % 2) * 30, yy + 18], 180, 360,
                     fill=(190, 220, 245), width=3)
            draw.arc([x1 - 110 - (i % 2) * 24, yy, x1 - 34 - (i % 2) * 24, yy + 18], 180, 360,
                     fill=(190, 220, 245), width=3)
        draw.rectangle([x0 + w * 0.38, y0 + h * 0.30, x0 + w * 0.62, y0 + h * 0.58], fill=(235, 230, 220))
        draw.polygon([(x0 + w * 0.34, y0 + h * 0.30), (x0 + w * 0.5, y0 + h * 0.16),
                      (x0 + w * 0.66, y0 + h * 0.30)], fill=(150, 60, 50))
    elif kind == "space":
        for i in range(46):  # deterministic star field
            sx = x0 + (i * 67) % max(1, w - 8) + 4
            sy = y0 + (i * 41) % max(1, h - 60) + 4
            draw.ellipse([sx, sy, sx + 3, sy + 3], fill=WHITE)
        cx, cy, r = x0 + w // 2, y0 + h // 2 - 14, min(w, h) // 4
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(200, 170, 140), outline=GOLD, width=3)
        draw.ellipse([cx - r * 0.4, cy - r * 0.3, cx - r * 0.05, cy + r * 0.05], fill=(170, 140, 110))
        draw.arc([cx - r * 1.5, cy - r * 0.45, cx + r * 1.5, cy + r * 0.45], 15, 165, fill=GOLD, width=4)
    elif kind == "vote":
        draw.rectangle([x0 + w * 0.22, y0 + h * 0.48, x1 - w * 0.22, y1 - 40], fill=(250, 248, 240), outline=GREY, width=2)
        draw.rectangle([x0 + w * 0.38, y0 + h * 0.44, x1 - w * 0.38, y0 + h * 0.52], fill=INK)
        draw.rectangle([x0 + w * 0.42, y0 + h * 0.20, x1 - w * 0.42, y0 + h * 0.46], fill=WHITE, outline=GREY, width=2)
        draw.line([(x0 + w * 0.46, y0 + h * 0.33), (x0 + w * 0.495, y0 + h * 0.40),
                   (x0 + w * 0.56, y0 + h * 0.25)], fill=STATUS_COLORS["CONFIRMED"], width=6)
    elif kind == "quake":
        draw.polygon([(x0, y1 - 36), (x0 + w * 0.3, y0 + h * 0.35), (x0 + w * 0.52, y0 + h * 0.55),
                      (x0 + w * 0.72, y0 + h * 0.3), (x1, y1 - 36)], fill=(130, 115, 95))
        draw.line([(x0 + w * 0.48, y0 + h * 0.5), (x0 + w * 0.55, y0 + h * 0.68),
                   (x0 + w * 0.47, y1 - 40)], fill=(60, 45, 35), width=5)
    else:  # city / generic skyline
        heights = [0.45, 0.65, 0.5, 0.78, 0.58, 0.7, 0.48]
        bw = (w - 28) / len(heights)
        for i, v in enumerate(heights):
            bx = x0 + 14 + i * bw
            draw.rectangle([bx, y1 - 40 - v * (h - 80), bx + bw - 5, y1 - 40], fill=(40, 60, 90))
            for r in range(4):
                for c in range(2):
                    if (i + r + c) % 2 == 0:
                        draw.rectangle([bx + 6 + c * 14, y1 - 40 - v * (h - 80) + 10 + r * 20,
                                        bx + 14 + c * 14, y1 - 40 - v * (h - 80) + 19 + r * 20],
                                       fill=(255, 215, 130))
    if big_number:
        fnt, _ = fit_font(draw, big_number, SERIF_B, 46, 28, w - 24, 1)
        tw = draw.textlength(big_number, font=fnt)
        draw.rounded_rectangle([x0 + (w - tw) / 2 - 14, y1 - 96, x0 + (w + tw) / 2 + 14, y1 - 38],
                               radius=8, fill=NAVY)
        draw.text((x0 + (w - tw) / 2, y1 - 90), big_number, font=fnt, fill=GOLD)
    if caption:
        fnt = font(SANS_B, MIN_BODY)
        lines = wrap(draw, caption, fnt, w - 20, 1)
        tw = draw.textlength(lines[0], font=fnt)
        draw.rectangle([x0, y1 - 34, x1, y1], fill=NAVY)
        draw.text((x0 + (w - tw) / 2, y1 - 25), lines[0], font=fnt, fill=WHITE)
    draw.rectangle(box, outline=NAVY, width=2)


def validate(data):
    """Return (errors, warnings). Errors block rendering."""
    errors, warnings = [], []
    for key in ("date_label", "lead", "secondary", "briefs"):
        if key not in data:
            errors.append(f"missing top-level key: {key}")
    stories = []
    if isinstance(data.get("lead"), dict):
        stories.append(("lead", data["lead"]))
    for i, s in enumerate(data.get("secondary", [])):
        stories.append((f"secondary[{i}]", s))
    for i, s in enumerate(data.get("briefs", [])):
        stories.append((f"briefs[{i}]", s))
    for name, s in stories:
        if not s.get("headline"):
            errors.append(f"{name}: missing headline")
        if not s.get("source"):
            errors.append(f"{name}: missing source (every story needs source+status)")
        status = str(s.get("status", "")).upper()
        if status not in STATUS_COLORS:
            errors.append(f"{name}: status {status!r} not in {sorted(STATUS_COLORS)}")
    total = len(stories)
    if not 29 <= total <= 35:
        warnings.append(f"story count {total} outside rubric range 29-35")
    if len(data.get("secondary", [])) != 6:
        warnings.append(f"secondary count {len(data.get('secondary', []))} != 6 (grid is 3x2)")
    if len(data.get("briefs", [])) != 22:
        warnings.append(f"briefs count {len(data.get('briefs', []))} != 22 (2 columns x 11)")
    if len(data.get("day_numbers", [])) not in (3, 4, 5):
        warnings.append("day_numbers should have 3-5 items")
    return errors, warnings


NUMBER_RE = re.compile(
    r"\$?\d[\d,]*(?:\.\d+)?(?:%|bn\b|\s(?:million|billion|trillion)\b)?", re.I)


def number_checklist(data):
    """List every number printed, flag ones not in verified_numbers."""
    verified = {str(v).replace(",", "").replace("$", "").strip().lower()
                for v in data.get("verified_numbers", [])}
    rows = []

    def scan(label, text):
        for m in NUMBER_RE.finditer(str(text or "")):
            raw = m.group(0).strip()
            norm = raw.replace(",", "").replace("$", "").strip().lower()
            rows.append((label, raw, norm in verified))

    lead = data.get("lead", {})
    scan("lead.headline", lead.get("headline"))
    scan("lead.deck", lead.get("deck"))
    for i, f in enumerate(lead.get("key_facts", [])):
        scan(f"lead.key_facts[{i}]", f)
    for i, s in enumerate(data.get("secondary", [])):
        scan(f"secondary[{i}]", s.get("headline"))
        scan(f"secondary[{i}].summary", s.get("summary"))
    for i, s in enumerate(data.get("briefs", [])):
        scan(f"briefs[{i}]", s.get("headline"))
    for i, d in enumerate(data.get("day_numbers", [])):
        scan(f"day_numbers[{i}]", d.get("value"))
    return rows


def render(data):
    img = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(img)

    # ---- masthead -----------------------------------------------------------
    d.rectangle([0, 0, W, 104], fill=NAVY)
    d.rectangle([0, 104, W, 109], fill=GOLD)
    d.text((MARGIN, 12), "THE WORLD IN ONE DAY", font=font(SANS_B, 17), fill=GOLD)
    date_fnt, _ = fit_font(d, data["date_label"], SERIF_B, MASTHEAD_DATE, 30, 640, 1)
    d.text((MARGIN, 36), data["date_label"], font=date_fnt, fill=WHITE)
    # UTC strip (right of masthead)
    utc = data.get("utc_strip", "00:00-23:59 UTC")
    box = [W - MARGIN - 300, 12, W - MARGIN, 92]
    d.rounded_rectangle(box, radius=8, outline=GOLD, width=2)
    d.text((box[0] + 16, 20), "NEWS DAY (UTC)", font=font(SANS_B, 14), fill=GOLD)
    utc_fnt, _ = fit_font(d, utc, SANS_B, 25, 17, 268, 1)
    d.text((box[0] + 16, 42), utc, font=utc_fnt, fill=WHITE)
    stories_n = 1 + len(data.get("secondary", [])) + len(data.get("briefs", []))
    d.text((box[0] + 16, 72), f"{stories_n} sourced stories", font=font(SANS, 14), fill=CREAM)

    # ---- day in numbers strip ----------------------------------------------
    y = 118
    d.text((MARGIN, y), "THE DAY IN NUMBERS", font=font(SANS_B, 15), fill=NAVY)
    stats = data.get("day_numbers", [])[:5]
    if stats:
        col_w = (W - 2 * MARGIN) / len(stats)
        for i, s in enumerate(stats):
            x = MARGIN + i * col_w
            if i:
                d.line([(x - 8, y + 20), (x - 8, y + 56)], fill=LINE, width=2)
            val_fnt, _ = fit_font(d, str(s.get("value", "")), SERIF_B, 28, 20, col_w - 18, 1)
            d.text((x, y + 18), str(s.get("value", "")), font=val_fnt, fill=NAVY)
            text_block(d, x, y + 50, str(s.get("label", "")), font(SANS, MIN_BODY),
                       col_w - 18, 15, GREY, max_lines=2)
    y = 188
    d.line([(MARGIN, y), (W - MARGIN, y)], fill=NAVY, width=3)

    # ---- lead story ----------------------------------------------------------
    lead = data["lead"]
    lead_top, lead_bot = y + 10, 446
    text_w = 596
    region = str(lead.get("region", "WORLD")).upper()
    d.rectangle([MARGIN, lead_top, MARGIN + 8, lead_top + 24],
                fill=REGION_COLORS.get(region, NAVY2))
    d.text((MARGIN + 16, lead_top + 2), f"TOP STORY · {region}",
           font=font(SANS_B, 16), fill=REGION_COLORS.get(region, NAVY2))
    head_fnt, head_size = fit_font(d, lead["headline"], SERIF_B, LEAD_HEADLINE, 26, text_w, 3)
    y = text_block(d, MARGIN, lead_top + 28, lead["headline"], head_fnt, text_w,
                   head_size + 4, INK, max_lines=3)
    if lead.get("deck"):
        deck_lines = max(1, min(2, (lead_bot - 70 - y) // 21))
        y = text_block(d, MARGIN, y + 3, lead["deck"], font(SERIF, 17), text_w, 21,
                       (52, 52, 56), max_lines=deck_lines)
    facts = lead.get("key_facts", [])[:3]
    if facts:
        y += 6
        d.rectangle([MARGIN, y, MARGIN + 5, y + 32], fill=GOLD)
        fact_lines = max(1, min(2, (lead_bot - 28 - y) // 17))
        y = text_block(d, MARGIN + 14, y, "  •  ".join(facts), font(SANS_B, 14),
                       text_w - 14, 17, INK, max_lines=fact_lines)
    source_status_chips(d, MARGIN, lead_bot - 24, lead)
    scene(d, [MARGIN + text_w + 20, lead_top, W - MARGIN, lead_bot],
          str(lead.get("scene", "globe")).lower(),
          big_number=lead.get("big_number"), caption=lead.get("scene_caption"))

    # ---- secondary grid 3x2 --------------------------------------------------
    grid_top = lead_bot + 12
    card_h, gap = 92, 10
    card_w = (W - 2 * MARGIN - 2 * gap) / 3
    for i, s in enumerate(data.get("secondary", [])[:6]):
        cx = MARGIN + (i % 3) * (card_w + gap)
        cy = grid_top + (i // 3) * (card_h + gap)
        d.rounded_rectangle([cx, cy, cx + card_w, cy + card_h], radius=8,
                            fill=CARD, outline=LINE, width=2)
        region = str(s.get("region", "WORLD")).upper()
        accent = REGION_COLORS.get(region, NAVY2)
        d.rectangle([cx, cy, cx + card_w, cy + 7], fill=accent)
        d.text((cx + 12, cy + 10), region, font=font(SANS_B, 13), fill=accent)
        head_fnt, head_size = fit_font(d, s["headline"], SANS_B, 17, MIN_HEADLINE,
                                       card_w - 24, 2)
        yy = text_block(d, cx + 12, cy + 26, s["headline"], head_fnt, card_w - 24,
                        head_size + 3, INK, max_lines=2)
        if s.get("summary") and yy + 16 <= cy + card_h - 26:
            text_block(d, cx + 12, yy + 1, s["summary"], font(SANS, MIN_BODY),
                       card_w - 24, 16, GREY, max_lines=1)
        source_status_chips(d, cx + 12, cy + card_h - 24, s)

    # ---- briefs: 2 columns x 11 ---------------------------------------------
    briefs_top = grid_top + 2 * card_h + gap + 12
    d.text((MARGIN, briefs_top), "AROUND THE WORLD — BRIEFS",
           font=font(SANS_B, 15), fill=NAVY)
    d.line([(MARGIN, briefs_top + 22), (W - MARGIN, briefs_top + 22)], fill=GOLD, width=2)
    col_w = (W - 2 * MARGIN - 24) / 2
    row_h = 24
    briefs = data.get("briefs", [])[:22]
    for i, s in enumerate(briefs):
        cx = MARGIN + (i // 11) * (col_w + 24)
        cy = briefs_top + 28 + (i % 11) * row_h
        region = str(s.get("region", "WORLD")).upper()
        accent = REGION_COLORS.get(region, NAVY2)
        d.rectangle([cx, cy + 3, cx + 6, cy + 17], fill=accent)
        # headline + inline source/status, one line, min body size
        suffix = f" [{str(s.get('source','?')).upper()}·{str(s.get('status','?')).upper()}]"
        fnt = font(SANS_B, MIN_BODY)
        suffix_w = d.textlength(suffix, font=font(SANS, MIN_CHIP))
        head = wrap(d, s["headline"], fnt, col_w - 14 - suffix_w, 1)[0]
        d.text((cx + 14, cy), head, font=fnt, fill=INK)
        d.text((cx + 14 + d.textlength(head, font=fnt), cy + 2), suffix,
               font=font(SANS, MIN_CHIP), fill=GREY)
        if i % 11 != 10:
            d.line([(cx, cy + row_h - 4), (cx + col_w, cy + row_h - 4)], fill=LINE, width=1)

    # ---- footer: verification note ------------------------------------------
    foot_y = H - 40
    d.rectangle([0, foot_y - 8, W, H], fill=NAVY)
    note = data.get("verification_note",
                    "Every story shows its source and status. Numbers checked against sources before publication.")
    note_fnt, _ = fit_font(d, note, SANS, 14, MIN_BODY, W - 2 * MARGIN, 2)
    text_block(d, MARGIN, foot_y, note, note_fnt, W - 2 * MARGIN, 17, CREAM, max_lines=2)
    return img


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("data", help="input JSON")
    ap.add_argument("out", help="output PNG")
    ap.add_argument("--checklist", help="write number-verification checklist here")
    args = ap.parse_args(argv)

    with open(args.data, encoding="utf-8") as fh:
        data = json.load(fh)
    errors, warnings = validate(data)
    for w in warnings:
        print(f"WARNING: {w}", file=sys.stderr)
    if errors:
        for e in errors:
            print(f"ERROR: {e}", file=sys.stderr)
        return 2

    rows = number_checklist(data)
    unverified = [r for r in rows if not r[2]]
    lines = ["NUMBER-VERIFICATION CHECKLIST",
             f"numbers printed: {len(rows)}  verified: {len(rows) - len(unverified)}"
             f"  unverified: {len(unverified)}", ""]
    for label, raw, ok in rows:
        lines.append(f"[{'x' if ok else ' '}] {label}: {raw}")
    if unverified:
        lines += ["", "UNVERIFIED numbers must be checked against sources and added",
                  "to verified_numbers in the JSON before this image is submitted."]
    checklist = "\n".join(lines) + "\n"
    if args.checklist:
        with open(args.checklist, "w", encoding="utf-8") as fh:
            fh.write(checklist)
    print(checklist)

    img = render(data)
    img.save(args.out, "PNG", optimize=True)
    print(f"wrote {args.out} ({img.width}x{img.height})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
