import React from 'react';
import { DowAnalysisResult } from '../types/dow';

interface DowDebugModalProps {
  isOpen: boolean;
  onClose: () => void;
  result: DowAnalysisResult | null;
}

export const DowDebugModal: React.FC<DowDebugModalProps> = ({
  isOpen,
  onClose,
  result,
}) => {
  if (!isOpen || !result) return null;

  const { alternatingSwings, events, trend, structure, volumeStats } = result;

  const formatDate = (timeSec: number) => {
    const d = new Date(timeSec * 1000);
    return `${d.toLocaleDateString()} ${d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}`;
  };

  return (
    <div style={styles.backdrop} onClick={onClose}>
      <div style={styles.modal} onClick={(e) => e.stopPropagation()}>
        <div style={styles.header}>
          <div style={styles.headerTitle}>
            <span>🔍</span>
            <span>Dow Theory Quantitative Telemetry & Swings Inspector</span>
          </div>
          <button onClick={onClose} style={styles.closeBtn}>
            ✕
          </button>
        </div>

        <div style={styles.content}>
          {/* Summary Overview */}
          <div style={styles.summaryBar}>
            <div style={styles.statBox}>
              <span style={styles.statLabel}>Current Trend</span>
              <span style={styles.statValue}>{trend.direction}</span>
            </div>
            <div style={styles.statBox}>
              <span style={styles.statLabel}>Phase (Heuristic)</span>
              <span style={styles.statValue}>{trend.phase}</span>
            </div>
            <div style={styles.statBox}>
              <span style={styles.statLabel}>Confidence</span>
              <span style={styles.statValue}>{trend.confidence}% ({trend.confidenceGrade})</span>
            </div>
            <div style={styles.statBox}>
              <span style={styles.statLabel}>Relative Volume</span>
              <span style={styles.statValue}>{volumeStats.relativeVolume}x</span>
            </div>
            <div style={styles.statBox}>
              <span style={styles.statLabel}>Confirmed Swings</span>
              <span style={styles.statValue}>{alternatingSwings.length}</span>
            </div>
          </div>

          {/* Confidence Score Breakdown */}
          <div style={styles.section}>
            <div style={styles.sectionTitle}>CONFIDENCE SCORE BREAKDOWN (0 - 100)</div>
            <div style={styles.scoreList}>
              {trend.scoreBreakdown.map((item, idx) => (
                <div key={idx} style={styles.scoreItem}>
                  <span style={{ color: item.active ? '#089981' : '#64748b' }}>
                    {item.active ? '✓' : '○'} {item.label}
                  </span>
                  <span style={{ fontWeight: 700, color: item.active ? '#38bdf8' : '#64748b' }}>
                    +{item.score} / {item.maxScore}
                  </span>
                </div>
              ))}
            </div>
          </div>

          {/* Confirmed Swings Table */}
          <div style={styles.section}>
            <div style={styles.sectionTitle}>CONFIRMED ALTERNATING PIVOTS (NO LOOK-AHEAD SAFE)</div>
            <div style={styles.tableWrapper}>
              <table style={styles.table}>
                <thead>
                  <tr>
                    <th style={styles.th}>Class</th>
                    <th style={styles.th}>Type</th>
                    <th style={styles.th}>Price (₹)</th>
                    <th style={styles.th}>Pivot Time</th>
                    <th style={styles.th}>Confirmation Time</th>
                    <th style={styles.th}>Lookahead Delta</th>
                  </tr>
                </thead>
                <tbody>
                  {alternatingSwings.slice().reverse().map((s, idx) => {
                    const isHigh = s.type === 'HIGH';
                    const color =
                      s.classification === 'HH' || s.classification === 'HL'
                        ? '#089981'
                        : '#f23645';
                    return (
                      <tr key={idx} style={styles.tr}>
                        <td style={{ ...styles.td, color, fontWeight: 700 }}>
                          {s.classification}
                        </td>
                        <td style={styles.td}>{s.type}</td>
                        <td style={styles.td}>{s.price.toFixed(2)}</td>
                        <td style={styles.td}>{formatDate(s.time)}</td>
                        <td style={styles.td}>{formatDate(s.confirmationTime)}</td>
                        <td style={{ ...styles.td, color: '#38bdf8' }}>
                          +{s.confirmationIndex - s.index} bars
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>

          {/* Break of Structure & Reversal Events */}
          <div style={styles.section}>
            <div style={styles.sectionTitle}>STRUCTURE BREAKS & REVERSALS LOG</div>
            {events.length === 0 ? (
              <div style={styles.emptyNote}>No structure break events detected in active dataset.</div>
            ) : (
              <div style={styles.eventsList}>
                {events.slice().reverse().map((ev, idx) => (
                  <div key={idx} style={styles.eventItem}>
                    <span
                      style={{
                        ...styles.eventTag,
                        backgroundColor:
                          ev.type === 'BOS'
                            ? ev.direction === 'DOWN'
                              ? '#ff174433'
                              : '#00e67633'
                            : '#d500f933',
                        color:
                          ev.type === 'BOS'
                            ? ev.direction === 'DOWN'
                              ? '#ff1744'
                              : '#00e676'
                            : '#d500f9',
                      }}
                    >
                      {ev.type} {ev.direction === 'UP' ? '↑' : '↓'}
                    </span>
                    <span style={styles.eventDesc}>{ev.description}</span>
                    <span style={styles.eventTime}>{formatDate(ev.time)}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        <div style={styles.footer}>
          <button onClick={onClose} style={styles.primaryBtn}>
            Close Inspector
          </button>
        </div>
      </div>
    </div>
  );
};

const styles: { [key: string]: React.CSSProperties } = {
  backdrop: {
    position: 'fixed',
    top: 0,
    left: 0,
    right: 0,
    bottom: 0,
    backgroundColor: 'rgba(0, 0, 0, 0.80)',
    backdropFilter: 'blur(6px)',
    zIndex: 110,
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
  },
  modal: {
    backgroundColor: '#0c0d12',
    border: '1px solid #1e293b',
    borderRadius: 12,
    width: '90%',
    maxWidth: 720,
    maxHeight: '85vh',
    display: 'flex',
    flexDirection: 'column',
    overflow: 'hidden',
    boxShadow: '0 20px 60px rgba(0, 0, 0, 0.95)',
    color: '#ffffff',
    fontFamily: '-apple-system, BlinkMacSystemFont, "Trebuchet MS", Roboto, sans-serif',
  },
  header: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    padding: '16px 20px',
    borderBottom: '1px solid #1e293b',
  },
  headerTitle: {
    fontSize: 15,
    fontWeight: 700,
    display: 'flex',
    alignItems: 'center',
    gap: 8,
  },
  closeBtn: {
    background: 'none',
    border: 'none',
    color: '#94a3b8',
    fontSize: 18,
    cursor: 'pointer',
    padding: '4px 8px',
  },
  content: {
    padding: '20px',
    overflowY: 'auto',
    display: 'flex',
    flexDirection: 'column',
    gap: 18,
  },
  summaryBar: {
    display: 'grid',
    gridTemplateColumns: 'repeat(5, 1fr)',
    gap: 8,
    backgroundColor: '#141720',
    padding: '12px',
    borderRadius: 8,
    border: '1px solid #1e293b',
  },
  statBox: {
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
    gap: 4,
  },
  statLabel: {
    fontSize: 10,
    color: '#94a3b8',
  },
  statValue: {
    fontSize: 12,
    fontWeight: 700,
    color: '#38bdf8',
  },
  section: {
    display: 'flex',
    flexDirection: 'column',
    gap: 8,
  },
  sectionTitle: {
    fontSize: 11,
    fontWeight: 700,
    letterSpacing: '0.8px',
    color: '#94a3b8',
  },
  scoreList: {
    backgroundColor: '#141720',
    borderRadius: 8,
    padding: '10px 14px',
    display: 'flex',
    flexDirection: 'column',
    gap: 6,
  },
  scoreItem: {
    display: 'flex',
    justifyContent: 'space-between',
    fontSize: 12,
  },
  tableWrapper: {
    maxHeight: 180,
    overflowY: 'auto',
    borderRadius: 8,
    border: '1px solid #1e293b',
  },
  table: {
    width: '100%',
    borderCollapse: 'collapse',
    fontSize: 11,
    textAlign: 'left',
  },
  th: {
    backgroundColor: '#1e293b',
    padding: '8px 10px',
    color: '#cbd5e1',
    fontWeight: 600,
    position: 'sticky',
    top: 0,
  },
  tr: {
    borderBottom: '1px solid rgba(255, 255, 255, 0.05)',
  },
  td: {
    padding: '6px 10px',
    color: '#e2e8f0',
  },
  eventsList: {
    display: 'flex',
    flexDirection: 'column',
    gap: 6,
  },
  eventItem: {
    display: 'flex',
    alignItems: 'center',
    gap: 10,
    backgroundColor: '#141720',
    padding: '8px 12px',
    borderRadius: 6,
    fontSize: 11,
  },
  eventTag: {
    padding: '2px 8px',
    borderRadius: 4,
    fontWeight: 700,
    fontSize: 10,
  },
  eventDesc: {
    flex: 1,
    color: '#e2e8f0',
  },
  eventTime: {
    color: '#64748b',
    fontSize: 10,
  },
  emptyNote: {
    fontSize: 12,
    color: '#64748b',
    fontStyle: 'italic',
  },
  footer: {
    display: 'flex',
    justifyContent: 'flex-end',
    padding: '12px 20px',
    borderTop: '1px solid #1e293b',
  },
  primaryBtn: {
    backgroundColor: '#0284c7',
    border: 'none',
    color: '#ffffff',
    padding: '8px 18px',
    borderRadius: 6,
    fontWeight: 700,
    cursor: 'pointer',
  },
};

