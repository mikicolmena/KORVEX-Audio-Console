"""Diálogos: ecualizador, borrar/añadir canal y actualización."""

import html
from typing import Optional

from PyQt6.QtCore import QTimer, QUrl, Qt, pyqtSignal
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (
    QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout,
)

from korvex.audio.filters import EQ_MAX_DB, clean_eq
from korvex.audio.util import sanitize_channel_name
from korvex.i18n import N_, tr
from korvex.meta import APP_REPO_URL, APP_VERSION
from korvex.ui.style import BORDER, PANEL_BG, TEXT_MAIN, TEXT_MUTED
from korvex.ui.widgets import LabeledSlider
from korvex.updater import UpdateChecker, is_installed_package


class EqDialog(QDialog):
    """Graves / medios / agudos (±12 dB). Los cambios suenan al momento."""
    eq_changed = pyqtSignal(list)
    BAND_NAMES = (N_("Graves"), N_("Medios"), N_("Agudos"))

    def __init__(self, title: str, eq: list, parent=None, presets: Optional[dict] = None):
        super().__init__(parent)
        self.setWindowTitle(tr("Ecualizador")); self.setModal(True); self.setFixedWidth(460)
        l = QVBoxLayout(self); l.setContentsMargins(24, 24, 24, 24); l.setSpacing(12)
        t = QLabel(title); t.setObjectName("SettingLabel"); t.setTextFormat(Qt.TextFormat.PlainText)
        l.addWidget(t)
        self.sliders = []
        for name, g in zip(self.BAND_NAMES, clean_eq(eq)):
            ls = LabeledSlider(tr(name), -EQ_MAX_DB, EQ_MAX_DB, 1, "dB", live=True, signed=True)
            ls.set_value(g, force=True)
            ls.committed.connect(lambda _v: self._emit())
            l.addWidget(ls); self.sliders.append(ls)
        row = QHBoxLayout()
        b_reset = QPushButton(tr("Restablecer")); b_reset.clicked.connect(self._reset)
        b_close = QPushButton(tr("Cerrar")); b_close.setObjectName("PrimaryBtn")
        b_close.clicked.connect(self.accept)
        row.addWidget(b_reset); row.addStretch(); row.addWidget(b_close)
        l.addLayout(row)

    def values(self) -> list:
        return [float(s.value()) for s in self.sliders]

    def _emit(self):
        self.eq_changed.emit(self.values())

    def _reset(self):
        for s in self.sliders: s.set_value(0, force=True)
        self._emit()

class DeleteConfirmDialog(QDialog):
    def __init__(self, channel_name: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Confirmar borrado"))
        self.setModal(True); self.setFixedWidth(420)
        self._channel_name = channel_name
        l = QVBoxLayout(self); l.setContentsMargins(24, 24, 24, 24); l.setSpacing(14)
        safe = html.escape(channel_name)   # «<3 Música» rompía el texto enriquecido
        title = QLabel(tr("<b>¿Borrar el canal «{name}»?</b>", name=safe))
        title.setStyleSheet(f"color: {TEXT_MAIN}; font-size: 12pt;")
        title.setWordWrap(True); l.addWidget(title)
        warn = QLabel(tr("Todas las aplicaciones asignadas a este canal se moverán "
                         "a <b>System</b>. Esta acción no se puede deshacer."))
        warn.setObjectName("DangerWarn"); warn.setWordWrap(True); l.addWidget(warn)
        help_lbl = QLabel(tr("Escribe «<b>{name}</b>» para confirmar:", name=safe))
        help_lbl.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 10pt;")
        help_lbl.setWordWrap(True); l.addWidget(help_lbl)
        self.edit = QLineEdit(); self.edit.setPlaceholderText(channel_name)
        self.edit.textChanged.connect(self._on_text_changed)
        self.edit.returnPressed.connect(self._on_return)
        l.addWidget(self.edit)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok |
                              QDialogButtonBox.StandardButton.Cancel)
        self._ok_btn = bb.button(QDialogButtonBox.StandardButton.Ok)
        self._ok_btn.setObjectName("DangerBtn")
        self._ok_btn.setText(tr("Borrar")); self._ok_btn.setEnabled(False)
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
        l.addWidget(bb)

    def _on_text_changed(self, text):
        # Se compara normalizado: el nombre guardado lleva ’ en lugar de ' (ver
        # sanitize_channel_name) y si no, «Miki's» no se podía borrar nunca.
        self._ok_btn.setEnabled(
            sanitize_channel_name(text) == sanitize_channel_name(self._channel_name))

    def _on_return(self):
        if self._ok_btn.isEnabled(): self.accept()

class AddChannelDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Nuevo Canal")); self.setModal(True); self.setFixedWidth(380)
        l = QVBoxLayout(self); l.setContentsMargins(24, 24, 24, 24); l.setSpacing(16)
        lbl = QLabel(tr("Nombre del nuevo canal:"))
        lbl.setStyleSheet(f"font-weight: 700; color: {TEXT_MAIN};")
        l.addWidget(lbl)
        self.edit = QLineEdit()
        self.edit.setPlaceholderText(tr("Ej: Spotify, Discord, Navegador..."))
        self.edit.returnPressed.connect(self.accept)
        l.addWidget(self.edit)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok |
                              QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Ok).setObjectName("PrimaryBtn")
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
        l.addWidget(bb)
    def get_name(self): return self.edit.text().strip()

class UpdateDialog(QDialog):
    def __init__(self, updater: "UpdateChecker", parent=None):
        super().__init__(parent)
        self.updater = updater
        info = updater.latest
        self.setWindowTitle(tr("Actualización disponible")); self.resize(620, 520)
        l = QVBoxLayout(self); l.setContentsMargins(24, 24, 24, 24); l.setSpacing(14)
        title = QLabel(f"KORVEX Audio Console {info.get('version', '')}")
        title.setObjectName("SettingLabel"); title.setTextFormat(Qt.TextFormat.PlainText)
        l.addWidget(title)
        sub = QLabel(tr("Tienes la {version}. Tus canales, asignaciones y ajustes se mantienen.",
                        version=APP_VERSION))
        sub.setObjectName("SettingHint"); sub.setWordWrap(True); l.addWidget(sub)
        from PyQt6.QtWidgets import QTextBrowser
        notes = QTextBrowser(); notes.setOpenExternalLinks(True)
        notes.setStyleSheet(f"background-color: {PANEL_BG}; border: 1px solid {BORDER}; "
                            f"border-radius: 8px; padding: 10px; color: {TEXT_MAIN};")
        notes.setMarkdown(info.get("notes") or tr("Sin notas."))
        l.addWidget(notes, 1)
        self.lbl_status = QLabel(""); self.lbl_status.setObjectName("SettingHint")
        self.lbl_status.setWordWrap(True); self.lbl_status.setTextFormat(Qt.TextFormat.PlainText)
        l.addWidget(self.lbl_status)
        row = QHBoxLayout(); row.addStretch()
        self.btn_later = QPushButton(tr("Más tarde")); self.btn_later.clicked.connect(self.reject)
        self.can_install = is_installed_package() and bool(info.get("deb_url"))
        self.btn_go = QPushButton(tr("Actualizar ahora") if self.can_install else tr("Abrir descarga"))
        self.btn_go.setObjectName("PrimaryBtn")
        self.btn_go.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_go.clicked.connect(self._go)
        row.addWidget(self.btn_later); row.addWidget(self.btn_go)
        l.addLayout(row)
        updater.progress.connect(self.lbl_status.setText)
        updater.install_finished.connect(self._on_finished)

    def _go(self):
        if not self.can_install:
            QDesktopServices.openUrl(QUrl(self.updater.latest.get("page") or APP_REPO_URL))
            self.accept(); return
        self.btn_go.setEnabled(False); self.btn_later.setEnabled(False)
        self._installing = True
        self.updater.install()

    def reject(self):
        # Mientras descarga/instala no se cierra (Esc o la X): el reinicio lo
        # hace la ventana principal igualmente, pero así se ve cómo va
        if getattr(self, "_installing", False): return
        super().reject()

    def closeEvent(self, event):
        if getattr(self, "_installing", False): event.ignore(); return
        super().closeEvent(event)

    def _on_finished(self, ok: bool, msg: str):
        self._installing = False
        if ok:
            # El reinicio lo lanza MainWindow (ver _on_install_finished)
            self.lbl_status.setText(tr("Instalada. KORVEX se reinicia…"))
            QTimer.singleShot(800, self.accept)
        else:
            self.lbl_status.setText(msg)
            self.btn_go.setEnabled(True); self.btn_later.setEnabled(True)
