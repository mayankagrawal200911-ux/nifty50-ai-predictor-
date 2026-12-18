# NIFTY 50 AI Predictor — educational prototype

## What is included
- Existing dashboard rebuilt to call a FastAPI backend.
- Public-data adapter using `yfinance` for `^NSEI` one-minute candles when available.
- EMA, RSI, MACD, VWAP (only if volume is supplied), ATR.
- Experimental short-horizon linear-trend estimates and a basic error tracker.
- Refresh loop and visible data-source/availability warnings.

## Important data limitation
This starter uses Yahoo Finance public data through `yfinance`. It is **not a guaranteed real-time NSE feed**, may be delayed, rate-limited, incomplete, or unavailable, and must not be represented as exchange-live data. For true licensed real-time data, the data owner/account holder must obtain the relevant exchange/vendor permissions and integrate that vendor's documented API. NSE's data business offers real-time feeds; vendor and broker WebSocket APIs also require their own authentication. Do not put passwords, access tokens, or API secrets in HTML or share them in chat.

This app does not place orders. Forecasts are a simple experimental baseline, not a trained AI model, not calibrated probabilities, and not financial advice. Do not use it to make trading decisions.

## Run locally
1. Install Python 3.10 or newer.
2. Extract this ZIP.
3. Open a terminal in the extracted `nifty50_ai_predictor` folder.
4. Create and activate a virtual environment (recommended).
5. Install packages:
   `pip install -r requirements.txt`
6. Start:
   `uvicorn main:app --host 127.0.0.1 --port 8000`
7. Open `http://127.0.0.1:8000` in your browser.

Keep the terminal open while using the dashboard. The first data request may take some time. If data is unavailable, the dashboard reports it rather than inventing prices.

## API routes
- `GET /api/status`
- `GET /api/forecast`
- `GET /api/indicators`
- `GET /api/accuracy`

## Next step for a properly licensed real-time feed
The market-data adapter in `main.py` is isolated in `fetch_public_data()`. Replace it only with a provider feed for which the account holder has valid authorization and display rights. Provider-specific integration cannot be activated until that provider, permitted use, and credentials are configured locally by the account holder. Never send credentials to ChatGPT.
