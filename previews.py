"""Stop ComfyUI from drawing its own small picture under APEX cards.

APEX cards show their pictures themselves, but the nodes inside an APEX node (the previews, the save, the sampler's live
preview) all report their images against the APEX node, so the frontend draws a second thumbnail under the card.
Client-side tricks depend on frontend internals that change between versions, so this works on the server instead:

* an `executed` message from inside an APEX node has every image list renamed `images` -> `apex_images`
  (`a_images` -> `apex_a_images`, ...): the cards read those names, the frontend does not recognise them as previews;
* live sampler previews that belong to an APEX node are not sent.

History, the queue sidebar and saved files are not touched (they do not go through this path), and nodes that are not
APEX nodes are left exactly as they are.

The filter reads a private queue attribute. If a host update removes it, the filter must say so once and keep passing
messages through: a missing queue costs a duplicate thumbnail, never a lost message.
"""

from __future__ import annotations

import logging

log = logging.getLogger("APEX")

PREFIX = "apex_"
_WARNED = set()


def _warn_once(tag, message):
    if tag in _WARNED:
        return
    _WARNED.add(tag)
    log.warning("%s", message)


def _prompt_for(ps, prompt_id):
    running = getattr(getattr(ps, "prompt_queue", None), "currently_running", None)
    if not isinstance(running, dict):
        _warn_once("queue", "Preview filter cannot read the prompt queue: APEX cards may show a second "
                            "thumbnail. Messages still pass through.")
        return None
    try:
        for item in list(running.values()):
            if len(item) > 2 and item[1] == prompt_id:
                return item[2]
    except Exception as error:
        _warn_once("queue-read", f"Preview filter could not read the prompt queue: {error}")
    return None


def _is_apex(ps, prompt_id, node_id):
    prompt = _prompt_for(ps, prompt_id)
    if not isinstance(prompt, dict) or node_id is None:
        return False
    node = prompt.get(str(node_id))
    return isinstance(node, dict) and str(node.get("class_type", "")).startswith("Apex")


def _is_image_list(value):
    return isinstance(value, list) and value and all(isinstance(v, dict) and "filename" in v for v in value)


def rename_image_lists(output):
    """-> a copy of an `executed` output with each image list renamed apex_<key>; unchanged if there is none."""
    if not isinstance(output, dict):
        return output
    if not any(_is_image_list(v) and not str(k).startswith(PREFIX) for k, v in output.items()):
        return output
    return {(k if not _is_image_list(v) or str(k).startswith(PREFIX) else PREFIX + str(k)): v for k, v in output.items()}


def wrap(ps, original):
    def send_sync(event, data, sid=None):
        try:
            if event == "executed" and isinstance(data, dict):
                node = data.get("display_node") or data.get("node")
                renamed = rename_image_lists(data.get("output"))
                if renamed is not data.get("output") and _is_apex(ps, data.get("prompt_id"), node):
                    data = {**data, "output": renamed}
            elif isinstance(event, int) and isinstance(data, tuple) and len(data) == 2 and isinstance(data[1], dict):
                meta = data[1]   # live sampler preview: ((format, image), {node_id, display_node_id, prompt_id, ...})
                node = meta.get("display_node_id") or meta.get("node_id")
                if _is_apex(ps, meta.get("prompt_id"), node):
                    return None
        except Exception as error:
            _warn_once("event", f"Preview filter skipped an event: {error}")
        return original(event, data, sid)
    return send_sync


def install():
    """Patch the running server once. -> True when the filter is in place."""
    try:
        import server
        ps = server.PromptServer.instance
    except Exception as error:
        log.warning("Preview filter not installed: %s", error)
        return False
    if ps is None:
        log.warning("Preview filter not installed: the server has no instance yet.")
        return False
    if getattr(ps, "_apex_preview_filter", False):
        return True
    original = getattr(ps, "send_sync", None)
    if not callable(original):
        log.warning("Preview filter not installed: send_sync is missing or not callable.")
        return False
    ps.send_sync = wrap(ps, original)
    ps._apex_preview_filter = True
    return True
