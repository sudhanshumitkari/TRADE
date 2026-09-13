# =============================================================================
# utils/zone_engine.py  —  ZONE + SMC DETECTION ENGINE
# DBR/RBR/RBD/DBD zones | Order Blocks | FVG | CHoCH+BOS | Liquidity Sweep
# Candle confirmations | Zone scoring (0-7 pts) | MTF confluence
# =============================================================================

import numpy as np
import pandas as pd
from typing import List, Dict, Optional

RETEST_LOOKBACK   = 5
ZONE_TOLERANCE    = 0.02   # 2% tolerance for zone touch


# =============================================================================
# ZONE DETECTION
# =============================================================================

def detect_displacement_zones(df: pd.DataFrame, lookback: int = 15) -> List[dict]:
    """Detects zones created by impulsive institutional moves (Power Candles)."""
    zones = []
    if len(df) < 20: return zones
    
    # ── VOLUME CONTEXT ──────────────────────────────────────────────────────
    # Using a 20-day rolling average for volume context
    avg_vol = df['volume'].rolling(20, min_periods=10).mean()
    
    for i in range(len(df) - lookback, len(df)):
        o, c, h, l = float(df['open'].iat[i]), float(df['close'].iat[i]), float(df['high'].iat[i]), float(df['low'].iat[i])
        v = float(df['volume'].iat[i])
        av = float(avg_vol.iat[i])
        
        # Criteria: Powerful Green Candle (>2%) + High Volume (>1.5x)
        displacement_pct = (c - o) / o
        if displacement_pct >= 0.02 and v >= av * 1.5:
            # The Zone is the 'Safe Floor' (Bottom 30% of the displacement candle)
            floor_high = o + (c - o) * 0.3
            zones.append({
                "type": "demand",
                "low": l,
                "high": floor_high,
                "proximal": floor_high,
                "distal": l,
                "created_idx": i,
                "strength": 3 if v >= av * 2.5 else 2,
                "displacement": True
            })
    return zones

def detect_simple_zones(df: pd.DataFrame) -> List[dict]:
    """
    Combined detection: Structural Zones + Displacement Floors.
    """
    zones = []
    if len(df) < 10: return zones
    
    # 1. Structural Zones (DBR/RBR)
    for i in range(3, len(df)):
        row = df.iloc[i]
        c, o = float(row["close"]), float(row["open"])
        h, l = float(row["high"]),  float(row["low"])
        vol  = float(row.get("volume", 0))
        avg_vol = float(df["volume"].iloc[max(0,i-20):i].mean()) + 1e-9
        is_exciting = abs(c-o)/(h-l+1e-9) > 0.5

        if not is_exciting: continue
        base_lo = float(df["low"].iloc[max(0,i-3):i].min())
        base_hi = float(df["high"].iloc[max(0,i-3):i].max())
        if not (np.isfinite(base_lo) and np.isfinite(base_hi) and base_lo < base_hi): continue

        if c > o and vol > avg_vol * 1.2:   # demand
            zones.append({"type":"demand","low":base_lo,"high":base_hi,
                          "proximal":base_hi,"distal":base_lo,"created_idx":i,
                          "strength":2 if vol>avg_vol*2 else 1})
        elif c < o and vol > avg_vol * 1.2: # supply
            zones.append({"type":"supply","low":base_lo,"high":base_hi,
                          "proximal":base_lo,"distal":base_hi,"created_idx":i,
                          "strength":2 if vol>avg_vol*2 else 1})
    
    # 2. Institutional Displacement Zones (The Flyers)
    zones.extend(detect_displacement_zones(df, lookback=20))
    return zones


def evaluate_zone_freshness(zone: dict, df: pd.DataFrame, at_idx: int = None) -> float:
    """
    Returns 1.0 (fresh/never touched) or 0.0 (consumed/tested).
    at_idx: Evaluation point. Only checks data between zone creation and at_idx.
    """
    created = zone["created_idx"]
    end_point = at_idx if at_idx is not None else len(df)
    
    # Validation: if eval point is before creation, it's fresh (or invalid)
    if end_point <= created:
        return 1.0

    for j in range(created+1, min(len(df), end_point)):
        lo = df["low"].iat[j]; hi = df["high"].iat[j]
        if lo <= zone["high"] and hi >= zone["low"]: return 0.0
    return 1.0


def zone_trade_score(zone: dict, df: pd.DataFrame, at_idx: int = None) -> float:
    """
    Calculates 0-7 score based on freshness, strength, and time-at-base.
    at_idx: Evaluation point to prevent lookahead bias.
    """
    if df is None or len(df) == 0: return 0.0
    
    # ELITE DISPLACEMENT BOOST
    if zone.get("displacement", False):
        return 6.5

    created = zone["created_idx"]
    end_point = at_idx if at_idx is not None else len(df)
    
    # Freshness
    touches = 0
    if end_point > created + 1:
        for j in range(created+1, min(len(df), end_point)):
            if df["low"].iat[j] <= zone["high"] and df["high"].iat[j] >= zone["low"]:
                touches += 1
    
    fresh_sc = 3 if touches == 0 else (1.5 if touches == 1 else 0)

    # Strength from original zone
    strength_sc = min(2, zone.get("strength", 1))

    # Time-at-base
    base_bars = max(1, created - zone.get("base_start", created-2))
    time_sc   = 2 if base_bars<=3 else (1 if base_bars<=5 else 0)

    return round(fresh_sc + strength_sc + time_sc, 1)


def zone_proximity_check(zone: dict, close: float, atr_val: float,
                          mult: float = 0.5) -> bool:
    """Price must be within mult*ATR above zone proximal."""
    prox = zone.get("proximal", zone["high"])
    gap  = close - prox
    
    # Displacement zones have wider reach as they represent the start of a trend
    effective_mult = mult * 2.0 if zone.get("displacement") else mult
    return 0 <= gap <= effective_mult * atr_val


def find_best_demand_zone(zones: List[dict], close: float, atr_val: float,
                           df: pd.DataFrame, at_idx: int = None) -> Optional[dict]:
    """
    Returns the highest-scoring fresh demand zone near current price.
    """
    candidates = []
    for z in zones:
        if z["type"] != "demand": continue
        # ELITE: Ensure no lookahead in freshness/score
        if evaluate_zone_freshness(z, df, at_idx=at_idx) < 0.5: continue
        if not zone_proximity_check(z, close, atr_val): continue
        score = zone_trade_score(z, df, at_idx=at_idx)
        if score >= 4: candidates.append({**z, "trade_score": score})
    if not candidates: return None
    return sorted(candidates, key=lambda x: -x["trade_score"])[0]


# =============================================================================
# ORDER BLOCKS
# =============================================================================

def detect_order_blocks(df: pd.DataFrame) -> List[dict]:
    obs = []
    if len(df) < 5: return obs
    avg_vol = df["volume"].rolling(30, min_periods=1).mean()
    for i in range(3, len(df)):
        row = df.iloc[i]; c=float(row["close"]); o=float(row["open"])
        h=float(row["high"]); l=float(row["low"]); v=float(row.get("volume",0))
        base_lo=float(df["low"].iloc[max(0,i-3):i].min())
        base_hi=float(df["high"].iloc[max(0,i-3):i].max())
        if v > float(avg_vol.iloc[i]) * 1.5:
            if c>o and c>float(df["close"].iloc[i-1]):
                obs.append({"type":"demand_ob","low":base_lo,"high":base_hi,"idx":i})
            elif c<o and c<float(df["close"].iloc[i-1]):
                obs.append({"type":"supply_ob","low":base_lo,"high":base_hi,"idx":i})
    return obs


# =============================================================================
# FAIR VALUE GAPS
# =============================================================================

def detect_fvg(df: pd.DataFrame) -> List[dict]:
    gaps = []
    if len(df) < 3: return gaps
    for i in range(2, len(df)):
        h_prev2 = float(df["high"].iat[i-2])
        l_prev2 = float(df["low"].iat[i-2])
        l_curr  = float(df["low"].iat[i])
        h_curr  = float(df["high"].iat[i])
        if h_prev2 < l_curr:
            gaps.append({"type":"up_fvg","low":h_prev2,"high":l_curr,"idx":i})
        elif l_prev2 > h_curr:
            gaps.append({"type":"down_fvg","low":h_curr,"high":l_prev2,"idx":i})
    return gaps


def check_fvg_support(df: pd.DataFrame, lookback: int = 20) -> bool:
    fvgs = detect_fvg(df)
    if not fvgs: return False
    lc   = float(df["close"].iloc[-1])
    ll   = float(df["low"].iloc[-1])
    for f in fvgs:
        if f["type"]=="up_fvg" and f["idx"]>=len(df)-lookback:
            if f["low"] <= lc <= f["high"]*1.01: return True
    return False


# =============================================================================
# SMC — CHoCH + BOS, Liquidity Sweep, Anchored VWAP
# =============================================================================

def choch_bos_combo(df: pd.DataFrame, look: int = 30) -> bool:
    t = df.tail(look)
    if len(t) < 6: return False
    prev_high = t["high"].iloc[:-3].max()
    prev_low  = t["low"].iloc[:-3].min()
    choch     = float(t["low"].iloc[-3]) < prev_low
    bos       = float(t["close"].iloc[-1]) > prev_high
    return bool(choch and bos)


def is_liquidity_sweep(df: pd.DataFrame, window: int = 10) -> bool:
    if len(df) < window+1: return False
    prev_lows = df["low"].iloc[-(window+1):-1]
    sup       = float(prev_lows.min())
    cur_lo    = float(df["low"].iloc[-1])
    cur_cl    = float(df["close"].iloc[-1])
    return bool(cur_lo < sup and cur_cl > sup)


def a_vwap_reclaim(df: pd.DataFrame) -> bool:
    rs = df.tail(120)
    if rs.empty: return False
    swing_idx = rs["high"].idxmax()
    later = df.loc[swing_idx:]
    if later.empty: return False
    v = (later["close"]*later["volume"]).cumsum() / (later["volume"].cumsum()+1e-9)
    return float(later["close"].iloc[-1]) > float(v.iloc[-1])


# =============================================================================
# CANDLE CONFIRMATIONS
# =============================================================================

def candle_body_size(o, c): return abs(c-o)

def is_bullish_reversal_candle(row: pd.Series) -> bool:
    o,c,h,l = float(row["open"]),float(row["close"]),float(row["high"]),float(row["low"])
    total=h-l+1e-9; body=candle_body_size(o,c); lw=min(o,c)-l; uw=h-max(o,c)
    return bool(body<0.35*total and lw>2*body and uw<body)

def is_bullish_engulfing(prev: pd.Series, cur: pd.Series) -> bool:
    try:
        return (float(cur["close"])>float(cur["open"]) and
                float(prev["close"])<float(prev["open"]) and
                candle_body_size(cur["open"],cur["close"]) >
                candle_body_size(prev["open"],prev["close"]))
    except Exception:
        return False

def is_strong_close(row: pd.Series) -> bool:
    h,l,c=float(row["high"]),float(row["low"]),float(row["close"])
    return bool(h-l>1e-9 and (c-l)/(h-l)>=0.70)

def is_wick_rejection(row: pd.Series) -> bool:
    o,c,h,l=float(row["open"]),float(row["close"]),float(row["high"]),float(row["low"])
    body=candle_body_size(o,c); lw=min(o,c)-l
    return bool(body>1e-9 and lw>=2*body)

def detect_bullish_pa_after_touch(df: pd.DataFrame, zone: dict,
                                   lookback: int = RETEST_LOOKBACK) -> bool:
    if df is None or df.empty or zone is None: return False
    recent = df.tail(lookback).reset_index(drop=True)
    tol    = (zone["high"]-zone["low"]) * ZONE_TOLERANCE
    for i in range(len(recent)):
        row = recent.iloc[i]
        lo  = float(row["low"]); hi=float(row["high"])
        if lo<=zone["high"]+tol and hi>=zone["low"]-tol:
            if i+1 < len(recent):
                confirm = recent.iloc[i+1]
                if (is_bullish_reversal_candle(confirm) or
                    is_strong_close(confirm) or
                    (i+2<len(recent) and is_bullish_engulfing(confirm,recent.iloc[i+2]))):
                    return True
    return False


# =============================================================================
# ADVANCED PRICE ACTION PATTERNS
# =============================================================================

def is_nr7_breakout(df: pd.DataFrame) -> bool:
    if len(df)<8: return False
    rng=(df["high"]-df["low"]).tail(8).values
    if len(rng)<7: return False
    return bool(rng[-2]==min(rng[:-1]) and float(df["close"].iloc[-1])>float(df["high"].iloc[-2]))

def trader_vic_2b(df: pd.DataFrame) -> bool:
    t=df.tail(20)
    if len(t)<6: return False
    prev_lo=float(t["low"].iloc[:-3].min())
    return bool(float(t["low"].iloc[-3])<prev_lo and
                float(t["close"].iloc[-2])>prev_lo and
                float(t["close"].iloc[-1])>float(t["close"].iloc[-2]))

def vcp_breakout(df: pd.DataFrame) -> bool:
    t=df.tail(60)
    if len(t)<30: return False
    c=t["close"].values
    vm=t["volume"].mean() if "volume" in t.columns else 1
    vl=float(t["volume"].iloc[-1]) if "volume" in t.columns else vm
    return bool(np.std(c[-20:])<np.std(c[-40:])*0.85 and
                c[-1]>max(c[-21:-1]) and vl>vm*1.2)

def is_inside_bar_breakout(df: pd.DataFrame) -> bool:
    if len(df)<3: return False
    p2=df.iloc[-3]; p1=df.iloc[-2]; c=df.iloc[-1]
    return bool(float(p1["high"])<=float(p2["high"]) and
                float(p1["low"])>=float(p2["low"]) and
                float(c["close"])>float(p1["high"]))

def swing_hh_hl(df: pd.DataFrame, look: int = 20) -> bool:
    t=df.tail(look)
    if len(t)<5: return False
    return bool(float(t["high"].iloc[-1])>float(t["high"].iloc[:-1].max()) and
                float(t["low"].iloc[-1])>float(t["low"].iloc[:-1].min()))

def bb_expand_check(df: pd.DataFrame, recent: int = 10, long: int = 50) -> bool:
    s=df["close"]
    if len(s)<long: return False
    std_r = float(s.tail(recent).std())
    std_l = float(s.tail(long).std())
    up,_,lo=None,None,None
    if len(s)>=3:
        m=sma_local(s,20); st=s.rolling(20,min_periods=1).std(ddof=0)
        w=4*st; expanding = float(w.iloc[-1])>float(w.iloc[-2])>=float(w.iloc[-3])
        return bool(std_r<std_l*0.85 and expanding)
    return False

def sma_local(s,p): return s.rolling(p,min_periods=1).mean()


# =============================================================================
# MTF CONFLUENCE
# =============================================================================

def check_mtf_confluence(symbol: str, timeframes=None) -> dict:
    """
    Checks EMA20>EMA50 and positive 5-bar momentum on each timeframe.
    Returns votes count and all_buy flag.
    """
    from utils.data_reader import read_ohlcv
    tfs     = timeframes or ["15","60","1D"]
    signals = []
    for tf in tfs:
        try:
            df = read_ohlcv(symbol, tf, tail_rows=60)
            if df is None or len(df) < 30: continue
            c   = df["close"]
            e20 = c.ewm(span=20,adjust=False).mean()
            e50 = c.ewm(span=50,adjust=False).mean()
            trend = float(e20.iloc[-1]) > float(e50.iloc[-1])
            mom   = float(c.iloc[-1]) > float(c.iloc[-6]) if len(c)>6 else False
            signals.append("BUY" if (trend and mom) else "SELL")
        except Exception:
            continue
    buy_count = signals.count("BUY")
    return {"signals": signals, "buy_count": buy_count,
            "all_buy": buy_count == len(tfs) and len(signals) == len(tfs),
            "partial_buy": 0 < buy_count < len(tfs)}


# =============================================================================
# PA HITS SCORE (counts confirmed PA patterns)
# =============================================================================

def calc_pa_hits(df: pd.DataFrame) -> int:
    hits = 0
    if swing_hh_hl(df):         hits += 1
    if vcp_breakout(df):         hits += 1
    if bb_expand_check(df):      hits += 1
    if is_inside_bar_breakout(df): hits += 1
    if is_nr7_breakout(df):      hits += 1
    if len(df) >= 2 and is_bullish_engulfing(df.iloc[-2], df.iloc[-1]): hits += 1
    return hits


# =============================================================================
# QUANTUM SCORE  (0-100 composite)
# =============================================================================

def calc_quantum_score(df: pd.DataFrame) -> int:
    if df is None or len(df) < 50: return 0
    c = df["close"]
    score = 0
    # Momentum (30 pts)
    for p, pts in [(5,5),(10,5),(20,5)]:
        if len(c)>p and float(c.iloc[-1])>float(c.iloc[-p]): score+=pts
    # Volume (25 pts)
    if "volume" in df.columns:
        avg=float(df["volume"].tail(20).mean()); last=float(df["volume"].iloc[-1])
        if last>avg*2: score+=25
        elif last>avg*1.5: score+=15
        elif last>avg: score+=5
    # Technicals (25 pts)
    from utils.indicators import rsi_signals, adx_signals, bb_signals
    try:
        rs=rsi_signals(c); as_=adx_signals(df); bs=bb_signals(c)
        if rs["in_zone"]: score+=8
        if as_["adx"]>=25: score+=8
        if bs["squeeze_then_expand"]: score+=9
    except Exception:
        pass
    # Structure (20 pts)
    if swing_hh_hl(df): score+=10
    if vcp_breakout(df): score+=10
    return min(100, score)
