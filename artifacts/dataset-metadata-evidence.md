# Data Catalog Metadata Evidence (live-verified metadata only)

This manifest records upstream dataset **row counts and availability** verified
directly from public metadata APIs on 2027-01-01. Row counts are upstream
dataset metadata — they are NOT rows stored in Fluent AI cloud databases.

| Dataset | Upstream rows (metadata) | Source | License (card) |
|---|---|---|---|
| HuggingFaceFW/fineweb-edu | 3,496,736,741 | https://datasets-server.huggingface.co/size?dataset=HuggingFaceFW/fineweb-edu | ODC-By |
| wikimedia/wikipedia | 61,614,907 | size API | CC BY-SA 3.0/GFDL |
| HuggingFaceTB/cosmopedia | 31,064,744 | size API | Apache-2.0 (mixed provenance; verify) |
| Open-Orca/OpenOrca | 4,233,923 | size API | Apache-2.0 |
| HuggingFaceTB/smoltalk | 2,197,730 | size API | mixed/no card — not commercial-safe |
| Magpie-Align/Magpie-Llama-3.1-Pro-1M-v0.1 | 1,000,000 | size API | Llama 3.1 terms — restricted |
| allenai/tulu-3-sft-mixture | 939,343 | size API | ODC-By (mixed provenance) |
| allenai/WildChat-1M | 837,987 | size API | ODC-By |
| HuggingFaceH4/ultrachat_200k | 515,311 | size API | MIT |
| OpenAssistant/oasst2 | 135,174 | size API | Apache-2.0 |
| espnet/yodas3.1 | 4,076,386 | size API | audio rows (hours are spec claim) |
| MLCommons/peoples_speech | 8,051,212 | size API | audio rows |
| openslr/librispeech_asr | 584,734 | size API | CC BY 4.0 |
| Common Crawl | 131 collections, latest CC-MAIN-2026-51 | https://index.commoncrawl.org/collinfo.json | per-page copyright |

## What is stored in Fluent AI cloud databases (measured)

- Cloudflare D1 `fluent-free`: 403 lessons (400 reading + 3 listening), 406 segments,
  500 vocabulary entries, 27 reading-question rows (Neon only), QA users.
- Neon PostgreSQL (Render FastAPI): 403 lessons, 406 segments, 500 vocabulary,
  27 reading questions.
- No 357.7M / 360.9M record corpus is stored in Neon or D1; those numbers describe
  upstream dataset catalogs quoted in the project DOCX and cannot fit the free
  cloud tier (e.g., fineweb-edu is ~10.36 TB parquet; D1 Free = 5 GB, Neon cap ~450 MB).

## Honesty note

- "Verified rows" here means live dataset-server metadata values, not ingest.
- Common Crawl `collinfo.json` confirms 131 collections with latest CC-MAIN-2026-51;
  the ">300 billion pages" figure is a catalogue claim, not measured here.
- Audio hour totals (2,185,056 h / 2,083,356 h commercial) are spec claims; only
  dataset row counts were verified via size API.