import { Pivot } from '../types/elliott';

/**
 * Enforces strict alternating swing points (High -> Low -> High -> Low)
 * and eliminates market micro-noise below minimum price movement thresholds.
 */
export function filterNoise(
  rawPivots: Pivot[],
  minPercent: number = 0.01,
  minCandlesSeparation: number = 2
): Pivot[] {
  if (!rawPivots || rawPivots.length <= 1) {
    return rawPivots || [];
  }

  // Step 1: Consolidate consecutive pivots of the same type
  const consolidated: Pivot[] = [];

  for (let i = 0; i < rawPivots.length; i++) {
    const current = rawPivots[i];
    if (consolidated.length === 0) {
      consolidated.push(current);
      continue;
    }

    const last = consolidated[consolidated.length - 1];

    if (last.type === current.type) {
      // If both are highs, keep the higher high
      if (current.type === 'high') {
        if (current.price >= last.price) {
          consolidated[consolidated.length - 1] = current;
        }
      } else {
        // If both are lows, keep the lower low
        if (current.price <= last.price) {
          consolidated[consolidated.length - 1] = current;
        }
      }
    } else {
      consolidated.push(current);
    }
  }

  if (consolidated.length <= 2) {
    return consolidated;
  }

  // Step 2: Zigzag noise filter based on percentage movement and candle separation
  let filtered: Pivot[] = [...consolidated];
  let changed = true;
  let iterations = 0;

  while (changed && filtered.length > 2 && iterations < 10) {
    changed = false;
    iterations++;
    const nextFiltered: Pivot[] = [filtered[0]];

    for (let i = 1; i < filtered.length - 1; i++) {
      const prev = nextFiltered[nextFiltered.length - 1];
      const curr = filtered[i];
      const next = filtered[i + 1];

      const priceMovePercent = Math.abs(curr.price - prev.price) / (prev.price || 1);
      const candleDist = Math.abs(curr.index - prev.index);

      // If the move is too small and too short to be a valid wave leg, prune it
      if (priceMovePercent < minPercent * 0.4 && candleDist < minCandlesSeparation) {
        // Skip current and allow consolidation with next
        changed = true;
      } else {
        nextFiltered.push(curr);
      }
    }
    nextFiltered.push(filtered[filtered.length - 1]);

    // Re-consolidate identical types if any emerged after pruning
    const reConsolidated: Pivot[] = [];
    for (const p of nextFiltered) {
      if (reConsolidated.length === 0) {
        reConsolidated.push(p);
        continue;
      }
      const prev = reConsolidated[reConsolidated.length - 1];
      if (prev.type === p.type) {
        if (p.type === 'high') {
          if (p.price >= prev.price) reConsolidated[reConsolidated.length - 1] = p;
        } else {
          if (p.price <= prev.price) reConsolidated[reConsolidated.length - 1] = p;
        }
      } else {
        reConsolidated.push(p);
      }
    }

    filtered = reConsolidated;
  }

  return filtered;
}

