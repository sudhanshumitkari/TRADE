import {
  FibonacciMetrics,
  RuleValidationResult,
  PatternScoreBreakdown,
  Pivot,
  CorrectiveFibonacciMetrics,
} from '../types/elliott';
import { ValidatedCandle } from '../data/prepareData';

/**
 * Helper to compute exponential decay score based on distance to standard ratio.
 * Distance of 0 gives maxScore, distance of tolerance gives 50% maxScore.
 */
function scoreProximity(distance: number, tolerance: number, maxScore: number): number {
  if (distance <= 0) return maxScore;
  const decayFactor = Math.LN2 / tolerance;
  const score = maxScore * Math.exp(-decayFactor * distance);
  return Math.max(0, Math.min(maxScore, score));
}

/**
 * Computes average volume in the candle range between startIndex and endIndex.
 */
function getAverageVolume(
  candles: ValidatedCandle[],
  startIndex: number,
  endIndex: number
): number {
  if (!candles || candles.length === 0 || startIndex < 0 || endIndex < startIndex) {
    return 0;
  }
  const slice = candles.slice(startIndex, endIndex + 1);
  if (slice.length === 0) return 0;
  const sum = slice.reduce((acc, c) => acc + (c.volume || 0), 0);
  return sum / slice.length;
}

/**
 * Calculates a comprehensive 0-100 confidence score for an Elliott Impulse 5-wave structure.
 */
export function calculatePatternScore(
  validation: RuleValidationResult,
  fibMetrics: FibonacciMetrics,
  pivots: [Pivot, Pivot, Pivot, Pivot, Pivot, Pivot],
  candles?: ValidatedCandle[]
): PatternScoreBreakdown {
  const [p0, p1, p2, p3, p4, p5] = pivots;

  // -------------------------------------------------------------
  // 1. Rule Validation Score (Max 40 pts)
  // -------------------------------------------------------------
  let ruleScore = 0;
  if (validation.rule1Passed) ruleScore += 15;
  if (validation.rule2Passed) ruleScore += 15;
  if (validation.rule3Passed) ruleScore += 10;

  // If hard rules failed, penalize severely
  if (!validation.allRulesPassed) {
    ruleScore = Math.min(ruleScore, 15);
  }

  // -------------------------------------------------------------
  // 2. Fibonacci Proximity Score (Max 30 pts)
  // -------------------------------------------------------------
  const w2Score = scoreProximity(fibMetrics.wave2Distance, 0.08, 8);
  const w3Score = scoreProximity(fibMetrics.wave3Distance, 0.15, 10);
  const w4Score = scoreProximity(fibMetrics.wave4Distance, 0.08, 6);
  const w5Score = scoreProximity(fibMetrics.wave5Distance, 0.12, 6);

  const fibonacciScore = Number((w2Score + w3Score + w4Score + w5Score).toFixed(1));

  // -------------------------------------------------------------
  // 3. Wave Proportionality & Alternation (Max 15 pts)
  // -------------------------------------------------------------
  let proportionalityScore = 0;
  const w1Len = Math.abs(p1.price - p0.price);
  const w2Len = Math.abs(p2.price - p1.price);
  const w3Len = Math.abs(p3.price - p2.price);
  const w4Len = Math.abs(p4.price - p3.price);
  const w5Len = Math.abs(p5.price - p4.price);

  // Bonus if Wave 3 is the longest impulse wave (classic Elliott Wave)
  if (w3Len > w1Len && w3Len > w5Len) {
    proportionalityScore += 8;
  } else if (w3Len >= w1Len || w3Len >= w5Len) {
    proportionalityScore += 4;
  }

  // Alternation between Wave 2 and Wave 4 (sharp vs shallow/complex)
  const w2Depth = w2Len / (w1Len || 1);
  const w4Depth = w4Len / (w3Len || 1);
  if (Math.abs(w2Depth - w4Depth) >= 0.12) {
    proportionalityScore += 4; // Clear alternation
  } else {
    proportionalityScore += 2;
  }

  // Wave 5 is neither micro nor excessively huge
  if (w5Len >= w1Len * 0.4 && w5Len <= (w1Len + w3Len) * 1.2) {
    proportionalityScore += 3;
  }

  // -------------------------------------------------------------
  // 4. Volume Confirmation (Max 10 pts)
  // -------------------------------------------------------------
  let volumeScore = 5; // default reasonable middle if no volume data
  if (candles && candles.length > 0) {
    const v1 = getAverageVolume(candles, p0.index, p1.index);
    const v3 = getAverageVolume(candles, p2.index, p3.index);
    const v5 = getAverageVolume(candles, p4.index, p5.index);

    if (v3 > 0 && v1 > 0) {
      if (v3 > v1 * 1.1) {
        volumeScore = 6; // Wave 3 highest volume
        if (v5 > 0 && v5 < v3) {
          volumeScore += 4; // Wave 5 volume divergence / deceleration
        } else {
          volumeScore += 2;
        }
      } else {
        volumeScore = 4;
      }
    }
  }

  // -------------------------------------------------------------
  // 5. Time Duration Proportionality (Max 5 pts)
  // -------------------------------------------------------------
  let timeScore = 0;
  const d1 = Math.max(1, p1.index - p0.index);
  const d2 = Math.max(1, p2.index - p1.index);
  const d3 = Math.max(1, p3.index - p2.index);
  const d4 = Math.max(1, p4.index - p3.index);
  const d5 = Math.max(1, p5.index - p4.index);

  // Wave 3 typically takes sufficient time
  if (d3 >= d1 * 0.7) timeScore += 2;
  // Correction durations reasonable
  if (d2 <= d1 * 2.5 && d4 <= d3 * 2.5) timeScore += 2;
  if (d5 >= 2) timeScore += 1;

  const rawTotal = ruleScore + fibonacciScore + proportionalityScore + volumeScore + timeScore;
  const totalScore = Math.max(0, Math.min(100, Math.round(rawTotal)));

  let classification: PatternScoreBreakdown['classification'] = 'Moderate Elliott Wave Pattern';
  if (!validation.allRulesPassed || totalScore < 40) {
    classification = 'Invalid Pattern';
  } else if (totalScore >= 85) {
    classification = 'Exceptional Elliott Wave Pattern';
  } else if (totalScore >= 70) {
    classification = 'Strong Elliott Wave Pattern';
  } else if (totalScore >= 50) {
    classification = 'Moderate Elliott Wave Pattern';
  } else {
    classification = 'Weak Elliott Wave Pattern';
  }

  return {
    ruleScore,
    fibonacciScore,
    proportionalityScore,
    volumeScore,
    timeScore,
    totalScore,
    classification,
  };
}

/**
 * Calculates confidence score for an ABC Corrective structure.
 */
export function calculateCorrectivePatternScore(
  fibMetrics: CorrectiveFibonacciMetrics,
  pivots: [Pivot, Pivot, Pivot, Pivot],
  direction: 'bullish' | 'bearish'
): PatternScoreBreakdown {
  const [p0, pA, pB, pC] = pivots;

  // Rule Score (Max 40): B cannot fully retrace A, C must extend past A
  let ruleScore = 0;
  const rulePassed =
    direction === 'bullish'
      ? pB.price < p0.price && pC.price < pA.price
      : pB.price > p0.price && pC.price > pA.price;

  if (rulePassed) {
    ruleScore = 40;
  } else {
    ruleScore = 15;
  }

  // Fibonacci Score (Max 40)
  const bScore = scoreProximity(fibMetrics.waveBDistance, 0.1, 20);
  const cScore = scoreProximity(fibMetrics.waveCDistance, 0.15, 20);
  const fibonacciScore = Number((bScore + cScore).toFixed(1));

  // Symmetry & Time Score (Max 20)
  let proportionalityScore = 15;
  const wALen = Math.abs(pA.price - p0.price);
  const wCLen = Math.abs(pC.price - pB.price);
  if (Math.abs(wALen - wCLen) / (wALen || 1) <= 0.25) {
    proportionalityScore = 20; // Classic equality A = C
  }

  const rawTotal = ruleScore + fibonacciScore + proportionalityScore;
  const totalScore = Math.max(0, Math.min(100, Math.round(rawTotal)));

  let classification: PatternScoreBreakdown['classification'] = 'Moderate Elliott Wave Pattern';
  if (!rulePassed || totalScore < 40) {
    classification = 'Invalid Pattern';
  } else if (totalScore >= 80) {
    classification = 'Strong Elliott Wave Pattern';
  } else if (totalScore >= 60) {
    classification = 'Moderate Elliott Wave Pattern';
  } else {
    classification = 'Weak Elliott Wave Pattern';
  }

  return {
    ruleScore,
    fibonacciScore,
    proportionalityScore,
    volumeScore: 0,
    timeScore: 0,
    totalScore,
    classification,
  };
}

