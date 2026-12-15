"""The detailer: every found spot of a picture is redrawn in a large size and put back.

One node does the whole loop, because the number of spots is only known while it runs.
Another one only shows the spots, so that each can get a prompt of its own beforehand.
"""

import json

import torch
import torch.nn.functional as F

import comfy.model_management
import comfy.samplers
import comfy.utils
import nodes

from .regions import region_for

# Sides of a redrawn piece stay within this, whatever the spot is
MAX_SIDE = 1536
# A size the user chose may be larger
MAX_EXACT = 2048
# How far around a spot is redrawn along with it, so that the model sees the surroundings
CONTEXT = 2.0


# The tint of the places the detailer is going to change
TINT = (1.0, 0.2, 0.6)


def box_of(mask):
    """The bounds of the spot of a mask [H, W] as [x0, y0, x1, y1], None for an empty one."""
    ys, xs = torch.nonzero(mask > 0.5, as_tuple=True)
    if not len(xs):
        return None
    return [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1]


def ordered(masks):
    """The spots of the masks [N, H, W] as (box, mask) pairs, from left to right."""
    spots = [(box_of(mask), mask) for mask in masks]
    return sorted((spot for spot in spots if spot[0]),
                  key=lambda spot: (spot[0][0] + spot[0][2], spot[0][1] + spot[0][3]))


def overlap(a, b):
    """How much two boxes share: the common area over the joint one."""
    common = max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))
    joint = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - common
    return common / joint if joint else 0


def spot_for(box, spots):
    """What the page said about the spot at this box, empty if it said nothing."""
    best = max(spots, key=lambda spot: overlap(box, spot["box"]), default=None)
    return best if best and overlap(box, best["box"]) > 0.5 else {}


def area_around(mask, context=CONTEXT):
    """The square around the spot of a mask [H, W] as (x0, y0, x1, y1), None for an empty one."""
    box = box_of(mask)
    if box is None:
        return None
    height, width = mask.shape
    left, top, right, bottom = box
    side = max(64, round(max(right - left, bottom - top) * context))
    w, h = min(side, width), min(side, height)
    # Near an edge the square moves inside the picture instead of shrinking
    x0 = min(max((left + right - w) // 2, 0), width - w)
    y0 = min(max((top + bottom - h) // 2, 0), height - h)
    return x0, y0, x0 + w, y0 + h


def soft(mask):
    """A mask [h, w] grown a little beyond the spot and faded out at its edge."""
    # Rows and columns apart: a square window costs its area for every pixel, which is
    # minutes on a large picture
    solid = (mask > 0.5).float()[None, None].to(comfy.model_management.get_torch_device())
    grow = max(2, round(max(mask.shape) * 0.03))
    side = 2 * grow + 1
    across, down = ((1, side), (0, grow)), ((side, 1), (grow, 0))
    result = solid
    for window, pad in (across, down):
        result = F.max_pool2d(result, window, 1, pad)
    for window, pad in (across, down) * 2:
        result = F.avg_pool2d(result, window, 1, pad, count_include_pad=False)
    return result[0, 0].to(mask.device)


def work_size(width, height, size, exact=0):
    """The size a piece is redrawn in: its long side is `size`, more for a larger piece, or
    `exact` whatever the piece is."""
    long_side = max(width, height)
    scale = (min(exact, MAX_EXACT) if exact else min(max(size, long_side), MAX_SIDE)) / long_side
    return tuple(max(64, round(side * scale / 16) * 16) for side in (width, height))


def resize(image, width, height):
    return comfy.utils.common_upscale(image.movedim(-1, 1), width, height, "lanczos", "disabled").movedim(1, -1)


def guide(model, weights, image, mask):
    """The model with LLLite inpainting weights looking at this piece, white of the mask redrawn."""
    apply = nodes.NODE_CLASS_MAPPINGS.get("AnimaLLLiteApply_sdscripts")
    if apply is None:
        raise RuntimeError("The inpainting weights need the ComfyUI-Anima-LLLite nodes")
    return apply().apply(model, weights, image, 1.0, 0.0, 1.0, True, mask=mask)[0]


class AnimaStudioDetail:
    CATEGORY = "Anima Studio"
    FUNCTION = "detail"
    RETURN_TYPES = ("IMAGE",)

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "image": ("IMAGE",),
            "masks": ("MASK",),
            "model": ("MODEL",),
            "positive": ("CONDITIONING",),
            "negative": ("CONDITIONING",),
            "vae": ("VAE",),
            "seed": ("INT", {"default": 0, "min": 0, "max": 0xffffffffffffffff}),
            "steps": ("INT", {"default": 10, "min": 1, "max": 10000}),
            "cfg": ("FLOAT", {"default": 1.0, "min": 0.0, "max": 100.0}),
            "sampler_name": (comfy.samplers.KSampler.SAMPLERS,),
            "scheduler": (comfy.samplers.KSampler.SCHEDULERS,),
            "denoise": ("FLOAT", {"default": 0.4, "min": 0.0, "max": 1.0, "step": 0.01}),
            "size": ("INT", {"default": 1024, "min": 256, "max": MAX_SIDE, "step": 16}),
        }, "optional": {
            "clip": ("CLIP",),
            # JSON: [{"box": [x0, y0, x1, y1], "prompt": "", "skip": false, "denoise": 0.5}]
            "spots": ("STRING", {"default": ""}),
            # The side of the redrawn square against that of the spot: how much the model sees around it
            "context": ("FLOAT", {"default": CONTEXT, "min": 1.0, "max": 8.0, "step": 0.1}),
            # LLLite inpainting weights: each piece goes to the model with its mask,
            # so that what is drawn anew fits what is around it
            "inpaint_weights": ("STRING", {"default": ""}),
            # JSON: [{"x": 0.0, "y": 0.0, "w": 0.5, "h": 1.0, "prompt": ""}], the rectangles of
            # regions in shares of the picture: a place is redrawn with the prompt of its region
            "regions": ("STRING", {"default": ""}),
            # The model sees the whole picture and not only what is around the spot
            "whole": ("BOOLEAN", {"default": False}),
            # The long side of the redrawn piece; 0 takes `size` or the own size of a larger one
            "exact_size": ("INT", {"default": 0, "min": 0, "max": MAX_EXACT, "step": 16}),
        }}

    def detail(self, image, masks, model, positive, negative, vae, seed, steps, cfg, sampler_name,
               scheduler, denoise, size, clip=None, spots="", context=CONTEXT, inpaint_weights="", regions="",
               whole=False, exact_size=0):
        placed = json.loads(regions) if regions else []
        said = json.loads(spots) if spots else []
        result = image[..., :3].clone()
        found = 0
        sizes = []
        for number, (box, mask) in enumerate(ordered(masks.to(result.device))):
            spot = spot_for(box, said)
            if spot.get("skip"):
                continue
            own = positive
            # What was said about the spot itself comes before the text of its region
            prompt = spot.get("prompt") or (region_for(mask, placed) or {}).get("prompt")
            if prompt and clip is not None:
                own = nodes.CLIPTextEncode().encode(clip, prompt)[0]
            comfy.model_management.throw_exception_if_processing_interrupted()
            x0, y0, x1, y1 = (0, 0, mask.shape[1], mask.shape[0]) if whole else area_around(mask, context)
            # Taken from the result: spots that overlap build on each other
            piece = result[:, y0:y1, x0:x1].clone()
            blend = soft(mask[y0:y1, x0:x1])
            width, height = work_size(x1 - x0, y1 - y0, size, exact_size)
            sizes.append(f"{width}×{height}")
            noise_mask = F.interpolate(blend[None, None], size=(height, width), mode="bilinear")
            large = resize(piece, width, height)
            latent = {"samples": vae.encode(large), "noise_mask": noise_mask}
            guided = model
            if inpaint_weights:
                guided = guide(model, inpaint_weights, large, (noise_mask[:, 0] > 0.5).float())
            sampled = nodes.common_ksampler(guided, seed + number, steps, cfg, sampler_name, scheduler,
                                            own, negative, latent,
                                          denoise=spot.get("denoise") or denoise)[0]
            redrawn = vae.decode(sampled["samples"])
            # A video VAE, which Anima uses, adds a frame axis
            redrawn = redrawn.reshape(-1, *redrawn.shape[-3:])[..., :3]
            redrawn = resize(redrawn, x1 - x0, y1 - y0).to(result.device)
            alpha = blend[None, :, :, None]
            result[:, y0:y1, x0:x1] = piece * (1 - alpha) + redrawn * alpha
            found += 1
        # The count and the sizes reach the page with the results of the run
        return {"ui": {"found": [found], "sizes": sizes}, "result": (result,)}


class AnimaStudioSpots:
    """Tints what the detailer would change and tells the page where the spots are."""

    CATEGORY = "Anima Studio"
    FUNCTION = "show"
    RETURN_TYPES = ("IMAGE",)
    OUTPUT_NODE = True

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"image": ("IMAGE",), "masks": ("MASK",)}}

    def show(self, image, masks):
        result = image[..., :3].clone()
        changed = torch.zeros(result.shape[1:3], device=result.device)
        boxes = []
        for box, mask in ordered(masks.to(result.device)):
            x0, y0, x1, y1 = area_around(mask)
            changed[y0:y1, x0:x1] = torch.maximum(changed[y0:y1, x0:x1], soft(mask[y0:y1, x0:x1]))
            boxes.append(box)
        alpha = 0.55 * changed[None, :, :, None]
        result = result * (1 - alpha) + result.new_tensor(TINT) * alpha
        found = {"width": image.shape[2], "height": image.shape[1], "boxes": boxes}
        return {"ui": {"spots": [found]}, "result": (result,)}


NODE_CLASS_MAPPINGS = {"AnimaStudioDetail": AnimaStudioDetail, "AnimaStudioSpots": AnimaStudioSpots}
NODE_DISPLAY_NAME_MAPPINGS = {"AnimaStudioDetail": "Anima Studio Detailer",
                              "AnimaStudioSpots": "Anima Studio Detailer Spots"}
