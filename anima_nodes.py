"""Native ComfyUI graphs for the Anima Studio loader, prompt and generation steps."""

import re
from pathlib import PurePath

import comfy.samplers
import folder_paths
import nodes
from comfy_api.latest import io
from comfy_execution.graph_utils import GraphBuilder

from .templates import expand_prompts

AUTO = "(auto)"
FILES = {
    "diffusion_models": ("anima-aesthetic-v1.1.safetensors", "anima-base-v1.0.safetensors"),
    "text_encoders": ("qwen_3_06b_base.safetensors",),
    "vae": ("qwen_image_vae.safetensors", "wan_2.1_vae.safetensors"),
}
NEGATIVE = "worst quality, low quality, score_1, score_2, score_3, artist name, blurry, jpeg artifacts, lowres"
TILES = dict(tile_size=1024, overlap=128, temporal_size=64, temporal_overlap=8)


def _filename(name):
    return re.sub(r"[-_. ]", "", PurePath(name.replace("\\", "/")).name.lower())


def _resolve(folder, value):
    files = folder_paths.get_filename_list(folder)
    if value == AUTO:
        for preferred in FILES[folder]:
            match = next((name for name in files if _filename(name) == _filename(preferred)), None)
            if match is not None:
                return match
        raise ValueError(f"Select a file for {folder} in Anima Studio Loader. Expected {FILES[folder][0]}.")
    if value not in files:
        raise ValueError(f"Unknown file in {folder}: {value}")
    return value


class AnimaStudioLoader(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="AnimaStudioLoader", display_name="Anima Studio Loader", category="Anima Studio",
            description="Load the Anima diffusion model, Qwen 3 0.6B encoder and VAE from ComfyUI's model folders.",
            inputs=[
                io.Combo.Input(name, options=[AUTO, *folder_paths.get_filename_list(folder)], default=AUTO,
                               tooltip=f"Auto looks for {FILES[folder][0]} including in subfolders.")
                for name, folder in (("unet_name", "diffusion_models"), ("clip_name", "text_encoders"),
                                     ("vae_name", "vae"))
            ],
            outputs=[io.Model.Output(), io.Clip.Output(), io.Vae.Output()],
            enable_expand=True,
        )

    @classmethod
    def execute(cls, unet_name, clip_name, vae_name):
        graph = GraphBuilder()
        model = graph.node("UNETLoader", unet_name=_resolve("diffusion_models", unet_name), weight_dtype="default")
        clip = graph.node("CLIPLoader", clip_name=_resolve("text_encoders", clip_name),
                          type="stable_diffusion", device="default")
        vae = graph.node("VAELoader", vae_name=_resolve("vae", vae_name))
        return io.NodeOutput(model.out(0), clip.out(0), vae.out(0), expand=graph.finalize())


def _prompt_inputs():
    return [
        io.String.Input("prompt", multiline=True, default="masterpiece, best quality, score_7, ",
                        dynamic_prompts=False, tooltip="Use {sun|rain}, {list name} or {>list name}."),
        io.String.Input("negative", multiline=True, default=NEGATIVE, dynamic_prompts=False),
        io.Int.Input("seed", default=0, min=0, max=0xffffffffffffffff, control_after_generate=True),
    ]


def _list_inputs():
    return [
        io.String.Input("lists", multiline=True, default="", dynamic_prompts=False, optional=True,
                        placeholder="[weather]\nsunny\nrainy", tooltip="One item per line under [name], or Studio lists JSON."),
        io.Int.Input("list_index", default=0, min=0, max=0x7fffffff, optional=True,
                     control_after_generate=io.ControlAfterGenerate.fixed,
                     tooltip="Zero-based position for {>name}. Select increment to advance after each run."),
    ]


class AnimaStudioPrompt(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="AnimaStudioPrompt", display_name="Anima Studio Prompt", category="Anima Studio",
            description="Expand fixed-seed Studio templates for use with any text encoder.",
            inputs=[*_prompt_inputs(), *_list_inputs()],
            outputs=[io.String.Output("positive"), io.String.Output("negative")],
        )

    @classmethod
    def execute(cls, prompt, negative, seed, lists="", list_index=0):
        return io.NodeOutput(*expand_prompts(prompt, negative, lists, seed, list_index))


class AnimaStudioGenerate(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="AnimaStudioGenerate", display_name="Anima Studio Generate", category="Anima Studio",
            description="Draw from text, redraw an image at the target size or repaint its white mask. "
                        "Connect the result to Preview Image or Save Image.",
            search_aliases=["anima txt2img", "anima img2img", "anima inpaint", "アニマ"],
            inputs=[
                io.Model.Input("model", raw_link=True),
                io.Clip.Input("clip", raw_link=True),
                io.Vae.Input("vae", raw_link=True),
                *_prompt_inputs(),
                io.Int.Input("width", default=832, min=64, max=nodes.MAX_RESOLUTION, step=8),
                io.Int.Input("height", default=1248, min=64, max=nodes.MAX_RESOLUTION, step=8),
                io.Int.Input("steps", default=25, min=1, max=10000),
                io.Float.Input("cfg", default=4.0, min=0.0, max=100.0, step=0.1),
                io.Combo.Input("sampler_name", options=comfy.samplers.KSampler.SAMPLERS, default="euler_ancestral"),
                io.Combo.Input("scheduler", options=comfy.samplers.KSampler.SCHEDULERS, default="simple"),
                io.Float.Input("denoise", default=0.6, min=0.0, max=1.0, step=0.01,
                               tooltip="Redraw strength when an image is connected. Text-to-image always uses 1.0."),
                io.Image.Input("image", optional=True, raw_link=True, tooltip="Center crop and resize before redrawing."),
                io.Mask.Input("mask", optional=True, raw_link=True, tooltip="White repaints, black preserves the image."),
                io.Conditioning.Input("positive_override", optional=True, raw_link=True,
                                      tooltip="Use the conditioning from Regions or ControlNet instead of the prompt."),
                io.Conditioning.Input("negative_override", optional=True, raw_link=True,
                                      tooltip="Replace the negative prompt with external conditioning."),
                *_list_inputs(),
            ],
            outputs=[io.Image.Output(), io.Latent.Output()],
            enable_expand=True,
        )

    @classmethod
    def execute(cls, model, clip, vae, prompt, negative, seed, width, height, steps, cfg, sampler_name,
                scheduler, denoise, image=None, mask=None, positive_override=None, negative_override=None,
                lists="", list_index=0):
        if mask is not None and image is None:
            raise ValueError("Connect an image to Anima Studio Generate to use a mask.")
        graph = GraphBuilder()
        prompt, negative = expand_prompts(prompt, negative, lists, seed, list_index)
        positive = positive_override or graph.node("CLIPTextEncode", clip=clip, text=prompt).out(0)
        neg = negative_override or graph.node("CLIPTextEncode", clip=clip, text=negative).out(0)
        size = dict(width=width, height=height)
        if image is None:
            latent = graph.node("EmptyLatentImage", **size, batch_size=1).out(0)
            denoise = 1.0
        else:
            source = graph.node("ImageScale", image=image, upscale_method="lanczos", crop="center", **size).out(0)
            latent = graph.node("VAEEncodeTiled", pixels=source, vae=vae, **TILES).out(0)
            if mask is not None:
                pixels = graph.node("MaskToImage", mask=mask).out(0)
                scaled = graph.node("ImageScale", image=pixels, upscale_method="bilinear", crop="center", **size)
                mask = graph.node("ImageToMask", image=scaled.out(0), channel="red").out(0)
                latent = graph.node("SetLatentNoiseMask", samples=latent, mask=mask).out(0)
        samples = graph.node("KSampler", model=model, positive=positive, negative=neg, latent_image=latent,
                             seed=seed, steps=steps, cfg=cfg, sampler_name=sampler_name, scheduler=scheduler,
                             denoise=denoise).out(0)
        if image is None:
            result = graph.node("VAEDecode", samples=samples, vae=vae).out(0)
        else:
            result = graph.node("VAEDecodeTiled", samples=samples, vae=vae, **TILES).out(0)
            if mask is not None:
                result = graph.node("ImageCompositeMasked", destination=source, source=result, mask=mask,
                                    x=0, y=0, resize_source=False).out(0)
        return io.NodeOutput(result, samples, expand=graph.finalize())
