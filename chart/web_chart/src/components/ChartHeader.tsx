import React, { useState, useEffect } from 'react';
import { HoverData, SymbolMeta } from '../types/chart';

interface ChartHeaderProps {
  symbolMeta: SymbolMeta;
  data: HoverData | null;
  latestData: HoverData | null;
  isLive: boolean;
}

export const ChartHeader: React.FC<ChartHeaderProps> = ({
  symbolMeta,
  data,
  latestData,
  isLive,
}) => {
  const [spreadQty, setSpreadQty] = useState('0.0');
  const [showVolLegend, setShowVolLegend] = useState(true);
  const [dowActive, setDowActive] = useState(false);
  const [elliottActive, setElliottActive] = useState(false);

  useEffect(() => {
    const handleDow = (e: any) => {
      setDowActive(!!e.detail?.enabled);
    };
    const handleElliott = (e: any) => {
      setElliottActive(!!e.detail?.enabled);
    };
    window.addEventListener('dow-status-changed', handleDow);
    window.addEventListener('elliott-status-changed', handleElliott);
    return () => {
      window.removeEventListener('dow-status-changed', handleDow);
      window.removeEventListener('elliott-status-changed', handleElliott);
    };
  }, []);

  // Active display point is hover data if available, otherwise latest real-time point
  const current = data || latestData;

  const open = current?.open ?? 0;
  const high = current?.high ?? 0;
  const low = current?.low ?? 0;
  const close = current?.close ?? 0;
  const volume = current?.volume ?? 0;
  const change = current ? current.close - current.open : 0;
  const changePercent = current && current.open > 0 ? (change / current.open) * 100 : 0;
  const isPositive = change >= 0;

  const colorClass = isPositive ? '#089981' : '#f23645';

  // Buy & Sell prices based on current close
  const sellPrice = close > 0 ? (close + 0.1).toFixed(1) : '--';
  const buyPrice = close > 0 ? (close + 0.1).toFixed(1) : '--';

  const formatNumber = (num: number) => {
    return num.toLocaleString('en-US', {
      minimumFractionDigits: 1,
      maximumFractionDigits: 2,
    });
  };

  const formatVolume = (vol: number) => {
    if (vol >= 1000000) return `${(vol / 1000000).toFixed(2)} M`;
    if (vol >= 1000) return `${(vol / 1000).toFixed(2)} K`;
    return vol.toString();
  };

  const logoChar = (symbolMeta.symbol || 'S').replace(/[^a-zA-Z0-9]/g, '').charAt(0).toUpperCase() || 'S';

  return (
    <div style={styles.container}>
      {/* Top Symbol & OHLC Row */}
      <div style={styles.topRow}>
        {/* Symbol badge with icon */}
        <div style={styles.symbolBadge}>
          <div style={styles.logoCircle}>
            <span style={styles.logoText}>{logoChar}</span>
          </div>
          <span style={styles.symbolName}>
            {symbolMeta.fullName || symbolMeta.symbol} · {symbolMeta.timeframe} · {symbolMeta.exchange}
          </span>
          <span style={styles.subBadge}>-</span>
        </div>

        {/* Dynamic OHLC Bar */}
        {current && (
          <div style={styles.ohlcContainer}>
            <span style={styles.ohlcItem}>
              <span style={styles.ohlcLabel}>O:</span>
              <span style={{ color: colorClass, fontWeight: 700, fontSize: 16 }}>{formatNumber(open)}</span>
            </span>
            <span style={styles.ohlcItem}>
              <span style={styles.ohlcLabel}>H:</span>
              <span style={{ color: colorClass, fontWeight: 700, fontSize: 16 }}>{formatNumber(high)}</span>
            </span>
            <span style={styles.ohlcItem}>
              <span style={styles.ohlcLabel}>L:</span>
              <span style={{ color: colorClass, fontWeight: 700, fontSize: 16 }}>{formatNumber(low)}</span>
            </span>
            <span style={styles.ohlcItem}>
              <span style={styles.ohlcLabel}>C:</span>
              <span style={{ color: colorClass, fontWeight: 700, fontSize: 16 }}>{formatNumber(close)}</span>
            </span>
            <span style={{ color: colorClass, fontWeight: 700, fontSize: 16, marginLeft: 12 }}>
              {isPositive ? `+${change.toFixed(1)}` : change.toFixed(1)}{' '}
              ({isPositive ? `+${changePercent.toFixed(2)}%` : `${changePercent.toFixed(2)}%`})
            </span>
          </div>
        )}

        {/* Live indicator tag if live mode is on */}
        {isLive && (
          <div style={styles.liveBadge}>
            <span style={styles.liveDot}></span>
            <span>LIVE</span>
          </div>
        )}

        {/* Quick Technical Engine Toggles */}
        <div style={styles.indicatorBadges}>
          <button
            onClick={() => {
              if (window.toggleDowTheory) window.toggleDowTheory();
            }}
            style={dowActive ? styles.headerIndicatorBtnActiveDow : styles.headerIndicatorBtn}
            title={dowActive ? "Dow Theory Active (Click to mute/disable)" : "Dow Theory Inactive (Click to turn ON)"}
          >
            🏛️ Dow {dowActive ? "ON" : "OFF"}
          </button>
          <button
            onClick={() => {
              if (window.toggleElliottWaves) window.toggleElliottWaves();
            }}
            style={elliottActive ? styles.headerIndicatorBtnActiveElliott : styles.headerIndicatorBtn}
            title={elliottActive ? "Elliott Wave Active (Click to mute/disable)" : "Elliott Wave Inactive (Click to turn ON)"}
          >
            〰️ Elliott {elliottActive ? "ON" : "OFF"}
          </button>
        </div>
      </div>

      {/* Floating Buy / Sell Widget (Top-Left under symbol) */}
      <div style={styles.orderWidgetRow}>
        <div style={styles.orderWidget}>
          <button style={styles.sellBtn}>
            <div style={styles.orderPrice}>{sellPrice}</div>
            <div style={styles.orderType}>SELL</div>
          </button>
          <div style={styles.spreadBox}>
            <input
              type="text"
              value={spreadQty}
              onChange={(e) => setSpreadQty(e.target.value)}
              style={styles.spreadInput}
            />
          </div>
          <button style={styles.buyBtn}>
            <div style={styles.orderPrice}>{buyPrice}</div>
            <div style={styles.orderType}>BUY</div>
          </button>
        </div>
      </div>

      {/* Volume Legend under Order Widget */}
      {showVolLegend && (
        <div style={styles.volumeLegendRow}>
          <span style={styles.volLabel}>Vol</span>
          <span style={styles.volValue}>{formatVolume(volume)}</span>
          <button
            onClick={() => setShowVolLegend(!showVolLegend)}
            style={styles.collapseBtn}
            title="Toggle Volume Legend"
          >
            ^
          </button>
        </div>
      )}
    </div>
  );
};

const styles: { [key: string]: React.CSSProperties } = {
  container: {
    position: 'absolute',
    top: 12,
    left: 16,
    zIndex: 20,
    pointerEvents: 'auto',
    display: 'flex',
    flexDirection: 'column',
    gap: 12,
    fontFamily: '-apple-system, BlinkMacSystemFont, "Trebuchet MS", Roboto, Ubuntu, sans-serif',
  },
  topRow: {
    display: 'flex',
    alignItems: 'center',
    flexWrap: 'wrap',
    gap: 18,
  },
  symbolBadge: {
    display: 'flex',
    alignItems: 'center',
    gap: 9,
  },
  logoCircle: {
    width: 24,
    height: 24,
    borderRadius: '50%',
    backgroundColor: '#b58900',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    boxShadow: '0 0 6px rgba(181, 137, 0, 0.5)',
  },
  logoText: {
    fontSize: 13,
    fontWeight: 800,
    color: '#000000',
  },
  symbolName: {
    color: '#ffffff',
    fontSize: 18,
    fontWeight: 700,
    letterSpacing: '0.2px',
  },
  subBadge: {
    color: '#848e9c',
    fontSize: 15,
    fontWeight: 700,
  },
  ohlcContainer: {
    display: 'flex',
    alignItems: 'center',
    gap: 0,
    fontSize: 16,
    letterSpacing: '0.3px',
    backgroundColor: 'rgba(0, 0, 0, 0.85)',
    padding: '6px 14px',
    borderRadius: 6,
    border: '1px solid #1e222d',
    backdropFilter: 'blur(6px)',
    whiteSpace: 'nowrap',
  },
  ohlcItem: {
    display: 'flex',
    alignItems: 'center',
    gap: 6,
    marginRight: 16,
    paddingRight: 2,
  },
  ohlcLabel: {
    color: '#848e9c',
    fontWeight: 600,
    fontSize: 16,
    marginRight: 2,
  },
  liveBadge: {
    display: 'flex',
    alignItems: 'center',
    gap: 6,
    backgroundColor: 'rgba(8, 153, 129, 0.2)',
    border: '1px solid rgba(8, 153, 129, 0.6)',
    color: '#089981',
    padding: '3px 10px',
    borderRadius: 14,
    fontSize: 12,
    fontWeight: 800,
  },
  liveDot: {
    width: 7,
    height: 7,
    borderRadius: '50%',
    backgroundColor: '#089981',
    boxShadow: '0 0 8px #089981',
  },
  indicatorBadges: {
    display: 'flex',
    alignItems: 'center',
    gap: 8,
    marginLeft: 12,
  },
  headerIndicatorBtn: {
    backgroundColor: 'rgba(30, 41, 59, 0.7)',
    border: '1px solid #334155',
    color: '#94a3b8',
    padding: '4px 10px',
    borderRadius: 6,
    fontSize: 11,
    fontWeight: 700,
    cursor: 'pointer',
    display: 'flex',
    alignItems: 'center',
    gap: 4,
    transition: 'all 0.15s ease',
  },
  headerIndicatorBtnActiveDow: {
    backgroundColor: 'rgba(8, 153, 129, 0.25)',
    border: '1px solid #089981',
    color: '#26a69a',
    padding: '4px 10px',
    borderRadius: 6,
    fontSize: 11,
    fontWeight: 700,
    cursor: 'pointer',
    display: 'flex',
    alignItems: 'center',
    gap: 4,
    transition: 'all 0.15s ease',
  },
  headerIndicatorBtnActiveElliott: {
    backgroundColor: 'rgba(2, 132, 199, 0.25)',
    border: '1px solid #0284c7',
    color: '#38bdf8',
    padding: '4px 10px',
    borderRadius: 6,
    fontSize: 11,
    fontWeight: 700,
    cursor: 'pointer',
    display: 'flex',
    alignItems: 'center',
    gap: 4,
    transition: 'all 0.15s ease',
  },
  orderWidgetRow: {
    display: 'flex',
    alignItems: 'center',
    marginTop: 4,
  },
  orderWidget: {
    display: 'flex',
    alignItems: 'stretch',
    backgroundColor: '#050508',
    borderRadius: 6,
    overflow: 'hidden',
    border: '1px solid #2a2e39',
    boxShadow: '0 4px 16px rgba(0,0,0,0.7)',
  },
  sellBtn: {
    backgroundColor: 'rgba(242, 54, 69, 0.2)',
    border: '1px solid rgba(242, 54, 69, 0.7)',
    borderRight: 'none',
    borderTopLeftRadius: 5,
    borderBottomLeftRadius: 5,
    color: '#f23645',
    padding: '6px 14px',
    cursor: 'pointer',
    textAlign: 'center',
    minWidth: 80,
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
    justifyContent: 'center',
  },
  buyBtn: {
    backgroundColor: 'rgba(41, 98, 255, 0.22)',
    border: '1px solid rgba(41, 98, 255, 0.7)',
    borderLeft: 'none',
    borderTopRightRadius: 5,
    borderBottomRightRadius: 5,
    color: '#2962ff',
    padding: '6px 14px',
    cursor: 'pointer',
    textAlign: 'center',
    minWidth: 80,
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
    justifyContent: 'center',
  },
  spreadBox: {
    backgroundColor: '#000000',
    borderTop: '1px solid #2a2e39',
    borderBottom: '1px solid #2a2e39',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    padding: '0 8px',
    minWidth: 44,
  },
  spreadInput: {
    width: 38,
    background: 'transparent',
    border: 'none',
    color: '#ffffff',
    fontSize: 14,
    fontWeight: 700,
    textAlign: 'center',
    outline: 'none',
  },
  orderPrice: {
    fontSize: 14,
    fontWeight: 800,
  },
  orderType: {
    fontSize: 11,
    fontWeight: 700,
    opacity: 0.95,
    marginTop: 2,
  },
  volumeLegendRow: {
    display: 'flex',
    alignItems: 'center',
    gap: 8,
    fontSize: 14,
    color: '#848e9c',
    marginTop: 4,
    backgroundColor: 'rgba(0,0,0,0.6)',
    padding: '2px 8px',
    borderRadius: 4,
    width: 'fit-content',
  },
  volLabel: {
    color: '#848e9c',
    fontWeight: 700,
    fontSize: 14,
  },
  volValue: {
    color: '#26a69a',
    fontWeight: 700,
    fontSize: 14,
  },
  collapseBtn: {
    background: 'none',
    border: '1px solid #2a2e39',
    borderRadius: 3,
    color: '#848e9c',
    fontSize: 11,
    fontWeight: 700,
    cursor: 'pointer',
    padding: '1px 6px',
  },
};
