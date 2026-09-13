import { IChartApi, ISeriesApi, SeriesMarker, UTCTimestamp } from 'lightweight-charts';
import { DowAnalysisResult, DowEngineConfig } from '../types/dow';
import { drawStructureLines } from './drawStructureLines';
import { drawStructureMarkers } from './drawStructureMarkers';

export class DowTheoryRenderer {
  private chart: IChartApi | null = null;
  private candleSeries: ISeriesApi<'Candlestick'> | null = null;
  private lineSeries: ISeriesApi<'Line'>[] = [];
  private baseMarkers: SeriesMarker<UTCTimestamp>[] = [];
  private externalMarkers: SeriesMarker<UTCTimestamp>[] = [];

  constructor(chart: IChartApi, candleSeries: ISeriesApi<'Candlestick'>) {
    this.chart = chart;
    this.candleSeries = candleSeries;
  }

  public setBaseMarkers(markers: SeriesMarker<UTCTimestamp>[]) {
    this.baseMarkers = markers;
  }

  public setExternalMarkers(markers: SeriesMarker<UTCTimestamp>[]) {
    this.externalMarkers = markers;
  }

  public renderLinesOnly(segments: any[], config: DowEngineConfig): void {
    if (!this.chart) return;
    this.lineSeries = drawStructureLines(
      this.chart,
      segments,
      config,
      this.lineSeries
    );
  }

  public getMarkers(result: DowAnalysisResult, config: DowEngineConfig): SeriesMarker<UTCTimestamp>[] {
    return drawStructureMarkers(
      result.alternatingSwings,
      result.events,
      config
    );
  }

  public render(result: DowAnalysisResult, config: DowEngineConfig): void {
    if (!this.chart || !this.candleSeries) return;

    // 1. Draw Connected Structure Lines
    this.renderLinesOnly(result.segments, config);

    // 2. Generate Dow Structure Markers
    const dowMarkers = this.getMarkers(result, config);

    // Combine base markers, external markers (e.g. Elliott), and Dow markers
    const allMarkers = [...this.baseMarkers, ...this.externalMarkers, ...dowMarkers].sort(
      (a, b) => (a.time as number) - (b.time as number)
    );

    try {
      this.candleSeries.setMarkers(allMarkers);
    } catch {
      // ignore
    }
  }

  public clearLines(): void {
    if (this.chart && this.lineSeries.length > 0) {
      for (const s of this.lineSeries) {
        try {
          this.chart.removeSeries(s);
        } catch {
          // ignore
        }
      }
      this.lineSeries = [];
    }
  }

  public clearAll(): void {
    this.clearLines();
    if (this.candleSeries) {
      try {
        const combined = [...this.baseMarkers, ...this.externalMarkers].sort(
          (a, b) => (a.time as number) - (b.time as number)
        );
        this.candleSeries.setMarkers(combined);
      } catch {
        // ignore
      }
    }
  }

  public destroy(): void {
    this.clearAll();
    this.chart = null;
    this.candleSeries = null;
  }
}
