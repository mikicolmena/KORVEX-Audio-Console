# Arquitectura de KORVEX Audio Console

Guía rápida para entender el código y ampliarlo sin romper nada.

## Visión general

```
korvexaudioconsole.py        lanzador (mantiene la ruta de siempre)
korvex/
├── app.py                   main(): instancia única, señales, pantalla de carga
├── meta.py                  nombre, VERSIÓN (única fuente) y licencia
├── log.py                   registro en consola y en ~/.local/state/korvex-audio-console/
├── i18n.py                  idioma de la interfaz: tr() y N_()
├── locale/en.py             traducción al inglés
├── prefs.py                 preferencias de la interfaz (ui.json)
├── autostart.py             arranque con el sistema
├── shortcuts.py             atajos globales (KDE, kglobalaccel)
├── media.py                 música: reproducir / pausar, siguiente, anterior (MPRIS)
├── nowplaying.py            «Sonando»: qué reproductor, su portada y la imagen de la tecla
├── actions.py               órdenes de los atajos (mute:, up:, set:, eq:, mic:…, output:next…)
├── ipc.py                   canal de control: protocolo, --action sin Qt, estado para la Stream Deck
├── control_server.py        servidor del canal de control (instancia única + suscriptores)
├── opendeck.py              dónde está el plugin de OpenDeck y cómo se instala
├── backup.py                exportar / importar los ajustes
├── updater.py               actualizaciones desde GitHub Releases
├── audio/                   MOTOR DE AUDIO (hilo propio)
│   ├── worker.py            AudioWorker: arranque, parada, sondeo, reconexión
│   ├── worker_*.py          una parte del motor por archivo (mixins, ver abajo)
│   ├── models.py            AppState / ChannelInfo / ProcessInfo (motor -> interfaz)
│   ├── filters.py           filtros de PipeWire (ruido, ecualizador, compresor, tono, limitador, retardo)
│   ├── eqmath.py            curva de respuesta del ecualizador y paso simple -> profesional
│   ├── spectrum.py          analizador de espectro del Ecualizador (parec + numpy)
│   ├── loopback.py          enlaces con retardo (pw-loopback)
│   ├── peaks.py             vúmetros (parec)
│   ├── tools.py             herramientas disponibles (pactl, parec…)
│   └── util.py              nombres de sinks y utilidades de módulos
├── apps/                    QUÉ APP HAY DETRÁS DE CADA FLUJO
│   ├── resolver.py          AppResolver: Steam, Proton, Wine, Python, Java…
│   ├── launchers.py         bibliotecas de Epic, Heroic, GOG, Lutris
│   ├── identity.py          AppIdentity y utilidades de nombres
│   └── icons.py             iconos a partir de los .desktop instalados
├── ui/                      INTERFAZ (hilo principal)
│   ├── main_window.py       ventana: barra lateral, páginas, bandeja
│   ├── pages/               una página por entrada de la barra lateral
│   ├── dialogs.py           borrar/añadir canal, actualización
│   ├── widgets.py           controles reutilizables (vúmetro, deslizadores…)
│   ├── splash.py            pantalla de carga
│   ├── tray.py              icono de la bandeja con control rápido
│   ├── osd.py               aviso en pantalla al usar un atajo
│   ├── branding.py          logo e icono
│   └── style.py             colores y hoja de estilo
└── resources/               logo.png (512 px) que usa la app
```

Regla de dependencias: `ui` puede importar de `audio` y `apps`; `audio` y
`apps` **nunca** importan de `ui`. `log` y `meta` no importan nada del proyecto.

## Hilos y flujo de datos

Hay dos hilos:

1. **Interfaz** (hilo principal de Qt): ventanas, páginas y diálogos.
2. **Audio**: `AudioWorker` vive en un `QThread`. Todo lo que habla con
   PipeWire/PulseAudio ocurre aquí, para que la interfaz nunca se congele.

```
         señales Qt (en cola)                    cada 250 ms
 interfaz ───────────────────────► AudioWorker ───────────────► AppState
 (p. ej. set_volume(sink, 80))     (hilo de audio)   state_updated   │
     ▲                                                               │
     └────────────── on_state_updated(state) en cada página ◄────────┘
```

- La interfaz **pide** cambios llamando a slots del worker a través de señales
  (`strip.volume_changed.connect(worker.set_volume)`). Al estar el worker en
  otro hilo, Qt los ejecuta en el hilo de audio.
- El worker **informa** con `state_updated(AppState)` cada 250 ms y con
  `peaks_updated(dict)` para los vúmetros. Cada página tiene
  `on_state_updated(state)` y solo repinta lo que cambia.
- La interfaz no guarda estado propio del audio: lo que se ve sale siempre del
  último `AppState`.

## El motor por partes (mixins)

`AudioWorker` es una sola clase, pero su código está repartido por temas.
Cada `worker_*.py` define un mixin y todos comparten estado a través de `self`:

| Archivo | Se ocupa de |
|---|---|
| `worker.py` | arranque/parada, sondeo, reconexión, `_collect_state` |
| `worker_graph.py` | módulos de Pulse, sinks de KORVEX, limpieza de restos |
| `worker_routing.py` | salida principal, segunda salida, retardos, ruta por canal |
| `worker_channels.py` | volumen, mute, orden, tope, EQ, crear/borrar/renombrar canales |
| `worker_apps.py` | volumen y mute por app, asignación de apps a canales (y automática de juegos) |
| `worker_ducking.py` | ducking |
| `worker_mic.py` | KORVEX Mic (EQ, ruido, compresor de voz, tono) y mutear el micro con un atajo |
| `worker_actions.py` | atajos sin canal (micro, limitador, ducking, salida) y `eq:`/`night:` de un canal |
| `worker_meters.py` | qué vúmetros se leen según lo que se ve (y el analizador, modo `eq:<pista>`) |
| `worker_config.py` | carga saneada y guardado atómico de `config.json` |

Los slots públicos (los que llama la interfaz) llevan `@pyqtSlot(...)` y
deben usar `_try_lock()` / `_check_lock()` y liberar en `finally`.

## Configuración

| Archivo | Quién lo escribe | Qué guarda |
|---|---|---|
| `~/.config/korvex-audio-console/config.json` | solo el hilo de audio | canales, asignaciones, salidas, micro, ducking |
| `~/.config/korvex-audio-console/ui.json` | solo la interfaz | bandeja, atajos, actualizaciones |
| `~/.local/state/korvex-audio-console/korvex.log` | ambos (con cerrojo) | registro rotativo (1 MB) |

Cada archivo tiene un único dueño, para que nunca escriban dos hilos el mismo.

**Ecualizador**: cada canal (y `mic`) guarda `eq` (3 ganancias: graves, medios,
agudos), `eq_pro` (10 ganancias: 31 Hz … 16 kHz) y `eq_mode` (`"simple"` o
`"pro"`). Suena solo el modo elegido (`filters.active_eq`); el otro se conserva.
Si todo está a 0 no se crea filtro. Cambiar de modo cambia el número de bandas
del filtro y obliga a reiniciarlo (un corte de un instante); mover una banda va
en directo con `pw-cli`.

**Grafo del filtro** (`FilterProcess`): en orden, reducción de ruido, EQ,
compresor, tono, limitador y retardo; solo lo que esté activado. Con dos canales
el grafo se escribe a mano (`_l` / `_r`) porque el compresor (`sc4`) y el
limitador (`fastLookaheadLimiter`) son estéreo y van enlazados: un pico en un
lado baja los dos y la imagen no se desplaza. El micro es mono (`sc4m`).

- *Modo noche* (`night` en cada canal): compresor + limitador después del EQ.
  Con el EQ plano también crea el filtro.
- *Compresor de voz* (`comp` en `mic`).
- *Limitador de salida* (`limiter`, global): el enlace Master -> dispositivo pasa
  a ser un filtro (`out:main` / `out:second`) que lleva también el retardo.
- *Comparar* (`_eq_bypass`, no se guarda): el EQ se pone a 0 en directo con
  `pw-cli`; lo guardado no cambia.

Todo lo opcional viene desactivado; necesita `swh-plugins` (`dynamics_available()`).

**Analizador**: con el Ecualizador a la vista y el analizador activado
(`ui.json` → `eq_analyzer`), la ventana pide el modo de vúmetros `eq:<canal|mic>`.
El worker arranca un `SpectrumReader` (parec en float + FFT de 8192 puntos con
numpy, 96 zonas logarítmicas) y manda `spectrum_updated` con cada vúmetro. Lo que
entra es el monitor del canal (antes del EQ); la línea «con EQ» la calcula la
página sumando la curva (`eqmath.response_db`).

**Si un filtro se cae** (no debería; son contramedidas): cada caída en los
primeros 30 s cuenta (`_note_fx_death`). Se relanza hasta 3 veces y entonces:

- *Canal*: vuelve al `module-loopback` normal, sin EQ ni modo noche
  (`_fx_give_up`). Mejor sin ecualizar que en silencio. También pasa si el
  proceso ni siquiera arranca. Se vuelve a probar al tocar su EQ o al reconectar
  con PipeWire.
- *Limitador de salida*: la salida vuelve al enlace normal (`_limiter_give_up`).
  Se vuelve a probar al activarlo de nuevo.
- *Micro*: primero se quitan los plugins LADSPA (ruido, compresor y tono,
  `_mic_safe`) y, si aun así se cae, se reintenta una vez por minuto.

El usuario recibe un aviso (`AudioWorker.notice`) una sola vez, en la ventana o
en la bandeja, y la página Ecualizador o Micrófono lo indica mientras dure.

## Normas del proyecto

- **Todo lo opcional viene desactivado de fábrica**: atajos, bandeja, ducking,
  reducción de ruido, asignación automática… El usuario lo activa en Ajustes.
- **Nunca dejar el audio del sistema roto**: al cerrar se devuelven las apps a
  su salida y se quitan los módulos y procesos `korvex_*`, y al arrancar se
  limpian los restos de un cierre brusco.
- **Textos visibles siempre con `tr()`** (ver «Idiomas» abajo). El registro no se traduce.
- Lo que se crea en PipeWire lleva el prefijo `korvex_`, para reconocerlo.

## Añadir cosas

**Una página nueva**: crea `korvex/ui/pages/mipagina.py` con una clase
`QWidget` que tenga `on_state_updated(state)`, añádela en
`MainWindow.__init__` (barra lateral + `self.stack`) y conecta
`worker.state_updated` a su `on_state_updated`.

**Una función nueva del motor**: si encaja en un mixin existente, ahí; si no,
crea `korvex/audio/worker_mifuncion.py` con `class MiFuncionMixin:` y
añádelo a las bases de `AudioWorker`. Si la interfaz necesita verla, añade el
campo a `AppState` (`audio/models.py`) y rellénalo en `_collect_state`.

**Una orden nueva para los atajos**: añádela en `korvex/actions.py`
(`parse_action` y `HELP_LINES`, que es la ayuda que se ve en Ajustes) y
atiéndela en `MainWindow.handle_action`. La misma orden sirve para los atajos
de KDE, `--action` y el menú de la bandeja.

**Un ajuste nuevo**: si es del audio, en `config.json` (con lectura saneada en
un `_xxx_cfg()` como `_mic_cfg`); si es solo de la interfaz, en
`UI_DEFAULTS` de `prefs.py`. Valor por defecto: desactivado.

## Idiomas

Los textos se escriben en español dentro de `tr("…")`; con la app en inglés,
`tr` los busca en `korvex/locale/en.py`. Con variables, marcadores con nombre:
`tr("{name}: silenciado", name=canal)`. Las constantes que se crean al importar
(listas de estilos, rutas…) se marcan con `N_("…")` y se traducen al usarlas:
`tr(texto)`. El idioma se elige al arrancar (`app.main`), así que cambiarlo
requiere reiniciar.

`tests/test_i18n.py` falla si un texto no tiene traducción, si sobra alguna, si
no coinciden los marcadores o las etiquetas HTML, y construye toda la interfaz
en inglés buscando textos en español. Para ver la lista de textos:
`python3 tests/i18n_keys.py`. Para añadir otro idioma: un `locale/xx.py`
con el mismo formato y una entrada en `i18n.LANGUAGES`.

## Pruebas y publicación

```bash
python3 -m pyflakes korvex korvexaudioconsole.py tests
QT_QPA_PLATFORM=offscreen python3 -m pytest
./build_deb.sh
```

Las pruebas no tocan el audio real (`tests/conftest.py` aísla `HOME` y usa Qt
sin pantalla). GitHub Actions (`.github/workflows/ci.yml`) las pasa en cada
push y construye el `.deb`.

Para publicar una versión: sube `APP_VERSION` en `korvex/meta.py` y la insignia
del README, añade la entrada en `CHANGELOG.md`, construye el `.deb` y crea la
release `vX.Y.Z` en GitHub con el `.deb` adjunto (el actualizador de la app
comprueba el nombre, la versión y la suma SHA-256).

## Canal de control y Stream Deck

`korvex/ipc.py` define un protocolo de líneas sobre el socket de la instancia
única (`$XDG_RUNTIME_DIR/korvex-audio-console.sock`): `action <orden>`,
`state`, `subscribe` y `ping`. Conectar y cerrar sin mandar nada sigue
siendo «mostrar la ventana», así que las versiones anteriores de
`--action` siguen funcionando.

- `--action` se entrega desde el lanzador **antes de importar Qt**
  (`ipc.fast_action`): unos milisegundos en lugar de ~0,3 s.
- `ControlServer` (hilo de la interfaz) recibe cada `state_updated`. Si no
  hay nadie suscrito solo guarda la referencia; si lo hay, resume el estado
  (`ipc.deck_state`: canales, micro, ducking, limitador, salida; sin
  vúmetros) y lo manda **solo si cambió**, como mucho 4 veces por segundo.
- Límites: 32 conexiones, líneas de 4 KB, 1 MB pendiente de escribir por
  cliente (el que no lee se cierra) y 100 órdenes/s por conexión (ráfagas
  de 200; lo que sobra se descarta). Y entre todas, 300/s (ráfagas de
  1000): abrir una conexión por ráfaga ya no se salta el límite.
- `MainWindow` no deja más de `MAX_INFLIGHT` (48) órdenes en la cola del
  motor: cada una va seguida de `ack_action`, que avisa (`action_done`)
  cuando el motor llega a ella. Con la cola llena, lo que no es volumen se
  descarta y el volumen espera en su lote. Al cerrar, `stop_pending` hace
  que el motor se salte lo que quede y `stop()` llegue enseguida.
- Lo que llega de fuera y se registra (órdenes no válidas…) va por
  `log_limited`: unas 30 líneas por minuto, para que un script desbocado no
  se coma el registro.
- `MainWindow.handle_action` junta las órdenes de volumen que llegan
  seguidas (`actions.VolumeBatch`, cada 30 ms): el motor recibe una por
  canal aunque lleguen cientos (teclas que se repiten, macros, ruedas).
- Protocolo 2 (1.11.3): `mic:set`, `second:*` y `output:<salida>`, y en el
  estado `outputs`, `output_id`, `second` y el ecualizador del micro. El
  plugin mira `v` del estado y con un KORVEX antiguo usa lo que había.
- Protocolo 3 (1.11.6): `media:playpause`, `media:next` y `media:previous`, y
  en el estado `media` (`playing`, `players`). `korvex/media.py` habla MPRIS
  por QtDBus en su propio hilo (llamadas de 300 ms como mucho; un
  reproductor que no contesta se aparta 30 s), arranca con la primera
  orden o el primer suscriptor (`ControlServer.subscribed`) y se entera de
  los cambios por las señales `PropertiesChanged` y `NameOwnerChanged`, sin
  sondeos. A qué reproductor va cada orden lo decide `media.plan` (pausar
  = todo lo que suena; lo demás, al último que empezó). Se prueba con
  reproductores falsos bajo `dbus-run-session` (`tests/test_media.py`).
- **Vúmetros de las ruedas** (1.11.6): el plugin manda `meters <sink>,<sink>…`
  con los canales de sus ruedas; `ControlServer` junta los de todos los
  clientes (`meters_wanted`) y el motor (`set_deck_meters`) mantiene esos
  lectores aunque la ventana esté oculta (`_meter_wanted`). Cada 2 ticks
  (~15/s) emite `deck_peaks` con `worker_meters.deck_level` (curva cúbica,
  como el volumen de PulseAudio, en pasos de 2 %) solo si cambió, y el
  servidor manda a cada cliente sus niveles (`peaks {…}`), saltándose al que
  no lee. El plugin usa un diseño propio (`layouts/vu.json`, cargado con
  `setFeedbackLayout`) y repinta solo la barra `vu`.
- **«Sonando»** (protocolo 4): el plugin manda `nowplaying on` mientras haya
  alguna tecla «Sonando»; `ControlServer` lo junta (`nowplaying_wanted`) y
  `MediaControl.set_nowplaying` hace que el hilo de la música lea también
  los metadatos del reproductor que se enseña (`nowplaying.pick`: el que
  suena, mejor si tiene portada) y su portada (`data:` y `file://` al
  momento, `http(s)://` con `QNetworkAccessManager`, 10 MB como mucho). La
  imagen de la tecla (144 px, sonando y en pausa) se dibuja en el hilo de la
  interfaz (`nowplaying.key_images`, que usa el tema de iconos para el de la
  aplicación) y sale como `nowplaying {…}` solo al cambiar de canción; pausar
  va en `media.playing` y el plugin elige la imagen.
- **OpenDeck en Flatpak** (1.11.4) no ve `XDG_RUNTIME_DIR`, pero comparte la
  red del equipo (`--share=network`) y con ella los sockets Unix
  abstractos. `ControlServer` abre también `@korvex-audio-console.<uid>`
  y a cada conexión le mira `SO_PEERCRED`: solo pasa tu uid y, si el
  proceso va en un Flatpak (`/proc/<pid>/root/.flatpak-info`), solo
  `me.amankhanna.opendeck` (`ipc.peer_allowed`). El plugin prueba primero
  el socket de siempre y, si no lo ve, el abstracto, comprobando que el
  servidor es de su uid (otro usuario podría ocupar el nombre). Si el
  nombre está ocupado, KORVEX sigue igual sin él. Probado en un sandbox
  real con el runtime de OpenDeck (`tests/test_streamdeck_flatpak.py`).

`opendeck/com.korvex.audioconsole.sdPlugin/` es el plugin de OpenDeck, en
Python sin dependencias: habla WebSocket con OpenDeck y se suscribe a
KORVEX. Lo que se toca se guarda encima del estado de KORVEX (`local`) y
se pinta al momento; se deja de mantener cuando KORVEX dice lo mismo (o a
los 2 s), así que un estado atrasado no lo hace saltar hacia atrás. Los
giros se juntan por canal (una orden cada 40 ms como mucho, con el volumen
exacto: `set:Canal:62`). Solo repinta una tecla o rueda si cambia lo que
muestra, y como mucho ~30 veces/s. Las teclas llevan una barra de volumen
dibujada por el propio plugin (PNG sin dependencias, guardado por si se
repite). Al arrancar, KORVEX actualiza el plugin si ya estaba instalado
(`opendeck.auto_update`). `build_deb.sh` también genera
`com.korvex.audioconsole.sdPlugin.zip` para la release (tienda de OpenDeck). `opendeck/make_icons.py` genera sus iconos. La versión de su
`manifest.json` debe ser la de `korvex/meta.py` (lo comprueba una prueba).
