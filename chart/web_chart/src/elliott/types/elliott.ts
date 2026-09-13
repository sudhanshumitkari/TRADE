import { UTCTimestamp, LineStyle } from 'lightweight-charts';

export type PivotType = 'high' | 'low';

export interface Pivot {
  index: number;
  time: number;
  price: number;
  type: PivotType;
  candleIndex?: number;
  confirmed?: boolean;
}

export type WaveDegree = 'minor' | 'intermediate' | 'major' | 'all';

export interface WaveDegreeConfig {
  lookback: number;
  minimumMovePercent: number;
  atrMultiplier?: number;
  minCandlesBetweenPivots?: number;
  lineWidth?: number;
  lineStyle?: LineStyle;
}

export interface ElliottEngineConfig {
  degrees: {
    minor: WaveDegreeConfig;
    intermediate: WaveDegreeConfig;
    major: WaveDegreeConfig;
  };
  activeDegree: WaveDegree;
  minConfidence: number;
  maxPatterns: number;
  allowDiagonalOverlap: boolean;
  diagonalOverlapTolerancePct: number; // e.g., 0.5% tolerance
  atrPeriod: number;
  debugMode: boolean;
  showPivots: boolean;
  showLabels: boolean;
  showLines: boolean;
}

export interface RuleValidationResult {
  rule1Passed: boolean; // Wave 2 does not retrace past start of Wave 1
  rule1Details: string;
  rule2Passed: boolean; // Wave 3 is not the shortest
  rule2Details: string;
  rule3Passed: boolean; // Wave 4 does not significantly overlap Wave 1
  rule3Details: string;
  allRulesPassed: boolean;
  failedRules: string[];
}

export interface FibonacciMetrics {
  wave2Retracement: number; // |P2 - P1| / wave1Length
  wave3Extension: number;   // wave3Length / wave1Length
  wave4Retracement: number; // |P4 - P3| / wave3Length
  wave5ToWave1: number;     // wave5Length / wave1Length
  wave5ToWave03?: number;   // wave5Length / |P3 - P0|

  // Proximity distances to standard Fib levels
  wave2Distance: number;
  wave3Distance: number;
  wave4Distance: number;
  wave5Distance: number;

  nearestWave2Fib: number;
  nearestWave3Fib: number;
  nearestWave4Fib: number;
  nearestWave5Fib: number;
}

export interface PatternScoreBreakdown {
  ruleScore: number;         // Max 40
  fibonacciScore: number;    // Max 30
  proportionalityScore: number; // Max 15
  volumeScore: number;       // Max 10
  timeScore: number;         // Max 5
  totalScore: number;        // 0 - 100
  classification:
    | 'Exceptional Elliott Wave Pattern'
    | 'Strong Elliott Wave Pattern'
    | 'Moderate Elliott Wave Pattern'
    | 'Weak Elliott Wave Pattern'
    | 'Invalid Pattern';
}

export interface WaveSegment {
  name: 'Wave 1' | 'Wave 2' | 'Wave 3' | 'Wave 4' | 'Wave 5' | 'Wave A' | 'Wave B' | 'Wave C';
  startIndex: number;
  endIndex: number;
  startTime: number;
  endTime: number;
  startPrice: number;
  endPrice: number;
  length: number;
  priceDelta: number;
  durationCandles: number;
  color: string;
}

export interface ElliottImpulsePattern {
  id: string;
  type: 'Bullish Impulse' | 'Bearish Impulse';
  direction: 'bullish' | 'bearish';
  degree: WaveDegree;
  pivots: [Pivot, Pivot, Pivot, Pivot, Pivot, Pivot]; // P0, P1, P2, P3, P4, P5
  waveLengths: {
    wave1: number;
    wave2: number;
    wave3: number;
    wave4: number;
    wave5: number;
    total: number;
  };
  waveDurations: {
    wave1: number;
    wave2: number;
    wave3: number;
    wave4: number;
    wave5: number;
    total: number;
  };
  fibonacciRatios: FibonacciMetrics;
  validation: RuleValidationResult;
  scoreBreakdown: PatternScoreBreakdown;
  confidenceScore: number;
  segments: WaveSegment[];
}

export interface CorrectiveFibonacciMetrics {
  waveBRetracement: number; // |B - A| / waveALength
  waveCExtension: number;   // waveCLength / waveALength
  waveBDistance: number;
  waveCDistance: number;
  nearestWaveBFib: number;
  nearestWaveCFib: number;
}

export interface ElliottCorrectivePattern {
  id: string;
  type: 'Bullish ABC Correction' | 'Bearish ABC Correction';
  direction: 'bullish' | 'bearish';
  degree: WaveDegree;
  parentImpulseId?: string;
  pivots: [Pivot, Pivot, Pivot, Pivot]; // Start (P5 / 0), A, B, C
  waveLengths: {
    waveA: number;
    waveB: number;
    waveC: number;
    total: number;
  };
  fibonacciRatios: CorrectiveFibonacciMetrics;
  validation: {
    rulePassed: boolean;
    details: string;
  };
  confidenceScore: number;
  scoreBreakdown: PatternScoreBreakdown;
  segments: WaveSegment[];
}

export interface ElliottAnalysisResult {
  pivots: Pivot[];
  impulsePatterns: ElliottImpulsePattern[];
  correctivePatterns: ElliottCorrectivePattern[];
  highestConfidencePatterns: (ElliottImpulsePattern | ElliottCorrectivePattern)[];
  degreeResults: Record<
    'minor' | 'intermediate' | 'major',
    {
      pivots: Pivot[];
      impulsePatterns: ElliottImpulsePattern[];
      correctivePatterns: ElliottCorrectivePattern[];
    }
  >;
  metrics: {
    totalCandles: number;
    totalPivots: number;
    candidateCount: number;
    validCount: number;
    executionTimeMs: number;
    timestamp: number;
  };
}

