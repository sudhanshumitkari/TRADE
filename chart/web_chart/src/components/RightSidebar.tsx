import React from 'react';
import { HoverData, SymbolMeta } from '../types/chart';

interface RightSidebarProps {
  symbolMeta: SymbolMeta;
  data: HoverData | null;
  latestData: HoverData | null;
}

export const RightSidebar: React.FC<RightSidebarProps> = ({
  symbolMeta,
  data,
  latestData,
}) => {
  const current = data || latestData;

  const open = current?.open ?? 0;
  const high = current?.high ?? 0;
  const low = current?.low ?? 0;
  const close = current?.close ?? 0;
  const volume = current?.volume ?? 0;
  const change = current ? current.close - current.open : 0;
  const changePercent = current && current.open > 0 ? (change / current.open) * 100 : 0;
  const isPositive = change >= 0;

  // Last day change calculation
  const lastDayClose = symbolMeta.lastDayClose || (open > 0 ? open - 1.7 : close);
  const lastDayChange = close > 0 && lastDayClose > 0 ? close - lastDayClose : 4.8;
  const lastDayChangePercent = lastDayClose > 0 ? (lastDayChange / lastDayClose) * 100 : 0.37;
  const isLastDayPositive = lastDayChange >= 0;

  const statColor = isPositive ? '#089981' : '#f23645';
  const lastDayColor = isLastDayPositive ? '#089981' : '#f23645';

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

  // Format date & time from current timestamp
  const getFormattedDate = (timestampSec?: number) => {
    const d = timestampSec ? new Date(timestampSec * 1000) : new Date();
    const days = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
    const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
    const dayName = days[d.getDay()];
    const dateNum = d.getDate();
    const monthName = months[d.getMonth()];
    const yearShort = d.getFullYear().toString().slice(-2);
    return `${dayName} ${dateNum} ${monthName} '${yearShort}`;
  };

  const getFormattedTime = (timestampSec?: number) => {
    const d = timestampSec ? new Date(timestampSec * 1000) : new Date();
    const hours = d.getHours().toString().padStart(2, '0');
    const minutes = d.getMinutes().toString().padStart(2, '0');
    return `${hours}:${minutes}`;
  };

  const displayDate = getFormattedDate(current?.time);
  const displayTime = getFormattedTime(current?.time);

  return (
    <div style={styles.sidebar}>
      {/* Date & Time Header Box */}
      <div style={styles.sectionHeader}>
        <div style={styles.row}>
          <span style={styles.label}>Date</span>
          <span style={styles.valueText}>{displayDate}</span>
        </div>
        <div style={styles.row}>
          <span style={styles.label}>Time</span>
          <span style={styles.valueText}>{displayTime}</span>
        </div>
      </div>

      <div style={styles.divider} />

      {/* Symbol & Timeframe badge */}
      <div style={styles.symbolRow}>
        <div style={styles.candleIcon}>
          <div style={styles.candleBar1}></div>
          <div style={styles.candleBar2}></div>
        </div>
        <span style={styles.symbolTitle}>
          {symbolMeta.symbol} · {symbolMeta.timeframe} · {symbolMeta.exchange}
        </span>
      </div>

      {/* Main OHLCV Stats Grid */}
      <div style={styles.statsContainer}>
        <div style={styles.statRow}>
          <span style={styles.label}>Open</span>
          <span style={{ ...styles.statValue, color: statColor }}>{formatNumber(open)}</span>
        </div>
        <div style={styles.statRow}>
          <span style={styles.label}>High</span>
          <span style={{ ...styles.statValue, color: statColor }}>{formatNumber(high)}</span>
        </div>
        <div style={styles.statRow}>
          <span style={styles.label}>Low</span>
          <span style={{ ...styles.statValue, color: statColor }}>{formatNumber(low)}</span>
        </div>
        <div style={styles.statRow}>
          <span style={styles.label}>Close</span>
          <span style={{ ...styles.statValue, color: statColor }}>{formatNumber(close)}</span>
        </div>
        <div style={styles.statRow}>
          <span style={styles.label}>Change</span>
          <span style={{ ...styles.statValue, color: statColor }}>
            {isPositive ? `+${change.toFixed(1)}` : change.toFixed(1)} (
            {isPositive ? `+${changePercent.toFixed(2)}%` : `${changePercent.toFixed(2)}%`})
          </span>
        </div>
        <div style={styles.statRow}>
          <span style={styles.label}>Vol</span>
          <span style={{ ...styles.statValue, color: statColor }}>{formatVolume(volume)}</span>
        </div>
        <div style={styles.statRow}>
          <span style={styles.label}>Last day change</span>
          <span style={{ ...styles.statValue, color: lastDayColor }}>
            {isLastDayPositive ? `+${lastDayChange.toFixed(1)}` : lastDayChange.toFixed(1)} (
            {isLastDayPositive ? `+${lastDayChangePercent.toFixed(2)}%` : `${lastDayChangePercent.toFixed(2)}%`})
          </span>
        </div>
      </div>

      <div style={styles.divider} />

      {/* Volume Detailed Section */}
      <div style={styles.volumeSection}>
        <div style={styles.volHeaderRow}>
          <span style={styles.wavyIcon}>〰</span>
          <span style={styles.volSectionTitle}>Vol</span>
        </div>
        <div style={styles.statRow}>
          <span style={styles.label}>Volume</span>
          <span style={{ ...styles.statValue, color: statColor }}>{formatVolume(volume)}</span>
        </div>
      </div>
    </div>
  );
};

const styles: { [key: string]: React.CSSProperties } = {
  sidebar: {
    width: 340,
    minWidth: 320,
    height: '100%',
    backgroundColor: '#000000',
    borderLeft: '1px solid #1e222d',
    display: 'flex',
    flexDirection: 'column',
    padding: '20px 24px',
    boxSizing: 'border-box',
    fontFamily: '-apple-system, BlinkMacSystemFont, "Trebuchet MS", Roboto, Ubuntu, sans-serif',
    overflowY: 'auto',
  },
  sectionHeader: {
    display: 'flex',
    flexDirection: 'column',
    gap: 14,
  },
  row: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    fontSize: 17,
  },
  label: {
    color: '#848e9c',
    fontSize: 17,
    fontWeight: 500,
  },
  valueText: {
    color: '#ffffff',
    fontSize: 18,
    fontWeight: 700,
  },
  divider: {
    height: 1,
    backgroundColor: '#1e222d',
    margin: '22px 0',
    width: '100%',
  },
  symbolRow: {
    display: 'flex',
    alignItems: 'center',
    gap: 12,
    marginBottom: 20,
  },
  candleIcon: {
    display: 'flex',
    gap: 3,
    alignItems: 'center',
  },
  candleBar1: {
    width: 3,
    height: 14,
    backgroundColor: '#848e9c',
    borderRadius: 1,
  },
  candleBar2: {
    width: 3,
    height: 18,
    backgroundColor: '#848e9c',
    borderRadius: 1,
  },
  symbolTitle: {
    color: '#ffffff',
    fontSize: 18,
    fontWeight: 700,
    letterSpacing: '0.4px',
  },
  statsContainer: {
    display: 'flex',
    flexDirection: 'column',
    gap: 18,
  },
  statRow: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    fontSize: 17,
  },
  statValue: {
    fontWeight: 700,
    fontSize: 18,
    fontFamily: 'Roboto, -apple-system, monospace',
    textAlign: 'right',
  },
  volumeSection: {
    display: 'flex',
    flexDirection: 'column',
    gap: 16,
  },
  volHeaderRow: {
    display: 'flex',
    alignItems: 'center',
    gap: 8,
    marginBottom: 4,
  },
  wavyIcon: {
    color: '#848e9c',
    fontSize: 14,
  },
  volSectionTitle: {
    color: '#848e9c',
    fontSize: 17,
    fontWeight: 700,
  },
};
