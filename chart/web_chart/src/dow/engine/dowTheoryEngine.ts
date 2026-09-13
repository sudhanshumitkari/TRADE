import { CandleData } from '../../types/chart';
import {
  DowEngineConfig,
  DowAnalysisResult,
  SwingPoint,
} from '../types/dow';
import { DEFAULT_DOW_CONFIG } from '../config/dowConfig';
import { detectRawSwings } from './detectSwings';
import { filterAlternatingSwings } from './filterAlternatingSwings';
import { classifySwings } from './classifySwings';
import { detectTrendAndReversals } from './detectTrendAndReversals';
import {
  calculateVolumeStats,
  classifyDowPhase,
  deriveTimeframePerspective,
} from './classifyPhases';

export class DowTheoryEngine {
  private config: DowEngineConfig;

  constructor(config: Partial<DowEngineConfig> = {}) {
    this.config = {
      ...DEFAULT_DOW_CONFIG,
      ...config,
      colors: {
        ...DEFAULT_DOW_CONFIG.colors,
        ...(config.colors || {}),
      },
    };
  }

  public setConfig(newConfig: Partial<DowEngineConfig>): void {
    this.config = {
      ...this.config,
      ...newConfig,
      colors: {
        ...this.config.colors,
        ...(newConfig.colors || {}),
      },
    };
  }

  public getConfig(): DowEngineConfig {
    return { ...this.config };
  }

  /**
   * Main analysis execution pipeline.
   * Completely decoupled from chart rendering.
   * Time complexity: O(N).
   */
  public analyze(candles: CandleData[]): DowAnalysisResult {
    if (!candles || candles.length === 0) {
      return this.createEmptyResult();
    }

    // Step 1: Detect raw swings with lookahead bias prevention
    const rawSwings = detectRawSwings(
      candles,
      this.config.pivotLookback,
      this.config.equalHighPolicy,
      this.config.showDevelopingPivots
    );

    // Step 2: Clean alternating sequence and filter micro-noise by minimum swing %
    const alternatingSwings = filterAlternatingSwings(
      rawSwings,
      this.config.minSwingPercent,
      this.config.equalHighPolicy
    );

    // Step 3: Classify each swing into HH, HL, LH, LL
    const classifiedSwings = classifySwings(
      alternatingSwings,
      this.config.equalHighPolicy
    );

    // Step 4: Compute volume metrics
    const volumeStats = calculateVolumeStats(
      candles,
      this.config.volumePeriod,
      this.config.volumeThreshold
    );

    // Step 5: Detect Trend, Break of Structure (BOS), Reversals, Segments & Confidence
    const trendOutput = detectTrendAndReversals(
      candles,
      classifiedSwings,
      this.config,
      volumeStats.isConfirmed
    );

    // Step 6: Classify heuristic Dow Phases
    const dowPhase = classifyDowPhase(
      trendOutput.trend.direction,
      classifiedSwings,
      volumeStats
    );
    trendOutput.trend.phase = dowPhase;

    // Step 7: Derive multi-timeframe perspective
    const timeframePerspective = deriveTimeframePerspective(
      trendOutput.trend.direction,
      classifiedSwings
    );

    return {
      swings: rawSwings,
      alternatingSwings: classifiedSwings,
      segments: trendOutput.segments,
      trend: trendOutput.trend,
      structure: trendOutput.structure,
      events: trendOutput.events,
      volumeStats,
      timeframePerspective,
      timestamp: Date.now(),
    };
  }

  private createEmptyResult(): DowAnalysisResult {
    return {
      swings: [],
      alternatingSwings: [],
      segments: [],
      trend: {
        direction: 'NEUTRAL',
        phase: 'UNKNOWN',
        confidence: 0,
        confidenceGrade: 'LOW',
        scoreBreakdown: [],
      },
      structure: {
        lastHH: null,
        lastHL: null,
        lastLH: null,
        lastLL: null,
        lastSwing: null,
        bullishStructureIntact: false,
        bearishStructureIntact: false,
        consecutiveBullishCount: 0,
        consecutiveBearishCount: 0,
      },
      events: [],
      volumeStats: {
        smaVolume: 0,
        currentVolume: 0,
        relativeVolume: 1.0,
        isConfirmed: false,
        hasBreakoutVolume: false,
      },
      timeframePerspective: {
        primary: 'NEUTRAL',
        secondary: 'NEUTRAL',
        minor: 'NEUTRAL',
      },
      timestamp: Date.now(),
    };
  }
}

