"""Serve the same ordered desktop resources in one component response."""
from functools import lru_cache
import logging
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory


_LOCAL = re.compile(
    r'<link rel="stylesheet" href="([\w.-]+\.css)">'
    r'|<script src="([\w.-]+\.js)"></script>'
)


def _assemble(source: Path, target: Path):
    def embed(match):
        css, script = match.groups()
        tag = "style" if css else "script"
        body = (source / (css or script)).read_text(encoding="utf-8")
        # Keep each script's scope, execution order and stylesheet boundaries.
        if f"</{tag}" in body.lower() or (script and "document.currentScript" in body):
            shutil.copyfile(source / (css or script), target / (css or script))
            return match.group()
        return f"<{tag}>{body}</{tag}>"

    html = (source / "index.html").read_text(encoding="utf-8")
    for asset in (*source.glob("*.svg"), *source.glob("barlow-600.woff2"), *source.glob("score-b.woff2"), *source.glob("Barlow-OFL.txt")):
        shutil.copyfile(asset, target / asset.name)
    (target / "index.html").write_text(_LOCAL.sub(embed, html), encoding="utf-8")


@lru_cache(maxsize=1)
def _bundle(source: Path):
    # Keep the directory alive across Streamlit reruns. Never write into
    # the checkout or include session data in shared browser resources.
    directory = TemporaryDirectory(prefix="hoopzaro-static-")
    _assemble(source, Path(directory.name))
    return directory


def component_path(source: Path) -> str:
    try:
        return _bundle(source).name
    except (OSError, UnicodeError):
        logging.getLogger(__name__).warning("Using original desktop assets")
        return str(source)
