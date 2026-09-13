import React, { useState } from 'react';
import {
  ElliottAnalysisResult,
  ElliottImpulsePattern,
  ElliottCorrectivePattern,
  Pivot,
} from '../types/elliott';

interface ElliottWaveDebugModalProps {
  isOpen: boolean;
  onClose: () => void;
  analysisResult: ElliottAnalysisResult | null;
}

export const ElliottWaveDebugModal: React.FC<ElliottWaveDebugModalProps> = ({
  isOpen,
  onClose,
  analysisResult,
}) => {
  const [activeTab, setActiveTab] = useState<'patterns' | 'pivots' | 'json'>('patterns');
  const [copied, setCopied] = useState(false);

  if (!isOpen || !analysisResult) return null;

  const handleCopyJSON = () => {
    navigator.clipboard.writeText(JSON.stringify(analysisResult, null, 2));
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const patterns = analysisResult.highestConfidencePatterns;
  const pivots = analysisResult.pivots;

  return (
    <div style={styles.backdrop} onClick={onClose}>
      <div style={styles.modal} onClick={(e) => e.stopPropagation()}>
        {/* Modal Header */}
        <div style={styles.header}>
          <div style={styles.titleRow}>
            <span style={styles.titleIcon}>🔬</span>
            <span style={styles.title}>Elliott Wave Debug & Rule Inspector</span>
            <span style={styles.badge}>
              {analysisResult.metrics.executionTimeMs}ms · {analysisResult.metrics.totalCandles} Candles
            </span>
          </div>
          <button style={styles.closeBtn} onClick={onClose}>
            ✕
          </button>
        </div>

        {/* Tab Navigation */}
        <div style={styles.tabsRow}>
          <button
            onClick={() => setActiveTab('patterns')}
            style={{
              ...styles.tabBtn,
              borderBottomColor: activeTab === 'patterns' ? '#2962ff' : 'transparent',
              color: activeTab === 'patterns' ? '#2962ff' : '#848e9c',
            }}
          >
            Patterns ({patterns.length})
          </button>
          <button
            onClick={() => setActiveTab('pivots')}
            style={{
              ...styles.tabBtn,
              borderBottomColor: activeTab === 'pivots' ? '#2962ff' : 'transparent',
              color: activeTab === 'pivots' ? '#2962ff' : '#848e9c',
            }}
          >
            Detected Pivots ({pivots.length})
          </button>
          <button
            onClick={() => setActiveTab('json')}
            style={{
              ...styles.tabBtn,
              borderBottomColor: activeTab === 'json' ? '#2962ff' : 'transparent',
              color: activeTab === 'json' ? '#2962ff' : '#848e9c',
            }}
          >
            Raw JSON Output
          </button>
        </div>

        {/* Modal Content Body */}
        <div style={styles.body}>
          {activeTab === 'patterns' && (
            <div style={styles.patternsContainer}>
              {patterns.length === 0 ? (
                <div style={styles.emptyText}>No patterns passed confidence threshold.</div>
              ) : (
                patterns.map((pat, idx) => {
                  const isImpulse = 'waveLengths' in pat && 'wave1' in pat.waveLengths;
                  const impulse = isImpulse ? (pat as ElliottImpulsePattern) : null;
                  const corrective = !isImpulse ? (pat as ElliottCorrectivePattern) : null;

                  return (
                    <div key={pat.id || idx} style={styles.patternCard}>
                      <div style={styles.cardHeader}>
                        <div style={styles.cardTitle}>
                          <span style={styles.patternIndex}>#{idx + 1}</span>
                          <span>{pat.type}</span>
                          <span style={styles.degreeBadge}>{pat.degree.toUpperCase()}</span>
                        </div>
                        <div style={styles.scoreContainer}>
                          <span style={styles.scoreNumber}>{pat.confidenceScore} / 100</span>
                          <span style={styles.classification}>{pat.scoreBreakdown.classification}</span>
                        </div>
                      </div>

                      {/* Pivot Coordinate Points */}
                      <div style={styles.subSection}>
                        <div style={styles.subTitle}>Pivot Points (Index & Price):</div>
                        <div style={styles.pivotPointsRow}>
                          {pat.pivots.map((p, pIdx) => {
                            const label = isImpulse ? `P${pIdx}` : pIdx === 0 ? '0' : pIdx === 1 ? 'A' : pIdx === 2 ? 'B' : 'C';
                            return (
                              <div key={pIdx} style={styles.pivotPointBadge}>
                                <span style={styles.pivotPointLabel}>{label}:</span>
                                <span style={styles.pivotPointPrice}>{p.price.toFixed(2)}</span>
                                <span style={styles.pivotPointIdx}>(bar {p.index})</span>
                              </div>
                            );
                          })}
                        </div>
                      </div>

                      {/* Wave Lengths Grid */}
                      {impulse && (
                        <div style={styles.subSection}>
                          <div style={styles.subTitle}>Wave Lengths:</div>
                          <div style={styles.metricsGrid}>
                            <div style={styles.metricItem}>
                              <span style={styles.metricLabel}>Wave 1</span>
                              <span style={styles.metricValue}>{impulse.waveLengths.wave1.toFixed(2)} ({impulse.waveDurations.wave1}b)</span>
                            </div>
                            <div style={styles.metricItem}>
                              <span style={styles.metricLabel}>Wave 2</span>
                              <span style={styles.metricValue}>{impulse.waveLengths.wave2.toFixed(2)} ({impulse.waveDurations.wave2}b)</span>
                            </div>
                            <div style={styles.metricItem}>
                              <span style={styles.metricLabel}>Wave 3</span>
                              <span style={{ ...styles.metricValue, color: '#2962ff' }}>
                                {impulse.waveLengths.wave3.toFixed(2)} ({impulse.waveDurations.wave3}b)
                              </span>
                            </div>
                            <div style={styles.metricItem}>
                              <span style={styles.metricLabel}>Wave 4</span>
                              <span style={styles.metricValue}>{impulse.waveLengths.wave4.toFixed(2)} ({impulse.waveDurations.wave4}b)</span>
                            </div>
                            <div style={styles.metricItem}>
                              <span style={styles.metricLabel}>Wave 5</span>
                              <span style={styles.metricValue}>{impulse.waveLengths.wave5.toFixed(2)} ({impulse.waveDurations.wave5}b)</span>
                            </div>
                          </div>
                        </div>
                      )}

                      {/* Fibonacci Ratios */}
                      {impulse && (
                        <div style={styles.subSection}>
                          <div style={styles.subTitle}>Fibonacci Ratios & Proximity:</div>
                          <div style={styles.metricsGrid}>
                            <div style={styles.metricItem}>
                              <span style={styles.metricLabel}>W2 Retrace (W1)</span>
                              <span style={styles.metricValue}>
                                {impulse.fibonacciRatios.wave2Retracement}
                              </span>
                              <span style={styles.fibTarget}>
                                near {impulse.fibonacciRatios.nearestWave2Fib} (Δ {impulse.fibonacciRatios.wave2Distance.toFixed(3)})
                              </span>
                            </div>
                            <div style={styles.metricItem}>
                              <span style={styles.metricLabel}>W3 Ext (W1)</span>
                              <span style={styles.metricValue}>
                                {impulse.fibonacciRatios.wave3Extension}
                              </span>
                              <span style={styles.fibTarget}>
                                near {impulse.fibonacciRatios.nearestWave3Fib} (Δ {impulse.fibonacciRatios.wave3Distance.toFixed(3)})
                              </span>
                            </div>
                            <div style={styles.metricItem}>
                              <span style={styles.metricLabel}>W4 Retrace (W3)</span>
                              <span style={styles.metricValue}>
                                {impulse.fibonacciRatios.wave4Retracement}
                              </span>
                              <span style={styles.fibTarget}>
                                near {impulse.fibonacciRatios.nearestWave4Fib} (Δ {impulse.fibonacciRatios.wave4Distance.toFixed(3)})
                              </span>
                            </div>
                            <div style={styles.metricItem}>
                              <span style={styles.metricLabel}>W5 Ratio (W1)</span>
                              <span style={styles.metricValue}>
                                {impulse.fibonacciRatios.wave5ToWave1}
                              </span>
                              <span style={styles.fibTarget}>
                                near {impulse.fibonacciRatios.nearestWave5Fib} (Δ {impulse.fibonacciRatios.wave5Distance.toFixed(3)})
                              </span>
                            </div>
                          </div>
                        </div>
                      )}

                      {/* Corrective Metrics */}
                      {corrective && (
                        <div style={styles.subSection}>
                          <div style={styles.subTitle}>Corrective Fibonacci Ratios:</div>
                          <div style={styles.metricsGrid}>
                            <div style={styles.metricItem}>
                              <span style={styles.metricLabel}>Wave B Retrace</span>
                              <span style={styles.metricValue}>
                                {corrective.fibonacciRatios.waveBRetracement} (target: {corrective.fibonacciRatios.nearestWaveBFib})
                              </span>
                            </div>
                            <div style={styles.metricItem}>
                              <span style={styles.metricLabel}>Wave C Ext</span>
                              <span style={styles.metricValue}>
                                {corrective.fibonacciRatios.waveCExtension} (target: {corrective.fibonacciRatios.nearestWaveCFib})
                              </span>
                            </div>
                          </div>
                        </div>
                      )}

                      {/* Rule Validation Breakdown */}
                      {impulse && (
                        <div style={styles.subSection}>
                          <div style={styles.subTitle}>Elliott Mathematical Rules:</div>
                          <div style={styles.rulesList}>
                            <div style={styles.ruleItem}>
                              <span style={impulse.validation.rule1Passed ? styles.passDot : styles.failDot}>
                                {impulse.validation.rule1Passed ? '✓' : '✗'}
                              </span>
                              <span style={styles.ruleName}>Rule 1 (Wave 2 Retracement):</span>
                              <span style={styles.ruleDesc}>{impulse.validation.rule1Details}</span>
                            </div>
                            <div style={styles.ruleItem}>
                              <span style={impulse.validation.rule2Passed ? styles.passDot : styles.failDot}>
                                {impulse.validation.rule2Passed ? '✓' : '✗'}
                              </span>
                              <span style={styles.ruleName}>Rule 2 (Wave 3 Not Shortest):</span>
                              <span style={styles.ruleDesc}>{impulse.validation.rule2Details}</span>
                            </div>
                            <div style={styles.ruleItem}>
                              <span style={impulse.validation.rule3Passed ? styles.passDot : styles.failDot}>
                                {impulse.validation.rule3Passed ? '✓' : '✗'}
                              </span>
                              <span style={styles.ruleName}>Rule 3 (Wave 4 Overlap):</span>
                              <span style={styles.ruleDesc}>{impulse.validation.rule3Details}</span>
                            </div>
                          </div>
                        </div>
                      )}

                      {/* Confidence Score Breakdown */}
                      <div style={styles.subSection}>
                        <div style={styles.subTitle}>Confidence Score Breakdown:</div>
                        <div style={styles.scorePillsRow}>
                          <div style={styles.scorePill}>
                            Rules: <strong>{pat.scoreBreakdown.ruleScore}</strong> / 40
                          </div>
                          <div style={styles.scorePill}>
                            Fibonacci: <strong>{pat.scoreBreakdown.fibonacciScore}</strong> / 30
                          </div>
                          <div style={styles.scorePill}>
                            Proportions: <strong>{pat.scoreBreakdown.proportionalityScore}</strong> / 15
                          </div>
                          <div style={styles.scorePill}>
                            Volume: <strong>{pat.scoreBreakdown.volumeScore}</strong> / 10
                          </div>
                          <div style={styles.scorePill}>
                            Time: <strong>{pat.scoreBreakdown.timeScore}</strong> / 5
                          </div>
                        </div>
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          )}

          {activeTab === 'pivots' && (
            <div style={styles.pivotsTableContainer}>
              <table style={styles.table}>
                <thead>
                  <tr style={styles.tableHeaderRow}>
                    <th style={styles.th}>#</th>
                    <th style={styles.th}>Type</th>
                    <th style={styles.th}>Price</th>
                    <th style={styles.th}>Candle Index</th>
                    <th style={styles.th}>Time</th>
                  </tr>
                </thead>
                <tbody>
                  {pivots.map((p, idx) => (
                    <tr key={idx} style={styles.tableRow}>
                      <td style={styles.td}>{idx + 1}</td>
                      <td style={styles.td}>
                        <span
                          style={{
                            ...styles.typeBadge,
                            backgroundColor: p.type === 'high' ? 'rgba(41, 98, 255, 0.2)' : 'rgba(255, 152, 0, 0.2)',
                            color: p.type === 'high' ? '#2962ff' : '#ff9800',
                          }}
                        >
                          {p.type.toUpperCase()}
                        </span>
                      </td>
                      <td style={{ ...styles.td, fontWeight: 700 }}>{p.price.toFixed(2)}</td>
                      <td style={styles.td}>{p.index}</td>
                      <td style={styles.td}>{new Date(p.time * 1000).toLocaleString()}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {activeTab === 'json' && (
            <div style={styles.jsonContainer}>
              <div style={styles.jsonToolbar}>
                <button style={styles.copyBtn} onClick={handleCopyJSON}>
                  {copied ? '✓ Copied to Clipboard' : '📋 Copy JSON'}
                </button>
              </div>
              <pre style={styles.codeBlock}>{JSON.stringify(analysisResult, null, 2)}</pre>
            </div>
          )}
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
    backgroundColor: 'rgba(0, 0, 0, 0.78)',
    backdropFilter: 'blur(6px)',
    zIndex: 100,
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    fontFamily: '-apple-system, BlinkMacSystemFont, "Trebuchet MS", Roboto, sans-serif',
  },
  modal: {
    backgroundColor: '#0c0d12',
    border: '1px solid #2a2e39',
    borderRadius: 12,
    width: '90%',
    maxWidth: 900,
    maxHeight: '85vh',
    display: 'flex',
    flexDirection: 'column',
    boxShadow: '0 20px 60px rgba(0,0,0,0.9)',
    color: '#ffffff',
    overflow: 'hidden',
  },
  header: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    padding: '16px 20px',
    borderBottom: '1px solid #1e222d',
  },
  titleRow: {
    display: 'flex',
    alignItems: 'center',
    gap: 10,
  },
  titleIcon: {
    fontSize: 20,
  },
  title: {
    fontSize: 16,
    fontWeight: 700,
    color: '#ffffff',
  },
  badge: {
    fontSize: 11,
    color: '#848e9c',
    backgroundColor: '#141720',
    padding: '2px 8px',
    borderRadius: 4,
    border: '1px solid #2a2e39',
  },
  closeBtn: {
    background: 'none',
    border: 'none',
    color: '#848e9c',
    fontSize: 18,
    cursor: 'pointer',
    padding: '4px 8px',
  },
  tabsRow: {
    display: 'flex',
    borderBottom: '1px solid #1e222d',
    padding: '0 20px',
    backgroundColor: '#08090d',
  },
  tabBtn: {
    background: 'none',
    border: 'none',
    borderBottom: '2px solid transparent',
    padding: '10px 16px',
    fontSize: 13,
    fontWeight: 600,
    cursor: 'pointer',
    transition: 'all 0.2s',
  },
  body: {
    padding: '18px 20px',
    overflowY: 'auto',
    flex: 1,
  },
  patternsContainer: {
    display: 'flex',
    flexDirection: 'column',
    gap: 16,
  },
  patternCard: {
    backgroundColor: '#141720',
    border: '1px solid #2a2e39',
    borderRadius: 8,
    padding: '16px',
    display: 'flex',
    flexDirection: 'column',
    gap: 12,
  },
  cardHeader: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
  },
  cardTitle: {
    display: 'flex',
    alignItems: 'center',
    gap: 8,
    fontSize: 14,
    fontWeight: 700,
  },
  patternIndex: {
    color: '#2962ff',
    fontWeight: 800,
  },
  degreeBadge: {
    fontSize: 10,
    backgroundColor: 'rgba(255,255,255,0.08)',
    padding: '2px 6px',
    borderRadius: 3,
    color: '#848e9c',
  },
  scoreContainer: {
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'flex-end',
  },
  scoreNumber: {
    fontSize: 14,
    fontWeight: 800,
    color: '#00D4AA',
  },
  classification: {
    fontSize: 11,
    color: '#848e9c',
  },
  subSection: {
    display: 'flex',
    flexDirection: 'column',
    gap: 6,
  },
  subTitle: {
    fontSize: 11,
    fontWeight: 700,
    color: '#848e9c',
    textTransform: 'uppercase',
    letterSpacing: '0.4px',
  },
  pivotPointsRow: {
    display: 'flex',
    flexWrap: 'wrap',
    gap: 8,
  },
  pivotPointBadge: {
    backgroundColor: '#0c0d12',
    border: '1px solid #2a2e39',
    borderRadius: 4,
    padding: '4px 8px',
    fontSize: 12,
    display: 'flex',
    gap: 4,
    alignItems: 'center',
  },
  pivotPointLabel: {
    color: '#848e9c',
    fontWeight: 700,
  },
  pivotPointPrice: {
    color: '#ffffff',
    fontWeight: 700,
  },
  pivotPointIdx: {
    color: '#555f6d',
    fontSize: 10,
  },
  metricsGrid: {
    display: 'grid',
    gridTemplateColumns: 'repeat(auto-fit, minmax(130px, 1fr))',
    gap: 8,
  },
  metricItem: {
    backgroundColor: '#0c0d12',
    border: '1px solid #2a2e39',
    borderRadius: 4,
    padding: '6px 8px',
    display: 'flex',
    flexDirection: 'column',
    gap: 2,
  },
  metricLabel: {
    fontSize: 10,
    color: '#848e9c',
  },
  metricValue: {
    fontSize: 13,
    fontWeight: 700,
    color: '#ffffff',
  },
  fibTarget: {
    fontSize: 9,
    color: '#555f6d',
  },
  rulesList: {
    display: 'flex',
    flexDirection: 'column',
    gap: 4,
  },
  ruleItem: {
    display: 'flex',
    alignItems: 'center',
    gap: 6,
    fontSize: 12,
  },
  passDot: {
    color: '#089981',
    fontWeight: 800,
  },
  failDot: {
    color: '#f23645',
    fontWeight: 800,
  },
  ruleName: {
    color: '#cfd8dc',
    fontWeight: 600,
  },
  ruleDesc: {
    color: '#848e9c',
  },
  scorePillsRow: {
    display: 'flex',
    flexWrap: 'wrap',
    gap: 6,
  },
  scorePill: {
    backgroundColor: '#0c0d12',
    border: '1px solid #2a2e39',
    borderRadius: 4,
    padding: '3px 8px',
    fontSize: 11,
    color: '#848e9c',
  },
  pivotsTableContainer: {
    overflowX: 'auto',
  },
  table: {
    width: '100%',
    borderCollapse: 'collapse',
    fontSize: 12,
  },
  tableHeaderRow: {
    backgroundColor: '#141720',
    borderBottom: '1px solid #2a2e39',
  },
  th: {
    padding: '8px 10px',
    textAlign: 'left',
    color: '#848e9c',
    fontWeight: 700,
  },
  tableRow: {
    borderBottom: '1px solid #1e222d',
  },
  td: {
    padding: '8px 10px',
    color: '#cfd8dc',
  },
  typeBadge: {
    padding: '2px 6px',
    borderRadius: 3,
    fontSize: 10,
    fontWeight: 700,
  },
  jsonContainer: {
    display: 'flex',
    flexDirection: 'column',
    gap: 8,
  },
  jsonToolbar: {
    display: 'flex',
    justifyContent: 'flex-end',
  },
  copyBtn: {
    backgroundColor: '#2962ff',
    border: 'none',
    borderRadius: 4,
    color: '#ffffff',
    padding: '6px 12px',
    fontSize: 12,
    fontWeight: 700,
    cursor: 'pointer',
  },
  codeBlock: {
    backgroundColor: '#08090d',
    border: '1px solid #1e222d',
    borderRadius: 6,
    padding: '12px',
    fontSize: 11,
    color: '#00D4AA',
    overflowX: 'auto',
    maxHeight: 400,
  },
  emptyText: {
    textAlign: 'center',
    color: '#848e9c',
    padding: '24px 0',
  },
};

