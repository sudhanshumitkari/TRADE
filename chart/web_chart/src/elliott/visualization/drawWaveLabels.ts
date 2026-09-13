import { SeriesMarker, UTCTimestamp } from 'lightweight-charts';
import {
  ElliottImpulsePattern,
  ElliottCorrectivePattern,
  Pivot,
} from '../types/elliott';

/**
 * Builds candlestick series markers with wave labels (0, 1, 2, 3, 4, 5, A, B, C)
 * positioned above swing highs and below swing lows.
 */
export function drawWaveLabels(
  patterns: (ElliottImpulsePattern | ElliottCorrectivePattern)[],
  allPivots: Pivot[] = [],
  showPivots: boolean = false,
  showLabels: boolean = true
): SeriesMarker<UTCTimestamp>[] {
  const markerMap = new Map<number, SeriesMarker<UTCTimestamp>>();

  // Step 1: Optional raw pivot dots
  if (showPivots && Array.isArray(allPivots)) {
    for (const p of allPivots) {
      if (!p.time) continue;
      const isHigh = p.type === 'high';
      markerMap.set(p.time, {
        time: p.time as UTCTimestamp,
        position: isHigh ? 'aboveBar' : 'belowBar',
        color: isHigh ? '#2962ff' : '#ff9800',
        shape: 'circle',
        text: isHigh ? '▼' : '▲',
        size: 1,
      });
    }
  }

  if (!showLabels || !patterns || patterns.length === 0) {
    return Array.from(markerMap.values()).sort((a, b) => (a.time as number) - (b.time as number));
  }

  // Step 2: Add Elliott Wave numbers & letters
  for (const pattern of patterns) {
    const isImpulse = 'waveLengths' in pattern && 'wave1' in pattern.waveLengths;

    if (isImpulse) {
      const impulse = pattern as ElliottImpulsePattern;
      const labels = ['0', '1', '2', '3', '4', '5'];

      for (let i = 0; i < impulse.pivots.length; i++) {
        const pivot = impulse.pivots[i];
        if (!pivot || !pivot.time) continue;

        const isHigh = pivot.type === 'high';
        const labelText = labels[i];
        const color =
          i === 0
            ? '#848e9c'
            : i === 1
            ? '#089981'
            : i === 2
            ? '#f23645'
            : i === 3
            ? '#2962ff'
            : i === 4
            ? '#ff9800'
            : '#9c27b0';

        markerMap.set(pivot.time, {
          time: pivot.time as UTCTimestamp,
          position: isHigh ? 'aboveBar' : 'belowBar',
          color: color,
          shape: isHigh ? 'arrowDown' : 'arrowUp',
          text: `(${labelText})`,
          size: 2,
        });
      }
    } else {
      const corrective = pattern as ElliottCorrectivePattern;
      const labels = ['(0)', '(A)', '(B)', '(C)'];
      const colors = ['#848e9c', '#e53935', '#ffd600', '#b71c1c'];

      for (let i = 0; i < corrective.pivots.length; i++) {
        const pivot = corrective.pivots[i];
        if (!pivot || !pivot.time) continue;

        const isHigh = pivot.type === 'high';
        markerMap.set(pivot.time, {
          time: pivot.time as UTCTimestamp,
          position: isHigh ? 'aboveBar' : 'belowBar',
          color: colors[i] || '#ffd600',
          shape: isHigh ? 'arrowDown' : 'arrowUp',
          text: labels[i],
          size: 2,
        });
      }
    }
  }

  // Return markers sorted chronologically (required by Lightweight Charts)
  return Array.from(markerMap.values()).sort((a, b) => (a.time as number) - (b.time as number));
}

