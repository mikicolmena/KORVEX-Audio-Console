"""«Sonando»: la portada de lo que suena para una tecla de la Stream Deck.

La portada la da cada reproductor por MPRIS (``mpris:artUrl``): Jellyfin la
manda dentro (``data:``), el navegador con la integración de Plasma como un
archivo (``file://``) y Spotify como una dirección (``https://``). Sin
portada, el icono de la aplicación. korvex.media decide qué reproductor se
enseña y lee la portada; aquí está lo que no necesita D-Bus: elegir el
reproductor, leer ``data:`` y ``file://`` y dibujar la tecla.
"""

import base64, configparser, os, urllib.parse
from typing import Dict, List, Optional, Sequence, Tuple

MAX_ART_BYTES = 10 << 20         # una portada más grande es basura (o no es una imagen)
KEY_PX = 144                     # la tecla en @2x: OpenDeck la escala a la de cada modelo
BADGE_PX = 52                    # icono de la aplicación encima de la portada
ART_SCHEMES = ("data:", "file://", "http://", "https://")


def pick(players: Sequence[Tuple[str, str, dict]], last: Optional[str]) -> Optional[str]:
    """players: [(nombre D-Bus, PlaybackStatus, Metadata)] -> el que se enseña.

    El que suena (si son varios, el último que empezó); si no suena nada, el
    último que sonó o el primero en pausa. Entre los que suenan gana uno con
    portada: Firefox publica dos reproductores para la misma pestaña (el
    suyo, sin portada, y el de la integración de Plasma, con ella)."""
    if not players: return None
    names = [n for n, _s, _m in players]
    playing = [n for n, s, _m in players if s == "Playing"]
    art = {n for n, _s, m in players if art_url(m)}
    if playing:
        if last in playing and (last in art or not art.intersection(playing)): return last
        return next((n for n in playing if n in art), playing[0])
    if last in names: return last
    paused = [n for n, s, _m in players if s == "Paused"]
    return (paused or names)[0]


def art_url(meta) -> str:
    url = meta.get("mpris:artUrl") if isinstance(meta, dict) else None
    url = url.strip() if isinstance(url, str) else ""
    return url if url.lower().startswith(ART_SCHEMES) else ""


def track(meta) -> Dict[str, str]:
    """Título y artista (para el título de la tecla, si se quiere)."""
    meta = meta if isinstance(meta, dict) else {}
    title = meta.get("xesam:title")
    artist = meta.get("xesam:artist")
    if isinstance(artist, (list, tuple)): artist = ", ".join(str(a) for a in artist if a)
    return {"title": str(title or "")[:200], "artist": str(artist or "")[:200]}


def read_local_art(url: str) -> Optional[bytes]:
    """Bytes de una portada ``data:`` o ``file://``; None si no es de esas o no vale."""
    try:
        if url.startswith("data:"):
            head, sep, body = url.partition(",")
            if not sep or not head[5:].startswith("image/"): return None
            if len(body) > MAX_ART_BYTES * 4 // 3 + 4: return None
            data = base64.b64decode(body) if head.endswith(";base64") \
                else urllib.parse.unquote_to_bytes(body)
            return data or None
        if url.startswith("file://"):
            path = urllib.parse.unquote(urllib.parse.urlsplit(url).path)
            if not os.path.isfile(path): return None
            if not 0 < os.path.getsize(path) <= MAX_ART_BYTES: return None
            with open(path, "rb") as f: return f.read(MAX_ART_BYTES + 1)[:MAX_ART_BYTES]
    except (OSError, ValueError):
        return None
    return None


def _app_dirs() -> List[str]:
    data = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    home = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    dirs = [home] + [d for d in data.split(":") if d]
    for extra in ("/var/lib/flatpak/exports/share", os.path.expanduser("~/.local/share/flatpak/exports/share"),
                  "/var/lib/snapd/desktop"):
        if extra not in dirs: dirs.append(extra)
    return [os.path.join(d, "applications") for d in dirs]


_ICONS: Dict[str, str] = {}


def desktop_icon(entry: str) -> str:
    """El ``Icon=`` del .desktop de un reproductor (``DesktopEntry`` en MPRIS):
    un nombre del tema de iconos o una ruta. "" si no hay."""
    entry = (entry or "").strip()
    if not entry or "/" in entry or len(entry) > 200: return ""
    if entry in _ICONS: return _ICONS[entry]
    icon = ""
    for d in _app_dirs():
        path = os.path.join(d, entry + ".desktop")
        if not os.path.isfile(path): continue
        cp = configparser.RawConfigParser(strict=False, interpolation=None)
        try:
            cp.read(path, encoding="utf-8")
            icon = cp.get("Desktop Entry", "Icon", fallback="").strip()
        except (configparser.Error, OSError, UnicodeDecodeError):
            icon = ""
        if icon: break
    if len(_ICONS) < 64: _ICONS[entry] = icon
    return icon


# ---------------- Dibujar la tecla (necesita Qt; hilo de la interfaz) ----------------
def _app_image(icon: str, entry: str, px: int):
    """Icono de la aplicación como QImage (o None)."""
    from PyQt6.QtGui import QIcon, QImage
    names = [n for n in (icon, entry, (entry or "").split(".")[-1].split("_")[0].lower()) if n]
    for n in names:
        if os.path.isabs(n):
            img = QImage(n)
            if not img.isNull(): return img
            continue
        qi = QIcon.fromTheme(n)
        if not qi.isNull():
            pm = qi.pixmap(px, px)
            if not pm.isNull(): return pm.toImage()
    return None


def _png(img) -> str:
    from PyQt6.QtCore import QBuffer, QByteArray, QIODevice
    ba = QByteArray(); buf = QBuffer(ba); buf.open(QIODevice.OpenModeFlag.WriteOnly)
    img.save(buf, "PNG"); buf.close()
    return "data:image/png;base64," + base64.b64encode(bytes(ba)).decode()


def key_images(art: Optional[bytes], icon: str = "", entry: str = "") -> Optional[Dict[str, str]]:
    """{"image": sonando, "image_paused": en pausa} como data: PNG, o None si
    no hay ni portada ni icono de la aplicación."""
    from PyQt6.QtCore import QRectF, Qt
    from PyQt6.QtGui import QColor, QImage, QPainter, QPainterPath
    s = KEY_PX
    cover = QImage()
    if art: cover.loadFromData(art)
    app = _app_image(icon, entry, s)
    if cover.isNull() and app is None: return None

    base = QImage(s, s, QImage.Format.Format_ARGB32_Premultiplied)
    base.fill(QColor("#15151C"))
    p = QPainter(base)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    if not cover.isNull():
        # La portada llena la tecla (recortada al centro: los pósters son altos)
        c = cover.scaled(s, s, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                         Qt.TransformationMode.SmoothTransformation)
        p.drawImage(0, 0, c, (c.width() - s) // 2, (c.height() - s) // 2, s, s)
        if app is not None:
            b, m = BADGE_PX * s // KEY_PX, 6
            r = QRectF(s - b - m, s - b - m, b, b)
            path = QPainterPath(); path.addRoundedRect(r, b * 0.24, b * 0.24)
            p.fillPath(path, QColor(11, 11, 14, 210))
            icon_img = app.scaled(int(b * 0.78), int(b * 0.78), Qt.AspectRatioMode.KeepAspectRatio,
                                  Qt.TransformationMode.SmoothTransformation)
            p.drawImage(int(r.center().x() - icon_img.width() / 2),
                        int(r.center().y() - icon_img.height() / 2), icon_img)
    else:
        a = app.scaled(int(s * 0.62), int(s * 0.62), Qt.AspectRatioMode.KeepAspectRatio,
                       Qt.TransformationMode.SmoothTransformation)
        p.drawImage((s - a.width()) // 2, (s - a.height()) // 2, a)
    p.end()

    paused = base.copy()
    p = QPainter(paused)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.fillRect(0, 0, s, s, QColor(0, 0, 0, 140))
    d = s * 0.42
    p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(11, 11, 14, 190))
    p.drawEllipse(QRectF((s - d) / 2, (s - d) / 2, d, d))
    p.setBrush(QColor("#ECECF1"))
    for x in (0.405, 0.535):
        p.drawRoundedRect(QRectF(x * s, 0.385 * s, 0.06 * s, 0.23 * s), 0.012 * s, 0.012 * s)
    p.end()
    return {"image": _png(base), "image_paused": _png(paused)}
