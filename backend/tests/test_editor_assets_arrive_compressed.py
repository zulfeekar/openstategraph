"""The editor's bundle is sent compressed, and a live stream is not.

A compressor holds bytes back, so one in front of a Server-Sent Event stream
delays the frames a person is watching for.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from openstategraph.api.editor_assets import mount_editor
from openstategraph.api.embed import mount_openstategraph
from openstategraph.api.main import create_app

BUNDLE = "console.log('a line the bundle repeats');\n" * 500
ASSET = "/assets/index-WfQkFQo-.js"


@pytest.fixture()
def editor_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<!doctype html><html><head></head><body></body></html>")
    (dist / ASSET.lstrip("/")).write_text(BUNDLE)
    monkeypatch.setenv("OPENSTATEGRAPH_SERVE_STATIC", "1")
    monkeypatch.setenv("OPENSTATEGRAPH_STATIC_DIR", str(dist))
    return tmp_path / "workflows"


@pytest.fixture()
def client(editor_env: Path) -> TestClient:
    app = create_app(workflows_root=editor_env)
    mount_editor(app)
    return TestClient(app)


def test_an_asset_arrives_compressed_and_intact(client: TestClient) -> None:
    response = client.get(ASSET, headers={"accept-encoding": "gzip"})

    assert response.headers["content-encoding"] == "gzip"
    assert response.num_bytes_downloaded < len(BUNDLE) / 5
    assert "accept-encoding" in response.headers["vary"].lower()
    assert response.text == BUNDLE


def test_a_client_that_cannot_decompress_gets_the_plain_file(client: TestClient) -> None:
    response = client.get(ASSET, headers={"accept-encoding": "identity"})

    assert "content-encoding" not in response.headers
    assert response.text == BUNDLE


def test_a_ranged_request_is_left_uncompressed(client: TestClient) -> None:
    # Older Starlette releases gzip a 206 and keep the plain file's byte range.
    response = client.get(ASSET, headers={"accept-encoding": "gzip", "range": "bytes=0-9999"})

    assert response.status_code == 206
    assert "content-encoding" not in response.headers
    assert response.text == BUNDLE[:10000]


def test_an_embedded_editor_gets_the_same_treatment(editor_env: Path) -> None:
    host = FastAPI()
    mount_openstategraph(host, "/osg", workflows_root=editor_env)

    response = TestClient(host).get(f"/osg{ASSET}", headers={"accept-encoding": "gzip"})

    assert response.headers["content-encoding"] == "gzip"
    assert response.text == BUNDLE


def test_a_run_stream_is_never_compressed(client: TestClient) -> None:
    question = "hello " * 500
    document = {
        "version": 1,
        "name": "echo",
        "nodes": [
            {"id": "in", "type": "input.text", "data": {}, "position": {"x": 0, "y": 0}},
            {"id": "out", "type": "output.formatted", "data": {}, "position": {"x": 0, "y": 0}},
        ],
        "edges": [
            {
                "source": {"nodeId": "in", "portId": "text"},
                "target": {"nodeId": "out", "portId": "result"},
            }
        ],
    }

    response = client.post(
        "/api/runs/stream",
        json={"workflow": document, "question": question},
        headers={"accept-encoding": "gzip"},
    )

    assert response.headers["content-type"].startswith("text/event-stream")
    assert "content-encoding" not in response.headers
    assert "event: done" in response.text
