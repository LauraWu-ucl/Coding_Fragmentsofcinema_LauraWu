# Panoramas of Cinema · Fragments of Cinema archive study

Collected and inspected on 18 November 2026. This independent package contains 400 candidate frame references across 291 provider film IDs. It includes metadata, a working SQLite text index, quality results, browser evidence and an integration plan. The existing Desktop project and working applications were not edited.

Read [TECHNICAL_INVESTIGATION.md](TECHNICAL_INVESTIGATION.md) for verified site behavior and access limitations and [ARCHIVE_ARCHITECTURE.md](ARCHIVE_ARCHITECTURE.md) for the proposed gallery and CLIP/SAM integration.

The dataset contains no downloaded film images or videos. All 400 reuse licenses remain unresolved. One sampled record has an exact video URL observed in the provider's player. Scene IDs, source-film timestamps and individual object/face labels were not exposed in the sampled result cards and remain null. Query matches preserve the site's filtering behavior but have not undergone architectural or narrative review.

| File | Content |
| --- | --- |
| data/candidates.jsonl | 400 full candidate metadata records |
| data/candidates.csv | Same records in UTF-8 CSV; structured cells contain JSON |
| data/archive.sqlite | Films, candidates, label evidence and FTS5 index |
| data/filter_vocabulary.csv | Exact deduplicated selector vocabulary |
| data/quality.json | Counts, coverage, duplicates and missing fields |
| QUALITY_REPORT.md | Readable coverage and limitations |
| evidence/ | Original observations, clip links and one gallery screenshot |
| scripts/build_archive.py | Rebuilds derived metadata/index from saved observations |
| scripts/search_archive.py | Read-only text/facet search with pagination |
| scripts/capture_visible_metadata.js | Active-page DOM metadata capture helper |

The capture helper logs only the metadata already available in the active gallery. It does not crawl, use undocumented endpoints or download film files. It leaves unobserved preview titles empty and requires human/source enrichment before inclusion in the title-verified index. No permitted bulk collection API was verified. Resolve terms for any extension into repeated extraction, media acquisition or image processing with the provider first.

All new code comments are in Simplified Chinese. Python scripts use the standard library and SQLite FTS5. Run the commands in ARCHIVE_ARCHITECTURE.md to reproduce the index and queries.
