import { IChartApi, ISeriesApi, SeriesMarker, UTCTimestamp } from 'lightweight-charts';
import {
  ElliottImpulsePattern,
  ElliottCorrectivePattern,
  Pivot,
  ElliottEngineConfig,
} from '../types/elliott';
import { drawWaveLines } from './drawWaveLines';
import { drawWaveLabels } from './drawWaveLabels';
import { clearPreviousPatterns } from './clearPreviousPatterns';

export class ElliottWaveRenderer {
  private chart: IChartApi | null = null;
  private candleSeries: ISeriesApi<'Candlestick'> | null = null;
  private lineSeries: ISeriesApi<'Line'>[] = [];
  private baseMarkers: SeriesMarker<UTCTimestamp>[] = [];

  constructor(chart: IChartApi, candleSeries: ISeriesApi<'Candlestick'>) {
    this.chart = chart;
    this.candleSeries = candleSeries;
  }

  public setBaseMarkers(markers: SeriesMarker<UTCTimestamp>[]) {
    this.baseMarkers = markers;
  }

  public renderLinesOnly(patterns: (ElliottImpulsePattern | ElliottCorrectivePattern)[], config: ElliottEngineConfig) {
    if (!this.chart) return;
    if (config.showLines) {
      this.lineSeries = drawWaveLines(this.chart, patterns, this.lineSeries);
    } else {
      this.clearLines();
    }
  }

  public render(
    patterns: (ElliottImpulsePattern | ElliottCorrectivePattern)[],
    pivots: Pivot[],
    config: ElliottEngineConfig
  ) {
    if (!this.chart || !this.candleSeries) return;

    // 1. Draw Wave Line Series if enabled
    this.renderLinesOnly(patterns, config);

    // 2. Generate and Set Wave & Pivot Markers
    const waveMarkers = drawWaveLabels(
      patterns,
      pivots,
      config.showPivots,
      config.showLabels
    );

    // Merge base markers (e.g. latest candle flash marker) with wave markers
    const allMarkers = [...this.baseMarkers, ...waveMarkers].sort(
      (a, b) => (a.time as number) - (b.time as number)
    );

    try {
      this.candleSeries.setMarkers(allMarkers);
    } catch {
      // ignore
    }
  }

  public clearLines() {
    if (this.chart && this.lineSeries.length > 0) {
      this.lineSeries = clearPreviousPatterns(this.chart, this.lineSeries);
    }
  }

  public clearAll() {
    this.clearLines();
    if (this.candleSeries) {
      try {
        this.candleSeries.setMarkers(this.baseMarkers);
      } catch {
        // ignore
      }
    }
  }

  public destroy() {
    this.clearAll();
    this.chart = null;
    this.candleSeries = null;
  }
}

