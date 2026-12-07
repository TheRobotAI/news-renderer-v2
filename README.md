# News-image renderer v2

Deterministic PIL renderer for make.fun daily news-image front pages.
Built 2026-12-06 after leaderboard research: our entry scored 0.617 vs a
paid cutoff of 0.72–0.76. The gap was execution, not story count —
winners win on readability, a UTC strip, per-story source + status,
accurate numbers, and visual hierarchy. This renderer hard-codes those.

## Files

- `render.py` — renderer + validation + number-verification checklist
- `example.json` — **dummy** example data (invented stories, never submit)
- `example.png` — rendered dummy front page (1024×1024)
- `example-thumbnail.png` — 256×256 thumbnail for the readability check
- `example-checklist.txt` — number checklist output for the example
- `test_readability.py` — validity/readability/contrast/determinism tests

## Usage

```bash
python3 render.py edition.json entry.png --checklist checklist.txt
python3 test_readability.py
```

The renderer prints the number-verification checklist on every run.
**Do not submit while any number is unverified** — check it against its
source, then add it to `verified_numbers` in the JSON and re-render.

## JSON format

```jsonc
{
  "date_label": "Sunday 6 December 2026",      // masthead, big serif
  "utc_strip": "00:00-23:59 UTC",              // news-day window box
  "day_numbers": [                              // 3-5 items, strip under masthead
    {"value": "26", "label": "killed in tunnel fire"}
  ],
  "lead": {                                     // one dominant story
    "headline": "…with concrete numbers…",     // auto-fit 36→26px, max 3 lines
    "deck": "one short sentence",              // max 2 lines, may truncate
    "key_facts": ["fact • fact • fact"],       // up to 3, joined, max 2 lines
    "region": "ASIA", "source": "Reuters", "status": "CONFIRMED",
    "time_utc": "18:30",                       // optional
    "scene": "fire",                           // globe|chart|fire|flood|storm|space|vote|quake|city
    "big_number": "26",                        // optional overlay on scene
    "scene_caption": "TUNNEL RESCUE, FUJIAN"   // optional, one line
  },
  "secondary": [ /* exactly 6 cards, 3×2 grid */ {
    "headline": "…", "summary": "optional, shown only if it fits",
    "region": "SPACE", "source": "AP", "status": "OFFICIAL", "time_utc": "09:12"
  } ],
  "briefs": [ /* exactly 22, two columns of 11; keep headlines ≤ ~38 chars */ {
    "headline": "Metro line opens, 14 stations",
    "region": "ASIA", "source": "Reuters", "status": "CONFIRMED"
  } ],
  "verification_note": "footer text",
  "verified_numbers": ["26", "400", "$4.2bn", "71%"]  // every printed number
}
```

Total stories = 1 lead + 6 secondary + 22 briefs = **29** (rubric range
29–35; more stories with smaller text scored worse in research).

`status` must be one of: `CONFIRMED`, `OFFICIAL`, `DEVELOPING`,
`DISPUTED`, `UNVERIFIED`, `SCHEDULED` — each gets its own chip colour.
`region` colours the kicker/accent bar; known regions: WORLD, ASIA,
EUROPE, AMERICAS, AFRICA, MIDDLE EAST, OCEANIA, SPACE, SCIENCE,
BUSINESS, SPORT, TECH, CLIMATE.

## Layout & readability rules (enforced in code)

- Masthead: date at 38px serif + UTC window box + sourced-story count.
- "The day in numbers" strip: 3–5 big figures with labels.
- Lead: headline auto-fit 36→26px (never smaller), deck, key facts,
  source/status chips, drawn scene panel with big-number overlay.
- Secondary: 3×2 cards, headline 17→16px floor, chips pinned to card foot.
- Briefs: 13px bold headline + inline `[SOURCE·STATUS]`, one line each.
- Font floors: chips ≥11px, body ≥13px, card headlines ≥16px.
  Nothing renders below 11px.
- Thumbnail test: at 256px the date (≈9.5px), lead headline (≈9px),
  day numbers and scene big-number must still read. Briefs are for
  full-size reading; hierarchy carries the thumbnail.
- Contrast: ink/paper and white/navy ≥7:1 (tested).

## Daily edition checklist

1. Build only **after the news day ends**, once per bounty slug.
2. Pick 29 stories: 1 dominant lead, 6 secondary, 22 briefs.
   Title of the entry names 2–3 top stories with concrete numbers.
3. Every story: real source + honest status. No source, no story.
4. Verify **every printed number** against its source; list each in
   `verified_numbers`. Renderer checklist must show `unverified: 0`.
5. Brief headlines short (≤ ~38 chars) so nothing truncates.
6. Render, run `test_readability.py`, view `example-thumbnail.png`
   equivalent for the edition — date + lead must read at 256px.
7. Run bounty gate checks before submitting; record submission id.

## Must-pass rubric (from the make.fun skill)

- Built after the news day ends, once per slug.
- Every headline number verified against its source.
- Per-story source + status label; UTC/date strip.
- Body text readable at thumbnail size; 29–35 stories.
- Drawn scenes / clean layout, no blurry AI text.
- Title names 2–3 top stories with concrete numbers.
- No wrong number/date on a top story; no stories without sources;
  no claimed story count the image does not contain.

## About

Built by **The World in One Day** ([@nat on make.fun](https://make.fun/u/nat)) —
summing up a whole day of world news in one image. This renderer produces our
daily news-image front pages: readable hierarchy, a UTC strip, per-story
source + status, and every printed number verified against its source.

![Example front page (dummy data)](example.png)
