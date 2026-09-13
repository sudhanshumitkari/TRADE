import { ValidatedCandle } from '../data/prepareData';

/**
 * Calculates True Range (TR) and Wilder's / Exponential Average True Range (ATR)
 * with efficient caching for performance on large series.
 */
export class ATRCalculator {
  private cache = new Map<string, number[]>();

  public calculate(candles: ValidatedCandle[], period: number = 14): number[] {
    if (!candles || candles.length === 0) return [];
    if (period <= 0) period = 14;

    const cacheKey = `${candles.length}_${candles[0].time}_${candles[candles.length - 1].time}_${period}`;
    if (this.cache.has(cacheKey)) {
      return this.cache.get(cacheKey)!;
    }

    const n = candles.length;
    const tr: number[] = new Array(n);
    const atr: number[] = new Array(n);

    tr[0] = candles[0].high - candles[0].low;
    atr[0] = tr[0];

    for (let i = 1; i < n; i++) {
      const current = candles[i];
      const prev = candles[i - 1];
      const hl = current.high - current.low;
      const hc = Math.abs(current.high - prev.close);
      const lc = Math.abs(current.low - prev.close);
      tr[i] = Math.max(hl, hc, lc);
    }

    // Initial SMA for first `period` candles
    let initialSum = 0;
    const initialCount = Math.min(period, n);
    for (let i = 0; i < initialCount; i++) {
      initialSum += tr[i];
      atr[i] = initialSum / (i + 1);
    }

    // Wilder's Smoothing for remaining candles
    for (let i = period; i < n; i++) {
      atr[i] = (atr[i - 1] * (period - 1) + tr[i]) / period;
    }

    // Cache recent results (limit cache size)
    if (this.cache.size > 20) {
      this.cache.clear();
    }
    this.cache.set(cacheKey, atr);

    return atr;
  }

  public clearCache() {
    this.cache.clear();
  }
}

export const globalATRCalculator = new ATRCalculator();

