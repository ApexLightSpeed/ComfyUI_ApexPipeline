"""Lets ComfyUI's comfy_api / comfy_execution import in a sandbox with no torch or GPU, so the APEX node
schemas and graph expansion can be checked statically. Heavy modules are replaced by permissive mocks."""
import importlib.abc, importlib.machinery, sys, types
from unittest import mock

MOCK_ROOTS = {"torch", "torchvision", "torchaudio", "aiohttp", "av", "spandrel", "safetensors", "transformers",
              "tqdm", "psutil", "scipy", "einops", "sentencepiece", "tokenizers", "kornia", "yarl", "pydantic_settings",
              "alembic", "sqlalchemy", "blake3", "cv2", "comfy_aimdo", "comfy_kitchen", "comfy", "folder_paths", "server", "app", "utils", "nodes", "execution", "comfy_extras", "latent_preview"}

class _Mod(mock.MagicMock):
    __path__ = []
    __all__ = []

class _Finder(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] in MOCK_ROOTS:
            return importlib.machinery.ModuleSpec(name, self, is_package=True)
    def create_module(self, spec):
        m = _Mod(name=spec.name)
        m.__name__ = spec.name; m.__spec__ = spec; m.__path__ = []
        return m
    def exec_module(self, module): pass

def install(comfy_root):
    sys.meta_path.insert(0, _Finder())
    sys.path.insert(0, comfy_root)
