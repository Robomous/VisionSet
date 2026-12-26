# Flujos de trabajo y configuración del navegador

Continuación de la [guía principal](ui.md).

## Flujos del proyecto

### Diálogo Añadir imágenes

El diálogo Añadir imágenes se abre sobre el proyecto y tiene tres pasos: Carga, Fotogramas y
configuración, y Lote. Se puede abrir desde la barra del proyecto o desde una sección vacía.
En Vista general e Imágenes aparece como botón. En las demás secciones es la primera opción
del menú. Todos los puntos de entrada abren el mismo componente, `AddImagesDialog`, en
`ProjectScreen`. El parámetro `?add=images` indica en qué sección está abierto.
La antigua ruta `/projects/:id/ingest` redirige a `/projects/:id/overview?add=images` con `replace`.

`ProjectScreen` mantiene montado el componente que contiene el estado del flujo aun si
se cierra el diálogo. La importación sigue consultando el estado del servidor y actualiza la
tabla de lotes al terminar. Si se está decodificando un clip, la decodificación continúa y
puedes volver a abrir el diálogo para retomar el flujo. Una vez creado el lote, o si la
importación se cancela o falla, al cerrar el diálogo lo dejas listo para una nueva importación.
Salir del proyecto desmonta el componente y cancela la importación de video del mismo modo
que el botón Cancelar.

La pista. Tres segmentos llenan como los movimientos de flujo - un `scaleX` transforma, 300ms en la facilidad
fuerte-fuera (`cubic-bezier(0.23, 1, 0.32, 1)`) - y un segmento logrado antes de que el asomado puede ser
pulsado para andar atrás a él, hasta una carrera existe: una carrera es una fila  en el servidor y no puede ser
un-lanzado, tan de paso 3 no hay ningún excursionismo atrás. La página de cada paso introduce del lado el
paseo está encabezando (24px y opacidad, 220ms); moción reducida debajo nada mueve. El footer lleva
una manera atrás, un secundario, y el paso es uno  acción llenada. Qué paso el flujo ha logrado está
derivado del dato - una carrera o una importación es paso 3, una fuente registrada o un clip leído alguien
escogió cortar es paso 2 - nunca almacenado junto a él.

El diálogo corre tres mecanismos, elegidos por qué las archivos resultan para ser más que por un cambio
de modo: imágenes, `.pcd`/`.ply` escáners, y un clip. Los escáners son routed por prórroga primero y una gota
que les mezcla con cualquier cosa más está rechazada en palabras; un en fila india el vídeo de llamadas del navegador es un
clip , donde el anfitrión tiene unos medios de comunicación runtime; todo más es imágenes, incluyendo un directorio que
pasa para aguantar un clip. Sin medios de comunicación runtime (`useMediaRuntime()` es `null`) el diálogo nunca
menciona vídeo; el diálogo no ofrece el servidor-lado ingest, el cual es un CLI , MCP y ruta de REST. Las dos clases de directorio
comparten su carrera (`useIngestRun`); el clip comparte no lifecycle con ellos, porque las cosas
detrás les  no - un directorio es uno  `IngestJob`, un clip es un `VideoImportService` sesión
con un tramo arbitrario de tiempo en el medio (`useClipImport`). Ve
[ingest.md](ingest.md#a-video-import-is-a-session-not-a-run).

#### Paso 1, Carga: la selección leída atrás, entonces envió

Un dropzone toma archivos o una carpeta (Escoge archivos, Escoger una carpeta, o una gota anywhere en el
paso, el cual reemplaza la selección). Qué estuvo escogido está leído atrás antes de que cualquier cosa está enviada,
preestreno primero y sin carta alrededor lo: las ventajas de medios de comunicación en el ancho lleno de la columna - el
clip él, playable; los cuadros como mosaico, el primer en dos veces la medida y cuatro junto a él,
el último refrán cuántos más; los escáners por nombre - con el ✕ aquello lo aclara encima su esquina, entonces
uno caption: qué estuvo escogido, su medida y hechos encima una línea (para un clip, la
lectura propia del descodificador: duración · medida encima pantalla · bytes · envase · codec · tasa de fuente), y Escoger otra vez.
Si este navegador puede descodificar un clip es un punto  y palabras debajo lo, y por qué aquellos asuntos -  está
descodificado aquí y nunca cargado - es en su info carta. El paso de Ventajas del diálogodeproyecto nuevo es esta
vista misma. Las imágenes y los escáners están nombrados aquí
(nombre de Fuente, sugiriendo la raíz de la primera archivo, porque sin uno el servidor nombra la fuente
- y el lote después de que él - por el cargar es el contenido digiere), y los escáners declaran su marco
de coordenada aquí también, sin default:  monta en la inscripción él, y el servidor puede no leído
él de los bytes. El primario es Carga N las imágenes / Cargan N escáners, el cual registra la fuente
- un multipart petición, tan  hay un estado pendiente y ningún porcentaje - o, para un clip, Escoger
marcos, ofreció una vez el descodificador lo ha leído. Nada sobre un clip está cargado en absoluto.

Una inscripción rechazada renders en la prosa compartida bajo la selección; andando atrás para dar un paso 1
después de una inscripción lee la elección atrás con la manera encima adelante, y su ✕ es un lleno retomar
(las estancias de fuente registradas en el servidor; la inscripción es idempotente).

#### Un clip está inspeccionado antes de que cualquier cosa está registrada

Nada sobre un clip logra el servidor hasta una persona ya ha visto qué  es:
`@visionset/media` abre la archivo en este navegador y envase de respuestas, codec, medida de exposición,
duración y tasa de fuente, y sólo entonces es una tasa escogida, una sesión abierta y el primer marco
envió. Los hechos salen el envase, nunca de la prórroga, y cada cual puede faltar sin
la carta que cae aparte: un unparsed el envase lee `unreadable`, y la tasa lee `variable`
donde la inspección  `sourceFps` es null. Aquel campo es opcional a propósito -  es la tasa
el clip estuvo disparado en, y un variable-marco-clip de tasa tiene no solo un.  Monta al servidor como
`VideoMetadata.fps`, todavía null, y la tasa la importación está siendo cortada en nunca es escrito allí
para llenar el vacío: aquello uno es `extraction_fps`.

Un clip el descodificador del navegador no tomará nunca logra paso 2.  Coge uno  de `VideoRefusal` está
cerrado conjunto de razones, cada escritos como propio título y remedio: ninguna pista de vídeo, un envase que
 no parse, un codec este navegador  `VideoDecoder` no maneja (otro navegador puede;
re-codificando a H.264 ), o un navegador sin WebCodecs, `OffscreenCanvas` o trabajador de módulo para
ofrecer - cuál es también lo que una página servida fuera de un contexto seguro parece. Ninguna sesión está abierta
en cualquier de aquellos casos, así que una negativa cuesta el proyecto nada.

Cada importación es una fuente nueva , y ninguno de ellos collide. Un `VIDEO` fuente  locator es el
opaco `video-import:<uuid4>` las mentas de sesión, así que importando el mismo clip dos veces produce dos
fuentes y re-hace la obra. El contenido único que dirige salva el almacenamiento: derrumbamiento de marcos idénticos
a una ventaja, el cual es por qué el resultado dice el lote puede aguantar menos marcos que la estimación.

#### Paso 2, encuadres & de Marcos, y A

Un clip está cortado aquí: un jugador de preestreno compacto y la mano-rodado multi-variar timeline editor
debajo lo, su pista vacía que invita el arrastrar de interior él. La selección es segundos enteros : un arrastrar
pinturas segundas celdas, unos inicios de gama en un segundo exacto y fines sólo antes de su último un cierra
(el segundo final parcial del clip es el celda más corta), y sólo los segundos de marcador están
etiquetados bajo la pista. Los mangos arrastran y nudge por un segundo (turno para diez), Elimina saca
una gama, y unos matorrales de clic el jugador - dentro de una gama seleccionada él preestrenos, tocando de aquel
momento y parando donde los fines de gama. Junto a él, Marcos por segundo es un número escrito (cualquier
positivo un; un espacio o un cero withholds la importación, con la razón bajo el campo), y
la medida es un seleccionar de porcentajes por lado, 10% a 100% en fives, cada opción que dice la
resolución  almacena. La cuenta  vienen a es exacto - el mirrored `ceil` aritmética sobre la
selección fusionada, ported del kernel - y  está dicho una vez, en la acción, Importación N marcos,
el número el servidor esperará; ninguna línea bajo los campos lo repite.

A ventajas el paso y es igual para todo tres clases (en el diálogodeproyecto nuevo, donde el
proyecto no tiene ningún lote todavía,  es el nombre de lote  solo): un seleccionar de lote Nuevo (entonces su nombre, defaulting a
la fuente es o el clip es) o uno de los lotes de borrador de el proyecto. Qué borradores pueden tomar más está
leído del cable, nunca de `state`: un borrador no declarando `edit_membership` está listado y
withheld con su razón, y un lote que declara  está ofrecido cualquier cosa  su estado lee. Un objetivo
malo es 404 o 409 antes de una fila de trabajo existe, de modo que negativa renders en este paso, junto a la
elección que lo causó. Para imágenes y escanea el primario es Crea lote (o Añadir a lote para un
borrador); la carta de fuente encima  nombra qué estuvo cargado.

#### Paso 3, Lote: la carrera, entonces dos maneras encima

La carrera de directorio asoma `processed of total` contra una barra y su estatal - un directorio declara cuántas
 archivos  aguanta antes del primero está leído - y dice la carrera mantiene ir si el diálogo está
cerrado. Todo después de la lancha es en el trabajo: `error` es el causa fatal, y `failures`
el por-informe de archivo, agrupado por amable (`unsupported` es ruido de operador, `corrupt` es pérdida de dato),
nombra tan basenames con la serie llena en `title` porque para un directorio ingest
`IngestFailure.name` es la ruta de servidor llena. Un `failed` la carrera ofrece Resume, el cual es un rehacer,
no un skip, y un rechazado resume está titulado aparte del error propio de la carrera.

Un clip asoma `materialized of expected` marcos: `expected_frame_count` estuvo computado servidor-lado en
`start`, tan  hay un denominador antes del primer marco existe, y la cuenta es el hilo
principal   la cuenta propia de qué el fregadero tomó (ve [`media`](architecture/frontend/media.md)). Anula
la importación es el footer es mientras la importación es en vuelo:  para descodificar y echa el escenificado
enmarca fuera, y ninguna ventaja y ningún lote existen todavía, tan  hay nada para deshacer.  Va inutilizado,
con la razón junto a él, una vez el cometer es en vuelo - una transacción que no puede ser tomado
atrás. Un rechazado comete renders tan prosa aparte de un descodificar fallo, porque los dos tienen
remedios diferentes.  hay no Resume para un clip: una sesión parada está abortada y retomó.

Un flujo resuelto nombra el lote  llenó - “el nombre” está a punto, como borrador, con la
cuenta propia del lote, porque `processed` no es la medida del lote una vez contenta dirigir derrumbamientos
elementos idénticos - y ofrece dos maneras encima:

- Aprobar intercambios de lote el contenido del paso para la aprobación, en sitio: la misma forma el
  lote  propio aprueba sorteos de diálogo (`ApproveFields`, `useApproveForm` en `BatchLifecycle.tsx`) -
  Empieza anotar ahora, el plegó Trabajos con Una Ruptura / de trabajo y su stepper - con sus
  botones en el footer, porque un diálogo sobre un diálogo es el cosa un flujo modal no tiene que
  abrir. Aprobado, el paso dice qué aterrizado (Aprobado contra v3, cortado a 2 trabajos, y abrir para
  anotación.) Y las ofertas Abren el lote - su panel en la Visión general, a través de `onOpenBatch`,
  el cual también cierra el diálogo porque la alocución del destino no lo aguanta. La aprobación está
  ofrecida en el lote  `approve` declaration y un activo schema; sin un schema el paso dice
  qué necesidades de aprobar y dónde para  definirlo, y ofrece el lote en cambio.
- Añadir otra fuente empieza el paseo encima. Los lotes esta sesión hizo está mantenido y listó.

Para imágenes y escanea el footer  la manera atrás es A otro lote - la misma fuente, atrás para
dar un paso 2: re-ingesting una fuente registrada es libre.  Está ofrecido, nunca tomado: ningún redirigir encima
conclusión, porque el mismo paso lleva el por-informe de archivo, y un `failed` la carrera coge el
resultado  también - una carrera parcial tiene un lote. `batch_id` No es en la fila de trabajo hasta que  completa, así que un
corrido en el vuelo tiene nada para abrir, y uno que nunca logró un lote dice tan en palabras más que
ofrecer un botón que no puede obrar.

Nada está filtrado en el navegador y  hay no `react-dropzone`. Cada filtro la biblioteca
aplicaría - MIME tipo, medida, por-rechazo de archivo - es una regla el servidor ya posee y rechaza
mejor, con el kernel  razón propia; duplicándolo aquí sería una segunda ortografía de la
listadeformato aceptado.  hay no `partial` clase de fallo más:  fue con el servidor-descodificador
de lado (#452), y un medio-el clip descodificado es ahora una sesión aguantando marcos y cero ventajas.

### El schema editor, y el tres 409s

El editor es donde `docs/content/api.md`  "rama en el código, nunca en el estado" gana
su mantener, porque todo tres negativas  puede cumplir es 409, y cada cual tiene su remedio
propio - branching en el estado diría ninguno de ellos aparte:

| Código | qué  significa | lo que las ofertas de editor |
| --- | --- | --- |
| `DESTRUCTIVE_SCHEMA_CHANGE` | la versión nueva angosta el contrato | Salva en todo caso, el cual retries con `?allow_destructive=true` |
| `SCHEMA_CHANGE_WOULD_ORPHAN` | las anotaciones ya existen bajo una clase afectada | Cercana, y nada más |
| `STALE_WRITE` | el borrador movió desde entonces  era último leído - un segundo escritor es salva, o un publicar, aterrizó primero | Reload el borrador, el cual discards la copia local y re-semillas del servidor |

Un cliente branching en el estado ofrecería el override para ambos del primer dos y
bucle para siempre en el segundo - el fallo `SchemaChangeWouldOrphan`  kernel docstring
advierte aproximadamente, y la razón  es intencionadamente no una subclase de
`DestructiveSchemaChange`. El tercio tiene un remedio de su propio, y  es tampoco del
otro dos es: "Salva en todo caso"  silenciosamente overwrite cualquier cosa el otro escritor puesto allí,
el cual es la actualización perdida  `STALE_WRITE` existe para impedir, y "Cercano" dejaría el
editor que asoma un borrador el servidor ya no reconoce. Reloading Es el remedio único que
 no tampoco perder obra o dejar la pantalla lying.

`SchemaService.preview` Es routed en `POST .../schema/preview` -  contesta ambas puertas el
lo publicar , `is_destructive` y `is_refused`, sin escritura cualquier cosa - y
el editor lo llama: una vez antes de una clase deja el borrador, una vez antes de un publicar, y
una vez el borrador ha aguantado todavía para 400ms, así que el cometer la barra puede listar qué ahorro publicaría.
El primeros dos son por tanto contestados antes de cualquier publicar está enviado. Una clase que ya
lleva las label nunca logra un publicar petición en absoluto:  coge uno  el diálogo terminal que nombra
las anotaciones y ventajas que lo bloquea, contado, y ningún botón que inicios un salvar el
diálogo sabe será rechazado. Una clase que lleva ninguno coge una confirmación , el cual nombra
cuántas clases estrechas y declara que nada ya labeled está invalidado.
También nombra lo que el estrechamiento defers: un lote todavía abre en el outgoing la versión mantiene
escribir la clase que estuvo caído, y aquellas label bloquean una release más que este salvar.

La sección de Clases es una mesa , y una clase está editada en una panel junto a él. El borde de carreras de la sección a
borde bajo la barra de proyecto, como la Visión general e imágenes  (bajo `lg`, dentro de la columna de
la tira,  está enmarcado en cambio), y de `lg`  está cabido a la ventana: el interior de
rollos de la mesa él bajo un encabezamiento pegajoso, su columna hairlines llevado encima bajo la última fila.  Está
compuesto superior a inferior como:

1. Una banda, 48px: el icono de etiqueta, Clases y cuántos (12, o 3 de 12 mientras una lente o
   el filtro angosta él), y en el derecho cómo la mesa está mirada en - una lente, Todo / Cambiado
   en recluta / No utilizado; un Filtro por nombre, el cual `/` foco de anywhere en la página y
   la evasión aclara; el botón de icono de la Historia (Historia nombrada, versión N activo, su tooltip
   Historia · vN), el cual abre la panel de historia (abajo); y junto a él Nuevo, la acción de delantero de
   la sección y, hasta el borrador aguanta un cambio, su un control llenado.
2. Avisos, sólo cuándo  hay algo para decir, cada cual una línea a través de la sección: una versión
   publicó debajo un borrador sucio, un stale borrador, un autosave o publicar negativa - siempre en
   prosa, nunca como código.
3. La mesa (`ListGrid`), una fila por clase en hotkey orden, 44px filas, cada columna al mando de
   un icono y una palabra: Clase - su color, su nombre (clase Nueva mientras  tiene ninguno) y cuántos
    atributos, inline y muted; Formas - un chip pequeño para cada forma  puede ser
   dibujado con, nombrado para él (Caja, Rotated caja, Polígono, Etiqueta, 3D caja), envolviendo a una
   segunda línea en una columna estrecha más que clipping; la clase de una versión publicada lee el mismo
   debajo Dibujado como. (Las marcas de la historia de versión todavía dibujan cada forma como el annotator hace.)
   Atributos - por nombre, con \ en el requerido unos, truncados, la lista entera con la clase de cada
   un en un tooltip, o una pizca;
   Anotaciones - la cuenta, bien-alineado, junto a una barra delgada en el color de la clase medido
   contra el proyecto  la mayoría de-clase utilizada, o No utilizado todavía; Imágenes - cuántos lo llevan;
   Clave - su hotkey, 1 a 9 para las primeras nueve clases, ninguno después de que; y una ⋯ carta. Cerca
   llena una fila inmediatamente.
4. El cometer barra, flotando sobre el pie de la mesa una vez el borrador aguanta algo (abajo) -
   no toma ninguna fila del diseño.

Pulsando el nombre de una fila abre su clase en la panel de clase, en el borde derecho de la página;
Nuevo abre la misma capa en una clase que no existe todavía. ↑ Y ↓ (o J y K) movimiento
entre las filas, e introducir abre el enfocado uno. Las ofertas de carta de ⋯ una fila Editan clase,
Deshacer sus cambios para una clase el borrador ha editado, y Sacar clase - pedido del servidor
primero, como cada traslado, así que unos marcos de clase ya llevan está rechazado en el diálogo que dice
qué marcos; el elemento nunca es greyed fuera al frente de la respuesta. El encabezamiento de
la panel nombra la clase - Editar y su nombre como la panel abrió, junto a su color, o Añadir
clase - encima una línea de estado: cuánto está dibujado con la clase, la versión que lo presentó y
si el borrador lo ha tocado (427 anotaciones · desde v1 · editados en borrador), o, cuándo añadiendo,
que  une el borrador y barcos con la versión próxima. La misma línea dice lo que parones el ahorro
de clase - un nombre que es vacío o pertenece a otra clase, ignorando caso, como el API requiere, o un
atributo sin un nombre - así que un error nunca mueve las filas abajo lo.

El ente es un inspector : uno rema por hacienda, su label en una columna izquierda y su valor en el
derecho, así que la acción de label un borde y el valora otro. Nombre. Color, el swatches ellos en
la fila: primero el color el nombre deriva (un dashed red, comprobado mientras ninguno está declarado, y la
manera atrás a él), entonces los doce colores de la paleta de clase, el escogido uno con un control encima él en
whichever de blanco o cercano-negro lee encima lo, y última la manera a cualquier otro color, ronda como el
resto - un + en una red, o, una vez la clase tiene un color de la paleta, aquel color comprobado con un
pequeño + en su esquina, llenado en colocar tan nada en los movimientos de fila.  Abre el picker de él -
saturación y brillo en una plaza; un eyedropper
donde el navegador tiene un (dejado fuera en otro lugar), hue en una tira y copia; y el color escrito como
Hex, RGB o HSL, escrito o pasted en cualquier del tres y sólo tomado una vez  es un color entero . Ambos
sliders también movimiento con los tonos de flecha. no hay ninguna opacidad: la tela pone su transparencia propia en
cada forma y chip. En la clase del diálogodeproyecto nuevo rema el color es un swatch solo cuyo
popover controles igual swatches, el último un que abre el picker debajo les.
Atajo, el sitio de la clase en la lista, elegido como número, cada nombrando la clase cuyo sitio
 toma; los primeros nueve sitios son el annotator  hotkeys 1 a 9, y la fila dice que qué tono elige
la clase o cuyo sitio  tomaría. La puesto de una clase es parte de la versión publicada, así que
moviendo  es un unsaved cambio como cualquier otro. Dibujado tan, las formas la clase está dibujada con tan chips en un campo, cada cual con su propio sacar
(Backspace en el campo toma el último un posterior); pulsando el campo abre una lista de las formas las
ofertas de servidor - cajas, rotated caja, polígono, máscara, keypoints, polyline y etiqueta para imágenes, 3D caja y
3D polyline para point-cloud scans - cada cual con una línea en qué  pide de la persona que lo dibuja, y
escribiendo angosta él por nombre. Eligiendo un lo añade y eligiendo un escogido uno lo toma fuera. Una clase puede
aceptar muchos, imagen y formas de escáner juntos (cada label está comprobada contra su ventaja propia cuándo
 está escrito), y el último un que está no puede ser tomado fuera: su chip tiene ningún sacar y su fila en
la lista dice por qué, en palabras (Unas necesidades de clase al menos una forma). El campo está cerrado, con su
Los chips todavía legibles, mientras las cargas de conjunto ofrecidas o falla para leer (un falló leído dice tan, con un
retry) y mientras un salvar es en vuelo; el teclado logra todo de él, y la evasión pone la lista fuera
sin cerrar la panel. Una clase con un
keypoint spec lo asoma leído-único debajo Dibujado como: Keypoints, sus nombres de punto en orden, y
Esqueleto, cada borde como par de nombres; un keypoints la clase sin una dice tan. El spec está
escrito sobre el API, y cada editar aquí lleva él a través de sin cambios. Cuándo editando, En el uso dice lo que un editar costes encima uno tacha: el hecho - las label de una clase y los
marcos  son encima (4,372 label encima 5 marcos), o No utilizados todavía - y en su fin un glyph
cuya carta dice lo que sigue. Una clase que no es utilizado todavía cambia libremente (un info glyph: Cualquier
cambio aquí es libre.). Una clase en el uso no puede ser sacado, y no puede perder una forma sus label están
dibujadas tan, hasta aquellas label están aclaradas (un aviso glyph, esperas de Traslado para estas label:
Sacando la clase, o una forma su uso de label, esperas hasta que  están aclarados.). Tampoco es un error: nada ha
fallado, y una negativa, cuándo el servidor hace uno, está dicho en la línea de estado de la panel.

Los atributos siguen, con su cuenta, como lista
densa: un 32px fila por atributo con su clase como un icono, su nombre, cuántos elecciones  ofrece, un
asterisco en una columna de su propio cuándo  está requerido (descansando el puntero encima  abre Requerido:
Una anotación de esta clase necesita un valor para este atributo.), y una basura tranquila en el fin de la fila que pide antes de que  saca (Saca occluded? — Anula, o
Sacar atributo). Una fila es
marcada nuevo cuándo la versión activa no tiene el atributo.  Abre - un a la vez - a
sus filas propias, colgados de su galón por líneas de árbol delgado: Nombre; Amable - Texto, Número,
Booleano o Elección; para una elección, Elecciones, cada cual en una bandeja gris pequeña - un punto y la
palabra, y su propio sacar junto a ellos - seguidos por un Añadir campo para escribir el próximo a, dónde
Introducir o una coma añade qué está escrito, dejando el campo lo añade, y Backspace en el campo vacío
toma el último un atrás; pulsando una elección lo hace el default, criado fuera de su bandeja con su punto
llenado (pulsando el default aclara él), y una elección la versión activa no tiene sienta en un
info-tinted bandeja, marcado nuevo; para cualquier otra clase, Default, en el control su clase pide - para un booleano, Puso default hasta que uno
está puesto, entonces un cambio (Encima o Fuera) con un botón claro que lo toma atrás a ninguno;
y Requirió. Cambiando la clase aclara el default, y sacando la opción que era el default
lo aclara. Añade el atributo sienta en la sección está encabezando, por encima de la lista, así que  se queda donde  estuvo
pulsado; el atributo nuevo llega último, abierto, con su nombre en foco, y rollos él a vista.
El API residuos un atributo sin un
nombre, así que ninguno logra el borrador: Salva tranquilamente cae uno nadie tocó, y rechaza uno aquello estuvo
llenado en pero no nombrado, diciendo tan en la línea de estado (Nombre cada atributo, o sacar el
sin un nombre.) Y poniendo foco en su nombre.

La panel edita una copia. Nada logra el borrador hasta que Salva - o, cuándo añadiendo, Añade … para
reclutar - o ⌘↵ (Ctrl+Introducir), y entonces la clase, sus campos y su sitio llegan tan uno cambia.
Anula, la evasión y el botón cercano dejan el borrador como  era. Mientras los cambios de controles de la panel,
pulsando otra fila, Nuevo o la historia no lo reemplaza — una tostada dice Llegada esta
clase primero y el campo de nombre toma el foco atrás — así que un clic perdido no les puede echar fuera. Cuándo editando, Saca
sienta en el dejado del footer y está comprobado con el servidor antes de la clase deja el borrador; una
negativa abre sobre la panel, y cerrando  vuelve a la clase. Cerrando el foco de
regresos de la panel a la fila de la clase, donde ahora sienta. El ente es el mismo `ClassFields` componente el
annotator es añadir-un-usos de diálogo de la clase, en su stacked diseño.

Mientras el borrador aguanta unsaved cambios, una fila lleva una marca - un punto en el inset junto a su
swatch, su hueco reservó tan nada mueve, cuyo tooltip dice qué cambiado en el kernel  palabras
propias: verde para un nombre la versión activa no declara (también dicho como Nuevo junto al nombre),
azul para una clase el preestreno  diff menciona, ámbar para una clase el preestreno dice los marcos todavía
llevan. Una clase el borrador sacó estancias en la mesa donde  estuvo, atacado a través de, rojo marcado,
con Restaurar, el cual lo pone atrás como la versión en vigor declara él - un traslado es un ahorro
de cambio  publicaría, y  está visto como uno. El filtro nunca cambia qué clase un editar
alocuciones; cuándo nada empareja, la mesa dice tan en su sitio. Un schema sin las clases asoma
un estado vacío bajo la banda, Ninguna clase todavía. Una clase es un nombre  para qué  dibujas, y las
formas  puede ser dibujado con., con su clase Nueva propia; otherwise Nuevo sienta en la banda de
la sección junto al botón de Historia, y la barra de proyecto dibuja ninguna acción de Clases. Qué clase la panel es abierta encima es estado de componente, no el URL:  es
una lente  en la sección la persona es ya en, la misma prueba el ser de versión lee pases. La
barra de estado dice lo que los controles de sección: 12 clases · 14,971 anotaciones.

Una clase que tiene ningún nombre todavía toma tampoco ruta. El borrador puede aguantar un - nombrando una
clase está escrita obra , y el borrador existe obra tan escrita sobrevive - pero el contrato
publicado rechaza un nombre de espacio, así que el preestreno lo rechaza demasiado. El editor por tanto mantiene
un unnamed clase fuera de cada ente de preestreno: sacando un es un lugareño edita sin petición,
y sacando una clase nombrada mientras uno espera para unos preestrenos de nombre el nombró clases sólo.
La panel mantiene nueva unos de llegar: Nuevo escribe nada hasta que  está entregado, y
 rechaza un nombre de espacio en sitio (Nombre esta clase.). Un unnamed la clase todavía puede provenir un
borrador salvado antes de que aquello; Salva rechaza el espacio con su mensaje propio y abre que la capa de
la clase - una respuesta más que un greyed botón.

Aquello  no demote el 409. Nada está cerrado entre un preestreno y el publicar, así que
alguien puede etiquetar una clase en el vacío y girar un preestreno que miraba seguro a una negativa -
cuál es por qué el publicar es la negativa propia se queda autoritaria, y por qué lo renders a través del mismo
 bloqueador ve el preestreno alimenta más que a través de una segunda presentación que podría
ir a la deriva de él. El preestreno saca un viaje de ronda condenado; no decide.

`compare` Es routed desde entonces #231, y  contesta la cuestión vecina - qué
dos publicó las versiones hicieron a cada cual otro. Los usos de panel de la Historia él para cada versión en contra
el antes, y la mesa para las marcas en una versión que es leído, y la sección
nunca computa un diff aquí, más que  hace para la lista propia del borrador: `domain/schema_diff.py` es el deletreando de aquella regla, y un
TypeScript la copia iría a la deriva hasta la pantalla llamó un cambio seguro que el API entonces
rechazó.

El borrador autosaves, en el servidor, en un debounce.  hay ningún "salvar botón" de borrador para
recordar para pulsar: cada editar reschedules un 400ms temporizador, y cuándo  dispara el borrador entero
- clases, nota y la versión  estuvo basado encima - está escrito a través de `PUT
.../schema/drafts/curated`, nombrando la revisión  era último leído en. La respuesta
`revision` está plegado atrás al borradorlocalmenteaguantado así que el próximo keystroke es escribir nombres
él en turno; nada sobre aquel escribir nunca invalida la consulta que semillas el editor,
porque haciendo así que  refetch en cada keystroke y entregar el derivation un objeto fresco a
re-semillas de mid-frase - overwriting qué está siendo escrito, sin unmount para  culparlo encima.
Cambiando a otro proyecto mientras un escribir es todavía pendiente no lo pierde tampoco: las
vidas de temporizador por encima de los tabuladores, en `ProjectScreen`, y un cambio de ruta flushes el pendiente escribe
al proyecto  pertenece a más que sencillamente anulándolo.

Salva flushes el pendiente autosave primero. Editorial pasa por el que envía borrador
sólo `{revision, allow_destructive}`, nunca las clases ellos, tan  hay
structurally ninguna manera de publicar algo otro que qué es encima pantalla - cuál significa la
revisión  nombra tiene que ser actual. A la espera del flush antes de editorial es lo que parones un
teclista rápido de editorial la versión que predates su último keystroke.

### El cometer barra y la panel de Historia

Versioning Parece cuándo  hay algo a versión. Mientras el borrador empareja la versión
en vigor, nada en el pie de la sección dice tan. El primero editar cria el cometer barra:
una isla que flota sobre el pie de la mesa, centrado - una píldora con un hairline borde y un blando,
layered sombra que impulsos él de la mesa en cualquier tema.  Asciende de su pie propio con a escaso
 se apaga, escala e impulso (200ms en una facilidad fuerte-fuera, en absoluto moción reducida debajo) y
toma ninguna fila del diseño: la mesa mantiene su cota llena, nada encima  mueve, y la
mesa mantiene sala bajo su última fila así que cada rollos de fila aclaran de la isla. Mientras es abajo él
 es inerte, y un estado tacha aquello es siempre presente (Versión N activo · unsaved los cambios
crean vN+1) dice a un lector de pantalla lo que la isla dice al ojo. Bajo `lg`, donde los rollos
de página,  engancha por encima de la barra de estado y la sala para la última fila está aguantada en el fin de la página;
en un teléfono su pliegue de palabras a la cuenta, el número del aviso y Salvar, totalidad hablada todavía.
 Aguanta:

- N Cambios en borrador - contado de qué `POST .../schema/preview` dice, en el kernel  propio
  wording y nunca computado en el cliente, pidió una vez el borrador ha aguantado todavía para 400ms
  (`ClassFields` emits un editar por el carácter escribió, y cada nombre intermedio es un paseo  sobre
  cada anotación en el proyecto que nadie pedido). Un borrador cuyos cambios únicos el kernel
  diff no lista - un color, el sitio de una clase - lee Unsaved cambios; la
  primera versión de un proyecto cuenta las clases  declararía.
- Reseña, un popover por encima de la isla que lista aquellos cambios, cada línea que abre la clase  es
  aproximadamente, y la ofrenda de línea de una clase sacada Restaura.
- Un N marcos en la placa de manera cuándo el preestreno está rechazado (ve Marcos en la manera abajo).
- Discard, El cual hace el borrador la versión en vigor otra vez. Nada está pedido primero: la
  tostada que dice tan las ofertas Deshacen.
- Salvar versión N+1, la página está llenada control  mientras la barra es arriba - los pasos Nuevos de
  la barra de proyecto atrás a `outline` entretanto.

La barra No tiene ningún campo para el mensaje de una versión: una versión está publicada sin uno, excepto una
versión restaurada, cuyo borrador lleva Restaura versión N y lo publica como su descripción.

El botón de icono de la Historia de la banda abre la panel de Historia en el borde derecho de la página: cada
versión, más nuevo primero, uno tacha cada cual - su mensaje (Ningún mensaje cuándo  tiene ninguno), y en el fin de la
línea cuándo  estuvo publicado, o Activo encima el en vigor - en un graph de caminos. El camino
principal es el contrato curated ; las versiones publicaron mientras anotando, agrupados por `provenance` (ve
[el annotator](ui/annotator.md#the-pinned-version-and-adding-a-class)), rama fuera él en un camino
de su propio y rejoin lo. Señalando en o enfocando una línea pone Restaurar donde su tiempo era -
no ofrecido para el activo un, el cual el borrador ya inicios de. Pulsando una línea abre que
versión y pone la panel fuera; pulsando la versión ya abierta vuelve al borrador. La
capa dice nada sobre qué cambiado: aquello está leído en la mesa, donde  hay sala para él.

Viendo una versión publicada asoma sus clases en la misma mesa, leído-único, bajo una jefa de
uno cota fija. En su izquierdo, el mensaje de la versión como su título y uno tachan debajo lo: dónde
 provino (Publicado de Clases, Del annotator, o su sesión de anotar), cuándo, la
versión  está comparado con, y qué  cambió - 2 nuevo · 1 sacó · 1 angosta. En su derecho,
Atrás para reclutar; el explorador de versión - pasos a la versión más vieja y más nueva (`[` y `]` de
anywhere en la página), una ventana de como máximo nueve puntos en sus caminos' colores que tapers en un
borde con más más allá lo, y vN de M, el cual abre cada versión como listar searchable por número
o mensaje; y Restaurar vN, o versión Activa en la misma sala. Nada en la medida de
cambios de la jefa de una versión al próximo, así que la estancia de pasos bajo el puntero y la mesa nunca movimientos.

La mesa está marcada contra la versión antes de que (`GET .../schema/compare`): una fila tocada lleva
una barra en su borde en su color de estado y Nuevo, Cambiado o Sacado después de su nombre, con el
kernel  frases aproximadamente encima cerca. Una clase la versión cayó mantiene la fila  aguantó, atacado
a través de. En una fila cambiada la celda que cambiado es lifted, y en él sólo qué movido es un chip -
+ añadido, − sacado y atacado, opcional → requerido - mientras qué quedado lee sencillo. Una
clase la comparación llama destructiva lleva Angosta; si un cambio angosta es el
kernel  solo, y una clase  habla aproximadamente es marcado cambiado incluso cuándo ninguna celda asoma qué. Un
hotkey aquello movió espectáculos su dígito viejo atacado junto al nuevo un. Pulsando una fila abre la clase
en lleno, en una panel puso fuera como la panel de clase - las mismas filas de inspector - con nada para
cambiar: su color, tono y formas, y sus atributos con su clase, si cada cual está requerido,
y sus elecciones o default, cerrados por Cercanos. La sección tiene ningún editar affordance en absoluto - ningún
cometer barra, ningún Nuevo, ninguna carta de fila, ningún restaurar de una clase y ningún campo - y aquellos controles
son ausentes más que discapacitados, porque una versión publicada es inmutable y un control discapacitado
dice "no ahora" cuándo  hay ningún ahora. Una versión que declara ninguna clase dice tan en sitio de la
mesa.

Restaura no reescribe historia.  Hace el borrador que las clases de la versión, con la nota
Restaura versión N; nada está publicado hasta que Salva, el cual les publica como la versión próxima.
Restaurando sobre unsaved la obra lo reemplaza, así que la tostada que anuncia el restaurar las ofertas Deshacen.

Qué versión está siendo leída es estado de componente, no el URL. La sección es un
destino ; una versión alguien está mirando en es una lente en la sección  son ya en.
Las reglas de navegación ([`docs/content/ui/navigation.md`](ui/navigation.md)) declara la prueba.

La página No escribe ninguna descripción de su propio: el cometer la barra no tiene ningún campo para uno, así que una versión
está publicada sin un mensaje a no ser que  es un restaurar, cuyo borrador lleva Restaura versión N.
 hay en ninguna parte para editar una descripción después - ninguna ruta, porque ningún método de servicio,
porque una versión es inmutable.
Él ahora viajes como el borrador  `note` - una serie requerida el autosave siempre envía, espacio
o no, más que un campo el cliente omite cuándo  hay nada escribió. El punto
 protegió no es perdido, sólo movió: una nota de espacio todavía acaece un `null` descripción, porque
`SchemaDraftService.publish` envía `draft.note or None` a `create_version` - la serie
vacía nunca logra la versión como él.

### Marcos en la manera

Un rechazado publica declara cuántos marcos lobloquean, y aquellos marcos son todavía allí
después. No tienen ninguna sección de su propio:  viven en un diálogo, logró tres maneras -
el N marcos en la placa de manera en el cometer barra, un Salvar los residuos de preestreno (Este
borrador no puede ser salvado todavía), y un traslado de clase los residuos de preestreno ("<class>" no puede ser sacado
todavía, cerrado con Mantener <class>).  Lee el listado detrás de las cuentas propias del preestreno
(`POST .../schema/blocking-assets`, [api.md](api.md#reaching-what-is-in-the-way)) - El mismo paseo
sobre el proyecto, de la misma propuesta - así que el número el diálogo cita y las filas en él
no puede venir para discrepar. La negativa es terminal quieta :  hay no override, sólo Cercano o
Mantener <class>.

 Pide sobre el borrador el editor está asomando, no una copia de él: la lista de clase proviene
el editor  propio derivation, porque una segunda ortografía del cual las clases son encima pantalla es una
panel que contesta sobre una propuesta nadie está mirando en. El leído es deferred hasta aquella lista
ha aguantado todavía para el mismo 400ms el autosave resuelve encima.

El diálogo lista los cambios de estrechamiento y el por-cuentas de clase y, para un anfitriones que puede abrir un
lote, el primeros doce marcos bloqueadores y el total, porque cada fila fetches un thumbnail encima
monte y un angostando que huérfanos cinco mil marcos  otherwise abiertos cinco mil
peticiones inmediatamente. El resto está declarado tan texto más que ofrecido como "ver todo", desde entonces
no hay ninguna vista angostó a aquellos marcos para enviar cualquiera a; la sección de Ventajas lista cada
imagen del proyecto, y puede ser angostado a una fuente pero no a aquellos marcos. Unos enlaces
de fila a cada lote que aguanta su marco, nunca a un - una anotación lleva un
`asset_id` y ningún lote, así que un marco en tres lotes tiene tres destinos sinceros y
ningún preferidos uno, y un marco en ninguno coge ningún enlace más que una suposición. Aquello hace la
lista pointless sin una ruta de lote, así que un anfitrión aquello alambra ninguno coge las cuentas  y ningún marco.

### Añadiendo una clase de la página de anotación

Una clase que no existe utilizado para costar un viaje de ronda a través de la sección de Clases y un
lote nuevo, porque el viejo uno clava la versión vieja. El `+` en la paleta de herramienta
abre un diálogo que lleva los mismos campos (`patterns/ClassFields.tsx`, compartidos con la
sección de Clases así que los dos no pueden ir a la deriva en geometrías, derivó colores o cómo las opciones de un
atributo están escritas), y el flujo es dos llamadas  en uno ordena:

1. Salvar las anotaciones pendientes,
2. Publicar la versión próxima - las clases de la versión activa más el nuevos un,
   nunca el alfiler del lote, porque las versiones son lineales y componiendo en un stale el alfiler
   silenciosamente eliminaría todo publicó desde entonces.

Re-Clavando el lote utilizó para ser un tercer paso aquí; publicando una versión aditiva
ahora mueve el alfiler de cada lote abierto en el mismo kernel transacción, tan  hay ninguna
segunda petición dejó para ordenar, residuos o skip.

Paso 1 es primero porque el schema refetch reconstruye el annotator tienda. La
tienda es un `useMemo` keyed en el schema, tan editorial antes de salvar discards últimas pocas cajas del
usuario con una tostada de éxito encima pantalla - ningún error, nada para ver.
`addClass.test.ts` Afirma la secuencia y falla si cualesquier dedos de par.

Encima éxito la clase nueva acaece el activo un. Aquel estado se mantiene a base de la página más que
 en la tienda, así que  sobrevive el reconstruir, y su dígito hotkey llega libre
porque el orden de paleta es el hotkey orden (#46).

`Create and add another` Acumula en el servidor, no sólo en este componente.
Las clases un sentando ha escrito es el proyecto  `annotation` schema borrador - una
fila de su propio, aguantado aparte de la sección de Clases  `curated` borrador así que un medio-composición
de editor acabado puede nunca la filtración a qué este diálogo publica. Cada banco
escribe a través de, así que un tabulador cerrado pierde nada, y Anular es confirmar discards la
fila compartida junto con la forma local. Porque el borrador no tiene ningún autor, abriendo el
diálogo a uno que ya aguanta las clases no les pliega a un frescos sentando
silenciosamente:  dice qué es pendiente y ofrece un discard, desde aquellas clases pueden ser
alguien  más es y confirmando sin pedir publicaría clases esta persona
nunca escribió.

Confirmando publica a través del borrador: uno más escribe, compuesto en las clases activas del
proyecto más este sentando es - plegable en cualquier está escrito pero
no todavía amontonado - y entonces un publicar nombrando sólo la revisión que escribe
regresado. El servidor publica exactamente lo que los controles de borrador y nada un
cliente podría enviar en cambio, el cual es lo que  marcas él structurally imposible de
publicar una versión otro que el encima pantalla. El leído él es gated en el
diálogo que es abierto, la misma disciplina `activeSchema` encima ya mantiene: un
annotator página que lo pidió encima cada monte sería una petición  nada en
aquella página necesitó todavía.

Tres otras decisiones el editor hereda más que inventa:

- Una versión es inmutable, así que los borradores de editor y publica N+1. Las
  versiones pasadas están leídas-únicos porque  están leídos-únicos - no hay ningún control, no
  inutilizado unos.
- `?confirm=true` Y `?allow_destructive=true` es palabras diferentes y nunca
  es fusionó. `confirm=` Los guardias que destruyen dato (eliminando un proyecto);
  `allow_destructive=` los guardias que angostan un contrato. Cada cual tiene su diálogo propio.
- Un 404 de `GET /schema` es una respuesta, no un fallo: un proyecto empieza
  schema-menos a propósito, de modo que el código acaece un borrador vacío  más que una superficie
  de error.

La geometría picker ofertas lo que `GET /geometries` publica - el kernel
`IMPLEMENTED_GEOMETRIES`, las geometrías un `Annotation` puede llevar. `GeometryType` Declara
más; el kernel residuos el resto en escribir tiempo con `UnsupportedGeometry`, y ofreciendo una
elección el API rechazará es peor que no ofreciéndolo. El cliente No mantiene ninguna lista de su
propio, sólo el orden las formas están asomadas en (`GEOMETRY_ORDER` en `data/geometryCategory.ts`).
Mientras las cargas de conjunto, o si el leídos falla, el picker espectáculos las formas propias de la clase inutilizados,
y un fallo está dicho con un retry (#1128).

`polyline` Estuvo ofrecido aquí para una release antes de que cualquier cosa dibujó un (#223), y #342 cerró
que vacío: una clase de camino ahora coge una herramienta real en el annotator  tira. El picker no cambió
, el cual es el punto  - el schema el editor ofrece lo que un `Annotation` puede llevar, y
si una herramienta existe para  es el annotator  empresarial de declarar, no esta pantalla es.

Las formas están ofrecidas como puestos de toggle botones, uno por forma, cada asomando la forma como el
annotator lo dibuja y su nombre, y el toggles está agrupado por categoría más que piso listado
(#375): `bbox`, `obb`, `polygon` y `classification_tag` bajo Visión de Ordenador Básico, `polyline` bajo
Robóticas y ANUNCIO. Cada categoría es un grupo etiquetado , y una categoría con nada ofreció debajo él
renders no encabezar en absoluto. La misma agrupación y toggles parecer en el annotator es añadir-un-diálogo
de clase sin un segundo sitio de llamada, porque ambos render `patterns/ClassFields.tsx`. Una clase mantiene al menos
 una forma: el último un que está no puede ser girado fuera, y dice por qué.

Una descripción de clase no es editable, porque `LabelClassBody` no lleva
uno. A la izquierda fuera más que almacenado dónde no sobreviviría un viaje de ronda.

## Ninguna pantalla llama `fetch`

Nada en `@visionset/ui-core` llamadas `fetch`, construye un transporte, o sabe una base
URL o un credential - `tests/scripts/ui_core_boundary.test.mjs` controles que línea. Una
pantalla logra dato a través de `VisionSetDataClient`, el portuario el envase declara y un
anfitrión satisface; el OSS la implementación propia de la aplicación es `createOssDataClient`. Todo
aproximadamente qué puede ser pedido - rutas, parámetros, ente, formas de respuesta - proviene
 `src/generated/api.ts`, generado del comprometido `openapi.json` y gated
en contra él en cada petición de atracción. Una pantalla que mistypes una ruta falla para compilar.

Una pantalla logra el cliente a través de un gancho:

```tsx
const client = useApiClient();
const projects = useQuery({
  queryKey: ["projects"],
  queryFn: async () => unwrap(await client.GET("/projects", {}), checks.checkListProjects),
});
```

`unwrap` Es el adaptador solo entre los dos modelos en juego. El puerto  `DataResult`
nunca echa -  contesta `{ok, data, error, failure, status}` y deja la rama a
la visita - mientras TanStack el modelo entero de la consulta es resolver-o-rehusar, y "rehusado" es
lo que paseos `isError`, retries y la superficie de error. Porque cada llamada pasa por
`unwrap`, ninguna pantalla en este repositorio escribe `if (error)` a mano.

## Leyendo una negativa

El API emits [un error body](api.md) en cada estado: `{code, message, detail?}`.
`unwrap` Turnos él a un `ApiError` de quién primer campo es el código , porque
`docs/content/api.md`  la regla es que rama de clientes en el código y nunca en el estado -
`DESTRUCTIVE_SCHEMA_CHANGE` y `SCHEMA_CHANGE_WOULD_ORPHAN` es ambos 409 y sólo
el primero es retryable con una bandera.

Dos códigos son el cliente   propios, para respuestas el contrato no puede describir:

| Código | cuando |
| --- | --- |
| `NETWORK_ERROR` | la petición nunca logró un servidor - la mayoría de fallo probable en una herramienta cuyo servidor  empiezas a mano |
| `MALFORMED_RESPONSE` | algo contestó, pero no con la forma del contrato: un proxy, una puerta, una página de error del HTML |

`ApiError.incidentId` Lee `detail.incident_id`, el cual es donde un 5xx pone el
cosa una persona puede citar cuándo el mensaje él es intencionadamente withheld.

## El credential

no hay ninguna cuenta, y desde entonces #179  hay normalmente nada para escribir tampoco.

En esta máquina, el servidor firma el navegador en. La aplicación pide una vez, con
`GET /session`; las respuestas de servidor por poner un `HttpOnly` galleta cuándo la petición
provino loopback y dirigió el servidor como loopback. La riña entera - los
modos, el DNS-rebinding caso, por qué una galleta es más segura aquí que qué  reemplazó -
es en [auth.md](auth.md#the-browser-session). Qué asuntos en este lado es que el
credential es uno ningún guión aquí puede leer, así que "soy firmó en?" Es una cuestión
la aplicación tiene que pedir más que respuesta por mirar.

Aquello es por qué la aplicación  estado de sesión propia existe y la puerta no prueba
`token !== null`. Cuatro estados: `checking` (el redondea viaje, durante qué la
aplicación  `TokenGate` renders nada - un login forma que centellea delante de
alguien quién nunca tiene que ver uno es peor que un marco de espacio), `session`, `token`,
`none`. Las carreras de sonda una vez por monte, el cual es qué mantiene `signOut` significativo: uno
aquello podría correr otra vez firmaría una máquina-usuario local directamente atrás en, y un 401 en
una sesión oscilaría a través de la puerta para siempre. Esta máquina estatal entera - la
sonda, los cuatro estados, la puerta - es el standalone la aplicación es; el envase
reutilizable debajo toma un cliente ya llevando un credential y nunca pide qué
uno estuvo obtenido.

Un token es el otro credential, minted fuera de banda con
`visionset token create --name ui`, presentado como `Authorization: Bearer`, y la
manera única en para un navegador el servidor no firmará en - un LAN cliente, un despliegue
que corre `never`. La forma verifica antes de que  adopta:  pasa uno
`GET /projects` con un throwaway cliente y llamadas únicas `signIn` en un 200. Almacenando
cualquier era pasted y dejando la primera pantalla falla pondría el error en una
lista de proyecto, el cual entonces informa un problema sobre proyectos cuándo el problema real es
el credential.

La forma es la primera entrada  sólo:  es lo que  un navegador que aguanta ningún credential ve,
y por tu cuenta máquina nunca es visto. Una vez un credential está aguantado, dirigiendo  es
Acceso > de Encuadres  (bajo Este navegador), no un control en el raíl. El acceso dice qué
credential este navegador está utilizando - sesión de Navegador o Token, nunca el secreto - y
las ofertas Utilizan un diferentes token, un inline forma que verifica exactamente como la puerta es hace
(tanto pedir la aplicación  `useTokenCheck`), y, en un token, Signo fuera, el cual lo olvida y
regresa el navegador a la forma. En un Signo de sesión del navegador fuera no es ofrecido, porque una
página no puede eliminar una galleta puede no leído. `SettingsScreen` Toma esto como un opcional
`access` prop (`credential`, `adoptToken`, `onSignOut`) de su anfitrión y deja la sección
fuera cuándo ninguno está dado; él nunca controles o comprueba un credential él.

Las negativas están dichas aparte por qué para hacer luego, no por estado: un 401 dice el token estuvo
rechazado (mistyped, revocado, o minted para un diferente workspace - el API contesta
uno idéntico 401 para todo cuatro casos y un cliente no tienen que fingir otherwise), y un
`NETWORK_ERROR` dice el servidor no está contestando y nombra `visionset server`.

### Dónde  está mantenido, y por qué

`sessionStorage`. El credential sobrevive un reload - cuál asuntos, porque la
página de anotación es el  pantalla alguien sienta encima para una hora y perdiendo el token
en un accidental refresh, con unsaved geometría en la tela, es el momento peor
este producto tiene - y  es por tabulador, así que dos workspaces en dos tabuladores  no overwrite
cada cual otro.

`localStorage` Estuvo rehusado:  escribe un largo-portador vivido credential a disco sin
expiry, y VisionSet tokens es válido hasta que alguien corre `visionset token revoke`.
En-memoria-único estuvo rehusado para el reload. Una galleta necesitaría un login endpoint el
API no tiene.

Contra XSS, `sessionStorage` no es meaningfully más seguro que un variable - un guión
inyectado puede leer un Reaccionar contexto tan fácilmente, y no necesita el token en absoluto
cuándo ya está corriendo en una página autenticada. El defensa es un
Contenido -Seguridad-Póliza, no una elección de almacenamiento.

Cada acceso es guarded: `sessionStorage` echa más que regresar null cuándo
un navegador lo rechaza, durante el primer render, antes de cualquier frontera de error existe. El
fallback es un en-tienda de memoria, así que la sesión degrada a "hasta que te reload" en vez de
 a una página de espacio.

## El tema, y donde la elección está mantenida

Ligero y la oscuridad es una  stylesheet: cada token tiene un counterpart bajo `.dark` en
`<html>`, y una pantalla sigue que clase a través de `useTheme` y nunca lo pone. El
standalone conjuntos de aplicación él del Sistema / elección / Oscura Ligera en Aspecto >
de Encuadres (`/settings/appearance`; [navegación.md](ui/navigation.md#the-rail)), El cual
reemplazó la carta de tema del raíl en #1285 — un segmented control en la fila de Tema, el icono de la
elección junto a cada nombre. El sistema sigue
`prefers-color-scheme`, luz cuándo el sistema dice nada, y mantiene seguir lo
vivo; Ligero y la oscuridad lo clava.

La elección es la espectadora  es, mantenido en este navegador y nunca en el servidor.  Es una
preferencia de vista  como un thumbnail medida, así que  pasa por `ui-core`  `data/prefs.ts`
a `localStorage` bajo `visionset.prefs.theme`, con la misma sonda-escribir guardia y
en-memoria fallback como cada preferencia allí. Nada sobre un tema está enviado al API,
dos navegadores encima uno workspace cada cual mantiene su propio, y perdiendo  cuesta un clic.

La aplicación  `index.html` lee el mismo tono en un inline guión y pone `.dark` antes de
la primera pintura, porque la entrada de módulo es deferred y una página oscura  otherwise
centellea ligero; `startTheme` en `ui-core`  `lib/theme.ts` toma encima de él, y la
aplicación  `src/prePaint.test.ts` controles el dos a las mismas respuestas. `SettingsScreen` Pone
nada él:  toma la elección actual como `theme` e informa un nuevo uno a través de
`onThemeChange`. La aplicación pasa `useThemePreference()` y `setThemePreference`; un anfitrión
que montes las pantallas pasa su estado propio y llama `startTheme` y
`setThemePreference`, o pone la clase él.

### Qué este navegador recuerda, y las reinicializaciones

Diseño > de encuadres y puntas, bajo Este navegador, aguanta dos reinicializaciones. Cada cual aclara sólo su propio `visionset.prefs.*`
tonos, a través de `data/prefs.ts`, y dice si  había cualquier cosa para aclarar:

| El botón | Aclara | Escrito por |
| --- | --- | --- |
| diseño de Reinicialización | `detail-width:*`, cada resizable la panel es y el ancho de la capa | `DetailPane`, `SideSheet` (la capa de modelo), la capa de lote de la Visión general, el Espectáculo de panel |
| de lado de anotación otra vez | `autolabel.dismissed.*` y `annotator.precise-device` | el coche-oferta de label No "es ahora", el annotator  pistadeaparato preciso |

Las familias claves están nombradas una vez en `data/prefs.ts` (`PANEL_WIDTH_PREF_PREFIX`,
`AUTO_LABEL_DISMISSAL_PREF_PREFIX`, `PRECISE_DEVICE_HINT_PREF`) y los escritores utilizan
aquellos nombres, así que una reinicialización no puede ir a la deriva de qué él reinicializaciones. Tampoco toca el tema, el
raíl  estatal, los tabuladoresdeproyecto abierto, o el annotator es por-proyectar conexión preferida
y sugerir objetivo: aquellos son elecciones  hechos dónde  toman efecto, no sobras.

### Qué el workspace carreras con: Integraciones y Servidor

Integraciones, Servidor y Aproximadamente sentar bajo Workspace en el índice, aparte de las dos
secciones mantuvieron en este navegador; el info la carta junto a aquel nombre dice una vez que  están
leídos-únicos, conjunto donde los inicios de servidor, y que un cambio toma un retomar (Este
navegador es dice que nada allí está salvado en el servidor). Las integraciones y El Servidor leídos
`GET /settings` (`useWorkspaceSettings`), el objeto `visionset settings --json` y el
MCP la herramienta publica también, y asomarlo tan campos: nada en cualquier sección es una entrada. Un
cargando leído dibuja filas de esqueleto y un fallados uno el estado de error, como cada otro lee
hace.

- MLflow Siguiendo (Integraciones) dice Habilitado o Fuera en su fila, con un Setup
  enlace de guía a la guía de seguir en el fin de la fila; con seguir fuera, la fila dice
  que las carreras no son logged y nombra `VISIONSET_MLFLOW_ENABLED`. Habilitado, las filas siguen para
  el servidor de seguir como `scheme://host:port` (o el esquema y "tienda local" cuándo el
  URI nombra no anfitrión), el experimento, el modo de autentificación ("Token, configurado"), y
  si un CA el bundle y un certificado de cliente están configurados; si el cliente es
  instalado es siempre dibujado. Un `problem` es un aviso por encima de las filas, worded como las
  palabras de servidor él. Qué el estado puede llevar, y por qué nunca lleva un secreto, es
  [siguiendo.md](tracking.md#reading-the-status).
- Conexiones de modelo (Integraciones) aguanta ninguna copia de la forma de conexión.  Cuenta
  las conexiones la página de Modelos  propio leer regresos, con cuántos no es poner arriba
  (`setup_state`), y enlaces a `/models`; las olas anfitrionas que URL como `modelsHref` y
  navigates a través de `onOpenModels`.
- El servidor lista cada `VISIONSET_JOB_*` variable bajo label a escasa, con su valor
  aquí, su default, el nombre de la variable, y un botón que copias el nombre. Cuándo el
  servidor rechaza un valor, los valores son withheld y la negativa está asomada en cambio.

### Los detalles de un proyecto

Los proyectos no son en Encuadres. El nombre y la descripción de un proyecto están editados en un diálogo,
Editar detalles…, de la carta propia del proyecto y de la carta de su fila en la lista de proyecto
(`ProjectDetailsDialog`).  Salva con `PATCH /projects/{id}` (`useUpdateProject`),
enviando sólo los campos que cambió — un trimmed nombre, una descripción como escrito, un emptied
uno siendo cómo él está aclarado. Salva está inutilizado hasta que algo cambiado y mientras el nombre
es espacio ; una negativa, como un nombre otros controles de proyecto, renders tan prosa bajo los
campos y mantiene qué estuvo escrito. Eliminando un proyecto es la carta  es Elimina….
`/settings/projects/:id`, la alocución los encuadres de un proyecto tuvieron, redirige al proyecto.

El desbordamiento es Rebautizar y Eliminar estancia donde  son; ambas superficies utilizan la misma mutación
y el mismo texto de negativa.

## El 401 está manejado una vez

`VisionSetDataProvider` Observa cada normalizado `unauthorized` respuesta del
puerto, incluyendo una ventaja directa o thumbnail petición, y llama el anfitrión
`onUnauthorized` una vez por dato de/autorización activa-activación de alcance - en esta aplicación, aquello aclara el
token. Cache Las suscripciones quedan un backstop más que el mecanismo único: el
cliente es un prop, así que una visita puede suministrar su propio, y un handler configurado en
la construcción es entonces sencillamente ausente para la aplicación entera.

Manejando él por pantalla falla en una manera concreta. Un token revocado mientras un annotator
tiene un trabajo productos abiertos un 401 de whichever fuegos de petición luego - normalmente un
de fondo refetch nadie está mirando en. Un por-control de pantalla dejaría aquella pantalla
que asoma un error y cada otra pantalla que asoma stale dato que  nunca refresh.

Retries Sigue: un 401 no es transitorio, y retrying uno es tres más peticiones con
un credential ya sabidos para ser malos.

## Cargando, vacío, error

```tsx
<Async query={projects} empty={{ title: "No projects yet", action: <Button>New project</Button> }}>
  {(page) => <ProjectTable rows={page.items} />}
</Async>
```

Las tres ramas una pantalla dada prisa skips es los `Async` escribe. Emptiness Es
optar-en y pidió: el default el predicado es el API  lista propia envelope
(`total === 0`) y nada más, porque un componente que adivinado sería incorrecto para
`dataset_stats`, cuyo zeroes es una respuesta real sobre un real dataset.

## Encuestando

`usePollingQuery` Para las operaciones que llegada en su horario propio - ingest, y
cualquier cosa más lanzado con un 202. El predicado está nombrado para el estado resuelto
más que para "mantener yendo", porque los estados terminales están enumerados en el ámbito
y el corriendo unos no son; un predicado escrito al revés silenciosamente mantiene
encuestar un estatal alguien añade más tarde.

## Dónde el API es

El envase reutilizable nunca lee `import.meta.env` - una biblioteca que  sólo podría
ser construido una manera. La aplicación decide `baseUrl` y lo entrega a `createOssDataClient`
cuándo  construye el cliente el envase reutilizable utilizará.

- Producción: `""`. `visionset server` Sirve el API en la raíz y el bundle en
  `/app`, así que una petición relativa ya aterriza encima lo.
- Desarrollo: `"/api"`, proxied por vite a `http://127.0.0.1:8000` (override con
  `VISIONSET_API`).

El componer stack añade un tercer caso que cambia nada aquí: nginx encima :8080 respuestas
`/api/` él y lo envía al API, así que la petición de la aplicación nunca logra vite
proxy. La aplicación es sin cambios cualquier manera -  pide su origen propio para `/api`, y
algo delante de él sabe donde el API es. Cuál es el punto  del prefijo.

El proxy más que CORS en el servidor, y el prefijo más que proxying el
API  rutas propias. CORS Pondría un middleware delante de cada respuesta en
producción también, y el coger-todo `Exception` handler vidas en
`ServerErrorMiddleware`, fuera del usuario middleware stack - así que un CORS la capa
no corrida en un 500 en todo caso. El prefijo existe porque el API posee la raíz: `/projects`
es ambos un reales endpoint y una ruta de cliente el BALNEARIO querrá.


## Selectors

Cada control unos paseos de prueba lleva un `data-testid`, y aquello es la póliza
más que un hábito. Tres suites depende encima él - el annotator  76 escenarios,
`ui-core`  pruebas de componente, y #59  ciclo de navegador - y las alternativas cada
fallar en su manera propia: un CSS la clase es el sistema de diseño  es para cambiar, y una serie
visible es la copia  es.

Las reglas:

- Nombrar la cosa, no el widget. `save`, `approve-${batch.name}`,
  `object-row-0` - nunca `primary-button-2`.
- Interpolate El identificador propio del ámbito cuándo un control repite:
  `class-${name}`, `release-${tag}`, `version-${n}`. Una prueba entonces lee la manera el
  producto hace.
- Estatal continúa en `data-*`, no en una clase. `data-active`, `data-selected`,
  `data-hidden`, `data-collapsed`. #50 movió una aserción de un literal
  `rgb(143, 211, 244)` para exactamente esta razón:  clavó el sistema de diseño más que
   el comportamiento, y  cogía más fuerte en el movimiento, porque un `data-` el atributo
  puede ser afirmado en cada fila inmediatamente.
- Funciones donde una función es la reclamación . `getByRole("dialog")`,
  `toHaveAccessibleName`, `aria-current` - si la aserción es aproximadamente accesibilidad,
  un `data-testid`  sería probar la cosa incorrecta.

## El ciclo de navegador

`pnpm --filter @visionset/app cycle` Carreras el producto entero contra un servidor real:
`visionset server` sirviendo el bundle construido fuera de `_static/`, el real API, el real
kernel, y no mocks anywhere. Token → Proyecto → schema → ingest → aprobar →
anotar → la llegada → completa → promover → publicar → verificar → descarga → de exportación.

 Es una prueba , intencionadamente: cada paso necesita el la salida de último un, y partiéndolo
 significaría cualquier diez signo-ins o compartido estatal que marcas la carga de orden-aguantando
e invisible. `test.step` Da el informando un multi-archivo de prueba habría comprado.

 Encontró tres vacíos que cada otro suite era structurally ciego a, porque
cada cual es aproximadamente una pantalla  efecto en otro:

1. Nada invalidó la lista de lote cuándo un ingest completado - único cuándo
    lanzó, antes del lote existe - así que un usuario quién ingested y entonces andado a la
   lista de lote no "vio Ningún lote todavía" sobre un lote que era allí mismo.
2. Nada empezado o completó un trabajo. `BatchService.complete` Residuos mientras un
   trabajo es excepcional y `JobService.complete` residuos mientras una ventaja es unsettled,
   así que un lote anotó enteramente en el navegador nunca podría dejar `in_annotation`.
3. Nada promovió un lote completado al tronco, así que una release podría sólo
   nunca ser publicado sobre un vacío dataset.

Cada cual es ahora poseído por la pantalla el ámbito dice lo posee, y el ciclo afirma todo
tres.

Es también el sitio único una ruta  callback el cableado está ejercitado en absoluto. El ciclo
utilizó para lograr el lote por andar atrás a través del proyecto después de un ingest -
`jobIdOf`  forma, el helper #160 eliminado para la misma razón - tan desde entonces #181 él
clics la carrera resuelta  propio Abierto en cambio, en el Añadir diálogo de imágenes. Eliminando el `onOpenBatch` prop en
`routes.tsx` hojas cada verde de prueba de la unidad y falla este paso.
