import os
import numpy as np
import pandas as pd
from typing import Tuple, Dict, Any

# Simple PSI implementation

def _psi(expected: np.ndarray, actual: np.ndarray, buckets: int = 10) -> float:
    """Population Stability Index between two arrays."""
    eps = 1e-9
    try:
        expected = np.asarray(expected).astype(float)
        actual = np.asarray(actual).astype(float)
        if len(expected) == 0 or len(actual) == 0:
            return 0.0
        quantiles = np.percentile(expected, np.linspace(0, 100, buckets + 1))
        psi_val = 0.0
        for i in range(buckets):
            lo, hi = quantiles[i], quantiles[i + 1]
            # include right edge for last bucket
            exp_pct = np.logical_and(expected >= lo, expected < hi).sum() / (len(expected) + eps)
            act_pct = np.logical_and(actual >= lo, actual < hi).sum() / (len(actual) + eps)
            psi_val += (exp_pct - act_pct) * np.log((exp_pct + eps) / (act_pct + eps) + eps)
        return float(psi_val)
    except Exception:
        return 0.0


def check_drift(df: pd.DataFrame, feature_cols: list, baseline_window: int = 1000, recent_window: int = 200, threshold: float = 0.2) -> Dict[str, Any]:
    """Check PSI drift for features in `feature_cols`.

    Returns dict with 'drifted' (bool), 'details' (feature->psi), 'worst' (sorted list)
    """
    res = {'drifted': False, 'details': {}, 'worst': []}
    if df is None or len(df) < (baseline_window + recent_window):
        return res
    base = df[feature_cols].iloc[-(baseline_window + recent_window):-recent_window].dropna()
    recent = df[feature_cols].iloc[-recent_window:].dropna()
    if base.empty or recent.empty:
        return res
    psi_scores = {}
    for c in feature_cols:
        try:
            psi_scores[c] = _psi(base[c].values, recent[c].values)
        except Exception:
            psi_scores[c] = 0.0
    sorted_feats = sorted(psi_scores.items(), key=lambda x: x[1], reverse=True)
    res['details'] = psi_scores
    res['worst'] = sorted_feats[:5]
    res['drifted'] = any(v >= threshold for v in psi_scores.values())
    return res
