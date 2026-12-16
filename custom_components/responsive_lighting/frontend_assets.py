"""Serve Room Settings and schedule-card assets with cache-safe URLs."""

from __future__ import annotations

from hashlib import sha256
from pathlib import Path

from aiohttp import web
from aiohttp.hdrs import CACHE_CONTROL
from homeassistant.components import frontend
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant
from homeassistant.helpers.http import HomeAssistantView

from .const import DOMAIN, ROOM_EDITOR_URL

FRONTEND_FILES = (
    "schedule-card.js",
    "room-settings-loader.js",
    "room-settings.js",
)
_CACHE_LONG = f"public, max-age={31 * 86400}"
_CACHE_REVALIDATE = "no-cache"


def _frontend_dir() -> Path:
    return Path(__file__).parent / "frontend"


def asset_revision(data: bytes) -> str:
    """Return the short content hash used in asset URLs."""
    return sha256(data).hexdigest()[:12]


def versioned_url(name: str, revision: str) -> str:
    """Stable path with a content-hash query for cache busting."""
    return f"/{DOMAIN}/frontend/{name}?v={revision}"


def hashed_url(name: str, revision: str) -> str:
    """Content-hashed path used by older bootstraps and immutable caches."""
    return f"/{DOMAIN}/frontend/{revision}/{name}"


class ResponsiveLightingFrontendView(HomeAssistantView):
    """Serve current frontend files at any prior content-hash prefix.

    Companion app shells often keep an older hashed extra_js URL after a code
    sync. Serving today's bytes at yesterday's hash avoids a hard 404; the
    loader still rewrites to the current editor URL when Room Settings opens.
    """

    requires_auth = False
    cors_allowed = True
    url = f"/{DOMAIN}/frontend/{{revision}}/{{name}}"
    name = "responsive_lighting:frontend_revision"

    def __init__(self, directory: Path, revisions: dict[str, str]) -> None:
        self._directory = directory
        self._revisions = revisions

    async def get(
        self, request: web.Request, revision: str, name: str
    ) -> web.StreamResponse:
        if name not in FRONTEND_FILES or not revision.isalnum():
            raise web.HTTPNotFound()
        path = self._directory / name
        if not path.is_file():
            raise web.HTTPNotFound()
        headers = {
            CACHE_CONTROL: (
                _CACHE_LONG if revision == self._revisions.get(name) else _CACHE_REVALIDATE
            )
        }
        return web.FileResponse(path, headers=headers)


async def async_register_frontend_assets(hass: HomeAssistant) -> None:
    """Register static assets and wire loader/card modules into the frontend."""
    directory = _frontend_dir()
    assets: list[StaticPathConfig] = []
    extra_urls: list[str] = []
    revisions: dict[str, str] = {}

    for name in FRONTEND_FILES:
        path = directory / name
        raw = await hass.async_add_executor_job(path.read_bytes)
        revision = asset_revision(raw)
        revisions[name] = revision
        stable = f"/{DOMAIN}/frontend/{name}"
        # Stable path always resolves after updates; skip long-lived cache headers
        # so queryless fetches revalidate. Hashed URLs are served by the view so
        # older Companion bootstraps keep working across content revisions.
        assets.append(StaticPathConfig(stable, str(path), cache_headers=False))
        busted = versioned_url(name, revision)
        if name == "room-settings.js":
            hass.data[ROOM_EDITOR_URL] = busted
        else:
            extra_urls.append(busted)

    await hass.http.async_register_static_paths(assets)
    hass.http.register_view(ResponsiveLightingFrontendView(directory, revisions))
    for url in extra_urls:
        frontend.add_extra_js_url(hass, url)
