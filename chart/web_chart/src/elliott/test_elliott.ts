import {
  prepareData,
  detectPivots,
  detectImpulseWaves,
  detectCorrectiveWaves,
  validateElliottRules,
  calculateFibonacciRatios,
  calculatePatternScore,
  ElliottWaveAnalyzer,
  Pivot,
} from './index';
import { CandleData } from '../types/chart';

function assert(condition: boolean, message: string) {
  if (!condition) {
    console.error(`❌ Assertion Failed: ${message}`);
    throw new Error(`Assertion Failed: ${message}`);
  } else {
    console.log(`✓ ${message}`);
  }
}

console.log('====================================================');
console.log('🧪 RUNNING ELLIOTT WAVE MATHEMATICAL TEST SUITE');
console.log('====================================================');

// -------------------------------------------------------------
// Test 1: Mathematical Rule Validations
// -------------------------------------------------------------
console.log('\n--- 1. Testing Mathematical Rule Validations ---');

const classicBullishPivots: [Pivot, Pivot, Pivot, Pivot, Pivot, Pivot] = [
  { index: 0, time: 1000, price: 100, type: 'low' },
  { index: 10, time: 1010, price: 120, type: 'high' },
  { index: 20, time: 1020, price: 110, type: 'low' },
  { index: 35, time: 1035, price: 155, type: 'high' },
  { index: 45, time: 1045, price: 135, type: 'low' },
  { index: 60, time: 1060, price: 170, type: 'high' },
];

const bullishRules = validateElliottRules(classicBullishPivots, 'bullish', false);
assert(bullishRules.allRulesPassed, 'Classic Bullish 5-Wave must pass all Elliott rules');
assert(bullishRules.rule1Passed, 'Rule 1: Wave 2 (110) > Wave 1 start (100) must pass');
assert(bullishRules.rule2Passed, 'Rule 2: Wave 3 (45 pts) is longest, not shortest');
assert(bullishRules.rule3Passed, 'Rule 3: Wave 4 low (135) > Wave 1 high (120) no overlap');

// Test Rule 1 Violation (P2 < P0)
const rule1ViolationPivots: [Pivot, Pivot, Pivot, Pivot, Pivot, Pivot] = [
  { index: 0, time: 1000, price: 100, type: 'low' },
  { index: 10, time: 1010, price: 120, type: 'high' },
  { index: 20, time: 1020, price: 95, type: 'low' }, // Violation: 95 < 100
  { index: 35, time: 1035, price: 155, type: 'high' },
  { index: 45, time: 1045, price: 135, type: 'low' },
  { index: 60, time: 1060, price: 170, type: 'high' },
];
const r1Res = validateElliottRules(rule1ViolationPivots, 'bullish', false);
assert(!r1Res.rule1Passed, 'Rule 1 must fail when Wave 2 drops below Wave 1 start');
assert(!r1Res.allRulesPassed, 'Overall validation must fail on Rule 1 violation');

// Test Rule 2 Violation (Wave 3 is shortest)
const rule2ViolationPivots: [Pivot, Pivot, Pivot, Pivot, Pivot, Pivot] = [
  { index: 0, time: 1000, price: 100, type: 'low' },
  { index: 10, time: 1010, price: 140, type: 'high' }, // W1 = 40
  { index: 20, time: 1020, price: 125, type: 'low' },
  { index: 35, time: 1035, price: 145, type: 'high' }, // W3 = 20 (shortest)
  { index: 45, time: 1045, price: 142, type: 'low' },
  { index: 60, time: 1060, price: 180, type: 'high' }, // W5 = 38
];
const r2Res = validateElliottRules(rule2ViolationPivots, 'bullish', false);
assert(!r2Res.rule2Passed, 'Rule 2 must fail when Wave 3 is the shortest impulse wave');

// Test Rule 3 Violation (Wave 4 overlaps Wave 1)
const rule3ViolationPivots: [Pivot, Pivot, Pivot, Pivot, Pivot, Pivot] = [
  { index: 0, time: 1000, price: 100, type: 'low' },
  { index: 10, time: 1010, price: 130, type: 'high' }, // W1 High = 130
  { index: 20, time: 1020, price: 115, type: 'low' },
  { index: 35, time: 1035, price: 160, type: 'high' },
  { index: 45, time: 1045, price: 125, type: 'low' }, // W4 Low = 125 < 130 (Overlap!)
  { index: 60, time: 1060, price: 180, type: 'high' },
];
const r3StrictRes = validateElliottRules(rule3ViolationPivots, 'bullish', false);
assert(!r3StrictRes.rule3Passed, 'Rule 3 must fail without diagonal mode on overlap');

const r3DiagRes = validateElliottRules(rule3ViolationPivots, 'bullish', true);
assert(r3DiagRes.rule3Passed, 'Rule 3 must pass when diagonal mode allows overlap');

// -------------------------------------------------------------
// Test 2: Fibonacci Relationships & Confidence Scoring
// -------------------------------------------------------------
console.log('\n--- 2. Testing Fibonacci Ratios and Confidence Scoring ---');

const fibMetrics = calculateFibonacciRatios(classicBullishPivots);
console.log('Fibonacci Ratios:', {
  wave2Retracement: fibMetrics.wave2Retracement, // (120-110)/(120-100) = 0.5 (Exact 50% Fib!)
  wave3Extension: fibMetrics.wave3Extension,     // (155-110)/20 = 2.25
  wave4Retracement: fibMetrics.wave4Retracement, // (155-135)/45 = 0.444
  wave5ToWave1: fibMetrics.wave5ToWave1,         // (170-135)/20 = 1.75
  nearestWave2Fib: fibMetrics.nearestWave2Fib,
  wave2Distance: fibMetrics.wave2Distance,
});

assert(fibMetrics.wave2Retracement === 0.5, 'Wave 2 retracement should be exactly 0.500');
assert(fibMetrics.nearestWave2Fib === 0.5, 'Nearest Fib for Wave 2 should be 0.5');
assert(fibMetrics.wave2Distance < 0.001, 'Wave 2 distance to 0.5 Fib should be 0');

const scoreBreakdown = calculatePatternScore(bullishRules, fibMetrics, classicBullishPivots);
console.log('Score Breakdown:', scoreBreakdown);
assert(scoreBreakdown.totalScore >= 75, 'Classic Bullish pattern score should be >= 75');
assert(
  scoreBreakdown.classification === 'Strong Elliott Wave Pattern' ||
    scoreBreakdown.classification === 'Exceptional Elliott Wave Pattern',
  `Classification should be strong/exceptional: ${scoreBreakdown.classification}`
);

// -------------------------------------------------------------
// Test 3: ABC Corrective Pattern Detection
// -------------------------------------------------------------
console.log('\n--- 3. Testing ABC Corrective Pattern Detection ---');

const correctivePivots: Pivot[] = [
  { index: 60, time: 1060, price: 170, type: 'high' },
  { index: 70, time: 1070, price: 140, type: 'low' },  // Wave A (30 pts down)
  { index: 80, time: 1080, price: 155, type: 'high' }, // Wave B (15 pts up = 50% retrace)
  { index: 95, time: 1095, price: 125, type: 'low' },  // Wave C (30 pts down = 100% ext of A)
];

const correctivePatterns = detectCorrectiveWaves(correctivePivots, 'intermediate', 50);
assert(correctivePatterns.length === 1, 'Should detect 1 valid ABC corrective pattern');
const abc = correctivePatterns[0];
console.log('Detected ABC Pattern:', {
  type: abc.type,
  waveBRetrace: abc.fibonacciRatios.waveBRetracement,
  waveCExtension: abc.fibonacciRatios.waveCExtension,
  confidenceScore: abc.confidenceScore,
});
assert(abc.fibonacciRatios.waveBRetracement === 0.5, 'Wave B retracement should be 0.5 (50%)');
assert(abc.fibonacciRatios.waveCExtension === 1.0, 'Wave C extension should be 1.0 (100%)');
assert(abc.confidenceScore >= 80, 'High quality ABC pattern score should be >= 80');

// -------------------------------------------------------------
// Test 4: End-to-End Synthetic Candle Data Analysis
// -------------------------------------------------------------
console.log('\n--- 4. Testing End-to-End Engine on Synthetic OHLC Series ---');

// Build 120 synthetic candles with an Elliott Wave sequence
const testCandles: CandleData[] = [];
const pricePoints = [
  { bar: 0, p: 100 },
  { bar: 15, p: 120 },
  { bar: 30, p: 110 },
  { bar: 55, p: 160 },
  { bar: 70, p: 140 },
  { bar: 95, p: 175 },
  { bar: 105, p: 150 },
  { bar: 112, p: 162 },
  { bar: 120, p: 135 },
];

let baseTime = 1700000000;
let curBar = 0;

for (let seg = 0; seg < pricePoints.length - 1; seg++) {
  const start = pricePoints[seg];
  const end = pricePoints[seg + 1];
  const count = end.bar - start.bar;

  for (let k = 0; k < count; k++) {
    const frac = k / count;
    const midPrice = start.p + (end.p - start.p) * frac;
    const noise = (Math.sin(k * 1.5) * 0.4);
    const p = midPrice + noise;

    testCandles.push({
      time: baseTime + curBar * 60,
      open: p - 0.2,
      high: p + 0.6,
      low: p - 0.6,
      close: p + 0.2,
      volume: 1000 + Math.floor(Math.sin(k) * 400),
    });
    curBar++;
  }
}

const analyzer = new ElliottWaveAnalyzer({
  activeDegree: 'intermediate',
  minConfidence: 60,
  maxPatterns: 5,
});

const result = analyzer.analyze(testCandles, true);

console.log('Analysis Result:', {
  totalCandles: result.metrics.totalCandles,
  totalPivots: result.metrics.totalPivots,
  impulsePatterns: result.impulsePatterns.length,
  correctivePatterns: result.correctivePatterns.length,
  highestConfidence: result.highestConfidencePatterns.length,
  executionTimeMs: result.metrics.executionTimeMs,
});

assert(result.pivots.length >= 6, 'Pivots should be detected across swings');
assert(result.impulsePatterns.length >= 1, 'At least 1 impulse pattern should be detected');
assert(result.highestConfidencePatterns.length >= 1, 'Top confidence pattern list should not be empty');

console.log('====================================================');
console.log('🎉 ALL ELLIOTT WAVE MATHEMATICAL & ENGINE TESTS PASSED!');
console.log('====================================================');

