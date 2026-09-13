import React, { useState } from 'react';
import { DowEngineConfig, EqualHighPolicy } from '../types/dow';

interface DowControlModalProps {
  isOpen: boolean;
  onClose: () => void;
  config: DowEngineConfig;
  onSaveConfig: (newConfig: Partial<DowEngineConfig>) => void;
  onResetDefaults: () => void;
  enabled: boolean;
  onToggleEnabled: (enabled: boolean) => void;
}

export const DowControlModal: React.FC<DowControlModalProps> = ({
  isOpen,
  onClose,
  config,
  onSaveConfig,
  onResetDefaults,
  enabled,
  onToggleEnabled,
}) => {
  const [localConfig, setLocalConfig] = useState<DowEngineConfig>({ ...config });

  if (!isOpen) return null;

  const handleChange = (key: keyof DowEngineConfig, val: any) => {
    setLocalConfig((prev) => ({
      ...prev,
      [key]: val,
    }));
  };

  const handleApply = () => {
    onSaveConfig(localConfig);
    onClose();
  };

  return (
    <div style={styles.backdrop} onClick={onClose}>
      <div style={styles.modal} onClick={(e) => e.stopPropagation()}>
        {/* Modal Header */}
        <div style={styles.header}>
          <div style={styles.headerTitle}>
            <span>🏛️</span>
            <span>Dow Theory Price-Structure Configuration</span>
          </div>
          <button onClick={onClose} style={styles.closeBtn}>
            ✕
          </button>
        </div>

        {/* Modal Content */}
        <div style={styles.content}>
          {/* Main Activation Banner */}
          <div style={styles.section}>
            <div style={styles.switchRow}>
              <div>
                <div style={styles.switchTitle}>Dow Theory Engine Active</div>
                <div style={styles.switchDesc}>
                  Real-time HH/HL price-structure analysis and trend detection
                </div>
              </div>
              <button
                onClick={() => onToggleEnabled(!enabled)}
                style={{
                  ...styles.toggleBtn,
                  backgroundColor: enabled ? '#089981' : '#334155',
                }}
              >
                {enabled ? 'ON' : 'OFF'}
              </button>
            </div>
          </div>

          {/* Core Quantitative Parameters */}
          <div style={styles.section}>
            <div style={styles.sectionTitle}>QUANTITATIVE SWING PARAMETERS</div>
            <div style={styles.grid}>
              <div style={styles.field}>
                <label style={styles.label}>Pivot Lookback (N Candles):</label>
                <div style={styles.inputGroup}>
                  <input
                    type="range"
                    min="2"
                    max="10"
                    value={localConfig.pivotLookback}
                    onChange={(e) => handleChange('pivotLookback', parseInt(e.target.value))}
                    style={styles.rangeInput}
                  />
                  <span style={styles.badge}>{localConfig.pivotLookback}</span>
                </div>
                <span style={styles.hint}>Lookback before and after for confirmed swing</span>
              </div>

              <div style={styles.field}>
                <label style={styles.label}>Min Swing Distance (%):</label>
                <div style={styles.inputGroup}>
                  <input
                    type="range"
                    min="0.2"
                    max="5.0"
                    step="0.1"
                    value={localConfig.minSwingPercent}
                    onChange={(e) => handleChange('minSwingPercent', parseFloat(e.target.value))}
                    style={styles.rangeInput}
                  />
                  <span style={styles.badge}>{localConfig.minSwingPercent.toFixed(1)}%</span>
                </div>
                <span style={styles.hint}>Filters minor micro-swings as noise</span>
              </div>

              <div style={styles.field}>
                <label style={styles.label}>Volume SMA Period:</label>
                <input
                  type="number"
                  min="5"
                  max="100"
                  value={localConfig.volumePeriod}
                  onChange={(e) => handleChange('volumePeriod', parseInt(e.target.value))}
                  style={styles.numberInput}
                />
                <span style={styles.hint}>Candles used to compute baseline volume</span>
              </div>

              <div style={styles.field}>
                <label style={styles.label}>Volume Breakout Multiplier:</label>
                <input
                  type="number"
                  min="1.0"
                  max="5.0"
                  step="0.1"
                  value={localConfig.volumeThreshold}
                  onChange={(e) => handleChange('volumeThreshold', parseFloat(e.target.value))}
                  style={styles.numberInput}
                />
                <span style={styles.hint}>Multiplier for High Volume Breakouts</span>
              </div>

              <div style={styles.fieldFull}>
                <label style={styles.label}>Equal Highs / Lows Policy:</label>
                <select
                  value={localConfig.equalHighPolicy}
                  onChange={(e) => handleChange('equalHighPolicy', e.target.value as EqualHighPolicy)}
                  style={styles.selectInput}
                >
                  <option value="KEEP_LATEST">KEEP_LATEST (Default: Update to newest equal swing)</option>
                  <option value="KEEP_FIRST">KEEP_FIRST (Maintain initial swing point)</option>
                  <option value="IGNORE">IGNORE (Skip duplicate equal swings)</option>
                </select>
              </div>
            </div>
          </div>

          {/* Visibility Toggles */}
          <div style={styles.section}>
            <div style={styles.sectionTitle}>CHART VISIBILITY OVERLAYS</div>
            <div style={styles.checkboxGrid}>
              <label style={styles.checkboxLabel}>
                <input
                  type="checkbox"
                  checked={localConfig.showHH}
                  onChange={(e) => handleChange('showHH', e.target.checked)}
                />
                <span>Higher Highs (HH)</span>
              </label>

              <label style={styles.checkboxLabel}>
                <input
                  type="checkbox"
                  checked={localConfig.showHL}
                  onChange={(e) => handleChange('showHL', e.target.checked)}
                />
                <span>Higher Lows (HL)</span>
              </label>

              <label style={styles.checkboxLabel}>
                <input
                  type="checkbox"
                  checked={localConfig.showLH}
                  onChange={(e) => handleChange('showLH', e.target.checked)}
                />
                <span>Lower Highs (LH)</span>
              </label>

              <label style={styles.checkboxLabel}>
                <input
                  type="checkbox"
                  checked={localConfig.showLL}
                  onChange={(e) => handleChange('showLL', e.target.checked)}
                />
                <span>Lower Lows (LL)</span>
              </label>

              <label style={styles.checkboxLabel}>
                <input
                  type="checkbox"
                  checked={localConfig.showStructureLines}
                  onChange={(e) => handleChange('showStructureLines', e.target.checked)}
                />
                <span>Connected Structure Lines</span>
              </label>

              <label style={styles.checkboxLabel}>
                <input
                  type="checkbox"
                  checked={localConfig.showBOS}
                  onChange={(e) => handleChange('showBOS', e.target.checked)}
                />
                <span>Break of Structure (BOS ↓ / ↑)</span>
              </label>

              <label style={styles.checkboxLabel}>
                <input
                  type="checkbox"
                  checked={localConfig.showReversals}
                  onChange={(e) => handleChange('showReversals', e.target.checked)}
                />
                <span>Confirmed Reversals</span>
              </label>

              <label style={styles.checkboxLabel}>
                <input
                  type="checkbox"
                  checked={localConfig.showDevelopingPivots}
                  onChange={(e) => handleChange('showDevelopingPivots', e.target.checked)}
                />
                <span>Developing (Unconfirmed) Pivots</span>
              </label>
            </div>
          </div>
        </div>

        {/* Modal Footer */}
        <div style={styles.footer}>
          <button
            onClick={() => {
              onResetDefaults();
              onClose();
            }}
            style={styles.secondaryBtn}
          >
            Reset Defaults
          </button>
          <div style={styles.footerRight}>
            <button onClick={onClose} style={styles.secondaryBtn}>
              Cancel
            </button>
            <button onClick={handleApply} style={styles.primaryBtn}>
              Apply Changes
            </button>
          </div>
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
    backgroundColor: 'rgba(0, 0, 0, 0.75)',
    backdropFilter: 'blur(6px)',
    zIndex: 100,
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
  },
  modal: {
    backgroundColor: '#0c0d12',
    border: '1px solid #1e293b',
    borderRadius: 12,
    width: '90%',
    maxWidth: 580,
    maxHeight: '90vh',
    display: 'flex',
    flexDirection: 'column',
    overflow: 'hidden',
    boxShadow: '0 20px 50px rgba(0, 0, 0, 0.9)',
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
    fontSize: 16,
    fontWeight: 700,
    display: 'flex',
    alignItems: 'center',
    gap: 8,
    color: '#ffffff',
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
    gap: 20,
  },
  section: {
    display: 'flex',
    flexDirection: 'column',
    gap: 10,
  },
  sectionTitle: {
    fontSize: 11,
    fontWeight: 700,
    letterSpacing: '0.8px',
    color: '#38bdf8',
  },
  switchRow: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    backgroundColor: '#141720',
    padding: '12px 16px',
    borderRadius: 8,
    border: '1px solid #1e293b',
  },
  switchTitle: {
    fontSize: 14,
    fontWeight: 700,
  },
  switchDesc: {
    fontSize: 11,
    color: '#94a3b8',
    marginTop: 2,
  },
  toggleBtn: {
    border: 'none',
    color: '#ffffff',
    padding: '6px 16px',
    borderRadius: 6,
    fontWeight: 700,
    cursor: 'pointer',
    transition: 'background-color 0.2s',
  },
  grid: {
    display: 'grid',
    gridTemplateColumns: '1fr 1fr',
    gap: 14,
  },
  field: {
    display: 'flex',
    flexDirection: 'column',
    gap: 4,
  },
  fieldFull: {
    gridColumn: '1 / -1',
    display: 'flex',
    flexDirection: 'column',
    gap: 4,
  },
  label: {
    fontSize: 12,
    fontWeight: 600,
    color: '#cbd5e1',
  },
  inputGroup: {
    display: 'flex',
    alignItems: 'center',
    gap: 10,
  },
  rangeInput: {
    flex: 1,
    accentColor: '#38bdf8',
  },
  numberInput: {
    backgroundColor: '#141720',
    border: '1px solid #334155',
    color: '#ffffff',
    padding: '6px 10px',
    borderRadius: 6,
    fontSize: 13,
  },
  selectInput: {
    backgroundColor: '#141720',
    border: '1px solid #334155',
    color: '#ffffff',
    padding: '8px 10px',
    borderRadius: 6,
    fontSize: 13,
  },
  badge: {
    backgroundColor: '#1e293b',
    color: '#38bdf8',
    fontWeight: 700,
    fontSize: 12,
    padding: '2px 8px',
    borderRadius: 4,
  },
  hint: {
    fontSize: 10,
    color: '#64748b',
  },
  checkboxGrid: {
    display: 'grid',
    gridTemplateColumns: '1fr 1fr',
    gap: 10,
  },
  checkboxLabel: {
    display: 'flex',
    alignItems: 'center',
    gap: 8,
    fontSize: 12,
    color: '#e2e8f0',
    cursor: 'pointer',
  },
  footer: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    padding: '14px 20px',
    borderTop: '1px solid #1e293b',
  },
  footerRight: {
    display: 'flex',
    gap: 10,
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
  secondaryBtn: {
    backgroundColor: '#1e293b',
    border: '1px solid #334155',
    color: '#cbd5e1',
    padding: '8px 14px',
    borderRadius: 6,
    fontWeight: 600,
    cursor: 'pointer',
  },
};

