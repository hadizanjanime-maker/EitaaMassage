"""Sequential, cancellable sender with conservative pacing."""
import time
from PySide6.QtCore import QThread, Signal
from app import eitaa_client
from app.storage import is_blocked, record_result

class SendWorker(QThread):
    progress = Signal(int, int, str, str)
    finished_summary = Signal(int, int, bool)
    def __init__(self, contacts, message, attachment, signature, delay):
        super().__init__()
        self.contacts = contacts
        self.message = message
        self.attachment = attachment
        self.signature = signature
        self.delay = max(10, int(delay))
        self._stop_requested = False
    def stop(self):
        self._stop_requested = True
    def run(self):
        sent = failed = 0
        total = len(self.contacts)
        body = self.message.strip()
        signature = self.signature.strip()
        if signature:
            body = (body + "\n\n" + signature).strip()
        caption = body
        for index, contact in enumerate(self.contacts, 1):
            if self._stop_requested: break
            phone = contact["phone"]
            if is_blocked(phone):
                failed += 1
                self.progress.emit(index, total, phone, "مسدود؛ ارسال نشد")
                continue
            try:
                if self.attachment:
                    eitaa_client.send_file(phone, self.attachment, caption, contact.get("name", ""))
                else:
                    eitaa_client.send_text(phone, body, contact.get("name", ""))
                sent += 1
                record_result(phone, "sent")
                status = "ارسال پذیرفته شد"
            except Exception as exc:
                failed += 1
                record_result(phone, "failed", type(exc).__name__)
                status = str(exc)[:240]
            self.progress.emit(index, total, phone, status)
            if index < total and not self._stop_requested:
                # Never attempt to evade provider limits; use a deliberate, visible pause.
                for _ in range(self.delay):
                    if self._stop_requested: break
                    time.sleep(1)
        self.finished_summary.emit(sent, failed, self._stop_requested)
