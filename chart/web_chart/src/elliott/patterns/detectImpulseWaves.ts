import {
  Pivot,
  ElliottImpulsePattern,
  WaveDegree,
  WaveSegment,
} from '../types/elliott';
import { ValidatedCandle } from '../data/prepareData';
import { validateElliottRules } from './validateElliottRules';
import { calculateFibonacciRatios } from './calculateFibonacciRatios';
import { calculatePatternScore } from './calculatePatternScore';

const BULLISH_WAVE_COLORS = {
  wave1: '#089981', // Green
  wave2: '#f23645', // Red
  wave3: '#2962ff', // Bright Blue / Green
  wave4: '#ff9800', // Orange
  wave5: '#9c27b0', // Purple
};

const BEARISH_WAVE_COLORS = {
  wave1: '#f23645', // Red
  wave2: '#089981', // Green
  wave3: '#d50000', // Crimson Red
  wave4: '#ffb300', // Amber
  wave5: '#e91e63', // Magenta
};

/**
 * Searches and validates all 5-wave Elliott Impulse candidate patterns (P0 -> P1 -> P2 -> P3 -> P4 -> P5)
 * across detected swing pivots with early rejection of invalid paths.
 */
export function detectImpulseWaves(
  pivots: Pivot[],
  degree: WaveDegree = 'intermediate',
  allowDiagonalOverlap: boolean = false,
  minConfidence: number = 50,
  candles?: ValidatedCandle[]
): ElliottImpulsePattern[] {
  if (!pivots || pivots.length < 6) {
    return [];
  }

  const patterns: ElliottImpulsePattern[] = [];
  const n = pivots.length;

  // Iterate over possible starting pivots P0
  for (let i = 0; i <= n - 6; i++) {
    const p0 = pivots[i];
    const p1 = pivots[i + 1];
    const p2 = pivots[i + 2];
    const p3 = pivots[i + 3];
    const p4 = pivots[i + 4];
    const p5 = pivots[i + 5];

    // Determine candidate direction
    const isBullish =
      p0.type === 'low' &&
      p1.type === 'high' &&
      p2.type === 'low' &&
      p3.type === 'high' &&
      p4.type === 'low' &&
      p5.type === 'high';

    const isBearish =
      p0.type === 'high' &&
      p1.type === 'low' &&
      p2.type === 'high' &&
      p3.type === 'low' &&
      p4.type === 'high' &&
      p5.type === 'low';

    if (!isBullish && !isBearish) {
      continue;
    }

    const direction = isBullish ? 'bullish' : 'bearish';

    // Early rejection 1: P2 vs P0
    if (isBullish && p2.price <= p0.price) continue;
    if (isBearish && p2.price >= p0.price) continue;

    // Early rejection 2: Directional advancement
    if (isBullish && (p3.price <= p1.price || p5.price <= p3.price * 0.95)) continue;
    if (isBearish && (p3.price >= p1.price || p5.price >= p3.price * 1.05)) continue;

    const candidatePivots: [Pivot, Pivot, Pivot, Pivot, Pivot, Pivot] = [p0, p1, p2, p3, p4, p5];

    // Step 1: Validate mathematical Elliott rules
    const validation = validateElliottRules(candidatePivots, direction, allowDiagonalOverlap);

    // Step 2: Calculate Fibonacci relationships
    const fibMetrics = calculateFibonacciRatios(candidatePivots);

    // Step 3: Calculate confidence score
    const scoreBreakdown = calculatePatternScore(validation, fibMetrics, candidatePivots, candles);

    if (scoreBreakdown.totalScore < minConfidence) {
      continue;
    }

    // Calculate wave metrics
    const w1Len = Math.abs(p1.price - p0.price);
    const w2Len = Math.abs(p2.price - p1.price);
    const w3Len = Math.abs(p3.price - p2.price);
    const w4Len = Math.abs(p4.price - p3.price);
    const w5Len = Math.abs(p5.price - p4.price);
    const totalLen = w1Len + w2Len + w3Len + w4Len + w5Len;

    const d1 = Math.abs(p1.index - p0.index);
    const d2 = Math.abs(p2.index - p1.index);
    const d3 = Math.abs(p3.index - p2.index);
    const d4 = Math.abs(p4.index - p3.index);
    const d5 = Math.abs(p5.index - p4.index);
    const totalDur = d1 + d2 + d3 + d4 + d5;

    const colors = isBullish ? BULLISH_WAVE_COLORS : BEARISH_WAVE_COLORS;

    const segments: WaveSegment[] = [
      {
        name: 'Wave 1',
        startIndex: p0.index,
        endIndex: p1.index,
        startTime: p0.time,
        endTime: p1.time,
        startPrice: p0.price,
        endPrice: p1.price,
        length: w1Len,
        priceDelta: p1.price - p0.price,
        durationCandles: d1,
        color: colors.wave1,
      },
      {
        name: 'Wave 2',
        startIndex: p1.index,
        endIndex: p2.index,
        startTime: p1.time,
        endTime: p2.time,
        startPrice: p1.price,
        endPrice: p2.price,
        length: w2Len,
        priceDelta: p2.price - p1.price,
        durationCandles: d2,
        color: colors.wave2,
      },
      {
        name: 'Wave 3',
        startIndex: p2.index,
        endIndex: p3.index,
        startTime: p2.time,
        endTime: p3.time,
        startPrice: p2.price,
        endPrice: p3.price,
        length: w3Len,
        priceDelta: p3.price - p2.price,
        durationCandles: d3,
        color: colors.wave3,
      },
      {
        name: 'Wave 4',
        startIndex: p3.index,
        endIndex: p4.index,
        startTime: p3.time,
        endTime: p4.time,
        startPrice: p3.price,
        endPrice: p4.price,
        length: w4Len,
        priceDelta: p4.price - p3.price,
        durationCandles: d4,
        color: colors.wave4,
      },
      {
        name: 'Wave 5',
        startIndex: p4.index,
        endIndex: p5.index,
        startTime: p4.time,
        endTime: p5.time,
        startPrice: p4.price,
        endPrice: p5.price,
        length: w5Len,
        priceDelta: p5.price - p4.price,
        durationCandles: d5,
        color: colors.wave5,
      },
    ];

    const patternId = `impulse_${direction}_${degree}_${p0.index}_${p5.index}`;

    patterns.push({
      id: patternId,
      type: isBullish ? 'Bullish Impulse' : 'Bearish Impulse',
      direction,
      degree,
      pivots: candidatePivots,
      waveLengths: {
        wave1: w1Len,
        wave2: w2Len,
        wave3: w3Len,
        wave4: w4Len,
        wave5: w5Len,
        total: totalLen,
      },
      waveDurations: {
        wave1: d1,
        wave2: d2,
        wave3: d3,
        wave4: d4,
        wave5: d5,
        total: totalDur,
      },
      fibonacciRatios: fibMetrics,
      validation,
      scoreBreakdown,
      confidenceScore: scoreBreakdown.totalScore,
      segments,
    });
  }

  return patterns;
}

