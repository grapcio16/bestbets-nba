"""Centrally managed Hoopzaro team graphics, keyed by stable NBA franchise ID."""
from __future__ import annotations

from base64 import b64encode
from functools import lru_cache
from hashlib import sha256
from io import BytesIO
import os
from pathlib import Path

from PIL import Image, UnidentifiedImageError

from simulation_engine import TEAM_IDS

ROOT = Path(__file__).resolve().parent
BADGES = ROOT / "assets" / "team_badges"
OFFICIAL = ROOT / "bestbets_reference_frontend" / "team_logos_licensed"
MAX_IMAGE_BYTES = 2_000_000


def official_enabled() -> bool:
    """An operator enables only locally supplied graphics cleared for the deployment."""
    return os.environ.get("HOOPZARO_OFFICIAL_TEAM_LOGOS", "").strip().lower() in {"1", "true"}


@lru_cache(maxsize=60)
def _licensed_png(path: Path, size: int, modified_ns: int) -> str:
    """Validate a transparent PNG and use its content hash for browser cache invalidation."""
    if not 0 < size <= MAX_IMAGE_BYTES:
        return ""
    try:
        data = path.read_bytes()
        if len(data) != size:
            return ""
        with Image.open(BytesIO(data)) as image:
            if image.format != "PNG" or image.width * image.height > 4_000_000:
                return ""
            min_alpha, max_alpha = image.convert("RGBA").getchannel("A").getextrema()
            if min_alpha == 255 or max_alpha == 0:
                return ""
        return sha256(data).hexdigest()[:12]
    except (OSError, ValueError, UnidentifiedImageError, Image.DecompressionBombError):
        return ""


def _approved_logo(team_id: int) -> tuple[Path, str] | None:
    path = OFFICIAL / f"{team_id}.png"
    try:
        if path.is_file() and not path.is_symlink():
            stat = path.stat()
            version = _licensed_png(path, stat.st_size, stat.st_mtime_ns)
            if version:
                return path, version
    except OSError:
        pass
    return None


def team_logo_catalog() -> dict:
    """Publish same-component URLs only. Retain all thirty TeamLogo identities in neutral mode."""
    enabled = official_enabled()
    catalog = {}
    for code, team_id in TEAM_IDS.items():
        asset = _approved_logo(team_id) if enabled else None
        image = f"team_logos_licensed/{team_id}.png?v={asset[1]}" if asset else ""
        catalog[code] = {"id": team_id, "image": image}
    return catalog


def logo_file(code: str) -> Path:
    """Existing consumers share the same official/neutral switch as TeamLogo."""
    code = str(code).upper()
    team_id = TEAM_IDS.get(code)
    if team_id is None:
        return BADGES / "NBA.png"
    asset = _approved_logo(team_id) if official_enabled() else None
    return asset[0] if asset else BADGES / f"{code}.png"


@lru_cache(maxsize=96)
def _png_data_uri(path: Path, modified_ns: int) -> str:
    return "data:image/png;base64," + b64encode(path.read_bytes()).decode("ascii")


def logo_data_uri(code: str) -> str:
    """Retain the existing PNG contract for legacy layouts."""
    path = logo_file(code)
    try:
        return _png_data_uri(path, path.stat().st_mtime_ns)
    except OSError:
        return ""
