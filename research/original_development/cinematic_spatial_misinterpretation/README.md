# Fragments of Cinema

*Reconstructing Architecture Through Machine Interpretation*

在终端进入本文件所在目录，运行 `python3 app.py`，打开 <http://127.0.0.1:7860>。这个 Mac 上使用已有的 Python 3.12 和缓存权重。若端口被占用，运行 `python3 app.py --port 7861`。换电脑后如缺依赖，可在 Python 3.12 环境中运行 `python3 -m pip install -r requirements.txt`。

1. 输入英文词汇，如 `loneliness`、`freedom` 或 `confusion`，点击 **Search**。
2. 移动 **Semantic Distance** 后松手。上方显示最相近的六张，第二组显示用于制作的三张。
3. 修改 **Collage seed** 并点击 **Regenerate**。同一个种子会复现相同裁切，空间几何由查询与图片决定。
4. 从 **Export** 下载拼贴 PNG、轴测 PNG、OBJ、参数 JSON 和完整排名 CSV。互动生成的文件保存在 `outputs/interactive/`，三组预生成演示在 `outputs/examples/`。可用 `python3 app.py --examples` 再生成演示。

默认直接读取 `~/Downloads/cinematic_spatial_fragments_dataset/images` 中的原始档案及其相邻的 metadata.csv。用 `--film-dir` 指定其他图片目录。选择性地将建筑参考图放进 `references/` 或用 `--reference-dir` 指向自己的目录。参考图的可选 metadata.csv 至少含 filename，可加 film_title、source_page、source_url、license_or_usage_notes。空字段保留为空。档案来源沿用原记录，部分条目仍待人工审核。

## 从检索到空间

- **检索**：OpenCLIP ViT-B/32（LAION2B 权重）编码文字与图像。归一化向量点积是余弦相似度，表示相对匹配程度。图像向量按内容和模型标识缓存。
- **误读**：设电影总数为 N，滑块为 d，从零起算，在排序列表的 `floor((N−3) × d / 100)` 位置取连续三张。相同输入的结果固定。这个距离是排名位置，区间内可能复用同一组图像。
- **转译**：查询匹配 30 个空间词汇之一，每张选图也按 CLIP 匹配一个词汇。查询决定总体规则，图像词汇影响各自房间的宽度、开口和高度，或中间房间的偏移。诸如“孤独意味着更远的房间”是本项目制定的设计规则。三个房间的门洞通过两段有实体地板的走道连接。
- **制作**：裁切和蒙版保留来源编号。JSON 记录查询、滑块、随机种子、选图和体块。OBJ 为 Z-up，可在 Blender 中导入。轴测图用于快速预览。

Blender 可通过终端从参数 JSON 生成一个独立场景：

```sh
/Applications/Blender.app/Contents/MacOS/Blender --background --python blender_scene.py -- outputs/examples/loneliness/composition.json outputs/loneliness.blend
```

### Blender MCP

保持 Blender 打开，并在其 MCP 扩展中启动本地连接。若桥接器未运行，在另一个终端运行本机已安装的桥接器：

```sh
"$HOME/blender_mcp/mcp/.venv/bin/blender-mcp" --transport http --host 127.0.0.1 --port 9191
```

点击网页的 **Send to Blender**。结果写入场景内的 **Cinematic Spatial Misinterpretation** 集合。再次发送会更新该集合内由本项目创建的体块。在 Blender 中选择生成的物体并按小键盘句点可聚焦查看。用两个方案实际验证了房间位置变化。上面的独立后台脚本在本次验证环境中遇到 Blender 启动阶段的 Metal 崩溃，如需离线使用可直接导入 OBJ。

建筑参考图尚未收集。SAM、YOLO、手势和眼动交互未接入。

## Presentation text

Fragments of Cinema explores how machine associations can reshape architectural space. OpenCLIP ranks film stills against a spatial query. Moving the Semantic Distance slider brings lower-ranked frames into the composition. The selected stills become a layered montage and inform three connected rooms through authored design rules. The project treats unexpected associations as material for spatial design.

## 展览界面

界面由 Gradio Blocks 和 `exhibition.css` 构成。若旧版仍占用 7860，使用 `python3 app.py --port 7861`，打开 <http://127.0.0.1:7861>。运行 `python3 app_before_redesign.py --port 7862` 可对照原版。

## Expanded local archive and translation

The default launch combines the original 25 stills with 25 curated local additions in `archive_expansion/selection.csv`. The app reads originals in place, preserves source filenames and uses pool-prefixed IDs for colliding filenames. It caches the expanded embedding matrix separately. Pass `--film-dir ~/Downloads/cinematic_spatial_fragments_dataset/images` to search only the original archive with the current translation rules. The 24 FilmGrab additions are for local course use under the conditions recorded in their existing metadata. Do not redistribute those frames, generated collages containing them, or the candidate cache without verifying permission.

| Concept | Architectural mapping |
|---|---|
| Isolation | Widely spaced rooms, smaller openings and long links. |
| Openness | Broad rooms and openings, lower walls and short, wide links. |
| Tension / spatial tension | The same CLIP text query and exact rule. Close-set rooms, high walls and narrow corridors with side walls for enclosure. |
| Fragmentation | Alternating room rotations, middle room displacement and gaps in rear walls. Links follow the rotated door axes. |

The selected images still influence individual room dimensions. Each layout contains three linked rooms. OBJ and Blender exports retain the room rotations. See [the reference collection plan](references/README.md) and [retest results](archive_expansion/RESULTS.md).

## Research comparison and human review

Start the current version with `python3 app.py --port 7863`. The top-ranked archive stays fixed for a query while **Semantic Distance** moves a three-frame window down that ranking. The comparison shows the geometry from the top three at distance zero beside the current geometry. The top-three concepts and their query similarities remain visible in the comparison notes.

| Determined by OpenCLIP | Authored by the project |
|---|---|
| Text–image cosine scores and ranks. Nearest spatial vocabulary term for each frame. Nearest vocabulary term for queries without an exact match. | Position of the three-frame window, the exact tension alias, the rule attached to each vocabulary term, three-room topology, and the room parameter formulas. Selected image concepts contribute 20% of room width/opening and 25% of height before shift scaling. |
| Reference images are scored using the same text embedding and shown in their own ranking. | Cinematic images drive the montage and rooms. Reference matches are available for comparison and judgment. |

The slider additionally multiplies room spacing by `1 + 0.25d`, openings by `1 − 0.30d`, and wall height by `1 + 0.20d`, where `d = distance / 100`. Corridor width follows the opening dimensions. This design transform affects OBJ and Blender output as well as the preview. It can change geometry even when an adjacent slider value retains the same three frames. These authored factors are distinct from cosine similarity. Geometry at distance zero retains the original rules.

The **Human vs AI comparison** panel shows a chosen result with its CLIP score. Explicitly submitted judgments are appended to `metadata/human_judgments.csv` with query, source-qualified image ID, score, judgment and UTC timestamp. Ratings are observations and are not used to rerank results. The CSV is created upon the first actual submission.

The [optional reference archive](references/README.md) accepts images and a separate provenance CSV. Its CLIP vectors cache under `metadata/reference-embeddings-*.pt`. The cinema cache is reused independently. The reference folder starts empty pending verified material.

Run `python3 app.py --research-demos` to reproduce isolation, openness and tension with seed 42 at distances 0 and 65. Each study saves the baseline image, current collage and axonometric, OBJ, ranked CSV and reproducible composition JSON. Outputs live in `outputs/research_demos`.

## Object-aware cinematic montage

Launch the app with `python3 app.py --port 7865`. The default **Segmentation-based collage** starts with the current Semantic Distance window and may use recorded substitutes from later CLIP ranks. **Segmentation studio** shows the selected source, binary mask and transparent cutout. Change the frame dropdown to inspect another fragment. Click inside an object in the **Original** preview to run a positive SAM point prompt and replace that frame's cutout. This also updates the montage and its export. Invalid masks leave the previous montage intact. Use the original mode to restore rectangular collages.

Architecture candidates (doors, arches, stairs, columns, windows, walls and buildings) take priority over people. The local YOLOE model proposes a box and label. SAM refines its silhouette. If a usable box mask is unavailable, SAM tries point prompts, and those fragments are labeled as unclassified. Review the outlines: a detected class is a suggestion and interiors can be hard to segment. The pipeline rejects very small, nearly full-frame and almost rectangular masks. It keeps the largest connected region and antialiases the alpha edge lightly.

The layout establishes far, middle and near anchors and places the architectural silhouettes first. Figures are scaled down for reference. The seed adds small rotations and offsets. The montage export is a **2400 × 1440 PNG** with one drawn background and alpha-composited film cutouts. Masks and cutouts are separately downloadable. The composition JSON records the exact image IDs, rank, prompt and extraction method. Geometry, human review and the CLIP comparison use the existing workflow.

The feature uses the already installed Ultralytics package and checks local checkpoints before loading. Defaults are `~/Downloads/yoloe-26s-seg.pt`, `~/Downloads/mobileclip2_b.ts` and `~/Downloads/sam2.1_b.pt`. Set `CSM_YOLOE`, `CSM_MOBILECLIP` or `CSM_SAM` to override paths. No checkpoints are downloaded by this feature. Models are reused within the running app. Masks and RGBA cutouts are cached under `metadata/segmentation/`, keyed by source, checkpoint versions and prompt. The first run can take longer; working from cached fragments changes only the layout when the seed changes.

Run `python3 app.py --montage-demos` for the isolation, openness and tension examples at distance 0, seed 42, under `outputs/spatial_scene_demos/`. Some examples include FilmGrab material whose existing metadata restricts use to the local course context.

### Spatial-scene compositor (current)

Use `python3 app.py --port 7865`. The app opens in **Segmentation-based collage** mode with **isolation** and seed **42**. Switch to **Original rectangular collage** to inspect the historical rendering deliberately.

The first implementation preserved alpha, but accepted masks with nearly solid rectangular bounding boxes and arranged them around separate anchors. The current quality gate rejects masks outside 0.6–55% source coverage, masks filling 84% or more of their bounding box, and masks touching three or more source edges. If the current three frames cannot supply convincing structural cutouts, the compositor scans up to 18 frames starting at the current CLIP window. It prioritizes up to two architectural fragments and one scale figure. The original distance window remains the input for geometry. Substituted ranks, image IDs, source URLs and rights notes are recorded in the composition JSON. If fewer than two masks pass, the montage is withheld and you can refine a frame with a manual SAM point. No rectangular montage is served in silhouette mode.

Per-rule layouts draw one continuous ground plane with a shared horizon, perspective guide and walkway. Isolation separates the boundaries and breaks the path; openness widens it; tension compresses it; fragmentation rotates the cutouts. The full scene has an opaque authored ground and sky. All imported image layers and downloadable cutouts retain alpha. The Segmentation Studio download list includes a temporary five-stage diagnostic PNG with mask validity and coverage statistics.

Run `python3 app.py --montage-demos` to reproduce the revised studies in `outputs/spatial_scene_demos`. See the before/after and diagnostic files in its isolation folder.

### Source Fidelity build

Start with `python3 app.py --port 7867`. The **Source Fragments** panel links each montage layer to the actual still, mask, cutout and transformed layer. Use **Restrict montage to CLIP Top 5** to forbid later ranks. Otherwise the app shows any lower-ranked sources it uses to fill the 5–8 layer target. Disable the scale figure to prioritize non-person fragments.

In segmentation mode, the composition JSON includes a shared spatial graph. Both the montage and the 3D design proxies use that graph's source IDs, positions, scales and connections. The rectangular mode and original three-room CLIP baseline remain available as references. See the [four-query validation report](source_fidelity_validation/REPORT.md).
