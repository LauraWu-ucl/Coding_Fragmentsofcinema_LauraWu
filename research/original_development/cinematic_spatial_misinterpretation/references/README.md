# Architectural reference collection

This separate library is ready for image ingestion. It currently has **zero verified reference images**. Add locally authored photographs or source images whose license and provenance have been checked. The app will index this folder with the same CLIP model and show a separate reference ranking for each query.

Target: 20 images. Collect three each for corridors/tunnels, courtyards/plazas, thresholds, and stairs/levels. Collect two each for enclosed rooms, fragmented interiors, colonnades and connections. Vary viewpoint, lighting and occupancy. Avoid using film stills as architectural references.

Place JPEG, PNG or WebP files here. Create metadata.csv using metadata_template.csv. Record the original filename, creator, source page, direct source, license, license URL, attribution and verification date. Leave fields unknown until verified. Prefer self-authored, public domain or openly licensed material with clear attribution terms.

Reference embeddings are written to a separate reference cache on startup. Existing cinema embeddings are reused. The reference gallery and review choices appear once reference images are present. Source, creator, license, attribution and verification date are retained when supplied and included in ranked CSV exports. Restart after changing the reference files.
