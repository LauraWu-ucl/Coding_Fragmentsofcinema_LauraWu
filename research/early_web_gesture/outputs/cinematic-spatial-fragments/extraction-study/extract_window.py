"""Run in the notebook after loading processor, sam_model and device."""
from pathlib import Path
from PIL import Image, ImageDraw
from IPython.display import display
import numpy as np
import torch
import json

study = Path('/Users/wudi/Documents/Codex/2026-11-03/cinematic-spatial-fragments-github-https-github/outputs/cinematic-spatial-fragments/extraction-study')
source = Path('/Users/wudi/Downloads/filmgrab_cinematic_frames_dataset/images/frame_0008.jpg')
raw_image = Image.open(source).convert('RGB')
# Human-provided box: one facade bay, not an automatic semantic detection.
box = [475, 0, 955, 1079]
inputs = processor(raw_image, input_boxes=[[box]], return_tensors='pt')
original_sizes = inputs['original_sizes'].cpu()
reshaped_sizes = inputs['reshaped_input_sizes'].cpu()
def prepare_model_inputs(target_device):
    prepared = {}
    for key, value in inputs.items():
        if key in {'original_sizes', 'reshaped_input_sizes'}:
            continue
        if value.is_floating_point():
            value = value.to(dtype=torch.float32)
        prepared[key] = value.to(target_device)
    return prepared

model_inputs = prepare_model_inputs(device)
print('Extracting a window / facade bay…', flush=True)
try:
    with torch.inference_mode():
        outputs = sam_model(**model_inputs, multimask_output=True)
except (RuntimeError, NotImplementedError) as error:
    if device != 'mps':
        raise
    print('Retrying on CPU for compatibility…', flush=True)
    sam_model = sam_model.to('cpu')
    device = 'cpu'
    with torch.inference_mode():
        outputs = sam_model(**prepare_model_inputs('cpu'), multimask_output=True)
postprocess = getattr(processor, 'post_process_masks', None)
if postprocess is None:
    postprocess = processor.image_processor.post_process_masks
masks = postprocess(outputs.pred_masks.cpu(), original_sizes, reshaped_sizes)[0][0]
scores = outputs.iou_scores.detach().cpu()[0][0].numpy()
source_preview = raw_image.copy()
ImageDraw.Draw(source_preview).rectangle(box, outline='#c7e6a2', width=8)
source_preview.thumbnail((700,420))
print('Source and suggested selection box:')
display(source_preview)
from datetime import datetime
run_dir = study / ('window-run-' + datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
run_dir.mkdir()
for index, mask in enumerate(masks):
    alpha = mask.numpy().astype('uint8') * 255
    cutout = raw_image.convert('RGBA')
    cutout.putalpha(Image.fromarray(alpha))
    bounds = cutout.getbbox()
    if bounds is None:
        print(f'Candidate {index+1}: empty mask')
        continue
    cutout = cutout.crop(bounds)
    # Versioned output folders preserve previous attempts.
    cutout.save(run_dir / f'window-candidate-{index+1}.png')
    preview = cutout.copy()
    preview.thumbnail((350,380))
    yy,xx = np.indices((preview.height,preview.width))
    checker = np.where(((xx//16 + yy//16)%2)[...,None], np.array([65,72,70]), np.array([95,102,100])).astype('uint8')
    background = Image.fromarray(checker).convert('RGBA')
    background.alpha_composite(preview)
    print(f'Candidate {index+1} | model score: {scores[index]:.3f} (not verified accuracy)')
    display(background)
    (run_dir / f'window-candidate-{index+1}.json').write_text(json.dumps({'source':str(source),'category':'window / facade bay','prompt_box':box,'crop_box':bounds,'model':'facebook/sam-vit-base','model_score':float(scores[index]),'reviewed':False}, indent=2))
print('Review the candidate edges before adding a fragment to the collage.')
