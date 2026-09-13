/**
 * APPLICATION/secondary_sidebar.js
 * =============================================================================
 * SECONDARY LEFT SIDEBAR - JAVASCRIPT & HTML5 / WEB COMPONENT
 * TRANSPARENT ICON BACKGROUNDS & WHITE ICONS / TEXT
 * =============================================================================
 */

(function(window, document) {
    'use strict';

    // Pure White SVG icon templates with transparent fills
    const TOOLBAR_ICONS = {
        elliott: `
            <svg viewBox="0 0 24 24" fill="none" stroke="#ffffff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                <polyline points="2,19 6,11 10,16 15,4 19,11 22,7"/>
                <circle cx="2" cy="19" r="1.6" fill="#ffffff"/>
                <circle cx="6" cy="11" r="1.6" fill="#ffffff"/>
                <circle cx="10" cy="16" r="1.6" fill="#ffffff"/>
                <circle cx="15" cy="4" r="1.6" fill="#ffffff"/>
                <circle cx="19" cy="11" r="1.6" fill="#ffffff"/>
                <circle cx="22" cy="7" r="1.6" fill="#ffffff"/>
            </svg>`,
        dow: `
            <svg viewBox="0 0 24 24" fill="none" stroke="#ffffff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                <polyline points="2,19 7,13 11,16 16,8 21,11"/>
                <polyline points="17,8 21,8 21,12"/>
                <circle cx="2" cy="19" r="1.6" fill="#ffffff"/>
                <circle cx="7" cy="13" r="1.6" fill="#ffffff"/>
                <circle cx="11" cy="16" r="1.6" fill="#ffffff"/>
                <circle cx="16" cy="8" r="1.6" fill="#ffffff"/>
            </svg>`,
        crosshair: `
            <svg viewBox="0 0 24 24" fill="none" stroke="#ffffff" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
                <line x1="12" y1="2" x2="12" y2="7"/>
                <line x1="12" y1="17" x2="12" y2="22"/>
                <line x1="2" y1="12" x2="7" y2="12"/>
                <line x1="17" y1="12" x2="22" y2="12"/>
                <circle cx="12" cy="12" r="1.5" fill="#ffffff"/>
            </svg>`,
        trendline: `
            <svg viewBox="0 0 24 24" fill="none" stroke="#ffffff" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
                <line x1="5" y1="19" x2="19" y2="5"/>
                <circle cx="5" cy="19" r="2.5" fill="none" stroke="#ffffff" stroke-width="1.8"/>
                <circle cx="19" cy="5" r="2.5" fill="none" stroke="#ffffff" stroke-width="1.8"/>
            </svg>`,
        channels: `
            <svg viewBox="0 0 24 24" fill="none" stroke="#ffffff" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
                <line x1="4" y1="6" x2="20" y2="6"/>
                <line x1="4" y1="12" x2="14" y2="12"/>
                <circle cx="16" cy="12" r="2" fill="none" stroke="#ffffff" stroke-width="1.8"/>
                <line x1="18" y1="12" x2="20" y2="12"/>
                <line x1="4" y1="18" x2="8" y2="18"/>
                <circle cx="10" cy="18" r="2" fill="none" stroke="#ffffff" stroke-width="1.8"/>
                <line x1="12" y1="18" x2="20" y2="18"/>
            </svg>`,
        patterns: `
            <svg viewBox="0 0 24 24" fill="none" stroke="#ffffff" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
                <polygon points="6,18 12,6 18,14 10,14" fill="none"/>
                <circle cx="6" cy="18" r="2" fill="none" stroke="#ffffff"/>
                <circle cx="12" cy="6" r="2" fill="none" stroke="#ffffff"/>
                <circle cx="18" cy="14" r="2" fill="none" stroke="#ffffff"/>
                <circle cx="10" cy="14" r="2" fill="none" stroke="#ffffff"/>
            </svg>`,
        prediction: `
            <svg viewBox="0 0 24 24" fill="none" stroke="#ffffff" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
                <line x1="4" y1="8" x2="20" y2="8"/>
                <circle cx="6" cy="8" r="2" fill="none" stroke="#ffffff"/>
                <line x1="12" y1="8" x2="12" y2="16"/>
                <line x1="4" y1="16" x2="20" y2="16"/>
                <circle cx="6" cy="16" r="2" fill="none" stroke="#ffffff"/>
            </svg>`,
        brush: `
            <svg viewBox="0 0 24 24" fill="none" stroke="#ffffff" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
                <path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z"/>
                <path d="M4 20c2 0 4-1 5-3H5a2 2 0 0 0-2 2c0 .6.4 1 1 1z"/>
            </svg>`,
        text: `
            <svg viewBox="0 0 24 24" fill="none" stroke="#ffffff" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
                <polyline points="5 7 5 4 19 4 19 7"/>
                <line x1="12" y1="4" x2="12" y2="20"/>
                <line x1="9" y1="20" x2="15" y2="20"/>
            </svg>`,
        emoji: `
            <svg viewBox="0 0 24 24" fill="none" stroke="#ffffff" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
                <circle cx="12" cy="12" r="9"/>
                <path d="M8 14s1.5 2 4 2 4-2 4-2"/>
                <line x1="9" y1="9" x2="9.01" y2="9" stroke-width="2.5"/>
                <line x1="15" y1="9" x2="15.01" y2="9" stroke-width="2.5"/>
            </svg>`,
        measure: `
            <svg viewBox="0 0 24 24" fill="none" stroke="#ffffff" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
                <rect x="3" y="5" width="18" height="14" rx="2" transform="rotate(45 12 12)"/>
                <line x1="8" y1="9" x2="10" y2="11"/>
                <line x1="11" y1="12" x2="13" y2="14"/>
                <line x1="14" y1="15" x2="16" y2="17"/>
            </svg>`,
        zoom: `
            <svg viewBox="0 0 24 24" fill="none" stroke="#ffffff" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
                <circle cx="11" cy="11" r="7"/>
                <line x1="21" y1="21" x2="16.65" y2="16.65"/>
                <line x1="11" y1="8" x2="11" y2="14"/>
                <line x1="8" y1="11" x2="14" y2="11"/>
            </svg>`,
        magnet: `
            <svg viewBox="0 0 24 24" fill="none" stroke="#ffffff" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
                <path d="M6 3v7a6 6 0 0 0 12 0V3"/>
                <line x1="6" y1="7" x2="10" y2="7"/>
                <line x1="14" y1="7" x2="18" y2="7"/>
            </svg>`,
        lock_draw: `
            <svg viewBox="0 0 24 24" fill="none" stroke="#ffffff" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
                <path d="M12 20h9"/>
                <path d="M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z"/>
                <rect x="14" y="14" width="7" height="6" rx="1"/>
                <path d="M16 14v-2a1.5 1.5 0 0 1 3 0"/>
            </svg>`,
        lock_all: `
            <svg viewBox="0 0 24 24" fill="none" stroke="#ffffff" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
                <rect x="5" y="11" width="14" height="10" rx="2"/>
                <path d="M8 11V7a4 4 0 0 1 8 0"/>
            </svg>`,
        hide_all: `
            <svg viewBox="0 0 24 24" fill="none" stroke="#ffffff" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
                <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/>
                <circle cx="12" cy="12" r="3"/>
                <path d="M16 18l2 2 3-3"/>
            </svg>`,
        delete_all: `
            <svg viewBox="0 0 24 24" fill="none" stroke="#ffffff" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
                <polyline points="3 6 5 6 21 6"/>
                <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>
                <line x1="10" y1="11" x2="10" y2="17"/>
                <line x1="14" y1="11" x2="14" y2="17"/>
            </svg>`
    };

    const TOOL_ITEMS = [
        { id: 'elliott', name: 'Elliott Wave', tooltip: 'Elliott Wave Engine & Detection Suite', hasArrow: true, active: true },
        { id: 'dow', name: 'Dow Theory', tooltip: 'Dow Theory Price-Structure Analysis Engine', hasArrow: true },
        { id: 'channels', name: 'Gann & Fibonacci', tooltip: 'Gann and Fibonacci Tools', hasArrow: true },
        { id: 'patterns', name: 'Geometric Patterns', tooltip: 'Geometric Shapes & Patterns', hasArrow: true },
        { id: 'prediction', name: 'Prediction & Measure', tooltip: 'Prediction and Measurement Tools', hasArrow: true },
        { id: 'brush', name: 'Brushes & Drawings', tooltip: 'Brushes and Freehand Drawing', hasArrow: true },
        { id: 'text', name: 'Text & Annotations', tooltip: 'Text and Note Callouts', hasArrow: true },
        { id: 'emoji', name: 'Icons & Stickers', tooltip: 'Emojis and Stickers', hasArrow: true, separator: true },

        { id: 'measure', name: 'Measurement Ruler', tooltip: 'Measure Price/Bars', hasArrow: false },
        { id: 'zoom', name: 'Zoom In / Out', tooltip: 'Zoom In / Magnifier', hasArrow: true, separator: true },

        { id: 'magnet', name: 'Magnet Mode', tooltip: 'Magnet Mode (Snap to OHLC)', hasArrow: false },
        { id: 'lock_draw', name: 'Stay in Drawing Mode', tooltip: 'Stay in Drawing Mode', hasArrow: false },
        { id: 'lock_all', name: 'Lock All Drawings', tooltip: 'Lock All Drawing Tools', hasArrow: false },
        { id: 'hide_all', name: 'Hide Drawings', tooltip: 'Hide All Drawing Objects', hasArrow: false, separator: true },

        { id: 'delete_all', name: 'Remove All Drawings', tooltip: 'Remove All Objects / Drawings', hasArrow: false }
    ];

    class SecondarySidebar {
        constructor(options = {}) {
            this.containerId = options.containerId || 'secondary-left-sidebar';
            this.activeTool = options.activeTool || 'elliott';
            this.onOpenPage = options.onOpenPage || this.defaultOpenPageHandler.bind(this);
            this.customIcons = options.customIcons || {};
            this.render();
        }

        render() {
            let container = document.getElementById(this.containerId);
            if (!container) {
                container = document.createElement('div');
                container.id = this.containerId;
                document.body.prepend(container);
            }

            container.className = 'tv-secondary-sidebar';
            container.innerHTML = '';

            TOOL_ITEMS.forEach(tool => {
                const btn = document.createElement('button');
                btn.className = `tv-tool-btn ${tool.active ? 'active' : ''}`;
                btn.setAttribute('data-tool-id', tool.id);
                btn.setAttribute('title', tool.tooltip);

                const iconSvg = this.customIcons[tool.id] || TOOLBAR_ICONS[tool.id] || '<span class="dummy-icon" style="color:#ffffff;">?</span>';
                
                let innerHtml = `<div class="tv-tool-icon">${iconSvg}</div>`;
                if (tool.hasArrow) {
                    innerHtml += `<div class="tv-tool-arrow">›</div>`;
                }

                btn.innerHTML = innerHtml;

                btn.addEventListener('click', (e) => {
                    this.setActive(tool.id);
                    this.onOpenPage(tool.id, tool.name);
                });

                container.appendChild(btn);

                if (tool.separator) {
                    const sep = document.createElement('div');
                    sep.className = 'tv-tool-separator';
                    container.appendChild(sep);
                }
            });
        }

        setActive(toolId) {
            this.activeTool = toolId;
            const container = document.getElementById(this.containerId);
            if (!container) return;

            const buttons = container.querySelectorAll('.tv-tool-btn');
            buttons.forEach(btn => {
                if (btn.getAttribute('data-tool-id') === toolId) {
                    btn.classList.add('active');
                } else {
                    btn.classList.remove('active');
                }
            });
        }

        defaultOpenPageHandler(toolId, toolName) {
            const modalId = `app-page-modal-${toolId}`;
            let modal = document.getElementById(modalId);

            if (!modal) {
                modal = document.createElement('div');
                modal.id = modalId;
                modal.className = 'tv-app-page-modal';
                modal.innerHTML = `
                    <div class="tv-modal-content">
                        <div class="tv-modal-header">
                            <h3>⚙️ ${toolName} Application Window</h3>
                            <button class="tv-modal-close" onclick="document.getElementById('${modalId}').style.display='none'">&times;</button>
                        </div>
                        <div class="tv-modal-body">
                            <p><b>Tool ID:</b> <code>${toolId}</code></p>
                            <p>This is a standalone sub-application page for ${toolName} with transparent icon backgrounds.</p>
                            <div class="tv-modal-card">
                                <textarea rows="5" style="width:100%;background:transparent;color:#ffffff;border:1px solid #333333;padding:8px;border-radius:4px;box-sizing:border-box;">Status: Ready\nIcons: Transparent Background\nActive Tool: ${toolName}</textarea>
                            </div>
                        </div>
                        <div class="tv-modal-footer">
                            <button class="tv-btn-primary" onclick="document.getElementById('${modalId}').style.display='none'">Close Window</button>
                        </div>
                    </div>
                `;
                document.body.appendChild(modal);
            }

            modal.style.display = 'flex';
        }

        setCustomIcon(toolId, newSvgOrHtml) {
            this.customIcons[toolId] = newSvgOrHtml;
            this.render();
        }
    }

    window.SecondarySidebar = SecondarySidebar;

})(window, document);
