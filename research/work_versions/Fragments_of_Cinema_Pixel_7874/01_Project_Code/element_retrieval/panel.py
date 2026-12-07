"""显示构件证据并接收真实的人类复核。"""
import gradio as gr
from object_montage import load_frame


def make_panel(index):
    # 对照语义排序、构件排序与独立的人类判断。
    def inspect(image_id,state):
        row=next((r for r in (state or {}).get("rows",[]) if r["image_id"]==image_id),None)
        if not row:
            return None,"",None
        return load_frame(row["path"]),(
            f"**{row['status']}** · {row['verification_origin']} · requested {row['target']}  \n"
            f"{row['filename']} · {row['film_title'] or 'Film title not recorded'} · {row['reason']}  \n"
            f"{row['source']}"),None

    def confirm(image_id,choice,state):
        if not state or not choice or not any(r["image_id"]==image_id for r in state["rows"]):
            raise gr.Error("Select a candidate and a judgment.")
        index.confirm(state["target"],image_id,choice)
        return ("Saved. Search again to rerank. For a Present correction, choose the same frame under "
                "Source Fragments and click inside the target to refine the SAM mask.")

    with gr.Group(visible=False,elem_classes=["research-study"]) as section:
        gr.Markdown("## Element verification",elem_classes=["panel-heading"])
        gr.Markdown("Verified requires visual or user evidence. Uncertain indicates a proposal or unresolved review. "
                    "Not Detected means no supported proposal or an explicit negative review. "
                    "Only verified, reviewed masks enter an element montage.")
        with gr.Accordion("Semantic baseline · first 10 CLIP results",open=False):
            semantic=gr.Dataframe(headers=["CLIP rank","Film or filename","Cosine"],interactive=False)
        result=gr.Dataframe(headers=["Element rank","CLIP rank","Film or filename","Cosine","Status",
                                     "Detected class","Confidence","Evidence","Montage decision"],interactive=False)
        candidate=gr.Dropdown(choices=[],label="Candidate to review")
        state=gr.State()
        with gr.Row():
            image=gr.Image(label="Candidate frame",interactive=False,height=250)
            with gr.Column():
                note=gr.Markdown()
                choice=gr.Radio(["Present","Absent","Unclear"],label="Human confirmation")
                save=gr.Button("Save human confirmation",elem_classes=["outline-button"])
                status=gr.Markdown()
        candidate.input(inspect,[candidate,state],[image,note,choice],api_name=False)
        save.click(confirm,[candidate,choice,state],status,api_name=False)
    return section,[semantic,result,candidate,state,image,note,status]
