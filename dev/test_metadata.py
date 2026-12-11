"""Release metadata is consistent: version, publisher, assets and the public README wording. Offline."""
import re, sys
from pathlib import Path
try:
    import tomllib
except ModuleNotFoundError:   # Python 3.10
    tomllib = None

ROOT = Path(__file__).resolve().parents[1]
text = lambda name: (ROOT / name).read_text(encoding="utf-8")

raw = text("pyproject.toml")
if tomllib:
    cfg = tomllib.loads(raw)
    project, comfy = cfg["project"], cfg["tool"]["comfy"]
else:   # no TOML parser: read the few keys this test needs
    pick = lambda key: re.search(r'^%s\s*=\s*"([^"]*)"' % key, raw, re.M).group(1)
    project = {"name": pick("name"), "version": pick("version"), "description": pick("description")}
    comfy = {"PublisherId": pick("PublisherId"), "DisplayName": pick("DisplayName"), "Icon": pick("Icon"), "Banner": pick("Banner")}

assert project["name"] == "apex-pipeline", project["name"]
assert comfy["PublisherId"] == "apexlightspeed" and comfy["DisplayName"] == "APEX", comfy

# the newest CHANGELOG entry is the project version
top = re.search(r"^## (\d+\.\d+\.\d+)\s*$", text("CHANGELOG.md"), re.M).group(1)
assert top == project["version"], f"CHANGELOG top is {top}, pyproject says {project['version']}"

# icon and banner are public raw URLs of files that really exist in the repo
for key in ("Icon", "Banner"):
    m = re.fullmatch(r"https://raw\.githubusercontent\.com/ApexLightSpeed/ComfyUI_ApexPipeline/main/(.+)", comfy[key])
    assert m, f"{key} is not a raw URL on main: {comfy[key]}"
    assert (ROOT / m.group(1)).is_file(), f"{key} points at a missing file: {m.group(1)}"

readme = text("README.md")
assert "comfy node install apex-pipeline" in readme, "README lacks the Registry install command"
assert "releases/latest/download/apex.zip" in readme, "README lacks the release ZIP link"
for stale in ("being submitted", "not on the comfyui registry yet", "not on the registry yet", "once it's approved"):
    assert stale not in readme.lower(), f"README still says {stale!r}"

# the changelog may not claim the Registry cleared a version (that is shown on the Registry page, not here)
assert "security flag cleared" not in text("CHANGELOG.md").lower(), "CHANGELOG claims a Registry clearance"
print(f"metadata: {project['name']} {project['version']} is consistent")
