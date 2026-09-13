import { LineStyle } from 'lightweight-charts';
import { WaveDegree } from '../types/elliott';

export const DEGREE_STYLES: Record<
  'minor' | 'intermediate' | 'major',
  { lineWidth: number; lineStyle: LineStyle; labelPrefix: string; opacity: number }
> = {
  minor: {
    lineWidth: 1,
    lineStyle: LineStyle.Dashed,
    labelPrefix: '(m)',
    opacity: 0.8,
  },
  intermediate: {
    lineWidth: 2,
    lineStyle: LineStyle.Solid,
    labelPrefix: '',
    opacity: 1.0,
  },
  major: {
    lineWidth: 3,
    lineStyle: LineStyle.Solid,
    labelPrefix: '(M)',
    opacity: 1.0,
  },
};

export const WAVE_COLOR_PALETTE = {
  bullish: {
    w1: '#089981', // Emerald Green
    w2: '#f23645', // Red
    w3: '#2962ff', // Royal Blue / Bright Green
    w4: '#ff9800', // Amber Orange
    w5: '#9c27b0', // Purple
  },
  bearish: {
    w1: '#f23645', // Red
    w2: '#089981', // Emerald Green
    w3: '#d50000', // Crimson
    w4: '#ffb300', // Warm Yellow
    w5: '#e91e63', // Magenta Pink
  },
  corrective: {
    wA: '#e53935', // Red
    wB: '#ffd600', // Gold Yellow
    wC: '#b71c1c', // Deep Crimson
  },
  pivotMarkers: {
    high: '#2962ff',
    low: '#ff9800',
  },
};

