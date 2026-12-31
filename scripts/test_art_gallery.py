#!/usr/bin/env python3
"""Exercise real Art Mode storage/image handling and token/profile-scoped views.

Run with Python 3.11+ and Pillow. Home Assistant and aiohttp adapters are small
in-memory fixtures; photo processing, disk storage and endpoint code are real.
"""
from __future__ import annotations

import asyncio
from copy import deepcopy
import hashlib
import importlib
import io
import json
from pathlib import Path
import sys
import tempfile
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import patch
from uuid import uuid4

from PIL import Image

sys.dont_write_bytecode = True
PACKAGE = Path(__file__).resolve().parents[1] / "custom_components" / "couchmate"
PACKAGE_NAME = "_couchmate_art_test"


def module(name, **attributes):
    result = ModuleType(name)
    result.__dict__.update(attributes)
    sys.modules[name] = result
    return result


class Response:
    def __init__(self, *, body=None, text=None, status=200, headers=None, content_type=None):
        self.status = status
        self.headers = dict(headers or {})
        self.body = body if body is not None else (text or "").encode()
        if content_type:
            self.headers["Content-Type"] = content_type

    @property
    def text(self):
        return self.body.decode()


def json_response(data, **kwargs):
    return Response(text=json.dumps(data), content_type="application/json", **kwargs)


module("homeassistant", __path__=[])
module("homeassistant.core", HomeAssistant=object)
module("homeassistant.components", __path__=[])
module("homeassistant.components.http", HomeAssistantView=object)
module("homeassistant.components.persistent_notification")
module("homeassistant.helpers", __path__=[])
module("homeassistant.helpers.storage", Store=object)
for name in ("area_registry", "device_registry", "entity_registry"):
    module(f"homeassistant.helpers.{name}", async_get=lambda hass: None)
module("aiohttp", web=SimpleNamespace(Response=Response, json_response=json_response))
module(PACKAGE_NAME, __path__=[str(PACKAGE)])
gallery = importlib.import_module(f"{PACKAGE_NAME}.art_gallery")
api = importlib.import_module(f"{PACKAGE_NAME}.art_api")
configuration_api = importlib.import_module(f"{PACKAGE_NAME}.configuration_api")
const = importlib.import_module(f"{PACKAGE_NAME}.const")


def jpeg(size=(64, 32), *, orientation=None, color=(30, 160, 140)):
    image = Image.new("RGB", size, color)
    exif = Image.Exif()
    exif[270] = "PRIVATE-EXIF-DESCRIPTION"
    exif[315] = "PRIVATE-EXIF-AUTHOR"
    if orientation is not None:
        exif[274] = orientation
    out = io.BytesIO()
    image.save(out, format="JPEG", exif=exif)
    image.close()
    return out.getvalue()


class Pairing:
    def __init__(self):
        self.clients = {"writer-token": "phone", "reader-token": "tv", "other-token": "other"}
        self.capabilities = {"phone": {"backgrounds:write"}, "tv": set(), "other": {"backgrounds:write"}}

    async def async_validate_client_token(self, token):
        return self.clients.get(token)

    def client_has_capability(self, client, capability):
        return capability in self.capabilities.get(client, set())


class Configuration:
    def __init__(self):
        self.assignments = {"phone": "family", "tv": "family", "other": "guest"}

    def client_snapshot(self, client):
        return {"profile": {"id": self.assignments[client]}}


class Content:
    def __init__(self, data, *, before_read=None):
        self.data, self.before_read = data, before_read

    async def iter_chunked(self, chunk_size):
        if self.before_read:
            self.before_read()
        for offset in range(0, len(self.data), chunk_size):
            yield self.data[offset:offset + chunk_size]
            await asyncio.sleep(0)


class Request:
    def __init__(self, hass, data=b"", *, token="writer-token", content_type="image/jpeg", length=True, title="My Photo", before_read=None):
        self.app = {"hass": hass}
        self.headers = {"Content-Type": content_type}
        if token is not None:
            self.headers["Authorization"] = f"Bearer {token}"
        self.content_length = len(data) if length else None
        self.content = Content(data, before_read=before_read)
        self.query = {"title": title}


class ArtGalleryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.config = Configuration()
        self.pairing = Pairing()
        self.hass = SimpleNamespace(
            config=SimpleNamespace(path=lambda: self.directory.name),
            data={const.DOMAIN: {
                const.PAIRING_MANAGER: self.pairing,
                const.CONFIGURATION_MANAGER: self.config,
            }},
            async_add_executor_job=asyncio.to_thread,
        )
        self.manager = gallery.ArtGalleryManager(self.hass)
        self.hass.data[const.DOMAIN]["art_gallery_manager"] = self.manager
        self.picture = jpeg()
        self.item_id = str(uuid4())

    def request(self, data=b"", **kwargs):
        return Request(self.hass, data, **kwargs)

    def assert_private(self, response):
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertEqual(response.headers["Vary"], "Authorization")

    async def upload(self, *, item_id=None, data=None, **kwargs):
        return await api.V2ClientArtMutationView().put(self.request(self.picture if data is None else data, **kwargs), item_id or self.item_id)

    async def test_list_upload_fetch_delete_roundtrip_with_metadata_removed(self):
        response = await self.upload(title="\n  My room\t photo  ")
        self.assertEqual(response.status, 200)
        self.assert_private(response)
        document = json.loads(response.text)
        self.assertEqual(document["version"], 1)
        self.assertEqual(document["profile_id"], "family")
        item = document["items"][0]
        self.assertEqual(item["title"], "My room photo")
        self.assertEqual(item["image_url"], f"/api/couchmate/v2/client/art/{self.item_id}/{item['revision']}.jpg")
        fetched = await api.V2ClientArtImageView().get(self.request(token="reader-token"), self.item_id, item["revision"])
        self.assertEqual(fetched.status, 200)
        self.assert_private(fetched)
        self.assertEqual(hashlib.sha256(fetched.body).hexdigest(), item["revision"])
        self.assertNotIn(b"PRIVATE-EXIF", fetched.body)
        with Image.open(io.BytesIO(fetched.body)) as image:
            self.assertEqual(dict(image.getexif()), {})
            self.assertEqual(image.mode, "RGB")
            self.assertEqual(image.size, (64, 32))
        deleted = await api.V2ClientArtMutationView().delete(self.request(), self.item_id)
        self.assertEqual(json.loads(deleted.text)["items"], [])
        missing = await api.V2ClientArtImageView().get(self.request(), self.item_id, item["revision"])
        self.assertEqual(missing.status, 404)
        self.assert_private(missing)

    async def test_every_endpoint_requires_paired_token(self):
        for token in (None, "invalid", ""):
            request = self.request(self.picture, token=token)
            results = [
                await api.V2ClientArtView().get(request),
                await api.V2ClientArtMutationView().put(request, self.item_id),
                await api.V2ClientArtMutationView().delete(request, self.item_id),
                await api.V2ClientArtImageView().get(request, self.item_id, "0" * 64),
            ]
            for response in results:
                self.assertEqual(response.status, 401)
                self.assert_private(response)

    async def test_read_only_client_cannot_upload_or_remove(self):
        uploaded = json.loads((await self.upload()).text)
        self.assertEqual((await api.V2ClientArtView().get(self.request(token="reader-token"))).status, 200)
        for response in (
            await self.upload(token="reader-token"),
            await api.V2ClientArtMutationView().delete(self.request(token="reader-token"), self.item_id),
        ):
            self.assertEqual(response.status, 403)
            self.assert_private(response)
        self.assertEqual(await self.manager.async_list("family"), uploaded)

    async def test_profiles_cannot_list_fetch_mutate_or_delete_each_others_photos(self):
        mine = json.loads((await self.upload()).text)
        revision = mine["items"][0]["revision"]
        self.assertEqual(json.loads((await api.V2ClientArtView().get(self.request(token="other-token"))).text)["items"], [])
        other_get = await api.V2ClientArtImageView().get(self.request(token="other-token"), self.item_id, revision)
        other_delete = await api.V2ClientArtMutationView().delete(self.request(token="other-token"), self.item_id)
        self.assertEqual(other_get.status, 404)
        self.assertEqual(other_delete.status, 404)
        other_write = await self.upload(token="other-token", data=jpeg(color=(1, 2, 3)))
        self.assertEqual(other_write.status, 200)
        self.assertEqual(await self.manager.async_list("family"), mine)
        self.assertNotEqual(json.loads(other_write.text)["items"][0]["revision"], revision)

    async def test_profile_change_during_upload_rejects_old_ui_write_and_next_request_uses_new_profile(self):
        def reassign():
            self.config.assignments["phone"] = "new-profile"
        response = await self.upload(before_read=reassign)
        self.assertEqual(response.status, 404)
        self.assertEqual((await self.manager.async_list("family"))["items"], [])
        self.assertEqual((await self.manager.async_list("new-profile"))["items"], [])
        self.config.assignments["phone"] = "third-profile"
        result = await api.V2ClientArtView().get(self.request())
        self.assertEqual(json.loads(result.text)["profile_id"], "third-profile")
        self.assertEqual(json.loads(result.text)["items"], [])

    async def test_reassignment_while_file_is_loading_never_returns_old_profile_data(self):
        result = json.loads((await self.upload()).text)
        revision = result["items"][0]["revision"]
        original = self.manager.async_image
        async def change_profile(*args):
            data = await original(*args)
            self.config.assignments["phone"] = "guest"
            return data
        with patch.object(self.manager, "async_image", side_effect=change_profile):
            response = await api.V2ClientArtImageView().get(self.request(), self.item_id, revision)
        self.assertEqual(response.status, 404)
        self.assertNotEqual(response.body[:3], b"\xff\xd8\xff")

    async def test_token_revoked_during_upload_is_rejected(self):
        def revoke():
            self.pairing.clients.pop("writer-token")
        response = await self.upload(before_read=revoke)
        self.assertEqual(response.status, 401)
        self.assertEqual((await self.manager.async_list("family"))["items"], [])

    async def test_declared_and_chunked_upload_size_limits_and_type(self):
        for length in (True, False):
            response = await self.upload(data=b"x" * (gallery.MAX_UPLOAD_BYTES + 1), length=length)
            self.assertEqual(response.status, 413)
            self.assert_private(response)
        for content_type in ("image/png", "application/octet-stream", ""):
            self.assertEqual((await self.upload(content_type=content_type)).status, 415)
        self.assertEqual((await self.upload(data=b"not a jpeg")).status, 415)
        self.assertEqual((await self.upload(data=b"")).status, 415)

    async def test_rejects_bad_uuid_revision_and_title(self):
        for item_id in ("../manifest.json", "/etc/passwd", self.item_id.upper(), "not-uuid"):
            response = await self.upload(item_id=item_id)
            self.assertEqual(response.status, 404)
        self.assertEqual((await self.upload(title="a" * 121)).status, 400)
        for revision in ("..", "0" * 63, "A" * 64, "file:///etc/passwd"):
            response = await api.V2ClientArtImageView().get(self.request(), self.item_id, revision)
            self.assertEqual(response.status, 404)

    async def test_thirty_photo_limit_is_per_profile_and_replacement_keeps_order(self):
        photo_ids = [str(uuid4()) for _ in range(31)]
        for item_id in photo_ids[:30]:
            result = await self.upload(item_id=item_id)
            self.assertEqual(result.status, 200)
        self.assertEqual((await self.upload(item_id=photo_ids[30])).status, 409)
        self.assertEqual((await self.upload(item_id=photo_ids[30], token="other-token")).status, 200)
        replaced = await self.upload(item_id=photo_ids[0], title="Updated", data=jpeg(color=(120, 10, 12)))
        items = json.loads(replaced.text)["items"]
        self.assertEqual([item["id"] for item in items], photo_ids[:30])
        self.assertEqual(items[0]["title"], "Updated")

    async def test_atomic_manifest_failure_preserves_previous_photo(self):
        first = json.loads((await self.upload()).text)
        with patch.object(self.manager, "_save", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                await self.manager.async_store("family", self.item_id, "New", jpeg(color=(10, 10, 10)))
        self.assertEqual(await self.manager.async_list("family"), first)
        profile_directory = self.manager._directory("family")
        self.assertEqual(len(list(profile_directory.glob("*.jpg"))), 1)

    async def test_concurrent_uploads_respect_limit_without_lost_manifest_updates(self):
        with patch.object(gallery, "MAX_GALLERY_ITEMS", 2):
            results = await asyncio.gather(*(self.upload(item_id=str(uuid4())) for _ in range(3)))
            self.assertEqual(sorted(result.status for result in results), [200, 200, 409])
            self.assertEqual(len((await self.manager.async_list("family"))["items"]), 2)

    async def test_storage_survives_manager_restart_and_scopes_hashed_profile_paths(self):
        first = json.loads((await self.upload()).text)
        new_manager = gallery.ArtGalleryManager(self.hass)
        self.assertEqual(await new_manager.async_list("family"), first)
        directory = new_manager._directory("../../escaped-profile")
        self.assertEqual(directory.parent, new_manager._root)
        self.assertEqual(directory.name, hashlib.sha256(b"../../escaped-profile").hexdigest())
        self.assertEqual(len(list(Path(self.directory.name).rglob("*.jpg"))), 1)
        self.assertFalse(any(Path(self.directory.name).rglob("www")))

    async def test_symlink_storage_and_malformed_manifest_fail_closed(self):
        first = json.loads((await self.upload()).text)
        item = first["items"][0]
        directory = self.manager._directory("family")
        image_path = directory / f"{item['id']}-{item['revision']}.jpg"
        image_path.unlink()
        image_path.symlink_to("/etc/hosts")
        response = await api.V2ClientArtImageView().get(self.request(), self.item_id, item["revision"])
        self.assertEqual(response.status, 503)
        (directory / "manifest.json").write_text('{"version":1,"profile_id":"guest","items":[]}')
        response = await api.V2ClientArtView().get(self.request())
        self.assertEqual(response.status, 503)

    async def test_missing_and_oversized_stored_files_are_not_served(self):
        item = json.loads((await self.upload()).text)["items"][0]
        file = self.manager._directory("family") / f"{self.item_id}-{item['revision']}.jpg"
        with file.open("wb") as handle:
            handle.truncate(gallery.MAX_READ_BYTES + 1)
        response = await api.V2ClientArtImageView().get(self.request(), self.item_id, item["revision"])
        self.assertEqual(response.status, 413)
        file.unlink()
        response = await api.V2ClientArtImageView().get(self.request(), self.item_id, item["revision"])
        self.assertEqual(response.status, 404)

    async def test_routes_are_registered_additively_and_manager_remains_lazy(self):
        views = []
        self.hass.http = SimpleNamespace(register_view=views.append)
        del self.hass.data[const.DOMAIN]["art_gallery_manager"]
        await configuration_api.async_setup_configuration_api(self.hass)
        art_views = [view for view in views if "/art" in view.url]
        self.assertEqual({view.url for view in art_views}, {
            "/api/couchmate/v2/client/art", "/api/couchmate/v2/client/art/{item_id}",
            "/api/couchmate/v2/client/art/{item_id}/{revision}.jpg",
        })
        self.assertTrue(all(not view.requires_auth for view in art_views))
        self.assertNotIn("art_gallery_manager", self.hass.data[const.DOMAIN])
        self.assertEqual((await api.V2ClientArtView().get(self.request())).status, 200)
        self.assertIn("art_gallery_manager", self.hass.data[const.DOMAIN])

    async def test_explicit_integration_removal_clears_gallery_derivatives_only(self):
        await self.upload()
        sibling = self.manager._root.parent / "backgrounds"
        sibling.mkdir(parents=True, exist_ok=True)
        sentinel = sibling / "keep.txt"
        sentinel.write_text("unrelated image storage")
        await self.manager.async_remove_all()
        self.assertFalse(self.manager._root.exists())
        self.assertEqual(sentinel.read_text(), "unrelated image storage")
        await self.manager.async_remove_all()


class ArtImageTests(unittest.TestCase):
    def test_exif_orientation_is_applied_and_stripped(self):
        encoded, width, height = gallery.process_jpeg(jpeg((120, 60), orientation=6))
        self.assertEqual((width, height), (60, 120))
        with Image.open(io.BytesIO(encoded)) as image:
            self.assertEqual(image.size, (60, 120))
            self.assertEqual(dict(image.getexif()), {})

    def test_image_fits_inside_4k_preserving_full_aspect_ratio(self):
        encoded, width, height = gallery.process_jpeg(jpeg((5000, 2500)))
        self.assertEqual((width, height), (3840, 1920))
        self.assertLessEqual(len(encoded), gallery.MAX_READ_BYTES)
        encoded, width, height = gallery.process_jpeg(jpeg((2500, 5000)))
        self.assertEqual((width, height), (1080, 2160))

    def test_small_photos_are_not_upscaled(self):
        _, width, height = gallery.process_jpeg(jpeg((30, 20)))
        self.assertEqual((width, height), (30, 20))

    def test_pixel_limit_and_damaged_images_fail_safely(self):
        with patch.object(gallery, "MAX_SOURCE_PIXELS", 1):
            with self.assertRaises(gallery.ArtGalleryError) as error:
                gallery.process_jpeg(jpeg())
            self.assertEqual(error.exception.status, 413)
        for data in (b"\xff\xd8\xffbroken", jpeg()[:40]):
            with self.assertRaises(gallery.ArtGalleryError) as error:
                gallery.process_jpeg(data)
            self.assertEqual(error.exception.status, 415)


if __name__ == "__main__":
    unittest.main(verbosity=2)
