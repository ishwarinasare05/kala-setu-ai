import os
from io import BytesIO

import pytest
from PIL import Image

from backend import services
from backend.services import (
    InvalidImageError,
    enhance_product_image,
    generate_listing,
    calculate_fair_price,
)


def _make_sample_jpeg(size=(400, 300), color=(180, 90, 40)) -> bytes:
    img = Image.new("RGB", size, color)
    buf = BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


def _make_image_bytes(fmt="PNG", size=(200, 200), mode="RGB", color=(180, 90, 40), **save_kwargs) -> bytes:
    img = Image.new(mode, size, color)
    buf = BytesIO()
    img.save(buf, format=fmt, **save_kwargs)
    return buf.getvalue()


def _output(raw: bytes) -> Image.Image:
    return Image.open(BytesIO(enhance_product_image(raw, remove_bg=False)))


def _is_white(pixel) -> bool:
    return min(pixel) >= 250


# ---------- enhance_product_image ----------

def test_enhance_product_image_output_dimensions():
    raw_bytes = _make_sample_jpeg()
    output_bytes = enhance_product_image(raw_bytes, remove_bg=False)
    result = Image.open(BytesIO(output_bytes))
    assert result.size == (1080, 1080)
    assert result.format == "JPEG"
    assert result.mode == "RGB"


def test_enhance_product_image_with_fallback():
    raw_bytes = _make_sample_jpeg(size=(600, 600))
    output_bytes = enhance_product_image(raw_bytes, remove_bg=True)
    result = Image.open(BytesIO(output_bytes))
    assert result.size == (1080, 1080)


@pytest.mark.parametrize("fmt", ["JPEG", "PNG", "WEBP"])
def test_enhance_accepts_allowed_formats(fmt):
    result = _output(_make_image_bytes(fmt=fmt))
    assert result.size == (1080, 1080)


def test_enhance_flattens_transparent_png_onto_white():
    raw = _make_image_bytes("PNG", mode="RGBA", color=(0, 0, 0, 0))
    result = _output(raw)
    assert result.mode == "RGB"
    assert _is_white(result.getpixel((540, 540)))


@pytest.mark.parametrize("size", [(3000, 1000), (1000, 3000)])
def test_enhance_letterboxes_wide_and_tall_images(size):
    result = _output(_make_image_bytes("JPEG", size=size))
    assert result.size == (1080, 1080)
    # 50px white margin all around the 980px bounding box
    assert _is_white(result.getpixel((5, 5)))
    assert _is_white(result.getpixel((1074, 1074)))


def test_enhance_does_not_upscale_small_images():
    result = _output(_make_image_bytes("PNG", size=(100, 100)))
    assert not _is_white(result.getpixel((540, 540)))  # image content (centre)
    assert _is_white(result.getpixel((480, 540)))      # outside the 100px square


def test_enhance_applies_exif_orientation():
    img = Image.new("RGB", (400, 200), (0, 0, 0))
    exif = img.getexif()
    exif[0x0112] = 6  # rotate 90deg: landscape becomes portrait
    buf = BytesIO()
    img.save(buf, format="JPEG", exif=exif)

    result = _output(buf.getvalue())
    assert not _is_white(result.getpixel((540, 360)))  # inside portrait content
    assert _is_white(result.getpixel((360, 540)))      # would be content if landscape


@pytest.mark.parametrize(
    "bad_bytes",
    [
        b"",
        b"definitely not an image",
        _make_image_bytes("GIF", mode="P", color=1),
        _make_image_bytes("BMP"),
    ],
    ids=["empty", "garbage", "gif", "bmp"],
)
def test_enhance_rejects_invalid_or_unsupported_input(bad_bytes):
    with pytest.raises(InvalidImageError):
        enhance_product_image(bad_bytes, remove_bg=False)


def test_enhance_rejects_truncated_image():
    noise = Image.frombytes("RGB", (200, 200), os.urandom(200 * 200 * 3))
    buf = BytesIO()
    noise.save(buf, format="PNG")
    data = buf.getvalue()
    with pytest.raises(InvalidImageError):
        enhance_product_image(data[: len(data) // 2], remove_bg=False)


def test_enhance_rejects_image_over_pixel_limit(monkeypatch):
    monkeypatch.setattr(services, "MAX_IMAGE_PIXELS", 100)
    with pytest.raises(InvalidImageError):
        enhance_product_image(_make_image_bytes("PNG", size=(20, 20)), remove_bg=False)


# ---------- generate_listing ----------

def test_generate_listing_structure():
    data = generate_listing("Haath se banayi mitti ki diyas", "pottery")
    assert data["category"] == "Pottery"
    assert "Pottery" in data["title"]
    assert "Haath se banayi mitti ki diyas" in data["description"]
    assert len(data["seo_tags"]) == 5
    assert "handmade pottery" in data["seo_tags"]


@pytest.mark.parametrize("blank", ["", "     ", "\n\t ", "..."])
def test_generate_listing_rejects_blank_text(blank):
    with pytest.raises(ValueError):
        generate_listing(blank, "pottery")


def test_generate_listing_avoids_double_period():
    data = generate_listing("Hand painted diyas.", "pottery")
    assert ".." not in data["description"]
    assert "Artisan note: Hand painted diyas." in data["description"]


def test_generate_listing_collapses_whitespace():
    data = generate_listing("  hand   painted\n diyas  ", "pottery")
    assert "Artisan note: hand painted diyas." in data["description"]


@pytest.mark.parametrize("blank_category", ["", "   "])
def test_generate_listing_blank_category_falls_back(blank_category):
    data = generate_listing("Hand painted diyas", blank_category)
    assert data["category"] == "Handicraft"
    assert "handmade handicraft" in data["seo_tags"]
    assert "  " not in data["title"]


@pytest.mark.parametrize(
    "category, expected",
    [("POTTERY", "Pottery"), ("  blue pottery ", "Blue Pottery"), ("kashmiri's shawl", "Kashmiri's Shawl")],
)
def test_generate_listing_normalises_category(category, expected):
    assert generate_listing("Hand painted diyas", category)["category"] == expected


def test_generate_listing_preserves_devanagari_text():
    text = "हाथ से बनी मिट्टी की दीया"
    assert text in generate_listing(text, "pottery")["description"]


def test_generate_listing_tags_are_lowercase_and_five():
    tags = generate_listing("Hand painted diyas", "Blue POTTERY")["seo_tags"]
    assert len(tags) == 5
    assert all(t == t.lower() for t in tags)


# ---------- calculate_fair_price ----------

def test_calculate_fair_price_math():
    data = calculate_fair_price(
        material_cost=250,
        hours_spent=4,
        hourly_wage=100,
        category="handloom",
    )
    assert data["category"] == "Handloom"
    assert data["material_cost_inr"] == 250
    assert data["labour_cost_inr"] == 400
    assert data["base_cost_inr"] == 650
    # 650 * 1.15 = 747.5, 650 * 1.35 = 877.5, 650 * 1.65 = 1072.5 -> half-up
    assert data["min_price_inr"] == 748
    assert data["recommended_price_inr"] == 878
    assert data["premium_price_inr"] == 1073


def test_calculate_fair_price_tiers_are_ordered():
    data = calculate_fair_price(120, 2.5, 80, "pottery")
    assert data["base_cost_inr"] <= data["min_price_inr"] < data["recommended_price_inr"] < data["premium_price_inr"]


def test_calculate_fair_price_rounds_money_to_two_decimals():
    data = calculate_fair_price(99.999, 1, 100.005, "pottery")
    assert data["material_cost_inr"] == 100.0
    assert data["labour_cost_inr"] == 100.01


def test_calculate_fair_price_normalises_category():
    assert calculate_fair_price(100, 1, 100, "")["category"] == "Handicraft"
    assert calculate_fair_price(100, 1, 100, "kashmiri's shawl")["category"] == "Kashmiri's Shawl"


@pytest.mark.parametrize("bad", [0, -1, float("nan"), float("inf"), float("-inf")])
@pytest.mark.parametrize("field", ["material_cost", "hours_spent", "hourly_wage"])
def test_calculate_fair_price_rejects_invalid_numbers(field, bad):
    args = {"material_cost": 100, "hours_spent": 2, "hourly_wage": 100}
    args[field] = bad
    with pytest.raises(ValueError):
        calculate_fair_price(category="pottery", **args)
