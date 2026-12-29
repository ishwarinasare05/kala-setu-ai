# Kala Setu AI — Validation, Edge Cases and Tests Plan

## Overview

Harden `/enhance-image`, fix edge cases in `calculate_fair_price` and `generate_listing`, and extend `tests/test_services.py`. Changes are kept minimal. No new features, and no changes to the response shapes of the existing endpoints.

Current state (from reading the code):
- `backend/main.py` `enhance_image` only checks `file.content_type.startswith("image/")`. That header is client-supplied. It accepts `image/svg+xml` and `image/gif`. It does `await file.read()` with no size cap. Any decode failure inside `enhance_product_image` becomes an unhandled 500.
- `backend/services.py` `enhance_product_image` calls `.convert("RGBA")` **before** `ImageOps.exif_transpose`. The conversion drops the EXIF data, so phone-photo rotation is likely never applied. Enhancement also runs on the full-resolution image before `thumbnail`. `rembg_remove` is CPU-heavy and runs inside an `async def` handler, which blocks the event loop.
- `PriceRequest` and `ListingRequest` have lower bounds only (`gt=0`, `min_length=5`). They have no upper bounds, and `category` is unconstrained.
- `tests/test_services.py` already has 4 happy-path tests (image dimensions, rembg fallback, listing structure, price math).

## Confirmed decisions
- Use the default limits below (10 MB, JPEG/PNG/WEBP, 40 MP).
- Price rounding: switch to `Decimal` with ROUND_HALF_UP.
- Add `tests/test_main.py` (TestClient) and add `httpx` to `backend/requirements.txt`.

## Limits

| Setting | Default |
|---|---|
| Max upload size | 10 MB |
| Allowed formats (verified by decoding, not by header) | JPEG, PNG, WEBP |
| Max pixels | 40 MP (rejects decompression bombs) |
| Price field upper bound | e.g. `le=1_000_000` for cost, `le=1000` for hours, `le=100_000` for wage |
| `raw_text` max length | 2000 |
| `category` length | 2–50, stripped |

## Sub-Tasks

### 1. Image validation in `/enhance-image`
**Intent:** Reject bad, oversized or unsupported uploads with clear 4xx errors instead of 500s or memory exhaustion.

**Expected Outcomes**
- Empty file returns 400.
- File over the size limit returns 413. The read is bounded, so memory stays capped.
- Unsupported or non-image content returns 415 or 400. This includes SVG, GIF, and a text file labelled `image/jpeg`.
- Corrupt or truncated images return 400.
- Images over the pixel limit return 400 or 413.
- Valid JPEG, PNG and WEBP still return a 1080x1080 JPEG.

**Todo List**
1. In `services.py`, add `InvalidImageError(ValueError)` and constants for the size limit, allowed formats and max pixels.
2. Add a small validator in `services.py`. It opens the bytes with Pillow, calls `verify()`, checks `format` against the allowlist, checks pixel count, and converts `DecompressionBombError` and `UnidentifiedImageError` into `InvalidImageError`. Call it at the top of `enhance_product_image`, so direct callers and tests are protected too.
3. In `main.py`, read with a bound (`await file.read(MAX + 1)`) and return 413 if exceeded. Return 400 on empty content.
4. Catch `InvalidImageError` in the handler and raise `HTTPException(400)` with a friendly message. Keep the existing content-type pre-check as a cheap first gate.
5. Change the handler so `enhance_product_image` does not block the event loop. Use `def`, or `run_in_threadpool`.
6. Fix the EXIF order. Open the image, apply `exif_transpose`, then `convert("RGBA")`.
7. Call `thumbnail` before the brightness, contrast and colour enhancement, so large images are cheaper to process.

**Relevant Context:** [`backend/main.py`](backend/main.py:44), [`backend/services.py`](backend/services.py:11)

**Status:** [x] done

### 2. Edge cases in `calculate_fair_price`
**Intent:** Make the function safe when called directly and when the API receives extreme values.

**Edge cases identified**
- The service has no guards of its own. Zero, negative and NaN inputs pass straight through. Only Pydantic protects the API path.
- `inf` is accepted by `gt=0` and then `round(inf)` raises `OverflowError`, which becomes a 500. There are no upper bounds.
- `round()` uses banker's rounding on floats. For example `650 * 1.15` is `747.4999…`, which gives 747 where a human expects 748. Decide whether to switch to `Decimal` with ROUND_HALF_UP.
- `category.title()` mangles apostrophes (`"kashmiri's"` becomes `"Kashmiri'S"`). An empty or whitespace category gives an empty string.
- `material_cost_inr` and `labour_cost_inr` are rounded to 2 decimals, but the three price tiers are rounded to integers. This is fine, but tests should pin it.

**Expected Outcomes**
- The service raises `ValueError` for non-finite or non-positive inputs.
- `PriceRequest` has upper bounds, so `inf` and huge values return 422.
- Rounding behaviour is deterministic and documented in a test.
- Category is stripped, with a fallback to `"Handicraft"` when empty.

**Todo List**
1. Add `math.isfinite` and positivity checks at the top of `calculate_fair_price`.
2. Add `le=` bounds to `PriceRequest` fields, and `min_length`/`max_length` plus strip on `category`.
3. Make a rounding decision (ask user) and apply it.
4. Normalise category with strip and a default.

**Relevant Context:** [`backend/services.py`](backend/services.py:70), [`backend/main.py`](backend/main.py:32)

**Status:** [x] done

### 3. Edge cases in `generate_listing`
**Intent:** Avoid malformed listings from blank or odd input.

**Edge cases identified**
- `raw_text` of `"     "` passes `min_length=5` but becomes empty after `strip()`, giving `"Artisan note: ."`.
- A trailing period in `raw_text` produces `".."` in the description.
- There is no maximum length on `raw_text` or `category`.
- A blank category gives `"Handcrafted  — …"` and the tag `"handmade "`.
- `.title()` mangles apostrophes and some non-Latin text. `raw_text` may be Hindi or Marathi and is only embedded verbatim, so that is safe. Only `category.title()` is affected.
- Embedded newlines or tabs pass straight into the description.

**Expected Outcomes**
- Blank input is rejected with 422 at the API (a validator on `ListingRequest`), and with `ValueError` in the service.
- Description has no doubled punctuation.
- Whitespace is collapsed. Category is stripped, defaulted and length-limited.

**Todo List**
1. Add a `field_validator` on `ListingRequest` that strips and rejects blank `raw_text`, and adds `max_length`.
2. In `generate_listing`, normalise whitespace, strip the trailing period before formatting, and fall back to the default category when blank.
3. Raise `ValueError` for blank `raw_text` at the service level.

**Relevant Context:** [`backend/services.py`](backend/services.py:46), [`backend/main.py`](backend/main.py:27)

**Status:** [x] done

### 4. Unit tests in `tests/test_services.py`
**Intent:** Cover the new behaviour with small, readable tests. Keep the 4 existing tests.

**Expected Outcomes:** `pytest` passes with no `rembg` installed, and with it. No test depends on network or model downloads.

**Todo List**
1. Add helpers next to `_make_sample_jpeg`, such as `_make_image_bytes(fmt, size, mode)`.
2. Image tests, using `remove_bg=False` to avoid rembg:
   - PNG with alpha is flattened onto white (corner pixel is near white, and the output is RGB).
   - WEBP input works.
   - Tall and wide images are letterboxed to 1080x1080, and the content is no larger than 980.
   - A small image is not upscaled beyond its original size.
   - EXIF orientation 6 is applied (a landscape input with the tag becomes portrait content).
   - Raises `InvalidImageError` for: empty bytes, random bytes, truncated JPEG, GIF, over-pixel-limit image (lower the limit via monkeypatch).
3. `generate_listing` tests (use `pytest.mark.parametrize`):
   - Whitespace-only text raises `ValueError`.
   - Trailing period gives no `..`.
   - Blank category falls back to Handicraft.
   - Mixed-case category normalises.
   - Devanagari text is preserved verbatim.
   - Tags are always 5 and lowercase.
4. `calculate_fair_price` tests:
   - Tiers are ordered `min < recommended < premium`.
   - Fractional inputs are rounded to 2 decimals.
   - Rounding case such as `650 * 1.15`, pinned to the chosen rule.
   - Parametrized invalid inputs (0, negative, `nan`, `inf`) raise `ValueError`.
   - Category normalisation.
5. Optional, separate file `tests/test_main.py` using `fastapi.testclient.TestClient` for 400, 413 and 422 responses. This needs `httpx` added to `backend/requirements.txt`. It is not in `tests/test_services.py`, so confirm with the user.

**Relevant Context:** [`tests/test_services.py`](tests/test_services.py), [`backend/requirements.txt`](backend/requirements.txt)

**Status:** [x] done

## Suggested order
1 → 2 → 3 → 4. Tests for each sub-task can be added as that sub-task lands.
