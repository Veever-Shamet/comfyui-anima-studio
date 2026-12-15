"""Anima Studio nodes for the ComfyUI canvas."""

import os

from . import detail, regions, tagger
from .anima_nodes import AnimaStudioGenerate, AnimaStudioLoader, AnimaStudioPrompt

# Keep the original node IDs, so existing Studio graphs still load.
NODE_CLASS_MAPPINGS = {**detail.NODE_CLASS_MAPPINGS, **regions.NODE_CLASS_MAPPINGS, **tagger.NODE_CLASS_MAPPINGS}
NODE_DISPLAY_NAME_MAPPINGS = {
    **detail.NODE_DISPLAY_NAME_MAPPINGS,
    **tagger.NODE_DISPLAY_NAME_MAPPINGS,
    "AnimaStudioRegions": "Anima Studio Regions",
}
for node in (AnimaStudioLoader, AnimaStudioPrompt, AnimaStudioGenerate):
    schema = node.GET_SCHEMA()
    NODE_CLASS_MAPPINGS[schema.node_id] = node
    NODE_DISPLAY_NAME_MAPPINGS[schema.node_id] = schema.display_name

# Only the optional page needs file-management routes and the global preview hook.
if os.environ.get("ANIMA_STUDIO_WEB") == "1":
    from . import studio_web

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS"]
