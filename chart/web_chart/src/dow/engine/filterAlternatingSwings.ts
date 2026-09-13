import { SwingPoint, EqualHighPolicy } from '../types/dow';

/**
 * Enforces strict alternation of swing highs and swing lows (HIGH -> LOW -> HIGH -> LOW)
 * and filters out noise that doesn't meet the minimum swing percentage threshold.
 */
export function filterAlternatingSwings(
  rawSwings: SwingPoint[],
  minSwingPercent: number = 1.0,
  equalPolicy: EqualHighPolicy = 'KEEP_LATEST'
): SwingPoint[] {
  if (!rawSwings || rawSwings.length === 0) return [];

  // Pass 1: Resolve consecutive same-type pivots
  const alternating: SwingPoint[] = [];

  for (const current of rawSwings) {
    if (alternating.length === 0) {
      alternating.push({ ...current });
      continue;
    }

    const last = alternating[alternating.length - 1];

    if (current.type === last.type) {
      if (current.type === 'HIGH') {
        if (current.price > last.price) {
          // Found higher high: replace previous
          alternating[alternating.length - 1] = { ...current };
        } else if (current.price === last.price) {
          if (equalPolicy === 'KEEP_LATEST') {
            alternating[alternating.length - 1] = { ...current };
          }
          // if 'KEEP_FIRST' or 'IGNORE', keep existing `last`
        }
      } else {
        // LOW
        if (current.price < last.price) {
          // Found lower low: replace previous
          alternating[alternating.length - 1] = { ...current };
        } else if (current.price === last.price) {
          if (equalPolicy === 'KEEP_LATEST') {
            alternating[alternating.length - 1] = { ...current };
          }
        }
      }
    } else {
      // Opposite type: add to alternating list
      alternating.push({ ...current });
    }
  }

  // Pass 2: Apply Minimum Swing Distance Filter (percentage threshold)
  // If threshold is 0 or very small, return alternating list directly
  if (minSwingPercent <= 0 || alternating.length < 2) {
    return alternating;
  }

  const distanceFiltered: SwingPoint[] = [];

  for (const swing of alternating) {
    if (distanceFiltered.length === 0) {
      distanceFiltered.push({ ...swing });
      continue;
    }

    const last = distanceFiltered[distanceFiltered.length - 1];

    if (swing.type === last.type) {
      // Handle consecutive from previous filter adjustments
      if (swing.type === 'HIGH') {
        if (swing.price > last.price) {
          distanceFiltered[distanceFiltered.length - 1] = { ...swing };
        }
      } else {
        if (swing.price < last.price) {
          distanceFiltered[distanceFiltered.length - 1] = { ...swing };
        }
      }
      continue;
    }

    // Opposite type: calculate percentage move
    const percentMove = (Math.abs(swing.price - last.price) / last.price) * 100;

    if (percentMove >= minSwingPercent) {
      distanceFiltered.push({ ...swing });
    } else {
      // Noise swing: if it does not satisfy the percentage threshold, check if subsequent price
      // extends the last pivot or if it should be skipped
      // If we skip this swing, the next swing might be of the same type as `last`,
      // which will be handled in the next loop iteration.
    }
  }

  // Final sanity pass to guarantee strict alternation
  const finalResult: SwingPoint[] = [];
  for (const s of distanceFiltered) {
    if (finalResult.length === 0) {
      finalResult.push(s);
      continue;
    }
    const prev = finalResult[finalResult.length - 1];
    if (s.type === prev.type) {
      if (s.type === 'HIGH' && s.price > prev.price) {
        finalResult[finalResult.length - 1] = s;
      } else if (s.type === 'LOW' && s.price < prev.price) {
        finalResult[finalResult.length - 1] = s;
      }
    } else {
      finalResult.push(s);
    }
  }

  return finalResult;
}

