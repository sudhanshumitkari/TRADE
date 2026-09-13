import { IChartApi, ISeriesApi } from 'lightweight-charts';

/**
 * Removes all rendered Elliott Wave line series from the chart and clears references.
 */
export function clearPreviousPatterns(
  chart: IChartApi | null,
  seriesList: ISeriesApi<'Line'>[]
): ISeriesApi<'Line'>[] {
  if (!chart || !Array.isArray(seriesList)) {
    return [];
  }

  for (const series of seriesList) {
    try {
      chart.removeSeries(series);
    } catch {
      // ignore
    }
  }

  return [];
}

