# Un mapa de profundidad es un por-ventaja *raster, no una anotación

Estado: **aceptado** ([#1700*](https://github.com/Robomous/VisionSet/issues/1700), bajo el
diseño-rastreador de puerta [#1487*](https://github.com/Robomous/VisionSet/issues/1487)). Implementado y en vigor
 por [#1714*](https://github.com/Robomous/VisionSet/issues/1714): unas tiendas de ventaja de la imagen, sirve,
espectáculos, exportaciones, importaciones y aumenta un mapa de profundidad medido como las secciones abajo deciden, y el
[apoyo *matrix](../../support-matrix.md#what-each-task-does) profundidad de tasas Condicional. *`Task.DEPTH`
Está ofrecido sólo para un punto de asistencia comisariado admitió tan métrico
([*below](#inference-admission-decided-in-1714)); uno es, *`google/tipsv2-b14-dpt`, y RESTO, CLI
y *MCP estimación un mapa con él. Qué no es construido está nombrado allí:
[*`artifact.py`](../../../../src/visionset/kernel/domain/artifact.py) profundidad de residuos quietos en un
artefacto convertido. Un objetivo de entrenador lo lista, *`yolo26-depth`
([*below](#trainer-targets-decided-in-1793)).
[#1792*](https://github.com/Robomous/VisionSet/issues/1792) récords el origen de cada mapa
([*below](#origin-decided-in-1792)).

## La regla

**Un mapa de profundidad es uno  denso *raster por ventaja, en metros, almacenados junto a la ventaja más que
dentro de una anotación.** Cuatro consecuencias aguantan juntas:

- **No es un *`Annotation`.** Una anotación lleva una clase y una geometría, y un mapa de profundidad
  ha tampoco:  etiqueta cada píxel de la ventaja, sin caso y ninguna clase. Es también demasiado
  grande para el sitio las vidas de geometría de una anotación. Una máscara es un *inline carrera-serie de #periodo
  *capped en 1 *MiB, el cual un flotante-señalar *raster no puede cumplir, así que la profundidad no es un *`GeometryType`
  y no *`GeometryType` está añadido para él.
- ** Es métrico y en la verja de píxel de la ventaja.** La unidad es metros , medido a lo largo del eje de delantero del
  cámara (el *`z` del marco de sensor de la imagen, no la distancia a lo largo del rayo),
  y el *raster es la medida de píxel propio de la ventaja, como la máscara es. Una coordenada nunca es *rescaled o
  normalizó encima escribir.
- **Nulo es explícito.** Un píxel sin medida es no-finito, y cero o un valor
  negativo está rechazado. *Sparsity Es por tanto no una segunda representación: la profundidad proyectada de un
  escáner es igual *raster con más inválido de píxeles.
- **Leyéndolo tan la profundidad no necesita ninguna calibración; girando él a puntos hace.** *Unprojection Necesidades
  el *intrinsics de la fuente, leído a través del existiendo por-calibración de fuente con su
  por-ventaja *override ([las #sello Tridimensionales están calibradas imagen  *labels](three-dimensional-labels-are-calibrated-image-labels.md)).
  Una ventaja sin la calibración todavía puede llevar un mapa de profundidad válido; sólo no puede ser *lifted a 3D.

## Qué esto prohíbe

- Almacenando profundidad como una anotación, un *`GeometryType`, o un polígono o el punto ponen estar en para
  uno;
- ensanchando *`Asset.modality`: la profundidad es una capa  en un *`image` ventaja, como la máscara es una #sello  encima uno;
- un pariente, escala-ambiguo o *inverse la profundidad presentada como #sello. Un modelo que pronostica uno
  puede informar una persona; no es verdad de tierra y nunca es exportado tan profundidad;
- *interpolating a través de píxeles nulos en cualquier *resampling, y *resampling aquello no es
  más cercano-vecino mientras la validez de un píxel podría ser *blended con un vecino es;
- mezclando *z-profundidad y distancia de rayo debajo uno nombra. Una fuente que distancia de suministros a lo largo del rayo
  está convertida encima importación o rechazado, y la conversión es una pérdida informada ;
- un exportador que *quantises un mapa de profundidad (por ejemplo a un 16-mordió imagen con un factor de escala)
  sin informarlo. *Quantisation Es disipado y pasa por el consentimiento de existir control
  (*`ExportCompatibility`, *`LossyExportNotConsented`);
- levantamiento la puerta de oferta para un punto de asistencia nadie ha asomado para ser métrico, o dejando un
  *augmentation tratar un mapa de profundidad como una imagen normal, antes de una operación registrada dice cómo
   mantiene uno. La puerta lee "desconocida es *unsupported", y  se queda.

## Por qué

Las dos casas naturales tanto fallar en hechos el código ya estados. Una anotación necesita una clase
y una geometría acotada, y un por-píxel el campo métrico ha tampoco. Un conjunto de punto escaso necesitaría
una segunda forma para sensores densos y una regla para girar un al otro, mientras uno *raster con
un valor nulo explícito cubre *monocular, *stereo y profundidaddeescáner proyectado con la misma ruta
leída. Manteniendo la unidad y el medio fijo axial dos exportadores no pueden leer los mismos bytes dos maneras,
el cual es el fallo  la 3D decisión existe para impedir.

Un mapa de profundidad está producido por importación, por un sensor, o por un modelo que es métrico por construcción.
No es dibujado a mano, así que el editor no necesita una herramienta de profundidad para esta decisión para aguantar.

## Diseño de almacenamiento (decidido en #1714)

- **Una capa de profundidad por ventaja.** La fila de descriptor *`asset_depth` es *keyed por la ventaja *id, así que
  adosando un segundo mapa reemplaza el primero. Un libre-texto *`source` #sello encima  nombra el sensor o
  modelo, y es opcional. Más de una capa por ventaja es *deferred: nada necesita dos aún así, y
  dejándoles más tarde cambia el tono de la fila, el cual es una migración  y no un cambio a cualquier forma
  de cable o almacenó *blob.
- **Las muestras son un contenido -dirigió *blob aquello lo describe**: la magiade8 bytes
  *`VSDEPTH1`, el ancho y la cota tan poco-*endian *`uint32`, entonces *`width * height`
  poco-*endian *`float32` metros en fila-orden importante. Cada píxel nulo está escrito como el
  tranquilo *NaN, así que dos mapas que medida las mismas distancias son los mismos bytes  y compartir un *blob. Un
  valor finito *`float32` no puede aguantar está rechazado más que almacenado como una infinidad, el cual leería
   como "ninguna medida".
- **El descriptor** mantiene el *blob  *`content_hash`, el ancho y cota (igual a la medida de píxel de
  la ventaja, comprobó encima escribir), la cuenta de píxel válida, el mínimo y máximo sobre píxeles válidos
  (*`NULL` cuándo ninguno es válido), el *`source` y *`created_at`. Él *cascades de la ventaja, y el
  *blob nunca es eliminado, así que sacando o reemplazando un mapa deja una emisión que lo congeló intacto.
- **Único una ventaja de imagen con una medida de píxel lleva uno.** Una nube de punto está rechazada con
  *`DEPTH_NOT_APPLICABLE`, un mapa de otra medida con *`DEPTH_RESOLUTION_MISMATCH`, y bytes o
  valora aquello no es un métrico *raster con *`DEPTH_MAP_INVALID`.
- **La capa viva no es *gated por lote, trabajo o estado de progreso**, como la calibración propia de una ventaja
  no es: un mapa de profundidad está medido, no juzgado por una persona en un lote. Qué no puede mover es una
  emisión publicada, y  aguanta su copia propia: una emisión que aguanta cualquier mapa de profundidad está escrito como
  manifiesta versión 16, cuyas ventajas nombran su mapa  *blob, cuenta de píxel válido, gama y fuente,
  y *`verify` *re-*hashes aquellos *blobs como él  las imágenes; desde entonces #1792 tal emisión es
  versión  17, el cual añade el origen de cada mapa ([*below](#origin-decided-in-1792)). Un holding de emisión
  ninguno mantiene la versión y los bytes  hubo antes.

## Exportación e importación (decididos en #1714)

- **Dos lima *encodings.** *`depth-tiff` Escribe el almacenado *float32 metros como 32-mordió flotador *TIFF, *NaN
  para ninguna medida, y es exacto. *`kitti-depth` Escribe *KITTI conclusión de profundidad  16-mordió *PNG,
  *`round(metres * 256)` con *`0` para ninguna medida: él *quantises hasta dentro 1/512 *m y escribe una
  distancia #ninguno controles de cuenta como *`0`, así que el informe nombra *`depth_precision` *uncarried y la exportación
  pide consentimiento. Ambos ponen un *`depth.json` el descriptor que declara unidad, eje y codificando junto a los
  cuadros, y ambos leídos su salida propia atrás.
- **Un mapa de profundidad es una faceta  del informe de compatibilidad**, no una geometría: *`depth` cuándo una emisión
  aguanta uno y el formato escribe ninguno, o un *pre-procesando la receta tiene un paso que gotas él (una
  receta que lleva cada mapa sólo añade una nota); *`depth_precision` cuándo el formato *quantises. Ambos piden consentimiento cualquier cosa el formato  *`lossy`. Una emisión sin informes de
  mapa de la profundidad y exportaciones exactamente tan antes.
- **La importación lee *z-profundidad sólo.** Una fuente que declara distancia de rayo está rechazada, porque una ventaja la
  importación crea tiene ninguna calibración para convertir él con; las cuentas están leídas en la escala declarada, y
  la conversión está informada.
- Tampoco el objetivo del formato lista el *`depth` tarea: cada cual es un objetivo  de su formato propio y lleva
  mapas de profundidad bajo *`carries_depth`. El objetivo de entrenador es abajo.

## *Augmentation (Decidido en #1714)

- **Cada paso declara qué  hace a un mapa de profundidad.** *`DepthRule` Es un campo de cada registrado
  *augmentation, leído de uno somete, *`AUGMENT_DEPTH`, y cada *resize la estrategia es *`resampled`: un
  paso que movimientos ningún píxel deja el mapa *`unchanged`; uno aquello mueve los píxeles por un mapa afín lo
  tiene *`resampled` más cercanos-vecino a través del mismo mapa el movimiento de #sello por; uno sin mapa
  fiel lo tiene *`dropped` de sus variantes. Un *op #ninguno nombres de regla cae el mapa, tan "desconocido es
  *unsupported" controles cifradamente, y un mapa de profundidad nunca es tratado como una imagen normal.
- **Más cercano-vecino sólo, nunca un *blend.** Cada píxel de salida copia el muestra de fuente bajo su
  centro  *pre-imagen, o aguanta *NaN donde aquello es de la fuente; acolchando y *bare la tela no aguanta ninguna
  medida. Ningún valor es *interpolated, así que ninguna distancia medida está mezclada con un inválido un.
- **Un paso afín mantiene los metros; un *projective uno  no.** Un mapa afín del plano de imagen
  mantiene el eje de delantero del cámara, así que cada valor llevado es todavía el *z-profundidad del punto
   mide, y sólo el *intrinsics cambio - cuál ninguna variante lleva. *`perspective` Es una vista
  diferente, con otro *z-profundidades, y *`mosaic` controles cuatro cámaras en un cuadro: ambos son *`dropped`.
- **Las variantes llevan su mapa propio**, nombrado por el *sha256 de su almacenó bytes, salió otra vez del
   mapa de fuente y el plan de la variante cuándo el formato lo lee, así que  es determinista y la
  emisión manifiesta es sin cambios. Una receta que aguanta un *`dropped` el paso informa *`depth` *uncarried y
  pide consentimiento; las imágenes de base mantienen sus mapas cualquier manera.
- Registró las versiones no cambiaron: ninguna exportación era nunca escrita con un mapa de profundidad a través de una receta,
  desde entonces uno estuvo caído, así que declarando las reglas giraron una pérdida informada a un transformar sin
  cambiar cualquier cuadro escrito o #sello, como #1246  para máscaras.

## Admisión de inferencia (decidido en #1714)

- **Un *`depth` la oferta es un *raster, pidió nada.** *`RASTER_TASKS` Controles *`depth` junto a
  *`TASK_GEOMETRIES`: su oferta no produce ninguna forma y su puntual es *`unprompted`, y cualquier cosa más
  está rechazada cuándo la oferta está construida. Declarando un no es admisión.
- **Lo que marcas un punto de asistencia métrico es evidencia sobre aquel punto de asistencia.** Una arquitectura embarca
  puntos de asistencia métricos y relativos (Profundidad Cualquier cosa es *config dice cuál en
  *`depth_estimation_type`), así que nunca es leído de la familia. Unos estados de entrada comisariados él en
  *`CuratedModel.depth`: un *`DepthSemantics` (*`metric`, *`relative` o *`inverse`) y el *`Evidence`
  lo estuvo leído de. *`depth_admission` Admite sólo *`metric`, leyó *`permitted` en la revisión los
  pesos provenidos; *`relative` y *`inverse` está **negado** cualquier cosa más está grabada, porque
  nunca son una #sello; un desaparecido, desconocido o *stale la declaración deja la entrada pendiente. Una
  entrada  *`admission` es el más estricto de aquel y sus hachas de licencia, así que el catalogar está existiendo
  *`admission` el campo lo lleva y ninguna forma de cable cambió.
- **La puerta es por conexión.** *`offers_for` Gotas el *`depth` oferta a no ser que la conexión es
  *`local` y su modelo exacto, la revisión y la familia son una entrada comisariada  admitidos para profundidad.
  La integridad es la entrada   propio *`integrity` eje: una entrada admitida tiene un *backend manifiesta clavar
  sus limas. Un escrito-en modelo *id todavía corre cada otra oferta, como admisión nunca las puertas que corren,
  y no es profundidad ofrecida. Un *`http` *endpoint nunca es profundidad ofrecida: su cuenta propia de su
  salida no es evidencia, y el *endpoint el contrato tiene ninguna respuesta de profundidad.
- **Relativo y *inverse estancia de profundidad inutilizable** más que ofrecido como un preestreno
  informativo. La regla encima deja tal modelo informa una persona, pero nada necesita uno todavía, y un
  modelo inutilizable no puede ser equivocado para una medida.
- **La respuesta es un mapa de profundidad , nunca una anotación.** *`DepthEstimator` Es el cuarto puerto de modelo:
  *`estimate_depth(PredictionRequest)` con *`NoPrompt`, uno *`AssetDepthEstimate` por objetivo.
  *`visionset.inference.estimate_depth` Residuos una conexión profundidad ofrecida no con
  *`UNSUPPORTED_TASK` antes de cualquier modelo está construido, entonces adosa la respuesta a través de *`DepthService`
  con fuente *`<model_id>@<revision>`, así que el mapa vivo, y cualquier emisión que lo congela, nombra el
  modelo y revisión.
- **La verja de la ventaja, o rechazó.** Un *raster de cualquier otra medida está rechazada con
  *`DEPTH_RESOLUTION_MISMATCH`, nunca *resampled encima adosar. Una red que respuestas en su medida de
  entrada propia *resamples dentro de su adaptador, cuya versión nombra que conversión; una predicción densa tiene no
  píxel nulo a *blend, pero la conversión es todavía el adaptador es para declarar.  Lo declara encima cada
  respuesta: *`AssetDepthEstimate.conversions`, informó primero entre el adosar es *`losses` como
  *`model_resampled`. El *TIPSv2 adaptador *resamples *bilinearly, como el poste
  de profundidad propia de la biblioteca-procesando , así que un píxel en un borde entre cercano y lejos puede aguantar una distancia entre
  el dos; el informe dice tan.
- ***Pre-El marcaje nunca pide profundidad.** Una carrera que nombra *`depth` está rechazado con
  *`UNSUPPORTED_TASK`, y una carrera que nombra ninguna tarea pone el *`depth` oferta aparte, así que un modelo que contesta
  la profundidad única puede no *pre-etiquetar en absoluto. Lote, trabajo y reglas de progreso son *untouched: un mapa de profundidad no
  es juzgado en un lote.
- **Un punto de asistencia está admitido: *`google/tipsv2-b14-dpt`** en
  *`da81b552538c453432e7a1efea39737c89580424`, apache-2.0 en la organización propia de Google, su jefa
  declarada en metros por su *config y entrenó *indoors en *NYU Profundidad *V2. El *`tipsv2` carreras de #motor él
  con *`transformers`' clases propias, nunca el repositorio' código remoto. Los otros candidatos, y
  por qué cada cual no es admitido, es en
  [modelo *admission](../backend/model-admission.md#depth-candidates).
- **Cada estimaciones de superficie a través del funcionan.** *`POST .../assets/{asset_id}/depth/estimate`,
  *`visionset depth estimate` y el *MCP *`estimate_depth` llamada de herramienta *`estimate_depth` y contestar
  lo que un adosar respuestas: el descriptor almacenado y su *`losses`. Una estimación reemplaza una estimación
  más temprana; sobre un mapa medido o importado  está rechazado a no ser que la visita reconoce la
  sustitución ([*below](#origin-decided-in-1792)). El navegador asoma el mapa  adosa y no estima uno.
- **Una estimación está etiquetada, no revisado.** El mapa de un modelo no es verdad de tierra medida, y
   está adosado como la estimación del modelo: su *`source` es *`<model_id>@<revision>`, el cual el descriptor
  vivo, una emisión es manifestar (y *`verify`), y el *`depth.json` una exportación escribe todos llevan,
  y una importación lee atrás. Un mapa de profundidad no es juzgado en un lote, así que ningún estado de reseña existe a
Control él en. *`source` Es texto libre una persona puede también tipo, tan lo que unas puertas de emisión encima es el
  origen grabado abajo, nunca *`source`.

## Origen (decidido en #1792)

- **Cada mapa almacenado graba su origen: *`measured`, *`imported` o *`estimated`.** *`DepthOrigin` Es
  un campo requerido del descriptor, puesto por el servicio que escribe el mapa, nunca leído de texto
  libre. Valoración de profundidad es la escritora única  de *`estimated` (*`DepthService.attach_estimate`). Un
  mapa suministrado (RESTO *`PUT .../depth`, *`visionset depth set`, *MCP *`set_depth`) es *`imported`, o
  *`measured` cuándo su proveedor lo declara así que (*`measured`, *`--measured`); ninguna superficie que toma una
  lima puede grabar *`estimated`. El *declaration es la declaración del proveedor, no algo la
  complexión verifica: *`measured` significa una persona o el programa dijeron tan.
- **Una estimación  no silenciosamente reemplaza un mapa suministrado.** Sobre un *`measured` o *`imported` mapa
  una estimación está rechazada con *`DEPTH_WOULD_REPLACE_SUPPLIED` antes de las carreras de modelo, a no ser que la
  visita pasa *`replace_supplied` (*`--replace-supplied`), el *acknowledgement que el mapa
  suministrado es *discarded. Reemplazando una estimación con cualquier cosa, reemplazando un mapa suministrado con otro
  suministrado uno, y aclarando una estancia de mapa dejó.
- **Existiendo las filas están leídas de *`source`.** Migración 37 récords *`estimated` para un mapa cuyo
  *`source` tiene la valoración de profundidad de la forma escribió, *`<model_id>@<40 hex digits>`, y *`imported` para
  cada otro un: nada encima el disco dice que un mapa estuvo medido, así que ninguno está promovido a él.
- **Una emisión declara el origen de cada mapa y puede dejar estimaciones fuera.** Una profundidad de holding de la emisión es
  manifiesta versión 17, cuyo *`depth` nombres su *`origin`; una versión-16 documento, sin origen,
  cargas quietas y verifica sin cambios. Publicando con *`exclude_estimated_depth` (RESTO, CLI
  *`--exclude-estimated-depth`, *MCP) congela cada ventaja pero deja cada cual mapa estimado fuera, nombra
  aquellas ventajas como el manifestar es *`excluded_estimated_depth`, y les cuenta encima la emisión como
  *`excluded_estimated_depth_count`, el cual *`verify` cruz-controles. La exclusión es una opción
  explícita  grabado en el documento y la emisión, no un consentimiento la exportación pide: la emisión
  es el *snapshot, así que una exportación de él sigue el manifestar y escribe ningún mapa  dejó fuera. Un *dataset
  sin la estimación publica los mismos bytes cualquier manera.
- **Las exportaciones y las importaciones lollevan.** *`depth-tiff` Y *`kitti-depth` escribir el origen de cada mapa en
  *`depth.json` bajo *`origins`, *keyed por ruta como *`sources` es, y su *importers leído lo atrás,
*`imported` Cuándo un descriptor declara ninguno, así que una estimación exportada e importó otra vez se queda una
  estimación.

## Objetivos de entrenador (decididos en #1793)

- **Un objetivo lista *`depth` sólo para un entrenador cuyo propio *loader estuvo corrido en la exportación.** Uno
  capacita: *Ultralytics' tarea de profundidad, cuyo *`DepthDataset` pares *`images/<fold>/<stem>` con
  *`depth/<fold>/<stem>.npy` (metros de flotador) o *`.png` (16-mordió cuentas en el *`data.yaml`
  *`depth_scale`), lee *`0` y no-finito como ninguna medida, y embarca un modelo para él, *YOLO26.
  El *`yolo-depth` el formato escribe que diseño para el objetivo *`yolo26-depth`, familiar
  *`ultralytics-yolo`, tarea *`depth`, llevando mapas de profundidad y ninguna geometría.
- **El *NPY codificando, así que el objetivo es exacto.** Cada mapa es el almacenado *`float32` metros, *NaN donde
  nada estuvo medido; nada es *quantised, así que la exportación pide consentimiento sólo para las #sello
   cae. El 16-mordió *PNG *Ultralytics también lee  *quantise y tapón la gama, y no es escrito.
- **Lo que el entrenador hace con los bytes está nombrado, no cambiados.** Su pérdida y *metrics cuenta 0.001
  *m o menos como ninguna medida y su *validator distancias de marcadores debajo 100 *m a no ser que *`max_depth` está
  puesto; la exportación escribe no *`max_depth`, un cuadro sin mapa está escrito y *skipped, y el
  informe  *`format_notes` cuenta los cuadros y mapas estos tactos.
- **La evidencia es la consumidora  él**, en CI  formato-trabajo de humo: *`DepthDataset` lee cada mapa
  atrás mordió para mordió, y el entrenador entrena un *yaml-construido *YOLO26 modelo de profundidad una época en la exportación.
  No otra dependencia de esta profundidad de trenes del repositorio de un diseño de lima declarado (*`transformers`
  tiene modelos de profundidad pero no *dataset *loader), así que no otro objetivo está listado.

## Cuestiones abiertas esta página no resuelve

- Más de una capa de profundidad por ventaja, como el mapa de un sensor junto a un modelo es.
- Un preestreno de receta que espectáculos un mapa de profundidad sin *misleading.
- El gobernando en *ZoeDepth  apellido a través de *MiDaS  *pre-entrenando mezcla
  ([profundidad *candidates](../backend/model-admission.md#depth-candidates)), y cualquier punto de asistencia métrico
  exterior: el admitido uno está entrenado *indoors y respuestas dentro 10 *m.
- Evidencia para un *`measured` *declaration allende la palabra del proveedor, como un sensor  propio
  *metadata leído encima importación.

Cada cual es obra de implementación  que necesidades su asunto propio; ninguno está empezado por esta página.
La decisión de compañero para texto es
[Una transcripción es un atributo  de un texto *region](a-transcription-is-an-attribute-of-a-text-region.md).
