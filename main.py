from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pathlib import Path
from datetime import datetime, timezone
import threading, time, math
import numpy as np
import pandas as pd

try:
    import yfinance as yf
except Exception:
    yf = None

BASE = Path(__file__).resolve().parent
app = FastAPI(title="NIFTY 50 Educational Predictor")
lock = threading.Lock()
state = {"history": [], "updated_at": None, "feed_timestamp": None,
         "connected": False, "data_mode": "public best-effort",
         "market_state": "unknown", "message": "Waiting for public market data",
         "last_price": None, "candles": None}
forecasts = []
errors = {"1m": [], "2m": [], "5m": []}

def fetch_public_data():
    if yf is None:
        raise RuntimeError("yfinance is not installed")
    # Yahoo Finance public endpoint via yfinance; not an exchange-authorized real-time feed.
    df = yf.download("^NSEI", period="1d", interval="1m", progress=False,
                     auto_adjust=False, threads=False)
    if df is None or df.empty:
        raise RuntimeError("No intraday candles returned by public data source")
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df = df.rename(columns=str.lower)
    needed = ["open", "high", "low", "close"]
    if not all(c in df.columns for c in needed):
        raise RuntimeError("Public data response is missing OHLC columns")
    if "volume" not in df.columns:
        df["volume"] = 0
    df = df.dropna(subset=needed).tail(300)
    return df

def calc_indicators(df):
    close = df["close"].astype(float)
    ema9, ema21, ema50 = (close.ewm(span=n, adjust=False).mean().iloc[-1] for n in (9,21,50))
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1/14, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1/14, adjust=False).mean()
    rs = gain / loss.replace(0, np.nan)
    rsi = 100 - (100 / (1 + rs))
    e12, e26 = close.ewm(span=12, adjust=False).mean(), close.ewm(span=26, adjust=False).mean()
    macd = e12 - e26
    tr = pd.concat([(df["high"]-df["low"]).abs(),
                    (df["high"]-close.shift()).abs(),
                    (df["low"]-close.shift()).abs()], axis=1).max(axis=1)
    atr = tr.rolling(14).mean().iloc[-1]
    vol = df["volume"].astype(float)
    vwap = ((close*vol).sum()/vol.sum()) if vol.sum() > 0 else float("nan")
    return {"ema": f"{ema9:,.2f} / {ema21:,.2f} / {ema50:,.2f}",
            "rsi": round(float(rsi.iloc[-1]),2) if pd.notna(rsi.iloc[-1]) else None,
            "macd": round(float(macd.iloc[-1]),2),
            "vwap": round(float(vwap),2) if math.isfinite(float(vwap)) else None,
            "atr": round(float(atr),2) if pd.notna(atr) else None}

def make_forecasts(df):
    close = df["close"].astype(float).dropna()
    last = float(close.iloc[-1])
    # Small linear trend over recent candles; intentionally simple baseline, not trained AI.
    y = close.tail(20).to_numpy()
    slope = float(np.polyfit(np.arange(len(y)), y, 1)[0]) if len(y) >= 3 else 0.0
    vol = float(close.diff().tail(20).std()) if len(close) > 3 else 0.0
    out = {}
    for m in (1,2,5):
        change = max(-3*vol*math.sqrt(m), min(3*vol*math.sqrt(m), slope*m))
        pred = last + change
        # Heuristic uncertainty display; not a statistically calibrated probability.
        confidence = max(5, min(70, round(60 - (vol / max(last,1))*100000)))
        out[f"{m}m"] = {"predicted_price": round(pred,2),
                        "point_change": round(change,2),
                        "percent_change": round(change/last*100,4) if last else 0,
                        "direction": "UP" if change > 0 else ("DOWN" if change < 0 else "FLAT"),
                        "confidence": confidence}
        forecasts.append({"time": time.time(), "horizon": m, "target": pred})
    return {"forecasts": out, "note": "Experimental linear-trend baseline; confidence is heuristic, not calibrated."}

def worker():
    while True:
        try:
            df = fetch_public_data()
            now = datetime.now(timezone.utc).isoformat()
            last_idx = df.index[-1]
            hist = [{"time": str(idx), "close": round(float(row["close"]),2)}
                    for idx,row in df.tail(180).iterrows()]
            with lock:
                state.update({"history": hist, "updated_at": now,
                    "feed_timestamp": str(last_idx), "connected": True,
                    "market_state": "data returned; exchange session not independently verified",
                    "message": "Public Yahoo Finance data via yfinance. Timing/delay/availability are not guaranteed.",
                    "last_price": float(df["close"].iloc[-1]), "candles": df})
                state["forecast"] = make_forecasts(df)
                state["indicators"] = calc_indicators(df)
                # Score forecasts only when later data is available in subsequent refreshes.
                current = float(df["close"].iloc[-1])
                for item in forecasts[:]:
                    elapsed = (time.time()-item["time"])/60
                    if elapsed >= item["horizon"]:
                        errors[f'{item["horizon"]}m'].append(abs(current-item["target"]))
                        forecasts.remove(item)
                for key in errors:
                    errors[key] = errors[key][-100:]
        except Exception as exc:
            with lock:
                state.update({"connected": False, "message": f"Public data unavailable: {exc}",
                              "updated_at": datetime.now(timezone.utc).isoformat()})
        time.sleep(15)

threading.Thread(target=worker, daemon=True).start()

@app.get("/")
def index():
    return FileResponse(BASE / "static" / "index.html")

@app.get("/api/status")
def status():
    with lock:
        return {k:v for k,v in state.items() if k not in ("candles","forecast","indicators")}

@app.get("/api/forecast")
def forecast():
    with lock:
        return state.get("forecast", {"forecasts": {}, "note": "Waiting for data"})

@app.get("/api/indicators")
def indicators():
    with lock:
        return state.get("indicators", {})

@app.get("/api/accuracy")
def accuracy():
    with lock:
        return {"errors": {k: round(float(np.mean(v)),2) if v else None for k,v in errors.items()},
                "sample_counts": {k: len(v) for k,v in errors.items()}}
