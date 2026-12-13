# GUI Design Specification

## Overview

PyQt6 graphical interface for non-technical users. Consumes `GuiApi` (`src/api/gui_api.py`) for all background operations.

## Project Layout

```
repo root/
├── app_gui.py          # Main window, tabs, layout
├── main.py             # CLI entrypoint
└── src/                # Library code
```

## Tab Layout

| Tab | Purpose |
|-----|---------|
| **Extract** | Unified entry point — fresh extraction or re-extraction |
| **Config** | Tune extraction parameters |

---

## Tab 1: Extract

Single unified interface driven by the **Project** field at the top.

### Project Field
- `QLineEdit` with `QCompleter` fed by `GuiApi.list_saved_scores(parent_dir)`
- Type new name + Enter → creates new project
- Select completion → loads existing score
- Parent directory persisted in `QSettings("ScoreExtractor", "App")`

### Video Controls
- Source toggle: Local file / YouTube URL
- Local: QLineEdit + Browse (filter: `*.mp4 *.avi *.mkv *.mov`)
- YouTube: QLineEdit + quality QComboBox + Download button
- **Disabled** when an existing score is loaded

### Preview Widget
- `CropPreviewWidget` — shows video frame (new) or first loaded page (existing)
- Fixed ratio mode: a draggable brass line sets the crop ratio spinbox
- Auto mode: tick **Top offset** in the crop row to show the line that marks
  where the kept band starts (detected score top + offset). Dragging it
  trims or keeps a header/lyric banner; it sets `boundary_top_offset_px`.
  Dashed lines mark the detected top and the crop end. The line is hidden
  and the checkbox disabled outside Auto.
- Auto and Full frame never move the crop-ratio line

### Seek Bar
- `DualHandleSeekBar` — start time + end duration
- Enabled for new projects, disabled when existing score loaded

### Crop Ratio Row
- QDoubleSpinBox (0.0–1.0, step 0.01, default **0.32**)
- Shows "(was X%)" label when existing score loaded
- "Set as Default" button saves to config
- In existing mode, changing spinbox calls `GuiApi.update_config({"default_crop_ratio": ratio})`; the crop is applied at PDF generation
- **Top offset** checkbox (Auto mode only): shows the top-of-band handle in
  the preview; the tick state is remembered in QSettings and the pixel offset
  stays in `boundary_top_offset_px`

### Output PDF
- QLineEdit for PDF filename (defaults to project name)

### Progress & Log
- QProgressBar (0–100%)
- QTextEdit (read-only, max 140px)

### Action Buttons (state-driven)

| State | Buttons | Behavior |
|-------|---------|----------|
| New project + video ready | **Start Extraction** | Full pipeline |
| Extraction complete / existing score | **Review Pages**, **Rebuild PDF**, **Re-extract** | Review opens after extraction; closing it rebuilds the PDF automatically when pages changed, or when no PDF exists. Rebuild PDF stays disabled while no page is included |
| Existing score loaded | **Review Pages**, **Rebuild PDF**, **Re-extract** | An existing PDF is adopted, so Open/Send work without a rebuild; Review edits flags and rebuilds on close when changed |
| Busy (download/extract) | **Cancel** | Calls `GuiApi.cancel_extraction()` |
| Busy (PDF) | none | PDF generation is not cancellable |
| PDF complete | **Open PDF**, **Send to Telegram**, **Review Pages**, **Rebuild PDF** | `os.startfile(output_path)`; a rebuild reads the current crop/settings, which Review does not change |

Review is part of the extraction flow: completing extraction, or cancelling
after pages were captured, opens the review window. Closing it saves the page
flags and rebuilds the PDF when a page changed or no PDF exists. Auto-rebuild
success reads “PDF updated — N pages”; failure reads “PDF not updated — close
the PDF and click Rebuild PDF”.

Confirmation dialogs use `.danger` for the destructive action and `.secondary`
for Cancel; Cancel is the Enter default and hand-built dialogs omit the stock
blue question icon.

The Extract tab scrolls its form when the window is too short. The action bar
stays pinned at the bottom, so Review Pages and Rebuild PDF remain reachable
without scrolling. The crop preview keeps its 240px minimum height and never
overlaps the controls beneath it.

### Cancel Button
- Enabled only during extraction or a YouTube download
- Calls `GuiApi.cancel_extraction()`

---

## Tab 2: Config

**Basic Settings** (inline):
- Crop ratio (0.0–1.0, step 0.01, default 0.32)
- Page change sensitivity (0.0–1.0, step 0.01, default 0.96)
- Min seconds between captures (0.0–60.0, step 0.5, default 3.0)
- OCR confidence (0–100, default 40)

**Advanced Settings** (QGroupBox):
- Frame check interval, Top analysis ratio, A/B capture delays, B overlay width
- Deduplication: Duplicate top ratio, Pixel/row similarity, Row coverage
- OCR horizontal ratio, Crop line offset, Crop top offset, Blank content std threshold
- Bar min diff threshold, Bar overlay offset

**Debug mode checkbox**

All changes auto-apply via `GuiApi.update_config()`.

---

## Thread Bridge

```python
class ExtractionSignals(QObject):
    progress      = pyqtSignal(str, float, str)
    page_detected = pyqtSignal(int, bytes)
    log           = pyqtSignal(str)
    error         = pyqtSignal(str)
    completed     = pyqtSignal(int)
    cancelled     = pyqtSignal()
    download_done = pyqtSignal(str)     # YouTube download finished
```

---

## Packaging

```powershell
pip install pyinstaller
pyinstaller --onefile --windowed --name ScoreExtractor --upx-dir="C:\upx" app_gui.py
```

- `--onefile` produces single `.exe`
- `--windowed` suppresses console
- UPX reduces size 30–50%
- Expected size: ~150MB