export type SwingType = 'HIGH' | 'LOW';
export type SwingClassification = 'HH' | 'HL' | 'LH' | 'LL' | 'INIT';
export type DowTrendState = 'BULLISH' | 'BEARISH' | 'NEUTRAL' | 'TRANSITION';
export type DowPhase = 'ACCUMULATION' | 'MARKUP' | 'DISTRIBUTION' | 'MARKDOWN' | 'UNKNOWN';
export type EqualHighPolicy = 'KEEP_LATEST' | 'IGNORE' | 'KEEP_FIRST';

export interface SwingPoint {
  index: number;
  time: number; // Unix timestamp in seconds
  price: number;
  type: SwingType;
  classification: SwingClassification;
  confirmationIndex: number;
  confirmationTime: number;
  isDeveloping?: boolean;
}

export interface DowStructureSegment {
  startIndex: number;
  startTime: number;
  startPrice: number;
  startType: SwingType;
  endIndex: number;
  endTime: number;
  endPrice: number;
  endType: SwingType;
  classification: 'BULLISH' | 'BEARISH' | 'TRANSITION' | 'NEUTRAL';
  color: string;
}

export interface DowStructureBreak {
  type: 'BOS' | 'REVERSAL' | 'BREAKOUT';
  direction: 'UP' | 'DOWN';
  index: number;
  time: number;
  price: number;
  brokenLevelPrice: number;
  relativeVolume?: number;
  description: string;
}

export interface DowScoreItem {
  label: string;
  score: number;
  maxScore: number;
  active: boolean;
}

export interface DowTrendInfo {
  direction: DowTrendState;
  phase: DowPhase;
  confidence: number;
  confidenceGrade: 'LOW' | 'MEDIUM' | 'HIGH';
  scoreBreakdown: DowScoreItem[];
}

export interface DowStructureSummary {
  lastHH: SwingPoint | null;
  lastHL: SwingPoint | null;
  lastLH: SwingPoint | null;
  lastLL: SwingPoint | null;
  lastSwing: SwingPoint | null;
  bullishStructureIntact: boolean;
  bearishStructureIntact: boolean;
  consecutiveBullishCount: number;
  consecutiveBearishCount: number;
}

export interface DowVolumeStats {
  smaVolume: number;
  currentVolume: number;
  relativeVolume: number;
  isConfirmed: boolean;
  hasBreakoutVolume: boolean;
}

export interface DowTimeframePerspective {
  primary: DowTrendState;
  secondary: DowTrendState;
  minor: DowTrendState;
}

export interface DowAnalysisResult {
  swings: SwingPoint[];
  alternatingSwings: SwingPoint[];
  segments: DowStructureSegment[];
  trend: DowTrendInfo;
  structure: DowStructureSummary;
  events: DowStructureBreak[];
  volumeStats: DowVolumeStats;
  timeframePerspective: DowTimeframePerspective;
  timestamp: number;
}

export interface DowEngineConfig {
  pivotLookback: number; // N, default: 3
  minSwingPercent: number; // default: 1.0%
  volumePeriod: number; // default: 20
  volumeThreshold: number; // default: 1.5x
  equalHighPolicy: EqualHighPolicy; // default: 'KEEP_LATEST'
  
  // Visibility toggles
  showHH: boolean;
  showHL: boolean;
  showLH: boolean;
  showLL: boolean;
  showStructureLines: boolean;
  showBOS: boolean;
  showReversals: boolean;
  showVolumeBreakout: boolean;
  showDevelopingPivots: boolean;
  
  // Line & Visual settings
  lineWidth: number;
  lineStyle: number; // 0: Solid, 1: Dotted, 2: Dashed
  
  // Colors configuration
  colors: {
    HH: string;
    HL: string;
    LH: string;
    LL: string;
    BULLISH: string;
    BEARISH: string;
    TRANSITION: string;
    NEUTRAL: string;
    BOS_BULLISH: string;
    BOS_BEARISH: string;
    REVERSAL_BULLISH: string;
    REVERSAL_BEARISH: string;
  };
}

