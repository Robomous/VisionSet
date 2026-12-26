# Fuentes

Una fuente registra de dónde vinieron los activos de un proyecto. Registra un directorio de
imágenes o de nubes de puntos antes de [importar](ingest.md) sus archivos. Una importación de
video registra los metadatos del clip y los parámetros de extracción que reporta el cliente, y
luego carga los fotogramas decodificados; una ingesta de video en el servidor hace lo mismo con
metadatos que sondeó y un decodificador que ejecutó por sí mismo.
Las [importaciones de datasets etiquetados](import.md) también pueden registrar secuencias
ordenadas para los tracks.

## Dos puertas de entrada, una por tipo

Usa `SourceService.register_images` para registrar una fuente `IMAGE_DIRECTORY`.

```python
sources = SourceService(workspace)

stills = sources.register_images(project.id, Path("~/captures/2026-07").expanduser())
```

`VideoImportService.start` crea una fuente `VIDEO` y abre la sesión para cargar sus fotogramas.
Usa `SourceService.get`, `.list` y `require_source` para leer cualquier tipo de fuente. Consulta
[sesiones de importación de video](ingest.md#a-video-import-is-a-session-not-a-run).

`register_point_clouds(project.id, directory, frame=ScanFrame.LIDAR_FLU)` es la puerta de entrada
a una fuente `POINT_CLOUD_DIRECTORY`; consulta
[Directorios de nubes de puntos y su sistema de coordenadas](#point-cloud-directories-and-their-frame).

Una fuente `IMAGE_SEQUENCE` no tiene registro en absoluto. Una [importación](import.md) cuyo
dataset ordena imágenes fijas, como un segmento de OpenLane, una secuencia de MOTChallenge o una
tarea de video de CVAT, escribe una por secuencia dentro de su propia transacción mediante
`SourceService.add_image_sequence_in`, con las apariciones en fotogramas de la secuencia, para
que los tracks puedan observarlas. Como una importación de video, cada ejecución escribe una
nueva, bajo un locator nuevo `image-sequence-import:<uuid4>` que no nombra ninguna ruta, y nada
importa desde ella.

Una fuente `POINT_CLOUD_SEQUENCE` es lo mismo para escaneos: una importación cuyo dataset ordena
sus escaneos, como una escena de nuScenes, escribe una por secuencia mediante
`SourceService.add_point_cloud_sequence_in`, bajo un locator
`point-cloud-sequence-import:<uuid4>`. No declara `frame` y no admite calibración
(`CALIBRATION_NOT_APPLICABLE`): cada escaneo sigue siendo un activo del directorio de nubes de
puntos en la raíz de la importación, en cuyo sistema de coordenadas declarado se leen sus
etiquetas.

`register_images` comprueba que el directorio exista y que sea un directorio, y ahí se detiene.
Lo que hay *dentro* se lee al importar, porque un conteo tomado al registrar ya estaría obsoleto
cuando algo lo usara.

## Qué registra una fuente

| Campo | Significado |
| --- | --- |
| `kind` | `image_directory`, `point_cloud_directory`, `video`, `image_sequence` o `point_cloud_sequence`: un `SourceKind` |
| `locator` | identifica el origen; solo los dos tipos de directorio prometen que es una ruta que este proceso puede abrir |
| `display_name` | cómo alguien pidió que se *llamara* esta fuente, o `None` si nadie lo dijo |
| `registered_at` | UTC con zona horaria, el **primer** registro |
| `capture_params` | procedencia opaca provista por el operador; nada se ramifica según ella |
| `video` | un `VideoProvenance`, presente exactamente cuando `kind` es `video` |
| `calibration` | la cámara detrás de sus fotogramas, o `None`; consulta [Calibración de cámara](#camera-calibration). Nunca en un directorio o una secuencia de nubes de puntos |
| `frame` | la convención de ejes en que están escritos los escaneos de un directorio de nubes de puntos, presente exactamente cuando `kind` es `point_cloud_directory` |

`locator` es el nombre de dominio de lo que antes era incondicionalmente `path`, y el cambio de
nombre es justamente la idea: el locator de un directorio es una ruta canónica del sistema de
archivos, normalizada con `canonical_path`, y este proceso puede abrirla. El locator de una fuente
`VIDEO` es `video-import:<uuid4>`: un token que nombra esa importación y nada más, opaco para
todo lector salvo el propio `VideoImportService`, y único por importación, de modo que dos
clientes que declaran "el mismo" clip siguen siendo dos fuentes y no una sola fila compitiendo
por llegar primero. Nada posterior tiene derecho a tratarlo como una ruta; la columna subyacente
de la base de datos todavía se llama `path` y no cambió, porque el cambio de nombre es una promesa
del dominio, no una migración de esquema.

`display_name` existe porque no todo locator tiene un último segmento legible: una carga por HTTP
de imágenes fijas se prepara en un directorio direccionado por contenido, así que su nombre base es
un digest de 64 caracteres, y el locator de una importación de video es un token puro sin ningún
segmento que una persona reconocería, mientras que un directorio nombrado en la terminal, o un
clip que alguien tituló antes de iniciar la importación, lleva algo que una persona eligió. Como
`capture_params`, queda fuera de la clave de identidad (renombrar no debe bifurcar un origen en
dos) y, a diferencia de `registered_at`, un valor declarado *sí* actualiza el guardado, porque una
etiqueta es curaduría y no procedencia. `Source.name` es la única forma de esa resolución: el
nombre declarado y, si no lo hay, el último segmento del locator, y es lo que publican ambas
proyecciones de la respuesta HTTP.

`VideoProvenance` es lo que el decodificador de un cliente leyó del contenedor (ancho, alto, los
fps *de origen*, duración, códec) más el corte al que se ejecutará una descomposición:
`extraction_fps`, los `ranges` del clip que lee la extracción (vacío significa el clip entero) y
`scale_percent`, el porcentaje del tamaño nativo al que se guardan los fotogramas (100 significa
sin escalar). Los rangos se guardan en forma canónica (acotados al clip, ordenados, con
superposiciones y contactos fusionados, y una cobertura completa colapsada en la selección vacía),
para que dos formas de escribir una misma selección no puedan bifurcar una fuente. Los metadatos
declarados se conservan íntegros en lugar de reescribirse campo por campo, porque `metadata.fps`
es la tasa a la que se *filmó* el archivo y `extraction_fps` es la tasa a la que elegimos
*cortarlo*, y volver a declarar la primera junto a la segunda es como se terminan confundiendo.
`metadata.fps` es `null` en un clip de tasa de fotogramas variable, que no tiene una tasa única a
la que se haya filmado; la tasa de extracción nunca se pone ahí para llenar el hueco.

Un corte de **conteo exacto** (solo en la ingesta en el servidor) guarda `extraction_fps` como
`null` y, en su lugar, `sample_counts`, un conteo por rango. Sus rangos se mantienen ordenados y
disjuntos, pero nunca se acotan ni se fusionan, y sus posiciones se numeran con el espaciado propio
de cada rango, dejando los huecos en su lugar; consulta
[ingest.md](ingest.md#several-ranges-or-exact-counts).

Otros dos campos acompañan a ese corte, y tratan de la descomposición y no del clip:
`policy_version` nombra qué versión de las reglas de muestreo (la grilla, el manejo de la
rotación, el redondeo de la escala) produjo estos fotogramas, y `materializer` nombra qué los
decodificó en realidad (una cadena como `"mediabunny/1.56.1"`, o `None` en una fuente registrada
antes de que existiera cualquiera de los dos campos). Los bytes de los fotogramas no son
reproducibles entre decodificadores como los bytes de un JPEG lo son entre máquinas (dos
navegadores pueden discrepar sobre un mismo contenedor), así que ninguno de los dos campos promete
que un clip se decodificará igual dos veces; indican qué política estaba vigente y qué dibujó los
fotogramas, para que un cambio futuro en cualquiera de ellos sea legible en los datos y no una
diferencia sin explicación entre dos lotes.

El emparejamiento `video`/`kind` es un invariante, que se hace cumplir al construir **y** al
asignar: `Source` es el único modelo del dominio con `validate_assignment` activado, porque un
`model_validator` no vuelve a ejecutarse cuando asignas un campo. Se lee mediante
`source.require_video()`, que lanza `WorkspaceCorrupt` en lugar de devolver un `None` que cada
llamador tendría que descartar con una aserción.

## Los parámetros de descomposición viven en la fuente, no en la tarea

Una fuente puede importarse más de una vez, y la promesa es que la misma fuente produce los
mismos activos. Esa promesa solo significa algo si los parámetros forman parte de lo que *es* "la
misma fuente": si se ponen en la tarea de ingesta, dos ejecuciones de una fuente podrían discrepar
legítimamente y la idempotencia no tendría contra qué medirse.

La consecuencia es deliberada: **un clip registrado a 1 fps y luego a 5 fps (o al 100% y luego al
50%) son dos fuentes sobre un archivo**, no una fuente con historial.

## Guardar fotogramas a un tamaño menor

Una importación de video declara un `scale_percent` opcional al iniciar, y el materializador del
propio cliente es quien lo aplica: cada fotograma que envía ya sale a
`max(1, (native * percent + 50) // 100)` por dimensión (`scaledDimension` en `@visionset/media`,
la misma fórmula entera que `VideoProvenance.stored_width`/`stored_height` calculan a partir del
registro). El servidor no redimensiona nada; solo comprueba que el tamaño declarado de un
fotograma preparado, una vez decodificado, coincida con el que la fuente indica que debe tener
cada fotograma de esta importación. Los directorios de imágenes siempre guardan las imágenes
fijas a su tamaño decodificado: un lote de imágenes mezcla resoluciones, y la exportación es
donde se crea un tamaño uniforme.

Esto no es el redimensionamiento al exportar: las
[recetas de preprocesamiento](preprocessing.md) llevan cada imagen exportada a un único tamaño de
entrada del modelo al exportar. La escala al importar existe para reducir el costo de carga y
almacenamiento de clips que nadie necesita a resolución nativa, y es permanente: los activos
*son* los píxeles más pequeños. Iniciar otra importación del mismo clip con una escala distinta
crea una segunda fuente.

## El registro de directorios de imágenes es idempotente; una importación de video nunca fusiona

La clave de coincidencia de `register_images` es `(kind, locator)` dentro de un proyecto:
registrar dos veces el mismo directorio devuelve el mismo `Source` en lugar de un segundo, de modo
que, una vez que la ingesta le da un destino a `asset.source_id`, la pregunta "¿de qué fuente vino
este activo?" tiene una sola respuesta. `capture_params` se deja deliberadamente fuera de esa
clave (fragmentar un directorio en dos fuentes porque un operador escribió una nota distinta sobre
el lente anularía el propósito) y, en cambio, los parámetros que difieran se escriben en la fuente
coincidente.

Una importación de video no tiene una fusión equivalente, a propósito.
`VideoImportService.start` siempre crea una fuente nueva, porque su locator es un
`video-import:<uuid4>` nuevo cada vez: no hay ningún "clip ya conocido" con el cual coincidir,
porque una importación nunca se compara según los bytes del clip. **Dos importaciones de lo que
una persona considera el mismo archivo son dos fuentes**, exactamente como ya lo eran, antes de
este cambio, dos registros de un clip con tasas o rangos distintos; el direccionamiento por
contenido a nivel de activo es lo que realmente deduplica fotogramas idénticos, y lo hace sin
importar cuántas fuentes apunten a ellos.

Ese uso compartido se reporta, no se resuelve: un clip importado mientras otra fuente contiene
algunos de sus fotogramas indica qué fuentes son y cuántos fotogramas distintos se comparten
(consulta [Fotogramas compartidos con fuentes
anteriores](ingest.md#shared-frames-with-earlier-sources)). Las apariciones de cada fuente
quedan como estaban, y una fuente nunca se vincula a una anterior con una extracción distinta.

El índice único debajo de `register_images` todavía lleva las antiguas columnas de video,
`uq_source_project_kind_path_fps_ranges_scale`, sobre `(project_id, kind, path,
coalesce(json_extract(video, '$.extraction_fps'), 0), coalesce(json_extract(video, '$.ranges'),
''), coalesce(json_extract(video, '$.scale_percent'), 0))`, porque las filas guardadas aún las
contienen y eliminar una columna es una migración que nadie ha pedido. En una fila
`image_directory` esos términos son siempre los mismos tres ceros, así que el índice hace lo que
siempre hizo: es el respaldo ante dos registros concurrentes de una carpeta, que el docstring del
módulo de `SourceService` llama peso muerto para el único escritor que queda ahí. En una fila
`video` cada locator ya es único, así que el mismo índice nunca puede activarse para una: la
garantía que existía para dar a las fuentes de video ahora la da estructuralmente el propio
locator, en lugar de esta restricción.

### El hueco que esto dejó y cómo se cerró

La comprobación de idempotencia anterior se publicó sin respaldo, algo que
`docs/content/persistence.md` llama un deseo: dos registros concurrentes de una carpeta podían
pasar ambos la comprobación previa y ambos insertar. Era tolerable solo porque nada hacía
referencia a una fuente, así que un duplicado era inerte, y la [ingesta](ingest.md) terminó con
eso al darle un destino a `asset.source_id` y dejar que el ganador de una condición de carrera
decidiera el origen registrado de un activo. El índice de arriba entró con ella, con `coalesce` en
lugar de dejar que comparara valores NULL, porque SQLite trata los NULL de un índice único como
**distintos**: un directorio de imágenes, cuyo `video` es NULL, de otro modo nunca colisionaría
consigo mismo, que es en gran parte para lo que sirve el índice.

Las dos capas hacen lo mismo que en el resto de este almacén. La comprobación previa es la que
produce una respuesta amable; el índice es la garantía. Quien pierde la carrera ve un
`ConstraintViolated` sin procesar, y el remedio es volver a llamar al mismo método, que encuentra
la fila del ganador y la devuelve. Quien, en cambio, agota el `busy_timeout` del almacén ve
`WorkspaceBusy`, y el remedio es el mismo.

## Las rutas se canonizan una sola vez, y solo para un directorio

`canonical_path` es `str(Path.resolve(strict=True))`: absoluta, siguiendo enlaces simbólicos, así
que `./data`, `../project/data` y `/abs/data` son una sola fuente. Se aplica solo a
`register_images`: el locator de una importación de video es un token opaco que el propio servidor
generó, nunca una ruta que alguien haya suministrado, así que no hay nada que resolver. Hay dos
cosas que `canonical_path` no hace:

- **No normaliza mayúsculas y minúsculas.** En un sistema de archivos que no las distingue (macOS
  por defecto, Windows siempre), `/Data` y `/data` son un solo directorio y se registrarían como
  dos fuentes. Convertir a minúsculas sería incorrecto en Linux, donde realmente son dos.
- **No mira el contenido.** Dos enlaces duros a un mismo inodo se leen como dos orígenes. Lo que
  los bytes *son* se pregunta en la ingesta, donde la respuesta es un hash de contenido.

`strict=True` significa que un origen que no está en disco es un `FileNotFoundError`, y que un
archivo ofrecido donde se esperaba un directorio es un `NotADirectoryError`. Ambos tratan de la
máquina y no del workspace, así que ambos quedan fuera del árbol de `VisionSetError`.

## Por HTTP, un directorio es una carga; un clip nunca lo es

`SourceService` registra un directorio por su ruta, y un cliente HTTP tiene bytes y no una ruta.
Por eso `POST /projects/{id}/sources/images` de la [API REST](api.md) recibe multipart (una parte
`files` por imagen más un `name` opcional), escribe las partes en `<workspace>/uploads/` y registra
lo que escribió. **Ningún endpoint acepta una ruta del servidor**: aceptarla daría a todo
poseedor de un token una lectura de directorios arbitrarios, y las dos interfaces que
legítimamente tienen rutas reales, la CLI y MCP, llaman al SDK dentro del mismo proceso y nunca
pasan por HTTP.

El directorio de preparación se nombra con un **digest del conjunto completo de partes** (sha-256
sobre las líneas `name:sha256` ordenadas), que es lo que permite que la idempotencia de
`register_images` sobreviva al viaje. Los mismos archivos con los mismos nombres se preparan en la
misma ruta, así que una carga repetida devuelve el *mismo* `Source` en lugar de un segundo sobre
una segunda copia en disco. Bytes distintos, o los mismos bytes con un nombre de archivo distinto,
son una oferta distinta y se preparan aparte.

Esa decisión de admitir solo cargas tiene un beneficio discreto: como el servidor acaba de
escribir el archivo, los `FileNotFoundError` y `NotADirectoryError` anteriores son inalcanzables
desde HTTP. Ninguno es un `VisionSetError`, así que ninguno tiene una entrada en la tabla de
errores de la API, y ninguno la necesita.

Un cliente nunca ve `locator`. `SourceOut` publica el nombre de la fuente y nada sobre la máquina,
lo que en una fuente `VIDEO` es doblemente cierto, ya que nunca hubo una ruta de máquina para
empezar. Una fuente de video nunca se registra mediante `sources.py`: nace con
`POST /projects/{id}/video-imports`, un cuerpo JSON de metadatos declarados y sin bytes, o con
`POST /projects/{id}/video-ingests`, que recibe un clip cargado y lo decodifica como una tarea en
segundo plano; ambos están documentados en [ingest.md](ingest.md).

## Declarar una fuente no es validarla

Eso era cierto para el sondeo de `register_video`, y sigue siendo cierto para lo que lo
reemplazó. Un clip con la cola truncada todavía tiene un encabezado legible, así que el sondeo del
propio cliente reporta una duración plausible y `VideoImportService.start` la registra sin
objeciones: el servidor no tiene forma de saberlo, porque nunca ve los bytes. El daño, si lo hay,
aparece después y fotograma por fotograma: `ImageProcessor` decodifica cada uno a medida que se
prepara, y un fotograma que no se decodifica, o que al decodificarse tiene un tamaño distinto del
que declaró, se rechaza ahí. Cualquier cosa que trate un `start` exitoso como prueba de que un
clip se materializará por completo está equivocada, en los mismos términos en que lo decía la
antigua advertencia del registro.

## Calibración de cámara

Una etiqueta 3D se lee contra la cámara que tomó su imagen, así que una fuente puede llevar una
`Calibration` y un activo puede sustituirla; la regla es
[Las etiquetas tridimensionales son etiquetas de imagen calibrada](architecture/decisions/three-dimensional-labels-are-calibrated-image-labels.md).
Una etiqueta `polyline_3d` o `cuboid_3d` (consulta
[anotaciones](annotations.md#a-3d-polyline-is-read-against-a-calibration)) se rechaza en un activo
sin calibración efectiva.

| Parte | Significado |
| --- | --- |
| `intrinsics` | `fx`, `fy`, `cx`, `cy`, `skew` (0 por defecto) en píxeles, y el `width` x `height` con el que se midieron |
| `extrinsics` | obligatorio: una `rotation` 3x3 ordenada por filas y una `translation` en metros, que llevan el sistema del sensor al del conjunto de sensores (rig): `p_rig = R p_sensor + t`. La rotación debe ser propia (ortonormal con determinante +1, con tolerancia de 1e-4) |
| `distortion` | opcional: `plumb_bob`, la distorsión radial-tangencial de OpenCV `k1`, `k2`, `p1`, `p2`, `k3` (0 por defecto) |

**El sistema de coordenadas del sensor es el de OpenCV**: x a la derecha, y hacia abajo, z hacia
adelante a lo largo del eje óptico, en metros.

**La calibración efectiva de un activo es su propia sustitución; si no, la de su fuente; si no,
ninguna.** La sustitución existe porque un activo importado no tiene `source_id`, así que es la
única forma de que una calibración le llegue; es curaduría y no procedencia, y se puede reemplazar
hasta que se dibuje una etiqueta 3D contra ella.

**La calibración no es identidad.** Queda fuera del índice de origen como `capture_params`, y
`register_images` no recibe ninguna: registrar otra vez el mismo directorio devuelve la misma
fuente con su calibración intacta, así que un nuevo registro no puede reinterpretar etiquetas ya
dibujadas contra ella. `CalibrationService` es el único escritor, y REST, la CLI y MCP llegan a él
mediante set, get y clear.

| Rechazo | Cuándo |
| --- | --- |
| `CALIBRATION_RESOLUTION_MISMATCH` (422) | los intrínsecos se midieron con un tamaño distinto al de un activo al que se aplicarían: para una fuente, cualquiera de sus activos sin sustitución propia, o el tamaño de fotograma guardado de un clip; al borrar la sustitución de un activo, la calibración de la fuente a la que volvería. Un activo de tamaño desconocido acepta cualquiera |
| `CALIBRATION_IN_USE` (409) | un cambio haría releer las etiquetas 3D de un activo contra otra calibración, o las dejaría sin ninguna. Borrar: la de una fuente, mientras un activo que la hereda las contiene, o la sustitución de un activo cuando su fuente no tiene ninguna a la que volver, o tiene una distinta. Reemplazar por una calibración distinta se rechaza de la misma forma, porque esas etiquetas se dibujaron contra la guardada: la de una fuente, mientras un activo que la hereda (uno sin sustitución propia) contiene etiquetas 3D, y la sustitución de un activo (comparada con la calibración vigente para él: su sustitución o, si no, la de su fuente) mientras ese activo las contiene, así que también se rechaza una primera sustitución distinta de la calibración heredada. Volver a definir la calibración idéntica no es un reemplazo y no cambia nada; se aceptan una primera calibración donde no se aplicaba ninguna, una sustitución igual a la heredada y un cambio del que no depende ninguna etiqueta 3D |

Un activo importado después de que su fuente se calibró no se mide contra ella en la ingesta. La
comprobación se ejecuta cuando se declara una calibración, y de nuevo cada vez que una etiqueta 3D
se lee contra una (una escritura, una importación, una publicación), así que un activo que se unió
a una fuente calibrada con otro tamaño rechaza su primera etiqueta 3D con
`CALIBRATION_RESOLUTION_MISMATCH` en lugar de leerse con las distancias focales equivocadas.

## Directorios de nubes de puntos y su sistema de coordenadas

Un directorio de nubes de puntos contiene escaneos PCD o PLY individuales, cada uno importado como
un activo `point_cloud` (consulta [media.md](media.md#point-cloud-scans)). Un escaneo no tiene
intrínsecos, así que sus etiquetas se leen contra el **sistema de coordenadas que declara su
fuente**, no contra una calibración; la regla es el mismo
[registro de decisión](architecture/decisions/three-dimensional-labels-are-calibrated-image-labels.md).
Nada se normaliza en la ingesta: una coordenada se guarda exactamente en los ejes en que el sensor
la escribió.

| `ScanFrame` | Ejes | Arriba |
| --- | --- | --- |
| `lidar_flu` | x hacia adelante, y a la izquierda, z hacia arriba | +z |
| `camera_rdf` | x a la derecha, y hacia abajo, z hacia adelante (el sistema óptico de una cámara de profundidad) | -y |
| `lidar_rfu` | x a la derecha, y hacia adelante, z hacia arriba (LIDAR_TOP de nuScenes) | +z |

Un `cuboid_3d` sobre un escaneo es un centro y un tamaño en las unidades propias del sistema de
coordenadas y un `yaw` alrededor de su eje **vertical** (hacia arriba), en sentido antihorario
visto desde arriba. La miniatura se dibuja vista desde arriba a lo largo del mismo eje, con la
dirección hacia adelante apuntando hacia arriba en la imagen.

El registro es idempotente respecto del directorio, como `register_images`, y un directorio de
nubes de puntos es una fuente distinta de un directorio de imágenes en la misma ruta. Registrarlo
de nuevo con otro sistema de coordenadas reemplaza la declaración, salvo que uno de sus escaneos
contenga una etiqueta 3D: entonces se rechaza con `CALIBRATION_IN_USE` (409), porque la etiqueta se
releería en otros ejes. La comprobación se ejecuta bajo el bloqueo de escritura del almacén, el
mismo que toda escritura de etiquetas toma antes de comprobar el sistema de coordenadas, así que un
cuboide no puede colarse entre la comprobación y el cambio. La misma transacción descarta las
vistas previas de los escaneos de la fuente, que se dibujaron en el sistema anterior, y el
siguiente relleno de miniaturas las dibuja en el nuevo; hasta entonces, la miniatura de un escaneo
es `THUMBNAIL_NOT_CACHED`. La miniatura de un escaneo se sirve con revalidación y no como
inmutable, así que un navegador obtiene la redibujada en la misma URL.
Una [importación](import.md) de escaneos, como `kitti` o `nuscenes`, escribe o reutiliza la fuente
de nubes de puntos en su directorio con el sistema de coordenadas del dataset, y nunca vuelve a
declarar una: una fuente que esté ahí con otro sistema hace que se rechace la importación con
`CALIBRATION_IN_USE`, incluso mientras ninguno de sus escaneos contenga una etiqueta, a diferencia
de registrar el directorio de nuevo, que en ese caso reemplaza el sistema.
Declarar una calibración de cámara para un directorio de nubes de puntos, o para un escaneo, se
rechaza con `CALIBRATION_NOT_APPLICABLE` (409).

Todas las interfaces pueden registrar uno. El SDK y `visionset ingest DIR --point-clouds FRAME`
reciben un directorio de esta máquina, igual que la herramienta MCP `ingest` cuando se le da un
`frame`. REST recibe los escaneos como una carga,
`POST /projects/{project_id}/sources/point-clouds` con un campo de formulario `frame`
obligatorio, y los prepara como prepara las imágenes, así que volver a cargar los mismos archivos
devuelve la misma fuente. Un `frame` ausente o desconocido es `VALIDATION_ERROR` (422). La
pantalla de ingesta del navegador usa la misma ruta para los archivos `.pcd` y `.ply`; consulta
[ingest.md](ingest.md#in-the-browser).

## Declarar un grupo de captura

Los fotogramas de un clip, una escena o una sesión de captura están correlacionados: si se
particionan activo por activo, la validación termina conteniendo casi copias de fotogramas de
entrenamiento. Una receta de partición con `group_by` mantiene en una misma partición todos los
activos que comparten un `group_label` (consulta
[releases.md](releases.md#keeping-a-group-in-one-fold)), y una ingesta es donde indicas qué
activos van juntos. **Una llamada de ingesta es un grupo de captura**: pon cada clip, escena o
sesión en su propio directorio e importa cada uno con su propia etiqueta.

```python
ingest.ingest(clip_a.id, group_label="drive-2026-07-01-a")
ingest.ingest(clip_b.id, group_label="drive-2026-07-01-b")
```

| Interfaz | Cómo |
| --- | --- |
| SDK | `IngestService.ingest(source_id, group_label=...)`, o `enqueue(..., group_label=...)` |
| CLI | `visionset ingest DIR --project P --group-label NAME` |
| MCP | el argumento `group_label` de la herramienta `ingest` |
| REST | `group_label` en el cuerpo de `POST /sources/{source_id}/ingest-jobs` |
| Importación de clips (SDK, REST) | `VideoImportService.start(..., group_label=...)`, o `group_label` en el cuerpo de `POST /projects/{project_id}/video-imports`; cada fotograma que crea la confirmación la recibe, con la misma regla de que gana la primera etiqueta. La pantalla de clips del navegador todavía no tiene un campo para ella |

La etiqueta se normaliza como un nombre: se quitan los espacios de los extremos, y una que quede
en blanco, supere los 255 caracteres o contenga un carácter de control o un salto de línea se
rechaza con `INVALID_NAME` (422) antes de que exista la fila de la tarea de la ejecución; por REST,
una de más de 255 caracteres es `VALIDATION_ERROR` (422). También se guarda en la tarea de
ingesta, así que una ejecución en cola, o una fallida que se reanuda, escribe la etiqueta que pidió
quien llama. Los activos, la tarea de ingesta y todos los listados de activos llevan
`group_label`, null si no hay ninguna. También se aplica a un directorio de nubes de puntos, cuyos
escaneos la reciben de la misma forma.

**Gana la primera etiqueta.** Una etiqueta es procedencia, como `source_id`: se escribe en un
activo cuando la ejecución lo *crea* y nunca se reescribe. Un activo que el proyecto ya contenía
(los mismos bytes importados antes, con otra etiqueta o sin ninguna) conserva lo que traía y aun
así se une al lote de esta ejecución. La ejecución reporta cuántos de esos activos conservan una
etiqueta distinta de la que declaró, como `kept_other_label` desde el `--json` de la CLI, la
herramienta MCP e `IngestResult`; la tarea de REST no los cuenta. Un archivo repetido dentro de la
ejecución es un solo activo y recibe la etiqueta de la ejecución.

Lo que el sistema no puede inferir por ti:

- **Fotogramas correlacionados que nadie etiquetó.** Un activo importado sin etiqueta es una unidad
  por sí mismo en una partición agrupada, así que los fotogramas de un clip importados sin
  `group_label` pueden caer en todas las particiones. Las advertencias `partial_group_labels` y
  `no_group_labels` del reporte de partición indican cuántos activos se repartieron solos.
- **Casi duplicados.** Una copia redimensionada o recodificada, o una ráfaga de fotogramas casi
  idénticos, tiene bytes distintos y es un activo distinto. Solo los bytes exactos se reconocen
  como el mismo activo.
- **Dos etiquetas para una escena.** Dos directorios de un mismo lugar son un solo grupo solo si
  llevan una misma etiqueta.

Una etiqueta no se puede cambiar después de la ingesta: todavía no hay una operación para
reetiquetar ni reagrupar, e importar de nuevo los mismos bytes con otra etiqueta no los mueve. Para
reagrupar activos existentes, impórtalos en un proyecto nuevo con las etiquetas que quieras. Una
importación de video desde el navegador y una importación de un dataset etiquetado no admiten una
etiqueta declarada; una importación puede llevar la que nombra su formato; consulta
[import.md](import.md#formats).

## Lo que deliberadamente todavía no está

- **No hay eliminación.** Una fuente desaparece con la cascada de su proyecto y no antes. La
  pregunta que planteó la ingesta, sin embargo, ahora tiene respuesta: un activo **sobrevive** al
  comprobante del que vino. Eliminar una fuente no debe llevarse el activo, sus anotaciones, su
  membresía al dataset ni las releases que lo nombran, así que un futuro `SourceService.delete`
  borra `asset.source_id` en lugar de propagarse en cascada a través de él, y tiene que hacerlo
  él mismo, porque esa columna deliberadamente no es una clave foránea (consulta
  `adapters/_tables.py` para saber por qué y cuánto cuesta).
- **No hay evento.** Registrar una fuente no anuncia nada. `IngestCompleted` es el evento que
  emite esta área, y le pertenece al [pipeline de ingesta](ingest.md).
- **No se puede editar un grupo de captura.** `group_label` se escribe una sola vez, en la primera
  llegada de un activo; consulta [Declarar un grupo de captura](#declaring-a-capture-group).
- **No hay tipos remotos.** `SourceKind` es un conjunto cerrado que crece mediante un cambio
  deliberado del kernel respaldado por un método de servicio; consulta el docstring del propio
  enum para saber por qué es un enum mientras que `DatasetChange.operation` es un `str` simple.
