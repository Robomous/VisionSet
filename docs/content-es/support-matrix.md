# Matriz de apoyo

La matriz de aceptación de la emisión: qué cada clase de apoyos de tarea del marcaje hoy, en qué
superficie y #programa, y lo que cada restos de reclamación encima.  Es la página  un candidato de emisión está juzgado
en contra. [Limitaciones y posibles futuros *work](limitations.md) recoge los límites que ataja filas.

| | |
| --- | --- |
| Versión matricial | 2 |
| Clavó cometer | *`30140db9` |
| Decidido encima | 2026-12-01 |
| Estado | Ratificado por el *maintainer para 0.1.0 |

Un *maintainer versión ratificada 2 de este matricial encima 2026-12-01 para 0.1.0; el
[*decisions](#maintainer-decisions) está grabado abajo. El 0.2.0 emisión-cambio de preparación
reconcilió las filas contra *`431d71cc`. El 0.3.0 uno comprobó los números de versión y el
[no *supported](#not-supported-in-031) lista contra *`5884737d`, no la evidencia detrás de cada fila, y el 0.3.1 uno hizo igual contra *`e6abab89`. Las estancias de encabezamiento en versión 2
hasta un *maintainer ratifica versión 3, porque la ratificación es el *maintainer  decisión y la prueba de la
página requiere un estado ratificado; la versión y clavado comete avance con aquella decisión,
y otra vez si los cambios de candidato. Nada aquí cambia lo que el software hace. Una celda que no podría ser comprobado
en contra el código o una prueba dice *`unverified` en vez de adivinar. Versión 2 estuvo reconciliado contra
el clavado comete: una fila cuya evidencia ya no los controles cambia su estado o su límite.

## Categorías

| La categoría | Utilizada como Significado | de estado |
| --- | --- | --- |
| Estable | sí | Requerido para la emisión. La tarea tiene una ruta completa de datos en a una exportación, un lector independiente de aquellas carreras de exportación en CI, y una prueba posee la fila. Un límite puede ser nombrado en la fila, pero no saca la ruta. |
| Condicional | sí |  obra, pero la ruta es lectora incompleta o no independiente  ha comprobado su salida.  Embarca, descrito por su límite. |
| *Unsupported | Sí | Nada lo implementa.  Está listado de modo que su ausencia lee como decisión más que una omisión. |
| *Unverified | Sí | Ninguna prueba o CI trabajo lo ejercita, así que ninguna reclamación está hecha cualquier manera . |
| El futuro aprobado obra | no | *Unsupported hoy y aceptado por un *maintainer para una emisión después de que 0.1.0, y declaró públicamente en [*Limitations](limitations.md#possible-future-work). El [*deferrals](#approved-future-work) les lista. |
| Intencionadamente asimétrico | no | Una superficie que no ofrece qué otro , a propósito. Ve [*Surfaces](#surfaces). |

Un **lector independiente** es código  que no es *VisionSet  propio *plugin: un tercer-biblioteca de fiesta como
 *`pycocotools` o *`ultralytics`, o una prueba-local *parser de un diseño alguien más publicó. El
[verificación *matrix](architecture/backend/formats.md#verification-matrix) récords qué formatos
tienen uno. Un viaje de ronda a través de *VisionSet  propio *importer no cuenta, porque  asoma sólo que
las dos mitades están de acuerdo con cada cual otro.

## Tareas

Los formatos no son listados aquí un segundo tiempo. La importación y columnas de exportación nombran el formato *plugins
aquello lleva la tarea, y la listallena, generada de qué cada cual uno lee y escribe, con la
evidencia detrás lo, es la matriz de verificación. El mismo unir es *`visionset format matrix`.
*Pre-Procesando los veredictos provienen el
[*augmentation *matrix](preprocessing.md#which-step-serves-which-label), el cual es también generó.
*`rotate` Es condicional *wherever  está listado:  corre sólo con el consentimiento disipado de la exportación. Una exportación de receta es también aguantada a un presupuesto de medida comprobado antes de que cualquier cosa está escrita; ve [*pre-*processing](preprocessing.md#the-export-budget).

### Qué cada tarea hace

| Geometría | de Ámbito de la tarea | *Authoring *UI | Exportación | de Importación | *Pre-procesando | *QA e inferencia | de validación asiste |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Clasificación, solo y *multi-etiquetar | *`classification_tag` | controles de Etiqueta en la #panel de objetos | *`classification`, *`classification-dir`, *`ultralytics`, *`cvat-images` | *`classification`, *`classification-dir`, *`ultralytics`, *`cvat-images` | Cada operación soportada pero *`coarse_dropout`, *`random_crop`, *`random_resized_crop` y *`object_safe_crop`, los cuales rechazan una etiqueta | Escribe-negativa de tiempo de una segunda etiqueta de una clase en una ventaja | *SigLIP 2 etiquetas cero de imágenes enteras disparó de los nombres de clase (*`text_detect`), *multi- o solos-etiquetar |
| *Bounding-detección de cajas | *`bbox` | herramienta de Caja; escribió valores y *nudge en la #panel | *`coco`, *`ultralytics`, *`voc`, *`labelme`, *`createml`, *`darknet`, *`yolov5-yaml`, *`open-images`, *`tfrecord`, *`cvat-images` | *`coco`, *`ultralytics`, *`voc`, *`labelme`, *`createml`, *`darknet`, *`yolov5-yaml`, *`open-images`, *`tfrecord`, *`cvat-images` | Soportado; *`rotate`, *`coarse_dropout` y los movimientos, zum, *shear y las cosechas condicionales; *`perspective` lo rechaza; *`mosaic` condicional, a *`ultralytics`, *`coco` y *`voc` sólo | Escribir-geometría de tiempo y marco-*bounds detección | de Texto de la validación (*Grounding DINO, *OWLv2, BÚHO-*ViT) y respuesta de sugerencia del punto en cajas; *RF-*DETR y D-respuesta FINA una lista de clase de la COCO en cajas |
| Orientó cajas | *`obb` | herramientadecajas Orientadas; escribió valores, *nudge y rotación dada un paso en la #panel | *`dota`, *`yolo-obb`, *`cvat-images`, *`cvat-video` | *`dota`, *`yolo-obb`, *`cvat-images`, *`cvat-video` | Dedos, turnosde90 grados, *`chromatic_aberration` y cada píxel-valorar *op soportado; *`rotate`, *`coarse_dropout`, *`translate`, *`zoom`, *`random_crop` y *`object_safe_crop` condicional (totalidad única mantenida); *`shear`, *`random_resized_crop`, *`perspective`, un tramo *resize y cualquier *cropping *resize residuos  |  Escribe-validación de tiempo | Ninguno |
| Segmentación de caso | *`polygon`, *`mask` | herramienta de Polígono y pincel de máscara; vértice de polígono edita, simplifica, ruptura y fusionar en la #panel | *`coco`, *`ultralytics`, *`labelme`, *`cvat-images`, *`darknet`, *`yolov5-yaml` | *`coco`, *`ultralytics`, *`labelme`, *`cvat-images` | los polígonos apoyados; *`rotate`, los movimientos, zum, *shear, cosechas y *`perspective` condicionales para ambos; una máscara es *resized más cercano-vecino, condicional bajo un *cropping *resize; *`coarse_dropout` residuos tanto | Escribir-validación de tiempo; una máscara tiene que emparejar sus respuestas | de sugerencia de Punto de cuadro en polígonos; detección de texto, en un modelo servido sobre una conexión de HTTP, puede contestar en polígonos también; *RF-*DETR-*Seg respuestas una lista de clase de la COCO en máscaras |
| segmentación Semántica | *`mask` | pincel de Máscara; su por-navegador *Una máscara por encuadre* de píxel da un píxel un dueño, y nada deriva él de la tarea del proyecto. Los polígonos dibujados en el navegador es *rasterized a la clase-índice *PNG encima exportación, y el formato declara aquello degradó | *`segmentation-png` | *`segmentation-png` | Dedos, turnosde90 grados, *`chromatic_aberration` y cada píxel-valorar *op soportado; *`rotate`, los movimientos, zum, *shear y las cosechas condicionales; *resized más cercano-vecino, clase *ids mantuvo; *`coarse_dropout` residuos  |  Escribe-validación de tiempo; una máscara tiene que emparejar su cuadro | *UperNet *ConvNeXt respuestas una lista de clase de *ADE20K categorías en uno máscara exclusiva por clase |
| *Panoptic segmentación | *`mask`, con *`polygon` *rasterized | Ninguno: el caso de pinturas de pincel de máscara o un-máscara-por-máscaras de píxel, no *panoptic segmentos | *`coco-panoptic` | *`coco-panoptic` | Ver la nota bajo | Un píxel alegado por dos segmentos está rechazado encima exportar | Ninguno |
| *Keypoints y posar | *`keypoints` | *Keypoints herramienta: sitio una junta de persona por junta contra un esqueleto nombrado, entonces correcto, deshace y propuestas de reseña | *`coco`, *`ultralytics` | *`coco`, *`ultralytics` | Apoyados sin un objetivo de pose, *`rotate` y *`coarse_dropout` condicional; *`translate`, *`zoom`, *`shear`, las cosechas y *`perspective` condicionales bajo cualquier objetivo, la visibilidad mantuvo; bajo un objetivo de pose *`hflip`, *`vflip`, *`rot90` y *`rotate` está rechazado (*`task_unsupported`; ningún *keypoint *spec declara pares/derechos dejados); un *cropping *resize residuos  |  Señala la cuenta comprobada contra la clase  *keypoint *spec | *RTMPose-*m detrás de un detector propone las 17 juntas de ente de COCO para una clase cuyo *spec les nombra; propuesta sólo, servidor sólo |
| 2#D caminos | *`polyline` | *Polyline herramienta | *`openlane-2d` | *`openlane-2d`, *`culane`, *`curvelanes`, *`tusimple`, *`bdd100k-lane` | *`rot90`, *`rotate` y *`coarse_dropout` lo rechaza, tan hace un *cropping *resize; *`translate`, *`zoom`, *`shear`, las cosechas y *`perspective` condicionales, orden de punto mantuvo, un camino  cortaron totalidad caída | Por-visibilidad de vértice validó | Ninguno |
| 3#D caminos | *`polyline_3d` | Editados en un escáner; dibujado leído-único en una imagen calibrada | Ninguno | Ninguno | En un escáner cada operación está rechazada (modalidad). En una imagen calibrada  cae bajo la imagen-3D fila: cada píxel-valorar *op soportado, cada otra operación rechazó | Necesidades un marco declarado o una calibración que cabe | Ninguno |
| el vídeo que sigue | Pistas encima ocurrencias de marco de una secuencia | El *annotator  #panel de Pistas; importación de vídeo en el navegador o con un instalado *FFmpeg; una secuencia *timeline, ruptura, fusiona y reinicialización-de-aquí, y las pistas sugirieron por un detector sobre una gama con una reseña queescribeno (*`detection_association`: el navegador, RESTO, CLI y *MCP) | *`mot`, *`cvat-video`, *`openlane-2d` | *`mot`, *`cvat-video`, *`openlane-2d` | *`unverified` | la pista escribe está rechazado cuándo  rompen las reglas de la secuencia; *`mask_propagation` está rechazado con *`TRACKING_MODE_UNSUPPORTED`, y el navegador lo asoma *withheld | Ninguno |
| Señala-nube 3D *cuboids | *`cuboid_3d` en un escáner | *Cuboid herramienta y 3D vista | *`kitti`, *`nuscenes` | *`kitti` | Rechazó: modalidad no el | marco Declarado soportado requirió; medida y *yaw la gama comprobó | Ninguno |
| Señala-nube 3D *polylines | *`polyline_3d` en un escáner | 3D vista; una ruta dibujada en la tierra | Ninguno | Ninguno | Rechazó: modalidad no el | marco Declarado soportado requirió | Ninguno |
| imagen Calibrada 3D *cuboids | *`cuboid_3d` en una imagen, con una calibración | Dibujada leído-único a través de la calibración | Ninguno: una importación no puede crear la calibración una 3D #sello necesita | Ninguno | Píxel-valorar *ops sólo: brillo, color, tono y el cámara *ops; *`coarse_dropout` lo rechaza | la calibración tiene que existir y emparejar la medida de la ventaja | Ninguno |
| Profundidad | Ninguno: uno métrico *raster por ventaja de imagen, almacenado junto a él y no una geometría | Ninguno: un mapa está medido, nunca dibujado. El *annotator espectáculos él como leído-la capa única y la página de Imágenes asoma sus hechos y lo saca | *`depth-tiff`, *`kitti-depth` | *`depth-tiff`, *`kitti-depth`, *`yolo-depth` | Píxel-valorar *ops y *`coarse_dropout` dejarlo sin cambios; dedos, turnos, *`rotate`, los movimientos, zum, *shear, las cosechas y cada *resize *resample lo más cercanos-vecino; *`perspective`, *`mosaic` y cualquier paso #ninguno nombres de regla caen él de las variantes, el cual pide el consentimiento | Escribe-negativa de tiempo de un mapa no la medida de la ventaja, un cero o distancia negativa, o una distancia de rayo sin una calibración; *`verify` *re-*hashes cada mapa una emisión congeló | *TIPSv2 *B/14 *DPT, el el punto de asistencia admitió tan métrico, estima un mapa en metros (entrenados *indoors, 0.001 a 10 *m) y adosa él con su modelo y revisión como la fuente y origen *`estimated`, nunca sobre un mapa medido o importado sin *acknowledgement; RESTO, CLI y *MCP, servidor sólo, nunca un *pre-#sello. Una emisión puede dejar estimó mapas fuera. Relativo y *inverse la profundidad nunca es regiones |
| de Texto ofrecido (*OCR marcaje) | *`bbox`, *`obb` o *`polygon` de una clase que designa un atributo de transcripción, con un opcional booleano *legibility y leyendo orden ([Texto *regions](schemas.md#text-regions)) | campo de Transcripción, *cambio* ilegible y unas *Necesidades una marca* de transcripción en la #panel de objetos; el *schema el editor tiene ningún control para designar o sacar un señalamiento | *`icdar2015` | *`icdar2015` | Operaciones que mantiene cada totalidad de región se mantiene; un espejo, un turno de reorientar, una oclusión y cualquier operación que puede cortar una región está rechazada con *`semantics_unrepresentable`, y *`allow_lossy`  no impulso  |  Escribe-negativa de tiempo de un No-transcripción de serie; *`coco` y *`cvat-images` mantener la serie como un atributo y nota que el señalamiento no es escrito; cada otra exportación pide consentimiento antes de caer una transcripción; *`icdar2015` residuos una región todavía para ser leído, una transcripción de exactamente *`###` y uno aguantando una línea rompe | Ninguno: *`text_recognize` es una tarea definida y puntual, pero ningún punto de asistencia está admitido para él, así que ninguna conexión está ofrecida lo |

***Panoptic Y *pre-procesando.** El *pre-procesando código de compatibilidad tiene un *`panoptic` clase
de #sello, y  es *gated: ninguna geometría lleva un *panoptic #sello, y cada residuos de operación él con
*`unknown_combination` excepto *`hflip`, *`vflip`, *`rot90` y *`brightness_contrast`, los cuales mantienen
el dueño de cada píxel y está juzgado tan sobre una máscara. *`coco-panoptic` Declara que  escribe máscaras y
polígonos como *panoptic segmentos (*`judged_as`), así que una receta encima  está juzgado por aquella fila: aquellos cuatro pasos están
dejados, y cada otro paso - *`rotate`, los movimientos, zum, *shear, cosechas, *`perspective`, el color y cámara
*ops y un *resize - residuos la exportación con *`AUGMENTATION_INCOMPATIBLE` antes de que cualquier cosa está
escrita. El preestreno de receta, *pre-el vuelo y la exportación dan el mismo veredicto. Las pruebas exportan cada cual del
 cuatro dejó pasos sobre máscaras, polígonos y ambos a través de *`coco-panoptic` y leer los segmentos de la variante atrás, cada movidos
con su cuadro bajo su categoría.

***QA Y validación.** La columna nombra qué está comprobado cuándo una #sello está escrita o exportó.
 Es el *kernel  validación de cada geometría más el informe de compatibilidad de la exportación. Ningún dedicado
*dataset-reseña o #sello-utillaje de calidad está alegado para cualquier tarea.

**La inferencia asiste.** Qué una conexión puede producir es en
[*inference](inference.md#what-a-connection-can-be-asked-for): cajas y polígonos, máscaras de
*RF-*DETR-*Seg, *UperNet *ConvNeXt y detección de texto sobre una conexión de HTTP, y COCO ente *keypoints de *RTMPose detrás de un detector. Pruebas:
*`tests/inference/test_detections.py`, *`tests/inference/test_sam_provider.py`,
*`tests/inference/test_http_provider.py`, *`tests/inference/test_rfdetr_provider.py`, *`tests/inference/test_rfdetr_segmentation.py`, *`tests/inference/test_dfine_provider.py`, *`tests/inference/test_siglip_provider.py`, *`tests/inference/test_classify_label_policy.py`, *`tests/inference/test_owl_provider.py`, *`tests/inference/test_upernet_semantic.py`, *`tests/inference/test_rtmpose_provider.py`, *`tests/inference/test_pose_pipeline.py` y *`frontend/app/e2e/browserSuggestion.spec.ts`. Lote *pre-el marcaje pide un *schema como palabras (*Grounding DINO, *OWLv2, BÚHO-*ViT) o como lista de clase (COCO es para *RF-*DETR y D-FINO en cajas y *RF-*DETR-*Seg en máscaras de caso, *ADE20K es para *UperNet *ConvNeXt en máscaras semánticas), o clasifica imágenes enteras del *schema  palabras (*SigLIP 2, *`classify` como *`classification_tag`, *`text_detect` puntuales, con *`label_policy`); el SAM familias lorechaza, así que sugerencia de punto es interactiva sólo.

### Evidencia y estado

**Vocabulario de entrenador contra exportación real.** El vocabulario de tarea (*`Task` en
*`kernel/domain/export_target.py`: *`detect`, *`segment`, *`classify`, *`pose`, *`obb`, *`semantic`,
*`depth`, *`text_recognize`) nombra lo que los entrenadores saben. Unas listas de objetivo de la formación sólo las tareas una exportación para él sirve,
cada alimentado por una geometría  lleva, así que la tarea de un entrenador ningún formato escribe para no es ofrecido como una
opción de exportación; una prueba aguanta cada objetivo instalado a aquello.

| La tarea | Requirió *baseline | vocabulario de Entrenador contra exportación real | Validación de | Estado | de lector Independiente Limitación | de dueño |
| --- | --- | --- | --- | --- | --- | --- |
| Clasificación, solo y *multi-etiquetar | sí | *`classify` en el *YOLO objetivos, llevados por *`ultralytics` como árbol de clase | *`ultralytics` (la biblioteca carga el árbol de clase;  entrena una época en el *`classification-dir` árbol) | Estable | *`tests/formats/test_classification.py`, *`tests/formats/test_classification_dir.py`, *`frontend/app/e2e/tags.spec.ts` | Solo-la #sello es el *`classification-dir` dialecto, no una regla de ámbito:  mantiene la primera etiqueta por nombre e informa el resto cayó |
| *Bounding-detección de cajas | sí | *`detect` en cada *YOLO objetivo y el *Darknet objetivos, llevados como cajas | *`coco` (*`pycocotools`), *`ultralytics` (carga la exportación y entrena una época encima él) | Estable | *`tests/formats/test_coco.py`, *`tests/formats/test_ultralytics_roundtrip.py`, *`tests/formats/test_ultralytics_train_smoke.py`, *`frontend/app/e2e/bbox.spec.ts` | Ninguno grabó |
| Orientado boxea | sí | *`obb` en el *`yolov8-obb`, *`yolo11-obb`, *`yolo12-obb` y *`yolo26-obb` objetivos, escritos por el *`yolo-obb` formato; *`dota` es un objetivo de su formato propio, sin tarea de entrenador | *`ultralytics` (trenes una época en *`yolo-obb` salida y su *DOTA el convertidor lee el *`dota` exportación) | Condicional | *`tests/formats/test_dota.py`, *`tests/formats/test_yolo_obb.py`, *`tests/formats/test_obb_export.py`, *`tests/formats/test_ultralytics_roundtrip.py`, *`tests/formats/test_ultralytics_train_smoke.py`, *`frontend/app/e2e/obb.spec.ts` | *`ultralytics`' *DOTA el convertidor sabe sólo *DOTA' nombres de categoría propia, y el *DOTA *devkit ha no leer el *`dota` exportación; *`yolo-obb` está entrenado para una época por *`ultralytics`, un humo y no una reclamación de calidad. *`voc`, *`darknet` y *`yolov5-yaml` aceptarlo sólo como caja degradada. Ningún modelo de inferencia propone orientó cajas: ningún punto de asistencia revisado está admitido ([*candidates](architecture/backend/model-admission.md#oriented-box-detection-candidates)) |
| Segmentación de caso | sí | *`segment` en el *YOLO objetivos que lo tiene, llevado como polígonos | *`coco` (*`pycocotools`), *`ultralytics` (trenes una época en la exportación de segmento) | Estable | *`tests/formats/test_coco.py`, *`tests/formats/test_ultralytics.py`, *`tests/formats/test_ultralytics_train_smoke.py`, *`frontend/app/e2e/polygon.spec.ts` | Los polígonos de sorteos del navegador y pinturas, borra y máscaras de reseñas con su pincel |
| segmentación Semántica | sí | Ningún *YOLO objetivo: ningún *YOLO el dialecto escribe máscaras, así que ningún objetivo lista *`semantic`. El *kernel mapas *`mask` al segmento y tareas semánticas, y *`segmentation-png` lo escribe tan clase-índice *PNGs | *`segmentation-png` (una prueba-local *PNG descodificador sobre *VisionSet  descriptor propio, ningún tercer-consumidor de fiesta) | Condicional | *`tests/formats/test_segmentation_png.py`, *`tests/server/test_mask_routes.py` | las máscaras están escritas a través de RESTO, *MCP o un *importer, o pintado, borrado y revisado con el pincel de máscara del navegador |
| *Panoptic segmentación | ninguna | Ninguna tarea de entrenador | ninguno | Condicional | *`tests/formats/test_coco_panoptic.py` | Ninguna cosa o material Distinción (cada categoría es una cosa ), ningún *`iscrowd`, y ningún lector como *`panopticapi` ha sido corrido contra la salida. Ningún proveedor de inferencia lo contesta: el *Mask2Former *panoptic los puntos de asistencia llevan ningún mapa/de material de la cosa ([*review](architecture/backend/model-admission.md#mask2former-candidates)) |
| *Keypoints Y pose | sí | *`pose` en el *YOLOv8, 11, 12 y 26 objetivos, llevados como *keypoints | *`coco` (*`pycocotools` y *`COCOeval`), *`ultralytics` (la biblioteca lee las filas de pose y entrena una época encima les) | Estable | *`tests/formats/test_coco_keypoints.py`, *`tests/formats/test_yolo_pose.py`, *`tests/formats/test_ultralytics_train_smoke.py`, *`tests/kernel/test_keypoints.py`, *`frontend/app/e2e/pose.spec.ts` | Los sitios de navegador y corrige poses sólo contra una clase que nombres su *keypoints, y mantiene una pose con una cuenta de punto diferente cerrada como almacenó. El *YOLO filas de pose llevan sólo *x, *y y visibilidad, así que nombres de junta, esqueleto, *provenance y la confianza no es escrita. Ningún mapeo/derecho izquierdo está declarado. Uno posa el modelo está admitido para la inferencia asiste, *RTMPose-*m (las 17 juntas de COCO, detrás de un detector, como propuesta encima RESTO, el CLI, *MCP o las propuestas de modelo del editor);  tiene no *pre-#sello y nunca carreras en el navegador, *RF-*DETR *Keypoint el preestreno estuvo revisado y no es admitido ([*review](architecture/backend/model-admission.md#rf-detr-keypoint-preview-candidate)), así que otras poses provienen una persona, una importación, RESTO, *MCP o el *SDK |
| 2#D caminos | sí | Ninguna tarea de entrenador: un camino alimenta nada | *`tusimple`, *`culane`, *`curvelanes`, *`bdd100k-lane`, *`openlane-2d` (cada cual una prueba-lector local del diseño publicado; ninguno es una herramienta de camino ) | Condicional | *`tests/formats/test_lanes.py`, *`tests/formats/test_lane_readers.py`, *`tests/formats/test_openlane_import.py`, *`tests/formats/test_lane_correction_export.py`, *`tests/formats/test_lane_correction_workflow.py`, *`frontend/app/e2e/polyline.spec.ts`, *`frontend/app/e2e/lane-editing.spec.ts` | Uno *importer para cinco exportadores. Ningún modelo de inferencia propone caminos: ningún punto de asistencia revisado está admitido ([*candidates](architecture/backend/model-admission.md#lane-detection-candidates)). El *`tusimple` escritor *resamples caminos a filas fijas. El *`openlane-2d` el escritor sigue río arriba *OpenLane  diseño, comprobado por una prueba-lector local que *parses lo tan río arriba  2D evaluación , y no *BDD100K o *OpenLane la herramienta ha leído cualquier exportación de camino. Sólo *`openlane-2d` lleva por-visibilidad de vértice, como 0 para *occluded y 1 *otherwise: un *`unlabeled` el vértice está escrito 1 e informado tan *`unjudged_vertices` en *`uncarried`, el cual necesita consentimiento, y un camino que graba ninguna visibilidad está escrita todo  1 y nombrado en *`format_notes`; *`tusimple`, *`culane`, *`curvelanes` y *`bdd100k-lane` lo cae e informarlo tan *`vertex_visibility`, el cual necesita consentimiento. *`tusimple` Residuos un camino cuyo *Y pliega atrás y *`culane` dos caminos en uno enmascaran #hueco. El navegador corrige un camino por #panel (el vértice edita, ruptura, une, suavizando) así como por arrastrar |
| 3#D caminos | ninguna | Ninguna tarea de entrenador | ninguno | Condicional | *`tests/kernel/test_polyline_3d.py`, *`frontend/app/e2e/pointCloud.spec.ts` | Un genérico 3D ruta, no una tarea de camino: ningún camino-concreto 3D formato o modelo de categoría existe, y *`kitti` informes la ruta cayó |
| El vídeo que sigue | sí | Ninguna tarea de entrenador | *`mot` (*`motmetrics` cargas y puntúa la exportación; una prueba-lector local del *MOTChallenge diseño), *`cvat-video` (prueba-lector local de *CVAT para vídeo 1.1) | Estable | *`tests/formats/test_mot.py`, *`tests/formats/test_mot_motmetrics.py`, *`tests/kernel/test_track_service.py`, *`tests/kernel/test_tracking_association.py`, *`tests/inference/test_track_proposals.py`, *`tests/formats/test_openlane_tracks.py`, *`frontend/app/e2e/tracks.spec.ts`, *`frontend/app/e2e/trackTimeline.spec.ts` | *`mot` lleva cajas sólo. *`openlane-2d` Escribe pistas de camino como el entero de cada segmento *`track_id` y les lee atrás, comprobado por un viaje de ronda sólo. La máscara que sigue (*MOTS) no es apoyado: el récord de decisión dice que espera en *raster Punto |
| de máscaras-nube 3D *cuboids | sí | Ninguna tarea de entrenador | *`kitti` encima importación (una prueba-proyección local del *devkit  convenciones) y encima exportación (una prueba-local *parser del escrito archiva); tampoco es el *devkit  el código propio | Condicional | *`tests/formats/test_kitti_import.py`, *`tests/formats/test_kitti_independent_reader.py`, *`tests/kernel/test_point_cloud_budget_invariance.py`, *`tests/kernel/test_point_cloud_parser_matrix.py`, *`tests/formats/test_nuscenes_import.py`, *`frontend/app/e2e/pointCloud.spec.ts` | *`test_kitti_independent_reader.py` *parses el exportado *`velodyne`, *`label_2` y *`calib` limas a mano con *`struct` y no *`kitti` código, y mano de controles-cámara computado-enmarcar *`location`, *`h w l` y *`rotation_y` para *yaw 0, *pi/2, un negativo *yaw y un envolviendo *yaw (1 *micrometre, 1 *microradian), y el *placeholder calibración, cero 2D caja, truncamiento 0 y oclusión 3.  Está escrito del publicó convenciones, no el oficiales *devkit  código o un tercer-fiesta *loader, así que un *misreading compartido con su autor no es cogido. Un presupuesto de muestreo nunca cambia un almacenado *cuboid o la cuenta de punto del escáner, y el lector  *encodings (*PCD *ascii, binario y *`binary_compressed`; CHAPA *ascii y ambos órdenes de byte) cede los mismos puntos finitos con coordenadas pasaron a través de *unscaled (los metros es la suposición documentada , no algo probado). Evidencia contra real *KITTI y *nuScenes el dato es optar-en y  no corrido en CI. *`nuscenes` Es importación-único. Lleno *nuScenes la fidelidad no es alegada |
| Punto-nube 3D *polylines | no | Ninguna tarea de entrenador | ninguno | Condicional | *`tests/kernel/test_polyline_3d.py`, *`frontend/app/e2e/pointCloud.spec.ts` | Ningún formato lee o lo escribe |
| imagen Calibrada 3D *cuboids | no | Ninguna tarea de entrenador | ninguno | Condicional | *`tests/kernel/test_cuboid_3d.py`, *`tests/server/test_cuboid_3d_routes.py`, *`frontend/app/e2e/overlay3d.spec.ts` | Escrito a través de RESTO, *MCP o el *SDK. Tampoco el navegador ni cualquier formato les crea |
| Profundidad | ningún | *`depth` en el *`yolo26-depth` objetivo, llevado tan mapas de profundidad por el *`yolo-depth` formato; *`depth-tiff` y *`kitti-depth` es objetivos de sus formatos propios, sin tarea de entrenador | *`ultralytics` (su *`DepthDataset` lee cada *`yolo-depth` mapa atrás como el almacenó metros, y su entrenador entrena *YOLO26 profundidad una época en la exportación); *`depth-tiff`, *`kitti-depth`, *`yolo-depth` (cada cual también una prueba-lector local: un *TIFF *parser sobre *`struct`, un *PNG descodificador sobre *`zlib`, un *NPY encabezamiento y lector de byte, ninguno utilizando Almohada o *numpy) | Condicional | *`tests/formats/test_depth_formats.py`, *`tests/formats/test_ultralytics_roundtrip.py`, *`tests/formats/test_ultralytics_train_smoke.py`, *`tests/kernel/test_depth.py`, *`tests/kernel/test_depth_augmentation.py`, *`tests/kernel/test_depth_end_to_end.py`, *`tests/inference/test_depth_estimation.py`, *`tests/inference/test_tipsv2_depth.py`, *`tests/server/test_depth_routes.py`, *`tests/cli/test_depth_commands.py`, *`tests/mcp/test_depth_tools.py`, *`frontend/app/e2e/depth.spec.ts` | [*Decided](architecture/decisions/a-depth-map-is-a-per-asset-raster-not-an-annotation.md) como uno métrico *z-profundidad *raster por ventaja de imagen, adosado a través de RESTO, el CLI, *MCP, el *SDK o una importación, o estimó allí por el modelo admitido, *TIPSv2 *B/14 *DPT, cuyo mapa es el modelo   estimación, no una medida, y lo nombra como su fuente; las vistas de navegador y saca un mapa pero tampoco adosa ni estima uno. Un mapa por ventaja. *`kitti-depth` *quantises Hasta dentro 1/512 *m y pide consentimiento. *`yolo-depth` Es exacto, tiene no *importer, y está entrenado encima para una época sólo, un humo y no una reclamación de calidad; *Ultralytics cuentas 0.001 *m o menos como ninguna medida y puntúa distancias únicas debajo 100 *m a no ser que *`max_depth` está puesto |
| Regiones de texto (*OCR marcaje) | ninguna | Ninguna tarea de entrenador: ningún objetivo lista una tarea de reconocimiento. *`icdar2015` Es un formato de su propio, sin objetivo de entrenador | *`icdar2015` (una prueba-ruptura local de cada tierra-fila de verdad a ocho enteros y el resto de la línea, no el *ICDAR guiones de evaluación) | Condicionales | *`tests/formats/test_icdar.py`, *`tests/kernel/test_text_region.py`, *`tests/kernel/test_text_export_consent.py`, *`tests/kernel/test_text_region_augmentation.py`, *`tests/surfaces/test_text_region_parity.py`, *`tests/surfaces/test_text_export_parity.py`, *`tests/surfaces/test_text_import_parity.py`, *`tests/surfaces/test_text_augmentation_parity.py`, *`tests/inference/test_text_recognition.py` | [*Decided](architecture/decisions/a-transcription-is-an-attribute-of-a-text-region.md) como atributo de serie de la transcripción de un existiendo 2D región. *`icdar2015` Es disipado y pide consentimiento cuándo una región aguanta leer orden, otro atributo o la transcripción de una región ilegible:  escribe píxeles enteros, cuatro esquinas y ninguno de aquellos, y no ha sido leído por el *ICDAR guiones de evaluación. Un *legibility el atributo tiene que ser booleano; un seleccionar está rechazado. Los señalamientos están escritos a través de un *schema lima encima RESTO, el CLI, *MCP o el *SDK, y sacó la misma manera. Ningún punto de asistencia de reconocimiento está admitido, así que la transcripción está escrita o importado, nunca sugerido por un modelo |

### Mínimo completo *workflow para cada tarea Estable

Cada inicios de ruta de un construidos *fixture, fines en una exportación, y está leído atrás por el
lector independiente. La prueba nombrada es el  aquello lo corre.

| Prueba | de | Ruta de la tarea |
| --- | --- | --- |
| Clasificación, solo y *multi-ventajas | de Etiqueta de la #sello, publica, exportación para un *YOLO clasifica objetivo, carga el árbol de clase con *`ultralytics` | *`tests/formats/test_ultralytics_roundtrip.py::test_ultralytics_reads_the_class_tree_a_tags_only_release_becomes` |
| *Bounding-Importación de | detección de las cajas o cajas de sorteo, publica, exportación *`coco`, carga cada pliegue con *`pycocotools` | *`tests/formats/test_coco_smoke.py::test_pycocotools_loads_every_fold_and_resolves_every_category` |
| Importación de | segmentación del Caso o polígonos de sorteo o máscaras, publica, exportación *`coco`, descodificarles con *`pycocotools` | *`tests/formats/test_coco_smoke.py::test_pycocotools_decodes_an_exported_mask_pixel_for_pixel` |
| *Keypoints e importación | de pose *`coco` o *`ultralytics` *keypoints, publica, exportación *`coco`, les puntúa con *`COCOeval` | *`tests/formats/test_coco_smoke.py::test_cocoeval_scores_the_keypoints_against_themselves_perfectly` |
| el vídeo que sigue | Importación un *MOTChallenge secuencia, publica, exportación *`mot`, *parse el diseño con un lector que no es el *plugin | *`tests/formats/test_mot.py::test_an_export_is_a_mot_layout_an_independent_reader_takes` |

El *`pycocotools`, *`ultralytics` y *`motmetrics` las pruebas corridas en CI  *`format-smoke` trabajo, el cual
instala el *`coco`, *`yolo` y *`mot` grupos de dependencia. Localmente ellos *skip sin ellos; en CI un *skip es un error.

El *`ultralytics` la evidencia entra dos profundidades, y la matriz de verificación les nombra aparte:
el lector *`ultralytics` **cargas** una exportación, y el lector *`ultralytics trainer` **trenes** encima
lo. El humo entrenado corre una época en *CPU en una medida de imagen minúscula, de un modelo construido de su *yaml
*config, en un *handful de generó cuadros, con *`YOLO_OFFLINE` el conjunto y la red hicieron para fallar.
 Asoma el diseño exportado sobrevive el *dataloader, la pérdida y el *validator con valores
finitos. No afirma ninguna exactitud. Detecta, segmento, pose, *`yolo-obb` y *`classification-dir` está
entrenado; el *`ultralytics` clasifica el árbol está cargado sólo.

Siguiendo y los caminos tienen una clase diferente de evidencia. *`motmetrics` Es un tercer-biblioteca de fiesta: su
*loader *parses un *`mot` exportación como *MOT15 2D, y su acumulador puntúa la exportación contra la
secuencia  estuvo importado de, *MOTA y *IDF1 1.0 sin cambio de identidad, y dos cambios cuándo dos
identidades son *swapped encima uno enmarca. El *IoU las distancias están computadas en la prueba, porque
*`motmetrics` 1.4.0  *`iou_matrix` llamadas *`np.asfarray`, el cual *NumPy 2 sacó. Un marcador de una exportación
contra su fuente propia es un control de consistencia, no un rastreador *benchmark, y el *MOTChallenge
*devkit ha no leer una exportación. El cinco 2D camino los exportadores están leídos por prueba-los
lectores locales escritos de cada formato está publicado diseño , comprobando cuenta de camino, a la izquierda-a-orden derecho,
coordenadas y categoría *ids contra los caminos la emisión estuvo construida de. Para *`tusimple` la prueba
también puntúa la exportación con un *re-implementación del *benchmark  fórmula de exactitud. Estos lectores
no son tercer-herramientas de fiesta y no utiliza el *datasets' código propio. El *`openlane-2d` lector *parses un
documento tan río arriba *OpenLane  2D evaluación , *`uv` como *`[[u...], [v...]]`.

[Cada tarea, fin a *end](examples.md#every-task-end-to-end) paseos cada tarea requerida, Condicional
unos incluidos, de medios de comunicación generados a través de reseña, *curation, una ruptura agrupada y un *preflight a una
exportación que un lector otro que *VisionSet  *importer consume, y dice qué lectores son
tercer-la fiesta y cuál son el ejemplo  propio.

***Panoptic, imagen calibrada 3D, 3#D caminos, *MOTS, profundidad y lleno *nuScenes la fidelidad** está alegada
para ninguna tarea encima. Cada cual necesita tarea-evidencia concreta, no una inferencia de una geometría, un formato
o un nombre de modelo.

## Superficies

El navegador, RESTO, CLI y *MCP es clientes delgados de uno *SDK.  Difieren donde el transporte o
la persona en el otro fin hace un paso sin sentido, y aquellas diferencias están listadas en
[*surfaces](surfaces.md). Esta mesa mantiene los una emisión tendría que nombrar.

| Capacidad | *SDK | RESTO | CLI | *MCP | Estado | de Navegador | Por qué | dueño de Validación |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Importar un clip de vídeo | sí | sí | sí | sí | sí | Condicional | El navegador descodifica localmente; las otras superficies descodifican con un instalados *FFmpeg 6.1 o más nuevos y residuos con *`VIDEO_DECODER_UNAVAILABLE` sin él | *`tests/server/test_video_imports.py`, *`tests/server/test_video_ingests.py`, *`tests/kernel/test_video_ingest_service.py`, *`tests/cli/test_ingest_commands.py`, *`tests/mcp/test_ingest_tools.py`, *`frontend/app/cycle/video-import.spec.ts` |
| Importación un *labeled *dataset | sí | ningún | sí | sí | ningún | Intencionadamente asimétrico | El *importer lee un directorio en la máquina del servidor, y una ruta que toma una ruta sería una lima arbitraria  lee | *`tests/cli/test_import_commands.py`, *`tests/mcp/test_import_tools.py` |
| Carga medios de comunicación | ningún | sí | ningún | ningún | sí | Intencionadamente asimétricos | El *SDK registros y *ingests un directorio; escenificando cargó los bytes es la ruta de RESTO   trabajo, y *`ingest` en el CLI y *MCP lee un directorio o una lima de vídeo por ruta en cambio | *`tests/server/test_uploads.py` |
| Crea y editar anotaciones | sí | sí | sí | sí | sí | Estables | El CLI escribe de un *JSON *payload a través del mismo servicio; *unattended #sello de modelo pasan por *`pre-label` | *`tests/mcp/test_annotation_tools.py`, *`tests/server/test_annotations.py`, *`tests/cli/test_annotation_commands.py` |
| calibración de Cámara | sí | sí | sí | sí | ningún | Intencionadamente asimétrico | Ninguna pantalla existe para él | *`tests/server/test_calibration.py`, *`tests/cli/test_calibration_commands.py` |
| Punto-sugerencia de clic | sí | sí | ningún | ningún | sí | Intencionadamente asimétrico | Un gesto interactivo | *`tests/server/test_suggest.py` |
| detección de Clase encima una imagen | sí | sí | ningún | ningún | sí | Intencionadamente asimétrico | el preestreno del editor, gusta sugerencia de punto; *pre-el marcaje es la ruta de lote  | *`tests/server/test_detect.py` |
| Crear un *workspace, menta un *token | sí | ningún | sí | ningún | ningún | Intencionadamente asimétrico |  obran en las limas de esta máquina y *credentials | *`tests/cli/test_init.py`, *`tests/cli/test_tokens.py` |

El *SDK la columna significa un *kernel el servicio existe para el paso. No es por separado ejercitado en
cada fila.

## #Programa y *runtimes

| Fuente | de | Estado del elemento |
| --- | --- | --- |
| Pitón, el intérprete la prueba llena *suite carreras en | Estables | El *`python` trabajo en *`.github/workflows/ci.yml` clava ninguno:  corre el intérprete *`uv` selecciona para el entorno cerrado, y cuál aquello es *`unverified` |
| Pitón 3.11 a 3.14, otros intérpretes | Condicionales | *`pyproject.toml`: *`requires-python` es *`>=3.11` y el *classifiers lista 3.11 a 3.15. Estos cogen las pruebas de embalaje sólo, más el humo de seguir encima 3.11 y 3.14. Las pruebas de servidor no son correr encima les:  chocan en *CPython 3.14 *teardown, una nota en *`ci.yml` |
| Pitón 3.15 | Condicional | Declarado en el *classifiers y construido e instalado en CI  matriz de rueda, sin otro trabajo encima lo; el *`mlflow` el extra no instala encima él todavía. El *README las placas lolistan |
| Linux | Estable | Cada CI trabajo corre *`ubuntu-latest` |
| *macOS y Ventanas, el producto de base | *Unverified | La ruedadePitón pura no es sabida para fallar allí, pero #ninguno #CI carreras de trabajo en cualquier (la matriz de rueda lista *`ubuntu-latest` único) y ninguna instalación estuvo observada. Un 0.3.1 limitación, no una reclamación de apoyo |
| Linux *arm64 y otro no-*x86_64 hardware | *Unverified | Cada observación era encima Linux *x86_64. Un 0.3.1 limitación, no una reclamación de apoyo |
| modelos Locales en *macOS *Intel (*x86_64) | *Unsupported | El *runtime no es instalado allí y un modelo local está rechazado con *`UNSUPPORTED_PLATFORM`; una linterna más vieja que 2.10 está rechazado con *`INFERENCE_SECURITY_RESTRICTED`. Uso una conexión de HTTP a un modelo sirvió en otro lugar. Ve [inferencia local por *platform](#local-inference-by-platform) |
| Agente *plugin lanzador en Ventanas | *Unsupported | Una limitacióndistinta, sabida: las Ventanas de residuos del lanzador por diseño (salida 2), así que ningún *plugin inicios allí cualquier cosa el estado del producto de base. *macOS Es *unverified para el *plugin, y cruz-#programa *plugin *conformance CI no es Claude |
| proporcionado Código, Códice CLI y *Gemini CLI *plugins | Linux | Condicional *x86_64 sólo, instalado y empezado a través de cada cliente con un modelo de colilla local o un *MCP cliente, nunca un modelo real; *Gemini instala del archivo de emisión y su rutadeemisión publicada es *unrun. [Agente *plugins](../../agent-plugins/README.md#install) |
| *Copilot #Cli *plugin | *Unverified | Instala de la lima de mercado de Código de Claude con sus destrezas; si los inicios de servidor y contesta una llamada de herramienta no fue observada. [Agente *plugins](../../agent-plugins/README.md#copilot-cli) |
| *Hashed instala cerradura | *Unsupported | El *plugin el lanzador clava *`visionset` sólo y deja su clausura de dependencia *unhashed, por decisión, y no *hashed cerradura de los barcos de clausura para 0.3.1; ve [el agente *plugin *launcher](security.md#agent-plugin-launcher) |
| Nodo 24 | Estable | *`.nvmrc` y el CI *frontend Establo |
| de | Cromo de los trabajos | El navegador único #CI paseos: la aplicación, ciclo, medios de comunicación y navegador-inferencia *suites carrera en Cromo |
| *Firefox y Safari | *Unverified | Ningún CI *suite paseos tampoco. Importación de vídeo necesita *WebCodecs, *`OffscreenCanvas` y trabajadores de módulo, y rechaza un navegador sin ellos ([*ingest](ingest.md#in-the-browser)) |
| *WebCodecs importación de vídeo | Estable | *`frontend/media/browser/inspect.spec.ts` y *`frontend/app/cycle/video-import.spec.ts`, en Cromo; el *codecs disponible depender en el navegador y #programa |
| inferencia Local en *`cpu` | Condicional | El *`inference-smoke` linterna de carreras del trabajo en *cpu, con estand-en modelos y no pase de delantero real. Liberó los puntos de asistencia de cada familia están corridos encima demanda, exteriores CI: [real *inference](inference.md#real-inference-on-demand) |
| inferencia Local en *`cuda` | *Unverified | El corredor tiene no *GPU. Elección de aparato y la negativa de un aparato ausente está probada contra una colilla: *`tests/inference/test_device.py`. Más temprano encima-carreras de demanda, *fp32 encima dos *GPUs (*`cuda` y *`cuda:1`), *predate el *runtime puerta y es exterior CI: [real *inference](inference.md#real-inference-on-demand). Evidencia para el *default-instalar *runtime en real *CUDA: una máquina de desarrollador, alcance estrecho (ve [inferencia local por *platform](#local-inference-by-platform)) |
| inferencia Local en *`mps` | *Unverified | Ningún *macOS corredor y no *GPU. Elección de aparato y la negativa de un aparato ausente está probada contra una colilla: *`tests/inference/test_device.py` |
| Inferencia local *runtime, *default instala | Condicional | Un *default dependencia de la distribución con un marcador de #programa *allowlist (*`pyproject.toml`); el *`inference-smoke` el trabajo lo instala encima Linux *x86_64 *CPU sólo, y cada otra #programa en [la #programa *table](#local-inference-by-platform) es *unverified, limitado o *unsupported, incluyendo #programa donde el lo instalar falla. El *`local-inference` el extra es un alias vacío  |
| *`mlflow` extra | Condicional | *`pyproject.toml` requiere *`mlflow-skinny>=3.18.0`; *`uv.lock` y el Componer imagen de servidor es en 3.18.2, y el *`tracking-smoke` el trabajo corre el extra encima Pitón 3.11 y 3.14. No otro cliente o versión de servidor está corrido en CI; ve [*tracking](tracking.md#turning-it-on) |
| inferencia de Navegador | Condicional | Un *frontend envase, no un *pip extra: *`@visionset/browser-inference`, verificado en Cromo por *`frontend/browser-inference/browser/efficientSam.spec.ts`.  Corre un modelo, *EfficientSAM-*Ti. *WebAssembly Y *WebGPU era cada corrido contra la remisión encima demanda (*WebGPU encima uno *NVIDIA adaptador en Cromo; [*evidence](inference.md#browser-execution-evidence)), y tampoco carreras en CI |

## Inferencia local por #programa

De 0.2.0 la inferencia *runtime instala por *default *wherever un soportado *stack existe, y está
rechazado con un error escrito en otro lugar ([el *decision](architecture/decisions/local-inference-ships-by-default-and-is-assessed-before-it-runs.md)).
Esta mesa utiliza cuatro #sello, los cuales son aproximadamente *evidencia*, no *intent:

| Significado | de #sello |
| --- | --- |
| verificó | Corrido en aquella #programa, y el resultado está grabado aquí |
| limitó | Obras, con un constreñimiento declarado que cambios lo que el usuario coge |
| *unsupported | Ningún *runtime es instalado y la negativa está escrita. No un bug |
| *unverified | El instalar resuelve, o la ruta de código existe, pero nadie lo corrió encima que hardware |

| La #programa | Etiqueta | Qué es cierto |
| --- | --- | --- |
| Linux *x86_64, *CPU | limitado | El *`inference-smoke` el trabajo instala y carga la cerradura  *runtime en *CPU, pero estand de carreras-en modelos sin pase de delantero real, así que ninguna inferencia real está verificada en CI. Pases de delantero real son encima demanda ([reales *inference](inference.md#real-inference-on-demand)). El *PyPI fardo de ruedas *CUDA: sobre un 3 *GB descarga y 5.5 *GB Linux |
| instalado *x86_64, *CUDA | verificado (alcance limitado) | La rueda construida instalada a una Pitón fresca 3.12 *venv linterna resuelta 2.15.0+*cu132, *torchvision 0.29.2 y transformadores 5.24.1, y *`pip check` era limpio. Un SAM real punto-sugerencia puntual con *`--device cuda` (*fp16, *SlimSAM) corrió encima uno *RTX 4070 y regresó un polígono; un ausente *`cuda:7` y *`mps` estuvo rechazado tan *`INFERENCE_DEVICE_UNAVAILABLE` a través del CLI, *MCP y RESTO sin escribe. No ejercitado: texto-detección puntual (*Grounding DINO), el segundo *GPU, otras #motor. Una máquina de desarrollador, no CI |
| Linux *aarch64 | *unverified | Las ruedas existen en *PyPI y la cerradura resuelve; el *runtime nunca fue instalado o corrido en *aarch64 Ventanas |
| de hardware *AMD64 | limitados | *PyPI  la linterna es *CPU-único, así que un sencillo *`pip install visionset` coge el *CPU *runtime. *CUDA Toma linterna y *torchvision de un *PyTorch *CUDA índice primero, entonces *`pip install visionset` ([*recipe](install.md#cuda-on-windows)); aquella receta estuvo comprobada por resolución sólo. Nada estuvo corrido en Ventanas, así que ambos el *CPU y el *CUDA la ruta es *unverified encima hardware |
| *macOS *arm64 (Silicio de Apple) | *unverified | El instalar resuelve, y *`mps` es un aparato reconocido. *VisionSet Conjuntos *`PYTORCH_ENABLE_MPS_FALLBACK=1` en importar a no ser que  lo pusiste (*`0` marcas un *unimplemented operador de Metal cria); con él tales unas carreras de operador en el *CPU dentro de un corridos que estancias en *`mps`. Ningún *macOS el corredor o el hardware corrieron cualquiera de este, y el *resolver puede escoger una linterna más vieja que Linux (2.11.0 en *macOS más viejo que 14) debido al *macOS objetivo de rueda |
| *macOS *Intel (*x86_64) | *unsupported | No *runtime está instalado. *PyTorch  último *Intel la complexión es 2.2.2, el cual lleva sabido *advisories en el modelo que carga;  está rechazado como *`INFERENCE_SECURITY_RESTRICTED` y no embarcado. Ningún *Intel el hardware validó el alternativo cualesquier |
| Ventanas *ARM64, *PyPy | *unsupported | la base instala sólo; *`UNSUPPORTED_PLATFORM` para un modelo local |
| *musl Linux (*x86_64, *aarch64), *glibc más viejo que 2.28, 32-mordió Pitón encima 64-mordió Ventanas | *unsupported | El instalar falla, no el *runtime: el partido de marcadores, ninguna rueda de linterna en o por encima del piso existe y ningún marcador puede nombrar estas #programa, tan *`pip install visionset` parones sin distribución de emparejar. Libre-roscado *CPython no es en esta fila: el *resolver encuentra una rueda para él. Con *uv, un *override aquello saca el *runtime los envases instala el producto de base ([*install](install.md#running-a-model-on-this-machine)). Nada estuvo corrido en estas #programa |

En cada fila, marcaje manual, el *SDK, RESTO, CLI y *MCP operaciones que necesidad ningún modelo, conexiones
de HTTP y el en-modelo de navegador no depende en el *runtime. Un pedido *`cuda` o *`mps`
que las carencias de máquina está rechazada, nunca reemplazados por el *CPU.

## No apoyado en 0.3.1

Cada elemento abajo tiene ninguna implementación detrás lo. Una petición para una está rechazada o no ofrecido; ninguno
es un vacío  una bandera cierra.

- **Inferenciadecajas orientadas automática.** Ninguna #motor ofrece una tarea que productos *`obb`, y ningún
  punto de asistenciadecajas orientadas está admitido ([*candidates](architecture/backend/model-admission.md#oriented-box-detection-candidates)). Dibujo y editando orientó las cajas se mantiene.
- **Detección de camino automático.** Ninguna #motor produce *`polyline`, y ningún punto de asistencia de camino está admitido
  ([*candidates](architecture/backend/model-admission.md#lane-detection-candidates)). Los caminos están dibujados, importados o escritos a través de RESTO, *MCP o el *SDK.
- ***Panoptic Inferencia.** Ninguna #motor contesta un *panoptic tarea. El *panoptic los puntos de asistencia revisaron llevar
  ninguna cosa o mapa de material ([*review](architecture/backend/model-admission.md#mask2former-candidates)), y el pincel de navegador rechaza *panoptic pintura.
- **Punto automático-la nube que sigue.** Asociación de detección lee píxeles, así que un punto-secuencia de nube
  está rechazada con *`UNSUPPORTED_MEDIA`. Las pistas en una secuencia de escáner están hechas a mano.
- ***Temporal Propagación de máscara como seguir modo.** *`mask_propagation` Está rechazado con
  *`TRACKING_MODE_UNSUPPORTED` en cada superficie y asomado *withheld en el navegador
  ([*why](architecture/backend/inference.md#video)). Llevando *keyframes a través de carreras de marcos en el
  cuatro SAM 2.1 puntos de asistencia admitieron para él ([propagando de *keyframes](annotations.md#propagating-from-keyframes)).
- **Cualquier modelo de navegador otro que *EfficientSAM-*Ti**, y *EfficientSAM-*Ti no es un modelo comisariado:
  su ejecución está verificada en Cromo en *WebAssembly y *WebGPU ([*evidence](inference.md#browser-execution-evidence)), pero su admisión es pendiente, así que
   es una descarga explícita  que espectáculos el veredicto. Las otras entradas de registro son experimentales
  y no ofrecidos ([*status](inference.md#browser-models-and-their-status)). Ninguna pose, detección, clasificación o
  carreras de modelo semántico en el navegador.
- **SAM 3 como un modelo ofrecido.** El punto de asistencia está negado admisión  (pesos bajo el SAM Licencia)
  y es listó inutilizado con su razón; una conexión alguien ya hecho mantiene obrar
  ([*verdicts](architecture/backend/model-admission.md#verdicts-recorded-today)).
- **Valoración de profundidad más allá uno modelo interior, o en el navegador.** *`Task.DEPTH` Está ofrecido sólo
  para un punto de asistencia comisariado admitió tan métrico, y uno es, *TIPSv2 *B/14 *DPT, entrenado *indoors y
Contestando dentro 10 *m ([profundidad *candidates](architecture/backend/model-admission.md#depth-candidates)).
  Ningún modelo métrico exterior, ningún relativo o *inverse profundidad, ninguna profundidad *pre-la #sello y ninguna estimación
  de navegador existen; un objetivo de entrenador lista *`depth`, *`yolo26-depth`, y una ventaja lleva un
  mapa, no muchos.
- **Modelo-transcripción asistida y un entrenador de reconocimiento.** *`text_recognize` Es una tarea definida
  y clase puntual, y una carrera de reconocimiento escribe al atributo de transcripción de una clase de texto, pero
  ningún punto de asistencia de reconocimiento está admitido, así que ninguna conexión está ofrecida lo. Ningún objetivo de entrenador lista una
  tarea de reconocimiento, así que ninguna exportación está ofrecida para entrenar un.
- ***ICDAR Evaluación contra una exportación.** El *ICDAR guiones de evaluación no han sido corridos en un
  *`icdar2015` exportación. Un *legibility el atributo tiene que ser un booleano: un selecciona no puede decir qué opción
  significa ilegible.
- **Designando una transcripción en el navegador.** El *schema el editor tiene ningún control para designar una
  transcripción o para sacar un señalamiento; ambos están hechos por un *schema lima a través de RESTO, el CLI,
  *MCP o el *SDK. El *annotator edita la transcripción una vez una clase designa un
  ([Texto *regions](schemas.md#text-regions)).
- **3#D caminos como tarea y lleno *nuScenes fidelidad**, como el [evidencia *table](#evidence-and-status) estados.

### Qué cada cual respuestas de punto de asistencia admitido

Leído de las #motor' declarados ofrece. Un modo de seguir es un *workflow sobre un *`detect` oferta, no una
oferta, así que un modelo listado para *`detect` no es así alegado para seguir.

| Tarea | de puntos de asistencia, puntual, respuesta |
| --- | --- |
| *SlimSAM-uniforme-77; SAM 2.1 *Hiera minúsculo, pequeño, base-plus, grande | *`segment` de *`point_suggest` y de *`box_suggest`, en polígonos; *`detect` de *`point_suggest`, en cajas. Interactivo sólo: residuos *pre-marcaje |
| SAM 3 (negado) | *`segment` y *`detect` de *`point_suggest` |
| *Grounding DINO minúsculo, base | *`detect` de *`text_detect`, en cajas |
| *OWLv2 base *ensemble, BÚHO-*ViT base *patch32 | *`detect` de *`text_detect`, en cajas |
| *RF-*DETR *nano, pequeños, medio, grande | *`detect` de *`class_list` (las 80 categorías de COCO), en cajas |
| *RF-*DETR-*Seg *nano a 2*XLarge | *`segment` de *`class_list` (las 80 categorías de COCO), en máscaras |
| D-FINOS pequeños, medio, grande, *xlarge (COCO) | *`detect` de *`class_list` (las 80 categorías de COCO), en cajas |
| *SigLIP 2 base *patch16-224 | *`classify` de *`text_detect`, en etiquetasdeimagen entera |
| *UperNet *ConvNeXt minúsculos, base | *`semantic` de *`class_list` (*ADE20K  150 categorías), en máscaras |
| *RTMPose-*m COCO 256*x192 | *`pose` de *`box_suggest`, en COCO  17 *keypoints, detrás de un detector, como propuesta |
| *EfficientSAM-*Ti, en el navegador | *`segment` de *`point_suggest`, en máscaras; admisión pendiente |

El *RTMPose-*m la entrada es este proyecto   *ONNX conversión. Su *backbone era *pre-entrenado en *AI *Challenger
así como COCO, y *AI *Challenger  los plazos no podrían ser leídos; aquello es un apellido  *caveat grabado
junto al veredicto admitido, no un bloque ([*lineage](limitations.md#models), [*admission](architecture/backend/model-admission.md#verdicts-recorded-today)).

## Congelaciones de alcance y *deferrals

Fuera del alcance obligatorio de 0.1.0 y 0.2.0, como puesto por épica #1310 y llevó adelante por #1711. Excepto
*dataset *embeddings, ninguno es parte  de 0.3.0 o 0.3.1 tampoco:

- *ROS 2 y *MCAP
- sincronizado *multisensor dato
- *VLA, *LeRobot y *RLDS formatos
- modelos de fundación nueva
- *embeddings
- adelantó 3D segmentación

Estos no son obra futura aprobada: ningún *maintainer les ha planificado. [*Limitations](limitations.md)
Nombres cuatro de ellos tan posibles obra futura. Modelos de fundación nueva son fuera del alcance obligatorio
y no es nombrado allí, y *dataset *embeddings ha embarcado desde entonces
([apoyo *tiers](surfaces.md#support-tiers)).

## *Maintainer Decisiones

Decidido encima 2026-12-01, para versión matricial 2 y 0.1.0. 0.2.0 llevó cada decisión adelante
sin cambios, y tan hacer 0.3.0 y el 0.3.1 candidato; si  está es parte del *maintainer es va/no-ir. Asunto #1311 requiere un documentado *maintainer decisión
para cualquier omisión del requerido *baseline, y el vacío de evidencia es lo que  cada decisión pesó.

### *Baseline Las tareas ratificaron tan Condicionales

Estos cuatro requirió *baseline las tareas embarcan tan Condicionales, no Estables. Su estancia de
vacíos de la evidencia como la limitación documentada en el [evidencia *table](#evidence-and-status). Un lector nuevo o
una herramienta nueva cambia el vacío, y los movimientos de estado sólo por una decisión más tardía.

| Vacío | de | Evidencia de Estado de elemento |
| --- | --- | --- |
| Orientó cajas como Condicionales para 0.1.0 | Ratificado | En ratificación ningún lector independiente de *`dota` la salida existió; *`ultralytics`' *DOTA el convertidor ahora lo lee (#1322), pero no el *DOTA *devkit. *`yolo-obb` Está entrenado para una época por *`ultralytics`, el cual es un humo  y no evidencia de calidad |
| segmentación Semántica como Condicional para 0.1.0 | Ratificó | El lector independiente único es una prueba -local *PNG descodificador sobre *VisionSet  diseño propio. Las pinturas de pincel del navegador, borra y máscaras de reseñas; el vacío es el lector , no el *authoring ruta |
| 2#D caminos como Condicionales para 0.1.0 | Ratificó | Cada formato de camino tiene una prueba-lector local y ninguno un tercer-herramienta de fiesta; uno *importer para cinco exportadores. El *`openlane-2d` *`uv` vacío de diseño nombrado en la ratificación está cerrada (#365) |
| Punto-nube 3D *cuboids como Condicional para 0.1.0 | Ratificó | El lector independiente del *`kitti` la exportación es prueba -*authored del publicó convenciones, no el oficiales *devkit  código o un tercer-fiesta *loader; evidenciadedatos reales es optar-en y  no corrido en CI |

### Obra futura aprobada

Tres *P2 los elementos son *deferred pasado 0.1.0.  Son *unsupported hoy, aceptados como obra más tardía, y
declaró públicamente en [*Limitations](limitations.md#possible-future-work). La aprobación planifica nada
y promete ninguna emisión.

| Estado | de elemento | Declarado en |
| --- | --- | --- |
| *MixUp, *CutMix y Copia-Paté (#1251) | Aprobó obra futura | [*Limitations](limitations.md#possible-future-work); [diseño *gate](architecture/decisions/an-augmentation-is-a-registered-version.md#amendment-mixup-cutmix-and-copy-paste) |
| Adelantado geométrico *augmentation bandas (#1252) | Aprobó obra futura | [*Limitations](limitations.md#possible-future-work) |
| *Plugin sumisiones de directorio (#1269) | Aprobó obra futura | [*Limitations](limitations.md#possible-future-work) |

## Cómo las estancias matriciales sinceras

[*`tests/formats/test_support_matrix_doc.py`](../../tests/formats/test_support_matrix_doc.py)
Lee las mesas de esta página y falla cuando:

- Una prueba, función de prueba o fin-a-acabar *spec  cita no existe, o una ruta citada es un
  directorio ;
- un formato nombrado en una Importación o celda de Exportación no es en *`verification.json`, carece de que dirección,
  o no lleva una geometría los usos de tarea (para profundidad, un *plugin aquello no lee o escribir mapas
  de profundidad), o una celda es tampoco *`None` ni una lista de formatos;
- un *`None` la celda sienta junto a un formato que lleva la tarea en la modalidad de la tarea;
- un estado no es uno las marcas de mesa de las Categorías como estado, una tarea o fila de #programa tiene ningún dueño
  o fuente, o una fila de superficie tiene un estado desconocido;
- una tarea Estable carece de una exportación, un lector independiente que *`verification.json` récords, o un
  *workflow fila;
- un requerido *baseline la tarea valorada bajo Estable falta de la mesa de decisiones, o su decisión no es Ratificada, o una decisión es todavía marcada como necesitó;
- un aprobado *deferral no es grabado tan Aprobado obra futura, o su asunto falta de la página de limitaciones;
- la versión matricial no es un entero positivo, la cita de decisión no es una cita, o el clavado comete no es un *hash o no es en el repositorio (comprobado sólo en un clon lleno).

La prueba comprueba que la página cita cosas reales. No les corre, y no puede decir
si una reclamación es cierta. Aquello es el candidato de emisión   trabajo: antes de cada *RC, cada fila está
reconciliada contra la complexión, el clavado comete y la versión matricial está adelantada junta, y una
fila cuya evidencia ya no los controles cambia su estado o su límite más que esperando al
pase próximo.
