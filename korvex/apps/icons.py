"""Índice de iconos de apps a partir de los .desktop instalados."""

import os, re, threading, time
from typing import Dict, List, Optional


class DesktopIconIndex:
    """Encuentra el icono de una app como lo hace el menú de aplicaciones: por
    sus archivos .desktop (Icon=…) y buscando ese icono en todos los temas y
    en /usr/share/pixmaps. Hace falta porque muchas apps (Discord, por ejemplo)
    no mandan icono en su flujo de audio, se llaman distinto que su icono
    ("Discord" vs "discord") o solo lo instalan en pixmaps."""

    ICON_EXTS = (".png", ".svg", ".xpm")
    # Procesos auxiliares cuyo icono es el de su app principal
    ALIASES = {"steamwebhelper": "steam", "chrome": "google-chrome",
               "chromium-browser": "chromium", "spotify-launcher": "spotify"}

    def __init__(self):
        self._map: Optional[Dict[str, str]] = None
        self._normed: Dict[str, str] = {}
        self._names: List[tuple] = []
        self._built_at = 0.0
        self._rebuilding = False
        self._file_cache: Dict[str, str] = {}

    @staticmethod
    def _data_dirs() -> List[str]:
        home = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
        dirs = [home] + (os.environ.get("XDG_DATA_DIRS") or
                         "/usr/local/share:/usr/share").split(":")
        dirs += [os.path.expanduser("~/.local/share/flatpak/exports/share"),
                 "/var/lib/flatpak/exports/share", "/var/lib/snapd/desktop"]
        seen, res = set(), []
        for d in dirs:
            if d and d not in seen:
                seen.add(d); res.append(d)
        return res

    @staticmethod
    def _exec_names(exec_line: str) -> List[str]:
        toks = [t.strip('"\'') for t in exec_line.split()]
        toks = [t for t in toks if t and not t.startswith("%")]
        while toks and (toks[0] == "env" or ("=" in toks[0] and not toks[0].startswith("/"))):
            toks.pop(0)
        if not toks: return []
        names = [os.path.basename(toks[0])]
        if names[0] == "flatpak" and "run" in toks:
            run = toks[toks.index("run") + 1:]
            rest = [t for t in run if not t.startswith("-")]
            if rest: names.append(rest[0])
            # El ejecutable de dentro del Flatpak (es lo que sale en el flujo)
            for t in run:
                if t.startswith("--command="):
                    names.append(os.path.basename(t.split("=", 1)[1]))
        elif names[0] in ("wine", "wine64", "wine-stable", "start") or "wine" in names[0]:
            # Accesos de programas de Wine: el .exe/.lnk que lanzan
            for t in toks[1:]:
                base = re.split(r"[\\/]", t)[-1]
                if base.lower().endswith((".exe", ".lnk")):
                    names += [base, base[:-4]]
        elif names[0] in ("sh", "bash", "python3", "python", "java") and len(toks) > 1:
            names.append(os.path.basename(toks[-1]).rsplit(".", 1)[0])
        return [n for n in names if n not in ("flatpak", "sh", "bash", "env", "python3",
                                              "python", "java", "start", "wine", "wine64")]

    @staticmethod
    def norm(name: str) -> str:
        """Clave sin espacios, guiones ni mayúsculas: "Battle.net" = "battlenet"."""
        return re.sub(r"[^a-z0-9]", "", (name or "").lower())

    def _build(self):
        self._map, self._normed, self._names = self._scan()

    def _rebuild_in_background(self):
        """Relectura periódica fuera del hilo de la interfaz: con muchos
        Flatpak/Snap recorrer las carpetas de .desktop puede tardar. Mientras
        tanto se sigue usando el índice anterior."""
        try:
            m, normed, names = self._scan()
            self._map, self._normed, self._names = m, normed, names
            # Los iconos que no se encontraron pueden estar ya instalados
            self._file_cache = {}
        except Exception:
            pass
        finally:
            self._rebuilding = False

    def _scan(self):
        m: Dict[str, str] = {}
        normed: Dict[str, str] = {}
        names: List[tuple] = []            # (nombre normalizado, icono) para parecidos
        # Por ejecutable: varios .desktop pueden compartirlo (accesos a juegos de
        # Steam = "steam steam://…", paneles de Ajustes = "systemsettings kcm_…").
        # Gana el que lo lanza con menos argumentos: la app principal.
        by_exec: Dict[str, tuple] = {}     # clave -> (nº de argumentos, icono)
        for d in self._data_dirs():
            appdir = os.path.join(d, "applications")
            files = []
            # También subcarpetas (Wine guarda ahí los accesos de sus programas)
            for root, _dirs, fns in os.walk(appdir):
                if root.count(os.sep) - appdir.count(os.sep) > 4: continue
                files += [os.path.join(root, f) for f in fns if f.endswith(".desktop")]
            for path in sorted(files):
                fn = os.path.basename(path)
                try:
                    with open(path, encoding="utf-8", errors="replace") as f:
                        txt = f.read()
                except OSError:
                    continue
                entry = txt.split("[Desktop Entry]", 1)[-1].split("\n[", 1)[0]
                kv = {}
                for line in entry.splitlines():
                    k, sep, v = line.partition("=")
                    if sep and k.strip() in ("Icon", "Exec", "StartupWMClass", "Name", "NoDisplay"):
                        kv.setdefault(k.strip(), v.strip())
                icon = kv.get("Icon")
                if not icon: continue
                desktop_id = fn[:-len(".desktop")]
                last = desktop_id.rsplit(".", 1)[-1]
                keys = [desktop_id, kv.get("StartupWMClass", ""), kv.get("Name", "")]
                # "org.videolan.VLC" -> "vlc", pero no "Client" (com.spotify.Client)
                if last.lower() not in ("client", "desktop", "app", "launcher", "studio"):
                    keys.append(last)
                if "_" in desktop_id and "." not in desktop_id:      # snap: firefox_firefox
                    keys.append(desktop_id.split("_", 1)[1])
                for k in keys:
                    k = k.strip().lower()
                    if k: m.setdefault(k, icon)   # el primer directorio (usuario) manda
                    nk = self.norm(k)
                    if len(nk) >= 3: normed.setdefault(nk, icon)
                exec_line = kv.get("Exec", "")
                nargs = len([t for t in exec_line.split()[1:] if not t.startswith("%")])
                for k in self._exec_names(exec_line):
                    k = k.strip().lower()
                    if k and (k not in by_exec or nargs < by_exec[k][0]):
                        by_exec[k] = (nargs, icon)
                if kv.get("NoDisplay", "").lower() != "true":
                    names.append((self.norm(kv.get("Name", "")), icon))
        for k, (_n, icon) in by_exec.items():
            m.setdefault(k, icon)          # el nombre/id del .desktop manda sobre el ejecutable
            nk = self.norm(k)
            if len(nk) >= 3: normed.setdefault(nk, icon)
        return m, normed, names

    def icon_value_for(self, *names: str, fuzzy: bool = False) -> str:
        """Valor Icon= del .desktop que corresponde a alguno de los nombres
        (fuzzy: también parecidos, como último recurso)."""
        if self._map is None:
            self._build(); self._built_at = time.time()
        elif time.time() - self._built_at > 300 and not self._rebuilding:
            # Se relee cada 5 min por si se instalan apps con KORVEX abierto
            # (en segundo plano: no congela la ventana)
            self._rebuilding = True; self._built_at = time.time()
            threading.Thread(target=self._rebuild_in_background, daemon=True,
                             name="DesktopIconIndex").start()
        names = [n for n in names if n]
        names = [self.ALIASES.get(n.lower(), n) for n in names] + names
        for n in names:
            v = self._map.get(n.strip().lower())
            if v: return v
        if not fuzzy: return ""
        # Sin mayúsculas/espacios/guiones: "Battle.net Launcher" ~ "battlenetlauncher"
        for n in names:
            v = self._normed.get(self.norm(n))
            if v: return v
        # Último intento: una sola app del menú cuyo nombre empiece igual
        # ("Minecraft" -> "Minecraft Launcher"); si hay varias, no se adivina
        for n in names:
            nn = self.norm(n)
            if len(nn) < 4: continue
            hits = {icon for name, icon in self._names if name.startswith(nn)}
            if len(hits) == 1: return hits.pop()
        return ""

    def find_icon_file(self, icon: str) -> str:
        """Busca un nombre de icono como archivo: pixmaps, hicolor y cualquier
        tema instalado (para iconos que el tema actual no tiene)."""
        if not icon: return ""
        cache = self._file_cache
        if icon in cache: return cache[icon]
        found = ""
        if os.path.isabs(icon):
            found = icon if os.path.isfile(icon) else ""
        else:
            import glob
            bases = [os.path.join(d, "icons") for d in self._data_dirs()] + \
                    [os.path.expanduser("~/.icons")]
            patterns = [os.path.join(d, "pixmaps", icon + e)
                        for d in self._data_dirs() for e in self.ICON_EXTS]
            patterns += [os.path.join(b, "hicolor", "*", "apps", icon + e)
                         for b in bases for e in self.ICON_EXTS]
            patterns += [os.path.join(b, "*", "*", "apps", icon + e)
                         for b in bases for e in (".svg", ".png")]
            for pat in patterns:
                hits = glob.glob(pat)
                if hits:
                    # el más grande (los nombres de carpeta llevan el tamaño)
                    hits.sort(key=lambda h: [int(x) for x in re.findall(r"/(\d+)x\d+/", h)] or [0],
                              reverse=True)
                    found = hits[0]; break
        cache[icon] = found
        return found
