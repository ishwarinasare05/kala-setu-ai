import math
from decimal import Decimal, ROUND_HALF_UP
from io import BytesIO
from string import capwords

from PIL import Image, ImageEnhance, ImageOps, UnidentifiedImageError

try:
    from rembg import remove as rembg_remove
    HAS_REMBG = True
except ImportError:
    HAS_REMBG = False

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_IMAGE_PIXELS = 40_000_000
ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}
DEFAULT_CATEGORY = "Handicraft"


class InvalidImageError(ValueError):
    """Raised when uploaded bytes are not a safe, supported, decodable image."""


def _load_image(image_bytes: bytes) -> Image.Image:
    """Decodes and validates image bytes (format allowlist, pixel limit, truncation)."""
    if not image_bytes:
        raise InvalidImageError("The uploaded file is empty.")
    try:
        img = Image.open(BytesIO(image_bytes))
        if img.format not in ALLOWED_IMAGE_FORMATS:
            raise InvalidImageError("Unsupported image format. Please upload a JPEG, PNG or WEBP image.")
        if img.width * img.height > MAX_IMAGE_PIXELS:
            raise InvalidImageError("Image resolution is too large.")
        img.load()
        return img
    except InvalidImageError:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError, ValueError) as exc:
        raise InvalidImageError("The uploaded file is not a valid or readable image.") from exc


def enhance_product_image(image_bytes: bytes, remove_bg: bool = True) -> bytes:
    """
    Enhances lighting, contrast, and frames a handicraft photo on a clean 1080x1080 white canvas.
    Uses `rembg` for AI background removal when available, with a safe Pillow fallback.
    Raises InvalidImageError for empty, corrupt, oversized or unsupported images.
    """
    img = ImageOps.exif_transpose(_load_image(image_bytes))

    if remove_bg and HAS_REMBG:
        try:
            img = rembg_remove(img)
        except Exception:
            pass

    img = img.convert("RGBA")
    rgb = Image.new("RGB", img.size, (255, 255, 255))
    rgb.paste(img, mask=img.split()[3])

    # Downscale first so enhancement runs on at most 980px
    rgb.thumbnail((980, 980))

    # Slight brightness, contrast, and colour lift for a crisp studio feel
    rgb = ImageEnhance.Brightness(rgb).enhance(1.08)
    rgb = ImageEnhance.Contrast(rgb).enhance(1.15)
    rgb = ImageEnhance.Color(rgb).enhance(1.12)

    # Centre inside a 1080x1080 white square canvas
    canvas = Image.new("RGB", (1080, 1080), (255, 255, 255))
    offset = ((1080 - rgb.width) // 2, (1080 - rgb.height) // 2)
    canvas.paste(rgb, offset)

    out = BytesIO()
    canvas.save(out, format="JPEG", quality=92)
    return out.getvalue()


def _normalise_category(category: str) -> str:
    return capwords(category or "") or DEFAULT_CATEGORY


def generate_listing(raw_text: str, category: str) -> dict:
    """Converts raw artisan input (Hindi/Marathi/English) into a clean marketplace listing."""
    cleaned = " ".join((raw_text or "").split()).rstrip(".")
    if not cleaned:
        raise ValueError("raw_text must not be blank.")
    category = _normalise_category(category)

    title = f"Handcrafted {category} — Authentic Artisan Creation"
    description = (
        f"Authentic handmade {category.lower()} crafted by skilled Indian artisans. "
        f"Artisan note: {cleaned}. Perfect for gifting, home decor, or everyday traditional use. "
        f"Each piece carries unique handmade character and supports rural livelihoods."
    )
    tags = [
        f"handmade {category.lower()}",
        "indian handicrafts",
        "artisan made",
        "vocal for local",
        "eco friendly gift",
    ]
    return {
        "title": title,
        "description": description,
        "seo_tags": tags,
        "category": category,
    }


def _round_half_up(value: Decimal, places: str = "1") -> Decimal:
    return value.quantize(Decimal(places), rounding=ROUND_HALF_UP)


def calculate_fair_price(
    material_cost: float,
    hours_spent: float,
    hourly_wage: float,
    category: str,
) -> dict:
    """Computes a transparent fair price range in INR (half-up rounding)."""
    for name, value in (
        ("material_cost", material_cost),
        ("hours_spent", hours_spent),
        ("hourly_wage", hourly_wage),
    ):
        if not math.isfinite(value) or value <= 0:
            raise ValueError(f"{name} must be a finite number greater than 0.")

    material = Decimal(str(material_cost))
    labour = Decimal(str(hours_spent)) * Decimal(str(hourly_wage))
    base_cost = material + labour

    return {
        "category": _normalise_category(category),
        "material_cost_inr": float(_round_half_up(material, "0.01")),
        "labour_cost_inr": float(_round_half_up(labour, "0.01")),
        "base_cost_inr": float(_round_half_up(base_cost, "0.01")),
        "min_price_inr": int(_round_half_up(base_cost * Decimal("1.15"))),          # Cost + basic 15% margin
        "recommended_price_inr": int(_round_half_up(base_cost * Decimal("1.35"))),  # Sustainable artisan + packaging margin
        "premium_price_inr": int(_round_half_up(base_cost * Decimal("1.65"))),      # Export / curated marketplace pricing
    }
