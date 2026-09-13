import { Pivot, FibonacciMetrics, CorrectiveFibonacciMetrics } from '../types/elliott';

export const FIBONACCI_LEVELS = {
  WAVE_2_RETRACEMENT: [0.236, 0.382, 0.5, 0.618, 0.786],
  WAVE_3_EXTENSION: [1.0, 1.272, 1.618, 2.0, 2.618, 3.236],
  WAVE_4_RETRACEMENT: [0.236, 0.382, 0.5, 0.618],
  WAVE_5_TO_WAVE_1: [0.618, 1.0, 1.272, 1.618],
  WAVE_5_TO_WAVE_03: [0.382, 0.5, 0.618],
  CORRECTIVE_B_RETRACEMENT: [0.382, 0.5, 0.618, 0.786],
  CORRECTIVE_C_EXTENSION: [0.618, 1.0, 1.272, 1.618],
};

/**
 * Calculates distance to the nearest target Fibonacci ratio in a set.
 */
export function findNearestFibonacci(
  value: number,
  levels: number[]
): { nearest: number; distance: number; distancePercent: number } {
  if (levels.length === 0 || value <= 0) {
    return { nearest: 1, distance: Math.abs(value - 1), distancePercent: 1 };
  }

  let nearest = levels[0];
  let minDistance = Math.abs(value - levels[0]);

  for (let i = 1; i < levels.length; i++) {
    const d = Math.abs(value - levels[i]);
    if (d < minDistance) {
      minDistance = d;
      nearest = levels[i];
    }
  }

  const distancePercent = minDistance / (nearest || 1);
  return { nearest, distance: minDistance, distancePercent };
}

/**
 * Calculates all Fibonacci ratios and distances for an impulse 5-wave candidate.
 */
export function calculateFibonacciRatios(
  pivots: [Pivot, Pivot, Pivot, Pivot, Pivot, Pivot]
): FibonacciMetrics {
  const [p0, p1, p2, p3, p4, p5] = pivots;

  const w1Len = Math.max(0.0001, Math.abs(p1.price - p0.price));
  const w2Len = Math.abs(p2.price - p1.price);
  const w3Len = Math.max(0.0001, Math.abs(p3.price - p2.price));
  const w4Len = Math.abs(p4.price - p3.price);
  const w5Len = Math.abs(p5.price - p4.price);
  const w03Len = Math.max(0.0001, Math.abs(p3.price - p0.price));

  // Actual calculated ratios
  const wave2Retracement = Number((w2Len / w1Len).toFixed(4));
  const wave3Extension = Number((w3Len / w1Len).toFixed(4));
  const wave4Retracement = Number((w4Len / w3Len).toFixed(4));
  const wave5ToWave1 = Number((w5Len / w1Len).toFixed(4));
  const wave5ToWave03 = Number((w5Len / w03Len).toFixed(4));

  // Find nearest fib levels and distances
  const w2Fib = findNearestFibonacci(wave2Retracement, FIBONACCI_LEVELS.WAVE_2_RETRACEMENT);
  const w3Fib = findNearestFibonacci(wave3Extension, FIBONACCI_LEVELS.WAVE_3_EXTENSION);
  const w4Fib = findNearestFibonacci(wave4Retracement, FIBONACCI_LEVELS.WAVE_4_RETRACEMENT);
  const w5Fib = findNearestFibonacci(wave5ToWave1, FIBONACCI_LEVELS.WAVE_5_TO_WAVE_1);

  return {
    wave2Retracement,
    wave3Extension,
    wave4Retracement,
    wave5ToWave1,
    wave5ToWave03,

    wave2Distance: w2Fib.distance,
    wave3Distance: w3Fib.distance,
    wave4Distance: w4Fib.distance,
    wave5Distance: w5Fib.distance,

    nearestWave2Fib: w2Fib.nearest,
    nearestWave3Fib: w3Fib.nearest,
    nearestWave4Fib: w4Fib.nearest,
    nearestWave5Fib: w5Fib.nearest,
  };
}

/**
 * Calculates Fibonacci ratios for an ABC corrective wave structure.
 */
export function calculateCorrectiveFibonacciRatios(
  pivots: [Pivot, Pivot, Pivot, Pivot]
): CorrectiveFibonacciMetrics {
  const [p0, pA, pB, pC] = pivots;

  const wALen = Math.max(0.0001, Math.abs(pA.price - p0.price));
  const wBLen = Math.abs(pB.price - pA.price);
  const wCLen = Math.abs(pC.price - pB.price);

  const waveBRetracement = Number((wBLen / wALen).toFixed(4));
  const waveCExtension = Number((wCLen / wALen).toFixed(4));

  const bFib = findNearestFibonacci(waveBRetracement, FIBONACCI_LEVELS.CORRECTIVE_B_RETRACEMENT);
  const cFib = findNearestFibonacci(waveCExtension, FIBONACCI_LEVELS.CORRECTIVE_C_EXTENSION);

  return {
    waveBRetracement,
    waveCExtension,
    waveBDistance: bFib.distance,
    waveCDistance: cFib.distance,
    nearestWaveBFib: bFib.nearest,
    nearestWaveCFib: cFib.nearest,
  };
}

