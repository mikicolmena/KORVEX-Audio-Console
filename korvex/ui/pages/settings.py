"""Página Ajustes."""

import html, os, time
from typing import Dict

from PyQt6.QtCore import QSize, QUrl, Qt, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFrame, QHBoxLayout, QLabel,
    QMessageBox, QPlainTextEdit, QPushButton, QScrollArea, QSlider, QVBoxLayout,
    QWidget,
)

from korvex.actions import CHANNEL_WORD, HELP_LINES, STEP
from korvex.autostart import disable_autostart, enable_autostart, is_autostart_enabled
from korvex.backup import describe, export_backup, read_backup
from korvex.i18n import LANGUAGES, language, resolve, set_language, tr
from korvex import opendeck
from korvex.meta import APP_COPYRIGHT, APP_NAME, APP_REPO_URL, APP_VERSION, LICENSE_TEXT
from korvex.prefs import load_ui_prefs, save_ui_prefs
from korvex.shortcuts import GlobalShortcuts
from korvex.ui.branding import app_icon
from korvex.ui.style import BORDER, PANEL_BG, TEXT_MAIN, TRANSPARENT
from korvex.ui.widgets import LabeledSlider, no_wheel, fit_margins


class SettingsPage(QWidget):
    prefs_changed = pyqtSignal()
    volume_cap_changed = pyqtSignal(int)        # 0 = sin tope
    shortcuts_toggled = pyqtSignal(bool)
    check_updates_requested = pyqtSignal()
    ducking_changed = pyqtSignal(dict)
    auto_assign_changed = pyqtSignal(dict)
    import_requested = pyqtSignal(dict)         # copia de seguridad leída y confirmada
    restart_requested = pyqtSignal()            # p. ej. tras cambiar el idioma

    def __init__(self, tray_available: bool = False, volume_cap: int = 0,
                 shortcuts_available: bool = False):
        super().__init__()
        self._tray_available = tray_available
        self._volume_cap = volume_cap
        self._shortcuts_available = shortcuts_available
        self._build_ui()

    def _build_ui(self):
        # Con scroll por si la ventana es baja: así ninguna tarjeta se aplasta
        outer = QVBoxLayout(self); outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea(); scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        # Si la ventana es más estrecha que el contenido, barra en vez de cortarlo
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        body = QWidget(); scroll.setWidget(body); outer.addWidget(scroll)
        l = QVBoxLayout(body); l.setContentsMargins(40, 40, 40, 40); l.setSpacing(20)
        fit_margins(scroll, l)
        l.setAlignment(Qt.AlignmentFlag.AlignTop)
        t = QLabel(tr("Ajustes")); t.setObjectName("PageTitle"); l.addWidget(t)
        card = QFrame(); card.setObjectName("ChannelStrip")
        cl = QVBoxLayout(card); cl.setContentsMargins(24, 20, 24, 20); cl.setSpacing(8)
        lbl_title = QLabel(tr("Iniciar con el sistema")); lbl_title.setObjectName("SettingLabel")
        cl.addWidget(lbl_title)
        lbl_hint = QLabel(tr("Si se activa, KORVEX Audio Console se lanzará al iniciar sesión "
                          "(crea un .desktop en ~/.config/autostart)."))
        lbl_hint.setObjectName("SettingHint"); lbl_hint.setWordWrap(True)
        cl.addWidget(lbl_hint)
        self.chk_autostart = QCheckBox(tr("Activar autostart"))
        self.chk_autostart.setChecked(is_autostart_enabled())
        self.chk_autostart.stateChanged.connect(self._on_autostart_toggled)
        cl.addWidget(self.chk_autostart)
        l.addWidget(card)
        l.addWidget(self._build_language_card())
        l.addWidget(self._build_tray_card())
        l.addWidget(self._build_safety_card())
        l.addWidget(self._build_ducking_card())
        l.addWidget(self._build_auto_assign_card())
        l.addWidget(self._build_shortcuts_card())
        l.addWidget(self._build_streamdeck_card())
        l.addWidget(self._build_backup_card())
        l.addWidget(self._build_updates_card())
        l.addWidget(self._build_about_card())
        l.addStretch()

    @staticmethod
    def _card(title: str, hint: str):
        card = QFrame(); card.setObjectName("ChannelStrip")
        cl = QVBoxLayout(card); cl.setContentsMargins(24, 20, 24, 20); cl.setSpacing(8)
        lbl = QLabel(title); lbl.setObjectName("SettingLabel"); cl.addWidget(lbl)
        h = QLabel(hint); h.setObjectName("SettingHint"); h.setWordWrap(True)
        h.setTextFormat(Qt.TextFormat.RichText)
        h.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        cl.addWidget(h)
        return card, cl, h

    # ---------------- Volumen máximo de seguridad ----------------
    def _build_safety_card(self) -> QFrame:
        card, cl, _ = self._card(
            tr("Volumen máximo de seguridad"),
            tr("Ningún canal podrá pasar de este volumen, ni desde KORVEX ni desde el control "
            "de volumen del sistema. Evita sustos con los altavoces."))
        self.chk_cap = QCheckBox(tr("Limitar el volumen de los canales"))
        self.chk_cap.setChecked(bool(self._volume_cap))
        cl.addWidget(self.chk_cap)
        row = QHBoxLayout(); row.setSpacing(12)
        self.cap_slider = no_wheel(QSlider(Qt.Orientation.Horizontal))
        self.cap_slider.setObjectName("AppFader")
        self.cap_slider.setRange(2, 20)          # x5: del 10 % al 100 %
        self.cap_slider.setValue((self._volume_cap or 80) // 5)
        self.cap_slider.setMaximumWidth(320)
        self.lbl_cap = QLabel(f"{self.cap_slider.value() * 5} %")
        self.lbl_cap.setObjectName("AppVolValue"); self.lbl_cap.setFixedWidth(48)
        row.addWidget(self.cap_slider, 1); row.addWidget(self.lbl_cap); row.addStretch()
        cl.addLayout(row)
        self.cap_slider.setEnabled(self.chk_cap.isChecked())
        self.cap_slider.valueChanged.connect(lambda v: self.lbl_cap.setText(f"{v * 5} %"))
        self.cap_slider.sliderReleased.connect(self._emit_cap)
        self.cap_slider.valueChanged.connect(
            lambda _v: None if self.cap_slider.isSliderDown() else self._emit_cap())
        self.chk_cap.toggled.connect(self._on_cap_toggled)
        return card

    def _on_cap_toggled(self, on: bool):
        self.cap_slider.setEnabled(on)
        self._emit_cap()

    def _emit_cap(self):
        cap = self.cap_slider.value() * 5 if self.chk_cap.isChecked() else 0
        if cap != self._volume_cap:
            self._volume_cap = cap
            self.volume_cap_changed.emit(cap)

    # ---------------- Ducking ----------------
    def _build_ducking_card(self) -> QFrame:
        card, cl, _ = self._card(
            tr("Ducking (bajar el resto cuando hablan)"),
            tr("Mientras suena un canal (p. ej. Discord), baja los que elijas (p. ej. Música y "
            "Juego) y los vuelve a subir poco a poco cuando deja de sonar."))
        self._duck_channels: Dict[str, str] = {}
        self._duck_cfg: dict = {}
        self.chk_duck = QCheckBox(tr("Activar ducking"))
        self.chk_duck.toggled.connect(lambda on: self._emit_duck(enabled=on))
        cl.addWidget(self.chk_duck)
        self.duck_box = QWidget(); self.duck_box.setStyleSheet(TRANSPARENT)
        dl = QVBoxLayout(self.duck_box); dl.setContentsMargins(0, 4, 0, 0); dl.setSpacing(10)
        row = QHBoxLayout(); row.setSpacing(12)
        lt = QLabel(tr("Cuando suene")); lt.setObjectName("SettingHint")
        self.duck_trigger = no_wheel(QComboBox()); self.duck_trigger.setFixedWidth(220)
        self.duck_trigger.activated.connect(
            lambda i: self._emit_duck(trigger=self.duck_trigger.itemData(i)) if i >= 0 else None)
        row.addWidget(lt); row.addWidget(self.duck_trigger); row.addStretch()
        dl.addLayout(row)
        lb = QLabel(tr("bajar estos canales:")); lb.setObjectName("SettingHint"); dl.addWidget(lb)
        self.duck_targets_box = QHBoxLayout(); self.duck_targets_box.setSpacing(16)
        self.duck_targets_box.addStretch()
        dl.addLayout(self.duck_targets_box)
        self._duck_checks: Dict[str, QCheckBox] = {}
        self.duck_level = LabeledSlider(tr("hasta el"), 0, 90, 5, "%")
        self.duck_level.committed.connect(lambda v: self._emit_duck(level=v))
        dl.addWidget(self.duck_level)
        cl.addWidget(self.duck_box)
        self.duck_box.setVisible(False)
        return card

    def _emit_duck(self, **changes):
        if "enabled" in changes and changes["enabled"]:
            cfg = self._duck_cfg
            # Primera vez: Discord (si existe) baja todo lo demás menos System
            if not cfg.get("trigger"):
                trig = next((sn for sn, n in self._duck_channels.items()
                             if "discord" in n.lower()), "")
                trig = trig or next((sn for sn in self._duck_channels
                                     if not sn.endswith("_system")), "")
                changes["trigger"] = trig
            if not cfg.get("targets"):
                trig = changes.get("trigger") or cfg.get("trigger", "")
                changes["targets"] = [sn for sn in self._duck_channels
                                      if sn != trig and not sn.endswith("_system")]
        if "trigger" in changes:
            targets = [t for t in (changes.get("targets") or self._duck_cfg.get("targets") or [])
                       if t != changes["trigger"]]
            changes["targets"] = targets
        self.duck_box.setVisible(self.chk_duck.isChecked())
        self.ducking_changed.emit(changes)

    def _on_duck_target(self, sn: str, on: bool):
        targets = [t for t in self._duck_cfg.get("targets", []) if t != sn]
        if on: targets.append(sn)
        self._duck_cfg["targets"] = targets
        self._emit_duck(targets=targets)

    @pyqtSlot(object)
    def on_state_updated(self, state):
        chans = {sn: state.channels[sn].name for sn in state.channel_order if sn in state.channels}
        d = state.ducking or {}
        self._duck_cfg = dict(d)
        if self.chk_duck.isChecked() != bool(d.get("enabled")):
            self.chk_duck.blockSignals(True); self.chk_duck.setChecked(bool(d.get("enabled")))
            self.chk_duck.blockSignals(False)
        self.duck_box.setVisible(bool(d.get("enabled")))
        if chans != self._duck_channels:
            self._duck_channels = chans
            self.duck_trigger.blockSignals(True); self.duck_trigger.clear()
            for sn, name in chans.items(): self.duck_trigger.addItem(name, sn)
            self.duck_trigger.blockSignals(False)
            for chk in self._duck_checks.values(): chk.setParent(None); chk.deleteLater()
            self._duck_checks.clear()
            for sn, name in chans.items():
                chk = QCheckBox(name)
                chk.toggled.connect(lambda on, sn=sn: self._on_duck_target(sn, on))
                self.duck_targets_box.insertWidget(self.duck_targets_box.count() - 1, chk)
                self._duck_checks[sn] = chk
        if not self.duck_trigger.view().isVisible():
            i = self.duck_trigger.findData(d.get("trigger", ""))
            if i >= 0 and i != self.duck_trigger.currentIndex():
                self.duck_trigger.blockSignals(True); self.duck_trigger.setCurrentIndex(i)
                self.duck_trigger.blockSignals(False)
        for sn, chk in self._duck_checks.items():
            chk.setVisible(sn != d.get("trigger"))
            on = sn in (d.get("targets") or [])
            if chk.isChecked() != on:
                chk.blockSignals(True); chk.setChecked(on); chk.blockSignals(False)
        self.duck_level.set_value(d.get("level", 30))
        self._update_auto_assign(state, chans)

    def _update_auto_assign(self, state, chans: dict):
        a = state.auto_assign or {}
        self._auto_cfg = dict(a)
        names = list(chans.values())
        if names != self._auto_channels:
            self._auto_channels = names
            self.auto_combo.blockSignals(True); self.auto_combo.clear()
            for n in names:
                if n != "System": self.auto_combo.addItem(n, n)
            self.auto_combo.blockSignals(False)
        if self.chk_auto.isChecked() != bool(a.get("enabled")):
            self.chk_auto.blockSignals(True); self.chk_auto.setChecked(bool(a.get("enabled")))
            self.chk_auto.blockSignals(False)
        if not self.auto_combo.view().isVisible():
            i = self.auto_combo.findData(a.get("channel", ""))
            if i >= 0 and i != self.auto_combo.currentIndex():
                self.auto_combo.setCurrentIndex(i)

    # ---------------- Idioma ----------------
    def _build_language_card(self) -> QFrame:
        # Título en los dos idiomas: que se encuentre aunque no entiendas el actual
        card, cl, _ = self._card("Idioma · Language", tr(
            "Idioma de la interfaz. «Automático» usa el del sistema: español si tu "
            "sistema está en español y, si no, inglés."))
        row = QHBoxLayout()
        self.lang_combo = no_wheel(QComboBox()); self.lang_combo.setFixedWidth(280)
        for code, name in LANGUAGES:
            self.lang_combo.addItem(name or tr("Automático (idioma del sistema)"), code)
        i = self.lang_combo.findData(load_ui_prefs()["language"])
        self.lang_combo.setCurrentIndex(max(0, i))
        self.lang_combo.activated.connect(self._on_language)
        row.addWidget(self.lang_combo); row.addStretch()
        cl.addLayout(row)
        return card

    def _on_language(self, idx: int):
        code = self.lang_combo.itemData(idx)
        prefs = load_ui_prefs()
        if prefs["language"] == code: return
        prefs["language"] = code; save_ui_prefs(prefs)
        if resolve(code) == language(): return          # (el que ya se ve)
        # El aviso, en el idioma NUEVO (es el que la persona ha elegido entender)
        old = language(); set_language(resolve(code))
        title, text = tr("Idioma"), tr("El idioma cambiará al reiniciar KORVEX. ¿Reiniciar ahora?")
        set_language(old)
        if QMessageBox.question(self, title, text) == QMessageBox.StandardButton.Yes:
            self.restart_requested.emit()

    # ---------------- Atajos de teclado ----------------
    def _build_shortcuts_card(self) -> QFrame:
        orders = "".join(f"<br><code>{html.escape(cmd.replace('Canal', tr(CHANNEL_WORD)))}</code>"
                         f" — {html.escape(tr(desc, step=STEP))}"
                         for cmd, desc in HELP_LINES)
        if self._shortcuts_available:
            hint = (tr("Mutear un canal o el micrófono, subir o bajar el volumen, mutear todo o "
                    "mostrar la ventana desde cualquier sitio, también dentro de un juego. Las "
                    "acciones aparecen en <b>Preferencias del sistema → Atajos → KORVEX Audio "
                    "Console</b> sin ninguna tecla: tú eliges cuáles usar y KDE te avisa si "
                    "chocan con otro atajo."))
        else:
            hint = (tr("Tu escritorio no tiene el servicio de atajos de KDE, pero puedes crear "
                    "atajos personalizados que ejecuten las órdenes de abajo."))
        hint += (tr("<br><br>Para un Stream Deck, macros o atajos de otros escritorios: "
                 "<code>korvex-audio-console --action ORDEN</code>") + orders)
        card, cl, _ = self._card(tr("Atajos de teclado"), hint)
        prefs = load_ui_prefs()
        if self._shortcuts_available:
            self.chk_shortcuts = QCheckBox(tr("Activar atajos globales"))
            self.chk_shortcuts.setChecked(prefs["shortcuts_enabled"])
            cl.addWidget(self.chk_shortcuts)
            self.btn_keys = QPushButton(tr("Elegir teclas…"))
            self.btn_keys.setCursor(Qt.CursorShape.PointingHandCursor)
            self.btn_keys.setEnabled(prefs["shortcuts_enabled"])
            self.btn_keys.clicked.connect(self._open_key_settings)
            row = QHBoxLayout(); row.addWidget(self.btn_keys); row.addStretch()
            cl.addLayout(row)
            self.chk_shortcuts.toggled.connect(self._on_shortcuts_toggled)
        self.chk_osd = QCheckBox(tr("Mostrar un aviso en pantalla al usar un atajo "
                                 "(p. ej. «Gaming 45 %»)"))
        self.chk_osd.setChecked(prefs["osd_enabled"])
        self.chk_osd.toggled.connect(self._on_osd_toggled)
        cl.addWidget(self.chk_osd)
        return card

    def _on_osd_toggled(self, on: bool):
        prefs = load_ui_prefs(); prefs["osd_enabled"] = on; save_ui_prefs(prefs)

    # ---------------- Asignación automática de juegos ----------------
    def _build_auto_assign_card(self) -> QFrame:
        card, cl, _ = self._card(
            tr("Juegos nuevos a su canal"),
            tr("Cuando abras un juego de Steam, Epic, GOG, Heroic o Lutris que KORVEX aún no "
            "conoce, va directamente al canal que elijas. Luego puedes cambiarlo en "
            "Aplicaciones como cualquier otra app."))
        self._auto_cfg: dict = {}
        self._auto_channels: list = []
        row = QHBoxLayout(); row.setSpacing(12)
        self.chk_auto = QCheckBox(tr("Enviar los juegos nuevos a"))
        self.chk_auto.toggled.connect(self._on_auto_toggled)
        self.auto_combo = no_wheel(QComboBox()); self.auto_combo.setFixedWidth(220)
        self.auto_combo.activated.connect(
            lambda i: self.auto_assign_changed.emit({"channel": self.auto_combo.itemData(i)})
            if i >= 0 else None)
        row.addWidget(self.chk_auto); row.addWidget(self.auto_combo); row.addStretch()
        cl.addLayout(row)
        return card

    def _on_auto_toggled(self, on: bool):
        change = {"enabled": on}
        if on and not self._auto_cfg.get("channel"):
            # Primera vez: un canal que se llame como "game"/"juego", o el elegido
            names = [n for n in self._auto_channels if n != "System"]
            guess = next((n for n in names if any(w in n.lower() for w in ("gam", "jueg"))),
                         names[0] if names else "")
            if self.auto_combo.currentData(): guess = self.auto_combo.currentData()
            change["channel"] = guess
        self.auto_assign_changed.emit(change)

    # ---------------- Copia de seguridad ----------------
    # ---------------- Stream Deck (OpenDeck) ----------------
    def _build_streamdeck_card(self) -> QFrame:
        card, cl, _ = self._card(
            tr("Stream Deck (OpenDeck)"),
            tr("Con <b>OpenDeck</b> y el plugin de KORVEX, cada rueda de una Stream Deck+ "
               "controla un canal: girar = volumen, pulsar = mute, y su pantalla muestra el "
               "nombre y el volumen. También hay acciones para el micrófono y para las demás "
               "órdenes. Instálalo aquí y reinicia OpenDeck: aparece como «KORVEX Audio "
               "Console» en su lista de acciones."))
        row = QHBoxLayout(); row.setSpacing(12)
        self.btn_opendeck = QPushButton(tr("Instalar el plugin en OpenDeck"))
        self.btn_opendeck.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_opendeck.clicked.connect(self._install_opendeck)
        self.btn_opendeck.setEnabled(opendeck.plugin_source_dir() is not None)
        row.addWidget(self.btn_opendeck); row.addStretch()
        cl.addLayout(row)
        self.lbl_opendeck = QLabel(""); self.lbl_opendeck.setObjectName("SettingHint")
        self.lbl_opendeck.setWordWrap(True)
        cl.addWidget(self.lbl_opendeck)
        self._show_opendeck_status()
        return card

    def _show_opendeck_status(self):
        have = opendeck.installed_version()
        if have == APP_VERSION:
            self.lbl_opendeck.setText(tr("Plugin instalado (versión {version}).", version=have))
            self.btn_opendeck.setText(tr("Volver a instalar el plugin"))
        elif have:
            self.lbl_opendeck.setText(tr("Hay una versión anterior del plugin ({version}): "
                                         "instálalo de nuevo para actualizarlo.", version=have))
        elif opendeck.opendeck_present():
            self.lbl_opendeck.setText(tr("OpenDeck está instalado; el plugin todavía no."))
        else:
            self.lbl_opendeck.setText(tr("No se encuentra OpenDeck en este equipo. Puedes "
                                         "instalar el plugin igualmente y abrir OpenDeck después."))

    def _install_opendeck(self):
        try:
            dirs = opendeck.install_plugin()
        except OSError as e:
            QMessageBox.warning(self, tr("Stream Deck (OpenDeck)"),
                                tr("No se pudo instalar el plugin:\n{error}", error=e))
            return
        self._show_opendeck_status()
        QMessageBox.information(self, tr("Stream Deck (OpenDeck)"),
            tr("Plugin instalado en:\n{path}\n\nReinicia OpenDeck para que lo cargue.",
               path="\n".join(dirs)))

    def _build_backup_card(self) -> QFrame:
        card, cl, _ = self._card(
            tr("Copia de seguridad"),
            tr("Guarda en un archivo tus canales, asignaciones de apps, salidas, micrófono y "
            "preferencias, para recuperarlos o llevarlos a otro equipo."))
        row = QHBoxLayout(); row.setSpacing(12)
        b_exp = QPushButton(tr("Exportar ajustes…")); b_exp.setCursor(Qt.CursorShape.PointingHandCursor)
        b_exp.clicked.connect(self._export)
        b_imp = QPushButton(tr("Importar ajustes…")); b_imp.setCursor(Qt.CursorShape.PointingHandCursor)
        b_imp.clicked.connect(self._import)
        row.addWidget(b_exp); row.addWidget(b_imp); row.addStretch()
        cl.addLayout(row)
        return card

    def _export(self):
        default = os.path.join(os.path.expanduser("~"),
                               tr("korvex-ajustes-{date}.json", date=time.strftime("%Y-%m-%d")))
        path, _f = QFileDialog.getSaveFileName(self, tr("Exportar ajustes"), default,
                                               tr("Copia de KORVEX (*.json)"))
        if not path: return
        if not path.endswith(".json"): path += ".json"
        try:
            export_backup(path)
        except OSError as e:
            QMessageBox.warning(self, tr("Exportar ajustes"), tr("No se pudo guardar:\n{error}", error=e))
            return
        QMessageBox.information(self, tr("Exportar ajustes"), tr("Ajustes guardados en:\n{path}", path=path))

    def _import(self):
        path, _f = QFileDialog.getOpenFileName(self, tr("Importar ajustes"), os.path.expanduser("~"),
                                               tr("Copia de KORVEX (*.json)"))
        if not path: return
        try:
            data = read_backup(path)
        except ValueError as e:
            QMessageBox.warning(self, tr("Importar ajustes"), str(e))
            return
        ok = QMessageBox.question(
            self, tr("Importar ajustes"),
            describe(data) + "\n\n" + tr("Tus ajustes actuales se sustituirán (se guarda una "
                                         "copia por si acaso) y KORVEX se reiniciará. ¿Continuar?"))
        if ok == QMessageBox.StandardButton.Yes:
            self.import_requested.emit(data)

    def _on_shortcuts_toggled(self, on: bool):
        prefs = load_ui_prefs(); prefs["shortcuts_enabled"] = on; save_ui_prefs(prefs)
        self.btn_keys.setEnabled(on)
        self.shortcuts_toggled.emit(on)

    def _open_key_settings(self):
        if not GlobalShortcuts.open_settings():
            QMessageBox.information(self, tr("Atajos de teclado"),
                tr("Abre Preferencias del sistema → Atajos → KORVEX Audio Console."))

    # ---------------- Actualizaciones ----------------
    def _build_updates_card(self) -> QFrame:
        card, cl, _ = self._card(
            tr("Actualizaciones"),
            tr("KORVEX mira en GitHub si hay una versión nueva y te avisa; puedes instalarla "
            "con un clic (te pedirá tu contraseña)."))
        prefs = load_ui_prefs()
        self.chk_updates = QCheckBox(tr("Buscar actualizaciones automáticamente (al iniciar y cada 6 horas)"))
        self.chk_updates.setChecked(prefs["check_updates"])
        self.chk_updates.toggled.connect(self._on_updates_toggled)
        cl.addWidget(self.chk_updates)
        row = QHBoxLayout(); row.setSpacing(12)
        self.btn_check = QPushButton(tr("Buscar ahora"))
        self.btn_check.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_check.clicked.connect(self._on_check_now)
        self.lbl_update = QLabel(""); self.lbl_update.setObjectName("SettingHint")
        self.lbl_update.setTextFormat(Qt.TextFormat.PlainText)
        row.addWidget(self.btn_check); row.addWidget(self.lbl_update, 1)
        cl.addLayout(row)
        return card

    def _on_updates_toggled(self, on: bool):
        prefs = load_ui_prefs(); prefs["check_updates"] = on; save_ui_prefs(prefs)

    def _on_check_now(self):
        self.btn_check.setEnabled(False)
        self.lbl_update.setText(tr("Buscando…"))
        self.check_updates_requested.emit()

    def show_update_result(self, info: dict):
        self.btn_check.setEnabled(True)
        if info.get("error"):
            self.lbl_update.setText(tr("No se pudo comprobar: {error}", error=info["error"]))
        elif info.get("version"):
            self.lbl_update.setText(tr("Hay una versión nueva: {version}", version=info["version"]))
        else:
            self.lbl_update.setText(tr("Tienes la última versión ({version}).", version=APP_VERSION))

    def _build_tray_card(self) -> QFrame:
        card = QFrame(); card.setObjectName("ChannelStrip")
        cl = QVBoxLayout(card); cl.setContentsMargins(24, 20, 24, 20); cl.setSpacing(8)
        lbl = QLabel(tr("Segundo plano")); lbl.setObjectName("SettingLabel"); cl.addWidget(lbl)
        hint = QLabel(tr("El mezclador solo funciona mientras KORVEX está abierto. Con la "
                      "bandeja del sistema puedes quitar la ventana de en medio sin "
                      "cortar el enrutado de tus apps.") if self._tray_available else
                      tr("Tu escritorio no ofrece bandeja del sistema, así que estas "
                      "opciones no están disponibles."))
        hint.setObjectName("SettingHint"); hint.setWordWrap(True); cl.addWidget(hint)
        prefs = load_ui_prefs()
        self.chk_tray_icon = QCheckBox(tr("Mostrar el icono en la bandeja (mutear canales y el "
                                       "micrófono desde su menú)"))
        self.chk_tray_icon.setChecked(prefs["tray_icon"])
        self.chk_tray_close = QCheckBox(tr("Al cerrar la ventana, seguir funcionando en la bandeja"))
        self.chk_tray_close.setChecked(prefs["tray_on_close"])
        self.chk_start_min = QCheckBox(tr("Iniciar minimizado en la bandeja (al arrancar con el sistema)"))
        self.chk_start_min.setChecked(prefs["start_minimized"])
        for chk in (self.chk_tray_icon, self.chk_tray_close, self.chk_start_min):
            chk.setEnabled(self._tray_available)
            chk.toggled.connect(self._on_prefs_toggled)
            cl.addWidget(chk)
        return card

    def _on_prefs_toggled(self, _checked):
        prefs = load_ui_prefs()
        prefs["tray_icon"] = self.chk_tray_icon.isChecked()
        prefs["tray_on_close"] = self.chk_tray_close.isChecked()
        prefs["start_minimized"] = self.chk_start_min.isChecked()
        save_ui_prefs(prefs)
        if is_autostart_enabled():
            enable_autostart(prefs["start_minimized"])   # rehace el Exec con/sin --minimized
        self.prefs_changed.emit()

    def _build_about_card(self) -> QFrame:
        card = QFrame(); card.setObjectName("ChannelStrip")
        cl = QVBoxLayout(card); cl.setContentsMargins(24, 20, 24, 20); cl.setSpacing(10)

        head = QHBoxLayout(); head.setSpacing(14)
        icon = app_icon()
        if not icon.isNull():
            # El logo es negro: va sobre una placa clara para que se vea en el tema oscuro
            logo = QLabel(); logo.setPixmap(icon.pixmap(QSize(40, 40)))
            logo.setFixedSize(56, 56); logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
            logo.setStyleSheet(f"background-color: {TEXT_MAIN}; border-radius: 12px;")
            head.addWidget(logo)
        names = QVBoxLayout(); names.setSpacing(2)
        lbl_name = QLabel(APP_NAME); lbl_name.setObjectName("SettingLabel")
        lbl_ver = QLabel(tr("Versión {version} · Parte del ecosistema KORVEX", version=APP_VERSION))
        lbl_ver.setObjectName("SettingHint")
        lbl_ver.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        names.addWidget(lbl_name); names.addWidget(lbl_ver)
        head.addLayout(names, 1)
        cl.addLayout(head)

        legal = QLabel(APP_COPYRIGHT + ". " + tr("Software libre bajo licencia MIT. "
                                                 "Se ofrece «tal cual», sin garantía de ningún tipo."))
        legal.setObjectName("SettingHint"); legal.setWordWrap(True)
        cl.addWidget(legal)

        btns = QHBoxLayout(); btns.setSpacing(10)
        b_lic = QPushButton(tr("Ver licencia")); b_lic.setCursor(Qt.CursorShape.PointingHandCursor)
        b_lic.clicked.connect(self._show_license)
        b_src = QPushButton(tr("Código fuente")); b_src.setCursor(Qt.CursorShape.PointingHandCursor)
        b_src.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(APP_REPO_URL)))
        btns.addWidget(b_lic); btns.addWidget(b_src); btns.addStretch()
        cl.addLayout(btns)
        return card

    def _show_license(self):
        dlg = QDialog(self); dlg.setWindowTitle(tr("Licencia")); dlg.resize(620, 520)
        dl = QVBoxLayout(dlg); dl.setContentsMargins(24, 24, 24, 24); dl.setSpacing(14)
        txt = QPlainTextEdit(LICENSE_TEXT); txt.setReadOnly(True)
        txt.setStyleSheet(f"background-color: {PANEL_BG}; border: 1px solid {BORDER}; "
                          f"border-radius: 8px; padding: 10px; color: {TEXT_MAIN}; "
                          f"font-family: monospace; font-size: 9.5pt;")
        dl.addWidget(txt, 1)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        bb.rejected.connect(dlg.reject); dl.addWidget(bb)
        dlg.exec()

    def _on_autostart_toggled(self, _state):
        enabled = self.chk_autostart.isChecked()
        if enabled:
            if not enable_autostart():
                QMessageBox.warning(self, tr("Error"), tr("No se pudo activar el autostart."))
                self.chk_autostart.blockSignals(True)
                self.chk_autostart.setChecked(False)
                self.chk_autostart.blockSignals(False)
        else:
            if not disable_autostart():
                QMessageBox.warning(self, tr("Error"), tr("No se pudo desactivar el autostart."))
                self.chk_autostart.blockSignals(True)
                self.chk_autostart.setChecked(True)
                self.chk_autostart.blockSignals(False)
