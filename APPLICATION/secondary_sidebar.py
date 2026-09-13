# APPLICATION/secondary_sidebar.py
# =============================================================================
# SECONDARY LEFT SIDEBAR - ENLARGED HIGH-VISIBILITY EDITION
# =============================================================================

import sys
from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QPushButton, QToolButton, QFrame,
    QLabel, QScrollArea, QDialog, QMainWindow, QTextEdit, QHBoxLayout,
    QApplication, QGroupBox, QRadioButton, QButtonGroup, QSpinBox, QCheckBox,
    QDoubleSpinBox, QComboBox
)
from PyQt5.QtCore import Qt, QSize, pyqtSignal
from PyQt5.QtGui import QIcon, QPixmap, QPainter, QColor, QFont
from PyQt5.QtSvg import QSvgRenderer

try:
    from PyQt5.QtWebEngineWidgets import QWebEngineView
except ImportError:
    QWebEngineView = None


# =============================================================================
# VECTOR SVG ICONS (BOLD, CRISP, HIGH-VISIBILITY WHITE STROKES)
# =============================================================================
TOOLBAR_SVGS = {
    "elliott": '''<svg viewBox="0 0 24 24" fill="none" stroke="#ffffff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
        <polyline points="2,19 6,11 10,16 15,4 19,11 22,7"/>
        <circle cx="2" cy="19" r="1.6" fill="#ffffff"/>
        <circle cx="6" cy="11" r="1.6" fill="#ffffff"/>
        <circle cx="10" cy="16" r="1.6" fill="#ffffff"/>
        <circle cx="15" cy="4" r="1.6" fill="#ffffff"/>
        <circle cx="19" cy="11" r="1.6" fill="#ffffff"/>
        <circle cx="22" cy="7" r="1.6" fill="#ffffff"/>
    </svg>''',

    "dow": '''<svg viewBox="0 0 24 24" fill="none" stroke="#ffffff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
        <polyline points="2,19 7,13 11,16 16,8 21,11"/>
        <polyline points="17,8 21,8 21,12"/>
        <circle cx="2" cy="19" r="1.6" fill="#ffffff"/>
        <circle cx="7" cy="13" r="1.6" fill="#ffffff"/>
        <circle cx="11" cy="16" r="1.6" fill="#ffffff"/>
        <circle cx="16" cy="8" r="1.6" fill="#ffffff"/>
    </svg>''',

    "crosshair": '''<svg viewBox="0 0 24 24" fill="none" stroke="#ffffff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
        <line x1="12" y1="2" x2="12" y2="7"/>
        <line x1="12" y1="17" x2="12" y2="22"/>
        <line x1="2" y1="12" x2="7" y2="12"/>
        <line x1="17" y1="12" x2="22" y2="12"/>
        <circle cx="12" cy="12" r="2" fill="#ffffff"/>
    </svg>''',

    "trendline": '''<svg viewBox="0 0 24 24" fill="none" stroke="#ffffff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
        <line x1="4" y1="20" x2="20" y2="4"/>
        <circle cx="4" cy="20" r="3" fill="none" stroke="#ffffff" stroke-width="2.2"/>
        <circle cx="20" cy="4" r="3" fill="none" stroke="#ffffff" stroke-width="2.2"/>
    </svg>''',

    "channels": '''<svg viewBox="0 0 24 24" fill="none" stroke="#ffffff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
        <line x1="3" y1="6" x2="21" y2="6"/>
        <line x1="3" y1="12" x2="13" y2="12"/>
        <circle cx="16" cy="12" r="2.5" fill="none" stroke="#ffffff" stroke-width="2.2"/>
        <line x1="19" y1="12" x2="21" y2="12"/>
        <line x1="3" y1="18" x2="7" y2="18"/>
        <circle cx="10" cy="18" r="2.5" fill="none" stroke="#ffffff" stroke-width="2.2"/>
        <line x1="13" y1="18" x2="21" y2="18"/>
    </svg>''',

    "patterns": '''<svg viewBox="0 0 24 24" fill="none" stroke="#ffffff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
        <polygon points="5,19 12,5 19,14 9,14" fill="none"/>
        <circle cx="5" cy="19" r="2.5" fill="none" stroke="#ffffff"/>
        <circle cx="12" cy="5" r="2.5" fill="none" stroke="#ffffff"/>
        <circle cx="19" cy="14" r="2.5" fill="none" stroke="#ffffff"/>
        <circle cx="9" cy="14" r="2.5" fill="none" stroke="#ffffff"/>
    </svg>''',

    "prediction": '''<svg viewBox="0 0 24 24" fill="none" stroke="#ffffff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
        <line x1="3" y1="7" x2="21" y2="7"/>
        <circle cx="6" cy="7" r="2.5" fill="none" stroke="#ffffff"/>
        <line x1="12" y1="7" x2="12" y2="17"/>
        <line x1="3" y1="17" x2="21" y2="17"/>
        <circle cx="6" cy="17" r="2.5" fill="none" stroke="#ffffff"/>
    </svg>''',

    "brush": '''<svg viewBox="0 0 24 24" fill="none" stroke="#ffffff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
        <path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z"/>
        <path d="M4 20c2 0 4-1 5-3H5a2 2 0 0 0-2 2c0 .6.4 1 1 1z"/>
    </svg>''',

    "text": '''<svg viewBox="0 0 24 24" fill="none" stroke="#ffffff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
        <polyline points="4 7 4 4 20 4 20 7"/>
        <line x1="12" y1="4" x2="12" y2="20"/>
        <line x1="8" y1="20" x2="16" y2="20"/>
    </svg>''',

    "emoji": '''<svg viewBox="0 0 24 24" fill="none" stroke="#ffffff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
        <circle cx="12" cy="12" r="9.5"/>
        <path d="M8 14.5s1.5 2.5 4 2.5 4-2.5 4-2.5"/>
        <line x1="9" y1="9" x2="9.01" y2="9" stroke-width="3"/>
        <line x1="15" y1="9" x2="15.01" y2="9" stroke-width="3"/>
    </svg>''',

    "measure": '''<svg viewBox="0 0 24 24" fill="none" stroke="#ffffff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
        <rect x="3" y="5" width="18" height="14" rx="2" transform="rotate(45 12 12)"/>
        <line x1="8" y1="9" x2="10" y2="11"/>
        <line x1="11" y1="12" x2="13" y2="14"/>
        <line x1="14" y1="15" x2="16" y2="17"/>
    </svg>''',

    "zoom": '''<svg viewBox="0 0 24 24" fill="none" stroke="#ffffff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
        <circle cx="11" cy="11" r="7.5"/>
        <line x1="21" y1="21" x2="16.5" y2="16.5"/>
        <line x1="11" y1="7.5" x2="11" y2="14.5"/>
        <line x1="7.5" y1="11" x2="14.5" y2="11"/>
    </svg>''',

    "magnet": '''<svg viewBox="0 0 24 24" fill="none" stroke="#ffffff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
        <path d="M5 3v8a7 7 0 0 0 14 0V3"/>
        <line x1="5" y1="8" x2="9.5" y2="8"/>
        <line x1="14.5" y1="8" x2="19" y2="8"/>
    </svg>''',

    "lock_draw": '''<svg viewBox="0 0 24 24" fill="none" stroke="#ffffff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
        <path d="M11 20h10"/>
        <path d="M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z"/>
        <rect x="13" y="13" width="8" height="7" rx="1"/>
        <path d="M15 13v-2.5a2 2 0 0 1 4 0"/>
    </svg>''',

    "lock_all": '''<svg viewBox="0 0 24 24" fill="none" stroke="#ffffff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
        <rect x="4" y="10" width="16" height="11" rx="2.5"/>
        <path d="M7.5 10V6.5a4.5 4.5 0 0 1 9 0"/>
        <circle cx="12" cy="15.5" r="1.5" fill="#ffffff"/>
    </svg>''',

    "hide_all": '''<svg viewBox="0 0 24 24" fill="none" stroke="#ffffff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
        <path d="M1 12s4-8.5 11-8.5 11 8.5 11 8.5-4 8.5-11 8.5-11-8.5-11-8.5z"/>
        <circle cx="12" cy="12" r="3.5"/>
        <path d="M16 18l2.5 2.5 3.5-3.5"/>
    </svg>''',

    "delete_all": '''<svg viewBox="0 0 24 24" fill="none" stroke="#ffffff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
        <polyline points="3 6 5 6 21 6"/>
        <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V3.5a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2V6"/>
        <line x1="10" y1="10" x2="10" y2="17"/>
        <line x1="14" y1="10" x2="14" y2="17"/>
    </svg>'''
}


def render_svg_icon(svg_str, size=32):
    """Render large high-resolution SVG string to QIcon"""
    renderer = QSvgRenderer(svg_str.encode('utf-8'))
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    renderer.render(painter)
    painter.end()
    return QIcon(pixmap)


# =============================================================================
# SUB APPLICATION WINDOW (CLEAN BLACK & WHITE THEME)
# =============================================================================
class SubApplicationPage(QMainWindow):
    """New software application page opened on clicking toolbar icons"""
    def __init__(self, tool_id, tool_name, parent=None):
        super().__init__(parent)
        self.tool_id = tool_id
        self.tool_name = tool_name
        self.setWindowTitle(f"Trading Suite - {tool_name}")
        self.resize(750, 500)
        self.setStyleSheet("""
            QMainWindow, QWidget {
                background-color: #000000;
                color: #ffffff;
                font-family: 'Segoe UI', Arial, sans-serif;
            }
            QLabel {
                color: #ffffff;
                background: transparent;
            }
            QLabel#TitleLabel {
                font-size: 20px;
                font-weight: bold;
                color: #ffffff;
                padding-bottom: 6px;
            }
            QTextEdit {
                background-color: transparent;
                border: 1px solid #ffffff;
                border-radius: 6px;
                padding: 12px;
                color: #ffffff;
                font-size: 14px;
            }
            QPushButton {
                background-color: transparent;
                color: #ffffff;
                font-weight: bold;
                font-size: 13px;
                padding: 10px 22px;
                border-radius: 6px;
                border: 1px solid #ffffff;
            }
            QPushButton:hover {
                background-color: #222222;
            }
            QPushButton:pressed {
                background-color: #333333;
            }
        """)
        self.init_ui()

    def init_ui(self):
        central = QWidget(self)
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)

        title = QLabel(f"⚙️ {self.tool_name} Application Page", self)
        title.setObjectName("TitleLabel")
        layout.addWidget(title)

        info = QLabel(
            f"Active Application Page for tool: <b>{self.tool_id}</b>.<br>"
            "This window runs in high-visibility mode.",
            self
        )
        info.setWordWrap(True)
        layout.addWidget(info)

        text_area = QTextEdit(self)
        text_area.setPlaceholderText("Tool activity, configuration parameters, or logs...")
        text_area.setText(f"Active Tool: {self.tool_name} (ID: {self.tool_id})\nSidebar Size: Large / High Visibility\nStatus: Active")
        layout.addWidget(text_area)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        close_btn = QPushButton("Close Window", self)
        close_btn.clicked.connect(self.close)
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)


# =============================================================================
# ELLIOTT WAVE SUB APPLICATION WINDOW (INTERACTIVE CHART CONTROLLER)
# =============================================================================
class ElliottWaveSubApplicationPage(QMainWindow):
    """
    Dedicated High-Visibility Control & Technical Inspection Suite for Elliott Wave Analysis.
    Controls wave detection, degree filters, confidence thresholds, and rule verification on active charts.
    """
    def __init__(self, parent_app=None, parent=None):
        super().__init__(parent)
        self.parent_app = parent_app
        self.tool_id = "elliott"
        self.tool_name = "Elliott Wave Engine"
        self.setWindowTitle("🌊 Trading Suite - Elliott Wave Engine & Detection")
        self.resize(800, 620)
        self.is_wave_enabled = False
        self.active_degree = "all"
        self.confidence_pct = 70
        self.setStyleSheet("""
            QMainWindow, QWidget {
                background-color: #000000;
                color: #ffffff;
                font-family: 'Segoe UI', Arial, sans-serif;
            }
            QGroupBox {
                border: 1px solid #334155;
                border-radius: 8px;
                margin-top: 14px;
                padding-top: 16px;
                font-weight: bold;
                font-size: 13px;
                color: #38BDF8;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 14px;
                padding: 0 6px;
                background-color: #000000;
            }
            QLabel {
                color: #ffffff;
                background: transparent;
            }
            QLabel#TitleLabel {
                font-size: 20px;
                font-weight: bold;
                color: #ffffff;
            }
            QTextEdit {
                background-color: #0B0F19;
                border: 1px solid #1E293B;
                border-radius: 6px;
                padding: 10px;
                color: #E2E8F0;
                font-family: 'Consolas', 'Courier New', monospace;
                font-size: 12px;
            }
            QPushButton {
                background-color: #1E293B;
                color: #ffffff;
                font-weight: bold;
                font-size: 12px;
                padding: 8px 16px;
                border-radius: 6px;
                border: 1px solid #334155;
            }
            QPushButton:hover {
                background-color: #334155;
                border-color: #64748B;
            }
            QPushButton:pressed {
                background-color: #0F172A;
            }
            QPushButton#PrimaryAction {
                background-color: #0284C7;
                border-color: #38BDF8;
            }
            QPushButton#PrimaryAction:hover {
                background-color: #0369A1;
            }
            QRadioButton, QCheckBox {
                color: #ffffff;
                font-size: 12px;
                spacing: 6px;
            }
            QSpinBox {
                background-color: #0F172A;
                border: 1px solid #334155;
                border-radius: 4px;
                padding: 4px 8px;
                color: #38BDF8;
                font-weight: bold;
            }
        """)
        self.init_ui()

    def get_all_chart_webs(self):
        """Locate all active QWebEngineView instances across the entire application"""
        webs = []
        app = self.parent_app
        if not app:
            for w in QApplication.topLevelWidgets():
                if hasattr(w, 'chart_widget') or hasattr(w, 'chart_tabs'):
                    app = w
                    break

        if app:
            cw = getattr(app, 'chart_widget', None)
            if cw:
                for attr in ['live_chart', 'historical_chart']:
                    chart = getattr(cw, attr, None)
                    if chart and getattr(chart, 'web', None) and chart.web not in webs:
                        webs.append(chart.web)
            for attr in ['live_chart', 'historical_chart']:
                chart = getattr(app, attr, None)
                if chart and getattr(chart, 'web', None) and chart.web not in webs:
                    webs.append(chart.web)

        # Comprehensive fallback across ALL QWebEngineView widgets in the entire Qt application
        try:
            from PyQt5.QtWebEngineWidgets import QWebEngineView
            for widget in QApplication.allWidgets():
                if isinstance(widget, QWebEngineView) and widget not in webs:
                    webs.append(widget)
        except Exception as e:
            print(f"[Elliott] Error finding web engines: {e}")

        return webs

    def run_chart_js(self, js_code):
        """Safely execute JavaScript on all active chart web engines"""
        webs = self.get_all_chart_webs()
        success = False
        for web in webs:
            try:
                if web and hasattr(web, 'page') and web.page():
                    web.page().runJavaScript(js_code)
                    success = True
            except Exception as e:
                print(f"[Elliott] Error executing JS on web engine: {e}")
        return success

    def sync_status_from_chart(self):
        """Query live chart to ensure local toggle state matches web engine"""
        webs = self.get_all_chart_webs()
        for web in webs:
            try:
                if web and hasattr(web, 'page') and web.page():
                    def cb(res):
                        if isinstance(res, dict) and "enabled" in res:
                            self.is_wave_enabled = bool(res["enabled"])
                            if self.is_wave_enabled:
                                self.toggle_btn.setText("⚡ Elliott Waves: ACTIVE / ON")
                                self.toggle_btn.setStyleSheet("background-color: #16A34A; color: white; font-weight: bold; padding: 8px 18px;")
                            else:
                                self.toggle_btn.setText("⚪ Elliott Waves: MUTED / OFF")
                                self.toggle_btn.setStyleSheet("background-color: #334155; color: #94A3B8; font-weight: bold; padding: 8px 18px;")
                    web.page().runJavaScript("window.getElliottStatus ? window.getElliottStatus() : { enabled: false };", cb)
                    break
            except Exception:
                pass

    def showEvent(self, event):
        super().showEvent(event)
        self.sync_status_from_chart()

    def init_ui(self):
        central = QWidget(self)
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(14)

        # Header
        header_row = QHBoxLayout()
        title = QLabel("〰️ Elliott Wave Engine & Detection Suite", self)
        title.setObjectName("TitleLabel")
        header_row.addWidget(title)
        header_row.addStretch()

        self.toggle_btn = QPushButton("⚪ Elliott Waves: MUTED / OFF", self)
        self.toggle_btn.setObjectName("PrimaryAction")
        self.toggle_btn.setStyleSheet("background-color: #334155; color: #94A3B8; font-weight: bold; padding: 8px 18px;")
        self.toggle_btn.clicked.connect(self.toggle_wave_engine)
        header_row.addWidget(self.toggle_btn)
        layout.addLayout(header_row)

        sub_desc = QLabel(
            "Automated pattern recognition (1-2-3-4-5 Impulse & A-B-C Corrective), "
            "Fibonacci expansion/retracement ratios, and multi-degree mathematical rule validation.",
            self
        )
        sub_desc.setStyleSheet("color: #94A3B8; font-size: 12px;")
        sub_desc.setWordWrap(True)
        layout.addWidget(sub_desc)

        # 1. Configuration & Parameters Group
        config_group = QGroupBox("Engine Configuration & Degree Filters")
        config_layout = QVBoxLayout(config_group)

        deg_row = QHBoxLayout()
        deg_row.addWidget(QLabel("Active Degree:"))
        self.deg_group = QButtonGroup(self)
        for deg in [("all", "All Degrees"), ("minor", "Minor"), ("intermediate", "Intermediate"), ("major", "Major")]:
            rb = QRadioButton(deg[1])
            if deg[0] == "all":
                rb.setChecked(True)
            self.deg_group.addButton(rb)
            deg_row.addWidget(rb)
            rb.toggled.connect(lambda checked, d=deg[0]: self.on_degree_changed(d) if checked else None)
        deg_row.addStretch()
        config_layout.addLayout(deg_row)

        slider_row = QHBoxLayout()
        slider_row.addWidget(QLabel("Min Confidence Threshold:"))
        self.conf_spin = QSpinBox()
        self.conf_spin.setRange(40, 95)
        self.conf_spin.setValue(self.confidence_pct)
        self.conf_spin.setSuffix("%")
        self.conf_spin.valueChanged.connect(self.on_confidence_changed)
        slider_row.addWidget(self.conf_spin)

        self.alt_counts_check = QCheckBox("Show Alternative Wave Counts")
        self.alt_counts_check.setChecked(False)
        self.alt_counts_check.toggled.connect(self.on_alt_counts_toggled)
        slider_row.addWidget(self.alt_counts_check)
        slider_row.addStretch()
        config_layout.addLayout(slider_row)

        layout.addWidget(config_group)

        # 2. Interactive Chart Actions
        actions_group = QGroupBox("Interactive Chart Actions")
        actions_layout = QHBoxLayout(actions_group)

        self.reanalyze_btn = QPushButton("🔄 Re-Analyze Active Chart", self)
        self.reanalyze_btn.clicked.connect(self.reanalyze_waves)
        actions_layout.addWidget(self.reanalyze_btn)

        self.debug_btn = QPushButton("🔍 Open Deep Rule Inspector Modal", self)
        self.debug_btn.clicked.connect(self.open_debug_modal)
        actions_layout.addWidget(self.debug_btn)

        self.clear_btn = QPushButton("🧹 Clear Wave Overlays", self)
        self.clear_btn.clicked.connect(self.clear_overlays)
        actions_layout.addWidget(self.clear_btn)

        actions_layout.addStretch()
        layout.addWidget(actions_group)

        # 3. Rules & Mathematical Framework Display
        rules_group = QGroupBox("Elliott Wave Mathematical Rules & Telemetry")
        rules_layout = QVBoxLayout(rules_group)

        self.log_text = QTextEdit(self)
        self.log_text.setReadOnly(True)
        self.log_text.setHtml("""
        <div style='color: #38BDF8; font-weight: bold; margin-bottom: 4px;'>Three Cardinal Rules of Elliott Wave:</div>
        <div style='color: #E2E8F0;'>
        1. <b>Rule 1:</b> Wave 2 never retraces more than 100% of Wave 1.<br>
        2. <b>Rule 2:</b> Wave 3 is never the shortest among impulse waves (1, 3, 5).<br>
        3. <b>Rule 3:</b> Wave 4 never enters the price territory of Wave 1 (no overlap).
        </div>
        <div style='color: #FBBF24; font-weight: bold; margin-top: 8px; margin-bottom: 4px;'>Key Fibonacci Guidelines:</div>
        <div style='color: #94A3B8;'>
        • Wave 2: Typical retracement 50% - 61.8% of Wave 1.<br>
        • Wave 3: Projected target 161.8% - 261.8% extension of Wave 1.<br>
        • Wave 4: Typical shallow retracement 38.2% of Wave 3.<br>
        • Wave 5: Equality with Wave 1 or 61.8% extension of Waves 1-3.
        </div>
        <div style='color: #94A3B8; margin-top: 8px;'>Status: Muted / Inactive until turned ON. Click button above to activate.</div>
        """)
        rules_layout.addWidget(self.log_text)
        layout.addWidget(rules_group)

        # Bottom Close Row
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        close_btn = QPushButton("Close", self)
        close_btn.clicked.connect(self.close)
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)

    def toggle_wave_engine(self):
        self.is_wave_enabled = not self.is_wave_enabled
        if self.is_wave_enabled:
            self.toggle_btn.setText("⚡ Elliott Waves: ACTIVE / ON")
            self.toggle_btn.setStyleSheet("background-color: #16A34A; color: white; font-weight: bold; padding: 8px 18px;")
            self.run_chart_js("if (window.toggleElliottWaves) { window.toggleElliottWaves(true); }")
        else:
            self.toggle_btn.setText("⚪ Elliott Waves: MUTED / OFF")
            self.toggle_btn.setStyleSheet("background-color: #334155; color: #94A3B8; font-weight: bold; padding: 8px 18px;")
            self.run_chart_js("if (window.clearElliottWaves) { window.clearElliottWaves(); } else if (window.toggleElliottWaves) { window.toggleElliottWaves(false); }")

    def on_degree_changed(self, degree):
        self.active_degree = degree
        self.run_chart_js(f"window.setElliottConfig && window.setElliottConfig({{ activeDegree: '{degree}' }});")

    def on_confidence_changed(self, val):
        self.confidence_pct = val
        self.run_chart_js(f"window.setElliottConfig && window.setElliottConfig({{ minConfidence: {val / 100.0} }});")

    def on_alt_counts_toggled(self, checked):
        self.run_chart_js(f"window.setElliottConfig && window.setElliottConfig({{ showAlternativeCounts: {str(checked).lower()} }});")

    def reanalyze_waves(self):
        self.run_chart_js("window.analyzeElliottWaves && window.analyzeElliottWaves();")

    def open_debug_modal(self):
        self.run_chart_js("window.openElliottDebugModal && window.openElliottDebugModal();")

    def clear_overlays(self):
        self.is_wave_enabled = False
        self.toggle_btn.setText("⚪ Elliott Waves: MUTED / OFF")
        self.toggle_btn.setStyleSheet("background-color: #334155; color: #94A3B8; font-weight: bold; padding: 8px 18px;")
        self.run_chart_js("if (window.clearElliottWaves) { window.clearElliottWaves(); } else if (window.toggleElliottWaves) { window.toggleElliottWaves(false); }")


# =============================================================================
# DOW THEORY SUB APPLICATION WINDOW (INTERACTIVE CHART CONTROLLER)
# =============================================================================
class DowTheorySubApplicationPage(QMainWindow):
    """
    Dedicated High-Visibility Control & Technical Inspection Suite for Dow Theory Analysis.
    Controls pivot lookback, swing filters, HH/HL/LH/LL classification, BOS breaks, and reversals on active charts.
    """
    def __init__(self, parent_app=None, parent=None):
        super().__init__(parent)
        self.parent_app = parent_app
        self.tool_id = "dow"
        self.tool_name = "Dow Theory Engine"
        self.setWindowTitle("🏛️ Trading Suite - Dow Theory Price-Structure & Trend Engine")
        self.resize(820, 680)
        self.is_dow_enabled = False
        self.pivot_lookback = 3
        self.min_swing_pct = 1.0
        self.volume_period = 20
        self.volume_threshold = 1.5
        self.equal_policy = "KEEP_LATEST"
        
        self.setStyleSheet("""
            QMainWindow, QWidget {
                background-color: #000000;
                color: #ffffff;
                font-family: 'Segoe UI', Arial, sans-serif;
            }
            QGroupBox {
                border: 1px solid #334155;
                border-radius: 8px;
                margin-top: 14px;
                padding-top: 16px;
                font-weight: bold;
                font-size: 13px;
                color: #38BDF8;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 14px;
                padding: 0 6px;
                background-color: #000000;
            }
            QLabel {
                color: #ffffff;
                background: transparent;
            }
            QLabel#TitleLabel {
                font-size: 20px;
                font-weight: bold;
                color: #ffffff;
            }
            QTextEdit {
                background-color: #0B0F19;
                border: 1px solid #1E293B;
                border-radius: 6px;
                padding: 10px;
                color: #E2E8F0;
                font-family: 'Consolas', 'Courier New', monospace;
                font-size: 12px;
            }
            QPushButton {
                background-color: #1E293B;
                color: #ffffff;
                font-weight: bold;
                font-size: 12px;
                padding: 8px 16px;
                border-radius: 6px;
                border: 1px solid #334155;
            }
            QPushButton:hover {
                background-color: #334155;
                border-color: #64748B;
            }
            QPushButton:pressed {
                background-color: #0F172A;
            }
            QPushButton#PrimaryAction {
                background-color: #089981;
                border-color: #26a69a;
            }
            QPushButton#PrimaryAction:hover {
                background-color: #057a66;
            }
            QRadioButton, QCheckBox {
                color: #ffffff;
                font-size: 12px;
                spacing: 6px;
            }
            QSpinBox, QDoubleSpinBox, QComboBox {
                background-color: #0F172A;
                border: 1px solid #334155;
                border-radius: 4px;
                padding: 4px 8px;
                color: #38BDF8;
                font-weight: bold;
            }
            QComboBox QAbstractItemView {
                background-color: #0F172A;
                color: #ffffff;
                selection-background-color: #0284C7;
            }
        """)
        self.init_ui()

    def get_all_chart_webs(self):
        """Locate all active QWebEngineView instances across the entire application"""
        webs = []
        app = self.parent_app
        if not app:
            for w in QApplication.topLevelWidgets():
                if hasattr(w, 'chart_widget') or hasattr(w, 'chart_tabs'):
                    app = w
                    break

        if app:
            cw = getattr(app, 'chart_widget', None)
            if cw:
                for attr in ['live_chart', 'historical_chart']:
                    chart = getattr(cw, attr, None)
                    if chart and getattr(chart, 'web', None) and chart.web not in webs:
                        webs.append(chart.web)
            for attr in ['live_chart', 'historical_chart']:
                chart = getattr(app, attr, None)
                if chart and getattr(chart, 'web', None) and chart.web not in webs:
                    webs.append(chart.web)

        # Comprehensive fallback across ALL QWebEngineView widgets
        try:
            from PyQt5.QtWebEngineWidgets import QWebEngineView
            for widget in QApplication.allWidgets():
                if isinstance(widget, QWebEngineView) and widget not in webs:
                    webs.append(widget)
        except Exception as e:
            print(f"[Dow] Error finding web engines: {e}")

        return webs

    def run_chart_js(self, js_code):
        """Safely execute JavaScript on all active chart web engines"""
        webs = self.get_all_chart_webs()
        success = False
        for web in webs:
            try:
                if web and hasattr(web, 'page') and web.page():
                    web.page().runJavaScript(js_code)
                    success = True
            except Exception as e:
                print(f"[Dow] Error executing JS on web engine: {e}")
        return success

    def sync_status_from_chart(self):
        """Query live chart to ensure local toggle state matches web engine"""
        webs = self.get_all_chart_webs()
        for web in webs:
            try:
                if web and hasattr(web, 'page') and web.page():
                    def cb(res):
                        if isinstance(res, dict) and "enabled" in res:
                            self.is_dow_enabled = bool(res["enabled"])
                            if self.is_dow_enabled:
                                self.toggle_btn.setText("⚡ Dow Theory: ACTIVE / ON")
                                self.toggle_btn.setStyleSheet("background-color: #089981; color: white; font-weight: bold; padding: 8px 18px;")
                            else:
                                self.toggle_btn.setText("⚪ Dow Theory: MUTED / OFF")
                                self.toggle_btn.setStyleSheet("background-color: #334155; color: #94A3B8; font-weight: bold; padding: 8px 18px;")
                    web.page().runJavaScript("window.getDowStatus ? window.getDowStatus() : { enabled: false };", cb)
                    break
            except Exception:
                pass

    def showEvent(self, event):
        super().showEvent(event)
        self.sync_status_from_chart()

    def init_ui(self):
        central = QWidget(self)
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(14)

        # Header
        header_row = QHBoxLayout()
        title = QLabel("🏛️ Dow Theory Price-Structure & Trend Engine", self)
        title.setObjectName("TitleLabel")
        header_row.addWidget(title)
        header_row.addStretch()

        self.toggle_btn = QPushButton("⚪ Dow Theory: MUTED / OFF", self)
        self.toggle_btn.setObjectName("PrimaryAction")
        self.toggle_btn.setStyleSheet("background-color: #334155; color: #94A3B8; font-weight: bold; padding: 8px 18px;")
        self.toggle_btn.clicked.connect(self.toggle_dow_engine)
        header_row.addWidget(self.toggle_btn)
        layout.addLayout(header_row)

        sub_desc = QLabel(
            "Quantitative Dow Theory Price-Structure Engine: dynamic HH/HL/LH/LL pivot detection, "
            "alternating swing filter, Break of Structure (BOS ↓/↑), and confirmed Trend Reversals.",
            self
        )
        sub_desc.setStyleSheet("color: #94A3B8; font-size: 12px;")
        sub_desc.setWordWrap(True)
        layout.addWidget(sub_desc)

        # 1. Configuration & Parameters Group
        config_group = QGroupBox("Core Quantitative Engine Parameters")
        config_layout = QVBoxLayout(config_group)

        row1 = QHBoxLayout()
        row1.addWidget(QLabel("Pivot Lookback (N Candles):"))
        self.lookback_spin = QSpinBox()
        self.lookback_spin.setRange(2, 15)
        self.lookback_spin.setValue(self.pivot_lookback)
        self.lookback_spin.valueChanged.connect(self.on_lookback_changed)
        row1.addWidget(self.lookback_spin)

        row1.addWidget(QLabel("Min Swing Distance (%):"))
        self.swing_spin = QDoubleSpinBox()
        self.swing_spin.setRange(0.1, 10.0)
        self.swing_spin.setSingleStep(0.1)
        self.swing_spin.setValue(self.min_swing_pct)
        self.swing_spin.setSuffix("%")
        self.swing_spin.valueChanged.connect(self.on_min_swing_changed)
        row1.addWidget(self.swing_spin)

        row1.addWidget(QLabel("Equal High/Low Policy:"))
        self.equal_combo = QComboBox()
        self.equal_combo.addItems(["KEEP_LATEST", "KEEP_FIRST", "IGNORE"])
        self.equal_combo.currentTextChanged.connect(self.on_equal_policy_changed)
        row1.addWidget(self.equal_combo)

        row1.addStretch()
        config_layout.addLayout(row1)

        row2 = QHBoxLayout()
        row2.addWidget(QLabel("Volume SMA Period:"))
        self.vol_period_spin = QSpinBox()
        self.vol_period_spin.setRange(5, 100)
        self.vol_period_spin.setValue(self.volume_period)
        self.vol_period_spin.valueChanged.connect(self.on_vol_period_changed)
        row2.addWidget(self.vol_period_spin)

        row2.addWidget(QLabel("Volume Breakout Multiplier:"))
        self.vol_thresh_spin = QDoubleSpinBox()
        self.vol_thresh_spin.setRange(1.0, 5.0)
        self.vol_thresh_spin.setSingleStep(0.1)
        self.vol_thresh_spin.setValue(self.volume_threshold)
        self.vol_thresh_spin.setSuffix("x")
        self.vol_thresh_spin.valueChanged.connect(self.on_vol_thresh_changed)
        row2.addWidget(self.vol_thresh_spin)

        row2.addStretch()
        config_layout.addLayout(row2)

        # Overlays Checkboxes
        check_row = QHBoxLayout()
        self.check_lines = QCheckBox("Structure Lines")
        self.check_lines.setChecked(True)
        self.check_lines.toggled.connect(lambda c: self.on_toggle_overlay("showStructureLines", c))
        check_row.addWidget(self.check_lines)

        self.check_bos = QCheckBox("Break of Structure (BOS)")
        self.check_bos.setChecked(True)
        self.check_bos.toggled.connect(lambda c: self.on_toggle_overlay("showBOS", c))
        check_row.addWidget(self.check_bos)

        self.check_rev = QCheckBox("Reversals")
        self.check_rev.setChecked(True)
        self.check_rev.toggled.connect(lambda c: self.on_toggle_overlay("showReversals", c))
        check_row.addWidget(self.check_rev)

        self.check_dev = QCheckBox("Developing Pivots")
        self.check_dev.setChecked(False)
        self.check_dev.toggled.connect(lambda c: self.on_toggle_overlay("showDevelopingPivots", c))
        check_row.addWidget(self.check_dev)

        check_row.addStretch()
        config_layout.addLayout(check_row)

        layout.addWidget(config_group)

        # 2. Interactive Chart Actions
        actions_group = QGroupBox("Interactive Chart Actions")
        actions_layout = QHBoxLayout(actions_group)

        self.reanalyze_btn = QPushButton("🔄 Re-Analyze Active Chart", self)
        self.reanalyze_btn.clicked.connect(self.reanalyze_dow)
        actions_layout.addWidget(self.reanalyze_btn)

        self.debug_btn = QPushButton("🔍 Open Dow Debug & Telemetry Inspector", self)
        self.debug_btn.clicked.connect(self.open_debug_modal)
        actions_layout.addWidget(self.debug_btn)

        self.settings_btn = QPushButton("⚙️ Open In-Chart Settings", self)
        self.settings_btn.clicked.connect(self.open_config_modal)
        actions_layout.addWidget(self.settings_btn)

        self.clear_btn = QPushButton("🧹 Clear Dow Overlays", self)
        self.clear_btn.clicked.connect(self.clear_overlays)
        actions_layout.addWidget(self.clear_btn)

        actions_layout.addStretch()
        layout.addWidget(actions_group)

        # 3. Rules & Quantitative Dow Theory Principles
        rules_group = QGroupBox("Dow Theory Quantitative Framework & Cardinal Tenets")
        rules_layout = QVBoxLayout(rules_group)

        self.log_text = QTextEdit(self)
        self.log_text.setReadOnly(True)
        self.log_text.setHtml("""
        <div style='color: #38BDF8; font-weight: bold; margin-bottom: 4px;'>Five Quantitative Foundations of Dow Theory:</div>
        <div style='color: #E2E8F0; line-height: 1.5;'>
        1. <b>Bullish Dow Structure:</b> Consecutive Higher Highs (HH) and Higher Lows (HL) with ascending swing staircase.<br>
        2. <b>Bearish Dow Structure:</b> Consecutive Lower Highs (LH) and Lower Lows (LL) with descending swing staircase.<br>
        3. <b>Break of Structure (BOS):</b> Price close drops below latest HL (Bullish BOS ↓) or crosses above latest LH (Bearish BOS ↑). Shifts trend into <i>TRANSITION</i>.<br>
        4. <b>Confirmed Reversal:</b> Reversal is never called on one candle. Bearish reversal confirmed when subsequent LH + LL form; Bullish reversal confirmed when HH + HL form.<br>
        5. <b>Volume Confirmation:</b> Relative Volume > 1.0 confirms institutional participation; Breakouts with >= 1.5x volume mark high-conviction continuation.
        </div>
        <div style='color: #FBBF24; font-weight: bold; margin-top: 8px; margin-bottom: 4px;'>Market Cycle Phases (Heuristic):</div>
        <div style='color: #94A3B8;'>
        • <b>Accumulation:</b> Sideways range, institutional absorption, volatility compression, emerging HLs.<br>
        • <b>Markup:</b> Confirmed HH + HL sequence with expanding volume and strong structure lines.<br>
        • <b>Distribution:</b> Sideways range at elevated prices, repeated resistance, emerging LHs.<br>
        • <b>Markdown:</b> Confirmed LH + LL sequence with sustained downward momentum.
        </div>
        <div style='color: #94A3B8; margin-top: 8px;'>Status: Muted / Inactive until turned ON. Click button above to activate.</div>
        """)
        rules_layout.addWidget(self.log_text)
        layout.addWidget(rules_group)

        # Bottom Close Row
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        close_btn = QPushButton("Close", self)
        close_btn.clicked.connect(self.close)
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)

    def toggle_dow_engine(self):
        self.is_dow_enabled = not self.is_dow_enabled
        if self.is_dow_enabled:
            self.toggle_btn.setText("⚡ Dow Theory: ACTIVE / ON")
            self.toggle_btn.setStyleSheet("background-color: #089981; color: white; font-weight: bold; padding: 8px 18px;")
            self.run_chart_js("if (window.toggleDowTheory) { window.toggleDowTheory(true); }")
        else:
            self.toggle_btn.setText("⚪ Dow Theory: MUTED / OFF")
            self.toggle_btn.setStyleSheet("background-color: #334155; color: #94A3B8; font-weight: bold; padding: 8px 18px;")
            self.run_chart_js("if (window.clearDowTheory) { window.clearDowTheory(); } else if (window.toggleDowTheory) { window.toggleDowTheory(false); }")

    def on_lookback_changed(self, val):
        self.pivot_lookback = val
        self.run_chart_js(f"window.setDowConfig && window.setDowConfig({{ pivotLookback: {val} }});")

    def on_min_swing_changed(self, val):
        self.min_swing_pct = val
        self.run_chart_js(f"window.setDowConfig && window.setDowConfig({{ minSwingPercent: {val} }});")

    def on_equal_policy_changed(self, policy):
        self.equal_policy = policy
        self.run_chart_js(f"window.setDowConfig && window.setDowConfig({{ equalHighPolicy: '{policy}' }});")

    def on_vol_period_changed(self, val):
        self.volume_period = val
        self.run_chart_js(f"window.setDowConfig && window.setDowConfig({{ volumePeriod: {val} }});")

    def on_vol_thresh_changed(self, val):
        self.volume_threshold = val
        self.run_chart_js(f"window.setDowConfig && window.setDowConfig({{ volumeThreshold: {val} }});")

    def on_toggle_overlay(self, key, checked):
        self.run_chart_js(f"window.setDowConfig && window.setDowConfig({{ {key}: {str(checked).lower()} }});")

    def reanalyze_dow(self):
        self.run_chart_js("window.analyzeDowTheory && window.analyzeDowTheory();")

    def open_debug_modal(self):
        self.run_chart_js("window.openDowDebugModal && window.openDowDebugModal();")

    def open_config_modal(self):
        self.run_chart_js("window.openDowConfigModal && window.openDowConfigModal();")

    def clear_overlays(self):
        self.is_dow_enabled = False
        self.toggle_btn.setText("⚪ Dow Theory: MUTED / OFF")
        self.toggle_btn.setStyleSheet("background-color: #334155; color: #94A3B8; font-weight: bold; padding: 8px 18px;")
        self.run_chart_js("if (window.clearDowTheory) { window.clearDowTheory(); } else if (window.toggleDowTheory) { window.toggleDowTheory(false); }")


# =============================================================================
# SECONDARY LEFT SIDEBAR WIDGET (LARGE & HIGH-VISIBILITY)
# =============================================================================
class SecondaryLeftSidebar(QWidget):
    """
    Vertical secondary sidebar placed on the left side of the main software page.
    Enlarged width (58px), large buttons (48x48px), large icons (30x30px), bold strokes.
    """
    tool_clicked = pyqtSignal(str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.active_tool = None
        self.buttons = {}
        self.open_pages = {}
        self.setFixedWidth(58)
        self.init_ui()

    def init_ui(self):
        # Large high-visibility button styling
        self.setStyleSheet("""
            QWidget#SecondarySidebar {
                background-color: transparent;
                border-right: 2px solid #222222;
            }
            QToolButton {
                background-color: transparent;
                border: 2px solid transparent;
                border-radius: 6px;
                margin: 3px 4px;
                padding: 4px;
                color: #ffffff;
            }
            QToolButton:hover {
                background-color: transparent;
                border: 2px solid #888888;
            }
            QToolButton:pressed {
                background-color: transparent;
                border: 2px solid #ffffff;
            }
            QToolButton[active="true"] {
                background-color: transparent;
                border: 2px solid #ffffff;
            }
            QFrame[frameShape="4"] { /* Horizontal divider */
                color: #333333;
                background-color: #333333;
                max-height: 2px;
                min-height: 2px;
                margin: 6px 6px;
            }
            QToolTip {
                background-color: #000000;
                color: #ffffff;
                border: 1px solid #ffffff;
                padding: 6px;
                font-size: 12px;
            }
        """)
        self.setObjectName("SecondarySidebar")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 8, 0, 8)
        layout.setSpacing(4)
        layout.setAlignment(Qt.AlignHCenter | Qt.AlignTop)

        # Definitions for toolbar items: (id, name, tooltip, is_separator_after, is_active_by_default)
        tools = [
            ("elliott", "Elliott Wave", "Elliott Wave Engine & Detection Suite", False, False),
            ("dow", "Dow Theory", "Dow Theory Price-Structure Analysis Engine", False, False),
            ("channels", "Gann & Fibonacci", "Gann & Fibonacci Channels", False, False),
            ("patterns", "Geometric Patterns", "Geometric Patterns & Shapes", False, False),
            ("prediction", "Prediction Tools", "Prediction & Risk-Reward", False, False),
            ("brush", "Brushes", "Brush & Freehand Drawing", False, False),
            ("text", "Text", "Text & Note Callouts", False, False),
            ("emoji", "Icons & Stickers", "Icons & Stickers", True, False),

            ("measure", "Measurement Ruler", "Measure Distance & Bars", False, False),
            ("zoom", "Zoom", "Zoom In / Out Magnifier", True, False),

            ("magnet", "Magnet Mode", "Magnet Mode (Snap to OHLC)", False, False),
            ("lock_draw", "Stay in Drawing Mode", "Stay in Drawing Mode", False, False),
            ("lock_all", "Lock All Drawings", "Lock All Drawings", False, False),
            ("hide_all", "Hide Drawings", "Hide All Drawing Objects", True, False),

            ("delete_all", "Remove Drawings", "Remove All Objects / Drawings", False, False),
        ]

        for item in tools:
            tool_id, tool_name, tooltip, has_sep, is_active = item
            btn = QToolButton(self)
            btn.setFixedSize(48, 48)
            btn.setIconSize(QSize(30, 30))
            btn.setToolTip(tooltip)
            btn.setCursor(Qt.PointingHandCursor)

            # Set large vector icon
            svg_content = TOOLBAR_SVGS.get(tool_id, "")
            if svg_content:
                btn.setIcon(render_svg_icon(svg_content, size=32))

            if is_active:
                btn.setProperty("active", "true")

            btn.clicked.connect(lambda checked=False, tid=tool_id, tname=tool_name: self.handle_tool_click(tid, tname))
            layout.addWidget(btn)
            self.buttons[tool_id] = btn

            # Divider line
            if has_sep:
                sep = QFrame(self)
                sep.setFrameShape(QFrame.HLine)
                sep.setFrameShadow(QFrame.Sunken)
                layout.addWidget(sep)

        layout.addStretch()

    def handle_tool_click(self, tool_id, tool_name):
        """Handle click: update active state, emit signal, and open application page"""
        for tid, btn in self.buttons.items():
            if tid == tool_id:
                btn.setProperty("active", "true")
            else:
                btn.setProperty("active", "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)

        self.active_tool = tool_id
        self.tool_clicked.emit(tool_id, tool_name)
        self.open_application_page(tool_id, tool_name)

    def open_application_page(self, tool_id, tool_name):
        """Open or bring to front the application page for the selected tool"""
        if tool_id in self.open_pages:
            self.open_pages[tool_id].show()
            self.open_pages[tool_id].raise_()
            self.open_pages[tool_id].activateWindow()
            return

        if tool_id == "elliott":
            page = ElliottWaveSubApplicationPage(parent_app=self.parent(), parent=None)
        elif tool_id == "dow":
            page = DowTheorySubApplicationPage(parent_app=self.parent(), parent=None)
        else:
            page = SubApplicationPage(tool_id, tool_name)
        page.show()
        self.open_pages[tool_id] = page

    def set_custom_icon(self, tool_id, icon_or_pixmap_path):
        """Replace dummy icon with user custom icon"""
        if tool_id in self.buttons:
            self.buttons[tool_id].setIcon(QIcon(icon_or_pixmap_path))


# =============================================================================
# STANDALONE DEMO RUNNER
# =============================================================================
if __name__ == "__main__":
    app = QApplication(sys.argv)
    
    main_win = QMainWindow()
    main_win.setWindowTitle("Main Software Page - Large Secondary Sidebar")
    main_win.resize(1200, 750)
    
    central = QWidget()
    central.setStyleSheet("background-color: #000000; color: #ffffff;")
    main_win.setCentralWidget(central)
    root_layout = QHBoxLayout(central)
    root_layout.setContentsMargins(0, 0, 0, 0)
    root_layout.setSpacing(0)

    # 1. Left Secondary Sidebar (Enlarged)
    sidebar = SecondaryLeftSidebar()
    root_layout.addWidget(sidebar)

    # 2. Main content area
    content_area = QWidget()
    content_area.setStyleSheet("background-color: #000000; color: #ffffff; padding: 20px;")
    content_layout = QVBoxLayout(content_area)
    
    label = QLabel("<h2>Main Software Page</h2><p>Left Secondary Sidebar is now <b>large and clearly visible</b> (58px width, 48px buttons, bold 30px icons).</p>")
    label.setStyleSheet("color: #ffffff;")
    content_layout.addWidget(label)
    content_layout.addStretch()

    root_layout.addWidget(content_area)

    main_win.show()
    sys.exit(app.exec_())
