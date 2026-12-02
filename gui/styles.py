"""Claymorphism Design System for HeadMouseAI.

A soft, tactile 3D visual language tailored for modern Windows desktop accessibility:
- Canvas: #F0F3F9 (Soft lavender / warm off-white)
- Surfaces / Cards: #FFFFFF (Pure white raised clay surfaces)
- Tactile Depth: Rounded corners, subtle perimeter borders, and 3D bottom border extrusions
- Primary Text: #1E2229 (Dark charcoal, >12:1 WCAG contrast on canvas and white cards)
- Secondary Text: #5B6275 (Slate gray, >5:1 contrast)
- Muted Text: #8E95A5 (Muted slate gray)
- Tactile State Accents:
  - Indigo Clay (Primary / Focus): #6366F1 surface, #4F46E5 border, #3730A3 3D extrusion
  - Mint / Emerald Clay (Active / Success): #10B981 surface, #059669 border, #047857 3D extrusion
  - Amber Clay (Warning / Caution): #F59E0B surface, #D97706 border, #B45309 3D extrusion
  - Coral / Crimson Clay (Danger / Emergency): #EF4444 surface, #DC2626 border, #B91C1C 3D extrusion
- Typography: Single Segoe UI font literal with Cascadia Code / Consolas for tabular numbers
- Accessibility: Large >=44px click targets, tactile depression on press, clear focus indicators.
"""

from __future__ import annotations

# Claymorphism Design Tokens
CLAY_CANVAS = "#F0F3F9"
CLAY_SURFACE = "#FFFFFF"
CLAY_SURFACE_ALT = "#F8FAFC"
CLAY_BORDER = "#DFE4F0"
CLAY_BORDER_BOTTOM = "#D0D7E7"
CLAY_BORDER_ACTIVE = "#6366F1"

CLAY_TEXT_PRIMARY = "#1E2229"
CLAY_TEXT_SECONDARY = "#5B6275"
CLAY_TEXT_MUTED = "#8E95A5"

CLAY_ACCENT_PRIMARY = "#6366F1"
CLAY_ACCENT_HOVER = "#4F46E5"
CLAY_ACCENT_SHADOW = "#3730A3"
CLAY_ACCENT_TEXT = "#FFFFFF"

CLAY_SUCCESS_BG = "#ECFDF5"
CLAY_SUCCESS_BORDER = "#A7F3D0"
CLAY_SUCCESS_TEXT = "#065F46"
CLAY_SUCCESS_BTN = "#10B981"
CLAY_SUCCESS_BTN_SHADOW = "#047857"

CLAY_WARNING_BG = "#FFFBEB"
CLAY_WARNING_BORDER = "#FDE68A"
CLAY_WARNING_TEXT = "#92400E"
CLAY_WARNING_BTN = "#F59E0B"
CLAY_WARNING_BTN_SHADOW = "#B45309"

CLAY_DANGER_BG = "#FEF2F2"
CLAY_DANGER_BORDER = "#FECACA"
CLAY_DANGER_TEXT = "#991B1B"
CLAY_DANGER_BTN = "#EF4444"
CLAY_DANGER_BTN_SHADOW = "#B91C1C"

# Legacy token compatibility mappings (Ink Wash Theme)
INK_CANVAS = "#17191C"
INK_GRAPHITE = "#222529"
INK_ELEVATED = "#2D3137"
INK_COOL_GRAY = "#34383D"
INK_SILVER_GRAY = "#B9C0C7"
INK_SOFT_IVORY = "#F2F0EA"
INK_MUTED_SLATE = "#777F87"
INK_SAGE_GRAY = "#A3E635"
INK_MUTED_AMBER = "#FBBF24"
INK_MUTED_CRIMSON = "#F87171"
INK_PURE_WHITE = "#FFFFFF"
INK_PURE_BLACK = "#000000"

FONT_PRIMARY = '"Segoe UI"'
FONT_MONO = '"Consolas"'

CLAYMORPHISM_THEME_QSS = f"""
/* Global Window & Base Styles */
QMainWindow, QDialog, QWidget {{
    background-color: {CLAY_CANVAS};
    color: {CLAY_TEXT_PRIMARY};
    font-family: {FONT_PRIMARY};
    font-size: 13px;
}}

/* Tooltips */
QToolTip {{
    background-color: {CLAY_SURFACE};
    color: {CLAY_TEXT_PRIMARY};
    border: 1px solid {CLAY_BORDER};
    border-bottom: 2px solid {CLAY_BORDER_BOTTOM};
    border-radius: 6px;
    padding: 6px 10px;
    font-size: 12px;
}}

/* Header Container */
QWidget#header_widget {{
    background-color: {CLAY_SURFACE};
    border-bottom: 2px solid {CLAY_BORDER};
}}

/* Claymorphism Tab Navigation */
QTabWidget::pane {{
    border: 1px solid {CLAY_BORDER};
    border-bottom: 3px solid {CLAY_BORDER_BOTTOM};
    background-color: {CLAY_SURFACE};
    border-radius: 12px;
    top: -1px;
}}

QTabBar::tab {{
    background-color: #E2E8F0;
    color: #475569;
    padding: 10px 24px;
    margin-right: 6px;
    border-top-left-radius: 10px;
    border-top-right-radius: 10px;
    font-weight: 700;
    font-size: 13px;
    border: 1px solid #CBD5E1;
    border-bottom: none;
}}

QTabBar::tab:selected {{
    background-color: {CLAY_SURFACE};
    color: {CLAY_TEXT_PRIMARY};
    border-color: {CLAY_BORDER};
    border-top: 3px solid {CLAY_ACCENT_PRIMARY};
    font-weight: 800;
}}

QTabBar::tab:focus {{
    outline: none;
    border-top: 3px solid {CLAY_ACCENT_PRIMARY};
}}

QTabBar::tab:hover:!selected {{
    background-color: #EDF2F7;
    color: {CLAY_TEXT_PRIMARY};
}}

/* Claymorphism Cards & Group Boxes */
QGroupBox {{
    background-color: {CLAY_SURFACE};
    border: 1px solid {CLAY_BORDER};
    border-bottom: 3px solid {CLAY_BORDER_BOTTOM};
    border-radius: 12px;
    margin-top: 14px;
    padding-top: 20px;
    padding-bottom: 14px;
    padding-left: 14px;
    padding-right: 14px;
    font-weight: 700;
    color: {CLAY_TEXT_PRIMARY};
    font-size: 13px;
}}

QGroupBox:hover {{
    border-color: #CBD5E1;
    border-bottom: 3px solid #94A3B8;
}}

QGroupBox::title {{
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 14px;
    padding: 3px 12px;
    background-color: #EEF2FF;
    border: 1px solid #C7D2FE;
    border-radius: 6px;
    color: #4338CA;
    font-size: 11px;
    font-weight: 800;
    letter-spacing: 0.5px;
}}

/* Standard Tactile Clay Buttons */
QPushButton {{
    background-color: {CLAY_SURFACE};
    color: {CLAY_TEXT_PRIMARY};
    border: 1px solid {CLAY_BORDER};
    border-bottom: 3px solid {CLAY_BORDER_BOTTOM};
    border-radius: 10px;
    padding: 8px 16px;
    font-weight: 700;
    font-size: 12px;
    min-height: 24px;
}}

QPushButton:hover {{
    background-color: #F8FAFC;
    border-color: #CBD5E1;
    border-bottom: 3px solid #94A3B8;
    color: #0F172A;
}}

QPushButton:focus {{
    outline: none;
    border: 2px solid {CLAY_ACCENT_PRIMARY};
    border-bottom: 3px solid {CLAY_ACCENT_SHADOW};
}}

QPushButton:pressed {{
    background-color: #F1F5F9;
    border-bottom: 1px solid #CBD5E1;
    margin-top: 2px;
}}

QPushButton:disabled {{
    background-color: #F1F5F9;
    color: #94A3B8;
    border: 1px solid #E2E8F0;
    border-bottom: 1px solid #E2E8F0;
}}

/* Primary Action CTA: Start Tracking (Tactile Emerald Clay) */
QPushButton#btn_start {{
    background-color: {CLAY_SUCCESS_BTN};
    border: 1px solid #059669;
    border-bottom: 3px solid {CLAY_SUCCESS_BTN_SHADOW};
    color: #FFFFFF;
    font-weight: 800;
    border-radius: 10px;
    padding: 8px 18px;
}}
QPushButton#btn_start:hover {{
    background-color: #059669;
}}
QPushButton#btn_start:focus {{
    outline: none;
    border: 2px solid #047857;
}}
QPushButton#btn_start:pressed {{
    background-color: #047857;
    border-bottom: 1px solid #047857;
    margin-top: 2px;
}}

/* Stop Button */
QPushButton#btn_stop {{
    background-color: {CLAY_SURFACE};
    border: 1px solid {CLAY_BORDER};
    border-bottom: 3px solid {CLAY_BORDER_BOTTOM};
    color: {CLAY_TEXT_PRIMARY};
    font-weight: 700;
    border-radius: 10px;
    padding: 8px 18px;
}}
QPushButton#btn_stop:hover {{
    background-color: #F8FAFC;
    border-color: #CBD5E1;
    border-bottom: 3px solid #94A3B8;
}}
QPushButton#btn_stop:pressed {{
    background-color: #F1F5F9;
    border-bottom: 1px solid #CBD5E1;
    margin-top: 2px;
}}

/* Mouse Control Toggle */
QPushButton#btn_mouse_toggle {{
    background-color: #EEF2FF;
    border: 1px solid #C7D2FE;
    border-bottom: 3px solid #A5B4FC;
    color: #4338CA;
    font-weight: 700;
    border-radius: 10px;
    padding: 8px 18px;
}}
QPushButton#btn_mouse_toggle:hover {{
    background-color: #E0E7FF;
    border-color: #A5B4FC;
    border-bottom: 3px solid #818CF8;
}}
QPushButton#btn_mouse_toggle:pressed {{
    border-bottom: 1px solid #818CF8;
    margin-top: 2px;
}}

/* Emergency Stop (Tactile Crimson Clay) */
QPushButton#btn_emergency {{
    background-color: {CLAY_DANGER_BTN};
    border: 1px solid #DC2626;
    border-bottom: 3px solid {CLAY_DANGER_BTN_SHADOW};
    color: #FFFFFF;
    font-weight: 800;
    border-radius: 10px;
    padding: 8px 18px;
}}
QPushButton#btn_emergency:hover {{
    background-color: #DC2626;
}}
QPushButton#btn_emergency:pressed {{
    border-bottom: 1px solid {CLAY_DANGER_BTN_SHADOW};
    margin-top: 2px;
}}

/* Calibrate & Reset Buttons */
QPushButton#btn_calibrate, QPushButton#btn_reset {{
    background-color: {CLAY_SURFACE};
    border: 1px solid {CLAY_BORDER};
    border-bottom: 3px solid {CLAY_BORDER_BOTTOM};
    color: {CLAY_TEXT_PRIMARY};
    font-weight: 700;
    border-radius: 10px;
    padding: 8px 16px;
}}
QPushButton#btn_calibrate:hover, QPushButton#btn_reset:hover {{
    background-color: #F8FAFC;
    border-color: #CBD5E1;
    border-bottom: 3px solid #94A3B8;
}}
QPushButton#btn_calibrate:pressed, QPushButton#btn_reset:pressed {{
    border-bottom: 1px solid #CBD5E1;
    margin-top: 2px;
}}

/* Combo Boxes */
QComboBox {{
    background-color: {CLAY_SURFACE};
    color: {CLAY_TEXT_PRIMARY};
    border: 1px solid {CLAY_BORDER};
    border-bottom: 2px solid {CLAY_BORDER_BOTTOM};
    border-radius: 8px;
    padding: 6px 12px;
    font-size: 12px;
    font-weight: 600;
    min-height: 24px;
}}
QComboBox:hover {{
    border-color: #CBD5E1;
}}
QComboBox:focus {{
    border: 2px solid {CLAY_ACCENT_PRIMARY};
    outline: none;
}}
QComboBox::drop-down {{
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 26px;
    border-left: 1px solid {CLAY_BORDER};
    border-top-right-radius: 8px;
    border-bottom-right-radius: 8px;
}}
QComboBox QAbstractItemView {{
    background-color: {CLAY_SURFACE};
    color: {CLAY_TEXT_PRIMARY};
    border: 1px solid {CLAY_BORDER};
    border-radius: 8px;
    selection-background-color: #EEF2FF;
    selection-color: #4338CA;
    padding: 4px;
}}

/* Sliders */
QSlider::groove:horizontal {{
    height: 8px;
    background-color: #E2E8F0;
    border-radius: 4px;
}}
QSlider::sub-page:horizontal {{
    background-color: {CLAY_ACCENT_PRIMARY};
    border-radius: 4px;
}}
QSlider::handle:horizontal {{
    background-color: {CLAY_SURFACE};
    border: 2px solid {CLAY_ACCENT_PRIMARY};
    width: 18px;
    margin-top: -6px;
    margin-bottom: -6px;
    border-radius: 9px;
}}
QSlider::handle:horizontal:hover {{
    background-color: #EEF2FF;
    border-color: {CLAY_ACCENT_HOVER};
}}

/* Checkboxes */
QCheckBox {{
    color: {CLAY_TEXT_PRIMARY};
    font-size: 13px;
    font-weight: 600;
    spacing: 8px;
}}
QCheckBox::indicator {{
    width: 18px;
    height: 18px;
    border: 1px solid #CBD5E1;
    border-bottom: 2px solid #94A3B8;
    border-radius: 5px;
    background-color: {CLAY_SURFACE};
}}
QCheckBox::indicator:hover {{
    border-color: {CLAY_ACCENT_PRIMARY};
}}
QCheckBox::indicator:checked {{
    background-color: {CLAY_ACCENT_PRIMARY};
    border-color: {CLAY_ACCENT_HOVER};
    border-bottom: 2px solid {CLAY_ACCENT_SHADOW};
}}

/* Progress Bars */
QProgressBar {{
    background-color: #E2E8F0;
    border: 1px solid {CLAY_BORDER};
    border-radius: 6px;
    text-align: center;
    color: {CLAY_TEXT_PRIMARY};
    font-size: 11px;
    font-weight: 700;
    min-height: 14px;
}}
QProgressBar::chunk {{
    background-color: {CLAY_ACCENT_PRIMARY};
    border-radius: 5px;
}}

/* Text Inputs & Editors */
QLineEdit, QTextEdit, QPlainTextEdit {{
    background-color: {CLAY_SURFACE};
    color: {CLAY_TEXT_PRIMARY};
    border: 1px solid #CBD5E1;
    border-bottom: 2px solid #94A3B8;
    border-radius: 8px;
    padding: 6px 12px;
    font-size: 12px;
}}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus {{
    border: 2px solid {CLAY_ACCENT_PRIMARY};
    outline: none;
}}

/* Scroll Area & Bars */
QScrollArea {{
    border: none;
    background-color: transparent;
}}
QScrollBar:vertical {{
    border: none;
    background: transparent;
    width: 8px;
    margin: 0;
}}
QScrollBar::handle:vertical {{
    background: #CBD5E1;
    min-height: 24px;
    border-radius: 4px;
}}
QScrollBar::handle:vertical:hover {{
    background: #94A3B8;
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
    background: none;
}}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: none;
}}

QScrollBar:horizontal {{
    border: none;
    background: transparent;
    height: 8px;
    margin: 0;
}}
QScrollBar::handle:horizontal {{
    background: #CBD5E1;
    min-width: 24px;
    border-radius: 4px;
}}
QScrollBar::handle:horizontal:hover {{
    background: #94A3B8;
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0px;
    background: none;
}}
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
    background: none;
}}

/* Status Bar */
QStatusBar {{
    background-color: {CLAY_SURFACE};
    border-top: 2px solid {CLAY_BORDER};
    color: {CLAY_TEXT_SECONDARY};
    font-size: 12px;
    min-height: 28px;
    padding: 0 10px;
}}
QStatusBar QLabel {{
    color: {CLAY_TEXT_SECONDARY};
    font-weight: 600;
}}
"""

# Compatibility aliases
INK_WASH_THEME_QSS = CLAYMORPHISM_THEME_QSS
OBSIDIAN_CHROME_THEME_QSS = CLAYMORPHISM_THEME_QSS
LIGHT_SAAS_THEME_QSS = CLAYMORPHISM_THEME_QSS
DARK_THEME_QSS = CLAYMORPHISM_THEME_QSS


def get_badge_stylesheet(state: str) -> str:
    """Return an accessible Claymorphism pill badge stylesheet for a given status state."""
    state_u = state.upper()
    if state_u in ("OK", "ACTIVE", "CONNECTED", "ENABLED", "COMPLETE", "CALIBRATED", "RECORDING", "RUNNING"):
        return (
            f"background-color: {CLAY_SUCCESS_BG}; color: {CLAY_SUCCESS_TEXT}; "
            f"border: 1px solid {CLAY_SUCCESS_BORDER}; border-bottom: 2px solid #86EFAC; border-radius: 6px; padding: 3px 8px; font-weight: 700; font-size: 11px;"
        )
    elif state_u in ("WARNING", "SEARCHING", "PENDING", "CALIBRATING", "PAUSED"):
        return (
            f"background-color: {CLAY_WARNING_BG}; color: {CLAY_WARNING_TEXT}; "
            f"border: 1px solid {CLAY_WARNING_BORDER}; border-bottom: 2px solid #FCD34D; border-radius: 6px; padding: 3px 8px; font-weight: 700; font-size: 11px;"
        )
    elif state_u in ("ERROR", "STOPPED", "OFFLINE", "EMERGENCY", "FAILED"):
        return (
            f"background-color: {CLAY_DANGER_BG}; color: {CLAY_DANGER_TEXT}; "
            f"border: 1px solid {CLAY_DANGER_BORDER}; border-bottom: 2px solid #FCA5A5; border-radius: 6px; padding: 3px 8px; font-weight: 700; font-size: 11px;"
        )
    else:
        return (
            f"background-color: #F1F5F9; color: {CLAY_TEXT_SECONDARY}; "
            f"border: 1px solid #CBD5E1; border-bottom: 2px solid #94A3B8; border-radius: 6px; padding: 3px 8px; font-weight: 600; font-size: 11px;"
        )
