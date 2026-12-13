import threading
import time
import json
import os
import sys
import contextlib
import io
import cv2
import numpy as np
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Optional, Callable, List

from src.domain.value_objects.config import ScoreConfig
from src.domain.models import Page, PageState, PageStatus, PageManifestEntry
from src.domain.page_crop import crop_page
from src.domain.page_store import PageStore
from src.infrastructure.video_service import VideoService
from src.infrastructure.ocr_service import OcrService
from src.infrastructure.pdf_service import PdfService
from src.infrastructure.file_service import FileService
from src.infrastructure.download_service import DownloadService, video_selector
from src.infrastructure.diagnostics_service import generate_html_report
from src.infrastructure.telegram_service import TelegramService
from src.application.use_cases import ExtractScoreUseCase, ExtractRequest
from src.application.saved_score import (
    read_metadata, read_saved_score, save_page_status, write_metadata,
)


@dataclass
class VideoInfo:
    path: str
    duration: float
    fps: float
    width: int
    height: int
    frame_count: int


@dataclass
class ExtractionState:
    phase: str
    pages_detected: int
    elapsed_seconds: float
    current_timestamp: float


@dataclass
class ScoreInfo:
    path: str
    page_count: int
    score_name: str
    thumbnail: str = ""
    modified: float = 0.0
    pdf_path: str = ""


class GuiApi:
    """Thin orchestrator that delegates to focused sub-modules.

    Responsibilities:
    - Config management (load/save/validate)
    - Video lifecycle (open/close/preview)
    - OCR lifecycle (init/status/preview)
    - Extraction orchestration (threaded)
    - PDF generation (threaded)
    - YouTube download (threaded)
    - Callback registry
    - Score management (load/save/delete)
    """

    def __init__(self, config_path: str = "config.json"):
        self._config_path = config_path
        self._config = self._load_config(config_path)

        self._file_service = FileService()
        self._video_service: Optional[VideoService] = None
        self._ocr_service: Optional[OcrService] = None
        self._pdf_service = PdfService()
        self._telegram_service = TelegramService()
        self._pages = PageStore()
        self._download_service = DownloadService(self._file_service.base_dir)

        self._video_info: Optional[VideoInfo] = None
        self._original_video_path: Optional[str] = None
        self._video_path: Optional[str] = None
        self._loaded_score_path: Optional[str] = None
        self._loaded_score_metadata: dict = {}

        self._extraction_thread: Optional[threading.Thread] = None
        self._pdf_thread: Optional[threading.Thread] = None
        self._download_thread: Optional[threading.Thread] = None
        self._telegram_thread: Optional[threading.Thread] = None
        self._cancel_flag = False
        self._debug_mode = False
        self._last_download_title: Optional[str] = None
        self._prev_download_title: Optional[str] = None
        self._state = ExtractionState("idle", 0, 0.0, 0.0)
        self._extraction_start_time = 0.0

        self._on_progress: Optional[Callable] = None
        self._on_page_detected: Optional[Callable] = None
        self._on_log: Optional[Callable] = None
        self._on_error: Optional[Callable] = None
        self._on_completed: Optional[Callable] = None
        self._on_cancelled: Optional[Callable] = None
        self._on_cancelled_with_pages: Optional[Callable] = None
        self._on_download_completed: Optional[Callable] = None
        self._on_pdf_completed: Optional[Callable] = None
        self._on_telegram_sent: Optional[Callable] = None
        self._on_telegram_detected: Optional[Callable] = None
        self._on_telegram_failed: Optional[Callable] = None
        self._ocr_init_lock = threading.Lock()

    # ── Helpers ──────────────────────────────────────────────────────────

    @staticmethod
    def _load_config(config_path: str) -> ScoreConfig:
        if os.path.exists(config_path):
            try:
                with open(config_path, 'r') as f:
                    data = json.load(f)
                return ScoreConfig(**data)
            except Exception:
                pass
        return ScoreConfig()

    @staticmethod
    def _encode_png(img: np.ndarray) -> Optional[bytes]:
        return PageStore.encode_png(img)

    @staticmethod
    def _decode_png(data: bytes) -> Optional[np.ndarray]:
        return PageStore.decode_png(data)

    def _emit_progress(self, phase: str, percent: float, detail: str):
        if self._on_progress:
            try:
                self._on_progress(phase, percent, detail)
            except Exception:
                pass

    def _emit_page_detected(self, index: int, image_bytes: bytes):
        if self._on_page_detected:
            try:
                self._on_page_detected(index, image_bytes)
            except Exception:
                pass

    def _on_page_detected_worker(self, index: int, image: np.ndarray):
        """Background-thread bridge: encode a merged page and relay it to the GUI."""
        try:
            png = PageStore.encode_png(image)
            if png:
                self._emit_page_detected(index, png)
        except Exception:
            pass

    def _emit_log(self, message: str):
        if self._on_log:
            try:
                self._on_log(message)
            except Exception:
                pass

    def _emit_error(self, message: str):
        if self._on_error:
            try:
                self._on_error(message)
            except Exception:
                pass

    def _emit_completed(self, page_count: int):
        if self._on_completed:
            try:
                self._on_completed(page_count)
            except Exception:
                pass

    def _emit_cancelled(self):
        if self._on_cancelled:
            try:
                self._on_cancelled()
            except Exception:
                pass

    def _emit_cancelled_with_pages(self, page_count: int):
        if self._on_cancelled_with_pages:
            try:
                self._on_cancelled_with_pages(page_count)
            except Exception:
                pass

    def _emit_download_completed(self, path: str):
        if self._on_download_completed:
            try:
                self._on_download_completed(path)
            except Exception:
                pass

    def _emit_pdf_completed(self, output_path: str, page_count: int):
        if self._on_pdf_completed:
            try:
                self._on_pdf_completed(output_path, page_count)
            except Exception:
                pass

    def _emit_telegram_sent(self, chat_id: str):
        if self._on_telegram_sent:
            try:
                self._on_telegram_sent(chat_id)
            except Exception:
                pass

    def _emit_telegram_detected(self, chat_id: str):
        if self._on_telegram_detected:
            try:
                self._on_telegram_detected(chat_id)
            except Exception:
                pass

    def _emit_telegram_failed(self, message: str):
        if self._on_telegram_failed:
            try:
                self._on_telegram_failed(message)
            except Exception:
                pass

    # ═════════════════════════════════════════════════════════════════════
    #  Config Management (1-5)
    # ═════════════════════════════════════════════════════════════════════

    def get_config(self) -> dict:
        return asdict(self._config)

    def update_config(self, updates: dict) -> dict:
        valid_float_0_1 = {
            "change_detection_threshold", "top_analysis_ratio",
            "b_overlay_width_ratio", "duplicate_top_ratio",
            "pixel_similarity_threshold", "row_similarity_threshold",
            "row_coverage_threshold", "ocr_horizontal_ratio",
            "default_crop_ratio", "boundary_offset_ratio",
            "bar_analysis_ratio",
            "bar_left_margin",
            "boundary_top_band_ratio",
        }
        valid_float_any = {
            "frame_check_interval", "min_screenshot_interval",
            "a_capture_delay", "b_capture_delay",
            "blank_content_std_threshold", "bar_min_diff_threshold",
            "boundary_top_min_step",
        }
        valid_int_0_100 = {"ocr_confidence_threshold"}
        valid_int_any = {"bar_padding_px", "yt_quality_index", "boundary_offset_px",
                         "boundary_top_offset_px"}

        valid_keys = valid_float_0_1 | valid_float_any | valid_int_0_100 | valid_int_any

        for key, value in updates.items():
            if key == "boundary_mode":
                continue
            if key not in valid_keys:
                raise ValueError(f"Unknown config key: {key}")

            if key in valid_float_0_1:
                val = float(value)
                if not (0.0 <= val <= 1.0):
                    raise ValueError(f"{key} must be between 0.0 and 1.0")
                setattr(self._config, key, val)
            elif key in valid_float_any:
                setattr(self._config, key, float(value))
            elif key in valid_int_0_100:
                val = int(value)
                if not (0 <= val <= 100):
                    raise ValueError(f"{key} must be between 0 and 100")
                setattr(self._config, key, val)
            elif key in valid_int_any:
                setattr(self._config, key, int(value))

        if "boundary_mode" in updates:
            val = str(updates["boundary_mode"])
            if val not in ("auto", "manual", "off"):
                raise ValueError("boundary_mode must be one of: auto, manual, off")
            self._config.boundary_mode = val

        return asdict(self._config)

    def reset_config(self) -> dict:
        self._config = ScoreConfig()
        return asdict(self._config)

    def load_config_file(self, path: str) -> dict:
        self._config = self._load_config(path)
        return asdict(self._config)

    def save_config_file(self, path: str) -> None:
        with open(path, 'w') as f:
            json.dump(asdict(self._config), f, indent=2)

    # ═════════════════════════════════════════════════════════════════════
    #  Video Management (6-9)
    # ═════════════════════════════════════════════════════════════════════

    def open_video(self, path: str) -> VideoInfo:
        if self._video_service is None:
            self._video_service = VideoService()
        self._video_service.open_video(path)
        fps = self._video_service.get_fps()
        frame_count = self._video_service.get_total_frames()
        cap = self._video_service.cap
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        duration = frame_count / fps if fps > 0 else 0.0

        abs_path = os.path.abspath(path)
        self._video_path = abs_path
        self._video_info = VideoInfo(
            path=abs_path,
            duration=duration,
            fps=fps,
            width=width,
            height=height,
            frame_count=frame_count,
        )
        return self._video_info

    def get_video_info(self) -> Optional[VideoInfo]:
        return self._video_info

    def read_frame_at(self, timestamp: float) -> Optional[np.ndarray]:
        if self._video_service is None or self._video_info is None:
            return None
        frame_idx = int(timestamp * self._video_info.fps)
        img, _ = self._video_service.read_frame_at(frame_idx)
        return img

    def close_video(self) -> None:
        if self._video_service:
            self._video_service.close()
        self._video_info = None

    # ═════════════════════════════════════════════════════════════════════
    #  OCR Management (10-12)
    # ═════════════════════════════════════════════════════════════════════

    def init_ocr(self) -> bool:
        if self._ocr_service is None:
            self._ocr_service = OcrService(on_log=self._emit_log)

        with self._ocr_init_lock:
            result = self._ocr_service.initialize()
            return result

    def ocr_status(self) -> bool:
        if self._ocr_service is None:
            return False
        return self._ocr_service.is_enabled()

    def ocr_preview(self, image_bytes: bytes) -> list[str]:
        if self._ocr_service is None or not self._ocr_service.is_enabled():
            return []
        img = self._decode_png(image_bytes)
        if img is None:
            return []
        return self._ocr_service.get_texts(img)

    # ═════════════════════════════════════════════════════════════════════
    #  Callback Registry
    # ═════════════════════════════════════════════════════════════════════

    def set_on_progress(self, fn: Optional[Callable]):
        self._on_progress = fn

    def set_on_page_detected(self, fn: Optional[Callable]):
        self._on_page_detected = fn

    def set_on_log(self, fn: Optional[Callable]):
        self._on_log = fn

    def set_on_error(self, fn: Optional[Callable]):
        self._on_error = fn

    def set_on_completed(self, fn: Optional[Callable]):
        self._on_completed = fn

    def set_on_cancelled(self, fn: Optional[Callable]):
        self._on_cancelled = fn

    def set_on_cancelled_with_pages(self, fn: Optional[Callable]):
        self._on_cancelled_with_pages = fn

    def set_on_download_completed(self, fn: Optional[Callable]):
        self._on_download_completed = fn

    def set_on_pdf_completed(self, fn: Optional[Callable]):
        self._on_pdf_completed = fn

    def set_on_telegram_sent(self, fn: Optional[Callable]):
        self._on_telegram_sent = fn

    def set_on_telegram_detected(self, fn: Optional[Callable]):
        self._on_telegram_detected = fn

    def set_on_telegram_failed(self, fn: Optional[Callable]):
        self._on_telegram_failed = fn

    # ═════════════════════════════════════════════════════════════════════
    #  Extraction Process (13-15)
    # ═════════════════════════════════════════════════════════════════════

    def start_extraction(self, video_path: Optional[str] = None, no_ocr: bool = False,
                         start_time: float = 2.0, end_offset: float = 0.0,
                         output_folder: str = "", score_name: str = "",
                         dedup_mode: str = "auto",
                         preserve_existing: bool = False) -> None:
        if self.is_busy():
            raise RuntimeError("Extraction or PDF generation already in progress")

        if video_path is not None:
            self.open_video(video_path)

        if self._video_service is None or self._video_info is None:
            raise RuntimeError("No video opened. Call open_video() or provide video_path.")

        if not output_folder or not score_name:
            raise RuntimeError("output_folder and score_name are required")

        self._cancel_flag = False
        if not preserve_existing:
            self.clear_pages()
        self._state = ExtractionState("extracting", 0, 0.0, 0.0)
        self._extraction_start_time = time.time()

        self._extraction_thread = threading.Thread(
            target=self._run_extraction,
            args=(no_ocr, start_time, end_offset, self._debug_mode, output_folder, score_name, self._original_video_path, dedup_mode, preserve_existing),
            daemon=True,
        )
        self._extraction_thread.start()

    def cancel_extraction(self) -> None:
        self._cancel_flag = True
        self._state = ExtractionState("cancelling", self._state.pages_detected,
                                       time.time() - self._extraction_start_time,
                                       self._state.current_timestamp)

    def get_extraction_state(self) -> ExtractionState:
        if self._state.phase in ("downloading", "extracting", "cancelling",
                                 "generating_pdf"):
            elapsed = time.time() - self._extraction_start_time
            self._state.elapsed_seconds = elapsed
        return self._state

    def _run_extraction(self, no_ocr: bool, start_time: float, end_offset: float,
                        debug: bool, output_folder: str, score_name: str,
                        original_video_path: Optional[str] = None,
                        dedup_mode: str = "auto",
                        preserve_existing: bool = False):
        try:
            score_dir = self._file_service.prepare_output_dir(output_folder, score_name)

            effective_ocr: OcrService
            if no_ocr:
                effective_ocr = OcrService()
            else:
                if self._ocr_service is None:
                    self.init_ocr()
                effective_ocr = self._ocr_service if (self._ocr_service and self._ocr_service.is_enabled()) else OcrService()

            # Always use the low-res scan video for extraction (SSIM, bar detection, A/B merge)
            # The original_video_path is only used by PageCommitter for OCR/debug full-res reads
            extraction_video_path = self._video_info.path

            self._emit_log("Extracting...")

            use_case = ExtractScoreUseCase(self._video_service, effective_ocr,
                                           self._file_service, self._config)

            result = use_case.execute(ExtractRequest(
                video_path=extraction_video_path,
                output_dir=score_dir,
                no_ocr=no_ocr,
                start_time=start_time,
                debug=debug,
                end_offset=end_offset,
                on_log=self._emit_log,
                on_page_detected=self._on_page_detected_worker,
                on_progress=lambda pct, d: self._emit_progress("extracting", pct, d),
                is_cancelled=lambda: self._cancel_flag,
                original_video_path=original_video_path,
                dedup_mode=dedup_mode,
            ))
            pages = result.page_records or result.pages
            manifest_entries = result.manifest

            if preserve_existing and not pages:
                # Keep the previous score; the GUI restores the photos it
                # moved aside before this run.
                self._state.phase = "idle" if self._cancel_flag else "error"
                if self._cancel_flag:
                    self._emit_log(
                        "Extraction cancelled — existing score kept")
                    self._emit_cancelled()
                else:
                    self._emit_error(
                        "Extraction failed: no pages were captured. "
                        "The existing score and PDF were kept.")
                return

            self._pages.set_pages(pages)
            # Persist the page list as soon as extraction ends, so the score
            # describes the same pages even if the PDF is not generated (or
            # the output PDF is locked by a viewer).
            self._write_score_metadata(score_dir, score_name)
            # Let Review Pages persist flags into this score right away, even
            # before the user generates the PDF.
            self._loaded_score_path = str(score_dir)
            self._loaded_score_metadata = read_metadata(score_dir)

            if manifest_entries:
                manifest_path = score_dir / "diagnostics" / "page_manifest.json"
                manifest_path.parent.mkdir(parents=True, exist_ok=True)
                with open(str(manifest_path), 'w', encoding='utf-8') as f:
                    json.dump([e.to_dict() for e in manifest_entries], f, indent=2)

            if not self._cancel_flag:
                self._state.phase = "done"
                self._state.pages_detected = len(self._pages)
                self._emit_progress("extracting", 100.0, "Extraction complete")
                self._emit_completed(len(self._pages))
                self._emit_log(f"Extracted: {len(self._pages)} pages")
            else:
                if len(self._pages) > 0:
                    self._state.phase = "done"
                    self._state.pages_detected = len(self._pages)
                    self._emit_progress("extracting", 100.0, "Extraction cancelled")
                    self._emit_cancelled_with_pages(len(self._pages))
                    self._emit_log(f"Extraction cancelled — {len(self._pages)} pages kept")
                else:
                    self._pages.clear()
                    self._loaded_score_path = None
                    self._loaded_score_metadata = {}
                    self._state.phase = "idle"
                    import shutil
                    shutil.rmtree(score_dir, ignore_errors=True)
                    self._emit_cancelled()

        except Exception as e:
            self._state.phase = "error"
            msg = str(e)
            hint = ""
            if "NoneType" in msg and "shape" in msg:
                hint = "\nThe video may be corrupted or in an unsupported format. Try converting it with HandBrake or re-downloading."
            elif "Permission" in msg:
                hint = "\nThe output folder may be read-only or in use by another program. Close other applications and try again."
            elif "ffmpeg" in msg.lower():
                hint = "\nffmpeg is required for video reading. Install it from ffmpeg.org or via WinGet: winget install ffmpeg"
            self._emit_error(f"Extraction failed: {msg}{hint}")

        finally:
            self._extraction_thread = None

    # ═════════════════════════════════════════════════════════════════════
    #  YouTube Download
    # ═════════════════════════════════════════════════════════════════════

    def download_youtube(self, url: str, fmt: str = video_selector(1080),
                         scan_fmt: str = video_selector(640)) -> None:
        if self.is_busy():
            raise RuntimeError("Extraction or PDF generation already in progress")

        self._cancel_flag = False
        self._state = ExtractionState("downloading", 0, 0.0, 0.0)
        self._extraction_start_time = time.time()

        self._download_thread = threading.Thread(
            target=self._run_youtube_download,
            args=(url, fmt, scan_fmt),
            daemon=True,
        )
        self._download_thread.start()

    def _run_youtube_download(self, url: str, fmt: str = video_selector(1080),
                              scan_fmt: str = video_selector(640)):
        try:
            def on_progress(pct, detail):
                self._state.current_timestamp = pct
                self._emit_progress("downloading", pct, detail)

            result = self._download_service.download(
                url, fmt, scan_fmt=scan_fmt,
                on_progress=on_progress,
                on_log=self._emit_log,
                is_cancelled=lambda: self._cancel_flag,
            )

            self._prev_download_title = self._last_download_title
            self._last_download_title = result.video_title

            if self._cancel_flag:
                raise Exception("Download cancelled by user")

            original_path = result.video_path

            if scan_fmt and result.scan_path != result.video_path:
                self._original_video_path = original_path
                self.open_video(result.scan_path)
            else:
                self._original_video_path = None
                self.open_video(result.video_path)

            self._emit_download_completed(result.video_path)
            self._emit_log("Download complete")

        except Exception as e:
            self._state.phase = "error"
            msg = str(e)
            import re
            msg = re.sub(r'\x1b\[[0-9;]*m', '', msg)
            if "cancelled" in msg.lower():
                self._emit_error("Download cancelled")
            else:
                hint = ""
                if "403" in msg or "Forbidden" in msg:
                    hint = ("\nYouTube blocked the request. Update yt-dlp (pip install -U yt-dlp) "
                            "and if the problem persists, try passing browser cookies:\n"
                            '  python -c "from yt_dlp import YoutubeDL; '
                            "YoutubeDL({'cookiesfrombrowser': ('chrome',)}).download('URL')\"")
                elif "yt-dlp" in msg.lower() or "youtube" in msg.lower() or "bilibili" in msg.lower():
                    hint = ("\nCheck that the video is still available and not region-restricted. "
                            "Ensure yt-dlp is up to date: pip install -U yt-dlp")
                self._emit_error(f"Video download failed: {msg}{hint}")

        finally:
            self._download_thread = None
            self._state.phase = "idle"

    # ═════════════════════════════════════════════════════════════════════
    #  Page Management (16-21) — delegates to PageStore
    # ═════════════════════════════════════════════════════════════════════

    def get_page_count(self) -> int:
        return len(self._pages)

    def get_included_page_count(self) -> int:
        """How many pages will print (status KEEP).

        Duplicates and pages in the Trash stay in the score for review but do
        not count as included, so the GUI can gate PDF generation on this.
        """
        return sum(1 for page in self._pages.all_pages() if page.is_printed())

    def add_page(self, image: np.ndarray, boundary_row: Optional[int] = None,
                 file: Optional[str] = None,
                 status: PageStatus = PageStatus.KEEP,
                 top_row: Optional[int] = None) -> int:
        """Append a page and return its index.

        The public way to put a page into the score.  Callers (the GUI and the
        tests) never touch the store directly, so how pages are held can change
        without rewriting them.
        """
        return self._pages.add(Page(
            image=image,
            boundary_row=boundary_row,
            file=file,
            status=status if isinstance(status, PageStatus) else PageStatus(status),
            top_row=top_row,
        ))

    def get_page(self, index: int) -> PageState:
        """Read one page's state: its index, image, boundary and top rows, file, status.

        Raises IndexError when the index is out of range.
        """
        page = self._pages.get(index)
        return PageState(
            index=index,
            image=page.image,
            boundary_row=page.boundary_row,
            file=page.file,
            status=page.status,
            attempt_number=page.attempt_number,
            top_row=page.top_row,
        )

    def set_page_status(self, index: int, status: PageStatus) -> None:
        """Change one page's status and save it in the score's metadata."""
        page = self._pages.get(index)
        page.status = PageStatus(status) if not isinstance(status, PageStatus) else status
        if self._loaded_score_path:
            self._loaded_score_metadata = save_page_status(
                self._loaded_score_path, self._pages.all_pages(), index)

    def set_pages(self, pages: list) -> None:
        """Replace every page at once.

        Accepts Page objects or bare images/Frames, so callers can set up a
        score without reaching into the store.
        """
        normalized = [
            Page(image=p) if isinstance(p, np.ndarray) else PageStore.as_page(p)
            for p in pages
        ]
        self._pages.set_pages(normalized)

    def get_page_thumbnail(self, index: int) -> Optional[bytes]:
        return self._pages.get_thumbnail(index)

    def get_page_full(self, index: int) -> Optional[bytes]:
        return self._pages.get_full_png(index)

    def get_page_cropped(self, index: int) -> Optional[bytes]:
        """The page as it will print - cropped by the shared crop rule."""
        page = self._pages.get(index)
        return PageStore.encode_png(crop_page(page, self._config))

    def remove_page(self, index: int) -> None:
        """Drop a page from the score, and its file from disk.

        The page carries the file it was written to, so exactly that file is
        deleted - no other page's file is touched.
        """
        page = self._pages.get(index)
        self._pages.remove(index)
        if page.file:
            self._file_service.delete_page_image(page.file)

    def clear_pages(self) -> None:
        self._pages.clear()
        self._loaded_score_path = None
        self._loaded_score_metadata = {}

    # ═════════════════════════════════════════════════════════════════════
    #  PDF Generation (22-23)
    # ═════════════════════════════════════════════════════════════════════

    def generate_pdf(self, output_path: str, title: Optional[str] = None) -> None:
        if self.is_busy():
            raise RuntimeError("Extraction or PDF generation already in progress")

        if not self._pages:
            raise RuntimeError("No pages to generate PDF")
        if self.get_included_page_count() == 0:
            raise RuntimeError(
                "No pages included - mark at least one page as Keep before "
                "generating a PDF")

        self._state = ExtractionState("generating_pdf", len(self._pages), 0.0, 0.0)
        self._extraction_start_time = time.time()

        self._pdf_thread = threading.Thread(
            target=self._run_generate_pdf,
            args=(output_path, title),
            daemon=True,
        )
        self._pdf_thread.start()

    def _write_score_metadata(self, score_dir, title: Optional[str] = None) -> dict:
        """Write the current pages and crop into the score's metadata.json."""
        pages = self._pages.all_pages()
        meta = {
            "score_name": title or Path(score_dir).name,
            "crop_ratio": self._config.default_crop_ratio,
            "page_count": len(pages),
            "extraction_date": time.strftime("%Y-%m-%dT%H:%M:%S"),
        }
        if self._video_path:
            meta["video_path"] = self._video_path
        meta["boundary_mode"] = self._config.boundary_mode
        meta["boundary_offset_px"] = self._config.boundary_offset_px
        meta["boundary_offset_ratio"] = self._config.boundary_offset_ratio
        meta["boundary_top_offset_px"] = self._config.boundary_top_offset_px
        meta["pages"] = [p.to_record() for p in pages]
        self.save_metadata(str(score_dir), meta)
        return meta

    def _run_generate_pdf(self, output_path: str, title: Optional[str] = None):
        try:
            pages = self._pages.all_pages()
            included_count = self.get_included_page_count()
            final_title = title if title else Path(output_path).stem
            output = Path(output_path)
            output.parent.mkdir(parents=True, exist_ok=True)

            self._emit_log(f"PDF: {included_count} pages...")
            self._emit_progress("generating_pdf", 0.0, "Generating PDF...")

            self._pdf_service.create_pdf(pages, output, self._config, title_hint=final_title)

            score_dir = output.parent

            # Video copy and metadata are side work: a warning must not turn a
            # finished PDF into a failed one.
            try:
                import shutil
                video_dir = score_dir / "video"
                video_dir.mkdir(parents=True, exist_ok=True)
                if self._video_path and os.path.exists(self._video_path):
                    src = Path(self._video_path)
                    dst = video_dir / src.name
                    if not dst.exists():
                        shutil.copy2(str(src), str(dst))
                    self._video_path = str(dst)
                    # Also relocate original_video_path if set
                    if self._original_video_path and os.path.exists(self._original_video_path):
                        orig_src = Path(self._original_video_path)
                        orig_dst = video_dir / orig_src.name
                        if not orig_dst.exists():
                            shutil.copy2(str(orig_src), str(orig_dst))
                        self._original_video_path = str(orig_dst)
            except Exception as e:
                self._emit_log(f"  [Warn] Could not copy the video into the project: {e}")

            try:
                meta = self._write_score_metadata(score_dir, final_title)
                self._loaded_score_path = str(score_dir)
                self._loaded_score_metadata = meta
            except Exception as e:
                self._emit_log(f"  [Warn] Could not write metadata.json: {e}")

            diag_dir = score_dir / "diagnostics"
            if diag_dir.exists():
                try:
                    html = generate_html_report(diag_dir)
                    if html:
                        self._emit_log(f"Diagnostics report: {html}")
                except Exception as e:
                    self._emit_log(f"  [Warn] Diagnostics HTML failed: {e}")

            self._state.phase = "done"
            self._emit_progress("generating_pdf", 100.0, "PDF generated successfully")
            self._emit_pdf_completed(str(output), included_count)

        except Exception as e:
            self._state.phase = "error"
            msg = str(e)
            hint = ""
            if "Permission" in msg:
                hint = "\nThe output file may be open in another program (e.g. a PDF viewer). Close it and click Rebuild PDF again."
            elif "No pages" in msg:
                hint = "\nExtract pages first before generating a PDF."
            self._emit_error(f"PDF generation failed: {msg}{hint}")

        finally:
            self._pdf_thread = None

    # ── Telegram ─────────────────────────────────────────────────────────

    def send_pdf_to_telegram(self, pdf_path: str, token: str, chat_id: str,
                             caption: str = "") -> None:
        if not token.strip() or not chat_id.strip():
            raise RuntimeError(
                "Set the Telegram bot token and chat ID in Settings first")
        if not os.path.isfile(pdf_path):
            raise RuntimeError(f"PDF not found: {pdf_path}")
        if self._telegram_thread is not None and self._telegram_thread.is_alive():
            raise RuntimeError("A Telegram request is already running")

        self._telegram_thread = threading.Thread(
            target=self._run_send_pdf_to_telegram,
            args=(pdf_path, token.strip(), chat_id.strip(), caption),
            daemon=True,
        )
        self._telegram_thread.start()

    def _run_send_pdf_to_telegram(self, pdf_path: str, token: str,
                                  chat_id: str, caption: str):
        try:
            self._emit_log(f"Telegram: sending {Path(pdf_path).name}...")
            self._telegram_service.send_document(
                token, chat_id, Path(pdf_path), caption)
            self._emit_log("Telegram: sent")
            self._emit_telegram_sent(chat_id)
        except Exception as e:
            self._emit_log(f"Telegram: {e}")
            self._emit_telegram_failed(str(e))
        finally:
            self._telegram_thread = None

    def detect_telegram_chat(self, token: str) -> None:
        if not token.strip():
            raise RuntimeError("Enter the Telegram bot token first")
        if self._telegram_thread is not None and self._telegram_thread.is_alive():
            raise RuntimeError("A Telegram request is already running")

        self._telegram_thread = threading.Thread(
            target=self._run_detect_telegram_chat,
            args=(token.strip(),),
            daemon=True,
        )
        self._telegram_thread.start()

    def _run_detect_telegram_chat(self, token: str):
        try:
            chat_id, title = self._telegram_service.detect_chat(token)
            self._telegram_service.send_message(
                token, chat_id,
                "Score Extractor connected. Score PDFs will arrive in this chat.")
            self._emit_log(
                f"Telegram: connected to {title or chat_id}")
            self._emit_telegram_detected(chat_id)
        except Exception as e:
            self._emit_log(f"Telegram: {e}")
            self._emit_telegram_failed(str(e))
        finally:
            self._telegram_thread = None

    def regenerate_from_dir(self, score_dir: str, output_path: Optional[str] = None) -> None:
        if self.is_busy():
            raise RuntimeError("Extraction or PDF generation already in progress")

        sb_path = Path(score_dir)
        saved = read_saved_score(sb_path, self._file_service, self._config)
        if not saved.pages:
            raise RuntimeError(f"No page images found in {score_dir}/photos/")

        self._loaded_score_path = score_dir
        self._loaded_score_metadata = saved.metadata
        self._pages.set_pages(saved.pages)

        if output_path is None:
            output_path = str(sb_path / f"{sb_path.name}.pdf")

        self.generate_pdf(output_path)

    # ═════════════════════════════════════════════════════════════════════
    #  Score Management
    # ═════════════════════════════════════════════════════════════════════

    def list_saved_scores(self, output_folder: str) -> list[ScoreInfo]:
        results = self._file_service.list_saved_scores(output_folder)
        return [ScoreInfo(**r) for r in results]

    def load_saved_score(self, path: str) -> int:
        saved = read_saved_score(Path(path), self._file_service, self._config)

        self._loaded_score_path = path
        self._loaded_score_metadata = saved.metadata
        self._pages.set_pages(saved.pages)
        return len(self._pages)

    def delete_saved_score(self, path: str) -> None:
        import shutil
        score_path = Path(path)
        if not score_path.exists():
            return
        shutil.rmtree(score_path)
        if (self._loaded_score_path
                and os.path.abspath(self._loaded_score_path) == os.path.abspath(score_path)):
            self._pages.clear()
            self._loaded_score_path = None
            self._loaded_score_metadata = {}
        self._emit_log(f"Deleted: {path}")

    # ═════════════════════════════════════════════════════════════════════
    #  Re-extraction helpers
    # ═════════════════════════════════════════════════════════════════════

    def has_loaded_score(self) -> bool:
        return self._loaded_score_path is not None

    def get_loaded_score_path(self) -> Optional[str]:
        return self._loaded_score_path

    def get_loaded_score_metadata(self) -> dict:
        return dict(self._loaded_score_metadata)

    def is_loading_from_scratch(self) -> bool:
        return not self.has_loaded_score()

    def get_first_page_image(self) -> Optional[np.ndarray]:
        if self._pages:
            return self._pages[0].image
        return None

    def _read_metadata(self, score_dir) -> dict:
        return read_metadata(score_dir)

    @staticmethod
    def save_metadata(score_dir: str, data: dict) -> None:
        write_metadata(score_dir, data)

    def has_video(self) -> bool:
        return self._video_service is not None and self._video_info is not None

    # ═════════════════════════════════════════════════════════════════════
    #  Lifecycle
    # ═════════════════════════════════════════════════════════════════════

    def set_debug_mode(self, enabled: bool) -> None:
        self._debug_mode = enabled

    def is_debug_mode(self) -> bool:
        return self._debug_mode

    def open_debug_folder(self, score_dir: str) -> None:
        if not self._debug_mode:
            return
        debug_path = Path(score_dir) / "diagnostics"
        if debug_path.exists():
            os.startfile(str(debug_path.resolve()))

    def cleanup(self) -> None:
        self.close_video()
        self._pages.clear()

    def is_busy(self) -> bool:
        if self._download_thread is not None and self._download_thread.is_alive():
            return True
        if self._extraction_thread is not None and self._extraction_thread.is_alive():
            return True
        if self._pdf_thread is not None and self._pdf_thread.is_alive():
            return True
        return False
