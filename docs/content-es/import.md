# Importación

Usa la importación para traer a VisionSet un dataset etiquetado existente. Una importación lee un
formato como COCO, KITTI o nuScenes, crea activos para los archivos multimedia y guarda las
anotaciones con procedencia `import`. Crea un esquema si el proyecto no tiene ninguno y abre el
trabajo como un lote aprobado. Inicia el lote para revisar o corregir las etiquetas antes de
promoverlo. Consulta
[la decisión sobre la importación como lote etiquetado](architecture/decisions/an-import-is-a-labeled-batch.md).

Ejecuta la importación mediante el SDK, la CLI o MCP con un directorio accesible para ese proceso.
La [guía de interfaces](surfaces.md) enumera los puntos de entrada para importar e ingerir archivos
multimedia.

## Qué hace una importación

1. **Lee la fuente.** Un plugin importador, elegido por el nombre del formato, lee el directorio y
   devuelve las clases, las imágenes (o los escaneos de nubes de puntos) por ruta relativa, las
   etiquetas de cada una y un reporte de todo lo que no pudo representar. No escribe nada. Un dataset
   de escaneos declara además el [marco](sources.md#point-cloud-directories-and-their-frame) en el que
   están escritos sus escaneos y etiquetas.
2. **Planifica.** Cada imagen enumerada se decodifica y se compara por contenido con los activos del
   proyecto. Una imagen que la fuente nombra pero no contiene, una imagen fuera de cualquier
   secuencia cuyos bytes repiten los de otra, y una etiqueta totalmente fuera de su imagen se añaden
   al reporte de pérdidas.
3. **Confirma.** Las imágenes se almacenan por hash de contenido, como las almacena la
   [ingesta](ingest.md); un proyecto sin esquema recibe la versión 1 a partir de las clases del
   dataset; se escriben las etiquetas y un lote, y el lote se aprueba, en una sola transacción. La
   aprobación inicializa cada activo etiquetado como `annotated`. No se completa ni se promueve nada.

Un dataset de imágenes puede además ordenar algunas de sus imágenes en **secuencias**, como los
segmentos de OpenLane, las secuencias de MOTChallenge o las tareas de video de CVAT, y nombrar el
objeto que dibuja cada etiqueta dentro de una: su **ID de track**. Cada secuencia que contiene un
activo que la ejecución crea o etiqueta se convierte en una fuente `image_sequence` nueva, con una
aparición de fotograma por cada posición que contiene, y cada ID de track que hay en ella se convierte
en un track de esa fuente con el ID como su `external_id`, que observa las etiquetas que escribe la
ejecución; las reglas están en
[un track observa apariciones de fotogramas](architecture/decisions/a-track-observes-frame-occurrences.md).
Cada importación escribe sus propias fuentes, así que el mismo ID en dos secuencias, o en dos
importaciones de una, son dos tracks y nunca se fusionan. Una posición cuya imagen la fuente no
contiene es un hueco, y una cuyos bytes repiten una imagen anterior es una aparición del activo de esa
imagen; dentro de una secuencia, anterior significa anterior en el orden propio de la secuencia, no en
el orden de las rutas. Sus etiquetas van a ese activo en lugar de perderse: una etiqueta con track
siempre se convierte en una anotación propia, porque un track observa cada aparición mediante una
anotación distinta, y una sin track se añade solo cuando el activo no tiene ya una etiqueta igual, así
que nunca se apila. Un clip completamente estático (todos los fotogramas con los mismos bytes) es por
tanto un solo activo que contiene una anotación por cada etiqueta con track por fotograma, N cajas
idénticas para un track que permanece quieto durante N fotogramas. Un track toma la clase de su
primera etiqueta en el orden de la secuencia: una etiqueta posterior del mismo ID y otra clase, o una
segunda etiqueta de un mismo ID en un fotograma, se conserva sin track y se reporta como una pérdida
`attribute`. El plan cuenta las `sequences` que escribiría una confirmación y los `tracks` sobre las
etiquetas que escribiría, así que una nueva ejecución que no escribe nada no cuenta ninguno; la
ejecución devuelve las fuentes en `source_ids` y cuenta `tracks_written`. Un track observa etiquetas
2D en imágenes y admite un solo tipo de geometría, y una caja rotada cuenta como caja: una etiqueta
posterior del mismo ID y otro tipo de geometría se conserva sin track y se reporta del mismo modo.

Un dataset de escaneos puede ordenar sus escaneos de la misma forma, como lo hace una escena de
nuScenes: cada secuencia que contiene un escaneo que la ejecución crea o etiqueta se convierte en una
fuente `point_cloud_sequence` nueva, y cada ID de track, en un track sobre sus etiquetas `cuboid_3d`.
Las reglas son las de la secuencia de imágenes, con dos diferencias. Un escaneo cuyos puntos repiten
uno anterior es una aparición del activo de ese escaneo, pero sus propias etiquetas se pierden, como
ha ocurrido siempre con un escaneo repetido. Y una secuencia puede declarar la posición de cada
fotograma, de modo que un lugar en el orden del dataset sin escaneo, como una muestra de nuScenes
sin fotograma clave de LIDAR_TOP, es un hueco en lugar de desplazar al resto. La secuencia no
declara ningún marco de escaneo: cada escaneo sigue siendo un activo de la fuente de nube de puntos
en la raíz de la importación, que declara el marco en el que se leen sus cuboides.

Un dataset de escaneos se diferencia en tres aspectos. Un escaneo sin encabezado se almacena como un
PCD binario de sus propios bytes, así que es un activo `point_cloud` como uno ingerido, con su vista
previa. La misma transacción escribe en el directorio de importación una fuente de nube de puntos que
declara el marco del dataset, o reutiliza la que ya exista allí; una que ya esté allí y declare otro
marco rechaza la importación con `CALIBRATION_IN_USE`, igual que un escaneo que ya esté en el
proyecto bajo una fuente de otro marco, porque sus etiquetas se leerían en otros ejes. Lo primero se
rechaza incluso cuando ninguno de los escaneos de la fuente tiene una etiqueta, caso en el que
registrar el directorio directamente con otro marco reemplazaría la declaración: una importación
nunca vuelve a declarar un marco, así que registra primero el directorio con el marco de la
importación cuando nada dependa del anterior. El marco de cada escaneo etiquetado se comprueba de
nuevo dentro de la transacción de la confirmación, bajo el bloqueo de escritura que toma un cambio de
marco, así que un marco declarado de nuevo mientras se almacenaban los escaneos rechaza la
importación en lugar de dejar una etiqueta en ejes que su fuente ya no declara. Una etiqueta de
escaneo no tiene una imagen fuera de la cual caer, así que ninguna se descarta por su posición. El
plan cuenta `scans` y nombra el `frame`. Un escaneo puede nombrar un `group_label` (el conjunto al
que la fuente dice que pertenece, como una escena de nuScenes) y un activo nuevo lo conserva como
procedencia; un activo que ya está en el proyecto conserva lo que tenía al llegar. La ingesta de un
directorio declara la misma etiqueta de grupo para todo lo que crea; consulta
[sources.md](sources.md#declaring-a-capture-group).

Una importación nunca cambia un esquema existente. Una etiqueta cuya clase o geometría el esquema
activo no puede aceptar rechaza toda la importación, igual que una etiqueta que caería en un activo
que ya está en el dataset o que pertenece a otro lote.

**Especificaciones de puntos clave.** Un importador puede dar a una clase de puntos clave una
especificación de puntos clave (`coco` a partir de `keypoints` y `skeleton` de una categoría,
`ultralytics` como `kp1` a `kpN` a partir de `kpt_shape`). Sin esquema, la versión que crea la
importación la incluye. Contra un esquema activo no se consulta la especificación de la fuente: la del
propio esquema nombra los puntos, y una etiqueta de puntos clave con otra cantidad rechaza la
importación (`KEYPOINT_COUNT_MISMATCH`), como lo hace la escritura de una anotación.

**Atributos.** Un importador puede definir atributos en una clase y dar valores de atributos a cada
etiqueta. Sin esquema, la versión que crea la importación declara cada clase con las definiciones que
le da la fuente. Cada valor se juzga entonces contra la clase en la que cae (la del esquema activo, o
la que crea la importación) con la regla que usa la escritura de una anotación: un valor que la clase
no declara, o uno que su definición rechaza, es una pérdida `attribute` contada por clase y nombre de
atributo, y la etiqueta se conserva sin él. Una etiqueta a la que entonces le falta un atributo que
su clase exige es solo una pérdida `label` y no se escribe. Un esquema existente nunca se amplía para
admitir un valor, y las definiciones que da una fuente no se consultan contra uno. Si una etiqueta ya
está en su activo se decide por clase y geometría: una que ya está no se vuelve a escribir, y cuando
está con otros valores de atributos (una nueva ejecución después de que la fuente cambiara un valor,
o un fotograma de secuencia repetido cuya etiqueta difiere solo en sus valores) se conservan los
valores almacenados y la diferencia es una pérdida `attribute`, nunca una operación nula silenciosa.

## Las pérdidas requieren consentimiento, por tipo

Que una importación pierda algo depende del archivo concreto, no del formato: un archivo COCO de
cajas, polígonos y máscaras RLE se importa entero; uno con regiones crowd, polígonos de varias
partes o puntos clave (cuyas cajas no se conservan) no. Por eso el reporte de pérdidas se calcula a
partir del contenido, y una confirmación que descartaría algo se rechaza con `IMPORT_NOT_CONSENTED`
salvo que quien llama consienta cada **tipo** de pérdida que reporta:

| Tipo | Qué se descarta |
| --- | --- |
| `class` | Una clase que el esquema del proyecto no declara y que ninguna etiqueta usa; una etiqueta de CVAT que no nombra ninguna geometría que tenga el dominio. |
| `geometry` | La caja (y cualquier segmentación de COCO) de una fila de puntos clave de COCO o de una fila de pose `ultralytics`, cuyos puntos clave se conservan; parte de una forma para la que el kernel no tiene tipo, o que ningún importador lee todavía, como los puntos clave de `yolov5-yaml`, los puntos clave en una categoría COCO que no nombra ninguno, las partes de VOC, los puntos 3D de carril o una visibilidad por vértice inutilizable, mientras que la forma en sí se conserva; una fila `yolo-obb` o `dota` cuyas esquinas solo se acercan a un rectángulo, conservada como el rectángulo más cercano; o un polígono COCO de varios anillos, conservado como una máscara rasterizada en los centros de píxel; o una clave `coordinates` de Create ML distinta de `x`, `y`, `width` y `height`, con la caja conservada; o los puntos de clic en extremos de Open Images (`XClick1X` ... `YClick4Y`), con la caja conservada; o la máscara de instancia o los puntos clave de una caja TFRecord, con la caja conservada. |
| `label` | Una etiqueta completa: una máscara RLE de COCO mal formada o que no tiene el tamaño de su imagen, una máscara `segmentation-png` sin imagen o que no tiene el tamaño de su imagen, un mapa de profundidad `depth-tiff` o `kitti-depth` sin imagen, los píxeles que marca un ID de ignorar de `segmentation-png`, los píxeles vacíos de una imagen panóptica de COCO, un mapa de segmentos panóptico que no tiene el tamaño de su imagen o un segmento que no nombra ninguna categoría declarada, una etiqueta fuera de su imagen, una etiqueta a la que le falta un atributo que su clase exige, una fila MOT cuyo `conf` la marca como ignorada, una forma de CVAT para la que el dominio no tiene geometría (puntos, elipse, cuboide, máscara, esqueleto) o una caja de CVAT cuyo `rotation` no es un número finito, una forma de LabelMe que no sea un rectángulo ni un polígono, o una con un número erróneo de puntos, una anotación de Create ML sin etiqueta, una caja de Open Images en un `ImageID` para el que la fuente no tiene imagen, una caja TFRecord en un ejemplo sin imagen `image/encoded`, una fila `yolo-obb` o `dota` cuyas cuatro esquinas no se acercan a un rectángulo o no encierran área. |
| `image` | Una imagen que la fuente nombra pero no contiene, o una fuera de cualquier secuencia cuyos bytes repiten una imagen anterior; sus etiquetas se van con ella. Un fotograma de secuencia que repite uno conserva sus etiquetas en el activo de esa imagen. Un fotograma de cámara de nuScenes, que no se lee. Una imagen `segmentation-png` sin archivo de máscara, que no se importa. Una imagen de LabelMe presente solo como `imageData` incrustado. Un `ImageID` de Open Images sin imagen en el directorio de su partición, contado por archivo de cajas. Un ejemplo TFRecord sin imagen `image/encoded`, contado por archivo de registros. |
| `scan` | Un escaneo cuyos puntos repiten los de un escaneo anterior, o uno que falta en la fuente; sus etiquetas se van con él. Un barrido (sweep) o fotograma de radar de nuScenes, que no se lee. |
| `attribute` | Un valor de atributo que su clase no declara o no acepta, o uno que una etiqueta ya presente en su activo tiene de otra forma, y los extras que el importador no conserva, como un valor de atributo de COCO que no es un string, un booleano ni un número, la marca `iscrowd` de COCO (la región se conserva como una etiqueta común), `flip_idx` de un dataset de pose `ultralytics`, las marcas difficult o de pose de VOC, una marca `difficult` de DOTA distinta de `0` o `1`, una calibración de cámara de OpenLane, un ID de track fuera de una secuencia o uno que un track no puede tener, la razón de visibilidad de una caja MOT o la ausencia de identidad (un `id` que no es positivo), una definición de atributo de CVAT para la que el dominio no tiene tipo o el rango de un número, `occluded`, `z_order`, `group_id`, un `subset` y la interpolación que CVAT expandiría, un `group_id` de LabelMe, las marcas de imagen, una marca de forma que no es un booleano y las claves que LabelMe no define, las claves que una entrada o anotación de Create ML no define, un `LabelName` (MID) de Open Images distinto de su `DisplayName`, un `Source` no vacío y las columnas que el conjunto documentado del archivo de cajas no contiene, un `image/object/area` de TFRecord, cualquier característica fuera del esquema de Object Detection, un `image/source_id` distinto del nombre del archivo sin extensión y un `display_name` del mapa de etiquetas distinto de su `name`, un `iscrowd` `1` de un segmento panóptico de COCO, un `isthing` `0` de una categoría, un `supercategory` distinto de su nombre, su `color` y cualquier otro campo panóptico que no tenga lugar en el esquema, el truncamiento, la oclusión, el alpha y la calibración de KITTI, los atributos, la visibilidad, los conteos de puntos, las poses y los campos de una escena de nuScenes distintos de su nombre, y los tokens de instancia de una escena que no se puede ordenar o cuyo nombre no puede nombrar una fuente. |

El rechazo lleva el reporte completo en su `detail.losses`. Inspeccionar la fuente primero devuelve el
mismo reporte y no escribe nada; su `loss_kinds` es exactamente lo que la confirmación tiene que
consentir, y sus `conflicts` son lo que rechazaría la confirmación consienta lo que consienta.

## Volver a ejecutar

Una importación es de una sola vez, no una sincronización. Ejecutar de nuevo la misma fuente no añade
ningún activo, porque los activos se direccionan por contenido, ni ninguna etiqueta que ya esté en su
activo; cuando no hay nada nuevo no crea ningún lote, ni fuente ni track. Una nueva ejecución que sí
escribe coloca cada secuencia que toca como una fuente nueva, cuyos tracks observan solo las etiquetas
que escribió esa ejecución. Una vez que un revisor ha cambiado una etiqueta importada, la versión de
la fuente vuelve a ser nueva y cae en un activo que un lote contiene, así que la nueva ejecución se
rechaza.

## En la terminal y desde un agente

```sh
visionset import coco ./coco-export --project road-signs --dry-run
visionset import coco ./coco-export --project road-signs --consent-lossy label
```

`--dry-run` imprime el reporte de pérdidas y termina con 1 cuando el mismo comando sin esa opción se
rechazaría. El ID del lote va a stdout. Consulta [cli.md](cli.md#visionset-import).

Por MCP, `inspect_import` devuelve el plan e `import_dataset` confirma, con `consent_lossy` indicando
los tipos que se aceptan. Consulta [mcp-tools.md](mcp-tools.md).

## Formatos

| Formato | Lee | Se reporta como pérdida |
| --- | --- | --- |
| `coco` | `annotations/instances_*.json` con imágenes en `images/<fold>/` o `images/`, la disposición que escribe el exportador COCO, o `person_keypoints_*.json` cuando no hay archivo de instancias; cajas, polígonos de un solo anillo y objetos `segmentation` en RLE (`counts` como cadena comprimida o lista sin comprimir, `size` `[height, width]`) como máscaras; los nombres en `keypoints` de una categoría y su `skeleton` con base 1 como su especificación de puntos clave, y cada una de sus filas que lleve un arreglo `keypoints` como una etiqueta de puntos clave de tripletas `(x, y, v)` (una fila suya sin él conserva su forma) | `iscrowd` (la región se conserva), un polígono de varios anillos (se conserva como una sola máscara rasterizada), una máscara RLE mal formada o que no tiene el tamaño de su imagen, la caja y la segmentación de una fila de puntos clave (`geometry`), un arreglo de puntos clave que no tiene una tripleta por nombre o cuyo `v` no es `0`, `1` ni `2` (`label`), puntos clave en una categoría que no nombra ninguno, subtítulos y otros archivos que no son de instancias (un archivo `person_keypoints_*` junto a uno de instancias repite sus objetos), un valor de atributo que no es cadena, booleano ni número. Una especificación de puntos clave mal formada, o una categoría con dos especificaciones, rechaza la fuente. Los archivos panópticos no se leen |
| `coco-panoptic` | `panoptic_*.json` en `annotations/` o en la raíz, el PNG RGB de segmentos de cada imagen en el directorio con el nombre del JSON (junto a él o en la raíz), imágenes en `images/<split>/`, `images/`, `<split>/` o la raíz; cada segmento como una máscara de su categoría | Píxeles vacíos, un PNG que no tiene el tamaño de su imagen, un segmento de una categoría no declarada (`label`); `iscrowd` 1, `isthing` 0, `supercategory`, `color` y otros campos (`attribute`) |
| `depth-tiff`, `kitti-depth` | Imágenes y sus mapas de profundidad emparejados por nombre, según declare un descriptor `depth.json` en la raíz: `images/` + `depth/`, con directorios de partición cuando los nombra; un TIFF flotante de 32 bits en metros (`depth-tiff`) o un PNG de 16 bits de conteos (`kitti-depth`, 1/256 m y `0` para ausencia de medición salvo que el descriptor declare otros). Ninguna etiqueta | Un mapa de profundidad sin imagen (`label`). La falta de descriptor, una unidad distinta de metros, distancia por rayo o una escala en muestras flotantes rechaza la fuente; un mapa que no tiene el tamaño de su imagen o que contiene una distancia cero o negativa rechaza la importación |
| `segmentation-png` | Imágenes y máscaras PNG de índices de clase emparejadas por nombre, dispuestas según declare un descriptor `segmentation.json` en la raíz: `images/` + `masks/`, con directorios de partición cuando los nombra, o `JPEGImages/` + `SegmentationClass/` de Pascal VOC; una máscara por clase presente en cada imagen | Píxeles ignorados, una imagen sin máscara (no se importa), una máscara sin imagen o que no tiene el tamaño de su imagen. La falta de descriptor, un modo PNG que la codificación no lee, un ID que el descriptor no declara o un color fuera de su paleta rechaza la fuente |
| `openlane-2d` | `labels/**/*.json`, un documento por imagen que la nombra en `file_path`, la disposición que escribe el exportador OpenLane 2D; carriles como polilíneas en la disposición `uv` del proyecto original o los puntos del exportador antiguo, con su `visibility` por vértice; cada directorio `segment-*` como una secuencia de imágenes y los `track_id` de sus carriles como tracks | Puntos 3D (`xyz`), una calibración de cámara, un ID de track fuera de una secuencia `segment-*`, un `attribute` de carril distinto de `0` a `4` o del eco del exportador antiguo, una `visibility` que no tiene un `0` o `1` por punto (el carril se conserva sin ella), carriles mal formados |
| `ultralytics` | `data.yaml` con `names` e imágenes en cualquier directorio `images/`, etiquetas en la ruta `labels/` correspondiente, la disposición que escribe el exportador; cajas (cuatro valores) y polígonos (seis o más, una cantidad par); con `kpt_shape: [N, 2 or 3]`, cada fila como `class cx cy w h` y `N` puntos de `x y` o `x y v`, una etiqueta de puntos clave por fila, cada clase una clase de puntos clave cuya especificación nombra de `kp1` a `kpN` sin esqueleto; o un árbol de clases (directorios `train`/`val`/`test` de directorios de clase) como tags | Filas mal formadas, un índice de clase desconocido, una caja de área cero o totalmente fuera, un archivo de etiquetas sin imagen, las etiquetas de una imagen cuyo tamaño no se puede leer; en un dataset de pose, la caja de cada fila (`geometry`), `flip_idx` (`attribute`) y una fila que no tiene la longitud de `kpt_shape` o cuyo `v` no es `0`, `1` ni `2` (`label`). Un `kpt_shape` que no nombra ningún punto clave, o cuya longitud no tienen la mayoría de las filas de etiquetas, rechaza la fuente |
| `yolov5-yaml` | La misma disposición con `nc` y una lista de `names`; una fila de pose conserva su caja | Como `ultralytics`, pero los puntos clave de un dataset de pose son una pérdida `geometry` |
| `darknet` | `obj.names` (y `obj.data`) con la misma disposición de `images/` y `labels/` | Como `ultralytics`, salvo los datasets de pose |
| `yolo-obb` | La disposición y el `data.yaml` de `ultralytics`, cada fila un índice de clase y cuatro esquinas normalizadas; cada una una caja rotada | Esquinas que solo se acercan a un rectángulo, conservadas como el rectángulo más cercano y una pérdida `geometry`; una fila que no es una clase y exactamente ocho números, cuatro esquinas que no se acercan a un rectángulo o no encierran área, un índice de clase desconocido, una caja totalmente fuera de su imagen, un archivo de etiquetas sin imagen, las etiquetas de una imagen cuyo tamaño no se puede leer |
| `dota` | Imágenes en cualquier directorio `images/`, etiquetas en la ruta `labelTxt/` correspondiente (`<fold>/images` y `<fold>/labelTxt`, como las disponen el benchmark y el exportador), cada fila cuatro esquinas en píxeles, una categoría y un `difficult` opcional; cada una una caja rotada, la categoría su clase, un indicador `0` o `1` su atributo booleano `difficult` | Un indicador `difficult` distinto de `0` o `1`, conservado como la caja y perdido como indicador; esquinas que solo se acercan a un rectángulo, conservadas como el rectángulo más cercano y una pérdida `geometry`; una fila que no es ocho números, una categoría y a lo sumo un indicador, cuatro esquinas que no se acercan a un rectángulo o no encierran área, una caja totalmente fuera de su imagen, un archivo de etiquetas sin imagen |
| `icdar2015` | Cada imagen de la fuente, emparejada con su `gt_<stem>.txt` junto a ella, en el directorio `gt/` que sustituye el último segmento `images/`, o como el único archivo con ese nombre en la fuente (las carpetas `ch4_training_*` propias de la competencia); cada fila ocho coordenadas y una transcripción, con las comas conservadas; se aceptan la marca de orden de bytes y CRLF; cada una un polígono de cuatro puntos de la clase `word`, con atributos `text` y `legible`, y `###` como `legible = false` sin transcripción. Importa una partición a la vez cuando hay imágenes con el mismo nombre en varias carpetas y la disposición no es `images/` junto a `gt/`: con dos archivos de ground truth de un mismo nombre y sin un directorio `gt/` espejo, no se lee ninguno y sus filas se cuentan como pérdidas `label` | Una fila que no es ocho números y una transcripción, una región sin área o totalmente fuera de su imagen y un archivo de ground truth sin imagen, cada uno una pérdida `label` |
| `voc` | `Annotations/**/*.xml` con imágenes en `JPEGImages/`; cajas | Valores de pose, truncated, difficult y occluded distintos de sin especificar o `0`, otros hijos de `<object>`, partes, segmentación, un objeto sin nombre o sin caja, una caja de área cero o fuera de la imagen |
| `labelme` | Cada `.json` de la fuente que sea un objeto con `shapes`, un documento LabelMe por imagen, con `imagePath` resuelto respecto al directorio del documento; las formas `rectangle` como cajas y las formas `polygon` (o sin `shape_type`) como polígonos, en píxeles tal como están escritos; los `flags` de una forma como atributos booleanos y una `description` no vacía como atributo de cadena | Cualquier otro tipo de forma (`circle`, `line`, `linestrip`, `point`, `points`, `mask`, `oriented_rectangle`, ...), un rectángulo que no tiene dos puntos, un polígono de menos de tres, una forma sin área, sin etiqueta o totalmente fuera de su imagen, `group_id`, los flags de la imagen, otras claves, una imagen contenida solo como `imageData`. Un `imagePath` que sale de la fuente, JSON mal formado, una coordenada no finita o un `imageData` incorrecto rechazan la fuente |
| `createml` | Cada `.json` de la fuente que sea un arreglo de objetos con `image`, el JSON de anotación de detección de objetos de Apple Create ML, con cada `image` resuelta respecto al directorio del archivo y medida para conocer su tamaño; las `coordinates` de cada anotación (`x`, `y` el centro, `width`, `height`, en píxeles) como una caja, su `label` como su clase | Una anotación sin etiqueta o totalmente fuera de su imagen, otras claves de una entrada o anotación, otras claves de `coordinates` (se conserva como la caja y una pérdida `geometry`). Una `image` que sale de la fuente o no está en ella, una imagen ilegible, JSON o coordenadas mal formados, un número no finito o un ancho o alto no positivo rechazan la fuente |
| `open-images` | `<split>-annotations-bbox.csv` en la raíz (se permite un prefijo `oidv<N>-`), sus imágenes `<split>/**/<ImageID>.<ext>` medidas para conocer su tamaño y un `class-descriptions-boxable.csv` (o `class-descriptions.csv`) que asigna `LabelName` a `DisplayName`; cada fila una caja a partir de sus `XMin`, `XMax`, `YMin`, `YMax` normalizados, su clase el `DisplayName`, un `Confidence` distinto de `1` como su confianza, e `IsOccluded`, `IsTruncated`, `IsGroupOf`, `IsDepiction`, `IsInside` de `1` o `0` como atributos booleanos | Un `LabelName` distinto de su `DisplayName`, un `Source` no vacío, los puntos de clic en extremos (se conservan como la caja y una pérdida `geometry`), otras columnas, una caja totalmente fuera de su imagen, un `ImageID` sin imagen (una pérdida `image`, sus cajas pérdidas `label`). Una fila o encabezado mal formado, una coordenada no numérica o no finita, un máximo que no supera su mínimo, un `LabelName` sin descripción, dos `LabelName` usados que comparten un `DisplayName`, un `ImageID` en dos particiones o que coincide con dos imágenes, una imagen ilegible, un archivo de cajas de más de 4 GiB y un archivo de clases de más de 128 MiB rechazan la fuente |
| `tfrecord` | Registros `tf.train.Example` de TensorFlow Object Detection: `<split>.tfrecord` o `.record` en la raíz, un conjunto completo de fragmentos `<split>.tfrecord-00000-of-0000N`, o cualquiera de ellos comprimido con GZIP (detectado por su número mágico), junto a un `label_map.pbtxt`; cada registro una imagen de `image/encoded`, sus cajas de `image/object/bbox/{xmin,xmax,ymin,ymax}` normalizadas, la clase de `image/object/class/text` contrastada con `class/label` mediante el mapa de etiquetas, y `difficult`, `truncated`, `is_crowd` de `0` o `1` como atributos booleanos | Máscaras de instancia y puntos clave (una pérdida `geometry`, la caja se conserva), `image/object/area` y otras features, un `image/source_id` distinto del nombre del archivo sin extensión, un `display_name` del mapa de etiquetas distinto de su `name`, un ejemplo sin `image/encoded` (una pérdida `image`, sus cajas pérdidas `label`). Una feature del tipo equivocado, un mapa de etiquetas mal formado (ID `0`, un ID o nombre repetido), una clase o ID desconocidos, un texto e ID que no concuerdan, una coordenada fuera de `[0, 1]` o un máximo que no supera su mínimo, un tamaño declarado que la imagen no tiene, una imagen ilegible, un conjunto incompleto de fragmentos y un registro que falla su CRC, truncado o seguido de basura rechazan la fuente |
| `classification` | `labels.csv` (`image`, `class`) y `classes.txt` junto a `images/`; un tag por fila | Una fila que nombra una clase que `classes.txt` no declara, una segunda fila de una clase en una misma imagen, una fila mal formada, una fila sin imagen o sin clase |
| `classification-dir` | Directorios de clase: `<split>/<class>/<picture>` con las particiones `train`, `val` (o `valid`, `validation`) y `test`, o `<class>/<picture>` cuando no hay directorio de partición; cada imagen como un tag de la clase de su directorio, cada directorio de clase una clase, incluido uno vacío | Una imagen fuera de todo directorio de clase, un archivo en un directorio de clase que no es una imagen que esta importación lea, una imagen o un directorio a nivel de partición cuyo nombre empieza con un punto (`image`). Un directorio dentro de un directorio de clase, directorios de partición junto a otros directorios, dos directorios que nombran una misma partición, nombres de clase sin normalización NFC o que coinciden al ignorar mayúsculas, una imagen archivada en dos clases, un enlace a un directorio o hacia fuera de la fuente rechazan la fuente |
| `kitti` | Una partición de detección de objetos 3D: escaneos `velodyne/*.bin`, `label_2/*.txt` y `calib/*.txt`, en la raíz o en `training/` y `testing/` (o los `train/`, `val/`, `test/` que escribe el exportador); cajas como `cuboid_3d` en el marco `lidar_flu` | Regiones `DontCare`, el `bbox` 2D en la imagen de cada caja, truncamiento, oclusión y alfa, la calibración en sí, una puntuación fuera de 0 a 1, una etiqueta sin escaneo, la falta de una calibración utilizable, una línea mal formada o una dimensión no positiva |
| `mot` | Secuencias MOTChallenge (MOT16/17/20): cada directorio con un `seqinfo.ini`, sus fotogramas `<imDir>/<frame:06d><imExt>` para los fotogramas 1 a `seqLength`, y las cajas de `gt/gt.txt` con `gt/labels.txt` como tabla de clases; cada secuencia como una secuencia de imágenes y sus ID como tracks | Una fila cuyo `conf` es `0` (ignorada), la `visibility` de cada caja, la identidad de una fila cuyo `id` no es positivo (la caja se conserva sin track), los fotogramas que la secuencia nombra pero no contiene; `det/det.txt` no se lee. Una fila o un `seqinfo.ini` mal formados rechazan la fuente |
| `cvat-images` | CVAT for images 1.1: cada `annotations.xml` con elementos `<image>`, sus imágenes en `images/` junto a él; cajas, cajas rotadas, polígonos, polilíneas y tags a nivel de imagen | Puntos, elipses, cuboides, máscaras, esqueletos, una caja cuya `rotation` no es un número finito, definiciones de atributo de un tipo de entrada para el que el dominio no tiene equivalente, `occluded`, un `z_order` distinto de cero, un `group_id`, un `subset` distinto de `default`, un segundo tag de una clase en una imagen. Un documento mal formado rechaza la fuente por archivo y línea |
| `cvat-video` | CVAT for video 1.1: cada `annotations.xml` con elementos `<track>`, sus fotogramas `images/frame_<frame:06d><ext>` junto a él; cada tarea como una secuencia de imágenes y los ID de sus tracks como tracks, con cajas, cajas rotadas, polígonos y polilíneas por fotograma y `<tag frame>` como tags sin track | Tracks de formas para las que el dominio no tiene geometría, una caja cuya `rotation` no es un número finito, definiciones de atributo de un tipo de entrada para el que el dominio no tiene equivalente, `occluded`, `z_order`, `group_id`, la marca `keyframe="0"` de un fotograma interpolado, los fotogramas que CVAT interpola entre formas almacenadas o arrastra hasta el final de la tarea, los fotogramas que la tarea cuenta pero no contiene. Un documento mal formado rechaza la fuente por archivo y línea |
| `nuscenes` | Una raíz de datos: una carpeta de versión (`v1.0-mini`, `v1.0-trainval`, ...) de tablas JSON junto a `samples/LIDAR_TOP/*.pcd.bin`; los fotogramas clave de LIDAR_TOP, cajas como `cuboid_3d` en el marco `lidar_rfu`, el nombre de escena de cada fotograma clave como su etiqueta de grupo, cada escena como una secuencia de nubes de puntos en el orden de sus muestras y cada `instance_token` como un track | Atributos, visibilidad, `num_lidar_pts` y `num_radar_pts`, la descripción, el registro y el mapa de una escena, la pose propia (ego) y la calibración en sí, una caja inclinada más de 6 grados, una caja mal formada o una dimensión no positiva, una anotación cuya muestra no tiene fotograma clave de LIDAR_TOP, los barridos (sweeps) y los datos de todos los demás sensores |

Esta tabla dice qué lee cada importador. Qué se ha comprobado, y cómo, está en la
[matriz de verificación](architecture/backend/formats.md#verification-matrix): por formato y
dirección, las pruebas registradas para él y si cada una es un fixture, una ida y vuelta a través
del exportador o un lector independiente. `visionset format matrix` la imprime para los formatos
instalados aquí.

**Atributos COCO.** Los valores de atributo de una etiqueta se leen del objeto `"visionset"` que
el exportador escribe en cada anotación y, si no, de los `attributes` propios de la fila, tal como
los escribe la exportación COCO de CVAT; cuando están ambos, los de la fila son una pérdida
`attribute`. Una cadena, un booleano o un número se traslada; cualquier otra cosa es una pérdida
`attribute`. COCO no tiene definiciones de atributo, así que una clase define cada atributo por el
primer valor que ve (`number`, `boolean` o `string`), nunca obligatorio y sin opciones ni valor
predeterminado. Por lo tanto, una exportación COCO importada en un proyecto cuyo esquema ya
declara los atributos se lee de vuelta con los mismos valores; en un proyecto sin esquema, un
`select` se lee de vuelta como `string`.

**Máscaras COCO.** Un objeto `segmentation` es una máscara RLE: `counts` es la cadena comprimida
de COCO o la lista sin comprimir de tramos con la que se escribe una región crowd, sobre los
píxeles en orden por columnas, y `size` es `[height, width]`, que debe ser igual a `height` y
`width` de la entrada de imagen; una máscara de otro tamaño, o unos conteos que no cubren
exactamente esa cantidad de píxeles, es una pérdida `label`. Una entrada de imagen sin tamaño
difiere la comprobación a la imagen misma, antes de confirmar. Una lista de un anillo es un
polígono, como antes, y también lo es una lista cuyos otros anillos tienen menos de tres puntos o
no tienen área. Una lista de varios anillos es un objeto dibujado por partes, lo que requiere
`width` y `height` en la entrada de imagen (sin ellos, una pérdida `label`), y el polígono de
VisionSet tiene un solo anillo, así que cada parte se rasteriza por separado en los centros de
píxel (un píxel se enciende cuando su centro está dentro) y las partes se unen en una sola máscara
(una parte dentro de otra no es un agujero), lo que se reporta como una pérdida `geometry`. La
rasterización pierde lo que es más fino que un píxel, y `pycocotools` rasteriza polígonos con su
propia regla, así que la máscara puede diferir de `annToMask` en los bordes; las máscaras RLE se
leen con exactitud. VisionSet no tiene indicador crowd: una fila con `iscrowd` `1` conserva su
forma (un RLE crowd pasa a ser una máscara común, un polígono crowd un polígono común) y el
indicador es una pérdida `attribute`. Los agujeros, las regiones desconectadas y una máscara que
es toda fondo son píxeles como cualquier otro y se leen tal como están.

**Directorios de clase** (`classification-dir`). La disposición de etiqueta única que lee la
mayoría de las herramientas de clasificación, independiente del CSV multietiqueta
`classification`. Cuando la raíz de la fuente contiene `train`, `val`, `valid`, `validation` o
`test`, esos son los directorios de partición y cada directorio directamente dentro de uno es una
clase; `valid` y `validation` se leen como `val`, y dos directorios que nombran una misma
partición rechazan la fuente. Sin ellos, los directorios de nivel superior son las clases y la
fuente es un solo conjunto sin dividir. La partición no se importa, ya que ningún importador
importa una: la receta de partición de una release asigna las particiones, y una exportación sin
ella escribe cada imagen bajo `train`. Los directorios de partición junto a otros directorios
rechazan la fuente, ya que cualquiera de las dos lecturas sería una suposición.

Cada imagen lleva un tag, la clase de su directorio. Cada directorio de clase es una clase,
incluido uno vacío, y se ordenan por nombre según el orden de puntos de código. Los nombres se
conservan literalmente; uno que no está normalizado en NFC o no es UTF-8 válido, que contiene un
carácter de control o espacios al principio o al final, o que es igual a otro al ignorar
mayúsculas rechaza la fuente, nombrando los directorios. Un directorio dentro de un directorio de
clase rechaza la fuente en lugar de aplanarlo. Los mismos bytes en dos clases distintas rechazan
la fuente, nombrando ambas rutas: un dataset de directorios de clase da a una imagen una sola
clase, y leerlo como dos tags inventaría un hecho multietiqueta que la disposición no puede
declarar. Los mismos bytes dos veces en una clase quedan a cargo del tratamiento habitual que la
importación da a las imágenes repetidas.

Las entradas cuyo nombre empieza con un punto (`.DS_Store`, `.ipynb_checkpoints`) se omiten como
metadatos del sistema de archivos; una imagen omitida, y un directorio omitido directamente dentro
de una partición, donde iría una clase, son pérdidas `image`. Una imagen directamente en la raíz o
en un directorio de partición, y cualquier archivo en un directorio de clase que no sea una imagen
con uno de los sufijos que lee la importación (un `.gif`, un `.txt`), son pérdidas `image`, así
que la importación pregunta antes de dejarlos fuera; otros archivos fuera de los directorios de
clase, como un README, se ignoran. Un enlace a un directorio, y un enlace que se resuelve fuera de
la fuente, la rechazan.

**COCO panoptic** (`coco-panoptic`). Independiente de `coco`: la fuente contiene archivos
`panoptic_<split>.json` en `annotations/` o en su raíz, y ninguna otra cosa se lee como tal. Cada
uno lista `images`, `categories` y, por imagen, una anotación que nombra su PNG en `file_name` y
sus segmentos en `segments_info`. Los PNG están en el directorio con el nombre del archivo JSON,
junto a él (`annotations/panoptic_val2017/`) o en la raíz de la fuente, y las imágenes en
`images/<split>/`, `images/`, `<split>/` o la raíz, el primero que exista, así que el
`annotations/panoptic_val2017.json` propio de COCO junto a `val2017/` se lee tal como se
descarga. Un PNG es RGB, el ID de segmento de cada píxel es `R + 256 × G + 65536 × B`, y `0` es
vacío; nunca se lee como una máscara de índices de clase.

Cada segmento pasa a ser una etiqueta `mask` de su categoría, exactamente los píxeles que tienen
su ID, así que un segmento que envuelve a otro conserva su agujero y dos segmentos nunca comparten
un píxel. Cada categoría declarada se importa como una clase de máscara, se use o no. VisionSet no
tiene indicador thing/stuff ni crowd y no conserva ID de segmento ni de imagen: una categoría con
`isthing` `0` es una clase común, una pérdida `attribute` una vez por categoría, como también lo
son un `supercategory` distinto de su propio nombre, un `color` y cualquier otro campo de
categoría; un segmento con `iscrowd` `1` se conserva como una máscara común, una pérdida
`attribute`, al igual que cualquier campo de segmento además de `id`, `category_id`, `area`,
`bbox` e `iscrowd`. `bbox` y `area` se leen de los píxeles, no del archivo. Los píxeles vacíos son
una pérdida `label` una vez por imagen: marcan un área que se dejó sin etiquetar o ambigua, que
ninguna geometría contiene, y se leen de vuelta como sin etiquetar. Un segmento cuyo
`category_id` no está declarado es una pérdida `label` y sus píxeles quedan sin etiquetar; un PNG
de un tamaño distinto al de su entrada de imagen es una pérdida `label` y la imagen se importa sin
etiquetar, igual que una imagen sin anotación.

El JSON y el PNG deben concordar, y cuando no lo hacen la importación se rechaza, por archivo e
ID: un ID que `segments_info` lista y el PNG no contiene, un ID que el PNG contiene y
`segments_info` no lista, un ID de segmento dado dos veces en una imagen o `0`, un PNG que falta,
es ilegible o no es RGB, un ID de imagen o de categoría dado dos veces, una anotación que nombra
una imagen que el archivo no lista y una imagen anotada dos veces. Las rutas `file_name` no pueden
salir de la fuente.

En las pruebas no se ejecuta ningún lector panóptico externo; lo que se ha comprobado son los
fixtures construidos en las pruebas y la ida y vuelta a través del exportador.

**LabelMe JSON** (`labelme`). Se leen los documentos que escriben LabelMe 3.x a 7.x: `version`,
`flags`, `shapes`, `imagePath`, `imageData`, `imageHeight` e `imageWidth` de nivel superior, y
`label`, `points`, `shape_type`, `flags`, `group_id`, `description` y `mask` de cada forma. Un
archivo JSON que no es un objeto con `shapes`, como un reporte de exportación, no se lee; una
fuente sin ningún documento se rechaza. `version` no se comprueba. Un `rectangle` son dos esquinas
opuestas en cualquier orden y pasa a ser la caja entre ellas; un `polygon` son tres o más
vértices, conservados en orden sin agregar ni quitar una repetición de cierre; una forma sin
`shape_type` es un polígono, como la trata LabelMe 3.x. Ninguna coordenada se redondea, se recorta
ni se normaliza. No se convierte nada más: un `linestrip` no se lee como polilínea, ni un
`circle`, `point` u `oriented_rectangle` como nada, y cada uno es una pérdida `label`.

Solo se hace una correspondencia de atributos, porque solo ella es inequívoca: cada entrada de los
`flags` de una forma es un atributo booleano con ese nombre, y una `description` no vacía es el
atributo de cadena `description`; una clase define cada uno por la primera etiqueta que lo lleva.
Un flag cuyo valor no es booleano, o que se llama `description`, es una pérdida `attribute`.
`group_id` une formas en un solo objeto, algo que una etiqueta no puede decir, así que uno no nulo
es una pérdida `attribute` y la forma se conserva; también lo son los `flags` a nivel de imagen en
verdadero y cualquier otra clave no nula, como los colores de LabelMe 3.x.

`imagePath` no es confiable. Un `\` se lee como `/`, así que un archivo escrito en Windows se
resuelve; la ruta se une al directorio del documento y se normaliza, y una ruta absoluta, una
letra de unidad o una que sale de la fuente rechaza la importación. Un `..` que permanece dentro
de la fuente, como el que escribe LabelMe para un documento guardado aparte de su imagen, se
sigue. Una ruta que nombra un enlace que se resuelve fuera de la fuente se rechaza. Una imagen que
la fuente no contiene es una pérdida `image` de la importación, y una imagen que ningún documento
nombra se importa sin etiquetar. Un documento de más de 128 MiB se rechaza sin leerlo.

`imageData`, cuando está presente, se decodifica antes de que algo confíe en él: por encima de
64 MiB de texto base64 se rechaza sin decodificar, y en caso contrario debe ser base64 estricto
(sin espacios en blanco, sin prefijo `data:`) de una imagen que Pillow pueda leer y verificar, de
exactamente `imageWidth` por `imageHeight` cuando estos se indican; cualquier otra cosa rechaza la
importación. Sus píxeles no se importan: VisionSet ingiere el archivo vinculado, que LabelMe
escribe junto al documento. Una imagen contenida solo como `imageData` es una pérdida `image`, y
sus etiquetas con ella; extráela junto al documento bajo su `imagePath` para importarla.

Verificado contra el lector y el escritor propios de LabelMe 7.9.1: un archivo que este escribe,
con `imageData` incrustado, un `group_id` y un `linestrip`, se importa con exactamente las
pérdidas anteriores. Los archivos de versiones anteriores de LabelMe se leen según su forma
documentada y no se abrieron en esas versiones.

**Detección de objetos de Create ML** (`createml`). Se lee el JSON de anotación de detección de
objetos de Apple Create ML, y ninguna otra tarea de Create ML: un arreglo JSON de entradas
`{"image": <file name>, "annotations": [{"label": <class>, "coordinates": {"x", "y", "width",
"height"}}]}`, donde `x` e `y` son el centro de la caja y cada número está en píxeles, con `y`
creciendo hacia abajo. Cada `.json` de la fuente que sea un arreglo que contiene un objeto con una
clave `image` es un archivo así, de modo que una carpeta de Create ML o una exportación de
carpetas `train/`, `val/` y `test/` se leen por igual; otro JSON, como un reporte de exportación,
no se lee, y una fuente sin ningún archivo así se rechaza. Cada caja pasa a ser una caja de su
clase cuya esquina superior izquierda es el centro menos la mitad de la extensión, redondeada a
diez decimales para eliminar ruido de punto flotante; ninguna coordenada se recorta, así que una
caja que cruza el borde de su imagen se conserva como está escrita y solo una sin ningún píxel
dentro de su imagen es una pérdida `label`. Create ML no tiene atributos, así que no se define
ninguno.

El archivo no registra ningún tamaño de imagen, así que cada imagen que nombra se mide, tal como
la muestra un visor. Eso hace obligatoria la imagen: una `image` que la fuente no contiene, o que
no es una imagen legible, rechaza la importación en lugar de pasar a ser una pérdida `image`,
porque sus cajas no se podrían comprobar contra nada. `image` no es confiable y se resuelve como
el `imagePath` de LabelMe: respecto al directorio del archivo, `\` se lee como `/`, y se rechaza
cuando es absoluta, lleva una letra de unidad, sale de la fuente o nombra un enlace que se
resuelve fuera de ella. Una imagen nombrada dos veces se rechaza, y una imagen que ningún archivo
nombra se importa sin etiquetar.

Una coordenada ausente, que no es un número, que es `true` o `false` o no es finita, un `width` o
`height` cero o negativo, y una entrada, lista de anotaciones o `coordinates` que no tiene la
forma anterior rechazan la fuente por archivo. Una anotación sin `label` es una pérdida `label`;
cualquier otra clave no nula de una entrada o una anotación es una pérdida `attribute`, y
cualquier otra clave de `coordinates` (una rotación, por ejemplo) es una pérdida `geometry` que
conserva la caja. Un archivo de más de 256 MiB se rechaza sin leerlo. Comprobado contra el
esquema documentado; no había archivos escritos por el propio Create ML contra los cuales probar.

**Cajas de Open Images** (`open-images`). Se leen las anotaciones de cajas de Open Images V4 a V7,
y nada más del dataset: las etiquetas a nivel de imagen, las máscaras de segmentación, las
relaciones visuales, las narrativas localizadas y los metadatos de imagen son archivos separados
que este importador no abre, así que nunca se afirma leer ninguna máscara ni relación. La fuente
contiene en su raíz un archivo de descripciones de clase (`class-descriptions-boxable.csv` o
`class-descriptions.csv`, opcionalmente con el prefijo `oidv6-` u `oidv7-` tal como Google los
nombra, filas `LabelName,DisplayName` con o sin ese encabezado) y un
`<split>-annotations-bbox.csv` por partición (`train`, `validation`, `test` o cualquier otro
nombre, con el prefijo `oidv<N>-` también permitido), cuyas imágenes son
`<split>/**/<ImageID>.<ext>`. Dos archivos de clases, o dos archivos de cajas para una misma
partición, rechazan la importación por ambiguos.

El encabezado del archivo de cajas nombra sus columnas, en cualquier orden: `ImageID`,
`LabelName`, `XMin`, `XMax`, `YMin` y `YMax` son obligatorias, y se entienden `Source`,
`Confidence`, `IsOccluded`, `IsTruncated`, `IsGroupOf`, `IsDepiction`, `IsInside` y las columnas
de clic en extremos de V5+, de `XClick1X` a `YClick4Y`. Cualquier otra columna es una pérdida
`attribute` cuando una fila la rellena. Las coordenadas son fracciones del ancho y alto de la
imagen, que ningún archivo registra, así que cada imagen que un `ImageID` nombra se mide tal como
la muestra un visor; cada esquina es la fracción por ese tamaño, redondeada a diez decimales de
píxel, de modo que una caja escrita por el exportador se lee de vuelta con exactitud. Ninguna
coordenada se recorta, y una caja sin ningún píxel dentro de su imagen es una pérdida `label`.

La clase es el `DisplayName` de la fila, así que un MID de Open Images como `/m/0k4j` no se
conserva: un `LabelName` distinto de su `DisplayName` es una pérdida `attribute`, una entrada por
clase. Los ID de clase son cadenas opacas, así que el archivo de descripciones puede listarlos en
cualquier orden y con cualquier hueco, y solo se importan las clases que usa una caja conservada.
Un `LabelName` que el archivo no describe, uno descrito dos veces y dos `LabelName` usados que
comparten un `DisplayName` rechazan la importación en lugar de fusionar dos clases; un
`DisplayName` compartido que ninguna caja usa no se consulta.

Un `Confidence` de `1`, o vacío, es el ground truth de Open Images y no fija ninguna confianza;
cualquier otro valor en `[0, 1]` es la confianza de la etiqueta. Los cinco indicadores `Is*` pasan
a ser atributos booleanos con los mismos nombres para `1` y `0`; `-1` (desconocido) o vacío no fija
nada. Cualquier otro valor de indicador, una confianza fuera de `[0, 1]`, una coordenada que no es
un número finito, un máximo que no supera su mínimo, una fila con más o menos campos que el
encabezado y un encabezado mal formado rechazan la fuente por archivo y línea. Un `Source` no
vacío es una pérdida `attribute` y los puntos de clic en extremos una pérdida `geometry` que
conserva la caja.

Un `ImageID` es un nombre de archivo sin extensión (letras, dígitos, `_` y `-`), así que no puede
nombrar una ruta fuera del directorio de su partición, y un `ImageID` en los archivos de dos
particiones, o que coincide con dos imágenes (`a.jpg` y `a.png`), se rechaza. Un `ImageID` sin
imagen es una pérdida `image` y sus cajas son pérdidas `label`, porque los archivos publicados
listan todas las imágenes mientras que una descarga a menudo contiene un subconjunto; una imagen
que está presente pero es ilegible rechaza la importación. Una imagen que ninguna fila nombra se
importa sin etiquetar. Un archivo de cajas se lee fila por fila, pero cada caja que contiene se
guarda hasta que la importación retorna, así que un archivo de cajas de más de 4 GiB, o un archivo
de clases de más de 128 MiB, se rechaza una vez leída esa cantidad de bytes. Comprobado contra las
columnas documentadas; en ninguna prueba se leyeron archivos publicados por Google.

**TFRecords de TensorFlow Object Detection** (`tfrecord`). Lo que se lee es el esquema de dataset
`tf.train.Example` de la TensorFlow Object Detection API, no "un TFRecord": un archivo TFRecord es
solo un contenedor de registros con prefijo de longitud y verificados con CRC32C, y las features
de su interior dicen qué significa un registro. No se necesita TensorFlow ni protobuf; la
delimitación de los registros y el formato binario de protobuf se leen manualmente. La fuente
contiene en su raíz un mapa de etiquetas (`label_map.pbtxt`, u otro único `*.pbtxt`) y un archivo de
registros por partición: `<split>.tfrecord` o `<split>.record`, o un conjunto completo de fragmentos
`<split>.tfrecord-00000-of-0000N`. Un archivo que empieza con el número mágico de gzip, y no con
un encabezado de registro válido, se lee como comprimido con GZIP sea cual sea su nombre, así que
`<split>.tfrecord.gz` también se lee; se descomprime una vez, en un archivo temporal fuera de la
fuente. Una partición presente tanto entera como en fragmentos, un conjunto al que le falta un
fragmento, dos archivos para una misma partición, dos mapas de etiquetas o ninguno rechazan la
importación.

El mapa de etiquetas es texto protobuf: bloques `item { id: N name: "x" }`, donde se entienden
`display_name`, los comentarios, cualquiera de los dos tipos de comillas y los bloques anidados
como `keypoints { ... }`, y los demás campos se omiten. Una clase se nombra por su `name`, o por
su `display_name` cuando no tiene `name`; un `display_name` distinto del `name` es una pérdida
`attribute`. El ID `0` es el fondo que la API reserva y se rechaza, al igual que un ID negativo,
un ID o un nombre dados dos veces y un item sin ID o sin nombre. Cada clase del mapa de etiquetas
se importa, se use o no.

Cada registro es una imagen, con sus bytes en `image/encoded`. La importación los lee del
registro: una imagen se nombra `<record file>/<index>-<image/filename>`, una ruta que ningún
archivo puede tener, y el importador sirve la imagen correspondiente a través del puerto opcional
`OpensPictures`, así que no se desempaqueta nada dentro de la fuente. `image/height` e
`image/width`, cuando están presentes, deben ser el tamaño de la imagen decodificada. Un ejemplo
sin `image/encoded`, o con uno vacío, es una pérdida `image` y sus cajas son pérdidas `label`,
como lo es un `ImageID` de Open Images sin imagen; un ejemplo sin cajas es una imagen sin
etiquetas.

Las features admitidas, y sus tipos: `image/encoded`, `image/filename`, `image/source_id`,
`image/format` e `image/key/sha256` (bytes); `image/height` e `image/width` (int64);
`image/object/bbox/xmin`, `xmax`, `ymin` e `ymax` (float); `image/object/class/text` (bytes);
`image/object/class/label`, `image/object/difficult`, `image/object/truncated` e
`image/object/is_crowd` (int64). Cualquiera de ellas con otro tipo rechaza la fuente. Las cuatro
listas de coordenadas tienen un valor por caja, y las listas de clases e indicadores, uno por caja
o ninguno; cada coordenada es una fracción en `[0, 1]` con el mínimo por debajo del máximo, o la
fuente se rechaza. La clase de una caja es su `class/text`, que el mapa de etiquetas debe nombrar;
un `class/label` junto a él debe ser el ID de ese nombre, y por sí solo nombra la clase por ID.
`difficult`, `truncated` e `is_crowd` de `0` o `1` pasan a ser atributos booleanos con esos
nombres. Las máscaras de instancia (`image/object/mask`) y los puntos clave
(`image/object/keypoint/*`) no se leen en esta versión, una pérdida `geometry` que conserva la
caja; `image/object/area` y cualquier otra feature son pérdidas `attribute`, al igual que un
`image/source_id` distinto del nombre del archivo sin extensión. `image/format` e
`image/key/sha256` describen los bytes y no se reportan.

Las coordenadas son float32. Una esquina es la fracción por el tamaño de la imagen redondeada a
tres decimales de píxel, así que una caja cuyas esquinas llevan como máximo tres decimales
(incluidas todas las cajas de píxeles enteros) se lee de vuelta con exactitud en una imagen de
hasta 16,384 píxeles por lado; cualquier otra esquina queda dentro de medio milésimo de píxel más
el tamaño sobre 2^25 (menos de una milésima de píxel hasta 16,384 píxeles). Comprobado contra el
esquema de features documentado con un parser local de las pruebas; en ninguna prueba se leyó un
archivo escrito por TensorFlow.

**Máscaras de segmentación semántica** (`segmentation-png`). No se adivina nada sobre una máscara:
la fuente contiene `segmentation.json` en su raíz, y una importación sin él se rechaza con un
ejemplo de qué escribir. El exportador escribe uno:

```json
{
  "format": "segmentation-png",
  "version": 1,
  "encoding": "index",
  "classes": {"1": "road", "7": "car"},
  "background": [0],
  "ignore": [255],
  "images": "images",
  "masks": "masks",
  "splits": ["train", "val"]
}
```

`encoding` es `index` (el nivel de gris de cada píxel es su ID, en un PNG en escala de grises de
8 bits (`L`) o de 16 bits (`I;16`)) o `palette`, que agrega `"palette": {"<id>": [r, g, b]}` y lee
un PNG indexado (`P`) mediante su propia paleta, o uno `RGB`, color por color. Una máscara cuyo
modo PNG su codificación no lee se rechaza por nombre, así que un PNG indexado nunca se lee como
niveles de gris ni a la inversa. `classes` asigna nombres a los ID y puede saltarse ID; los ID de
`background` no generan ninguna etiqueta a menos que figuren en cambio como una clase; los ID de
`ignore` tampoco generan ninguna etiqueta, y una máscara que los contiene es una pérdida `label`,
como lo es `DontCare` de KITTI. Los ID se escriben en decimal simple (`"7"`, nunca `"07"`), un ID
aparece como máximo en uno de los tres, y un píxel con un ID o un color que ninguno de ellos
declara rechaza la fuente, al igual que dos archivos de máscara que son la máscara de una misma
imagen. Cada clase presente en la máscara de una imagen pasa a ser una etiqueta `mask` de esa
clase; cada clase declarada se importa, se use o no. Las imágenes están en `<images>/<split>/` y
las máscaras en `<masks>/<split>/` para cada partición listada, o directamente en los dos
directorios cuando `splits` está vacío, y ninguno de los dos directorios puede estar dentro del
otro; la partición en sí no se importa. Una máscara se dibuja sobre la imagen tal como se muestra,
después de cualquier cuarto de giro EXIF, que es el marco que almacena la ingesta. La máscara de
una imagen tiene su ruta relativa con el sufijo reemplazado por `<mask_suffix>.png`
(`mask_suffix` es opcional y está vacío de forma predeterminada), así que VOC se lee con
`"images": "JPEGImages", "masks": "SegmentationClass", "splits": []` y una `palette` que lista los
colores de VOC: las máscaras de VOC son PNG indexados y su borde vacío es el ID `255` de `ignore`.
Una imagen sin máscara no se importa, una pérdida `image`; una máscara sin imagen, o de un tamaño
distinto al de su imagen, es una pérdida `label`, y en el segundo caso la imagen se importa sin
etiquetar. Las máscaras codificadas en color sin una paleta explícita no se leen, y los archivos
de mapas de segmentos de COCO panoptic los lee `coco-panoptic`, nunca como máscaras de índices de
clase.

**Mapas de profundidad** (`depth-tiff`, `kitti-depth`). Un mapa de profundidad es profundidad z en
metros a lo largo del eje frontal de la cámara
([la decisión](architecture/decisions/a-depth-map-is-a-per-asset-raster-not-an-annotation.md)), y
no se adivina nada sobre él: la fuente contiene `depth.json` en su raíz, que declara la unidad, el
eje y la codificación, y una importación sin él se rechaza con un ejemplo. Los exportadores
escriben uno:

```json
{
  "format": "kitti-depth",
  "version": 1,
  "unit": "m",
  "axis": "z",
  "encoding": "uint16",
  "scale": 0.00390625,
  "invalid": 0,
  "images": "images",
  "depth": "depth",
  "splits": ["train"],
  "sources": {"depth/train/<hash>.png": "lidar"}
}
```

`encoding` es `float32` para `depth-tiff`, cuyas muestras son metros con NaN para ausencia de
medición y no admiten `scale`, o `uint16` para `kitti-depth`, cuyo conteo equivale a
`count * scale` metros y donde el conteo `invalid` significa ausencia de medición. El mapa de
profundidad de una imagen tiene su ruta relativa bajo `<depth>/<split>/` con el sufijo de la
codificación (`.tiff` o `.tif`, `.png`); una imagen sin él se importa sin mapa. `sources` nombra
opcionalmente el sensor o modelo de un mapa, por su ruta, y `origins` su origen, `measured`,
`imported` o `estimated`, tal como los escribe una exportación; un mapa sin origen declarado se
importa como `imported`, así que el mapa de un modelo exportado y leído de vuelta sigue siendo
`estimated`. Un `axis` de `ray` se rechaza: convertir la distancia a lo largo del rayo requiere la
calibración de la cámara, y un activo que la importación crea no tiene ninguna, así que convierte
primero, o importa las imágenes, calíbralas y adjunta cada mapa con `convention` `ray`.

El plan lee cada mapa de profundidad, rechaza uno que no sea una imagen de un solo canal de punto
flotante o enteros, que contenga una distancia cero o negativa o que no tenga el tamaño de su
imagen, y reporta `depth_maps` y cada conversión que hizo la lectura en `depth_conversions`
(conteos leídos como metros). La confirmación adjunta cada mapa al activo de su imagen,
reemplazando cualquiera que tuviera, como lo hace adjuntar uno, y reporta `depth_maps_attached`,
incluso cuando la ejecución no escribe ningún lote. Dos listados de una misma imagen con mapas
distintos rechazan la fuente. Las etiquetas se escriben en el esquema del proyecto como las de
cualquier importación, así que un proyecto sin esquema necesita uno primero: una fuente sin clases
no puede formarlo.

**Familia YOLO** (`ultralytics`, `yolov5-yaml`, `darknet`). Una imagen es cualquier archivo bajo un
directorio `images/`; su etiqueta está en la misma ruta, con el último segmento `images`
sustituido por `labels` y el sufijo `.txt`, lo que cubre tanto `images/<fold>` como
`<fold>/images`. Las coordenadas normalizadas se escalan por el tamaño de la imagen orientado
según EXIF, leído de su encabezado, y se redondean a seis decimales en píxeles. Las clases vienen
de `data.yaml` (`names` como mapeo o lista; `nc` debe concordar) o del único YAML en la raíz, y
para darknet de `obj.names`, buscado por nombre de archivo en la raíz, con `classes =` en
`obj.data` en concordancia. Una clase que ninguna etiqueta usa se declara como clase de caja. Solo
se lee el subconjunto de YAML que usa un descriptor (`key: value` de nivel superior, una lista o
mapeo de escalares en estilo de flujo o de bloque); cualquier otra cosa en `names` se rechaza, al
igual que un nombre asignado a dos índices, un `yes`, `no`, `null` o `~` sin comillas que YAML no
leería como nombre, una clave con un cero inicial y un `nan` o `inf` escrito con letras. Una
imagen sin archivo de etiquetas se importa sin etiquetar. Un enlace simbólico a un directorio, o
un archivo que se resuelve fuera de la fuente, se rechaza. Los exportadores escriben coordenadas
normalizadas de seis decimales, así que una ida y vuelta es exacta a una millonésima del tamaño de
la imagen; una caja en una exportación de segmentación de ultralytics se escribe como cuatro
esquinas y se lee de vuelta como un polígono de cuatro puntos; los exportadores recortan las cajas
a la imagen y descartan los tags junto a las cajas. La partición no se importa: `train.txt` y
`valid.txt` de darknet se ignoran, y ningún importador lee una partición. Sin `data.yaml` y sin
directorio `images/`, una fuente `ultralytics` con directorios `train`, `val` o `test` es un árbol
de clases: cada directorio de clase es una clase de tag, en orden alfabético y no en el orden
original del esquema, y una imagen copiada bajo varios directorios de clase (los mismos bytes) es
una sola imagen con cada tag; los mismos bytes dos veces bajo un mismo directorio de clase son un
tag repetido, una pérdida `label`, y una imagen directamente bajo una partición, fuera de todo
directorio de clase, es una pérdida `image`.

**Pose de Ultralytics.** Un `data.yaml` con `kpt_shape: [N, D]` (`D` `2` o `3`) convierte la
fuente `ultralytics` en un dataset de pose. Cada fila debe ser `class cx cy w h` y luego `N`
puntos de `x y` o `x y v`; cada una pasa a ser una etiqueta de puntos clave, con sus puntos en el
orden de la fila, `v` (`0`, `1`, `2`, un entero o su escritura como número de punto flotante) su
visibilidad, y `D = 2` una etiqueta sin visibilidad. Un punto con `v` `0` conserva su lugar, con
su posición escrita escalada como cualquier otra. La caja de la fila no se conserva, una pérdida
`geometry` por fila, porque el dominio guarda los puntos clave sin caja. El formato no nombra
ningún punto, así que cada clase es una clase de puntos clave cuya especificación es de `kp1` a
`kpN` sin esqueleto, y un `flip_idx` es una pérdida `attribute`. **Pérdidas frente a rechazos:**
una sola fila que no tiene `5 + N * D` valores, que contiene algo que no es un número, que da un
`v` distinto de `0`, `1` o `2`, que nombra una clase desconocida o queda totalmente fuera de su
imagen es una pérdida `label` y las demás se leen; un archivo de etiquetas vacío es una imagen sin
etiquetas. Un `kpt_shape` que no son dos números enteros con `D` `2` o `3`, uno que no nombra
ningún punto clave, o uno cuya longitud no tiene **más de la mitad** de todas las filas de
etiquetas rechaza la fuente, porque entonces el descriptor describe algún otro dataset.
`yolov5-yaml` no lee filas de pose: conserva la caja de cada fila y reporta los puntos clave como
perdidos.

**Puntos clave de COCO.** Una categoría con una lista `keypoints` no vacía es una clase de puntos
clave: los nombres, en orden, y los pares con base 1 de `skeleton`, como aristas con base 0, pasan
a ser su especificación, y la clase acepta puntos clave sea cual sea el contenido de sus filas.
Una fila suya que lleve un arreglo `keypoints` pasa a ser una etiqueta de puntos clave con sus
tripletas `(x, y, v)`, ignorando `num_keypoints`; su caja y cualquier segmentación son una pérdida
`geometry`, y su `iscrowd` una pérdida `attribute`, como en cualquier fila. Una fila suya sin
clave `keypoints` conserva su forma, que es como una clase dibujada de ambas maneras se exporta y
se lee de vuelta. Una fila sin ningún punto etiquetado sigue siendo una etiqueta de puntos clave,
con todos sus puntos sin etiquetar. **Pérdidas frente a rechazos:** un arreglo que no tiene una
tripleta de números por nombre, un `v` distinto de `0`, `1` o `2`, o una etiqueta totalmente fuera
de su imagen pierde esa fila (`label`); una lista `keypoints` que no son nombres, un nombre en
blanco o repetido (sin distinguir mayúsculas), un esqueleto que no son pares con base 1 de dos
puntos nombrados distintos, o un par dado dos veces, rechaza la fuente, al igual que una categoría
a la que dos archivos dan dos especificaciones. `person_keypoints_*.json` se lee, con sus imágenes
buscadas como las de un archivo de instancias, cuando la fuente no tiene `instances_*.json`; junto
a uno, repite los mismos objetos y se reporta como no leído.

**Cajas rotadas** (`yolo-obb`, `dota`). La detección YOLO común, OBB y DOTA son tres formatos:
una fila `ultralytics` de cuatro valores es una caja alineada con los ejes, mientras que
`yolo-obb` lee ocho valores como las cuatro esquinas de una caja rotada. El importador
`ultralytics` lee una fila OBB como un polígono de cuatro puntos, porque nada en la fila dice que
sea un rectángulo, así que un dataset OBB se importa con `yolo-obb`. Las esquinas de cada fila
pasan por `obb_from_corners`: cualquier esquina inicial, en cualquier sentido, es la misma caja
canónica, y cuatro esquinas que forman un rectángulo dentro de `OBB_CORNER_TOLERANCE` (`1e-6` del
lado más largo) se importan sin pérdida.

Las esquinas reales rara vez forman un rectángulo exacto. Un archivo escribe sus coordenadas con
un número fijo de decimales, y las cajas de DOTA se dibujan a mano sobre píxeles enteros de la
imagen de origen: en las 133 filas de DOTA8 de Ultralytics, los puntos medios de las dos
diagonales están a 0.7 píxeles de distancia en la mediana y a 4.5 en el percentil 99, y las
esquinas se desvían de la escuadra hasta unos cinco grados. Las esquinas que no forman un
rectángulo exacto se ajustan al más cercano (centrado en su promedio, con el eje tomado de los
lados ponderados por su longitud y cada lado el promedio de los dos opuestos), y ese rectángulo se
conserva cuando cada esquina queda a no más de **un sexto de su lado más corto** de su esquina
ajustada. La medida no tiene unidad, así que juzga por igual un barco de 10 píxeles y una pista de
atletismo de 300 píxeles. En DOTA8, la esquina más lejana queda a 0.035 del lado más corto
respecto del ajuste en la mediana y a 0.131 en el peor caso; un trapecio claro queda en 0.30, un
paralelogramo sesgado 30 grados entre 0.20 y 0.32 según sus proporciones, una cometa en 0.35 o más
y una punta de flecha en 0.85, y un moño no tiene ajuste alguno. Una caja demasiado pequeña para
distinguir su forma de su redondeo también se conserva cuando cada esquina queda a no más de **dos
unidades del último dígito significativo de la fila** del ajuste en cada eje. La precisión se lee
por fila, a partir de la mayor cantidad de decimales que escriba cualquiera de sus ocho
coordenadas. `dota` ignora los ceros finales, porque DOTA rellena los píxeles enteros como `76.0`
sin medir una décima, así que `34` y `34.0` admiten 2 píxeles y `34.25` admite 0.02; `yolo-obb`
toma sus coordenadas normalizadas tal como están escritas.

La tolerancia de dos unidades se midió en train y val de DOTA v1.5, 280,196 filas en 1,869
archivos de etiquetas, todas en píxeles enteros. Una esquina dibujada a mano queda a unos 1.5
píxeles del ajuste en la mediana sea cual sea el tamaño de la caja, así que en relación con el
lado más corto el error crece a medida que la caja se reduce: la esquina más lejana queda a 0.10
de él en la mediana por debajo de 8 píxeles, a 0.066 de 8 a 12, a 0.046 de 12 a 20, a 0.037 de 20
a 40 y a 0.019 desde 40 (percentiles 99 de 0.29, 0.19, 0.16, 0.16 y 0.11). Leer `76.0` como una
décima rechazaba el 5.90% de las filas, en su mayoría vehículos pequeños de menos de 8 píxeles;
leerlo como un píxel entero con una unidad rechazaba el 2.53%; con dos unidades se rechaza el
0.44%, 1,230 filas cuya esquina más lejana queda a 2.8 píxeles o más del ajuste en la mediana, 67
de ellas a 0.4 del lado más corto o más. El costo es que a unos 6 píxeles un trapecio en 0.30, a
1.8 píxeles de distancia, se conserva, ya que a ese tamaño no se puede distinguir del error de una
mano. Solo se midió v1.5; sus clases y objetos pequeños son un superconjunto de los de v1.0.

Un ajuste conservado es una pérdida `geometry`,
`its four corners are only near a rectangle; the nearest rectangle is kept`, contada una vez por
fila. Más lejos que eso (un trapecio, un paralelogramo muy sesgado, una cometa, un moño), la fila
es una pérdida `label`, nunca se conserva como polígono.
Las esquinas de `yolo-obb` se escalan por el tamaño de la imagen orientado según EXIF y no se
redondean; una clase que ninguna fila usa se declara como clase `obb`, y las reglas del
descriptor son las de la familia YOLO. `dota` omite las líneas de encabezado `imagesource:` y
`gsd:`; sus clases son las categorías de las cajas que conserva, en orden de primera aparición, así
que una clase que nadie usó y el orden del esquema no se recuperan. Una categoría se toma tal como
está escrita: el exportador escribe los espacios en blanco de un nombre de clase como un guion,
porque una fila no puede poner un nombre entre comillas, así que una clase `baseball diamond`
exportada a DOTA se vuelve a importar como `baseball-diamond`. El indicador `difficult` de una
fila se traslada como el atributo booleano `difficult` a partir del cual lo escribe el exportador,
`1` como verdadero y `0` como falso, y una clase con una caja marcada define ese atributo; una fila
sin indicador no lleva ningún valor, y cualquier otro indicador es una pérdida `attribute` con la
caja conservada. Una imagen sin archivo de etiquetas se importa sin etiquetar, un archivo de
etiquetas vacío es una imagen sin nada en ella y la partición no se importa. Una exportación se
vuelve a importar exacta, sin pérdidas: cada esquina dentro de `1e-6` del lado más largo de la
caja (consulta [releases](releases.md#the-rotated-box-formats)).

**VOC.** Una caja es `xmin`, `ymin`, `xmax`, `ymax`, con base 1 e inclusivos, así que
`x = xmin - 1` y `width = xmax - xmin + 1`. Solo se leen cajas. Las clases son los nombres que
usan los objetos, en orden de primera aparición: una clase sin usar y el orden del esquema no se
recuperan, y una caja que el exportador redondeó hacia fuera a enteros queda redondeada. Una
imagen bajo `JPEGImages/` que ningún documento nombra se importa sin etiquetar. Una declaración
`DOCTYPE` o `ENTITY` rechaza el archivo, en cualquier codificación en que esté escrito.

**Clasificación.** `labels.csv` necesita una columna `image` y una `class`; una columna `fold` se
ignora y cada fila es un tag. Una imagen lleva un solo tag de una clase, así que una segunda fila
de la misma clase en la misma imagen es una pérdida `label`. `classes.txt` declara las clases en
orden, incluidas las no usadas. Una imagen bajo `images/` sin fila se importa sin tag.

**OpenLane 2D.** La `category` de un carril pasa a ser su clase, con los nombres propios de
OpenLane (`white-dash`, `yellow-solid`, ..., `left-curbside`, `right-curbside`, y `unknown` para
`0`), y una categoría sin nombre pasa a ser `category-<n>`. El exportador escribe una clase con el
nombre de una categoría como esa categoría, así que un carril importado conserva su categoría en
una ida y vuelta. Una clase `road_edge`, que las exportaciones anteriores escribían como `13` o
`14`, ahora se escribe como el bordillo `20` o `21` y se vuelve a importar como `left-curbside` o
`right-curbside`. `visibility` lee `1` como visible y `0` como ocluido, así que un carril exportado
con vértices ocluidos se vuelve a importar con la misma `visibility`. OpenLane no tiene
"unknown", así que una importación nunca produce un vértice sin etiquetar, y un carril exportado
sin visibilidad, o con vértices sin etiquetar, vuelve en ese caso con todos visibles; el reporte de
exportación lo dice antes de escribir. El `uv` de un carril se lee en la disposición del OpenLane
original, `[[u...], [v...]]`, que es la que escribe el exportador. Las exportaciones anteriores de
VisionSet escribían puntos `[[u, v], ...]` con un `track_id` de `lane_<n>` en la posición `n`
propia del carril, y un carril que lleva esa marca se lee a la antigua: sus puntos como puntos, su
categoría `13` o `14` como la clase `road_edge`, y un `attribute` igual a su categoría como el eco
del exportador antiguo, que no se traslada ni se reporta. Solo un carril de dos puntos se lee
igual de ambas maneras, y la marca lo decide. El proyecto original no tiene `13` ni `14`, así que
en cualquier otro carril son `category-13` y `category-14`. El `attribute` de un carril es la
posición de izquierda a derecha de OpenLane y se traslada como el atributo de carril
`position_role`: `1` (left-left) es `adjacent_left`, `2` (left) `ego_left`, `3` (right)
`ego_right` y `4` (right-right) `adjacent_right`, y una clase que lleva uno define
`position_role` como lo hace el vocabulario de carriles. `0` no es ninguna posición. Cualquier
otro valor es una pérdida `attribute`. Un enlace simbólico a un directorio bajo `labels/` se
rechaza, no se sigue.

**Los segmentos de OpenLane son secuencias.** Un directorio llamado `segment-*` cuyos documentos
tienen todos un número como nombre, como el OpenLane original nombra un fotograma por su marca de
tiempo, es una secuencia de imágenes con el nombre del directorio. Sus fotogramas se ordenan por
ese número y se leen como centésimas de microsegundo, la marca de tiempo de Waymo de OpenLane con
dos dígitos agregados, así que el `timestamp` de aparición de un fotograma es su tiempo en
segundos desde el primer fotograma del segmento. El `track_id` de un carril, que OpenLane mantiene
único en todo un segmento, pasa a ser el ID de track de su etiqueta, como el texto decimal del
entero o el nombre tal como está escrito. No se supone que un nombre que escribe un ID entero del
mismo segmento, como `"7"` junto a `7`, sea ese carril: su etiqueta se conserva sin track y se
reporta como una pérdida `attribute`. El nombre del directorio del segmento pasa a ser el nombre
de la fuente y debe ser válido, así que un nombre que una fuente no puede llevar rechaza la fuente
en la inspección. El `lane_<n>` del exportador antiguo es su eco del orden del carril en la imagen
y no una identidad, así que ese valor no se traslada ni se reporta. Cualquier otro ID de track
fuera de una secuencia, como en un directorio de partición o en un segmento con un documento que
no tiene un número como nombre, es una pérdida `attribute`, al igual que uno que no es un entero
ni un nombre no vacío.

**Secuencias MOTChallenge.** Cada directorio de la fuente que contiene un `seqinfo.ini` es una
secuencia, nombrada por el `name` del archivo; dos directorios que nombran una misma secuencia
rechazan la fuente. Su sección `[Sequence]` debe dar `name`, `imDir`, `frameRate`, `seqLength`,
`imWidth`, `imHeight` e `imExt`. El fotograma `n`, de 1 a `seqLength`, es
`<imDir>/<n:06d><imExt>` en la posición `n - 1` y a `(n - 1) / frameRate` segundos. Cada
fotograma se lista, lo contenga o no el directorio, así que un fotograma faltante es una pérdida
`image` cuya posición queda como hueco y los demás conservan sus números. Las filas de
`gt/gt.txt` son `frame,id,bb_left,bb_top,bb_width,bb_height,conf,class,visibility`, leídas como
cajas en píxeles tal como están escritas; una secuencia sin él, como una partición de prueba, se
importa sin etiquetar. El `id` de una fila es el ID de track de su etiqueta como texto decimal,
con alcance limitado a su secuencia: el mismo ID en dos secuencias son dos tracks, y solo un `id`
positivo crea uno, así que una fila cuyo `id` es `0` o negativo se conserva sin track y se reporta
como una pérdida `attribute`. Un `conf` `0` marca una entrada que el benchmark ignora, que no se
importa y es una pérdida `label`; `1` es ground truth, y un valor intermedio, como la caja predicha
por un tracker, pasa a ser la confianza de la etiqueta. `class` es un número de línea con base 1 en
`gt/labels.txt`, un nombre de clase por línea, la tabla que CVAT y Datumaro escriben junto a
`gt.txt`; sin ese archivo, una clase se nombra por su número (`1`, `2`, ...), porque los enteros
significan cosas distintas en distintos datasets y no se adivinan. `visibility` es `-1`
(desconocida) o una proporción de 0 a 1, y una proporción se reporta como una pérdida `attribute`
con la caja conservada; un objeto ocluido es simplemente un track sin fila en esos fotogramas, y
reaparece en su siguiente fila. Cualquier otra cosa rechaza la fuente y nombra el archivo y la
línea: una fila que no tiene nueve números (incluidas las diez columnas de MOT15), un fotograma
fuera de `1..seqLength` o no entero, un ID no entero, una caja sin área, un `conf` fuera de 0 a 1,
una visibilidad que no es `-1` ni está entre 0 y 1, una clase que no es un entero positivo o no
está en la tabla, y un `seqinfo.ini` al que le falta un campo o que da uno que no es un número
positivo. El tamaño de imagen que da `seqinfo.ini` debe ser el de cada fotograma que contiene.
MOTS, cuyas filas son máscaras de instancia, no se lee.

**CVAT XML.** Se leen dos dialectos del XML 1.1 de CVAT, cada uno con su propio importador, y
ninguno lee los documentos del otro: `cvat-images` rechaza un `<track>` y `cvat-video` rechaza un
`<image>`. Cada `annotations.xml` de la fuente es una tarea, la disposición que CVAT escribe cuando
una tarea se exporta con sus imágenes. El documento debe tener una raíz `<annotations>` con
`<version>1.1</version>`; una declaración `DOCTYPE` o de entidad lo rechaza antes de que se expanda
nada. Las etiquetas se emparejan por nombre: una forma cuyo `label` no está declarado en las
etiquetas del `<meta>` del documento rechaza la fuente, y una etiqueta declarada que ninguna forma
usa pasa a ser una clase cuando su `<type>` nombra una geometría que el dominio contiene
(`rectangle`, `polygon`, `polyline` o `tag`, no `any`); una etiqueta que queda sin geometría, como
una de tipo `any` que nada dibuja o una que solo usan puntos o esqueletos, es una pérdida `class`.
Las subetiquetas de un esqueleto, declaradas con un `<parent>`, no son clases propias. Las
coordenadas son píxeles desde la esquina superior izquierda de la imagen, tal como las escribe
CVAT, así que una caja es `x = xtl`, `width = xbr - xtl`, y los `points` de polígonos y polilíneas
son `x,y;x,y;...`. Cada etiqueta se escribe con procedencia `import`, sea cual sea su `source`.

**Cajas rotadas de CVAT.** CVAT dibuja una caja rotada como el `<box>` alineado con los ejes
previo al giro y una `rotation` en grados, girándola alrededor de su centro en sentido horario en
pantalla (x a la derecha, y hacia abajo): el canvas de CVAT gira un punto con
`x' = dx cos r - dy sin r`, `y' = dy cos r + dx sin r` alrededor del centro (`rotate2DPoints` en
`cvat-canvas/src/typescript/shared.ts`), y su escritor XML da a `rotation` dos decimales y solo
cuando no es cero (`cvat/apps/dataset_manager/formats/cvat.py`). Ese es el sentido del ángulo de un
`obb`, así que una caja cuya `rotation`, reducida módulo 360, no es cero pasa a ser un `obb` de
centro `((xtl + xbr) / 2, (ytl + ybr) / 2)`, ancho `xbr - xtl`, alto `ybr - ytl` y ángulo
`rotation` en radianes, almacenado en su forma canónica (consulta
[anotaciones](annotations.md#a-rotated-box-is-a-centre-a-size-and-an-angle)). `390`, `-330` y
`210` son la misma caja que `30`; `0`, `360` y `-360` son una caja alineada con los ejes. Una
`rotation` que no es un número finito (`nan`, `inf`, texto) es una pérdida `label`. La convención
se tomó del código fuente de CVAT; no se ha comprobado contra una exportación de un CVAT en
ejecución.

**Atributos de CVAT.** Los `<attributes>` de una etiqueta en el `<meta>` son las definiciones de su
clase: `text` es un `string`, `number` un `number`, `checkbox` un `boolean`, y `select` y `radio`
un `select` cuyas opciones son los `<values>`, una por línea no vacía, exactamente como están
escritas. Un `<default_value>` no vacío que la definición acepta es su valor predeterminado. CVAT
no tiene atributos obligatorios, así que ninguno lo es; el rango y el paso de un `number` no
tienen lugar en una definición y son una pérdida `attribute`, con el atributo conservado, y un
tipo de entrada distinto de estos cinco, un `select` sin valores, un valor predeterminado que la
definición rechaza y una segunda definición con un mismo nombre son, cada uno, una pérdida
`attribute`. Los valores `<attribute name>` de una forma se leen como el tipo que declara su
definición (un número, `true` o `false` para un checkbox), y el texto que no se lee como ese tipo,
o un valor sin definición, se traslada tal como está escrito para que la importación lo juzgue.
Una clase toma cada definición del primer documento que la define.

Lo que una exportación `cvat-images` o `cvat-video` lee de vuelta: cada valor de atributo, y el
nombre, tipo, opciones y valor predeterminado no vacío de cada definición. CVAT no tiene lugar
para `required` ni para un valor predeterminado de cadena vacía, así que esos se leen de vuelta
como un atributo opcional sin valor predeterminado; el exportador es `lossy` y pide
consentimiento por ese motivo. Una opción vacía o que abarca varias líneas no puede ser una línea
de `<values>` y rechaza la exportación antes de escribir nada.

| CVAT 1.1 | `cvat-images` | `cvat-video` |
| --- | --- | --- |
| `<box>` | bbox | bbox, con track |
| `<box rotation>` que no es una vuelta completa | obb | obb, con track |
| `<box rotation>` que no es un número finito | pérdida `label` | pérdida `label` |
| `<polygon>`, `<polyline>` | polígono, polilínea | polígono, polilínea, con track |
| `<points>`, `<ellipse>`, `<cuboid>`, `<mask>`, `<skeleton>` | pérdida `label` | pérdida `label` por forma almacenada |
| `<tag>` | tag de clasificación | `<tag frame>`: un tag de clasificación sin track en ese fotograma |
| valores `<attribute>` | los valores de atributo de la etiqueta | los valores de atributo de la etiqueta, por fotograma |
| `occluded="1"`, `z_order` distinto de cero, `group_id` | pérdida `attribute`, forma conservada | pérdida `attribute`, forma conservada |
| `subset` | pérdida `attribute` salvo `default` | - |
| `<track id>` | rechazado | el ID externo del track, con alcance limitado a su tarea |
| `outside="1"` | - | un hueco: sin observación en ese fotograma |
| `keyframe="0"` | - | se importa como una etiqueta común; la marca es una pérdida `attribute` |
| fotogramas entre formas almacenadas, o después de la última de un track | - | no se expanden; se cuentan como una pérdida `attribute` |

**CVAT for images.** Cada `<image>` nombra su imagen con un `name` relativo bajo `images/` junto al
documento (`../` y los nombres absolutos rechazan la fuente), con un `id` que es un entero no
negativo y un `width` y `height` positivos. Una exportación de proyecto, cuyo `<meta>` contiene un
`<project>`, guarda las imágenes de cada subset bajo `images/<subset>/` y las numera por subset,
así que sus imágenes se leen de allí y un `id` es único dentro de su subset; los de una
exportación de tarea son únicos en el documento. Una imagen listada dos veces, en un documento o
en dos, rechaza la fuente. Una forma cuyo `label` está vacío, como Datumaro escribe una sin
etiqueta, es una pérdida `label` en `unlabelled`. Solo se lee `annotations.xml`, el nombre que
escribe CVAT: la nomenclatura `<subset>.xml` de Datumaro, no.

**CVAT for video.** El `<meta>` de la tarea debe contener un `<task>` o `<job>` con un `<size>`
positivo, la cantidad de fotogramas. CVAT numera los fotogramas de una tarea en su video de origen:
el `<start_frame>` de la tarea (`0` de forma predeterminada) y luego cada `step` de un
`<frame_filter>` `step=<n>` (`1` de forma predeterminada), así que una tarea que empieza en 10 con
`step=3` contiene los fotogramas 10, 13, 16, etc. El `k`-ésimo de ellos es la posición `k`, y es
`images/frame_<frame:06d><ext>` junto al documento, nombrado por el número de fotograma de origen;
todos los fotogramas comparten un `<ext>`. Una forma o un archivo en un fotograma que no es de la
tarea rechaza la fuente, al igual que un `<frame_filter>` distinto de `step=<n>`, un `<size>` de
más de 1,000,000 de fotogramas y una exportación de `<job>` cuyo `<start_frame>` no es 0 (en su
lugar, exporta su tarea). Una exportación de video de una tarea creada a partir de imágenes nombra
sus fotogramas por sus imágenes y no como `frame_<frame:06d>`, así que no se lee. Cada fotograma de
la tarea se lista, lo contenga o no el directorio, así que un fotograma faltante es una pérdida
`image` cuya posición queda como hueco. `<original_size>`, cuando se indica, es el tamaño de cada
fotograma. La tarea es una secuencia de imágenes nombrada por su `<name>`, o por su directorio
cuando no tiene; dos tareas que nombran una misma secuencia rechazan la fuente. CVAT no registra los
tiempos de los fotogramas, así que la marca de tiempo de cada fotograma es desconocida (`null`, no
`0`) y su orden vive en su posición; una exportación `mot` de una secuencia así se rechaza por ello.
Una secuencia importada antes de que los tiempos pudieran ser desconocidos conserva el `0` que se le
dio. Los fotogramas cuyas imágenes son idénticas byte por byte comparten un activo, y cada uno
conserva sus propias etiquetas. Cada `<track id>` es un track de esa secuencia cuyo ID externo es
el `id` decimal, y cada una de sus formas con `outside="0"` es una observación en su `frame`; una
forma con `outside="1"` dice que el objeto está ausente, así que ese fotograma es un hueco y no se
escribe nada. La interpolación no se expande: una forma almacenada con `keyframe="0"` se conserva
como una etiqueta común, y cada fotograma que CVAT dibujaría entre dos formas almacenadas, o que
arrastraría desde la última forma almacenada de un track hasta el final de la tarea, se cuenta una
vez en una pérdida `attribute`. Un campo de `<track>` distinto de `id`, `label`, `source` y
`group_id` es una pérdida `attribute`, con el track conservado. Las formas de un track comparten un
tipo; un ID de track o un fotograma dentro de un track dado dos veces rechaza la fuente, al igual
que un `frame`, `outside`, `keyframe` u `occluded` que no es lo que escribe CVAT.

**KITTI.** Cada `velodyne/<id>.bin` es un escaneo de registros float32 `x, y, z, reflectance`,
conservado byte por byte con la reflectancia como `intensity`; un archivo que no es un número
entero de puntos de 16 bytes rechaza la fuente. Sus etiquetas son `label_2/<id>.txt`, y un escaneo
sin ninguna (la partición de prueba) se importa sin etiquetar. Una etiqueta se escribe en el marco
de la cámara rectificada (x a la derecha, y hacia abajo, z hacia delante), con `location` como el
centro de la cara inferior de la caja, dimensiones `h w l` y `rotation_y` alrededor del eje y de
la cámara, mientras que la etiqueta de un escaneo debe estar en el marco del propio escaneo. Así
que la importación convierte cada caja con el `calib/<id>.txt` de ese fotograma, una conversión
explícita que el reporte de pérdidas nombra (una pérdida `attribute` en `calib`), nunca
silenciosa: el centro se sube `h / 2` a lo largo del eje hacia arriba de la cámara y se transforma
mediante la inversa de `R0_rect` y `Tr_velo_to_cam` (`R_rect` y `Tr_velo_cam` también se leen
cuando se escriben como `KEY: values`; todas las líneas de un archivo de calibración deben estarlo),
el tamaño pasa a ser `(l, w, h)`, y el rumbo `(cos ry, 0, -sin ry)` se transforma mediante la
rotación inversa y se lee de vuelta como `yaw = atan2(y, x)`. En los ejes nominales de KITTI, eso
es `yaw = -rotation_y - pi/2`, ajustado a `[-pi, pi]`. Un cuboide no tiene cabeceo ni alabeo: la
pequeña inclinación que una calibración real tiene entre el eje hacia arriba de la cámara y la z
del lidar se elimina del rumbo por proyección, y una calibración cuyo eje hacia arriba de la
cámara se inclina más de 6 grados respecto del eje vertical del lidar (la tolerancia con la que la
importación de nuScenes rechaza una caja inclinada) no coloca ninguna de las cajas de su
fotograma, cada una una pérdida `label`, en lugar de aplanarlas.
Las coordenadas se redondean al micrómetro. Las clases son los nombres que usan las etiquetas, con
los propios de KITTI (`Car`, `Van`, `Truck`, `Pedestrian`, `Person_sitting`, `Cyclist`, `Tram`,
`Misc`) primero y en ese orden. Una columna 16, una puntuación de detección, pasa a ser la
confianza de la etiqueta cuando está entre 0 y 1. Las imágenes de cámara no se leen. El exportador
`kitti` escribe esta disposición con una calibración canónica (consulta
[releases](releases.md#the-kitti-format)), así que importar su salida devuelve las mismas cajas,
dentro de 2 micrómetros, y los mismos puntos, con la intensidad tal como la guardó el escaneo (de
0 a 255 para un escaneo de nuScenes, no de 0 a 1 como en KITTI); las cajas son entonces
consistentes con esa calibración, no con el marco de la cámara del sensor original, que ninguna
exportación contiene.

**nuScenes.** La fuente es una raíz de datos, el directorio que contiene `samples/` junto a una o
más carpetas de versión de tablas JSON (`v1.0-mini`, `v1.0-trainval`, `v1.0-test`); varias
carpetas de versión se combinan por token, y nombrar directamente una carpeta de versión se
rechaza, porque las tablas nombran los archivos en relación con la raíz. Las tablas que se leen son
`scene`, `sample`, `sensor`, `calibrated_sensor`, `ego_pose`, `sample_data`, `sample_annotation`,
`instance` y `category`; una que falta, que no es una lista JSON de objetos o que nombra una fila
que otra tabla no contiene rechaza la fuente. Cada fotograma clave de LIDAR_TOP (`is_key_frame`)
es un escaneo de registros float32 `x, y, z, intensity, ring`, conservado byte por byte y
omitiendo `ring`; un archivo que no es un número entero de puntos de 20 bytes rechaza la fuente, y
una raíz sin ningún fotograma clave de LIDAR_TOP se rechaza. Un fotograma clave sin anotaciones se
importa sin etiquetar. Los escaneos se declaran en el marco `lidar_rfu` (x a la derecha, y hacia
delante, z hacia arriba), los ejes propios de LIDAR_TOP, así que ningún punto se reexpresa.

**La pertenencia a una escena se traslada.** La muestra de cada fotograma clave nombra su escena
(`sample.scene_token`), y el `name` de la escena (como `scene-0061`) pasa a ser la **etiqueta de
grupo** del activo nuevo, así que la partición de una release puede
[mantener todos los fotogramas clave de una escena en una sola partición](releases.md#keeping-a-group-in-one-fold),
y un [reporte de partición](releases.md#what-the-cut-came-to) dice si las etiquetas se
respetaron. La etiqueta se escribe en la primera llegada del activo y nunca se reescribe, así que
un activo importado antes de que existieran las etiquetas no conserva ninguna. El reporte de
pérdidas nombra lo que la escena no trae consigo (una pérdida `attribute` en `scene`, contada por
escena, por su descripción, registro y mapa).

**Cada escena es una secuencia, y cada instancia un track.** Los fotogramas clave de una escena
pasan a ser una fuente `point_cloud_sequence` con el nombre de la escena, ordenada según su cadena
de muestras (`first_sample_token` y luego cada `sample.next`): la posición de un fotograma clave es
el índice de su muestra en esa cadena, así que una muestra sin fotograma clave de LIDAR_TOP, o cuyo
escaneo la fuente no contiene, es un hueco, y su tiempo es el `timestamp` de la muestra desde la
primera de la cadena, en segundos. El `instance_token` de una caja es su ID de track, así que cada
instancia pasa a ser un track de esa fuente con el token como su `external_id`, que observa sus
cuboides
([un track observa apariciones de fotogramas](architecture/decisions/a-track-observes-frame-occurrences.md)).
Una cadena que no contiene exactamente las muestras de la escena se reporta como una pérdida
`attribute` en la escena y los fotogramas clave se ordenan en cambio por `timestamp`; una escena
que no tiene ninguna de las dos cosas conserva sus cajas sin track y también lo reporta, al igual
que una escena cuyo nombre no puede nombrar una fuente. Una marca de tiempo ausente o fuera del
orden de la cadena deja `null` los tiempos de toda la escena, nunca `0`, y se reporta. Cada
importación escribe sus propias fuentes, así que un mismo token en dos importaciones son dos
tracks.

Una anotación está en el marco global: `translation` es el centro de la caja, `size` es `(w, l, h)`
y `rotation` un cuaternión `(w, x, y, z)`. La importación mueve cada caja al marco del escaneo
mediante las poses de ese fotograma clave, una conversión explícita que el reporte de pérdidas
nombra (una pérdida `attribute` en `ego_pose`): la inversa de su `ego_pose` y luego la inversa de
su `calibrated_sensor`, así que `p_sensor = Rc^T (Re^T (p - te) - tc)`. El eje x propio de la
caja, su rumbo, se transforma mediante ambas rotaciones y se lee de vuelta como
`yaw = atan2(-x, y)`, el giro desde delante (+y) hacia la izquierda (-x); el tamaño pasa a ser
`(l, w, h)`. Un cuboide no tiene cabeceo ni alabeo, así que una caja cuyo eje vertical se inclina
más de **6 grados** respecto del del sensor es una pérdida `label` en lugar de una caja aplanada;
dentro de ese margen, la inclinación se elimina del rumbo por proyección. Las coordenadas se
redondean al micrómetro. Las clases son `category.name` (como `vehicle.car`), ordenadas. Los
barridos (sweeps), las imágenes de cámara, el radar y la identidad de seguimiento quedan fuera de
alcance; cada uno se reporta, nunca se descarta en silencio.

**La escala con la que se ha ejecutado.** La raíz más grande importada hasta ahora es `v1.0-mini`:
404 fotogramas clave y 18,538 cajas, confirmadas en unos 7.5 segundos en una estación de trabajo de
desarrollo (la mediana de tres ejecuciones), de los cuales unos 1.5 segundos son la transacción
final. El progreso de la confirmación cuenta los escaneos a medida que se almacenan sus bytes; las
filas que siguen (activos, etiquetas, el lote y su aprobación) se escriben en una sola transacción
que no reporta progreso y retiene el bloqueo de escritura del workspace, así que las demás
escrituras en el workspace esperan a que termine. Su tiempo crece con el número de etiquetas.
`v1.0-trainval` no se ha importado, y no se afirma ningún tiempo para él.

nuScenes tiene licencia CC BY-NC-SA 4.0 y se descarga solo después de registrarse en nuscenes.org;
VisionSet no distribuye nada de él, y sus pruebas construyen en su lugar una raíz sintética.

TuSimple, CurveLanes, BDD100K y CULane no tienen importador: ninguno lleva nada que una importación
de polilíneas no obtenga ya de OpenLane, y ninguno tiene un lugar por vértice.

Un importador es un plugin del grupo de puntos de entrada `visionset.formats`, junto a los
exportadores; consulta [formatos](architecture/backend/formats.md#importers). Un nombre bajo el que
no hay nada instalado se rechaza con `IMPORT_FORMAT_NOT_FOUND`, que lista los formatos
importables.
