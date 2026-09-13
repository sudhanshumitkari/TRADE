import { DowEngineConfig } from '../types/dow';

export const DOW_COLORS = {
  HH: '#089981',           // Forest green
  HL: '#26a69a',           // Emerald green
  LH: '#f23645',           // Crimson red
  LL: '#ef5350',           // Soft coral red
  BULLISH: '#089981',      // Green structure line
  BEARISH: '#f23645',      // Red structure line
  TRANSITION: '#ff9800',   // Amber orange
  NEUTRAL: '#787b86',      // Slate gray
  BOS_BULLISH: '#00e676',  // Vivid mint green (bearish structure broken upward)
  BOS_BEARISH: '#ff1744',  // Vivid neon red (bullish structure broken downward)
  REVERSAL_BULLISH: '#00e5ff', // Cyan / Electric blue reversal up
  REVERSAL_BEARISH: '#d500f9', // Electric purple reversal down
};

export const DEFAULT_DOW_CONFIG: DowEngineConfig = {
  pivotLookback: 3,
  minSwingPercent: 1.0,
  volumePeriod: 20,
  volumeThreshold: 1.5,
  equalHighPolicy: 'KEEP_LATEST',
  
  showHH: true,
  showHL: true,
  showLH: true,
  showLL: true,
  showStructureLines: true,
  showBOS: true,
  showReversals: true,
  showVolumeBreakout: true,
  showDevelopingPivots: false,
  
  lineWidth: 2,
  lineStyle: 0, // Solid
  
  colors: { ...DOW_COLORS },
};

