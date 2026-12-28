# Historial de cambios

Todas las versiones de KORVEX Audio Console. Cada una se publica en
[GitHub Releases](https://github.com/mikicolmena/KORVEX-Audio-Console/releases) con su `.deb`.

## [1.11.7] — 2026-12-28 · Tecla «Sonando» con la portada de lo que suena

- **Nueva tecla «Sonando» para la Stream Deck**: enseña la portada de lo que suena (la carátula de la canción, el póster de la película en Jellyfin, la miniatura del vídeo de YouTube en el navegador…) con el icono de su aplicación en una esquina; si no hay portada, el icono de la aplicación en grande. En pausa se oscurece y lleva ❙❙. Al pulsarla reproduce o pausa. La portada la lee y dibuja KORVEX (también con OpenDeck en Flatpak) y solo mientras haya una tecla «Sonando»; se manda al cambiar de canción, no en cada pausa.
- **El plugin de Stream Deck ya no se «actualiza» hacia atrás**: al arrancar, un KORVEX antiguo volvía a poner su plugin encima de uno más nuevo (por ejemplo, actualizado desde la tienda de OpenDeck). Ahora solo lo actualiza si el instalado es más antiguo.

## [1.11.6] — 2026-12-28 · Vúmetros en las ruedas y botones de música en la Stream Deck

#### Vúmetros en la pantalla de las ruedas (Stream Deck+)

- **Cada rueda de un canal (o del micro) enseña su vúmetro**: una barra fina, verde → amarillo → rojo, justo encima de la del volumen. Va con la misma curva que el volumen: con el canal al 50 % la música fuerte llega a la mitad de la barra, al 100 % al final y muteado se queda a cero.
- Funciona con la ventana de KORVEX oculta o minimizada: KORVEX lee solo los canales que tienes en las ruedas y le manda los niveles al plugin ~15 veces por segundo, y solo cuando cambian (con silencio, nada). Con las 4 ruedas: ~2 % de un núcleo OpenDeck y ~3 % KORVEX.
- Se puede quitar en cada rueda (ajustes de la acción → **Vúmetro: No**) y vuelve el diseño de siempre. El del micro necesita KORVEX Mic.

#### Botones de música

- **Tres acciones nuevas en el plugin de OpenDeck: Reproducir / Pausa, Siguiente y Anterior.** Controlan la música o el vídeo que esté sonando: Spotify, el navegador, Jellyfin, VLC… (cualquier reproductor con MPRIS). La orden la da KORVEX, así que funcionan también con OpenDeck en Flatpak.
- La tecla de reproducir muestra ▶ o ❙❙ según suene algo o no, al momento al pulsarla y también si pausas desde el propio reproductor (KORVEX escucha sus avisos, sin consultar en bucle).
- Con varios reproductores: pausar pausa todo lo que suena; reproducir, siguiente y anterior van al último que empezó a sonar. Si no hay ninguno abierto o KORVEX está cerrado, la tecla lo dice con el aviso de OpenDeck.
- Las teclas de música respetan el título que les pongas en OpenDeck.
- También desde el teclado o scripts: `korvex-audio-console --action media:playpause` (o `media:next`, `media:previous`).
- A prueba de cuelgues: los reproductores se consultan en un hilo aparte con 300 ms de espera máxima; uno colgado se aparta 30 s y la ventana no se para (probado con un reproductor congelado y ráfagas de órdenes: la ventana nunca se detuvo más de 3 ms).

#### Corregido

- **KORVEX corregía la salida por defecto 4 veces por segundo sin fin** (y llenaba el registro con 240 líneas por minuto) cuando el servidor de audio le daba una copia vieja: la salida ya estaba en System, pero a KORVEX le seguía diciendo la de antes. Ahora, si acaba de ponerla y le sale lo mismo, lo comprueba con otra conexión y no insiste; si cambia de verdad (unos auriculares Bluetooth que se conectan), se corrige como siempre.

#### Por dentro

- Protocolo del canal de control 3: órdenes `media:*` y `media` en el estado; `meters <canales>` y líneas `peaks {…}` para los vúmetros.
- 624 pruebas superadas (también con reproductores MPRIS falsos en un bus D-Bus propio). Probado en vivo en una Stream Deck+ con OpenDeck 2.14.3.

## [1.11.5] — 2026-12-27 · Revisión a fondo: interfaz y a prueba de burradas

#### Interfaz

- **Desplegables que salían en blanco**: en Micrófono, Aplicaciones, Salida Maestra y Ajustes, la lista que se abre aparecía con fondo blanco y el texto claro encima, casi ilegible. Ahora tienen su fondo oscuro como el resto. Las esquinas de la lista ya no dejan puntitos claros.
- **Ventanas estrechas** (media pantalla, portátiles pequeños): el Ecualizador, Micrófono y Ajustes se cortaban por la derecha y en Aplicaciones la columna del nombre se quedaba en nada. Ahora todo cabe a partir del tamaño mínimo de la ventana (900 px), también con fuentes más anchas: los márgenes se ajustan, las columnas de Volumen y Canal se estrechan un poco y, si aun así algo no cabe, sale una barra en vez de cortarse.

#### A prueba de burradas

- **Un script que manda órdenes sin parar ya no atasca KORVEX.** Abriendo una conexión nueva por cada ráfaga se podía saltar el límite; las órdenes se encolaban sin fin, la memoria subía cientos de MB, el motor tardaba horas en digerirlas (cambiando el limitador, la doble salida… sin parar) y al cerrar no llegaba a recoger el audio. Ahora hay un límite entre todas las conexiones (300 órdenes/s), el motor no tiene nunca más de 48 en cola y al cerrar se salta lo que quede: se cierra en menos de medio segundo aunque esté en plena ráfaga.
- Las órdenes no válidas que llegan en ráfaga ya no llenan el registro (como mucho unas 30 líneas por minuto).
- Un `config.json` editado a mano con `channel_volumes` o `channel_mutes` que no son un objeto ya no impide arrancar.
- Importar una copia de seguridad dañada (versión o nombres de canal raros) da un mensaje claro en vez de fallar.
- **Lista para PyQt 6.12**: con esa versión, un error dentro de la interfaz cierra el programa de golpe si nadie lo recoge. KORVEX ya lo recoge (lo apunta en el registro y sigue funcionando), y se ha corregido el caso concreto que lo provocaba al cerrar la página del Ecualizador.
- **Plugin de Stream Deck**: un ajuste raro en una tecla (editado a mano, de otra versión) ya no la rompe ni deja sin pintar a las demás; el estado de KORVEX se limpia al recibirlo.

#### Probado en vivo

- 3 millones de órdenes en 15 s desde 10 clientes a la vez (con basura binaria, líneas enormes y suscriptores que no leen): KORVEX sigue respondiendo en ~4 ms, la memoria no se mueve y al acabar no queda nada en cola.
- Reiniciar PipeWire con KORVEX abierto (vuelve en 1 s), matar con `kill -9` sus filtros y lectores (se relanzan solos), congelar el servidor de audio 6 s (la ventana y el mando siguen respondiendo), 40 apps abriéndose y cerrándose a la vez y abrir KORVEX 6 veces a la vez (solo queda una).
- 605 pruebas superadas.

## [1.11.4] — 2026-12-26 · Stream Deck con OpenDeck en Flatpak

#### Arreglos

- **🎛️ OpenDeck en Flatpak ya se conecta con KORVEX sin hacer nada.** Antes el sandbox del Flatpak no dejaba al plugin ver KORVEX y había que dar un permiso a mano con `flatpak override`. Ahora KORVEX abre también un canal que el Flatpak de OpenDeck sí ve, y solo deja entrar a tu usuario y al propio OpenDeck (otras apps en Flatpak, no). El plugin, a su vez, comprueba que al otro lado está tu KORVEX.
- El panel de la acción ya no pide el comando de `flatpak override`: si no conecta, te dice que abras o actualices KORVEX.
- Probado dentro de un sandbox Flatpak real con el mismo runtime y permisos que OpenDeck (GNOME 50, Python 3.13).
- 595 pruebas superadas.

## [1.11.3] — 2026-12-26 · Stream Deck a fondo y a prueba de locuras

#### Novedades

- **🎛️ Plugin de Stream Deck con todo lo útil de KORVEX:**
  - **Doble salida** (acción nueva): el volumen de la segunda salida en una rueda o una tecla, y al pulsar se enciende o se apaga.
  - **Al pulsar, lo que tú elijas**: en Canal, Micrófono y Doble salida puedes elegir mute, subir o bajar un paso, o **poner un volumen fijo** (por ejemplo, Discord al 30 % con una tecla).
  - **Teclas con barra de volumen**: en una Stream Deck sin ruedas, cada tecla de canal muestra su nivel con una barra (gris si está silenciado).
  - **Orden** suma: pasar a **una salida concreta** (auriculares, altavoces…), doble salida sí/no y ecualizador del micro.
  - La pantalla de las ruedas usa iconos propios y una barra gris con «Mute» en rojo cuando el canal está silenciado.
  - Si usas OpenDeck en Flatpak sin permiso, el panel de la acción te dice el comando para dárselo.
- **Órdenes nuevas** para `--action` y macros: `mic:set:80`, `output:Auriculares` (una salida por su nombre), `second:toggle`, `second:up`, `second:down` y `second:set:80`.
- **El plugin se actualiza solo**: si lo tienes instalado en OpenDeck, al abrir una versión nueva de KORVEX se pone el plugin nuevo (reinicia OpenDeck para cargarlo).
- Cada versión trae también **`com.korvex.audioconsole.sdPlugin.zip`**, para instalarlo desde OpenDeck (*Instalar desde archivo*) y, más adelante, desde su tienda de plugins.

#### A prueba de locuras

- **Girar muy rápido ya no hace saltar el número**: lo que tocas se mantiene en la Stream Deck hasta que KORVEX lo confirma, sin volver atrás con estados que llegan con retraso.
- **Volumen exacto**: la rueda manda el volumen que se ve (no «sube 2») y junta los giros en una orden cada 40 ms por canal, aunque haya dos ruedas del mismo canal o muevas dos a la vez. Al terminar, la pantalla y el sonido siempre coinciden.
- **La pantalla de la rueda se repinta como mucho ~30 veces por segundo**, para no saturar OpenDeck ni el USB de la Stream Deck.
- **Ráfagas de órdenes**: las órdenes de volumen que llegan seguidas (teclas que se repiten, macros, dos ruedas) se juntan en una sola por canal antes de llegar al motor de audio.
- **Clientes desbocados**: cada conexión puede mandar 100 órdenes por segundo (ráfagas de 200); lo que sobra se descarta y la app sigue respondiendo. `--action` reintenta si la cola del socket está llena en vez de ir por el camino lento.
- El plugin aguanta basura de KORVEX u OpenDeck (líneas enormes, JSON roto, ajustes raros) y vuelve a conectar solo.

#### Mejoras

- **Menos CPU con la ventana oculta**: con KORVEX en la bandeja o minimizado, las páginas ya no se recalculan cada 250 ms; al abrir la ventana se ponen al día al momento.
- **Mover una app de canal ya no puede parar el audio 3 s**: se hace por la conexión que ya está abierta con PipeWire (0,1 ms) y `pactl` queda solo de respaldo, con 1 s como mucho.
- El analizador del ecualizador no repinta si no cambia nada (en silencio).
- **Los errores inesperados quedan en el registro** (`korvex.log`) con su traza, una vez cada uno, en lugar de perderse por la terminal.

#### Cómo se comprobó

- Pruebas de estrés nuevas: tres ruedas (dos del mismo canal) girando a lo loco con pulsaciones en medio (600 giros → ~74 órdenes, sin saltos atrás y con el volumen final exacto), 20 000 órdenes de golpe desde dos clientes, dos macros lanzando 300 `--action` cada una a la vez, 5 000 órdenes en la ventana, 2 000 en el motor, y KORVEX u OpenDeck mandando basura.
- Contra la app real: 1 600 órdenes de dos «macros» a la vez en 0,15 s sin fallos (memoria y descriptores iguales), y el plugin nuevo moviendo un canal de verdad: la pantalla y PipeWire acaban en el mismo volumen.
- Mover un flujo de audio de verdad entre dos canales con la conexión de PipeWire.
- 586 pruebas superadas.

## [1.11.2] — 2026-12-26 · Stream Deck (OpenDeck)

#### Novedades

- **🎛️ Plugin para Stream Deck (OpenDeck).** Se instala desde *Ajustes → Stream Deck (OpenDeck)* (o con `korvex-audio-console --install-opendeck-plugin`) y aparece en OpenDeck como *KORVEX Audio Console*:
  - **Canal**: en una rueda de la Stream Deck+, girar = volumen y pulsar o tocar la pantalla = mute. La pantalla muestra el nombre del canal y su volumen. En una tecla: mute y volumen.
  - **Micrófono**: lo mismo para KORVEX Mic o, si no lo usas, el micrófono del sistema.
  - **Orden**: mutear todo, ducking, limitador, siguiente salida, ecualizador o modo noche de un canal… La tecla se enciende cuando está activo.
  - Lo que tocas se ve al momento en la Stream Deck, y si cambias algo desde KORVEX o desde el sistema también se actualiza.
- **Paso a elegir al subir o bajar**: `up:Gaming:2`, `down:Gaming:10`, `mic:up:2`… (de 1 a 100 %). Sin número sigue siendo el 5 %.

#### Mejoras

- **`--action` mucho más rápido**: con la app abierta, la orden se entrega sin cargar la interfaz (unos 0,07 s en lugar de 0,3 s). Se nota con macros y teclas que se pulsan seguido.
- **Sin gasto extra**: KORVEX solo prepara el estado para la Stream Deck si hay una conectada, y solo se lo manda cuando cambia algo (como mucho 4 veces por segundo). El plugin no consulta nada en bucle y junta los giros rápidos de una rueda en una sola orden.
- El canal de control rechaza conexiones de más, líneas enormes y clientes que no leen, para que nada pueda atascar la app.

#### Cómo se comprobó

- Pruebas nuevas: el paso de las órdenes, `--action` sin cargar Qt, compatibilidad con la forma antigua de mandar órdenes, el estado solo se manda cuando cambia, y nada se calcula sin nadie conectado.
- Plugin probado de punta a punta con OpenDeck y KORVEX simulados: tres giros rápidos llegan como una sola orden con el paso sumado, la pantalla de la rueda cambia al momento y el mute llega después del giro.
- `--action` medido contra la app abierta: 0,07 s (antes 0,27 s).

## [1.11.1] — 2026-12-10 · Mover canales con el teclado

#### Mejoras

- **⌨️ Cambiar los canales de sitio sin ratón.** Con el fader de un canal seleccionado (tecla Tab), **Alt+←** lo mueve a la izquierda y **Alt+→** a la derecha.
  - Antes solo se podía arrastrando con el ratón.
  - System sigue siempre el primero.
  - El volumen no cambia al pulsarlo y el canal sigue seleccionado, para moverlo varios puestos seguidos.
  - Los lectores de pantalla lo anuncian, y el aviso que sale al pasar el ratón por el nombre del canal también lo dice.

#### Cómo se comprobó

- Prueba nueva: mover un canal con el teclado, que el orden se envía y se mantiene hasta que se confirma, y que no se puede pasar por delante de System.
- Pulsación real de Alt+← sobre un fader: el canal se mueve, el volumen no cambia y el canal sigue seleccionado.

## [1.11.0] — 2026-12-09 · Modo noche, compresor de voz, limitador, analizador y más atajos

Todo lo opcional viene **desactivado de fábrica**.

#### Novedades

- **📈 Analizador en vivo en el Ecualizador.** Activa *Ver el sonido en vivo* y detrás de la curva se dibuja lo que está sonando en esa pista:
  - La zona gris es lo que entra.
  - La línea es cómo queda con tu ecualizador.
  - Así se ve qué frecuencias hay que tocar.
  - Solo trabaja mientras miras la página; la opción se recuerda.
  - Usa `python3-numpy`, que el `.deb` instala solo.
- **🎧 Comparar.** Un botón en el Ecualizador que quita el ecualizador mientras está pulsado, para oír la diferencia.
  - Va en directo, sin cortes y sin perder ningún ajuste.
  - Se suelta solo al mover una banda, cambiar de pista o salir de la página.
- **Copiar el ajuste a otra pista.** En el nuevo botón **⋯**, junto a *Restablecer*. Copia los dos ecualizadores y el modo que suena; no añade botones a la página.
- **🌙 Modo noche (por canal).** Iguala el volumen: baja las explosiones y los gritos y sube los diálogos.
  - Medido en PipeWire: la diferencia entre lo flojo y lo fuerte pasa de 30 dB a 14 dB.
  - Es un compresor más un limitador, en estéreo enlazado: un pico en un lado no desplaza el sonido.
  - Se activa debajo de las bandas del Ecualizador.
- **🗜️ Compresor de voz (micrófono).** Tu voz llega a Discord u OBS siempre al mismo nivel, hables flojo o fuerte. Se activa en el Ecualizador, con la pista del micro.
- **🛡️ Limitador de protección (Salida Maestra).**
  - Ningún pico pasa de −1 dB: evita los golpes de volumen y que el sonido se rompa. Medido: con el ecualizador a +12 dB, de +3 dB, saturando, a −1 dB.
  - No toca el sonido normal y vale para las dos salidas.
  - Con retardo de sincronización, el retardo va dentro del mismo filtro.
- **⌨️ Todos los atajos posibles.** Además de los de siempre:
  - Por canal: `eq:Canal` (quitar o poner su ecualizador) y `night:Canal` (modo noche).
  - Micrófono: `mic:up` y `mic:down` (volumen), `mic:noise` (reducción de ruido), `mic:comp` (compresor), `mic:eq` (ecualizador) y `mic:monitor` (oírte).
  - Generales: `limiter` (limitador), `duck` (ducking) y `output:next` (pasar a la siguiente salida, por ejemplo de cascos a altavoces).
  - Todos aparecen en KDE (Preferencias del sistema → Atajos) y funcionan con `--action` y con el aviso en pantalla.

#### Mejoras

- El ecualizador del micro y el modo noche usan el mismo mecanismo de seguridad que la 1.10.2: si el filtro falla, el sonido sigue sin él y se avisa una vez. El limitador de salida, igual: si falla, la salida vuelve al enlace normal.
- El estilo de ecualizador «Modo noche (menos graves)» pasa a llamarse **«Menos graves»**, para no confundirlo con el nuevo modo noche.
- La tarjeta del micrófono se llama ahora «Ecualizador y compresor de voz» e indica si el compresor está activo.
- Los menús desplegables tienen el estilo oscuro de la app.

#### Desarrollo

- `FilterProcess` escribe el grafo a mano: entradas y salidas explícitas, y cadenas `_l` y `_r` en estéreo. Se le puede pedir un compresor (`night` o `voice`), un limitador o un retardo, y puede funcionar sin ecualizador (para la salida).
- Archivos nuevos:
  - `korvex/audio/spectrum.py`: el analizador.
  - `korvex/audio/worker_actions.py`: los atajos nuevos.
- Señal nueva `spectrum_updated` y modo de vúmetros `eq:<pista>`.
- Extra de pip `analyzer` (numpy). El `.deb` recomienda `python3-numpy`.
- Pruebas nuevas (530 en total):
  - Grafos estéreo y mono.
  - Modo noche, Comparar, limitador y la vuelta al enlace normal si falla.
  - Compresor de voz.
  - Todos los atajos.
  - Calibración del analizador: un tono de 1 kHz aparece en su sitio y a su nivel.
  - Página Ecualizador y Salida Maestra.
- Probado en vivo en un PipeWire aislado:
  - Modo noche y limitador medidos con tonos.
  - Comparar, sin reiniciar el filtro.
  - `output:next` con el limitador puesto.
  - Compresor del micro.
  - Analizador: un tono de 1 kHz se ve en 1010 Hz a −11 dBFS, esperado −10,5.
  - Al parar no queda ningún proceso.

## [1.10.2] — 2026-12-09 · Contramedidas si falla un filtro y limpieza

#### Mejoras

- **Un canal con ecualizador ya no se puede quedar en silencio.** Con el ecualizador activado, el canal suena a través de un filtro de PipeWire. Ese filtro no debería caerse, pero si lo hace 3 veces seguidas nada más arrancar (o ni siquiera llega a arrancar), el canal vuelve a la conexión normal sin ecualizar y sigue sonando. Antes se quedaba mudo y KORVEX lo relanzaba cada 5 segundos para siempre. Se vuelve a probar en cuanto mueves cualquier banda de su ecualizador.
- **KORVEX Mic aguanta mejor los fallos.** Si su filtro se cae una y otra vez, primero se quitan la reducción de ruido y el cambio de voz (son plugins externos), para que el micro siga funcionando. Si aun así falla, se reintenta una vez por minuto en vez de cada 5 segundos. Si el filtro no llegaba ni a arrancar, antes se reintentaba 4 veces por segundo. Se vuelve a probar al cambiar esos ajustes.
- **Te avisa una sola vez** cuando pasa algo de esto. Con la ventana abierta sale un mensaje que no bloquea nada; con KORVEX en la bandeja, un aviso del sistema. Mientras dure, la página Ecualizador o Micrófono lo indica.
- **El ecualizador del micrófono se puede ajustar aunque KORVEX Mic esté apagado.** La pista del micro aparece siempre en la página Ecualizador, con una nota: los ajustes se aplican al activarlo.

#### Correcciones

- Si `config.json` se editaba a mano y una fecha de la lista de volúmenes de apps no era un número, KORVEX no arrancaba. Ahora esa fecha cuenta desde hoy.

#### Limpieza

- **Las actualizaciones ya no dejan basura.** Cada actualización desde la app dejaba su `.deb` en `~/.cache/korvex-audio-console/updates` para siempre. Ahora se borra al terminar de instalar (salga bien o mal) y al abrir la app.
- Al arrancar se borran los archivos de configuración de filtros de canales que ya no existen.
- Fuera código muerto: la orden antigua del ecualizador de 3 bandas, que ya nadie usaba desde la 1.10.0, y un comentario suelto.

#### Desarrollo

- Pruebas nuevas:
  - Filtro de canal que se cae: relanzar, rendirse a la tercera caída y avisar una vez.
  - Filtro que no arranca.
  - Una caída tras funcionar un buen rato no cuenta.
  - Volver a probar al tocar el EQ.
  - Micro: modo seguro y reintento cada minuto.
  - Limpieza de los `.conf` de filtros y de los `.deb` descargados.
  - Fecha no válida en `config.json`.
  - Avisos de la página Ecualizador.
- Probado en vivo en un PipeWire aislado, con un `pipewire` falso que se cierra al instante:
  - A los 13 s el canal vuelve a la conexión normal y el tono llega al Master.
  - Al tocar el EQ vuelve al filtro real, que también deja pasar el tono.
  - El micro entra en modo seguro y luego pasa a reintentar cada minuto.
  - Tras parar no queda ningún proceso.

## [1.10.1] — 2026-12-09 · Accesibilidad y pequeños arreglos

#### Mejoras

- **Lectores de pantalla:** las barras de volumen y del ecualizador ya tienen nombre. Un lector como Orca anuncia «Volumen de Música», «Volumen de Firefox», «Graves» o «1 kHz» en vez de un deslizador sin nombre. Las bandas del ecualizador profesional leen también su explicación (qué parte del sonido cambian). El nombre se actualiza si renombras un canal.
- **Icono nítido en pantallas HiDPI:** el paquete instala también el icono de 512 px. Antes solo llevaba los de 128 y 256, y al 200 % de escala el icono del menú de aplicaciones podía verse pixelado.

#### Correcciones

- **El registro ya no repite de golpe avisos antiguos en sesiones muy largas.** Para no llenar el registro, cada aviso repetido solo se escribe una vez, y KORVEX recuerda hasta 1000 distintos. Al llegar a ese límite antes los olvidaba todos a la vez, y los que se seguían repitiendo volvían a escribirse. Ahora solo olvida el más antiguo, y los que siguen apareciendo se mantienen recordados.

#### Desarrollo

- `pyproject.toml` tiene un grupo `dev` con las herramientas de las pruebas (`pip install -e ".[dev]"`), y el README lo menciona.
- Prueba nueva: el registro olvida primero el aviso más antiguo y no repite los recientes.

## [1.10.0] — 2026-12-09 · Ecualizador profesional

#### Novedades

- **Nueva sección 📊 Ecualizador** en la barra lateral, justo debajo del Mezclador. Arriba eliges la **pista** que quieres ajustar: cualquier canal o el micrófono (KORVEX Mic, si está activado).
- **Dos modos para cada pista:**
  - **Simple:** los tres mandos de siempre (graves, medios y agudos). Debajo de cada uno se explica qué parte del sonido cambia.
  - **Profesional:** un ecualizador gráfico de **10 bandas**, como los de estudio: 31, 63, 125, 250 y 500 Hz y 1, 2, 4, 8 y 16 kHz. Cada banda sube o baja de −12 a +12 dB. Al pasar el ratón por encima te dice qué controla (por ejemplo, «Presencia: claridad, pasos en los juegos»).
- **Curva de cómo suena:** encima de los mandos se dibuja la respuesta del ecualizador, de los graves (izquierda) a los agudos (derecha), y se mueve mientras arrastras. Se ha medido con tonos a través del filtro real de PipeWire y coincide con lo que suena a 0,1 dB.
- **Estilos listos** para cada modo:
  - En los canales: más graves, más agudos, música, voces más claras, juegos (pasos y detalles) y modo noche (menos graves).
  - En el micro: voz de radio, podcast, quitar retumbe y más presencia.
  - Además, **Restablecer** lo deja todo plano.
- **Cada modo guarda sus propios ajustes**, y suena el que esté elegido. Puedes probar el profesional y volver al simple sin perder nada.
- **La primera vez que pasas al modo profesional, parte de lo que tenías en el simple:** las 10 bandas se colocan para que suene igual (menos de 1 dB de diferencia), y desde ahí afinas.

#### Cambios

- **El botón EQ de cada canal** del Mezclador ya no abre una ventanita: te lleva a la sección Ecualizador con ese canal elegido. Su descripción emergente muestra las bandas activas también en modo profesional.
- **En la página Micrófono**, la tarjeta «Ecualizador de voz» indica si está activo (y en qué modo) y tiene un botón **Abrir el ecualizador**, que lleva a la nueva sección con el micro elegido. Los estilos de voz que había ahí siguen disponibles en el modo simple.
- **Lo que ya tenías ecualizado se conserva:** los canales y el micro siguen en modo simple con los mismos ajustes. No hay que configurar nada.
- **Como siempre, nada se activa solo:** con todas las bandas a 0 no se crea ningún filtro.

#### Cómo se ha comprobado

- Pruebas en un PipeWire aislado, con dispositivos falsos:
  - Se han medido tonos de 50 Hz a 8 kHz a través del filtro de 10 bandas y del simple, y la ganancia medida coincide con la curva.
  - Con el motor de la app completo, se ha comprobado en un canal y en el micro el paso de simple a profesional y vuelta: el filtro se rehace y los ajustes de cada modo se conservan.
  - Mover una banda se aplica en directo, sin reiniciar el filtro.
  - Al dejarlo plano se quita el filtro.
  - Al cerrar no queda ningún proceso de filtro.
- Pruebas nuevas:
  - El filtro de 10 bandas y su orden en la cadena del micro (después de la reducción de ruido y antes del cambio de voz).
  - Los valores raros en `config.json`.
  - La página Ecualizador: pistas, cambio de modo, estilos, pista pedida desde el Mezclador y aviso sin PipeWire.
  - El cálculo de la curva y el paso de simple a profesional.
- Toda la sección está traducida al inglés.

## [1.9.2] — 2026-12-08 · Actualizaciones más seguras y ventana más fluida

#### Correcciones

- **El actualizador ya no instala nada que no pueda comprobar.** Antes, si una versión publicada no traía su suma SHA-256, el `.deb` se instalaba sin comprobar que había llegado entero y sin cambios. Ahora, en ese caso, KORVEX avisa y no instala.
- **La ventana ya no puede quedarse congelada un momento cada 5 minutos.** KORVEX relee los accesos directos de las aplicaciones (los `.desktop`) para encontrar sus iconos. Esa relectura se hacía en el hilo de la ventana, y en equipos con muchas apps Flatpak o Snap podía notarse un pequeño tirón. Ahora se hace en segundo plano, y mientras tanto se siguen usando los iconos que ya tenía.
- **Los iconos de apps instaladas con KORVEX abierto ya aparecen.** Si un icono no se encontraba, KORVEX lo recordaba como «sin icono» hasta reiniciar. Ahora lo vuelve a buscar en cada relectura.
- **Ya no quedan archivos a medias en la caché de iconos de juegos.** Si fallaba la descarga del icono de un juego de Epic o GOG, podía quedar un archivo `.tmp` en `~/.cache/korvex-audio-console/icons`. Ahora se borra.
- **La casilla «Iniciar con el sistema» se lee de forma más robusta.** Ahora se mira directamente si está marcada, en vez de interpretar el número que manda Qt.

#### Desarrollo

- **`build_deb.sh` pasa pyflakes y las pruebas antes de empaquetar.** Si algo falla, no se construye el `.deb`. Si pyflakes o pytest no están instalados, avisa y sigue. La CI se salta este paso con `KORVEX_SKIP_TESTS=1`, porque ya lo ha hecho antes.
- **Pruebas nuevas:**
  - Una versión sin suma SHA-256, o con una suma mal formada, no se descarga ni se instala.
  - El índice de iconos se relee en segundo plano sin bloquear y olvida los iconos no encontrados.

## [1.9.1] — 2026-12-08 · Compatibilidad con chiaki-ng y mandos

#### Correcciones

- **La vibración del DualSense ya no se oye en los cascos.** chiaki-ng (y Steam) abren dos salidas de audio con el mismo nombre: el sonido del juego y la vibración háptica, que va dirigida al mando. KORVEX metía las dos en el canal del juego, así que la vibración se oía como un zumbido en los cascos y el mando dejaba de vibrar. Ahora KORVEX deja en paz cualquier salida dirigida a un mando (DualSense o DualShock) y no la muestra en la lista de apps.
- **Si el mando se desconecta en plena partida**, el sistema manda la vibración a la salida por defecto, que es un canal de KORVEX. KORVEX la silencia hasta que el mando vuelve, y entonces se la devuelve con el sonido activado.

#### Cómo se ha comprobado

- Se ha visto el fallo en una partida real con chiaki-ng: la salida de vibración (4 canales) acababa en el canal *Juegos*.
- Pruebas nuevas para la salida del mando: se ignora, vuelve al mando si cae en un canal, se silencia mientras el mando no está y recupera el sonido cuando vuelve. Los reintentos de mover el audio están limitados para que KORVEX no se pelee con otro programa.

## [1.9.0] — 2026-12-08 · KORVEX en inglés

#### Novedades

- **KORVEX en inglés.** Toda la interfaz está ahora también en inglés: menús, páginas, ajustes, diálogos, mensajes de error, el menú de la bandeja, el aviso en pantalla de los atajos, los nombres de los atajos en KDE y el actualizador.
- **Idioma automático.** Por defecto KORVEX usa el idioma del sistema: en español si tu sistema está en español y en inglés si está en cualquier otro idioma. Para ti no cambia nada: tu sistema está en español.
- **Selector de idioma** en *Ajustes*, en una tarjeta llamada «Idioma · Language». Se llama así en los dos idiomas para que la encuentre cualquiera, aunque la app esté en el idioma que no entiende. Las opciones son *Automático*, *Español* y *English*. Al cambiarlo, KORVEX ofrece reiniciarse para aplicarlo. Esa pregunta ya sale en el idioma elegido.
- **Botones estándar en tu idioma.** Los botones de los diálogos («Aceptar», «Cancelar», «Sí», «No») salen ahora en el idioma de la app. Antes podían salir en inglés aunque todo lo demás estuviera en español.

#### Mejoras

- **Mensajes de error más claros.** Algunos usaban palabras técnicas:
  - «No se pudo crear sink» → «No se pudo crear el canal»;
  - «No se pudo crear loopback» → «No se pudo conectar el canal a la mezcla»;
  - «Sink no existe» → «Ese dispositivo no existe».
- **Resumen en inglés en el README**, para quien llegue al proyecto sin saber español.
- **Preparada para más idiomas.** Añadir otro es crear un archivo con sus traducciones; la guía de arquitectura explica cómo.
- **Pruebas automáticas que vigilan las traducciones.** Fallan si un texto se queda sin traducir, si sobra alguna traducción, o si una traducción pierde una variable (como el nombre del canal) o una etiqueta de formato. También construyen toda la interfaz en inglés y buscan textos que se hayan quedado en español. Al hacerlo encontraron uno: en la ayuda de órdenes de atajos, el ejemplo seguía diciendo `mute:Canal`; ahora en inglés dice `mute:Channel`. En total hay 380 comprobaciones.
- **Código ordenado:** importaciones en orden alfabético en todos los módulos.

#### Cómo se ha comprobado

- La app se ha arrancado con el sistema en inglés en un entorno de audio de pruebas: funciona, responde a las órdenes de atajos y se cierra sin dejar nada suelto.
- Se han revisado capturas de las páginas en inglés: todos los textos caben.

Tus canales, asignaciones y ajustes se mantienen.

## [1.8.0] — 2026-12-08 · Reducción de ruido del micrófono

#### Novedades

- **Reducción de ruido del micrófono.** Nueva tarjeta en la página **Micrófono**: «Reducir el ruido de fondo». Viene **desactivada**: actívala si la quieres. Cuando está activada, KORVEX Mic:
  - **silencia el micro mientras no hablas**: teclado, ventilador, ruido de la calle, la tele de fondo… La «puerta» solo escucha la banda de la voz para decidir si estás hablando, se abre al instante cuando hablas y se cierra suavemente al callarte;
  - **quita los zumbidos y golpes graves**, como un golpe en la mesa o el zumbido de la corriente.
- **Intensidad ajustable de 1 a 10.** En 1 solo silencia el ruido muy bajo; en 10 hay que hablar claro para que se abra. Si te corta el principio de las frases, bájala; si aún se cuela ruido, súbela. Los cambios se aplican al momento, sin cortes de sonido.
- Funciona junto con el ecualizador de voz y el cambio de tono. En el procesado va primero: limpia el ruido antes de ecualizar.

#### Mejoras

- **Paquete nuevo que se instala solo.** El `.deb` recomienda ahora `swh-plugins`, una colección de filtros de audio de los repositorios oficiales de Ubuntu/Debian, de donde sale la puerta de ruido. `apt` lo instala automáticamente junto con KORVEX, también al actualizar desde la app, igual que `rubberband-ladspa` para el cambio de voz. Si por lo que sea faltara, la tarjeta lo avisa y explica cómo instalarlo.
- **Pruebas automáticas:** 4 nuevas, para la configuración de la puerta, el cambio de intensidad en directo, que venga desactivada de fábrica y la página del micro. En total son 134.
- **README y guía de arquitectura** actualizados.

#### Por qué no se usa el filtro propio de PipeWire

PipeWire trae su propia puerta de ruido, pero en la versión 1.6 tiene un fallo: uno de sus controles queda fijado a 0 y la puerta no se abre nunca, así que el micro sonaría mudo. Por eso KORVEX usa la de swh-plugins.

#### Cómo se ha comprobado

En un sistema de audio de pruebas, separado del real:
- con intensidad 5, un sonido de fondo a −50 dB sale en silencio y la voz a −16 dB pasa intacta;
- con intensidad 10, un sonido medio a −30 dB queda cortado; con intensidad 5, ese mismo sonido pasa;
- el cambio de intensidad se aplica en directo, sin cortes.

Tus canales, asignaciones y ajustes se mantienen.

## [1.7.0] — 2026-12-08 · Bandeja, atajos del micro, juegos a su canal y copia de seguridad

Todo lo nuevo viene **desactivado**: actívalo en **Ajustes** si lo quieres.

#### Novedades

- **Control rápido desde la bandeja.** Nueva opción en *Ajustes → Segundo plano*: «Mostrar el icono en la bandeja». Su menú (clic derecho) permite, sin abrir la ventana:
  - silenciar o activar cada canal; marcado significa que suena;
  - «Silenciar todo» / «Activar todo el sonido»;
  - silenciar el micrófono: KORVEX Mic si lo tienes activado y, si no, el micrófono del sistema;
  - mostrar la ventana o salir.

  Al pasar el ratón por el icono se ve el volumen de cada canal. Si ya usabas la bandeja («seguir funcionando al cerrar» o «iniciar minimizado»), tu icono tiene ahora este menú.
- **Atajo para mutear el micrófono.** Nueva acción «Micrófono: mutear / desmutear» en los atajos globales de KDE (*Preferencias del sistema → Atajos → KORVEX Audio Console*). Funciona con KORVEX Mic y también con el micrófono normal del sistema.
- **Aviso en pantalla al usar un atajo.** Opción en *Ajustes → Atajos de teclado*. Muestra, por ejemplo, «Gaming 45 %», «Discord: silenciado» o «Micrófono silenciado»:
  - En KDE Plasma usa su propio aviso de volumen, el mismo que al cambiar el volumen del sistema.
  - En otros escritorios, una ventanita de KORVEX abajo en el centro.
- **Nuevas órdenes para Stream Deck, macros o atajos de cualquier escritorio:**
  - `korvex-audio-console --action set:Gaming:50` pone un canal a un volumen exacto (0-100);
  - `korvex-audio-console --action mic:mute` mutea o desmutea el micrófono.

  La lista completa de órdenes está ahora en *Ajustes → Atajos de teclado*.
- **Juegos nuevos a su canal.** Nueva tarjeta en Ajustes: «Enviar los juegos nuevos a [canal]». Cuando abras un juego de Steam, Epic, GOG, Heroic o Lutris que KORVEX aún no conoce, va directamente a ese canal. La asignación se guarda, y puedes cambiarla en *Aplicaciones* como cualquier otra. Solo afecta a juegos que KORVEX reconoce por su tienda: las demás apps no se tocan. Si renombras el canal elegido, la opción lo sigue; si lo borras, se desactiva.
- **Copia de seguridad de los ajustes.** Nueva tarjeta en Ajustes con «Exportar ajustes…» e «Importar ajustes…»:
  - Guarda en un archivo tus canales, asignaciones de apps, salidas, micrófono, ducking y preferencias.
  - Al importar, primero se muestra un resumen de la copia (fecha, canales y apps asignadas) y se pide confirmación.
  - Tus ajustes actuales se guardan aparte por si acaso, y KORVEX se reinicia para aplicar los importados.
  - Se comprueba que el archivo sea de verdad una copia de KORVEX y que no sea de una versión más nueva.

#### Mejoras

- **Reinicio desde el código fuente.** Reiniciar KORVEX (tras importar ajustes) ahora funciona también ejecutándolo desde el código, no solo con la versión instalada.
- **Pruebas automáticas:** 21 nuevas, para las órdenes de los atajos, la copia de seguridad, la asignación automática, el aviso en pantalla, la bandeja y el reinicio. En total son 130.
- **Documentación:** el README y la guía de arquitectura incluyen las funciones nuevas y cómo añadir órdenes para atajos.

#### Pendiente

- La **reducción de ruido** del micrófono no entra en esta versión. El filtro de puerta de ruido que trae PipeWire 1.6.2 no funciona: tiene un fallo que lo deja siempre cerrado. Llegará en una próxima versión usando otro filtro.

Tus canales, asignaciones y ajustes se mantienen.

## [1.6.0] — 2026-12-08 · Pantalla de carga y código reorganizado

#### Novedades

- **Pantalla de carga.** Al abrir KORVEX aparece una pantalla negra con el logo en el centro (la K negra con borde blanco) mientras la app espera al servidor de audio y prepara tus canales. La ventana principal sale cuando el audio ya está listo. No aparece al arrancar minimizado con el sistema.
- **Registro en archivo.** KORVEX guarda lo que va pasando en `~/.local/state/korvex-audio-console/korvex.log`. Antes solo se veía abriendo la app desde una terminal. El archivo se renueva solo al pasar de 1 MB y sirve para diagnosticar cualquier fallo.

#### Mejoras

- **Código reorganizado.** La app era un único archivo de casi 6.000 líneas. Ahora está repartida en módulos ordenados por temas:
  - el motor de audio (canales, salidas, micro, ducking, vúmetros, configuración…);
  - la identificación de apps y juegos;
  - la interfaz, con una página por archivo.

  Así es mucho más fácil añadir funciones nuevas sin romper otras. Para ti funciona exactamente igual.
- **Pruebas automáticas.** 109 pruebas comprueban las partes importantes sin tocar tu audio: nombres de canales, configuración, ecualizador, actualizador, reconexión, páginas de la interfaz y pantalla de carga.
- **Comprobación en GitHub.** Cada cambio que se sube se revisa solo: busca errores, pasa las pruebas y construye el `.deb`.
- **Arranque más rápido desde el código fuente.** Ejecutando la app desde el código, KORVEX cargaba en cada arranque el logo original de 5000×5000 píxeles (100 MB). Ahora usa una copia de 512 px (18 KB) incluida en la app. La versión instalada ya usaba un icono pequeño, así que ahí no cambia nada.
- **Documentación:**
  - Guía de cómo está organizado el código (`docs/ARCHITECTURE.md`).
  - Historial de todas las versiones (`CHANGELOG.md`).
  - Ficha del proyecto (`pyproject.toml`).
- **README:**
  - Las instrucciones de instalación tenían escrita la versión 1.5.2. Ahora valen para cualquier versión.
  - Explica dónde está el registro y cómo pasar las comprobaciones.
- **Paquete `.deb`:**
  - Ahora instala la carpeta de la app completa.
  - Al desinstalar borra las cachés de Python que se hayan creado.
  - Al construirlo comprueba todos los archivos.
- **Logos** movidos a la carpeta `assets/`.

#### Correcciones

- Las notas de las versiones 1.5.3 y 1.5.4 aparecían vacías (solo un guion). Ya están corregidas en GitHub y en el historial.

Tus canales, asignaciones y ajustes se mantienen. Los atajos de teclado, la bandeja y el ducking siguen como los tengas, y vienen desactivados en instalaciones nuevas.

## [1.5.4] — 2026-12-07 · Reconexión más fiable y ducking sin restos

#### Correcciones

- **Reconexión más fiable con PipeWire.** Antes, KORVEX decidía si se había perdido la conexión mirando solo el tipo de error, y eso fallaba en los dos sentidos:
  - Un error suelto, como una app que deja de sonar justo mientras KORVEX la revisa, podía hacer que se rehicieran todos los canales, con un pequeño corte de audio.
  - Algunas desconexiones reales llegan con otro tipo de error. KORVEX solo lo apuntaba en el registro y nunca reconectaba.

  Ahora, ante cualquier error, comprueba si PipeWire sigue respondiendo. Si responde, sigue normal y solo lo apunta; si no, reconecta.
- **Ducking al borrar canales.** Si borrabas el canal que activa el ducking (por ejemplo, Discord), el ducking seguía apuntando a un canal que ya no existía. Y si luego creabas otro con el mismo nombre, heredaba ese papel sin que lo eligieras. Ahora, al borrarlo, el ducking se desactiva. Un canal borrado también desaparece de la lista de canales que se bajan.
- **Ecualizador de canal.** Si al cambiar el ecualizador el filtro no conseguía arrancar de nuevo, el error no se avisaba. Ahora se avisa.
- **Abrir KORVEX dos veces.** Ahora detecta bien que ya está abierta también en sistemas sin la carpeta de sesión habitual (`XDG_RUNTIME_DIR`), y no se abren dos a la vez.
- **Actualizar desde la app.** Ahora KORVEX espera a que se cierre la ventana de actualización antes de reiniciarse, para que el cambio de versión sea más limpio.

#### Mantenimiento interno

- **Lista de volúmenes por app.** Al cerrar, KORVEX baja el volumen de algunas apps para que no suenen de golpe más fuerte, y lo apunta para devolverlo cuando vuelvan. Las apps que no volvían a abrirse se quedaban apuntadas para siempre. Ahora se olvidan a los 60 días, y se descartan las entradas dañadas.
- **Memoria del registro.** La lista interna que evita repetir el mismo mensaje en el registro crecía sin límite con la app abierta semanas en la bandeja. Ahora tiene tope.

Tus canales, asignaciones y ajustes se mantienen.

## [1.5.3] — 2026-12-07 · Más estable y actualizaciones más seguras

#### Correcciones

- **Sin cortes de audio inesperados**: un error puntual al leer información de un proceso (por ejemplo, un juego que se cierra justo en ese momento) se tomaba por una caída de PipeWire, y KORVEX rehacía todos los canales. Ahora solo reconecta si el servidor de audio se ha caído de verdad.
- **Cierre más limpio**: si cerrabas KORVEX justo mientras reconectaba, los enlaces con retardo y KORVEX Mic seguían funcionando por su cuenta. Ahora se paran siempre.
- **«Oírme» tras un cierre brusco**: al volver a abrir, se quita el que quedó suelto, para que no te oigas por duplicado.
- **Actualizador**: buscar actualizaciones mientras se descarga una ya no estropea la descarga. La ventana de actualización no se puede cerrar mientras instala, y KORVEX se reinicia con la versión nueva siempre.

#### Mejoras

- Los canales con tildes («Música») funcionan también con PulseAudio clásico.
- En **Aplicaciones**, el desplegable de canales sigue el mismo orden que el Mezclador.
- Un poco menos de CPU en segundo plano.
- Al activar la segunda salida, los controles de retardo ya no parpadean.

Tus canales, asignaciones y ajustes se mantienen.

## [1.5.2] — 2026-12-07 · Avisos de actualización más rápidos

#### KORVEX Audio Console 1.5.2

##### ⬆️ Actualizaciones
- KORVEX busca versiones nuevas **al arrancar y cada 6 horas** mientras está abierto. Antes solo lo hacía una vez al día al iniciar, y con la app siempre en la bandeja una versión nueva podía tardar un día en aparecer.
- Puedes comprobarlo cuando quieras en **Ajustes → Actualizaciones → Buscar ahora**.

##### 📥 Instalación
Desde la app: pulsa **⬆ Actualizar** en la barra lateral.
A mano:
```bash
sudo apt install ./korvex-audio-console_1.5.2_all.deb
```

## [1.5.1] — 2026-12-07 · Volumen por app, doble salida, micrófono y actualizaciones con un clic

#### KORVEX Audio Console 1.5.1

La versión más grande hasta ahora: incluye todo lo hecho desde la 1.2.2. **Al actualizar no pierdes nada**: tus canales, asignaciones y volúmenes se mantienen.

> A partir de esta versión KORVEX **se actualiza solo con un clic**. Esta hay que instalarla a mano una vez (ver abajo).

##### 🎛️ Aplicaciones
- **Juegos con su nombre e icono oficiales**: los de la Epic Games Store (Fortnite ya no sale como «Unreal Engine»), GOG y Lutris, además de Steam.
- **Iconos más fiables**: ya no se cuela el icono de un juego de Steam en Steam ni el de un panel en Ajustes, y se reconocen los programas de Wine y las apps Flatpak.
- Cada app tiene su **barra de volumen con vúmetro**, su **MUTE** y su canal en la misma fila.
- Las apps basadas en Chromium o Electron (Sidra, por ejemplo) ya no salen con el icono de Chromium.

##### 🎚️ Mezclador
- **Arrastra los canales** por su nombre para ordenarlos. System se queda siempre el primero.
- **Ecualizador por canal** (botón EQ): graves, medios y agudos ±12 dB, que suenan al momento mientras mueves los mandos.

##### 🎙️ Micrófono (nuevo)
- **KORVEX Mic**: tu micro como micrófono virtual. En Discord u OBS eliges «KORVEX Mic».
- **Ecualizador de voz** con estilos: voz de radio, más clara o más grave.
- **Cambio de voz**: el tono sube o baja hasta 12 semitonos. Usa `rubberband-ladspa`, que el .deb instala solo.
- **Oírte** por la salida principal para comprobar cómo suenas.

##### 🎧 Doble salida (nuevo)
- El sonido sale por **dos dispositivos a la vez**: dos auriculares, o auriculares y altavoces.
- La segunda salida tiene su **volumen** y su **retardo**, para sincronizar con unos auriculares Bluetooth.
- **Salida por canal**: cada canal va a las dos salidas, solo a la principal o solo a la segunda. Por ejemplo, la música por los altavoces y Discord por los auriculares.

##### ⚙️ Ajustes
- **Volumen máximo de seguridad**: ningún canal pasa del tope que elijas.
- **Ducking**: baja la música o el juego mientras suena Discord y los sube suavemente al acabar.
- **Atajos de teclado globales** (KDE): mutear un canal, subir o bajar su volumen, mutear todo y mostrar la ventana. Vienen sin teclas asignadas; las eliges en Preferencias del sistema → Atajos. En otros escritorios: `korvex-audio-console --action mute:Gaming`.
- **Actualizaciones con un clic**: KORVEX avisa cuando hay una versión nueva. Al pulsar el botón la descarga, comprueba que es la publicada (SHA-256), la instala pidiendo tu contraseña y se reinicia.

Las funciones nuevas vienen **desactivadas de serie**, y los ecualizadores empiezan en plano.

##### 🔧 Más cosas
- Fiabilidad (1.2.3): los volúmenes de los canales se guardan bien y ya no cuentan doble, el cierre es limpio (también con Ctrl+C o al apagar), la app es de instancia única, la rueda del ratón ya no cambia los desplegables y Bluetooth vuelve a su canal enseguida.
- Los vúmetros solo se leen en la pestaña que se ve, así que la app gasta algo menos de CPU que la 1.2.3.
- La línea bajo el nombre de cada canal pasa a ser gris, como los bordes.

##### 📥 Instalación
```bash
sudo apt install ./korvex-audio-console_1.5.1_all.deb
```
Cierra la versión anterior antes de abrir la nueva.

## [1.2.2] — 2026-11-28 · Juegos de Steam, salida de respaldo e iconos

#### 🎮 Juegos de Steam bien integrados, sonido que no se pierde y más

Esta versión mejora mucho cómo se ven y se enrutan los juegos, y evita quedarte sin sonido cuando desconectas unos auriculares. **Al actualizar no pierdes nada**: tus canales y asignaciones se mantienen.

---

##### 🎮 Integración con Steam
- **Los juegos aparecen con su nombre e icono reales.** Antes, todos los juegos de Proton salían como «Wine64 Preloader». Ahora KORVEX lee el ID de Steam del juego y muestra su nombre oficial y su icono.
- **Una fila por juego.** Muchos juegos abren varios flujos de audio (Ready Or Not, por ejemplo, abre 3). Ahora se agrupan en una sola fila, y al cambiar de canal se mueven todos, también los que el juego abra a mitad de partida.
- **Cada juego recuerda su canal.** Las asignaciones antiguas siguen funcionando como respaldo.
- Si algo saca un flujo de su canal, KORVEX lo devuelve (con un límite de reintentos).

##### 🔊 Salida de audio
- **Ya no te quedas sin sonido al apagar los auriculares Bluetooth.** Si tu salida guardada no está conectada, el audio va por otro dispositivo, y vuelve solo a tus auriculares cuando los conectas.
- **La salida del sistema se mantiene en «System»**, aunque el sistema la cambie solo al conectar o desconectar dispositivos.
- En **Salida Maestra** ya puedes elegir el dispositivo que aparece seleccionado, y se avisa cuando se está usando el respaldo.

##### 🖼️ Iconos
- **Las apps sin icono ahora lo tienen** (por ejemplo, Discord). KORVEX lo busca como el menú de aplicaciones: tu tema de iconos, los accesos directos instalados y las demás carpetas de iconos del sistema.
- Los procesos auxiliares usan el icono de su app principal (p. ej. Steam).

##### ⚙️ Ajustes
- **Nueva sección «Acerca de»**: versión, licencia (se puede leer completa desde la app) y enlace al código fuente.

##### 🐛 Correcciones
- Al cerrarse varias apps a la vez se podían borrar filas equivocadas de la tabla.

---

##### 📥 Instalación / actualización

```bash
sudo apt install ./korvex-audio-console_1.2.2_all.deb
```

Si tenías la app abierta, ciérrala y vuelve a abrirla después de instalar.

**Changelog completo:** [v1.1.0...v1.2.2](../../compare/v1.1.0...v1.2.2)

## [1.1.0] — 2026-11-02 · Nuevo nombre y correcciones importantes

#### 🎚️ KORVEX Stream Deck ahora es **KORVEX Audio Console**

Nuevo nombre, mismo mezclador. Esta versión corrige varios fallos importantes y hace la app más fiable. **Al actualizar no pierdes nada**: tus canales, asignaciones y autostart se migran solos la primera vez que abres la app.

---

##### 🐛 Correcciones

- **Renombrar un canal ya funciona.** Antes siempre daba error. Ahora el canal se renombra al momento y las apps que estaban sonando siguen en él, con su volumen y mute.
- **Los nombres con espacios ya no se cortan.** Un canal llamado «Mi Música» se creaba como «Mi». Las asignaciones que se guardaron con el nombre cortado se corrigen automáticamente.
- **Los nombres con comillas ya no fallan.** Crear un canal como `Mike's` ya no da error.
- **Lectura correcta del volumen y del mute de cada app.**

##### ✨ Mejoras

- **Apps fuera del mezclador.** Las apps que suenan directamente en un dispositivo físico aparecen como «— Fuera del mezclador —» en vez de mostrar un canal que no es el suyo.
- **Fader más fluido.** Al arrastrarlo, los cambios se agrupan en lugar de enviar decenas de órdenes por segundo.
- **Configuración a prueba de cortes.** El guardado es atómico, y si `config.json` se corrompe se guarda una copia en lugar de perderlo.
- **Errores visibles.** Lanzando `korvex-audio-console` desde una terminal ves los avisos con el prefijo `[Korvex/…]`.
- **Icono correcto en Wayland** (GNOME/KDE).

##### 📦 Paquete

- El paquete pasa a llamarse `korvex-audio-console` y **sustituye automáticamente** a `korvex-streamdeck`, así que no te quedarán dos apps en el menú.
- Todas las dependencias se instalan con `apt` (`python3-pulsectl`). El instalador ya no usa `pip`.
- Licencia MIT incluida.

---

##### 📥 Instalación / actualización

```bash
sudo apt install ./korvex-audio-console_1.1.0_all.deb
```

▎ 💡 Si tenías la 1.0.0, el instalador antiguo pudo dejar una copia de pulsectl instalada con pip. Es opcional, pero puedes quitarla con:
▎ sudo pip3 uninstall --break-system-packages pulsectl

## [1.0.0] — 2026-09-11 · Mezclador de audio virtual para Linux

### 🎚️ KORVEX Stream Deck v1.0.0

Primera versión estable del mezclador de audio virtual para Linux.
Crea canales independientes, asigna aplicaciones a cada uno y controla
su volumen sin tocar la configuración del sistema.

---

#### ✨ Qué incluye

##### 🎛️ Mezclador de canales
- Canales virtuales ilimitados (System, Gaming, Music, Discord, …)
- Fader vertical independiente por canal
- Mute por canal
- Vúmetros en tiempo real calculados desde el monitor del sink
- Ancho dinámico según el nombre del canal
- Confirmación al borrar (hay que escribir el nombre)

##### 🧭 Enrutamiento de aplicaciones
- Lista de apps con **icono real** del tema del sistema
- Nombre formateado (primera mayúscula, guiones → espacios)
- Selector de canal por app
- Asignación persistente entre reinicios
- Al borrar un canal, sus apps pasan automáticamente a **System**

##### 🎧 Salida maestra
- Selección del dispositivo físico (se guarda en el config)
- Todo el audio mezclado sale por el dispositivo elegido

##### ⚙️ Extras
- Autostart con el sistema activable desde la propia app
- Configuración persistente en `~/.config/korvex-streamdeck/config.json`
- Reconexión automática si PipeWire/PulseAudio se reinicia
- Filtro de streams internos (loopbacks, speech-dispatcher, etc.)
- Interfaz en PyQt6 con tema oscuro

---

#### 📥 Instalación en Debian/Ubuntu

Descarga el `.deb` adjunto y ejecuta:

```bash
sudo apt install ./korvex-streamdeck_1.0.0_all.deb
