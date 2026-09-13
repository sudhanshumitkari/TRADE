import { CandleData } from '../../types/chart';
import {
  Pivot,
  ElliottImpulsePattern,
  ElliottCorrectivePattern,
  ElliottAnalysisResult,
  ElliottEngineConfig,
  WaveDegree,
} from '../types/elliott';
import { prepareData, getActiveWindow, ValidatedCandle } from '../data/prepareData';
import { detectPivots } from '../analysis/detectPivots';
import { detectImpulseWaves } from '../patterns/detectImpulseWaves';
import { detectCorrectiveWaves } from '../patterns/detectCorrectiveWaves';

export const DEFAULT_ELLIOTT_CONFIG: ElliottEngineConfig = {
  degrees: {
    minor: {
      lookback: 4,
      minimumMovePercent: 0.8,
      atrMultiplier: 1.0,
      minCandlesBetweenPivots: 2,
    },
    intermediate: {
      lookback: 10,
      minimumMovePercent: 2.0,
      atrMultiplier: 1.5,
      minCandlesBetweenPivots: 4,
    },
    major: {
      lookback: 22,
      minimumMovePercent: 4.5,
      atrMultiplier: 2.2,
      minCandlesBetweenPivots: 8,
    },
  },
  activeDegree: 'intermediate',
  minConfidence: 60,
  maxPatterns: 5,
  allowDiagonalOverlap: false,
  diagonalOverlapTolerancePct: 0.5,
  atrPeriod: 14,
  debugMode: false,
  showPivots: true,
  showLabels: true,
  showLines: true,
};

/**
 * Core Elliott Wave analysis engine with multi-degree support, deduplication, and caching.
 */
export class ElliottWaveAnalyzer {
  private config: ElliottEngineConfig;
  private lastAnalysisResult: ElliottAnalysisResult | null = null;
  private lastCandleCount: number = 0;
  private lastCandleTimestamp: number = 0;
  private lastCandleClose: number = 0;

  constructor(config: Partial<ElliottEngineConfig> = {}) {
    this.config = {
      ...DEFAULT_ELLIOTT_CONFIG,
      ...config,
      degrees: {
        ...DEFAULT_ELLIOTT_CONFIG.degrees,
        ...(config.degrees || {}),
      },
    };
  }

  public getConfig(): ElliottEngineConfig {
    return { ...this.config };
  }

  public setConfig(newConfig: Partial<ElliottEngineConfig>) {
    this.config = {
      ...this.config,
      ...newConfig,
      degrees: {
        ...this.config.degrees,
        ...(newConfig.degrees || {}),
      },
    };
    // Invalidate cached result
    this.lastAnalysisResult = null;
  }

  /**
   * Deduplicates candidate patterns by sorting by confidence and eliminating heavy overlaps.
   */
  private deduplicatePatterns(
    impulse: ElliottImpulsePattern[],
    corrective: ElliottCorrectivePattern[],
    maxPatterns: number,
    minConfidence: number
  ): (ElliottImpulsePattern | ElliottCorrectivePattern)[] {
    const all: (ElliottImpulsePattern | ElliottCorrectivePattern)[] = [...impulse, ...corrective];

    // Sort descending by confidence score, then by recency (end pivot index)
    all.sort((a, b) => {
      if (b.confidenceScore !== a.confidenceScore) {
        return b.confidenceScore - a.confidenceScore;
      }
      const aEnd = a.pivots[a.pivots.length - 1].index;
      const bEnd = b.pivots[b.pivots.length - 1].index;
      return bEnd - aEnd;
    });

    const filtered: (ElliottImpulsePattern | ElliottCorrectivePattern)[] = [];
    const usedEndSpans = new Set<string>();

    for (const p of all) {
      if (p.confidenceScore < minConfidence) continue;

      const pStart = p.pivots[0].index;
      const pEnd = p.pivots[p.pivots.length - 1].index;
      const spanKey = `${p.direction}_${Math.floor(pStart / 4)}_${Math.floor(pEnd / 4)}`;

      if (usedEndSpans.has(spanKey)) {
        continue;
      }

      usedEndSpans.add(spanKey);
      filtered.push(p);

      if (filtered.length >= maxPatterns) {
        break;
      }
    }

    return filtered;
  }

  /**
   * Analyzes historical candles and extracts multi-degree Elliott Wave structures.
   */
  public analyze(rawCandles: CandleData[], forceRecalculate: boolean = false): ElliottAnalysisResult {
    const startTime = performance.now();

    if (!rawCandles || rawCandles.length < 10) {
      return {
        pivots: [],
        impulsePatterns: [],
        correctivePatterns: [],
        highestConfidencePatterns: [],
        degreeResults: {
          minor: { pivots: [], impulsePatterns: [], correctivePatterns: [] },
          intermediate: { pivots: [], impulsePatterns: [], correctivePatterns: [] },
          major: { pivots: [], impulsePatterns: [], correctivePatterns: [] },
        },
        metrics: {
          totalCandles: 0,
          totalPivots: 0,
          candidateCount: 0,
          validCount: 0,
          executionTimeMs: 0,
          timestamp: Date.now(),
        },
      };
    }

    const lastCandle = rawCandles[rawCandles.length - 1];
    // Incremental update check: if data didn't change and not forced, return cached result
    if (
      !forceRecalculate &&
      this.lastAnalysisResult &&
      this.lastCandleCount === rawCandles.length &&
      this.lastCandleTimestamp === lastCandle.time &&
      Math.abs(this.lastCandleClose - lastCandle.close) < 0.001
    ) {
      return this.lastAnalysisResult;
    }

    const candles = getActiveWindow(prepareData(rawCandles), 2500);

    const degreesToRun: ('minor' | 'intermediate' | 'major')[] =
      this.config.activeDegree === 'all'
        ? ['minor', 'intermediate', 'major']
        : [this.config.activeDegree as 'minor' | 'intermediate' | 'major'];

    const degreeResults = {
      minor: { pivots: [] as Pivot[], impulsePatterns: [] as ElliottImpulsePattern[], correctivePatterns: [] as ElliottCorrectivePattern[] },
      intermediate: { pivots: [] as Pivot[], impulsePatterns: [] as ElliottImpulsePattern[], correctivePatterns: [] as ElliottCorrectivePattern[] },
      major: { pivots: [] as Pivot[], impulsePatterns: [] as ElliottImpulsePattern[], correctivePatterns: [] as ElliottCorrectivePattern[] },
    };

    let allImpulses: ElliottImpulsePattern[] = [];
    let allCorrectives: ElliottCorrectivePattern[] = [];
    let allPivots: Pivot[] = [];
    let candidateCount = 0;

    for (const deg of degreesToRun) {
      const degConfig = this.config.degrees[deg];
      const pivots = detectPivots(candles, degConfig, this.config.atrPeriod);
      degreeResults[deg].pivots = pivots;

      if (deg === (this.config.activeDegree === 'all' ? 'intermediate' : this.config.activeDegree)) {
        allPivots = pivots;
      }

      const impulses = detectImpulseWaves(
        pivots,
        deg,
        this.config.allowDiagonalOverlap,
        this.config.minConfidence,
        candles
      );
      degreeResults[deg].impulsePatterns = impulses;
      allImpulses.push(...impulses);

      const correctives = detectCorrectiveWaves(
        pivots,
        deg,
        this.config.minConfidence
      );
      degreeResults[deg].correctivePatterns = correctives;
      allCorrectives.push(...correctives);

      candidateCount += Math.max(0, pivots.length - 5) + Math.max(0, pivots.length - 3);
    }

    if (allPivots.length === 0 && degreesToRun.length > 0) {
      allPivots = degreeResults[degreesToRun[0]].pivots;
    }

    // Deduplicate and filter top confident patterns
    const highestConfidencePatterns = this.deduplicatePatterns(
      allImpulses,
      allCorrectives,
      this.config.maxPatterns,
      this.config.minConfidence
    );

    const endTime = performance.now();

    const result: ElliottAnalysisResult = {
      pivots: allPivots,
      impulsePatterns: allImpulses,
      correctivePatterns: allCorrectives,
      highestConfidencePatterns,
      degreeResults,
      metrics: {
        totalCandles: rawCandles.length,
        totalPivots: allPivots.length,
        candidateCount,
        validCount: highestConfidencePatterns.length,
        executionTimeMs: Number((endTime - startTime).toFixed(2)),
        timestamp: Date.now(),
      },
    };

    // Cache state
    this.lastAnalysisResult = result;
    this.lastCandleCount = rawCandles.length;
    this.lastCandleTimestamp = lastCandle.time;
    this.lastCandleClose = lastCandle.close;

    return result;
  }
}

