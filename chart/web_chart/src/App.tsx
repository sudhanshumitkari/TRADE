import React, { useEffect, useState, useCallback, useRef } from 'react';
import { CandleData, HoverData, SymbolMeta } from './types/chart';
import { ChartHeader } from './components/ChartHeader';
import { TradingViewChart } from './components/TradingViewChart';
import { RightSidebar } from './components/RightSidebar';
import { BottomToolbar } from './components/BottomToolbar';

export const App: React.FC = () => {
  const [candles, setCandles] = useState<CandleData[]>([]);
  const [dataVersion, setDataVersion] = useState<number>(0);
  const [hoverData, setHoverData] = useState<HoverData | null>(null);
  const [latestData, setLatestData] = useState<HoverData | null>(null);
  const [isLive, setIsLive] = useState<boolean>(true);
  const [activeTimeframe, setActiveTimeframe] = useState<string>('1m');
  const [noData, setNoData] = useState<boolean>(false);
  const [noDataMessage, setNoDataMessage] = useState<string>('');
  const [symbolMeta, setSymbolMeta] = useState<SymbolMeta>({
    symbol: 'Select Instrument',
    fullName: 'Historical & Live Market Feed',
    timeframe: '1m',
    exchange: 'NSE',
    lastDayClose: 0,
  });

  const candlesRef = useRef<CandleData[]>([]);
  candlesRef.current = candles;

  // Initialize bridge to Python / Window
  useEffect(() => {
    // 1. Setup global window functions
    window.loadChartData = (
      newData: CandleData[],
      symbol?: string,
      timeframe?: string,
      fullName?: string,
      exchange?: string
    ) => {
      const cleanSymbol = symbol ? String(symbol).replace(/[📈📊💰]/g, '').trim() : '';
      if (cleanSymbol) {
        setSymbolMeta((prev) => ({
          ...prev,
          symbol: cleanSymbol,
          timeframe: timeframe || prev.timeframe,
          fullName: fullName || cleanSymbol,
          exchange: exchange || 'NSE',
        }));
      }
      if (timeframe) {
        setActiveTimeframe(timeframe);
      }

      if (Array.isArray(newData) && newData.length > 0) {
        setCandles(newData);
        setDataVersion((v) => v + 1);
        setNoData(false);
      } else {
        setCandles([]);
        setDataVersion((v) => v + 1);
        setHoverData(null);
        setLatestData(null);
        setNoData(true);
        setNoDataMessage(
          `No historical OHLCV data found for ${cleanSymbol || symbolMeta.symbol} (${timeframe || activeTimeframe})`
        );
      }
    };

    window.showNoData = (symbol?: string, timeframe?: string, message?: string) => {
      const cleanSymbol = symbol ? String(symbol).replace(/[📈📊💰]/g, '').trim() : '';
      setCandles([]);
      setDataVersion((v) => v + 1);
      setHoverData(null);
      setLatestData(null);
      setNoData(true);
      if (cleanSymbol) {
        setSymbolMeta((prev) => ({
          ...prev,
          symbol: cleanSymbol,
          timeframe: timeframe || prev.timeframe,
          fullName: cleanSymbol,
        }));
      }
      if (timeframe) {
        setActiveTimeframe(timeframe);
      }
      setNoDataMessage(
        message || `No historical data available for ${cleanSymbol || symbolMeta.symbol} (${timeframe || activeTimeframe})`
      );
    };

    window.updateCurrentCandle = (candle: CandleData) => {
      if (!candle || !candle.time) return;
      setNoData(false);
      setCandles((prev) => {
        if (prev.length === 0) return [candle];
        const last = prev[prev.length - 1];
        if (last.time === candle.time) {
          const updated = [...prev];
          updated[updated.length - 1] = candle;
          return updated;
        } else if (candle.time > last.time) {
          return [...prev, candle];
        }
        return prev;
      });
    };

    window.addDataPoint = (candle: CandleData) => {
      if (!candle || !candle.time) return;
      setNoData(false);
      setCandles((prev) => {
        const index = prev.findIndex((c) => c.time === candle.time);
        if (index >= 0) {
          const updated = [...prev];
          updated[index] = candle;
          return updated;
        }
        return [...prev, candle];
      });
    };

    window.resetChart = () => {
      setCandles([]);
      setDataVersion((v) => v + 1);
      setHoverData(null);
      setLatestData(null);
      setNoData(false);
    };

    window.updateLiveIndicator = (active: boolean) => {
      setIsLive(active);
    };

    window.setSymbol = (symbol: string, timeframe?: string, fullName?: string, exchange?: string) => {
      const cleanSymbol = symbol ? String(symbol).replace(/[📈📊💰]/g, '').trim() : '';
      setSymbolMeta((prev) => ({
        ...prev,
        symbol: cleanSymbol || prev.symbol,
        timeframe: timeframe || prev.timeframe,
        fullName: fullName || (cleanSymbol ? cleanSymbol : prev.fullName),
        exchange: exchange || prev.exchange,
      }));
      if (timeframe) {
        setActiveTimeframe(timeframe);
      }
    };

    window.chartReady = true;

    return () => {
      window.chartReady = false;
    };
  }, []);

  const handleTimeframeSelect = (timeframe: string) => {
    setActiveTimeframe(timeframe);
    setSymbolMeta((prev) => ({ ...prev, timeframe }));
    // The desktop host listens for this title marker and loads the matching
    // CSV/resampled timeframe. It is ignored when the chart is used in a browser.
    document.title = `chart-timeframe:${timeframe}`;
  };

  return (
    <div style={styles.appContainer}>
      {/* Chart Main Area */}
      <div style={styles.chartArea}>
        {/* Top Header Overlay */}
        <ChartHeader
          symbolMeta={symbolMeta}
          data={hoverData}
          latestData={latestData}
          isLive={isLive}
        />

        {/* Core Canvas Wrapper */}
        <div style={styles.canvasWrapper}>
          <TradingViewChart
            candles={candles}
            dataVersion={dataVersion}
            onHoverData={setHoverData}
            onLatestData={setLatestData}
          />

          {/* Clean No Data Available Overlay */}
          {noData && (
            <div style={styles.noDataOverlay}>
              <div style={styles.noDataCard}>
                <div style={styles.noDataIcon}>📊</div>
                <div style={styles.noDataTitle}>No Historical Data Available</div>
                <div style={styles.noDataBadge}>
                  {symbolMeta.symbol} · {activeTimeframe}
                </div>
                <div style={styles.noDataDesc}>
                  {noDataMessage || `No OHLCV candles found for ${symbolMeta.symbol} (${activeTimeframe}).`}
                </div>
                <div style={styles.noDataHint}>
                  💡 Please fetch or update historical OHLCV data using the Historical Updation tool or select another stock.
                </div>
              </div>
            </div>
          )}
        </div>

        {/* Bottom timeframe toolbar */}
        <BottomToolbar
          onTimeframeSelect={handleTimeframeSelect}
          activeTimeframe={activeTimeframe}
        />
      </div>

      {/* Right Market Inspector Sidebar */}
      <RightSidebar
        symbolMeta={symbolMeta}
        data={hoverData}
        latestData={latestData}
      />
    </div>
  );
};

const styles: { [key: string]: React.CSSProperties } = {
  appContainer: {
    display: 'flex',
    position: 'absolute',
    top: 0,
    left: 0,
    right: 0,
    bottom: 0,
    width: '100%',
    height: '100%',
    overflow: 'hidden',
    backgroundColor: '#000000',
  },
  chartArea: {
    position: 'relative',
    flex: 1,
    height: '100%',
    display: 'flex',
    flexDirection: 'column',
    overflow: 'hidden',
    backgroundColor: '#000000',
  },
  canvasWrapper: {
    position: 'relative',
    flex: 1,
    width: '100%',
    height: '100%',
    overflow: 'hidden',
  },
  noDataOverlay: {
    position: 'absolute',
    top: 0,
    left: 0,
    right: 0,
    bottom: 0,
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: 'rgba(0, 0, 0, 0.78)',
    backdropFilter: 'blur(5px)',
    zIndex: 15,
    pointerEvents: 'none',
  },
  noDataCard: {
    backgroundColor: '#0c0d12',
    border: '1px solid #2a2e39',
    borderRadius: 12,
    padding: '30px 36px',
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
    textAlign: 'center',
    maxWidth: 440,
    boxShadow: '0 12px 40px rgba(0, 0, 0, 0.8)',
    pointerEvents: 'auto',
  },
  noDataIcon: {
    fontSize: 40,
    marginBottom: 10,
  },
  noDataTitle: {
    fontSize: 18,
    fontWeight: 700,
    color: '#ffffff',
    marginBottom: 8,
    letterSpacing: '0.3px',
  },
  noDataBadge: {
    fontSize: 13,
    fontWeight: 700,
    color: '#2962ff',
    backgroundColor: 'rgba(41, 98, 255, 0.12)',
    border: '1px solid rgba(41, 98, 255, 0.3)',
    padding: '4px 14px',
    borderRadius: 6,
    marginBottom: 14,
  },
  noDataDesc: {
    fontSize: 13,
    color: '#848e9c',
    lineHeight: 1.5,
    marginBottom: 16,
  },
  noDataHint: {
    fontSize: 12,
    color: '#00D4AA',
    backgroundColor: 'rgba(0, 212, 170, 0.08)',
    border: '1px solid rgba(0, 212, 170, 0.2)',
    borderRadius: 6,
    padding: '8px 14px',
    lineHeight: 1.4,
  },
};
