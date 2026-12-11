"""One owner for the APEX data folder.

APEX keeps its library data (ratings, prompts, collections, thumbnails and LoRA info) under
`<ComfyUI user dir>/<user>/apex/`. The host may serve more than one user, so the folder is
resolved here once and every module asks this module. A single-user install keeps `default`,
so an existing library does not move and needs no migration.
"""

from __future__ import annotations

import os

FALLBACK_USER = "default"
USER_ENV = "APEX_USER"   # set this when the host gives no user name and you want a separate library


def user_name():
    """The user folder APEX writes under. `default` unless APEX_USER names another one."""
    name = (os.environ.get(USER_ENV) or "").strip()
    if name and name not in (".", "..") and "/" not in name and "\\" not in name:
        return name
    return FALLBACK_USER


def apex_dir(*parts):
    """Path inside the APEX data folder, created on demand. -> absolute path."""
    import folder_paths
    base = os.path.join(folder_paths.get_user_directory(), user_name(), "apex", *parts)
    os.makedirs(base, exist_ok=True)
    return base
