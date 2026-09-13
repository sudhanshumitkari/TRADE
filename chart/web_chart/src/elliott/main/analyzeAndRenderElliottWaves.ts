import { IChartApi, ISeriesApi } from 'lightweight-charts';
import { CandleData } from '../../types/chart';
import { ElliottEngineConfig, ElliottAnalysisResult } from '../types/elliott';
import { ElliottWaveAnalyzer } from './ElliottWaveAnalyzer';
import { ElliottWaveRenderer } from '../visualization/ElliottWaveRenderer';

/**
 * High-level helper to execute Elliott Wave detection and render the overlays directly on a chart.
 */
export function analyzeAndRenderElliottWaves(
  chart: IChartApi,
  candleSeries: ISeriesApi<'Candlestick'>,
  candles: CandleData[],
  options: Partial<ElliottEngineConfig> = {},
  existingRenderer?: ElliottWaveRenderer
): {
  analyzer: ElliottWaveAnalyzer;
  renderer: ElliottWaveRenderer;
  result: ElliottAnalysisResult;
} {
  const analyzer = new ElliottWaveAnalyzer(options);
  const result = analyzer.analyze(candles);
  const renderer = existingRenderer || new ElliottWaveRenderer(chart, candleSeries);

  renderer.render(result.highestConfidencePatterns, result.pivots, analyzer.getConfig());

  return { analyzer, renderer, result };
}

