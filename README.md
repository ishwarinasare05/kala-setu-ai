# Kala Setu AI — Artisan Market Linkage Toolkit

> Built individually for the **Open Source Challenge at .NET Conf Amravati 2027** (co-hosted with DevConf Amravati 2027).

Kala Setu AI is a lightweight, zero-cost, open-source web toolkit that helps Indian artisans prepare online marketplace listings faster. It combines studio-style product photo enhancement, multilingual voice-to-catalog generation, and a transparent fair price estimator in INR.

## Live Demo
## Live Demo
- **Web App (Frontend):** https://ishwarinasare05.github.io/kala-setu-ai/frontend/
- **API Docs (Backend):** https://kala-setu-ai.onrender.com/docs

*(Note: Free-tier backend instances typically take ~30 seconds to wake up on the first request.)*


## Features
1. **Studio Photo Enhancer (`/enhance-image`)**
   - Optional AI background removal using `rembg` with an automatic Pillow fallback.
   - Enhances brightness, contrast, and framing into a clean 1080×1080 white-canvas JPEG.
   - Side-by-side **Before / After** preview and one-click download.
2. **Voice-to-Catalog Listing (`/generate-listing`)**
   - Browser-based **Web Speech API** supporting **Hindi (`hi-IN`)**, **Marathi (`mr-IN`)**, and **English (`en-IN`)**.
   - Converts spoken or typed descriptions into a structured marketplace title, description, and SEO tags.
   - One-click **Copy Listing** button.
3. **Fair Price Estimator (`/suggest-price`)**
   - Computes transparent **Minimum**, **Recommended**, and **Premium** selling prices in INR based on material cost, hours spent, and hourly wage.

## Tech Stack
- **Backend:** Python 3.13, FastAPI, Uvicorn, Pillow, optional `rembg`
- **Frontend:** Vanilla HTML, CSS, JavaScript, Web Speech API
- **Testing:** `pytest`
- **License:** MIT

## Project Structure
```text
kala-setu-ai/
├── backend/
│   ├── main.py              # FastAPI routes and CORS middleware
│   ├── services.py          # Image enhancement, listing, and pricing logic
│   └── requirements.txt     # Python dependencies
├── frontend/
│   └── index.html           # Single-page responsive UI
├── tests/
│   └── test_services.py     # Unit tests for core services
├── docs/
│   └── ibm-bob-proof/       # Screenshots showing IBM Bob usage
├── LICENSE                  # MIT License
└── README.md

### IBM Bob Proof & Screenshots
All proof screenshots are stored in [`docs/ibm-bob-proof/`](docs/ibm-bob-proof/):
- `01-plan-mode-review.png` — Plan Mode audit catching EXIF, validation, and rounding bugs
- `02-plan-decisions-locked.png` — Confirmed hardening decisions and test scope
- `03-agent-mode-implementation.png` — Agent Mode implementing all 4 sub-tasks with 68 passing `pytest` tests