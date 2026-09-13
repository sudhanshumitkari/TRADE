#ifndef SECONDARY_SIDEBAR_H
#define SECONDARY_SIDEBAR_H

/**
 * APPLICATION/SecondarySidebar.h
 * =============================================================================
 * SECONDARY LEFT SIDEBAR - C++ / Qt IMPLEMENTATION
 * =============================================================================
 */

#if defined(__has_include)
  #if __has_include(<QtWidgets/QWidget>)
    #include <QtWidgets/QWidget>
    #include <QtWidgets/QVBoxLayout>
    #include <QtWidgets/QToolButton>
    #include <QtWidgets/QFrame>
    #include <QtWidgets/QMainWindow>
    #include <QtWidgets/QLabel>
    #include <QtWidgets/QTextEdit>
    #include <QtWidgets/QPushButton>
    #include <QtCore/QMap>
    #include <QtCore/QString>
    #include <QtGui/QIcon>
  #elif __has_include(<QWidget>)
    #include <QWidget>
    #include <QVBoxLayout>
    #include <QToolButton>
    #include <QFrame>
    #include <QMainWindow>
    #include <QLabel>
    #include <QTextEdit>
    #include <QPushButton>
    #include <QMap>
    #include <QString>
    #include <QIcon>
  #endif
#else
  #include <QWidget>
  #include <QVBoxLayout>
  #include <QToolButton>
  #include <QFrame>
  #include <QMainWindow>
  #include <QLabel>
  #include <QTextEdit>
  #include <QPushButton>
  #include <QMap>
  #include <QString>
  #include <QIcon>
#endif

// Forward declarations in case Qt includes are not in the current build environment
class QWidget;
class QVBoxLayout;
class QToolButton;
class QFrame;
class QMainWindow;
class QLabel;
class QTextEdit;
class QPushButton;
class QIcon;

// Sub-application page launched by toolbar buttons
class SubApplicationWindow : public QMainWindow {
    Q_OBJECT
public:
    explicit SubApplicationWindow(const QString &toolId, const QString &toolName, QWidget *parent = nullptr);
    ~SubApplicationWindow() override = default;

private:
    QString m_toolId;
    QString m_toolName;
    void initUI();
};

// Secondary Sidebar Widget
class SecondarySidebar : public QWidget {
    Q_OBJECT
public:
    explicit SecondarySidebar(QWidget *parent = nullptr);
    ~SecondarySidebar() override = default;

    // Replace dummy icon with custom image/icon path
    void setCustomIcon(const QString &toolId, const QString &iconPath);

signals:
    // Signal emitted when an icon is clicked
    void toolClicked(const QString &toolId, const QString &toolName);

public slots:
    // Slot that opens the new software application page
    void openApplicationPage(const QString &toolId, const QString &toolName);

private slots:
    void onButtonClicked();

private:
    void initUI();
    QIcon createSvgIcon(const QString &svgXml, int size = 22, const QString &color = "#ffffff");

    QMap<QString, QToolButton*> m_buttons;
    QMap<QString, SubApplicationWindow*> m_openPages;
    QString m_activeTool;
};

#endif // SECONDARY_SIDEBAR_H
