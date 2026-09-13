import { CandleData } from '../../types/chart';
import { SwingPoint, EqualHighPolicy } from '../types/dow';

/**
 * Detects swing highs and swing lows using an O(n) window scan.
 * Strictly prevents look-ahead bias by setting confirmationIndex = i + N.
 */
export function detectRawSwings(
  candles: CandleData[],
  lookback: number = 3,
  equalPolicy: EqualHighPolicy = 'KEEP_LATEST',
  includeDeveloping: boolean = false
): SwingPoint[] {
  if (!candles || candles.length < lookback * 2 + 1) {
    return [];
  }

  const swings: SwingPoint[] = [];
  const n = candles.length;

  // Scan for confirmed pivots (candles having lookback bars before AND after)
  for (let i = lookback; i < n - lookback; i++) {
    const currentHigh = candles[i].high;
    const currentLow = candles[i].low;

    // --- Swing High Check ---
    let isSwingHigh = true;
    for (let k = 1; k <= lookback; k++) {
      if (candles[i - k].high >= currentHigh) {
        isSwingHigh = false;
        break;
      }
      if (candles[i + k].high > currentHigh) {
        isSwingHigh = false;
        break;
      }
    }

    if (isSwingHigh) {
      swings.push({
        index: i,
        time: candles[i].time,
        price: currentHigh,
        type: 'HIGH',
        classification: 'INIT',
        confirmationIndex: i + lookback,
        confirmationTime: candles[i + lookback].time,
        isDeveloping: false,
      });
    }

    // --- Swing Low Check ---
    let isSwingLow = true;
    for (let k = 1; k <= lookback; k++) {
      if (candles[i - k].low <= currentLow) {
        isSwingLow = false;
        break;
      }
      if (candles[i + k].low < currentLow) {
        isSwingLow = false;
        break;
      }
    }

    if (isSwingLow) {
      swings.push({
        index: i,
        time: candles[i].time,
        price: currentLow,
        type: 'LOW',
        classification: 'INIT',
        confirmationIndex: i + lookback,
        confirmationTime: candles[i + lookback].time,
        isDeveloping: false,
      });
    }
  }

  // Optional: check developing pivots near the end of data (last lookback bars)
  if (includeDeveloping) {
    for (let i = Math.max(lookback, n - lookback); i < n; i++) {
      const currentHigh = candles[i].high;
      const currentLow = candles[i].low;
      const rightAvailable = n - 1 - i;

      let isDevHigh = true;
      for (let k = 1; k <= lookback; k++) {
        if (candles[i - k].high >= currentHigh) {
          isDevHigh = false;
          break;
        }
      }
      if (isDevHigh) {
        for (let k = 1; k <= rightAvailable; k++) {
          if (candles[i + k].high > currentHigh) {
            isDevHigh = false;
            break;
          }
        }
      }

      if (isDevHigh && rightAvailable < lookback) {
        swings.push({
          index: i,
          time: candles[i].time,
          price: currentHigh,
          type: 'HIGH',
          classification: 'INIT',
          confirmationIndex: i + lookback,
          confirmationTime: candles[i].time,
          isDeveloping: true,
        });
      }

      let isDevLow = true;
      for (let k = 1; k <= lookback; k++) {
        if (candles[i - k].low <= currentLow) {
          isDevLow = false;
          break;
        }
      }
      if (isDevLow) {
        for (let k = 1; k <= rightAvailable; k++) {
          if (candles[i + k].low < currentLow) {
            isDevLow = false;
            break;
          }
        }
      }

      if (isDevLow && rightAvailable < lookback) {
        swings.push({
          index: i,
          time: candles[i].time,
          price: currentLow,
          type: 'LOW',
          classification: 'INIT',
          confirmationIndex: i + lookback,
          confirmationTime: candles[i].time,
          isDeveloping: true,
        });
      }
    }
  }

  // Sort pivots by chronological candle index
  swings.sort((a, b) => a.index - b.index);
  return swings;
}

