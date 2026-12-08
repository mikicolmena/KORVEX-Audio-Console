"""Pantalla de carga: fondo negro con el logo en el centro mientras la app
se prepara (espera al servidor de audio y crea los canales)."""

import time

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QColor, QPainter
from PyQt6.QtWidgets import QApplication, QWidget

from korvex.meta import APP_NAME
from korvex.ui.branding import outlined_logo


class SplashScreen(QWidget):
    LOGO_SIZE = 180
    MIN_VISIBLE = 0.6      # s: si carga muy rápido, que no sea un parpadeo
    MAX_VISIBLE = 20.0     # s: pase lo que pase, no se queda para siempre

    def __init__(self, width: int = 1400, height: int = 780):
        super().__init__(None, Qt.WindowType.SplashScreen | Qt.WindowType.FramelessWindowHint)
        self.setWindowTitle(APP_NAME)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        screen = QApplication.primaryScreen()
        if screen is not None:
            geo = screen.availableGeometry()
            width, height = min(width, geo.width()), min(height, geo.height())
        self.resize(width, height)
        if screen is not None:
            self.move(geo.center() - self.rect().center())
        ratio = screen.devicePixelRatio() if screen is not None else 1.0
        self._logo = outlined_logo(self.LOGO_SIZE, ratio)
        self._shown_at = 0.0
        self._done = False
        self._on_done = None
        # Temporizador hijo: si la pantalla ya se cerró, muere con ella
        self._max_timer = QTimer(self)
        self._max_timer.setSingleShot(True)
        self._max_timer.timeout.connect(self.finish)
        self._max_timer.start(int(self.MAX_VISIBLE * 1000))

    def paintEvent(self, _event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#000000"))
        x = (self.width() - self.LOGO_SIZE) // 2
        y = (self.height() - self.LOGO_SIZE) // 2
        p.drawPixmap(x, y, self._logo)

    def show_now(self):
        """Muestra la pantalla y la pinta ya (antes de tareas que bloquean)."""
        self.show()
        self._shown_at = time.time()
        for _ in range(3):
            QApplication.processEvents()

    def when_done(self, callback):
        """`callback` se llama al cerrarse (para mostrar la ventana principal)."""
        self._on_done = callback

    def finish(self, *_):
        """Carga terminada: se cierra respetando el tiempo mínimo visible."""
        if self._done:
            return
        wait = self.MIN_VISIBLE - (time.time() - self._shown_at)
        if self._shown_at and wait > 0:
            QTimer.singleShot(int(wait * 1000), self.finish)
            return
        self._done = True
        if self._on_done:
            self._on_done()
        self.close()
