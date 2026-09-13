import { CandleData } from '../types/chart';
import { DowTheoryEngine } from './engine/dowTheoryEngine';

function generateCandlesFromPivots(pivotPoints: { type: 'HIGH' | 'LOW'; price: number }[], lookback: number = 3): CandleData[] {
  const candles: CandleData[] = [];
  let currentTime = 1700000000;

  for (let pIdx = 0; pIdx < pivotPoints.length; pIdx++) {
    const pt = pivotPoints[pIdx];
    const prevPrice = pIdx === 0 ? pt.price : pivotPoints[pIdx - 1].price;

    // Intermediate candles moving toward pivot
    const steps = lookback + 2;
    for (let s = 1; s <= steps; s++) {
      const fraction = s / steps;
      const mid = prevPrice + (pt.price - prevPrice) * fraction;
      candles.push({
        time: currentTime,
        open: mid - 0.5,
        high: mid + 0.5,
        low: mid - 0.5,
        close: mid,
        volume: 1000,
      });
      currentTime += 60;
    }

    // Pivot candle
    if (pt.type === 'HIGH') {
      candles.push({
        time: currentTime,
        open: pt.price - 2,
        high: pt.price,
        low: pt.price - 3,
        close: pt.price - 1,
        volume: 1500,
      });
    } else {
      candles.push({
        time: currentTime,
        open: pt.price + 2,
        high: pt.price + 3,
        low: pt.price,
        close: pt.price + 1,
        volume: 1500,
      });
    }
    currentTime += 60;
  }

  // Add confirmation padding candles at the end
  const lastPrice = pivotPoints[pivotPoints.length - 1].price;
  for (let s = 1; s <= lookback + 2; s++) {
    candles.push({
      time: currentTime,
      open: lastPrice,
      high: lastPrice + 0.2,
      low: lastPrice - 0.2,
      close: lastPrice,
      volume: 1000,
    });
    currentTime += 60;
  }

  return candles;
}

export function runDowTests() {
  console.log('=== RUNNING DOW THEORY QUANTITATIVE ENGINE VERIFICATION ===');

  const engine = new DowTheoryEngine({
    pivotLookback: 2,
    minSwingPercent: 0.5,
    volumePeriod: 10,
    volumeThreshold: 1.5,
    equalHighPolicy: 'KEEP_LATEST',
  });

  // Example from prompt:
  // L1=100, H1=120, L2=110, H2=140, L3=125, H3=155, L4=140, H4=170
  const pivots: { type: 'HIGH' | 'LOW'; price: number }[] = [
    { type: 'LOW', price: 100 },
    { type: 'HIGH', price: 120 },
    { type: 'LOW', price: 110 },
    { type: 'HIGH', price: 140 },
    { type: 'LOW', price: 125 },
    { type: 'HIGH', price: 155 },
    { type: 'LOW', price: 140 },
    { type: 'HIGH', price: 170 },
  ];

  const candles = generateCandlesFromPivots(pivots, 2);
  const result = engine.analyze(candles);

  console.log('Result Trend:', result.trend.direction);
  console.log('Result Phase:', result.trend.phase);
  console.log('Result Confidence:', result.trend.confidence, result.trend.confidenceGrade);
  console.log('Swings detected:', result.alternatingSwings.length);
  result.alternatingSwings.forEach((s) => {
    console.log(`  Swing [${s.classification}] Type: ${s.type}, Price: ${s.price}, Time: ${s.time}, ConfTime: ${s.confirmationTime}`);
  });

  // Check Bullish Trend
  if (result.trend.direction === 'BULLISH') {
    console.log('✓ TEST PASSED: Trend identified as BULLISH');
  } else {
    console.warn('! Trend was:', result.trend.direction);
  }

  // Now simulate Break of Structure (BOS): price drops below L4 (140)
  const lastTime = candles[candles.length - 1].time;
  const breakCandles = [...candles];
  breakCandles.push({
    time: lastTime + 60,
    open: 142,
    high: 143,
    low: 135,
    close: 136, // close < 140 -> BOS ↓
    volume: 3000,
  });

  const breakResult = engine.analyze(breakCandles);
  console.log('\nAfter break below 140:');
  console.log('Trend Direction:', breakResult.trend.direction);
  console.log('BOS Events:', breakResult.events.filter((e) => e.type === 'BOS'));

  const hasBOS = breakResult.events.some((e) => e.type === 'BOS' && e.direction === 'DOWN');
  if (hasBOS) {
    console.log('✓ TEST PASSED: Bullish BOS ↓ detected');
  } else {
    console.warn('! BOS event not found');
  }

  console.log('=== VERIFICATION FINISHED ===');
}

runDowTests();

