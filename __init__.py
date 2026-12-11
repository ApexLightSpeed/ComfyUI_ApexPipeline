"""APEX Pipeline: a premium Noir interface over Lonecatone's ComfyUI nodes.

APEX never re-implements his nodes. Each APEX node expands into his registered classes, wired the way
his own reference workflows wire them. Credit: https://github.com/lonecatone23 (see THIRD_PARTY_NOTICES.md).
"""

import logging

from comfy_api.latest import ComfyExtension

from .canvas import ApexCanvas
from .imagein import ApexImageIn
from .edit import ApexIdentityEdit, ApexInpaint, ApexOutpaint
from .mask import ApexMask
from .output import ApexPreview, ApexReview, ApexSave
from .stages import ApexDetailer, ApexEyeFix, ApexFaceFix, ApexHandFix
from .studio import ApexStudio
from .upscale import ApexUpscale
from .vision import ApexVisionPrompt

log = logging.getLogger("APEX")

try:  # prompt library + rating gallery (HTTP routes). Never block the nodes if it fails.
    from . import library  # noqa: F401
except Exception as error:  # pragma: no cover
    log.warning("Library routes not loaded: %s", error)

try:  # real LoRA names and trigger words for the LoRA stack (HTTP routes, visual only)
    from . import lora_info  # noqa: F401
except Exception as error:  # pragma: no cover
    log.warning("LoRA info routes not loaded: %s", error)

try:  # no second thumbnail under APEX cards (server side, independent of the frontend version)
    from . import previews
    previews.install()
except Exception as error:  # pragma: no cover
    log.warning("Preview filter not installed: %s", error)

WEB_DIRECTORY = "./web"

NODES = [ApexStudio, ApexImageIn, ApexCanvas, ApexFaceFix, ApexEyeFix, ApexHandFix, ApexDetailer, ApexInpaint,
         ApexOutpaint, ApexIdentityEdit, ApexMask, ApexUpscale, ApexReview, ApexPreview, ApexSave,
         ApexVisionPrompt]


class ApexProductExtension(ComfyExtension):
    async def get_node_list(self):
        return list(NODES)


async def comfy_entrypoint():
    return ApexProductExtension()
