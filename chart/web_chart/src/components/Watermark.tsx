import React from 'react';

export const Watermark: React.FC = () => {
  return (
    <div style={styles.container}>
      <div style={styles.logoRow}>
        <svg width="24" height="16" viewBox="0 0 36 24" fill="none" style={styles.svgLogo}>
          <path
            d="M13.5 6H7.5V18H13.5V6Z"
            fill="#ffffff"
          />
          <path
            d="M19.5 0H13.5V24H19.5V0Z"
            fill="#ffffff"
          />
          <path
            d="M25.5 10H19.5V24H25.5V10Z"
            fill="#ffffff"
          />
        </svg>
        <span style={styles.tvText}>TradingView</span>
      </div>
    </div>
  );
};

const styles: { [key: string]: React.CSSProperties } = {
  container: {
    position: 'absolute',
    bottom: 38,
    left: 20,
    zIndex: 10,
    pointerEvents: 'none',
    opacity: 0.85,
    userSelect: 'none',
  },
  logoRow: {
    display: 'flex',
    alignItems: 'center',
    gap: 6,
  },
  svgLogo: {
    opacity: 0.9,
  },
  tvText: {
    color: '#ffffff',
    fontSize: 16,
    fontWeight: 700,
    letterSpacing: '-0.2px',
    fontFamily: '-apple-system, BlinkMacSystemFont, "Trebuchet MS", Roboto, sans-serif',
  },
};

