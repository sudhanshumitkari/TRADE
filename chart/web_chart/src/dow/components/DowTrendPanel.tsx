import React, { useState } from 'react';
import { DowAnalysisResult } from '../types/dow';

interface DowTrendPanelProps {
  result: DowAnalysisResult | null;
  visible: boolean;
  onOpenSettings?: () => void;
  onOpenDebug?: () => void;
}

export const DowTrendPanel: React.FC<DowTrendPanelProps> = ({
  result,
  visible,
  onOpenSettings,
  onOpenDebug,
}) => {
  const [collapsed, setCollapsed] = useState(false);

  if (!visible || !result) return null;

  const { trend, structure, volumeStats, timeframePerspective } = result;

  // Trend Badge Styling
  const getTrendColor = (t: string) => {
    switch (t) {
      case 'BULLISH':
        return '#089981';
      case 'BEARISH':
        return '#f23645';
      case 'TRANSITION':
        return '#ff9800';
      default:
        return '#787b86';
    }
  };

  const trendColor = getTrendColor(trend.direction);

  // Confidence Color
  const getConfidenceColor = (grade: string) => {
    switch (grade) {
      case 'HIGH':
        return '#089981';
      case 'MEDIUM':
        return '#ff9800';
      default:
        return '#f23645';
    }
  };

  // Build Recent Structure String
  const recentSwings = result.alternatingSwings.slice(-4);
  const structureStr =
    recentSwings.length > 0
      ? recentSwings.map((s) => s.classification).join(' → ')
      : 'Awaiting pivots';

  return (
    <div style={styles.container}>
      {/* Panel Header */}
      <div style={styles.header}>
        <div style={styles.headerLeft}>
          <div style={{ ...styles.statusDot, backgroundColor: trendColor }} />
          <span style={styles.headerTitle}>DOW THEORY</span>
          <span
            style={{
              ...styles.trendBadge,
              backgroundColor: `${trendColor}22`,
              color: trendColor,
              borderColor: `${trendColor}66`,
            }}
          >
            {trend.direction}
          </span>
        </div>
        <div style={styles.headerRight}>
          {onOpenSettings && (
            <button
              onClick={onOpenSettings}
              style={styles.iconButton}
              title="Dow Theory Settings"
            >
              ⚙️
            </button>
          )}
          {onOpenDebug && (
            <button
              onClick={onOpenDebug}
              style={styles.iconButton}
              title="View Swings & Telemetry Debug"
            >
              🔍
            </button>
          )}
          <button
            onClick={() => setCollapsed(!collapsed)}
            style={styles.iconButton}
            title={collapsed ? 'Expand Panel' : 'Collapse Panel'}
          >
            {collapsed ? '▼' : '▲'}
          </button>
        </div>
      </div>

      {/* Expandable Body */}
      {!collapsed && (
        <div style={styles.body}>
          {/* Market Phase (Heuristic) */}
          <div style={styles.row}>
            <span style={styles.label}>Phase:</span>
            <span style={styles.valueHighlight}>
              {trend.phase} <span style={styles.subtext}>(Heuristic)</span>
            </span>
          </div>

          {/* Structure Sequence */}
          <div style={styles.row}>
            <span style={styles.label}>Structure:</span>
            <span style={styles.structureValue}>{structureStr}</span>
          </div>

          {/* Last Key Levels */}
          <div style={styles.levelsGrid}>
            <div style={styles.levelCard}>
              <span style={styles.levelLabel}>Last HH</span>
              <span style={{ ...styles.levelPrice, color: '#089981' }}>
                {structure.lastHH ? `₹${structure.lastHH.price.toFixed(1)}` : '--'}
              </span>
            </div>
            <div style={styles.levelCard}>
              <span style={styles.levelLabel}>Last HL</span>
              <span style={{ ...styles.levelPrice, color: '#26a69a' }}>
                {structure.lastHL ? `₹${structure.lastHL.price.toFixed(1)}` : '--'}
              </span>
            </div>
            <div style={styles.levelCard}>
              <span style={styles.levelLabel}>Last LH</span>
              <span style={{ ...styles.levelPrice, color: '#f23645' }}>
                {structure.lastLH ? `₹${structure.lastLH.price.toFixed(1)}` : '--'}
              </span>
            </div>
            <div style={styles.levelCard}>
              <span style={styles.levelLabel}>Last LL</span>
              <span style={{ ...styles.levelPrice, color: '#ef5350' }}>
                {structure.lastLL ? `₹${structure.lastLL.price.toFixed(1)}` : '--'}
              </span>
            </div>
          </div>

          {/* Structure Intact / Broken Status */}
          <div style={styles.row}>
            <span style={styles.label}>Structure:</span>
            {trend.direction === 'BULLISH' ? (
              <span
                style={{
                  ...styles.statusText,
                  color: structure.bullishStructureIntact ? '#089981' : '#ff9800',
                }}
              >
                {structure.bullishStructureIntact ? 'INTACT (Holding HL)' : 'TESTING / BROKEN'}
              </span>
            ) : trend.direction === 'BEARISH' ? (
              <span
                style={{
                  ...styles.statusText,
                  color: structure.bearishStructureIntact ? '#f23645' : '#ff9800',
                }}
              >
                {structure.bearishStructureIntact ? 'INTACT (Below LH)' : 'TESTING / BROKEN'}
              </span>
            ) : (
              <span style={{ ...styles.statusText, color: '#ff9800' }}>
                TRANSITION / RANGE
              </span>
            )}
          </div>

          {/* Volume Confirmation */}
          <div style={styles.row}>
            <span style={styles.label}>Volume:</span>
            <span
              style={{
                ...styles.value,
                color: volumeStats.isConfirmed ? '#089981' : '#848e9c',
              }}
            >
              {volumeStats.isConfirmed ? 'CONFIRMED' : 'WEAK'}
              <span style={styles.subtext}>
                {' '}
                ({volumeStats.relativeVolume}x SMA)
              </span>
            </span>
          </div>

          {/* Confidence Score Bar */}
          <div style={styles.confidenceSection}>
            <div style={styles.confidenceHeader}>
              <span style={styles.label}>Confidence:</span>
              <span
                style={{
                  ...styles.confidenceBadge,
                  color: getConfidenceColor(trend.confidenceGrade),
                }}
              >
                {trend.confidence} / 100 [{trend.confidenceGrade}]
              </span>
            </div>
            <div style={styles.progressBarBg}>
              <div
                style={{
                  ...styles.progressBarFill,
                  width: `${trend.confidence}%`,
                  backgroundColor: getConfidenceColor(trend.confidenceGrade),
                }}
              />
            </div>
          </div>

          {/* Multi-Timeframe Alignment */}
          {timeframePerspective && (
            <div style={styles.mtfRow}>
              <div style={styles.mtfItem}>
                <span style={styles.mtfLabel}>Primary</span>
                <span
                  style={{
                    ...styles.mtfVal,
                    color: getTrendColor(timeframePerspective.primary),
                  }}
                >
                  {timeframePerspective.primary.slice(0, 4)}
                </span>
              </div>
              <div style={styles.mtfItem}>
                <span style={styles.mtfLabel}>Secondary</span>
                <span
                  style={{
                    ...styles.mtfVal,
                    color: getTrendColor(timeframePerspective.secondary),
                  }}
                >
                  {timeframePerspective.secondary.slice(0, 4)}
                </span>
              </div>
              <div style={styles.mtfItem}>
                <span style={styles.mtfLabel}>Minor</span>
                <span
                  style={{
                    ...styles.mtfVal,
                    color: getTrendColor(timeframePerspective.minor),
                  }}
                >
                  {timeframePerspective.minor.slice(0, 4)}
                </span>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
};

const styles: { [key: string]: React.CSSProperties } = {
  container: {
    position: 'absolute',
    top: 72,
    right: 16,
    zIndex: 18,
    width: 280,
    backgroundColor: 'rgba(12, 13, 18, 0.90)',
    backdropFilter: 'blur(8px)',
    border: '1px solid #1e293b',
    borderRadius: 8,
    boxShadow: '0 8px 30px rgba(0, 0, 0, 0.75)',
    fontFamily: '-apple-system, BlinkMacSystemFont, "Trebuchet MS", Roboto, sans-serif',
    color: '#ffffff',
    userSelect: 'none',
  },
  header: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    padding: '8px 12px',
    borderBottom: '1px solid rgba(255, 255, 255, 0.08)',
  },
  headerLeft: {
    display: 'flex',
    alignItems: 'center',
    gap: 8,
  },
  statusDot: {
    width: 8,
    height: 8,
    borderRadius: '50%',
    boxShadow: '0 0 8px currentColor',
  },
  headerTitle: {
    fontSize: 12,
    fontWeight: 800,
    letterSpacing: '0.6px',
    color: '#e2e8f0',
  },
  trendBadge: {
    fontSize: 10,
    fontWeight: 700,
    padding: '2px 6px',
    borderRadius: 4,
    border: '1px solid',
  },
  headerRight: {
    display: 'flex',
    alignItems: 'center',
    gap: 4,
  },
  iconButton: {
    background: 'none',
    border: 'none',
    color: '#94a3b8',
    cursor: 'pointer',
    padding: '2px 4px',
    fontSize: 12,
    borderRadius: 4,
  },
  body: {
    padding: '10px 12px',
    display: 'flex',
    flexDirection: 'column',
    gap: 8,
  },
  row: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    fontSize: 12,
  },
  label: {
    color: '#94a3b8',
    fontSize: 11,
  },
  value: {
    fontWeight: 600,
    fontSize: 12,
  },
  valueHighlight: {
    fontWeight: 700,
    fontSize: 12,
    color: '#38bdf8',
  },
  structureValue: {
    fontWeight: 700,
    fontSize: 11,
    color: '#f8fafc',
    letterSpacing: '0.4px',
  },
  subtext: {
    color: '#64748b',
    fontSize: 10,
    fontWeight: 400,
  },
  statusText: {
    fontWeight: 700,
    fontSize: 11,
  },
  levelsGrid: {
    display: 'grid',
    gridTemplateColumns: 'repeat(4, 1fr)',
    gap: 4,
    backgroundColor: 'rgba(0, 0, 0, 0.4)',
    padding: '6px 4px',
    borderRadius: 6,
    border: '1px solid rgba(255, 255, 255, 0.05)',
  },
  levelCard: {
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
  },
  levelLabel: {
    fontSize: 9,
    color: '#64748b',
    fontWeight: 700,
    marginBottom: 2,
  },
  levelPrice: {
    fontSize: 10,
    fontWeight: 800,
  },
  confidenceSection: {
    display: 'flex',
    flexDirection: 'column',
    gap: 4,
    marginTop: 2,
  },
  confidenceHeader: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
  },
  confidenceBadge: {
    fontSize: 11,
    fontWeight: 700,
  },
  progressBarBg: {
    width: '100%',
    height: 4,
    backgroundColor: '#1e293b',
    borderRadius: 2,
    overflow: 'hidden',
  },
  progressBarFill: {
    height: '100%',
    transition: 'width 0.3s ease',
  },
  mtfRow: {
    display: 'flex',
    justifyContent: 'space-between',
    borderTop: '1px solid rgba(255, 255, 255, 0.06)',
    paddingTop: 6,
    marginTop: 2,
  },
  mtfItem: {
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
  },
  mtfLabel: {
    fontSize: 9,
    color: '#64748b',
  },
  mtfVal: {
    fontSize: 10,
    fontWeight: 800,
  },
};

