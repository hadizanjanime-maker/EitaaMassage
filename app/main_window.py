"""Single-user Persian desktop UI; all widgets are created in Python."""
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QLineEdit, QTextEdit, QFileDialog, QTableWidget, QTableWidgetItem,
    QMessageBox, QCheckBox, QSpinBox, QProgressBar, QHeaderView, QDialog, QFormLayout)
from app.excel_importer import import_contacts
from app.phone_normalizer import display_phone, normalize_phone
from app.settings import load_settings, save_settings
from app.storage import is_blocked, block_number, unblock_number, recent_log
from app.sender import SendWorker
from app import eitaa_client

class LoginDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("اتصال حساب شخصی ایتا")
        self.setMinimumWidth(420)
        self.challenge = None
        layout = QVBoxLayout(self)
        self.status = QLabel("برای اتصال، شماره حساب شخصی ایتا را وارد کنید.")
        self.phone = QLineEdit()
        self.phone.setPlaceholderText("09xxxxxxxxx")
        self.code = QLineEdit()
        self.code.setPlaceholderText("کد تأیید ایتا")
        self.code.hide()
        self.request_btn = QPushButton("دریافت کد ورود")
        self.login_btn = QPushButton("تأیید و اتصال")
        self.login_btn.hide()
        self.disconnect_btn = QPushButton("قطع اتصال")
        layout.addWidget(self.status); layout.addWidget(self.phone)
        layout.addWidget(self.request_btn); layout.addWidget(self.code)
        layout.addWidget(self.login_btn); layout.addWidget(self.disconnect_btn)
        self.request_btn.clicked.connect(self.request_code)
        self.login_btn.clicked.connect(self.complete)
        self.disconnect_btn.clicked.connect(self.disconnect)
        self.refresh()
    def refresh(self):
        state = eitaa_client.account_status()
        if state["connected"]:
            self.status.setText("حساب متصل است: " + display_phone(state["phone_number"]))
        else:
            self.status.setText("حسابی متصل نیست.")
    def request_code(self):
        try:
            self.challenge = eitaa_client.request_login_code(self.phone.text())
            self.status.setText("کد ورود درخواست شد. روش دریافت: " + str(self.challenge.get("delivery", ""))
                                + "\nکد را وارد کنید. کد فقط در حافظه موقت نگهداری می‌شود.")
            self.code.show(); self.login_btn.show()
        except Exception as exc: QMessageBox.critical(self, "خطای ورود", str(exc))
    def complete(self):
        try:
            result = eitaa_client.complete_login(self.challenge, self.code.text())
            QMessageBox.information(self, "اتصال موفق", "حساب ایتا متصل شد: " + display_phone(result["phone_number"]))
            self.accept()
        except Exception as exc: QMessageBox.critical(self, "خطای ورود", str(exc))
    def disconnect(self):
        if QMessageBox.question(self, "قطع اتصال", "نشست حساب ایتا از این برنامه پاک شود؟") == QMessageBox.Yes:
            eitaa_client.disconnect(); self.refresh()

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("EitaaMassage | ارسال پیام از حساب شخصی ایتا")
        self.resize(1050, 760)
        self.contacts = []
        self.attachment = ""
        self.worker = None
        self.settings = load_settings()
        root = QWidget(); self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        top = QHBoxLayout()
        self.account_label = QLabel()
        self.account_btn = QPushButton("اتصال / تنظیم حساب ایتا")
        top.addWidget(self.account_label); top.addStretch(); top.addWidget(self.account_btn)
        layout.addLayout(top)
        import_row = QHBoxLayout()
        self.import_btn = QPushButton("دریافت فهرست از Excel")
        self.clear_btn = QPushButton("پاک‌کردن فهرست")
        self.file_label = QLabel("فایلی انتخاب نشده است")
        import_row.addWidget(self.import_btn); import_row.addWidget(self.clear_btn); import_row.addWidget(self.file_label, 1)
        layout.addLayout(import_row)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["شماره همراه", "نام", "رضایت دریافت پیام", "وضعیت"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setAlternatingRowColors(True)
        layout.addWidget(self.table, 3)
        message_header = QHBoxLayout()
        message_header.addWidget(QLabel("متن پیام"))
        self.insert_name_btn = QPushButton("＋ افزودن نام مخاطب")
        self.insert_name_btn.setToolTip("در محل مکان‌نما، متغیر {name} درج می‌شود و هنگام ارسال با نام هر مخاطب جایگزین خواهد شد.")
        message_header.addStretch(); message_header.addWidget(self.insert_name_btn)
        layout.addLayout(message_header)
        self.message = QTextEdit(); self.message.setPlaceholderText("متن پیام را وارد کنید…\nبرای درج نام هر مخاطب از دکمه «افزودن نام مخاطب» استفاده کنید.")
        self.message.setMinimumHeight(95); layout.addWidget(self.message)
        self.insert_name_btn.clicked.connect(self.insert_recipient_name)
        file_row = QHBoxLayout()
        self.file_btn = QPushButton("افزودن فایل یا تصویر (اختیاری)")
        self.remove_file_btn = QPushButton("حذف فایل")
        self.file_label_attachment = QLabel("فایلی انتخاب نشده است")
        self.photo_mode = QCheckBox("ارسال تصاویر به‌صورت عکس (نمایش داخل پیام)")
        self.photo_mode.setChecked(True)
        file_row.addWidget(self.file_btn); file_row.addWidget(self.remove_file_btn); file_row.addWidget(self.file_label_attachment, 1)
        layout.addLayout(file_row)
        layout.addWidget(self.photo_mode)
        settings_row = QHBoxLayout()
        settings_row.addWidget(QLabel("امضای انتهای پیام:"))
        self.signature = QLineEdit(str(self.settings.get("signature", "")))
        self.signature.setPlaceholderText("مثلاً نام مجموعه یا راه ارتباطی")
        settings_row.addWidget(self.signature, 1)
        settings_row.addWidget(QLabel("فاصله ارسال (ثانیه):"))
        self.delay = QSpinBox(); self.delay.setRange(10, 120); self.delay.setValue(max(10, int(self.settings.get("delay_seconds", 15))))
        settings_row.addWidget(self.delay)
        layout.addLayout(settings_row)
        consent_row = QHBoxLayout()
        self.consent = QCheckBox("تأیید می‌کنم شماره‌های انتخاب‌شده رضایت دریافت این پیام را دارند و درخواست عدم دریافت نداده‌اند.")
        self.mark_all_btn = QPushButton("علامت‌گذاری همه ردیف‌ها به‌عنوان رضایت‌دار")
        consent_row.addWidget(self.consent); consent_row.addWidget(self.mark_all_btn); layout.addLayout(consent_row)
        actions = QHBoxLayout()
        self.send_btn = QPushButton("شروع ارسال")
        self.stop_btn = QPushButton("توقف ارسال"); self.stop_btn.setEnabled(False)
        self.block_btn = QPushButton("افزودن شماره انتخاب‌شده به عدم ارسال")
        actions.addWidget(self.send_btn); actions.addWidget(self.stop_btn); actions.addWidget(self.block_btn)
        layout.addLayout(actions)
        self.progress = QProgressBar(); self.progress.setValue(0); layout.addWidget(self.progress)
        self.status = QLabel("آماده")
        layout.addWidget(self.status)
        self.log_btn = QPushButton("نمایش سوابق فنی ارسال")
        layout.addWidget(self.log_btn)
        self.import_btn.clicked.connect(self.load_excel)
        self.clear_btn.clicked.connect(self.clear_contacts)
        self.file_btn.clicked.connect(self.choose_file)
        self.remove_file_btn.clicked.connect(self.remove_file)
        self.account_btn.clicked.connect(self.manage_account)
        self.send_btn.clicked.connect(self.start_send)
        self.stop_btn.clicked.connect(self.stop_send)
        self.block_btn.clicked.connect(self.block_selected)
        self.log_btn.clicked.connect(self.show_log)
        self.mark_all_btn.clicked.connect(self.mark_all_consented)
        self.refresh_account()
    def insert_recipient_name(self):
        """Insert the per-recipient name placeholder at the message cursor."""
        self.message.insertPlainText("{name}")
        self.message.setFocus()
    def refresh_account(self):
        state = eitaa_client.account_status()
        self.account_label.setText("حساب متصل: " + display_phone(state["phone_number"]) if state["connected"] else "حساب ایتا متصل نیست")
    def manage_account(self):
        dialog = LoginDialog(self)
        dialog.exec()
        self.refresh_account()
    def load_excel(self):
        path, _ = QFileDialog.getOpenFileName(self, "انتخاب فایل مخاطبان", "", "Excel (*.xlsx *.xlsm)")
        if not path: return
        try:
            self.contacts = import_contacts(path)
            self.file_label.setText(Path(path).name)
            self.render_contacts()
            self.status.setText(f"{len(self.contacts)} شماره معتبر و یکتا وارد شد.")
        except Exception as exc: QMessageBox.critical(self, "خطای Excel", str(exc))
    def render_contacts(self):
        self.table.setRowCount(len(self.contacts))
        for row, contact in enumerate(self.contacts):
            self.table.setItem(row, 0, QTableWidgetItem(display_phone(contact["phone"])))
            self.table.setItem(row, 1, QTableWidgetItem(contact.get("name", "")))
            consent = QTableWidgetItem()
            consent.setFlags(consent.flags() | Qt.ItemIsUserCheckable)
            consent.setCheckState(Qt.Checked if contact.get("consent") else Qt.Unchecked)
            self.table.setItem(row, 2, consent)
            blocked = is_blocked(contact["phone"])
            self.table.setItem(row, 3, QTableWidgetItem("عدم ارسال" if blocked else "مجاز برای بررسی"))
    def mark_all_consented(self):
        if QMessageBox.question(self, "تأیید رضایت", "فقط در صورتی ادامه دهید که همه افراد این فهرست واقعاً با دریافت پیام موافقت کرده باشند. همه ردیف‌ها علامت‌گذاری شوند؟") != QMessageBox.Yes:
            return
        for row in range(self.table.rowCount()):
            cell = self.table.item(row, 2)
            if cell: cell.setCheckState(Qt.Checked)
    def mark_all_consented(self):
        if QMessageBox.question(self, "تأیید رضایت", "فقط در صورتی ادامه دهید که همه افراد این فهرست واقعاً با دریافت پیام موافقت کرده باشند. همه ردیف‌ها علامت‌گذاری شوند؟") != QMessageBox.Yes:
            return
        for row in range(self.table.rowCount()):
            cell = self.table.item(row, 2)
            if cell: cell.setCheckState(Qt.Checked)
    def clear_contacts(self):
        if self.worker and self.worker.isRunning(): return
        self.contacts = []; self.table.setRowCount(0); self.file_label.setText("فایلی انتخاب نشده است")
        self.consent.setChecked(False)
    def choose_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "انتخاب فایل برای ارسال", "", "همه فایل‌ها (*.*)")
        if path:
            self.attachment = path; self.file_label_attachment.setText(Path(path).name)
    def remove_file(self):
        self.attachment = ""; self.file_label_attachment.setText("فایلی انتخاب نشده است")
    def selected_contact(self):
        row = self.table.currentRow()
        return self.contacts[row] if 0 <= row < len(self.contacts) else None
    def block_selected(self):
        contact = self.selected_contact()
        if not contact:
            QMessageBox.information(self, "انتخاب شماره", "ابتدا یک ردیف از فهرست را انتخاب کنید."); return
        phone = contact["phone"]
        if is_blocked(phone):
            unblock_number(phone); self.status.setText("شماره از فهرست عدم ارسال خارج شد.")
        else:
            block_number(phone); self.status.setText("شماره به فهرست عدم ارسال اضافه شد.")
        self.render_contacts()
    def start_send(self):
        if not eitaa_client.account_status()["connected"]:
            QMessageBox.warning(self, "اتصال ایتا", "ابتدا حساب شخصی ایتا را متصل کنید."); return
        if not self.contacts:
            QMessageBox.warning(self, "فهرست خالی", "ابتدا فایل Excel را وارد کنید."); return
        if not self.attachment and not self.message.toPlainText().strip():
            QMessageBox.warning(self, "محتوای خالی", "متن پیام یا فایل را مشخص کنید."); return
        if not self.consent.isChecked():
            QMessageBox.warning(self, "تأیید رضایت", "برای شروع، تأیید رضایت دریافت پیام را فعال کنید."); return
        selected = []
        for row, contact in enumerate(self.contacts):
            cell = self.table.item(row, 2)
            if cell and cell.checkState() == Qt.Checked and not is_blocked(contact["phone"]):
                selected.append(contact)
        if not selected:
            QMessageBox.warning(self, "مخاطب مجاز", "هیچ شماره دارای رضایت و خارج از فهرست عدم ارسال وجود ندارد."); return
        estimate = max(0, len(selected)-1) * self.delay.value()
        if QMessageBox.question(self, "تأیید ارسال",
            f"پیام/فایل برای {len(selected)} شماره ارسال شود؟\nحداقل زمان انتظار بین ارسال‌ها {self.delay.value()} ثانیه است.\n"
            f"زمان تقریبی حداقل: {estimate//60} دقیقه و {estimate%60} ثانیه.\nارسال متوقف‌پذیر است.") != QMessageBox.Yes: return
        self.settings = save_settings({"signature": self.signature.text(), "delay_seconds": self.delay.value()})
        self.worker = SendWorker(selected, self.message.toPlainText(), self.attachment,
                                 self.settings["signature"], self.settings["delay_seconds"],
                                 send_as_photo=self.photo_mode.isChecked())
        self.worker.progress.connect(self.on_progress)
        self.worker.finished_summary.connect(self.on_finished)
        self.send_btn.setEnabled(False); self.stop_btn.setEnabled(True)
        self.progress.setMaximum(len(selected)); self.progress.setValue(0)
        self.worker.start()
    def stop_send(self):
        if self.worker: self.worker.stop()
        self.status.setText("درخواست توقف ثبت شد؛ ارسال جاری در صورت شروع‌شدن تکمیل می‌شود.")
        self.stop_btn.setEnabled(False)
    def on_progress(self, current, total, phone, status):
        self.progress.setMaximum(total); self.progress.setValue(current)
        self.status.setText(f"{current}/{total} | {display_phone(phone)} | {status}")
    def on_finished(self, sent, failed, stopped):
        self.send_btn.setEnabled(True); self.stop_btn.setEnabled(False)
        self.status.setText(f"پایان ارسال — موفق: {sent} | ناموفق/ردشده: {failed}" + (" | متوقف شد" if stopped else ""))
        QMessageBox.information(self, "گزارش ارسال", self.status.text())
        self.refresh_account()
    def show_log(self):
        rows = recent_log()
        text = "\n".join(f"{r[0]} | {display_phone(r[1])} | {r[2]} | {r[3]}" for r in rows) or "سابقه‌ای ثبت نشده است."
        QMessageBox.information(self, "سوابق فنی (بدون متن پیام)", text)
