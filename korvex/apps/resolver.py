"""Averigua qué aplicación hay detrás de cada flujo de audio (Steam,
Proton, Wine, Epic…)."""

import os, re, time
from typing import Dict, List, Optional

from korvex.apps.identity import (
    AppIdentity, GENERIC_STREAM_NAMES, is_generic_binary, pretty_app_name,
    windows_to_unix_path,
)
from korvex.apps.launchers import EpicLibrary


class AppResolver:
    """Averigua qué aplicación hay detrás de cada flujo de audio.
    Para juegos de Steam (nativos o Proton) lee SteamAppId del entorno del
    proceso y saca el nombre oficial y el icono de la biblioteca de Steam."""

    STEAM_ENV_KEYS = (b"SteamAppId", b"STEAM_COMPAT_APP_ID", b"SteamGameId")
    _HASH_ICON = re.compile(r"^[0-9a-f]{40}\.jpg$")

    def __init__(self):
        self._pid_appid: Dict[int, str] = {}
        self._pid_label: Dict[int, str] = {}
        self._pid_epic: Dict[int, Optional[dict]] = {}
        self._pid_exe: Dict[int, tuple] = {}
        self._epic = EpicLibrary()
        self._steam_info: Dict[str, tuple] = {}
        self._steam_roots = self._find_steam_roots()
        self._library_dirs: Optional[List[str]] = None
        self._libraries_at = 0.0
        self._steam_miss_at: Dict[str, float] = {}

    @staticmethod
    def _find_steam_roots() -> List[str]:
        cands = ["~/.local/share/Steam", "~/.steam/steam", "~/.steam/root",
                 "~/.var/app/com.valvesoftware.Steam/data/Steam",
                 "~/.var/app/com.valvesoftware.Steam/.local/share/Steam",
                 "~/snap/steam/common/.local/share/Steam"]
        roots, seen = [], set()
        for c in cands:
            path = os.path.expanduser(c)
            if not os.path.isdir(path): continue
            rp = os.path.realpath(path)
            if rp not in seen:
                seen.add(rp); roots.append(rp)
        return roots

    @staticmethod
    def _read_library_paths(root: str) -> List[str]:
        try:
            with open(os.path.join(root, "steamapps", "libraryfolders.vdf"),
                      encoding="utf-8", errors="replace") as f:
                txt = f.read()
        except OSError:
            return []
        return [m.replace("\\\\", "\\") for m in re.findall(r'"path"\s+"([^"]+)"', txt)]

    def _libraries(self, refresh: bool = False) -> List[str]:
        if refresh or self._library_dirs is None:
            self._libraries_at = time.time()
            libs, seen = [], set()
            for root in self._steam_roots:
                for path in [root] + self._read_library_paths(root):
                    rp = os.path.realpath(path)
                    if rp not in seen and os.path.isdir(os.path.join(rp, "steamapps")):
                        seen.add(rp); libs.append(rp)
            self._library_dirs = libs
        return self._library_dirs

    def _steam_appid_of_pid(self, pid: int) -> str:
        try:
            with open(f"/proc/{pid}/environ", "rb") as f:
                env = f.read().split(b"\0")
        except OSError:
            # Con anticheat no se puede leer: probar con el proceso padre
            penv = self._readable_environ(pid)
            env = [f"{k}={v}".encode() for k, v in penv.items()]
        found = {}
        for item in env:
            k, _, v = item.partition(b"=")
            if k in self.STEAM_ENV_KEYS: found[k] = v.decode(errors="replace")
        for k in self.STEAM_ENV_KEYS:
            v = found.get(k, "")
            if v.isdigit() and v != "0": return v
        return ""

    def steam_info(self, appid: str) -> tuple:
        """(nombre, ruta_icono) del juego; nombre vacío si no está instalado."""
        cached = self._steam_info.get(appid)
        if cached is not None:
            # Lo encontrado se guarda para siempre; "no encontrado" se reintenta al minuto
            if cached[0] or time.time() - self._steam_miss_at.get(appid, 0) < 60:
                return cached
        name = self._manifest_name(appid, self._libraries())
        if not name and time.time() - self._libraries_at > 60:
            # ¿Biblioteca de Steam añadida con la app abierta? Se relee (máx. 1/min)
            name = self._manifest_name(appid, self._libraries(refresh=True))
        info = (name, self._steam_icon(appid) if name else "")
        self._steam_info[appid] = info
        if not name: self._steam_miss_at[appid] = time.time()
        return info

    @staticmethod
    def _manifest_name(appid: str, libraries: List[str]) -> str:
        name = ""
        for lib in libraries:
            mf = os.path.join(lib, "steamapps", f"appmanifest_{appid}.acf")
            try:
                with open(mf, encoding="utf-8", errors="replace") as f: txt = f.read()
            except OSError:
                continue
            m = re.search(r'"name"\s+"([^"]*)"', txt)
            if m and m.group(1).strip():
                name = m.group(1).strip(); break
        return name

    def _steam_icon(self, appid: str) -> str:
        # 1) El que instala Steam al crear accesos directos (buena resolución)
        for base in ("~/.local/share/icons/hicolor", "/usr/share/icons/hicolor"):
            for size in ("256x256", "128x128", "96x96", "64x64", "48x48", "32x32"):
                path = os.path.expanduser(f"{base}/{size}/apps/steam_icon_{appid}.png")
                if os.path.isfile(path): return path
        # 2) El icono de la caché de la biblioteca (32x32, nombre = hash)
        for root in self._steam_roots:
            cache = os.path.join(root, "appcache", "librarycache")
            old_style = os.path.join(cache, f"{appid}_icon.jpg")
            if os.path.isfile(old_style): return old_style
            try:
                for fn in sorted(os.listdir(os.path.join(cache, appid))):
                    if self._HASH_ICON.match(fn):
                        return os.path.join(cache, appid, fn)
            except OSError:
                pass
        return ""

    @staticmethod
    def _pid_matches(pid: int, binary: str) -> bool:
        """El PID lo declara la propia app; si viene de otro espacio de PIDs
        (flatpak, contenedores) podría señalar a otro proceso. Se valida que
        el ejecutable de ese PID sea el mismo binario que dice el flujo."""
        try:
            exe = os.path.basename(os.readlink(f"/proc/{pid}/exe"))
        except PermissionError:
            # Juegos con anticheat (EAC): el proceso no deja leer su ejecutable,
            # pero sí su línea de comandos (y es de nuestro usuario)
            try:
                if os.stat(f"/proc/{pid}").st_uid != os.getuid(): return False
                with open(f"/proc/{pid}/cmdline", "rb") as f:
                    arg0 = f.read().split(b"\0")[0].decode(errors="replace").lower()
            except OSError:
                return False
            b = (binary or "").lower()
            if "wine" in b or "preloader" in b or "proton" in b:
                return arg0.endswith(".exe") or "wine" in arg0
            return not b or re.split(r"[\\/]", arg0)[-1].startswith(b)
        except OSError:
            return False
        exe = exe.removesuffix(" (deleted)").lower()
        b = (binary or "").lower()
        return not b or exe == b or exe.startswith(b) or b.startswith(exe)

    def resolve(self, si) -> AppIdentity:
        p = si.proplist
        binary = (p.get("application.process.binary", "") or
                  p.get("application.name", "") or si.name or "")
        app_name = (p.get("application.name", "") or "").strip()
        # Nota: pipewire.sec.pid NO sirve aquí: en clientes de pipewire-pulse es
        # el PID del propio servidor pipewire-pulse, igual para todas las apps.
        declared = p.get("application.process.id", "")
        pid = int(declared) if declared.isdigit() else None
        if pid is not None:
            if pid not in self._pid_appid:
                self._pid_appid[pid] = (self._steam_appid_of_pid(pid)
                                        if self._pid_matches(pid, binary) else "")
            appid = self._pid_appid[pid]
            if appid:
                sname, icon = self.steam_info(appid)
                if sname:
                    return AppIdentity(f"steam:{appid}", sname, binary, icon, appid)
        if is_generic_binary(binary):
            label = app_name or (p.get("node.name", "") or "").strip() or binary
            if pid is not None:
                # Juegos de la Epic Games Store (launcher oficial, Heroic, Legendary…)
                if pid not in self._pid_epic:
                    self._pid_epic[pid] = (self._epic_game_of_pid(pid)
                                           if self._pid_matches(pid, binary) else None)
                game = self._pid_epic[pid]
                if game:
                    return AppIdentity(f"{game.get('store', 'epic')}:{game['id']}", game["title"],
                                       binary, self._epic.icon_path(game), aliases=(f"app:{label}",))
            generic_label = (label.lower() == binary.lower() or is_generic_binary(label)
                             or label.lower().strip() in GENERIC_STREAM_NAMES
                             or label.lower().replace(" ", "") in
                             ("wine64preloader", "winepreloader", "wine"))
            hints = self._exe_hints(pid, binary) if pid is not None else ()
            if generic_label and pid is not None:
                if pid not in self._pid_label:
                    self._pid_label[pid] = (self._label_from_cmdline(pid, binary)
                                            if self._pid_matches(pid, binary) else "")
                if self._pid_label[pid]:
                    old = label
                    label = self._pid_label[pid]
                    return AppIdentity(f"app:{label}", label, binary, aliases=(f"app:{old}",),
                                       icon_hints=hints)
            if label.lower() == binary.lower():
                label = pretty_app_name(binary)
            return AppIdentity(f"app:{label}", label, binary, icon_hints=hints)
        return AppIdentity(binary, pretty_app_name(binary, si.name), binary)

    _EXE_SUFFIX = re.compile(r"(?i)([-_ ](win(64|32)[-_]shipping|shipping|x64|x86|win64|win32|dx1[12]|vk|launcher|eac|eos))+$")
    _EXE_CLIENT = re.compile(r"(?<=[a-z])Client$")

    @classmethod
    def _label_from_cmdline(cls, pid: int, binary: str) -> str:
        """Nombre legible a partir de la línea de comandos: el .exe en Wine/
        Proton fuera de Steam (Heroic, Lutris, Bottles…), el script en Python
        y el .jar en Java. "" si no hay nada mejor que el binario."""
        try:
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                args = [a.decode(errors="replace") for a in f.read().split(b"\0") if a]
        except OSError:
            return ""
        b = (binary or "").lower()
        cand = ""
        if "wine" in b or "proton" in b or "preloader" in b:
            exes = [a for a in args if a.lower().endswith(".exe")]
            if exes:
                cand = re.split(r"[\\/]", exes[-1])[-1][:-4]
                cand = cls._EXE_SUFFIX.sub("", cand)
                cand = cls._EXE_CLIENT.sub("", cand)    # "FortniteClient" -> "Fortnite"
                # "ReadyOrNot" -> "Ready Or Not", "elden_ring" -> "elden ring"
                cand = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", cand.replace("_", " "))
        elif b.startswith("python"):
            it = iter(args[1:])
            for a in it:
                if a == "-c": break                       # código suelto: sin nombre
                if a == "-m":
                    cand = next(it, "").rsplit(".", 1)[-1]; break
                if a.startswith("-"): continue
                cand = os.path.basename(a).removesuffix(".py"); break
        elif b == "java" and "-jar" in args:
            i = args.index("-jar")
            if i + 1 < len(args): cand = os.path.basename(args[i + 1]).removesuffix(".jar")
        cand = cand.strip()
        if not cand or is_generic_binary(cand) or cand.lower() in ("explorer", "start"):
            return ""
        if not ("wine" in b or "proton" in b or "preloader" in b):
            cand = pretty_app_name(cand)
        return cand

    def prune(self, live_pids: set):
        for pid in list(self._pid_appid):
            if pid not in live_pids: del self._pid_appid[pid]
        for pid in list(self._pid_label):
            if pid not in live_pids: del self._pid_label[pid]
        for pid in list(self._pid_epic):
            if pid not in live_pids: del self._pid_epic[pid]
        for pid in list(self._pid_exe):
            if pid not in live_pids: del self._pid_exe[pid]

    def _exe_hints(self, pid: int, binary: str) -> tuple:
        """Nombre del .exe (Wine) o del script/jar: los accesos de Wine en el
        menú se reconocen por él (StartupWMClass=battle.net.exe)."""
        if pid in self._pid_exe: return self._pid_exe[pid]
        hints: tuple = ()
        if self._pid_matches(pid, binary):
            try:
                with open(f"/proc/{pid}/cmdline", "rb") as f:
                    args = [a.decode(errors="replace") for a in f.read().split(b"\0") if a]
            except OSError:
                args = []
            for a in args[:3]:
                base = re.split(r"[\\/]", a)[-1]
                if base.lower().endswith((".exe", ".jar", ".py", ".sh")):
                    hints = (base, base.rsplit(".", 1)[0]); break
        self._pid_exe[pid] = hints
        return hints

    def _epic_game_of_pid(self, pid: int) -> Optional[dict]:
        """Juego de Epic al que pertenece el proceso (por la ruta de su .exe)."""
        try:
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                args = [a.decode(errors="replace") for a in f.read().split(b"\0") if a]
        except OSError:
            return None
        env = self._readable_environ(pid)
        prefix = env.get("WINEPREFIX") or (os.path.join(env["STEAM_COMPAT_DATA_PATH"], "pfx")
                                           if env.get("STEAM_COMPAT_DATA_PATH") else "")
        paths = []
        for a in args[:4]:
            if a.lower().endswith(".exe") or "\\" in a or a.startswith("/"):
                p = windows_to_unix_path(a, prefix)
                if p: paths.append(p)
        try: paths.append(os.readlink(f"/proc/{pid}/cwd"))
        except OSError: pass
        return self._epic.match(paths, prefix) if paths else None

    @staticmethod
    def _readable_environ(pid: int) -> Dict[str, str]:
        """Entorno del proceso o, si no deja leerlo (anticheat), el del primer
        proceso padre que sí (el lanzador de Proton tiene el mismo WINEPREFIX)."""
        for _ in range(6):
            try:
                with open(f"/proc/{pid}/environ", "rb") as f:
                    return dict(x.decode(errors="replace").partition("=")[::2]
                                for x in f.read().split(b"\0") if b"=" in x)
            except OSError:
                pass
            try:
                with open(f"/proc/{pid}/status", encoding="utf-8", errors="replace") as f:
                    ppid = next((int(l.split()[1]) for l in f if l.startswith("PPid:")), 0)
            except (OSError, ValueError):
                return {}
            try:
                # (el padre puede haber terminado justo ahora)
                if ppid <= 1 or os.stat(f"/proc/{ppid}").st_uid != os.getuid(): return {}
            except OSError:
                return {}
            pid = ppid
        return {}
