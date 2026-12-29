from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from backend import main

client = TestClient(main.app)


def _image_bytes(fmt="JPEG", size=(200, 200)) -> bytes:
    buf = BytesIO()
    Image.new("RGB", size, (180, 90, 40)).save(buf, format=fmt)
    return buf.getvalue()


def _post_image(data: bytes, content_type="image/jpeg", name="photo.jpg"):
    return client.post("/enhance-image", files={"file": (name, data, content_type)})


def test_health_check():
    assert client.get("/").json()["status"] == "ok"


# ---------- /enhance-image ----------

def test_enhance_image_success():
    response = _post_image(_image_bytes())
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/jpeg"
    assert Image.open(BytesIO(response.content)).size == (1080, 1080)


def test_enhance_image_rejects_non_image_content_type():
    assert _post_image(b"hello", "text/plain", "a.txt").status_code == 400


@pytest.mark.parametrize(
    "data, content_type",
    [
        (b"", "image/jpeg"),
        (b"not really a jpeg", "image/jpeg"),
        (_image_bytes("GIF"), "image/gif"),
        (b"<svg xmlns='http://www.w3.org/2000/svg'/>", "image/svg+xml"),
    ],
    ids=["empty", "spoofed-header", "gif", "svg"],
)
def test_enhance_image_rejects_bad_images(data, content_type):
    assert _post_image(data, content_type).status_code == 400


def test_enhance_image_rejects_oversized_upload(monkeypatch):
    monkeypatch.setattr(main, "MAX_UPLOAD_BYTES", 100)
    assert _post_image(_image_bytes()).status_code == 413


# ---------- /generate-listing ----------

def test_generate_listing_success_and_default_category():
    response = client.post("/generate-listing", json={"raw_text": "Hand painted diyas", "category": "  "})
    assert response.status_code == 200
    assert response.json()["category"] == "Handicraft"


@pytest.mark.parametrize(
    "payload",
    [
        {"raw_text": "     "},
        {"raw_text": "abc"},
        {"raw_text": "x" * 2001},
        {"raw_text": "Hand painted diyas", "category": "c" * 51},
    ],
    ids=["blank", "too-short", "too-long", "category-too-long"],
)
def test_generate_listing_validation_errors(payload):
    assert client.post("/generate-listing", json=payload).status_code == 422


# ---------- /suggest-price ----------

def test_suggest_price_success():
    response = client.post("/suggest-price", json={"material_cost": 250, "hours_spent": 4})
    assert response.status_code == 200
    body = response.json()
    assert body["base_cost_inr"] == 650
    assert body["min_price_inr"] == 748


@pytest.mark.parametrize(
    "payload",
    [
        {"material_cost": 0, "hours_spent": 1},
        {"material_cost": -5, "hours_spent": 1},
        {"material_cost": 1e30, "hours_spent": 1},
        {"material_cost": 100, "hours_spent": 1001},
        {"material_cost": 100, "hours_spent": 1, "hourly_wage": 100_001},
    ],
)
def test_suggest_price_validation_errors(payload):
    assert client.post("/suggest-price", json=payload).status_code == 422
