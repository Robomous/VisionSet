# Un descodificador de servidor es un programa de sistema opcional

Estado: **aceptado** ([#1456*](https://github.com/Robomous/VisionSet/issues/1456),
[#1469*](https://github.com/Robomous/VisionSet/issues/1469), enmendado por
[#1471*](https://github.com/Robomous/VisionSet/issues/1471) encima 2026-12-02).  Reemplaza la regla que *VisionSet
descodifica vídeo en el navegador y en ninguna parte más
([#967*](https://github.com/Robomous/VisionSet/issues/967)).

Un clip ahora puede ser *ingested en la máquina que carreras *VisionSet, así como en el navegador. El servidor
descodifica él con el sistema  propio *FFmpeg, corrido como programa separado detrás uno portuario. *FFmpeg Es
opcional, nunca *bundled y nunca instalado por *VisionSet, y la importación de navegador se queda un completo
*workflow de su propio.

## La regla

- **Un puerto, un adaptador.** El *kernel declara *`VideoDecoder`
  (*`src/visionset/kernel/ports/video_decoder.py`): *`identity()`, *`probe(path)` y
  *`extract(request, should_stop)`. La implementación única es *`FfmpegDecoder` en
  *`src/visionset/video/ffmpeg_decoder.py`, el módulo que puede nombrar o empezar *`ffmpeg` y
  *`ffprobe`. El *kernel nunca lo importa; una superficie entrega un descodificador a *`VideoIngestService`.
- **Un *subprocess, nunca una biblioteca.** El adaptador corre los programas con una lista de riña, nunca una
  concha. Ninguna Pitón que ata a una biblioteca de descodificación es una dependencia , y ninguno puede acaecer uno.
- **Opcional y encontrado, nunca embarcó.** Los programas provienen *`PATH`, o de las rutas en
  *`VISIONSET_FFMPEG` y *`VISIONSET_FFPROBE`. *FFmpeg 6.1 o más nuevo está requerido. Cuándo  faltan
   el *ingest está rechazado con *`VIDEO_DECODER_UNAVAILABLE` antes de que cualquier cosa está escrita, y el
  mensaje nombra qué falta, cómo para  instalarlo y el *override variables.
- **Empezó sólo cuándo pedido.** Importador *VisionSet, construyendo el servidor, y construyendo un inicio
  descodificador ningún programa. Unos inicios de programa cuándo una persona pide un vídeo *ingest.
- **La misma sesión como el navegador.** Un servidor *ingest es otro cliente del vídeo-sesión
  de importación: *`start` con el *probed *metadata y la identidad del descodificador, *`append_frames`, entonces
  *`commit`, bajo cada control que sesión ya marcas. Cualquier fallo o anulación después de *`start`
  aborta la sesión, así que ningún marco logra el proyecto.

## Por qué la regla cambió

Navegador-la descodificación única dejó el CLI, *MCP y RESTO sin manera a *ingest un clip, y así que ninguna manera de
producir #puesto de marco para una ruptura de secuencia
([Una ruptura de secuencia corta contigua *blocks](a-sequence-split-cuts-contiguous-blocks.md)) sin un
navegador en el bucle. Un *subprocess detrás de un puerto da aquellos emerge una ruta sin hacer un descodificador
una dependencia de la distribución.

## Las opciones no escogidas

- **Una encuadernación de Pitón (*PyAV o similar).** Una biblioteca de descodificación nativa en la dependencia *graph, con
  ruedas que fardo su propio *codec complexiones, y cada actualización aguantada por la dependencia fresca-abajo.
  También haría descodificando una afección de instalar *VisionSet.
- ***Bundling *FFmpeg.** #Programa grande-artefactos concretos, y obligaciones de licencia que depende encima cómo
  la complexión estuvo configurada. El programa de sistema instalado lleva su propio.
- **Un descodificador *plugin interfaz.** El puerto es que *seam. Un segundo descodificador es un segundo adaptador  detrás de
  *`VideoDecoder`, añadido cuándo uno está necesitado.

## Determinismo

La promesa es **identidad descodificadora misma  y la configuración misma da los mismos marcos y *hashes**,
no byte-salida idéntica a través de descodificadores o versiones. *`DecoderIdentity` Es el nombre de programa, su
versión informada y los encuadres fijos (selección de marco, *scaler, *JPEG *quantizer, cuenta de hilo, formato
de píxel, bit-salida exacta).  Está almacenado como *`VideoProvenance.materializer`, junto al
*`policy_version`, exactamente dónde el navegador graba su descodificador propio. Dos importaciones de un clip por dos
*FFmpeg las complexiones pueden diferir en bytes; el *provenance dice por qué.

Selección de marco empareja el navegador es: ordinal *`k` es el punto de verja *`k / extraction_fps` segundos
después del primer marco, dibujado como el último marco presentado en o antes de que lo, comparado en exacto
*rationals. *`source_timestamp` Es que el tiempo de presentación real del marco, leído atrás del descodificador
más que computó. La verja y la cuenta esperada son el *kernel  funciones propias, así que la sesión
acepta cada marco y cuenta la importación completa sólo cuándo cada punto de verja llegó.

## Enmienda, 2026-12-02: muestreo selectivo

Un servidor *ingest ahora puede tomar varias gamas, o cuentas exactas, en vez de una ventana en una tasa
([#1471*](https://github.com/Robomous/VisionSet/issues/1471)). El puerto, el adaptador, el modelo
de seguridad y el recurso *bounds encima es sin cambios; una sesión y un lote todavía aguantan la selección
entera. Qué está añadido:

- **Gamas en una tasa.** Una lista de medio-abierto *`[start, end)` las gamas es *canonicalized como el navegador es
  es (*clamped al clip, ordenado, *overlapping y tocando las gamas fusionadas) y *sampled en el mismo
  globales *`k / extraction_fps` verja, así que un interior de punto dos ortografías de una varían está dibujado una vez.
- **Cuentas exactas.** Una gama en cambio puede llevar una cuenta *`n`, o un clip entero un *`sample_count`. Muestra
  *`i` de *`n` en *`[a, b)` está pedido en *`a + i * (b - a) / n`, en exacto *rationals, y *`b` él
  nunca es pidió. Contó las gamas nunca son *clamped o fusionados, tiene que ser disjunto y mentira de mosto
  dentro del clip, porque cualquier cambio alteraría la cuenta pidió. Cada gama lleva una
  cuenta o ninguno , y una fuente de cuenta no toma ninguna tasa.
- **Tiempos pedidos y reales son ambos  mantuvo.** Los sorteos descodificadores el último marco presentado en o
  antes de cada tiempo pedido, como en la verja. *`requested_timestamp` Es el pedido-para tiempo y
  *`source_timestamp` el tiempo de presentación de hecho dibujado, así que un variable-marco-clip de tasa asoma la
  diferencia más que esconderlo.
- **Las #puesto mantienen sus vacíos.** Unos númerosdefuente de cuenta exacta muestras en un enrejado en cada gama
  propio espaciando, nunca compactó: un vacío entre hojas de gamas coloca *unused y orden de #puesto es
  orden de tiempo , el cual es qué agrupación de secuencia  y partiendo leído. Para una fuente de cuenta,
  *`block_size` por tanto cuenta las #puesto en aquella gama está espaciando, no un fijos giró de segundos.
- **Rechazado, no inventado.** Dos peticiones que resuelve al mismo marco descodificado, o una cuenta el
  clip no puede suministrar con marcos distintos, falla con *`VIDEO_DECODE_FAILED` y abortar la sesión. Ningún
  marco está repetido o *synthesized para lograr una cuenta.
- **Las cuentas son ocurrencias , no ventajas únicas.** Píxeles idénticos en derrumbamiento de marcos diferentes a
  una ventaja con una ocurrencia por petición, como cualquier contenido-dirigido *ingest hace.
- ***Provenance.** Una fuente de cuenta almacena *`extraction_fps: null` y *`sample_counts` junto a sus
  gamas. *`SAMPLING_POLICY_VERSION` Es sin cambios: la regla de verja no cambió, y una fuente de cuenta
  está dicha aparte por su campo propio. El determinismo es la misma promesa  tan encima: la identidad descodificadora misma
  y la petición misma dan los mismos marcos, y nada a través de descodificadores o versiones.

Los bloques no sacan *temporal escape. Una ruptura en bloques mantiene cada bloque en uno pliega, pero los
marcos adyacentes todavía pueden caer cualquier lado de una frontera de bloque, tan *`sequence_boundaries` informes; muestras
más cercanas (una cuenta alta en gama a escasa) hace que peor.

Las cuentas exactas son un servidor -*ingest capacidad sólo. El navegador  *timeline gamas de ofertas quietas en una
tasa común y ninguna cuenta, y ningún control de navegador para cuentas exactas está proporcionado.

## Modelo de seguridad

La entrada es una ruta de lima  la superficie ya ha decidido puede ser leído; autorizando una ruta es cada
superficie   preocupación, no el descodificador es.

- La ruta tiene que resolver a un existiendo **lima regular**. *URLs Y ortografías de protocolo (*`pipe:`,
  *`concat:`, *`http://`), directorios, *FIFOs y los aparatos están rechazados antes de unos inicios de programa. La
  lima está pasada como *`file:<absolute path>`, el cual ninguna opción *parser o prefijo de protocolo puede alegar.
- *`-protocol_whitelist file` Y un fijo *`-format_whitelist` de envases de vídeo: ningún protocolo
  de red, ningún *playlist, *concat lista o secuencia de imagen que abriría limas más lejanas.
- *`-nostdin`, y audio, *subtitle y corrientes de dato están caídas.
- Las carreras de programa en su grupo de proceso propio. Encima anulación, error, *timeout o un abandonado
  *iterator el grupo es asesinado y el proceso *reaped; su directorio provisional es siempre sacó.
- Mensajes de error nombran la lima por su *basename, nunca su ruta absoluta.

## Recurso *bounds

- La sesión de existir los límites aplican sin cambios: *`MAX_IMPORT_FRAMES`, *`MAX_FRAME_PIXELS` y
  *`MAX_OPEN_IMPORTS`, todo comprobado en *`start` antes de un marco está dibujado.
- Cada marco es *capped en el techo de byte de la sesión mientras todavía está siendo leído.
- Corriente de marcos de la salida del programa y está escenificado en *chunks de 16, así que la memoria se queda acotada
  cualquier cosa la #periodo del clip. *Stderr Está mantenido a una cola acotada.
- Una #muro-el reloj atado de dos plus de minutos diez segundos para cada segundo del clip descodificó, después de qué
  el programa es asesinado y el *ingest falla con *`VIDEO_DECODE_FAILED`.

## Qué esto prohíbe

- Importador una biblioteca de descodificación, o añadiendo un como dependencia o extra;
- *bundling o instalando *FFmpeg en la distribución, una imagen o un *workflow;
- empezando un programa descodificador de cualquier módulo otro que el adaptador, o en tiempo de importación;
- un servidor *ingest aquello escribe ventajas fuera del vídeo-sesión de importación, o aquello deja una sesión
  abierta o escenificó marcos detrás cuándo  falla;
- byte prometedor-marcos idénticos a través de complexiones descodificadoras.

## Qué iría incorrecto sin él

Una biblioteca que ata haría cada instalación lleva un descodificador y espera en sus emisiones. Un segundo
*ingest la ruta junto a la sesión necesitaría su verja propia, *completeness y *cleanup reglas, e iría a la deriva
 del navegador es. Sin la identidad en *provenance, dos lotes de un clip que difiere en bytes
 tendría ninguna razón grabada a. Sin la ruta y límites de protocolo, un *crafted nombre de lima o
*playlist podría hacer el descodificador lee limas o *URLs nadie nombró.

El *`test_no_server_video_decoder.py` y *`no_server_video_decode.test.mjs` los guardias aplican la
importación-tiempo y nombrando partes de esta regla.
