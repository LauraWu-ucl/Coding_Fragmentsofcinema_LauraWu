# Panoramas cinematic image dataset

This independent local dataset uses the existing 400-reference index from Panoramas of Cinema. Acquisition was explicitly approved by the user on 18 November 2026 for local non-commercial UCL coursework. The provider's reuse license remains unverified. That status is retained separately from the user's instruction.

Original images go in images/. Files use the stable candidate record ID, for example poc_e555d955e1e68b3a14229b3f.jpg. The provider's scene ID is unknown; the original frame filename remains in the metadata.

- metadata/images.csv and images.jsonl connect each record to its film, original URL, query-derived labels, local path, hashes and validation status.
- metadata/validation_report.json and VALIDATION_REPORT.md describe actual counts and resolution distribution.
- contact_sheets/ contains preview sheets. Originals retain their received bytes and dimensions.
- logs/attempts.jsonl records network requests. failures.csv and failures.json include unresolved records.
- scripts/collect_images.py implements sequential acquisition, one-second request spacing, resumable validation, limited retries and access-error stopping.
- scripts/prepare_dataset.py validates the files, links duplicates, rebuilds metadata and generates previews.

Run from this folder using Python with Pillow and optionally certifi:

```sh
python3 scripts/collect_images.py
python3 scripts/collect_images.py --download
python3 scripts/prepare_dataset.py
```

The first command performs a local dry run. The second resumes acquisition. TLS validation remains enabled. The collector stops on authentication, access-denial or rate-limit responses. It never fetches video files.

The main site's robots URL returned 404 in browser inspection, and the inspected About text supplied no reuse terms. Standard HTTPS clients encountered an expired certificate at the main domain. The indexed S3 image host accepted certificate-validated public image requests. Its robots object returned 403. These observations establish current technical access, and the provider rights state remains unresolved.
