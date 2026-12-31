"""Private, profile-scoped, metadata-free photo storage for Art Mode.

Only explicitly uploaded JPEG bytes enter the gallery. Originals are discarded;
the bounded, orientation-corrected RGB JPEG is the only persisted image.
"""
from __future__ import annotations

import asyncio
from copy import deepcopy
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
from typing import Any
from uuid import UUID
import warnings

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_READ_BYTES = 20 * 1024 * 1024
MAX_SOURCE_PIXELS = 32_000_000
MAX_SOURCE_EDGE = 16384
MAX_GALLERY_ITEMS = 30
MAX_MANIFEST_BYTES = 128 * 1024
_REVISION = re.compile(r"[a-f0-9]{64}\Z")


class ArtGalleryError(Exception):
    """An expected gallery failure, suitable for an API status response."""

    def __init__(self, code: str, status: int, message: str):
        super().__init__(message)
        self.code, self.status = code, status


def canonical_item_id(value: str) -> str:
    """Accept canonical UUIDs only; an image id can never become a file path."""
    try:
        if not isinstance(value, str) or str(UUID(value)) != value:
            raise ValueError
    except (ValueError, AttributeError, TypeError) as err:
        raise ArtGalleryError("not_found", 404, "Artwork not found") from err
    return value


def valid_revision(value: str) -> bool:
    return isinstance(value, str) and _REVISION.fullmatch(value) is not None


def normalized_title(value: str) -> str:
    if not isinstance(value, str) or len(value) > 1024:
        raise ArtGalleryError("invalid_title", 400, "Use a title of at most 120 characters")
    title = " ".join("".join(c for c in value if c.isprintable() or c.isspace()).split())
    if len(title) > 120:
        raise ArtGalleryError("invalid_title", 400, "Use a title of at most 120 characters")
    return title or "Photo"


class ArtGalleryManager:
    """Keep up to thirty private photos per independently assigned profile."""

    def __init__(self, hass):
        self._hass = hass
        self._config_root = Path(hass.config.path())
        self._root = self._config_root / "couchmate" / "art"
        self._mutation_lock = asyncio.Lock()

    async def async_list(self, profile_id: str) -> dict[str, Any]:
        async with self._mutation_lock:
            return await self._hass.async_add_executor_job(self._list, profile_id)

    async def async_remove_all(self) -> None:
        """Remove private gallery derivatives on explicit integration removal."""
        async with self._mutation_lock:
            await self._hass.async_add_executor_job(self._remove_all)

    def _remove_all(self) -> None:
        # Never follow a replaced config subdirectory out of our own storage.
        if self._root.parent.is_symlink() or self._root.is_symlink():
            raise ArtGalleryError("storage_unavailable", 503, "Private photo storage is unavailable")
        if self._root.exists():
            shutil.rmtree(self._root)

    async def async_store(self, profile_id: str, item_id: str, title: str, payload: bytes) -> dict[str, Any]:
        canonical_item_id(item_id)
        title = normalized_title(title)
        if not payload or len(payload) > MAX_UPLOAD_BYTES:
            raise ArtGalleryError("image_too_large", 413, "Upload a JPEG of at most 10 MiB")
        async with self._mutation_lock:
            return await self._hass.async_add_executor_job(self._store, profile_id, item_id, title, payload)

    async def async_remove(self, profile_id: str, item_id: str) -> dict[str, Any]:
        canonical_item_id(item_id)
        async with self._mutation_lock:
            return await self._hass.async_add_executor_job(self._remove, profile_id, item_id)

    async def async_image(self, profile_id: str, item_id: str, revision: str) -> bytes:
        canonical_item_id(item_id)
        if not valid_revision(revision):
            raise ArtGalleryError("not_found", 404, "Artwork not found")
        async with self._mutation_lock:
            return await self._hass.async_add_executor_job(self._image, profile_id, item_id, revision)

    def _directory(self, profile_id: str) -> Path:
        if not isinstance(profile_id, str) or not profile_id or len(profile_id) > 512:
            raise ArtGalleryError("not_found", 404, "Assigned profile not found")
        # A profile identifier is never interpreted as a filesystem component.
        digest = hashlib.sha256(profile_id.encode("utf-8")).hexdigest()
        directory = self._root / digest
        current = self._config_root
        for component in ("couchmate", "art", digest):
            current = current / component
            if current.is_symlink():
                raise ArtGalleryError("storage_unavailable", 503, "Private photo storage is unavailable")
        if self._config_root.resolve() not in directory.resolve().parents:
            raise ArtGalleryError("storage_unavailable", 503, "Private photo storage is unavailable")
        return directory

    @staticmethod
    def _read_bounded(path: Path, limit: int) -> bytes:
        # O_NOFOLLOW also closes the final-component symlink race at open time.
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except FileNotFoundError as err:
            raise ArtGalleryError("not_found", 404, "Artwork not found") from err
        except OSError as err:
            raise ArtGalleryError("storage_unavailable", 503, "Private photo storage is unavailable") from err
        with os.fdopen(fd, "rb") as handle:
            import stat
            if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
                raise ArtGalleryError("storage_unavailable", 503, "Private photo storage is unavailable")
            data = handle.read(limit + 1)
        if len(data) > limit:
            raise ArtGalleryError("image_too_large", 413, "Stored photo exceeds the size limit")
        return data

    def _load(self, profile_id: str) -> list[dict[str, Any]]:
        path = self._directory(profile_id) / "manifest.json"
        try:
            raw = self._read_bounded(path, MAX_MANIFEST_BYTES)
        except ArtGalleryError as err:
            if err.code == "not_found":
                return []
            raise
        try:
            document = json.loads(raw)
            items = document["items"]
            if document.get("version") != 1 or document.get("profile_id") != profile_id or not isinstance(items, list):
                raise ValueError
            if len(items) > MAX_GALLERY_ITEMS:
                raise ValueError
            ids = set()
            cleaned = []
            for item in items:
                item_id = canonical_item_id(item["id"])
                revision = item["revision"]
                width, height = item["width"], item["height"]
                title = normalized_title(item["title"])
                if (item_id in ids or not valid_revision(revision)
                    or type(width) is not int or type(height) is not int
                    or not 1 <= width <= 3840 or not 1 <= height <= 2160):
                    raise ValueError
                ids.add(item_id)
                cleaned.append({"id": item_id, "title": title, "revision": revision, "width": width, "height": height})
            return cleaned
        except (ValueError, KeyError, TypeError, ArtGalleryError, UnicodeDecodeError) as err:
            raise ArtGalleryError("storage_unavailable", 503, "The private gallery manifest is invalid") from err

    @staticmethod
    def _public(profile_id: str, items: list[dict[str, Any]]) -> dict[str, Any]:
        public = deepcopy(items)
        for item in public:
            item["image_url"] = f"/api/couchmate/v2/client/art/{item['id']}/{item['revision']}.jpg"
        return {"version": 1, "profile_id": profile_id, "items": public}

    def _list(self, profile_id: str) -> dict[str, Any]:
        return self._public(profile_id, self._load(profile_id))

    @staticmethod
    def _atomic_write(path: Path, data: bytes) -> None:
        fd, temporary = tempfile.mkstemp(prefix=".art-", dir=path.parent)
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

    def _save(self, profile_id: str, items: list[dict[str, Any]]) -> None:
        directory = self._directory(profile_id)
        self._atomic_write(directory / "manifest.json", json.dumps({
            "version": 1, "profile_id": profile_id, "items": items,
        }, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))

    def _store(self, profile_id: str, item_id: str, title: str, payload: bytes) -> dict[str, Any]:
        items = self._load(profile_id)
        existing = next((item for item in items if item["id"] == item_id), None)
        if existing is None and len(items) >= MAX_GALLERY_ITEMS:
            raise ArtGalleryError("gallery_full", 409, "A profile can contain at most 30 photos")
        encoded, width, height = process_jpeg(payload)
        revision = hashlib.sha256(encoded).hexdigest()
        directory = self._directory(profile_id)
        self._root.mkdir(mode=0o700, parents=True, exist_ok=True)
        directory.mkdir(mode=0o700, exist_ok=True)
        # Only derived JPEGs and sanitized metadata are ever persisted.
        image_path = directory / f"{item_id}-{revision}.jpg"
        already_stored = image_path.exists()
        self._atomic_write(image_path, encoded)
        updated = {"id": item_id, "title": title, "revision": revision, "width": width, "height": height}
        if existing is None:
            items.append(updated)
        else:
            items[items.index(existing)] = updated
        try:
            self._save(profile_id, items)
        except Exception:
            if not already_stored:
                self._unlink_image(directory, updated)
            raise
        if existing and existing["revision"] != revision:
            self._unlink_image(directory, existing)
        return self._public(profile_id, items)

    @staticmethod
    def _unlink_image(directory: Path, item: dict[str, Any]) -> None:
        try:
            (directory / f"{item['id']}-{item['revision']}.jpg").unlink(missing_ok=True)
        except OSError:
            # A committed manifest controls access even if old-file cleanup fails.
            pass

    def _remove(self, profile_id: str, item_id: str) -> dict[str, Any]:
        items = self._load(profile_id)
        existing = next((item for item in items if item["id"] == item_id), None)
        if existing is None:
            raise ArtGalleryError("not_found", 404, "Artwork not found")
        items.remove(existing)
        self._save(profile_id, items)
        self._unlink_image(self._directory(profile_id), existing)
        return self._public(profile_id, items)

    def _image(self, profile_id: str, item_id: str, revision: str) -> bytes:
        items = self._load(profile_id)
        if not any(item["id"] == item_id and item["revision"] == revision for item in items):
            raise ArtGalleryError("not_found", 404, "Artwork not found")
        data = self._read_bounded(self._directory(profile_id) / f"{item_id}-{revision}.jpg", MAX_READ_BYTES)
        if hashlib.sha256(data).hexdigest() != revision:
            raise ArtGalleryError("not_found", 404, "Artwork not found")
        return data


def process_jpeg(payload: bytes) -> tuple[bytes, int, int]:
    """Orient, fit into 4K bounds without cropping, strip metadata and re-encode."""
    if not payload or len(payload) > MAX_UPLOAD_BYTES:
        raise ArtGalleryError("image_too_large", 413, "Upload a JPEG of at most 10 MiB")
    if not payload.startswith(b"\xff\xd8\xff"):
        raise ArtGalleryError("unsupported_image", 415, "Only JPEG photos are supported")
    try:
        from PIL import Image, ImageOps, UnidentifiedImageError
    except ImportError as err:
        raise ArtGalleryError("image_processing_unavailable", 503, "Photo uploads require Pillow") from err
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(payload)) as probe:
                width, height = probe.size
                if probe.format != "JPEG" or getattr(probe, "n_frames", 1) != 1:
                    raise ArtGalleryError("unsupported_image", 415, "Only single JPEG photos are supported")
                if width < 1 or height < 1 or width * height > MAX_SOURCE_PIXELS or max(width, height) > MAX_SOURCE_EDGE:
                    raise ArtGalleryError("image_too_large", 413, "Photo pixel dimensions exceed the limit")
                probe.verify()
            with Image.open(io.BytesIO(payload)) as source:
                oriented = ImageOps.exif_transpose(source)
                try:
                    rgb = oriented.convert("RGB")
                    try:
                        rgb.thumbnail((3840, 2160), Image.Resampling.LANCZOS)
                        clean = Image.new("RGB", rgb.size)
                        try:
                            clean.paste(rgb)
                            buffer = io.BytesIO()
                            clean.save(buffer, format="JPEG", quality=90, optimize=True, progressive=True)
                            encoded = buffer.getvalue()
                            if len(encoded) > MAX_READ_BYTES:
                                raise ArtGalleryError("image_too_large", 413, "Processed photo exceeds the size limit")
                            return encoded, clean.width, clean.height
                        finally:
                            clean.close()
                    finally:
                        rgb.close()
                finally:
                    if oriented is not source:
                        oriented.close()
    except ArtGalleryError:
        raise
    except (Image.DecompressionBombError, Image.DecompressionBombWarning) as err:
        raise ArtGalleryError("image_too_large", 413, "Photo pixel dimensions exceed the limit") from err
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as err:
        raise ArtGalleryError("unsupported_image", 415, "The JPEG is damaged or cannot be decoded") from err
