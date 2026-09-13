import { CandleData } from '../../types/chart';
import {
  SwingPoint,
  DowTrendState,
  DowStructureBreak,
  DowStructureSegment,
  DowTrendInfo,
  DowStructureSummary,
  DowScoreItem,
  DowEngineConfig,
} from '../types/dow';

export interface TrendAnalysisOutput {
  trend: DowTrendInfo;
  structure: DowStructureSummary;
  segments: DowStructureSegment[];
  events: DowStructureBreak[];
}

/**
 * Analyzes swing structure, tracks trend state machine, detects Break of Structure (BOS),
 * confirms Reversals, builds connected segments, and computes rule-based confidence score.
 */
export function detectTrendAndReversals(
  candles: CandleData[],
  swings: SwingPoint[],
  config: DowEngineConfig,
  volumeConfirmed: boolean = false
): TrendAnalysisOutput {
  const events: DowStructureBreak[] = [];
  const segments: DowStructureSegment[] = [];

  let currentTrend: DowTrendState = 'NEUTRAL';
  let lastBOS: DowStructureBreak | null = null;

  let lastHH: SwingPoint | null = null;
  let lastHL: SwingPoint | null = null;
  let lastLH: SwingPoint | null = null;
  let lastLL: SwingPoint | null = null;
  let lastConfirmedSwing: SwingPoint | null = null;

  let consecutiveBullishCount = 0;
  let consecutiveBearishCount = 0;

  // Track the most recent confirmed swing points
  for (let i = 0; i < swings.length; i++) {
    const swing = swings[i];
    lastConfirmedSwing = swing;

    if (swing.classification === 'HH') {
      lastHH = swing;
      if (currentTrend === 'BULLISH') {
        consecutiveBullishCount++;
      }
    } else if (swing.classification === 'HL') {
      lastHL = swing;
      if (currentTrend === 'BULLISH') {
        consecutiveBullishCount++;
      }
    } else if (swing.classification === 'LH') {
      lastLH = swing;
      if (currentTrend === 'BEARISH') {
        consecutiveBearishCount++;
      }
    } else if (swing.classification === 'LL') {
      lastLL = swing;
      if (currentTrend === 'BEARISH') {
        consecutiveBearishCount++;
      }
    }

    // Evaluate Trend State transitions based on confirmed swings
    if (i >= 2) {
      const prev1 = swings[i - 1];
      const prev2 = swings[i - 2];

      // Check Bullish Trend Formation (HH + HL)
      const isBullishPair =
        (swing.classification === 'HH' && prev1.classification === 'HL') ||
        (swing.classification === 'HL' && prev1.classification === 'HH');

      // Check Bearish Trend Formation (LH + LL)
      const isBearishPair =
        (swing.classification === 'LH' && prev1.classification === 'LL') ||
        (swing.classification === 'LL' && prev1.classification === 'LH');

      if (currentTrend === 'TRANSITION' || currentTrend === 'NEUTRAL') {
        if (lastBOS && lastBOS.direction === 'DOWN') {
          // A Bullish BOS occurred. We are waiting for LH + LL to confirm BEARISH REVERSAL
          if (swing.classification === 'LL' && lastLH && lastLH.index > lastBOS.index) {
            currentTrend = 'BEARISH';
            consecutiveBearishCount = 2;
            consecutiveBullishCount = 0;
            events.push({
              type: 'REVERSAL',
              direction: 'DOWN',
              index: swing.confirmationIndex,
              time: swing.confirmationTime,
              price: swing.price,
              brokenLevelPrice: lastBOS.brokenLevelPrice,
              description: 'Confirmed Bearish Reversal (LH + LL established after BOS)',
            });
            lastBOS = null;
          }
        } else if (lastBOS && lastBOS.direction === 'UP') {
          // A Bearish BOS occurred. We are waiting for HH + HL to confirm BULLISH REVERSAL
          if (swing.classification === 'HH' && lastHL && lastHL.index > lastBOS.index) {
            currentTrend = 'BULLISH';
            consecutiveBullishCount = 2;
            consecutiveBearishCount = 0;
            events.push({
              type: 'REVERSAL',
              direction: 'UP',
              index: swing.confirmationIndex,
              time: swing.confirmationTime,
              price: swing.price,
              brokenLevelPrice: lastBOS.brokenLevelPrice,
              description: 'Confirmed Bullish Reversal (HH + HL established after BOS)',
            });
            lastBOS = null;
          }
        } else {
          // Neutral initial trend formation
          if (isBullishPair) {
            currentTrend = 'BULLISH';
            consecutiveBullishCount = 2;
          } else if (isBearishPair) {
            currentTrend = 'BEARISH';
            consecutiveBearishCount = 2;
          }
        }
      }
    }

    // Build connected line segment from previous swing to current swing
    if (i > 0) {
      const prev = swings[i - 1];
      let segClass: 'BULLISH' | 'BEARISH' | 'TRANSITION' | 'NEUTRAL' = 'NEUTRAL';
      let segColor = config.colors.NEUTRAL;

      if (currentTrend === 'BULLISH') {
        segClass = 'BULLISH';
        segColor = config.colors.BULLISH;
      } else if (currentTrend === 'BEARISH') {
        segClass = 'BEARISH';
        segColor = config.colors.BEARISH;
      } else if (currentTrend === 'TRANSITION') {
        segClass = 'TRANSITION';
        segColor = config.colors.TRANSITION;
      }

      segments.push({
        startIndex: prev.index,
        startTime: prev.time,
        startPrice: prev.price,
        startType: prev.type,
        endIndex: swing.index,
        endTime: swing.time,
        endPrice: swing.price,
        endType: swing.type,
        classification: segClass,
        color: segColor,
      });
    }

    // Check candle-by-candle Break of Structure (BOS) between confirmed swings
    if (candles && candles.length > 0) {
      const nextSwingConfirm = i < swings.length - 1 ? swings[i + 1].confirmationIndex : candles.length;
      const startCandleIdx = swing.confirmationIndex;

      for (let c = startCandleIdx; c < Math.min(nextSwingConfirm, candles.length); c++) {
        const candle = candles[c];

        // 1. In Bullish Trend: Check break below latest confirmed Higher Low
        if (currentTrend === 'BULLISH' && lastHL) {
          if (candle.close < lastHL.price) {
            const bosEvent: DowStructureBreak = {
              type: 'BOS',
              direction: 'DOWN',
              index: c,
              time: candle.time,
              price: candle.close,
              brokenLevelPrice: lastHL.price,
              description: `Bullish Break of Structure: Close (${candle.close.toFixed(1)}) < HL (${lastHL.price.toFixed(1)})`,
            };
            events.push(bosEvent);
            lastBOS = bosEvent;
            currentTrend = 'TRANSITION';
            consecutiveBullishCount = 0;
            break;
          }
        }

        // 2. In Bearish Trend: Check break above latest confirmed Lower High
        if (currentTrend === 'BEARISH' && lastLH) {
          if (candle.close > lastLH.price) {
            const bosEvent: DowStructureBreak = {
              type: 'BOS',
              direction: 'UP',
              index: c,
              time: candle.time,
              price: candle.close,
              brokenLevelPrice: lastLH.price,
              description: `Bearish Break of Structure: Close (${candle.close.toFixed(1)}) > LH (${lastLH.price.toFixed(1)})`,
            };
            events.push(bosEvent);
            lastBOS = bosEvent;
            currentTrend = 'TRANSITION';
            consecutiveBearishCount = 0;
            break;
          }
        }
      }
    }
  }

  // Determine intact status
  const bullishStructureIntact =
    currentTrend === 'BULLISH' && lastHL !== null && (candles.length === 0 || candles[candles.length - 1].close >= lastHL.price);
  const bearishStructureIntact =
    currentTrend === 'BEARISH' && lastLH !== null && (candles.length === 0 || candles[candles.length - 1].close <= lastLH.price);

  // Compute Rule-based Confidence Score (0 to 100)
  const scoreItems: DowScoreItem[] = [];
  let totalScore = 0;

  if (currentTrend === 'BULLISH') {
    // 1. Confirmed HH (+25)
    const hasHH = lastHH !== null;
    scoreItems.push({ label: 'Higher High Confirmed', score: hasHH ? 25 : 0, maxScore: 25, active: hasHH });
    if (hasHH) totalScore += 25;

    // 2. Confirmed HL (+25)
    const hasHL = lastHL !== null;
    scoreItems.push({ label: 'Higher Low Confirmed', score: hasHL ? 25 : 0, maxScore: 25, active: hasHL });
    if (hasHL) totalScore += 25;

    // 3. Consecutive Bullish Structure (+20)
    const hasConsecutive = consecutiveBullishCount >= 3;
    scoreItems.push({
      label: 'Consecutive Bullish Swings (>=3)',
      score: hasConsecutive ? 20 : (consecutiveBullishCount >= 2 ? 10 : 0),
      maxScore: 20,
      active: consecutiveBullishCount >= 2,
    });
    totalScore += hasConsecutive ? 20 : (consecutiveBullishCount >= 2 ? 10 : 0);

    // 4. Breakout above key level (+15)
    const latestClose = candles.length > 0 ? candles[candles.length - 1].close : 0;
    const isBreakout = lastHH !== null && latestClose >= lastHH.price;
    scoreItems.push({ label: 'Price Holding Above Key High', score: isBreakout ? 15 : 5, maxScore: 15, active: isBreakout });
    totalScore += isBreakout ? 15 : 5;

    // 5. Volume confirmation (+15)
    scoreItems.push({ label: 'Volume Participation Confirmed', score: volumeConfirmed ? 15 : 0, maxScore: 15, active: volumeConfirmed });
    if (volumeConfirmed) totalScore += 15;

  } else if (currentTrend === 'BEARISH') {
    // 1. Confirmed LH (+25)
    const hasLH = lastLH !== null;
    scoreItems.push({ label: 'Lower High Confirmed', score: hasLH ? 25 : 0, maxScore: 25, active: hasLH });
    if (hasLH) totalScore += 25;

    // 2. Confirmed LL (+25)
    const hasLL = lastLL !== null;
    scoreItems.push({ label: 'Lower Low Confirmed', score: hasLL ? 25 : 0, maxScore: 25, active: hasLL });
    if (hasLL) totalScore += 25;

    // 3. Consecutive Bearish Structure (+20)
    const hasConsecutive = consecutiveBearishCount >= 3;
    scoreItems.push({
      label: 'Consecutive Bearish Swings (>=3)',
      score: hasConsecutive ? 20 : (consecutiveBearishCount >= 2 ? 10 : 0),
      maxScore: 20,
      active: consecutiveBearishCount >= 2,
    });
    totalScore += hasConsecutive ? 20 : (consecutiveBearishCount >= 2 ? 10 : 0);

    // 4. Breakdown below key low (+15)
    const latestClose = candles.length > 0 ? candles[candles.length - 1].close : 0;
    const isBreakdown = lastLL !== null && latestClose <= lastLL.price;
    scoreItems.push({ label: 'Price Holding Below Key Low', score: isBreakdown ? 15 : 5, maxScore: 15, active: isBreakdown });
    totalScore += isBreakdown ? 15 : 5;

    // 5. Volume confirmation (+15)
    scoreItems.push({ label: 'Volume Participation Confirmed', score: volumeConfirmed ? 15 : 0, maxScore: 15, active: volumeConfirmed });
    if (volumeConfirmed) totalScore += 15;

  } else if (currentTrend === 'TRANSITION') {
    totalScore = 35;
    scoreItems.push({ label: 'Structure Broken (Awaiting Reversal Confirmation)', score: 35, maxScore: 100, active: true });
  } else {
    // NEUTRAL
    totalScore = 20;
    scoreItems.push({ label: 'Sideways / Developing Range', score: 20, maxScore: 100, active: true });
  }

  // Clamp 0 <= totalScore <= 100
  const confidence = Math.min(100, Math.max(0, totalScore));
  const confidenceGrade: 'LOW' | 'MEDIUM' | 'HIGH' =
    confidence >= 70 ? 'HIGH' : confidence >= 40 ? 'MEDIUM' : 'LOW';

  return {
    trend: {
      direction: currentTrend,
      phase: 'UNKNOWN', // will be enriched in classifyPhases
      confidence,
      confidenceGrade,
      scoreBreakdown: scoreItems,
    },
    structure: {
      lastHH,
      lastHL,
      lastLH,
      lastLL,
      lastSwing: lastConfirmedSwing,
      bullishStructureIntact,
      bearishStructureIntact,
      consecutiveBullishCount,
      consecutiveBearishCount,
    },
    segments,
    events,
  };
}

