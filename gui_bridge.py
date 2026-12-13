from PyQt6.QtCore import QObject, pyqtSignal


class ExtractionSignals(QObject):
    progress      = pyqtSignal(str, float, str)
    page_detected = pyqtSignal(int, bytes)
    log           = pyqtSignal(str)
    error         = pyqtSignal(str)
    completed       = pyqtSignal(int)
    cancelled       = pyqtSignal()
    cancelled_with_pages = pyqtSignal(int)
    download_done   = pyqtSignal(str)
    pdf_completed     = pyqtSignal(str, int)
    telegram_sent     = pyqtSignal(str)
    telegram_detected = pyqtSignal(str)
    telegram_failed   = pyqtSignal(str)

    def wire(self, api):
        api.set_on_progress(lambda p, pc, d: self.progress.emit(p, pc, d))
        api.set_on_page_detected(lambda i, b: self.page_detected.emit(i, b))
        api.set_on_log(lambda m: self.log.emit(m))
        api.set_on_error(lambda m: self.error.emit(m))
        api.set_on_completed(lambda c: self.completed.emit(c))
        api.set_on_cancelled(lambda: self.cancelled.emit())
        api.set_on_cancelled_with_pages(lambda c: self.cancelled_with_pages.emit(c))
        api.set_on_download_completed(lambda p: self.download_done.emit(p))
        api.set_on_pdf_completed(lambda p, c: self.pdf_completed.emit(p, c))
        api.set_on_telegram_sent(lambda c: self.telegram_sent.emit(c))
        api.set_on_telegram_detected(lambda c: self.telegram_detected.emit(c))
        api.set_on_telegram_failed(lambda m: self.telegram_failed.emit(m))
