import React, { useEffect, useRef, useState, useCallback } from 'react';
import {
  createChart,
  IChartApi,
  ISeriesApi,
  CrosshairMode,
  LineStyle,
  UTCTimestamp,
  SeriesMarker,
} from 'lightweight-charts';
import { CandleData, HoverData } from '../types/chart';
import {
  ElliottWaveAnalyzer,
  ElliottWaveRenderer,
  ElliottEngineConfig,
  ElliottAnalysisResult,
  DEFAULT_ELLIOTT_CONFIG,
  drawWaveLabels,
} from '../elliott';
import { ElliottWaveDebugModal } from '../elliott/components/ElliottWaveDebugModal';
import {
  DowTheoryEngine,
  DowTheoryRenderer,
  DowEngineConfig,
  DowAnalysisResult,
  DEFAULT_DOW_CONFIG,
  DowTrendPanel,
  DowControlModal,
  DowDebugModal,
} from '../dow';

interface TradingViewChartProps {
  candles: CandleData[];
  dataVersion?: number;
  onHoverData: (data: HoverData | null) => void;
  onLatestData: (data: HoverData | null) => void;
}

export const TradingViewChart: React.FC<TradingViewChartProps> = ({
  candles,
  dataVersion,
  onHoverData,
  onLatestData,
}) => {
  const chartContainerRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const candleSeriesRef = useRef<ISeriesApi<'Candlestick'> | null>(null);
  const prevDataVersionRef = useRef<number>(-1);
  const volumeSeriesRef = useRef<ISeriesApi<'Histogram'> | null>(null);

  // Elliott Wave state & instances
  const [elliottEnabled, setElliottEnabled] = useState<boolean>(false);
  const [elliottConfig, setElliottConfig] = useState<ElliottEngineConfig>(DEFAULT_ELLIOTT_CONFIG);
  const [analysisResult, setAnalysisResult] = useState<ElliottAnalysisResult | null>(null);
  const [isDebugModalOpen, setIsDebugModalOpen] = useState<boolean>(false);

  const analyzerRef = useRef<ElliottWaveAnalyzer>(new ElliottWaveAnalyzer(DEFAULT_ELLIOTT_CONFIG));
  const rendererRef = useRef<ElliottWaveRenderer | null>(null);

  // Dow Theory state & instances
  const [dowEnabled, setDowEnabled] = useState<boolean>(false);
  const [dowConfig, setDowConfig] = useState<DowEngineConfig>(DEFAULT_DOW_CONFIG);
  const [dowResult, setDowResult] = useState<DowAnalysisResult | null>(null);
  const [isDowDebugOpen, setIsDowDebugOpen] = useState<boolean>(false);
  const [isDowConfigOpen, setIsDowConfigOpen] = useState<boolean>(false);

  const dowEngineRef = useRef<DowTheoryEngine>(new DowTheoryEngine(DEFAULT_DOW_CONFIG));
  const dowRendererRef = useRef<DowTheoryRenderer | null>(null);
  const prevCandlesMetaRef = useRef<{ firstTime: number; length: number } | null>(null);

  // Initialize chart
  useEffect(() => {
    if (!chartContainerRef.current) return;

    const container = chartContainerRef.current;

    const chart = createChart(container, {
      width: container.clientWidth,
      height: container.clientHeight,
      layout: {
        background: { color: '#000000' },
        textColor: '#848e9c',
        fontSize: 12,
        fontFamily: '-apple-system, BlinkMacSystemFont, "Trebuchet MS", Roboto, sans-serif',
        attributionLogo: false,
      },
      grid: {
        vertLines: { color: '#141720', style: LineStyle.Solid },
        horzLines: { color: '#141720', style: LineStyle.Solid },
      },
      crosshair: {
        mode: CrosshairMode.Normal,
        vertLine: {
          color: '#758696',
          width: 1,
          style: LineStyle.Dashed,
          labelBackgroundColor: '#1e222d',
        },
        horzLine: {
          color: '#758696',
          width: 1,
          style: LineStyle.Dashed,
          labelBackgroundColor: '#1e222d',
        },
      },
      rightPriceScale: {
        borderColor: '#1e222d',
        borderVisible: true,
        scaleMargins: {
          top: 0.1,
          bottom: 0.22,
        },
      },
      timeScale: {
        borderColor: '#1e222d',
        borderVisible: true,
        timeVisible: true,
        secondsVisible: false,
        tickMarkFormatter: (time: number) => {
          const date = new Date(time * 1000);
          const hours = date.getHours().toString().padStart(2, '0');
          const minutes = date.getMinutes().toString().padStart(2, '0');
          if (hours === '09' && minutes === '15') {
            return date.getDate().toString();
          }
          return `${hours}:${minutes}`;
        },
      },
      handleScroll: {
        mouseWheel: true,
        pressedMouseMove: true,
        horzTouchDrag: true,
        vertTouchDrag: true,
      },
      handleScale: {
        axisPressedMouseMove: true,
        mouseWheel: true,
        pinch: true,
      },
    });

    // Add Candlestick Series
    const candleSeries = chart.addCandlestickSeries({
      upColor: '#089981',
      downColor: '#f23645',
      borderVisible: false,
      wickUpColor: '#089981',
      wickDownColor: '#f23645',
      priceFormat: {
        type: 'price',
        precision: 1,
        minMove: 0.05,
      },
    });

    // Add Volume Histogram Series in bottom pane
    const volumeSeries = chart.addHistogramSeries({
      color: '#26a69a',
      priceFormat: {
        type: 'volume',
      },
      priceScaleId: '', // Separate price scale overlay
    });

    volumeSeries.priceScale().applyOptions({
      scaleMargins: {
        top: 0.75,
        bottom: 0,
      },
    });

    chartRef.current = chart;
    candleSeriesRef.current = candleSeries;
    volumeSeriesRef.current = volumeSeries;

    // Instantiate Elliott Wave Renderer
    rendererRef.current = new ElliottWaveRenderer(chart, candleSeries);

    // Instantiate Dow Theory Renderer
    dowRendererRef.current = new DowTheoryRenderer(chart, candleSeries);

    // Crosshair move handler
    chart.subscribeCrosshairMove((param) => {
      if (!param.time || !param.seriesData.size) {
        onHoverData(null);
        return;
      }

      const candleData = param.seriesData.get(candleSeries) as any;
      const volData = param.seriesData.get(volumeSeries) as any;

      if (candleData) {
        const o = candleData.open ?? 0;
        const h = candleData.high ?? 0;
        const l = candleData.low ?? 0;
        const c = candleData.close ?? 0;
        const v = volData?.value ?? 0;
        const change = c - o;
        const changePercent = o > 0 ? (change / o) * 100 : 0;

        onHoverData({
          time: typeof param.time === 'number' ? param.time : (param.time as any),
          open: o,
          high: h,
          low: l,
          close: c,
          volume: v,
          change,
          changePercent,
        });
      } else {
        onHoverData(null);
      }
    });

    // Resize observer for responsive layout
    const resizeObserver = new ResizeObserver((entries) => {
      if (!entries || entries.length === 0 || !entries[0].contentRect) return;
      const { width, height } = entries[0].contentRect;
      // Do NOT collapse chart canvas when tab is hidden (dimensions 0x0)
      if (width > 0 && height > 0 && chartRef.current) {
        chartRef.current.applyOptions({ width, height });
      }
    });

    resizeObserver.observe(container);

    const triggerResize = () => {
      if (!container || !chartRef.current) return;
      const w = container.clientWidth || container.offsetWidth;
      const h = container.clientHeight || container.offsetHeight;
      if (w > 0 && h > 0) {
        chartRef.current.applyOptions({ width: w, height: h });
      }
    };

    window.addEventListener('resize', triggerResize);
    (window as any).resizeChart = triggerResize;

    return () => {
      window.removeEventListener('resize', triggerResize);
      delete (window as any).resizeChart;
      resizeObserver.disconnect();
      if (rendererRef.current) {
        rendererRef.current.destroy();
        rendererRef.current = null;
      }
      if (dowRendererRef.current) {
        dowRendererRef.current.destroy();
        dowRendererRef.current = null;
      }
      chart.remove();
      chartRef.current = null;
    };
  }, []);

  // Handler for config modifications
  const handleConfigChange = useCallback((newConfig: Partial<ElliottEngineConfig>) => {
    setElliottConfig((prev) => {
      const updated = {
        ...prev,
        ...newConfig,
        degrees: {
          ...prev.degrees,
          ...(newConfig.degrees || {}),
        },
      };
      analyzerRef.current.setConfig(updated);
      return updated;
    });
  }, []);

  // Broadcast technical engine status changes to UI (e.g. ChartHeader)
  useEffect(() => {
    window.dispatchEvent(
      new CustomEvent('elliott-status-changed', { detail: { enabled: elliottEnabled } })
    );
  }, [elliottEnabled]);

  useEffect(() => {
    window.dispatchEvent(
      new CustomEvent('dow-status-changed', { detail: { enabled: dowEnabled } })
    );
  }, [dowEnabled]);

  // Update chart series data when candles prop changes
  // Expose analyzeElliottWaves, toggleElliottWaves, openElliottDebugModal to window for programmatic/Python usage
  useEffect(() => {
    window.analyzeElliottWaves = (customCandles?: CandleData[], customOptions?: any) => {
      const dataToAnalyze = customCandles || candles;
      const analyzer = customOptions ? new ElliottWaveAnalyzer(customOptions) : analyzerRef.current;
      return analyzer.analyze(dataToAnalyze, true);
    };

    window.toggleElliottWaves = (enabled?: boolean) => {
      const targetState = typeof enabled === 'boolean' ? enabled : !elliottEnabled;
      setElliottEnabled(targetState);
      if (!targetState) {
        if (rendererRef.current) {
          rendererRef.current.clearAll();
        }
        setAnalysisResult(null);
      } else {
        if (rendererRef.current && candles && candles.length >= 10) {
          const result = analyzerRef.current.analyze(candles);
          setAnalysisResult(result);
          rendererRef.current.render(
            result.highestConfidencePatterns,
            result.pivots,
            elliottConfig
          );
        }
      }
    };

    window.clearElliottWaves = () => {
      setElliottEnabled(false);
      if (rendererRef.current) {
        rendererRef.current.clearAll();
      }
      setAnalysisResult(null);
    };

    window.openElliottDebugModal = () => {
      setIsDebugModalOpen(true);
    };

    window.setElliottConfig = (newConfig: Partial<ElliottEngineConfig>) => {
      handleConfigChange(newConfig);
    };

    window.getElliottStatus = () => {
      return {
        enabled: elliottEnabled,
        patternCount: analysisResult?.highestConfidencePatterns.length || 0,
        pivotsCount: analysisResult?.pivots.length || 0,
        patterns: analysisResult?.highestConfidencePatterns || [],
      };
    };

    // Dow Theory Window Bridge
    window.analyzeDowTheory = (customCandles?: CandleData[], customOptions?: any) => {
      const dataToAnalyze = customCandles || candles;
      const engine = customOptions ? new DowTheoryEngine(customOptions) : dowEngineRef.current;
      return engine.analyze(dataToAnalyze);
    };

    window.toggleDowTheory = (enabled?: boolean) => {
      const targetState = typeof enabled === 'boolean' ? enabled : !dowEnabled;
      setDowEnabled(targetState);
      if (!targetState) {
        if (dowRendererRef.current) {
          dowRendererRef.current.clearAll();
        }
        setDowResult(null);
      } else {
        if (dowRendererRef.current && candles && candles.length >= 5) {
          const res = dowEngineRef.current.analyze(candles);
          setDowResult(res);
          dowRendererRef.current.render(res, dowConfig);
        }
      }
    };

    window.clearDowTheory = () => {
      setDowEnabled(false);
      if (dowRendererRef.current) {
        dowRendererRef.current.clearAll();
      }
      setDowResult(null);
    };

    window.openDowDebugModal = () => {
      setIsDowDebugOpen(true);
    };

    window.openDowConfigModal = () => {
      setIsDowConfigOpen(true);
    };

    window.setDowConfig = (newConfig: Partial<DowEngineConfig>) => {
      setDowConfig((prev) => {
        const updated = {
          ...prev,
          ...newConfig,
          colors: {
            ...prev.colors,
            ...(newConfig.colors || {}),
          },
        };
        dowEngineRef.current.setConfig(updated);
        return updated;
      });
    };

    window.getDowStatus = () => {
      return {
        enabled: dowEnabled,
        trend: dowResult?.trend.direction || 'NEUTRAL',
        phase: dowResult?.trend.phase || 'UNKNOWN',
        confidence: dowResult?.trend.confidence || 0,
        swingsCount: dowResult?.alternatingSwings.length || 0,
        lastHH: dowResult?.structure.lastHH?.price || null,
        lastHL: dowResult?.structure.lastHL?.price || null,
        lastLH: dowResult?.structure.lastLH?.price || null,
        lastLL: dowResult?.structure.lastLL?.price || null,
        structureIntact:
          dowResult?.structure.bullishStructureIntact ||
          dowResult?.structure.bearishStructureIntact ||
          false,
        result: dowResult,
      };
    };

    window.fitContent = () => {
      if (chartRef.current) {
        chartRef.current.timeScale().fitContent();
      }
    };
  }, [candles, elliottEnabled, analysisResult, handleConfigChange, dowEnabled, dowResult, dowConfig]);

  // Update chart series data and run Elliott Wave detection
  useEffect(() => {
    if (!chartRef.current || !candleSeriesRef.current || !volumeSeriesRef.current) return;

    if (!candles || candles.length === 0) {
      candleSeriesRef.current.setData([]);
      volumeSeriesRef.current.setData([]);
      prevCandlesMetaRef.current = null;
      if (rendererRef.current) {
        rendererRef.current.clearAll();
      }
      setAnalysisResult(null);
      onLatestData(null);
      return;
    }

    const firstTime = candles[0].time as number;
    const isFullLoad =
      (dataVersion !== undefined && dataVersion !== prevDataVersionRef.current) ||
      !prevCandlesMetaRef.current ||
      prevCandlesMetaRef.current.firstTime !== firstTime ||
      Math.abs(candles.length - prevCandlesMetaRef.current.length) > 2;

    if (dataVersion !== undefined) {
      prevDataVersionRef.current = dataVersion;
    }

    if (isFullLoad) {
      // Format full candlestick data
      const formattedCandles = candles.map((c) => ({
        time: c.time as UTCTimestamp,
        open: c.open,
        high: c.high,
        low: c.low,
        close: c.close,
      }));

      // Format full volume data with matching color
      const formattedVolumes = candles.map((c) => ({
        time: c.time as UTCTimestamp,
        value: c.volume || 0,
        color: c.close >= c.open ? 'rgba(8, 153, 129, 0.45)' : 'rgba(242, 54, 69, 0.45)',
      }));

      candleSeriesRef.current.setData(formattedCandles);
      volumeSeriesRef.current.setData(formattedVolumes);

      // Only fit content on initial/full load of a symbol or timeframe
      chartRef.current.timeScale().fitContent();
    } else {
      // Incremental live streaming tick: update only the latest candle in place
      const latest = candles[candles.length - 1];
      const formattedLatestCandle = {
        time: latest.time as UTCTimestamp,
        open: latest.open,
        high: latest.high,
        low: latest.low,
        close: latest.close,
      };
      const formattedLatestVolume = {
        time: latest.time as UTCTimestamp,
        value: latest.volume || 0,
        color: latest.close >= latest.open ? 'rgba(8, 153, 129, 0.45)' : 'rgba(242, 54, 69, 0.45)',
      };

      candleSeriesRef.current.update(formattedLatestCandle);
      volumeSeriesRef.current.update(formattedLatestVolume);
      // NOTE: Do NOT call fitContent() here! User pan, scroll, and zoom remain intact.
    }

    prevCandlesMetaRef.current = {
      firstTime,
      length: candles.length,
    };

    // Add marker on the latest candle matching the purple flash in screenshot
    // Prepare base markers (latest bar marker)
    const latest = candles[candles.length - 1];
    let baseMarkers: SeriesMarker<UTCTimestamp>[] = [];
    if (latest) {
      baseMarkers = [
        {
          time: latest.time as UTCTimestamp,
          position: 'belowBar',
          color: '#9c27b0',
          shape: 'circle',
          text: '⚡',
          size: 1,
        },
      ];

      const o = latest.open;
      const h = latest.high;
      const l = latest.low;
      const c = latest.close;
      const v = latest.volume || 0;
      const change = c - o;
      const changePercent = o > 0 ? (change / o) * 100 : 0;

      onLatestData({
        time: latest.time,
        open: o,
        high: h,
        low: l,
        close: c,
        volume: v,
        change,
        changePercent,
      });
    }

    // Markers collection
    const allMarkers: SeriesMarker<UTCTimestamp>[] = [...baseMarkers];

    // Run Elliott Wave Analysis & Render Overlays
    if (rendererRef.current) {
      if (elliottEnabled && candles.length >= 10) {
        const result = analyzerRef.current.analyze(candles);
        setAnalysisResult(result);
        rendererRef.current.renderLinesOnly(
          result.highestConfidencePatterns,
          elliottConfig
        );
        const elliottMarkers = drawWaveLabels(
          result.highestConfidencePatterns,
          result.pivots,
          elliottConfig.showPivots,
          elliottConfig.showLabels
        );
        allMarkers.push(...elliottMarkers);
      } else {
        rendererRef.current.clearLines();
        setAnalysisResult(null);
      }
    }

    // Run Dow Theory Price-Structure Analysis & Render Overlays
    if (dowRendererRef.current) {
      if (dowEnabled && candles.length >= 5) {
        const res = dowEngineRef.current.analyze(candles);
        setDowResult(res);
        dowRendererRef.current.renderLinesOnly(res.segments, dowConfig);
        const dowMarkers = dowRendererRef.current.getMarkers(res, dowConfig);
        allMarkers.push(...dowMarkers);
      } else {
        dowRendererRef.current.clearLines();
        setDowResult(null);
      }
    }

    allMarkers.sort((a, b) => (a.time as number) - (b.time as number));
    try {
      candleSeriesRef.current.setMarkers(allMarkers);
    } catch {
      // ignore
    }
  }, [candles, dataVersion, elliottEnabled, elliottConfig, dowEnabled, dowConfig]);

  return (
    <div style={styles.chartWrapper}>
      <div ref={chartContainerRef} style={styles.chartContainer} />

      {/* Dow Theory Real-Time Trend HUD Panel */}
      <DowTrendPanel
        result={dowResult}
        visible={dowEnabled}
        onOpenSettings={() => setIsDowConfigOpen(true)}
        onOpenDebug={() => setIsDowDebugOpen(true)}
      />

      {/* Dow Theory Configuration Modal */}
      <DowControlModal
        isOpen={isDowConfigOpen}
        onClose={() => setIsDowConfigOpen(false)}
        config={dowConfig}
        onSaveConfig={(cfg) => {
          setDowConfig((prev) => {
            const updated = {
              ...prev,
              ...cfg,
              colors: {
                ...prev.colors,
                ...(cfg.colors || {}),
              },
            };
            dowEngineRef.current.setConfig(updated);
            return updated;
          });
        }}
        onResetDefaults={() => {
          setDowConfig(DEFAULT_DOW_CONFIG);
          dowEngineRef.current.setConfig(DEFAULT_DOW_CONFIG);
        }}
        enabled={dowEnabled}
        onToggleEnabled={(en) => setDowEnabled(en)}
      />

      {/* Dow Theory Diagnostic Debug Inspector */}
      <DowDebugModal
        isOpen={isDowDebugOpen}
        onClose={() => setIsDowDebugOpen(false)}
        result={dowResult}
      />

      {/* Elliott Wave Debug & Inspection Modal */}
      <ElliottWaveDebugModal
        isOpen={isDebugModalOpen}
        onClose={() => setIsDebugModalOpen(false)}
        analysisResult={analysisResult}
      />
    </div>
  );
};

const styles: { [key: string]: React.CSSProperties } = {
  chartWrapper: {
    position: 'relative',
    width: '100%',
    height: '100%',
    overflow: 'hidden',
    backgroundColor: '#000000',
  },
  chartContainer: {
    width: '100%',
    height: '100%',
  },
};
