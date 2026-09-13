/**
 * APPLICATION/SecondarySidebar.cpp
 * =============================================================================
 * SECONDARY LEFT SIDEBAR - C++ / Qt (ENLARGED HIGH-VISIBILITY EDITION)
 * =============================================================================
 */

#include "SecondarySidebar.h"

#if defined(__has_include)
  #if __has_include(<QtGui/QPainter>)
    #include <QtGui/QPainter>
    #include <QtGui/QPixmap>
    #include <QtSvg/QSvgRenderer>
    #include <QtWidgets/QStyle>
    #include <QtWidgets/QApplication>
    #include <QtWidgets/QHBoxLayout>
  #elif __has_include(<QPainter>)
    #include <QPainter>
    #include <QPixmap>
    #include <QSvgRenderer>
    #include <QStyle>
    #include <QApplication>
    #include <QHBoxLayout>
  #endif
#else
  #include <QPainter>
  #include <QPixmap>
  #include <QSvgRenderer>
  #include <QStyle>
  #include <QApplication>
  #include <QHBoxLayout>
#endif

// =============================================================================
// SUB APPLICATION WINDOW (ENLARGED)
// =============================================================================
SubApplicationWindow::SubApplicationWindow(const QString &toolId, const QString &toolName, QWidget *parent)
    : QMainWindow(parent), m_toolId(toolId), m_toolName(toolName)
{
    setWindowTitle(QString("Trading Suite - %1").arg(toolName));
    resize(800, 550);
    setStyleSheet(
        "QMainWindow, QWidget { background-color: #000000; color: #ffffff; font-family: 'Segoe UI', Arial, sans-serif; }"
        "QLabel { color: #ffffff; background: transparent; }"
        "QLabel#TitleLabel { font-size: 20px; font-weight: bold; color: #ffffff; }"
        "QTextEdit { background-color: transparent; border: 1px solid #ffffff; border-radius: 6px; padding: 12px; color: #ffffff; font-size: 14px; }"
        "QPushButton { background-color: transparent; color: #ffffff; font-weight: bold; padding: 10px 22px; border-radius: 6px; border: 1px solid #ffffff; }"
        "QPushButton:hover { background-color: #222222; }"
    );
    initUI();
}

void SubApplicationWindow::initUI()
{
    QWidget *central = new QWidget(this);
    setCentralWidget(central);

    QVBoxLayout *layout = new QVBoxLayout(central);
    layout->setContentsMargins(24, 24, 24, 24);
    layout->setSpacing(16);

    QLabel *title = new QLabel(QString("⚙️ %1 Application Page").arg(m_toolName), this);
    title->setObjectName("TitleLabel");
    layout->addWidget(title);

    QLabel *desc = new QLabel(
        QString("Application window for <b>%1</b> (ID: <code>%2</code>).<br>"
                "High visibility mode.")
                .arg(m_toolName, m_toolId),
        this
    );
    desc->setWordWrap(true);
    layout->addWidget(desc);

    QTextEdit *editor = new QTextEdit(this);
    editor->setPlaceholderText("Tool parameters, options, live calculations, or orders go here...");
    editor->setText(QString("Module: %1\nStatus: Initialized\nSize: Large").arg(m_toolName));
    layout->addWidget(editor);

    QHBoxLayout *btnLayout = new QHBoxLayout();
    btnLayout->addStretch();
    QPushButton *closeBtn = new QPushButton("Close", this);
    connect(closeBtn, &QPushButton::clicked, this, &QWidget::close);
    btnLayout->addWidget(closeBtn);

    layout->addLayout(btnLayout);
}


// =============================================================================
// SECONDARY LEFT SIDEBAR (ENLARGED 58px)
// =============================================================================
SecondarySidebar::SecondarySidebar(QWidget *parent)
    : QWidget(parent), m_activeTool("elliott")
{
    setFixedWidth(58);
    setObjectName("SecondarySidebar");
    initUI();
}

QIcon SecondarySidebar::createSvgIcon(const QString &svgXml, int size, const QString &color)
{
    QString formatted = svgXml;
    formatted.replace("#ffffff", color);

    QSvgRenderer renderer(formatted.toUtf8());
    QPixmap pixmap(size, size);
    pixmap.fill(Qt::transparent);

    QPainter painter(&pixmap);
    renderer.render(&painter);
    painter.end();

    return QIcon(pixmap);
}

void SecondarySidebar::initUI()
{
    setStyleSheet(
        "QWidget#SecondarySidebar { background-color: transparent; border-right: 2px solid #222222; }"
        "QToolButton { background-color: transparent; border: 2px solid transparent; border-radius: 6px; margin: 3px 4px; padding: 4px; color: #ffffff; }"
        "QToolButton:hover { background-color: transparent; border: 2px solid #888888; }"
        "QToolButton:pressed { background-color: transparent; border: 2px solid #ffffff; }"
        "QToolButton[active='true'] { background-color: transparent; border: 2px solid #ffffff; }"
        "QFrame[frameShape='4'] { color: #333333; background-color: #333333; max-height: 2px; min-height: 2px; margin: 6px 6px; }"
    );

    QVBoxLayout *layout = new QVBoxLayout(this);
    layout->setContentsMargins(0, 8, 0, 8);
    layout->setSpacing(4);
    layout->setAlignment(Qt::AlignHCenter | Qt.AlignTop);

    struct ToolDef {
        QString id;
        QString name;
        QString tooltip;
        bool separatorAfter;
        bool isDefaultActive;
        QString svg;
    };

    QList<ToolDef> tools = {
        {"elliott", "Elliott Wave", "Elliott Wave Engine & Detection Suite", false, true,
         "<svg viewBox='0 0 24 24' fill='none' stroke='#ffffff' stroke-width='2.2'><polyline points='2,19 6,11 10,16 15,4 19,11 22,7'/><circle cx='2' cy='19' r='1.6' fill='#ffffff'/><circle cx='6' cy='11' r='1.6' fill='#ffffff'/><circle cx='10' cy='16' r='1.6' fill='#ffffff'/><circle cx='15' cy='4' r='1.6' fill='#ffffff'/><circle cx='19' cy='11' r='1.6' fill='#ffffff'/><circle cx='22' cy='7' r='1.6' fill='#ffffff'/></svg>"},
        
        {"dow", "Dow Theory", "Dow Theory Price-Structure Analysis Engine", false, false,
         "<svg viewBox='0 0 24 24' fill='none' stroke='#ffffff' stroke-width='2.2'><polyline points='2,19 7,13 11,16 16,8 21,11'/><polyline points='17,8 21,8 21,12'/><circle cx='2' cy='19' r='1.6' fill='#ffffff'/><circle cx='7' cy='13' r='1.6' fill='#ffffff'/><circle cx='11' cy='16' r='1.6' fill='#ffffff'/><circle cx='16' cy='8' r='1.6' fill='#ffffff'/></svg>"},

        {"channels", "Gann & Fibonacci", "Gann & Fibonacci Tools", false, false,
         "<svg viewBox='0 0 24 24' fill='none' stroke='#ffffff' stroke-width='2.2'><line x1='3' y1='6' x2='21' y2='6'/><line x1='3' y1='12' x2='21' y2='12'/><line x1='3' y1='18' x2='21' y2='18'/></svg>"},

        {"patterns", "Geometric Patterns", "Geometric Patterns & Shapes", false, false,
         "<svg viewBox='0 0 24 24' fill='none' stroke='#ffffff' stroke-width='2.2'><polygon points='5,19 12,5 19,14 9,14'/></svg>"},

        {"prediction", "Prediction Tools", "Prediction & Measurement", false, false,
         "<svg viewBox='0 0 24 24' fill='none' stroke='#ffffff' stroke-width='2.2'><line x1='3' y1='7' x2='21' y2='7'/><line x1='12' y1='7' x2='12' y2='17'/><line x1='3' y1='17' x2='21' y2='17'/></svg>"},

        {"brush", "Brush & Drawings", "Brush, Highlighter, Path", false, false,
         "<svg viewBox='0 0 24 24' fill='none' stroke='#ffffff' stroke-width='2.2'><path d='M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z'/></svg>"},

        {"text", "Text Annotations", "Text and Callouts", false, false,
         "<svg viewBox='0 0 24 24' fill='none' stroke='#ffffff' stroke-width='2.2'><polyline points='4 7 4 4 20 4 20 7'/><line x1='12' y1='4' x2='12' y2='20'/></svg>"},

        {"emoji", "Icons & Stickers", "Icons and Stickers", true, false,
         "<svg viewBox='0 0 24 24' fill='none' stroke='#ffffff' stroke-width='2.2'><circle cx='12' cy='12' r='9.5'/><path d='M8 14.5s1.5 2.5 4 2.5 4-2.5 4-2.5'/></svg>"},

        {"measure", "Measurement Ruler", "Measurement Ruler", false, false,
         "<svg viewBox='0 0 24 24' fill='none' stroke='#ffffff' stroke-width='2.2'><rect x='3' y='5' width='18' height='14' rx='2' transform='rotate(45 12 12)'/></svg>"},

        {"zoom", "Zoom In / Out", "Zoom Magnifier", true, false,
         "<svg viewBox='0 0 24 24' fill='none' stroke='#ffffff' stroke-width='2.2'><circle cx='11' cy='11' r='7.5'/><line x1='21' y1='21' x2='16.5' y2='16.5'/><line x1='11' y1='7.5' x2='11' y2='14.5'/><line x1='7.5' y1='11' x2='14.5' y2='11'/></svg>"},

        {"magnet", "Magnet Mode", "Magnet Snap Mode", false, false,
         "<svg viewBox='0 0 24 24' fill='none' stroke='#ffffff' stroke-width='2.2'><path d='M5 3v8a7 7 0 0 0 14 0V3'/></svg>"},

        {"lock_draw", "Stay in Drawing Mode", "Stay in Drawing Mode", false, false,
         "<svg viewBox='0 0 24 24' fill='none' stroke='#ffffff' stroke-width='2.2'><path d='M11 20h10'/><rect x='13' y='13' width='8' height='7' rx='1'/></svg>"},

        {"lock_all", "Lock All Drawings", "Lock All Drawings", false, false,
         "<svg viewBox='0 0 24 24' fill='none' stroke='#ffffff' stroke-width='2.2'><rect x='4' y='10' width='16' height='11' rx='2.5'/><path d='M7.5 10V6.5a4.5 4.5 0 0 1 9 0'/></svg>"},

        {"hide_all", "Hide Drawings", "Hide All Drawings", true, false,
         "<svg viewBox='0 0 24 24' fill='none' stroke='#ffffff' stroke-width='2.2'><path d='M1 12s4-8.5 11-8.5 11 8.5 11 8.5-4 8.5-11 8.5-11-8.5-11-8.5z'/><circle cx='12' cy='12' r='3.5'/></svg>"},

        {"delete_all", "Delete Drawings", "Delete All Drawings", false, false,
         "<svg viewBox='0 0 24 24' fill='none' stroke='#ffffff' stroke-width='2.2'><polyline points='3 6 5 6 21 6'/><path d='M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6'/></svg>"}
    };

    for (const auto &t : tools) {
        QToolButton *btn = new QToolButton(this);
        btn->setFixedSize(48, 48);
        btn->setIconSize(QSize(30, 30));
        btn->setToolTip(t.tooltip);
        btn->setCursor(Qt::PointingHandCursor);
        btn->setProperty("toolId", t.id);
        btn->setProperty("toolName", t.name);

        if (!t.svg.isEmpty()) {
            btn->setIcon(createSvgIcon(t.svg, 30, "#ffffff"));
        }

        if (t.isDefaultActive) {
            btn->setProperty("active", "true");
        }

        connect(btn, &QToolButton::clicked, this, &SecondarySidebar::onButtonClicked);
        layout->addWidget(btn);
        m_buttons.insert(t.id, btn);

        if (t.separatorAfter) {
            QFrame *sep = new QFrame(this);
            sep->setFrameShape(QFrame::HLine);
            sep->setFrameShadow(QFrame::Sunken);
            layout->addWidget(sep);
        }
    }

    layout->addStretch();
    connect(this, &SecondarySidebar::toolClicked, this, &SecondarySidebar::openApplicationPage);
}

void SecondarySidebar::onButtonClicked()
{
    QToolButton *btn = qobject_cast<QToolButton*>(sender());
    if (!btn) return;

    QString toolId = btn->property("toolId").toString();
    QString toolName = btn->property("toolName").toString();

    for (auto b : m_buttons) {
        if (b == btn) {
            b->setProperty("active", "true");
        } else {
            b->setProperty("active", "false");
        }
        b->style()->unpolish(b);
        b->style()->polish(b);
    }

    m_activeTool = toolId;
    emit toolClicked(toolId, toolName);
}

void SecondarySidebar::openApplicationPage(const QString &toolId, const QString &toolName)
{
    if (m_openPages.contains(toolId) && m_openPages[toolId]->isVisible()) {
        m_openPages[toolId]->raise();
        m_openPages[toolId]->activateWindow();
        return;
    }

    SubApplicationWindow *page = new SubApplicationWindow(toolId, toolName);
    page->show();
    m_openPages[toolId] = page;
}

void SecondarySidebar::setCustomIcon(const QString &toolId, const QString &iconPath)
{
    if (m_buttons.contains(toolId)) {
        m_buttons[toolId]->setIcon(QIcon(iconPath));
    }
}
