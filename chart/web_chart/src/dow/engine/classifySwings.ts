import { SwingPoint, EqualHighPolicy } from '../types/dow';

/**
 * Classifies confirmed swings into HH (Higher High), LH (Lower High),
 * HL (Higher Low), and LL (Lower Low).
 */
export function classifySwings(
  swings: SwingPoint[],
  equalPolicy: EqualHighPolicy = 'KEEP_LATEST'
): SwingPoint[] {
  if (!swings || swings.length === 0) return [];

  const classified: SwingPoint[] = [];
  let prevHigh: SwingPoint | null = null;
  let prevLow: SwingPoint | null = null;

  for (let i = 0; i < swings.length; i++) {
    const s = { ...swings[i] };

    if (s.type === 'HIGH') {
      if (prevHigh === null) {
        s.classification = 'INIT';
      } else {
        if (s.price > prevHigh.price) {
          s.classification = 'HH';
        } else if (s.price < prevHigh.price) {
          s.classification = 'LH';
        } else {
          // Equal highs
          s.classification = equalPolicy === 'KEEP_FIRST' ? 'LH' : 'HH';
        }
      }
      prevHigh = s;
    } else {
      // LOW
      if (prevLow === null) {
        s.classification = 'INIT';
      } else {
        if (s.price > prevLow.price) {
          s.classification = 'HL';
        } else if (s.price < prevLow.price) {
          s.classification = 'LL';
        } else {
          // Equal lows
          s.classification = equalPolicy === 'KEEP_FIRST' ? 'HL' : 'LL';
        }
      }
      prevLow = s;
    }

    classified.push(s);
  }

  return classified;
}

