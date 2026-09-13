import React, { useEffect, useState } from 'react';

interface BottomToolbarProps {
  onTimeframeSelect: (timeframe: string) => void;
  activeTimeframe: string;
}

export const BottomToolbar: React.FC<BottomToolbarProps> = ({ onTimeframeSelect, activeTimeframe }) => {
  const [timeStr, setTimeStr] = useState('');
  // `1m` is one minute; `1mo` is one month.
  const timeframes = ['1m', '3m', '5m', '10m', '15m', '30m', '1h', '1d', '1w', '1mo'];

  useEffect(() => {
    const updateTime = () => {
      const now = new Date();
      setTimeStr(`${now.getHours().toString().padStart(2, '0')}:${now.getMinutes().toString().padStart(2, '0')}:${now.getSeconds().toString().padStart(2, '0')} UTC+5:30`);
    };
    updateTime();
    const interval = setInterval(updateTime, 1000);
    return () => clearInterval(interval);
  }, []);

  return (
    <div style={styles.toolbar}>
      <div style={styles.timeframeGroup}>
        {timeframes.map((timeframe) => (
          <button
            key={timeframe}
            onClick={() => onTimeframeSelect(timeframe)}
            title={timeframe === '1m' ? '1 minute' : timeframe === '1mo' ? '1 month' : timeframe}
            style={{ ...styles.timeframeBtn, ...(activeTimeframe === timeframe ? styles.activeTimeframeBtn : {}) }}
          >
            {timeframe}
          </button>
        ))}
        <button style={styles.iconBtn} title="Go to date">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#848e9c" strokeWidth="2.2">
            <rect x="3" y="4" width="18" height="18" rx="2" ry="2" />
            <line x1="16" y1="2" x2="16" y2="6" />
            <line x1="8" y1="2" x2="8" y2="6" />
            <line x1="3" y1="10" x2="21" y2="10" />
          </svg>
        </button>
      </div>
      <div style={styles.rightGroup}>
        <span style={styles.clockText}>{timeStr}</span>
        <button style={styles.tagBtn} title="Regular Trading Hours">RTH</button>
        <button style={styles.tagBtn} title="Adjusted Data">ADJ</button>
      </div>
    </div>
  );
};

const styles: { [key: string]: React.CSSProperties } = {
  toolbar: { height: 38, minHeight: 38, backgroundColor: '#000000', borderTop: '1px solid #1e222d', display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '0 14px', boxSizing: 'border-box', userSelect: 'none', fontFamily: '-apple-system, BlinkMacSystemFont, "Trebuchet MS", Roboto, Ubuntu, sans-serif', zIndex: 15 },
  timeframeGroup: { display: 'flex', alignItems: 'center', gap: 4 },
  timeframeBtn: { background: 'none', border: 'none', color: '#848e9c', fontSize: 13, fontWeight: 700, padding: '4px 10px', borderRadius: 4, cursor: 'pointer', transition: 'all 0.15s ease' },
  activeTimeframeBtn: { color: '#2962ff', backgroundColor: 'rgba(41, 98, 255, 0.18)' },
  iconBtn: { background: 'none', border: 'none', padding: '4px 8px', cursor: 'pointer', display: 'flex', alignItems: 'center', justifyContent: 'center', borderRadius: 4 },
  rightGroup: { display: 'flex', alignItems: 'center', gap: 12 },
  clockText: { color: '#848e9c', fontSize: 13, fontWeight: 700, fontFamily: 'monospace' },
  tagBtn: { background: 'none', border: 'none', color: '#848e9c', fontSize: 13, fontWeight: 700, cursor: 'pointer', padding: '3px 6px', borderRadius: 3 },
};
