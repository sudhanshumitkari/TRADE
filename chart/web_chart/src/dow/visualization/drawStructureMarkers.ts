import { SeriesMarker, UTCTimestamp } from 'lightweight-charts';
import {
  SwingPoint,
  DowStructureBreak,
  DowEngineConfig,
} from '../types/dow';

/**
 * Builds TradingView Lightweight Charts candlestick markers for:
 * - Swing labels: HH, HL, LH, LL
 * - Break of Structure: BOS ↓, BOS ↑
 * - Trend Reversals: REVERSAL ↑, REVERSAL ↓
 */
export function drawStructureMarkers(
  swings: SwingPoint[],
  events: DowStructureBreak[],
  config: DowEngineConfig
): SeriesMarker<UTCTimestamp>[] {
  const markerMap = new Map<string, SeriesMarker<UTCTimestamp>>();

  // 1. Swing Labels (HH, HL, LH, LL)
  for (const s of swings) {
    if (!s.time) continue;

    const isHigh = s.type === 'HIGH';
    const classification = s.classification;

    // Check visibility filters
    if (classification === 'HH' && !config.showHH) continue;
    if (classification === 'HL' && !config.showHL) continue;
    if (classification === 'LH' && !config.showLH) continue;
    if (classification === 'LL' && !config.showLL) continue;
    if (classification === 'INIT') continue;

    let color = config.colors.NEUTRAL;
    if (classification === 'HH') color = config.colors.HH;
    else if (classification === 'HL') color = config.colors.HL;
    else if (classification === 'LH') color = config.colors.LH;
    else if (classification === 'LL') color = config.colors.LL;

    const key = `swing_${s.time}_${s.type}`;
    markerMap.set(key, {
      time: s.time as UTCTimestamp,
      position: isHigh ? 'aboveBar' : 'belowBar',
      color: color,
      shape: isHigh ? 'arrowDown' : 'arrowUp',
      text: `${classification} (${s.price.toFixed(1)})`,
      size: 2,
    });
  }

  // 2. Break of Structure (BOS) & Reversal Markers
  for (const ev of events) {
    if (!ev.time) continue;

    if (ev.type === 'BOS' && config.showBOS) {
      const isDown = ev.direction === 'DOWN';
      const key = `bos_${ev.time}_${ev.direction}`;
      markerMap.set(key, {
        time: ev.time as UTCTimestamp,
        position: isDown ? 'belowBar' : 'aboveBar',
        color: isDown ? config.colors.BOS_BEARISH : config.colors.BOS_BULLISH,
        shape: isDown ? 'arrowDown' : 'arrowUp',
        text: isDown ? 'BOS ↓' : 'BOS ↑',
        size: 2,
      });
    } else if (ev.type === 'REVERSAL' && config.showReversals) {
      const isUp = ev.direction === 'UP';
      const key = `reversal_${ev.time}_${ev.direction}`;
      markerMap.set(key, {
        time: ev.time as UTCTimestamp,
        position: isUp ? 'belowBar' : 'aboveBar',
        color: isUp ? config.colors.REVERSAL_BULLISH : config.colors.REVERSAL_BEARISH,
        shape: 'circle',
        text: isUp ? 'REVERSAL ↑' : 'REVERSAL ↓',
        size: 2,
      });
    }
  }

  // Return markers sorted strictly chronologically (required by Lightweight Charts)
  return Array.from(markerMap.values()).sort(
    (a, b) => (a.time as number) - (b.time as number)
  );
}

