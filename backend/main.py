from fastapi import FastAPI, File, UploadFile, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import BaseModel, Field, field_validator

from backend.services import (
    DEFAULT_CATEGORY,
    MAX_UPLOAD_BYTES,
    InvalidImageError,
    enhance_product_image,
    generate_listing,
    calculate_fair_price,
)

app = FastAPI(
    title="Kala Setu AI — Market Linkage API",
    description="Open-source AI toolkit helping Indian artisans create studio photos, marketplace listings, and fair pricing.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _clean_category(value: str) -> str:
    return value.strip() or DEFAULT_CATEGORY


class ListingRequest(BaseModel):
    raw_text: str = Field(..., min_length=5, max_length=2000, description="Artisan description in any language")
    category: str = Field(default=DEFAULT_CATEGORY, max_length=50)

    @field_validator("raw_text")
    @classmethod
    def raw_text_not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("raw_text must not be blank")
        return v

    @field_validator("category")
    @classmethod
    def category_default(cls, v: str) -> str:
        return _clean_category(v)


class PriceRequest(BaseModel):
    material_cost: float = Field(..., gt=0, le=1_000_000)
    hours_spent: float = Field(..., gt=0, le=1000)
    hourly_wage: float = Field(default=100, gt=0, le=100_000)
    category: str = Field(default=DEFAULT_CATEGORY, max_length=50)

    @field_validator("category")
    @classmethod
    def category_default(cls, v: str) -> str:
        return _clean_category(v)


@app.get("/")
def health_check():
    return {"status": "ok", "app": "Kala Setu AI"}


@app.post("/enhance-image")
def enhance_image(file: UploadFile = File(...)):
    # Plain `def` so FastAPI runs this CPU-heavy work in a threadpool, not on the event loop.
    if not file.content_type or not file.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="Please upload a valid image file.")
    content = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"Image is too large. Maximum size is {MAX_UPLOAD_BYTES // (1024 * 1024)} MB.",
        )
    try:
        enhanced = enhance_product_image(content)
    except InvalidImageError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return Response(content=enhanced, media_type="image/jpeg")


@app.post("/generate-listing")
def create_listing(payload: ListingRequest):
    return generate_listing(payload.raw_text, payload.category)


@app.post("/suggest-price")
def suggest_price(payload: PriceRequest):
    return calculate_fair_price(
        payload.material_cost,
        payload.hours_spent,
        payload.hourly_wage,
        payload.category,
    )