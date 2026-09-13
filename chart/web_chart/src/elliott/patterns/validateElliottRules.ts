import { Pivot, RuleValidationResult } from '../types/elliott';

/**
 * Validates the core mathematical Elliott Wave rules for an impulse candidate:
 * 1. Wave 2 cannot retrace beyond the beginning of Wave 1 (P2 > P0 bullish, P2 < P0 bearish)
 * 2. Wave 3 cannot be the shortest among Waves 1, 3, and 5
 * 3. Wave 4 should not overlap Wave 1 (configurable for leading/ending diagonals)
 */
export function validateElliottRules(
  pivots: [Pivot, Pivot, Pivot, Pivot, Pivot, Pivot],
  direction: 'bullish' | 'bearish',
  allowDiagonalOverlap: boolean = false,
  diagonalTolerancePct: number = 0.5
): RuleValidationResult {
  const [p0, p1, p2, p3, p4, p5] = pivots;

  const wave1Length = Math.abs(p1.price - p0.price);
  const wave2Length = Math.abs(p2.price - p1.price);
  const wave3Length = Math.abs(p3.price - p2.price);
  const wave4Length = Math.abs(p4.price - p3.price);
  const wave5Length = Math.abs(p5.price - p4.price);

  const failedRules: string[] = [];

  // -------------------------------------------------------------
  // RULE 1: Wave 2 cannot retrace beyond the beginning of Wave 1
  // -------------------------------------------------------------
  let rule1Passed = false;
  let rule1Details = '';

  if (direction === 'bullish') {
    rule1Passed = p2.price > p0.price;
    rule1Details = rule1Passed
      ? `Wave 2 low (${p2.price.toFixed(2)}) is strictly above Wave 1 start (${p0.price.toFixed(2)})`
      : `Wave 2 low (${p2.price.toFixed(2)}) broke below Wave 1 start (${p0.price.toFixed(2)})`;
  } else {
    rule1Passed = p2.price < p0.price;
    rule1Details = rule1Passed
      ? `Wave 2 high (${p2.price.toFixed(2)}) is strictly below Wave 1 start (${p0.price.toFixed(2)})`
      : `Wave 2 high (${p2.price.toFixed(2)}) broke above Wave 1 start (${p0.price.toFixed(2)})`;
  }

  if (!rule1Passed) {
    failedRules.push('Rule 1: Wave 2 retraced beyond Wave 1 start');
  }

  // -------------------------------------------------------------
  // RULE 2: Wave 3 cannot be the shortest impulse wave
  // -------------------------------------------------------------
  const minOtherWaves = Math.min(wave1Length, wave5Length);
  const rule2Passed = wave3Length >= minOtherWaves * 0.999; // Floating point precision tolerance
  const rule2Details = rule2Passed
    ? `Wave 3 length (${wave3Length.toFixed(2)}) is not the shortest (W1: ${wave1Length.toFixed(2)}, W5: ${wave5Length.toFixed(2)})`
    : `Wave 3 length (${wave3Length.toFixed(2)}) is shorter than both W1 (${wave1Length.toFixed(2)}) and W5 (${wave5Length.toFixed(2)})`;

  if (!rule2Passed) {
    failedRules.push('Rule 2: Wave 3 is the shortest impulse wave');
  }

  // -------------------------------------------------------------
  // RULE 3: Wave 4 should not overlap Wave 1 (unless diagonal)
  // -------------------------------------------------------------
  let rule3Passed = false;
  let rule3Details = '';

  if (direction === 'bullish') {
    if (allowDiagonalOverlap) {
      // In leading/ending diagonals, overlap is permitted within reasonable bounds
      const maxPenetration = wave1Length * (1 + diagonalTolerancePct / 100);
      rule3Passed = p4.price > p0.price && p4.price >= p1.price - maxPenetration * 0.5;
      rule3Details = rule3Passed
        ? `Wave 4 low (${p4.price.toFixed(2)}) overlap with Wave 1 (${p1.price.toFixed(2)}) allowed (Diagonal Mode)`
        : `Wave 4 low (${p4.price.toFixed(2)}) violated diagonal boundary (${p0.price.toFixed(2)})`;
    } else {
      rule3Passed = p4.price > p1.price;
      rule3Details = rule3Passed
        ? `Wave 4 low (${p4.price.toFixed(2)}) is above Wave 1 high (${p1.price.toFixed(2)})`
        : `Wave 4 low (${p4.price.toFixed(2)}) overlapped Wave 1 high (${p1.price.toFixed(2)})`;
    }
  } else {
    if (allowDiagonalOverlap) {
      const maxPenetration = wave1Length * (1 + diagonalTolerancePct / 100);
      rule3Passed = p4.price < p0.price && p4.price <= p1.price + maxPenetration * 0.5;
      rule3Details = rule3Passed
        ? `Wave 4 high (${p4.price.toFixed(2)}) overlap with Wave 1 (${p1.price.toFixed(2)}) allowed (Diagonal Mode)`
        : `Wave 4 high (${p4.price.toFixed(2)}) violated diagonal boundary (${p0.price.toFixed(2)})`;
    } else {
      rule3Passed = p4.price < p1.price;
      rule3Details = rule3Passed
        ? `Wave 4 high (${p4.price.toFixed(2)}) is below Wave 1 low (${p1.price.toFixed(2)})`
        : `Wave 4 high (${p4.price.toFixed(2)}) overlapped Wave 1 low (${p1.price.toFixed(2)})`;
    }
  }

  if (!rule3Passed) {
    failedRules.push('Rule 3: Wave 4 overlaps Wave 1 territory');
  }

  // Also verify general progression: P3 must exceed P1, P5 must exceed P4 in direction
  let progressionValid = true;
  if (direction === 'bullish') {
    if (p3.price <= p1.price || p5.price <= p3.price * 0.98) {
      progressionValid = false;
      failedRules.push('Progression: Bullish impulse peaks must advance upward');
    }
  } else {
    if (p3.price >= p1.price || p5.price >= p3.price * 1.02) {
      progressionValid = false;
      failedRules.push('Progression: Bearish impulse troughs must advance downward');
    }
  }

  const allRulesPassed = rule1Passed && rule2Passed && rule3Passed && progressionValid;

  return {
    rule1Passed,
    rule1Details,
    rule2Passed,
    rule2Details,
    rule3Passed,
    rule3Details,
    allRulesPassed,
    failedRules,
  };
}

