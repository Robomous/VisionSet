# Importación

Importación de uso para traer un existiendo *labeled *dataset a *VisionSet. Una importación lee un formato como
 COCO, *KITTI, o *nuScenes, crea ventajas para los medios de comunicación, y almacena las anotaciones con
*`import` *provenance.  Crea un *schema si el proyecto tiene ninguno y abre la obra como un
lote aprobado. Inicio el lote para revisar o corregir las #sello antes de promoverlo. Ve
[el *labeled-importación de lote *decision](architecture/decisions/an-import-is-a-labeled-batch.md).

Corrido la importación a través del *SDK, CLI, o *MCP con un directorio accesible a aquel proceso.
El [superficie *guide](surfaces.md) puntos a favor de entrada de las listas que importan y *ingesting medios de comunicación.

## Qué una importación hace

1. **Lee la fuente.** Un *importer *plugin, escogido por nombre de formato, lee el directorio y
   regresa las clases, las imágenes (o el punto-escáners de nube) por ruta relativa, las #sello en
   cada, y un informe de todo no podría representar.  Escribe nada. Un *dataset de
   los escáners también declara el [*frame](sources.md#point-cloud-directories-and-their-frame) sus escáners
   y las #sello están escritos en.
2. **Planes.** Cada imagen listada está descodificada y emparejado por contenido contra las ventajas del proyecto.
   Una imagen los nombres de fuente pero no aguanta, una imagen fuera de cualquier secuencia cuyos bytes repiten
   otro es, y una #sello completamente fuera de su imagen está añadida al informe de pérdida.
3. **Comete.** Las imágenes están almacenadas por contentar *hash, como [*ingest](ingest.md) les almacena; un
   proyecto sin *schema coge versión 1 del *dataset  clases; las #sello y un lote están
   escritos y el lote está aprobado, en una transacción. La aprobación siembra cada *labeled ventaja como
   *`annotated`. Nada está completado o promovió.

Un *dataset de las imágenes también pueden ordenar algunos de sus imágenes a **secuencias**, como *OpenLane
segmentos, *MOTChallenge secuencias o *CVAT tareas de vídeo, y nombrar el objeto cada sorteos de #sello dentro un - su **pista *id**. Cada secuencia que aguanta
una ventaja la carrera crea o las #sello acaece un nuevos *`image_sequence` fuente, con uno enmarca ocurrencia
por coloca  aguanta, y cada pista *id en  acaece una pista  de aquella fuente con el *id como su
*`external_id`, observando las #sello la carrera escribe; las reglas son
[una pista observa marco *occurrences](architecture/decisions/a-track-observes-frame-occurrences.md).
Cada importación escribe sus fuentes propias, tan igual *id en dos secuencias, o en dos importaciones de uno,
es dos pistas y nunca fusiona. Una #puesto cuya imagen la fuente no aguanta es un vacío, y uno
cuyos bytes repiten una imagen más temprana es una ocurrencia  de la ventaja de aquella imagen; dentro de una secuencia,
más temprano significa más temprano en el orden propio de la secuencia, no en orden de ruta. Su tierra de #sello en aquella ventaja
más que ser perdió: una #sello seguida siempre acaece una anotación de su propio, porque una pista
observa cada ocurrencia a través de una anotación diferente, y un *untracked uno está añadido sólo cuándo la
ventaja  no ya lleva una #sello igual, así que él nunca *stacks. Un clip plenamente estático - cada marco
los mismos bytes - es por tanto un holding de ventaja una anotación por #sello seguida por marco, *N
cajas idénticas para una pista que estands todavía a través de *N marcos. Una pista toma la clase de su primera #sello en orden de secuencia: una
#sello más tardía del mismo *id y otra clase, o una segunda #sello de uno *id en uno enmarca, está mantenido
*untracked e informado como un *`attribute` pérdida. El plan cuenta el *`sequences` un comete escribiría
 y el *`tracks` sobre las #sello  escribiría, así que un *re-correr aquello escribe nada cuenta ninguno;
la carrera regresa las fuentes en *`source_ids` y cuenta *`tracks_written`. Una pista observa 2#D #sello
en imágenes, y toma un tipo de geometría solo, un *rotated la caja que cuenta como cajas: una #sello más tardía del mismo
 *id y otro tipo de geometría está mantenido *untracked e informó la misma manera.

Un *dataset de los escáners pueden ordenar sus escáners la misma manera, como *nuScenes la escena hace: cada secuencia
que aguanta un escáner la carrera crea o las #sello acaece un nuevos *`point_cloud_sequence` fuente, y cada cual sigue
*id una pista sobre su *`cuboid_3d` #sello. Las reglas son la secuencia de imagen  es, con dos diferencias. Un
escáner cuyos puntos repiten un más tempranos uno es una ocurrencia  de la ventaja de aquel escáner, pero sus #sello propias están
perdidas, como siempre eran para un escáner repetido. Y una secuencia puede declarar la #puesto de cada marco, así que un
sitio en el *dataset  orden sin escáner, como un *nuScenes muestra sin *LIDAR_SUPERIOR *keyframe, es un
vacío más que mover el resto. La secuencia declara ningún marco de escáner: cada escáner se queda una ventaja del
 punto-fuente de nube en la raíz de importación, el cual declara el marco su *cuboids está leído en.

Un *dataset de los escáners difiere en tres maneras. Un *headerless el escáner está almacenado como binario *PCD de sus bytes
propios, así que  es un *`point_cloud` ventaja como un *ingested un, con su preestreno. La misma transacción
escribe un punto-fuente de nube en el directorio de importación que declara el *dataset  marco, o reutilizaciones el
 ya allí; uno allí declarando otro marco rechaza la importación con
*`CALIBRATION_IN_USE`, tan hace un escáner ya en el proyecto bajo una fuente de otro marco,
porque sus #sello serían leídas en otras hachas. El primero está rechazado incluso mientras ninguno de los escáners de la
fuente aguanta una #sello, donde registrando el directorio directamente con otro marco reemplazaría
 el *declaration: una importación nunca *re-declara un marco, así que registra el directorio con el marco de la
importación primero cuándo nada depende en el viejo un. El marco de cada escáner etiquetado está
comprobado otra vez dentro del cometer es transacción, bajo el escribir cerrar un cambio de marco toma, así que un
marco declaró otra vez mientras los escáners eran almacenados rechaza la importación más que dejar una
#sello en hachas su fuente ya no declara. Una #sello de escáner tiene ninguna imagen para caer exterior de, así que
ninguno está caído para su #puesto. El plan cuenta *`scans` y nombra el *`frame`. Un escáner puede nombrar
un *`group_label` - el puesto la fuente dice que pertenece a, como un *nuScenes escena - y una ventaja
nueva lo mantiene tan *provenance; una ventaja ya en el proyecto mantiene cualquier cosa  llegó con. Un
directorio *ingest declara la misma #sello para todo  crea - ver
[fuentes.*md](sources.md#declaring-a-capture-group).

Un existiendo *schema nunca es cambiado por una importación. Una #sello cuya clase o geometría el activo
*schema no puede aceptar residuos la importación entera, tan hace una #sello que aterrizaría en una ventaja ya
en el *dataset o aguantado por otro lote.

***Keypoint *specs.** Un *importer puede dar un *keypoints clase un *keypoint *spec (*`coco` de una
categoría  *`keypoints` y *`skeleton`, *`ultralytics` como *`kp1` a *`kpN` de *`kpt_shape`). Sin
*schema, la versión la importación crea lo lleva. Contra un activo *schema la fuente  *spec no
es consultado: el *schema  propio *spec nombres los puntos, y un *keypoints la #sello de otra cuenta
rechaza la importación (*`KEYPOINT_COUNT_MISMATCH`), como una anotación escribe hace.

**Atributos.** Un *importer puede definir atributos en una clase y dar cada valores de atributo de la #sello.
Sin *schema, la versión la importación crea declara cada clase con las definiciones la fuente
lo da. Cada valor es entonces juzgado contra la clase  aterriza debajo - el activo *schema es, o
el la importación crea - por la regla una anotación escribe usos: un valor la clase no declara
, o uno su definición rehusa, es un *`attribute` la pérdida contada por clase y nombre
de atributo, y la #sello está mantenida sin él. Una #sello entonces careciendo de un atributo su clase requiere es un
*`label` pérdida sólo y no es escrito. Un existiendo *schema nunca es ensanchado para tomar un valor, y
las definiciones una fuente da no es consultado en contra uno. Si una #sello es ya en su
ventaja está decidida por clase y geometría: uno ya  no hay escrito otra vez, y cuándo  es
allí con otros valores de atributo - un *re-corridos después de la fuente cambió un valor, o un marco
de secuencia repetido cuya #sello difiere sólo en sus valores - el almacenó los valores están mantenidos y la
diferencia es un *`attribute` pérdida, nunca un silencioso no-*op.

## Consentimiento de necesidad de las pérdidas, por amable

Si una importación pierde cualquier cosa depende en la lima a mano, no en el formato: una COCO lima de
cajas, polígonos y *RLE las máscaras importa enteras, uno con regiones de multitud, *multi-polígonos de parte o *keypoints (de quién cajas no son mantenidas)  no. Así que el informe de pérdida está
computado del contenido, y un cometer aquello caería algo está rechazado con
*`IMPORT_NOT_CONSENTED` a no ser que los consentimientos de visita a cada **clase** de pérdida  informa:

| Amable | Qué está caído |
| --- | --- |
| *`class` | Una clase el proyecto  *schema no declara y #ninguno usos de #sello; un *CVAT #sello que nombres ninguna geometría los controles de ámbito. |
| *`geometry` | La caja (y cualquier COCO segmentación) de una COCO *keypoints fila o un *`ultralytics` fila de pose, cuyo *keypoints está mantenido; parte de una forma el *kernel tiene ningún tipo para, o que no *importer lee todavía, como *`yolov5-yaml` *keypoints, *keypoints en una COCO categoría que nombra ninguno, *VOC partes, 3D camino puntos o un *unusable por-visibilidad de vértice, mientras la forma él está mantenido; un *`yolo-obb` o *`dota` fila cuyas esquinas son sólo cercanas un rectángulo, mantenido como el rectángulo más cercano; o una COCO polígono de varias redes, mantenidos como uno enmascara *rasterized en centros de píxel; o un Crear ML *`coordinates` tono otro que *`x`, *`y`, *`width` y *`height`, la caja mantuvo; o Imágenes Abiertas puntosdeclic extremo (*`XClick1X` ... *`YClick4Y`), la caja mantuvo; o un *TFRecord la máscara de caso de la caja o *keypoints, la caja mantuvo. |
| *`label` | Una #sello entera: una COCO *RLE máscara que es *malformed o no la medida de su imagen, un *`segmentation-png` máscara sin cuadro o no la medida de su cuadro, un *`depth-tiff` o *`kitti-depth` mapa de profundidad sin cuadro, los píxeles un *`segmentation-png` ignora *id marcas, una COCO *panoptic cuadro  *void píxeles, un *panoptic mapa de segmento no la medida de su cuadro o un segmento que nombra ninguna categoría declarada, una #sello fuera de su imagen, una #sello que carece de un atributo su clase requiere, un *MOT fila cuyo *`conf` marcas  ignoró, un *CVAT forma el ámbito no tiene ninguna geometría para (puntos, *ellipse, *cuboid, máscara, esqueleto) o un *CVAT caja cuyo *`rotation` no es un número finito, un *LabelMe forma otro que un rectángulo o un polígono, o uno con el número incorrecto de puntos, un Crear ML anotación sin #sello, una caja de Imágenes Abierta en un *`ImageID` la fuente no aguanta ningún cuadro para, un *TFRecord caja en un ejemplo sin *`image/encoded` cuadro, un *`yolo-obb` o *`dota` fila de quién cuatro esquinas no son cercanas un rectángulo, o encerrar ninguna área. |
| *`image` | Una imagen los nombres de fuente pero no aguanta, o uno fuera de cualquier secuencia cuyos bytes repiten una imagen más temprana; sus #sello van con él. Una secuencia enmarca aquello repite uno mantiene sus #sello en la ventaja de aquella imagen. Un *nuScenes marco de cámara, el cual no es leído. Un *`segmentation-png` cuadro sin lima de máscara, el cual no es importado. Un *LabelMe el cuadro aguantó sólo tan *embedded *`imageData`. Unas Imágenes Abiertas *`ImageID` sin cuadro bajo el directorio de su ruptura, contado por lima de cajas. Un *TFRecord ejemplo sin *`image/encoded` cuadro, contado por lima récord. |
| *`scan` | Un escáner cuyos puntos repiten un escáner más temprano es, o uno ido de la fuente; sus #sello van con él. Un *nuScenes porra o marco de radar, el cual no es leído. |
| *`attribute` | Un atributo valora su clase no declara o no acepta, o uno una #sello ya en su ventaja aguanta *otherwise, y extras el *importer no lleva, como una COCO atributo valora aquello no es una serie, un booleano o un número, COCO  *`iscrowd` bandera (la región está mantenida como una #sello normal), un *`ultralytics` pose *dataset  *`flip_idx`, *VOC difícil o banderas de pose, un *DOTA *`difficult` bandera otro que *`0` o *`1`, un *OpenLane calibración de cámara, una pista *id fuera de una secuencia o uno una pista no puede aguantar, un *MOT la proporción de visibilidad de la caja o la ausencia de una identidad (un *`id` aquello no es positivo), un *CVAT definición de atributo el ámbito tiene no amable para o la gama de un número, *`occluded`, *`z_order`, *`group_id`, un *`subset` y la interpolación *CVAT expandiría, un *LabelMe *`group_id`, banderas de cuadro, una bandera de forma que no es un booleano y tonos *LabelMe no define, Tonos un Crear ML entrada o la anotación no define, unas Imágenes Abiertas *`LabelName` (MID) otro que su *`DisplayName`, un no-espacio *`Source` y columnas la lima de caja está documentada conjunto  no aguanta, un *TFRecord *`image/object/area`, cualquier característica fuera de la Detección de Objeto *schema, un *`image/source_id` otro que el *filename  raíz y una #sello-mapa *`display_name` otro que su *`name`, una COCO *panoptic segmento  *`iscrowd` *`1`, una categoría  *`isthing` *`0`, un *`supercategory` otro que su nombre, su *`color` y cualquiera otro *panoptic campo el *schema tiene ningún sitio para, *KITTI truncamiento, oclusión, alfa y calibración, *nuScenes atributos, visibilidad, cuentas de punto, poses y los campos de una escena otro que su nombre, y el caso *tokens de una escena que no puede ser ordenado o cuyo nombre no puede nombrar una fuente. |

La negativa lleva el informe lleno en su *`detail.losses`. Inspeccionando la fuente primero regresa
el mismo informe y escribe nada; su *`loss_kinds` es exactamente lo que el comete tiene que consentir a,
y su *`conflicts` es qué rechazaría el cometer cualquier cosa  consiente a.

## *Re-Corriendo

Una importación es un-disparó, no un *sync. Corriendo la misma fuente otra vez añade ninguna ventaja, porque las ventajas
están dirigidas por contenido, y ninguna #sello ya en su ventaja; cuándo nada es nuevo no crea ningún
lote en absoluto, y ninguna fuente o pista. Un *re-correr aquello escribe tierras cada secuencia  toca como
fuente nueva, cuyas pistas observan sólo las #sello que la carrera escribió. Una vez un *reviewer ha cambiado una
#sello importada, la versión de la fuente es nueva otra vez y tierras en una ventaja unos controles de lote, así que el
*re-corridos está rechazado.

## En un terminal y de un agente

```sh
visionset import coco ./coco-export --project road-signs --dry-run
visionset import coco ./coco-export --project road-signs --consent-lossy label
```

*`--dry-run` Huellas el informe de pérdida y sale 1 cuándo la misma orden sin él sería rechazada.
El lote *id va a *stdout. Ve [*cli.*md](cli.md#visionset-import).

Sobre *MCP, *`inspect_import` regresos el plan y *`import_dataset` comete, con *`consent_lossy`
nombrando las clases para aceptar. Ve [*mcp-herramientas.*md](mcp-tools.md).

## Formatos

| El formato | Lee | Informado tan perdido |
| --- | --- | --- |
| *`coco` | *`annotations/instances_*.json` con imágenes bajo *`images/<fold>/` o *`images/`, el diseño la COCO exportador escribe, o *`person_keypoints_*.json` cuándo ninguna lima de casos es presente; cajas, polígonosdered sola, y *RLE *`segmentation` objetos (serie comprimida o *uncompressed lista *`counts`, *`size` *`[height, width]`) como máscaras; una categoría  *`keypoints` nombres y 1-basó *`skeleton` como su *keypoint *spec, y cada cual de sus filas que llevan un *`keypoints` variedad como uno *keypoints #sello de *`(x, y, v)` *triplets (una fila de él sin uno mantiene su forma) | *`iscrowd` (la región está mantenida), un polígono de varias redes (mantenidos como uno *rasterized máscara), un *RLE máscara que es *malformed o no la medida de su imagen, un *keypoints la caja y la segmentación de la fila (*`geometry`), un *keypoints variedad que no es uno *triplet por nombre o cuyo *`v` no es *`0`, *`1` o *`2` (*`label`), *keypoints en una categoría que nombra ninguno, *captions y otro no-limas de casos (un *`person_keypoints_*` la lima junto a una lima de casos repite sus objetos), un atributo valora aquello no es una serie, un booleano o un número. Un *malformed *keypoint *spec, o una categoría dada dos *specs, rechaza la fuente. *Panoptic Las limas no son leer |
| *`coco-panoptic` | *`panoptic_*.json` bajo *`annotations/` o en la copa, cada cuadro  *RGB segmento *PNG en el directorio nombrado después del *JSON (junto a él o en el superior), cuadros bajo *`images/<split>/`, *`images/`, *`<split>/` o la copa; cada segmento como uno enmascara de su categoría | *Void píxeles, un *PNG no la medida de su cuadro, un segmento de un *undeclared categoría (*`label`); *`iscrowd` 1, *`isthing` 0, *`supercategory`, *`color` y otros campos (*`attribute`) |
| *`depth-tiff`, *`kitti-depth` | Cuadros y su nombre-mapas de profundidad emparejada como *`depth.json` descriptor en los estados superiores: *`images/` + *`depth/`, con partir directorios cuándo  les nombra; un 32-mordió flotador *TIFF de metros (*`depth-tiff`) o un 16-mordió *PNG de cuentas (*`kitti-depth`, 1/256 *m y *`0` para ninguna medida a no ser que el descriptor declara otros). Ninguna #sello | Un mapa de profundidad sin cuadro (*`label`). Ningún descriptor, una unidad otro que metros, distancia de rayo, o una escala encima muestras de flotador rechaza la fuente; un mapa no la medida de su cuadro o aguantando un cero o la distancia negativa rechaza la importación |
| *`segmentation-png` | Cuadros y nombre-clase emparejada-índice *PNG las máscaras pusieron fuera como *`segmentation.json` descriptor en los estados superiores: *`images/` + *`masks/`, con partir directorios cuándo  les nombra, o Pascal *VOC  *`JPEGImages/` + *`SegmentationClass/`; uno enmascara por presente de clase en cada cuadro | Ignoró píxeles, un cuadro sin máscara (no importado), una máscara sin cuadro o no la medida de su cuadro. Ningún descriptor, un *PNG modo el codificando  no leído, un *id el descriptor no declara o un color fuera de su paleta rechaza la fuente |
| *`openlane-2d` | *`labels/**/*.json`, un documento por la imagen que nombra él en *`file_path`, el diseño el *OpenLane 2D exportador escribe; caminos como *polylines en río arriba  *`uv` diseño o los puntos del exportador viejo, con su por-vértice *`visibility`; cada *`segment-*` directorio como una secuencia de imagen y sus caminos' *`track_id` como pistas | 3#D puntos (*`xyz`), una calibración de cámara, una pista *id fuera de un *`segment-*` secuencia, un camino *`attribute` otro que *`0` a *`4` o el eco del exportador viejo, un *`visibility` aquello no es uno *`0` o *`1` por punto (el camino está mantenido sin él), *malformed caminos |
| *`ultralytics` | *`data.yaml` con *`names` y cuadros bajo cualquier *`images/` directorio, #sello en el emparejando *`labels/` ruta, el diseño el exportador escribe; cajas (cuatro valores) y polígonos (seis o más, un incluso cuenta); con *`kpt_shape: [N, 2 or 3]`, cada fila como *`class cx cy w h` y *`N` puntos de *`x y` o *`x y v`, uno *keypoints #sello por fila, cada clase un *keypoints clase cuyo *spec nombres *`kp1` a *`kpN` sin esqueleto; o un árbol de clase (*`train`/*`val`/*`test` directorios de directorios de clase) como etiquetas | *Malformed filas, un índice de clase desconocido, un cero-área o completamente caja exterior, una lima de #sello sin cuadro, las #sello de un cuadro cuya medida no puede ser leída; en una pose *dataset la caja de cada fila (*`geometry`), *`flip_idx` (*`attribute`), y una fila que no es *`kpt_shape`  #periodo o cuyo *`v` no es *`0`, *`1` o *`2` (*`label`). Un *`kpt_shape` nombrando ningún *keypoint, o uno la mayoría de filas de #sello no son la #periodo de, rechaza la fuente |
| *`yolov5-yaml` | El mismo diseño con *`nc` y una lista de *`names`; una fila de pose mantiene su caja | Como *`ultralytics`, pero el *keypoints de una pose *dataset es un *`geometry` pérdida |
| *`darknet` | *`obj.names` (y *`obj.data`) con el mismo *`images/` y *`labels/` diseño | Como *`ultralytics`, pose de barra *datasets |
| *`yolo-obb` | El *`ultralytics` diseño y *`data.yaml`, cada fila un índice de clase y cuatro normalizó esquinas; cada cual un *rotated Esquinas | de caja sólo cercanas un rectángulo, mantenido como el rectángulo más cercano y un *`geometry` pérdida; una fila que no es una clase y exactamente ocho números, cuatro esquinas que no es cercano un rectángulo o encerrar ninguna área, un índice de clase desconocido, una caja completamente fuera de su cuadro, una lima de #sello sin cuadro, las #sello de un cuadro cuya medida no puede ser leída |
| *`dota` | Cuadros bajo cualquier *`images/` directorio, #sello en el emparejando *`labelTxt/` ruta (*`<fold>/images` y *`<fold>/labelTxt` como el *benchmark y el exportador les pone fuera), cada fila cuatro esquinas de píxel, una categoría y un opcional *`difficult`; cada cual un *rotated caja, la categoría su clase, un *`0` o *`1` bandera su booleano *`difficult` atributo | Un *`difficult` bandera otro que *`0` o *`1`, mantenido como La caja y perdido como la bandera; las esquinas sólo cercanas un rectángulo, mantenido como el rectángulo más cercano y un *`geometry` pérdida; una fila que no es ocho números, una categoría y como máximo una bandera, cuatro esquinas que no es cercano un rectángulo o encerrar ninguna área, una caja completamente fuera de su cuadro, una lima de #sello sin cuadro |
| *`icdar2015` | Cada cuadro bajo la fuente, cada *paired con su *`gt_<stem>.txt` junto a él, en el *`gt/` el directorio que reemplaza el último *`images/` segmento, o como el archiva de aquel nombre en la fuente (la competición  propio *`ch4_training_*` carpetas); cada fila ocho coordenadas y una transcripción, las comas mantuvieron; un byte-marca de orden y *CRLF está aceptado; cada cual un polígonodecuatro puntos de la clase *`word`, con *`text` y *`legible` atributos, y *`###` tan *`legible = false` sin transcripción. Importación uno parte a la vez cuándo los cuadros del mismo nombre sientan en varias carpetas y el diseño no es *`images/` junto a *`gt/`: con dos tierra-limas de verdad de una nombran y no *mirrored *`gt/` directorio, tampoco está leído y sus filas están contadas como *`label` pérdidas | Una fila que no es ocho números y una transcripción, una región de ninguna área o completamente fuera de su cuadro, y una tierra-lima de verdad sin cuadro, cada cual un *`label` pérdida |
| *`voc` | *`Annotations/**/*.xml` con cuadros bajo *`JPEGImages/`; Pose | de cajas, truncado, difícil y *occluded valores otro que *unspecified o *`0`, otro *`<object>` niños, partes, segmentación, un objeto sin nombre o caja, un cero-área o caja exterior |
| *`labelme` | Cada *`.json` bajo la fuente que es un objeto que aguanta *`shapes`, uno *LabelMe documento por cuadro, *`imagePath` resuelto contra el directorio del documento; *`rectangle` formas como cajas y *`polygon` formas (o formas sin *`shape_type`) como polígonos, en píxeles como escritos; forma *`flags` como atributos booleanos y un no-vacíos *`description` como la serie atribuye | Cada otro tipo de forma (*`circle`, *`line`, *`linestrip`, *`point`, *`points`, *`mask`, *`oriented_rectangle`, ...), un rectángulo que no es dos puntos, un polígono de menos que tres, una forma sin área, ninguna #sello o completamente fuera de su cuadro, *`group_id`, banderas de cuadro, otros tonos, un cuadro aguantó sólo tan *`imageData`. Un *`imagePath` dejando la fuente, *malformed *JSON, una coordenadanofinita o malo *`imageData` residuos la fuente |
| *`createml` | Cada *`.json` bajo la fuente que es una variedad de los objetos que aguantan *`image`, la manzana Crea ML  objeto-anotación de detección *JSON, cada *`image` resuelto contra el directorio de la lima y medido para su medida; cada anotación  *`coordinates` (*`x`, *`y` el centro, *`width`, *`height`, en píxeles) como cajas, su *`label` su clase | Una anotación sin #sello o completamente fuera de su cuadro, otros tonos de una entrada o anotación, otros tonos de *`coordinates` (mantenidos como la caja y un *`geometry` pérdida). Un *`image` dejando la fuente o no en él, un cuadro ilegible, *malformed *JSON o coordenadas, un númeronofinito o un ancho o cota que no es residuos positivos la fuente |
| *`open-images` | *`<split>-annotations-bbox.csv` En la copa (un *`oidv<N>-` el prefijo dejado), sus cuadros *`<split>/**/<ImageID>.<ext>` medidos para su medida, y uno *`class-descriptions-boxable.csv` (o *`class-descriptions.csv`) mapeo *`LabelName` a *`DisplayName`; cada cual rema una caja de su normalizado *`XMin`, *`XMax`, *`YMin`, *`YMax`, su clase el *`DisplayName`, *`Confidence` otro que *`1` su confianza y *`IsOccluded`, *`IsTruncated`, *`IsGroupOf`, *`IsDepiction`, *`IsInside` de *`1` o *`0` atributos booleanos | Un *`LabelName` otro que su *`DisplayName`, un no-espacio *`Source`, puntosdeclic extremo (mantenidos como la caja y un *`geometry` pérdida), otras columnas, una caja completamente fuera de su cuadro, un *`ImageID` sin cuadro (un *`image` pérdida, sus cajas *`label` pérdidas). Un *malformed fila o encabezamiento, un no-numéricos o coordenadanofinita, un máximo no por encima de su mínimo, un *undescribed *`LabelName`, dos utilizó *`LabelName` compartiendo un *`DisplayName`, un *`ImageID` en dos rupturas o emparejando dos cuadros, un cuadro ilegible, una lima de caja encima 4 *GiB y una lima de clase encima 128 *MiB residuos la fuente |
| *`tfrecord` | *TensorFlow Detección de Objeto *`tf.train.Example` récords: *`<split>.tfrecord` o *`.record` en la copa, un completo *shard conjunto *`<split>.tfrecord-00000-of-0000N`, o cualquier *GZIP-comprimido (detectado por su mágico), junto a uno *`label_map.pbtxt`; cada cual graba un cuadro de *`image/encoded`, sus cajas de normalizó *`image/object/bbox/{xmin,xmax,ymin,ymax}`, la clase de *`image/object/class/text` comprobado contra *`class/label` a través del mapa de #sello, y *`difficult`, *`truncated`, *`is_crowd` de *`0` o *`1` máscaras de | Caso de atributos booleanas y *keypoints (un *`geometry` pérdida, la caja mantenida), *`image/object/area` y otras características, un *`image/source_id` otro que el *filename  raíz, una #sello-mapa *`display_name` otro que su *`name`, un ejemplo sin *`image/encoded` (un *`image` pérdida, sus cajas *`label` pérdidas). Una característica del tipo incorrecto, un *malformed mapa de #sello (*id *`0`, un repetido *id o nombre), una clase desconocida o *id, un texto y *id aquello discrepa, una coordenada fuera de *`[0, 1]` o un máximo no por encima de su mínimo, una medida declarada el cuadro no tiene, un cuadro ilegible, un incompleto *shard conjunto y un récord fallando su *CRC, truncado o seguido por la basura rechaza la fuente |
| *`classification` | *`labels.csv` (*`image`, *`class`) y *`classes.txt` junto a *`images/`; una etiqueta por remar | Una fila que nombra una clase *`classes.txt` no declara, una segunda fila de una clase encima un cuadro, un *malformed fila, una fila sin cuadro o clase |
| *`classification-dir` | directorios de Clase: *`<split>/<class>/<picture>` con rupturas *`train`, *`val` (o *`valid`, *`validation`) y *`test`, o *`<class>/<picture>` cuándo  hay ningún directorio de ruptura; cada cuadro como una etiqueta de la clase de su directorio, cada directorio de clase una clase, un vacío uno incluido | Un cuadro fuera de cada directorio de clase, una lima en un directorio de clase que no es un cuadro esta importación lee, un cuadro o ruptura-directorio de nivel cuyos inicios de nombre con un punto (*`image`). Un directorio dentro de un directorio de clase, directorios de ruptura junto a otros directorios, dos directorios que nombran una ruptura, la clase nombra aquello no es *NFC-normalizado o *collide ignorando caso, un cuadro archivó debajo dos clases, un enlace a un directorio o fuera de la fuente rechaza la fuente |
| *`kitti` | Un 3D objeto ruptura de detección: *`velodyne/*.bin` escáners, *`label_2/*.txt` y *`calib/*.txt`, en el superiores o en *`training/` y *`testing/` (o el *`train/`, *`val/`, *`test/` el exportador escribe); cajas como *`cuboid_3d` en el *`lidar_flu` marco | *`DontCare` regiones, la2 D imagen de cada caja *`bbox`, truncamiento, oclusión y alfa, la calibración él, un marcador exterior 0 a 1, una #sello sin escáner, ninguna calibración utilizable, un *malformed línea o una dimensión que no es positivo |
| *`mot` | *MOTChallenge (*MOT16/17/20) secuencias: cada directorio que aguanta un *`seqinfo.ini`, sus marcos *`<imDir>/<frame:06d><imExt>` para marcos 1 a *`seqLength`, y *`gt/gt.txt` cajas con *`gt/labels.txt` como la mesa de clase; cada secuencia como una secuencia de imagen y su *ids como pistas | Una fila cuyo *`conf` es *`0` (ignorado), cada caja  *`visibility`, la identidad de una fila cuyo *`id` no es positivo (la caja está mantenida *untracked), enmarca los nombres de secuencia pero no aguanta; *`det/det.txt` no es leído. Un *malformed fila o *`seqinfo.ini` residuos la fuente |
| *`cvat-images` | *CVAT Para imágenes 1.1: cada *`annotations.xml` aguantando *`<image>` elementos, sus cuadros bajo *`images/` junto a él; cajas, *rotated cajas, polígonos, *polylines e imagen-Puntos de | etiquetas del nivel, *ellipses, *cuboids, máscaras, esqueletos, una caja cuyo *`rotation` no es un número finito, definiciones de atributo de una entrada escriben el ámbito tiene no amable para, *`occluded`, un no-cero *`z_order`, un *`group_id`, un *`subset` otro que *`default`, una segunda etiqueta de una clase en un cuadro. Un *malformed el documento rechaza la fuente por lima y tachar |
| *`cvat-video` | *CVAT para vídeo 1.1: cada *`annotations.xml` aguantando *`<track>` elementos, sus marcos *`images/frame_<frame:06d><ext>` junto a él; cada tarea como una secuencia de imagen y sus pistas' *ids como pistas, con cajas, *rotated cajas, polígonos y *polylines por marco y *`<tag frame>` como *untracked Pistas | de etiquetas de formas el ámbito no tiene ninguna geometría para, una caja cuyo *`rotation` no es un número finito, definiciones de atributo de una entrada escriben el ámbito tiene no amable para, *`occluded`, *`z_order`, *`group_id`, el *`keyframe="0"` marca de un *interpolated marco, los marcos *CVAT *interpolates entre almacenó formas o lleva al fin de la tarea, enmarca las cuentas de tarea pero no aguanta. Un *malformed el documento rechaza la fuente por lima y tachar |
| *`nuscenes` | Una raíz de dato: una carpeta de versión (*`v1.0-mini`, *`v1.0-trainval`, ...) De *JSON mesas junto a *`samples/LIDAR_TOP/*.pcd.bin`; el *LIDAR_SUPERIOR *keyframes, boxea tan *`cuboid_3d` en el *`lidar_rfu` marco, cada *keyframe  nombre de escena como su #sello de grupo, cada escena como punto-secuencia de nube en su orden de muestra, y cada cual *`instance_token` como Atributos | de pista, visibilidad, *`num_lidar_pts` y *`num_radar_pts`, la descripción de una escena, registro y mapa, el *ego pose y calibración ellos, una caja que apoya más de 6 grados, un *malformed caja o una dimensión que no es positivo, una anotación cuya muestra tiene no *LIDAR_SUPERIOR *keyframe, las porras, y el dato de cada otro sensor |

Esta mesa dice lo que cada *importer lee. Qué ha sido comprobado, y qué, es el
[verificación *matrix](architecture/backend/formats.md#verification-matrix): por formato y
dirección, las pruebas grabaron para él y si cada cual es un *fixture, un viaje de ronda a través del
exportador, o un lector independiente. *`visionset format matrix` Huellas él para los formatos instalados
aquí.

**COCO atributos.** Los valores de atributo de una #sello están leídos del *`"visionset"` objeto el
exportador escribe en cada anotación, más de la fila  propio *`attributes`, tan *CVAT  COCO exportación
les escribe; cuándo ambos son presentes la fila  propio es un *`attribute` pérdida. Una serie, un booleano o un
número está llevado, cualquier cosa más es un *`attribute` pérdida. COCO tiene #ninguno definiciones de atributo, así que una
clase define cada atributo por el primer valor  ve - *`number`, *`boolean` o *`string`, nunca
requerido y sin opciones o *default. Una COCO exporta importada a un proyecto cuyo *schema
ya declara los atributos por tanto lee atrás con los mismos valores; a un proyecto sin
*schema, un *`select` lee atrás como *`string`.

**COCO máscaras.** Un *`segmentation` el objeto es un *RLE máscara: *`counts` es COCO está comprimida serie  o
el *uncompressed lista de carreras una región de multitud está escrita con, sobre los píxeles en columna-orden importante,
y *`size` es *`[height, width]`, el cual tiene que igual la entrada de imagen  *`height` y *`width`; una máscara de
otra medida, o cuenta aquello no cubre exactamente que muchos píxeles, es un *`label` pérdida. Una entrada de imagen
sin medida *defers el control al cuadro él, antes de que comete. Una lista de una red es un polígono,
tan antes, y así que es una lista cuyas otras redes tienen menos que tres puntos o ninguna área. Una lista de
varias redes es una objeta dibujado en partes, el cual necesita la entrada de imagen  *`width` y *`height` (un
*`label` pérdida sin ellos), y *VisionSet  el polígono tiene una
red, así que cada parte es *rasterized en su propio en centros de píxel (un píxel está encendido cuándo su centro es
interior) y las partes son *unioned a uno enmascara - una parte dentro de otro no es un agujero - informado como
*`geometry` pérdida. *Rasterization Pierde qué es más fino que un píxel, y *`pycocotools` *rasterizes
polígonos por su regla propia, así que la máscara puede diferir de *`annToMask` a lo largo de los bordes; *RLE las máscaras están leídas
exactamente. *VisionSet Tiene ninguna bandera de multitud: una fila con *`iscrowd` *`1` mantiene su forma - una multitud *RLE acaece
una máscara normal, un polígono de multitud un polígono normal - y la bandera es un *`attribute` pérdida. Agujeros,
*disconnected regiones y un todo-la máscara de fondo es píxeles  como cualquier otro y leído como  son.

**Directorios de clase** (*`classification-dir`). El diseñode#sello sola la mayoría de utillaje
de clasificación lee, independiente del *multi-etiquetar *`classification` *CSV. Cuándo la copa de la fuente aguanta
cualquiera de *`train`, *`val`, *`valid`, *`validation` o *`test`, aquellos son los directorios de ruptura  y cada
directorio directamente debajo uno es una clase ; *`valid` y *`validation` está leído como *`val`, y dos
directorios que nombran una ruptura rechaza la fuente. Sin ellos, los directoriosdenivel superior son las
clases  y la fuente es una  *undivided conjunto. La ruptura no es importada, como ningún *importer importaciones
un: la receta de ruptura de una emisión asigna pliegues, y una exportación sin una escribe cada cuadro bajo
*`train`. Directorios de ruptura junto a otros directorios rechazan la fuente, desde cualquier lectura sería
 una suposición .

Cada cuadro lleva una etiqueta, la clase de su directorio. Cada directorio de clase es una clase , ordenado por
nombrar cifradamente-orden de punto, incluyendo un vacío un. Los nombres están mantenidos *verbatim; uno aquello no es
*NFC-normalizado o no válido *UTF-8, aguanta un carácter de control o circundante *whitespace, o *equals
otro caso de ignorar rechaza la fuente, nombrando los directorios. Un directorio dentro de un directorio
de clase rechaza la fuente más que *flattening lo. Los mismos bytes debajo dos clases diferentes
rechazan la fuente, nombrando ambas rutas: una clase-directorio *dataset da un cuadro una clase, y
leyéndolo como dos etiquetas inventarían un *multi-hecho de #sello el diseño puede no estatal. Los mismos bytes dos veces
debajo una clase queda a la importación  normal manejando de repitió cuadros.

Entradas cuyos inicios de nombre con un punto (*`.DS_Store`, *`.ipynb_checkpoints`) es *skipped como *filesystem
*metadata; un *skipped cuadro, y un *skipped directorio directamente bajo una ruptura, donde una clase sentaría
, es *`image` pérdidas. Un cuadro directamente bajo el superior o un directorio de ruptura, y cualquier lima en un directorio de clase
que no es un cuadro con uno de los sufijos la importación lee (un *`.gif`, un *`.txt`), es *`image`
pérdidas, así que la importación pide antes dejándoles fuera; otras limas directorios de clase exterior, como
un *README, está ignorado. Un enlace a un directorio, y un enlace que resuelve fuera de la fuente, lo rechaza.

**COCO *panoptic** (*`coco-panoptic`). Independiente de *`coco`: la fuente aguanta
*`panoptic_<split>.json` limas bajo *`annotations/` o en su copa, y nada más está leído como uno.
Cada cual lista *`images`, *`categories` y, por cuadro, una anotación que nombra su *PNG en *`file_name`
y sus segmentos en *`segments_info`. El *PNGs es en el directorio nombrado después del *JSON lima,
junto a él (*`annotations/panoptic_val2017/`) o en la copa de la fuente, y los cuadros bajo
*`images/<split>/`, *`images/`, *`<split>/` o la copa, el primero aquello existe, así que COCO  propio
*`annotations/panoptic_val2017.json` junto a *`val2017/` lee tan  está descargado. Un *PNG es *RGB, el segmento de cada
píxel *id *`R + 256 × G + 65536 × B`, y *`0` es *void; nunca es leído como clase-máscara
de índice.

Cada segmento acaece uno  *`mask` #sello de su categoría, exactamente los píxeles que aguantan su *id, así que un
segmento envuelto alrededor de otro mantiene su agujero y dos segmentos nunca comparten un píxel. Cada categoría
declarada está importada como clase de máscara, utilizado o no. *VisionSet Tiene ningún material/de cosa o bandera de multitud y
mantiene ningún segmento o imagen *ids: una categoría con *`isthing` *`0` es una clase normal, un *`attribute`
pérdida una vez por categoría, como es un *`supercategory` otro que su nombre propio, un *`color` y cualquiera otro
campo de categoría; un segmento con *`iscrowd` *`1` está mantenido como una máscara normal, un *`attribute` pérdida, como
es cualquier campo de segmento allende *`id`, *`category_id`, *`area`, *`bbox` y *`iscrowd`. *`bbox` Y *`area`
está leído de los píxeles, no de la lima. *Void Los píxeles son un *`label` pérdida una vez por cuadro:
 marcan una área dejó *unlabelled o ambiguo, el cual #ninguno controles de geometría, y  leyeron atrás tan
*unlabelled. Un segmento cuyo *`category_id` no es declarado es un *`label` la pérdida y sus píxeles se quedan
*unlabelled; un *PNG de otra medida que su entrada de imagen es un *`label` la pérdida y el cuadro está
importado *unlabelled, como es un cuadro sin anotación.

El *JSON y el *PNG el mosto acuerda, y la importación está rechazada, por lima y *id, cuándo ellos  no: un
*id *`segments_info` listas que el *PNG no aguanta, un *id el *PNG controles que *`segments_info` no
lista, un segmento *id dado dos veces en un cuadro o *`0`, un *PNG aquello falta, ilegible o no
*RGB, una imagen o categoría *id dado dos veces, una anotación que nombra una imagen la lima no lista,
y un cuadro anotó dos veces. *`file_name` Las rutas no pueden dejar la fuente.

Ningún externo *panoptic el lector está corrido en las pruebas; *fixtures construido en las pruebas y el viaje de ronda
a través del exportador es qué ha sido comprobado.

***LabelMe *JSON** (*`labelme`). Los documentos *LabelMe 3.*x A 7.*x Escribe está leído: el superior-nivelar
*`version`, *`flags`, *`shapes`, *`imagePath`, *`imageData`, *`imageHeight` y *`imageWidth`, y cada
forma  *`label`, *`points`, *`shape_type`, *`flags`, *`group_id`, *`description` y *`mask`. Un *JSON lima
que no es un objeto que aguanta *`shapes`, como un informe de exportación, no es leído; una fuente que aguanta ningún
documento está rechazado. *`version` No es comprobado. Un *`rectangle` es dos esquinas opuestas en cualquier
orden y acaece la caja entre ellos; un *`polygon` es tres o más vértices, mantenidos en orden sin
 cerrar repite añadido o sacó; una forma sin *`shape_type` es un polígono, tan *LabelMe 3.*x
Lo trata. Ninguna coordenada está redondeada, *clamped o normalizó. Nada más está convertido: un
*`linestrip` no es leído como *polyline, ni un *`circle`, *`point` o *`oriented_rectangle` como cualquier cosa,
cada cual un *`label` pérdida.

Sólo uno atribuye el mapeo está hecho, porque sólo  es inequívoco: cada entrada de una forma
*`flags` es un atributo booleano de aquel nombre, y un no-vacío *`description` es el atributo de serie
*`description`; una clase define cada cual por la primera #sello que lo lleva. Una bandera cuyo valor no es un
booleano, o cuál está nombrado *`description`, es un *`attribute` pérdida. *`group_id` Une las formas a una
objetan, el cual una #sello no puede decir, así que un no-*null uno es un *`attribute` la pérdida y la forma está mantenida;
así que es cuadro-nivelar *`flags` el conjunto cierto y cualquiera otro no-*null tono, como *LabelMe 3.*x  colores.

*`imagePath` Es *untrusted. Un *`\` está leído como *`/`, así que una lima escrita en las ventanas resuelve; la ruta está
unida al directorio del documento y normalizado, y una ruta absoluta, una letra de paseo o uno aquello
deja la fuente rechaza la importación. Un *`..` que estancias dentro de la fuente, tan *LabelMe escribe para un
documento salvado aparte de su cuadro, está seguido. Una ruta que nombra un enlace que resuelve fuera de la
fuente está rechazada. Un cuadro la fuente no aguanta es un *`image` pérdida de la importación, y un
cuadro #ninguno nombres de documento está importado *unlabelled. Un documento encima 128 *MiB está rechazado *unread.

*`imageData`, cuándo presente, está descodificado antes de que cualquier cosa lo confía en: encima 64 *MiB de *base64 texto  está
rechazado *undecoded, y *otherwise lo tiene que ser estricto *base64 (ningún *whitespace, ningún *`data:` prefijo) de una
Almohada de cuadro puede leer y verificar, de exactamente *`imageWidth` por *`imageHeight` cuándo aquellos están dados;
cualquier cosa más rechaza la importación. Sus píxeles no son importados: *VisionSet *ingests la lima enlazada,
el cual *LabelMe escribe junto al documento. Un cuadro aguantó sólo tan *`imageData` es un *`image` pérdida,
sus #sello con él; extracto él junto al documento bajo su *`imagePath` para  importarlo.

Verificado contra *LabelMe 7.9.1  escritor y lector propios: una lima  escribe, con *embedded
*`imageData`, un *`group_id` y un *`linestrip`, importaciones con exactamente las pérdidas encima. Limas de
más tempranos *LabelMe las versiones están leídas de su forma documentada y no fue abierto en aquellas
versiones.

**Crea ML detección de objeto** (*`createml`). Apple Crea ML  objeto-anotación de detección *JSON está
leído, y no otro Crear ML tarea: un *JSON variedad de entradas *`{"image": <file name>, "annotations":
[{"label": <class>, "coordinates": {"x", "y", "width", "height"}}]}`, donde *`x` y *`y` es el centro de la
caja y cada número es en píxeles, *`y` creciendo abajo. Cada *`.json` bajo la fuente
que es una variedad que aguanta un objeto con un *`image` el tono es tal lima , así que un Crear ML carpeta o una
exportación de *`train/`, *`val/` y *`test/` las carpetas lee igualmente; otro *JSON, como un informe de exportación,
no es leído, y una fuente que aguanta no tal lima está rechazada. Cada caja acaece una caja  de su clase
cuyo superior-la esquina izquierda es el centro  menos medio el alcance, redondeado a diez sitios decimales para derramar
ruido de flotador; ninguna coordenada es *clamped, así que una caja que cruza el borde de su cuadro está mantenido tan escrito
y sólo uno sin el píxel dentro de su cuadro es un *`label` pérdida. Crea ML tiene ningún atributo, así que
ninguno está definido.

La lima graba ninguna medida de cuadro, así que cada cuadro  nombra está medido, como el espectador lo asoma.
Aquello hace el cuadro requirió: un *`image` la fuente no aguanta, o uno aquello no es un
cuadro legible, rechaza la importación más que acaecer un *`image` pérdida, porque sus cajas no
podrían ser comprobadas en contra cualquier cosa. *`image` Es *untrusted y resuelto como *LabelMe  *`imagePath` es -
contra el directorio de la lima, *`\` leído como *`/`, rechazado cuándo absoluto, llevando una letra de paseo,
dejando la fuente o nombrando un enlace que resuelve exterior lo. Un cuadro nombró dos veces está rechazado,
y un cuadro #ninguno nombres de lima está importado *unlabelled.

Una coordenada que falta, no un número, *`true` o *`false`, o no finito, un *`width` o
*`height` aquello es cero o negativo, y una entrada, lista de anotación o *`coordinates` aquello no es la
forma encima rechaza la fuente por lima. Una anotación sin *`label` es un *`label` pérdida; cualquiera otro
no-*null tono de una entrada o una anotación es un *`attribute` pérdida, y cualquiera otro tono de
*`coordinates` (una rotación, decir) un *`geometry` pérdida que mantiene la caja. Una lima encima 256 *MiB está
rechazado *unread. Comprobado contra el documentado *schema; las limas Crean ML él escribió no fue
disponible de probar en contra.

**Cajas de Imágenes abiertas** (*`open-images`). Las anotaciones de caja de Imágenes Abiertas *V4 a *V7 está leído, y
nada más del *dataset: imagen-#sello de nivel, máscaras de segmentación, relaciones visuales, *localized
narrativas e imagen *metadata es limas separadas este *importer no abre, así que ninguna máscara o
la relación es nunca alegó. Los controles de fuente en su copa una descripciones de clase lima -
*`class-descriptions-boxable.csv` o *`class-descriptions.csv`, opcionalmente prefijado *`oidv6-` o
*`oidv7-` como Google les nombra, *`LabelName,DisplayName` filas con o sin aquel encabezamiento - y uno
*`<split>-annotations-bbox.csv` por ruptura (*`train`, *`validation`, *`test`, o cualquiera otro nombre, el
*`oidv<N>-` el prefijo otra vez dejado), cuyos cuadros son *`<split>/**/<ImageID>.<ext>`. Dos limas de clase,
o dos limas de caja para uno partido, residuos la importación como ambiguo.

El encabezamiento de la lima de caja nombra sus columnas, en cualquier orden: *`ImageID`, *`LabelName`, *`XMin`, *`XMax`,
*`YMin` y *`YMax` está requerido, y *`Source`, *`Confidence`, *`IsOccluded`, *`IsTruncated`,
*`IsGroupOf`, *`IsDepiction`, *`IsInside` y el *V5+ columnasdeclic extremo *`XClick1X` a *`YClick4Y`
está entendido. Cada otra columna es un *`attribute` pérdida donde una fila lo llena. Las coordenadas son
fracciones  del ancho y la cota del cuadro, el cual #ninguno récords de lima, así que cada cuadro un *`ImageID`
los nombres está medido como el espectador lo asoma; cada esquina es la fracción  cronometra que medida, redondeado a
diez sitios decimales de un píxel, así que una caja escrita por el exportador lee atrás exactamente. Ninguna coordenada
es *clamped, y una caja sin el píxel dentro de su cuadro es un *`label` pérdida.

La clase es la fila   *`DisplayName`, así que unas Imágenes Abiertas MID como *`/m/0k4j` no es mantenido: un
*`LabelName` otro que su *`DisplayName` es un *`attribute` pérdida, una entrada por clase. Clase *ids
es series opacas, así que la lima de descripciones les puede listar en cualquier orden con cualesquier vacíos, y sólo
las clases unos usos de caja mantenidos están importados. Un *`LabelName` la lima no describe, uno describió
dos veces, y dos utilizó *`LabelName` compartiendo un *`DisplayName` residuos la importación más que fusionar dos
clases; un compartió *`DisplayName` #ninguno usos de caja no es consultados.

*`Confidence` De *`1`, o espacio, es Imágenes Abiertas' verdad de tierra y pone ninguno; cualquiera otro valor en
*`[0, 1]` es la confianza de la #sello. El cinco *`Is*` las banderas acaecen atributos booleanos de los mismos nombres
para *`1` y *`0`; *`-1` (desconocido) o el espacio pone nada. Cualquiera otro valor de bandera, una confianza fuera de
*`[0, 1]`, una coordenada que no es un número finito, un máximo no por encima de su mínimo, una fila con
más o menos campos que el encabezamiento y un *malformed el encabezamiento rechaza la fuente por lima y línea. Un
no-espacio *`Source` es un *`attribute` pérdida y extremo-el clic señala un *`geometry` pérdida que mantiene
la caja.

Un *`ImageID` es un *bare raíz de lima - letras, dígitos, *`_` y *`-` - tan no puede nombrar una ruta fuera del
 directorio de su ruptura, y un *`ImageID` en dos rupturas' limas, o emparejando dos cuadros (*`a.jpg`
y *`a.png`), está rechazado. Un *`ImageID` sin el cuadro es un *`image` pérdida y sus cajas *`label`
pérdidas, porque el publicó las limas listan cada imagen mientras una descarga a menudo aguanta un subconjunto; un
cuadro que es allí pero residuos ilegibles la importación. Un cuadro #ninguno nombres de fila está importado
*unlabelled. Una lima de caja está leída una fila  a la vez pero cada caja  aguanta está mantenido hasta los regresos
de importación, así que una lima de caja encima 4 *GiB, o una lima de clase encima 128 *MiB, está rechazado una vez que muchos bytes
han sido leídos. Comprobado contra el documentó columnas; Google de limas publicó no fue leído en una
prueba.

***TensorFlow Detección de objeto *TFRecords** (*`tfrecord`). Qué está leído es el *TensorFlow Detección
de Objeto *API  *`tf.train.Example` *dataset *schema, no "un *TFRecord": un *TFRecord la lima es sólo un
envase de #periodo-prefijado, *CRC32C-comprobó récords, y el interior de características dice lo que un medio
récord. Ningún *TensorFlow o *protobuf está necesitado; el enmarcando y el *protobuf formato de cable está leído a mano
. Los controles de fuente en su copa un mapa de #sello - *`label_map.pbtxt`, o uno otro *`*.pbtxt` - y
uno lima récord por partido: *`<split>.tfrecord` o *`<split>.record`, o un completo *shard conjunto
*`<split>.tfrecord-00000-of-0000N`. Una lima que inicios con el *gzip magia, y no con un encabezamiento récord
válido, está leído como *GZIP-comprimió cualquier cosa su nombre, tan *`<split>.tfrecord.gz` está leído también;  está
descomprimido una vez, a una lima provisional fuera de la fuente. Una ruptura aguantó ambos entero y en *shards, un
*shard el conjunto que pierde un *shard, dos limas para uno partido, dos mapas de #sello, o ninguno, residuos la importación.

El mapa de #sello es *protobuf texto: *`item { id: N name: "x" }` bloques, con *`display_name`, comentarios,
tampoco citar y *nested bloques como *`keypoints { ... }` entendidos, otros campos *skipped. Una clase
está nombrada por su *`name`, o por su *`display_name` cuándo  tiene no *`name`; un *`display_name` otro que
el *`name` es un *`attribute` pérdida. *Id *`0` Es el de fondo el *API reservas y residuos, tan hacer un
negativo *id, un *id o un nombre dado dos veces, y un elemento sin *id o ningún nombre. Cada #sello-clase de mapa
está importada, utilizado o no.

Cada récord es un cuadro , sus bytes en *`image/encoded`. La importación les lee fuera del récord:
una imagen está nombrada *`<record file>/<index>-<image/filename>`, una ruta ninguna lima puede tener, y el
*importer sirve el cuadro para él a través del opcional *`OpensPictures` puerto, así que nada está
desempaquetado a la fuente. *`image/height` Y *`image/width`, cuándo presente, tiene que ser la medida del cuadro
descodificado. Un ejemplo sin *`image/encoded`, o un vacío un, es un *`image` pérdida y sus cajas
*`label` pérdidas, como unas Imágenes Abiertas *`ImageID` sin un cuadro es; un ejemplo sin cajas es un
cuadro sin #sello.

Las características soportadas, y sus tipos: *`image/encoded`, *`image/filename`, *`image/source_id`,
*`image/format` y *`image/key/sha256` (bytes); *`image/height` y *`image/width` (*int64);
*`image/object/bbox/xmin`, *`xmax`, *`ymin` y *`ymax` (flotador); *`image/object/class/text` (bytes);
*`image/object/class/label`, *`image/object/difficult`, *`image/object/truncated` y
*`image/object/is_crowd` (*int64). Cualquiera de ellos aguantando otro tipo rechaza la fuente. Las cuatro
listas de coordenada tienen uno valora por cajas y la clase y listas de bandera tampoco uno por cajas o ninguno;
cada coordenada es una fracción  en *`[0, 1]` con el mínimo bajo el máximo, o la fuente está
rechazada. La clase de una caja es su *`class/text`, el cual el nombre de mosto de mapa de #sello; un *`class/label` junto a él
tiene que ser aquel nombre   *id, y sólo nombra la clase por *id. *`difficult`, *`truncated` y *`is_crowd` de
*`0` o *`1` atributos booleanos acaecidos de aquellos nombres. Máscaras de caso (*`image/object/mask`) y
*keypoints (*`image/object/keypoint/*`) no es leído en esta versión, un *`geometry` pérdida que mantiene la
caja; *`image/object/area` y cualquiera otra característica es *`attribute` pérdidas, como es un *`image/source_id`
otro que el *filename  raíz. *`image/format` Y *`image/key/sha256` describir los bytes y no es
informado.

Las coordenadas son *float32. Una esquina es la fracción  cronometra la medida del cuadro redondeó a tres
sitios decimales de un píxel, así que una caja cuyas esquinas llevan como máximo tres decimales - cada cajadepíxel
entero entre ellos - lee atrás exactamente en un cuadro hasta 16,384 píxeles un lado; cualquiera otra esquina es
dentro de medio un milésimo de un píxel más la medida encima 2^25 - bajo un milésimo de un píxel hasta
16,384 píxeles. Comprobado contra
la característica documentada *schema con una prueba-local *parser; ninguna lima *TensorFlow escribió estuvo leído en una prueba.

**Máscaras de segmentación semántica** (*`segmentation-png`). Nada sobre una máscara está adivinado: la fuente
aguanta *`segmentation.json` en su copa, y una importación sin una está rechazada con un ejemplo de qué
para escribir. El exportador escribe uno:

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

*`encoding` Es *`index` - el nivel gris de cada píxel es su *id, en un 8-bit (*`L`) o 16-bit (*`I;16`)
*greyscale *PNG - o *`palette`, el cual añade *`"palette": {"<id>": [r, g, b]}` y lee un *indexed (*`P`)
*PNG a través de su paleta propia, o un *`RGB` un, color por color. Una máscara cuyo *PNG modo su codificando
 no leído está rechazado por nombre, así que un *indexed *PNG nunca es leído como niveles grises ni el revés.
*`classes` Mapas *ids a nombres y poder *skip *ids; *`background` *ids acaecido ninguna #sello a no ser que  están listados
como clase en cambio; *`ignore` *ids acaecido ninguna #sello tampoco, y una máscara que les aguanta es un *`label` pérdida,
tan *KITTI  *`DontCare` es. *Ids Está escrito en decimal sencillo (*`"7"`, nunca *`"07"`), un *id parece en
como máximo uno del tres, y un píxel que aguanta un *id o un color ninguno de ellos declara rechaza la
fuente, tan hacer dos máscara archiva aquello es la máscara  de un cuadro. Cada presente de clase en la máscara de un cuadro acaece uno
*`mask` #sello de aquella clase; cada clase declarada está importada, utilizado o no. Los cuadros son bajo
*`<images>/<split>/` y máscaras bajo *`<masks>/<split>/` para cada ruptura listó, o directamente bajo los
dos directorios cuándo *`splits` es vacío, y tampoco el directorio puede ser dentro del otro; el partido
él no es importado. Una máscara está dibujada sobre el cuadro como  está asomado, después de cualquier *EXIF turno
de barrio, el cual es el marco  *ingest tiendas. La máscara de un cuadro tiene su ruta relativa con el sufijo
reemplazado por *`<mask_suffix>.png` (*`mask_suffix` es opcional y vacío
por *default), tan *VOC lee con *`"images": "JPEGImages", "masks": "SegmentationClass", "splits": []`
y un *`palette` listando *VOC  colores - *VOC  las máscaras son *indexed *PNGs, y su *void el borde es el
*`ignore` *id *`255`. Un cuadro sin la máscara no es importada, un *`image` pérdida; una máscara sin cuadro,
o de otra medida que su cuadro, es un *`label` pérdida, y el cuadro del segundo está importado
*unlabelled. Color-codificó máscaras sin una paleta explícita no es leída, y COCO *panoptic
mapas de segmento están leídos por *`coco-panoptic`, nunca tan clase-máscaras de índice.

**Mapas de profundidad** (*`depth-tiff`, *`kitti-depth`). Un mapa de profundidad es *z-profundidad en metros a lo largo del eje de delantero del
 cámara ([el *decision](architecture/decisions/a-depth-map-is-a-per-asset-raster-not-an-annotation.md)),
y nada aproximadamente uno está adivinado: la fuente aguanta *`depth.json` en su superior declarando la unidad, el
axial y el codificando, y una importación sin una está rechazada con un ejemplo. Los exportadores escriben
uno:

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

*`encoding` Es *`float32` para *`depth-tiff`, cuyas muestras son metros  con *NaN para ninguna medida y
tomar ningún *`scale`, o *`uint16` para *`kitti-depth`, cuya cuenta es *`count * scale` metros con el
*`invalid` la cuenta que significa ninguna medida. El mapa de profundidad de un cuadro tiene su ruta relativa bajo
*`<depth>/<split>/` con el codificando  sufijo (*`.tiff` o *`.tif`, *`.png`); un cuadro con ninguno está
importado sin uno. *`sources` Opcionalmente nombra el sensor o modelo de un mapa, por su ruta, y
*`origins` su origen, *`measured`, *`imported` o *`estimated`, como una exportación les escribe; un mapa con
ninguno declaró está importado como *`imported`, así que el mapa de un modelo exportado y leído atrás se queda *`estimated`. Un
*`axis` de *`ray` está rechazado: convirtiendo la distancia a lo largo del rayo necesita la calibración del cámara, y una
ventaja la importación crea tiene ninguno, así que convierte primero, o importar los cuadros, calibrarles y
adosar cada mapa con *`convention` *`ray`.

El plan lee cada mapa de profundidad, rechaza uno aquello no es un flotadordecanal solo o imagen de entero,
aguanta un cero o distancia negativa, o no es la medida de su cuadro, e informa *`depth_maps` y cada
lectura de conversión tomó en *`depth_conversions` (las cuentas leídas como metros). El cometer adosa cada mapa
a la ventaja de su cuadro, reemplazando muy  llevó, como adosando un , e informa
*`depth_maps_attached`, incluso cuándo la carrera no escribe ningún lote. Dos listados de un cuadro con mapas
diferentes rechaza la fuente. Las #sello están escritas en el proyecto  *schema como cualquier importación es es, así que un
proyecto sin *schema necesita uno primero: una fuente sin la clase no puede formar uno.

***YOLO Familia** (*`ultralytics`, *`yolov5-yaml`, *`darknet`). Un cuadro es cualquier lima  bajo un *`images/`
directorio; su #sello es en la misma ruta con el último *`images` segmento *swapped para *`labels` y
el sufijo *`.txt`, el cual cubre ambos *`images/<fold>` y *`<fold>/images`. Normalizó las coordenadas
son *scaled por el cuadro  *EXIF-medida orientada, leído de su encabezamiento, y redondeado a seis decimales
en píxeles. Las clases provienen *`data.yaml` (*`names` como mapeo o una lista; *`nc` tiene que acordar) o el
solo *YAML en la copa, y para *darknet de *`obj.names`, encontrado por nombre de lima en la copa, con
*`classes =` en *`obj.data` acordando. Una clase #ninguno usos de #sello está declarado como clase de cajas. Sólo el
*YAML subconjunto unos usos de descriptor está leído (superiores-nivelar *`key: value`, un flujo o lista de bloque o mapeo de
*scalars); cualquier cosa más en *`names` está rechazado, como es un nombre dado a dos índices, un sencillos
*`yes`, *`no`, *`null` o *`~` que *YAML  no leídos como nombre, un tono con un cero principal, y un
deletreado-fuera de *`nan` o *`inf`. Un cuadro sin lima de #sello está importado *unlabelled. Un enlace
simbólico a un directorio, o una lima que resuelve fuera de la fuente, está rechazado. Los exportadores escriben
seis-decimales normalizó coordenadas, así que un viaje de ronda es exacto a un millonésimo de la medida de cuadro; una
caja en un *ultralytics exportación de segmento está escrita como cuatro esquinas y lee atrás como polígonodecuatro
puntos; los exportadores *clamp cajas a la imagen y etiquetas de gota junto a cajas. La ruptura no es
importada: *darknet  *`train.txt` y *`valid.txt` está ignorado, y no *importer lee un pliegue.
Sin *`data.yaml` y no *`images/` directorio, un *`ultralytics` fuente con *`train`, *`val` o
*`test` los directorios es un árbol de clase : cada directorio de clase es una clase de etiqueta , en orden ordenado más que
 el original *schema orden, y un cuadro copiado bajo varios directorios de clase (los mismos
bytes) es una imagen con cada etiqueta; los mismos bytes dos veces debajo un directorio de clase es una etiqueta
repetida , un *`label` pérdida, y un cuadro directamente bajo un pliegue, fuera de cada directorio de clase, es un
*`image` pérdida.

***Ultralytics Pose.** Un *`data.yaml` con *`kpt_shape: [N, D]` (*`D` *`2` o *`3`) hace el
*`ultralytics` fuente una pose *dataset. Cada fila tiene que ser *`class cx cy w h` y entonces *`N` puntos de
*`x y` o *`x y v`; cada cual acaece uno  *keypoints #sello, sus puntos en orden de fila, *`v` (*`0`, *`1`, *`2`, un
entero o su ortografía de flotador) su visibilidad, y *`D = 2` una #sello sin visibilidad. Un punto con
*`v` *`0` mantiene su #hueco, su #puesto escrita *scaled como cualquier otro. La caja de la fila no es mantenido, un
*`geometry` pérdida por fila, porque el ámbito mantiene *keypoints sin una caja. El formato No nombra ningún
punto, así que cada clase es un *keypoints clase cuyo *spec es *`kp1` a *`kpN` sin esqueleto, y un
*`flip_idx` es uno *`attribute` pérdida. **Pérdidas *versus negativas:** una fila sola que no es
*`5 + N * D` valores, aguanta un no-número, da un *`v` otro que *`0`, *`1` o *`2`, nombra una clase
desconocida o mentiras completamente fuera de su cuadro es un *`label` la pérdida y el resto están leídos; una lima de
#sello vacía es un cuadro  sin #sello. Un *`kpt_shape` aquello no es dos números enteros con *`D` *`2` o *`3`,
uno nombrando ningún *keypoint, o uno aquello **más de medio** de todas filas de #sello no son la #periodo de
residuos la fuente, porque el descriptor entonces describe algunos otro *dataset. *`yolov5-yaml` No
lee filas de pose:  mantiene la caja de cada fila e informa el *keypoints perdió.

**COCO *keypoints.** Una categoría con un no-vacío *`keypoints` la lista es un *keypoints clase: los nombres,
en orden, y el *`skeleton`  1-basó pares, como 0-basó bordes, acaecidos su *spec, y la clase
acepta *keypoints cualquier cosa su control de filas. Una fila de él llevando un *`keypoints` la variedad acaece una
*keypoints #sello de su *`(x, y, v)` *triplets, *`num_keypoints` ignoró; su caja y cualquier segmentación
son un *`geometry` pérdida, su *`iscrowd` un *`attribute` pérdida como en cualquier fila. Una fila de él sin un
*`keypoints` el tono mantiene su forma, el cual es cómo una clase dibujado ambas exportaciones de maneras y lee atrás. Una
fila sin *labeled el punto es todavía uno *keypoints #sello, todos sus puntos *unlabeled. **Pérdidas *versus
negativas:** una variedad que no es uno *triplet de números por nombre, un *`v` otro que *`0`, *`1` o *`2`,
o una #sello completamente fuera de su imagen pierde que fila (*`label`); un *`keypoints` lista que no es nombres,
un espacio o nombre repetido (ignorando caso), un esqueleto que no es 1-basó pares de dos diferentes
nombró puntos, o un par dado dos veces, rechaza la fuente, tan hace una categoría dada dos *specs por
dos limas. *`person_keypoints_*.json` Está leído, sus imágenes encontradas como una lima de casos es es, cuándo la
fuente tiene no *`instances_*.json`; junto a uno  repite los mismos objetos y está informado *unread.

***Rotated Cajas** (*`yolo-obb`, *`dota`). Normal *YOLO detección, *OBB y *DOTA es tres formatos:
un *`ultralytics` la fila de cuatro valores es un axial-caja alineada, mientras *`yolo-obb` lee ocho valores como
las cuatro esquinas de un *rotated caja. El *`ultralytics` *importer lee un *OBB fila como polígonodecuatro
puntos, porque nada en la fila dice  es un rectángulo , así que un *OBB *dataset está importado con
*`yolo-obb`. Las esquinas de cada fila pasan por *`obb_from_corners`: cualquier esquina de inicio, en cualquier
dirección, es la misma caja canónica, y cuatro esquinas que es un rectángulo dentro de
*`OBB_CORNER_TOLERANCE` (*`1e-6` del lado más largo) importación sin pérdida.

Las esquinas reales son raramente un rectángulo exacto. Una lima escribe sus coordenadas a un número fijo de
decimales, y *DOTA  las cajas están dibujadas a mano en píxeles enteros del cuadro de fuente: en las 133 filas
de *Ultralytics' *DOTA8, las dos diagonales' *midpoints sienta 0.7 píxeles aparte en el *median y 4.5 en
el 99.º *percentile, y acorrala perdido hasta aproximadamente cinco grados de cuadrados. Esquinas que no es un
rectángulo exacto está cabido al más cercano un - centrado en su malo, su eje de los lados
*weighted por su #periodo, cada lado el malo del dos opuesto unos - y que el rectángulo está mantenido
cuándo cada mentiras de esquina dentro de **un sexto de su lado más corto** de su esquina cabida. La medida No
tiene ninguna unidad, así que  juzga un barcode10 píxeles y una tierrade300 píxeles campo de pista igualmente. Encima *DOTA8 las
mentiras de esquina más lejanas 0.035 del lado más corto del apto en el *median y 0.131 en peor; unas
mentiras de trapezoide claras en 0.30, un paralelograma sesgó 30 grados en 0.20 a 0.32 según sus
proporciones, una cometa en 0.35 o más y un dardo en 0.85, y un lazo-el lazo tiene no apto en absoluto. Una caja demasiado
pequeño para su forma para decir de su redondeando es también mantenido cuándo cada mentiras de esquina dentro **dos
unidades de último dígito significativo de la fila** del apto en cada eje. La precisión está leída por
fila, del más decimales muy de sus ocho olas de coordenadas. *`dota` Ignora ceros finales,
porque *DOTA tampones píxeles enteros como *`76.0` sin medir un décimo, tan *`34` y *`34.0` deja 2
píxeles y *`34.25` deja 0.02; *`yolo-obb` toma su normalizado coordina tan deletreado.

La pensióndedos unidades está medida en *DOTA *v1.5 tren y *val, 280,196 filas en 1,869 limas de #sello,
todo en píxeles enteros. Una mano-mentiras de esquina dibujada aproximadamente 1.5 píxeles del aptos en el *median cualquier cosa
la medida de la caja, tan relativo al lado más corto el error crece como la caja encoge: las mentiras
de esquina más lejanas 0.10 de él en el *median abajo 8 píxeles, 0.066 de 8 a 12, 0.046 de 12 a 20,
0.037 de 20 a 40 y 0.019 de 40 (99.º *percentiles 0.29, 0.19, 0.16, 0.16 y 0.11). Leyendo
*`76.0` como décimo rechazado 5.90% de filas, mayoritariamente vehículos pequeños debajo 8 píxeles; leyéndolo globalmente
 el píxel con una unidad rechazó 2.53%; dos residuos de unidades 0.44%, 1,230 filas cuyas mentiras de
esquina más lejanas 2.8 píxeles o más del aptos en el *median, 67 de ellos 0.4 del lado más corto o más.
El coste es que sobre 6 píxeles un trapezoide en 0.30 - 1.8 píxeles fuera - está mantenido, desde entonces en aquella
medida no puede ser dicho del error de una mano. Sólo *v1.5 estuvo medido; sus clases y los objetos pequeños
son un *superset de *v1.0 es.

Un mantenido en forma es un *`geometry` pérdida, *`its four corners are only near a rectangle; the nearest rectangle is
kept`, contó una vez por fila. Más lejano que aquello - un trapezoide, un paralelograma fuertemente sesgado, una
cometa, un lazo-lazo - la fila es un *`label` pérdida, nunca mantenido como polígono.
*`yolo-obb` Las esquinas son *scaled por el cuadro  *EXIF-medida orientada y no redondeado; una clase
#ninguno usos de fila está declarado como un *`obb` clase, y las reglas de descriptor son el *YOLO la familia es.
*`dota` *skips *`imagesource:` Y *`gsd:` líneas de encabezamiento; sus clases son las categorías  de las cajas
 mantiene, por orden de primer aspecto, así que una clase nadie utilizado y el *schema  el orden no es
recuperado. Una categoría está tomada como deletreó: el exportador escribe *whitespace en un nombre de clase como
guión, porque una fila no puede citar un nombre, así que una clase *`baseball diamond` exportado a *DOTA importaciones
atrás tan *`baseball-diamond`. Una fila  *`difficult` la bandera está llevada como el booleano *`difficult`
atributo el exportador escribe él de, *`1` como cierto y *`0` como falso, y una clase con un *flagged la caja
define que atributo; una fila sin bandera lleva ningún valor, y cualquiera otra bandera es un *`attribute`
la pérdida con la caja mantuvo. Un cuadro
sin lima de #sello está importado *unlabelled, una lima de #sello vacía es un cuadro  con nada en él,
y la ruptura no es importada. Unas importaciones de exportación atrás exactas, sin pérdida: cada esquina dentro de
*`1e-6` del lado más largo de la caja (ve [*releases](releases.md#the-rotated-box-formats)).

***VOC.** Una caja es *`xmin`, *`ymin`, *`xmax`, *`ymax`, 1-basado y *inclusive, tan *`x = xmin - 1` y
*`width = xmax - xmin + 1`. Las cajas únicas están leídas. Las clases son los nombres  objeta uso, por orden de
primer aspecto: un *unused clase y el *schema  el orden no es recuperado, y una caja el
exportador redondeó *outward a estancias de enteros redondearon. Un cuadro bajo *`JPEGImages/` que #ninguno nombres
de documento está importado *unlabelled. Un *`DOCTYPE` o *`ENTITY` *declaration residuos la lima, en cualquier
codificando  está escrito.

**Clasificación.** *`labels.csv` Necesidades un *`image` y un *`class` columna; un *`fold` la columna está
ignorada y cada fila es una etiqueta . Un cuadro lleva una etiqueta de una clase, así que una segunda fila de la misma
 clase en el mismo cuadro es un *`label` pérdida. *`classes.txt` Declara las clases en
orden, incluyendo *unused unos. Un cuadro bajo *`images/` sin la fila está importada *untagged.

***OpenLane 2D.** Un camino  *`category` acaece su clase, bajo *OpenLane  nombres propios (*`white-dash`,
*`yellow-solid`, ..., *`left-curbside`, *`right-curbside`, y *`unknown` para *`0`), y una categoría sin
 nombre acaece *`category-<n>`. El exportador escribe una clase nombrada después de una categoría como aquella
categoría, así que un camino importado mantiene su categoría a través de un viaje de ronda. Un *`road_edge` clase, el cual
las exportaciones más tempranas escribieron tan *`13` o *`14`, es ahora escrito como el *curbside *`20` o *`21` e importaciones atrás
tan *`left-curbside` o *`right-curbside`. *`visibility` Lee *`1` como
visible y *`0` como *occluded, así que un camino exportado con *occluded los vértices importa atrás con el mismo
*`visibility`. *OpenLane Tiene no "desconocido", así que una importación nunca produce un *unlabeled vértice, y un
camino exportado sin visibilidad, o con *unlabeled vértices, vuelve todo-visible allí; el
informe de exportación dice tan antes escribiendo. Un camino  *`uv` está leído en río arriba
*OpenLane  diseño, *`[[u...], [v...]]`, el cual el exportador escribe. Más temprano *VisionSet las exportaciones escribieron
*`[[u, v], ...]` puntos con un *`track_id` de *`lane_<n>` en la #puesto propia del camino *`n`, y un camino
que lleva que el marcador está leído la manera vieja : sus puntos como puntos, su categoría *`13` o *`14` como la
clase *`road_edge`, y un *`attribute` igual a su categoría como el eco del exportador viejo, tampoco
llevado ni informó. Sólo un caminodedos puntos lee igual ambas maneras, y el marcador lo decide.
Río arriba tiene no *`13` o *`14`, tan en cualquier otro camino  son *`category-13` y *`category-14`. Un camino
*`attribute` es *OpenLane queda-a-#puesto derecha y está llevado como el *`position_role` atributo
de camino: *`1` (izquierdo-izquierdo) es *`adjacent_left`, *`2` (izquierdo) *`ego_left`, *`3` (derecho) *`ego_right` y
*`4` (derecho-derecho) *`adjacent_right`, y una clase que lleva un define *`position_role` como el vocabulario
de camino hace. *`0` Es ninguna #puesto. Cualquiera otro valor es un *`attribute` pérdida. Un enlace simbólico a un
directorio bajo *`labels/` está rechazado, no seguido.

***OpenLane Los segmentos son secuencias .** Un directorio nombró *`segment-*` cuyos documentos son todos  nombrados por
un número, tan río arriba *OpenLane nombres un marco por su *timestamp, es una secuencia de imagen nombrada después del
directorio. Sus marcos están ordenados por aquel número y leer tan *hundredths de un microsegundo, *OpenLane
*Waymo *timestamp con dos dígitos anexaron, así que la ocurrencia de un marco *`timestamp` es su tiempo en segundos
desde el primer marco del segmento. Un camino  *`track_id`, el cual *OpenLane mantiene único a través de un segmento,
acaece la pista de su #sello *id, como el texto decimal del entero o el nombre como escrito. Un nombre que
olas un entero *id del mismo segmento, como *`"7"` junto a *`7`, no es asumido para ser aquel camino:
su #sello está mantenida *untracked e informado como un *`attribute` pérdida. El nombre de directorio del segmento
acaece el nombre de la fuente y tiene que ser un válido un, así que un nombre una fuente no puede llevar residuos la
fuente en inspección. El exportador viejo  *`lane_<n>` es su eco del orden del camino en la imagen
más que una identidad, de modo que el valor es tampoco llevado ni informó. Cualquiera otra pista *id fuera de
una secuencia, como en un directorio de pliegue o un segmento con un documento no nombrado por un número, es un
*`attribute` pérdida, como es uno aquello es tampoco un entero ni un no-nombre de espacio.

***MOTChallenge Secuencias.** Cada directorio bajo la fuente que aguanta un *`seqinfo.ini` es una
secuencia, nombrado por la lima  *`name`; dos directorios que nombran una secuencia rechaza la fuente. Su
*`[Sequence]` la sección tiene que dar *`name`, *`imDir`, *`frameRate`, *`seqLength`, *`imWidth`, *`imHeight` y
*`imExt`. Marco *`n`, de 1 a *`seqLength`, es *`<imDir>/<n:06d><imExt>` en colocar *`n - 1` y
*`(n - 1) / frameRate` segundos en. Cada marco está listado si el directorio lo aguanta o no, así que un
marco desaparecido es un *`image` pérdida cuya #puesto se queda un vacío y el resto mantienen sus números.
*`gt/gt.txt` Las filas son *`frame,id,bb_left,bb_top,bb_width,bb_height,conf,class,visibility`, leídos tan
el píxel boxea tan escrito; una secuencia sin uno, como una ruptura de prueba, importa *unlabelled. Una fila
*`id` es la pista de su #sello *id como texto decimal, *scoped a su secuencia: el mismo *id en dos secuencias
es dos pistas , y nada pero un positivo *`id` marcas un, así que una fila cuyo *`id` es *`0` o negativo está
mantenido *untracked e informado como un *`attribute` pérdida. *`conf` *`0` Marcas una entrada el *benchmark ignora,
el cual no es importado y es un *`label` pérdida; *`1` es verdad de tierra, y un valor entre, como un
rastreador está pronosticado caja , acaece la confianza de la #sello. *`class` Es un 1-número de línea basada a
*`gt/labels.txt`, un nombre de clase por línea, la mesa *CVAT y *Datumaro escribir junto a *`gt.txt`; sin
aquella lima una clase está nombrada por su número (*`1`, *`2`, ...), porque los enteros significan cosas diferentes
en diferentes *datasets y no es adivinado. *`visibility` Es *`-1` (desconocido) o una proporción de 0 a 1,
y una proporción está informada como un *`attribute` la pérdida con la caja mantuvo; un *occluded el objeto es sencillamente una
pista sin fila en aquellos marcos, y  reaparece en su fila próxima. Cualquier cosa más rechaza la
fuente y nombra la lima y línea: una fila que no es nueve números (*MOT15  diez columnas incluidas),
un marco fuera de *`1..seqLength` o no un entero, un no-entero *id, una caja sin área, un *`conf`
exterior 0 a 1, una visibilidad tampoco *`-1` ni dentro 0 a 1, una clase que no es un entero positivo
o no en la mesa, y un *`seqinfo.ini` perdiendo un campo o dando un aquello no es un número
positivo. La medida de imagen *`seqinfo.ini` da tiene que ser la medida de cada marco  aguanta. *MOTS, cuyas
filas son máscaras de caso , no es leído.

***CVAT XML.** Dos dialectos de *CVAT  XML 1.1 está leído, cada cual por su propio *importer, y tampoco lee
el otro es documentos: *`cvat-images` residuos un *`<track>` y *`cvat-video` residuos un *`<image>`.
Cada *`annotations.xml` bajo la fuente es una tarea , el diseño *CVAT escribe cuándo una tarea está exportada
con sus imágenes. El documento tiene que tener un *`<annotations>` raíz con *`<version>1.1</version>`; un
*`DOCTYPE` o entidad *declaration lo rechaza antes de que cualquier cosa expande. Las #sello están emparejadas por nombre: una
forma cuyo *`label` el documento  *`<meta>` las #sello no declaran residuos la fuente, y una #sello
declarada #ninguno usos de forma acaece una clase  cuándo su *`<type>` nombres una geometría los controles de ámbito
(*`rectangle`, *`polygon`, *`polyline` o *`tag`, no *`any`); una #sello dejó sin geometría, como uno
de escribir *`any` nada dibuja o uno esqueletos o puntos únicos uso, es un *`class` pérdida. Un esqueleto
*sub-#sello, declarados con un *`<parent>`, no es clases de su propios. Las coordenadas son píxeles  del cuadro
superior-esquina izquierda como *CVAT les escribe, así que una caja es *`x = xtl`, *`width = xbr - xtl`, y polígono y
*polyline *`points` es *`x,y;x,y;...`. Cada #sello está escrita con *`import` *provenance, cualquier cosa su
*`source`.

***CVAT *rotated Cajas.** *CVAT Sorteos un *rotated caja como el axial-alineó *`<box>` antes del turno y un
*`rotation` en grados, girándolo aproximadamente su centro en el sentido de las agujas del reloj encima pantalla (*x derecho, *y abajo): *CVAT
la tela gira un punto por *`x' = dx cos r - dy sin r`, *`y' = dy cos r + dx sin r` sobre el centro
(*`rotate2DPoints` en *`cvat-canvas/src/typescript/shared.ts`), y su escritor de XML da *`rotation`
dos decimales y sólo cuándo no es cero (*`cvat/apps/dataset_manager/formats/cvat.py`). Aquello es
el sentido  de un *`obb`  ángulo, así que una caja cuyo *`rotation`, redujo *modulo 360, no es el cero acaece
un *`obb` de centrar *`((xtl + xbr) / 2, (ytl + ybr) / 2)`, ancho *`xbr - xtl`, cota *`ybr - ytl`
y ángulo *`rotation` en *radians, almacenado en su forma canónica (ve
[*annotations](annotations.md#a-rotated-box-is-a-centre-a-size-and-an-angle)). *`390`, *`-330` y
*`210` es la misma caja como *`30`; *`0`, *`360` y *`-360` es un axial-caja alineada. Un *`rotation` aquello no
es un número finito (*`nan`, *`inf`, texto) es un *`label` pérdida. La convención está tomada de *CVAT
fuente; no ha sido comprobado contra una exportación de un corriendo *CVAT.

***CVAT Atributos.** Una #sello  *`<attributes>` en el *`<meta>` es las definiciones de su clase: *`text`
es un *`string`, *`number` un *`number`, *`checkbox` un *`boolean`, y *`select` y *`radio` un *`select`
cuyas opciones son el *`<values>`, uno por líneanovacía, exactamente tan escrito. Un no-vacío
*`<default_value>` la definición acepta es su *default. *CVAT No ha requerido atributo, así que ninguno es; un *`number`  la gama y el paso no tienen ningún sitio en una
definición y es un *`attribute` pérdida, el atributo mantuvo, y una entrada escribe otro que estos
cinco, un *`select` sin valores, un *default la definición rehusa y una segunda definición de una
nombra es cada cual un *`attribute` pérdida. Una forma  *`<attribute name>` los valores están leídos como el amables su
definición declara - un número, *`true` o *`false` para un *checkbox - y texto que  no leído como
aquella clase, o un valor sin definición, está llevado tan escrito para la importación para juzgar. Una clase
toma cada definición del primer documento que lo define.

Qué un *`cvat-images` o *`cvat-video` la exportación lee atrás: cada valor de atributo, y el nombre de cada
definición, clase, opciones y no-vacíos *default. *CVAT Tiene ningún sitio para *`required` o para un
vacío-serie *default, así que aquellos leen atrás como un atributo opcional sin *default; el exportador es
*`lossy` y pide consentimiento en aquella cuenta. Una opción que es vacío o abarca las líneas no pueden ser una
línea de *`<values>` y rechaza la exportación antes de que cualquier cosa está escrita.

| *CVAT 1.1 | *`cvat-images` | *`cvat-video` |
| --- | --- | --- |
| *`<box>` | *bbox | *bbox, siguió |
| *`<box rotation>` no un turno entero | *obb | *obb, siguió |
| *`<box rotation>` no un número finito | *`label` pérdida | *`label` pérdida |
| *`<polygon>`, *`<polyline>` | polígono, *polyline | polígono, *polyline, siguió |
| *`<points>`, *`<ellipse>`, *`<cuboid>`, *`<mask>`, *`<skeleton>` | *`label` pérdida | *`label` pérdida por forma almacenada |
| *`<tag>` | etiqueta de clasificación | *`<tag frame>`: un *untracked etiqueta de clasificación en aquel marco |
| *`<attribute>` valores | el atributo de la #sello valora | los valores de atributo de la #sello, por enmarcar |
| *`occluded="1"`, no-cero *`z_order`, *`group_id` | *`attribute` pérdida, la forma mantuvo | *`attribute` pérdida, la forma mantuvo |
| *`subset` | *`attribute` pérdida a no ser que *`default` | - |
| *`<track id>` | rechazado | la pista  externo *id, *scoped a su tarea |
| *`outside="1"` | - | un vacío: ninguna observación que marco |
| *`keyframe="0"` | - | importado como una #sello normal; la marca es un *`attribute` marcos |
| de pérdida entre almacenó formas, o después de último un de una pista | - | no expandido; contado como un *`attribute` pérdida |

***CVAT Para imágenes.** Cada *`<image>` nombres su cuadro por un relativo *`name` bajo *`images/` junto al
 documento (*`../` y los nombres absolutos rechazan la fuente), con un *`id` aquello es un enterononegativo
 y un positivo *`width` y *`height`. Una exportación de proyecto, cuyo *`<meta>` controles un *`<project>`,
mantiene los cuadros de cada subconjunto bajo *`images/<subset>/` y les numera por subconjunto, así que sus cuadros
están leídos de allí y un *`id` es único dentro de su subconjunto; una exportación de tarea es es único en el
documento. Un cuadro listó dos veces, en uno documenta o dos, rechaza la fuente. Una forma cuyo *`label`
es vacío, tan *Datumaro escribe un *unlabelled un, es un *`label` pérdida en *`unlabelled`. Sólo
*`annotations.xml`, el nombre *CVAT escribe, está leído: *Datumaro  *`<subset>.xml` nombrando no es.

***CVAT Para vídeo.** La tarea  *`<meta>` el mosto aguanta un *`<task>` o *`<job>` con un positivo *`<size>`,
la cuenta de marco. *CVAT Números los marcos de una tarea en su vídeo de fuente: la tarea  *`<start_frame>`
(*default *`0`), entonces cada *`step` de un *`<frame_filter>` *`step=<n>` (*default *`1`), así que una tarea que empieza
en 10 con *`step=3` los controles enmarca 10, 13, 16 y tan encima. El *`k`-*th de ellos es #puesto  *`k`, y es
*`images/frame_<frame:06d><ext>` junto al documento, nombrado por el número de marco de la fuente; cada marco
comparte uno *`<ext>`. Una forma o lima en un marco que no es uno de los residuos de la tarea la fuente, tan
hace un *`<frame_filter>` otro que *`step=<n>`, un *`<size>` encima 1,000,000 marcos, y un *`<job>`
exportación cuyo *`<start_frame>` no es 0 (exportación su tarea en cambio). Una exportación de vídeo de una tarea hecha de
las imágenes nombra sus marcos por sus cuadros más que *`frame_<frame:06d>`, así que no es leído. Cada
marco de la tarea está listado si el directorio lo aguanta o no, así que un
marco desaparecido es un *`image` pérdida cuya #puesto se queda un vacío. *`<original_size>`, cuándo dado, es
la medida de cada marco. La tarea es una secuencia de imagen  nombrado por su *`<name>`, o por su directorio cuándo
 tiene ninguno; dos tareas que nombran una secuencia rechaza la fuente. *CVAT Récords ningún marco que cronometra, así que
cada marco  *timestamp es desconocido - *`null`, no *`0` - y sus vidas de orden en su #puesto; un *`mot`
la exportación de tal secuencia está rechazada para él. Una secuencia importada antes de cronometrar podría ser desconocido
mantiene el *`0` lo estuvo dado. Marcos cuyos cuadros son byte -acción idéntica una ventaja, y cada cual mantiene sus #sello propias. Cada *`<track id>` es una pista de
aquella secuencia cuyo externo *id es el decimal *`id`, y cada cual de sus formas en *`outside="0"` una
observación en su *`frame`; una forma en *`outside="1"` dice el objeto es ausente, de modo que el marco es un
vacío  y nada está escrito. La interpolación no es expandida: una forma almacenada en *`keyframe="0"` está mantenido
como una #sello normal, y cada marco *CVAT dibujaría entre dos almacenó formas, o llevar de última forma almacenada de una
pista al fin de la tarea, está contado una vez en un *`attribute` pérdida. Un *`<track>`
campo otro que *`id`, *`label`, *`source` y *`group_id` es un *`attribute` pérdida, la pista mantuvo. La acción de formas de
una pista un tipo, una pista *id o un marco dentro de una pista dada dos veces rechaza la fuente, tan hace
un *`frame`, *`outside`, *`keyframe` o *`occluded` aquello no es qué *CVAT escribe.

***KITTI.** Cada *`velodyne/<id>.bin` es uno escanea de *float32 *`x, y, z, reflectance` récords, byte
mantenido para byte con reflectancia como *`intensity`; una lima que no es un número entero de puntosde16
bytes rechaza la fuente. Sus #sello son *`label_2/<id>.txt`, y un escáner con ninguno (la ruptura
de testaje) está importado *unlabelled. Una #sello está escrita en el marco de cámara rectificado (*x derecho, *y abajo,
*z delantero) con *`location` el centro de la cara inferior de la caja, dimensiones *`h w l` y
*`rotation_y` aproximadamente cámara *y, mientras la #sello de un escáner tiene que ser en el marco propio del escáner. Así que la importación
convierte cada caja con aquel marco  *`calib/<id>.txt`, una conversión explícita los nombres de informe de la pérdida
(un *`attribute` pérdida en *`calib`), nunca un silencioso un: el centro es *lifted por *`h / 2` a lo largo de cámara
arriba y *mapped a través del *inverse de *`R0_rect` y *`Tr_velo_to_cam` (*`R_rect` y *`Tr_velo_cam`
está leído también cuándo escrito como *`KEY: values`; cada línea de una lima de calibración tiene que ser), la medida
acaece *`(l, w, h)`, y el encabezando *`(cos ry, 0, -sin ry)` es *mapped a través del *inverse rotación
y leído atrás tan *`yaw = atan2(y, x)`. En *KITTI  hachas nominales que es *`yaw = -rotation_y - pi/2`,
envuelto a *`[-pi, pi]`. Un *cuboid tiene ningún tono o corro: el pequeño apoyar una calibración real tiene
entre cámara arriba y *lidar *z está proyectado fuera del encabezando, y una calibración cuyo cámara arriba
apoya más de 6 grados del *lidar es arriba de axial - la tolerancia el *nuScenes la importación rechaza una
caja de apoyar por - sitios ninguno de las cajas de su marco, cada cual un *`label` pérdida, más que *flattening
les.
Las coordenadas están redondeadas al *micrometre. Las clases son los nombres  etiqueta uso, *KITTI  propio
(*`Car`, *`Van`, *`Truck`, *`Pedestrian`, *`Person_sitting`, *`Cyclist`, *`Tram`, *`Misc`) primero en aquel
orden. Una 16.ª columna, un marcador de detección, acaece la confianza de la #sello cuándo él mentiras en 0 a 1.
Imágenes de cámara no son leídas. El *`kitti` el exportador escribe este diseño con una calibración canónica
(ve [*releases](releases.md#the-kitti-format)), así que importando su salida regresa las mismas cajas,
dentro 2 *micrometres, y los mismos puntos, con la intensidad como el escáner lo almacenó (0 a 255 para un
*nuScenes escáner, no *KITTI  0 a 1); las cajas son entonces compatibles con aquella calibración, no con el marco de cámara del sensor
original, el cual #ninguno controles de exportación.

***nuScenes.** La fuente es una raíz de dato , el directorio que controles *`samples/` junto a uno o más
carpetas de versión de *JSON mesas (*`v1.0-mini`, *`v1.0-trainval`, *`v1.0-test`); varias carpetas
de versión están fusionadas por *token, y nombrando una carpeta de versión él está rechazado, porque el nombre
de mesas archiva relativo a la raíz. Las mesas leídas es *`scene`, *`sample`, *`sensor`,
*`calibrated_sensor`, *`ego_pose`, *`sample_data`, *`sample_annotation`, *`instance` y *`category`;
uno aquello falta, no es un *JSON
lista de objetos, o nombra una fila otra mesa no aguanta residuos la fuente. Cada *LIDAR_SUPERIOR
*keyframe (*`is_key_frame`) es uno escanea de *float32 *`x, y, z, intensity, ring` récords, byte mantenido para
byte con *`ring` *skipped; una lima que no es un número entero de puntosde20 bytes rechaza la fuente,
y una raíz sin *LIDAR_SUPERIOR *keyframe está rechazado. Un *keyframe sin las anotaciones está importada
*unlabelled. Los escáners están declarados en el *`lidar_rfu` marco (*x derecho, *y adelante, *z arriba), *LIDAR_las hachas propias de
la COPA, así que ningún punto es *re-expresó.

**Afiliación de escena está llevada.** Cada *keyframe  la muestra nombra su escena (*`sample.scene_token`),
y la escena  *`name` (como *`scene-0061`) acaece la #sello de grupo de **la ventaja nueva**, así que una
ruptura de emisión puede [mantiene cada *keyframe de una escena en uno *fold](releases.md#keeping-a-group-in-one-fold),
y un [partido *report](releases.md#what-the-cut-came-to) dice si las #sello aguantaron.
La #sello está escrita en la primera llegada de la ventaja y nunca reescrito, así que una ventaja importada antes de
las #sello existieron mantiene ninguno. El informe de pérdida nombra lo que la escena no trae a lo largo de - un
*`attribute` pérdida en *`scene`, contado por escena, para su descripción, registro y mapa.

**Cada escena es una secuencia , y cada caso una pista.** Una escena  *keyframes acaecer uno
*`point_cloud_sequence` la fuente nombrada después de la escena, ordenado por su cadena de muestras
(*`first_sample_token`, entonces cada *`sample.next`): un *keyframe  la #puesto es su muestra   índice en
aquella cadena, así que una muestra sin *LIDAR_SUPERIOR *keyframe, o cuyo escáner la fuente no aguanta, es un
vacío, y su tiempo es la muestra   *`timestamp` desde la cadena  primer, en segundos. Una caja
*`instance_token` es su pista *id, así que cada caso acaece una pista  de aquella fuente con el *token como
su *`external_id`, observando su *cuboids
([una pista observa marco *occurrences](architecture/decisions/a-track-observes-frame-occurrences.md)).
Una cadena que no aguanta exactamente las muestras de la escena está informada como un *`attribute` pérdida en la
escena y el *keyframes está ordenado por *`timestamp` en cambio; una escena aquello ha tampoco mantiene sus cajas
*untracked e informa que también, tan hace una escena cuyo nombre no puede nombrar una fuente. Un *timestamp desaparecido
o fuera del orden de la cadena deja la escena entera está cronometrando *`null`, nunca *`0`, y está informado. Cada importación escribe sus fuentes propias, así que uno *token en dos importaciones es dos pistas .

Una anotación es en el marco global: *`translation` es el centro de la caja, *`size` es *`(w, l, h)` y
*`rotation` un *`(w, x, y, z)` *quaternion. La importación mueve cada caja al marco del escáner a través de
aquel *keyframe  poses, una conversión explícita los nombres de informe de la pérdida (un *`attribute` pérdida en
*`ego_pose`): el *inverse de su *`ego_pose`, entonces el *inverse de su *`calibrated_sensor`, tan
*`p_sensor = Rc^T (Re^T (p - te) - tc)`. La caja  propio *x eje, su encabezando, es *mapped a través de ambas
rotaciones y leídos atrás tan *`yaw = atan2(-x, y)`, el turno de adelante (+*y) hacia izquierdo (-*x); la
medida acaece *`(l, w, h)`. Un *cuboid tiene ningún tono o corro, así que una caja de quién arriba de axial apoya más de
**6 grados** del sensor es es un *`label` pérdida más que un *flattened caja; dentro que, el flaco
está proyectado fuera del encabezando. Las coordenadas están redondeadas al *micrometre. Las clases son
*`category.name` (como *`vehicle.car`), ordenó. Porras, imágenes de cámara, radar y siguiendo
la identidad es fuera de alcance; cada cual está informado, nunca caído silenciosamente.

**La escala  ha sido corrido en.** La raíz más grande importó tan lejos es *`v1.0-mini`: 404 *keyframes
y 18,538 cajas, cometidos en aproximadamente 7.5 segundos encima un desarrollador *workstation (el *median de tres
carreras), del cual aproximadamente 1.5 segundos es la transacción final . El cometer es escáners de cuentas del progreso como
sus bytes están almacenados; las filas que sigue - ventajas, #sello, el lote y su aprobación - está
escrito en una transacción que informes ningún progreso y aguanta el *workspace es escribe cerradura, así que otro
escribe al *workspace espera para él. Su tiempo crece con el número de #sello. *`v1.0-trainval` No
ha sido importado, y ningún tiempo está alegado para él.

*nuScenes Está autorizado CC POR-*NC-*SA 4.0 y descargó sólo después de registrar en nuscenes.org;
*VisionSet embarca ninguno de él, y sus pruebas construyen una raíz sintética en cambio.

*TuSimple, *CurveLanes, *BDD100K y *CULane tiene no *importer: ninguno de ellos lleva cualquier cosa un
*polyline la importación  no ya coge de *OpenLane, y ninguno tiene un por-#hueco de vértice.

Un *importer es un *plugin en el *`visionset.formats` entrada-grupo de punto, junto a los exportadores; ve
[*formats](architecture/backend/formats.md#importers). Un nombre nada está instalado debajo está rechazado
con *`IMPORT_FORMAT_NOT_FOUND`, el cual lista el *importable formatos.
