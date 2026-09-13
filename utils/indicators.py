# =============================================================================
# utils/indicators.py  —  ALL INDICATOR CALCULATIONS
# Used by stages/stage4_technical.py and stages/stage5_zone_smc_mtf.py
#
# Also contains:
#   detect_market_regime()   — merged from screener_pipeline.py
#   load_ml_model()          — merged from screener_pipeline.py
#   clean_dataframe()        — merged from screener_pipeline._clean_dataframe()
#   calculate_returns_fast() — merged from screener_pipeline.py
# =============================================================================

import numpy as np
import pandas as pd
from utils.structured_logger import get_logger
logger = get_logger(__name__)


def ema(s, span): return s.ewm(span=span, adjust=False).mean()
def sma(s, p):    return s.rolling(p, min_periods=1).mean()

def sma_angle(s, period=50, lookback=7):
    if len(s) < period+lookback: return "SIDEWAYS"
    ma = sma(s, period)
    sl = (float(ma.iloc[-1]) - float(ma.iloc[-(lookback+1)])) / (abs(float(ma.iloc[-(lookback+1)]))+1e-9)
    return "UP" if sl>0.005 else "DOWN" if sl<-0.005 else "SIDEWAYS"

def rsi(s, p=14):
    d=s.diff(); u=d.clip(lower=0).ewm(alpha=1/p,adjust=False).mean()
    dn=(-d).clip(lower=0).ewm(alpha=1/p,adjust=False).mean()
    return 100-100/(1+u/(dn+1e-9))

def macd(s, fast=12, slow=26, sig=9):
    line=ema(s,fast)-ema(s,slow); signal=ema(line,sig)
    return line, signal, line-signal

def stochastic(df, k=14, d=3):
    lo=df["low"].rolling(k,min_periods=1).min()
    hi=df["high"].rolling(k,min_periods=1).max()
    K=100*(df["close"]-lo)/(hi-lo+1e-9)
    return K, K.rolling(d,min_periods=1).mean()

def atr(df, p=14):
    tr=pd.concat([(df["high"]-df["low"]).abs(),
                  (df["high"]-df["close"].shift()).abs(),
                  (df["low"]-df["close"].shift()).abs()],axis=1).max(axis=1)
    return tr.rolling(p,min_periods=1).mean()

def atr_pct(df, p=14): return atr(df,p)/(df["close"]+1e-9)

def bollinger(s, p=20, mult=2.0):
    mid=sma(s,p); std=s.rolling(p,min_periods=1).std(ddof=0)
    return mid+mult*std, mid, mid-mult*std

def adx(df, p=14):
    up=df["high"].diff(); dn=-df["low"].diff()
    pdm=np.where((up>dn)&(up>0),up,0.0); mdm=np.where((dn>up)&(dn>0),dn,0.0)
    tr=pd.concat([(df["high"]-df["low"]).abs(),
                  (df["high"]-df["close"].shift()).abs(),
                  (df["low"]-df["close"].shift()).abs()],axis=1).max(axis=1)
    # Wilder's Smoothing (using ewm for better reaction to current price)
    atr_s=tr.ewm(alpha=1/p, adjust=False).mean()
    pdi=100*pd.Series(pdm,index=df.index).ewm(alpha=1/p, adjust=False).mean()/(atr_s+1e-9)
    mdi=100*pd.Series(mdm,index=df.index).ewm(alpha=1/p, adjust=False).mean()/(atr_s+1e-9)
    dx=(pdi-mdi).abs()/(pdi+mdi+1e-9)*100
    return dx.ewm(alpha=1/p, adjust=False).mean(), pdi, mdi

def obv(df):
    direction=np.sign(df["close"].diff().fillna(0))
    o=(direction*df["volume"]).cumsum(); o.iloc[0]=0; return o

def mfi(df, p=14):
    typ=(df["high"]+df["low"]+df["close"])/3
    mf=typ*df["volume"]
    pmf=mf.where(typ.diff()>0,0).rolling(p).sum()
    nmf=mf.where(typ.diff()<0,0).rolling(p).sum()
    return 100-100/(1+pmf/(nmf+1e-9))

def vwap(df):
    return (df["close"]*df["volume"]).rolling(20).sum()/(df["volume"].rolling(20).sum()+1e-9)

def cci(df, p=20):
    typ=(df["high"]+df["low"]+df["close"])/3
    return (typ-typ.rolling(p).mean())/(0.015*typ.rolling(p).std()+1e-9)

def willr(df, p=14):
    hi=df["high"].rolling(p,min_periods=1).max()
    lo=df["low"].rolling(p,min_periods=1).min()
    return -100*(hi-df["close"])/(hi-lo+1e-9)

def rsi_signals(s, p=14, rmin=35, rmax=65):
    r=rsi(s,p); v0=float(r.iloc[-1]); v1=float(r.iloc[-2]) if len(r)>=2 else v0
    v2=float(r.iloc[-3]) if len(r)>=3 else v1
    return {"rsi":round(v0,2),"rising":v0>v1>=v2,"in_zone":rmin<=v0<=rmax,
            "bullish_hook":(v0>v1)and(v1<rmin+5),"signal_ok":rmin<=v0<=rmax and v0>v1}

def macd_signals(s, fast=12, slow=26, sig=9):
    line,signal,hist=macd(s,fast,slow,sig)
    h0=float(hist.iloc[-1]); h1=float(hist.iloc[-2]) if len(hist)>=2 else h0
    cross=None
    for i in range(1,min(10,len(line)-1)):
        if float(line.iloc[-i])>float(signal.iloc[-i]) and float(line.iloc[-(i+1)])<=float(signal.iloc[-(i+1)]):
            cross=i; break
    return {"histogram":round(h0,4),"hist_positive":h0>0,"hist_rising":h0>h1,
            "hist_turning_up":(h1<0)and(h0>h1),"bullish_cross":cross is not None,
            "cross_bars_ago":cross,"signal_ok":h0>0 or (h1<0 and h0>h1)}

def bb_signals(s, p=20, mult=2.0):
    up,mid,lo=bollinger(s,p,mult); wid=up-lo
    last=float(s.iloc[-1]); lu=float(up.iloc[-1]); ll=float(lo.iloc[-1]); lw=float(wid.iloc[-1])
    bb_pos=(last-ll)/(lu-ll+1e-9)
    lmw=float(wid.tail(50).mean())
    squeezing=lw<lmw*0.80
    expanding=False
    if len(wid)>=3:
        expanding=float(wid.iloc[-1])>float(wid.iloc[-2])>=float(wid.iloc[-3])
    return {"upper":round(lu,2),"middle":round(float(mid.iloc[-1]),2),"lower":round(ll,2),
            "bb_position":round(bb_pos,3),"is_squeezing":squeezing,"is_expanding":expanding,
            "squeeze_then_expand":expanding and not squeezing,"signal_ok":expanding and bb_pos>0.40}

def adx_signals(df, p=14):
    a,pdi,mdi=adx(df,p)
    v=float(a.iloc[-1]); pp=float(pdi.iloc[-1]); mm=float(mdi.iloc[-1])
    return {"adx":round(v,2),"plus_di":round(pp,2),"minus_di":round(mm,2),
            "trending":v>20,"strong":v>25,"bull_di":pp>mm,"signal_ok":v>20 and pp>mm}

def obv_signals(df):
    o=obv(df); oe=ema(o,20)
    lo=float(o.iloc[-1]); le=float(oe.iloc[-1]); po=float(o.iloc[-2]) if len(o)>=2 else lo
    return {"obv":round(lo,0),"obv_ema":round(le,0),"obv_rising":lo>le,
            "obv_growing":lo>po,"signal_ok":lo>le and lo>po}

def vol_spike(df, p=20, thresh=1.5):
    avg=df["volume"].rolling(p,min_periods=1).mean()
    std=df["volume"].rolling(p,min_periods=1).std(ddof=0)
    lv=float(df["volume"].iloc[-1]); la=float(avg.iloc[-1]); ls=float(std.iloc[-1])
    ratio=lv/(la+1e-9); z=(lv-la)/(ls+1e-9)
    return {"volume":int(lv),"avg_vol":round(la,0),"vol_ratio":round(ratio,3),
            "z_score":round(z,2),"is_spike":ratio>=thresh,"signal_ok":ratio>=thresh}

def mfi_signals(df, p=14, mmin=40.0):
    v=float(mfi(df,p).iloc[-1])
    return {"mfi":round(v,2),"signal_ok":v>=mmin}

def vwap_signals(df):
    vw=vwap(df); lv=float(vw.iloc[-1]); lc=float(df["close"].iloc[-1])
    return {"vwap":round(lv,2),"above_vwap":lc>lv,"signal_ok":lc>lv}

def near_high(df, period=252, thresh=0.85):
    """Calculates proximity to the N-period high (default 52-week)."""
    h_max = df["high"].rolling(period, min_periods=min(20, period)).max()
    pct = df["close"] / (h_max + 1e-9)
    v = float(pct.iloc[-1])
    return {"high_max": round(float(h_max.iloc[-1]), 2), "pct_of_high": round(v, 3), "near_high": v >= thresh, "signal_ok": v >= thresh}

def bb_squeeze(df, p=20, mult=2.0, thresh=1.5):
    """Explosive setup detector: calculates Bollinger Band compression vs ATR."""
    up, mid, lo = bollinger(df["close"], p, mult)
    bw = up - lo
    at = atr(df, p)
    sq = bw / (at + 1e-9)
    v = float(sq.iloc[-1])
    return {"bb_width": round(float(bw.iloc[-1]), 3), "atr": round(float(at.iloc[-1]), 3), "squeeze_ratio": round(v, 3), "is_squeezed": v < thresh, "signal_ok": v < thresh}

def relative_strength(df_stock, df_index, p=5):
    """Timestamp-aligned Relative Strength calculation (Strict date matching)."""
    if df_index is None or len(df_index) < p+1 or df_stock is None or len(df_stock) < p+1:
        return {"rs":0.0,"outperforming":False,"signal_ok":False}
    try:
        # Strict date-matching to prevent 1-day leakage/lag
        s_last = df_stock.iloc[-1]; i_last = df_index.iloc[-1]
        if s_last["timestamp"] != i_last["timestamp"]:
            # Re-align
            merged = pd.merge(df_stock[['timestamp','close']], df_index[['timestamp','close']], on='timestamp', suffixes=('_s','_i'))
            if len(merged) < p+1: return {"rs":0.0,"outperforming":False,"signal_ok":False}
            s_aligned = merged['close_s'].tail(p+1)
            i_aligned = merged['close_i'].tail(p+1)
        else:
            s_aligned = df_stock['close'].tail(p+1)
            i_aligned = df_index['close'].tail(p+1)

        sr = float(s_aligned.iloc[-1] / s_aligned.iloc[0] - 1)
        ir = float(i_aligned.iloc[-1] / i_aligned.iloc[0] - 1)
        rs = sr - ir
        return {"stock_ret":round(sr,4),"index_ret":round(ir,4),"rs":round(rs,4),
                "outperforming":rs>=0,"signal_ok":rs>=0}
    except Exception:
        return {"rs":0.0,"outperforming":False,"signal_ok":False}


# =============================================================================
# MARKET REGIME DETECTION
# Merged from screener_pipeline.detect_market_regime()
# Uses NIFTY 50 index data — ADX + EMA20/50 alignment
# Returns: {"regime": "TREND"|"STRONG_TREND"|"SIDEWAYS"|"WEAK",
#            "direction": "BULL"|"BEAR", "adx": float, ...}
# =============================================================================

from typing import Optional
def detect_market_regime(nifty_df: Optional['pd.DataFrame'] = None, indices_dir: str = None) -> dict:
    """
    Detects market regime from NIFTY 50 daily data.
    If nifty_df is provided, uses it directly. Otherwise, loads from disk.
    Regime labels match trainer's tag_regime():
      SIDEWAYS (ADX < 20), WEAK (20-25), TREND (25-40), STRONG_TREND (>=40)
    Direction: BULL (EMA20 > EMA50) or BEAR.
    """
    import os
    import pandas as pd
    import numpy as np
    import config as cfg

    def _load(name):
        bd = indices_dir or getattr(cfg, 'INDICES_DIR', None)
        if not bd:
            return None
        for fname in [
            f"{name}_DAILY.parquet", f"{name.replace(' ','_')}_DAILY.parquet",
            f"{name}_DAILY.csv",     f"{name.replace(' ','_')}_DAILY.csv",
        ]:
            for d in [bd, os.path.join(bd, name), os.path.join(bd, name.replace(' ','_'))]:
                p = os.path.join(d, fname)
                if os.path.exists(p):
                    try:
                        df = pd.read_parquet(p) if p.endswith('.parquet') else pd.read_csv(p)
                        if 'timestamp' in df.columns and 'date' not in df.columns:
                            df = df.rename(columns={'timestamp': 'date'})
                        if 'date' in df.columns:
                            df['date'] = pd.to_datetime(df['date'], errors='coerce')
                            df = df.dropna(subset=['date']).sort_values('date')
                        return df
                    except Exception:
                        continue
        return None

    nifty = nifty_df
    if nifty is None:
        nifty = _load("NIFTY 50")
    if nifty is None or len(nifty) < 50:
        return {"regime": "UNKNOWN", "direction": "BULL", "adx": 20,
                "details": "No NIFTY data found"}

    close = nifty['close'].astype(float)
    high  = nifty['high'].astype(float)  if 'high'  in nifty.columns else close
    low   = nifty['low'].astype(float)   if 'low'   in nifty.columns else close

    # ADX calculation
    up   = high.diff(); dn = -low.diff()
    pdm  = np.where((up > dn) & (up > 0), up, 0.0)
    mdm  = np.where((dn > up) & (dn > 0), dn, 0.0)
    tr   = pd.concat([(high-low).abs(), (high-close.shift()).abs(),
                       (low-close.shift()).abs()], axis=1).max(axis=1)
    atr_s = tr.ewm(alpha=1/14, adjust=False).mean()
    pdi   = 100 * pd.Series(pdm, index=nifty.index).ewm(alpha=1/14, adjust=False).mean() / (atr_s+1e-9)
    mdi   = 100 * pd.Series(mdm, index=nifty.index).ewm(alpha=1/14, adjust=False).mean() / (atr_s+1e-9)
    dx    = 100 * (pdi-mdi).abs() / (pdi+mdi+1e-9)
    adx   = dx.ewm(alpha=1/14, adjust=False).mean()

    cur_adx = float(adx.iloc[-1]) if not pd.isna(adx.iloc[-1]) else 20.0
    ema20   = float(close.ewm(span=20).mean().iloc[-1])
    ema50   = float(close.ewm(span=50).mean().iloc[-1])

    # VIX check
    vix_level = 0.0
    vix = _load("India VIX")
    if vix is None:
        vix = _load("INDIA_VIX")
    if vix is not None and 'close' in vix.columns:
        vix_level = float(vix['close'].iloc[-1])

    # Breadth (simple proxy: 5-day Nifty return)
    breadth = float((close.iloc[-1] / close.iloc[-6] - 1)) if len(close) > 6 else 0.0

    regime    = ("STRONG_TREND" if cur_adx >= 40 else
                 "TREND"        if cur_adx >= 25 else
                 "SIDEWAYS"     if cur_adx <  20 else "WEAK")
    direction = "BULL" if ema20 > ema50 else "BEAR"

    return {
        "regime"   : regime,
        "direction": direction,
        "adx"      : round(cur_adx, 2),
        "ema20"    : round(ema20, 2),
        "ema50"    : round(ema50, 2),
        "vix"      : round(vix_level, 2),
        "breadth"  : round(breadth, 4),
    }


# =============================================================================
# ML MODEL LOADER
# Merged from screener_pipeline.load_ml_model()
# Loads joblib bundle from ML_MODELS/{SYMBOL}/ML_MODEL_{SYMBOL}_{TF}.joblib
# =============================================================================

def load_ml_model(symbol: str, timeframe: str = '1D',
                   models_dir: str = None) -> dict:
    """
    Loads the ML model bundle for a symbol/timeframe.
    Returns the joblib bundle dict or None.
    Optionally enables GPU prediction for the LightGBM sub-model.
    """
    import os, joblib
    import config as cfg

    sym  = str(symbol).strip().upper()
    md   = models_dir or cfg.ML_MODELS_DIR
    path = os.path.join(md, sym, f"ML_MODEL_{sym}_{timeframe}.joblib")

    if not os.path.exists(path):
        return None

    try:
        bundle = joblib.load(path)
        # Enable GPU prediction for LightGBM if available
        if isinstance(bundle, dict) and bundle.get('lgb') is not None:
            try:
                lgb_m = bundle['lgb']
                if hasattr(lgb_m, 'params') and isinstance(lgb_m.params, dict):
                    lgb_m.params['device']     = 'gpu'
                    lgb_m.params['gpu_use_dp'] = False
            except Exception:
                pass
        return bundle
    except Exception as e:
        logger.warning("[WARN] Could not load model %s: %s", path, e)
        return None


# =============================================================================
# CLEAN DATAFRAME
# Merged from screener_pipeline._clean_dataframe()
# =============================================================================

def clean_dataframe(df: pd.DataFrame, min_valid_cols: int = 3,
                     description: str = "") -> pd.DataFrame:
    """
    Removes completely empty rows and rows with fewer than min_valid_cols
    non-null values (excluding the 'symbol' column).
    """
    if df is None or len(df) == 0:
        return df
    n0 = len(df)
    df = df.dropna(how='all').reset_index(drop=True)
    if 'symbol' in df.columns:
        non_null = df.drop('symbol', axis=1, errors='ignore').notna().sum(axis=1)
        df = df[non_null >= min_valid_cols].reset_index(drop=True)
    removed = n0 - len(df)
    if removed > 0:
        lbl = f" [{description}]" if description else ""
        logger.info("  [CLEAN]%s Removed %d invalid rows → %d remaining", lbl, removed, len(df))
    return df


# =============================================================================
# FAST RETURN / MOMENTUM CALCULATIONS
# Merged from screener_pipeline.calculate_returns_fast / calculate_momentum_fast
# Pure numpy — avoids Numba dependency while keeping same speed for typical sizes
# =============================================================================

def calculate_returns_fast(close_prices: np.ndarray) -> np.ndarray:
    """Vectorised percent returns.  Equivalent to pd.Series.pct_change()."""
    c = np.asarray(close_prices, dtype=float)
    r = np.zeros_like(c)
    mask = c[:-1] != 0
    r[1:][mask] = (c[1:][mask] - c[:-1][mask]) / c[:-1][mask]
    return r


def calculate_momentum_fast(close_prices: np.ndarray,
                              period: int = 5) -> np.ndarray:
    """Absolute momentum: close[i] - close[i-period]."""
    c = np.asarray(close_prices, dtype=float)
    m = np.zeros_like(c)
    if len(c) > period:
        m[period:] = c[period:] - c[:-period]
    return m
