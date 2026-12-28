<div align="center">

<img src="assets/KorvexLogo-256.png" alt="KORVEX Audio Console" width="140">

# KORVEX Audio Console

**Mezclador de audio virtual para Linux, pensado para streaming.**
Crea canales, asigna cada aplicación a uno y controla su volumen por separado,<br>
sin tocar la configuración de audio de tu sistema.

[![Versión](https://img.shields.io/badge/versión-1.11.7-5E6AD2?style=for-the-badge)](../../releases/latest)
[![Plataforma](https://img.shields.io/badge/Linux-FCC624?style=for-the-badge&logo=linux&logoColor=black)](#-instalación)
[![PipeWire](https://img.shields.io/badge/PipeWire%20%7C%20PulseAudio-1F1F2A?style=for-the-badge&logo=linux&logoColor=white)](#-requisitos)
[![PyQt6](https://img.shields.io/badge/PyQt6-41CD52?style=for-the-badge&logo=qt&logoColor=white)](https://pypi.org/project/PyQt6/)
[![Licencia](https://img.shields.io/badge/licencia-MIT-3EC775?style=for-the-badge)](LICENSE)

[**Descargar**](../../releases/latest) · [Instalación](#-instalación) · [Uso](#-uso) · [Cómo funciona](#-cómo-funciona) · [Problemas](#-problemas-frecuentes)

</div>

> 🇬🇧 **English:** KORVEX Audio Console is a virtual audio mixer for Linux (PipeWire/PulseAudio) built for streaming: create channels (Game, Music, Discord…), send each app to one, and control their volume separately, with a simple or professional 10-band equalizer per channel, a virtual microphone (noise reduction, EQ, voice changer), dual output, ducking and global shortcuts. **The app is available in English and Spanish** (automatic, or choose it in *Settings → Language*). Install the `.deb` from [Releases](../../releases/latest) with `sudo apt install ./korvex-audio-console_*_all.deb`.

---

## ✨ Características

<table>
<tr>
<td width="50%" valign="top">

### 🎛️ Mezcla
- **Canales virtuales ilimitados**: System, Gaming, Music, Discord…
- **Fader y mute independientes** por canal
- **Volumen, mute y vúmetro por app**, además del de su canal
- **Vúmetros en tiempo real** leídos del propio canal
- **Ecualizador** para cada canal y para el micro: **simple** (graves, medios, agudos) o **profesional** (10 bandas de 31 Hz a 16 kHz, con la curva de cómo suena y estilos listos)
- **Analizador en vivo** detrás de la curva del ecualizador, botón **Comparar** para oír con y sin EQ, y **copiar** el ajuste a otra pista
- **Modo noche** por canal (opcional): baja las explosiones y sube los diálogos
- **Ducking**: baja la música cuando hablan en Discord
- **Renombrar, borrar y reordenar** canales (arrastrando, o con Alt+← / Alt+→ desde el teclado)

</td>
<td width="50%" valign="top">

### 🧭 Enrutado
- **Cada app a su canal** desde un desplegable, con todos sus flujos de audio agrupados en una sola fila
- **Se recuerda la asignación**: la app vuelve a su canal cada vez que se abre
- **Salida maestra** hacia cualquier dispositivo físico
- **Doble salida**: suena por dos dispositivos a la vez (dos auriculares, auriculares + altavoces…), con volumen y retardo propios, y eliges qué canales van a cada uno
- **Filtra streams internos** (loopbacks, speech-dispatcher…)

</td>
</tr>
<tr>
<td width="50%" valign="top">

### 🎙️ Micrófono
- **KORVEX Mic**: tu micro como micrófono virtual para Discord, OBS…
- **Reducción de ruido**: silencia el teclado, el ventilador o la calle mientras no hablas, con intensidad ajustable
- **Ecualizador de voz** simple o profesional, con estilos (voz de radio, podcast, quitar retumbe…)
- **Compresor de voz** (opcional): tu voz llega siempre al mismo nivel
- **Cambio de voz**: sube o baja el tono (con `rubberband-ladspa`)
- **Oírte** por tus auriculares para comprobar cómo suenas

</td>
<td width="50%" valign="top">

### 🛡️ Fiable
- **Reconexión automática** si PipeWire/PulseAudio se reinicia
- **Deja el sistema como estaba** al cerrar, sin saltos de volumen
- **Salida de respaldo**: si tus auriculares Bluetooth se apagan, suena por otro dispositivo y vuelve solo al reconectarlos
- **Configuración a prueba de cortes** (guardado atómico + copia si se corrompe)
- **Volumen máximo de seguridad** opcional: ningún canal pasa del tope que elijas
- **Limitador de protección** opcional en la salida: ningún pico pasa del máximo
- **Si un filtro falla, el sonido sigue**: el canal vuelve a sonar sin ecualizar y te avisa

</td>
</tr>
<tr>
<td width="50%" valign="top">

### 🎨 Cómoda
- Interfaz oscura moderna en **PyQt6**
- **Iconos de cada app** tomados del tema del sistema
- **Integración con Steam**: los juegos (nativos o Proton) aparecen con su nombre e icono reales, no como `wine64-preloader`; los de la **Epic Games Store** (launcher de Epic, Heroic, Legendary o Epic dentro de Lutris/Bottles), con su nombre e icono oficiales; el resto, con el nombre de su `.exe`
- **Arranque con el sistema** y **bandeja del sistema** (opcional) desde Ajustes
- **Atajos de teclado globales** (KDE) para todo: canales (volumen, mute, ecualizador, modo noche), micro (mute, volumen, ruido, compresor, oírte), limitador, ducking y cambiar de salida, también dentro de un juego, con **aviso en pantalla** opcional
- **🎛️ Stream Deck (OpenDeck)**: plugin propio. Cada rueda de una Stream Deck+ es un canal (girar = volumen, pulsar = mute) y su pantalla muestra el nombre y el volumen al momento. También hay teclas con barra de volumen, volumen fijo, doble salida, el micro, mutear todo, ducking, limitador, elegir salida, ecualizador y modo noche
- **Órdenes para macros**: `korvex-audio-console --action set:Gaming:50`, `up:Gaming:2`, `mute:Discord`, `mic:mute`, `output:next`…
- **Control rápido desde la bandeja**: mutear cada canal, todo o el micro sin abrir la ventana
- **Juegos nuevos a su canal**: los juegos de Steam, Epic, GOG, Heroic o Lutris pueden ir solos al canal que elijas
- **Copia de seguridad**: exporta e importa todos tus ajustes
- **En español e inglés**: automático según tu sistema, o elígelo en Ajustes
- **Actualización con un clic** cuando sale una versión nueva

</td>
</tr>
</table>

---

## 📥 Instalación

### Debian / Ubuntu (recomendado)

Descarga el `.deb` desde [**Releases**](../../releases/latest) e instálalo:

```bash
sudo apt install ./korvex-audio-console_*_all.deb
```

Listo: aparece en el menú de aplicaciones con su icono y `apt` instala todas las dependencias.

> [!TIP]
> Usa `apt install ./archivo.deb` (con el `./`) en lugar de `dpkg -i`, así `apt` resuelve las dependencias por ti.

<details>
<summary><b>Otras distribuciones (Arch, Fedora, openSUSE…)</b></summary>

<br>

Desde el código fuente:

```bash
git clone https://github.com/mikicolmena/KORVEX-Audio-Console.git
cd KORVEX-Audio-Console
pip3 install --user -r requirements.txt
python3 korvexaudioconsole.py
```

Necesitas además `pactl` y `parec` (paquete `pulseaudio-utils` o `libpulse` según la distro).

</details>

<details>
<summary><b>Construir el .deb tú mismo</b></summary>

<br>

```bash
git clone https://github.com/mikicolmena/KORVEX-Audio-Console.git
cd KORVEX-Audio-Console
./build_deb.sh
sudo apt install ./korvex-audio-console_*_all.deb
```

</details>

### 📋 Requisitos

| Componente | Versión | Para qué |
|:--|:--|:--|
| Python | ≥ 3.10 | |
| PyQt6 | ≥ 6.4 | Interfaz |
| pulsectl | 23.5 – 24.x | Control de PipeWire/PulseAudio |
| `pactl`, `parec` | — | Enrutado y vúmetros (`pulseaudio-utils`) |
| PipeWire o PulseAudio | — | Servidor de audio |
| `swh-plugins` | — | Reducción de ruido, modo noche, compresor y limitador (opcional) |
| `python3-numpy` | — | Analizador de espectro del ecualizador (opcional) |

---

## 🚀 Uso

| Paso | Dónde | Qué hacer |
|:--:|:--|:--|
| **1** | 🎧 **Salida Maestra** | Elige tu dispositivo físico: auriculares, altavoces, interfaz USB… *Solo una vez.* |
| **2** | 🎚️ **Mezclador** | Crea los canales que quieras con **+ Añadir Canal**. |
| **3** | 🎛️ **Aplicaciones** | Asigna cada app a un canal desde el desplegable y, si quieres, ajusta su volumen. |
| **4** | 🎚️ **Mezclador** | Ajusta el volumen o mutea cada canal por separado. Arrastra un canal por su nombre para cambiarlo de sitio (o, con su fader seleccionado, pulsa Alt+← / Alt+→). |

> [!NOTE]
> - El fader de un canal controla **solo** las apps de ese canal, y su MUTE silencia **solo** ese canal.
> - En **Aplicaciones** cada app tiene además su propia barra de volumen y su MUTE: suena a *volumen de la app × volumen del canal*.
> - Las asignaciones se guardan solas y se restauran al abrir la app o al reiniciar el PC.
> - Las apps que no están en ningún canal aparecen como **«Fuera del mezclador»**.

---

## 🔀 Cómo funciona

KORVEX crea dispositivos virtuales (*null sinks*) y los encadena hasta tu salida real:

```mermaid
flowchart LR
    A1[🎮 Juego] --> C1
    A2[🎵 Spotify] --> C2
    A3[💬 Discord] --> C3
    A4[🌐 Resto de apps] --> C0

    subgraph Canales
        C0[System]
        C1[Gaming]
        C2[Music]
        C3[Discord]
    end

    C0 & C1 & C2 & C3 --> M[[KORVEX Master]]
    M --> O[🎧 Tu dispositivo físico]
```

Con la **segunda salida** activada se crea además un *KORVEX Second Mix* que va al otro dispositivo; cada canal entra en una mezcla, en la otra o en las dos (⚙️ Salida Maestra → Salida por canal). El retardo para sincronizarlas usa `pw-loopback` (solo con PipeWire).

Al cerrar la app, todo vuelve a tu dispositivo original y los dispositivos virtuales se eliminan. La configuración se guarda en `~/.config/korvex-audio-console/config.json`.

---

## 🐛 Problemas frecuentes

<details>
<summary><b>Los vúmetros no se mueven</b></summary>
<br>
Comprueba que <code>parec</code> está instalado: <code>sudo apt install pulseaudio-utils</code>
</details>

<details>
<summary><b>La app no ve mis canales o no arranca</b></summary>
<br>
Asegúrate de que PipeWire/PulseAudio está en marcha (<code>pactl info</code>) y de que tu usuario tiene acceso al socket de audio.
</details>

<details>
<summary><b>Aparece un stream interno que no es una app</b></summary>
<br>
Los habituales ya se filtran. Si ves alguno más, <a href="../../issues">abre un issue</a> con su nombre.
</details>

<details>
<summary><b>¿Cómo capturo cada canal por separado en OBS?</b></summary>
<br>
Cada canal es un dispositivo de audio con su propio <i>monitor</i>. En OBS añade una fuente <b>Captura de salida de audio</b> por canal y elige <code>Monitor of Gaming</code>, <code>Monitor of Discord</code>, etc. Así cada canal va en su pista y puedes, por ejemplo, dejar la música fuera del directo.
Para capturarlo todo junto, usa <code>Monitor of KORVEX Master Mix</code>. (El «Audio del escritorio» de OBS solo captura el canal <b>System</b>, porque es la salida por defecto.)
</details>

<details>
<summary><b>Si cierro la ventana, ¿se corta el audio?</b></summary>
<br>
El mezclador solo funciona mientras KORVEX está abierto: al cerrarlo, las apps vuelven a tu salida normal (con el mismo volumen que tenían). Si prefieres que siga funcionando sin ventana, activa en <b>⚙️ Ajustes → Segundo plano</b> la opción de seguir en la bandeja del sistema.
</details>

<details>
<summary><b>¿Cómo uso KORVEX Mic en Discord u OBS?</b></summary>
<br>
Actívalo en <b>🎙️ Micrófono</b> y elige tu micro real. Después, en Discord (Ajustes → Voz y vídeo → Dispositivo de entrada) o en OBS (Captura de entrada de audio) elige <b>KORVEX Mic</b>. La reducción de ruido, el ecualizador y el cambio de voz se aplican al momento. Usan los paquetes <code>swh-plugins</code> y <code>rubberband-ladspa</code>, que el .deb instala solo.
</details>

<details>
<summary><b>¿Cómo funciona el ecualizador?</b></summary>
<br>
En <b>📊 Ecualizador</b> eliges la pista (un canal o KORVEX Mic) y el modo. El <b>simple</b> tiene tres mandos: graves, medios y agudos. El <b>profesional</b> tiene diez bandas, de los graves más profundos (31 Hz, a la izquierda) a los agudos más finos (16 kHz, a la derecha); si pasas el ratón por encima de cada una te dice qué parte del sonido cambia. Arriba ves la curva de cómo va a sonar, y en <i>Estilo</i> tienes ajustes listos (más graves, voces más claras, juegos…). Con <b>Ver el sonido en vivo</b> se dibuja detrás de la curva lo que está sonando (en gris lo que entra y en una línea cómo queda con el ecualizador). <b>Comparar</b> quita el ecualizador mientras está pulsado, para oír la diferencia. En el botón <b>⋯</b> puedes restablecerlo o copiarlo a otra pista. Debajo de las bandas está el <b>modo noche</b> del canal (o el <b>compresor de voz</b> del micro), desactivados de fábrica. Cada modo guarda sus propios ajustes y suena el que esté elegido. La primera vez que pasas al profesional, parte de lo que tenías en el simple para que no cambie el sonido. El botón <b>EQ</b> de cada canal en el Mezclador te lleva directo a su ecualizador. Necesita PipeWire.
</details>

<details>
<summary><b>¿Cómo uso los atajos de teclado?</b></summary>
<br>
Actívalos en <b>⚙️ Ajustes → Atajos de teclado</b> y pulsa <b>Elegir teclas…</b>: en <b>Preferencias del sistema → Atajos → KORVEX Audio Console</b> aparecen todas las acciones (mutear cada canal, subir/bajar su volumen, su ecualizador y su modo noche, mutear todo, el micro, el limitador, el ducking, cambiar de salida y mostrar la ventana) <b>sin ninguna tecla asignada</b>; tú eliges cuáles y KDE avisa si chocan con otro atajo.
En otros escritorios crea un atajo personalizado que ejecute, por ejemplo, <code>korvex-audio-console --action mute:Gaming</code> (acciones: <code>mute:</code>, <code>up:</code>, <code>down:</code>, <code>eq:</code>, <code>night:</code> + nombre del canal, <code>set:Canal:50</code>, <code>up:Canal:2</code> para subir o bajar con otro paso; <code>mute:*</code>, <code>show</code>, <code>mic:mute</code>, <code>mic:up</code>, <code>mic:down</code> (o <code>mic:up:2</code>), <code>mic:noise</code>, <code>mic:comp</code>, <code>mic:eq</code>, <code>mic:monitor</code>, <code>mic:set:80</code>, <code>limiter</code>, <code>duck</code>, <code>output:next</code>, <code>output:Auriculares</code> (una salida por su nombre), <code>second:toggle</code>, <code>second:up</code>, <code>second:down</code> y <code>second:set:80</code> para la doble salida). Si llegan muchas órdenes de volumen seguidas (una tecla que se repite, una macro) se juntan en una sola: la app no se atasca.
</details>

<details>
<summary><b>¿Cómo la uso con una Stream Deck?</b></summary>
<br>
Con <a href="https://github.com/nekename/OpenDeck">OpenDeck</a> (el programa para Stream Deck en Linux; vale su <code>.deb</code> o su Flatpak). En <b>⚙️ Ajustes → Stream Deck (OpenDeck)</b> pulsa <b>Instalar el plugin en OpenDeck</b> (o en una terminal: <code>korvex-audio-console --install-opendeck-plugin</code>) y reinicia OpenDeck. En su lista de acciones aparece <b>KORVEX Audio Console</b> con ocho:
<ul>
<li><b>Canal</b>: en una rueda, girar sube o baja el volumen (con el paso que elijas, de 1 a 20 %) y pulsarla o tocar su pantalla mutea; la pantalla muestra el nombre del canal, su volumen, una barra y, encima, <b>su vúmetro</b> (se puede quitar en los ajustes de la rueda). En una tecla se ve el volumen con una barra, y al pulsar hace lo que elijas: mute, subir o bajar un paso, o poner un volumen fijo (por ejemplo, Discord al 30 %).</li>
<li><b>Micrófono</b>: igual, para KORVEX Mic o, si no lo usas, el micrófono del sistema.</li>
<li><b>Doble salida</b>: el volumen de la segunda salida (Salida Maestra), y al pulsar la enciende o la apaga.</li>
<li><b>Orden</b>: mutear todo, el micro (mute, ruido, compresor, ecualizador, oírte), ducking, limitador, siguiente salida, <b>pasar a una salida concreta</b> (auriculares, altavoces…), doble salida, ecualizador o modo noche de un canal, o mostrar KORVEX. La tecla se enciende cuando está activo.</li>
<li><b>Reproducir / Pausa</b>, <b>Siguiente</b> y <b>Anterior</b>: la música o el vídeo que esté sonando (Spotify, el navegador, Jellyfin, VLC…; cualquier reproductor con MPRIS). Si suenan varios, van al último que empezó. La tecla de reproducir muestra ▶ o ❙❙ según suene o no, también si pausas desde el propio reproductor. Funcionan igual con OpenDeck en Flatpak (la orden la da KORVEX).</li>
<li><b>Sonando</b>: la tecla enseña la portada de lo que suena (canción, película, vídeo del navegador…) con el icono de su aplicación, o solo el icono si no hay portada; en pausa se oscurece. Al pulsarla reproduce o pausa.</li>
</ul>
El plugin no consulta nada en bucle: KORVEX le avisa solo cuando cambia algo. Lo que tocas se ve al momento y, aunque gires muy rápido o muevas dos ruedas a la vez, KORVEX recibe una orden cada 40 ms como mucho por canal, con el volumen exacto que ves. Al actualizar KORVEX, el plugin instalado se actualiza solo (reinicia OpenDeck para cargarlo).
Con el Flatpak de OpenDeck no hay que tocar nada: desde la 1.11.4 el plugin llega a KORVEX por su cuenta (y KORVEX solo deja entrar a tu usuario y al Flatpak de OpenDeck, no a otras apps). En cada versión, junto al <code>.deb</code>, está también <code>com.korvex.audioconsole.sdPlugin.zip</code> para instalarlo desde OpenDeck (<i>Plugins → Instalar desde archivo</i>).
</details>

<details>
<summary><b>No se inicia al arrancar el PC</b></summary>
<br>
Actívalo en <b>⚙️ Ajustes → Iniciar con el sistema</b>.
</details>

<details>
<summary><b>Algo raro pasa y quiero ver qué ocurre</b></summary>
<br>
KORVEX guarda un registro en <code>~/.local/state/korvex-audio-console/korvex.log</code> (adjúntalo si abres un issue). También puedes lanzar la app desde una terminal con <code>korvex-audio-console</code>: los mensajes salen con el prefijo <code>[Korvex/…]</code>.
</details>

---

## 📂 Estructura

```
KORVEX-Audio-Console/
├── korvexaudioconsole.py   # Lanzador
├── korvex/                 # El código de la app
│   ├── app.py              #   arranque, instancia única, pantalla de carga
│   ├── audio/              #   motor de audio (hilo propio): canales, salidas, micro…
│   ├── apps/               #   identificación de apps y juegos (Steam, Epic…) e iconos
│   ├── ui/                 #   interfaz: ventana, páginas, diálogos y controles
│   ├── ipc.py              #   canal de control (--action, Stream Deck)
│   └── resources/          #   logo que usa la app
├── opendeck/               # Plugin de KORVEX para OpenDeck (Stream Deck)
├── tests/                  # Pruebas automáticas (pytest)
├── docs/ARCHITECTURE.md    # Cómo está organizado el código
├── assets/                 # Logos e iconos originales
├── build_deb.sh            # Genera el paquete .deb
├── requirements.txt        # Dependencias pip
├── CHANGELOG.md            # Historial de versiones
└── LICENSE
```

Más detalle en [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

---

## 🤝 Contribuir

¡Las contribuciones son bienvenidas! Para cambios grandes, abre antes un [issue](../../issues) y lo hablamos.

Antes de enviar cambios, pasa las comprobaciones (las mismas que hace GitHub en cada push):

```bash
pip3 install --user pyflakes pytest      # o: pip install -e ".[dev]"
python3 -m pyflakes korvex korvexaudioconsole.py tests
QT_QPA_PLATFORM=offscreen python3 -m pytest
```

```bash
git checkout -b feature/mi-mejora
git commit -m "feat: descripción"
git push origin feature/mi-mejora
```

…y abre un **Pull Request**.

---

<div align="center">

Parte del ecosistema **KORVEX** · Licencia [MIT](LICENSE)

Hecho con ❤️ por [@mikicolmena](https://github.com/mikicolmena)

</div>
