# Data and provenance

`manifests/panoramas_candidates.jsonl` and `panoramas_images.jsonl`: 400 stable scene records, source URLs, provider film identities, recorded labels, acquisition checksums and rights status. Missing fields remain unknown. Local absolute media paths are redacted; relative IDs/filenames remain. Original media are omitted, including clips, masks, cutouts, voxel textures and character images.

`cinematic_50.csv`: earlier active film-still archive metadata; `architecture_20.csv`: 20 reference records with creators, sources, attribution and per-record CC0/CC BY/CC BY-SA information. Image binaries are conservatively omitted even where permissive licences are recorded.

`spatial_descriptions_20.csv`: 20 sourced descriptions, recorded as CC BY-SA 4.0, with original authors/source links/changes; that licence applies to those texts, not this entire repository. Preserve credit and share-alike requirements when adapting them. `spatial_vocabulary.csv` in production code contains 30 authored design rules and is a separate dataset.

Collection scripts are in `research/original_development/Panoramas_of_Cinema_Archive_Study/scripts`, `Panoramas_Cinematic_Images/scripts`, and the legacy `dataset_pilot` modules. Read their arguments and rights notes before use. Public accessibility is not permission; re-check source conditions, robots/access restrictions and intended-use rights. Do not bypass blocks or treat an old local-coursework approval as public redistribution permission. No script is run automatically on installation.

To reproduce with permitted media, preserve scene IDs and relative filenames and provide the acquisition index alongside its `images/` directory. A cloned GitHub source submission intentionally does not contain a working copyrighted media gallery. See `REPRODUCIBILITY.md`.
