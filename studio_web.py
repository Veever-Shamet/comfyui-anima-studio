"""Anima Studio: a simple control page for generating with Anima models."""

import json
from pathlib import Path

from aiohttp import web
from server import PromptServer

from . import library, preview_fix, tagger
from .components import routes as component_routes
from .loralib import routes as lora_routes

WEB = Path(__file__).parent / "web"
preview_fix.install()


@PromptServer.instance.routes.get("/anima-studio")
async def anima_studio_page(request):
    # A page kept by the browser would not match the scripts, which are never kept
    return web.FileResponse(WEB / "index.html", headers={"Cache-Control": "no-store"})


@PromptServer.instance.routes.get("/anima-studio/languages")
async def anima_studio_languages(request):
    """The languages of the page: every `<code>.json` of web/i18n, named by its `_name`."""
    found = []
    for path in sorted((WEB / "i18n").glob("*.json")):
        try:
            found.append({"code": path.stem, "name": json.loads(path.read_text(encoding="utf-8"))["_name"]})
        except (OSError, ValueError, KeyError):
            continue
    return web.json_response(found)


@PromptServer.instance.routes.get("/anima-studio/tags")
async def anima_studio_tags(request):
    return web.json_response(tagger.vocabulary())


PromptServer.instance.app.router.add_static("/anima-studio/static", WEB)
