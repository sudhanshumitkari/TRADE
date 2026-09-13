import {
  Pivot,
  ElliottCorrectivePattern,
  WaveDegree,
  WaveSegment,
} from '../types/elliott';
import { calculateCorrectiveFibonacciRatios } from './calculateFibonacciRatios';
import { calculateCorrectivePatternScore } from './calculatePatternScore';

const ABC_COLORS = {
  waveA: '#e53935', // Red
  waveB: '#ffd600', // Yellow
  waveC: '#b71c1c', // Dark Red
};

/**
 * Detects 3-wave ABC corrective patterns (Start -> A -> B -> C).
 */
export function detectCorrectiveWaves(
  pivots: Pivot[],
  degree: WaveDegree = 'intermediate',
  minConfidence: number = 50
): ElliottCorrectivePattern[] {
  if (!pivots || pivots.length < 4) {
    return [];
  }

  const patterns: ElliottCorrectivePattern[] = [];
  const n = pivots.length;

  for (let i = 0; i <= n - 4; i++) {
    const p0 = pivots[i];
    const pA = pivots[i + 1];
    const pB = pivots[i + 2];
    const pC = pivots[i + 3];

    // Bullish correction follows a top (p0 is high, A is low, B is high, C is low)
    const isBullishCorrection =
      p0.type === 'high' && pA.type === 'low' && pB.type === 'high' && pC.type === 'low';

    // Bearish correction follows a bottom (p0 is low, A is high, B is low, C is high)
    const isBearishCorrection =
      p0.type === 'low' && pA.type === 'high' && pB.type === 'low' && pC.type === 'high';

    if (!isBullishCorrection && !isBearishCorrection) {
      continue;
    }

    const direction = isBullishCorrection ? 'bullish' : 'bearish';

    // Wave B cannot retrace past start of Wave A
    if (isBullishCorrection && pB.price >= p0.price) continue;
    if (isBearishCorrection && pB.price <= p0.price) continue;

    const candidatePivots: [Pivot, Pivot, Pivot, Pivot] = [p0, pA, pB, pC];

    const fibMetrics = calculateCorrectiveFibonacciRatios(candidatePivots);
    const scoreBreakdown = calculateCorrectivePatternScore(fibMetrics, candidatePivots, direction);

    if (scoreBreakdown.totalScore < minConfidence) {
      continue;
    }

    const wALen = Math.abs(pA.price - p0.price);
    const wBLen = Math.abs(pB.price - pA.price);
    const wCLen = Math.abs(pC.price - pB.price);

    const segments: WaveSegment[] = [
      {
        name: 'Wave A',
        startIndex: p0.index,
        endIndex: pA.index,
        startTime: p0.time,
        endTime: pA.time,
        startPrice: p0.price,
        endPrice: pA.price,
        length: wALen,
        priceDelta: pA.price - p0.price,
        durationCandles: Math.abs(pA.index - p0.index),
        color: ABC_COLORS.waveA,
      },
      {
        name: 'Wave B',
        startIndex: pA.index,
        endIndex: pB.index,
        startTime: pA.time,
        endTime: pB.time,
        startPrice: pA.price,
        endPrice: pB.price,
        length: wBLen,
        priceDelta: pB.price - pA.price,
        durationCandles: Math.abs(pB.index - pA.index),
        color: ABC_COLORS.waveB,
      },
      {
        name: 'Wave C',
        startIndex: pB.index,
        endIndex: pC.index,
        startTime: pB.time,
        endTime: pC.time,
        startPrice: pB.price,
        endPrice: pC.price,
        length: wCLen,
        priceDelta: pC.price - pB.price,
        durationCandles: Math.abs(pC.index - pB.index),
        color: ABC_COLORS.waveC,
      },
    ];

    const id = `corrective_${direction}_${degree}_${p0.index}_${pC.index}`;

    patterns.push({
      id,
      type: isBullishCorrection ? 'Bullish ABC Correction' : 'Bearish ABC Correction',
      direction,
      degree,
      pivots: candidatePivots,
      waveLengths: {
        waveA: wALen,
        waveB: wBLen,
        waveC: wCLen,
        total: wALen + wBLen + wCLen,
      },
      fibonacciRatios: fibMetrics,
      validation: {
        rulePassed: scoreBreakdown.ruleScore >= 30,
        details: isBullishCorrection
          ? `Wave B (${pB.price.toFixed(2)}) remained below start (${p0.price.toFixed(2)})`
          : `Wave B (${pB.price.toFixed(2)}) remained above start (${p0.price.toFixed(2)})`,
      },
      confidenceScore: scoreBreakdown.totalScore,
      scoreBreakdown,
      segments,
    });
  }

  return patterns;
}

