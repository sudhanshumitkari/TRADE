import { CandleData } from '../../types/chart';

export interface ValidatedCandle extends CandleData {
  index: number;
  typicalPrice: number;
}

/**
 * Normalizes, sorts and validates OHLC historical candle data.
 */
export function prepareData(rawData: CandleData[]): ValidatedCandle[] {
  if (!Array.isArray(rawData) || rawData.length === 0) {
    return [];
  }

  // Deduplicate and filter out corrupted entries
  const seenTimes = new Set<number>();
  const valid: ValidatedCandle[] = [];

  for (let i = 0; i < rawData.length; i++) {
    const c = rawData[i];
    if (
      !c ||
      typeof c.time !== 'number' ||
      isNaN(c.time) ||
      typeof c.open !== 'number' ||
      isNaN(c.open) ||
      typeof c.high !== 'number' ||
      isNaN(c.high) ||
      typeof c.low !== 'number' ||
      isNaN(c.low) ||
      typeof c.close !== 'number' ||
      isNaN(c.close)
    ) {
      continue;
    }

    if (seenTimes.has(c.time)) {
      continue;
    }
    seenTimes.add(c.time);

    valid.push({
      time: c.time,
      open: c.open,
      high: Math.max(c.high, c.open, c.close),
      low: Math.min(c.low, c.open, c.close),
      close: c.close,
      volume: typeof c.volume === 'number' && !isNaN(c.volume) ? c.volume : 0,
      index: 0, // Assigned after sorting
      typicalPrice: (c.high + c.low + c.close) / 3,
    });
  }

  // Sort ascending by time
  valid.sort((a, b) => a.time - b.time);

  // Re-assign consecutive indices
  for (let i = 0; i < valid.length; i++) {
    valid[i].index = i;
  }

  return valid;
}

/**
 * Slices the recent active window if dataset is extremely large to prevent browser UI lag,
 * while ensuring enough lookback history is preserved for multi-degree wave formation.
 */
export function getActiveWindow(
  candles: ValidatedCandle[],
  maxWindowSize: number = 2500
): ValidatedCandle[] {
  if (candles.length <= maxWindowSize) {
    return candles;
  }
  return candles.slice(candles.length - maxWindowSize);
}

