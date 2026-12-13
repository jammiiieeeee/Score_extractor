"""Visual regression tests for the GUI.

Captures screenshots at each workflow state and validates widget geometry
to catch layout issues like text overflow, overlapping elements, and
misaligned widgets.

Run with: python -m pytest tests/test_gui_visual.py -v
Screenshots are saved to tests/visual_output/ for AI analysis.
"""

import json
import os
import sys
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"

import pytest
from PyQt6.QtWidgets import QApplication, QComboBox, QGroupBox, QLabel, QWidget
from PyQt6.QtCore import Qt, QEvent, QPointF
from PyQt6.QtGui import QMouseEvent, QPixmap
import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import app_gui
from app_gui import MainWindow, ExtractTab, ConfigTab
from src.domain.models import Frame


@pytest.fixture(scope="session")
def qt_app():
    """Session-scoped QApplication for all visual tests."""
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    app.setStyle("Fusion")
    app.setApplicationName("Score Extractor Test")

    app_gui.CHECK_INDICATOR_PATH = app_gui._generate_check_pixmap()
    app_gui.CHEVRON_PATH = app_gui._generate_chevron_pixmap()
    app_gui.SPIN_UP_PATH = app_gui._generate_spin_arrow_pixmap(up=True)
    app_gui.SPIN_DOWN_PATH = app_gui._generate_spin_arrow_pixmap(up=False)

    from PyQt6.QtGui import QFont
    font = QFont("Segoe UI", 9)
    app.setFont(font)

    return app


@pytest.fixture
def window(qt_app, tmp_path):
    """Fresh MainWindow for each test."""
    w = MainWindow()
    w.show()
    qt_app.processEvents()
    yield w
    w.close()


def capture_widget(widget, output_dir: Path, name: str) -> Path:
    """Capture rendered widget as PNG for AI analysis."""
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / f"{name}.png"
    pixmap = widget.grab()
    pixmap.save(str(path))
    return path


def process_events():
    """Process Qt events using the application instance."""
    app = QApplication.instance()
    if app:
        app.processEvents()


def visible_layout_widgets(tab):
    """Direct children of the tab and its scroll content, in one coord space each."""
    widgets = []
    for parent in (tab, tab._content):
        for child in parent.children():
            if not isinstance(child, QWidget) or child is tab:
                continue
            if (child.isVisible() and child.width() > 0
                    and child.height() > 0):
                widgets.append(child)
    return widgets


def make_dummy_frames(n: int):
    """Create N dummy Frame objects for testing."""
    frames = []
    for i in range(n):
        img = np.zeros((100, 100, 3), dtype=np.uint8)
        img[:] = (i * 20) % 256
        frames.append(Frame(img, timestamp=float(i), index=i))
    return frames


class TestExtractTabLayout:
    """Validate ExtractTab widget geometry and layout."""

    def test_no_widget_overlaps(self, window, tmp_path):
        """Check that no visible layout siblings overlap each other."""
        tab = window.extract_tab
        visible_widgets = [(w, w.geometry()) for w in visible_layout_widgets(tab)]

        overlaps = []
        for i, (w1, r1) in enumerate(visible_widgets):
            for w2, r2 in visible_widgets[i+1:]:
                if w1.parentWidget() is not w2.parentWidget():
                    continue
                if r1.intersects(r2):
                    name1 = w1.objectName() or w1.__class__.__name__
                    name2 = w2.objectName() or w2.__class__.__name__
                    if name1 != name2:
                        overlaps.append(f"{name1} intersects {name2}")

        if overlaps:
            screenshot = capture_widget(window, tmp_path, "overlap_detection")
            pytest.fail(
                f"Found {len(overlaps)} widget overlaps:\n" +
                "\n".join(overlaps[:10]) +
                f"\nScreenshot saved to: {screenshot}"
            )

    def test_initial_state_layout(self, window, tmp_path):
        """Verify the current initial state shows correctly without overflow."""
        tab = window.extract_tab
        tab._has_existing_score = False
        tab._video_path = None
        tab._update_state()
        process_events()

        screenshot = capture_widget(window, tmp_path, "state_initial")

        assert tab.status_label.isVisible(), "Status label should be visible"
        assert tab.crop_widget.isVisible(), "Crop widget should be visible"
        assert tab.seek_bar.isVisible(), "Seek bar should be visible"
        assert tab._scroll.isVisible(), "Scroll area should be visible"

    def test_video_loaded_state(self, window, tmp_path):
        """Verify state after video is loaded."""
        tab = window.extract_tab
        dummy_video = tmp_path / "dummy.mp4"
        dummy_video.write_bytes(b"dummy")
        tab._video_path = str(dummy_video)
        tab.project_edit.setText("TestScore")
        tab._update_state()
        process_events()

        screenshot = capture_widget(window, tmp_path, "state_video_loaded")

        assert tab.extract_btn.isVisible(), "Extract button should be visible"
        if not tab.extract_btn.isEnabled():
            screenshot = capture_widget(window, tmp_path, "state_video_loaded_disabled")
            pytest.fail(
                f"Extract button should be enabled when video and project are set. "
                f"Screenshot: {screenshot}"
            )

    def test_busy_state(self, window, tmp_path):
        """Verify state during extraction."""
        tab = window.extract_tab
        tab._busy = True
        tab._update_state()
        process_events()

        screenshot = capture_widget(window, tmp_path, "state_busy")

        assert tab.cancel_btn.isVisible(), "Cancel button should be visible"
        assert tab.cancel_btn.isEnabled(), "Cancel button should be enabled"
        assert not tab.extract_btn.isVisible(), "Extract button should be hidden"

    def test_completion_state(self, window, tmp_path):
        """Verify state after extraction completes."""
        tab = window.extract_tab
        tab._busy = False
        tab._has_existing_score = True
        tab._api.set_pages(make_dummy_frames(5))
        tab._update_state()
        process_events()

        screenshot = capture_widget(window, tmp_path, "state_completion")

        assert tab.generate_btn.isVisible(), "Generate button should be visible"
        assert tab.review_btn.isVisible(), "Review button should be visible"
        assert tab.reextract_btn.isVisible(), "Re-extract button should be visible"

    def test_pdf_ready_state(self, window, tmp_path):
        """Verify state after PDF is generated."""
        tab = window.extract_tab
        tab._busy = False
        tab._peak_style = True
        tab._api.set_pages(make_dummy_frames(10))
        pdf = tmp_path / "Score.pdf"
        pdf.write_bytes(b"%PDF-1.4")
        tab.on_pdf_completed(str(pdf), 10)
        process_events()

        screenshot = capture_widget(window, tmp_path, "state_pdf_ready")

        assert tab.open_pdf_btn.isVisible(), "Open PDF button should be visible"
        assert tab.review_btn.isVisible(), "Review button should be visible"


class TestLabelOverflow:
    """Check that label text fits within widget bounds."""

    def test_status_label_fits(self, window, tmp_path):
        """Status label should not overflow with long text."""
        tab = window.extract_tab

        long_text = "This is a very long status message that should wrap properly"
        tab._set_status(long_text)
        process_events()

        screenshot = capture_widget(tab.status_label, tmp_path, "status_label_long")

        metrics = tab.status_label.fontMetrics()
        text_width = metrics.horizontalAdvance(long_text)
        label_width = tab.status_label.width()

        if tab.status_label.wordWrap():
            return

        if text_width > label_width:
            pytest.fail(
                f"Status label text ({text_width}px) wider than widget ({label_width}px). "
                f"Screenshot: {screenshot}"
            )

    def test_page_badge_fits(self, window, tmp_path):
        """Page badge should accommodate page count text."""
        tab = window.extract_tab

        tab.page_badge.setText("Pages: 999")
        process_events()

        screenshot = capture_widget(tab.page_badge, tmp_path, "page_badge")

        metrics = tab.page_badge.fontMetrics()
        text_width = metrics.horizontalAdvance("Pages: 999")
        badge_width = tab.page_badge.width()

        if text_width > badge_width:
            pytest.fail(
                f"Page badge text ({text_width}px) wider than widget ({badge_width}px). "
                f"Screenshot: {screenshot}"
            )

    def test_elapsed_label_fits(self, window, tmp_path):
        """Elapsed time label should fit time text."""
        tab = window.extract_tab

        tab._elapsed_label.setText("02:34:56")
        tab._elapsed_label.setVisible(True)
        process_events()

        screenshot = capture_widget(tab._elapsed_label, tmp_path, "elapsed_label")

        metrics = tab._elapsed_label.fontMetrics()
        text_width = metrics.horizontalAdvance("02:34:56")
        label_width = tab._elapsed_label.width()

        if text_width > label_width:
            pytest.fail(
                f"Elapsed label text ({text_width}px) wider than widget ({label_width}px). "
                f"Screenshot: {screenshot}"
            )

    def test_button_labels_fit(self, window, tmp_path):
        """All action buttons should fit their labels."""
        tab = window.extract_tab

        buttons = [
            (tab.extract_btn, "Start Extraction"),
            (tab.generate_btn, "Generate PDF"),
            (tab.review_btn, "Review Pages"),
            (tab.open_pdf_btn, "Open PDF"),
            (tab.cancel_btn, "Cancel"),
            (tab.reextract_btn, "Re-extract"),
        ]

        for btn, label in buttons:
            btn.setText(label)
            process_events()

            metrics = btn.fontMetrics()
            text_width = metrics.horizontalAdvance(label)

            btn_width = btn.width()
            contents_margins = btn.contentsMargins()
            available_width = btn_width - contents_margins.left() - contents_margins.right()

            if text_width > available_width:
                screenshot = capture_widget(btn, tmp_path, f"button_{btn.objectName()}")
                pytest.fail(
                    f"Button '{label}' text ({text_width}px) wider than available space "
                    f"({available_width}px). Screenshot: {screenshot}"
                )


class TestConfigTabLayout:
    """Validate ConfigTab widget geometry."""

    def test_basic_mode_layout(self, window, tmp_path):
        """Verify basic settings mode renders correctly."""
        tab = window.config_tab
        tab._set_mode("basic")
        window.tabs.setCurrentWidget(window.config_tab)
        process_events()

        screenshot = capture_widget(window, tmp_path, "config_basic_mode")

        assert tab.basic_widget.isVisible(), "Basic widget should be visible"
        assert not tab.advanced_widget.isVisible(), "Advanced widget should be hidden"

    def test_advanced_mode_layout(self, window, tmp_path):
        """Verify advanced settings mode renders correctly."""
        tab = window.config_tab
        tab._set_mode("advanced")
        window.tabs.setCurrentWidget(window.config_tab)
        process_events()

        screenshot = capture_widget(window, tmp_path, "config_advanced_mode")

        assert not tab.basic_widget.isVisible(), "Basic widget should be hidden"
        assert tab.advanced_widget.isVisible(), "Advanced widget should be visible"

    def test_advanced_groups_follow_frequency_order(self, window):
        tab = window.config_tab
        tab._set_mode("advanced")
        process_events()

        titles = [group.title() for group in tab.advanced_widget.findChildren(QGroupBox)]
        assert titles == [
            "Capture timing",
            "Duplicate matching",
            "Auto-crop",
            "Detection fine tuning",
            "Diagnostics",
        ]

    def test_crop_offset_lives_in_advanced_and_persists(self, window):
        tab = window.config_tab
        tab._set_mode("advanced")

        assert tab.advanced_widget.isAncestorOf(tab.crop_offset)

        tab.crop_offset.setValue(12)
        assert window.api.get_config()["boundary_offset_px"] == 12

        window.api.update_config({"boundary_offset_px": -8})
        tab.refresh_from_api()
        assert tab.crop_offset.value() == -8

    def test_basic_mode_has_only_common_settings(self, window):
        """Basic holds sensitivity, blank threshold and OCR; no format profiles."""
        tab = window.config_tab
        tab._set_mode("basic")
        process_events()

        assert tab.basic_widget.isAncestorOf(tab.sensitivity)
        assert tab.basic_widget.isAncestorOf(tab.blank_std)
        assert tab.basic_widget.isAncestorOf(tab.ocr_enabled)

        labels = {label.text() for label in tab.basic_widget.findChildren(QLabel)}
        assert "Page change sensitivity:" in labels
        assert "Blank page threshold:" in labels

        assert tab.basic_widget.findChildren(QComboBox) == []
        assert tab.advanced_widget.findChildren(QComboBox) == []


class TestExtractLayout:
    """Validate the refined Extract tab order and PDF mirror rules."""

    def test_pdf_name_sits_between_project_and_preview(self, window):
        tab = window.extract_tab
        window.show()
        process_events()

        assert tab.project_edit.geometry().y() < tab.pdf_name_edit.geometry().y()
        assert tab.pdf_name_edit.geometry().y() < tab.crop_widget.geometry().y()
        assert not hasattr(tab, "config_btn")
        assert not hasattr(tab, "crop_offset_spin")

    def test_status_sits_below_seek_bar_and_above_progress(self, window):
        tab = window.extract_tab
        window.show()
        process_events()

        assert tab.seek_bar.geometry().y() < tab.status_label.geometry().y()
        assert tab.status_label.geometry().y() < tab.progress_bar.geometry().y()

    def test_progress_bar_is_visible_at_default_size(self, window):
        window.resize(1100, 780)
        process_events()
        tab = window.extract_tab

        assert tab.progress_bar.isVisible(), "Progress bar should be visible"
        assert tab.progress_bar.geometry().bottom() <= tab.height(), (
            "Progress bar is pinned below the visible tab area")

    def test_progress_bar_keeps_full_width_when_badge_and_clock_show(self, window):
        """Page badge and run clock sit on the status line, not beside the bar."""
        window.show()
        process_events()
        tab = window.extract_tab

        tab.page_badge.setText("")
        tab._elapsed_label.setVisible(False)
        process_events()
        idle_width = tab.progress_bar.width()

        tab.page_badge.setText("Pages: 12")
        tab._elapsed_label.setText("12:34")
        tab._elapsed_label.setVisible(True)
        process_events()

        assert tab.progress_bar.width() == idle_width

    def test_finishing_download_shows_a_busy_bar(self, window):
        """After 100% the scan copy is still coming: show motion, not a frozen bar."""
        tab = window.extract_tab
        tab._busy = True
        try:
            tab.on_progress("downloading", 100, "100% downloaded")
            assert tab.progress_bar.maximum() == 0, "Expected an indeterminate bar"
            assert "Download finished" in tab.status_label.text()

            tab.on_progress("downloading", 42, "42% downloaded")
            assert tab.progress_bar.maximum() == 100
            assert tab.progress_bar.value() == 42
            assert tab.status_label.text() == "Downloading video"
        finally:
            tab._busy = False
            tab._watchdog.stop()
            tab.progress_bar.setRange(0, 100)

    def test_every_combo_fits_its_longest_item(self, window):
        combos = window.findChildren(QComboBox)
        assert combos

        for combo in combos:
            metrics = combo.fontMetrics()
            widest = max(
                metrics.horizontalAdvance(combo.itemText(i))
                for i in range(combo.count())
            )
            assert combo.minimumWidth() >= widest + 40, (
                f"Combo {combo.currentText()!r} is too narrow for its options")

    def test_loading_saved_score_keeps_the_settings_offset(self, window, tmp_path):
        score_dir = tmp_path / "OffsetScore"
        photos = score_dir / "photos"
        photos.mkdir(parents=True)
        cv2.imwrite(
            str(photos / "page_001_merged.png"),
            np.full((100, 100, 3), 200, dtype=np.uint8),
        )
        (score_dir / "metadata.json").write_text(json.dumps({
            "score_name": "OffsetScore",
            "crop_ratio": 0.4,
            "boundary_mode": "auto",
            "boundary_offset_px": 37,
        }), encoding="utf-8")

        window.api.update_config({"boundary_offset_px": 0})
        window.config_tab.refresh_from_api()
        window.extract_tab._load_existing_score(str(score_dir))

        assert window.config_tab.crop_offset.value() == 37
        window.config_tab.apply_to_api()
        assert window.api.get_config()["boundary_offset_px"] == 37

    def test_loading_saved_score_adopts_its_pdf(self, window, tmp_path):
        score_dir = tmp_path / "PdfScore"
        photos = score_dir / "photos"
        photos.mkdir(parents=True)
        cv2.imwrite(
            str(photos / "page_001_merged.png"),
            np.full((100, 100, 3), 200, dtype=np.uint8),
        )
        pdf = score_dir / "PdfScore.pdf"
        pdf.write_bytes(b"%PDF-1.4")

        assert window.extract_tab._load_existing_score(str(score_dir))

        assert window.extract_tab._completed_pdf_path == str(pdf)
        assert not window.extract_tab.open_pdf_btn.isHidden()
        assert not window.extract_tab.telegram_btn.isHidden()

    def test_log_starts_hidden_and_toggles(self, window):
        tab = window.extract_tab
        assert not tab.log_edit.isVisible()
        assert tab.log_toggle_btn.text() == "Show log"

        tab.log_toggle_btn.click()
        assert tab.log_edit.isVisible()
        assert tab.log_toggle_btn.text() == "Hide log"

        tab.log_toggle_btn.click()
        assert not tab.log_edit.isVisible()

    def test_error_opens_the_log(self, window):
        tab = window.extract_tab
        tab._busy = True
        tab.on_error("boom")

        assert tab.log_edit.isVisible()
        assert "[Error] boom" in tab.log_edit.toPlainText()

    def test_opening_the_log_keeps_the_status_row_short(self, window):
        tab = window.extract_tab

        before = tab.status_label.height()
        tab.log_toggle_btn.click()
        process_events()

        # The log takes its 140px from the preview, not by stretching the
        # status row into a tall band.
        assert tab.status_label.height() == before

    def test_log_reserves_the_scrollbar_width(self, window):
        """Resizing with the log open must not shift the form by 8px."""
        tab = window.extract_tab

        tab.log_toggle_btn.click()
        process_events()

        assert tab._scroll.verticalScrollBarPolicy() == (
            Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        assert tab._scroll.verticalScrollBar().isVisible()

    def test_pdf_name_follows_project_until_edited(self, window):
        tab = window.extract_tab
        tab.project_edit.setText("Sonata")
        assert tab.pdf_name_edit.text() == "Sonata"

        tab.pdf_name_edit.setText("Printed")
        tab.project_edit.setText("Etude")
        assert tab.pdf_name_edit.text() == "Printed"

        tab.pdf_name_edit.setText("")
        assert tab.pdf_name_edit.text() == "Etude"


class TestFullWorkflow:
    """Drive through complete extraction workflow and capture each state."""

    def test_complete_workflow_visual(self, window, tmp_path):
        """Simulate full workflow and capture screenshots at each step."""
        tab = window.extract_tab
        output_dir = tmp_path / "workflow"

        screenshots = []

        tab._update_state()
        process_events()
        screenshots.append(capture_widget(window, output_dir, "01_initial"))

        dummy_video = tmp_path / "test_video.mp4"
        dummy_video.write_bytes(b"dummy")
        tab._video_path = str(dummy_video)
        tab.project_edit.setText("TestScore")
        tab._update_state()
        process_events()
        screenshots.append(capture_widget(window, output_dir, "02_ready"))

        tab._busy = True
        tab.progress_bar.setValue(25)
        tab._set_status("Extracting...")
        tab._update_state()
        process_events()
        screenshots.append(capture_widget(window, output_dir, "03_extracting_25"))

        tab.progress_bar.setValue(50)
        tab.page_badge.setText("Pages: 3")
        process_events()
        screenshots.append(capture_widget(window, output_dir, "04_extracting_50"))

        tab.progress_bar.setValue(100)
        process_events()
        screenshots.append(capture_widget(window, output_dir, "05_extracting_100"))

        tab._busy = False
        tab._has_existing_score = True
        tab._api.set_pages(make_dummy_frames(10))
        tab._update_state()
        process_events()
        screenshots.append(capture_widget(window, output_dir, "06_completed"))

        tab._peak_style = True
        pdf = tmp_path / "TestScore.pdf"
        pdf.write_bytes(b"%PDF-1.4")
        tab.on_pdf_completed(str(pdf), 10)
        process_events()
        screenshots.append(capture_widget(window, output_dir, "07_pdf_ready"))

        summary = "\n".join(f"  - {s.name}" for s in screenshots)
        print(f"\nWorkflow screenshots saved to {output_dir}:\n{summary}")

        for screenshot in screenshots:
            assert screenshot.exists(), f"Screenshot not created: {screenshot}"


class TestMinimumWindowSize:
    """Verify layout works at minimum window size."""

    def test_minimum_size_no_clipping(self, window, tmp_path):
        """Window at minimum size should not clip critical widgets."""
        window.resize(window.minimumWidth(), window.minimumHeight())
        process_events()

        screenshot = capture_widget(window, tmp_path, "minimum_size")

        tab = window.extract_tab
        critical_widgets = [
            tab.extract_btn,
            tab.project_edit,
            tab.status_label,
        ]

        for widget in critical_widgets:
            geo = widget.geometry()
            if geo.width() <= 0 or geo.height() <= 0:
                pytest.fail(
                    f"Widget {widget.__class__.__name__} has zero size at minimum window. "
                    f"Screenshot: {screenshot}"
                )

    def test_minimum_size_fits_without_scrolling(self, window, tmp_path):
        """The whole form fits the minimum window; the log is what scrolls it."""
        window.resize(window.minimumWidth(), window.minimumHeight())
        tab = window.extract_tab
        tab._busy = False
        tab._has_existing_score = True
        tab.project_edit.setText("Score")
        tab._api.set_pages(make_dummy_frames(2))
        tab._update_state()
        process_events()

        screenshot = capture_widget(window, tmp_path, "minimum_size")

        assert not tab._scroll.verticalScrollBar().isVisible(), (
            f"Form should fit the minimum window. Screenshot: {screenshot}")
        assert tab.crop_widget.geometry().bottom() < tab.crop_mode_combo.geometry().top(), (
            "Crop preview must not overlap the crop controls")
        assert tab.generate_btn.isVisible(), "Action bar should stay visible"
        assert tab.generate_btn.isEnabled(), "Generate PDF should be enabled"
        assert tab.generate_btn.geometry().bottom() <= tab.height(), (
            f"Action bar is clipped below the tab. Screenshot: {screenshot}")

    def test_default_window_fits_without_scrolling(self, window):
        """The app's own starting size shows the whole form."""
        process_events()

        assert not window.extract_tab._scroll.verticalScrollBar().isVisible()


class TestCustomWidgets:
    """Validate custom widget rendering."""

    def test_crop_preview_widget(self, window, tmp_path):
        """CropPreviewWidget should render without errors."""
        tab = window.extract_tab
        tab._update_state()
        process_events()

        screenshot = capture_widget(tab.crop_widget, tmp_path, "crop_preview")

        assert tab.crop_widget.isVisible(), "Crop widget should be visible"
        assert tab.crop_widget.width() > 0, "Crop widget should have width"
        assert tab.crop_widget.height() > 0, "Crop widget should have height"

    def test_crop_mode_switch_keeps_the_preview_size(self, window):
        """The ratio spin must not make the crop row taller than the combos."""
        tab = window.extract_tab

        tab.crop_mode_combo.setCurrentIndex(0)
        process_events()
        auto_height = tab.crop_widget.height()

        tab.crop_mode_combo.setCurrentIndex(1)
        process_events()

        assert tab.crop_spin.height() == tab.crop_mode_combo.height()
        assert tab.crop_widget.height() == auto_height

    def test_crop_preview_drags_only_in_fixed_ratio(self, window):
        """Auto and Full frame must not let the user drag the crop line."""
        tab = window.extract_tab
        w = tab.crop_widget
        w.set_frame(QPixmap(320, 180))
        w.grab()  # runs paintEvent so the image rect is known

        emitted = []
        w.crop_ratio_changed.connect(emitted.append)
        ox, oy, pw, ph = w._image_rect
        line_y = oy + int(ph * w.get_ratio())

        def drag():
            w.mousePressEvent(QMouseEvent(
                QEvent.Type.MouseButtonPress, QPointF(ox + pw / 2, line_y),
                Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier))
            w.mouseMoveEvent(QMouseEvent(
                QEvent.Type.MouseMove, QPointF(ox + pw / 2, line_y + 20),
                Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier))

        for mode in ("auto", "off"):
            tab.crop_mode_combo.setCurrentIndex(tab.crop_mode_combo.findData(mode))
            process_events()
            drag()
            assert emitted == [], f"{mode} mode must not emit a crop change"
            assert w._drag_active is False

        tab.crop_mode_combo.setCurrentIndex(tab.crop_mode_combo.findData("manual"))
        process_events()
        drag()
        assert emitted, "Fixed ratio must still let the line be dragged"

    def test_top_line_is_hidden_until_enabled(self, window):
        """The top line obeys set_top_visible, not the crop line flag."""
        w = window.extract_tab.crop_widget
        w.set_top_visible(False)
        w.set_top_state(top_row=100, top_offset_px=20,
                        boundary_row=400, bottom_offset_px=0, margin_ratio=0.0)
        w.set_frame(QPixmap(320, 180))

        assert w.top_line_row() is None, "Line is hidden by default"

        w.set_top_visible(True)
        assert w.top_line_row() == 120

        w.set_top_visible(False)
        assert w.top_line_row() is None

    def test_top_line_without_a_detected_top_starts_at_zero(self, window):
        """No header detected still gives a draggable line to trim by hand."""
        w = window.extract_tab.crop_widget
        w.set_frame(QPixmap(320, 180))
        w.set_top_state(top_row=None, top_offset_px=0,
                        boundary_row=None, bottom_offset_px=0, margin_ratio=0.0)
        w.set_top_visible(True)

        assert w.top_line_row() == 0

    def test_top_line_drag_emits_positive_offset(self, window):
        """Dragging the line down trims more of the header (positive offset)."""
        w = window.extract_tab.crop_widget
        w.top_offset_px_changed.disconnect(window.extract_tab._on_offset_dragged)
        w.set_frame(QPixmap(320, 180))
        w.set_top_state(top_row=40, top_offset_px=0,
                        boundary_row=170, bottom_offset_px=0, margin_ratio=0.0)
        w.set_top_visible(True)
        w.grab()  # runs paintEvent so the image rect is known

        ox, oy, pw, ph = w._image_rect
        line_y = oy + int(ph * w.top_line_row() / 180)
        emitted = []
        w.top_offset_px_changed.connect(emitted.append)

        w.mousePressEvent(QMouseEvent(
            QEvent.Type.MouseButtonPress, QPointF(ox + pw / 2, line_y),
            Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier))
        w.mouseMoveEvent(QMouseEvent(
            QEvent.Type.MouseMove, QPointF(ox + pw / 2, line_y + 40),
            Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier))
        w.mouseReleaseEvent(QMouseEvent(
            QEvent.Type.MouseButtonRelease, QPointF(ox + pw / 2, line_y + 40),
            Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier))

        assert emitted, "Dragging the line must emit an offset"
        assert emitted[-1] > 0, "Dragging down = positive offset"
        assert w.top_line_row() == 40 + emitted[-1]

    def test_top_offset_checkbox_only_works_in_auto(self, window):
        """The top offset applies to auto crop only, so the control follows it."""
        tab = window.extract_tab
        was_checked = tab.offset_cb.isChecked()
        tab.crop_mode_combo.setCurrentIndex(tab.crop_mode_combo.findData("auto"))
        tab.offset_cb.setChecked(True)
        process_events()
        assert tab.offset_cb.isEnabled()
        assert tab.crop_widget._top_visible

        tab.crop_mode_combo.setCurrentIndex(tab.crop_mode_combo.findData("off"))
        process_events()
        assert not tab.offset_cb.isEnabled()
        assert not tab.crop_widget._top_visible

        tab.crop_mode_combo.setCurrentIndex(tab.crop_mode_combo.findData("auto"))
        process_events()
        assert tab.offset_cb.isEnabled()
        assert tab.crop_widget._top_visible
        tab.offset_cb.setChecked(was_checked)

    def test_preview_band_detected_only_when_line_is_on(self, window):
        """Detection runs for the preview only while the checkbox is ticked."""
        tab = window.extract_tab
        was_checked = tab.offset_cb.isChecked()
        tab.crop_mode_combo.setCurrentIndex(tab.crop_mode_combo.findData("auto"))
        tab.offset_cb.setChecked(False)
        calls = []
        tab._detect_preview_band = lambda frame: (calls.append(1), (80, 300))[1]
        frame = np.zeros((180, 320, 3), np.uint8)

        tab._refresh_preview_boundary(frame)
        assert calls == []
        assert tab._preview_top_row is None
        assert tab._preview_boundary_row is None

        tab.offset_cb.setChecked(True)
        assert calls == [1]
        assert tab._preview_top_row == 80
        assert tab._preview_boundary_row == 300
        tab.offset_cb.setChecked(was_checked)

    def test_top_offset_drag_saves_to_config(self, window):
        tab = window.extract_tab
        tab._api.update_config({"boundary_top_offset_px": 0})
        tab._on_offset_dragged(14)
        assert tab._api.get_config()["boundary_top_offset_px"] == 14

    def test_top_offset_drag_updates_settings_spin(self, window):
        """Starting extraction re-applies Settings, so the spin must follow."""
        tab = window.extract_tab
        tab._on_offset_dragged(-22)
        assert window.config_tab.crop_top_offset.value() == -22

    def test_top_offset_drag_scales_to_the_page_frame(self, window):
        """The 640p scan drives a 1080p page, so the offset must scale."""
        tab = window.extract_tab
        tab._preview_source_height = 360
        tab._page_frame_height = 1080
        tab._on_offset_dragged(12)
        assert tab._api.get_config()["boundary_top_offset_px"] == 36

    def test_seek_bar_widget(self, window, tmp_path):
        """DualHandleSeekBar should render without errors."""
        tab = window.extract_tab
        tab._update_state()
        process_events()

        screenshot = capture_widget(tab.seek_bar, tmp_path, "seek_bar")

        assert tab.seek_bar.isVisible(), "Seek bar should be visible"
        assert tab.seek_bar.width() > 0, "Seek bar should have width"
        assert tab.seek_bar.height() > 0, "Seek bar should have height"

if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
