# Formatos

[*`src/visionset/formats/`](../../../../src/visionset/formats/) Controles los exportadores.
 Es el  coloca en la distribución construida como ***plugin sistema**: un formato está
descubierto en *runtime a través de una entrada-grupo de punto, así que un tercer-distribución de fiesta
puede embarcar uno y *VisionSet encuentra él sin conocer  existe.

## Descubrimiento

```mermaid
flowchart LR
    Meta["installed distributions"] -->|entry-point group\nvisionset.formats| Reg["formats.registry"]
    Reg -->|name -> instance| Surface["cli / server / jobs"]
    Surface -->|Exporter instance| RS["ReleaseService.export"]
    RS -->|manifest + ContentReader| Plugin["the plugin"]
    Plugin --> Dir[("an output directory")]
```

El *kernel nunca resuelve un nombre. *`ReleaseService.export` Toma un *`Exporter`
**caso**, porque el *`Kernel purity` el contrato prohíbe
*`visionset.kernel` importador *`visionset.formats` - un *plugin el registro es descubrimiento ,
y el *kernel es la parte que tener que no  cualquiera. Así que la superficie que aguanta el nombre
 el *lookup - *`registry.pick(installed, name)` para un formato, el cual también dice
si el nombre era un *deprecated alias, y el puerto  propio *`resolve_target` para un
objetivo - nunca a través de un *dict, así que un *typo respuestas un *`VisionSetError` más que un
*`KeyError` y un *traceback.

## Qué barcos

Cincuenta y un *plugins en [*`pyproject.toml`](../../../../pyproject.toml)
*`[project.entry-points."visionset.formats"]`: los veintisiete exportadores abajo y veinticuatro *importers,
*`ultralytics-import`, *`yolov5-yaml-import`, *`darknet-import`, *`yolo-obb-import`, *`dota-import`, *`icdar2015-import`,
*`coco-import`, *`coco-panoptic-import`, *`segmentation-png-import`, *`depth-tiff-import`,
*`kitti-depth-import`, *`voc-import`, *`labelme-import`,
*`createml-import`, *`open-images-import`, *`tfrecord-import`,
*`classification-import`, *`classification-dir-import`, *`openlane-2d-import`, *`kitti-import`, *`mot-import`, *`cvat-images-import`,
*`cvat-video-import` y *`nuscenes-import` (ve [*Importers](#importers)).

| Módulo | de nombre |
| --- | --- |
| *`ultralytics` | [*`ultralytics/`](../../../../src/visionset/formats/ultralytics/) - *`data.yaml` con *`names` como mapeo y no *`path` tono; *`yolo` está aceptado como un alias para uno libera |
| *`yolov5-yaml` | [*`yolov5_yaml/`](../../../../src/visionset/formats/yolov5_yaml/) - *`data.yaml` con *`nc` y *`names` como lista; acciones [*`_yolo_writer.py`](../../../../src/visionset/formats/_yolo_writer.py) con *`ultralytics` |
| *`darknet` | [*`darknet/`](../../../../src/visionset/formats/darknet/) - *`obj.data`, *`obj.names` y *`train.txt`/*`valid.txt` listas de imagen; acciones [*`_yolo_writer.py`](../../../../src/visionset/formats/_yolo_writer.py) con *`ultralytics` |
| *`yolo-obb` | [*`yolo_obb/`](../../../../src/visionset/formats/yolo_obb/) - *Ultralytics *OBB filas, cuatro normalizó esquinas por *rotated caja, bajo el *`ultralytics` diseño y *`data.yaml`; acciones [*`_yolo_writer.py`](../../../../src/visionset/formats/_yolo_writer.py) y las reglas de esquina en [*`_obb.py`](../../../../src/visionset/formats/_obb.py) |
| *`dota` | [*`dota/`](../../../../src/visionset/formats/dota/) - *`<fold>/images` y *`<fold>/labelTxt`, cuatro esquinas de píxel, una categoría y *`difficult` por *rotated caja; acciones [*`_obb.py`](../../../../src/visionset/formats/_obb.py) con *`yolo-obb` |
| *`icdar2015` | [*`icdar/`](../../../../src/visionset/formats/icdar/) - *`<fold>/images` y *`<fold>/gt/gt_<picture>.txt`, cuatro esquinasdepíxel entero y una transcripción por región de texto, *`###` para un ilegible un; el el formato que declara *`writes_text` y *`text_only` |
| *`coco` | [*`coco/`](../../../../src/visionset/formats/coco/) - cajas, polígonos y máscaras como comprimió *RLE |
| *`coco-panoptic` | [*`coco_panoptic/`](../../../../src/visionset/formats/coco_panoptic/) - *`panoptic_<fold>.json` y uno *RGB segmento *PNG por cuadro; totalidad de máscaras, polígonos *rasterized, *overlaps rechazados sobre la emisión entera antes de que cualquier cosa está escrita; declara *`judged_as` *`{mask: panoptic, polygon: panoptic}`, así que una receta puede sólo dedo, barrio-turno y brillo de cambio y contrastar |
| *`segmentation-png` | [*`segmentation_png/`](../../../../src/visionset/formats/segmentation_png/) - una clase-índice *PNG por cuadro y el *`segmentation.json` descriptor su *importer requiere; totalidad de máscaras, polígonos *rasterized |
| *`depth-tiff`, *`kitti-depth`, *`yolo-depth` | [*`depth/`](../../../../src/visionset/formats/depth/) - cuadros junto a una imagen de profundidad cada cual y el *`depth.json` descriptor su *importers requerir, con por-listas de ruptura del pliegue; ninguna #sello. *`depth-tiff` Escribe 32-mordió flotador *TIFF metros, *NaN para ninguna medida; *`kitti-depth` escribe 16-mordió *PNG cuentas de 1/256 *m, 0 para ninguno; *`yolo-depth` escribe *Ultralytics' diseño, *float32 *NPY metros y un *`data.yaml` sin partir listas, para el *`yolo26-depth` objetivo. Todos declaran *`writes_depth` (ve [Profundidad *maps](#depth-maps)) |
| *`voc` | [*`voc/`](../../../../src/visionset/formats/voc/) |
| *`labelme` | [*`labelme/`](../../../../src/visionset/formats/labelme/) - un *LabelMe *JSON documento junto a cada cuadro, rectángulos y polígonos en píxeles |
| *`createml` | [*`createml/`](../../../../src/visionset/formats/createml/) - una Manzana Crea ML objeto-detección *JSON variedad junto a los cuadros de cada carpeta, boxea tan centro y medida en píxeles |
| *`open-images` | [*`open_images/`](../../../../src/visionset/formats/open_images/) - una Imágenes Abiertas *`<split>-annotations-bbox.csv` de normalizó esquinas por partidos, los cuadros bajo *`<split>/` y un *`class-descriptions-boxable.csv` |
| *`tfrecord` | [*`tfrecord/`](../../../../src/visionset/formats/tfrecord/) - *TensorFlow Detección de Objeto *`tf.train.Example` récords, uno *`<split>.tfrecord` por parte aguantar los bytes de cada cuadro y su normalizó cajas, junto a un *`label_map.pbtxt`; enmarcando y *protobuf a mano en [*`_wire.py`](../../../../src/visionset/formats/tfrecord/_wire.py) |
| *`classification` | [*`classification/`](../../../../src/visionset/formats/classification/) - *`labels.csv`, una fila por (imagen, etiqueta) |
| *`classification-dir` | [*`classification_dir/`](../../../../src/visionset/formats/classification_dir/) - *`<fold>/<class>/<picture>`, cada cuadro una vez debajo una clase; declara *`single_tag`, etiquetas tan extras son informó caído y *untagged las ventajas contaron en *`untagged_assets` |
| *`tusimple`, *`curvelanes`, *`bdd100k-lane`, *`culane`, *`openlane-2d` | [*`lanes/`](../../../../src/visionset/formats/lanes/) - cinco *plugins encima uno núcleo compartido |
| *`mot` | [*`mot/writer.py`](../../../../src/visionset/formats/mot/writer.py) - un *MOTChallenge secuencia por fuente una pista liberada observa; declara *`tracked_only`, así que un *untracked la caja es informó caído |
| *`cvat-images`, *`cvat-video` | [*`cvat/`](../../../../src/visionset/formats/cvat/) - *CVAT XML 1.1 como dos nombró dialectos sobre un compartidos [*`_document.py`](../../../../src/visionset/formats/cvat/_document.py), formas por cuadro y pistas por tarea; *`cvat-video` declara *`tracked_only` |
| *`kitti` | [*`kitti/writer.py`](../../../../src/visionset/formats/kitti/writer.py) - escáners sólo: un *`.bin` del almacenado *PCD ([*`kitti/pcd.py`](../../../../src/visionset/formats/kitti/pcd.py)) y cada cual *`cuboid_3d` en una calibración canónica |

## *Importers

El mismo grupo lleva *importers, los cuales satisfacen el otro puerto,
[*`Importer`](../../../../src/visionset/kernel/ports/importer.py): *`read(src)` regresa un
*`ImportedDataset` - clases, imágenes por ruta relativa, sus #sello, y un informe de todo
no podría representar - y toca no *workspace. Un *importer cuyos cuadros viven dentro de sus limas
también satisface el opcionales
[*`OpensPictures`](../../../../src/visionset/kernel/ports/importer.py): *`ImportService` llamadas
*`open(src, path)` para una ruta de imagen que nombres ninguna lima, y un *`OSError` de  es un *`image`
pérdida - ver el [*amendment](../decisions/an-import-is-a-labeled-batch.md). Una clase puede llevar definiciones de atributo (el
*schema  propios *`Attribute`) y unos valores de atributo de la #sello como la fuente les deletrea; un *importer
lee un valor como la clase de su definición donde lo puede y *otherwise pases él encima, porque si un
valor está mantenido es *`ImportService`  juicio contra el *schema las tierras de #sello debajo, no el
*importer es. Un *dataset de punto-controles de escáners de la nube *`scans`
en cambio, cada cual una ruta relativa, un *`ScanLayout` nombrando el *float32 campos de su *headerless récords,
y #sello en el *`ScanFrame` el *dataset declara; *`ImportService` almacena cada cual como binario *PCD
de los mismos bytes bajo un punto-fuente de nube que declara que marco. *`registry.importers()` Filtra el escáner por aquel
puerto, y *`registry.pick_importer(installed, name)` resuelve un nombre con los mismos alias,
rechazando con *`ImportFormatNotFound`. *`ImportService` Toma el caso, tan *`ReleaseService.export`
toma un exportador. El construido-*ins es veintiún, veinte de ellos contestando a su exportador  *`format_name`:
[*`ultralytics-import`](../../../../src/visionset/formats/ultralytics/reader.py),
[*`yolov5-yaml-import`](../../../../src/visionset/formats/yolov5_yaml/reader.py),
[*`darknet-import`](../../../../src/visionset/formats/darknet/reader.py) y
[*`yolo-obb-import`](../../../../src/visionset/formats/yolo_obb/reader.py), los cuales comparten
[*`_yolo_reader.py`](../../../../src/visionset/formats/_yolo_reader.py) y
[*`_reading.py`](../../../../src/visionset/formats/_reading.py);
[*`dota-import`](../../../../src/visionset/formats/dota/reader.py), el cual con *`yolo-obb-import`
lee esquinas a través de [*`_obb.py`](../../../../src/visionset/formats/_obb.py);
[*`coco-import`](../../../../src/visionset/formats/coco/reader.py),
[*`coco-panoptic-import`](../../../../src/visionset/formats/coco_panoptic/reader.py), El cual
rechaza un mapa de segmento que contradice su *`segments_info`,
[*`segmentation-png-import`](../../../../src/visionset/formats/segmentation_png/reader.py), el cual
lee máscaras sólo como su descriptor les declara,
[*`depth-tiff-import` y *`kitti-depth-import`](../../../../src/visionset/formats/depth/reader.py),
los cuales nombran el mapa de profundidad de cada cuadro y la escala su necesidad de cuentas, como el descriptor les declara,
y dejar leyendo y comprobando las muestras a la importación,
[*`voc-import`](../../../../src/visionset/formats/voc/reader.py),
[*`labelme-import`](../../../../src/visionset/formats/labelme/reader.py), el cual resuelve cada cual
*`imagePath` dentro de la fuente y *bounds y descodifica *embedded *`imageData` antes de confiarlo en,
[*`createml-import`](../../../../src/visionset/formats/createml/reader.py), el cual resuelve cada cual
*`image` dentro de la fuente la misma manera y mide el cuadro, porque la lima no graba ninguna medida,
[*`open-images-import`](../../../../src/visionset/formats/open_images/reader.py), el cual mapas cada
*`LabelName` a través de la lima de descripciones de la clase y mide cada cuadro un *`ImageID` nombres,
[*`tfrecord-import`](../../../../src/visionset/formats/tfrecord/reader.py), el aquello implementa
*`OpensPictures`, leyendo cada cuadro fuera de su récord más que de una lima,
[*`classification-import`](../../../../src/visionset/formats/classification/reader.py),
[*`classification-dir-import`](../../../../src/visionset/formats/classification_dir/reader.py), el cual
rechaza un cuadro archivó debajo dos clases, *nested los directorios y la clase nombra que *collide ignorando
caso, y
[*`openlane-2d-import`](../../../../src/visionset/formats/lanes/reader.py), el cual con
[*`mot-import`](../../../../src/visionset/formats/mot/reader.py) y
[*`cvat-video-import`](../../../../src/visionset/formats/cvat/video.py) es uno del tres que
imágenes de orden a secuencias y pistas de nombre;
[*`cvat-images-import`](../../../../src/visionset/formats/cvat/images.py);
[*`kitti-import`](../../../../src/visionset/formats/kitti/reader.py), el cual convierte *KITTI
cámara-cajas de marco al *lidar marco en
[*`kitti/frames.py`](../../../../src/visionset/formats/kitti/frames.py), donde la conversión de delantero del
 exportador es su *inverse; y uno sin exportador,
[*`nuscenes-import`](../../../../src/visionset/formats/nuscenes/reader.py), El cual mueve *nuScenes'
cajas globales al *LIDAR_marco SUPERIOR a través de cada *keyframe  poses en
[*`nuscenes/poses.py`](../../../../src/visionset/formats/nuscenes/poses.py). El *`yolo` el alias
resuelve a *`ultralytics` para *importers también. Qué una importación hace con el *dataset es
[importación.*md](../../import.md).

## Mapas de profundidad

El mapa de profundidad de una imagen ([el *decision](../decisions/a-depth-map-is-a-per-asset-raster-not-an-annotation.md))
no es una geometría, así que ninguna lista de geometría dice si un formato escribe uno. Un exportador dice tan con
el opcional *`writes_depth`, *`exact` o *`quantised`, leído a través de *`depth_writing_of`; sus objetivos
entonces puestos *`carries_depth`, y un objetivo lleva al menos una geometría o mapas de profundidad.  Lee cada
mapa  *VSDEPTH1 bytes a través de *`content` bajo el manifestar es *`depth.content_hash`; aquellos lee no
es contado como cuadros. El informe de compatibilidad añade el *`depth` faceta a *`uncarried` cuándo una
emisión aguanta un mapa y el formato escribe ninguno, o un *pre-procesando la receta tiene un paso que gotas
él (una receta que lleva cada mapa sólo añade una nota), y *`depth_precision` cuándo el formato *quantises, cualquier cosa el formato  *`lossy`; ambos piden consentimiento. Una
profundidad de escritura del formato no es rechazada como escribiendo ninguna #sello cuándo la emisión aguanta un mapa.

La transcripción de una región de texto ([el *decision](../decisions/a-transcription-is-an-attribute-of-a-text-region.md))
es así mismo ninguna geometría. Un exportador dice que escribe uno con el opcional *`writes_text`, y dice
 escribe una #sello sólo de una clase que designa un con *`text_only`, el cual el informe cuenta cada otra
#sello caída para. El informe añade el *`transcription` faceta a *`uncarried` cuándo una #sello escrita es
de una clase que designa el texto y el formato no declara *`writes_text`, cualquier cosa su *`lossy` o
*`loses`;  pide consentimiento. Sólo *`icdar2015` lo declara. Un exportador que escribe cada serie y
totalidad de atributo booleano y lo lee atrás dice tan con *`keeps_text_attributes` (*`coco`,
*`cvat-images`): la serie sobrevive, así que la faceta no es informada y una nota dice el señalamiento no
es escrito. *`refusal_in` Deja un formato da el control la frase su exportación criaría, y
*`reduces_in` nombra las #sello  escribe reducido aunque  apoya su geometría.

Tres barco de formatos. Dos es la verdad de tierra de profundidad de formas está intercambiada en: un *lossless flotador
*raster, y *KITTI conclusión de profundidad  16-mordió *PNG, el codificando la mayoría de profundidad *benchmarks y *loaders
leído. El tercio, *`yolo-depth`, es el diseño de un entrenador: *Ultralytics' pares de tarea de la profundidad
*`images/<fold>/<stem>` con *`depth/<fold>/<stem>.npy` o un *scaled 16-mordió *PNG, y *`yolo-depth`
escribe el *NPY, *float32 metros, así que  es exacto. *`depth-tiff` Ronda-viajes el almacenados *float32 los metros mordieron para mordió. *`kitti-depth`
Escribe *`round(metres * 256)`, así que un valor vuelve dentro 1/512 *m; una distancia allende *`65535 / 256`
*m o de 1/512 *m o menos tiene ninguna cuenta otro que el 0 que significa ninguna medida, así que  está escrito 0,
contado por mapa en *`depth.json` y nombrado en el informe  *`format_notes`. Su *importer lee
1/256 *m y 0 a no ser que el descriptor declara otra escala y cuenta nula, e informa la
conversión. *`yolo-depth` Tiene no *importer. Ambos *importers leídos *z-profundidad sólo y rechazar un descriptor que declara distancia de rayo, porque
las ventajas una importación crea tener ninguna calibración para convertir él con.

## Qué un *plugin declara

El *`Exporter` puerto ([*`kernel/ports/exporter.py`](../../../../src/visionset/kernel/ports/exporter.py))
pide tres hechos de capacidad, y la ruptura entre ellos es la parte
interesante:

- *`lossy` - Una declaración de manta aproximadamente todo una lista de capacidad no puede ver:
  atributos, confianza, *provenance, y un *polyline es por-vértice *`visibility`
  donde el formato no tiene ninguna #hueco para él (cada formato de camino pero *`openlane-2d`).
  Cierto o falso para el formato, para siempre. Un opcional *`loses` nombres el
  *`ExportFacet`s  cubre, así que el informe pide consentimiento sólo para aquellos unos
  controles de emisión; *`loses_in(manifest)` añade lo que único algunas emisiones pierden, tan
  *`openlane-2d` añade pistas y secuencias de una secuencia no puede poner fuera.
- *`supported_geometries` - Qué  escribe **intacto**.
- *`degraded_geometries` - Qué  escribe **habiendo perdido algo**, como un
  polígono o un *rotated caja (*`obb`) llegando como su axial-alineó *bounding caja. Un
  formato escribe un *rotated la caja está encerrando caja sólo cuándo  declara *`obb` aquí;
  *`_yolo_writer.detect_rows` gotas un a no ser que su dialecto pide
  *`degraded_detect_rows`, así que el *`ultralytics` dialecto, el cual no lo declara
  , escribe ninguno.

Dos exportadores escriben *`keypoints`, como variantes de su existiendo *plugins más que nombres de
formato nuevo: *`coco` escribe *keypoint filas junto a sus otras clases, y *`ultralytics` deriva un *`pose`
tarea la manera  deriva *`segment` (*`_yolo_writer.derive_task`) y escribe *`kpt_shape` filas. Ambos
derivan la fila está requerida caja  del *labeled puntos (*`formats/_keypoints.py`). Un diseño de pose
aguanta uno *keypoint cuenta y no otra forma de fila, tan *`ultralytics` rechaza una emisión que mezcla
*keypoints con cajas o polígonos, o dos *keypoint cuentas, con *`EXPORT_SOURCE_UNREADABLE` antes de
escribir; el informe de compatibilidad no puede ver que, porque  juzga geometrías un a la vez.
Cada otra exportación informa cada *keypoints anotación como caído a través de la misma compatibilidad
e informe de pérdida y necesita consentimiento disipado. Encima importación, *`ImportedClass.keypoints` lleva la
fuente  *spec a un derivado *schema.

Tres exportadores escriben un *`mask`: *`coco`, *`coco-panoptic` y *`segmentation-png` declararlo
apoyado, y *`coco-panoptic` y *`segmentation-png` declarar *`polygon` degradado porque ellos
*rasterize uno a sus mapas de píxel. Cada otra exportación informa cada anotación de máscara como caído
a través de la misma compatibilidad e informe de pérdida. Un mapa de clase aguanta una clase por píxel, tan
*`segmentation-png` escribe varias máscaras de una clase como su unión y da un píxel disputado
el más bajo *id; el informe de exportación no puede ver que por cuadro, así que el descriptor  escribe lista
aquellos cuadros bajo *`visionset.overlaps`. Un *panoptic el mapa aguanta un segmento por píxel y mantiene
cada máscara aparte, tan *`coco-panoptic` rechaza una ventaja donde dos reclamación de máscaras un píxel en cambio,
nombrando ambas anotaciones.

El últimos dos son disjuntos, y una geometría en tampoco no es escrito en absoluto. Un opcional
*`tracked_only` dice el formato escribe una #sello sólo como una observación de una pista liberada, como *`mot`
y *`cvat-video` hacer, así que el informe cuenta cada otra #sello cayó; los marcos  escriben es
cada ocurrencia el manifestar es *`sources` control de la fuente de aquella pista, no sólo el observado unos.
Una fuente de vídeo no es listada en *`sources`, y un manifestar más viejo que versión 9 lista ninguno, tan para
aquellos sólo el observó los marcos están escritos. Un opcional *`single_tag` dice el formato escribe una
etiqueta de clasificación por ventaja, tan *`classification-dir` hace: el informe cuenta cada etiqueta junto al
 mantenido (el primer por nombre de clase) cayó, y una ventaja sin etiqueta en *`untagged_assets`. Un
opcional *`judged_as` nombres el *gated clase de #sello el formato escribe una geometría como, tan *`coco-panoptic`
escribe máscaras y polígonos como *panoptic segmentos: los pasos de una receta son entonces juzgados sobre aquellas #sello por la fila de aquella
clase del *augmentation matriz, por preestreno, *pre-vuelo y exportación igualmente. Tres
estados más que dos, porque unas respuestas booleanas "es esto  escritos?" Y "es esto
escrito intacto?" Con una palabra - y una visita que consiente para perder tres anotaciones
recibirían dos de ellos atrás tan cajas.

Junto a ellos sienta *`targets`: los modelos el formato escribe para, cada cual un congelado
*`ExportTarget` con sus tareas, las geometrías una exportación dirigió a él lleva, y
el *pre-procesando pistas un editor de receta *preselects. Un formato que no es un entrenador es
declara uno apunta nombrado después de que él, así que cada superficie *renders un control. El
registro valida el *declarations en el escáner, y tres reglas están aplicadas allí
más que en tiempo de exportación: un exportador declara al menos un objetivo, porque un
formato con ninguno está instalado todavía *unreachable a través del controla una superficie
*renders; la estancia de geometrías de cada objetivo dentro de la unión del exportador
*`supported_geometries` y *`degraded_geometries`, así que el catalogar nunca promete una
lima el formato no escribe; y un nombre de objetivo está declarado por exactamente uno
formato instalado, así que resolviendo nunca es una suposición. Los primeros dos residuos con
*`InvalidExportTarget` y el tercer con *`ExportTargetConflict`, y el
*kernel deriva el catalogar *`GET /export-targets`, *`visionset target list` y
*`list_export_targets` todo *render. [*`docs/content/releases.md`](../../releases.md#export-targets)
Lleva el catalogar y la regla de estrechamiento.

## El *sibling grupo: *preprocessing #motor

[*`src/visionset/preprocessing/`](../../../../src/visionset/preprocessing/) Es el mismo
 mecanismo un portuario encima. *`PreprocessingDriver`
([*`kernel/ports/preprocessing.py`](../../../../src/visionset/kernel/ports/preprocessing.py))
Es el portuario un motor de píxel implementa - *`step_kinds` y *`apply(step, image, *, seed,
variant)` - y *`preprocessing.registry` escanea el *`visionset.preprocessing`
entrada-grupo de punto, mantiene qué satisface el portuario y tonos él por clase de paso, con
*`drivers()`, *`pick()`, *`driver_for()` y *`driver()` *mirroring la forma del
 registro de formato. El dos construido-en #motor, *`pillow-resize` y *`pillow-augment`, vivos en
[*`pillow/`](../../../../src/visionset/preprocessing/pillow/). El *kernel toma casos
de #motor a través de *`ReleaseService.export(..., drivers=)` y nunca un nombre, y el
contrato de pureza lo prohíbe importando este envase para la razón  prohíbe
*`formats`. [*`preprocessing-drivers.md`](preprocessing-drivers.md) Es la guía a
escritura un - el puerto, la entrada-grupo de punto, la regla de dependencia y las pruebas
de admisión - y [*`docs/content/preprocessing.md`](../../preprocessing.md) portadas lo que una
receta es y lo que la promesa de #motor.

Un *plugin también coge un *`ContentReader` y nunca un *`BlobStore`: un lector puede leer
donde el puerto podría también *`put`, y un *plugin que podría escribir a la tienda
de contenido podría dar unos bytes de emisión nadie publicó.

También coge la ruptura de la emisión *`assignment`, cortado una vez por el *kernel sobre el entero
congelado manifiesta, y ventajas de sitios por él a través de *`folds_of`; nunca corta su propio,
porque el manifestar  está entregado puede aguantar menos ventajas que la emisión congelaron.
*`supported_modalities` Es opcional en el portuario y leído a través de
*`supported_modalities_of`, así que un *plugin escrito antes de los escáners existieron es todavía
descubierto y escribe imágenes.

## La puerta que mantiene un informe sincero

[*`tests/formats/test_report_agreement.py`](../../../../tests/formats/test_report_agreement.py)
Lee cada cuenta atrás fuera de los artefactos escritos y lo compara en contra lo que
el informe de compatibilidad alegó. Un cuarto exportador que registra al grupo
tampoco aterriza un contador allí o está declarado como uno aquello escribe nada - un formato
no puede ser añadido y tranquilamente *skipped.

Una exportación es [clase *selection](../../releases.md#class-selection) angosta el manifestar antes del *plugin
está entregado lo, así que un *plugin necesidades ningún cambio para él:  ve sólo el retuvo clases, en la emisión está
congelada orden , y les numera por sus reglas propias, como  numera una emisión entera es. El informe
*`class_selection` nombres el retuvo clases y graba qué estuvo sacado; no es una pérdida.

## Matriz de verificación

El [apoyo *matrix](../../support-matrix.md) valora cada tarea de marcaje y cita esta mesa para sus formatos.

Un *plugin  *declarations decir qué  está construido para llevar, y el descubrimiento dice sólo que  está
instalado. Tampoco dice si cualquier cosa lo ha comprobado. Aquello está grabado por separado, en
[*`verification.json`](../../../../src/visionset/formats/verification.json), un *versioned
descriptor que barcos en la rueda junto al *plugins.  Tiene una entrada por construido-en formato,
con la tarea y los dialectos del formato, y para cada dirección el formato tiene, la capacidad las
reclamaciones de entrada y las pruebas que atrás lo. [*`formats/matrix.py`](../../../../src/visionset/formats/matrix.py)
Une él con el instalado *plugins, una fila por *plugin y dirección, y
*`visionset format matrix`, *`GET /formats/matrix` y el *`format_matrix` *MCP herramienta todo *render
aquello une. El *kernel nunca lo lee.

Una fila lleva hechos separados más que uno "bandera" soportada:

- **Implementado** - un *plugin está instalado para aquella dirección. Una fila existe sólo para un instalado
  *plugin, y *`availability` dice si el formato tiene ambas direcciones o es
  **exportación-único** o **importación-único**.
- **Geometrías** - para un exportador, el *plugin  propio *`supported_geometries` y
  *`degraded_geometries`. Un *importer declara ninguna capacidad, así que sus geometrías son lo que  el
  descriptor lo graba leyendo. ***Unsupported** Es cada otra geometría una anotación puede aguantar.
- **Disipado** - el exportador  propio *`lossy` bandera, el cual es lo que  la puerta de consentimiento de la exportación lee. Un
  *importer tiene ninguno:  informa qué  cae por corrido, en las pérdidas del plan de importación.
- **Estado** - *`validated` cuándo al menos uno carreras de prueba grabada en CI, *`implemented` cuándo el
  descriptor cubre el *plugin pero ninguna prueba  cita carreras en CI, y *`no recorded evidence` para un
  *plugin el descriptor no cubre. Un tercer-fiesta *plugin es siempre el último, incluso cuándo
   registra bajo un construido-en  nombre: la evidencia está adosada sólo a *plugins interior implementado
  *`visionset.formats`.

Cada pieza de evidencia nombra una prueba y su clase:

- ***fixture** - Una prueba escribe una emisión construida, o lee una fuente construida, y afirma
  el contenido exacto.
- ***schema** - La salida está validada contra un publicado formal *schema. Ningún construido-en el formato
  tiene uno todavía, y las pruebas rechazan un descriptor que lo alega.
- **Viaje redondo** - *VisionSet  propio *importer lee atrás lo que su exportador escribió, y el resultado está
  comparado con qué entró.  Asoma las dos mitades están de acuerdo con cada cual otro, no que una tercera
  herramienta está de acuerdo con tampoco.
- **Lector independiente** - código que no es *VisionSet  *plugin lee las mismas limas y acuerda.
  Cualquiera una biblioteca externa como *`pycocotools` o *`ultralytics`, mantenido en un grupo
  de dependencia opcional y corrido por CI  *`format smoke` trabajo, o una prueba-local *parser escrito del
  diseño publicado.

*`validated` Es por tanto nunca una reclamación de compatibilidad llena con una herramienta o un *benchmark. Dice que
cuál prueba pase, y la columna de evidencia dice lo que amable  son. La evidencia marcada optar-en carreras
sólo en una máquina que suministros herramientas o dato reales (el *KITTI y *nuScenes muestras), y no
cuenta. [*`tests/formats/test_format_matrix.py`](../../../../tests/formats/test_format_matrix.py)
Falla cuándo un instalado construido-en tiene ninguna entrada, una entrada nombra no instalada *plugin, la capacidad de
una entrada discrepa con qué el *plugin declara, o una cita nombra una prueba que no existe
. Un nuevo construido-en tierras de formato con su entrada.

La mesa está generada por *`scripts/export_format_matrix.py` y corriente aguantada por una puerta de drift:

*<!-- format-matrix:begin — generated by scripts/export_format_matrix.py; do not edit -->
| Tarea | de | Dirección del formato y Geometrías | de dialecto | Degradaron | Evidencia | de | Estado Disipado |
| --- | --- | --- | --- | --- | --- | --- | --- |
| *`bdd100k-lane` | detección | de camino de la exportación: *BDD100K #sello de camino: uno *JSON por cuadro, cada camino un abierto *poly2d con su categoría propia | *polyline | — | sí | validó | *fixture; lector independiente (prueba-lector local del *BDD100K *poly2d #sello de camino) |
| *`classification` | clasificación | de imagen de la exportación: #sello.*csv, una fila por (imagen, etiqueta), junto a los cuadros bajo su etiqueta | de_clasificación de los pliegues | — | sí | validó | *fixture; viaje de ronda |
| *`classification` | clasificación | de imagen de la importación: #sello.*csv, una fila por (imagen, etiqueta), junto a los cuadros bajo su etiqueta | de_clasificación de los pliegues | — | — | validaron | *fixture; viaje de ronda |
| *`classification-dir` | clasificación | de imagen de la exportación: directorios de clase, &lt;imagen>/&lt;de>/&lt;clase de la ruptura> con tren de rupturas, *val (o válido, validación) y prueba, o una imagen &lt;de>/&lt;clase plana>; uno etiqueta por etiqueta | de_clasificación del cuadro | — | sí | validó | *fixture; viaje de ronda; lector independiente (*ultralytics entrenador, *`yolo` grupo) |
| *`classification-dir` | clasificación | de imagen de la importación: directorios de clase, &lt;imagen>/&lt;de>/&lt;clase de la ruptura> con tren de rupturas, *val (o válido, validación) y prueba, o una imagen &lt;de>/&lt;clase plana>; uno etiqueta por etiqueta | de_clasificación del cuadro | — | — | validó | *fixture; viaje de ronda |
| *`coco` | detección | de objeto de la exportación, segmentación de caso, *keypoint detección: COCO casos *JSON, una lima de casos por pliegue (tren_de casos.*json Y tan encima); segmentación como polígonos o como comprimidos *RLE máscaras; *keypoints: una categoría  *keypoints nombres y 1-esqueleto basado, filas de (*x, *y, *v) *triplets con *num_*keypoints, en la lima de casos junto a las otras clases; persona_*keypoints_*.*json Está leído cuándo ninguna lima de casos es presente | *bbox, *keypoints, máscara, polígono | — | ningún | validado | *fixture; viaje de ronda; lector independiente (*pycocotools, *`coco` grupo) |
| *`coco` | Detección | de objeto de la importación, segmentación de caso, *keypoint detección: COCO casos *JSON, una lima de casos por pliegue (tren_de casos.*json Y tan encima); segmentación como polígonos o como comprimidos *RLE máscaras; *keypoints: una categoría  *keypoints nombres y 1-esqueleto basado, filas de (*x, *y, *v) *triplets con *num_*keypoints, en la lima de casos junto a las otras clases; persona_*keypoints_*.*json Está leído cuándo ninguna lima de casos es presente | *bbox, *keypoints, máscara, el polígono | — | — | validó | *fixture; viaje de ronda; lector independiente (*pycocotools, *`coco` grupo) |
| *`coco-panoptic` | exportación | *panoptic segmentación: COCO *panoptic: *panoptic_&lt;ruptura>.*json Con segmentos_*info por cuadro, y un *RGB segmento *PNG por cuadro (*id = *R + 256 * G + 65536 * *B) | polígono | de máscara | sí | validó | *fixture; viaje de ronda |
| *`coco-panoptic` | importación | *panoptic segmentación: COCO *panoptic: *panoptic_&lt;ruptura>.*json Con segmentos_*info por cuadro, y un *RGB segmento *PNG por cuadro (*id = *R + 256 * G + 65536 * *B) | la máscara | — | — | validó | *fixture; viaje de ronda |
| *`createml` | detección | de objeto de la exportación: la manzana Crea ML detección de objeto: una anotaciones.*json Variedad de imagen y centro-cajas de píxel basado | *bbox | — | sí | validó | *fixture; viaje de ronda |
| *`createml` | detección | de objeto de la importación: la manzana Crea ML detección de objeto: una anotaciones.*json Variedad de imagen y centro-cajas de píxel basado | *bbox | — | — | validados | *fixture; viaje de ronda |
| *`culane` | detección | de camino de la exportación: *CULane: uno .Líneas.*txt De entero *x *y pares por cuadro, y una máscara de camino junto a él | *polyline | — | sí | validó | *fixture; lector independiente (prueba-lector local del *CULane .Líneas.*txt Pares); lector independiente (prueba-lectura de Almohada local del *CULane máscara de camino) |
| *`curvelanes` | detección | de camino de la exportación: *CurveLanes: uno *JSON por cuadro, cada camino una lista de *x/*y puntos | *polyline | — | sí | validó | *fixture; lector independiente (prueba-lector local del *CurveLanes documento de Líneas) |
| *`cvat-images` | detección | de exportación, segmentación, *polylines, *tagging: *CVAT para imágenes 1.1 XML, formas por cuadro | *bbox, etiqueta_de clasificación, *obb, polígono, *polyline | — | sí | lector | independiente validado (prueba-local *ElementTree lectura de *CVAT para imágenes 1.1); viaje de ronda |
| *`cvat-images` | Detección | de importación, segmentación, *polylines, *tagging: *CVAT para imágenes 1.1 XML, formas por cuadro | *bbox, etiqueta_de clasificación, *obb, polígono, *polyline | — | — | validado | *fixture; viaje de ronda |
| *`cvat-video` | la exportación | que sigue: detección, segmentación y *polylines sobre una secuencia: *CVAT para vídeo 1.1 XML, pistas de por-formas de marco encima los marcos de una tarea | *bbox, *obb, polígono, *polyline | — | sí | lector | independiente validado (prueba-local *ElementTree lectura de *CVAT para vídeo 1.1); viaje de ronda |
| *`cvat-video` | la importación | que sigue: detección, segmentación y *polylines sobre una secuencia: *CVAT para vídeo 1.1 XML, pistas de por-formas de marco encima los marcos de una tarea | *bbox, etiqueta_de clasificación, *obb, polígono, *polyline | — | — | validado | *fixture; viaje de ronda |
| *`darknet` | detección | de objeto de la exportación: *Darknet *obj.Dato, *obj.Nombres y tren.*txt/Válido.*txt Listas de imagen sobre *YOLO clase *cx *cy *w *h filas | *bbox | *obb, el polígono | sí | validó | *fixture; viaje de ronda |
| *`darknet` | detección | de objeto de la importación: *Darknet *obj.Dato, *obj.Nombres y tren.*txt/Válido.*txt Listas de imagen sobre *YOLO clase *cx *cy *w *h filas | *bbox, el polígono | — | — | validó | *fixture; viaje de ronda |
| *`depth-tiff` | valoración | de profundidad de la exportación: uno solo-canal 32-mordió flotador *TIFF de *z-metros de profundidad por cuadro, *NaN para ninguna medida, con una profundidad.*json Descriptor y por-listas de ruptura del pliegue | — | — | sí | validaron | *fixture; lector independiente (prueba-local *TIFF *parser sobre *struct, ninguna Almohada); viaje de ronda |
| *`depth-tiff` | valoración | de profundidad de la importación: uno solo-canal 32-mordió flotador *TIFF de *z-metros de profundidad por cuadro, *NaN para ninguna medida, con una profundidad.*json Descriptor y por-listas de ruptura del pliegue | — | — | — | validaron | *fixture; viaje de ronda |
| *`dota` | exportación | detección de objeto orientado: *DOTA *labelTxt: *x1 *y1 *x2 *y2 *x3 *y3 *x4 *y4 la categoría difícil por *rotated caja, en píxeles | *obb | — | sí | validó | *fixture; viaje de ronda; lector independiente (*ultralytics *DOTA convertidor, *`yolo` grupo) |
| *`dota` | importación | detección de objeto orientado: *DOTA *labelTxt: *x1 *y1 *x2 *y2 *x3 *y3 *x4 *y4 la categoría difícil por *rotated caja, en píxeles | *obb | — | — | validados | *fixture; viaje de ronda |
| *`icdar2015` | Detección | de texto de escena de exportación y reconocimiento: *ICDAR 2015 escena incidental verdad de tierra del texto: *gt_&lt;cuadro>.*txt Filas de *x1,*y1,*x2,*y2,*x3,*y3,*x4,*y4,transcripción en píxeles enteros, ### para una región ilegible | *bbox, *obb, el polígono | — | sí | validó | *fixture; viaje de ronda; lector independiente (prueba-ruptura local de cada tierra-fila de verdad a ocho enteros y el resto de la línea) |
| *`icdar2015` | detección | de texto de escena de importación y reconocimiento: *ICDAR 2015 escena incidental verdad de tierra del texto: *gt_&lt;cuadro>.*txt Filas de *x1,*y1,*x2,*y2,*x3,*y3,*x4,*y4,transcripción en píxeles enteros, ### para un polígono de | región ilegible | — | — | validó | *fixture; viaje de ronda |
| *`kitti` | exportación | 3D objeto detección en *lidar escáners: *KITTI objeto: *velodyne .Escáners de cubo, #sello_2 filasdequince columnas y *calib limas, por partir | *cuboid_3*d | — | sí | validó | *fixture; lector independiente (prueba-local *parser del escrito *velodyne, #sello_2 y *calib limas, con esperó los valores salieron a mano del *KITTI *devkit convenciones); viaje de ronda; opta-en: viaje de ronda |
| *`kitti` | importación | 3D objeto detección en *lidar escáners: *KITTI objeto: *velodyne .Escáners de cubo, #sello_2 filasdequince columnas y *calib limas, por partir | *cuboid_3*d | — | — | validado | *fixture; lector independiente (prueba-la proyección local escrita del *KITTI *devkit convenciones); viaje de ronda; opta-en: *fixture |
| *`kitti-depth` | valoración | de profundidad de la exportación: *KITTI moda de conclusión de la profundidad 16-mordió *PNG por cuadro, ronda = de cuenta(metros * 256) y 0 para ninguna medida, con una profundidad.*json Descriptor y por-listas de ruptura del pliegue | — | — | sí | lector | independiente validado (prueba-local *PNG descodificador sobre *zlib y el *PNG filtros, ninguna Almohada); *fixture; viaje de ronda |
| *`kitti-depth` | valoración | de profundidad de la importación: *KITTI moda de conclusión de la profundidad 16-mordió *PNG por cuadro, ronda = de cuenta(metros * 256) y 0 para ninguna medida, con una profundidad.*json Descriptor y por-listas de ruptura del pliegue | — | — | — | validaron | *fixture; viaje de ronda |
| *`labelme` | detección | de objeto de la exportación, segmentación de caso: *LabelMe *JSON: uno documenta por cuadro junto a él, rectángulo y formas de polígono en píxeles | *bbox, el polígono | — | sí | validó | *fixture; viaje de ronda |
| *`labelme` | detección | de objeto de la importación, segmentación de caso: *LabelMe *JSON: uno documenta por cuadro junto a él, rectángulo y formas de polígono en píxeles | *bbox, el polígono | — | — | validó | *fixture; viaje de ronda |
| *`mot` | Exportación | *multi-objeta seguir: *MOTChallenge (*MOT16/17/20): *seqinfo.*ini, *img1 marcos y *gt/*gt.*txt Por secuencia | *bbox | — | sí | validó | *fixture; lector independiente (prueba-local *configparser y *csv lectura del *MOTChallenge diseño); lector independiente (*motmetrics, *`mot` grupo); lector independiente (*motmetrics marcador, *`mot` grupo); viaje de ronda |
| *`mot` | importación | *multi-objeta seguir: *MOTChallenge (*MOT16/17/20): *seqinfo.*ini, *img1 marcos y *gt/*gt.*txt Por secuencia | *bbox | — | — | validado | *fixture; viaje de ronda |
| *`nuscenes` | importación | 3D objeto detección y siguiendo en *lidar escáners: *nuScenes carpeta de versión de mesas junto a muestras/*LIDAR_SUPERIORES *keyframes | *cuboid_3*d | — | — | validados | *fixture; opta-en: *fixture |
| *`open-images` | detección | de objeto de la exportación: Imágenes Abiertas *V4-*V7 cajas: &lt;ruptura>-anotaciones-*bbox.*csv De normalizó *XMin/*XMax/*YMin/*YMax filas junto a clase-descripciones-*boxable.*csv | *bbox | — | Sí | validó | *fixture; lector independiente (prueba-local *csv y lectura de Almohada de las columnas de Imágenes Abiertas publicadas); viaje de ronda |
| *`open-images` | detección | de objeto de la importación: Imágenes Abiertas *V4-*V7 cajas: &lt;ruptura>-anotaciones-*bbox.*csv De normalizó *XMin/*XMax/*YMin/*YMax filas junto a clase-descripciones-*boxable.*csv | *bbox | — | — | Validado | *fixture; viaje de ronda |
| *`openlane-2d` | detección | de camino de la exportación, con por-visibilidad de vértice y pistas de camino: *OpenLane 2D: uno *JSON por el marco con camino_tacha llevar *uv, categoría, visibilidad y pista *id | *polyline | — | sí | validó | *fixture; viaje de ronda; lector independiente (prueba-lector local *parsing el camino_tacha tan río arriba  *lane2d evalúa.*cpp ) |
| *`openlane-2d` | Detección | de camino de la importación, con por-visibilidad de vértice y pistas de camino: *OpenLane 2D: uno *JSON por el marco con camino_tacha llevar *uv, categoría, visibilidad y pista *id | *polyline | — | — | validó | *fixture; viaje de ronda |
| *`segmentation-png` | exportación | segmentación semántica: clase-índice *PNG por cuadro (8-mordió, o 16-mordió pasado 255 *ids) con una segmentación.*json Descriptor; la importación también lee máscaras de paleta y el *VOC diseño con un sufijo de máscara, como el polígono de | máscara | de estados de descriptor | sí | validó | *fixture; viaje de ronda; lector independiente (prueba-local *PNG descodificador sobre *zlib y el *PNG filtros, ninguna Almohada) |
| *`segmentation-png` | Importación | segmentación semántica: clase-índice *PNG por cuadro (8-mordió, o 16-mordió pasado 255 *ids) con una segmentación.*json Descriptor; la importación también lee máscaras de paleta y el *VOC diseño con un sufijo de máscara, como la máscara de | estados del descriptor | — | — | validó | *fixture; viaje de ronda |
| *`tfrecord` | detección | de objeto de la exportación: *TensorFlow Detección de Objeto *API *tf.Tren.Récords de ejemplo: &lt;ruptura>.*tfrecord De imagen/imagen codificada y normalizada/objeto/*bbox/* cajas junto a un mapa_de #sello.*pbtxt | *bbox | — | Sí | validó | *fixture; lector independiente (prueba-local *TFRecord enmarcando, *CRC32C y *protobuf cable *parser sobre los nombres de característica de Detección de Objeto); viaje de ronda |
| *`tfrecord` | detección | de objeto de la importación: *TensorFlow Detección de Objeto *API *tf.Tren.Récords de ejemplo: &lt;ruptura>.*tfrecord De imagen/imagen codificada y normalizada/objeto/*bbox/* cajas junto a un mapa_de #sello.*pbtxt | *bbox | — | — | Validado | *fixture; viaje de ronda |
| *`tusimple` | detección | de camino de la exportación: *TuSimple: uno *JSON récord por cuadro, caminos *sampled en compartidos *h_filas de muestras | — | *polyline | sí | validó | *fixture; lector independiente (prueba-lector local del *TuSimple *JSON diseño de Líneas); lector independiente (prueba-local *re-implementación de *TuSimple  *LaneEval fórmula de exactitud) |
| *`ultralytics` (alias *`yolo`) | detección | de objeto de la exportación, segmentación de caso, clasificación de imagen, valoración de pose: detecta: dato.*yaml Con ruta y *indexed nombres, clase *cx *cy *w *h filas; segmento: el mismo diseño con filas de polígono normalizado; clasifica: una clase-árbol de directorio por pliegue; pose: el mismo diseño con *kpt_forma [*N, 3] y clase *cx *cy *w *h entonces *x *y *v por *keypoint filas | *bbox, etiqueta_de clasificación, *keypoints, el polígono | — | sí | validó | *fixture; viaje de ronda; lector independiente (*ultralytics, *`yolo` grupo); lector independiente (*ultralytics entrenador, *`yolo` grupo) |
| *`ultralytics` (alias *`yolo`) | detección | de objeto de la importación, segmentación de caso, clasificación de imagen, valoración de pose: detecta: dato.*yaml Con ruta y *indexed nombres, clase *cx *cy *w *h filas; segmento: el mismo diseño con filas de polígono normalizado; clasifica: una clase-árbol de directorio por pliegue; pose: el mismo diseño con *kpt_forma [*N, 3] y clase *cx *cy *w *h entonces *x *y *v por *keypoint filas | *bbox, etiqueta_de clasificación, *keypoints, el polígono | — | — | validó | *fixture; viaje de ronda |
| *`voc` | Detección | de objeto de la exportación: Pascal *VOC: uno XML por cuadro, 1-basado *inclusive cajas, un *ImageSets listado por plegar | *bbox | *obb, el polígono | sí | validó | *fixture; viaje de ronda |
| *`voc` | detección | de objeto de la importación: Pascal *VOC: uno XML por cuadro, 1-basado *inclusive cajas, un *ImageSets listado por pliegue | *bbox | — | — | validado | *fixture; viaje de ronda |
| *`yolo-depth` | valoración | de profundidad de la exportación: *Ultralytics profundidad: uno 2D poco-*endian *float32 *NPY de *z-metros de profundidad por cuadro debajo pliegue/&lt;de profundidad>, *NaN para ninguna medida, junto a pliegue/&lt;de imágenes>, con un dato.*yaml Y una profundidad.*json El descriptor | — | — | sí | validó | *fixture; lector independiente (prueba-local *NPY encabezamiento y lector de byte, ningún *numpy); lector independiente (*ultralytics *DepthDataset, *`yolo` grupo); lector independiente (*ultralytics entrenador, *`yolo` grupo) |
| *`yolo-obb` | exportación | detección de objeto orientado: *Ultralytics *OBB: clase *x1 *y1 *x2 *y2 *x3 *y3 *x4 *y4 filas, normalizados, bajo el *ultralytics diseño | *obb | — | sí | validó | *fixture; viaje de ronda; lector independiente (*ultralytics entrenador, *`yolo` grupo) |
| *`yolo-obb` | importación | detección de objeto orientado: *Ultralytics *OBB: clase *x1 *y1 *x2 *y2 *x3 *y3 *x4 *y4 filas, normalizados, bajo el *ultralytics diseño | *obb | — | — | validado | *fixture; viaje de ronda |
| *`yolov5-yaml` | detección | de objeto de la exportación: *YOLOv5 dato.*yaml Gramática (*nc, una lista de nombres, ./ Rutas de ruptura) sobre *YOLO clase *cx *cy *w *h filas | *bbox | *obb, el polígono | sí | validó | *fixture; lector independiente (prueba-local *parser del *YOLOv5 dato.*yaml Gramática (el descriptor único)); viaje de ronda |
| *`yolov5-yaml` | detección | de objeto de la importación: *YOLOv5 dato.*yaml Gramática (*nc, una lista de nombres, ./ Rutas de ruptura) sobre *YOLO clase *cx *cy *w *h filas | *bbox, el polígono | — | — | validó | *fixture; viaje de ronda |
*<!-- format-matrix:end -->

## Narrado

[*`docs/content/releases.md`](../../releases.md) Portadas el ser de artefacto exportó.
*`ReleaseService`  propio *docstring portadas la puerta de consentimiento.
