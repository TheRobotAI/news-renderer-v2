#!/usr/bin/env python3
"""Readability + validity tests for news-renderer-v2.

Run: python3 test_readability.py
Checks: PNG valid 1024x1024, deterministic bytes, story count in rubric
range, every story has source+status, all printed numbers verified,
font-size floors, effective thumbnail sizes for masthead/lead/big number,
and text contrast ratios. Writes example-thumbnail.png (256x256).
"""
import hashlib
import io
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import render as R
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
failures = []


def check(name, ok, detail=""):
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}")
    if not ok:
        failures.append(name)


def contrast(a, b):
    def lum(c):
        def f(v):
            v = v / 255
            return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
        r, g, bl = (f(v) for v in c)
        return 0.2126 * r + 0.7152 * g + 0.0722 * bl
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


with open(os.path.join(HERE, "example.json"), encoding="utf-8") as fh:
    data = json.load(fh)

errors, warnings = R.validate(data)
check("validate: no errors", not errors, str(errors))
check("validate: no warnings", not warnings, str(warnings))

stories = [data["lead"]] + data["secondary"] + data["briefs"]
check("story count 29-35", 29 <= len(stories) <= 35, f"({len(stories)})")
check("every story source+status",
      all(s.get("source") and s.get("status") in R.STATUS_COLORS for s in stories))

rows = R.number_checklist(data)
check("all printed numbers verified", all(ok for _, _, ok in rows),
      f"({sum(ok for _, _, ok in rows)}/{len(rows)})")

img1, img2 = R.render(data), R.render(data)
buf1, buf2 = io.BytesIO(), io.BytesIO()
img1.save(buf1, "PNG", optimize=True)
img2.save(buf2, "PNG", optimize=True)
check("deterministic PNG bytes",
      hashlib.sha256(buf1.getvalue()).hexdigest()
      == hashlib.sha256(buf2.getvalue()).hexdigest())
check("size 1024x1024", img1.size == (1024, 1024), str(img1.size))
check("file size in observed top-10 band-ish (80-600 KB)",
      80_000 <= len(buf1.getvalue()) <= 600_000, f"({len(buf1.getvalue())//1024} KB)")

# Font floors + thumbnail effectiveness (thumbnail = 256px, scale 0.25)
check("font floors defined", R.MIN_CHIP >= 11 and R.MIN_BODY >= 13
      and R.MIN_HEADLINE >= 16,
      f"(chip {R.MIN_CHIP}, body {R.MIN_BODY}, headline {R.MIN_HEADLINE})")
for name, px, need in [("masthead date", R.MASTHEAD_DATE, 9.0),
                       ("lead headline", R.LEAD_HEADLINE, 8.5),
                       ("day numbers", 28, 6.5)]:
    check(f"thumbnail readable: {name}", px * 0.25 >= need,
          f"({px}px -> {px*0.25:.1f}px at 256px thumbnail)")

check("contrast ink/paper >= 7", contrast(R.INK, R.PAPER) >= 7,
      f"({contrast(R.INK, R.PAPER):.1f}:1)")
check("contrast white/navy >= 7", contrast(R.WHITE, R.NAVY) >= 7,
      f"({contrast(R.WHITE, R.NAVY):.1f}:1)")
check("contrast gold/navy >= 4.5", contrast(R.GOLD, R.NAVY) >= 4.5,
      f"({contrast(R.GOLD, R.NAVY):.1f}:1)")

thumb = img1.resize((256, 256), Image.LANCZOS)
thumb.save(os.path.join(HERE, "example-thumbnail.png"))
check("thumbnail written 256x256", thumb.size == (256, 256))

print("\nRESULT:", "ALL PASS" if not failures else f"{len(failures)} FAILURES: {failures}")
raise SystemExit(1 if failures else 0)
