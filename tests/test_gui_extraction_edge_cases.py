"""Tests for ExtractTab GUI workflow edge cases.

Covers: path length guard, existing score overwrite, watchdog timeout,
cancelled_with_pages dialog, ExtractTab on_completed, on_error, and
MainWindow signal dispatch.
"""

import os
import sys
import time
from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt6.QtWidgets import QApplication, QMessageBox

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app_gui import MainWindow, ExtractTab, ReviewPagesDialog
from src.api.gui_api import GuiApi, ScoreInfo


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def main_window(qapp):
    mw = MainWindow()
    yield mw
    mw.close()


@pytest.fixture
def tab(main_window):
    return main_window.extract_tab


# ── Existing Score Overwrite ──────────────────────────────────────────────


@pytest.mark.unit
class TestExistingScoreOverwrite:

    def test_overwrite_dialog_shown_when_photos_exist(self, tab, tmp_path, monkeypatch):
        # Set up an existing score with photos
        tab._parent_dir = str(tmp_path)
        tab.project_edit.setText("ExistingScore")
        photos = tmp_path / "ExistingScore" / "photos"
        photos.mkdir(parents=True)
        (photos / "page_001_merged.png").write_bytes(b"x")
        # Mock the api to prevent actual extraction
        tab._api.start_extraction = MagicMock()
        # Decline replacing the saved pages
        monkeypatch.setattr(tab, "_ask_replace_pages", lambda *a: False)
        # Set video path to a fake one so validation passes
        tab._video_path = "fake.mp4"
        monkeypatch.setattr("os.path.exists", lambda p: True)
        # Try to start extraction
        tab._start_extraction()
        # Should have NOT started extraction (still idle)
        assert tab._busy is False

    def test_overwrite_dialog_yes_proceeds(self, tab, tmp_path, monkeypatch):
        tab._parent_dir = str(tmp_path)
        tab.project_edit.setText("ExistingScore")
        photos = tmp_path / "ExistingScore" / "photos"
        photos.mkdir(parents=True)
        (photos / "page_001_merged.png").write_bytes(b"x")
        monkeypatch.setattr(tab, "_ask_replace_pages", lambda *a: True)
        # Mock the api to avoid actual extraction
        tab._api.start_extraction = MagicMock()
        # Set video path to a fake one
        tab._video_path = "fake.mp4"
        monkeypatch.setattr("os.path.exists", lambda p: True)
        tab._start_extraction()
        # Old photos should be cleared
        assert not (photos / "page_001_merged.png").exists()


# ── Path Length Guard ────────────────────────────────────────────────────


@pytest.mark.unit
class TestPathLengthGuard:

    def test_path_too_long_shows_warning(self, tab, tmp_path, monkeypatch):
        from PyQt6.QtWidgets import QMessageBox
        warnings = []
        monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: warnings.append(a))
        # Mock the api to prevent actual extraction
        tab._api.start_extraction = MagicMock()
        # Set up a very long path
        tab._parent_dir = str(tmp_path)
        tab.project_edit.setText("a" * 300)
        # Patch get_project_dir to return a long path
        monkeypatch.setattr(tab, "get_project_dir", lambda: "C:\\" + "a" * 300)
        tab._video_path = "fake.mp4"
        monkeypatch.setattr("os.path.exists", lambda p: True)
        tab._start_extraction()
        assert len(warnings) > 0
        assert "Path Too Long" in str(warnings[0][1])


# ── Watchdog Timeout ─────────────────────────────────────────────────────


@pytest.mark.unit
class TestWatchdogTimeout:

    def test_watchdog_timeout_cancels_and_resets(self, tab):
        tab._busy = True
        tab._api.cancel_extraction = MagicMock()
        tab._on_watchdog_timeout()
        tab._api.cancel_extraction.assert_called_once()
        assert tab._busy is False

    def test_watchdog_timeout_logs_message(self, tab):
        tab._busy = True
        tab._api.cancel_extraction = MagicMock()
        tab._on_watchdog_timeout()
        assert any("Timeout" in line for line in tab.log_edit.toPlainText().splitlines())


# ── on_completed Zero Pages ──────────────────────────────────────────────


@pytest.mark.unit
class TestOnCompletedZeroPages:

    def test_on_completed_zero_pages_returns_none(self, tab):
        tab._busy = True
        result = tab.on_completed(0)
        assert result is None
        assert tab._busy is False
        assert any("No pages captured" in line for line in tab.log_edit.toPlainText().splitlines())


# ── on_error ──────────────────────────────────────────────────────────────


@pytest.mark.unit
class TestOnError:

    def test_on_error_logs_message(self, tab):
        tab._busy = True
        tab.on_error("Test error message")
        log_text = tab.log_edit.toPlainText()
        assert "[Error] Test error message" in log_text

    def test_on_error_resets_ui(self, tab):
        tab._busy = True
        tab.on_error("Test error")
        assert tab._busy is False


# ── on_cancelled ─────────────────────────────────────────────────────────


@pytest.mark.unit
class TestOnCancelled:

    def test_on_cancelled_logs_message(self, tab):
        tab._busy = True
        tab.on_cancelled()
        log_text = tab.log_edit.toPlainText()
        assert "Cancelled" in log_text
        assert tab._busy is False


# ── on_page_detected ─────────────────────────────────────────────────────


@pytest.mark.unit
class TestOnPageDetected:

    def test_on_page_detected_updates_badge(self, tab):
        tab.on_page_detected(0, b"")
        assert tab.page_badge.text() == "Pages: 1"
        tab.on_page_detected(2, b"")
        assert tab.page_badge.text() == "Pages: 3"


# ── on_cancelled_with_pages ──────────────────────────────────────────────


@pytest.mark.unit
class TestOnCancelledWithPages:

    def test_opens_review_and_does_not_generate_pdf(self, tab, monkeypatch):
        calls = []

        class FakeDialog:
            def __init__(self, api, title, parent):
                calls.append(title)
                self.changed = False

            def exec(self):
                return 0

        monkeypatch.setattr("app_gui.ReviewPagesDialog", FakeDialog)
        tab._api.generate_pdf = MagicMock()
        tab._busy = True
        tab.project_edit.setText("Cancelled score")
        tab._yt_video_paths = []

        tab.on_cancelled_with_pages(3)

        assert calls == ["Cancelled score"]
        tab._api.generate_pdf.assert_not_called()
        assert tab._busy is False


# ── _reset_ui ────────────────────────────────────────────────────────────


@pytest.mark.unit
class TestResetUI:

    def test_reset_ui_clears_busy(self, tab):
        tab._busy = True
        tab._reset_ui()
        assert tab._busy is False

    def test_reset_ui_clears_reextract_mode(self, tab):
        tab._reextract_mode = True
        tab._reset_ui()
        assert tab._reextract_mode is False

    def test_reset_ui_clears_page_badge(self, tab):
        tab.page_badge.setText("Pages: 5")
        tab._reset_ui()
        assert tab.page_badge.text() == ""


# ── MainWindow Signal Dispatch ───────────────────────────────────────────


@pytest.mark.unit
class TestMainWindowSignalDispatch:

    def test_on_completed_only_finishes_extraction(self, main_window):
        called = []
        main_window.extract_tab.on_completed = lambda pc: called.append(pc)
        main_window._on_completed(5)
        assert called == [5]

    def test_pdf_completed_signal_updates_the_row(
            self, main_window, tmp_path):
        tab = main_window.extract_tab
        tab._api.add_page(np.full((60, 160, 3), 200, dtype=np.uint8))
        tab.project_edit.setText("Score")
        pdf = tmp_path / "Score.pdf"
        pdf.write_bytes(b"%PDF-1.4")

        main_window.signals.pdf_completed.emit(str(pdf), 4)

        assert tab._completed_pdf_path == str(pdf)
        assert tab._busy is False
        assert not tab.open_pdf_btn.isHidden()
        assert not tab.telegram_btn.isHidden()

    def test_on_error_calls_extract_tab(self, main_window):
        from app_gui import MainWindow
        called = []
        main_window.extract_tab.on_error = lambda msg: called.append(msg)
        main_window._on_error("test error")
        assert "test error" in called

    def test_on_log_calls_extract_tab(self, main_window):
        from app_gui import MainWindow
        called = []
        main_window.extract_tab._log = lambda msg: called.append(msg)
        main_window._on_log("test log")
        assert "test log" in called

    def test_on_cancelled_calls_extract_tab(self, main_window):
        from app_gui import MainWindow
        called = []
        main_window.extract_tab.on_cancelled = lambda: called.append(True)
        main_window._on_cancelled()
        assert called == [True]

    def test_on_cancelled_with_pages_calls_extract_tab(self, main_window):
        from app_gui import MainWindow
        called = []
        main_window.extract_tab.on_cancelled_with_pages = lambda pc: called.append(pc)
        main_window._on_cancelled_with_pages(7)
        assert called == [7]

@pytest.mark.unit
class TestDedupModeControl:

    def test_gui_defaults_to_manual(self, tab):
        assert tab.dedup_combo.currentData() == "manual"

    def test_extraction_passes_selected_mode(self, tab, monkeypatch):
        monkeypatch.setattr("os.path.exists", lambda p: True)
        tab._video_path = "fake.mp4"
        tab.project_edit.setText("ModeScore")
        tab._parent_dir = ""
        tab._api.start_extraction = MagicMock()
        tab.dedup_combo.setCurrentIndex(tab.dedup_combo.findData("auto"))
        tab._start_extraction()
        assert tab._api.start_extraction.call_args.kwargs["dedup_mode"] == "auto"


class _FakeSettings:
    def __init__(self):
        self.data = {}

    def value(self, key, default=None):
        return self.data.get(key, default)

    def setValue(self, key, value):
        self.data[key] = value


@pytest.mark.unit
class TestVideoSource:
    def test_source_choice_is_remembered(self, tab, monkeypatch):
        fake = _FakeSettings()
        monkeypatch.setattr(tab, "_settings", fake)
        tab.yt_radio.setChecked(True)
        tab._on_source_toggled()
        assert fake.value("video_source") == "url"
        tab.local_radio.setChecked(True)
        tab._on_source_toggled()
        assert fake.value("video_source") == "local"

    def test_playlist_url_downloads_without_a_prompt(self, tab, monkeypatch):
        url = "https://www.youtube.com/watch?v=abc123&list=PL456"
        tab.yt_url_edit.setText(url)
        calls = []
        monkeypatch.setattr(
            tab._api, "download_youtube",
            lambda url_arg, fmt_arg: calls.append((url_arg, fmt_arg)))
        prompts = []
        monkeypatch.setattr(
            QMessageBox, "question",
            lambda *a, **k: prompts.append(a))
        monkeypatch.setattr(
            QMessageBox, "warning",
            lambda *a, **k: prompts.append(a))

        tab._on_yt_download()

        assert calls and calls[0][0] == url
        assert prompts == []
        assert tab._busy is True
        tab._busy = False


@pytest.mark.unit
class TestDownloadExistingScore:
    @staticmethod
    def _saved(tmp_path, count=4):
        return ScoreInfo(
            path=str(tmp_path / "Sonata"), page_count=count, score_name="Sonata")

    def test_same_video_prompts_to_open_the_saved_score(
            self, tab, tmp_path, monkeypatch):
        saved = self._saved(tmp_path)
        tab._api._last_download_title = "Sonata"
        tab._has_existing_score = False
        monkeypatch.setattr(tab._api, "list_saved_scores", lambda _p: [saved])
        monkeypatch.setattr(tab, "_ask_open_saved_score", lambda *a: "open")
        loaded = []
        monkeypatch.setattr(tab, "_load_existing_score", lambda p: loaded.append(p))

        tab._on_yt_download_completed("C:/yt_dl/abc123.mp4")

        assert loaded == [saved.path]
        assert tab._busy is False

    def test_cancel_keeps_the_current_score_untouched(self, tab, tmp_path, monkeypatch):
        saved = self._saved(tmp_path)
        tab._api._last_download_title = "Sonata"
        monkeypatch.setattr(tab._api, "list_saved_scores", lambda _p: [saved])
        monkeypatch.setattr(tab, "_ask_open_saved_score", lambda *a: "cancel")
        loaded = []
        monkeypatch.setattr(tab, "_load_existing_score", lambda p: loaded.append(p))

        tab._on_yt_download_completed("C:/yt_dl/abc123.mp4")

        assert loaded == []
        assert tab._busy is False
        assert "not opened" in tab.status_label.text()


@pytest.mark.unit
class TestActionRowStates:
    """The bottom-right row follows the documented matrix."""

    ALL_BUTTONS = (
        "reextract_btn", "extract_btn", "generate_btn", "review_btn",
        "open_pdf_btn", "telegram_btn", "cancel_btn",
    )

    def _assert_only(self, tab, *visible):
        for name in self.ALL_BUTTONS:
            button = getattr(tab, name)
            if name in visible:
                assert not button.isHidden(), f"{name} should be visible"
            else:
                assert button.isHidden(), f"{name} should be hidden"

    def test_empty_row_shows_a_disabled_start(self, tab):
        tab._api.clear_pages()
        tab._video_path = None
        tab.project_edit.setText("")
        tab._busy = False
        tab._update_state()

        self._assert_only(tab, "extract_btn")
        assert not tab.extract_btn.isEnabled()

    def test_ready_row_enables_start(self, tab, tmp_path):
        video = tmp_path / "video.mp4"
        video.write_bytes(b"x")
        tab._video_path = str(video)
        tab.project_edit.setText("Score")
        tab._busy = False
        tab._update_state()

        self._assert_only(tab, "extract_btn")
        assert tab.extract_btn.isEnabled()

    def test_cancellable_busy_shows_only_cancel(self, tab):
        tab._busy = True
        tab._busy_cancellable = True
        tab._update_state()

        self._assert_only(tab, "cancel_btn")
        assert tab.cancel_btn.isEnabled()

    def test_pdf_busy_shows_no_action(self, tab):
        tab._busy = True
        tab._busy_cancellable = False
        tab._update_state()

        self._assert_only(tab)

    def test_pages_row_offers_review_generate_reextract(self, tab):
        tab._api.clear_pages()
        tab._api.add_page(np.full((60, 160, 3), 200, dtype=np.uint8))
        tab._video_path = None
        tab.project_edit.setText("Score")
        tab._busy = False
        tab._update_state()

        self._assert_only(tab, "reextract_btn", "generate_btn", "review_btn")
        assert tab.generate_btn.isEnabled()
        assert tab.review_btn.isEnabled()
        assert not tab.reextract_btn.isEnabled()

    def test_pdf_ready_shows_open_and_send(self, tab, tmp_path):
        tab._api.clear_pages()
        tab._api.add_page(np.full((60, 160, 3), 200, dtype=np.uint8))
        tab.project_edit.setText("Score")
        pdf = tmp_path / "Score.pdf"
        pdf.write_bytes(b"%PDF-1.4")
        tab._completed_pdf_path = str(pdf)
        tab._busy = False
        tab._update_state()

        self._assert_only(
            tab, "reextract_btn", "generate_btn", "review_btn",
            "open_pdf_btn", "telegram_btn")

    def test_no_project_name_keeps_generate_disabled(self, tab):
        tab._api.clear_pages()
        tab._api.add_page(np.full((60, 160, 3), 200, dtype=np.uint8))
        tab.project_edit.setText("")
        tab._busy = False
        tab._update_state()

        assert not tab.generate_btn.isEnabled()

    def test_typing_a_name_enables_start(self, tab, tmp_path):
        video = tmp_path / "video.mp4"
        video.write_bytes(b"x")
        tab._video_path = str(video)
        tab.project_edit.setText("")
        tab._busy = False
        tab._update_state()
        assert not tab.extract_btn.isEnabled()

        tab.project_edit.setText("Song")

        assert tab.extract_btn.isEnabled()

    def test_generating_hides_send_and_cancel(self, tab, tmp_path):
        tab._api.clear_pages()
        tab._api.add_page(np.full((60, 160, 3), 200, dtype=np.uint8))
        tab.project_edit.setText("Score")
        old_pdf = tmp_path / "old.pdf"
        old_pdf.write_bytes(b"%PDF-1.4")
        tab._completed_pdf_path = str(old_pdf)
        tab._busy = False
        tab._update_state()
        assert not tab.telegram_btn.isHidden()

        tab._api.generate_pdf = MagicMock()
        try:
            tab._generate_pdf()

            assert tab._busy
            assert tab._completed_pdf_path is None
            self._assert_only(tab)
        finally:
            tab._reset_ui()

    def test_open_keeps_open_and_send_visible(self, tab, tmp_path):
        tab._api.clear_pages()
        tab._api.add_page(np.full((60, 160, 3), 200, dtype=np.uint8))
        tab.project_edit.setText("Score")
        pdf = tmp_path / "Score.pdf"
        pdf.write_bytes(b"%PDF-1.4")
        tab._completed_pdf_path = str(pdf)
        tab._busy = False
        tab._update_state()

        with patch("app_gui.os.startfile") as startfile:
            tab._open_pdf()

        startfile.assert_called_once_with(str(pdf))
        assert not tab.open_pdf_btn.isHidden()
        assert not tab.telegram_btn.isHidden()

    def test_missing_pdf_clears_the_row(self, tab, tmp_path, monkeypatch):
        tab._api.clear_pages()
        tab._api.add_page(np.full((60, 160, 3), 200, dtype=np.uint8))
        tab.project_edit.setText("Score")
        tab._completed_pdf_path = str(tmp_path / "gone.pdf")
        tab._busy = False
        tab._update_state()
        monkeypatch.setattr(
            "app_gui.QMessageBox.warning", lambda *a, **k: None)

        tab._open_pdf()

        assert tab._completed_pdf_path is None
        assert tab.open_pdf_btn.isHidden()
        assert tab.telegram_btn.isHidden()

    def test_sending_telegram_disables_generate(self, tab, tmp_path):
        tab._api.clear_pages()
        tab._api.add_page(np.full((60, 160, 3), 200, dtype=np.uint8))
        tab.project_edit.setText("Score")
        pdf = tmp_path / "Score.pdf"
        pdf.write_bytes(b"%PDF-1.4")
        tab._completed_pdf_path = str(pdf)
        tab._busy = False
        tab._sending_telegram = True
        tab._update_state()

        assert not tab.generate_btn.isEnabled()
        assert not tab.telegram_btn.isEnabled()
        assert not tab.open_pdf_btn.isHidden()
        tab._sending_telegram = False


@pytest.mark.unit
class TestReextractSafety:
    def test_backup_restores_old_photos(self, tab, tmp_path):
        score = tmp_path / "Score"
        photos = score / "photos"
        photos.mkdir(parents=True)
        old = photos / "page_001_merged.png"
        old.write_bytes(b"old")

        tab._backup_existing_photos(str(score))

        backup = score / "photos.rextract-backup"
        assert not photos.exists()
        assert (backup / "page_001_merged.png").read_bytes() == b"old"

        photos.mkdir()
        (photos / "page_001_merged.png").write_bytes(b"new")

        tab._finish_photos_backup(restore=True)

        assert (photos / "page_001_merged.png").read_bytes() == b"old"
        assert not backup.exists()

    def test_backup_discard_keeps_new_photos(self, tab, tmp_path):
        score = tmp_path / "Score"
        photos = score / "photos"
        photos.mkdir(parents=True)
        (photos / "page_001_merged.png").write_bytes(b"old")

        tab._backup_existing_photos(str(score))
        (score / "photos").mkdir()
        new = score / "photos" / "page_001_merged.png"
        new.write_bytes(b"new")

        tab._finish_photos_backup(restore=False)

        assert new.read_bytes() == b"new"
        assert not (score / "photos.rextract-backup").exists()

    def test_confirm_applies_one_hierarchy(self, tab, monkeypatch):
        boxes = []
        monkeypatch.setattr(
            "app_gui.QMessageBox.exec",
            lambda self: boxes.append(self) or 0)
        monkeypatch.setattr(
            "app_gui.QMessageBox.clickedButton",
            lambda self: next(
                b for b in self.buttons()
                if b.property("class") == "danger"))

        assert tab._confirm("Title", "Text", "Info", "Replace", "danger")

        box = boxes[0]
        classes = {b.text(): b.property("class") for b in box.buttons()}
        assert classes == {"Replace": "danger", "Cancel": "secondary"}
        assert box.defaultButton().text() == "Cancel"
        assert box.icon() == QMessageBox.Icon.NoIcon
