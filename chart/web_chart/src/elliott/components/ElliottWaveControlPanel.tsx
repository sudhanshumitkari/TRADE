import React, { useState } from 'react';
import { ElliottEngineConfig, ElliottAnalysisResult, WaveDegree } from '../types/elliott';

interface ElliottWaveControlPanelProps {
  enabled: boolean;
  onToggleEnabled: (enabled: boolean) => void;
  config: ElliottEngineConfig;
  onConfigChange: (newConfig: Partial<ElliottEngineConfig>) => void;
  analysisResult: ElliottAnalysisResult | null;
  onOpenDebugModal: () => void;
}

export const ElliottWaveControlPanel: React.FC<ElliottWaveControlPanelProps> = ({
  enabled,
  onToggleEnabled,
  config,
  onConfigChange,
  analysisResult,
  onOpenDebugModal,
}) => {
  const [isExpanded, setIsExpanded] = useState<boolean>(false);

  const bestPattern = analysisResult?.highestConfidencePatterns[0];
  const patternCount = analysisResult?.highestConfidencePatterns.length || 0;
  const pivotCount = analysisResult?.pivots.length || 0;

  return (
    <div style={styles.container}>
      {/* Header Bar */}
      <div style={styles.headerBar}>
        <div style={styles.titleSection} onClick={() => setIsExpanded(!isExpanded)}>
          <span style={styles.icon}>〰️</span>
          <span style={styles.title}>Elliott Wave Engine</span>
          {enabled && (
            <span style={styles.countBadge}>
              {patternCount} {patternCount === 1 ? 'Pattern' : 'Patterns'}
            </span>
          )}
        </div>

        <div style={styles.headerControls}>
          {/* Main Switch */}
          <button
            onClick={() => onToggleEnabled(!enabled)}
            style={{
              ...styles.toggleBtn,
              backgroundColor: enabled ? '#2962ff' : '#2a2e39',
              color: enabled ? '#ffffff' : '#848e9c',
            }}
          >
            {enabled ? 'ON' : 'OFF'}
          </button>

          {/* Quick Debug Modal Trigger */}
          {enabled && (
            <button
              onClick={onOpenDebugModal}
              style={styles.debugTriggerBtn}
              title="Open Elliott Wave Debug & Rule Inspector"
            >
              🔍 Debug
            </button>
          )}

          {/* Expand / Collapse Button */}
          <button
            onClick={() => setIsExpanded(!isExpanded)}
            style={styles.collapseBtn}
            title={isExpanded ? 'Collapse Panel' : 'Expand Settings'}
          >
            {isExpanded ? '▲' : '▼'}
          </button>
        </div>
      </div>

      {/* Expanded Controls Drawer */}
      {isExpanded && enabled && (
        <div style={styles.drawer}>
          {/* Active Degree Selector */}
          <div style={styles.controlRow}>
            <span style={styles.label}>Wave Degree</span>
            <div style={styles.btnGroup}>
              {(['minor', 'intermediate', 'major', 'all'] as WaveDegree[]).map((deg) => (
                <button
                  key={deg}
                  onClick={() => onConfigChange({ activeDegree: deg })}
                  style={{
                    ...styles.segmentBtn,
                    backgroundColor: config.activeDegree === deg ? '#2962ff' : 'transparent',
                    color: config.activeDegree === deg ? '#ffffff' : '#848e9c',
                  }}
                >
                  {deg.toUpperCase()}
                </button>
              ))}
            </div>
          </div>

          {/* Min Confidence Slider */}
          <div style={styles.controlRow}>
            <div style={styles.labelWithVal}>
              <span style={styles.label}>Min Confidence</span>
              <span style={styles.sliderVal}>{config.minConfidence}%</span>
            </div>
            <input
              type="range"
              min={30}
              max={95}
              step={5}
              value={config.minConfidence}
              onChange={(e) => onConfigChange({ minConfidence: Number(e.target.value) })}
              style={styles.slider}
            />
          </div>

          {/* Max Patterns */}
          <div style={styles.controlRow}>
            <div style={styles.labelWithVal}>
              <span style={styles.label}>Max Displayed Patterns</span>
              <span style={styles.sliderVal}>{config.maxPatterns}</span>
            </div>
            <input
              type="range"
              min={1}
              max={10}
              step={1}
              value={config.maxPatterns}
              onChange={(e) => onConfigChange({ maxPatterns: Number(e.target.value) })}
              style={styles.slider}
            />
          </div>

          {/* Toggles Grid */}
          <div style={styles.togglesGrid}>
            <label style={styles.checkboxLabel}>
              <input
                type="checkbox"
                checked={config.showLines}
                onChange={(e) => onConfigChange({ showLines: e.target.checked })}
              />
              <span>Wave Lines</span>
            </label>

            <label style={styles.checkboxLabel}>
              <input
                type="checkbox"
                checked={config.showLabels}
                onChange={(e) => onConfigChange({ showLabels: e.target.checked })}
              />
              <span>(0-5, A-C) Labels</span>
            </label>

            <label style={styles.checkboxLabel}>
              <input
                type="checkbox"
                checked={config.showPivots}
                onChange={(e) => onConfigChange({ showPivots: e.target.checked })}
              />
              <span>Pivots ({pivotCount})</span>
            </label>

            <label style={styles.checkboxLabel}>
              <input
                type="checkbox"
                checked={config.allowDiagonalOverlap}
                onChange={(e) => onConfigChange({ allowDiagonalOverlap: e.target.checked })}
              />
              <span>Allow Diagonals</span>
            </label>
          </div>

          {/* Summary Card */}
          {bestPattern ? (
            <div style={styles.summaryCard}>
              <div style={styles.summaryRow}>
                <span style={styles.summaryTitle}>{bestPattern.type}</span>
                <span
                  style={{
                    ...styles.scoreTag,
                    backgroundColor:
                      bestPattern.confidenceScore >= 80
                        ? 'rgba(8, 153, 129, 0.2)'
                        : 'rgba(255, 152, 0, 0.2)',
                    color: bestPattern.confidenceScore >= 80 ? '#089981' : '#ff9800',
                  }}
                >
                  Score: {bestPattern.confidenceScore}/100
                </span>
              </div>
              <div style={styles.summaryDesc}>
                {bestPattern.scoreBreakdown.classification} · {analysisResult?.metrics.executionTimeMs}ms
              </div>
            </div>
          ) : (
            <div style={styles.emptyNotice}>
              No patterns matching confidence ≥ {config.minConfidence}% in current range.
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
    top: 14,
    right: 360,
    zIndex: 25,
    backgroundColor: 'rgba(12, 13, 18, 0.92)',
    backdropFilter: 'blur(10px)',
    border: '1px solid #2a2e39',
    borderRadius: 8,
    width: 320,
    boxShadow: '0 8px 32px rgba(0,0,0,0.75)',
    fontFamily: '-apple-system, BlinkMacSystemFont, "Trebuchet MS", Roboto, sans-serif',
    color: '#ffffff',
    userSelect: 'none',
  },
  headerBar: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
    padding: '8px 12px',
    cursor: 'pointer',
  },
  titleSection: {
    display: 'flex',
    alignItems: 'center',
    gap: 8,
    flex: 1,
  },
  icon: {
    fontSize: 16,
  },
  title: {
    fontSize: 13,
    fontWeight: 700,
    color: '#ffffff',
    letterSpacing: '0.2px',
  },
  countBadge: {
    fontSize: 11,
    fontWeight: 700,
    backgroundColor: 'rgba(41, 98, 255, 0.2)',
    color: '#2962ff',
    padding: '2px 6px',
    borderRadius: 4,
  },
  headerControls: {
    display: 'flex',
    alignItems: 'center',
    gap: 6,
  },
  toggleBtn: {
    border: 'none',
    borderRadius: 4,
    padding: '3px 9px',
    fontSize: 11,
    fontWeight: 800,
    cursor: 'pointer',
    transition: 'background 0.2s',
  },
  debugTriggerBtn: {
    backgroundColor: 'rgba(255, 255, 255, 0.08)',
    border: '1px solid #2a2e39',
    borderRadius: 4,
    color: '#00D4AA',
    fontSize: 11,
    fontWeight: 700,
    padding: '3px 8px',
    cursor: 'pointer',
  },
  collapseBtn: {
    background: 'none',
    border: 'none',
    color: '#848e9c',
    fontSize: 10,
    cursor: 'pointer',
    padding: '2px 4px',
  },
  drawer: {
    padding: '12px 14px',
    borderTop: '1px solid #1e222d',
    display: 'flex',
    flexDirection: 'column',
    gap: 12,
  },
  controlRow: {
    display: 'flex',
    flexDirection: 'column',
    gap: 6,
  },
  label: {
    fontSize: 12,
    color: '#848e9c',
    fontWeight: 600,
  },
  labelWithVal: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
  },
  sliderVal: {
    fontSize: 12,
    fontWeight: 700,
    color: '#2962ff',
  },
  slider: {
    width: '100%',
    accentColor: '#2962ff',
    cursor: 'pointer',
  },
  btnGroup: {
    display: 'flex',
    border: '1px solid #2a2e39',
    borderRadius: 5,
    overflow: 'hidden',
  },
  segmentBtn: {
    flex: 1,
    border: 'none',
    padding: '5px 0',
    fontSize: 10,
    fontWeight: 700,
    cursor: 'pointer',
    textAlign: 'center',
    transition: 'background 0.15s',
  },
  togglesGrid: {
    display: 'grid',
    gridTemplateColumns: '1fr 1fr',
    gap: 8,
    marginTop: 2,
  },
  checkboxLabel: {
    display: 'flex',
    alignItems: 'center',
    gap: 6,
    fontSize: 11,
    color: '#cfd8dc',
    cursor: 'pointer',
  },
  summaryCard: {
    backgroundColor: '#141720',
    border: '1px solid #2a2e39',
    borderRadius: 6,
    padding: '8px 10px',
  },
  summaryRow: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 4,
  },
  summaryTitle: {
    fontSize: 12,
    fontWeight: 700,
    color: '#ffffff',
  },
  scoreTag: {
    fontSize: 11,
    fontWeight: 800,
    padding: '2px 6px',
    borderRadius: 4,
  },
  summaryDesc: {
    fontSize: 11,
    color: '#848e9c',
  },
  emptyNotice: {
    fontSize: 11,
    color: '#848e9c',
    textAlign: 'center',
    padding: '6px 0',
  },
};

