"""Check the page on a host without a full list of media types."""

import asyncio
import gzip
import sys
from pathlib import Path

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

sys.path.insert(0, str(Path(__file__).parents[1]))
from app import HEADERS, headers


def test_static_types_and_response_headers(tmp_path):
    async def minimal_host(request, response):
        if isinstance(response, web.FileResponse) and request.path != "/page.css":
            response.content_type = "application/octet-stream"

    async def go():
        app = web.Application()
        app.on_response_prepare.extend([minimal_host, headers])
        app.router.add_static("/", tmp_path)
        types = {
            "case.webp": "image/webp",
            "face.woff2": "font/woff2",
            "page.css": "text/css",
            "unknown.bin": "application/octet-stream",
        }
        async with TestClient(TestServer(app)) as client:
            for path, kind in types.items():
                data = path.encode()
                (tmp_path / path).write_bytes(data)
                (tmp_path / f"{path}.gz").write_bytes(gzip.compress(data))
                for encoding in ("identity", "gzip"):
                    async with client.get(
                        "/" + path, headers={"Accept-Encoding": encoding}
                    ) as r:
                        assert r.status == 200
                        assert r.content_type == kind
                        assert r.headers.get("Content-Encoding", "identity") == encoding
                        assert await r.read() == data
                        assert all(r.headers[k] == v for k, v in HEADERS.items())

            part = {"Range": "bytes=0-1", "Accept-Encoding": "identity"}
            async with client.get("/case.webp", headers=part) as r:
                assert r.status == 206 and r.content_type == "image/webp"
                assert await r.read() == b"ca"
            async with client.get("/missing.webp") as r:
                assert r.status == 404 and r.content_type != "image/webp"

    asyncio.run(go())
