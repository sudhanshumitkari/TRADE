import { IChartApi, ISeriesApi, LineData, UTCTimestamp, LineStyle } from 'lightweight-charts';
import { DowStructureSegment, DowEngineConfig } from '../types/dow';

/**
 * Draws connected Dow Theory price-structure line segments on TradingView Lightweight Charts.
 * Automatically clears previous series to prevent leaks and maintains candle autoscale.
 */
export function drawStructureLines(
  chart: IChartApi,
  segments: DowStructureSegment[],
  config: DowEngineConfig,
  existingSeries: ISeriesApi<'Line'>[] = []
): ISeriesApi<'Line'>[] {
  // Clear any existing series
  for (const s of existingSeries) {
    try {
      chart.removeSeries(s);
    } catch {
      // ignore
    }
  }

  if (!config.showStructureLines || !segments || segments.length === 0) {
    return [];
  }

  const createdSeries: ISeriesApi<'Line'>[] = [];

  for (const seg of segments) {
    if (!seg.startTime || !seg.endTime) continue;

    // Line style: 0: Solid, 2: Dashed for transition
    const isTrans = seg.classification === 'TRANSITION' || seg.classification === 'NEUTRAL';
    const lineStyle = isTrans ? LineStyle.Dashed : LineStyle.Solid;

    const lineSeries = chart.addLineSeries({
      color: seg.color,
      lineWidth: (config.lineWidth || 2) as any,
      lineStyle: lineStyle,
      crosshairMarkerVisible: false,
      priceLineVisible: false,
      lastValueVisible: false,
      baseLineVisible: false,
      autoscaleInfoProvider: () => null, // Avoid disrupting candlestick vertical scaling
    });

    const data: LineData[] = [
      {
        time: seg.startTime as UTCTimestamp,
        value: seg.startPrice,
      },
      {
        time: seg.endTime as UTCTimestamp,
        value: seg.endPrice,
      },
    ];

    lineSeries.setData(data);
    createdSeries.push(lineSeries);
  }

  return createdSeries;
}

