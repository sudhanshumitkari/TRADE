import { IChartApi, ISeriesApi, LineData, UTCTimestamp } from 'lightweight-charts';
import { ElliottImpulsePattern, ElliottCorrectivePattern, WaveDegree } from '../types/elliott';
import { DEGREE_STYLES } from './colors';

/**
 * Draws wave lines on TradingView Lightweight Charts by attaching lightweight line series for each segment.
 */
export function drawWaveLines(
  chart: IChartApi,
  patterns: (ElliottImpulsePattern | ElliottCorrectivePattern)[],
  existingSeries: ISeriesApi<'Line'>[] = []
): ISeriesApi<'Line'>[] {
  // Clear any existing series first
  for (const s of existingSeries) {
    try {
      chart.removeSeries(s);
    } catch {
      // ignore
    }
  }

  const createdSeries: ISeriesApi<'Line'>[] = [];

  for (const pattern of patterns) {
    const degree = (pattern.degree === 'all' ? 'intermediate' : pattern.degree) as
      | 'minor'
      | 'intermediate'
      | 'major';
    const style = DEGREE_STYLES[degree] || DEGREE_STYLES.intermediate;

    for (const seg of pattern.segments) {
      if (!seg.startTime || !seg.endTime) continue;

      const lineSeries = chart.addLineSeries({
        color: seg.color,
        lineWidth: style.lineWidth as any,
        lineStyle: style.lineStyle,
        crosshairMarkerVisible: false,
        priceLineVisible: false,
        lastValueVisible: false,
        baseLineVisible: false,
        autoscaleInfoProvider: () => null, // Avoid breaking candle autoscale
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
  }

  return createdSeries;
}

