# Limitaciones y obra futura posible

Qué *VisionSet  no ,  sólo en parte, o no ha sido comprobado encima. La página para leer primero
es el [apoyo *matrix](support-matrix.md):  valora cada tarea de marcaje, superficie y #programa y
nombra la evidencia detrás de cada índice, y  es la lista sola  de qué se mantiene. Esta página
recoge los límites que atajados aquellas filas, de modo que una ausencia lee como frontera declarada
y no como una omisión.

Los índices en la matriz de apoyo estuvieron ratificados por el *maintainer encima 2026-12-01, y cualquier cosa
aquí aquello reafirma uno lleva el mismo estado. Nada en esta página es una promesa.

## Alcance

- **Un local *workspace por servidor.** Un *workspace es un *SQLite base de datos y un directorio de medios de comunicación. Un
  válido *token o sesión de navegador es el entero *workspace, y *multi-inquilino *hosting no es
  apoyado. Ve [*security](security.md#authentication-bind-address-and-cors) y
  [*workspaces](workspaces.md).
- **Dos servidores encima uno *workspace es *unsupported.** Ve [*workspaces](workspaces.md).
- ***VisionSet Prepara dato para entrenar; no entrena.** Un objetivo de formación nombra las tareas
  un entrenador sabe y el diseño  lee. Aquello es un vocabulario , no una capacidad: una exportación
  lleva sólo las geometrías su formato escribe. *VisionSet Marcas ninguna reclamación sobre la exactitud de un
  modelo entrenado en una exportación, y no controla robots u otro hardware.

## Superficies

El navegador, RESTO, el CLI y *MCP difiere a propósito dónde un paso es sin sentido encima uno de ellos:
servidor-vídeo de lado *ingest necesidades *FFmpeg 6.1 o más nuevos instalados,  hay no *dataset importación encima RESTO o en el navegador, y
el CLI no tiene ningún punto-sugerencia de clic o detección de clase. La lista, con la razón y la ruta alrededor de cada, es en
[*surfaces](surfaces.md#intended-limits). Los hallazgos de listas de informe de calidad del navegador pero ninguna
evidencia *ids y no *`target` informe.
Imagen-señales de calidad (empaña, exposición, resolución) está informado por imagen en cada superficie pero el
navegador, cuyo *Analytics la vista les asoma, como el *embedding marcadores abajo, sólo tan histogramas. Un 16-mordió *greyscale *PNG es *clamped a 8 bits más que *scaled, así que su exposición y
*clipping las señales dicen nada aproximadamente lo; ve [imagen *signals](quality.md#image-signals).
*Embedding *outliers Está puntuado en cada superficie pero el navegador, encima como máximo 500 almacenó vectores
por llamada, por *brute fuerza; encima que nada está juzgado, y cada bandera es una señal , nunca un
defecto.  Estuvieron evaluados en dato sintético sólo; ve
[*embedding *outliers](quality.md#embedding-outliers).
*Embedding La unicidad y la representatividad están puntuadas en las mismas superficies y *bounds, con
*uncalibrated *defaults, una semilla-dependiente *clustering y ninguna agrupación por partido o secuencia; ve
[*embedding unicidad y *representativeness](quality.md#embedding-uniqueness-and-representativeness).
El *embedding la proyección es *PCA sólo (ningún *nonlinear método como *UMAP, pendiente una decisión
de dependencia), muestras encima 500 vectores, cubre el *dataset como  está y nunca una emisión, y es un
cuadro de quién 2#D distancias nunca son una semejanza. Los sorteos de navegador él con el *default parámetros
sólo, y no puede crear los vectores  necesita; ve
[*embedding *projection](quality.md#embedding-projection).
El preestrenodesubconjunto diverso comparte aquellos *bounds, recomienda y nunca aplica, y constreñimientos de
clase de las ofertas encima vectores de región sólo, sin partidos o constreñimiento de secuencia; ve
[*embedding *subsets](quality.md#embedding-subsets).
Anotaciones de sospechoso están pesadas de predicciones los pases de visita en y de #sello duplicadas;
nada almacena predicciones, #ninguno carreras de modelo para  producirles, ningún hallazgo lee el almacenado *dataset
*embeddings, así que ninguno es *embedding-basado, y las cajas únicas están medidas; ve
[sospechoso *annotations](quality.md#suspect-annotations). Sus marcadores pesan un modelo  *uncalibrated
Confianza, y su *ranking la calidad es
[medido en un sintético *fixture](quality.md#measured-on-a-synthetic-fixture) sólo, nunca en un
detector real.
Sugerenciasdeanotación desaparecida provienen predicciones los pases de visita en, las cajas únicas están medidas,
nada está ofrecido encima RESTO o en el navegador, y nada es nunca escrito; su precisión y
retirar es [medido encima aguantado-fuera de *omissions](quality.md#measured-on-held-out-omissions) de un
sintético *fixture sólo.
Reseña *queues fila sólo los candidatos los pases de visita en, toma como máximo 20 entradas de cada
sospechoso o informe desaparecido, tiene ninguna vista de navegador, y escribir nada; su
precisión, la cobertura y esfuerzo de corrección simulada son
[medido en una reseña sintética *pool](quality.md#measured-on-a-synthetic-review-pool) sólo.
Búsqueda de semejanza, búsqueda de texto y el cercano-el informe duplicado es en el *SDK, RESTO, el CLI y *MCP
y tener ninguna pantalla de navegador. El navegador salva *curation vistas de un *Analytics selección sólo, y
abre, carreras, congelaciones, reseñas y elimina cualquiera. El cercano-el informe duplicado compara como máximo 1,000
almacenó vectores; ve [semejanza *search](quality.md#similarity-search),
[cercano-duplicado *limits](quality.md#near-duplicate-limits) y [*curation *views](curation.md).
Qué secuencia y *curation capacidades cada superficie lleva, y cuáles son experimentales o
inutilizables, es el [apoyo *tiers](surfaces.md#support-tiers) mesa.
*Dataset *analytics Leído el entero *dataset o emisión en cada llamada, descodifica como máximo 1,000 imágenes y
comparar como máximo 500 *embedding vectores por consulta. Los puntos seleccionaron en el *embedding mapa del
navegador  *Analytics la vista no puede ser enviada a
[*correction](batches.md#correcting-an-analytics-selection); ver el
[*analytics *bounds](surfaces.md#analytics-bounds).

## #Sello

- **Una pose está editada junta  por junta, y sólo contra un esqueleto nombrado.** Una clase sin nombró
  *keypoints no puede ser colocado encima en el navegador, y una pose almacenada cuya cuenta de punto no es su
  clase es está asomado cerrado y mantenido como almacenó.  hay no movimientodepersona entera o espejo, y no mapeo/derecho
  izquierdo. Un *YOLO exportación de pose escribe sólo *x, *y y visibilidad por junta, así que nombres de junta, esqueleto,
  *provenance y la confianza está perdida. #Sello de pose pueden ser propuestas sólo una ventaja a la vez, por un
  detector y par de modelo de la pose; *pre-marcaje y sugerencia de punto ofrecen ningún modelo de pose. Ve
  [*annotator](ui/annotator.md).
- **La precisión que edita es intencionadamente estrecho.** Fusiona une dos polígonos sólo a lo largo de compartió bordes:
  *overlapping los polígonos están rechazados más que *unioned, y un resultado que sería disjunto o
  encerrar un agujero está rechazado, porque unos controles de polígono tampoco — pintan tal región como máscara. Un
  arrastrado o *nudged vértice de polígono no es comprobado para *self-intersección (simplifica y la ruptura es).
  Chasqueando aplica a vértices de polígono arrastrado sólo; cajas y *rotated las cajas no chasquean. Ve
  [*annotator](ui/annotator.md).
- **3#D #sello encima calibraron las imágenes están dibujadas leídas-únicos.**  Están creados a través de RESTO, *MCP o
  el *SDK, y ningún formato lee o les escribe.
- **3#D rutas encima punto-escáners de nube son una ruta genérica , no una tarea de camino.** Ningún formato lee o les
  escribe; *`kitti` informa uno cayó.
- ***Panoptic La segmentación está valorada condicional.** Cada categoría es una cosa ,  hay no
  *`iscrowd`, y no *panoptic el lector ha sido corrido contra la salida.
- **Una receta sobre *`coco-panoptic` poder sólo dedo, barrio-turno y brillo de cambio y
  contraste.** Sus máscaras y los polígonos están juzgados como el *panoptic segmentos  les escribe tan, un
  *gated clase de #sello que cada otros residuos de operación, un *resize incluidos, antes de que cualquier cosa está
  escrita. Una cosecha, un turno arbitrario o
  un movimiento tendrían que decir qué segmento posee cada *resampled píxel, y ninguno está juzgado a. Un píxel
  de movimientos de la máscara para píxel. Un polígono es *rasterized después del movimiento, y un centro de píxel exactamente en su
  borde está encendido sólo dónde aquel borde es el polígono  queda o lado superior, así que un dedo puede mover el lazo
  al otro lado: sólo tales píxeles difieren, ningún segmento *empties, y dos polígonos que comparten el
  borde todavía partido lo. Una máscara que aguanta que píxel entonces *overlaps, y los residuos de exportación.
- **Un mapa de profundidad está medido o estimado por un modelo, nunca dibujado.** Una ventaja de imagen lleva
  uno métrico *z-mapa de profundidad, y adosando otro lo reemplaza; más de una capa por la ventaja no es
  apoyada. Un modelo de profundidad está admitido, *TIPSv2 *B/14 *DPT: entrenó *indoors en *NYU Profundidad *V2,
   contesta dentro 0.001 a 10 *m cualquier cosa la escena, así que el mapa de un cuadro exterior es mal;
   asume el *Kinect  campo de vista, así que un cámara con otra #periodo focal es *mis-*scaled; su
  respuesta es *resampled *bilinearly de 256 por 256 al cuadro, el cual *blends distancias a través de un
  borde (informado como *`model_resampled`). Su mapa está grabado *`estimated`, no una medida, y una
  emisión publicada con *`exclude_estimated_depth` hojas él fuera. Estimando reemplaza una estimación
  más temprana, pero sobre un mapa medido o importado  está rechazado a no ser que la visita reconoce la
  sustitución. *`measured` Es el proveedor  *declaration, no algo los controles de complexión, y un mapa
  almacenado antes de los orígenes estuvieron grabados es *`imported` a no ser que su fuente nombra un modelo y revisión.
   Corre en el servidor a través de RESTO, el CLI
  y *MCP, nunca como *pre-#sello. El navegador ve un mapa, en una rampa lineal sobre la gama llena de sus píxeles
  válidos (ningún *percentile o mapeo logarítmico), y lo saca, pero tiene ninguna herramienta para dibujar, edita,
  adosa o estimación un: un mapa llega a través de RESTO, el CLI, *MCP, el *SDK o una importación. Un preestreno de receta
  asoma ningún mapa de profundidad, y un objetivo de entrenador lista *`depth`, *`yolo26-depth`. Mapas de profundidad están manejados en Pitón pura,
  sin una biblioteca de variedad, así que adosando, convirtiendo, *resampling y exportando un mapa grande es despacio,
  y no cronometrar está alegado. Ve [el
  *decision](architecture/decisions/a-depth-map-is-a-per-asset-raster-not-an-annotation.md).
- ***OCR El marcaje se mantiene; modelos de reconocimiento y los entrenadores no son.** [El
  *decision](architecture/decisions/a-transcription-is-an-attribute-of-a-text-region.md) marcas una
  transcripción un atributo de serie de un *`bbox`, *`obb` o *`polygon` región, el cual una clase designa
  y el editor puede introducir. Único *`icdar2015` cambios él como región de texto, en píxeles enteros y sin leer
  orden; *`coco` y *`cvat-images` mantener la serie y su *legibility como atributos normales pero no el señalamiento de texto de la
  clase, y cada otro formato pide consentimiento antes de caerlo. *`text_recognize` Es un definido
Tarea, pero ningún punto de asistencia de reconocimiento está admitido, así que ningún modelo ofrece una transcripción; ningún objetivo
  de entrenador lista una tarea de reconocimiento; y el *ICDAR guiones de evaluación no han sido corridos en una
  exportación. Un *legibility el atributo tiene que ser un booleano. El *schema el editor no puede designar o sacar un
  señalamiento: ambos pasan por un *schema lima encima RESTO, el CLI, *MCP o el *SDK.
- ***`coarse_dropout` Cajas de jueces, *rotated cajas y *keypoints sólo.** Un polígono, una máscara, un camino, una
  etiqueta o una 3D #sello está rechazada más que mantenido sobre un agujero, y una caja mantenida no lleva ninguna marca del cual
  la parte está escondida. Ningún color-la clase definida está detectada: el color *ops está declarado *`recolors` y
  dejado a la persona que les escoge. Ve [*pre-*processing](preprocessing.md#hiding-what-survives-the-holes).
- **Ningún histograma *equalization, *CLAHE o la moción diagonal empaña.** *`autocontrast` Y un axial-alineado
  *`motion_blur` es lo que el construido-en ofertas de #motor de la Almohada.
- **Un camino los cortes de mapa está caído, y sólo *`object_safe_crop` mantiene un objeto.** *`random_crop`
  Y *`random_resized_crop` sorteo su ventana sin leer #sello, así que su variante no puede mantener ningún
  objeto; *`object_safe_crop` controles un objeto  *bounding totalidad de caja, pero sólo tan de su paso propio - un
  corte más tardío, el turno o el agujero todavía lo pueden tomar, contados - y  tiene que correr antes de cualquier paso que movimientos
  una #sello. Un movimiento, un zum, un *shear, una cosecha o un urdimbre de perspectiva cae un camino o un *keypoint conjunto  lleva en parte del
   cuadro más que *clipping lo, y las cosechas rechazan una imagen-etiqueta de nivel. Ve
  [*pre-*processing](preprocessing.md#choosing-the-window-from-the-labels).
- ***`mosaic` Es cajas sólo, sobre un pliegue de tren de al menos cuatro imágenes.**  Compone un 2*x2 enladrillando de
  la base y tres otras imágenes de tren de la emisión, para axial-alineó cajas y el
  *`ultralytics`, *`coco` y *`voc` formatos; un polígono, máscara, *rotated caja, *keypoint conjunto, camino o etiqueta, cualquiera
  otro formato y una emisión cuyos marcos de controles de pliegue de tren de una secuencia están rechazados. Una caja bajo
  *`min_visible` de su área en su azulejo es *discarded, y la receta necesita *`allow_lossy`.  Tiene que ser
  el primer *augmentation, toma no *`balance`, tiene ningún preestreno de una variante, y elige donantes sólo del
   pliegue de tren de la misma emisión. *MixUp, *CutMix y Copia-Paté (#1251) no es implementado: su
Puerta de diseño caja aprobada *CutMix como diseñar sólo y *deferred el resto; ve [el *decision](architecture/decisions/an-augmentation-is-a-registered-version.md#amendment-mixup-cutmix-and-copy-paste). Ve
  [*pre-*processing](preprocessing.md#composing-four-images-what-survives-the-tiles).
- **Un espejo  no el intercambio dejado y derecho *keypoints.** Un *keypoint *spec declara nombres y un
  esqueleto, nunca pares/derechos dejados, tan bajo un objetivo de pose *`hflip` y *`vflip` está rechazado sobre
  *keypoints, y sin uno ellos espejo las coordenadas sólo.
- **Equilibrando copias imágenes enteras, y no puede crear una clase de nada.** Una variante copia
  cada #sello en su imagen, así que una clase que comparte imágenes con unos aumentos de clase raros con él, y una clase
  sin #sello en las estancias de pliegue del tren en 0 cualquier cosa su objetivo. Las #sello de cuentas del plan antes de cualquier
  pérdida unas causas de paso disipadas, no después, y no por-caso *resampling o copia-el paté existe. Ve
  [*balancing](preprocessing.md#balancing-classes).
- ***Presets Es puntos de partida, no puso a punto tuberías.** Su *bounds es conservador *defaults, ningún
  *preset controles un color *op o una cosecha, y ninguno ha sido medido contra un modelo entrenado.

## Fidelidad de importación y exportación

- **Importación-único no es viaje de ronda.** *`nuscenes` Es importación-único. *`kitti` Está escrito y leído, pero
  evidencia contra real *KITTI y *nuScenes el dato es optar-en y  no corrido en CI, fidelidad tan
  llena a cualquier *dataset no es alegado. Ve [*import](import.md#formats).
- **Formatos de camino.** El *`tusimple` escritor *resamples caminos a filas fijas. El *`openlane-2d` el escritor
  sigue río arriba *OpenLane  diseño pero escribe no *`xyz` y un *`null` calibración de cámara, y una
  secuencia de imagen sin grabó cronometrar está escrito como marcos solos, así que sus pistas de camino están perdidas
  y el informe de exportación nombra *`tracks` y *`sequences`. *OpenLane  bandera de visibilidad es binaria: un
  *`unlabeled` vértice, y cada punto de un camino que graba ninguna visibilidad, está escrito como visible, el
  primer informado como *`unjudged_vertices` y el segundo en las notas del informe. Ningún camino *dataset  herramienta propia (*TuSimple, *CULane,
  *CurveLanes, *BDD100K, *OpenLane) ha leído una exportación.
- **El vídeo que sigue lleva 2#D cajas en *`mot`.** La máscara que sigue (*MOTS) no es apoyado, y no
  CLARO-*MOT o *IDF1 la cifra está alegada para una exportación.
- **Automático siguiendo es asociación de detección sólo.** El *`mask_propagation` siguiendo el modo está
  rechazado con *`TRACKING_MODE_UNSUPPORTED`; llevando una caja revisada o la máscara a través de marcos es
  [*keyframe *propagation](annotations.md#propagating-from-keyframes), una operación separada. Punto-secuencias
  de nube están rechazadas con *`UNSUPPORTED_MEDIA`. Las propuestas son *previewed en el *timeline, no dibujados en la tela, y una observación almacenada no
  asoma ninguna confianza de su propio (su anotación lleva un). La pista escribe en el editor es servidor
  escribe fuera de la anotación deshace *stack. Siguiendo la disponibilidad sigue la página es por-enmarca
  ver regla porque el cable no declara ninguna capacidad de seguir. Evidenciademodelo real es D-FINO
  en *CPU y *CUDA, corrido encima demanda y nunca en CI.
- **Mapas de profundidad leídos y escribir *z-profundidad en metros sólo.** *`depth-tiff` Y *`yolo-depth` es exacto;
  *`kitti-depth` *quantises hasta dentro 1/512 *m, escribe una distancia su 16-mordió las cuentas no pueden aguantar como ninguna
  medida, y pide consentimiento. Una importación rechaza un mapa medido a lo largo del rayo, porque una ventaja
  la importación crea tiene ninguna calibración para convertir él con; adosar tal mapa a una ventaja calibrada
  en cambio. El *`depth-tiff` y *`kitti-depth` los lectores son prueba -locales, y no *KITTI la herramienta ha leído un
Exportación. *`yolo-depth` Es el diseño de entrenador: *Ultralytics lo carga y entrena su *YOLO26 modelo
  de profundidad una época encima él en CI, un humo y no una reclamación de calidad. Aquel entrenador cuenta una distancia de
  0.001 *m o menos como ninguna medida, y su *validator marcadores distancias únicas debajo 100 *m a no ser que
  el *`data.yaml` conjuntos *`max_depth`, el cual la exportación no escribe. *`yolo-depth` Tiene no *importer.
  Ve [*releases](releases.md#the-depth-formats).
- **Cada formato de exportación que pierde algo dice tan antes de que  escribe.** Corrido
  *`visionset export --check`, o llamar *`check_export`, para leer qué sería caído o degradó.
  Escribiendo entonces necesita un deliberado *`--allow-lossy` o *`allow_lossy`. Ve
  [*releases](releases.md#exporting).
- **Un formato no es un control independiente.** Un viaje de ronda a través de *VisionSet  propio *importer espectáculos
  que las dos mitades acuerdan. El [verificación *matrix](architecture/backend/formats.md#verification-matrix)
  récords qué formatos un tercer-lector de fiesta ha cargado.

## Modelos

- **Una familia declarada no es un modelo verificado.** Ve [*inference](inference.md#what-a-connection-can-be-asked-for).
  #Ci carreras los adaptadores sin descargar pesos.
- **Los pesos no viajan con un *workspace.**  Viven en el usuario  *Hugging Cara *cache; una copia de seguridad,
  restaura o la copia lleva cada conexión está clavada modelo y revisión , y la conexión está puesta arriba
  otra vez en la máquina  aterriza encima - off-line único donde aquella máquina  *cache ya aguanta el
  completo *snapshot. Ve [*fetching *weights](inference.md#fetching-weights).
- **Carreras de inferencia local en CI sólo en *CPU, con estand-en modelos y no pase de delantero real.**
  *`cuda` Y *`mps` es *unverified: elección de aparato y la negativa están probadas contra una colilla. Un aparato
  las carencias de máquina está rechazada como *`INFERENCE_DEVICE_UNAVAILABLE`;  hay no *CPU *fallback.
- **El local *runtime existe único donde *PyTorch publica un soportado un.**  Instala por *default
  en *CPython encima Linux *x86_64 y *aarch64, Windows *AMD64 y *macOS *arm64. *macOS *Intel, Windows *ARM64
  y *PyPy coger el producto de base y una negativa escrita. El *Intel-*Mac
  *runtime (linterna 2.2.2) está rechazado para su sabido *advisories, no para querer de una rueda. El Linux
  *x86_64 instala es aproximadamente 3 *GB para descargar. En Ventanas *PyPI  la linterna es *CPU-único; *CUDA allí toma
  el [documentado dos-dar un paso *install](install.md#cuda-on-windows), resolución-comprobó sólo. Por-evidencia
  de #programa es en [inferencia local por *platform](support-matrix.md#local-inference-by-platform).
- ***`pip install visionset` Falla en #programa que partido el *runtime marcadores pero tener ninguna rueda
  de linterna.** Estos son *musl-Linux basado (Alpino) en *x86_64 y *aarch64, Linux con *glibc más viejo que
  2.28, y 32-mordió Pitón encima 64-mordió Ventanas: un marcador no les puede nombrar, así que el *resolver pide
  una linterna que no existe y el instalar parones, sin producto de base instalado. Con
  *uv, un *override aquello saca el *runtime los envases da el producto de base y la negativa escrita
  ([*install](install.md#running-a-model-on-this-machine)); *`pip` tiene no equivalente, así que estas #programa son *unsupported para
  *`pip`. Nada estuvo corrido en cualquier de ellos.
- **Inferencia de navegador corre un modelo**, en Cromo, y utiliza *WebGPU sólo dónde el navegador lo
  ofrece. #Ci carreras su *runtime en un generados *graph; el real *EfficientSAM-*Ti *specs *skip a no ser que el
  *git-artefactos de modelo ignorado están construidos localmente.
- **Ningún CI trabajo corre pesos de modelo real o un reales *hosted *endpoint.** La matriz llena es en
  [*inference](inference.md#tested-and-not-tested). Un punto de asistencia de cada familia local y el
  *EfficientSAM-*Ti navegador *graphs está estado en cartelera real encima demanda, en *CPU y dos *CUDA *GPUs en *fp32; todo
  cuatro *RF-*DETR los puntos de asistencia corrieron en *fp32 en ambos *GPUs y en *fp16 encima uno, *nano y grande también en
  *CPU; ve
  [inferencia Real, en *demand](inference.md#real-inference-on-demand). *Grounding DINO ha sido corrido
  en único una fotografía, *RF-*DETR encima cinco y D-FINO encima tres, así que la calidad de ningún detector está
  medida. El cuatro D-los puntos de asistencia FINOS corrieron en *fp32 en *CPU y ambos *GPUs encima 2026-12-06; D-FINO
  en *fp16 no es verificado, y D-FINO  no corrido en el navegador. El seis
  *RF-*DETR-*Seg los puntos de asistencia corrieron en los pesos reales encima reclaman encima 2026-12-04, en *fp32 en *CPU y ambos
  *GPUs y *nano en *fp16 encima uno, encima cinco fotografías; sus máscaras emparejaron el
  poste propio de la biblioteca-procesando píxel para píxel, pero ningún CI trabajo corre máscara y pesos reales la calidad contra un
  tono de respuesta es *unmeasured.
- ***SigLIP 2 cero-la clasificación disparada está medida para consistencia, no para calidad.**  Corrió en
  pesos reales encima 2026-12-05, encima seis fotografías, en *CPU y dos *CUDA *GPUs. Sus marcadores son
  *uncalibrated marcadores de semejanza sigmoidea, no probabilidades, y las respuestas derechas variaron de 0.002 a
  0.96. Un corrido que sólo clasifica y nombra no *`minimum_confidence` aplica un piso de *`0.001`,
  no el detector *default de *`0.35`; un corrido que también encuentra las regiones mantiene *`0.35`. Retira es
  *unmeasured: una persona puntuada 0.0001 y un refrigerador se quedó *untagged en el piso. El coche del
  navegador-diálogo de #sello deja el piso vacío para un modelo de clasificación, de modo que el piso
  aplica a no ser que un valor está escrito.
  *SigLIP 1 y jefas de clasificación afinada comparten el familiares *`siglip` y está rechazado en carga.
  Sólo *`google/siglip2-base-patch16-224` está admitido. Dos clases cuyos nombres leídos como la misma
  palabra puntual (*`traffic_light` y *`traffic light`) no puede ser dicho aparte por un cero-disparó
  *classifier, así que un *SigLIP 2 carrera deja cada clase de tal grupo *untagged y el plan lista cada cual
  como *`name_collision`, nombrando el otros; les rebautiza aparte a etiqueta les. El modelo  *tokenizer es
  Gemma es (*`tokenizer_config.json` declara *`GemmaTokenizer`), pero el punto de asistencia está grabado licencia
Es *`apache-2.0` y tampoco su carta ni sus limas mencionan la Gemma condiciones de uso, así que restos
  de admisión en aquella licencia grabada;  es el editor   declaración, no una reseña legal del
  *tokenizer.
- **Ningún modelo propone orientó cajas.** Ningún punto de asistenciadedetección de cajas orientadas está admitido, así que la
  lista de modelo ofrece ninguno y una caja orientada está dibujado a mano; la herramientadecajas orientadas, la #panel de corrección y el *`dota` y *`yolo-obb`
  los formatos son no afectados. Cada candidato revisado falla en *unstated o *unpinned licencias de pesos,
  pepinillo o artefactosdeoperador #hecho, o *DOTA y DIOR-*R plazos; ve
  [el orientado-cajas *candidates](architecture/backend/model-admission.md#oriented-box-detection-candidates).
- **Ningún modelo propone caminos.** Ningún 2D camino punto de asistencia de detección está admitido, así que la lista de modelo
  ofrece ninguno y un camino está dibujado a mano; el editor de camino y los cinco exportadores de camino son
  no afectados. Cada candidato revisado falla encima formación-plazos de datos (*CULane es no-comercial) o en
  *unpinned, *unlicensed o *unrecorded pesos; ve
  [modelo *admission](architecture/backend/model-admission.md#lane-detection-candidates).
- ***UperNet *ConvNeXt La segmentación semántica está medida para acuerdo, no para calidad.** El minúsculo
  y puntos de asistencia de base corrieron en los pesos reales encima reclaman encima 2026-12-06, en *fp32 en *CPU y dos *CUDA
  *GPUs; sus mapas de #sello emparejaron el poste propio de la biblioteca-procesando en cada píxel de tres
  fotografías. Malo *IoU contra un tono de respuesta es *unmeasured. El modelo sabe el 150 *ADE20K
  categorías y nada más; una clase cuyo nombre empareja ninguno de ellos coge ninguna máscara, y una carrera
  donde #ninguno partidos de clase está rechazado. Cada píxel
  va a como máximo una clase, píxeles el modelo da a un *unasked estancia de categoría *unlabeled, y
   hay ningún ignorar #sello: el *`segmentation-png` la exportación escribe *unlabeled píxeles como de fondo
  *`0`. El editor mantiene corregido enmascara exclusivo sólo mientras su "Una máscara por encuadre" de píxel es encima,
  así que un *overlap dibujado con él fuera está resuelto encima exportación por la clase más baja *id. *ONNX La exportación estuvo probada y obras para una medida de entrada fija; *UperNet
  tiene no *ONNX *runtime ruta.
- **Un piso de confianza es un corte  en un *uncalibrated marcador, y la calibración no es disponible.** Un
  *pre-etiquetar corrido es o una propuesta  *`minimum_confidence`, y el por-clase
  *`class_minimum_confidence` pisos que reemplaza él para nombró clases, comparar un modelo  crudo
Marcador, el cual no es una probabilidad y no es comparable a través de modelos, familias o clases.
  Nada aquí mide qué a menudo una #sello por encima de un piso es bien, así que un piso está escogido por mirar
  en qué  admite, y nada está aceptado porque  aclaró uno: un *pre-la #sello aterriza
  *`pre_labeled` para una persona y una propuesta está almacenada sólo cuándo aceptado. Un piso está puesto por
  petición y por *schema clase: encima un modelo, o en el detector de una tubería, cuyo piso propio es un
  parámetro de fase . Ningún piso está almacenado por modelo o por conexión, y un *segmenter  el piso nunca
  es por clase.
- ***OWLv2 Y BÚHO-*ViT está medido en un *handful de fotografías, no para calidad.** Ambos corrieron en pesos
  reales encima 2026-12-05, encima tres COCO y *scikit-fotografías de imagen, en *CPU y dos *CUDA *GPUs.
  Sus marcadores sigmoideos corren más bajos que *Grounding DINO es - BÚHO-*ViT  las respuestas derechas puntuadas 0.16 a
  0.64 y una copa abajo 0.1 - así que el *default piso de *`0.35` gotas muchos de sus cajas; pase un
  más bajo *`minimum_confidence`, como *`0.2`. Un nombre de clase más largo que 16 texto *tokens está rechazado,
  no acortado. Imagen-guiado (un-disparado) la detección no es ofrecida. Sólo
  *`google/owlv2-base-patch16-ensemble` y *`google/owlvit-base-patch32` está admitido;
  *`google/owlvit-large-patch14` publica sólo *`pytorch_model.bin` y está rechazado por
  *safetensors-único cargando.
- **Detectar y esbozo (plus de detector SAM) es una propuesta, una ventaja a la vez, y polígono-único.**
  *Pre-Marcaje un trabajo, el lote o el proyecto todavía pide un modelo, así que no ofrece la tubería.
  La tubería contesta *`polygon` y rechaza *`bbox` o una clase de máscara más que convertir, y
  alega no semántico o *panoptic salida. Inferenciadecajas orientadas no es ofrecida: ningún punto de asistencia
  evaluado estuvo admitido, mientras dibujando y editando orientado boxea a mano es no afectado.
- **Un escrito-fuera la tubería es una  de las dos formas encima.** Una especificación de tubería puede nombrar
  un detector entonces un *segmenter, o un detector entonces un estimador de pose, con clavó revisiones y
  pisos de confianza; cualquiera otra composición está rechazada con *`PIPELINE_STAGE_UNSUPPORTED` antes de unas
  cargas de modelo. Una tubería no es almacenada o nombrado en el *workspace, y su *id no es grabado en una
  #sello: las fases de la #sello ya nombran cada modelo que *shaped lo. El navegador no ofrece
  escrito-fuera de tuberías.
- **Una #sello de modelo trajo atrás por un deshacer o rehacer después de una página *reload mantiene su récord de modelo sólo
  cuándo el editor puede nombrar la conexión.** Los modelos de controles récord almacenados, no conexión *ids,
  y un escribir requiere una reclamación en una conexión viva. El editor lo alega cuándo exactamente uno
  la conexión configurada corre cada cual revisión y modelo grabados (cada fase, para detectar y
  esbozo). Con dos conexiones encima un modelo, o ninguno, la #sello está recreada sin su
  récord y el editor advierte (*`warnUnclaimed`).
- ***RTMPose Ente *keypoints carrera sólo detrás de un detector, y sólo como propuesta.** Un punto de asistencia está
  comisariado: *RTMPose-*m, COCO, 256 *x 192, como este proyecto  *ONNX conversión.  Contesta las
  17 juntas de COCO y nada más, así que un *`keypoints` clase con otro esqueleto u otro orden de junta queda
   fuera (*`incompatible_skeleton`), y un *schema con ninguno aquellos partidos está rechazado. *Pre-El marcaje
  no ofrece la tubería de pose: un *pre-etiquetar corrido o el plan que nombra un modelo de pose sólo está rechazado
  con *`UNSUPPORTED_PROMPT`, señalando en el detector y par de modelo de la pose. En el navegador el par
  está pedido sólo de las propuestas de modelo del editor, en el servidor; no hay ningún clic-a-sugerencia
  de pose y #ninguno carreras de modelo de la pose en el navegador.
  Por-marcadores de junta no son almacenados y no decide visibilidad. Una junta *RTMPose los sitios fuera del
  cuadro está movido al borde más cercano y marcado *unlabelled, así que COCO y *YOLO la pose lo exporta tan
  *`0 0 0` y dejar él fuera de la caja derivada. Cada junta dentro del cuadro es un puntoetiquetado,
  visible: *RTMPose coloca todo 17 juntas incluso cuándo no les puede ver, así que un *occluded la junta
  dentro del marco está propuesta, y exportado, tan visible hasta el *reviewer lo marca *occluded o
  *unlabelled.
  Dedo-probar *averaging no es aplicado, así que la exactitud puede sentar ligeramente
  bajo *mmpose es publicó cifras, los cuales lo utilizan. Calidad de pose no es medida contra un tono
  de respuesta. *RTMPose Necesidades el optar-en *`onnx` extra (o *`onnxruntime-gpu` para *CUDA, nunca ambos), y
  también necesita la linterna *runtime, porque cada *`local` la conexión lo comprueba primero. El *CUDA la ruta corrió
  encima uno *GPU contra el *CPU (diferencia de coordenada más grande aproximadamente 5*e-4 del *SimCC salida). La
  conversión está clavada por digerir y *fetched de *`models.robomous.ai`, no de *Hugging Cara. Su
  *backbone era *pre-entrenado en *AI *Challenger así como COCO. *AI *Challenger Está entendido para ser
Liberado para búsquedanocomercial sólo, pero sus plazos no podrían ser leídos porque el sitio que
  les publicó ya no les sirve. Aquello está grabado como apellido *caveat junto al veredicto,
  no como bloque. Una fotografía cuyo *EXIF turnos de orientación o espejos  está rechazado por la tubería
  de pose con *`UNSUPPORTED_MEDIA`, cualquier cosa el detector: el *RF-*DETR, D-FINO y *Grounding DINO
  detectores leído el almacenó píxeles sin aplicar que orientación mientras *RTMPose lo aplica, así que
  sus cajas y las juntas no tacharían arriba. Tal cuadro tiene que ser salvado con el turno
  aplicó a sus píxeles y *re-*ingested antes de que  puede ser posado.

## #Programa

#Ci carreras encima Linux y Cromo de paseos. *macOS, Ventanas, Linux *arm64, *Firefox y el safari es *unverified para el producto de base, y para el *default-inferencia instalada *runtime: ninguna instalación estuvo observada, y esto no es una reclamación de apoyo. El agente *plugin el lanzador es una limitaciónseparada, sabida  en Ventanas:  rechaza correr allí. Pitón
3.11 a 3.15 es en el envase *classifiers, y 3.15 está construido e instalado por el trabajo de rueda
sólo. Ve [#programa y *runtimes](support-matrix.md#platforms-and-runtimes).

## Obra futura posible

Fuera del alcance actual, y no cometido a cualquier emisión:

- *ROS 2 y *MCAP
- sincronizado *multisensor dato
- *LeRobot, *RLDS y *VLA formatos
- adelantó 3D segmentación

Cada cual es ausente hoy. Listado uno aquí dice sólo que no es apoyado.

### Obra futura aprobada

Un *maintainer aprobado estos encima 2026-12-01 como *deferred pasado 0.1.0, y  son obra futura pública .
Cada cual es ausente hoy, y la aprobación no pone ninguna cita o emisión.

- *MixUp, *CutMix y Copia-Paté *augmentation (#1251): ninguno está implementado. La puerta de diseño caja aprobada
  *CutMix y caja-local fotométrico transforma tan diseños a la espera de sus asuntos propios, y *deferred
  *MixUp, Copia-Paté y *CutMix allende cajas, porque ningún formato *VisionSet escribe aguanta una #sello blanda
  y ninguna #sello graba su alcance visible; ve [el *decision](architecture/decisions/an-augmentation-is-a-registered-version.md#amendment-mixup-cutmix-and-copy-paste)
- Adelantado geométrico *augmentation bandas (#1252)
- *Plugin sumisiones de directorio (#1269): los materiales de listado y las rutas de proveedor están
  preparados y grabados en [Agente *plugins](../../agent-plugins/README.md#directory-submissions),
  pero nada ha sido entregado y ningún listado existe
