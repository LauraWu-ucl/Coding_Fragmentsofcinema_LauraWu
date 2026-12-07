# Character Retrieval — isolated feasibility preview

Open `http://127.0.0.1:8900/`.

Start with the existing Python environment:

```sh
python3 /Users/wudi/Desktop/skills/Fragments_of_Cinema/10_Experiments/Character_Retrieval/server.py --port 8900
```

Ollama must be running with the already installed `qwen3:4b`. No new packages or models are required (`requests`, BeautifulSoup and Pillow are already installed).

The prototype resolves films with Wikipedia's public API, discovers character profiles through CharacTour's public search, and follows a bounded selection of film-page citations to published reviews. It respects discovered robots restrictions and records inaccessible sources. Qwen3 organises retrieved evidence locally. Source-supported summaries and AI interpretations are presented separately; evidence substring checks do not replace human fact checking.

Images are real source-page candidates with credit/source URLs, original dimensions and file hashes. Only review thumbnails are stored. Character identity, framing and reuse permissions need human review; no copyright clearance is implied. If fewer than three candidates are accessible, the interface reports the shortfall. No search API key, account or paid service is used.

Records and reference selections persist under `data/results/`; previews under `data/thumbnails/`. These are independent research records, with no production project, canvas, SAM or architectural ownership. No production service is modified. Research can be reopened from **Saved studies** after refresh or server restart.

## P1 character voxelisation (pending visual acceptance)

Select a reference, follow **Prepare selected character in 3D**, run SAM, inspect/confirm the person mask and reference extent, then generate. Point/box prompts refine SAM; a head-region box corrects the heuristic colour correspondence. Orbit and zoom are available beside the reference and alpha cutout.

The existing local SAM checkpoint and Three.js/player-avatar proportions are reused. Skin/hair/clothing and front-surface pixels come from actual masked RGB. Solid anatomy, side/back surfaces, neutral pose and unseen limbs are authored completion. This is approximate stylisation, not anatomical or metric reconstruction. Full-body colour sampling is implemented; the acceptance examples used upper-body Gustave and portrait Jack, so a true full-body source has not been visually validated.

Assets persist by the existing stable character ID under `data/characters/`, with versioned geometry JSON, source/mask hashes, palettes, sampling regions and provenance. New references invalidate old mask state; older asset variants and the P0 profile remain retained. References and masks live in `data/references/` and `data/sam/`. No production canvas ownership is introduced.

Accepted P0 snapshot: `checkpoints/P0_ACCEPTED_20261207_035329/`. Focused P1 results: `data/p1_validation.json`. Latest P1 review checkpoint is under `checkpoints/P1_REVIEW_*`; it references existing image/mask files rather than duplicating those assets or models.

## Character Library / Encounter preview

The library at `http://127.0.0.1:8900/` lists generated characters and three immutable snapshots of production project `b2eeb85d-33f5-4853-80e3-51bf0d5539a5` at revision 102. Invite one character, click the playable scene, use WASD/arrows, approach the gold ring and press E. Close/Esc resumes exploration. Sources/context remains accessible.

NPC placement and chat are separate files under `data/encounters/`; architecture is read-only under `data/space_snapshots/`. Existing renderer, collision and player controller are read directly from the approved project modules. Once snapshots are prepared, playing does not require the 8890 service. Dialogue requires the existing local Ollama `qwen3:4b`; structured spoken replies request `think:false`. No models or dependencies were installed.

Spaces are frozen snapshots rather than live architectural edits. To explicitly refresh future snapshots, with 8890 running, use `python3 -c 'import encounter; encounter.refresh_snapshots()'` from this experiment directory. Existing encounters keep their original snapshot. Dialogue grounding uses saved profile text, actual geometry categories and recent history; it is best-effort fictional interpretation, not canonical fact certification.

P0/P1 recoverable checkpoint: `checkpoints/P0_P1_VERIFIED_20261207_042722`. Earlier failed development conversations remain in `data/encounter_diagnostics/`, separately from review encounters.
