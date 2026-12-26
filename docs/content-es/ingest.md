# Ingesta

La ingesta incorpora archivos multimedia sin procesar a un proyecto como activos para anotar. Usa la
ingesta de directorios para imágenes fijas o escaneos de nubes de puntos. Para traer archivos con
etiquetas existentes, usa la [importación de datasets etiquetados](import.md).

`IngestService` lee una [fuente de directorio](sources.md) registrada, guarda cada archivo por hash
de contenido y registra los metadatos del decodificador. Una ejecución puede crear un
[lote](batches.md) en borrador o añadir activos a un borrador existente.

Un video entra de una de dos formas, y ambas terminan en la misma
[sesión de importación de video](#a-video-import-is-a-session-not-a-run). En el navegador, usa
**Add images**: el navegador decodifica el clip localmente y no necesita otro programa. En todas las
interfaces, una [ingesta de video en el servidor](#server-side-video-ingest) decodifica el clip con
el FFmpeg instalado en la máquina que ejecuta VisionSet. La [guía de interfaces](surfaces.md)
enumera los puntos de entrada.

Para entrenar sobre un clip con particiones honestas, impórtalo de cualquiera de las dos formas
(cada fotograma conserva su fuente, posición y marca de tiempo) y luego publica con
`visionset release publish --split 0.7,0.15,0.15 --group-by sequence --block-size N`, que mantiene
cada bloque de N fotogramas vecinos en una misma partición (consulta
[releases.md](releases.md#keeping-a-sequences-neighbours-together)). Los fotogramas extraídos fuera de
VisionSet e importados como imágenes fijas no llevan posición: importa cada tramo del clip con su
propio `--group-label` y publica, en cambio, con `--group-by group_label`.

El [ejemplo de ingesta ejecutable](../../examples/ingest_end_to_end.py) muestra el registro de un
directorio, la deduplicación y el reporte por archivo.

```python
source = sources.register_images(project.id, Path("~/dashcam/monday").expanduser())
result = ingest.ingest(source.id, batch_name="monday")

result.created  # assets new to this project
result.deduplicated  # items whose bytes the project already held
result.failures  # entries with a reported issue
result.failed  # entries that produced no asset
```

## `IngestService` no sabe qué es un video

Lee un origen que *este proceso puede abrir*: un directorio de imágenes fijas, y nada más. Una
fuente `VIDEO` es un comprobante de fotogramas que un cliente ya materializó, y si se le apunta a
una, este servicio no tiene nada que leer; aquí no hay ninguna bifurcación por `SourceKind`, ni un
`register_video` junto a `register_images` entre los cuales despachar (consulta
[sources.md](sources.md) para saber por qué ese segundo método de registro desapareció en vez de
quedar simplemente sin uso). Un clip del lado del servidor lo lee `VideoIngestService`, un cliente
de la sesión de importación de video; consulta
[Ingesta de video en el servidor](#server-side-video-ingest).

## La identidad es el contenido; el origen es la procedencia

Un activo **es** sus bytes: `content_hash` es el SHA-256 del archivo, y los mismos bytes importados
dos veces son un solo activo sobre un solo blob. `uq_asset_project_content_hash` es el índice que
sostiene esa regla. Es por proyecto, no global: dos proyectos que importan una misma fotografía son
dos activos que comparten un blob, y eso es justo lo que hace de `project_id` el padre del activo.

`source_id`, `frame_index`, `frame_timestamp` y `group_label` son otro tipo de dato. Registran dónde
se vieron los bytes por **primera** vez, y un segundo avistamiento nunca los reescribe: la regla que
`Source.registered_at` ya sigue. Una imagen en dos carpetas registradas conserva la ruta de la
primera carpeta en su `uri` y el ID de la primera fuente en su origen, porque la alternativa es un
activo cuyo origen registrado depende de cuál ingesta se ejecutó al final.

La consecuencia deliberada: un activo registra **un** origen, y un duplicado entre dos fuentes
pierde el segundo. La importación de video es la excepción que conserva cada posición: cada
fotograma confirmado escribe un `FrameOccurrence`, `(source_id, position, timestamp, asset_id)`,
único en `(source_id, position)`; así, dos posiciones de la cuadrícula que decodifican a los mismos
bytes son dos apariciones de un solo activo, y una segunda importación de un clip es una segunda
fuente con sus propias apariciones. Los huecos y los rangos no seleccionados son posiciones
ausentes. La membresía a un lote sigue siendo por activo.

El `calibration` de un activo no es identidad ni procedencia: es una sustitución opcional de la
cámara de su fuente, declarada a posteriori y reemplazable, o eliminable, hasta que se dibuje una
etiqueta 3D con ella. Es la única forma en que una calibración llega a un activo importado, que no
tiene `source_id`; consulta [sources.md](sources.md#camera-calibration).

Volver a ejecutar una ingesta, por lo tanto, no es un error ni una operación nula que convenga
evitar: no crea nada, reporta cada elemento como deduplicado, y es la forma de poner al día una
carpeta que creció en tres archivos. Una ejecución cuyos activos ya están todos en algún lote **no
crea ningún lote** (un segundo borrador sobre los mismos activos es trabajo que nadie pidió), a
menos que quien llama haya nombrado o señalado uno; una ejecución que no leyó nada nunca crea uno.
Su tarea se completa con `batch_id` nulo. Un activo que no está en ningún lote (nuevo, o guardado
por una ejecución interrumpida antes de llegar a su lote) sí recibe uno, así que volver a ejecutar
repara esa ejecución.

## Qué hace la ingesta de un directorio de imágenes

Se lee cada archivo del **nivel superior**, en orden de nombre de archivo, decodificado por
`ImageProcessor.stills`: todo lo que Pillow lee, normalizado a JPEG/PNG. `uri` es la ruta absoluta
del archivo, o `/path/anim.gif#frame=3` para un fotograma de animación descompuesta, que es además
el único caso en que `frame_index`/`frame_timestamp` se definen en una ingesta de imágenes fijas.
Un daño genera una línea de reporte por archivo: el archivo se rechaza completo y la ejecución
continúa.
El `kind` de una línea de reporte es `unsupported` (no es una imagen; el motivo de un video remite a
la importación en el navegador o a la ingesta de video de un solo archivo), `corrupt` (una imagen
que no se decodifica), `unreadable` (el sistema operativo no quiso abrirlo) o `skipped` (no es un
archivo regular). En cambio, un directorio que este proceso no puede listar ni recorrer hace fallar
la ejecución. Un archivo cuyos bytes repiten los de otro ya leído en la ejecución es un solo activo,
contado como deduplicado.

Un enlace simbólico cuyo destino queda fuera del directorio que se está leyendo se marca `skipped`
sin leerlo, así que un enlace no puede traer un archivo de otra parte de la máquina; un directorio
compuesto solo de esos enlaces no importa nada. Un enlace que permanece dentro del directorio se lee
como antes.

Los subdirectorios se pasan por alto y se reportan como `skipped`. La recursión no es una opción por
ejecución, sino una pregunta sobre *qué es la fuente* ("la misma fuente produce los mismos
activos"), así que corresponde a un futuro `register_images(..., recursive=True)` y no a este lugar,
donde cambiaría en silencio lo que significa una fuente ya registrada. Tampoco hay filtro por
sufijo: un `notes.txt` se reporta como no admitido en vez de omitirse, porque adivinar qué archivos
quería ofrecer un operador es una política que el kernel estaría inventando.

## Qué hace la ingesta de un directorio de nubes de puntos

El mismo recorrido sobre el mismo nivel superior, en orden de nombre de archivo, pero cada archivo
lo lee `PointCloudProcessor` (consulta [media.md](media.md#point-cloud-scans)): un escaneo PCD o PLY
es un activo `point_cloud`, cuyo `uri` es su ruta y cuyo `point_cloud` contiene lo que halló el
sondeo. El escaneo se decodifica completo antes de guardar sus bytes, así que un archivo rechazado
no deja blob ni activo. Una imagen fija en el directorio se reporta como `unsupported`, igual que un
`notes.txt`; un escaneo con datos truncados, o en el que ningún punto es finito, es
`corrupt`. La vista previa se dibuja desde arriba en el sistema de coordenadas que declara la
fuente.

El navegador registra una fuente así mediante carga: los archivos `.pcd` y `.ply` soltados en la
pantalla de ingesta van a `POST /projects/{id}/sources/point-clouds` con el sistema de coordenadas
que eligió la persona, y la ejecución que sigue es esta; consulta
[En el navegador](#in-the-browser).

## Pedir una ejecución y realizarla son dos llamadas

```python
job = ingest.enqueue(source.id, batch_name="monday")  # refuses now, reads nothing
result = ingest.resume(job.id)  # does the work
```

`ingest(...)` es la composición de esas dos, y nada más. La división existe porque quien no puede
esperar (la [API REST](api.md), y algún día una cola) necesita la **fila antes del trabajo**: el ID
que devuelve tiene que nombrar algo que la siguiente solicitud pueda encontrar. Todo rechazo que
`enqueue` puede emitir lo emite antes de la inserción, así que un lanzamiento que falla no deja
ninguna tarea y uno que tiene éxito deja una que ya se puede sondear.

`resume` es lo que retoma una tarea `pending`, y por eso `pending → running` estuvo en la tabla de
transiciones desde el principio. `resumable(job_id)` es la misma verificación previa amable sin el
trabajo, para quien ejecuta la segunda mitad en otra parte y necesita el rechazo en su propio hilo:
un lanzamiento que respondiera «aceptado» y solo descubriera en un worker que la tarea ya estaba
`completed` no daría a nadie forma de distinguir una repetición de una operación nula.

Nada aquí decide *cuándo* se ejecuta la segunda mitad. Eso deliberadamente no es asunto del kernel:
la API encola el trabajo en el ejecutor integrado (`docs/content/background-jobs.md`), la CLI
simplemente llama a `ingest`, y ninguno de los dos arreglos es visible en este módulo.

**Por lo tanto, una ingesta tiene dos filas**: la `ingest_job` de la que trata este documento, que
es el registro de dominio y lo que un cliente sondea, y una `job` genérica que registra la
*ejecución*. La duplicación es transitoria y conocida: unificarlas es una migración con su propia
discusión sobre el contrato de la API pública, y hasta entonces el progreso de una ingesta se queda
aquí.

## La ejecución tiene un ciclo de vida, y es una tabla

`INGEST_TRANSITIONS` en `domain/ingest.py` es la totalidad de lo que es legal. `IngestService` la
consulta a través de `require_move`; nada la repite.

```
pending ──▶ running ──▶ completed
   │           │
   └────────▶ failed ──▶ running        (resume)
```

Una tarea se crea `pending` y quien toma el trabajo la pasa a `running`. A través de `ingest(...)`
ambas cosas son la misma llamada y el estado termina en microsegundos; a través de `enqueue` +
`resume` no lo son, y una fila `pending` es una ejecución que alguien pidió y que no ha comenzado.
Por eso el estado se definió antes de que algo dejara uno atrás: añadirlo después habría implicado
cambiar lo que significa una fila guardada.

**`failed → running` es la única arista hacia atrás en este kernel**, y el argumento contra reabrir
un [lote](batches.md) no se traslada aquí. Un lote fija una versión del esquema al aprobarse y sus
tareas ya están cortadas contra esa versión fijada, así que descongelarlo invalidaría trabajo ya
hecho. Nada queda fijado contra una ejecución de ingesta. Es un registro de trabajo, no un artefacto
con dependientes; por eso reanudar es la misma unidad de trabajo que continúa, en la misma fila. Una
segunda fila por intento bifurcaría `batch_id` y convertiría `IngestService.list` en una lista de
reintentos.

**`running → running` falta a propósito**, así que una ejecución atascada en `running` no se puede
reanudar. Ese estado corresponde a un proceso que murió sin reportar nada (un kill, un corte de
energía), no a un fallo que alguien pueda leer. El remedio ya existe (volver a importar la fuente,
lo cual no crea nada) y deja la fila atascada como la única evidencia que dejó la caída.

Una **interrupción a la que el proceso sobrevive** es el otro caso: Ctrl-C (`KeyboardInterrupt`) o
un `SystemExit` que se propaga a través de una ejecución. La ejecución se registra como `failed`
antes de que salga la excepción, con los contadores donde se detuvo, así que `resume` la retoma. La
CLI retiene los Ctrl-C adicionales hasta que termina esa escritura, lo que evita que una
interrupción repetida deje una fila en `running`.

## Progreso que quien llama puede sondear

`processed` y `total` se escriben en la fila **mientras avanza la ejecución**, así que
`IngestService.get(job_id)` responde «dónde está ahora» y no «dónde terminó». Eso es lo que devuelve
`GET /ingest-jobs/{id}` y lo que sondea el [diálogo Add images](#in-the-browser); nada de ello
depende de estar en el mismo proceso.

| | qué significa |
| --- | --- |
| `processed` | elementos atendidos: decodificados y guardados, o reportados como ilegibles |
| `total` | elementos que ofreció el directorio |

Un directorio se puede listar, así que `total` se declara antes del primer archivo: uno vacío
registra `0 of 0` en lugar de nada. Es brevemente `NULL` en el momento en que comienza una ejecución
(o una reanudación), antes de que ocurra el listado; nada fuera de este servicio observa ese
instante. El progreso de una importación de video es otro par en otra fila (`expected_frame_count` y
`received_frame_count` en el propio `VideoImport`, ya que no hay listado del cual tomar un conteo);
consulta ["Una importación de video es una sesión, no una
ejecución"](#a-video-import-is-a-session-not-a-run).

El contador se escribe **una vez por elemento**, no con una cadencia. Un intervalo adecuado para
cinco archivos y uno adecuado para cincuenta mil son números distintos, y este servicio no puede
saber cuál tiene delante; el costo de no elegir es una confirmación pequeña junto a una
decodificación y un hash que cuestan un orden de magnitud más.

## Reanudar una ejecución fallida

`IngestService.resume(job_id)` vuelve a ejecutar una tarea fallida en su propia fila, hacia el lote
al que iba dirigido el primer intento. Califica lo que la tabla diga que puede llegar a `running`:
`failed`, y también `pending`, que una ejecución síncrona nunca deja atrás pero una encolada sí.
Una tarea `completed` o `running` se rechaza con un `InvalidTransition` ordinario y no con un error
propio.

Es una **repetición, no una omisión**. No hay registro por archivo de lo que logró el intento
anterior, y no hace falta: los blobs se direccionan por contenido y los activos se deduplican por
contenido, así que releer toda la fuente no crea nada que ya hubiera creado. El costo es volver a
calcular el hash de lo ya guardado; lo que se obtiene es que reanudar no tiene un segundo camino de
código en el que equivocarse.

Los contadores, el reporte por archivo y el `error` fatal se reinician al comenzar el intento, así
que describen la ejecución que alguien está observando y no la que falló. Una ejecución que *falló*
los conserva exactamente donde se detuvieron, que es lo primero que quiere quien lee un fallo.

`batch_name` es una columna solo por esta razón: una ejecución que murió durante la decodificación
no llegó a ningún lote, así que sin ella una ejecución reanudada recurriría a nombrar el lote según
la carpeta de origen y perdería en silencio el nombre que pidió quien llamó.

## Cuatro transacciones, y la parte media de la ejecución no está en ninguna

1. Resolver la fuente, decidir el lote de destino e insertar el `IngestJob` como `running`.
2. **Sin transacción.** Decodificar, calcular el hash y hacer `BlobStore.put` de cada elemento.
3. Escribir las filas de activos, reutilizando el contenido que el proyecto ya tenga.
4. Ponerlos en el lote (mediante `BatchService`) y marcar la tarea como `completed`.

Luego, y solo después de que el último bloque ha terminado, `IngestCompleted` va al bus: la regla
que sigue todo emisor de este kernel.

El paso 2 está fuera de una transacción porque decodificar es una pasada de Pillow sobre miles de
archivos, y mantener abierta una transacción de escritura durante ella es la forma en que un almacén
SQLite de un solo escritor empieza a hacer que todos los demás escritores agoten su `busy_timeout` y
fallen con `WorkspaceBusy`. Las escrituras de blobs también quedan fuera, antes de que exista
ninguna fila: `BlobStore.put` no es transaccional y un rollback no puede deshacerlo; pero un blob al
que nada apunta es inofensivo (direccionado por contenido, compartido, nunca se elimina), mientras
que una fila que nombra bytes que nunca se guardaron no lo es.

Las escrituras de progreso que ocurren *entre* elementos no son una contradicción. Cada una es un
`UPDATE` que se abre y se confirma mientras no se está decodificando nada; la advertencia sobre el
escritor único se refiere a una transacción mantenida **durante** la decodificación, no a la
existencia de escrituras en esa fase.

La consecuencia honesta, dicha y no oculta: un proceso terminado a la fuerza entre transacciones puede
dejar activos en el proyecto sin lote y una tarea atascada en `running` (una interrupción que el proceso
puede ver, como Ctrl-C, deja la fila en `failed`). Para encontrarlo está el registro de la tarea, y
volver a importar la fuente es lo que lo arregla; consulta arriba el ciclo de vida para saber por
qué ese es el remedio y no una reanudación.

Dentro de una ejecución, cada archivo se **sondea antes de guardarse**, así que un archivo que va a
ser rechazado nunca deja un blob.

### Qué deja una ejecución que falla a la mitad

Un rechazo por archivo nunca hace fallar la ejecución: la tarea termina `completed`, su lote
contiene exactamente los archivos que se decodificaron, y cada archivo rechazado es una línea en
`failures` con su tipo. Solo un fallo que no sea de un archivo (la máquina, el almacén, el
directorio de origen) hace fallar la tarea, y lo que deja depende del paso que interrumpe. Los
contadores y el reporte por archivo quedan donde se detuvo la ejecución en todos los casos.

| Interrumpida en | Qué queda | Qué hace una reanudación o repetición |
| --- | --- | --- |
| paso 2, la decodificación | blobs de los archivos leídos hasta entonces, que ninguna fila nombra; ninguna fila de activo, ningún lote | vuelve a leer toda la fuente, escribe cada activo una vez y los agrupa en el lote; esos blobs quedan entonces nombrados |
| entre los pasos 3 y 4 | filas de activos sin lote | los pone en un lote, porque un activo sin lote hace que la ejecución cree uno |
| paso 4, después de escribir el lote | los activos en su lote y una tarea `failed` cuyo `batch_id` es NULL | completa la tarea sin apuntarla a ese lote; una ejecución con un `batch_name` crea un segundo lote en borrador con ese nombre sobre los mismos activos |

Ninguna fila nombra jamás bytes que no se guardaron, y ninguna ejecución fallida deja un activo que
una reanudación o repetición de la misma fuente no ponga en un lote.

## El fallo se divide por remedio, no por gravedad

Un archivo que no es una imagen, o cuyos bytes no se decodifican, se *reporta*: un `IngestFailure`
con el nombre del elemento, el motivo y cuál de los dos casos fue. La ejecución continúa, porque un
operador con cinco mil archivos necesita los otros cuatro mil novecientos. El nombre y el motivo se
mantienen separados para que un reporte se muestre como tabla y no como lista de oraciones, e
`IngestFailureKind` existe para que se pueda **agrupar**: la pérdida real de datos no debe quedar
enterrada bajo el ruido habitual del operador.

El reporte está en la fila además de en el valor de retorno, escrito mientras avanza la ejecución y
no al final: un reporte que solo apareciera al terminar la ejecución sería invisible exactamente
mientras es de interés.

Antes había un tercer fallo (`partial`, para un clip cuya cola se agotaba a mitad de la extracción,
guardado junto con `frames_produced` y `frames_expected_estimate`), y desapareció junto con el
decodificador del lado del servidor que lo producía. `IngestFailureKind` tiene ahora dos miembros,
ambos una pérdida total del único archivo que nombran, porque dentro de este servicio no se ejecuta
ninguna decodificación. Un clip que se detiene *a la mitad* es una sesión de importación de video
abortada, no un fallo de esta tabla: consulta la siguiente sección.

## Una importación de video detenida a la mitad deja una sesión, no un lote parcial

El problema `#452` que esta página describía (qué reportar cuando un clip solo se decodifica a
medias) ya no llega a `IngestService`, porque nada aquí decodifica un clip. Aparece en cambio como
una sesión incompleta de `VideoImportService`: un cliente que cierra su pestaña, un navegador que se
cae a mitad de la materialización, una decodificación que un `VideoRefusal` detuvo antes de tiempo.
(Una ingesta del lado del servidor aborta su propia sesión ante cualquier fallo, así que nunca deja
una.) Nada de eso pone un activo en ningún sitio. `commit` rechaza con `VIDEO_IMPORT_INCOMPLETE`
hasta que hayan llegado todos los ordinales esperados, así que el estado honesto de una importación
interrumpida es una sesión en `open`, que contiene los fotogramas que haya logrado y exactamente
cero activos: no ocho imágenes en un lote y una línea de reporte que explique las otras doce.
Consulta ["Una importación de video es una sesión, no una
ejecución"](#a-video-import-is-a-session-not-a-run).

## Una vista previa por activo, y puede fallar

Cada elemento recibe además una miniatura, direccionada por contenido junto a él y nombrada por
`asset.thumbnail_hash`. La galería de M5 es la razón: dibujar una cuadrícula de cientos de mosaicos
decodificando imágenes a resolución completa en cada solicitud es el diseño equivocado, y aquí el
costo se amortiza naturalmente, donde los bytes ya están abiertos y decodificados una vez.

**Un hash de miniatura es una clave de caché, no una identidad.** No está en ningún manifiesto de
release, `ReleaseService.verify` nunca lo recalcula, y dos máquinas pueden tener legítimamente
bytes de vista previa distintos para una misma imagen;
[media.md](media.md) explica el argumento de determinismo. Perder todos los blobs de miniaturas solo
cuesta el tiempo de volver a generarlas.

Todo lo demás se desprende de esa frase.

**Una vista previa que no se puede generar no es un `IngestFailure`.** Ese error significa «este
archivo no llegó a ser un activo, así que corrige el archivo»; aquí el activo existe, sus bytes
están guardados y no se perdió nada. Así que el hash queda en NULL y la ejecución continúa sin
ninguna entrada en el reporte. Ponerlo allí le diría a un operador que se perdieron datos cuando no
fue así, y enterraría la pérdida real debajo. El NULL *es* el registro, y por eso no se escribe nada
en los logs: es exactamente lo que busca el relleno retroactivo.

**Los fotogramas también reciben vistas previas, solo que no desde aquí.** `VideoImportService`
genera su propia miniatura para cada fotograma al prepararlo, con el mismo
`ImageProcessor.thumbnail` y en el mismo `asset.thumbnail_hash` que describe esta sección; consulta
su propio docstring. Es un segundo punto de llamada para la regla idéntica y no una bifurcación
dentro de este: una galería con mosaicos para imágenes fijas y huecos para fotogramas sería el peor
resultado, sin importar qué servicio haya puesto el activo allí.

**Un solo lado máximo, una sola caché.** `DEFAULT_THUMBNAIL_MAX_EDGE` está fijado en el puerto y no
es un parámetro de la ingesta ni del relleno retroactivo. Un lado máximo por llamada bifurcaría la
caché en variantes que nada puede distinguir a partir de un hash, y la columna contiene un solo puntero.

**A un activo deduplicado se le rellena su NULL, y un valor nunca se reemplaza.** Los campos de
origen registran el primer avistamiento y nunca se reescriben; una vista previa no es procedencia,
así que rellenar una vacía a partir de quien primero tuvo los bytes no es una reescritura. Eso es lo
que hace que volver a importar una fuente baste para dar vistas previas a los activos escritos antes
de que existiera la caché.

### El relleno retroactivo

`IngestService.backfill_thumbnails(project_id)` genera una vista previa para cada activo de un
proyecto que no la tenga: el remedio para las tres cosas que un NULL puede significar, e
idempotente, así que una segunda pasada sobre un proyecto sano no examina nada. Lee los activos por
proyecto, no por fuente, así que un fotograma confirmado por una importación de video se pone al día
exactamente en la misma pasada que una imagen fija traída por una ingesta.

Lee el **blob**, nunca `asset.uri`: esa ruta puede haber desaparecido, cambiado de nombre o estar en
otra máquina, mientras que `blob_store.get(asset.content_hash)` es lo que el workspace realmente
contiene.

Tres fases, y la generación no está en ninguna de ellas: la misma regla que en una ejecución. La
primera transacción recopila ID y hashes, la generación ocurre fuera de cualquier transacción, y la
última vuelve a leer cada activo antes de escribir para no pisar una vista previa que una ingesta
haya rellenado mientras tanto.

Reporta en lugar de lanzar excepciones, en los términos de `ReleaseService.verify`: quien repara un
workspace dañado necesita la lista, y un activo cuya vista previa nadie puede generar no debe hacer
que se abandonen los otros cinco mil. `ThumbnailBackfill` separa `missing` (el blob
de contenido desapareció: un daño que una
pasada de vistas previas no puede reparar) de `unreadable` (los bytes están ahí y no se
decodifican). El segundo reutiliza `IngestFailure` porque la división `UNSUPPORTED`/`CORRUPT` dice
exactamente lo correcto sobre bytes guardados; el primero no, porque `IngestFailureKind` responde
«qué tiene este archivo» y un blob que no está no es un archivo.

Un relleno retroactivo no tiene fila `IngestJob`. Las llamadas del SDK, la CLI y MCP ejecutan la
pasada en línea y devuelven el reporte al terminar. Por REST,
`POST /projects/{id}/thumbnail-backfill-jobs` lo encola como una
[tarea en segundo plano](background-jobs.md) `assets.backfill_thumbnails`, cuyo estado se puede
sondear y cuyo resultado es el mismo reporte. La tarea no cuenta nada mientras se ejecuta, así que
no muestra progreso sobre los activos.

En la terminal es `visionset backfill-thumbnails --project P`; su reporte es el `ThumbnailBackfill`
anterior, impreso como conteos en stderr con los archivos ilegibles en una tabla.

## El lote de destino

Sin `batch_id`, la ejecución crea un borrador con el nombre `batch_name` o, en su defecto, según la
propia carpeta de la fuente. Con él, ese lote debe seguir siendo un borrador; esto se verifica
**antes** de decodificar nada, porque descubrirlo después significaría descubrirlo tras el trabajo.

La membresía abarca todo lo que la ejecución importó, incluidos los activos deduplicados: un
duplicado no es un dato nuevo, pero es parte de lo que se le pidió reunir a la ejecución. El orden
es el de la ingesta, que para un directorio es el de los nombres de archivo. El lote de una
importación de video es otra historia (se construye una vez, en `commit`, en orden ordinal de
fotograma), y es `VideoImportService.commit` quien lo crea o reutiliza, nunca este servicio;
consulta más adelante. Acepta el mismo par, `batch_id` o `batch_name`, con la misma regla, y los
verifica en `start` por la misma razón por la que este servicio los verifica en `enqueue`.

`group_label` declara la ejecución como un solo grupo de captura y se escribe en cada activo que la
ejecución crea; un activo que el proyecto ya tenía conserva el suyo. Se rechaza en `enqueue` cuando
no es un nombre válido, y se guarda en la tarea junto a `batch_name`, así que una ejecución
reanudada escribe la misma etiqueta. Consulta
[sources.md](sources.md#declaring-a-capture-group).

## En la terminal

```bash
BATCH=$(visionset ingest ./incoming --project road-signs --batch-name day-one)
```

`visionset ingest` acepta un directorio de imágenes fijas, o de escaneos de nubes de puntos con
`--point-clouds`, o un archivo de video regular, que decodifica con FFmpeg; consulta
[Ingesta de video en el servidor](#server-side-video-ingest). Si se le apunta a cualquier otra cosa
(una ruta inexistente, una URL, un FIFO), rechaza en lugar de adivinar. Un video encontrado *dentro*
de un directorio no se decodifica allí; se reporta como `unsupported`, y el motivo indica importar
el clip por separado.

Esos rechazos son errores de uso (salida 2) y se producen antes de registrar nada.

`--point-clouds FRAME` lee en cambio el directorio como escaneos de nubes de puntos, lo registra con
`register_point_clouds` y declara el sistema de coordenadas: `lidar_flu`, `camera_rdf` o
`lidar_rfu`:

```bash
BATCH=$(visionset ingest ./sweeps --project road-signs --point-clouds lidar_flu)
```

Es el único comando de la CLI que consiste en dos llamadas al SDK (`register_images` y luego
`ingest`), y su módulo lo dice. Ambas se pueden repetir sin riesgo: `register_images` es idempotente
sobre el directorio, y el direccionamiento por contenido hace que una segunda ejecución no cree nada
que la primera ya haya creado.

El ID del lote va solo a stdout, así que `BATCH=$(visionset ingest …)` es todo el modismo. El
reporte por archivo va a stderr, una línea por archivo rechazado, de modo que un stdout redirigido
sigue siendo un solo ID.

**La ejecución es síncrona, y la CLI nunca llama a `enqueue`.** Una tarea encolada necesita un
worker que la tome, y un proceso de CLI no tiene ninguno: una tarea desacoplada simplemente nunca se
ejecutaría. Para sondear está el servidor: `visionset server` y luego `GET /ingest-jobs/{id}`.

**Interrumpir con Ctrl-C la ejecución de una carpeta registra la tarea como `failed`, y no existe
`--resume`.** El primer Ctrl-C interrumpe la lectura y el kernel cierra la fila; los siguientes se
retienen hasta que lo haya hecho, y el comando sale con 1. El remedio no necesita vocabulario nuevo:
vuelve a ejecutar la misma línea. El registro encuentra la misma fuente, `enqueue` no consulta otras
tareas y el direccionamiento por contenido hace que la nueva ejecución no cree nada que la anterior
ya haya creado. La fila `failed` permanece, y `POST /ingest-jobs/{id}/resume` en un servidor también
la retoma. Solo un proceso terminado a la fuerza deja una fila en `running`, que nada reanuda.

## Por HTTP

La parte de la [API](api.md) para directorios es `enqueue` y `resume` con un worker entre ambos:

```
POST /projects/{id}/sources/images        multipart: the files + an optional name → 201 SourceOut
POST /projects/{id}/sources/point-clouds  the same + a required frame             → 201 SourceOut
POST /sources/{id}/ingest-jobs                                                    → 202 IngestJobOut
GET  /ingest-jobs/{id}                                                            → 200 IngestJobOut
GET  /batches/{id}/assets                                                         → 200 the assets
```

El lanzamiento llama a `enqueue` en el hilo de la solicitud y entrega la tarea `pending` a un
**único worker en segundo plano**: uno solo, para que las ejecuciones se serialicen contra un
almacén de un solo escritor en vez de competir entre sí. Lo que eso le da a quien *lee* es aquello
para lo que existe [la postura de concurrencia de #80](workspaces.md): un cliente que sondea
mientras el worker mantiene una transacción de escritura lee a través de WAL en lugar de esperarla.

**Dónde aparece un rechazo depende de cuándo se puede saber.** Una fuente desconocida o un nombre de
lote en blanco se rechazan de forma síncrona, con un 404 o un 422: el lanzamiento nunca devuelve 202
apuntando a una fila de tarea que nadie escribió. Todo lo posterior está en la tarea: `state` pasa a
`failed` y `error` lleva la causa, mientras que los elementos ilegibles individuales quedan en
`failures` y no hacen fallar la ejecución. Es la misma división que este servicio ya hace; HTTP solo
cambia dónde la lees.

El registro por HTTP es **solo mediante carga**, y los bytes se preparan direccionados por
contenido; consulta [sources.md](sources.md). Aquí no hay ruta de video:
`POST /projects/{id}/sources/video` desapareció, y una fuente `VIDEO` la abre un router
completamente distinto, `video-imports`, o `POST /projects/{id}/video-ingests` para un clip que
decodifica el servidor; consulta [Ingesta de video en el servidor](#server-side-video-ingest), la
siguiente sección y [api.md](api.md).

`batch_id` en el cuerpo del lanzamiento es la forma en que una segunda fuente se une al lote de la
primera, y tuvo que esperar a que los lotes tuvieran endpoints. La objeción nunca fue la función:
era que un rechazo no debe dejar a quien llama con un 202 que apunta a una fila de tarea que nadie
escribió. No ocurre: `enqueue` resuelve el lote en la misma transacción que inserta la tarea, así
que un lote desconocido es un **404** y uno que ya pasó de `draft` es un
**409 `BATCH_NOT_EDITABLE`**, ambos respondidos en la solicitud que los pidió. Consulta
[batches.md](batches.md).

## Lo que deliberadamente todavía no está aquí

- **Sin planificador.** `enqueue` y `resume` son dos llamadas; nada en el kernel decide cuándo se
  ejecuta la segunda. La API aporta un worker en segundo plano, la CLI aporta el hilo que llama, y
  una cola sería un tercer arreglo que ninguna de las dos notaría.
- **Sin historial entre intentos.** El reporte y los contadores describen el intento actual. Una
  ejecución reanudada los sobrescribe, y un registro de cada intento sería su propia tabla.

## Ingesta de video en el servidor

Un clip se puede decodificar en la máquina que ejecuta VisionSet, desde la CLI, MCP, REST o el SDK.
El decodificador es el FFmpeg del propio sistema, ejecutado como un programa aparte; la regla y sus
razones están en
[un decodificador en el servidor es un programa opcional del sistema](architecture/decisions/a-server-decoder-is-an-optional-system-program.md).

**Navegador o servidor.** La importación en el navegador descrita arriba sigue siendo un flujo de
trabajo completo y compatible, y no necesita FFmpeg: el clip nunca sale de la máquina de la persona. Usa la
ingesta en el servidor cuando no haya un navegador en el proceso (un script, un agente, una máquina
sin interfaz gráfica) o cuando el clip ya esté en el servidor.

**Se requiere FFmpeg 6.1 o posterior, y es opcional.** VisionSet nunca lo incluye ni lo instala. Se
busca en `PATH` o en las rutas de `VISIONSET_FFMPEG` y `VISIONSET_FFPROBE`. Cuando falta o es
demasiado antiguo, la ingesta se rechaza con `VIDEO_DECODER_UNAVAILABLE` (HTTP 500) antes de
escribir nada, y el mensaje nombra lo que falta, cómo instalarlo y las dos variables. Un archivo que
FFmpeg no puede leer como clip es `VIDEO_NOT_DECODABLE` (422). Una decodificación que falla a la
mitad, o que excede su límite de tiempo, es `VIDEO_DECODE_FAILED` (422) y la importación se aborta.

**La misma sesión que el navegador.** Todas las interfaces inician una [sesión de importación de
video](#a-video-import-is-a-session-not-a-run), añaden los fotogramas y confirman, con los mismos
límites y la misma cuadrícula: el fotograma `k` es el último fotograma presentado hasta `k / fps`
segundos después del primero. Cualquier fallo o cancelación aborta la sesión, así
que nada llega al proyecto. La cadena de compilación del decodificador se registra como el
`materializer` de la fuente, por ejemplo
`ffmpeg/<version>;select=fps-up;scale=bicubic;qscale=2;threads=1;pix=yuvj420p;bitexact`.

### Fotogramas compartidos con fuentes anteriores

Importar un clip otra vez, o a otra frecuencia, crea una fuente nueva cada vez; los bytes de
fotogramas idénticos siguen guardándose una sola vez por proyecto, así que las apariciones de
fotogramas de la nueva fuente apuntan a algunos activos que una fuente anterior ya contiene. Tras
una confirmación exitosa, el resultado lo indica en `overlap`:

| Campo | Significado |
| --- | --- |
| `occurrences` | Posiciones que contiene esta fuente. |
| `distinct_assets` | Las imágenes distintas a las que se decodificaron esas posiciones. Una toma estática que se decodifica diez veces a una imagen es un activo, así que `occurrences - distinct_assets` (`repeated_within_source`) es repetición dentro de la fuente, no solapamiento. |
| `already_in_project` | Activos distintos que una fuente anterior de cualquier tipo guardó primero, incluidas las imágenes fijas. |
| `shared_assets` | Activos distintos de los que al menos otra **fuente de secuencia** del mismo proyecto también contiene una posición. |
| `shared_fraction` | `shared_assets / distinct_assets`. |
| `source_count`, `sources`, `omitted_sources` | Las fuentes que se solapan: se nombran como máximo cinco (`source_id`, `name`, `shared_assets`), las que más comparten primero, y el resto solo se cuenta. |

Esto es una lectura de las apariciones que la confirmación acaba de escribir, así que el clip se
decodifica una vez y una confirmación repetida responde con el mismo reporte. Es simétrico: cuando una
importación posterior se solapa con una fuente anterior, la anterior reporta lo mismo compartido a
partir de entonces. Solo mira dentro del proyecto, así que los bytes idénticos de otro proyecto son
activos distintos y no aparece ningún nombre de otro proyecto.

Un fotograma compartido no afirma que dos clips sean el mismo video. Dos extracciones de un clip
pueden compartir unos pocos fotogramas o ninguno, y dos clips distintos pueden compartir unos pocos.
Nada se fusiona, reutiliza, renumera ni elimina, y los lotes anteriores quedan como están; distintas
extracciones de un mismo video son un flujo de trabajo legítimo, así que el reporte es información,
no un rechazo. La razón por la que vale la pena leerlo es la partición de la release: bytes
idénticos que abarcan dos bloques de secuencia ponen esos bloques en una misma partición, lo que
puede alejar las particiones de las fracciones pedidas. Consulta [Evitar que los vecinos de una
secuencia queden en particiones distintas](releases.md#keeping-a-sequences-neighbours-together) y previsualiza el resultado con
[`release split-preview`](releases.md#previewing-a-split) antes de publicar.

Una importación cancelada o fallida no confirma nada y no lleva reporte (`overlap` es `null` cuando
está `cancelled`). La pantalla de importación de video del navegador confirma mediante
`POST /video-imports/{import_id}/commit`, que responde con el lote como antes y no tiene campo
`overlap`; el reporte de su fuente está disponible a través del SDK como
`SourceService.overlap(source_id)`.

### Opciones

El significado es el mismo en todas partes; la forma de escribirlo, no.

| | CLI | MCP `ingest` | REST | SDK |
| --- | --- | --- | --- | --- |
| Clip | la ruta de un archivo regular | la ruta de un archivo de video | parte `file` de una carga multipart | una ruta |
| Fotogramas por segundo (predeterminado 1.0) | `--fps` | `fps` | `fps` | `extraction_fps` |
| Inicio de la ventana, segundos | `--start-seconds` | `start_seconds` | `start_seconds` | `start_seconds` |
| Fin de la ventana, segundos (predeterminado: el final del clip) | `--end-seconds` | `end_seconds` | `end_seconds` | `end_seconds` |
| Rangos, segundos (varios; en lugar de una ventana) | `--range START:END`, repetible | `ranges` | `ranges` | `ranges` |
| Cantidad exacta en un rango | `--range START:END@N` | `ranges[].count` | `ranges[].count` | `CountedRange` |
| Cantidad exacta en todo el clip | `--count N` | `sample_count` | `sample_count` | `sample_count` |
| Escala, porcentaje 1-100 (predeterminado 100) | `--scale` | `scale` | `scale` | `scale_percent` |
| Nombre de lote y etiqueta de grupo | `--batch-name`, `--group-label` | `batch_name`, `group_label` | `batch_name`, `group_label` | `batch_name`, `group_label` |

`--start` en la CLI es la opción más antigua que aprueba e inicia el lote, y por eso la ventana es
`--start-seconds` y `--end-seconds`. Todas las interfaces responden con `import_id`, `source_id`,
`batch_id`, `frame_count`, `materializer`, `cancelled` y `overlap`.

```bash
visionset ingest ./drive.mp4 -p road-signs --fps 2 --start-seconds 10 --end-seconds 70 --scale 50
```

### Varios rangos, o cantidades exactas

Ambas selecciones viven en una sesión de importación y un lote.

**Rangos a una frecuencia.** `--fps 1 --range 0:20 --range 30:40` muestrea 0-19 s y 30-39 s sobre la
única cuadrícula `k / fps`, y nada en medio. Los rangos están en segundos y son semiabiertos (se
muestrea el inicio, no el final). Si falta el final (`30:`), llega hasta el final del clip, y si
falta el inicio (`:20`), comienza en 0. Se canonizan como los del navegador: se recortan al clip, se
ordenan y los rangos solapados o adyacentes se fusionan, así que un punto de la cuadrícula nunca se
extrae dos veces. Un rango vacío, invertido, no finito o totalmente fuera del clip se rechaza. Una
ventana (`--start-seconds`, `--end-seconds`) y `--range` no se pueden combinar. Una ingesta nombra
como máximo 1000 rangos, en cualquiera de los dos modos.

**Cantidades exactas.** `--range 0:20@20 --range 30:40@5` extrae 20 muestras de `[0, 20)` y 5 de
`[30, 40)`: 25 apariciones de fotogramas. `--count N` hace lo mismo sobre todo el clip. La muestra
`i` de `n` en `[a, b)` se pide en `a + i * (b - a) / n`, calculado de forma exacta, y `b` nunca se
pide. Las reglas, cuyo incumplimiento se rechaza con un error de validación en lugar de
ajustarse:

- todos los rangos llevan `@N` o ninguno, y `--fps` no se indica junto con cantidades;
- `--count` no se combina con `--range` ni con `--fps`;
- los rangos con cantidad son disjuntos (se permite que sean adyacentes), están dentro del clip y no
  se recortan ni fusionan, porque eso cambiaría la cantidad pedida;
- una cantidad es un número entero de al menos 1, y los totales respetan los mismos límites de
  fotogramas que cualquier sesión, verificados antes de decodificar.

Como en la cuadrícula de fps, el decodificador extrae el último fotograma presentado en cada momento
pedido o antes. Cada fotograma conserva ambos tiempos: `requested_timestamp` es el momento pedido y
`source_timestamp` el tiempo de presentación del fotograma extraído, que difieren en un clip de
frecuencia de fotogramas variable. Dos solicitudes que caen en el mismo fotograma, o una cantidad
que el clip no puede suministrar con fotogramas distintos, hacen fallar la ingesta con
`VIDEO_DECODE_FAILED` y abortan la sesión; no se repite ningún fotograma para alcanzar una cantidad.
Píxeles idénticos en fotogramas distintos son un activo con una aparición por solicitud, así que las
cantidades son apariciones de fotogramas, no activos únicos. Las posiciones nunca se compactan: un
hueco entre rangos deja posiciones sin usar, y el orden de las posiciones es el orden temporal. Una
fuente por cantidad tiene `extraction_fps` en `null` y `sample_counts` en su procedencia; la versión
de la política de muestreo no cambia. La misma identidad de decodificador y la misma solicitud dan
los mismos fotogramas; no se promete nada entre decodificadores o versiones.

Con `group_by: "sequence"`, `block_size` en una fuente por cantidad es un número de posiciones con
el espaciado propio de ese rango, no de segundos. Los bloques mantienen cada bloque en una misma
partición, pero no eliminan la fuga temporal: fotogramas adyacentes aún pueden caer a ambos lados de
un límite de bloque. Consulta [releases](releases.md#keeping-a-sequences-neighbours-together).

La línea de tiempo del navegador ofrece varios rangos a una frecuencia común y ninguna cantidad
exacta; las cantidades exactas son una capacidad de la ingesta en el servidor y no se ofrece una UI
de navegador para ellas.

La CLI imprime la cantidad de fotogramas, el lote y la compilación del decodificador en stderr, y
solo el ID del lote en stdout. La llamada del SDK es
`VideoIngestService(workspace, decoder).ingest(project_id, path, extraction_fps=..., ...)` (rangos y
cantidades mediante `ranges=` y `counts=`) con `decoder = visionset.video.default_decoder()`;
`check(path, ...)` ejecuta las verificaciones previas sin escribir nada.

REST es `POST /projects/{project_id}/video-ingests`, solo mediante carga: no hay ruta del servidor
ni parámetro URL. Los rechazos anteriores a que exista una tarea son 404 `PROJECT_NOT_FOUND`, 500
`VIDEO_DECODER_UNAVAILABLE`, 422 `VIDEO_NOT_DECODABLE`, 422 `VALIDATION_ERROR` (una ventana, rango,
cantidad, frecuencia o escala incorrectos) y 413 `UPLOAD_TOO_LARGE` (una parte de más de 4 GiB o un
cuerpo de más de 16 GiB). De lo contrario, la respuesta es 202 con una tarea en segundo plano de
tipo `video.ingest` y `Location: /background-jobs/{id}`; sondéala hasta `succeeded`, y `result`
contiene los seis campos. `processed` y `total` cuentan fotogramas. Un nombre de lote en blanco, un
corte que excede los límites de importación o demasiadas importaciones abiertas hacen fallar la
tarea con el `error_code` correspondiente. El clip cargado se prepara en `uploads/.video-<id>/` del
workspace y se elimina termine como termine la solicitud o la tarea. Uno cuya tarea nunca se ejecutó
(cancelada en la cola, o fallida tras una caída) se quita en la siguiente carga de ingesta de video
o arranque del servidor, una vez que ninguna tarea encolada o en ejecución lo nombra y ha estado
inactivo diez minutos. Solo se conservan los fotogramas.

### Autorización

- **CLI:** la ruta que escribió la persona. Una URL o una forma de protocolo (`http:`, `pipe:`,
  `concat:`, `file:`), o un FIFO o dispositivo, es un error de uso (salida 2).
- **MCP:** un argumento de ruta explícito que se resuelva, incluidos los enlaces simbólicos, a un
  archivo regular legible. Las URL, formas de protocolo, FIFO y dispositivos se rechazan con
  `VALIDATION_ERROR` antes de ejecutar nada; un directorio es la ingesta de carpeta, como antes.
- **REST:** solo carga, así que el titular de un token no puede hacer que el servidor lea un archivo
  arbitrario.

### Límites

Los límites propios de la sesión (fotogramas por importación, píxeles por fotograma, importaciones
abiertas por proyecto) se verifican antes de decodificar. Los fotogramas se transmiten en bloques de
16. La decodificación está limitada a 2 minutos más 10 segundos por segundo de clip decodificado; si
se supera, FFmpeg se termina y la ingesta falla con `VIDEO_DECODE_FAILED`.

### Cancelación

- **CLI:** Ctrl-C detiene la decodificación en el siguiente fotograma, aborta la importación y sale
  con 1 con `Cancelled: ...`. Un segundo Ctrl-C interrumpe de inmediato; la importación se aborta
  igualmente.
- **MCP:** cancelar la llamada desde el cliente hace lo mismo, y un `progressToken` recibe el
  progreso de fotogramas. El límite de tiempo del adaptador cubre a los clientes que no pueden
  cancelar.
- **REST:** `POST /background-jobs/{id}/cancel` se detiene en el siguiente fotograma y aborta la
  importación. Una cancelación que llega después del último fotograma, mientras la importación se
  confirma, puede encontrar el lote ya creado: la tarea queda `cancelled`, pero su `result` tiene
  `cancelled: false` y el `batch_id`.

### Determinismo

La misma identidad de decodificador (compilación y ajustes fijos) y las mismas opciones dan los
mismos fotogramas y hashes. **No** se promete que los bytes sean idénticos entre compilaciones o
versiones de FFmpeg, ni frente al decodificador del navegador; el `materializer` de la procedencia
indica cuál los produjo.

### Si falta FFmpeg

Instálalo desde el gestor de paquetes del sistema operativo (`sudo apt install ffmpeg`,
`brew install ffmpeg`, `winget install ffmpeg`) y comprueba que `ffmpeg -version` reporte 6.1 o
posterior. Para una copia fuera de `PATH`, define `VISIONSET_FFMPEG` y `VISIONSET_FFPROBE` con las
rutas completas de los dos programas. O importa el clip en el navegador, que no necesita nada de
esto.

## Una importación de video es una sesión, no una ejecución

`IngestService.ingest` es una sola llamada porque un directorio se puede listar y leer por completo
en un proceso, en una pasada bloqueante. Un video no, por una razón que no tiene nada que ver con el
rendimiento: **en una importación en el navegador el servidor nunca recibe el clip.** El navegador
lo demultiplexa y decodifica localmente, un fotograma JPEG a la vez, y envía cada fotograma en
cuantas solicitudes haga falta, lo que significa que el trabajo ahora tiene una *parte media*, un
lapso arbitrario entre «esto es lo que voy a enviar» y «eso fue todo», y una sola llamada síncrona
no tiene dónde ponerlo. Por eso `VideoImportService` es un servicio propio y no una segunda
bifurcación en `IngestService`, con su propio ciclo de vida:

```
POST   /projects/{project_id}/video-imports    declare the clip, open the session   → VideoImportOut
POST   /video-imports/{import_id}/frames       stage a bounded chunk of frames      → VideoImportOut
POST   /video-imports/{import_id}/commit       every expected frame has arrived     → BatchOut
DELETE /video-imports/{import_id}              throw the session away               → 204
```

`start` es una **declaración**: `metadata` es lo que el propio decodificador del cliente leyó del
contenedor, tomado como procedencia en vez de sondeado, porque aquí no hay nada contra qué
sondearlo. Su `fps` es la frecuencia a la que se *filmó* el clip y es `null` en uno de frecuencia
variable, que no tiene una frecuencia única; la frecuencia a la que se corta es `extraction_fps`, y
nunca se pone una en el lugar de la otra. Lo que **no** se acepta de buena fe es
`expected_frame_count`: los rangos y la frecuencia que declaró quien llama se canonizan y cuentan en
el servidor, con la misma aritmética de `expected_frames` que describe [sources.md](sources.md), así
que «llegaron todos los fotogramas» al confirmar es un hecho que este proceso calculó y no una
afirmación del cliente.

`append_frames` decodifica lo que se le entrega, con el mismo `ImageProcessor` que usa la ingesta de
un directorio de imágenes (consulta [media.md](media.md)), así que un fotograma que no es un JPEG se
rechaza en el acto en lugar de guardarse y descubrirse después. *Contra* lo que se verifica es la
declaración de la propia sesión: un fotograma debe decodificarse al ancho y alto del clip después de
`scale_percent`, la misma aritmética de `scaled_dimension` que ejecuta el materializador. Comparar
un fotograma solo con su propio descriptor sería circular, pues ambas mitades son del cliente, y
permitiría que una sesión declarara una geometría y contuviera activos de otra. Esas son dimensiones
de visualización, así que un clip que el contenedor rota no necesita nada especial, y una parte se
rechaza por su **peso** antes de todo eso: el techo es el ráster de esa misma geometría, que ninguna
codificación honesta de ella excede, y el peso se lee del manejador, no tras una
decodificación. Las partes se transmiten en flujo, nunca se leen completas (`FRAMES_PER_REQUEST`
limita cuántas llegan y nunca cuán grande es una), y el analizador multipart lo hace cumplir, así
que la parte que excede el tope se rechaza antes de volcarse a disco. También es **idempotente por
contenido**: el mismo ordinal con los mismos bytes es un reintento ordinario y no escribe nada; el
mismo ordinal con bytes distintos es `FRAME_CONTENT_CONFLICT`, que una sesión no puede resolver por
sí sola y que obliga a abortarla y reiniciarla; y esa adjudicación se mantiene ante dos adiciones
realmente concurrentes en un mismo ordinal, donde el índice único rechaza la inserción del perdedor
y la relectura lo resuelve.

**Las marcas de tiempo de un fotograma se derivan de su ordinal, no se leen de su descriptor.** Un
ordinal es un índice de cuadrícula, así que el momento que nombra es `ordinal / extraction_fps` (una
división que el servidor hace a partir de la procedencia de la propia sesión), y un
`requested_timestamp` que no sea ese número contradice el ordinal junto al que llegó.
`source_timestamp`, cuando el cliente lo reporta, es el tiempo de presentación de la muestra
realmente extraída para ese punto de la cuadrícula, que es la última muestra en ese momento o antes,
así que una *posterior* al punto de la cuadrícula no podría haber salido de ese muestreo. Cualquiera
de las dos contradicciones es `FRAME_TIMESTAMP_OFF_GRID`: se rechaza en lugar de corregirse en
silencio, porque escribir el número derivado encima del enviado registraría una procedencia que
nadie produjo.

**El invariante que toda la sesión existe para proteger: nada de lo preparado es un `Asset` del
proyecto antes de `commit`.** Entre `start` y `commit`, los fotogramas están en el blob store y en
filas `video_import_frame` que ningún listado, lote ni verificación de membresía al dataset puede
ver. Una pestaña cerrada, un decodificador caído, una sesión abortada: ninguno añade ningún activo
ni lote al proyecto, que es la propiedad que un `IngestJob` nunca tuvo que prometer, porque una
ejecución de ingesta ordinaria es una sola pasada de un proceso y o se completa o deja una tarea
atascada en `running` con lo que ya había escrito. `commit` es el único momento en que eso cambia:
rechaza con `VIDEO_IMPORT_INCOMPLETE` mientras falte algún ordinal esperado y, en caso contrario,
convierte cada fotograma preparado en un activo, escribe una aparición de fotograma por cada uno
(incluido un fotograma cuyos bytes se deduplicaron en un activo existente), adjunta los activos a un
lote y marca la sesión como `committed`; todo en una transacción, y de forma idempotente, así que
una confirmación reintentada responde con el lote que hizo la primera en vez de crear un segundo. El
lote es el borrador que se dio a `start` como `batch_id`, o uno creado aquí con el nombre
`batch_name` y, en su defecto, según el clip; un destino que se aprobó o eliminó mientras se
decodificaba el clip se rechaza (`BATCH_NOT_EDITABLE`, `BATCH_NOT_FOUND`) en lugar de reemplazarse
por un lote que nadie eligió. Las filas preparadas se van al confirmar, igual que al abortar: ahora
son activos, y los fotogramas de una sesión terminada son filas que nada volverá a leer.

`abort` descarta una sesión: sus filas de fotogramas se van con ella, sus blobs no (direccionados
por contenido, y uno huérfano es inalcanzable más que erróneo, la misma política con la que ya
convive una ingesta que rechaza un archivo después de guardar parte de él), y la fuente `VIDEO` que
declaró permanece por ahora, porque abortar no deshace la declaración de que alguien ofreció este
clip.

**Una sesión es una fila que alguien puede pedir, así que `start` tiene dos límites.** Un proyecto
solo puede tener cierto número de sesiones en `open` a la vez (pasado ese número,
`TOO_MANY_OPEN_VIDEO_IMPORTS`, que se resuelve confirmando o abortando una), y una declaración cuyo
*corte seleccionado* contiene más fotogramas de los que una sesión puede preparar es
`VIDEO_IMPORT_TOO_LARGE`, que es como se detectan una duración y una frecuencia que individualmente
están dentro de los límites. Es el conteo sobre los rangos canónicos y nunca la cuadrícula del clip,
así que una grabación larga con una selección corta es una importación ordinaria, y reducir la
selección de verdad levanta el rechazo. También se rechaza una geometría de fotograma declarada que
ningún decodificador de aquí podría abrir, que es además lo que mantiene el techo de peso por parte
como un número y no como lo que declare quien llama. La misma llamada barre lo realmente abandonado:
una sesión que no se ha confirmado ni tocado en un día se elimina *a través de su fuente*, lo que
elimina en cascada la sesión y todos los fotogramas preparados bajo ella. Eliminar solo la sesión
dejaría para siempre una fuente `VIDEO` por cada intento abandonado, el mismo crecimiento ilimitado
una tabla más allá. Una sesión confirmada nunca se barre: su fuente es la procedencia de activos que
alguien está anotando.

## En el navegador

Abre **Add images** desde el proyecto para cargar imágenes fijas, escaneos de nubes de puntos o un
clip de video. Las cargas de directorios usan `useIngestRun`. Las importaciones de video usan
`useClipImport` para inspeccionar el clip, definir sus rangos, frecuencia y escala, y luego
decodificar y cargar sus fotogramas. El navegador usa `@visionset/media` para inspeccionar el clip
antes de enviar ningún fotograma.

Los escaneos de nubes de puntos también siguen el camino de directorio. El diálogo dirige lo que se
suelta según la extensión de archivo, sin distinguir mayúsculas: cuando todos los archivos son
`.pcd` o `.ply` es una carga de escaneos, y si se mezclan escaneos con otros archivos, el diálogo lo
rechaza y pide añadir los escaneos por separado, porque una fuente contiene un solo tipo. Una carga
de escaneos necesita un **sistema de coordenadas** (`lidar_flu`, `camera_rdf` o `lidar_rfu`) y no
hay ninguno preseleccionado: no se puede leer de los archivos, así que **Upload N scans** permanece
deshabilitado hasta que se elija uno. Aquí no se juzga si cada archivo es realmente un escaneo; su
encabezado se lee en la ingesta, y un archivo que no lo sea se reporta en la ejecución como
cualquier otro elemento ilegible. Registrar y lanzar son las mismas dos llamadas que hacen las
imágenes, y la ejecución se muestra igual. Un registro que el servidor rechaza aún deja los archivos
cargados preparados en `<workspace>/uploads/`: esa es la postura de preparación de toda carga, no
una fuga; consulta [api.md](api.md#conventions) y
[sources.md](sources.md#over-http-a-directory-is-an-upload-a-clip-is-never-one).

Un clip que `@visionset/media` puede abrir obtiene un reproductor de vista previa y una línea de
tiempo: al arrastrar sobre ella se seleccionan uno o más **rangos de clip**, tramos semiabiertos que
la importación leerá. La selección se guarda de forma canónica (recortada al clip, ordenada, con los
rangos solapados y contiguos fusionados, y una cobertura total reducida a la selección vacía) con
exactamente la aritmética que describe `sources.md`, portada para que la cantidad de fotogramas
calculada aquí coincida con la que el servidor derivaría de los mismos rangos. Un clip que el
decodificador del navegador rechaza (sin pista de video, un contenedor que no puede analizar, un
códec que `VideoDecoder` no toca o un navegador sin WebCodecs) muestra uno de los motivos del
conjunto cerrado de `VideoRefusal` en lugar de un fallo genérico, y no inicia ninguna importación.

La ingesta de directorios muestra el conteo de progreso y agrupa los problemas por
`IngestFailureKind`. Ofrece **Resume** cuando una ejecución falló. Consulta
[el diálogo Add images](browser-workflows.md#the-add-images-dialog-and-the-order-the-domain-forces).

La importación de video muestra cuántos fotogramas ha recibido la sesión y confirma automáticamente
cuando se carga el último fotograma. Usa **Cancel import** para detener una importación en curso
antes de la confirmación. Para reintentar una importación estancada, cancélala e inicia una sesión
nueva. Tras una importación exitosa, el diálogo puede llevarte a la aprobación del lote o abrir el
lote resultante.
