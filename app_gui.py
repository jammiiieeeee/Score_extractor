import os
import sys
import time
import threading
import subprocess
import shutil
import glob as _glob
from datetime import datetime
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

import cv2
import numpy as np
from PyQt6.QtCore import Qt, QSize, QEvent, QTimer, QSettings, pyqtSignal, QStringListModel, QObject, QThread
from PyQt6.QtGui import (
    QAction, QColor, QFont, QIcon, QImage, QImageReader, QPixmap, QPainterPath,
    QPalette, QRegion,
)
from PyQt6.QtWidgets import QCompleter
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QTabWidget, QLabel, QPushButton, QLineEdit, QFileDialog,
    QMessageBox, QProgressBar, QTextEdit, QGroupBox, QFormLayout,
    QDoubleSpinBox, QSpinBox, QCheckBox, QSlider, QScrollArea,
    QListWidget, QListWidgetItem, QDialog, QComboBox, QStyledItemDelegate,
    QRadioButton, QButtonGroup,
    QFrame, QSizePolicy, QSplitter, QGridLayout, QMenu, QStackedLayout,
)

from gui_bridge import ExtractionSignals
from src.api.gui_api import GuiApi, ScoreInfo
from src.domain.models import PageStatus
from src.domain.boundary_detector import BoundaryDetector
from src.infrastructure.file_service import FileService
from src.infrastructure.download_service import video_selector


# ── Debug logging ──────────────────────────────────────────────────────
DEBUG_GUI = os.environ.get("DEBUG_GUI", "0") == "1"

def dbg(msg: str):
    if DEBUG_GUI:
        print(f"[GUI DEBUG] {msg}", flush=True)


# ── Palette (piano ebony-and-brass) ───────────────────────────────────

BG        = "#161616"
SURFACE   = "#1e1e1e"
SURFACE2  = "#282828"
INK       = "#e8e8e8"
MUTED     = "#888888"
BRASS     = "#d4a843"
BRASS_H   = "#e0b85a"
WOOD      = "#6d4c2a"
GREEN     = "#5aaa5a"
DANGER    = "#cc4444"
BORDER    = "#333333"
BORDER2   = "#444444"

# ── Spacing scale (4px base) ──────────────────────────────────────────

SPACE_XXS = 2
SPACE_XS  = 4
SPACE_SM  = 8
SPACE_MD  = 12
SPACE_LG  = 16
SPACE_XL  = 24

STYLESHEET = f"""
QMainWindow, QWidget {{
    background-color: {BG};
    color: {INK};
    font-family: "Segoe UI", "Noto Sans SC", "Noto Sans JP", "Noto Sans", sans-serif;
    font-size: 13px;
    letter-spacing: 0.3px;
}}
QWidget#roundedWidget {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: 8px;
}}
QTabWidget::pane {{
    background: transparent;
    border: none;
}}
QTabBar {{
    background: transparent;
}}
QTabBar::tab {{
    background: transparent;
    color: {MUTED};
    border: none;
    border-bottom: 2px solid transparent;
    padding: 8px 20px;
    margin-right: 4px;
    font-weight: 600;
    font-size: 14px;
}}
QTabBar::tab:hover {{
    color: {INK};
}}
QTabBar::tab:selected {{
    color: {BRASS};
    border-bottom: 2px solid {BRASS};
}}
QPushButton {{
    background: {BRASS};
    color: {BG};
    border: 2px solid transparent;
    border-radius: 6px;
    padding: 8px 18px;
    font-weight: 700;
    font-size: 13px;
}}
QPushButton:hover {{
    background: {BRASS_H};
}}
QPushButton:pressed {{
    background: #b89230;
}}
QPushButton:disabled {{
    background: {SURFACE2};
    color: {MUTED};
}}
QPushButton.secondary:disabled, QPushButton.danger:disabled {{
    background: transparent;
    color: {MUTED};
    border-color: {BORDER};
}}
QPushButton.secondary {{
    background: transparent;
    color: {INK};
    border: 2px solid {BORDER2};
    padding: 8px 14px;
}}
QPushButton.secondary:hover {{
    background: {SURFACE2};
    border-color: {BRASS};
}}
QPushButton.danger {{
    background: transparent;
    color: {DANGER};
    border: 2px solid {DANGER};
}}
QPushButton.danger:hover {{
    background: {DANGER};
    color: white;
}}
QPushButton:focus {{
    border: 2px solid {BRASS};
}}
QPushButton.secondary:focus {{
    border: 2px solid {BRASS};
}}
QPushButton.danger:focus {{
    border: 2px solid {BRASS};
}}
QPushButton:focus:disabled {{
    border: 2px solid {BORDER};
}}
QLineEdit {{
    background: #0d0d0d;
    border: 1px solid {BORDER};
    border-radius: 6px;
    padding: 7px 12px;
    color: {INK};
    selection-background-color: {BRASS};
    selection-color: {BG};
}}
QLineEdit:focus {{
    border-color: {BRASS};
}}
QLineEdit:disabled {{
    background: {SURFACE2};
    border-color: {BORDER};
    color: {MUTED};
}}
QDoubleSpinBox, QSpinBox {{
    background: #0d0d0d;
    border: 1px solid {BORDER};
    border-radius: 6px;
    padding: 5px 34px 5px 12px;
    color: {INK};
    min-height: 30px;
    font-size: 14px;
    selection-background-color: {BRASS};
    selection-color: {BG};
}}
QDoubleSpinBox:hover, QSpinBox:hover {{
    border-color: {BORDER2};
}}
QDoubleSpinBox:focus, QSpinBox:focus {{
    border-color: {BRASS};
}}
QDoubleSpinBox:disabled, QSpinBox:disabled {{
    background: {SURFACE2};
    color: {MUTED};
}}
QDoubleSpinBox::up-button, QSpinBox::up-button {{
    subcontrol-origin: border;
    subcontrol-position: top right;
    width: 22px;
    border: none;
    background: transparent;
}}
QDoubleSpinBox::up-arrow, QSpinBox::up-arrow {{
    image: url(__SPIN_UP_PLACEHOLDER__);
    width: 10px;
    height: 10px;
}}
QDoubleSpinBox::down-button, QSpinBox::down-button {{
    subcontrol-origin: border;
    subcontrol-position: bottom right;
    width: 22px;
    border: none;
    background: transparent;
}}
QDoubleSpinBox::down-arrow, QSpinBox::down-arrow {{
    image: url(__SPIN_DOWN_PLACEHOLDER__);
    width: 10px;
    height: 10px;
}}
QGroupBox {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: 8px;
    margin-top: 12px;
    padding-top: 20px;
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    left: 14px;
    padding: 0 8px;
    color: {BRASS};
    font-weight: 600;
    letter-spacing: 0.5px;
}}
QCheckBox {{
    spacing: 8px;
    color: {INK};
    background: transparent;
}}
QCheckBox::indicator {{
    width: 18px;
    height: 18px;
    border-radius: 4px;
    border: 1px solid {BORDER2};
    background: #0d0d0d;
}}
QCheckBox::indicator:checked {{
    background: {BRASS};
    border-color: {BRASS};
    image: url(__CHECK_PLACEHOLDER__);
}}
QCheckBox::indicator:hover {{
    border-color: {BRASS};
}}
QSlider::groove:horizontal {{
    background: {SURFACE2};
    height: 4px;
    border-radius: 2px;
}}
QSlider::handle:horizontal {{
    background: {BRASS};
    width: 16px;
    height: 16px;
    margin: -6px 0;
    border-radius: 8px;
}}
QSlider::handle:horizontal:hover {{
    background: {BRASS_H};
}}
QSlider::sub-page:horizontal {{
    background: {BRASS};
    border-radius: 2px;
}}
QProgressBar {{
    background: #0d0d0d;
    border: 1px solid {BORDER};
    border-radius: 6px;
    text-align: center;
    height: 28px;
    font-weight: 600;
    color: {INK};
}}
QProgressBar::chunk {{
    background: {BRASS};
    border-radius: 5px;
}}
QTextEdit {{
    background: #0d0d0d;
    border: 1px solid {BORDER};
    border-radius: 6px;
    color: {INK};
    font-family: "Consolas", "Courier New", monospace;
    font-size: 12px;
    padding: 6px;
}}
QTextEdit:focus {{
    border-color: {BRASS};
}}
QListWidget {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: 8px;
    color: {INK};
}}
QListWidget::item:selected {{
    background: {SURFACE2};
    border: 1px solid {BRASS};
    border-radius: 6px;
}}
QScrollArea {{
    background: transparent;
    border: none;
}}
QLabel {{
    color: {INK};
    background: transparent;
}}
QLabel.muted, QLabel#muted {{
    color: {MUTED};
    font-size: 12px;
    font-weight: 400;
    letter-spacing: 0.4px;
}}
QLabel.param, QLabel#param {{
    color: #9a9a9a;
    font-size: 13px;
    font-weight: 500;
    letter-spacing: 0.3px;
}}
QLabel.title, QLabel#title {{
    font-size: 22px;
    font-weight: 700;
    color: {INK};
    letter-spacing: 0.5px;
}}
QLabel.count, QLabel#count {{
    font-size: 14px;
    font-weight: 600;
    color: {BRASS};
    letter-spacing: 0.4px;
}}
QComboBox {{
    background: #0d0d0d;
    border: 1px solid {BORDER};
    border-radius: 6px;
    padding: 6px 12px;
    color: {INK};
    min-height: 24px;
}}
QComboBox:focus {{
    border-color: {BRASS};
}}
QComboBox:disabled {{
    background: {SURFACE2};
    border-color: {BORDER};
    color: {MUTED};
}}
QComboBox::drop-down {{
    border: none;
    width: 28px;
    subcontrol-position: center right;
}}
QComboBox::down-arrow {{
    image: url(__CHEVRON_PLACEHOLDER__);
    width: 12px;
    height: 12px;
}}
QComboBox QAbstractItemView {{
    background: transparent;
    border: none;
    outline: none;
    padding: 4px;
    selection-background-color: transparent;
    selection-color: {INK};
}}
QComboBox QAbstractItemView::item {{
    padding: 4px 10px;
    min-height: 22px;
    color: {INK};
    border: none;
    border-radius: 6px;
}}
QSplitter::handle {{
    background: {BORDER};
    width: 1px;
}}
QFrame#hline {{
    color: {BORDER};
}}
QFrame.card {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: 8px;
}}
QFrame.card:hover, QFrame.card:focus {{
    border-color: {BRASS};
}}
QScrollBar:vertical {{
    background: {BG};
    width: 8px;
    border: none;
}}
QScrollBar::handle:vertical {{
    background: {SURFACE2};
    border-radius: 4px;
    min-height: 30px;
}}
QScrollBar::handle:vertical:hover {{
    background: {BORDER2};
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0;
}}
QScrollBar:horizontal {{
    background: {BG};
    height: 8px;
    border: none;
}}
QScrollBar::handle:horizontal {{
    background: {SURFACE2};
    border-radius: 4px;
    min-width: 30px;
}}
QScrollBar::handle:horizontal:hover {{
    background: {BORDER2};
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0;
}}
QRadioButton {{
    color: {INK};
    spacing: 8px;
    background: transparent;
}}
QRadioButton::indicator {{
    width: 16px;
    height: 16px;
    border-radius: 8px;
    border: 1px solid {BORDER2};
    background: #0d0d0d;
}}
QRadioButton::indicator:checked {{
    background: {BRASS};
    border-color: {BRASS};
}}
QRadioButton::indicator:hover {{
    border-color: {BRASS};
}}
"""


CHECK_INDICATOR_PATH: str = ""
CHEVRON_PATH: str = ""
SPIN_UP_PATH: str = ""
SPIN_DOWN_PATH: str = ""


def _generate_check_pixmap() -> str:
    from PyQt6.QtGui import QPixmap, QPainter, QColor, QPen
    import tempfile
    path = os.path.join(tempfile.gettempdir(), f"score_extractor_check_{os.getpid()}.png")
    pm = QPixmap(24, 24)
    pm.fill(QColor(Qt.GlobalColor.transparent))
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QPen(QColor("white"), 3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.drawLine(5, 13, 10, 18)
    p.drawLine(10, 18, 18, 6)
    p.end()
    pm.save(path)
    return path.replace("\\", "/")


def _generate_chevron_pixmap() -> str:
    from PyQt6.QtGui import QPixmap, QPainter, QColor, QPen
    import tempfile
    path = os.path.join(tempfile.gettempdir(), f"score_extractor_chevron_{os.getpid()}.png")
    pm = QPixmap(20, 20)
    pm.fill(QColor(Qt.GlobalColor.transparent))
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QPen(QColor(BRASS), 2.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.drawLine(5, 7, 10, 13)
    p.drawLine(10, 13, 15, 7)
    p.end()
    pm.save(path)
    return path.replace("\\", "/")


def _generate_spin_arrow_pixmap(up: bool) -> str:
    from PyQt6.QtGui import QPixmap, QPainter, QColor, QPen
    import tempfile
    name = "up" if up else "down"
    path = os.path.join(tempfile.gettempdir(), f"score_extractor_spin_{name}_{os.getpid()}.png")
    pm = QPixmap(20, 20)
    pm.fill(QColor(Qt.GlobalColor.transparent))
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QPen(QColor(BRASS), 2.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    if up:
        p.drawLine(5, 13, 10, 7)
        p.drawLine(10, 7, 15, 13)
    else:
        p.drawLine(5, 7, 10, 13)
        p.drawLine(10, 13, 15, 7)
    p.end()
    pm.save(path)
    return path.replace("\\", "/")


def _set_widget_class(widget, cls: str):
    widget.setProperty("class", cls)
    widget.style().unpolish(widget)
    widget.style().polish(widget)


def _fit_button_width(button, padding: int = 40):
    metrics = button.fontMetrics()
    text_width = metrics.horizontalAdvance(button.text())
    button.setMinimumWidth(text_width + padding)


def _fit_combo_width(combo, padding: int = 56):
    combo.ensurePolished()
    metrics = combo.fontMetrics()
    widest = max(
        (metrics.horizontalAdvance(combo.itemText(i)) for i in range(combo.count())),
        default=0,
    )
    combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
    combo.setMinimumWidth(widest + padding)


class _ComboItemDelegate(QStyledItemDelegate):
    """Menu row painter: no persistent selection fill, rounded accent hover."""

    def paint(self, painter, option, index):
        from PyQt6.QtGui import QPainter
        from PyQt6.QtWidgets import QStyle, QStyleOptionViewItem

        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        opt.state &= ~QStyle.StateFlag.State_Selected
        opt.state &= ~QStyle.StateFlag.State_HasFocus

        if option.state & QStyle.StateFlag.State_MouseOver:
            painter.save()
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(BRASS))
            painter.drawRoundedRect(opt.rect.adjusted(2, 1, -2, -1), 6, 6)
            opt.palette.setColor(QPalette.ColorRole.Text, QColor(BG))
            painter.restore()

        super().paint(painter, opt, index)


class StyledComboBox(QComboBox):
    """Combo box whose flyout matches the elevated surfaces in DESIGN.md."""

    POPUP_RADIUS = 10

    def showEvent(self, event):
        super().showEvent(event)
        _fit_combo_width(self)

    def showPopup(self):
        super().showPopup()
        container = self.view().parentWidget()
        if container is None:
            return
        view = self.view()
        if not isinstance(view.itemDelegate(), _ComboItemDelegate):
            view.setItemDelegate(_ComboItemDelegate(view))
            view.setMouseTracking(True)
        if not container.property("popup_styled"):
            container.setObjectName("comboPopupContainer")
            container.setStyleSheet(
                "QFrame#comboPopupContainer {{"
                " background: #242424;"
                " border: 1px solid #2f2f2f;"
                " border-radius: {radius}px;"
                "}}"
                "QFrame#comboPopupContainer QAbstractItemView {{"
                " background: transparent;"
                " border: none;"
                " border-radius: 0;"
                " outline: none;"
                "}}"
                "QFrame#comboPopupContainer QAbstractItemView::item {{"
                " border: none;"
                " border-radius: 6px;"
                "}}"
                "QFrame#comboPopupContainer QAbstractItemView::item:selected {{"
                " background: transparent;"
                " color: {ink};"
                "}}"
                "QFrame#comboPopupContainer QAbstractItemView::item:hover {{"
                " background: {brass};"
                " color: {bg};"
                "}}".format(
                    radius=self.POPUP_RADIUS, ink=INK, brass=BRASS, bg=BG
                )
            )
            palette = view.palette()
            palette.setColor(QPalette.ColorRole.Base, QColor("#242424"))
            palette.setColor(QPalette.ColorRole.Highlight, QColor("#242424"))
            palette.setColor(QPalette.ColorRole.HighlightedText, QColor(INK))
            view.setPalette(palette)
            view.viewport().setPalette(palette)
            view.viewport().setAutoFillBackground(False)
            container.setProperty("popup_styled", True)

        row_h = view.sizeHintForRow(0)
        if row_h > 0 and self.count():
            chrome = container.height() - view.viewport().height()
            container.resize(
                container.width(), row_h * self.count() + chrome
            )

        container.raise_()
        pos = self.mapToGlobal(self.rect().bottomLeft())
        screen = self.screen().availableGeometry()
        x = min(max(pos.x(), screen.left()), screen.right() - container.width())
        y = min(pos.y(), screen.bottom() - container.height())
        container.move(max(screen.left(), x), max(screen.top(), y))

        from PyQt6.QtCore import QRectF

        path = QPainterPath()
        path.addRoundedRect(
            QRectF(container.rect()), self.POPUP_RADIUS, self.POPUP_RADIUS
        )
        container.setMask(QRegion(path.toFillPolygon().toPolygon()))


# ── Crop Preview Widget ──────────────────────────────────────────────

class CropPreviewWidget(QWidget):
    crop_ratio_changed = pyqtSignal(float)
    top_offset_px_changed = pyqtSignal(int)

    TOP_OFFSET_LIMIT_PX = 2000

    def __init__(self, parent=None):
        super().__init__(parent)
        self._pixmap: Optional[QPixmap] = None
        self._ratio = 0.35
        self._drag_active = False
        self._drag_target: Optional[str] = None
        self._image_rect = None
        self.setMinimumSize(320, 120)
        self.setMouseTracking(True)
        self._cursor_over_line = False
        self._editable = True

        # Top-offset line (auto-crop band start)
        self._top_visible = False
        self._top_base: Optional[int] = None
        self._top_offset_px = 0
        self._top_offset_label_px = 0
        self._boundary_row: Optional[int] = None
        self._bottom_offset_px = 0
        self._offset_margin_ratio = 0.02

    def set_frame(self, pixmap: QPixmap):
        self._pixmap = pixmap
        self.update()

    def clear_frame(self):
        self._pixmap = None
        self.update()

    def set_ratio(self, ratio: float):
        self._ratio = max(0.05, min(0.95, ratio))
        self.update()

    def set_editable(self, editable: bool):
        """Fixed ratio is the only mode where the user picks the crop line."""
        self._editable = editable
        if not editable:
            if self._drag_target == "ratio":
                self._drag_target = None
            self._drag_active = False
            self._cursor_over_line = False
            self.setCursor(Qt.CursorShape.ArrowCursor)
        self.update()

    def set_top_state(self, top_row: Optional[int], top_offset_px: int,
                      boundary_row: Optional[int], bottom_offset_px: int = 0,
                      margin_ratio: float = 0.02,
                      label_offset_px: Optional[int] = None):
        """Where the score band starts and ends, and the offsets to show.

        ``top_row`` is the detected start (None = row 0).  ``top_offset_px``
        nudges it down, in this preview frame's pixels.
        ``boundary_row``/``bottom_offset_px`` place the crop end reference
        line; ``margin_ratio`` is the always-applied safety margin, so the
        line matches the row the PDF will cut at.  ``label_offset_px`` is the
        stored offset shown in the label (the page is larger than the scan).
        """
        self._top_base = None if top_row is None else int(top_row)
        self._top_offset_px = int(top_offset_px)
        self._top_offset_label_px = (self._top_offset_px if label_offset_px is None
                                     else int(label_offset_px))
        self._boundary_row = None if boundary_row is None else int(boundary_row)
        self._bottom_offset_px = int(bottom_offset_px)
        self._offset_margin_ratio = float(margin_ratio)
        self.update()

    def set_top_visible(self, visible: bool):
        self._top_visible = bool(visible)
        if not visible:
            if self._drag_target == "top":
                self._drag_target = None
                self._drag_active = False
            self.setCursor(Qt.CursorShape.ArrowCursor)
        self.update()

    def top_line_row(self) -> Optional[int]:
        """Source-image row of the top line, or None when it is hidden."""
        if not self._top_visible:
            return None
        return self._top_row_value()

    def get_ratio(self) -> float:
        return self._ratio

    def _top_row_value(self) -> Optional[int]:
        if self._pixmap is None:
            return None
        h = self._pixmap.height()
        base = self._top_base or 0
        row = base + self._top_offset_px
        end = self._crop_end_row()
        upper = h - 1 if end is None else max(0, end - 1)
        return max(0, min(row, upper))

    def _crop_end_row(self) -> Optional[int]:
        if self._pixmap is None or self._boundary_row is None:
            return None
        h = self._pixmap.height()
        margin = int(round(h * self._offset_margin_ratio))
        return max(1, min(self._boundary_row - self._bottom_offset_px - margin, h))

    def _top_offset_from_source_row(self, row: int) -> int:
        if self._pixmap is None:
            return self._top_offset_px
        h = self._pixmap.height()
        end = self._crop_end_row()
        upper = h - 1 if end is None else max(0, end - 1)
        row = max(0, min(int(row), upper))
        offset = row - (self._top_base or 0)
        return max(-self.TOP_OFFSET_LIMIT_PX,
                   min(self.TOP_OFFSET_LIMIT_PX, offset))

    def paintEvent(self, event):
        super().paintEvent(event)
        from PyQt6.QtGui import QPainter, QColor, QPen, QBrush, QFont

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        w = self.width()
        h = self.height()

        if self._pixmap and not self._pixmap.isNull():
            # Scale pixmap to fit
            scaled = self._pixmap.scaled(w, h - 30,
                                          Qt.AspectRatioMode.KeepAspectRatio,
                                          Qt.TransformationMode.SmoothTransformation)
            pw = scaled.width()
            ph = scaled.height()
            ox = (w - pw) // 2
            oy = (h - 30 - ph) // 2
            self._image_rect = (ox, oy, pw, ph)
            painter.drawPixmap(ox, oy, scaled)

            if self._editable:
                # Overlay: transparent red band from top to crop line
                line_y = oy + int(ph * self._ratio)
                overlay = QColor(212, 168, 67, 40)
                painter.fillRect(ox, oy, pw, line_y - oy, overlay)

                # Crop line
                pen = QPen(QColor(212, 168, 67), 2)
                painter.setPen(pen)
                painter.drawLine(ox, line_y, ox + pw, line_y)

                # Grip ridges at center (indicates draggable)
                pen_grip = QPen(QColor(212, 168, 67), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
                painter.setPen(pen_grip)
                cx = ox + pw // 2
                half = 8
                for dy in (-4, 0, 4):
                    painter.drawLine(cx - half, line_y + dy, cx + half, line_y + dy)

                # Label
                painter.setPen(QColor(212, 168, 67))
                font = QFont("Segoe UI")
                font.setPixelSize(14)
                font.setWeight(QFont.Weight.DemiBold)
                font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.4)
                painter.setFont(font)
                label = f"Crop: {int(self._ratio * 100)}%"
                painter.drawText(ox, line_y - 16, label)

            if self._top_visible:
                img_h = self._pixmap.height()
                row = self._top_row_value()
                if row is not None:
                    # Reference: the auto-detected score top.
                    if self._top_base:
                        ref_y = oy + int(ph * self._top_base / img_h)
                        painter.setPen(QPen(QColor(136, 136, 136), 1,
                                            Qt.PenStyle.DashLine))
                        painter.drawLine(ox, ref_y, ox + pw, ref_y)

                    # Reference: where the crop ends.
                    end_row = self._crop_end_row()
                    if end_row is not None:
                        end_y = oy + int(ph * end_row / img_h)
                        painter.setPen(QPen(QColor(136, 136, 136), 1,
                                            Qt.PenStyle.DashLine))
                        painter.drawLine(ox, end_y, ox + pw, end_y)

                    # Control line: the crop start (top + offset).
                    line_y = oy + int(ph * row / img_h)
                    painter.setPen(QPen(QColor(212, 168, 67), 2))
                    painter.drawLine(ox, line_y, ox + pw, line_y)

                    # Grip ridges at center (indicates draggable)
                    pen_grip = QPen(QColor(212, 168, 67), 2,
                                    Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
                    painter.setPen(pen_grip)
                    cx = ox + pw // 2
                    half = 8
                    for dy in (-4, 0, 4):
                        painter.drawLine(cx - half, line_y + dy, cx + half, line_y + dy)

                    # Label
                    painter.setPen(QColor(212, 168, 67))
                    font = QFont("Segoe UI")
                    font.setPixelSize(14)
                    font.setWeight(QFont.Weight.DemiBold)
                    font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.4)
                    painter.setFont(font)
                    label = (f"Top offset: {self._top_offset_label_px:+d} px"
                             if self._top_offset_label_px else "Top offset: 0 px")
                    painter.drawText(ox, max(oy + 14, line_y - 16), label)

                if self._boundary_row is None:
                    painter.setPen(QColor(136, 136, 136))
                    font = QFont("Segoe UI")
                    font.setPixelSize(12)
                    painter.setFont(font)
                    painter.drawText(ox + 8, oy + ph - 10,
                                     "No auto boundary detected on this frame")
        else:
            painter.setPen(QColor(136, 136, 136))
            font = QFont("Segoe UI")
            font.setPixelSize(13)
            font.setWeight(QFont.Weight.Normal)
            painter.setFont(font)
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter,
                             "Open a video to preview the crop overlay")

    def mousePressEvent(self, event):
        if not (self._image_rect and self._pixmap):
            return
        ox, oy, pw, ph = self._image_rect

        top_row = self.top_line_row()
        if top_row is not None:
            line_y = oy + int(ph * top_row / self._pixmap.height())
            if abs(event.position().y() - line_y) < 12:
                self._drag_target = "top"
                self._drag_active = True
                return

        if self._editable:
            line_y = oy + int(ph * self._ratio)
            if abs(event.position().y() - line_y) < 12:
                self._drag_target = "ratio"
                self._drag_active = True

    def mouseMoveEvent(self, event):
        if not self._image_rect or not self._pixmap:
            return
        ox, oy, pw, ph = self._image_rect

        if self._drag_target == "top":
            src_row = int(round((event.position().y() - oy) / max(ph, 1)
                                * self._pixmap.height()))
            offset = self._top_offset_from_source_row(src_row)
            if offset != self._top_offset_px:
                self._top_offset_px = offset
                self.top_offset_px_changed.emit(offset)
                self.update()
            return

        if self._drag_target == "ratio" and self._editable:
            rel_y = event.position().y() - oy
            ratio = max(0.05, min(0.95, rel_y / ph))
            if ratio != self._ratio:
                self._ratio = ratio
                self.crop_ratio_changed.emit(self._ratio)
                self.update()
            return

        near = False
        top_row = self.top_line_row()
        if top_row is not None:
            line_y = oy + int(ph * top_row / self._pixmap.height())
            near = abs(event.position().y() - line_y) < 12
        if self._editable:
            line_y = oy + int(ph * self._ratio)
            near = near or abs(event.position().y() - line_y) < 12

        if near != self._cursor_over_line:
            self._cursor_over_line = near
            self.setCursor(Qt.CursorShape.SizeVerCursor if near
                           else Qt.CursorShape.ArrowCursor)

    def mouseReleaseEvent(self, event):
        self._drag_active = False
        self._drag_target = None


# ── Dual-Handle Seek Bar (start time + end duration in one widget) ────

class DualHandleSeekBar(QWidget):
    seek_changed = pyqtSignal(float)  # emits active handle timestamp

    def __init__(self, parent=None):
        super().__init__(parent)
        self._duration = 0.0
        self._start = 0.0       # fraction 0..1
        self._end = 1.0         # fraction 0..1
        self._start_enabled = True
        self._end_enabled = False
        self._dragging: Optional[str] = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 0, 8, 0)
        layout.setSpacing(0)

        # Groove surface
        self.groove = QWidget()
        self.groove.setMinimumHeight(32)
        self.groove.setMouseTracking(True)
        self.groove.setToolTip(
            "Drag the brass handles to set where extraction begins and ends."
        )
        layout.addWidget(self.groove)

        # Controls row
        ctrl = QHBoxLayout()
        ctrl.setSpacing(4)
        self.start_cb = QCheckBox("Trim start")
        self.start_cb.setChecked(True)
        self.start_cb.setToolTip(
            "Extraction skips the start of the video.\n"
            "The first 2 seconds are skipped by default so the\n"
            "camera settling isn't captured. Uncheck to start\n"
            "from the very beginning."
        )
        self.start_label = QLabel("")
        _set_widget_class(self.start_label, "muted")
        self.start_label.setFixedWidth(88)
        ctrl.addWidget(self.start_cb)
        ctrl.addWidget(self.start_label)

        self.end_cb = QCheckBox("Trim end")
        self.end_cb.setChecked(False)
        self.end_cb.setToolTip(
            "Extraction stops before the end of the video,\n"
            "skipping the closing tail (e.g. the camera being put down)."
        )
        self.end_label = QLabel("")
        _set_widget_class(self.end_label, "muted")
        self.end_label.setFixedWidth(88)
        self.dur_label = QLabel("")
        _set_widget_class(self.dur_label, "muted")
        self.dur_label.setFixedWidth(80)
        ctrl.addStretch()
        ctrl.addWidget(self.end_cb)
        ctrl.addWidget(self.end_label)
        ctrl.addWidget(self.dur_label)
        layout.addLayout(ctrl)

        # Connections
        self.start_cb.toggled.connect(self._on_start_toggled)
        self.end_cb.toggled.connect(self._on_end_toggled)
        self.groove.paintEvent = lambda e: self._paint_groove(e)
        self.groove.mousePressEvent = self._groove_press
        self.groove.mouseMoveEvent = self._groove_move
        self.groove.mouseReleaseEvent = lambda e: self._groove_release(e)

    # ── Public API ──

    def set_duration(self, secs: float):
        self._duration = secs
        self._update_labels()
        self.groove.update()

    def set_start(self, ts: float):
        if self._duration > 0:
            self._start = max(0.0, min(ts / self._duration, self._end))
            self.groove.update()
            self._update_labels()

    def set_end(self, ts: float):
        if self._duration > 0:
            self._end = max(self._start, min(ts / self._duration, 1.0))
            self.groove.update()
            self._update_labels()

    def get_start(self) -> float:
        return -1.0 if not self._start_enabled else self._start * self._duration

    def get_end(self) -> float:
        if not self._end_enabled:
            return self._duration if self._duration > 0 else 0.0
        return self._end * self._duration

    # ── Internals ──

    def _on_start_toggled(self, checked: bool):
        self._start_enabled = checked
        self.groove.update()
        self._update_labels()

    def _on_end_toggled(self, checked: bool):
        self._end_enabled = checked
        self.groove.update()
        self._update_labels()

    @staticmethod
    def _fmt_time(secs: float) -> str:
        """Format seconds as m:ss.t (or h:mm:ss.t for long videos)."""
        tenths = max(0, int(round(secs * 10)))
        total_secs = tenths / 10
        minutes, s = divmod(total_secs, 60)
        minutes = int(minutes)
        if minutes >= 60:
            hours, minutes = divmod(minutes, 60)
            return f"{hours}:{minutes:02d}:{s:04.1f}"
        return f"{minutes}:{s:04.1f}"

    def _update_labels(self):
        if self._duration > 0:
            start_skip = self._start * self._duration if self._start_enabled else 0.0
            end_skip = (1.0 - self._end) * self._duration if self._end_enabled else 0.0
            self.start_label.setText(
                f"Skip {self._fmt_time(start_skip)}" if self._start_enabled else "No skip")
            self.end_label.setText(
                f"Skip {self._fmt_time(end_skip)}" if self._end_enabled else "No skip")
            self.dur_label.setText(f"/ {self._fmt_time(self._duration)}")
        else:
            self.start_label.setText("")
            self.end_label.setText("")
            self.dur_label.setText("")

    def _paint_groove(self, event):
        from PyQt6.QtGui import QPainter, QColor, QPen, QBrush
        painter = QPainter(self.groove)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = self.groove.width()
        h = self.groove.height()
        mid = h // 2
        margin = 16
        track_w = w - margin * 2
        x1 = int(margin + track_w * self._start)
        x2 = int(margin + track_w * self._end)

        # Groove background
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(SURFACE2))
        painter.drawRoundedRect(margin, mid - 3, track_w, 6, 3, 3)

        # Highlighted range when both enabled
        if self._start_enabled and self._end_enabled and x2 > x1:
            painter.setBrush(QColor(BRASS))
            painter.drawRoundedRect(x1, mid - 3, x2 - x1, 6, 3, 3)

        # Start handle (24px diameter for 44pt hit target)
        if self._start_enabled:
            painter.setBrush(QColor(BRASS))
            painter.setPen(QPen(QColor(BG), 2))
            painter.drawEllipse(x1 - 12, mid - 12, 24, 24)

        # End handle (24px diameter)
        if self._end_enabled:
            painter.setBrush(QColor(BRASS))
            painter.setPen(QPen(QColor(BG), 2))
            painter.drawEllipse(x2 - 12, mid - 12, 24, 24)

        painter.end()

    def _groove_press(self, event):
        if self._duration <= 0:
            return
        from PyQt6.QtCore import QPointF
        pos: QPointF = event.position()
        w = self.groove.width()
        margin = 16
        track_w = w - margin * 2
        mx = pos.x()
        my = pos.y()
        mid = self.groove.height() // 2

        def dist_to(x):
            return ((mx - x) ** 2 + (my - mid) ** 2) ** 0.5

        x_start = margin + track_w * self._start
        x_end = margin + track_w * self._end
        d_start = dist_to(x_start) if self._start_enabled else 999
        d_end = dist_to(x_end) if self._end_enabled else 999

        if d_start < 22 and d_start <= d_end:
            self._dragging = 'start'
        elif d_end < 22:
            self._dragging = 'end'
        else:
            self._dragging = None

    def _groove_move(self, event):
        if self._duration <= 0:
            return
        pos = event.position()
        w = self.groove.width()
        margin = 16
        track_w = max(w - margin * 2, 1)
        mx = pos.x()
        my = pos.y()
        mid = self.groove.height() // 2

        if self._dragging:
            frac = max(0.0, min(1.0, (mx - margin) / track_w))
            if self._dragging == 'start':
                self._start = min(frac, self._end)
            else:
                self._end = max(frac, self._start)
            self.groove.update()
            self._update_labels()
            ts = frac * self._duration
            self.seek_changed.emit(ts)
        else:
            # Cursor hover
            x_start = margin + track_w * self._start
            x_end = margin + track_w * self._end
            def dist_to(x):
                return ((mx - x) ** 2 + (my - mid) ** 2) ** 0.5
            near_start = self._start_enabled and dist_to(x_start) < 22
            near_end = self._end_enabled and dist_to(x_end) < 22
            self.groove.setCursor(Qt.CursorShape.SizeHorCursor if (near_start or near_end)
                                  else Qt.CursorShape.ArrowCursor)

    def _groove_release(self, event):
        self._dragging = None
        self.groove.setCursor(Qt.CursorShape.ArrowCursor)


# ── Welcome / Onboarding Widget ─────────────────────────────────────

class WelcomeWidget(QDialog):
    dismissed = pyqtSignal()

    def __init__(self, parent=None):
        QDialog.__init__(self, parent)
        self.setWindowTitle("Welcome \u2014 Score Extractor")
        self.resize(560, 520)
        self.setModal(True)
        self.setStyleSheet(f"QDialog {{ background: {BG}; }}")

        layout = QVBoxLayout(self)
        layout.setSpacing(SPACE_LG)
        layout.setContentsMargins(SPACE_XL, SPACE_XL, SPACE_XL, SPACE_XL)

        title = QLabel("Welcome to Score Extractor")
        _set_widget_class(title, "title")
        layout.addWidget(title)

        accent = QFrame()
        accent.setFrameShape(QFrame.Shape.HLine)
        accent.setFixedHeight(1)
        accent.setFixedWidth(60)
        accent.setStyleSheet(f"background: {BRASS}; border: none;")
        layout.addWidget(accent)

        subtitle = QLabel(
            "Turn your sheet music videos into a clean, printable PDF "
            "\u2014 no screenshots, no manual cropping."
        )
        _set_widget_class(subtitle, "muted")
        subtitle.setWordWrap(True)
        layout.addWidget(subtitle)

        steps = QVBoxLayout()
        steps.setSpacing(SPACE_MD)
        steps.setContentsMargins(0, 0, 0, 0)
        steps.addWidget(self._step_card(
            "1", "Choose your video",
            "Load a local file or paste a YouTube URL. "
            "Film from directly above the music stand with the score filling the frame."
        ))
        steps.addWidget(self._step_card(
            "2", "Name your score",
            "The name appears in the PDF title and helps you find it later. "
            "Start typing to pick up an existing score."
        ))
        steps.addWidget(self._step_card(
            "3", "Extract and review",
            "The tool finds every page turn automatically. "
            "Review the captured pages and your PDF is ready."
        ))
        layout.addLayout(steps)

        layout.addSpacing(SPACE_SM)

        footer = QHBoxLayout()
        self._dont_show = QCheckBox("Do not show on next launch")
        self._dont_show.setStyleSheet("background: transparent;")
        footer.addWidget(self._dont_show)
        footer.addStretch()
        dismiss_btn = QPushButton("Start using Score Extractor")
        dismiss_btn.clicked.connect(self._on_dismiss)
        footer.addWidget(dismiss_btn)
        layout.addLayout(footer)

    def _step_card(self, number: str, heading: str, description: str) -> QWidget:
        card = QWidget()
        card.setStyleSheet(f"""
            background: {SURFACE2};
            border-radius: 8px;
            border: 1px solid {BORDER};
        """)
        hbox = QHBoxLayout(card)
        hbox.setContentsMargins(SPACE_MD, SPACE_MD, SPACE_MD, SPACE_MD)
        hbox.setSpacing(SPACE_MD)

        badge = QLabel(number)
        badge.setFixedSize(32, 32)
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge.setStyleSheet(f"""
            background: {BRASS};
            color: {BG};
            border-radius: 8px;
            font-size: 14px;
            font-weight: 600;
            border: none;
        """)
        hbox.addWidget(badge, 0, Qt.AlignmentFlag.AlignTop)

        text_col = QVBoxLayout()
        text_col.setSpacing(SPACE_XXS)
        head = QLabel(heading)
        head.setStyleSheet(
            f"font-weight: 600; font-size: 14px; color: {INK}; "
            "border: none; background: transparent;"
        )
        text_col.addWidget(head)
        desc = QLabel(description)
        desc.setWordWrap(True)
        desc.setStyleSheet(
            f"color: {MUTED}; font-size: 12px; "
            "font-weight: 400; border: none; background: transparent;"
        )
        text_col.addWidget(desc)
        hbox.addLayout(text_col, 1)

        return card

    def _on_dismiss(self):
        settings = QSettings("ScoreExtractor", "App")
        if self._dont_show.isChecked():
            settings.setValue("onboarding_welcome_seen", True)
        self.dismissed.emit()
        self.accept()


class GettingStartedDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Getting Started \u2014 Score Extractor")
        self.resize(580, 520)

        layout = QVBoxLayout(self)
        layout.setSpacing(SPACE_MD)
        layout.setContentsMargins(SPACE_XL, SPACE_XL, SPACE_XL, SPACE_LG)

        title = QLabel("Getting Started")
        _set_widget_class(title, "title")
        layout.addWidget(title)

        accent = QFrame()
        accent.setFrameShape(QFrame.Shape.HLine)
        accent.setFixedHeight(1)
        accent.setFixedWidth(60)
        accent.setStyleSheet(f"background: {BRASS}; border: none;")
        layout.addWidget(accent)

        sections = [
            ("1. Choose your video",
             "Score Extractor works with local video files (.mp4, .avi, .mkv, "
             ".mov) and YouTube URLs. The video should show a piano score with "
             "pages being turned \u2014 ideally filmed from directly above the "
             "music stand in steady lighting."),
            ("2. Adjust the crop",
             "Drag the brass overlay line on the video preview to select which "
             "portion of the frame contains sheet music. Everything above the "
             "line is considered content; below is ignored."),
            ("3. Set trim points",
             "Drag the brass handles on the seek bar to skip unwanted sections "
             "at the start or end of your video. The first 2\u00a0seconds are "
             "skipped by default so camera-settling frames are not captured."),
            ("4. Extract pages",
             "Click Start Extraction. The tool automatically finds page turns "
             "and captures each page. You will see pages appear in real time "
             "in the log area."),
            ("5. Review and export",
             "After extraction, review the captured pages \u2014 uncheck any "
             "you do not want. When you are satisfied, your PDF is saved "
             "automatically."),
        ]

        for heading, body in sections:
            head = QLabel(heading)
            head.setStyleSheet(
                f"font-weight: 600; color: {BRASS}; font-size: 13px; "
                "border: none; background: transparent;"
            )
            layout.addWidget(head)
            body_label = QLabel(body)
            body_label.setWordWrap(True)
            body_label.setStyleSheet(
                f"color: {MUTED}; font-size: 12px; font-weight: 400; "
                "border: none; background: transparent;"
            )
            layout.addWidget(body_label)
            layout.addSpacing(SPACE_XS)

        tips_head = QLabel("Tips for best results")
        tips_head.setStyleSheet(
            f"font-weight: 600; color: {INK}; font-size: 13px; "
            "margin-top: 8px; border: none; background: transparent;"
        )
        layout.addWidget(tips_head)
        tips = QLabel(
            "\u2022  Film in landscape orientation with the score filling the frame\n"
            "\u2022  Keep the camera steady \u2014 a tripod or phone stand works best\n"
            "\u2022  Ensure even lighting without glare on the pages\n"
            "\u2022  Turn pages cleanly without blocking the camera\n"
            "\u2022  If pages go undetected, lower the sensitivity in Settings"
        )
        tips.setWordWrap(True)
        tips.setStyleSheet(
            f"color: {MUTED}; font-size: 12px; font-weight: 400; "
            "border: none; background: transparent;"
        )
        layout.addWidget(tips)

        layout.addStretch()

        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.accept)
        layout.addWidget(close_btn, alignment=Qt.AlignmentFlag.AlignCenter)


# ── Review Pages (PDF-like viewer) ──────────────────────────────────

A4_WIDTH_PT = 595.28
A4_HEIGHT_PT = 841.89
PDF_MARGIN_PT = 36
PDF_TITLE_GAP_PT = 40
SCREEN_DPI = 96.0
POINTS_PER_INCH = 72.0


class ReviewSheet(QWidget):
    """One white A4 sheet, laid out exactly like a page of the final PDF.

    Page images are stacked at full width and flow onto the next sheet when
    they run out of room. Only the first sheet carries the title.
    """

    def __init__(self, title: str = "", parent=None):
        super().__init__(parent)
        self._title = title
        self._items: list[tuple[int, QPixmap, float, float, float, float]] = []
        self._duplicates: set[int] = set()
        self._scale = 1.0

    def set_items(self, items: list[tuple[int, QPixmap, float, float, float, float]]):
        self._items = items
        self.update()

    def set_duplicates(self, duplicates: set[int]):
        self._duplicates = duplicates
        self.update()

    def set_scale(self, px_per_pt: float):
        self._scale = px_per_pt
        self.update()

    def page_at(self, point) -> Optional[int]:
        """The page under a point in this sheet, or None."""
        for index, _pixmap, x, y, width, height in self._items:
            if (x * self._scale <= point.x() <= (x + width) * self._scale and
                    y * self._scale <= point.y() <= (y + height) * self._scale):
                return index
        return None

    def paintEvent(self, _event):
        from PyQt6.QtCore import QRectF
        from PyQt6.QtGui import QPainter, QColor, QFont, QFontMetricsF

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.fillRect(self.rect(), QColor("#ffffff"))

        scale = self._scale

        if self._title:
            font = QFont("Segoe UI")
            font.setPixelSize(max(8, round(18 * scale)))
            font.setBold(True)
            metrics = QFontMetricsF(font)
            painter.setFont(font)
            painter.setPen(QColor("#111111"))
            painter.drawText(
                QRectF(PDF_MARGIN_PT * scale,
                       PDF_MARGIN_PT * scale - metrics.ascent(),
                       (A4_WIDTH_PT - 2 * PDF_MARGIN_PT) * scale,
                       metrics.height()),
                int(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop),
                self._title,
            )

        for index, pixmap, x, y, width, height in self._items:
            if index in self._duplicates:
                painter.setOpacity(0.3)
            painter.drawPixmap(
                QRectF(x * scale, y * scale, width * scale, height * scale),
                pixmap,
                QRectF(pixmap.rect()),
            )
            painter.setOpacity(1.0)
        painter.end()


class PdfReviewView(QWidget):
    """Scrolling stack of A4 sheets, packed exactly like the final PDF."""

    page_clicked = pyqtSignal(int, bool)
    page_right_clicked = pyqtSignal(int)
    GUTTER_PT = 30
    GAP_PT = 16

    def __init__(self, parent=None):
        super().__init__(parent)
        self._sheets: list[ReviewSheet] = []
        self._labels: list[QLabel] = []
        self._label_items: list[tuple[int, float, QLabel]] = []
        self._px_per_pt = SCREEN_DPI / POINTS_PER_INCH
        self._duplicates: set[int] = set()
        self._hover_index: Optional[int] = None
        self.setMouseTracking(True)

    @staticmethod
    def _layout_sheets(pages: list[tuple[int, QPixmap, int]], title: str):
        """Pack pages onto A4 sheets the way PdfService does."""
        usable_w = A4_WIDTH_PT - 2 * PDF_MARGIN_PT
        sheets: list[dict] = []
        current = {"title": title, "items": []}
        cursor = PDF_MARGIN_PT + (PDF_TITLE_GAP_PT if title else 0)

        for index, pixmap, attempt in pages:
            draw_w = usable_w
            draw_h = draw_w * pixmap.height() / pixmap.width()
            if cursor + draw_h > A4_HEIGHT_PT - PDF_MARGIN_PT:
                sheets.append(current)
                current = {"title": "", "items": []}
                cursor = PDF_MARGIN_PT
            current["items"].append(
                (index, attempt, pixmap, PDF_MARGIN_PT, cursor, draw_w, draw_h))
            cursor += draw_h

        sheets.append(current)
        return sheets

    def set_content(self, pages: list[tuple[int, QPixmap, int]], title: str):
        for child in list(self.children()):
            if isinstance(child, QWidget):
                child.setParent(None)
                child.deleteLater()
        self._sheets = []
        self._labels = []
        self._label_items = []
        self._hover_index = None

        for sheet_index, layout in enumerate(self._layout_sheets(pages, title)):
            sheet = ReviewSheet(layout["title"], self)
            sheet.setObjectName("reviewSheet")
            sheet.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            sheet.set_items([
                (index, pixmap, x, y, width, height)
                for index, _attempt, pixmap, x, y, width, height in layout["items"]
            ])
            sheet.set_duplicates(self._duplicates)
            self._sheets.append(sheet)

            for _index, attempt, _pixmap, _x, y, _w, _h in layout["items"]:
                label = QLabel(str(attempt), self)
                _set_widget_class(label, "muted")
                label.setAlignment(
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop)
                self._labels.append(label)
                self._label_items.append((sheet_index, y, label))

        self.apply_scale(self._px_per_pt)

    def set_duplicates(self, duplicates: set[int]):
        self._duplicates = set(duplicates)
        for sheet in self._sheets:
            sheet.set_duplicates(self._duplicates)

    def page_at(self, point) -> Optional[int]:
        """The page under a point in the view, or None."""
        for sheet in self._sheets:
            if sheet.geometry().contains(point):
                index = sheet.page_at(point - sheet.pos())
                if index is not None:
                    return index
        return None

    def hovered_page(self) -> Optional[int]:
        return self._hover_index

    def mouseMoveEvent(self, event):
        self._hover_index = self.page_at(event.position().toPoint())
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event):
        index = self.page_at(event.position().toPoint())
        if event.button() == Qt.MouseButton.LeftButton and index is not None:
            shift = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
            self.page_clicked.emit(index, shift)
            return
        if event.button() == Qt.MouseButton.RightButton and index is not None:
            self.page_right_clicked.emit(index)
            return
        super().mousePressEvent(event)

    def apply_scale(self, px_per_pt: float):
        self._px_per_pt = px_per_pt
        sheet_w = max(1, round(A4_WIDTH_PT * px_per_pt))
        sheet_h = max(1, round(A4_HEIGHT_PT * px_per_pt))
        gutter = max(20, round(self.GUTTER_PT * px_per_pt))
        gap = max(8, round(self.GAP_PT * px_per_pt))
        pad = SPACE_LG

        for index, sheet in enumerate(self._sheets):
            y = pad + index * (sheet_h + gap)
            sheet.set_scale(px_per_pt)
            sheet.setFixedSize(sheet_w, sheet_h)
            sheet.move(pad + gutter, y)
            sheet.show()

        for sheet_index, item_y, label in self._label_items:
            sheet_y = pad + sheet_index * (sheet_h + gap)
            label.setGeometry(
                pad, sheet_y + round(item_y * px_per_pt) + SPACE_XS,
                gutter - SPACE_SM, 20)
            label.show()

        count = len(self._sheets)
        height = pad * 2 + max(0, count * (sheet_h + gap) - gap)
        self.setFixedSize(pad * 2 + gutter + sheet_w, height)

    def paintEvent(self, _event):
        from PyQt6.QtGui import QPainter, QColor
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(BG))
        painter.end()


class ReviewScrollArea(QScrollArea):
    """A scroll area whose Ctrl+wheel zooms instead of scrolling."""

    zoom_requested = pyqtSignal(float)

    def wheelEvent(self, event):
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            steps = event.angleDelta().y() / 120.0
            if steps:
                self.zoom_requested.emit(1.15 ** steps)
                event.accept()
                return
        super().wheelEvent(event)


class TrashDialog(QDialog):
    """Excluded pages, shown as thumbnails in fixed capture order."""

    def __init__(self, api: GuiApi, excluded: set[int], on_restore, parent=None):
        super().__init__(parent)
        self._api = api
        self._excluded = excluded
        self._on_restore = on_restore

        self.resize(720, 480)
        root = QVBoxLayout(self)
        root.setContentsMargins(SPACE_LG, SPACE_LG, SPACE_LG, SPACE_LG)

        self._list = QListWidget()
        self._list.setViewMode(QListWidget.ViewMode.IconMode)
        self._list.setResizeMode(QListWidget.ResizeMode.Adjust)
        self._list.setIconSize(QSize(150, 110))
        self._list.setSpacing(SPACE_SM)
        self._list.itemDoubleClicked.connect(lambda _item: self._restore())
        root.addWidget(self._list, 1)

        self._empty = QLabel("No pages in the Trash.")
        _set_widget_class(self._empty, "muted")
        self._empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        root.addWidget(self._empty, 1)

        footer = QHBoxLayout()
        footer.addStretch()
        self._restore_btn = QPushButton("Restore")
        self._restore_btn.clicked.connect(self._restore)
        footer.addWidget(self._restore_btn)
        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.accept)
        footer.addWidget(close_btn)
        root.addLayout(footer)

        self._fill()

    def _update_title(self):
        count = len(self._excluded)
        noun = "page" if count == 1 else "pages"
        self.setWindowTitle(f"Trash \u2014 {count} {noun}")

    def _fill(self):
        self._update_title()
        self._list.clear()
        has_pages = bool(self._excluded)
        self._list.setVisible(has_pages)
        self._empty.setVisible(not has_pages)
        self._restore_btn.setEnabled(has_pages)
        for index in sorted(self._excluded):
            png = self._api.get_page_thumbnail(index) or self._api.get_page_cropped(index)
            pixmap = QPixmap()
            if not png or not pixmap.loadFromData(png):
                pixmap = QPixmap(150, 110)
                pixmap.fill(Qt.GlobalColor.white)
            attempt = index + 1
            try:
                attempt = self._api.get_page(index).attempt_number or attempt
            except Exception:
                pass
            item = QListWidgetItem(QIcon(pixmap), str(attempt))
            item.setData(Qt.ItemDataRole.UserRole, index)
            self._list.addItem(item)

    def _restore(self):
        item = self._list.currentItem()
        if item is None:
            return
        index = item.data(Qt.ItemDataRole.UserRole)
        self._on_restore(index)
        self._excluded.discard(index)
        self._fill()


class ReviewPagesDialog(QDialog):
    """Review captured pages as they will print.

    Pages are shown as A4 sheets with the PDF's margins and title, one sheet
    per captured page, with the fixed capture-order number outside each
    sheet. Fit-width is the default; Ctrl+wheel zooms and 100% is actual size.
    """

    def __init__(self, api: GuiApi, title: str = "", parent=None):
        super().__init__(parent)
        self._api = api
        self._count = api.get_page_count()
        self._title = title or ""
        self._fit_width = True
        self._px_per_pt = SCREEN_DPI / POINTS_PER_INCH
        self._duplicates = self._duplicate_pages()
        self._excluded = self._excluded_pages()
        self._pixmaps: dict[int, QPixmap] = {}
        self._anchor: Optional[int] = None
        self.changed = False

        self.setWindowTitle(f"Review Pages \u2014 {self._count} captured")
        self.resize(1100, 800)
        self.setStyleSheet(
            STYLESHEET.replace("__CHECK_PLACEHOLDER__", CHECK_INDICATOR_PATH)
            .replace("__CHEVRON_PLACEHOLDER__", CHEVRON_PATH)
            .replace("__SPIN_UP_PLACEHOLDER__", SPIN_UP_PATH)
            .replace("__SPIN_DOWN_PLACEHOLDER__", SPIN_DOWN_PATH)
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(SPACE_LG, SPACE_LG, SPACE_LG, SPACE_LG)
        root.setSpacing(SPACE_MD)

        header = QHBoxLayout()
        title_label = QLabel("Review before saving")
        _set_widget_class(title_label, "title")
        header.addWidget(title_label)
        header.addStretch()
        count_label = QLabel(f"{self._count} pages")
        _set_widget_class(count_label, "muted")
        header.addWidget(count_label)
        self._dup_label = QLabel("")
        _set_widget_class(self._dup_label, "muted")
        header.addWidget(self._dup_label)
        self._trash_label = QLabel("")
        _set_widget_class(self._trash_label, "muted")
        header.addWidget(self._trash_label)
        self._trash_btn = QPushButton("Open Trash")
        _set_widget_class(self._trash_btn, "secondary")
        self._trash_btn.clicked.connect(self._on_trash)
        header.addWidget(self._trash_btn)
        self._zoom_label = QLabel("")
        _set_widget_class(self._zoom_label, "muted")
        header.addWidget(self._zoom_label)
        self._zoom_100 = QPushButton("100%")
        _set_widget_class(self._zoom_100, "secondary")
        self._zoom_100.clicked.connect(lambda: self.set_zoom_percent(100))
        header.addWidget(self._zoom_100)
        root.addLayout(header)

        hint = QLabel(
            "Pages print in this order. Click a page or press D to mark it as "
            "a duplicate; click it again to include it. Duplicates stay out of "
            "the PDF. Shift+click marks every page between the two clicks. "
            "Right-click a page or press E to move it to the Trash, where you "
            "can restore it. Ctrl+wheel zooms, and 100% shows actual size.")
        _set_widget_class(hint, "muted")
        hint.setWordWrap(True)
        root.addWidget(hint)

        self._view = PdfReviewView()
        self._view.page_clicked.connect(self._on_page_clicked)
        self._view.page_right_clicked.connect(self._on_exclude)
        self._scroll = ReviewScrollArea()
        self._scroll.setWidget(self._view)
        self._scroll.setWidgetResizable(False)
        self._scroll.setAlignment(
            Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)
        self._scroll.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._scroll.zoom_requested.connect(self._on_wheel_zoom)
        root.addWidget(self._scroll, 1)

        footer = QHBoxLayout()
        footer.addStretch()
        done_btn = QPushButton("Done")
        done_btn.clicked.connect(self.accept)
        footer.addWidget(done_btn)
        root.addLayout(footer)

        self._build_pages()
        self._update_zoom_label()
        self._update_counts()
        self._scroll.setFocus()

    def _duplicate_pages(self) -> set[int]:
        duplicates = set()
        for index in range(self._count):
            try:
                if self._api.get_page(index).status is PageStatus.DUPLICATE:
                    duplicates.add(index)
            except Exception:
                pass
        return duplicates

    def _excluded_pages(self) -> set[int]:
        excluded = set()
        for index in range(self._count):
            try:
                if self._api.get_page(index).status is PageStatus.EXCLUDED:
                    excluded.add(index)
            except Exception:
                pass
        return excluded

    def _on_page_clicked(self, index: int, shift: bool):
        if shift and self._anchor is not None:
            self._mark_range(self._anchor, index)
        else:
            self._toggle_duplicate(index)
        self._anchor = index

    def _toggle_duplicate(self, index: int):
        if index in self._duplicates:
            self._api.set_page_status(index, PageStatus.KEEP)
            self._duplicates.discard(index)
        else:
            self._api.set_page_status(index, PageStatus.DUPLICATE)
            self._duplicates.add(index)
        self.changed = True
        self._refresh_duplicates()

    def _mark_range(self, start: int, end: int):
        changed = False
        for index in range(min(start, end), max(start, end) + 1):
            if index in self._excluded:
                continue
            self._api.set_page_status(index, PageStatus.DUPLICATE)
            self._duplicates.add(index)
            changed = True
        if changed:
            self.changed = True
        self._refresh_duplicates()

    def _on_exclude(self, index: int):
        self._api.set_page_status(index, PageStatus.EXCLUDED)
        self._duplicates.discard(index)
        self._excluded.add(index)
        self.changed = True
        self._anchor = None
        self._build_pages()
        self._refresh_duplicates()

    def _restore_page(self, index: int):
        self._api.set_page_status(index, PageStatus.KEEP)
        self._excluded.discard(index)
        self.changed = True
        self._build_pages()
        self._refresh_duplicates()

    def _on_trash(self):
        TrashDialog(self._api, self._excluded, self._restore_page, self).exec()
        self._build_pages()
        self._refresh_duplicates()

    def _refresh_duplicates(self):
        self._view.set_duplicates(self._duplicates)
        self._update_counts()

    def _update_counts(self):
        count = len(self._duplicates)
        self._dup_label.setText(
            f"{count} duplicate" if count == 1 else f"{count} duplicates")
        self._trash_label.setText(f"{len(self._excluded)} in trash")

    def _build_pages(self):
        pages: list[tuple[int, QPixmap, int]] = []
        for index in range(self._count):
            if index in self._excluded:
                continue
            pixmap = self._pixmaps.get(index)
            if pixmap is None:
                png = self._api.get_page_cropped(index)
                pixmap = QPixmap()
                if not png or not pixmap.loadFromData(png):
                    pixmap = QPixmap(800, 500)
                    pixmap.fill(Qt.GlobalColor.white)
                self._pixmaps[index] = pixmap
            attempt = index + 1
            try:
                attempt = self._api.get_page(index).attempt_number or attempt
            except Exception:
                pass
            pages.append((index, pixmap, attempt))
        self._view.set_content(pages, self._title)

    def _available_width(self) -> int:
        width = self._scroll.viewport().width()
        if width <= 0:
            width = self.width() - 2 * SPACE_LG
        return width

    def _fit_scale(self) -> float:
        usable = self._available_width() - 2 * SPACE_LG
        return max(0.1, usable / (A4_WIDTH_PT + PdfReviewView.GUTTER_PT))

    def _apply_fit(self):
        self._fit_width = True
        self._px_per_pt = self._fit_scale()
        self._view.apply_scale(self._px_per_pt)
        self._update_zoom_label()

    def set_zoom_percent(self, percent: int):
        self._fit_width = False
        self._px_per_pt = max(0.1, (percent / 100.0) * SCREEN_DPI / POINTS_PER_INCH)
        self._view.apply_scale(self._px_per_pt)
        self._update_zoom_label()

    def zoom_percent(self) -> int:
        return round(self._px_per_pt / (SCREEN_DPI / POINTS_PER_INCH) * 100)

    def is_fit_width(self) -> bool:
        return self._fit_width

    def _zoom_by(self, factor: float):
        self._fit_width = False
        self._px_per_pt = min(5.0, max(0.1, self._px_per_pt * factor))
        self._view.apply_scale(self._px_per_pt)
        self._update_zoom_label()

    def _on_wheel_zoom(self, factor: float):
        self._zoom_by(factor)

    def _update_zoom_label(self):
        self._zoom_label.setText("Fit width" if self._fit_width else f"{self.zoom_percent()}%")

    def showEvent(self, event):
        super().showEvent(event)
        if self._fit_width:
            self._apply_fit()
        self._scroll.verticalScrollBar().setValue(0)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._fit_width:
            self._apply_fit()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.reject()
        elif event.key() == Qt.Key.Key_D:
            index = self._view.hovered_page()
            if index is not None:
                self._toggle_duplicate(index)
                self._anchor = index
                event.accept()
                return
            super().keyPressEvent(event)
        elif event.key() == Qt.Key.Key_E:
            index = self._view.hovered_page()
            if index is not None:
                self._on_exclude(index)
                event.accept()
                return
            super().keyPressEvent(event)
        elif event.key() == Qt.Key.Key_0 and event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.set_zoom_percent(100)
        else:
            super().keyPressEvent(event)


# ── Library Tab ──────────────────────────────────────────────────────

class ProjectCard(QFrame):
    """One saved project, shown as a page preview with its details."""

    open_requested = pyqtSignal(str)
    delete_requested = pyqtSignal(object)

    CARD_WIDTH = 216
    THUMB_WIDTH = 200
    THUMB_HEIGHT = 232

    def __init__(self, info: ScoreInfo, thumbnail: Optional[QPixmap] = None,
                 parent=None):
        super().__init__(parent)
        self.info = info
        _set_widget_class(self, "card")
        self.setMinimumWidth(self.CARD_WIDTH)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName(info.score_name)
        self.setToolTip(info.path)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._show_menu)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(SPACE_SM, SPACE_SM, SPACE_SM, SPACE_MD)
        layout.setSpacing(SPACE_XS + 2)

        self._thumb = QLabel("No preview")
        self._thumb.setFixedHeight(self.THUMB_HEIGHT)
        self._thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._thumb.setStyleSheet(
            f"background: #0d0d0d; border-radius: 6px; color: {MUTED};")
        layout.addWidget(self._thumb)

        title = QLabel()
        self._title = title
        title.setText(self._elided(info.score_name))
        title.setToolTip(info.score_name)
        title.setStyleSheet(f"color: {INK}; font-weight: 600;")
        layout.addWidget(title)

        pages = f"{info.page_count} page{'s' if info.page_count != 1 else ''}"
        if info.pdf_path:
            pages += " \u00b7 PDF"
        layout.addWidget(self._muted(pages))
        if info.modified:
            layout.addWidget(self._muted(self._date(info.modified)))

        if thumbnail is not None:
            self._thumb.setPixmap(thumbnail)
            self._thumb.setText("")
        else:
            self._load_thumbnail()

    @staticmethod
    def _muted(text: str) -> QLabel:
        label = QLabel(text)
        _set_widget_class(label, "muted")
        return label

    def _elided(self, text: str) -> str:
        return self._title.fontMetrics().elidedText(
            text, Qt.TextElideMode.ElideRight,
            max(1, self.width() - 2 * SPACE_SM))

    def showEvent(self, event):
        super().showEvent(event)
        # The stylesheet font is only resolved once the card is shown.
        self._title.setText(self._elided(self.info.score_name))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._title.setText(self._elided(self.info.score_name))

    @staticmethod
    def _date(timestamp: float) -> str:
        try:
            dt = datetime.fromtimestamp(timestamp)
        except (OSError, OverflowError, ValueError):
            return ""
        return f"{dt:%b} {dt.day}, {dt.year}"

    @staticmethod
    def thumbnail_pixmap(path: str) -> Optional[QPixmap]:
        """A page preview, decoded at the card's size."""
        if not path:
            return None
        reader = QImageReader(path)
        reader.setAutoTransform(True)
        size = reader.size()
        if size.isValid() and not size.isEmpty():
            reader.setScaledSize(size.scaled(
                ProjectCard.THUMB_WIDTH, ProjectCard.THUMB_HEIGHT,
                Qt.AspectRatioMode.KeepAspectRatio))
        image = reader.read()
        if image.isNull():
            return None
        return QPixmap.fromImage(image)

    def _load_thumbnail(self):
        pixmap = self.thumbnail_pixmap(self.info.thumbnail)
        if pixmap is None:
            return
        self._thumb.setPixmap(pixmap)
        self._thumb.setText("")

    def _show_menu(self, pos):
        menu = QMenu(self)
        open_action = menu.addAction("Open project")
        open_action.triggered.connect(
            lambda: self.open_requested.emit(self.info.path))
        if self.info.pdf_path:
            pdf_action = menu.addAction("Open PDF")
            pdf_action.triggered.connect(
                lambda: self._open_path(self.info.pdf_path))
        folder_action = menu.addAction("Show in folder")
        folder_action.triggered.connect(
            lambda: self._open_path(self.info.path))
        menu.addSeparator()
        delete_action = menu.addAction("Delete project\u2026")
        delete_action.triggered.connect(
            lambda: self.delete_requested.emit(self.info))
        menu.exec(self.mapToGlobal(pos))

    @staticmethod
    def _open_path(path: str):
        try:
            os.startfile(path)
        except OSError:
            pass

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.open_requested.emit(self.info.path)
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter,
                           Qt.Key.Key_Space):
            self.open_requested.emit(self.info.path)
            event.accept()
            return
        super().keyPressEvent(event)


class LibraryTab(QWidget):
    """A browsable catalog of the saved projects."""

    open_requested = pyqtSignal(str)
    project_deleted = pyqtSignal(str)

    def __init__(self, api: GuiApi, parent_dir_getter, parent=None):
        super().__init__(parent)
        self._api = api
        self._parent_dir_getter = parent_dir_getter
        self._scores: list[ScoreInfo] = []
        self._cards: list[ProjectCard] = []
        self._thumbs: dict[tuple, QPixmap] = {}
        self._columns = 0

        root = QVBoxLayout(self)
        root.setContentsMargins(SPACE_MD, SPACE_MD, SPACE_MD, SPACE_MD)
        root.setSpacing(SPACE_MD)

        header = QHBoxLayout()
        header.setSpacing(SPACE_SM)
        title = QLabel("Library")
        _set_widget_class(title, "title")
        header.addWidget(title)
        self._count_label = QLabel("")
        _set_widget_class(self._count_label, "muted")
        header.addWidget(self._count_label)
        header.addStretch()

        self._filter_edit = QLineEdit()
        self._filter_edit.setPlaceholderText("Filter projects")
        self._filter_edit.setAccessibleName("Filter projects")
        self._filter_edit.setClearButtonEnabled(True)
        self._filter_edit.setFixedWidth(200)
        self._filter_edit.textChanged.connect(self._rebuild)
        header.addWidget(self._filter_edit)

        self._sort_combo = StyledComboBox()
        self._sort_combo.addItems(["Newest first", "Name", "Most pages"])
        self._sort_combo.setAccessibleName("Sort projects")
        _fit_combo_width(self._sort_combo)
        self._sort_combo.currentIndexChanged.connect(self._rebuild)
        header.addWidget(self._sort_combo)

        refresh_btn = QPushButton("Refresh")
        _set_widget_class(refresh_btn, "secondary")
        refresh_btn.clicked.connect(self.refresh)
        header.addWidget(refresh_btn)
        root.addLayout(header)

        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._content = QWidget()
        self._grid = QGridLayout(self._content)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setSpacing(SPACE_MD)
        self._grid.setAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self._scroll.setWidget(self._content)
        # The grid reflows on viewport width, which can settle after the tab
        # itself has already been resized.
        self._scroll.viewport().installEventFilter(self)

        empty = QWidget()
        empty_layout = QVBoxLayout(empty)
        empty_layout.setContentsMargins(SPACE_XL, SPACE_XL, SPACE_XL, SPACE_XL)
        empty_layout.setSpacing(SPACE_SM)
        empty_layout.addStretch()
        self._empty_title = QLabel("No saved projects yet")
        self._empty_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_title.setStyleSheet(
            f"color: {INK}; font-size: 14px; font-weight: 600;")
        empty_layout.addWidget(self._empty_title)
        self._empty_hint = QLabel(
            "Extract a score and it will appear here.")
        self._empty_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        _set_widget_class(self._empty_hint, "muted")
        empty_layout.addWidget(self._empty_hint)
        empty_layout.addStretch()

        self._stack = QStackedLayout()
        self._stack.addWidget(self._scroll)
        self._stack.addWidget(empty)
        self._empty_page = empty
        root.addLayout(self._stack, 1)

        self.refresh()

    # ── Data ──

    def refresh(self):
        try:
            scores = self._api.list_saved_scores(self._parent_dir_getter())
        except Exception:
            scores = []
        self._scores = list(scores)
        keys = {(s.thumbnail, s.modified) for s in self._scores}
        self._thumbs = {k: v for k, v in self._thumbs.items() if k in keys}
        self._rebuild()

    def _visible_scores(self) -> list[ScoreInfo]:
        text = self._filter_edit.text().strip().casefold()
        scores = [s for s in self._scores
                  if not text or text in s.score_name.casefold()]
        mode = self._sort_combo.currentIndex()
        if mode == 1:
            scores.sort(key=lambda s: s.score_name.casefold())
        elif mode == 2:
            scores.sort(key=lambda s: (-s.page_count, s.score_name.casefold()))
        else:
            scores.sort(key=lambda s: (-s.modified, s.score_name.casefold()))
        return scores

    def _rebuild(self):
        scroll_value = self._scroll.verticalScrollBar().value()
        for card in self._cards:
            card.hide()
            card.deleteLater()
        self._cards = []
        scores = self._visible_scores()
        for score in scores:
            key = (score.thumbnail, score.modified)
            pixmap = self._thumbs.get(key)
            if pixmap is None and score.thumbnail:
                pixmap = ProjectCard.thumbnail_pixmap(score.thumbnail)
                if pixmap is not None:
                    self._thumbs[key] = pixmap
            card = ProjectCard(score, pixmap)
            card.open_requested.connect(self.open_requested)
            card.delete_requested.connect(self._confirm_delete)
            self._cards.append(card)

        self._count_label.setText(
            f"{len(scores)} project{'s' if len(scores) != 1 else ''}")
        if self._scores and not scores:
            self._empty_title.setText("No projects match your filter")
            self._empty_hint.setText("Clear the filter to see every project.")
        else:
            self._empty_title.setText("No saved projects yet")
            self._empty_hint.setText(
                "Extract a score and it will appear here.")
        self._stack.setCurrentWidget(
            self._scroll if self._cards else self._empty_page)
        self._layout_cards()
        self._scroll.verticalScrollBar().setValue(scroll_value)

    # ── Layout ──

    def _columns_for_width(self) -> int:
        width = self._scroll.viewport().width()
        step = ProjectCard.CARD_WIDTH + SPACE_MD
        return max(1, (width + SPACE_MD) // step)

    def _layout_cards(self):
        while self._grid.count():
            self._grid.takeAt(0)
        columns = self._columns_for_width()
        width = max(self._scroll.viewport().width(),
                    ProjectCard.CARD_WIDTH)
        base, extra = divmod(width - (columns - 1) * SPACE_MD, columns)
        widths = [base + (1 if i < extra else 0) for i in range(columns)]
        row = col = 0
        for card in self._cards:
            card.setFixedWidth(widths[col])
            self._grid.addWidget(card, row, col)
            col += 1
            if col >= columns:
                col = 0
                row += 1
        self._columns = columns

    def eventFilter(self, obj, event):
        if obj is self._scroll.viewport() and event.type() == QEvent.Type.Resize:
            self._layout_cards()
        return super().eventFilter(obj, event)

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()

    # ── Actions ──

    def _confirm_delete(self, info: ScoreInfo):
        answer = QMessageBox.question(
            self, "Delete project",
            f"Delete \u201c{info.score_name}\u201d and all of its saved "
            "pages?\n\nThis cannot be undone.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self._api.delete_saved_score(info.path)
        except OSError as exc:
            QMessageBox.warning(
                self, "Delete failed",
                f"Could not delete \u201c{info.score_name}\u201d:\n{exc}")
            return
        self.project_deleted.emit(info.path)
        self.refresh()


# ── Config Tab ───────────────────────────────────────────────────────

class ConfigTab(QWidget):
    projects_folder_changed = pyqtSignal(str)

    def __init__(self, api: GuiApi, parent=None):
        super().__init__(parent)
        self._api = api
        self._updating = False
        self._detecting = False
        self._param_labels: list[QLabel] = []

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        inner = QWidget()
        layout = QVBoxLayout(inner)
        layout.setSpacing(SPACE_MD)

        title = QLabel("Settings")
        _set_widget_class(title, "title")
        layout.addWidget(title)

        accent = QFrame()
        accent.setFrameShape(QFrame.Shape.HLine)
        accent.setFixedHeight(1)
        accent.setFixedWidth(60)
        accent.setStyleSheet(f"background: {BRASS}; border: none;")
        layout.addWidget(accent)

        layout.addSpacing(SPACE_SM)

        desc = QLabel(
            "Adjust extraction behavior, projects folder, and Telegram "
            "sharing. These apply to the next extraction.")
        _set_widget_class(desc, "muted")
        layout.addWidget(desc)

        layout.addSpacing(SPACE_SM)

        # ── Basic / Advanced toggle ──
        self._settings = QSettings("ScoreExtractor", "App")
        self._config_mode = self._settings.value("config_mode", "basic")
        mode_row = QHBoxLayout()
        mode_row.setSpacing(SPACE_SM)
        self._basic_toggle = QPushButton("Basic")
        self._basic_toggle.setCheckable(True)
        self._basic_toggle.setFlat(True)
        self._advanced_toggle = QPushButton("Advanced")
        self._advanced_toggle.setCheckable(True)
        self._advanced_toggle.setFlat(True)
        self._basic_toggle.clicked.connect(lambda: self._set_mode("basic"))
        self._advanced_toggle.clicked.connect(lambda: self._set_mode("advanced"))
        mode_row.addWidget(self._basic_toggle)
        mode_row.addWidget(self._advanced_toggle)
        mode_row.addStretch()
        self._basic_toggle.setChecked(self._config_mode == "basic")
        self._advanced_toggle.setChecked(self._config_mode == "advanced")
        self._basic_toggle.setStyleSheet(
            self._toggle_style(True, self._config_mode == "basic")
        )
        self._advanced_toggle.setStyleSheet(
            self._toggle_style(False, self._config_mode == "advanced")
        )
        layout.addLayout(mode_row)

        # ── Projects folder (always visible) ──
        projects_group = QGroupBox("Projects")
        projects_group.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        projects_form = QFormLayout(projects_group)
        projects_form.setSpacing(SPACE_MD)

        folder_row = QHBoxLayout()
        folder_row.setSpacing(SPACE_SM)
        self.projects_folder_edit = QLineEdit()
        self.projects_folder_edit.setReadOnly(True)
        self.projects_folder_edit.setPlaceholderText("Not set")
        self.projects_folder_edit.setToolTip(
            "Where new projects are saved, and what the Library lists.")
        folder_row.addWidget(self.projects_folder_edit, 1)
        self.projects_folder_btn = QPushButton("Change…")
        _set_widget_class(self.projects_folder_btn, "secondary")
        _fit_button_width(self.projects_folder_btn)
        self.projects_folder_btn.clicked.connect(self._choose_projects_folder)
        folder_row.addWidget(self.projects_folder_btn)
        projects_form.addRow(self._form_label("Projects folder:"), folder_row)
        layout.addWidget(projects_group)

        # ── Telegram (always visible) ──
        telegram_group = QGroupBox("Telegram")
        telegram_group.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        telegram_form = QFormLayout(telegram_group)
        telegram_form.setSpacing(SPACE_MD)

        self.telegram_token_edit = QLineEdit()
        self.telegram_token_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.telegram_token_edit.setPlaceholderText("123456:ABC...")
        self.telegram_token_edit.setText(
            str(self._settings.value("telegram_token", "") or ""))
        self.telegram_token_edit.textChanged.connect(
            lambda text: self._settings.setValue("telegram_token", text))
        telegram_form.addRow(self._form_label("Bot token:"), self.telegram_token_edit)

        chat_row = QHBoxLayout()
        chat_row.setSpacing(SPACE_SM)
        self.telegram_chat_edit = QLineEdit()
        self.telegram_chat_edit.setReadOnly(True)
        self.telegram_chat_edit.setPlaceholderText("Not connected")
        self.telegram_chat_edit.setText(
            str(self._settings.value("telegram_chat_id", "") or ""))
        chat_row.addWidget(self.telegram_chat_edit, 1)
        self.telegram_detect_btn = QPushButton("Detect chat")
        _set_widget_class(self.telegram_detect_btn, "secondary")
        _fit_button_width(self.telegram_detect_btn)
        self.telegram_detect_btn.clicked.connect(self._detect_telegram_chat)
        chat_row.addWidget(self.telegram_detect_btn)
        telegram_form.addRow(self._form_label("Chat ID:"), chat_row)

        telegram_hint = QLabel(
            "Create a bot with @BotFather, open the bot in Telegram and press "
            "Start, then click Detect chat. A test message confirms it.")
        _set_widget_class(telegram_hint, "muted")
        telegram_hint.setWordWrap(True)
        telegram_form.addRow("", telegram_hint)
        layout.addWidget(telegram_group)

        # ── Basic settings widget ──
        self.basic_widget = QWidget()
        basic_layout = QVBoxLayout(self.basic_widget)
        basic_layout.setSpacing(SPACE_MD)
        basic_layout.setContentsMargins(0, SPACE_SM, 0, 0)

        basic_group = QGroupBox("Quick Tuning")
        basic_group.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        basic_form = QFormLayout(basic_group)
        basic_form.setSpacing(SPACE_MD)

        self.sensitivity = self._spin_float(0.0, 1.0, 0.01, 0.96)
        self.sensitivity.setToolTip(
            "How similar two consecutive frames must be to count as 'unchanged'.\n"
            "Higher values = fewer false triggers but may miss subtle page turns.\n"
            "Safe range: 0.90–0.99. Raise toward 0.99 if the tool triggers on lighting flickers."
        )
        basic_form.addRow(self._form_label("Page change sensitivity:"), self.sensitivity)

        self.blank_std = self._spin_float(0.0, 50.0, 0.5, 3.0)
        self.blank_std.setToolTip(
            "Pixel variation below which a frame is considered blank\n"
            "(white/black screen, no sheet music visible). Blank pages are skipped.\n"
            "Safe range: 1.0–8.0. Raise above 10 if real pages are being rejected."
        )
        basic_form.addRow(self._form_label("Blank page threshold:"), self.blank_std)

        self.ocr_enabled = QCheckBox("Enable text recognition for better dedup")
        self.ocr_enabled.setChecked(False)
        self.ocr_enabled.setToolTip(
            "Compare page text to help catch duplicate pages that\n"
            "look visually similar but have different content.\n"
            "Requires PaddleOCR (slightly slower startup)."
        )
        basic_form.addRow("", self.ocr_enabled)

        basic_layout.addWidget(basic_group)

        basic_layout.addStretch()
        self.basic_widget.setVisible(self._config_mode == "basic")
        layout.addWidget(self.basic_widget)

        # ── Advanced groups wrapper ──
        self.advanced_widget = QWidget()
        adv_outer = QVBoxLayout(self.advanced_widget)
        adv_outer.setSpacing(SPACE_MD)
        adv_outer.setContentsMargins(0, SPACE_SM, 0, 0)

        # ── Capture timing ──
        cap_group = QGroupBox("Capture timing")
        cap_group.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        cap_form = QFormLayout(cap_group)
        cap_form.setSpacing(SPACE_MD)

        self.a_delay = self._spin_float(0.0, 5.0, 0.1, 0.3)
        self.a_delay.setToolTip(
            "Seconds to wait after detecting a page turn before capturing\n"
            "the clean page image. Gives the page time to settle flat.\n"
            "Safe range: 0.0\u20131.0. Increase if captures show a partial turn."
        )
        self.b_delay = self._spin_float(0.0, 10.0, 0.1, 3.0)
        self.b_delay.setToolTip(
            "Seconds to wait after the clean capture before capturing the\n"
            "new page with its turn-line still visible. Longer reveals more\n"
            "of the incoming page for better merge results.\n"
            "Safe range: 1.0\u20136.0. Increase if the turn-line overlaps content."
        )
        self.overlay_width = self._spin_float(0.0, 1.0, 0.01, 0.5)
        self.overlay_width.setToolTip(
            "Width of the vertical turn-line on the second capture,\n"
            "as a fraction of the image width. Marks where the page\n"
            "transition occurred during the turn.\n"
            "Safe range: 0.3\u20130.7."
        )

        cap_form.addRow(self._form_label("Page settle time (s):"), self.a_delay)
        cap_form.addRow(self._form_label("New page reveal (s):"), self.b_delay)
        cap_form.addRow(self._form_label("Turn-line width:"), self.overlay_width)
        adv_outer.addWidget(cap_group)

        # ── Duplicate matching ──
        dedup_group = QGroupBox("Duplicate matching")
        dedup_group.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        dedup_form = QFormLayout(dedup_group)
        dedup_form.setSpacing(SPACE_MD)

        self.dup_top = self._spin_float(0.0, 1.0, 0.01, 0.27)
        self.dup_top.setToolTip(
            "How much of the top area is compared when checking\n"
            "for duplicate pages. Only this portion is examined\n"
            "for visual similarity between captures.\n"
            "Safe range: 0.15\u20130.40."
        )
        self.pixel_sim = self._spin_float(0.0, 1.0, 0.01, 0.95)
        self.pixel_sim.setToolTip(
            "Minimum visual similarity (0\u20131) for two pages to\n"
            "be considered the same. Higher values mean stricter matching.\n"
            "Safe range: 0.90\u20130.99. Lower toward 0.90 if duplicate pages slip through."
        )
        self.row_sim = self._spin_float(0.0, 1.0, 0.01, 0.98)
        self.row_sim.setToolTip(
            "Minimum row-by-row similarity to treat two pages as\n"
            "duplicates. Checks each horizontal strip independently.\n"
            "Safe range: 0.95\u20130.99."
        )
        self.row_cov = self._spin_float(0.0, 1.0, 0.01, 0.94)
        self.row_cov.setToolTip(
            "Fraction of rows that must match for two pages to be\n"
            "counted as duplicates. Allows minor differences like\n"
            "page numbers while catching identical content.\n"
            "Safe range: 0.85\u20130.98."
        )
        self.ocr_conf = self._spin_int(0, 100, 40)
        self.ocr_conf.setToolTip(
            "Minimum confidence (0\u2013100) a recognized word must have\n"
            "to be used for page comparison.\n"
            "Safe range: 30\u201370. Set to 0 to skip OCR entirely."
        )
        self.ocr_horiz = self._spin_float(0.0, 1.0, 0.01, 0.30)
        self.ocr_horiz.setToolTip(
            "How far across the page (from the left) text is read.\n"
            "Useful for scores where the title sits on the left.\n"
            "Safe range: 0.20\u20130.50. Set to 1.0 for full-width."
        )

        dedup_form.addRow(self._form_label("Similarity check region:"), self.dup_top)
        dedup_form.addRow(self._form_label("Visual match threshold:"), self.pixel_sim)
        dedup_form.addRow(self._form_label("Row match threshold:"), self.row_sim)
        dedup_form.addRow(self._form_label("Row coverage required:"), self.row_cov)
        dedup_form.addRow(self._form_label("OCR confidence:"), self.ocr_conf)
        dedup_form.addRow(self._form_label("OCR scan width:"), self.ocr_horiz)
        adv_outer.addWidget(dedup_group)

        # ── Auto-crop ──
        crop_group = QGroupBox("Auto-crop")
        crop_group.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        crop_form = QFormLayout(crop_group)
        crop_form.setSpacing(SPACE_MD)

        self.crop_offset = self._spin_int(-200, 200, 0)
        self.crop_offset.setSingleStep(2)
        self.crop_offset.setSuffix(" px")
        self.crop_offset.setToolTip(
            "Shift the auto-detected crop line up/down (pixels).\n"
            "Positive moves the line up (trims more visualizer);\n"
            "negative keeps more below it. A 2% safety margin is always applied."
        )
        self.crop_top_offset = self._spin_int(-200, 2000, 0)
        self.crop_top_offset.setSingleStep(2)
        self.crop_top_offset.setSuffix(" px")
        self.crop_top_offset.setToolTip(
            "Nudge the auto-detected score top up/down (pixels).\n"
            "Positive trims a header or lyric banner above the sheet music;\n"
            "negative keeps more of it. Auto crop mode only."
        )
        crop_form.addRow(self._form_label("Crop line offset (px):"), self.crop_offset)
        crop_form.addRow(self._form_label("Crop top offset (px):"), self.crop_top_offset)
        adv_outer.addWidget(crop_group)

        # ── Detection fine tuning ──
        det_group = QGroupBox("Detection fine tuning")
        det_group.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        det_form = QFormLayout(det_group)
        det_form.setSpacing(SPACE_MD)

        self.min_interval = self._spin_float(0.0, 60.0, 0.5, 3.0)
        self.min_interval.setToolTip(
            "Minimum seconds between page captures, even if changes are detected.\n"
            "Prevents duplicate captures during slow page turns or hand movements.\n"
            "Safe range: 1.0\u201310.0."
        )
        self.frame_check = self._spin_float(0.05, 5.0, 0.05, 0.8)
        self.frame_check.setToolTip(
            "How often (in seconds) the video is sampled for page changes.\n"
            "Lower = faster detection but higher CPU usage.\n"
            "Safe range: 0.05\u20131.0. Use 0.1 for quick extraction, 0.5 to save CPU."
        )
        self.top_ratio = self._spin_float(0.05, 1.0, 0.01, 0.34)
        self.top_ratio.setToolTip(
            "Fallback region compared between frames when the auto crop\n"
            "cannot find a score band. In Auto crop mode the area marked\n"
            "in the preview (crop top to crop end) is used instead.\n"
            "Safe range: 0.20\u20130.50."
        )

        det_form.addRow(self._form_label("Minimum pause between pages (s):"), self.min_interval)
        det_form.addRow(self._form_label("Frame check interval (s):"), self.frame_check)
        det_form.addRow(self._form_label("Content detection region:"), self.top_ratio)
        adv_outer.addWidget(det_group)

        # ── Diagnostics ──
        diag_group = QGroupBox("Diagnostics")
        diag_group.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        diag_form = QFormLayout(diag_group)
        diag_form.setSpacing(SPACE_MD)

        self.bar_diff = self._spin_float(0.0, 50000.0, 100.0, 500.0)
        self.bar_diff.setToolTip(
            "Minimum intensity difference needed to detect the turn-line\n"
            "on the captured frame. Higher = less sensitive.\n"
            "Safe range: 200\u20132000. Raise if the turn-line is not being found."
        )
        self.bar_pad = self._spin_int(-200, 200, -15)
        self.bar_pad.setToolTip(
            "Pixel offset for the turn-line detection position.\n"
            "Negative shifts left, positive shifts right.\n"
            "Safe range: -50 to +50. Fine-tune when the turn-line\n"
            "appears slightly off from the actual page boundary."
        )

        diag_form.addRow(self._form_label("Turn-line sensitivity:"), self.bar_diff)
        diag_form.addRow(self._form_label("Turn-line position (px):"), self.bar_pad)

        self.debug_cb = QCheckBox("Debug mode (open temp folder on completion)")
        self.debug_cb.setToolTip(
            "When enabled, opens the output folder automatically after extraction\n"
            "so you can inspect intermediate files (cropped frames, debug images).\n"
            "Enable this when diagnosing extraction issues."
        )
        diag_form.addRow(self.debug_cb)
        adv_outer.addWidget(diag_group)

        if self._param_labels:
            label_w = max(lbl.sizeHint().width() for lbl in self._param_labels) + 12
            for lbl in self._param_labels:
                lbl.setFixedWidth(label_w)

        self.reset_btn = QPushButton("Reset to Defaults")
        _set_widget_class(self.reset_btn, "secondary")
        self.reset_btn.setToolTip("Restore all parameters to their factory defaults")
        self.reset_btn.clicked.connect(self._reset_defaults)
        adv_outer.addWidget(self.reset_btn)

        self.advanced_widget.setVisible(self._config_mode == "advanced")
        layout.addWidget(self.advanced_widget)

        layout.addStretch()

        # Connect signals
        for widget in self._all_spins():
            if isinstance(widget, QDoubleSpinBox):
                widget.valueChanged.connect(self._on_change)
            elif isinstance(widget, QSpinBox):
                widget.valueChanged.connect(self._on_change)
        self.ocr_enabled.toggled.connect(self._on_change)
        self.debug_cb.toggled.connect(self._on_debug_toggled)

        scroll.setWidget(inner)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

    def set_projects_folder(self, path: str):
        """Show the folder new projects are saved in."""
        self.projects_folder_edit.setText(path or "")
        self.projects_folder_edit.setToolTip(
            path or "Where new projects are saved, and what the Library lists.")

    def _choose_projects_folder(self):
        start = self.projects_folder_edit.text() or str(Path.home())
        path = QFileDialog.getExistingDirectory(
            self, "Select Projects Folder", start)
        if not path:
            return
        self.set_projects_folder(path)
        self.projects_folder_changed.emit(path)

    def _form_label(self, text: str) -> QLabel:
        lbl = QLabel(text)
        _set_widget_class(lbl, "param")
        lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._param_labels.append(lbl)
        return lbl

    @staticmethod
    def _toggle_style(left: bool, selected: bool) -> str:
        if not selected:
            return (f"background: transparent; color: {MUTED}; "
                    f"border: 1px solid {BORDER}; border-radius: 6px; "
                    "padding: 4px 14px; font-weight: 600; font-size: 13px;")
        return (f"background: {SURFACE2}; color: {BRASS}; "
                f"border: 1px solid {BRASS}; border-radius: 6px; "
                "padding: 4px 14px; font-weight: 600; font-size: 13px;")

    def _set_mode(self, mode: str):
        self._config_mode = mode
        self._settings.setValue("config_mode", mode)
        self._basic_toggle.setChecked(mode == "basic")
        self._advanced_toggle.setChecked(mode == "advanced")
        self._basic_toggle.setStyleSheet(self._toggle_style(True, mode == "basic"))
        self._advanced_toggle.setStyleSheet(self._toggle_style(False, mode == "advanced"))
        self.basic_widget.setVisible(mode == "basic")
        self.advanced_widget.setVisible(mode == "advanced")

    def _spin_float(self, min_v: float, max_v: float, step: float, default: float) -> QDoubleSpinBox:
        s = QDoubleSpinBox()
        s.setRange(min_v, max_v)
        s.setSingleStep(step)
        s.setValue(default)
        s.setDecimals(2)
        s.setFixedWidth(132)
        return s

    def _spin_int(self, min_v: int, max_v: int, default: int) -> QSpinBox:
        s = QSpinBox()
        s.setRange(min_v, max_v)
        s.setValue(default)
        s.setFixedWidth(132)
        return s

    def _all_spins(self):
        return [
            self.sensitivity, self.min_interval, self.frame_check,
            self.top_ratio, self.blank_std, self.a_delay, self.b_delay,
            self.overlay_width, self.dup_top, self.pixel_sim,
            self.row_sim, self.row_cov, self.ocr_conf, self.ocr_horiz,
            self.crop_offset, self.crop_top_offset, self.bar_diff, self.bar_pad,
        ]

    def apply_to_api(self):
        self._updating = True
        try:
            updates = {
                "change_detection_threshold": self.sensitivity.value(),
                "min_screenshot_interval": self.min_interval.value(),
                "frame_check_interval": self.frame_check.value(),
                "top_analysis_ratio": self.top_ratio.value(),
                "blank_content_std_threshold": self.blank_std.value(),
                "a_capture_delay": self.a_delay.value(),
                "b_capture_delay": self.b_delay.value(),
                "b_overlay_width_ratio": self.overlay_width.value(),
                "duplicate_top_ratio": self.dup_top.value(),
                "pixel_similarity_threshold": self.pixel_sim.value(),
                "row_similarity_threshold": self.row_sim.value(),
                "row_coverage_threshold": self.row_cov.value(),
                "ocr_confidence_threshold": self.ocr_conf.value() if self.ocr_enabled.isChecked() else 0,
                "ocr_horizontal_ratio": self.ocr_horiz.value(),
                "boundary_offset_px": self.crop_offset.value(),
                "boundary_top_offset_px": self.crop_top_offset.value(),
                "bar_min_diff_threshold": self.bar_diff.value(),
                "bar_padding_px": self.bar_pad.value(),
            }
            self._api.update_config(updates)
            self._api.set_debug_mode(self.debug_cb.isChecked())
        except ValueError as e:
            QMessageBox.warning(self, "Invalid setting", str(e))
        finally:
            self._updating = False

    def refresh_from_api(self):
        self._updating = True
        try:
            cfg = self._api.get_config()
            self.sensitivity.setValue(cfg.get("change_detection_threshold", 0.96))
            self.min_interval.setValue(cfg.get("min_screenshot_interval", 3.0))
            self.frame_check.setValue(cfg.get("frame_check_interval", 0.8))
            self.top_ratio.setValue(cfg.get("top_analysis_ratio", 0.34))
            self.blank_std.setValue(cfg.get("blank_content_std_threshold", 3.0))
            self.a_delay.setValue(cfg.get("a_capture_delay", 0.3))
            self.b_delay.setValue(cfg.get("b_capture_delay", 3.0))
            self.overlay_width.setValue(cfg.get("b_overlay_width_ratio", 0.5))
            self.dup_top.setValue(cfg.get("duplicate_top_ratio", 0.27))
            self.pixel_sim.setValue(cfg.get("pixel_similarity_threshold", 0.95))
            self.row_sim.setValue(cfg.get("row_similarity_threshold", 0.98))
            self.row_cov.setValue(cfg.get("row_coverage_threshold", 0.94))
            ocr_conf = cfg.get("ocr_confidence_threshold", 40)
            self.ocr_conf.setValue(ocr_conf if ocr_conf > 0 else 40)
            self.ocr_horiz.setValue(cfg.get("ocr_horizontal_ratio", 0.30))
            self.crop_offset.setValue(int(cfg.get("boundary_offset_px", 0)))
            self.crop_top_offset.setValue(int(cfg.get("boundary_top_offset_px", 0)))
            self.bar_diff.setValue(cfg.get("bar_min_diff_threshold", 500.0))
            self.bar_pad.setValue(cfg.get("bar_padding_px", -15))
            self.debug_cb.setChecked(self._api.is_debug_mode())
        finally:
            self._updating = False

    def _reset_defaults(self):
        reply = QMessageBox.question(
            self, "Reset to Defaults",
            "This will restore all extraction parameters to their factory defaults.\n\n"
            "Your current video, project, and extracted pages will not be affected.\n"
            "Continue?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        self._updating = True
        try:
            self.sensitivity.setValue(0.96)
            self.min_interval.setValue(3.0)
            self.frame_check.setValue(0.8)
            self.top_ratio.setValue(0.34)
            self.blank_std.setValue(3.0)
            self.a_delay.setValue(0.3)
            self.b_delay.setValue(3.0)
            self.overlay_width.setValue(0.5)
            self.dup_top.setValue(0.27)
            self.pixel_sim.setValue(0.95)
            self.row_sim.setValue(0.98)
            self.row_cov.setValue(0.94)
            self.ocr_enabled.setChecked(False)
            self.ocr_conf.setValue(40)
            self.ocr_horiz.setValue(0.30)
            self.crop_offset.setValue(0)
            self.crop_top_offset.setValue(0)
            self.bar_diff.setValue(500.0)
            self.bar_pad.setValue(-15)
            self.debug_cb.setChecked(False)
            self.apply_to_api()
        finally:
            self._updating = False

    def _on_debug_toggled(self, checked: bool):
        if not self._updating:
            self._api.set_debug_mode(checked)

    def _on_change(self):
        if not self._updating:
            self.apply_to_api()

    # ── Telegram ──

    def _detect_telegram_chat(self):
        token = self.telegram_token_edit.text().strip()
        if not token:
            QMessageBox.warning(
                self, "Telegram", "Enter the bot token first.")
            return
        self._detecting = True
        self.telegram_detect_btn.setEnabled(False)
        self.telegram_detect_btn.setText("Connecting…")
        try:
            self._api.detect_telegram_chat(token)
        except RuntimeError as e:
            self.on_telegram_failed(str(e))

    def on_telegram_detected(self, chat_id: str):
        if not self._detecting:
            return
        self._detecting = False
        self.telegram_detect_btn.setEnabled(True)
        self.telegram_detect_btn.setText("Detect chat")
        self.telegram_chat_edit.setText(chat_id)
        self._settings.setValue("telegram_chat_id", chat_id)

    def on_telegram_failed(self, message: str):
        if not self._detecting:
            return
        self._detecting = False
        self.telegram_detect_btn.setEnabled(True)
        self.telegram_detect_btn.setText("Detect chat")
        QMessageBox.warning(self, "Telegram", message)


# ── Extract Tab ──────────────────────────────────────────────────────

class PreviewSeeker(QObject):
    """Background frame reader using FFmpeg subprocess (or OpenCV fallback) for seeking."""
    frame_ready = pyqtSignal(object)  # QImage, safe cross-thread
    open_requested = pyqtSignal(str)
    close_requested = pyqtSignal()
    seek_requested = pyqtSignal(float, float)

    def __init__(self):
        super().__init__()
        self._cap = None
        self._cap_lock = threading.Lock()
        self._path: Optional[str] = None
        self._fps = 1.0
        self._width = 0
        self._height = 0
        self._seek_seq = 0
        self._closing = False
        self._ffmpeg = self._find_ffmpeg()
        self._use_ffmpeg = False
        self.open_requested.connect(self.open)
        self.close_requested.connect(self.close)
        self.seek_requested.connect(self._do_seek)

    def open(self, path: str):
        self.close()
        self._closing = False
        self._path = path
        with self._cap_lock:
            self._cap = cv2.VideoCapture(path)
            self._fps = self._cap.get(cv2.CAP_PROP_FPS) or 1.0
            self._width = int(self._cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            self._height = int(self._cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

    def close(self):
        self._closing = True
        self._seek_seq += 1
        with self._cap_lock:
            if self._cap:
                self._cap.release()
                self._cap = None
        self._path = None

    @staticmethod
    def _find_ffmpeg() -> Optional[str]:
        path = shutil.which("ffmpeg")
        if path:
            return path
        pattern = r"C:\Users\*\AppData\Local\Microsoft\WinGet\Packages\*ffmpeg*\bin\ffmpeg.exe"
        matches = _glob.glob(pattern)
        return matches[0] if matches else None

    def _read_frame_ffmpeg(self, ts: float) -> Optional[np.ndarray]:
        if not self._path:
            return None
        cmd = [
            self._ffmpeg,
            "-hide_banner", "-loglevel", "error",
            "-hwaccel", "auto",
            "-ss", f"{ts:.3f}",
            "-i", self._path,
            "-frames:v", "1",
            "-f", "rawvideo",
            "-pix_fmt", "rgb24",
            "pipe:1",
        ]
        try:
            proc = subprocess.run(
                cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                timeout=5,
            )
        except (subprocess.TimeoutExpired, OSError):
            return None
        if proc.returncode != 0 or not proc.stdout:
            return None
        data = proc.stdout
        if len(data) < 9:
            return None
        out_w = self._width
        out_h = len(data) // (out_w * 3)
        if out_h == 0:
            return None
        return np.frombuffer(data[:out_w * out_h * 3], dtype=np.uint8).reshape(out_h, out_w, 3)

    def _read_frame_opencv(self, ts: float) -> Optional[np.ndarray]:
        with self._cap_lock:
            if self._cap is None or not self._cap.isOpened():
                return None
            self._cap.set(cv2.CAP_PROP_POS_MSEC, ts * 1000)
            ret, frame = self._cap.read()
        if not ret or frame is None:
            return None
        return cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

    def _do_seek(self, ts: float, fps_hint: float):
        if self._path is None or self._closing:
            return
        self._seek_seq += 1
        seq = self._seek_seq
        t0 = time.time()
        try:
            if self._use_ffmpeg:
                rgb = self._read_frame_ffmpeg(ts)
            else:
                rgb = self._read_frame_opencv(ts)
            elapsed = (time.time() - t0) * 1000
            if self._closing or seq != self._seek_seq:
                return
            if rgb is None:
                print(f"[PreviewSeeker] frame miss ts={ts:.2f}ms={elapsed:.0f}")
                return
            h, w = rgb.shape[:2]
            qt_img = QImage(rgb.data, w, h, w * 3, QImage.Format.Format_RGB888)
            self.frame_ready.emit(qt_img.copy())
            backend = "ffmpeg" if self._use_ffmpeg else "opencv"
            print(f"[PreviewSeeker] frame ok ts={ts:.2f}ms={elapsed:.0f} [{backend}]")
        except RuntimeError:
            pass


class ExtractTab(QWidget):
    extraction_completed = pyqtSignal(int)

    def __init__(self, api: GuiApi, parent=None):
        super().__init__(parent)
        self._api = api
        self._video_path: Optional[str] = None
        self._video_duration = 0.0
        self._busy = False
        self._busy_cancellable = True
        self._completed_pdf_path: Optional[str] = None
        self._sending_telegram = False
        self._pdf_auto = False
        self._pdf_rebuild_pending = False
        self._photos_backup: Optional[str] = None
        self._pre_extraction_pdf: Optional[str] = None
        self._loaded_original_ratio: Optional[float] = None
        self._preview_frame_bgr: Optional[np.ndarray] = None
        self._preview_qimage: Optional[QImage] = None
        self._preview_boundary_row: Optional[int] = None
        self._preview_top_row: Optional[int] = None
        self._preview_source_height = 0
        self._page_frame_height = 0
        self._project_dir: str = ""
        self._has_existing_score = False
        self._reextract_mode = False
        self._yt_video_paths: list[str] = []
        self._peak_style = False
        self._pdf_name_edited = False
        self._mirroring_pdf_name = False

        # Background preview seeker thread
        self._preview_thread = QThread(self)
        self._preview_seeker = PreviewSeeker()
        self._preview_seeker.moveToThread(self._preview_thread)
        self._preview_seeker.frame_ready.connect(self._on_preview_frame)
        self._preview_thread.start()

        self._seek_coalesce = QTimer(self)
        self._seek_coalesce.setSingleShot(True)
        self._seek_coalesce.setTimerType(Qt.TimerType.PreciseTimer)
        self._seek_coalesce.timeout.connect(self._emit_pending_seek)
        self._pending_seek_ts: Optional[float] = None

        self._watchdog = QTimer(self)
        self._watchdog.setSingleShot(True)
        self._watchdog.setTimerType(Qt.TimerType.CoarseTimer)
        self._watchdog.timeout.connect(self._on_watchdog_timeout)

        # One tick a second while busy: a clock that keeps moving tells the user
        # the app is working even when no progress event has arrived.
        self._busy_clock = QTimer(self)
        self._busy_clock.setInterval(1000)
        self._busy_clock.timeout.connect(self._tick_busy_clock)
        self._busy_clock.start()

        self._settings = QSettings("ScoreExtractor", "App")
        self._parent_dir = self._settings.value("parent_dir", str(Path(__file__).resolve().parent / "output"))
        self._welcome_seen = bool(self._settings.value("onboarding_welcome_seen", False))

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._content = QWidget()
        layout = QVBoxLayout(self._content)
        layout.setContentsMargins(SPACE_MD, SPACE_MD, SPACE_MD, SPACE_MD)
        layout.setSpacing(SPACE_SM)
        self._scroll.setWidget(self._content)
        outer.addWidget(self._scroll, 1)

        # ── Source toggle ──
        toggle_row = QHBoxLayout()
        toggle_row.setSpacing(16)
        self.yt_radio = QRadioButton("Video URL")
        self.local_radio = QRadioButton("Local file")
        if self._settings.value("video_source", "url") == "url":
            self.yt_radio.setChecked(True)
        else:
            self.local_radio.setChecked(True)
        self._source_group = QButtonGroup(self)
        self._source_group.addButton(self.local_radio)
        self._source_group.addButton(self.yt_radio)
        toggle_row.addWidget(self.local_radio)
        toggle_row.addWidget(self.yt_radio)
        toggle_row.addStretch()
        layout.addLayout(toggle_row)

        # ── Input grid ──
        input_grid = QGridLayout()
        input_grid.setColumnMinimumWidth(0, 115)
        input_grid.setColumnStretch(1, 1)
        input_grid.setColumnMinimumWidth(2, 130)

        # Local mode
        self._local_label = QLabel("Video file:")
        self._local_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.video_path_edit = QLineEdit()
        self.video_path_edit.setPlaceholderText("Location of your sheet-music video (*.mp4, *.avi, *.mkv, *.mov)")
        self.browse_btn = QPushButton("Browse…")
        _set_widget_class(self.browse_btn, "secondary")
        self.browse_btn.setMinimumHeight(32)
        input_grid.addWidget(self._local_label, 0, 0)
        input_grid.addWidget(self.video_path_edit, 0, 1)
        input_grid.addWidget(self.browse_btn, 0, 2)

        # Video URL mode
        self._yt_label = QLabel("Video URL:")
        self._yt_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.yt_url_edit = QLineEdit()
        self.yt_url_edit.setPlaceholderText("Paste YouTube or Bilibili video URL")

        self.quality_combo = StyledComboBox()
        self.quality_combo.addItem("Best (≤1080p)", video_selector(1080))
        self.quality_combo.addItem("720p", video_selector(720))
        self.quality_combo.addItem("480p", video_selector(480))
        self.quality_combo.addItem("360p", video_selector(360))
        self.quality_combo.addItem("Best available", "bestvideo")
        saved_qi = self._api.get_config().get("yt_quality_index", 0)
        self.quality_combo.setCurrentIndex(min(saved_qi, self.quality_combo.count() - 1))
        _fit_combo_width(self.quality_combo)
        self.quality_combo.setMinimumHeight(32)

        self.download_btn = QPushButton("Download")
        _set_widget_class(self.download_btn, "secondary")
        self.download_btn.setEnabled(False)

        yt_action = QHBoxLayout()
        yt_action.setSpacing(4)
        yt_action.addWidget(self.quality_combo)
        yt_action.addWidget(self.download_btn)

        input_grid.addWidget(self._yt_label, 1, 0)
        input_grid.addWidget(self.yt_url_edit, 1, 1)
        input_grid.addLayout(yt_action, 1, 2)
        self._yt_label.hide()
        self.yt_url_edit.hide()
        self.quality_combo.hide()
        self.download_btn.hide()

        layout.addLayout(input_grid)

        # ── Project field ──
        project_label = QLabel("Score:")
        project_label.setFixedWidth(115)
        project_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        self.project_edit = QLineEdit()
        self.project_edit.setPlaceholderText(
            "Score name \u2014 type to open a saved score, or enter a new name")
        self.project_edit.setMaxLength(100)
        self._completer_model = QStringListModel()
        self._completer = QCompleter(self._completer_model, self)
        self._completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self._completer.setFilterMode(Qt.MatchFlag.MatchContains)
        self.project_edit.setCompleter(self._completer)

        project_row = QHBoxLayout()
        project_row.addWidget(project_label)
        project_row.addWidget(self.project_edit, 1)
        layout.addLayout(project_row)

        # ── Output PDF name ──
        pdf_row = QHBoxLayout()
        pdf_label = QLabel("PDF file:")
        pdf_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        pdf_label.setFixedWidth(115)
        self.pdf_name_edit = QLineEdit()
        self.pdf_name_edit.setPlaceholderText("Auto-filled from score name")
        self.pdf_name_edit.setMaxLength(100)
        pdf_row.addWidget(pdf_label)
        pdf_row.addWidget(self.pdf_name_edit, 1)
        layout.addLayout(pdf_row)

        # ── Crop preview ──
        self.crop_widget = CropPreviewWidget()
        # Low enough that the whole form fits the default and minimum window;
        # it still expands to fill any spare height.
        self.crop_widget.setMinimumHeight(180)
        self.crop_widget.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)
        self.crop_widget.setAccessibleName("Crop preview")
        layout.addWidget(self.crop_widget)

        # ── Crop row ──
        crop_row = QHBoxLayout()
        crop_label = QLabel("Crop:")
        crop_label.setFixedWidth(115)
        crop_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.crop_ratio_label = QLabel("Ratio:")
        self.crop_spin = QDoubleSpinBox()
        self.crop_spin.setRange(0.0, 1.0)
        self.crop_spin.setSingleStep(0.01)
        self.crop_spin.setDecimals(2)
        self.crop_spin.setValue(self._api.get_config().get("default_crop_ratio", 0.35))
        self.crop_spin.setFixedWidth(100)
        # Same metrics as the combos beside it, so showing the ratio field
        # never changes the row height (and resizes the preview above it).
        self.crop_spin.setStyleSheet(
            "QDoubleSpinBox { min-height: 21px; padding: 6px 34px 6px 12px;"
            " font-size: 13px; }")
        self.crop_original_label = QLabel("")
        _set_widget_class(self.crop_original_label, "muted")

        self.crop_mode_combo = StyledComboBox()
        self.crop_mode_combo.addItem("Auto (detect pages)", "auto")
        self.crop_mode_combo.addItem("Fixed ratio", "manual")
        self.crop_mode_combo.addItem("Full frame", "off")
        self.crop_mode_combo.setToolTip(
            "How each page is cropped:\n"
            "Auto — detect the sheet-music / visualizer boundary per page.\n"
            "Fixed ratio — crop every page to the ratio below.\n"
            "Full frame — keep the whole frame, no crop.\n"
            "Drag the crop line in the preview only in Fixed ratio."
        )
        _fit_combo_width(self.crop_mode_combo)

        self.offset_cb = QCheckBox("Top offset")
        self.offset_cb.setToolTip(
            "Show a handle for the auto-crop top offset.\n"
            "Drag the brass line down to trim a header or lyric banner\n"
            "above the sheet music, or up to keep more of it.\n"
            "The offset is saved and used in Auto crop mode."
        )
        self.offset_cb.setChecked(
            bool(self._settings.value("show_top_offset_line", False, type=bool)))

        crop_row.addWidget(crop_label)
        crop_row.addWidget(self.crop_mode_combo)
        crop_row.addWidget(self.crop_ratio_label)
        crop_row.addWidget(self.crop_spin)
        crop_row.addWidget(self.offset_cb)
        crop_row.addWidget(self.crop_original_label)
        crop_row.addStretch()
        layout.addLayout(crop_row)

        # ── Duplicate detection ──
        dedup_row = QHBoxLayout()
        dedup_label = QLabel("Duplicates:")
        dedup_label.setFixedWidth(115)
        dedup_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.dedup_combo = StyledComboBox()
        self.dedup_combo.addItem("Manual (flag them yourself)", "manual")
        self.dedup_combo.addItem("Automatic (mark detected)", "auto")
        self.dedup_combo.setToolTip(
            "Manual — every captured page stays unflagged; use Review Pages to mark duplicates.\n"
            "Automatic — system-detected duplicates are flagged and skipped in the PDF."
        )
        _fit_combo_width(self.dedup_combo)
        dedup_row.addWidget(dedup_label)
        dedup_row.addWidget(self.dedup_combo)
        dedup_row.addStretch()
        layout.addLayout(dedup_row)

        # ── Seek bar ──
        self.seek_bar = DualHandleSeekBar()
        self.seek_bar.setMinimumHeight(64)
        self.seek_bar.setAccessibleName("Video seek bar with start and end handles")
        layout.addWidget(self.seek_bar)

        # ── Status, progress & log ──
        self.status_label = QLabel("Choose a video to extract your score")
        _set_widget_class(self.status_label, "muted")
        self.status_label.setWordWrap(True)
        self.status_label.setAccessibleName("Status")

        self.page_badge = QLabel("")
        _set_widget_class(self.page_badge, "count")
        self.page_badge.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        self._elapsed_label = QLabel("")
        _set_widget_class(self._elapsed_label, "muted")
        self._elapsed_label.setMinimumWidth(48)
        self._elapsed_label.setToolTip("Time since this run started")
        self._elapsed_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._elapsed_label.setVisible(False)

        # Badge and clock sit beside the status so the bar below can span the
        # full width every time, including while they are showing.
        status_row = QHBoxLayout()
        status_row.setSpacing(SPACE_SM)
        status_row.addWidget(self.status_label, 1)
        status_row.addWidget(self.page_badge)
        status_row.addWidget(self._elapsed_label)

        self.progress_bar = QProgressBar()
        self.progress_bar.setValue(0)
        self.progress_bar.setAccessibleName("Progress")

        self.log_toggle_btn = QPushButton("Show log")
        _set_widget_class(self.log_toggle_btn, "secondary")
        self.log_toggle_btn.setCheckable(True)
        self.log_toggle_btn.setToolTip("Show or hide extraction details")
        _fit_button_width(self.log_toggle_btn)

        self.log_edit = QTextEdit()
        self.log_edit.setReadOnly(True)
        self.log_edit.setMaximumHeight(140)
        self.log_edit.setVisible(False)
        self.log_edit.document().setMaximumBlockCount(2000)

        # ── Action bar ──
        action_row = QHBoxLayout()
        action_row.setSpacing(SPACE_SM)
        action_row.addWidget(self.log_toggle_btn)
        action_row.addStretch()
        self.reextract_btn = QPushButton("Re-extract")
        _set_widget_class(self.reextract_btn, "secondary")
        self.reextract_btn.setVisible(False)
        self.reextract_btn.clicked.connect(self._on_reextract)
        _fit_button_width(self.reextract_btn)
        self.extract_btn = QPushButton("Start Extraction")
        self.extract_btn.setEnabled(False)
        _fit_button_width(self.extract_btn)
        self.generate_btn = QPushButton("Generate PDF")
        self.generate_btn.setEnabled(False)
        self.generate_btn.setVisible(False)
        self.generate_btn.clicked.connect(self._generate_pdf)
        _fit_button_width(self.generate_btn)
        self.review_btn = QPushButton("Review Pages")
        _set_widget_class(self.review_btn, "secondary")
        self.review_btn.setVisible(False)
        self.review_btn.clicked.connect(self._on_review_pages)
        _fit_button_width(self.review_btn)
        self.open_pdf_btn = QPushButton("Open PDF")
        self.open_pdf_btn.setEnabled(False)
        self.open_pdf_btn.setVisible(False)
        self.open_pdf_btn.clicked.connect(self._open_pdf)
        _fit_button_width(self.open_pdf_btn)
        self.telegram_btn = QPushButton("Send to Telegram")
        _set_widget_class(self.telegram_btn, "secondary")
        self.telegram_btn.setEnabled(False)
        self.telegram_btn.setVisible(False)
        self.telegram_btn.clicked.connect(self._send_to_telegram)
        _fit_button_width(self.telegram_btn)
        self.cancel_btn = QPushButton("Cancel")
        _set_widget_class(self.cancel_btn, "secondary")
        self.cancel_btn.setEnabled(False)
        _fit_button_width(self.cancel_btn)
        action_row.addWidget(self.reextract_btn)
        action_row.addWidget(self.extract_btn)
        action_row.addWidget(self.generate_btn)
        action_row.addWidget(self.review_btn)
        action_row.addWidget(self.open_pdf_btn)
        action_row.addWidget(self.telegram_btn)
        action_row.addWidget(self.cancel_btn)
        action_row.setContentsMargins(SPACE_MD, SPACE_SM, SPACE_MD, SPACE_MD)

        # Status and progress stay pinned below the scroll area so they are
        # always visible, even when the window is small or not maximized.
        footer_info = QVBoxLayout()
        footer_info.setContentsMargins(SPACE_MD, SPACE_XS, SPACE_MD, 0)
        footer_info.setSpacing(SPACE_XS)
        footer_info.addLayout(status_row)
        footer_info.addWidget(self.progress_bar)
        footer_info.addWidget(self.log_edit)
        outer.addLayout(footer_info)
        outer.addLayout(action_row)

        # ── Connections ──
        self.project_edit.textChanged.connect(self._on_project_name_changed)
        self.project_edit.textChanged.connect(self._update_state)
        self.pdf_name_edit.textChanged.connect(self._on_pdf_name_changed)
        self.log_toggle_btn.toggled.connect(self._on_log_toggled)
        self.project_edit.returnPressed.connect(self._on_project_entered)
        self._completer.activated.connect(self._on_project_selected)
        self.browse_btn.clicked.connect(self._browse_video)
        self.video_path_edit.textChanged.connect(self._on_path_changed)
        self.extract_btn.clicked.connect(self._start_extraction)
        self.cancel_btn.clicked.connect(self._cancel)
        self.local_radio.toggled.connect(self._on_source_toggled)
        self.yt_radio.toggled.connect(self._on_source_toggled)
        self._on_source_toggled()
        self.download_btn.clicked.connect(self._on_yt_download)
        self.yt_url_edit.textChanged.connect(self._on_yt_url_changed)
        self.quality_combo.currentIndexChanged.connect(self._on_quality_changed)
        self.seek_bar.seek_changed.connect(self._on_seek)
        self.crop_spin.valueChanged.connect(self._on_crop_spin_changed)
        self.crop_widget.crop_ratio_changed.connect(self.crop_spin.setValue)
        self.crop_mode_combo.currentIndexChanged.connect(self._on_crop_mode_changed)
        self.offset_cb.toggled.connect(self._on_offset_toggled)
        self.crop_widget.top_offset_px_changed.connect(self._on_offset_dragged)

        self._refresh_completer()
        self._load_crop_controls()
        self._update_state()

        self.setAcceptDrops(True)

    def showEvent(self, event):
        super().showEvent(event)
        for combo in (self.quality_combo, self.crop_mode_combo, self.dedup_combo):
            _fit_combo_width(combo)

    # ── Drag-and-drop ──

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                path = url.toLocalFile()
                if os.path.isfile(path):
                    event.acceptProposedAction()
                    return
        event.ignore()

    def dropEvent(self, event):
        for url in event.mimeData().urls():
            path = url.toLocalFile()
            if os.path.isfile(path):
                self.local_radio.setChecked(True)
                self.video_path_edit.setText(path)
                break

    # ── Public accessors ──

    @staticmethod
    def _sanitize(name: str) -> str:
        return FileService._sanitize_path_name(name)

    def get_project_dir(self) -> str:
        project = self.project_edit.text().strip()
        if not project:
            return ""
        return str(Path(self._parent_dir) / self._sanitize(project))

    def get_parent_dir(self) -> str:
        return self._parent_dir

    def get_output_path(self) -> str:
        project_dir = self.get_project_dir()
        if not project_dir:
            return ""
        pdf_name = self.pdf_name_edit.text().strip()
        if not pdf_name:
            pdf_name = Path(project_dir).name
        pdf_name = self._sanitize(pdf_name)
        if not pdf_name.endswith(".pdf"):
            pdf_name += ".pdf"
        return str(Path(project_dir) / pdf_name)

    def get_project_name(self) -> str:
        return self.project_edit.text().strip()

    # ── Project field ──

    def _set_pdf_name(self, text: str):
        self._mirroring_pdf_name = True
        try:
            self.pdf_name_edit.setText(text)
        finally:
            self._mirroring_pdf_name = False

    def _on_project_name_changed(self, text: str):
        if self._mirroring_pdf_name:
            return
        if not self._pdf_name_edited:
            self._set_pdf_name(text.strip())

    def _on_pdf_name_changed(self, text: str):
        if self._mirroring_pdf_name:
            return
        if not text.strip():
            self._pdf_name_edited = False
            self._set_pdf_name(self.project_edit.text().strip())
        else:
            self._pdf_name_edited = True

    def _refresh_completer(self):
        try:
            scores = self._api.list_saved_scores(self._parent_dir)
            names = sorted(set(s.score_name for s in scores))
            self._completer_model.setStringList(names)
        except Exception:
            self._completer_model.setStringList([])

    def _on_project_entered(self):
        name = self.project_edit.text().strip()
        if not name:
            return
        # Check if it matches an existing score
        try:
            scores = self._api.list_saved_scores(self._parent_dir)
            for s in scores:
                if s.score_name == name:
                    self._load_existing_score(s.path)
                    return
        except Exception:
            pass
        # New project
        self._switch_to_new_project()

    def _on_project_selected(self, text: str):
        try:
            scores = self._api.list_saved_scores(self._parent_dir)
            for s in scores:
                if s.score_name == text:
                    self._load_existing_score(s.path)
                    return
        except Exception:
            pass

    def set_parent_dir(self, path: str):
        """Move the projects folder: new projects are saved here."""
        if not path:
            return
        if os.path.abspath(path) == os.path.abspath(self._parent_dir):
            return
        self._parent_dir = path
        self._settings.setValue("parent_dir", path)
        self._refresh_completer()
        if self._has_existing_score:
            # The loaded project lives under the old folder; its path is
            # built from the new one, so start clean instead of writing there.
            self._switch_to_new_project()
        self._log(f"Projects folder: {path}")

    def _set_video_controls_enabled(self, enabled: bool):
        self._local_label.setEnabled(enabled)
        self.video_path_edit.setEnabled(enabled)
        self.browse_btn.setEnabled(enabled)
        self._yt_label.setEnabled(enabled)
        self.yt_url_edit.setEnabled(enabled)
        self.quality_combo.setEnabled(enabled)
        self.download_btn.setEnabled(enabled)
        self.local_radio.setEnabled(enabled)
        self.yt_radio.setEnabled(enabled)
        self.seek_bar.setEnabled(enabled)
        if enabled:
            self.video_path_edit.setToolTip("")
            self.yt_url_edit.setToolTip("")

    def _load_existing_score(self, score_path: str):
        self._log(f"Loading {score_path}")
        dbg(f"_load_existing_score: {score_path}")
        # Recover a re-extract that stopped between moving the old photos
        # aside and swapping the new ones in.
        backup_dir = Path(score_path) / "photos.rextract-backup"
        photos_dir = Path(score_path) / "photos"
        if backup_dir.is_dir() and not photos_dir.is_dir():
            backup_dir.rename(photos_dir)
        self._completed_pdf_path = None
        self._pdf_rebuild_pending = False
        self._pre_extraction_pdf = None
        try:
            count = self._api.load_saved_score(score_path)
            meta = self._api.get_loaded_score_metadata()
            self._loaded_original_ratio = meta.get("crop_ratio")
            self._has_existing_score = True
            self._project_dir = score_path
            p = Path(score_path)
            self.project_edit.setText(p.name)
            self._set_pdf_name(p.name)
            self._pdf_name_edited = False
            # Show the score with the crop it was saved with.
            self._load_crop_controls()
            main_win = self.window()
            if hasattr(main_win, "config_tab"):
                main_win.config_tab.refresh_from_api()
            if self._loaded_original_ratio is not None:
                self.crop_original_label.setText(f"(was {int(self._loaded_original_ratio * 100)}%)")

            # Never let a video from a different score leak into this one.
            self._video_path = ""
            self.video_path_edit.clear()
            if self._api.get_video_info() is not None:
                self._api.close_video()

            # Load associated video for preview if available
            video_path = meta.get("video_path", "")
            if video_path and os.path.exists(video_path):
                self.local_radio.setChecked(True)
                self._set_video_controls_enabled(True)
                self.video_path_edit.setText(video_path)
                self._log(f"Video loaded from score: {video_path}")
            else:
                self._set_video_controls_enabled(False)
                self._show_score_preview()
                self._set_status(f"Loaded {count} pages — {p.name}")
                tip = ("This saved score has no available video. "
                       "Re-extract to use a video.")
                self.video_path_edit.setToolTip(tip)
                self.yt_url_edit.setToolTip(tip)
                self._log(
                    f"Video missing: {video_path}" if video_path
                    else "No video saved with this score")

            ratio = self._api.get_config()["default_crop_ratio"]
            self._log(f"Loaded {count} pages (crop {int(ratio * 100)}%)")
            self._refresh_completer()
            # Adopt the PDF already sitting in the project, so Open/Send work
            # without forcing a rebuild.
            pdf = p / f"{p.name}.pdf"
            if not pdf.exists():
                pdfs = sorted(
                    p.glob("*.pdf"), key=lambda f: f.stat().st_mtime)
                pdf = pdfs[-1] if pdfs else None
            if pdf is not None and pdf.exists():
                self._completed_pdf_path = str(pdf)
                self._set_pdf_name(pdf.stem)
            self._update_state()
            return True
        except Exception as e:
            QMessageBox.warning(
                self, "Could not open score",
                f"Could not open \u201c{Path(score_path).name}\u201d.\n\n{e}")
            return False

    def _switch_to_new_project(self):
        dbg("_switch_to_new_project")
        self._api.clear_pages()
        self._has_existing_score = False
        self._reextract_mode = False
        self._loaded_original_ratio = None
        self._completed_pdf_path = None
        self._pdf_rebuild_pending = False
        self._pre_extraction_pdf = None
        self._project_dir = ""
        self.crop_original_label.setText("")
        self._load_crop_controls()
        self._pdf_name_edited = False
        self._set_pdf_name(self.project_edit.text().strip())
        self._set_video_controls_enabled(True)
        self._set_status("Choose a video to extract your score")
        self._update_state()

    # ── Source toggle ──

    def _on_source_toggled(self):
        local = self.local_radio.isChecked()
        self._settings.setValue("video_source", "local" if local else "url")
        self._local_label.setVisible(local)
        self.video_path_edit.setVisible(local)
        self.browse_btn.setVisible(local)
        self._yt_label.setVisible(not local)
        self.yt_url_edit.setVisible(not local)
        self.quality_combo.setVisible(not local)
        self.download_btn.setVisible(not local)
        if local:
            self._on_path_changed(self.video_path_edit.text())
        else:
            self._on_yt_url_changed()

    # ── Video / YouTube ──

    def _on_yt_url_changed(self):
        url = self.yt_url_edit.text().strip()
        try:
            parsed = urlparse(url)
            valid = bool(url) and parsed.scheme in ("http", "https") and bool(parsed.netloc)
        except ValueError:
            valid = False
        self.download_btn.setEnabled(valid and not self._busy)

    def _on_quality_changed(self, index: int):
        self._api.update_config({"yt_quality_index": index})

    def _on_yt_download(self):
        if self._busy:
            return
        url = self.yt_url_edit.text().strip()
        if not url:
            return
        if not url.startswith("http"):
            QMessageBox.warning(
                self, "Invalid URL",
                "Enter a video URL that starts with http:// or https://.")
            return
        try:
            parsed = urlparse(url)
        except ValueError:
            QMessageBox.warning(
                self, "Invalid URL",
                "Enter a valid video URL that starts with http:// or https://.")
            return
        if not parsed.scheme or not parsed.netloc:
            QMessageBox.warning(
                self, "Invalid URL",
                "Enter a valid video URL that starts with http:// or https://.")
            return
        self._busy_cancellable = True
        self._busy = True
        self.download_btn.setEnabled(False)
        self.download_btn.setText("Downloading…")
        self.yt_url_edit.setEnabled(False)
        self.quality_combo.setEnabled(False)
        self.progress_bar.setRange(0, 0)
        self.log_edit.clear()
        self._set_status("Preparing download…")
        self._update_state()
        try:
            fmt = self.quality_combo.currentData()
            self._api.download_youtube(url, fmt)
        except RuntimeError as e:
            QMessageBox.warning(self, "Error", str(e))
            self._reset_download_ui()

    def _score_key(self, name: str) -> str:
        return self._sanitize(name).casefold()

    def _find_saved_score(self, title: str):
        """The saved score that already holds this video's pages, if any."""
        target = self._score_key(title)
        try:
            for score in self._api.list_saved_scores(self._parent_dir):
                if score.page_count > 0 and self._score_key(score.score_name) == target:
                    return score
        except Exception:
            pass
        return None

    def _is_current_score(self, title: str) -> bool:
        return (self._has_existing_score
                and self._score_key(self.project_edit.text().strip())
                == self._score_key(title))

    def _ask_open_saved_score(self, title: str, score) -> str:
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.NoIcon)
        box.setWindowTitle("Score already saved")
        pages = "page" if score.page_count == 1 else "pages"
        box.setText(f"\u201c{title}\u201d is already saved with {score.page_count} {pages}.")
        box.setInformativeText(
            "Open the saved score, or start a new score from this video?")
        open_btn = box.addButton(
            "Open saved score", QMessageBox.ButtonRole.AcceptRole)
        new_btn = box.addButton(
            "Start new score", QMessageBox.ButtonRole.ActionRole)
        cancel_btn = box.addButton(QMessageBox.StandardButton.Cancel)
        _set_widget_class(new_btn, "secondary")
        _set_widget_class(cancel_btn, "secondary")
        box.setDefaultButton(open_btn)
        box.exec()
        clicked = box.clickedButton()
        if clicked is open_btn:
            return "open"
        if clicked is new_btn:
            return "new"
        return "cancel"

    def _ask_start_new_score(self, title: str) -> bool:
        current = self.project_edit.text().strip()
        return self._confirm(
            "Start a new score",
            f"\u201c{title}\u201d belongs to a different score than \u201c{current}\u201d.",
            "Saved pages stay on disk. Start a new score for this video?",
            "Start new score",
            "",
        )

    def _restore_previous_preview(self):
        path = self.video_path_edit.text().strip()
        if path and os.path.exists(path):
            self._load_preview()
        elif self._api.get_video_info() is not None:
            self._api.close_video()

    def _leave_downloaded_video_closed(self, title: str):
        self._reset_download_ui()
        self._restore_previous_preview()
        self._update_state()
        self._set_status(f"Video downloaded \u2014 \u201c{title}\u201d not opened")

    def _on_yt_download_completed(self, path: str):
        title = self._api._last_download_title or Path(path).stem
        saved = self._find_saved_score(title)
        current = self._is_current_score(title)
        start_new = False

        if saved is not None and not current:
            choice = self._ask_open_saved_score(title, saved)
            if choice == "cancel":
                self._leave_downloaded_video_closed(title)
                return
            if choice == "open":
                self._reset_download_ui()
                self._update_state()
                self._load_existing_score(saved.path)
                return
            start_new = True

        if (not current and not start_new
                and (self._has_existing_score or self._api.get_page_count() > 0)):
            if not self._ask_start_new_score(title):
                self._leave_downloaded_video_closed(title)
                return
            start_new = True

        if not current:
            self._switch_to_new_project()

        if self._api._original_video_path is not None:
            preview_path = self._api._video_info.path if self._api._video_info else path
        else:
            preview_path = path
        self._video_path = preview_path
        self.video_path_edit.setText(preview_path)
        prev_title = self._api._prev_download_title
        cur_name = self.project_edit.text().strip()
        if start_new or not cur_name or cur_name == prev_title:
            self.project_edit.setText(title)

        self._log(f"Video saved: {preview_path}")
        self._load_preview()

        # Remember downloaded videos (scan + full-res original) so they can be
        # moved into the score folder once the final score name is known on extract.
        self._yt_video_paths = []
        if self._api._original_video_path and os.path.exists(self._api._original_video_path):
            self._yt_video_paths.append(self._api._original_video_path)
        if self._api._video_info and self._api._video_info.path and os.path.exists(self._api._video_info.path):
            p = self._api._video_info.path
            if p not in self._yt_video_paths:
                self._yt_video_paths.append(p)

        self._busy = False
        self._watchdog.stop()
        self.download_btn.setEnabled(True)
        self.download_btn.setText("Download")
        self.yt_url_edit.setEnabled(True)
        self.quality_combo.setEnabled(True)
        self._update_state()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(100)
        self._set_status(f"Video downloaded \u2014 {title}", peak=True)

    def _reset_download_ui(self):
        self._busy = False
        self._busy_cancellable = True
        self._watchdog.stop()
        self.download_btn.setEnabled(True)
        self.download_btn.setText("Download")
        self.yt_url_edit.setEnabled(True)
        self.quality_combo.setEnabled(True)
        self.progress_bar.setRange(0, 100)
        self._update_state()

    def _browse_video(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Select Video", "",
            "Video files (*.mp4 *.avi *.mkv *.mov);;All files (*.*)")
        if path:
            self.video_path_edit.setText(path)

    def _on_path_changed(self, path: str):
        valid = bool(path) and os.path.exists(path)
        if valid and path != self._video_path:
            self._load_preview()
        self._update_state()

    def _show_score_preview(self):
        """No video for this score: show its first saved page instead.

        The previous project's video frame would otherwise stay on screen,
        which makes switching projects look like the preview is frozen.
        """
        self._preview_seeker.close_requested.emit()
        self._api.close_video()
        self._video_path = None
        self._preview_source_height = 0
        self._preview_qimage = None
        self._preview_frame_bgr = None
        self.crop_widget.set_top_visible(False)
        self.crop_widget.set_editable(False)
        self.video_path_edit.clear()
        img = self._api.get_first_page_image()
        if img is None:
            self.crop_widget.clear_frame()
        else:
            self.crop_widget.set_frame(self._img_to_pixmap(img))

    def _load_preview(self):
        path = self.video_path_edit.text().strip()
        self._yt_video_paths = []
        self._preview_qimage = None
        if not path or not os.path.exists(path):
            return
        try:
            if self._api.get_video_info() is not None:
                self._api.close_video()
            info = self._api.open_video(path)
            self._video_path = path
            self._video_duration = info.duration
            self._page_frame_height = self._extraction_frame_height(info, path)
            self.seek_bar.set_duration(info.duration)
            self.seek_bar.set_start(2.0)
            self.seek_bar.set_end(info.duration)

            if not self.project_edit.text():
                self.project_edit.setText(Path(path).stem)
                if not self.pdf_name_edit.text():
                    self.pdf_name_edit.setText(Path(path).stem)

            ratio = self.crop_spin.value()
            self.crop_widget.set_ratio(ratio)
            start_ts = self.seek_bar.get_start()
            if start_ts < 0:
                start_ts = 0.0
            img = self._api.read_frame_at(start_ts)
            if img is not None:
                self._preview_source_height = img.shape[0]
                self.crop_widget.set_frame(self._img_to_pixmap(img))
                self._refresh_preview_boundary(img)

            self._preview_seeker.open_requested.emit(path)
            self._log(f"Video loaded: {info.duration:.1f}s  {info.width}x{info.height}  {info.fps:.2f}fps")
        except Exception as e:
            QMessageBox.warning(self, "Error", f"Could not open video:\n{e}\n\nMake sure the file is a supported video format and is not corrupted.")

    @staticmethod
    def _img_to_pixmap(img: np.ndarray) -> QPixmap:
        h, w = img.shape[:2]
        rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        qt_img = QImage(rgb.data, w, h, w * 3, QImage.Format.Format_RGB888)
        return QPixmap.fromImage(qt_img.copy())

    def _on_seek(self, ts: float):
        if ts < 0 or self._api.get_video_info() is None:
            return
        self._pending_seek_ts = ts
        if not self._seek_coalesce.isActive():
            self._seek_coalesce.start(16)  # ~60 fps dispatch

    def _emit_pending_seek(self):
        if self._pending_seek_ts is None:
            return
        ts = self._pending_seek_ts
        self._pending_seek_ts = None
        info = self._api.get_video_info()
        self._preview_seeker.seek_requested.emit(ts, info.fps if info else 30.0)
        if self._pending_seek_ts is not None:
            self._seek_coalesce.start()

    def _on_preview_frame(self, qt_img: QImage):
        self._preview_source_height = qt_img.height()
        self.crop_widget.set_frame(QPixmap.fromImage(qt_img))
        self._preview_qimage = qt_img
        if (self.offset_cb.isChecked()
                and self.crop_mode_combo.currentData() == "auto"):
            self._refresh_preview_boundary(self._qimage_to_bgr(qt_img))

    @staticmethod
    def _qimage_to_bgr(qt_img: QImage) -> np.ndarray:
        img = qt_img.convertToFormat(QImage.Format.Format_RGB888)
        w, h = img.width(), img.height()
        stride = img.bytesPerLine()
        buf = np.frombuffer(img.constBits().asstring(stride * h), np.uint8)
        rgb = buf.reshape((h, stride))[:, : w * 3].reshape((h, w, 3))
        return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)

    def _on_crop_spin_changed(self, val: float):
        dbg(f"_on_crop_spin_changed: val={val}")
        self._api.update_config({"default_crop_ratio": val})
        self.crop_widget.set_ratio(val)
        if self._has_existing_score:
            self.crop_original_label.setText(
                f"(was {int(self._loaded_original_ratio * 100)}%)" if self._loaded_original_ratio else "")

    def _on_crop_mode_changed(self, _index: int):
        mode = self.crop_mode_combo.currentData()
        self._api.update_config({"boundary_mode": mode})
        self._refresh_preview_boundary(self._current_preview_frame())
        self._sync_crop_controls()

    def _on_offset_toggled(self, checked: bool):
        self._settings.setValue("show_top_offset_line", checked)
        self._refresh_preview_boundary(self._current_preview_frame())

    def _current_preview_frame(self) -> Optional[np.ndarray]:
        """The frame on screen, preferring the newest seek result."""
        if self._preview_qimage is not None:
            return self._qimage_to_bgr(self._preview_qimage)
        return self._preview_frame_bgr

    def _on_offset_dragged(self, px: int):
        full_px = int(round(int(px) * self._offset_scale()))
        self._api.update_config({"boundary_top_offset_px": full_px})
        self._sync_settings_top_offset(full_px)
        self._sync_top_line()

    def _refresh_preview_boundary(self, frame: Optional[np.ndarray]):
        """Detect the score band for the preview frame when the line is shown."""
        self._preview_frame_bgr = frame
        wanted = (self.offset_cb.isChecked()
                  and self.crop_mode_combo.currentData() == "auto")
        if wanted and frame is not None:
            self._preview_top_row, self._preview_boundary_row = \
                self._detect_preview_band(frame)
        else:
            self._preview_top_row = None
            self._preview_boundary_row = None
        self._sync_top_line()

    def _detect_preview_band(self, frame: np.ndarray):
        """Measured (top, bottom) of the score panel on this preview frame."""
        cfg = self._api.get_config()
        detector = BoundaryDetector(
            band_ratio=float(cfg.get("boundary_band_ratio", 0.05)),
            min_contrast=float(cfg.get("boundary_min_contrast", 12.0)),
            search_margin=float(cfg.get("boundary_search_margin", 0.05)),
            min_dark_mean=float(cfg.get("boundary_min_dark_mean", 140.0)),
            min_top_step=float(cfg.get("boundary_top_min_step", 35.0)),
            top_band_ratio=float(cfg.get("boundary_top_band_ratio", 0.04)),
        )
        try:
            bottom = detector.redetect(frame)
            return detector.top_row, bottom
        except Exception as e:
            dbg(f"preview boundary detection failed: {e}")
            return None, None

    def _sync_top_line(self):
        cfg = self._api.get_config()
        scale = self._offset_scale()
        full_top_offset = int(cfg.get("boundary_top_offset_px", 0))
        self.crop_widget.set_top_state(
            top_row=self._preview_top_row,
            top_offset_px=int(round(full_top_offset / scale)),
            boundary_row=self._preview_boundary_row,
            bottom_offset_px=int(round(int(cfg.get("boundary_offset_px", 0)) / scale)),
            margin_ratio=float(cfg.get("boundary_offset_ratio", 0.02)),
            label_offset_px=full_top_offset,
        )
        visible = (self.offset_cb.isChecked()
                   and self.crop_mode_combo.currentData() == "auto")
        self.crop_widget.set_top_visible(visible)

    def _extraction_frame_height(self, info, preview_path: str) -> int:
        """Height of the frame the crop will run on (saved photos, else main video)."""
        if self._api.get_page_count():
            return int(self._api.get_page(0).image.shape[0])
        original = getattr(self._api, "_original_video_path", None)
        if original and os.path.exists(original) and original != preview_path:
            probe = cv2.VideoCapture(original)
            if probe.isOpened():
                height = int(probe.get(cv2.CAP_PROP_FRAME_HEIGHT))
                probe.release()
                if height > 0:
                    return height
        return int(info.height)

    def _offset_scale(self) -> float:
        """Preview rows -> page rows (the 640p scan is smaller than the page)."""
        if self._page_frame_height > 0 and self._preview_source_height > 0:
            return self._page_frame_height / self._preview_source_height
        return 1.0

    def _sync_settings_top_offset(self, px: int):
        """Keep Settings' Auto-crop top spin in step with a dragged line."""
        tab = getattr(self.window(), "config_tab", None)
        if tab is None:
            return
        spin = tab.crop_top_offset
        spin.blockSignals(True)
        spin.setValue(int(px))
        spin.blockSignals(False)

    def sync_offset_preview(self):
        """Re-read the offset after Settings changed the Auto-crop value."""
        self._sync_top_line()

    def _sync_crop_controls(self):
        mode = self.crop_mode_combo.currentData()
        manual = mode == "manual"
        self.crop_ratio_label.setVisible(manual)
        self.crop_spin.setVisible(manual)
        self.crop_spin.setEnabled(manual)
        self.crop_widget.set_editable(manual)
        self.offset_cb.setEnabled(mode == "auto")
        self._sync_top_line()

    def _load_crop_controls(self):
        cfg = self._api.get_config()
        mode = cfg.get("boundary_mode", "auto")
        idx = self.crop_mode_combo.findData(mode)
        self.crop_mode_combo.blockSignals(True)
        self.crop_mode_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self.crop_mode_combo.blockSignals(False)
        self.crop_spin.setValue(cfg.get("default_crop_ratio", 0.35))
        self._sync_crop_controls()

    def _on_reextract(self):
        dbg("_on_reextract")
        if self._busy:
            return
        page_count = self._api.get_page_count()
        pages = "page" if page_count == 1 else "pages"
        if not self._confirm(
            "Extract this score again?",
            f"Replace the {page_count} saved {pages}?",
            "Your saved pages and PDF will be replaced after you review "
            "the new pages.",
            "Replace pages",
            "danger",
        ):
            return
        self._reextract_mode = True
        try:
            self._start_extraction()
        finally:
            self._reextract_mode = False

    # ── State management ──

    def _on_welcome_dismissed(self):
        self._welcome_seen = True

    def _set_status(self, text: str, peak: bool = False):
        self.status_label.setText(text)
        if peak != self._peak_style:
            _set_widget_class(self.status_label, "count" if peak else "muted")
            self._peak_style = peak

    def _on_log_toggled(self, checked: bool):
        self.log_edit.setVisible(checked)
        # While the log can push the form into scrolling, keep the bar in place
        # so resizing never shifts the form sideways by its width.
        self._scroll.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOn if checked
            else Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.log_toggle_btn.setText("Hide log" if checked else "Show log")
        _fit_button_width(self.log_toggle_btn)

    def _show_log(self, show: bool = True):
        self.log_toggle_btn.setChecked(show)

    def _update_state(self):
        has_project = bool(self.project_edit.text().strip())
        has_video = bool(self._video_path and os.path.exists(self._video_path))
        has_pages = self._api.get_page_count() > 0
        included = self._api.get_included_page_count() if has_pages else 0
        has_pdf = bool(self._completed_pdf_path
                       and os.path.exists(self._completed_pdf_path))

        dbg(f"_update_state: busy={self._busy}, cancellable={self._busy_cancellable}, "
            f"has_existing={self._has_existing_score}, has_pages={has_pages}, "
            f"included={included}, has_project={has_project}, has_video={has_video}, "
            f"has_pdf={has_pdf}, sending_tg={self._sending_telegram}")

        for button in (self.reextract_btn, self.extract_btn, self.generate_btn,
                       self.review_btn, self.open_pdf_btn, self.telegram_btn,
                       self.cancel_btn):
            button.setVisible(False)

        self.extract_btn.setText("Start Extraction")

        if self._busy:
            if self._busy_cancellable:
                self.cancel_btn.setVisible(True)
                self.cancel_btn.setEnabled(True)
        elif has_pages:
            self.reextract_btn.setVisible(True)
            self.reextract_btn.setEnabled(has_video)
            self.reextract_btn.setToolTip(
                "" if has_video else "Choose a video to re-extract this score")

            self.review_btn.setVisible(True)
            self.review_btn.setEnabled(True)

            self.generate_btn.setVisible(True)
            self.generate_btn.setText("Rebuild PDF")
            can_generate = (has_project and included > 0
                            and not self._sending_telegram)
            self.generate_btn.setEnabled(can_generate)
            self.generate_btn.setToolTip(
                "Wait for the Telegram send to finish."
                if self._sending_telegram else
                "" if can_generate else
                "Enter a score name and include at least one page.")

            self.open_pdf_btn.setVisible(has_pdf)
            self.open_pdf_btn.setEnabled(has_pdf)

            self.telegram_btn.setVisible(has_pdf)
            self.telegram_btn.setEnabled(has_pdf and not self._sending_telegram)
            self.telegram_btn.setToolTip(
                "Sending…" if self._sending_telegram else "")

            total = self._api.get_page_count()
            if included == 0:
                self._set_status(
                    "No pages included — restore a page from Trash or mark one "
                    "Keep to generate a PDF")
            elif has_pdf:
                self._set_status(
                    "Score ready — open the PDF or send it to Telegram")
            elif self._has_existing_score:
                self._set_status(
                    f"Loaded {total} pages — review, generate PDF, or re-extract")
            else:
                self._set_status(
                    f"Review complete — {included} of {total} pages included. "
                    "Use Rebuild PDF when ready.")
        elif has_project and has_video:
            self.extract_btn.setVisible(True)
            self.extract_btn.setEnabled(True)
            self._set_status("Ready \u2014 start extraction")
        else:
            self.extract_btn.setVisible(True)
            self.extract_btn.setEnabled(False)
            if not has_video:
                self._set_status("Choose a video to extract your score")
            elif not has_project:
                self._set_status("Enter a score name")
            else:
                self._set_status("Ready")

        self._tick_busy_clock()

    def _confirm(self, title: str, text: str, informative: str,
                 primary_text: str, primary_class: str = "danger") -> bool:
        """One hierarchy for confirmation dialogs: primary action vs Cancel."""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.NoIcon)
        box.setWindowTitle(title)
        box.setText(text)
        if informative:
            box.setInformativeText(informative)
        primary = box.addButton(
            primary_text, QMessageBox.ButtonRole.AcceptRole)
        cancel = box.addButton(
            "Cancel", QMessageBox.ButtonRole.RejectRole)
        if primary_class:
            _set_widget_class(primary, primary_class)
        _set_widget_class(cancel, "secondary")
        box.setDefaultButton(cancel)
        box.exec()
        return box.clickedButton() is primary

    def _ask_replace_pages(self, project: str, count: int) -> bool:
        pages = "page" if count == 1 else "pages"
        return self._confirm(
            "Score already saved",
            f"\u201c{project}\u201d already has {count} saved {pages}.",
            "Extracting again replaces those page images. The PDF is "
            "rebuilt after you review the new pages.",
            "Replace pages",
            "danger",
        )

    def _backup_existing_photos(self, project_dir: str) -> None:
        """Move the current photos aside so a failed run can restore them."""
        photos = Path(project_dir) / "photos"
        backup = Path(project_dir) / "photos.rextract-backup"
        if backup.exists():
            if not photos.is_dir() or not any(photos.glob("page_*_merged.png")):
                shutil.rmtree(photos, ignore_errors=True)
                backup.rename(photos)
            else:
                shutil.rmtree(backup, ignore_errors=True)
        if not photos.is_dir():
            self._photos_backup = None
            return
        photos.rename(backup)
        self._photos_backup = str(backup)

    def _finish_photos_backup(self, restore: bool) -> None:
        backup = self._photos_backup
        if not backup:
            return
        backup_path = Path(backup)
        photos = backup_path.parent / "photos"
        if restore:
            shutil.rmtree(photos, ignore_errors=True)
            if backup_path.exists():
                backup_path.rename(photos)
        else:
            shutil.rmtree(backup_path, ignore_errors=True)
        self._photos_backup = None

    def _restore_previous_pdf(self) -> None:
        previous = self._pre_extraction_pdf
        self._pre_extraction_pdf = None
        if previous and os.path.exists(previous):
            self._completed_pdf_path = previous

    def _start_extraction(self):
        dbg("_start_extraction")
        if self._busy:
            return
        video_path = self._video_path
        if not video_path or not os.path.exists(video_path):
            QMessageBox.warning(self, "No video selected", "Choose a video file first.")
            return

        project = self.project_edit.text().strip()
        if not project:
            QMessageBox.warning(self, "No score name", "Enter a score name.")
            return

        project_dir = self.get_project_dir()
        if project_dir and len(project_dir) > 220:
            QMessageBox.warning(
                self, "Path Too Long",
                "The score path is too long for Windows (near the 260-character "
                "limit).\n\nUse a shorter score name or move the output folder to a "
                "shorter location.\n\n"
                f"Score path:\n{project_dir}",
            )
            return

        project_dir = self.get_project_dir()
        photos_dir = Path(project_dir) / "photos"
        if photos_dir.is_dir() and not self._reextract_mode:
            existing = sorted(photos_dir.glob("page_*_merged.png"))
            if existing and not self._ask_replace_pages(project, len(existing)):
                return

        # Keep the old pages aside until the new extraction succeeds. A
        # cancel or failure must not destroy the existing score.
        preserve_existing = os.path.isdir(project_dir)
        if preserve_existing:
            try:
                self._backup_existing_photos(project_dir)
            except OSError as e:
                QMessageBox.warning(
                    self, "Could not protect the saved pages",
                    f"The existing pages could not be moved aside:\n{e}")
                return

        main_win = self.window()
        if hasattr(main_win, 'config_tab'):
            main_win.config_tab.apply_to_api()
        self._api.update_config({
            "default_crop_ratio": self.crop_spin.value(),
            "boundary_mode": self.crop_mode_combo.currentData(),
        })

        start_time = self.seek_bar.get_start()
        end_time = self.seek_bar.get_end()
        video_duration = self._video_duration if hasattr(self, '_video_duration') else 0.0
        end_offset = max(0.0, video_duration - end_time) if video_duration > 0 else 0.0
        no_ocr = (self._api.get_config().get("ocr_confidence_threshold", 40) == 0)

        self._pre_extraction_pdf = self._completed_pdf_path
        self._completed_pdf_path = None
        self._busy_cancellable = True
        self._busy = True
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.log_edit.clear()
        self.page_badge.setText("")
        self._set_status("Extracting…")
        self._watchdog.start(300000)  # 5 min safety timeout
        self._update_state()

        try:
            self._api.start_extraction(
            video_path=video_path,
            no_ocr=no_ocr,
            start_time=start_time,
            end_offset=end_offset,
            output_folder=self._parent_dir,
            score_name=project,
            dedup_mode=self.dedup_combo.currentData(),
            preserve_existing=preserve_existing,
        )
        except RuntimeError as e:
            self._finish_photos_backup(restore=True)
            self._restore_previous_pdf()
            QMessageBox.warning(self, "Error", str(e))
            self._reset_ui()

    def _generate_pdf(self, auto: bool = False):
        dbg(f"_generate_pdf: auto={auto}")
        if self._busy or self._sending_telegram:
            return
        output_path = self.get_output_path()
        if not output_path:
            QMessageBox.warning(self, "No score name", "Enter a score name.")
            return
        if self._api.get_included_page_count() == 0:
            QMessageBox.warning(
                self, "No Pages Included",
                "No pages are included in the PDF.\n\n"
                "Open Review Pages, restore a page from Trash, or mark a page "
                "as Keep, then generate the PDF.")
            self._update_state()
            return

        main_win = self.window()
        if hasattr(main_win, 'config_tab'):
            main_win.config_tab.apply_to_api()

        self._api.update_config({
            "default_crop_ratio": self.crop_spin.value(),
            "boundary_mode": self.crop_mode_combo.currentData(),
        })

        pdf_name = self.pdf_name_edit.text().strip()
        title = pdf_name if pdf_name else None

        self._completed_pdf_path = None
        self._busy_cancellable = False
        self._busy = True
        self._pdf_auto = auto
        self._pdf_rebuild_pending = False
        # No page-by-page PDF progress exists; keep the bar moving instead.
        self.progress_bar.setRange(0, 0)
        self.progress_bar.setValue(0)
        self.log_edit.clear()
        self._set_status("Rebuilding PDF…" if auto else "Generating PDF…")
        self._update_state()

        try:
            self._api.generate_pdf(output_path, title=title)
        except RuntimeError as e:
            self._pdf_auto = False
            QMessageBox.warning(self, "Error", str(e))
            self._reset_ui()

    def _cancel(self):
        if self._busy and self._busy_cancellable:
            self._watchdog.stop()
            self._api.cancel_extraction()
            self._log("Cancelling…")

    def _on_watchdog_timeout(self):
        self._log("[Timeout] Extraction stalled — forcing reset")
        self._api.cancel_extraction()
        self._reset_ui()

    def _open_pdf(self):
        path = self._completed_pdf_path
        if not path or not os.path.exists(path):
            self._completed_pdf_path = None
            self._update_state()
            QMessageBox.warning(
                self, "Open PDF",
                "The PDF file is missing. Generate it again.")
            return
        try:
            os.startfile(path)
        except Exception as e:
            QMessageBox.warning(self, "Error", f"Could not open PDF:\n{e}")

    def _send_to_telegram(self):
        pdf_path = self._completed_pdf_path
        if not pdf_path or not os.path.exists(pdf_path):
            self._completed_pdf_path = None
            self._update_state()
            QMessageBox.warning(
                self, "Telegram",
                "The PDF file is missing. Generate it again.")
            return
        token = str(self._settings.value("telegram_token", "") or "").strip()
        chat_id = str(self._settings.value("telegram_chat_id", "") or "").strip()
        if not token or not chat_id:
            QMessageBox.information(
                self, "Telegram",
                "Set up your Telegram bot in Settings first.\n\n"
                "Create a bot with @BotFather, open it in Telegram and press "
                "Start, then click Detect chat.")
            main_win = self.window()
            if hasattr(main_win, "tabs") and hasattr(main_win, "config_tab"):
                main_win.tabs.setCurrentWidget(main_win.config_tab)
            return
        self._sending_telegram = True
        self._update_state()
        self._set_status("Sending to Telegram…", peak=True)
        try:
            self._api.send_pdf_to_telegram(
                pdf_path, token, chat_id, self._review_title())
        except RuntimeError as e:
            self.on_telegram_failed(str(e))

    def on_telegram_sent(self, chat_id: str):
        if not self._sending_telegram:
            return
        self._sending_telegram = False
        self._update_state()
        self._set_status("Sent to Telegram", peak=True)
        self._run_pending_pdf_rebuild()

    def on_telegram_failed(self, message: str):
        if not self._sending_telegram:
            return
        self._sending_telegram = False
        self._update_state()
        self._set_status("Telegram send failed")
        self._log(f"Telegram: {message}")
        QMessageBox.warning(
            self, "Telegram", f"Could not send the PDF.\n\n{message}")
        self._run_pending_pdf_rebuild()

    def _run_pending_pdf_rebuild(self):
        if not self._pdf_rebuild_pending:
            return
        self._pdf_rebuild_pending = False
        self._generate_pdf(auto=True)

    # ── Callbacks from MainWindow ──

    def _move_downloaded_videos(self):
        """Move downloaded videos into the score folder once the final name is known."""
        if not self._yt_video_paths:
            return
        project_dir = self.get_project_dir()
        if not project_dir:
            return
        try:
            # Release open capture handles so Windows allows the files to be moved
            self._preview_seeker.close()
            svc = self._api._video_service
            if svc is not None:
                svc.close()
            video_dir = Path(project_dir) / "video"
            video_dir.mkdir(parents=True, exist_ok=True)
            moved: dict[str, str] = {}
            for src in self._yt_video_paths:
                if not os.path.exists(src):
                    continue
                dst = video_dir / Path(src).name
                if not dst.exists():
                    shutil.move(src, str(dst))
                moved[src] = str(dst)
            if not moved:
                return
            # Point API + GUI paths at the moved files
            if self._api._original_video_path in moved:
                self._api._original_video_path = moved[self._api._original_video_path]
            info = self._api._video_info
            if info and info.path in moved:
                info.path = moved[info.path]
                self._video_path = info.path
                self._api._video_path = info.path
                self.video_path_edit.setText(info.path)
            self._yt_video_paths = []
            self._log(f"Video saved: {video_dir}")
        except Exception as e:
            self._log(f"  [Warn] Could not move downloaded video into project: {e}")

    def on_completed(self, page_count: int) -> None:
        """Finish extraction, then let the user review before generating."""
        dbg(f"on_completed: page_count={page_count}")
        if page_count == 0:
            self._finish_photos_backup(restore=True)
            self._restore_previous_pdf()
            self._log("No pages captured \u2014 check that the video contains visible sheet music and the crop region covers the score. Try lowering sensitivity in Settings.")
            self._reset_ui()
            return

        self._finish_photos_backup(restore=False)
        self._pre_extraction_pdf = None
        self._watchdog.stop()
        self._move_downloaded_videos()
        changed = self._review_before_save()
        self._finish_extraction()
        self._rebuild_after_review(changed)

    def _review_title(self) -> str:
        """The title the PDF will print: PDF name first, otherwise the project."""
        return self.pdf_name_edit.text().strip() or self.get_project_name()

    def _review_before_save(self) -> bool:
        """Show the pages as they will print before the PDF is made."""
        dialog = ReviewPagesDialog(self._api, self._review_title(), self)
        dialog.exec()
        return dialog.changed

    def _after_review(self):
        """Flags are already saved; reflect them on the main screen."""
        total = self._api.get_page_count()
        included = self._api.get_included_page_count()
        self.page_badge.setText(f"Pages: {included} included")
        self._log(f"Review: {included} of {total} pages included")

    def _finish_extraction(self):
        """Return to the main screen after extraction and review."""
        self._busy = False
        self._busy_cancellable = True
        self._reextract_mode = False
        self._has_existing_score = True
        self._watchdog.stop()
        self._after_review()
        self._update_state()

    def _apply_page_removals(self, removed: list[int]):
        """Drop pages from the score and their files from disk.

        Each page knows the file it was written to, so the file that goes with
        a removed page is the one that gets deleted - never another page's.
        """
        for idx in sorted(removed, reverse=True):
            try:
                self._api.remove_page(idx)
            except IndexError:
                pass
        self._log(f"Removed {len(removed)} page(s) — keeping {self._api.get_page_count()}")

    def _on_review_pages(self):
        if self._api.get_page_count() == 0:
            return
        dialog = ReviewPagesDialog(self._api, self._review_title(), self)
        dialog.exec()
        self._after_review()
        self._update_state()
        self._rebuild_after_review(dialog.changed)

    def _rebuild_after_review(self, pages_changed: bool):
        """Build the PDF after review, unless the existing one is still current."""
        if not self.project_edit.text().strip():
            return
        if self._api.get_included_page_count() == 0:
            return
        has_pdf = bool(self._completed_pdf_path
                       and os.path.exists(self._completed_pdf_path))
        if has_pdf and not pages_changed:
            return
        if self._sending_telegram:
            self._pdf_rebuild_pending = True
            self._set_status(
                "PDF update queued until the Telegram send finishes")
            return
        self._generate_pdf(auto=True)

    def on_pdf_completed(self, output_path: str, page_count: int):
        dbg(f"on_pdf_completed: page_count={page_count}, path={output_path}")
        auto = self._pdf_auto
        self._pdf_auto = False
        self._completed_pdf_path = output_path
        self._busy = False
        self._busy_cancellable = True
        self._watchdog.stop()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(100)
        self._update_state()
        self.page_badge.setText(f"Pages: {page_count}")
        if auto:
            self._set_status(f"PDF updated — {page_count} pages", peak=True)
            self._log(f"PDF rebuilt automatically: {output_path}")
        else:
            self._set_status(
                f"Score ready — {page_count} pages in the PDF", peak=True)
            self._log(f"PDF saved: {output_path}")
        self._refresh_completer()

    def on_cancelled(self):
        dbg("on_cancelled")
        self._finish_photos_backup(restore=True)
        self._restore_previous_pdf()
        self._log("Cancelled — no pages were captured")
        self._reset_ui()

    def on_cancelled_with_pages(self, page_count: int):
        dbg(f"on_cancelled_with_pages: {page_count}")
        self._finish_photos_backup(restore=False)
        self._pre_extraction_pdf = None
        self._watchdog.stop()
        self.page_badge.setText(f"Pages: {page_count}")
        self._log(f"Extraction cancelled — {page_count} page(s) captured")
        self._move_downloaded_videos()
        changed = self._review_before_save()
        self._finish_extraction()
        self._rebuild_after_review(changed)

    def on_error(self, message: str):
        dbg(f"on_error: {message}")
        self._finish_photos_backup(restore=True)
        self._restore_previous_pdf()
        self._log(f"[Error] {message}")
        self._show_log(True)
        if not self._busy:
            QMessageBox.critical(self, "Error", message)
        pdf_failed = message.startswith("PDF generation failed")
        if pdf_failed:
            self._pdf_auto = False
        self._reset_ui()
        lowered = message.lower()
        if pdf_failed:
            self._set_status(
                "PDF not updated — close the PDF and click Rebuild PDF")
        elif lowered.startswith("download cancelled"):
            self._set_status("Download cancelled")
        elif lowered.startswith("video download failed"):
            self._set_status(message.splitlines()[0])
        else:
            self._set_status(f"Failed — {message}")

    def on_page_detected(self, idx: int, png_bytes: bytes):
        dbg(f"on_page_detected: idx={idx}")
        self.page_badge.setText(f"Pages: {idx + 1}")

    def on_progress(self, phase: str, percent: float, detail: str):
        dbg(f"on_progress: phase={phase}, percent={percent:.0f}%, detail={detail}")
        self._tick_busy_clock()
        if phase == "generating_pdf":
            # PDF generation is not cancellable and has no page-by-page count:
            # keep the bar indeterminate and leave the watchdog off.
            if percent >= 100:
                self.progress_bar.setRange(0, 100)
                self.progress_bar.setValue(100)
            else:
                self.progress_bar.setRange(0, 0)
            if self._pdf_auto and percent < 100:
                self._set_status("Rebuilding PDF…")
            else:
                self._set_status(detail or "Generating PDF…")
            return
        self._watchdog.start(300000)
        if phase == "downloading":
            if percent >= 100:
                # The low-res scan copy downloads after the main file and
                # reports no percentage, so show a busy bar, not a frozen 100%.
                self.progress_bar.setRange(0, 0)
                self._set_status("Download finished \u2014 preparing the preview\u2026")
            else:
                self.progress_bar.setRange(0, 100)
                self.progress_bar.setValue(int(percent))
                self._set_status("Downloading video")
            return
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(int(percent))
        phase_text = phase.replace("_", " ").title()
        if detail:
            self._set_status(f"{phase_text}: {detail}")
        else:
            self._set_status(phase_text)

    def _tick_busy_clock(self):
        """Keep the elapsed clock moving so a quiet run still looks alive."""
        self.progress_bar.setTextVisible(self._busy or self.progress_bar.value() > 0)
        if not self._busy:
            self._elapsed_label.setVisible(False)
            return
        elapsed = self._api.get_extraction_state().elapsed_seconds
        self._elapsed_label.setVisible(True)
        self._elapsed_label.setText(f"{int(elapsed // 60)}:{int(elapsed % 60):02d}")

    def _reset_ui(self):
        dbg("_reset_ui")
        self._busy = False
        self._busy_cancellable = True
        self._reextract_mode = False
        self._watchdog.stop()
        self.page_badge.setText("")
        self.progress_bar.setRange(0, 100)
        self.download_btn.setEnabled(True)
        self.download_btn.setText("Download")
        self.yt_url_edit.setEnabled(True)
        self.quality_combo.setEnabled(True)
        self.browse_btn.setEnabled(True)
        self._update_state()

    def _log(self, msg: str):
        self.log_edit.append(msg)








# ── Main Window ──────────────────────────────────────────────────────

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Score Extractor — Piano Score Video to PDF")
        self.setMinimumSize(1040, 760)
        self.resize(1100, 780)
        self.setStyleSheet(
            STYLESHEET.replace("__CHECK_PLACEHOLDER__", CHECK_INDICATOR_PATH)
            .replace("__CHEVRON_PLACEHOLDER__", CHEVRON_PATH)
            .replace("__SPIN_UP_PLACEHOLDER__", SPIN_UP_PATH)
            .replace("__SPIN_DOWN_PLACEHOLDER__", SPIN_DOWN_PATH)
        )

        # Core API
        self.api = GuiApi()
        self.signals = ExtractionSignals()
        self.signals.wire(self.api)

        # Central widget
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(12, 12, 12, 12)

        # Tabs
        self.tabs = QTabWidget()
        self.extract_tab = ExtractTab(self.api)
        self.library_tab = LibraryTab(self.api, self.extract_tab.get_parent_dir)
        self.config_tab = ConfigTab(self.api)

        self.tabs.addTab(self.extract_tab, "Extract")
        self.tabs.addTab(self.library_tab, "Library")
        self.tabs.addTab(self.config_tab, "Settings")

        self.config_tab.set_projects_folder(self.extract_tab.get_parent_dir())

        main_layout.addWidget(self.tabs, 1)

        # ── Menu bar ──
        menu = self.menuBar()
        menu.setStyleSheet(f"""
            QMenuBar {{
                background: {BG};
                color: {INK};
                border-bottom: 1px solid {BORDER};
                padding: 2px 0;
                font-size: 13px;
            }}
            QMenuBar::item {{
                padding: 4px 10px;
                background: transparent;
            }}
            QMenuBar::item:selected {{
                background: {SURFACE2};
                border-radius: 4px;
            }}
            QMenu {{
                background: {SURFACE};
                border: 1px solid {BORDER2};
                border-radius: 4px;
                padding: 4px 0;
            }}
            QMenu::item {{
                padding: 6px 24px 6px 20px;
                color: {INK};
            }}
            QMenu::item:selected {{
                background: {SURFACE2};
            }}
            QMenu::item:disabled {{
                color: {MUTED};
            }}
            QMenu::separator {{
                height: 1px;
                background: {BORDER};
                margin: 4px 8px;
            }}
        """)

        file_menu = menu.addMenu("&File")
        open_video_action = QAction("&Open Video...\tCtrl+O", self)
        open_video_action.triggered.connect(self.extract_tab._browse_video)
        file_menu.addAction(open_video_action)

        library_action = QAction("Project &Library\tCtrl+L", self)
        library_action.triggered.connect(
            lambda: self.tabs.setCurrentWidget(self.library_tab))
        file_menu.addAction(library_action)

        file_menu.addSeparator()

        exit_action = QAction("E&xit\tAlt+F4", self)
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)

        extraction_menu = menu.addMenu("E&xtraction")
        start_action = QAction("&Start Extraction\tCtrl+E", self)
        start_action.triggered.connect(self.extract_tab._start_extraction)
        extraction_menu.addAction(start_action)

        cancel_action = QAction("&Cancel\tEscape", self)
        cancel_action.triggered.connect(self.extract_tab._cancel)
        extraction_menu.addAction(cancel_action)

        settings_action = QAction("&Settings...\tCtrl+,", self)
        settings_action.triggered.connect(
            lambda: self.tabs.setCurrentWidget(self.config_tab))
        extraction_menu.addAction(settings_action)

        help_menu = menu.addMenu("&Help")
        getting_started_action = QAction("&Getting Started\tF1", self)
        getting_started_action.triggered.connect(self._show_getting_started)
        help_menu.addAction(getting_started_action)

        shortcuts_action = QAction("&Keyboard Shortcuts", self)
        shortcuts_action.triggered.connect(self._show_shortcuts)
        help_menu.addAction(shortcuts_action)

        help_menu.addSeparator()

        about_action = QAction("&About Score Extractor", self)
        about_action.triggered.connect(self._show_about)
        help_menu.addAction(about_action)

        # ── Keyboard shortcuts (window-level) ──
        open_video_action.setShortcut("Ctrl+O")
        library_action.setShortcut("Ctrl+L")
        start_action.setShortcut("Ctrl+E")
        cancel_action.setShortcut("Escape")
        settings_action.setShortcut("Ctrl+,")
        getting_started_action.setShortcut("F1")

        # Status bar
        self.status_bar = self.statusBar()
        self.status_bar.setStyleSheet(f"color: {MUTED}; font-size: 12px;")
        self.status_bar.showMessage("Ready")

        # ── Connect signals ──
        self.signals.progress.connect(self._on_progress)
        self.signals.page_detected.connect(self._on_page_detected)
        self.signals.log.connect(self._on_log)
        self.signals.error.connect(self._on_error)
        self.signals.completed.connect(self._on_completed)
        self.signals.cancelled.connect(self._on_cancelled)
        self.signals.cancelled_with_pages.connect(self._on_cancelled_with_pages)
        self.signals.download_done.connect(self._on_yt_downloaded)
        self.signals.pdf_completed.connect(self.extract_tab.on_pdf_completed)
        self.signals.telegram_sent.connect(self.extract_tab.on_telegram_sent)
        self.signals.telegram_detected.connect(self.config_tab.on_telegram_detected)
        self.signals.telegram_failed.connect(self.extract_tab.on_telegram_failed)
        self.signals.telegram_failed.connect(self.config_tab.on_telegram_failed)

        self.library_tab.open_requested.connect(self._open_library_project)
        self.library_tab.project_deleted.connect(
            self._on_library_project_deleted)
        self.config_tab.projects_folder_changed.connect(
            self.extract_tab.set_parent_dir)

        self.tabs.currentChanged.connect(self._on_tab_changed)

    def _on_progress(self, phase: str, percent: float, detail: str):
        self.extract_tab.on_progress(phase, percent, detail)
        self.status_bar.showMessage(detail)

    def _on_page_detected(self, idx: int, png_bytes: bytes):
        self.extract_tab.on_page_detected(idx, png_bytes)

    def _on_log(self, message: str):
        self.extract_tab._log(message)

    def _on_error(self, message: str):
        self.extract_tab.on_error(message)

    def _on_completed(self, page_count: int):
        self.extract_tab.on_completed(page_count)
        score_dir = self.extract_tab.get_project_dir()
        self.api.open_debug_folder(score_dir)

    def _on_cancelled(self):
        self.extract_tab.on_cancelled()

    def _on_cancelled_with_pages(self, page_count: int):
        self.extract_tab.on_cancelled_with_pages(page_count)

    def _on_yt_downloaded(self, path: str):
        self.extract_tab._on_yt_download_completed(path)

    def _on_tab_changed(self, index: int):
        tab = self.tabs.widget(index)
        if tab is self.config_tab:
            self.config_tab.refresh_from_api()
        elif tab is self.extract_tab:
            self.extract_tab.sync_offset_preview()

    def _open_library_project(self, path: str):
        if self.extract_tab._load_existing_score(path):
            self.tabs.setCurrentWidget(self.extract_tab)
            self.status_bar.showMessage(f"Loaded {Path(path).name}")

    def _on_library_project_deleted(self, path: str):
        loaded = self.extract_tab.get_project_dir()
        if loaded and os.path.abspath(loaded) == os.path.abspath(path):
            self.extract_tab.project_edit.setText("")
            self.extract_tab._switch_to_new_project()

    def _show_getting_started(self):
        dlg = GettingStartedDialog(self)
        dlg.setStyleSheet(
            STYLESHEET.replace("__CHECK_PLACEHOLDER__", CHECK_INDICATOR_PATH)
            .replace("__CHEVRON_PLACEHOLDER__", CHEVRON_PATH)
            .replace("__SPIN_UP_PLACEHOLDER__", SPIN_UP_PATH)
            .replace("__SPIN_DOWN_PLACEHOLDER__", SPIN_DOWN_PATH)
        )
        dlg.exec()

    def _show_shortcuts(self):
        text = (
            "Ctrl+O          Open video file\n"
            "Ctrl+L          Project library\n"
            "Ctrl+E          Start extraction\n"
            "Ctrl+,          Open Settings\n"
            "Escape          Cancel extraction\n"
            "F1              Getting Started guide\n"
            "Ctrl+Tab        Switch tab\n"
            "Alt+F4          Exit"
        )
        QMessageBox.information(self, "Keyboard Shortcuts", text)

    def _show_about(self):
        QMessageBox.about(
            self, "About Score Extractor",
            "<h3>Score Extractor</h3>"
            "<p>Convert videos of page-turning sheet music into clean, "
            "printable PDFs.</p>"
            "<p>Built with PyQt6, OpenCV, and PaddleOCR.</p>"
            "<p><a href='https://github.com/anomalyco/Score_extractor'>"
            "github.com/anomalyco/Score_extractor</a></p>"
        )

    def closeEvent(self, event):
        seeker = self.extract_tab._preview_seeker
        thread = self.extract_tab._preview_thread
        seeker.close_requested.emit()
        thread.quit()
        if not thread.wait(6000):
            thread.terminate()
            thread.wait(1000)
        super().closeEvent(event)


# ── Entrypoint ───────────────────────────────────────────────────────

def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setApplicationName("Score Extractor")

    global CHECK_INDICATOR_PATH
    global CHEVRON_PATH
    global SPIN_UP_PATH
    global SPIN_DOWN_PATH
    CHECK_INDICATOR_PATH = _generate_check_pixmap()
    CHEVRON_PATH = _generate_chevron_pixmap()
    SPIN_UP_PATH = _generate_spin_arrow_pixmap(up=True)
    SPIN_DOWN_PATH = _generate_spin_arrow_pixmap(up=False)

    # Set app-wide font
    font = QFont("Segoe UI", 9)
    app.setFont(font)

    window = MainWindow()
    window.show()

    # ── Welcome dialog on first launch ──
    settings = QSettings("ScoreExtractor", "App")
    if not bool(settings.value("onboarding_welcome_seen", False)):
        welcome = WelcomeWidget(window)
        welcome.dismissed.connect(window.extract_tab._on_welcome_dismissed)
        welcome.setStyleSheet(
            window.styleSheet()
        )
        welcome.exec()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
