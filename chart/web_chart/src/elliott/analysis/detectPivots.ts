import { Pivot, WaveDegreeConfig } from '../types/elliott';
import { ValidatedCandle } from '../data/prepareData';
import { globalATRCalculator } from './calculateATR';
import { filterNoise } from './filterNoise';

/**
 * Detects swing high and swing low pivot points across historical candles
 * using configurable lookback window, percentage thresholds, and ATR filters.
 */
export function detectPivots(
  candles: ValidatedCandle[],
  config: WaveDegreeConfig,
  atrPeriod: number = 14
): Pivot[] {
  if (!candles || candles.length < 5) {
    return [];
  }

  const lookback = Math.max(2, config.lookback || 5);
  const minPercent = (config.minimumMovePercent || 1.0) / 100;
  const atrMultiplier = config.atrMultiplier ?? 1.2;
  const minCandlesSeparation = config.minCandlesBetweenPivots ?? Math.max(2, Math.floor(lookback / 2));

  const atrs = globalATRCalculator.calculate(candles, atrPeriod);
  const rawPivots: Pivot[] = [];

  const n = candles.length;

  for (let i = lookback; i < n - lookback; i++) {
    const current = candles[i];
    const currentATR = atrs[i] || (current.high - current.low);
    const minPriceMoveATR = currentATR * atrMultiplier;

    // Check for Swing High
    let isHigh = true;
    for (let j = i - lookback; j <= i + lookback; j++) {
      if (j === i) continue;
      if (candles[j].high > current.high) {
        isHigh = false;
        break;
      }
    }

    // Check for Swing Low
    let isLow = true;
    for (let j = i - lookback; j <= i + lookback; j++) {
      if (j === i) continue;
      if (candles[j].low < current.low) {
        isLow = false;
        break;
      }
    }

    if (isHigh && !isLow) {
      rawPivots.push({
        index: i,
        time: current.time,
        price: current.high,
        type: 'high',
        candleIndex: current.index,
      });
    } else if (isLow && !isHigh) {
      rawPivots.push({
        index: i,
        time: current.time,
        price: current.low,
        type: 'low',
        candleIndex: current.index,
      });
    } else if (isHigh && isLow) {
      // In rare single bar extremes, pick based on close vs open direction
      if (current.close >= current.open) {
        rawPivots.push({
          index: i,
          time: current.time,
          price: current.high,
          type: 'high',
          candleIndex: current.index,
        });
      } else {
        rawPivots.push({
          index: i,
          time: current.time,
          price: current.low,
          type: 'low',
          candleIndex: current.index,
        });
      }
    }
  }

  // Include the very first and latest candle extremes if appropriate to anchor beginnings
  if (rawPivots.length > 0) {
    const firstPivot = rawPivots[0];
    if (firstPivot.index > 3) {
      // Check if there was an earlier local extreme before the first lookback window
      let earliestMin = candles[0].low;
      let earliestMinIdx = 0;
      let earliestMax = candles[0].high;
      let earliestMaxIdx = 0;

      for (let k = 0; k < firstPivot.index; k++) {
        if (candles[k].low < earliestMin) {
          earliestMin = candles[k].low;
          earliestMinIdx = k;
        }
        if (candles[k].high > earliestMax) {
          earliestMax = candles[k].high;
          earliestMaxIdx = k;
        }
      }

      if (firstPivot.type === 'high' && earliestMinIdx < firstPivot.index) {
        rawPivots.unshift({
          index: earliestMinIdx,
          time: candles[earliestMinIdx].time,
          price: earliestMin,
          type: 'low',
          candleIndex: earliestMinIdx,
        });
      } else if (firstPivot.type === 'low' && earliestMaxIdx < firstPivot.index) {
        rawPivots.unshift({
          index: earliestMaxIdx,
          time: candles[earliestMaxIdx].time,
          price: earliestMax,
          type: 'high',
          candleIndex: earliestMaxIdx,
        });
      }
    }

    // Anchor latest candle if it made an extreme past the last pivot
    const lastPivot = rawPivots[rawPivots.length - 1];
    if (n - 1 - lastPivot.index >= 2) {
      let latestMin = candles[lastPivot.index + 1].low;
      let latestMinIdx = lastPivot.index + 1;
      let latestMax = candles[lastPivot.index + 1].high;
      let latestMaxIdx = lastPivot.index + 1;

      for (let k = lastPivot.index + 1; k < n; k++) {
        if (candles[k].low < latestMin) {
          latestMin = candles[k].low;
          latestMinIdx = k;
        }
        if (candles[k].high > latestMax) {
          latestMax = candles[k].high;
          latestMaxIdx = k;
        }
      }

      if (lastPivot.type === 'high' && latestMin < lastPivot.price) {
        rawPivots.push({
          index: latestMinIdx,
          time: candles[latestMinIdx].time,
          price: latestMin,
          type: 'low',
          candleIndex: latestMinIdx,
        });
      } else if (lastPivot.type === 'low' && latestMax > lastPivot.price) {
        rawPivots.push({
          index: latestMaxIdx,
          time: candles[latestMaxIdx].time,
          price: latestMax,
          type: 'high',
          candleIndex: latestMaxIdx,
        });
      }
    }
  }

  // Filter noise, enforce alternating sequence and minimum distance/percentage movement
  return filterNoise(rawPivots, minPercent, minCandlesSeparation);
}

