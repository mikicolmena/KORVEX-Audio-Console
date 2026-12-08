"""Bibliotecas de juegos instaladas: Epic (launcher, Heroic, Legendary),
GOG/sideload de Heroic y Lutris."""

import json, os, re, threading, time
from typing import Dict, List, Optional

from korvex.apps.identity import windows_to_unix_path
from korvex.log import log_once
from korvex.meta import APP_VERSION


class EpicLibrary:
    """Juegos de la Epic Games Store instalados en Linux, se lancen desde el
    launcher oficial de Linux, Heroic, Legendary o el Epic de Windows dentro de
    un prefijo de Wine (Lutris, Bottles…). Con Proton todos suenan como
    «wine64-preloader»/«Unreal Engine»: el juego se reconoce por la carpeta
    donde está su .exe."""
    EGL_DIR = "~/.local/share/com.epicgames.eglv2"
    LEGENDARY_DIRS = ("~/.config/legendary",
                      "~/.config/heroic/legendaryConfig/legendary",
                      "~/.var/app/com.heroicgameslauncher.hgl/config/heroic/legendaryConfig/legendary")
    ICON_TYPES = ("AndroidIcon", "Thumbnail", "DieselGameBoxLogo", "DieselStoreFrontTall",
                  "DieselGameBoxTall", "DieselGameBox", "OfferImageTall")

    def __init__(self):
        self._games: List[dict] = []
        self._loaded_at = 0.0
        self._prefix_games: Dict[str, tuple] = {}     # prefijo de Wine -> (cuándo, juegos)
        self._downloading: set = set()

    @staticmethod
    def _read_json(path: str):
        try:
            with open(path, encoding="utf-8") as f: return json.load(f)
        except (OSError, ValueError):
            return None

    @classmethod
    def _icon_url(cls, key_images) -> str:
        imgs = {k.get("type"): k.get("url", "") for k in (key_images or []) if isinstance(k, dict)}
        for t in cls.ICON_TYPES:
            if imgs.get(t): return imgs[t]
        return ""

    def _load(self) -> List[dict]:
        games: List[dict] = []
        # 1) Launcher oficial de Linux
        base = os.path.expanduser(self.EGL_DIR)
        catalog = (self._read_json(os.path.join(base, "cache/prod/catalog-cache.json")) or {}).get("items", {})
        installs: Dict[str, dict] = {}
        try:
            with open(os.path.join(base, "installations.jsonl"), encoding="utf-8") as f:
                for line in f:
                    try: e = json.loads(line)
                    except ValueError: continue
                    iid = e.get("installationId")
                    if not iid: continue
                    if e.get("deleted"): installs.pop(iid, None)
                    elif e.get("dir"): installs[iid] = e
        except OSError:
            pass
        for e in installs.values():
            item = (catalog.get(e.get("itemId", "")) or {}).get("item") or {}
            title = item.get("title") or e.get("artifactId") or os.path.basename(e["dir"])
            games.append({"id": e.get("itemId") or e.get("artifactId") or title,
                          "title": title, "dir": e["dir"],
                          "icon_url": self._icon_url(item.get("keyImages"))})
        games += self._load_other_launchers()
        # 2) Heroic / Legendary
        for d in self.LEGENDARY_DIRS:
            d = os.path.expanduser(d)
            inst = self._read_json(os.path.join(d, "installed.json"))
            if not isinstance(inst, dict): continue
            for app, e in inst.items():
                if not isinstance(e, dict) or not e.get("install_path"): continue
                meta = (self._read_json(os.path.join(d, "metadata", f"{app}.json")) or {}).get("metadata") or {}
                games.append({"id": app, "title": e.get("title") or meta.get("title") or app,
                              "dir": e["install_path"], "icon_url": self._icon_url(meta.get("keyImages"))})
        return games

    HEROIC_DIRS = ("~/.config/heroic", "~/.var/app/com.heroicgameslauncher.hgl/config/heroic")
    LUTRIS_DIRS = ("~/.local/share/lutris", "~/.var/app/net.lutris.Lutris/data/lutris")

    def _load_other_launchers(self) -> List[dict]:
        """GOG y juegos añadidos a mano en Heroic, y la biblioteca de Lutris."""
        games: List[dict] = []
        for d in self.HEROIC_DIRS:
            d = os.path.expanduser(d)
            # GOG: instalados + títulos/portadas de la caché de la tienda
            inst = self._read_json(os.path.join(d, "gog_store", "installed.json")) or {}
            inst = inst.get("installed", inst) if isinstance(inst, dict) else inst
            lib = self._read_json(os.path.join(d, "store_cache", "gog_library.json")) or {}
            lib = lib.get("games", []) if isinstance(lib, dict) else lib
            info = {str(g.get("app_name")): g for g in lib if isinstance(g, dict)}
            for e in inst if isinstance(inst, list) else []:
                if not isinstance(e, dict) or not e.get("install_path"): continue
                g = info.get(str(e.get("appName")), {})
                games.append({"store": "gog", "id": str(e.get("appName")),
                              "title": g.get("title") or os.path.basename(e["install_path"]),
                              "dir": e["install_path"],
                              "icon_url": g.get("art_square") or g.get("art_cover") or ""})
            # Juegos añadidos a mano (sideload)
            side = self._read_json(os.path.join(d, "sideload_apps", "library.json")) or {}
            for g in side.get("games", []) if isinstance(side, dict) else []:
                folder = g.get("folder_name") or os.path.dirname(
                    (g.get("install") or {}).get("executable", "") or "")
                if g.get("title") and folder:
                    games.append({"store": "heroic", "id": str(g.get("app_name") or g["title"]),
                                  "title": g["title"], "dir": folder,
                                  "icon_url": g.get("art_square") or ""})
        for d in self.LUTRIS_DIRS:
            d = os.path.expanduser(d)
            db = os.path.join(d, "pga.db")
            if not os.path.isfile(db): continue
            try:
                import sqlite3
                con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=1)
                rows = con.execute("SELECT name, slug, directory FROM games "
                                   "WHERE installed = 1 AND directory != ''").fetchall()
                con.close()
            except Exception as e:
                log_once("GAMES", f"Lutris: {e}"); rows = []
            for name, slug, directory in rows:
                icon = ""
                for c in (os.path.join(d, "icons", f"{slug}.png"),
                          os.path.expanduser(f"~/.local/share/icons/hicolor/128x128/apps/lutris_{slug}.png"),
                          os.path.join(d, "coverart", f"{slug}.jpg")):
                    if os.path.isfile(c): icon = c; break
                games.append({"store": "lutris", "id": slug, "title": name,
                              "dir": directory, "icon_url": "", "icon_file": icon})
        return games

    def _prefix_manifests(self, prefix: str) -> List[dict]:
        """Epic de Windows instalado dentro del prefijo de Wine del juego."""
        cached = self._prefix_games.get(prefix)
        if cached and time.time() - cached[0] < 60: return cached[1]
        games = []
        mdir = os.path.join(prefix, "drive_c/ProgramData/Epic/EpicGamesLauncher/Data/Manifests")
        try: files = [f for f in os.listdir(mdir) if f.endswith(".item")]
        except OSError: files = []
        for fn in files:
            e = self._read_json(os.path.join(mdir, fn)) or {}
            loc = windows_to_unix_path(e.get("InstallLocation", ""), prefix)
            if loc and e.get("DisplayName"):
                games.append({"id": e.get("CatalogItemId") or e.get("AppName") or e["DisplayName"],
                              "title": e["DisplayName"], "dir": loc, "icon_url": ""})
        self._prefix_games[prefix] = (time.time(), games)
        return games

    def games(self) -> List[dict]:
        if time.time() - self._loaded_at > 60:      # juegos instalados con la app abierta
            self._loaded_at = time.time()
            try: self._games = self._load()
            except Exception as e:
                log_once("EPIC", f"biblioteca: {e}"); self._games = []
        return self._games

    def match(self, exe_paths: List[str], prefix: str = "") -> Optional[dict]:
        """El juego cuya carpeta contiene alguno de esos ejecutables."""
        games = self.games() + (self._prefix_manifests(prefix) if prefix else [])
        best, best_len = None, 0
        for path in exe_paths:
            lp = path.lower().rstrip("/") + "/"
            for g in games:
                d = os.path.normpath(g["dir"]).lower().rstrip("/") + "/"
                if lp.startswith(d) and len(d) > best_len:
                    best, best_len = g, len(d)
        return best

    def icon_path(self, game: dict) -> str:
        """Icono del juego (descargado una vez de la tienda y guardado en caché)."""
        if game.get("icon_file"): return game["icon_file"]
        url = game.get("icon_url", "")
        if not url: return ""
        safe = re.sub(r"[^\w-]", "_", str(game["id"]))[:80]
        path = os.path.join(os.path.expanduser("~/.cache/korvex-audio-console/icons"),
                            f"{game.get('store', 'epic')}_{safe}")
        for ext in (".png", ".jpg", ".webp"):
            if os.path.isfile(path + ext): return path + ext
        from urllib.parse import urlparse
        host = urlparse(url).hostname or ""
        allowed = ("epicgames.com", "gog-statics.com", "gog.com")
        if urlparse(url).scheme == "https" and any(host == a or host.endswith("." + a) for a in allowed) \
                and safe not in self._downloading:
            self._downloading.add(safe)
            threading.Thread(target=self._download, args=(url, path), daemon=True).start()
        return ""

    @staticmethod
    def _download(url: str, path: str):
        try:
            import urllib.request
            if "epicgames.com" in url:     # la CDN de Epic redimensiona: no bajar el original
                url += ("&" if "?" in url else "?") + "w=128&h=128&resize=1"
            req = urllib.request.Request(url,
                                         headers={"User-Agent": f"KORVEX-Audio-Console/{APP_VERSION}"})
            with urllib.request.urlopen(req, timeout=15) as r:
                data = r.read(2_000_000)
            if data[:4] == b"\x89PNG": ext = ".png"
            elif data[:3] == b"\xff\xd8\xff": ext = ".jpg"
            elif data[:4] == b"RIFF" and data[8:12] == b"WEBP": ext = ".webp"
            else: return                       # no es una imagen: no se guarda
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path + ".tmp", "wb") as f: f.write(data)
            os.replace(path + ".tmp", path + ext)
        except Exception as e:
            log_once("EPIC", f"icono: {e}")
            # Sin restos a medias en la caché si falla al escribir
            try: os.remove(path + ".tmp")
            except OSError: pass
