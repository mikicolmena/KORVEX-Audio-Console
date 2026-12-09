"""Actualizaciones desde GitHub Releases: consulta, descarga y verificación
del .deb e instalación con pkexec."""

import json, os, re, shutil, subprocess, sys

from PyQt6.QtCore import QObject, QUrl, pyqtSignal

from korvex.i18n import tr
from korvex.meta import APP_REPO_URL, APP_VERSION


def version_tuple(v: str) -> tuple:
    nums = re.findall(r"\d+", (v or "").split("-")[0])
    return tuple(int(n) for n in nums[:4]) or (0,)

def is_installed_package() -> bool:
    """True si corre desde el .deb instalado (solo entonces se puede
    actualizar desde la app; desde el código fuente se abre la web)."""
    return os.path.abspath(sys.argv[0]).startswith("/usr/lib/korvex-audio-console/") \
        and os.path.isfile("/usr/bin/korvex-audio-console")

def updates_dir() -> str:
    return os.path.expanduser("~/.cache/korvex-audio-console/updates")


def clean_update_cache(folder: str = ""):
    """Borra los .deb descargados. Ya no sirven: o se instalaron (la app se
    reinició con la versión nueva) o la instalación falló. Antes se quedaban
    ahí para siempre, uno por actualización."""
    folder = folder or updates_dir()
    try: names = os.listdir(folder)
    except OSError: return
    for n in names:
        if n.endswith(".deb"):
            try: os.remove(os.path.join(folder, n))
            except OSError: pass


class UpdateChecker(QObject):
    """Consulta la última release en GitHub y descarga/instala su .deb.
    Todo asíncrono (QNetworkAccessManager / QProcess): la interfaz no se
    bloquea y el audio sigue funcionando mientras tanto."""
    checked = pyqtSignal(dict)        # {} = al día; {"error": …}; o datos de la versión nueva
    progress = pyqtSignal(str)        # texto de estado durante la descarga/instalación
    install_finished = pyqtSignal(bool, str)

    API_URL = "https://api.github.com/repos/mikicolmena/KORVEX-Audio-Console/releases/latest"
    PKG = "korvex-audio-console"

    def __init__(self, parent=None):
        super().__init__(parent)
        from PyQt6.QtNetwork import QNetworkAccessManager
        self._nam = QNetworkAccessManager(self)
        # Búsqueda y descarga van por separado: antes compartían variable y, si
        # coincidían, la búsqueda procesaba la descarga a medias
        self._check_reply = None
        self._dl_reply = None
        self._proc = None
        self.latest: dict = {}
        clean_update_cache()

    def busy(self) -> bool:
        """Descargando o instalando."""
        return self._dl_reply is not None or self._proc is not None

    def _request(self, url: str):
        from PyQt6.QtNetwork import QNetworkRequest
        req = QNetworkRequest(QUrl(url))
        req.setRawHeader(b"User-Agent", f"KORVEX-Audio-Console/{APP_VERSION}".encode())
        req.setRawHeader(b"Accept", b"application/vnd.github+json")
        req.setTransferTimeout(20000)
        return req

    def check(self):
        if self._check_reply is not None: return
        self._check_reply = self._nam.get(self._request(self.API_URL))
        self._check_reply.finished.connect(self._on_checked)

    def _on_checked(self):
        reply, self._check_reply = self._check_reply, None
        if reply is None: return
        reply.deleteLater()
        from PyQt6.QtNetwork import QNetworkReply
        if reply.error() != QNetworkReply.NetworkError.NoError:
            self.checked.emit({"error": reply.errorString()}); return
        try:
            data = json.loads(bytes(reply.readAll()).decode("utf-8"))
            tag = str(data.get("tag_name", ""))
            deb = next((a for a in data.get("assets", [])
                        if str(a.get("name", "")).endswith("_all.deb")
                        and str(a.get("name", "")).startswith(self.PKG + "_")), None)
            info = {"version": tag.lstrip("vV"), "page": data.get("html_url", APP_REPO_URL),
                    "notes": str(data.get("body") or ""), "title": str(data.get("name") or tag)}
            if deb:
                info["deb_url"] = deb.get("browser_download_url", "")
                info["deb_name"] = deb.get("name", "")
                dg = str(deb.get("digest") or "")
                info["sha256"] = dg.split(":", 1)[1].lower() if dg.startswith("sha256:") else ""
            if version_tuple(info["version"]) > version_tuple(APP_VERSION):
                if not self.busy(): self.latest = info   # no cambiar lo que se instala
                self.checked.emit(info)
            else:
                if not self.busy(): self.latest = {}
                self.checked.emit({})
        except Exception as e:
            self.checked.emit({"error": tr("respuesta no válida: {error}", error=e)})

    # ---------------- Descarga + instalación ----------------
    def install(self):
        if self.busy(): return
        info = self.latest
        if not info.get("deb_url"):
            self.install_finished.emit(False, tr("Esta versión no tiene paquete .deb")); return
        if not re.fullmatch(r"[\w.+-]+\.deb", info.get("deb_name", "")):
            self.install_finished.emit(False, tr("Nombre de paquete no válido")); return
        if not re.fullmatch(r"[0-9a-f]{64}", info.get("sha256", "")):
            # Sin la suma publicada no se puede comprobar que el archivo llegó entero
            # y sin cambios: mejor no instalar nada
            self.install_finished.emit(False, tr("La versión publicada no trae su suma "
                                                 "SHA-256: no se puede comprobar. No se instala."))
            return
        self.progress.emit(tr("Descargando…"))
        self._dl_reply = self._nam.get(self._request(info["deb_url"]))
        self._dl_reply.downloadProgress.connect(self._on_dl_progress)
        self._dl_reply.finished.connect(self._on_downloaded)

    def _on_dl_progress(self, got, total):
        if total > 0: self.progress.emit(tr("Descargando… {pct} %", pct=int(got * 100 / total)))

    def _on_downloaded(self):
        reply, self._dl_reply = self._dl_reply, None
        if reply is None: return
        reply.deleteLater()
        from PyQt6.QtNetwork import QNetworkReply
        if reply.error() != QNetworkReply.NetworkError.NoError:
            self.install_finished.emit(False, tr("No se pudo descargar: {error}",
                                                 error=reply.errorString())); return
        data = bytes(reply.readAll())
        info = self.latest
        import hashlib
        digest = hashlib.sha256(data).hexdigest()
        if not info.get("sha256") or digest != info["sha256"]:
            self.install_finished.emit(False, tr("El archivo descargado no coincide con el "
                                              "publicado (suma SHA-256). No se instala.")); return
        folder = updates_dir()
        path = os.path.join(folder, info["deb_name"])
        try:
            os.makedirs(folder, exist_ok=True)
            with open(path, "wb") as f: f.write(data)
        except OSError as e:
            self.install_finished.emit(False, tr("No se pudo guardar: {error}", error=e)); return
        # Que sea de verdad nuestro paquete y la versión anunciada
        try:
            out = subprocess.run(["dpkg-deb", "-f", path, "Package", "Version"],
                                 capture_output=True, text=True, timeout=10).stdout
            fields = dict(l.split(": ", 1) for l in out.splitlines() if ": " in l)
        except Exception:
            fields = {}
        if fields.get("Package") != self.PKG or fields.get("Version") != info["version"]:
            clean_update_cache()
            self.install_finished.emit(False, tr("El paquete descargado no es válido.")); return
        self._install_deb(path)

    def _install_deb(self, path: str):
        from PyQt6.QtCore import QProcess
        if not shutil.which("pkexec"):
            clean_update_cache()
            self.install_finished.emit(False, tr("Falta pkexec (polkit) para pedir permisos.")); return
        self.progress.emit(tr("Instalando… (introduce tu contraseña)"))
        self._proc = QProcess(self)
        self._proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self._proc.finished.connect(self._on_installed)
        # apt resuelve las dependencias nuevas (p. ej. plugins de audio)
        self._proc.start("pkexec", ["apt-get", "install", "-y", path])

    def _on_installed(self, code, _status):
        out = bytes(self._proc.readAll()).decode(errors="replace") if self._proc else ""
        self._proc = None
        clean_update_cache()       # instalado o no, el .deb ya no hace falta
        if code == 0:
            self.install_finished.emit(True, tr("Actualización instalada"))
        elif code in (126, 127):
            self.install_finished.emit(False, tr("Instalación cancelada (no se dio permiso)."))
        else:
            last = "\n".join(out.strip().splitlines()[-4:])
            self.install_finished.emit(False, tr("apt terminó con error {code}.", code=code)
                                       + "\n" + last)
