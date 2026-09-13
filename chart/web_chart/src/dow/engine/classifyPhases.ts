import { CandleData } from '../../types/chart';
import {
  DowPhase,
  DowTrendState,
  DowVolumeStats,
  DowTimeframePerspective,
  SwingPoint,
} from '../types/dow';

/**
 * Computes volume confirmation metrics, relative volume, SMA volume,
 * and classifies heuristic Dow Theory market phases (Accumulation, Markup, Distribution, Markdown).
 */
export function calculateVolumeStats(
  candles: CandleData[],
  volumePeriod: number = 20,
  volumeThreshold: number = 1.5
): DowVolumeStats {
  if (!candles || candles.length === 0) {
    return {
      smaVolume: 0,
      currentVolume: 0,
      relativeVolume: 1.0,
      isConfirmed: false,
      hasBreakoutVolume: false,
    };
  }

  const n = candles.length;
  const currentVolume = candles[n - 1].volume || 0;

  const count = Math.min(n, volumePeriod);
  let volSum = 0;
  for (let i = n - count; i < n; i++) {
    volSum += candles[i].volume || 0;
  }

  const smaVolume = count > 0 ? volSum / count : currentVolume;
  const relativeVolume = smaVolume > 0 ? currentVolume / smaVolume : 1.0;
  const isConfirmed = relativeVolume > 1.0;
  const hasBreakoutVolume = relativeVolume >= volumeThreshold;

  return {
    smaVolume: Math.round(smaVolume),
    currentVolume: Math.round(currentVolume),
    relativeVolume: Number(relativeVolume.toFixed(2)),
    isConfirmed,
    hasBreakoutVolume,
  };
}

/**
 * Heuristic Dow Theory phase classification.
 * Note: Dow Theory phases are heuristic and represent market cycle regimes.
 */
export function classifyDowPhase(
  trend: DowTrendState,
  swings: SwingPoint[],
  volumeStats: DowVolumeStats
): DowPhase {
  if (!swings || swings.length < 3) {
    return 'UNKNOWN';
  }

  if (trend === 'BULLISH') {
    return 'MARKUP';
  }

  if (trend === 'BEARISH') {
    return 'MARKDOWN';
  }

  // If in TRANSITION or NEUTRAL, inspect recent swing characteristics
  const recent = swings.slice(-4);
  let highCount = 0;
  let lowCount = 0;
  let higherLowsCount = 0;
  let lowerHighsCount = 0;

  for (let i = 1; i < recent.length; i++) {
    if (recent[i].type === 'HIGH') {
      highCount++;
      const prevH = recent.slice(0, i).reverse().find(s => s.type === 'HIGH');
      if (prevH && recent[i].price < prevH.price) lowerHighsCount++;
    } else {
      lowCount++;
      const prevL = recent.slice(0, i).reverse().find(s => s.type === 'LOW');
      if (prevL && recent[i].price > prevL.price) higherLowsCount++;
    }
  }

  if (lowerHighsCount > 0 && trend === 'TRANSITION') {
    return 'DISTRIBUTION';
  }

  if (higherLowsCount > 0 && trend === 'TRANSITION') {
    return 'ACCUMULATION';
  }

  if (trend === 'NEUTRAL') {
    return volumeStats.relativeVolume < 0.85 ? 'ACCUMULATION' : 'DISTRIBUTION';
  }

  return 'UNKNOWN';
}

/**
 * Estimates multi-timeframe perspectives:
 * Primary (broader lookback / whole dataset),
 * Secondary (intermediate half-span),
 * Minor (recent candles).
 */
export function deriveTimeframePerspective(
  trend: DowTrendState,
  swings: SwingPoint[]
): DowTimeframePerspective {
  if (!swings || swings.length < 4) {
    return {
      primary: trend,
      secondary: trend,
      minor: trend,
    };
  }

  // Minor trend is the immediate last 2 swings
  const last2 = swings.slice(-2);
  let minor: DowTrendState = 'NEUTRAL';
  if (last2.length === 2) {
    if (last2[1].classification === 'HH' || last2[1].classification === 'HL') {
      minor = 'BULLISH';
    } else if (last2[1].classification === 'LH' || last2[1].classification === 'LL') {
      minor = 'BEARISH';
    }
  }

  // Secondary trend is the last 6 swings
  const last6 = swings.slice(-6);
  let secondary: DowTrendState = trend;
  const bullPoints = last6.filter(s => s.classification === 'HH' || s.classification === 'HL').length;
  const bearPoints = last6.filter(s => s.classification === 'LH' || s.classification === 'LL').length;
  if (bullPoints > bearPoints && bullPoints >= 2) secondary = 'BULLISH';
  else if (bearPoints > bullPoints && bearPoints >= 2) secondary = 'BEARISH';
  else secondary = 'TRANSITION';

  return {
    primary: trend,
    secondary,
    minor,
  };
}

