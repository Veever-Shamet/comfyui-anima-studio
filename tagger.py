"""Booru tags of a picture with a WD tagger (SmilingWolf), run on the processor.

A tagger is a folder in models/taggers with model.onnx and selected_tags.csv.
"""

import csv
import functools
from pathlib import Path

import numpy as np
from PIL import Image

from .components.taggers import tagger_folders

# Categories of selected_tags.csv; the others are ratings
GENERAL, CHARACTER = 0, 4
# Underscores belong to these, they are faces and not words
KAOMOJI = {"0_0", "(o)_(o)", "+_+", "+_-", "._.", "<o>_<o>", "<|>_<|>", "=_=", ">_<", "3_3", "6_9", ">_o",
           "@_@", "^_^", "o_o", "u_u", "x_x", "|_|", "||_||"}


@functools.lru_cache(maxsize=1)
def load(folder):
    import onnxruntime

    session = onnxruntime.InferenceSession(str(folder / "model.onnx"), providers=["CPUExecutionProvider"])
    with open(folder / "selected_tags.csv", encoding="utf-8", newline="") as file:
        tags = [(row["name"], int(row["category"])) for row in csv.DictReader(file)]
    return session, tags


def vocabulary():
    """[name, count, category] of the tags a tagger knows, the most used first; empty without one."""
    folder = next(iter(tagger_folders().values()), None)
    if folder is None:
        return []
    with open(folder / "selected_tags.csv", encoding="utf-8", newline="") as file:
        tags = [[row["name"] if row["name"] in KAOMOJI else row["name"].replace("_", " "),
                 int(row.get("count") or 0), int(row["category"])]
                for row in csv.DictReader(file) if int(row["category"]) in (GENERAL, CHARACTER)]
    return sorted(tags, key=lambda tag: -tag[1])


def prepare(picture, side):
    """The input the taggers were trained on: a white square, BGR, values 0-255."""
    longest = max(picture.size)
    square = Image.new("RGB", (longest, longest), (255, 255, 255))
    square.paste(picture, ((longest - picture.width) // 2, (longest - picture.height) // 2))
    square = square.resize((side, side), Image.BICUBIC)
    return np.asarray(square, dtype=np.float32)[None, :, :, ::-1]


def as_prompt(name):
    if name not in KAOMOJI:
        name = name.replace("_", " ")
    # Brackets would be read as a weight by ComfyUI
    return name.replace("(", "\\(").replace(")", "\\)")


def pick(tags, scores, threshold, character_threshold):
    """Characters first, then the general tags, the surest at the front."""
    found = []
    for category, least in ((CHARACTER, character_threshold), (GENERAL, threshold)):
        chosen = [(score, name) for (name, kind), score in zip(tags, scores) if kind == category and score >= least]
        found += [as_prompt(name) for _, name in sorted(chosen, key=lambda item: -item[0])]
    return ", ".join(found)


class AnimaStudioTagger:
    CATEGORY = "Anima Studio"
    FUNCTION = "tag"
    RETURN_TYPES = ("STRING",)

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "image": ("IMAGE",),
            "model": (list(tagger_folders()),),
            "threshold": ("FLOAT", {"default": 0.35, "min": 0.05, "max": 1.0, "step": 0.05}),
            "character_threshold": ("FLOAT", {"default": 0.85, "min": 0.05, "max": 1.0, "step": 0.05}),
        }}

    def tag(self, image, model, threshold, character_threshold):
        session, tags = load(tagger_folders()[model])
        pixels = (image[0, :, :, :3].clamp(0, 1) * 255).round().byte().cpu().numpy()
        entry = session.get_inputs()[0]
        scores = session.run(None, {entry.name: prepare(Image.fromarray(pixels), entry.shape[1])})[0][0]
        return (pick(tags, scores, threshold, character_threshold),)


NODE_CLASS_MAPPINGS = {"AnimaStudioTagger": AnimaStudioTagger}
NODE_DISPLAY_NAME_MAPPINGS = {"AnimaStudioTagger": "Anima Studio Tagger"}
