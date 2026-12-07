"""三数据集试点：共享查询，分别排序，保留可撤销的研究标注。"""
from hashlib import sha256
from pathlib import Path
import json
import tempfile

import gradio as gr
import torch

PILOT = Path(__file__).resolve().parent


class Pilot:
    def __init__(self, archive, csv_rows, cache_tag):
        # 描述是单独的数据集；词条映射仅供用户主动采用。
        self.archive = archive
        texts = PILOT/"spatial_text.csv"
        self.texts = csv_rows(texts)
        self.refs = {"reference:"+r["image_id"]:r for r in csv_rows(PILOT/"references/metadata.csv")}
        self.by_text = {r["text_id"]:r for r in self.texts}
        self.rules = {r["concept"]:r["rule"] for r in archive.words}
        assert all(r["suggested_concept"] in self.rules for r in self.texts)
        cache_dir = PILOT/"cache"
        cache_dir.mkdir(exist_ok=True)
        key = sha256(texts.read_bytes()+cache_tag.encode()).hexdigest()[:20]
        cached = cache_dir/f"text-embeddings-{key}.pt"
        if cached.exists():
            self.vectors = torch.load(cached,weights_only=True,map_location="cpu")
        else:
            self.vectors = archive.encode_text([f"{r['title']}: {r['description']}" for r in self.texts])
            with tempfile.NamedTemporaryFile(dir=cache_dir,delete=False) as tmp:
                pending=Path(tmp.name)
            try:
                torch.save(self.vectors,pending)
                pending.replace(cached)
            finally:
                pending.unlink(missing_ok=True)

    def rank_text(self, query):
        # 复用电影查询的张力别名；三个数据集不混排行。
        canonical = "spatial tension" if query.strip().casefold() in {"tension","spatial tension"} else query
        scores = (self.vectors @ self.archive.encode_text([canonical])[0]).tolist()
        return [{**self.texts[i],"score":scores[i]}
                for i in sorted(range(len(scores)),key=lambda i:-scores[i])]

    def reference_info(self, image_id):
        # 只显示已经写入试点清单、确实存在的图像和署名。
        hidden = gr.update(value=None,visible=False)
        if not image_id:
            return hidden, "", gr.update(visible=True)
        row = self.refs.get(image_id)
        if row is None:
            return hidden, "Preview unavailable: reference ID not found in the pilot inventory.", gr.update(visible=False)
        from PIL import Image, ImageOps
        directory = (PILOT/"references").resolve()
        try:
            path = (directory/row["filename"]).resolve(strict=True)
            if not path.is_relative_to(directory):
                raise ValueError("Reference path is outside the packaged dataset.")
            with Image.open(path) as image:
                thumbnail=ImageOps.exif_transpose(image).convert("RGB")
        except (OSError,ValueError) as error:
            return hidden, f"Preview unavailable for {row['filename']}: {error}", gr.update(visible=False)
        # PIL 图像由 Gradio 缓存提供，无需公开数据目录或允许绝对路径。
        note=(f"**{row['title']}** · {row['spatial_category']}  \n"
              f"Creator: {row['creator']} · Attribution: {row['attribution']}  \n"
              f"[Source record]({row['source_page']}) · [{row['license_or_usage_notes']}]({row['license_url']})  \n"
              f"{row['changes']}. Source record checked {row['verified_on']}.")
        return gr.update(value=thumbnail,visible=True),note,gr.update(visible=False)

    def description_info(self, text_id):
        # 区分来源作者的描述与本项目给出的规则建议。
        row = self.by_text.get(text_id)
        if not row:
            return ""
        concept=row["suggested_concept"]
        return (f"**{row['title']}** · {row['description']}  \n"
                f"[{row['author']}]({row['source_url']}) · [{row['license']}]({row['license_url']}) · Paraphrased  \n"
                f"Suggested project prompt: **{concept}** → **{self.rules[concept]}**.")

    def apply_prompt(self, text_id, original_query, intent, composition):
        row = self.by_text.get(text_id)
        if not row:
            raise gr.Error("Select a spatial description first.")
        concept=row["suggested_concept"]
        previous=intent["previous_query"] if intent and original_query==intent["prompt"] else original_query
        # 记下点击时的作品；只有之后生成的匹配作品才标记为采用建议。
        return concept, {"text_id":text_id,"prompt":concept,"previous_query":previous,
                         "previous_composition":composition}, (
            f"Query set to **{concept}**. Click Search archive to regenerate. Restore can undo this query change.")

    def restore_prompt(self, query, intent):
        # 恢复仅修改输入框，已有作品保持不动，直到再次搜索。
        if intent and query==intent["prompt"]:
            return intent["previous_query"],None,"Previous query restored. Click Search archive to regenerate."
        return query,None,"No pending prompt to restore."

    def annotate(self, composition, ref_id, text_id, intent):
        if not composition:
            raise gr.Error("Generate a study before exporting pilot annotations.")
        path=Path(composition)
        data=json.loads(path.read_text(encoding="utf-8"))
        # 实际运行的规则来自生成结果，文本选择或固定参考图本身不会改变规则。
        active=data["query_concept"]
        data["dataset_pilot"]={
            "film_fragments":[dict(image_id=f["image_id"],fragment_id=f.get("fragment_id"),
                                   rank=f["rank"],source=f.get("provenance",{}).get("source"))
                              for f in data.get("fragments",[])],
            "cinematic_window":data["selected"],
            "pinned_reference":self.refs.get(ref_id),
            "reference_effect":"Annotation only",
            "selected_spatial_description":self.by_text.get(text_id),
            "active_text_rule":active,
            "suggested_prompt_association":(
                {"text_id":intent["text_id"],"prompt":intent["prompt"]}
                if intent and data["query"]==intent["prompt"] and composition!=intent["previous_composition"] else None
            ),
        }
        # 使用内容哈希生成独立的补充导出，不覆盖原始作品 JSON。
        payload=json.dumps(data,ensure_ascii=False,indent=2)
        key=sha256(payload.encode()).hexdigest()[:14]
        target=path.parent/f"pilot-composition-{key}.json"
        target.write_text(payload,encoding="utf-8")
        return str(target)

    def attach(self, query, search_state, composition):
        # 现有电影、参考图库和生成流程原样保留，新增文本排序与研究标注。
        with gr.Group(elem_classes=["research-study"]):
            gr.Markdown("## Three-dataset research pilot",elem_classes=["panel-heading"])
            gr.Markdown("One search ranks film stills, architectural references, and sourced spatial descriptions separately. "
                        "Pins and selections are research notes. Use a suggested prompt and search again to change generation.")
            intent=gr.State()
            with gr.Row():
                with gr.Column():
                    pinned=gr.Dropdown(label="Pin an architectural reference",choices=[],interactive=True)
                    # 未选图像时仅显示紧凑的引导，不渲染空图片控件。
                    reference_empty=gr.Markdown("**Pinned architectural reference**  \nSelect an image to preview.",
                                                elem_id="reference-empty",elem_classes=["preview-empty"])
                    reference_image=gr.Image(label="Pinned architectural reference",interactive=False,height=245,
                                             visible=False,elem_id="reference-preview")
                    reference_note=gr.Markdown()
                with gr.Column():
                    text_rank=gr.Dataframe(headers=["Rank","Spatial description","Cosine similarity"],
                                            interactive=False,label="Ranked spatial descriptions")
                    selected=gr.Dropdown(label="Select a sourced spatial description",choices=[],interactive=True)
                    text_note=gr.Markdown()
                    with gr.Row():
                        use=gr.Button("Use suggested prompt",elem_classes=["outline-button"])
                        restore=gr.Button("Restore previous query",elem_classes=["outline-button"])
                    prompt_status=gr.Markdown()
            export=gr.Button("Export annotated composition JSON",elem_classes=["outline-button"])
            # 空导出只显示一行状态；成功后接回原来的文件下载控件。
            export_empty=gr.Markdown("No provenance JSON generated yet.",elem_id="pilot-export-empty")
            download=gr.File(label="Pilot provenance export",interactive=False,visible=False,
                             elem_id="pilot-export-download")
        def refresh(state, pinned_id, text_id):
            if not state:
                return gr.skip(),gr.skip(),gr.skip()
            q,(_,ranking)=state
            items=self.rank_text(q)
            ref_choices=[(f"#{r['rank']} · {self.refs[r['image_id']]['title']} · {r['score']:.3f}",r["image_id"])
                         for r in ranking["reference"] if r["image_id"] in self.refs]
            text_choices=[(f"#{i} · {r['title']} · {r['score']:.3f}",r["text_id"])
                          for i,r in enumerate(items,1)]
            return (gr.update(choices=ref_choices,value=pinned_id if pinned_id in self.refs else None),
                    gr.update(choices=text_choices,value=text_id if text_id in self.by_text else None),
                    [[i,r["title"],round(r["score"],4)] for i,r in enumerate(items[:8],1)])
        search_state.change(refresh,[search_state,pinned,selected],[pinned,selected,text_rank],
                            concurrency_id="render",api_name=False)
        pinned.input(self.reference_info,pinned,[reference_image,reference_note,reference_empty],api_name=False)
        selected.input(self.description_info,selected,text_note,api_name=False)
        use.click(self.apply_prompt,[selected,query,intent,composition],[query,intent,prompt_status],api_name=False)
        restore.click(self.restore_prompt,[query,intent],[query,intent,prompt_status],api_name=False)
        def show_export(current,reference,description,applied):
            # 只改变展示状态，继续调用原始标注导出函数。
            path=self.annotate(current,reference,description,applied)
            return gr.update(value=path,visible=True),gr.update(visible=False)

        export.click(show_export,[composition,pinned,selected,intent],[download,export_empty],api_name=False)
