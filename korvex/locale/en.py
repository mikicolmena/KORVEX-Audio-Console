"""English translation of the interface.

Key = the Spanish text exactly as it appears in the code inside tr("…") or
N_("…"); value = its English translation. Keep the {placeholders} and the HTML
tags. tests/test_i18n.py fails if any text is missing here (or left over)."""

EN = {
    # ---- Shortcut commands (Settings → Keyboard shortcuts) ----
    "Canal": "Channel",
    "mostrar u ocultar la ventana": "show or hide the window",
    "mutear / desmutear un canal": "mute / unmute a channel",
    "mutear / desmutear todos": "mute / unmute all",
    "subir / bajar un {step} %": "raise / lower by {step} %",
    "volumen exacto": "exact volume",
    "mutear / desmutear el micrófono": "mute / unmute the microphone",

    # ---- Startup ----
    "KORVEX Audio Console no está abierto.": "KORVEX Audio Console is not running.",
    "KORVEX Audio Console ya se está ejecutando (probablemente una versión anterior).\n\n"
    "Ciérrala antes de abrir esta para no perder el enrutado de tus apps.":
        "KORVEX Audio Console is already running (probably an older version).\n\n"
        "Close it before opening this one so you don't lose your apps' routing.",
    "No se pudo conectar con el servidor de audio (PipeWire/PulseAudio):":
        "Could not connect to the audio server (PipeWire/PulseAudio):",
    "Error": "Error",

    # ---- Audio engine messages ----
    "Sistema no listo": "The audio system is not ready",
    "Sistema ocupado": "The audio system is busy",
    "Sin conexión": "No connection to the audio server",
    "No se pudo preparar el audio: {error}": "Could not set up audio: {error}",
    "Nombre vacío": "The name is empty",
    "Canal creado": "Channel created",
    "Canal borrado": "Channel deleted",
    "Renombrado": "Renamed",
    "No se pudo recrear el canal con el nuevo nombre":
        "Could not recreate the channel with the new name",
    "Ya existe un canal con ese nombre": "A channel with that name already exists",
    "No se pudo crear el canal": "Could not create the channel",
    "No se pudo conectar el canal a la mezcla": "Could not connect the channel to the mix",
    "Canal no encontrado": "Channel not found",
    "No se puede borrar System": "System can't be deleted",
    "No se puede renombrar System": "System can't be renamed",
    "Sin cambios": "No changes",
    "Salida actualizada": "Output updated",
    "No se puede usar un canal virtual como salida": "A virtual channel can't be used as an output",
    "No se puede enrutar a canal virtual": "Can't route to a virtual channel",
    "Ese dispositivo no existe": "That device doesn't exist",

    # ---- Backup ----
    "Copia del {date} (KORVEX {version}).\nCanales: {channels}.\nApps con canal asignado: {apps}.":
        "Backup from {date} (KORVEX {version}).\nChannels: {channels}.\n"
        "Apps with an assigned channel: {apps}.",
    "El archivo no es una copia de seguridad de KORVEX.": "The file is not a KORVEX backup.",
    "La copia es de una versión más nueva de KORVEX. Actualiza primero.":
        "The backup is from a newer version of KORVEX. Update first.",
    "La copia está incompleta o dañada.": "The backup is incomplete or damaged.",
    "La copia está dañada (lista de canales).": "The backup is damaged (channel list).",
    "El archivo es demasiado grande para ser una copia de KORVEX.":
        "The file is too large to be a KORVEX backup.",
    "No se pudo leer el archivo: {error}": "Could not read the file: {error}",
    "ninguno": "none",
    "El archivo no es una copia de KORVEX (no es JSON válido).":
        "The file is not a KORVEX backup (it isn't valid JSON).",

    # ---- Dialogs ----
    "Graves": "Bass",
    "Medios": "Mids",
    "Agudos": "Treble",
    "Ecualizador": "Equalizer",
    "Restablecer (todo a 0)": "Reset (all to 0)",
    "Confirmar borrado": "Confirm deletion",
    "<b>¿Borrar el canal «{name}»?</b>": "<b>Delete the channel “{name}”?</b>",
    "Todas las aplicaciones asignadas a este canal se moverán a <b>System</b>. "
    "Esta acción no se puede deshacer.":
        "All the applications assigned to this channel will be moved to <b>System</b>. "
        "This can't be undone.",
    "Escribe «<b>{name}</b>» para confirmar:": "Type “<b>{name}</b>” to confirm:",
    "Borrar": "Delete",
    "Nuevo Canal": "New Channel",
    "Nombre del nuevo canal:": "Name of the new channel:",
    "Ej: Spotify, Discord, Navegador...": "E.g. Spotify, Discord, Browser...",
    "Actualización disponible": "Update available",
    "Tienes la {version}. Tus canales, asignaciones y ajustes se mantienen.":
        "You have {version}. Your channels, assignments and settings are kept.",
    "Más tarde": "Later",
    "Sin notas.": "No release notes.",
    "Actualizar ahora": "Update now",
    "Abrir descarga": "Open download",
    "Instalada. KORVEX se reinicia…": "Installed. KORVEX is restarting…",

    # ---- Main window ----
    "🎚️  Mezclador": "🎚️  Mixer",
    "🎛️  Aplicaciones": "🎛️  Applications",
    "🎙️  Micrófono": "🎙️  Microphone",
    "🎧  Salida Maestra": "🎧  Master Output",
    "⚙️  Ajustes": "⚙️  Settings",
    "Mostrar u ocultar KORVEX": "Show or hide KORVEX",
    "Mutear / desmutear todos los canales": "Mute / unmute all channels",
    "Micrófono: mutear / desmutear": "Microphone: mute / unmute",
    "{name}: mutear / desmutear": "{name}: mute / unmute",
    "{name}: subir volumen": "{name}: volume up",
    "{name}: bajar volumen": "{name}: volume down",
    "Error de audio": "Audio error",
    "⬆  Actualizar a {version}": "⬆  Update to {version}",
    "Cierra y vuelve a abrir KORVEX Audio Console.": "Close and reopen KORVEX Audio Console.",
    "Sigue funcionando en la bandeja del sistema. Para cerrarlo del todo: clic derecho → Salir.":
        "Still running in the system tray. To quit completely: right-click → Quit.",

    # ---- On-screen display and tray ----
    "{name}: silenciado": "{name}: muted",
    "Micrófono silenciado": "Microphone muted",
    "Micrófono activo": "Microphone on",
    "Todo silenciado": "Everything muted",
    "Sonido activado": "Sound on",
    "Mostrar KORVEX Audio Console": "Show KORVEX Audio Console",
    "KORVEX Mic si está activado; si no, el micrófono del sistema":
        "KORVEX Mic if enabled; otherwise, the system microphone",
    "Salir": "Quit",
    "Canales": "Channels",
    "Marcado: suena. Sin marcar: silenciado": "Checked: playing. Unchecked: muted",
    "Activar todo el sonido": "Unmute everything",
    "Silenciar todo": "Mute everything",
    "silenciado": "muted",

    # ---- Applications page ----
    "— Fuera del mezclador —": "— Outside the mixer —",
    "Aún no hay ninguna app con audio.\nReproduce algo y aparecerá aquí.":
        "No app is playing audio yet.\nPlay something and it will show up here.",
    "Silenciar solo esta app": "Mute only this app",
    "Aplicaciones": "Applications",
    "Volumen y canal de cada app": "Volume and channel of each app",
    "APLICACIÓN": "APPLICATION",
    "VOLUMEN": "VOLUME",
    "CANAL DE AUDIO": "AUDIO CHANNEL",
    "Proceso: {binary}": "Process: {binary}",
    "{n} flujos de audio agrupados": "{n} audio streams grouped",
    " (en canales distintos)": " (in different channels)",

    # ---- Mixer page ----
    "Ecualizador del canal": "Channel equalizer",
    "Renombrar": "Rename",
    "Nuevo nombre:": "New name:",
    "Mezclador de Canales": "Channel Mixer",
    "+ Añadir Canal": "+ Add Channel",
    "Arrastra para cambiarlo de sitio (o Alt+← / Alt+→)": "Drag to move it (or Alt+← / Alt+→)",
    "Alt+← / Alt+→: cambiar el canal de sitio": "Alt+← / Alt+→: move the channel",
    " (activo: {bands})": " (active: {bands})",
    "graves": "bass",
    "medios": "mids",
    "agudos": "treble",

    # ---- Microphone page ----
    "Plano": "Flat",
    "Voz de radio": "Radio voice",
    "Más clara": "Clearer",
    "Más grave": "Deeper",
    "Micrófono": "Microphone",
    "Tu micro con ecualizador y cambio de voz. En Discord, OBS o cualquier app elige "
    "«KORVEX Mic» como micrófono.":
        "Your mic with an equalizer and voice changer. In Discord, OBS or any app, choose "
        "“KORVEX Mic” as the microphone.",
    "KORVEX Mic": "KORVEX Mic",
    "Activar KORVEX Mic": "Enable KORVEX Mic",
    "Volumen": "Volume",
    "Reducción de ruido": "Noise reduction",
    "Silencia el micro mientras no hablas (teclado, ventilador, ruido de la calle) y quita "
    "los zumbidos graves. Si te corta el principio de las frases, baja la intensidad; si aún "
    "se cuela ruido, súbela.":
        "Silences the mic while you're not talking (keyboard, fan, street noise) and removes "
        "low hum. If it cuts the start of your sentences, lower the intensity; if noise "
        "still gets through, raise it.",
    "Reducir el ruido de fondo": "Reduce background noise",
    "Intensidad": "Intensity",
    "Para reducir el ruido hace falta el paquete swh-plugins, que se instala junto con "
    "KORVEX. Si no lo tienes: sudo apt install swh-plugins":
        "Noise reduction needs the swh-plugins package, which is installed together with "
        "KORVEX. If you don't have it: sudo apt install swh-plugins",
    "Ecualizador y compresor de voz": "Voice equalizer and compressor",
    "Estilo": "Style",
    "Personalizado": "Custom",
    "Cambio de voz": "Voice changer",
    "Sube o baja el tono de tu voz (en semitonos). En 0 no se aplica nada.":
        "Raise or lower the pitch of your voice (in semitones). At 0 nothing is applied.",
    "Tono": "Pitch",
    "Para cambiar el tono instala el paquete rubberband-ladspa "
    "(sudo apt install rubberband-ladspa).":
        "To change the pitch, install the rubberband-ladspa package "
        "(sudo apt install rubberband-ladspa).",
    "Oírme": "Hear myself",
    "Oírme por la salida principal": "Hear myself through the main output",
    "Para comprobar cómo suenas. Con altavoces puede acoplarse (pitido): mejor con "
    "auriculares.":
        "To check how you sound. With speakers it may cause feedback (whistling): "
        "headphones are better.",
    "Necesita PipeWire (con pw-cli) para procesar el micro.":
        "Processing the mic needs PipeWire (with pw-cli).",
    "⚠️  No hay ningún micrófono conectado.": "⚠️  No microphone is connected.",
    "{name} (no conectado)": "{name} (not connected)",
    "Preparando KORVEX Mic…": "Setting up KORVEX Mic…",
    "✓  «KORVEX Mic» está listo: elígelo como micrófono en tus apps.":
        "✓  “KORVEX Mic” is ready: choose it as the microphone in your apps.",

    # ---- Master Output page ----
    "Las dos salidas": "Both outputs",
    "Solo la principal": "Main output only",
    "Solo la segunda": "Second output only",
    "Salida Maestra (Hardware)": "Master Output (Hardware)",
    "Selecciona el dispositivo físico. Solo hay que configurarlo una vez.":
        "Select the physical device. You only need to set it once.",
    "Retardo": "Delay",
    "Segunda salida": "Second output",
    "Saca el sonido por dos dispositivos a la vez (p. ej. dos auriculares, o auriculares "
    "y altavoces). Abajo eliges qué canales van a cada uno.":
        "Plays sound through two devices at once (e.g. two headphones, or headphones and "
        "speakers). Below you choose which channels go to each one.",
    "Activar la segunda salida": "Enable the second output",
    "Si una salida suena por detrás de la otra (los Bluetooth suelen ir unos 200 ms tarde), "
    "dale retardo a la que va adelantada hasta que suenen a la vez.":
        "If one output lags behind the other (Bluetooth is usually about 200 ms late), add "
        "delay to the one that's ahead until both play in sync.",
    "Salida por canal": "Output per channel",
    "Por ejemplo: la música solo por los altavoces y el juego y Discord por los auriculares. "
    "«KORVEX Master Mix» (lo que captura OBS) lleva lo que va a la salida principal.":
        "For example: music only on the speakers, and the game and Discord on the headphones. "
        "“KORVEX Master Mix” (what OBS captures) carries what goes to the main output.",
    "ℹ️  Asigna cada app a un canal desde la pestaña Aplicaciones.":
        "ℹ️  Assign each app to a channel from the Applications tab.",
    "⚠️  Tu salida guardada ({name}) no está conectada. Mientras tanto suena por "
    "«{current}»; volverá sola al conectarla. Si prefieres quedarte con esta, elígela en la "
    "lista.":
        "⚠️  Your saved output ({name}) is not connected. Meanwhile, sound plays through "
        "“{current}”; it will switch back by itself when you connect it. If you'd rather keep "
        "this one, choose it in the list.",
    "Elige el dispositivo de la segunda salida.": "Choose the device for the second output.",
    "⚠️  No hay ningún dispositivo de salida conectado.": "⚠️  No output device is connected.",
    "{name} (no conectada)": "{name} (not connected)",
    "⚠️  La segunda salida no está conectada (o es la misma que la principal). Sonará en "
    "cuanto lo esté.":
        "⚠️  The second output is not connected (or it's the same as the main one). It will "
        "play as soon as it is.",
    "⚠️  La segunda salida no está conectada. Sonará en cuanto lo esté.":
        "⚠️  The second output is not connected. It will play as soon as it is.",

    # ---- Settings page ----
    "Ajustes": "Settings",
    "Iniciar con el sistema": "Start with the system",
    "Si se activa, KORVEX Audio Console se lanzará al iniciar sesión (crea un .desktop en "
    "~/.config/autostart).":
        "If enabled, KORVEX Audio Console will start when you log in (it creates a .desktop "
        "file in ~/.config/autostart).",
    "Activar autostart": "Enable autostart",
    "Volumen máximo de seguridad": "Safety volume limit",
    "Ningún canal podrá pasar de este volumen, ni desde KORVEX ni desde el control de "
    "volumen del sistema. Evita sustos con los altavoces.":
        "No channel can go above this volume, neither from KORVEX nor from the system "
        "volume control. Avoids nasty surprises with the speakers.",
    "Limitar el volumen de los canales": "Limit the channels' volume",
    "Ducking (bajar el resto cuando hablan)": "Ducking (lower the rest when someone talks)",
    "Mientras suena un canal (p. ej. Discord), baja los que elijas (p. ej. Música y Juego) "
    "y los vuelve a subir poco a poco cuando deja de sonar.":
        "While one channel is playing (e.g. Discord), it lowers the ones you choose (e.g. "
        "Music and Game) and raises them back gradually when it stops.",
    "Activar ducking": "Enable ducking",
    "Cuando suene": "When this plays",
    "bajar estos canales:": "lower these channels:",
    "hasta el": "down to",
    "Idioma de la interfaz. «Automático» usa el del sistema: español si tu sistema está en "
    "español y, si no, inglés.":
        "Interface language. “Automatic” follows the system: Spanish if your system is in "
        "Spanish, English otherwise.",
    "Idioma": "Language",
    "El idioma cambiará al reiniciar KORVEX. ¿Reiniciar ahora?":
        "The language will change when KORVEX restarts. Restart now?",
    "Automático (idioma del sistema)": "Automatic (system language)",
    "Mutear un canal o el micrófono, subir o bajar el volumen, mutear todo o mostrar la "
    "ventana desde cualquier sitio, también dentro de un juego. Las acciones aparecen en "
    "<b>Preferencias del sistema → Atajos → KORVEX Audio Console</b> sin ninguna tecla: tú "
    "eliges cuáles usar y KDE te avisa si chocan con otro atajo.":
        "Mute a channel or the microphone, raise or lower the volume, mute everything or "
        "show the window from anywhere, even inside a game. The actions appear in "
        "<b>System Settings → Shortcuts → KORVEX Audio Console</b> with no keys assigned: "
        "you choose which ones to use and KDE warns you if they clash with another shortcut.",
    "Tu escritorio no tiene el servicio de atajos de KDE, pero puedes crear atajos "
    "personalizados que ejecuten las órdenes de abajo.":
        "Your desktop doesn't have KDE's shortcut service, but you can create custom "
        "shortcuts that run the commands below.",
    "<br><br>Para un Stream Deck, macros o atajos de otros escritorios: "
    "<code>korvex-audio-console --action ORDEN</code>":
        "<br><br>For a Stream Deck, macros or other desktops' shortcuts: "
        "<code>korvex-audio-console --action COMMAND</code>",
    "Atajos de teclado": "Keyboard shortcuts",
    "Activar atajos globales": "Enable global shortcuts",
    "Elegir teclas…": "Choose keys…",
    "Mostrar un aviso en pantalla al usar un atajo (p. ej. «Gaming 45 %»)":
        "Show an on-screen notice when using a shortcut (e.g. “Gaming 45 %”)",
    "Abre Preferencias del sistema → Atajos → KORVEX Audio Console.":
        "Open System Settings → Shortcuts → KORVEX Audio Console.",
    "Juegos nuevos a su canal": "New games to their channel",
    "Cuando abras un juego de Steam, Epic, GOG, Heroic o Lutris que KORVEX aún no conoce, va "
    "directamente al canal que elijas. Luego puedes cambiarlo en Aplicaciones como cualquier "
    "otra app.":
        "When you open a Steam, Epic, GOG, Heroic or Lutris game that KORVEX doesn't know yet, "
        "it goes straight to the channel you choose. You can change it later in Applications "
        "like any other app.",
    "Enviar los juegos nuevos a": "Send new games to",
    "Copia de seguridad": "Backup",
    "Guarda en un archivo tus canales, asignaciones de apps, salidas, micrófono y "
    "preferencias, para recuperarlos o llevarlos a otro equipo.":
        "Saves your channels, app assignments, outputs, microphone and preferences to a "
        "file, to restore them or take them to another computer.",
    "Exportar ajustes…": "Export settings…",
    "Importar ajustes…": "Import settings…",
    "Exportar ajustes": "Export settings",
    "Importar ajustes": "Import settings",
    "korvex-ajustes-{date}.json": "korvex-settings-{date}.json",
    "Copia de KORVEX (*.json)": "KORVEX backup (*.json)",
    "Ajustes guardados en:\n{path}": "Settings saved to:\n{path}",
    "No se pudo guardar:\n{error}": "Could not save:\n{error}",
    "Tus ajustes actuales se sustituirán (se guarda una copia por si acaso) y KORVEX se "
    "reiniciará. ¿Continuar?":
        "Your current settings will be replaced (a copy is kept just in case) and KORVEX "
        "will restart. Continue?",
    "Actualizaciones": "Updates",
    "KORVEX mira en GitHub si hay una versión nueva y te avisa; puedes instalarla con un "
    "clic (te pedirá tu contraseña).":
        "KORVEX checks GitHub for a new version and lets you know; you can install it with "
        "one click (it will ask for your password).",
    "Buscar actualizaciones automáticamente (al iniciar y cada 6 horas)":
        "Check for updates automatically (at startup and every 6 hours)",
    "Buscar ahora": "Check now",
    "Buscando…": "Checking…",
    "No se pudo comprobar: {error}": "Could not check: {error}",
    "Hay una versión nueva: {version}": "A new version is available: {version}",
    "Tienes la última versión ({version}).": "You have the latest version ({version}).",
    "Segundo plano": "Background",
    "El mezclador solo funciona mientras KORVEX está abierto. Con la bandeja del sistema "
    "puedes quitar la ventana de en medio sin cortar el enrutado de tus apps.":
        "The mixer only works while KORVEX is open. With the system tray you can get the "
        "window out of the way without cutting your apps' routing.",
    "Tu escritorio no ofrece bandeja del sistema, así que estas opciones no están "
    "disponibles.":
        "Your desktop doesn't provide a system tray, so these options aren't available.",
    "Mostrar el icono en la bandeja (mutear canales y el micrófono desde su menú)":
        "Show the tray icon (mute channels and the microphone from its menu)",
    "Al cerrar la ventana, seguir funcionando en la bandeja":
        "When closing the window, keep running in the tray",
    "Iniciar minimizado en la bandeja (al arrancar con el sistema)":
        "Start minimized to the tray (when starting with the system)",
    "Versión {version} · Parte del ecosistema KORVEX": "Version {version} · Part of the KORVEX ecosystem",
    "Software libre bajo licencia MIT. Se ofrece «tal cual», sin garantía de ningún tipo.":
        "Free software under the MIT license. Provided “as is”, without warranty of any kind.",
    "Ver licencia": "View license",
    "Código fuente": "Source code",
    "Licencia": "License",
    "No se pudo activar el autostart.": "Could not enable autostart.",
    "No se pudo desactivar el autostart.": "Could not disable autostart.",

    # ---- Updater ----
    "Descargando…": "Downloading…",
    "Descargando… {pct} %": "Downloading… {pct} %",
    "Instalando… (introduce tu contraseña)": "Installing… (enter your password)",
    "Esta versión no tiene paquete .deb": "This version has no .deb package",
    "Nombre de paquete no válido": "Invalid package name",
    "No se pudo descargar: {error}": "Could not download: {error}",
    "La versión publicada no trae su suma SHA-256: no se puede comprobar. No se instala.":
        "The published version has no SHA-256 checksum, so it can't be verified. Not installing.",
    "El archivo descargado no coincide con el publicado (suma SHA-256). No se instala.":
        "The downloaded file doesn't match the published one (SHA-256 checksum). "
        "It won't be installed.",
    "No se pudo guardar: {error}": "Could not save: {error}",
    "El paquete descargado no es válido.": "The downloaded package is not valid.",
    "Falta pkexec (polkit) para pedir permisos.": "pkexec (polkit) is missing to ask for permission.",
    "Actualización instalada": "Update installed",
    "Instalación cancelada (no se dio permiso).": "Installation cancelled (permission not granted).",
    "respuesta no válida: {error}": "invalid response: {error}",
    "apt terminó con error {code}.": "apt finished with error {code}.",

    # Página Ecualizador
    "📊  Ecualizador": "📊  Equalizer",
    "Hasta ~250 Hz: bombo, bajo, explosiones, cuerpo de la voz.":
        "Up to ~250 Hz: kick drum, bass, explosions, body of the voice.",
    "Alrededor de 1 kHz: voces e instrumentos.": "Around 1 kHz: voices and instruments.",
    "Desde ~5 kHz: brillo, platillos, detalle.": "From ~5 kHz: brightness, cymbals, detail.",
    "Subgraves: retumbe, explosiones. Se siente más que se oye.":
        "Sub-bass: rumble, explosions. You feel it more than you hear it.",
    "Graves: bombo y bajo. Da pegada.": "Bass: kick drum and bass. Adds punch.",
    "Graves altos: cuerpo. Demasiado suena a retumbe.":
        "Upper bass: body. Too much sounds boomy.",
    "Medios graves: calidez. Demasiado suena «a caja» o embarrado.":
        "Low mids: warmth. Too much sounds boxy or muddy.",
    "Medios: cuerpo de las voces. Demasiado suena nasal.":
        "Mids: body of voices. Too much sounds nasal.",
    "Medios: presencia de voces e instrumentos.": "Mids: presence of voices and instruments.",
    "Medios altos: se entienden mejor las voces. Demasiado cansa.":
        "Upper mids: voices are easier to understand. Too much is tiring.",
    "Presencia: claridad, pasos en los juegos.": "Presence: clarity, footsteps in games.",
    "Agudos: brillo y las «eses». Demasiado pita.":
        "Treble: brightness and “s” sounds. Too much is harsh.",
    "Aire: brillo muy fino, sensación de espacio.":
        "Air: very fine sparkle, sense of space.",
    "Más graves": "More bass",
    "Más agudos": "More treble",
    "Voces más claras": "Clearer voices",
    "Menos graves": "Less bass",
    "Música (graves y agudos)": "Music (bass and treble)",
    "Juegos (pasos y detalles)": "Games (footsteps and details)",
    "Podcast (clara y limpia)": "Podcast (clear and clean)",
    "Quitar retumbe": "Remove rumble",
    "Más presencia": "More presence",
    "Elige una pista y ajusta cómo suena. El modo simple tiene tres mandos; el profesional, "
    "diez bandas desde los graves más profundos (31 Hz) hasta los agudos más finos (16 kHz).":
        "Pick a track and adjust how it sounds. Simple mode has three controls; professional "
        "mode has ten bands, from the deepest bass (31 Hz) to the finest treble (16 kHz).",
    "Pista": "Track",
    "Simple": "Simple",
    "Profesional": "Professional",
    "Consejo: pasa el ratón por encima de cada banda para ver qué parte del sonido cambia. "
    "Mejor bajar lo que sobra que subirlo todo: subir mucho puede saturar.":
        "Tip: hover over each band to see which part of the sound it changes. It's better to "
        "cut what's too much than to boost everything: big boosts can distort.",
    "Profesional: diez bandas, de los graves (izquierda) a los agudos (derecha). Los ajustes "
    "del modo simple se guardan aparte.":
        "Professional: ten bands, from bass (left) to treble (right). Your simple mode "
        "settings are kept separately.",
    "Simple: graves, medios y agudos. Si quieres afinar más, prueba el modo profesional.":
        "Simple: bass, mids and treble. For finer control, try professional mode.",
    "🎙️  Micrófono (KORVEX Mic)": "🎙️  Microphone (KORVEX Mic)",
    "Necesita PipeWire (con pw-cli) para ecualizar.": "Equalizing needs PipeWire (with pw-cli).",
    "Abrir el ecualizador": "Open the equalizer",
    "Sin ecualizar. Dale más cuerpo o más claridad a tu voz en la sección Ecualizador.":
        "Not equalized. Give your voice more body or clarity in the Equalizer section.",
    "Activo (modo profesional).": "On (professional mode).",
    "Activo (modo simple).": "On (simple mode).",
    "Volumen de {name}": "{name} volume",
    # Filtros que fallan (contramedidas)
    "La reducción de ruido, el compresor y el cambio de voz del micrófono han fallado y se "
    "han desactivado para que KORVEX Mic siga funcionando. Se volverán a probar cuando los "
    "cambies.":
        "The microphone's noise reduction, compressor and voice changer failed and were turned "
        "off so KORVEX Mic keeps working. They will be tried again when you change them.",
    "KORVEX Mic no consigue arrancar. Se seguirá intentando cada minuto.":
        "KORVEX Mic can't start. It will keep trying every minute.",
    "El ecualizador de «{name}» ha fallado y se ha desactivado para que el canal siga sonando. "
    "Se volverá a probar cuando cambies su ecualizador.":
        "The equalizer of “{name}” failed and was turned off so the channel keeps playing. "
        "It will be tried again when you change its equalizer.",
    "⚠️  El filtro de este canal ha fallado y ahora suena sin ecualizar. Mueve cualquier "
    "banda para volver a probar.":
        "⚠️  This channel's filter failed, so it now plays without equalization. Move any "
        "band to try again.",
    "KORVEX Mic está desactivado: estos ajustes se aplicarán cuando lo actives en la sección "
    "Micrófono.":
        "KORVEX Mic is off: these settings will apply when you turn it on in the Microphone "
        "section.",
    "⚠️  «KORVEX Mic» funciona, pero sin reducción de ruido ni cambio de voz: fallaban. "
    "Cámbialos para volver a probar.":
        "⚠️  “KORVEX Mic” works, but without noise reduction or voice changer: they were "
        "failing. Change them to try again.",
    # Atajos nuevos (1.11)
    "quitar / poner su ecualizador": "turn its equalizer off / on",
    "modo noche del canal": "the channel's night mode",
    "subir / bajar el micrófono": "raise / lower the microphone",
    "ruido, compresor o ecualizador del micro": "mic noise reduction, compressor or equalizer",
    "oírte / dejar de oírte": "hear yourself / stop",
    "limitador de la salida / ducking": "output limiter / ducking",
    "siguiente salida de audio": "next audio output",
    "activado": "on",
    "desactivado": "off",
    "{name}: modo noche {state}": "{name}: night mode {state}",
    "Ducking {state}": "Ducking {state}",
    "Salida: {name}": "Output: {name}",
    "{name}: no tiene ecualizador": "{name}: no equalizer set",
    "{name}: ecualizador quitado": "{name}: equalizer off",
    "{name}: ecualizador puesto": "{name}: equalizer on",
    "Falta el paquete swh-plugins": "The swh-plugins package is missing",
    "KORVEX Mic está desactivado": "KORVEX Mic is off",
    "Reducción de ruido {state}": "Noise reduction {state}",
    "El ducking no está configurado (Ajustes)": "Ducking is not set up (Settings)",
    "Micrófono: no tiene ecualizador": "Microphone: no equalizer set",
    "Micrófono: ecualizador quitado": "Microphone: equalizer off",
    "Micrófono: ecualizador puesto": "Microphone: equalizer on",
    "Compresor de voz {state}": "Voice compressor {state}",
    "No hay ninguna salida de audio": "There is no audio output",
    "Oírte: {state}": "Hear yourself: {state}",
    "Limitador {state}": "Limiter {state}",
    "El limitador de la salida ha fallado y se ha desactivado para que no te quedes sin "
    "sonido. Se volverá a probar cuando lo actives de nuevo.":
        "The output limiter failed and was turned off so you don't lose sound. It will be "
        "tried again when you turn it back on.",
    "Micrófono: subir volumen": "Microphone: volume up",
    "Micrófono: bajar volumen": "Microphone: volume down",
    "Micrófono: reducción de ruido sí / no": "Microphone: noise reduction on / off",
    "Micrófono: compresor de voz sí / no": "Microphone: voice compressor on / off",
    "Micrófono: ecualizador sí / no": "Microphone: equalizer on / off",
    "Micrófono: oírte sí / no": "Microphone: hear yourself on / off",
    "Limitador de la salida sí / no": "Output limiter on / off",
    "Ducking sí / no": "Ducking on / off",
    "Pasar a la siguiente salida de audio": "Switch to the next audio output",
    "{name}: ecualizador sí / no": "{name}: equalizer on / off",
    "{name}: modo noche sí / no": "{name}: night mode on / off",
    # Ecualizador: comparar, analizador, más opciones, modo noche
    "🎧  Comparar": "🎧  Compare",
    "Quita el ecualizador mientras esté pulsado, para oír la diferencia. No se pierde ningún "
    "ajuste.":
        "Turns the equalizer off while pressed, so you can hear the difference. No setting "
        "is lost.",
    "Ver el sonido en vivo": "Show live sound",
    "Dibuja detrás de la curva lo que está sonando: la zona gris es lo que entra y la línea, "
    "cómo queda con el ecualizador.":
        "Draws what is playing behind the curve: the grey area is what comes in and the line "
        "is how it sounds with the equalizer.",
    "Más opciones": "More options",
    "Copiar este ajuste a": "Copy this setting to",
    "✓  Copiado a «{name}».": "✓  Copied to “{name}”.",
    "🗜️  Compresor de voz": "🗜️  Voice compressor",
    "🌙  Modo noche": "🌙  Night mode",
    "Necesita el paquete swh-plugins.": "Needs the swh-plugins package.",
    "Tu voz llega siempre al mismo nivel, hables flojo o fuerte.":
        "Your voice always arrives at the same level, whether you speak softly or loudly.",
    "Iguala el volumen: baja las explosiones y los gritos y sube los diálogos. Ideal de noche "
    "o con el volumen bajo.":
        "Evens out the volume: explosions and shouting go down and dialogue goes up. Ideal "
        "at night or at low volume.",
    "Compresor de voz activado.": "Voice compressor on.",
    # Limitador
    "🛡️  Limitador de protección": "🛡️  Protection limiter",
    "Ningún pico pasa del máximo: evita los golpes de volumen y que el sonido se rompa (por "
    "ejemplo, con el ecualizador muy subido). No cambia nada mientras el sonido es normal. "
    "Vale para las dos salidas.":
        "No peak goes over the maximum: it prevents sudden volume blasts and distorted sound "
        "(for example, with the equalizer turned up a lot). Normal sound is left untouched. "
        "It applies to both outputs.",
    "Necesita PipeWire y el paquete swh-plugins.": "Needs PipeWire and the swh-plugins package.",
    "⚠️  El limitador ha fallado y la salida suena sin él. Desactívalo y vuelve a activarlo "
    "para probar otra vez.":
        "⚠️  The limiter failed and the output plays without it. Turn it off and on again to "
        "try once more.",

    # ---- Stream Deck (OpenDeck) ----
    "subir / bajar con otro paso (1-100 %)": "raise / lower by another step (1-100 %)",
    "Stream Deck (OpenDeck)": "Stream Deck (OpenDeck)",
    "Con <b>OpenDeck</b> y el plugin de KORVEX, cada rueda de una Stream Deck+ "
    "controla un canal: girar = volumen, pulsar = mute, y su pantalla muestra el "
    "nombre y el volumen. También hay acciones para el micrófono y para las demás "
    "órdenes. Instálalo aquí y reinicia OpenDeck: aparece como «KORVEX Audio "
    "Console» en su lista de acciones.":
        "With <b>OpenDeck</b> and the KORVEX plugin, each dial of a Stream Deck+ controls a "
        "channel: turn = volume, press = mute, and its screen shows the name and the volume. "
        "There are also actions for the microphone and for the other commands. Install it "
        "here and restart OpenDeck: it shows up as “KORVEX Audio Console” in its action list.",
    "Instalar el plugin en OpenDeck": "Install the plugin in OpenDeck",
    "Volver a instalar el plugin": "Reinstall the plugin",
    "Plugin instalado (versión {version}).": "Plugin installed (version {version}).",
    "Hay una versión anterior del plugin ({version}): instálalo de nuevo para actualizarlo.":
        "An older version of the plugin is installed ({version}): install it again to update it.",
    "No se encuentra OpenDeck en este equipo. Puedes instalar el plugin igualmente y abrir "
    "OpenDeck después.":
        "OpenDeck was not found on this computer. You can install the plugin anyway and open "
        "OpenDeck later.",
    "OpenDeck está instalado; el plugin todavía no.":
        "OpenDeck is installed; the plugin is not yet.",
    "No se pudo instalar el plugin:\n{error}": "Could not install the plugin:\n{error}",
    "Plugin instalado en:\n{path}\n\nReinicia OpenDeck para que lo cargue.":
        "Plugin installed in:\n{path}\n\nRestart OpenDeck so it loads it.",
    # Stream Deck 1.11.3: órdenes nuevas
    "pasar a esa salida de audio": "switch to that audio output",
    "volumen exacto del micrófono": "exact microphone volume",
    "doble salida sí / no": "dual output on / off",
    "reproducir / pausar la música": "play / pause the music",
    "canción siguiente / anterior": "next / previous track",
    "volumen de la doble salida": "dual output volume",
    "Esa salida no está conectada: {name}": "That output is not connected: {name}",
    "La doble salida no está configurada (Salida Maestra)":
        "Dual output is not set up (Master Output)",
    "Doble salida {state}": "Dual output {state}",
    "Doble salida": "Dual output",
}
