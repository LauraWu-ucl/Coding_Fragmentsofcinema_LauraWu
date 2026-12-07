"""只读取既有模型与复核夹具，生成可离线复用的 CLIP 排序。"""
import json
from pathlib import Path

import open_clip
import torch
from PIL import Image
from torch.nn.functional import normalize

ROOT = Path(__file__).resolve().parent
CHECKPOINT = Path.home() / ".cache/huggingface/hub/models--laion--CLIP-ViT-B-32-laion2B-s34B-b79K/snapshots/1a25a446712ba5ee05982a381eed697ef9b435cf/open_clip_model.safetensors"
PROMPTS = ["isolation", "openness", "tension", "fragmentation", "staircase", "corridor", "column", "doorway"]


def main():
    # 必须显式使用现有权重路径；禁止通过模型名称触发权重下载。
    if not CHECKPOINT.is_file():
        raise SystemExit("Existing local CLIP checkpoint not found.")
    torch.set_num_threads(4)
    model, _, preprocess = open_clip.create_model_and_transforms("ViT-B-32", pretrained=str(CHECKPOINT))
    model.eval()
    catalog = json.loads((ROOT / "fixtures/catalog.json").read_text())
    with torch.inference_mode():
        batch = torch.stack([preprocess(Image.open(ROOT / f['assets']['source']['url'].lstrip('/')).convert('RGB')) for f in catalog])
        images = normalize(model.encode_image(batch).float(), dim=-1)
        texts = normalize(model.encode_text(open_clip.get_tokenizer('ViT-B-32')(PROMPTS)).float(), dim=-1)
        scores = images @ texts.T
    data = {"model": "OpenCLIP ViT-B-32 / laion2b_s34b_b79k", "checkpoint": str(CHECKPOINT),
            "fragment_ids": [f['fragment_id'] for f in catalog], "image_vectors": images.tolist(),
            "prompt_scores": {p: scores[:, i].tolist() for i, p in enumerate(PROMPTS)},
            "scope": "Seven reviewed source film stills only; no dataset acquisition or new segmentation."}
    (ROOT / "fixtures/clip_scores.json").write_text(json.dumps(data))
    print("Prepared actual local CLIP scores for 7 verified fragments and 8 prompts.", flush=True)


if __name__ == '__main__':
    main()
