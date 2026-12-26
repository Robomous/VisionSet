# Informe de calidad

El informe de calidad dice qué es mal, o el valor que sabe, sobre un *dataset antes de que  lo publicas, sobre
una emisión antes de que  entrenas encima lo, y sobre una emisión antes de que  exportas él para un formato o entrenador.
 Es una lectura  de controles el *kernel ya marcas, no un segundo *validator. Dónde una regla tiene un guardia
duro, las llamadas de informe igual funcionan las llamadas de guardia, así que los dos no pueden discrepar. Todo
más es *labeled informe-único.

El informe nunca cambia dato y nunca fija cualquier cosa. No añade ninguna negativa de su propio: residuos editoriales
exactamente lo que sus residuos de guardias, y el informe te dices por adelantado.
Un *`remedy` es consejo: el fijar está hecho dónde las vidas de obra (anotando, completando o promoviendo
lotes, editando *dataset afiliación, publicando un *schema), a través del CLI, RESTO, *MCP o el navegador.

```python
from visionset.kernel.services import QualityService

quality = QualityService(workspace)
quality.assess_dataset(dataset.id)  # scope "draft": what a publish would freeze right now
quality.assess_release(release.id)  # scope "release": the frozen manifest and its media
quality.assess_release(release.id, exporter=exporter, target=target)  # scope "target"
```

## Alcances

| Jueces | de alcance | Lee |
| --- | --- | --- |
| *`draft` | Un *dataset  tronco vivo, el puesto un publica congelaría. | *Metadata Sólo. Un *blob está comprobado para presencia, nunca descodificado o *hashed. |
| *`release` | Una emisión publicada y su congelado manifiesta. | El manifestar y, como [*`verify`](releases.md#verification) , cada *blob  nombra. |
| *`target` | Un plus de emisión un formato de exportación u objetivo de entrenador. | Todo *`release` lee, más las filas [*`check_export`](releases.md#what-a-format-can-carry-and-what-this-release-actually-holds) regresos. |

Un asunto  propio *`scope` es donde  estuvo encontrado. El informe  *`scope` es qué estuvo pedido.

## Severidad

| Significado | de severidad |
| --- | --- |
| *`blocking` | Un publicar o la exportación está rechazada hoy, o fallaría o salida de producto que no puede ser confiado en, hasta que esto está tratado. |
| *`warning` | Una cobertura sabida, *metadata o exportación-problema de pérdida. Nada rechaza encima lo, o rechazando toma una bandera de consentimiento. |
| *`info` | Un valor de hecho que sabe, nunca un defecto. |

## Qué un asunto lleva

| Significado | de campo |
| --- | --- |
| *`code` | Un estable *`UPPER_SNAKE` nombre. El vocabulario es abierto: un cliente tolera un código una complexión más tardía añade. |
| *`severity`, *`scope` | Tan encima. |
| *`message`, *`remedy` | Qué estuvo encontrado, y lo que una persona hace aproximadamente lo. |
| *`count` | Cuántas cosas el asunto es aproximadamente. La unidad depende en el código: ventajas, anotaciones, clases. |
| *`evidence`, *`evidence_total` | Como máximo 20 ordenó *ids (ventaja *ids, nombres de clase, contenido *hashes, *`class:geometry`), y cuántos  hay en todo. *`truncated` Es cierto cuándo la lista está cortada. Para *`UNREVIEWED_WORK` el *ids provenido el subconjunto el publicar negativa él lista (como máximo 20 lotes, como máximo 20 ventajas cada), no del globalmente primer 20; *`count` y *`evidence_total` es el número exacto de ventajas. |
| *`guard` | El código de error del guardia duro que residuos en este asunto, o *null cuándo sólo el informe dice tan. *`enforced` Es *`guard != null`. |
| *`consent` | La bandera que deja el *guarded la acción va adelante: *`allow_unreviewed` o *`allow_lossy`. Concediendo  es la persona responsable   decisión. |

El informe él lleva *`version` (actualmente 1), *`scope`, *`subject_id` (el *dataset es o emisión
*id), *`format` y *`target` para un *`target` informe, *`assets`, *`issues`, *`counts` por severidad,
*`class_counts`, *`truncated` y *`limits`. No lleva ningún tiempo. Los asuntos están ordenados por severidad, entonces
código, entonces evidencia, tan igual *workspace el estado da bytes iguales (un informe de emisión también lee récords de lote actual, ve [*below](#negative-samples-are-valid)), e insertando los miembros en otro orden da
el mismo informe. Añadiendo un código no cambia *`version`; sacando, rebautizando o *re-significado uno hace.

## Quién posee cada control

Un dueño por código. Unos *residuos de* guardia duros por él; *informe-único* significa este informe es el sitio
único  el hallazgo está hecho, y nada rechaza encima lo.

| Severidad | de código | Encontrada en | Aplicado por | Fuente del veredicto |
| --- | --- | --- | --- | --- |
| *`DATASET_EMPTY` | borrador | bloqueador | *`EMPTY_RELEASE` encima publicar | el tronco es vacío |
| *`SCHEMA_MISSING` | borrador | bloqueador | *`SCHEMA_NOT_FOUND` encima publicar | el proyecto tiene no *schema |
| *`ANNOTATION_SCHEMA_VIOLATION` | borrador | bloqueador | *`RELEASE_CONTENT_WOULD_VIOLATE_SCHEMA` encima publicar | la función publica llamadas para juzgar #sello contra el activos *schema; la evidencia es la clase  nombra |
| *`MEMBER_EMPTIED_UNDER_OPEN_WORK` | borrador | bloqueador | *`RELEASE_HAS_DELETED_LABELS` encima publicar, ningún consentimiento | la función publica llamadas; regla misma. #Ninguno impulsos de consentimiento él: llegada el lote, #sello las ventajas otra vez, o sacarles del *dataset. La evidencia es ventaja  *ids; el lote abierto *ids es en el publicar negativa  *`detail` |
| *`UNREVIEWED_WORK` | borrador | bloqueador | *`RELEASE_HAS_UNREVIEWED_WORK` encima publicar, consentimiento *`allow_unreviewed` | la función publica llamadas; regla misma, tapón mismo, y  deja fuera obra en un miembro que *`MEMBER_EMPTIED_UNDER_OPEN_WORK` informes. El remedio es para completar o corregir los lotes abiertos (o *re-#sello o sacar las ventajas). La evidencia es ventaja  *ids; el lote abierto *ids es en el publicar negativa  *`detail`, no en el informe |
| *`CALIBRATION_MISSING`, *`CALIBRATION_RESOLUTION_MISMATCH` | borrador | bloqueador | los mismos códigos encima publican | construir el fondo bloqueado |
| *`MEDIA_MISSING` | borrador | bloqueador, informe | de emisión-borrador | único: el *blob es ausente. Emisión: *`verify`  *`missing` |
| *`MEDIA_CORRUPT` | informe | de | emisión bloqueadora-único | *`verify`  *`corrupt` |
| *`MANIFEST_ALTERED` | informe | de | emisión bloqueadora-único | *`verify`  *`manifest_intact`; informado sólo, desde un alterado manifiesta no es el valor que anda |
| *`RELEASE_CACHE_MISMATCH` | informe | de | emisión del aviso-único | *`verify`  *`cache_mismatches`; un defecto en la complexión, no averiar |
| *`UNLABELED_ASSET` | borrador | de aviso, informe | de emisión-único | ver [*below](#negative-samples-are-valid) |
| *`NO_ANNOTATIONS` | borrador | de aviso, informe | de emisión-único | ninguna ventaja lleva una anotación |
| *`CLASS_WITHOUT_EXAMPLES` | borrador | de aviso, informe | de emisión-único | un *schema clase sin anotación, una vez algunos otra clase tiene cualquiera. Un borrador utiliza el proyecto  activo *schema; una emisión utiliza las clases su manifestar congeló |
| *`DUPLICATE_CONTENT` | Borrador | de aviso, informe | de emisión-bytes | idénticos únicos debajo más de una ventaja; la evidencia es el contenido  *hash |
| *`ASSET_SIZE_MISSING` | borrador | de aviso, informe | de emisión-único | una imagen sin cota o ancho grabados |
| *`EXPORT_CLASS_DROPPED` | objetivo | de aviso | *`LOSSY_EXPORT_NOT_CONSENTED`, consentimiento *`allow_lossy` | las filas de compatibilidad de la exportación con estado *`dropped`; la evidencia es *`class:geometry` |
| *`EXPORT_CLASS_DEGRADED` | objetivo | de aviso | *`LOSSY_EXPORT_NOT_CONSENTED`, consentimiento *`allow_lossy` | las filas con estado *`degraded` |
| *`EXPORT_MODALITY_DROPPED` | objetivo | de aviso | *`LOSSY_EXPORT_NOT_CONSENTED`, consentimiento *`allow_lossy` | ventajas de una modalidad el formato no puede escribir |
| *`EXPORT_ASSETS_UNTAGGED` | informe | de | objetivo del aviso-ventajas | únicas un formatodeetiqueta sola recibe sin una etiqueta |
| *`SPLIT_TOO_FEW_UNITS`, *`SPLIT_EMPTY_FOLD`, *`SPLIT_NO_GROUP_LABELS`, *`SPLIT_PARTIAL_GROUP_LABELS`, *`SPLIT_LABELS_BRIDGED`, *`SPLIT_DUPLICATES_MERGED`, *`SPLIT_CLASS_MISSING_FROM_FOLD`, *`SPLIT_NO_SEQUENCES`, *`SPLIT_UNSEQUENCED_ASSETS`, *`SPLIT_BLOCKS_BRIDGED`, *`SPLIT_SEQUENCE_BOUNDARIES` | informe | de | emisión del aviso-único | el [partido *report](releases.md#what-the-cut-came-to)  avisos, un asunto por código: *`count` es cuántos avisos lo llevaron, *`message` une el suyo, y *`SPLIT_EMPTY_FOLD` listas el pliegue vacío nombra tan evidencia. *`SPLIT_TOO_FEW_UNITS`, *`SPLIT_PARTIAL_GROUP_LABELS`, *`SPLIT_NO_SEQUENCES`, *`SPLIT_UNSEQUENCED_ASSETS` y *`SPLIT_SEQUENCE_BOUNDARIES` llevar su remedio propio; la acción de resto un |
| *`SPLIT_NOT_DEFINED` | *info | informe | de emisión-único | la emisión estuvo publicada sin una receta de ruptura |

Las filas de exportación son *mapped, nunca *recomputed: *`target` llamadas de alcance igual *`check_export` una exportación
y su llamada de diálogo del consentimiento. Una clase caída con cero anotaciones excluye nada y no es
informado.

### Las muestras negativas son válidas

Una ventaja de tronco sin las anotaciones no es sospechar en él. Una ventaja una persona resolvió tan *`annotated`
o *`accepted` con nada dibujado es un revisado-muestra negativa vacía, y el informe nunca banderas él.
*`UNLABELED_ASSET` Es una ventaja sin anotaciones que ningún trabajo ha resuelto que manera. Ventajas un lote
*skipped nunca lograr el tronco, y sacó los miembros no son contados.

Un congelado manifiesta no graba por qué una ventaja no tiene ninguna #sello, así que una emisión está juzgada por la misma
regla contra el lote graba el *workspace controles **ahora**. El estado de reseña en un informe de emisión
por tanto refleja récords de lote actual, no sólo la emisión congelada, y puede cambiar entre dos
llamadas incluso aunque la emisión puede no.

### Duplicados

Dentro un proyecto, los bytes idénticos son una ventaja , tan *`DUPLICATE_CONTENT` fuegos sólo en datos que
*bypassed que regla, como una mano-construido o importado manifiesta.  Es exacto-*hash sólo; imágenes que
cariz igualmente con otros bytes son el separados [cercanos-duplicados *report](#near-duplicates).

## Leyéndolo

| Emisión | de | Borrador de la superficie u objetivo |
| --- | --- | --- |
| *SDK | *`QualityService.assess_dataset(dataset_id)` | *`QualityService.assess_release(release_id, exporter=, target=)` |
| RESTO | *`GET /datasets/{id}/quality` | *`GET /releases/{id}/quality?format=\|target=` (como máximo un) |
| CLI | *`visionset dataset quality -p PROJECT [--json]` | *`visionset release quality TAG -p PROJECT [--format F \| --target T] [--json]` |
| *MCP | *`get_quality_report(project)` | *`get_quality_report(project, tag, target?, format?)` |

Todo cuatro regreso las mismas cuentas, severidades y códigos para el mismo estado. Las #CLI salidas 0 siempre que
el informe estuvo producido, cualquier cosa  encontró: las cuentas son la respuesta , y un no-cero salida significa la
orden él fallado (una emisión desconocida o formato, o un error de uso).

El navegador asoma el *`draft` y *`release` informes como *#panel* de Calidad en el *Dataset el raíl de
la sección (ve [el *dataset *section](ui.md#the-dataset-its-releases-and-getting-the-data-out)): las
cuentas, el mensaje de cada hallazgo, remedio y cuenta, si unos residuos de guardia encima lo, y un enlace a la
Visión general o Clases donde el remedio está hecho. El informe de una emisión está leído sólo cuándo pedido, porque lo
*re-lee cada *blob. El navegador tiene no *`target` informe; la #panel de Exportación  propio *preflight lee las mismas
 filas de compatibilidad. No lista evidencia *ids.

## Señales de imagen

La imagen-informe de señal mide los píxeles de cada imagen en un *dataset  tronco y lista los
pasados un umbral.  Es un separado, leído-informe único junto al informe de calidad, no separar de él:
una **señal es un hecho medido , no un defecto confirmado**. Un marco oscuro de un paseo de noche o un
marco borroso de un objeto rápido puede ser exactamente el dato de formación  quieres, así que nada rechaza,
rehusa, saca o *relabels una imagen en una señal, y cada señal tiene severidad *`info`.

```python
quality.assess_image_signals(dataset.id)  # the defaults below
quality.assess_image_signals(dataset.id, ImageSignalThresholds(min_short_edge=320))
```

| Llamada | de superficie |
| --- | --- |
| *SDK | *`QualityService.assess_image_signals(dataset_id, thresholds=None)` |
| RESTO | *`GET /datasets/{id}/image-signals?min_short_edge=&max_aspect_ratio=&...` |
| CLI | *`visionset dataset image-signals -p PROJECT [--min-short-edge N ...] [--json]` |
| *MCP | *`get_image_signals(project, min_short_edge?, ...)` |

Todo cuatro regreso el mismo informe para el mismo estatal y umbrales. Las #CLI salidas 0 siempre que el
informe estuvo producido.

### Qué está medido

Cada imagen está descodificada como *ingest lo descodifica, con su *EXIF la orientación aplicó, tan *`width` y
*`height` es la medida unos espectáculos de espectador. Las otras medidas están apechugadas con un *grayscale copia: la
imagen está convertida a 8-mordió *luma (0.299 *R + 0.587 G + 0.114 *B) y entonces encogido por cajas *averaging
hasta su borde largo es como máximo 512 píxeles, nunca ampliado, así que un umbral significa la misma cosa en
cualquier resolución.

- **La agudeza** es la varianza  del 4-el vecino Laplaciano (*kernel *`0 1 0 / 1 -4 1 / 0 1 0`)
  del *grayscale copia, su bordedeun píxeles dejó fuera. Cada respuesta está almacenada offset  por 128 y
  *clamped a 0-255, así que un borde más fuerte que 128 cuentas como 128 y la varianza es como máximo 16384.
- **El brillo** es el valor gris malo , 0 a 255, y **contrastar** su población desviación
  estándar.
- ***Clipping** Es la acción de los píxeles de la copia en grises 0 a 2 o 253 a 255.

| Código | Umbral de | valor Medido | *Default | Gama |
| --- | --- | --- | --- | --- |
| *`IMAGE_TOO_SMALL` | el borde más corto, en píxeles | bajo *`min_short_edge` | 64 | 1 a 100000 |
| *`IMAGE_ASPECT_EXTREME` | el borde largo dividido por borde corto | por encima de *`max_aspect_ratio` | 4 | 1 a 1000 |
| *`IMAGE_BLURRY` | varianza del Laplaciano (agudeza) | bajo *`min_sharpness` | 25 | 0 a 16384 |
| *`IMAGE_UNDEREXPOSED` | brillo malo, 0 a 255 | bajo *`min_brightness` | 40 | 0 a 255 |
| *`IMAGE_OVEREXPOSED` | brillo malo, 0 a 255 | por encima de *`max_brightness` | 215 | 0 a 255 |
| *`IMAGE_CLIPPED` | acción de píxeles en 0-2 o 253-255 | por encima de *`max_clipped_fraction` | 0.25 | 0 a 1 |
| *`IMAGE_LOW_CONTRAST` | desviación estándar de brillo | bajo *`min_contrast` | 10 | 0 a 128 |
| *`IMAGE_UNMEASURABLE` | ninguno: el *blob falta o no descodifica | | | |

Una imagen puede criar varios códigos: un marco muy oscuro es normalmente también abajo-contraste y blando. Cada
umbral es opcional; un omitido uno toma su *default. Un valor fuera de su gama, un valor que no
es finito, o *`min_brightness` no bajo *`max_brightness` está rechazado con
*`INVALID_IMAGE_SIGNAL_THRESHOLDS` (422 encima RESTO) antes de que cualquier cosa está medida. El *defaults es
intencionadamente suelto, así que el informe empieza tranquilo; les aprieta para el cámara y tarea a mano.

### Qué el informe lleva

El informe lleva *`version` (actualmente 1), *`subject_id` (el *dataset  *id), *`assets` (miembros
de tronco), *`measured` (las imágenes descodificadas), *`skipped` (miembros que no es imágenes, como punto-escáners
de nube), *`flagged` (ventajas distintas con al menos una señal), el *`thresholds` lo estuvo medido
en contra, *`signals`, *`truncated` y *`limits`. Cada señal tiene un *`code`, *`severity` (siempre *`info`),
*`message`, *`remedy`, *`count` (exacto) y como máximo 20 *`evidence` las filas ordenaron por ventaja *id, cada cual con
*`asset_id`, *`measured` y *`threshold` (ambos *null para *`IMAGE_UNMEASURABLE`). Las señales están ordenadas por
código. El informe No lleva ningún tiempo, así que las mismas imágenes y los umbrales dan los mismos bytes. Añadiendo un
código no cambia *`version`; sacando, rebautizando o *re-significando un código o una medida hace.

Medios de comunicación desaparecidos o corruptos es *`IMAGE_UNMEASURABLE` aquí y nunca es un accidente; el informe de calidad
*`MEDIA_MISSING` y *`MEDIA_CORRUPT` es donde aquello es un hallazgo .

### Profundidad de bit y color

Cada medida es encima 8 bits. Un color, paleta o imagen de alfa está convertida a *luma tan encima;
la alfa está ignorada, así que el color almacenado bajo unas cuentas de píxel transparentes. Un *PNG con 16 bits por
canal de color está reducido a 8 bits por canal cuándo  está descodificado, y medidas exactamente como su
8-mordió la versión hace. **Un 16-mordió *greyscale *PNG no es *scaled:** cada muestra encima 255 lee tan
blanco, así que tales unas medidas de imagen como brillantes y *clipped cualquier cosa  asoma, y su exposición,
*clipping, contraste y señales de agudeza dicen nada aproximadamente lo. *JPEG Es siempre 8 bits aquí. El
*kernel  las pruebas aguantan cada cual de estos comportamientos, el 16-mordió *greyscale uno incluido.

### Qué señales de imagen no te pueden decir

- **Si una imagen es inusual para este *dataset.** Aquello es una cuestión  aproximadamente almacenó *embeddings,
  no píxeles: ve [*embedding *outliers](#embedding-outliers). Cercano-grupos duplicados de almacenó
  los vectores son el *analytics [*`diversity`](analytics.md#a-result) métricos, no una señal.
- **Si unos asuntos de señal.** Un umbral es un número , no un juicio sobre la tarea.
- **Defectos locales.** Cada medida es sobre la imagen entera, así que un fondo agudo detrás de un
  tema borroso lee tan agudo.
- **Ruido y artefactos de compresión** crian la medida de agudeza más que bajarlo.

El informe descodifica cada imagen *blob en el tronco, uno a la vez, así que  toma más largo que el informe
de calidad del borrador en un grande *dataset. El navegador no lo asoma.

## Anotaciones de sospechoso

El sospechoso-filas de informe de la anotación el revisó #sello en un *dataset  tronco por evidencia que
 pueden ser incorrectos.  Es un separado, leído-diagnóstico único junto al informe de calidad, no separar de él:
**cada hallazgo es una sospecha , no un error confirmado**, y su *`reason` dice tan. Nada edita,
elimina, *relabels o *demotes una #sello en un hallazgo; unos carices de persona y decide, a través de la corrección
normal-lote *workflow.

```python
predictions = SuspectPredictions(predictions=(...))  # SuspectPrediction values
quality.assess_suspect_annotations(dataset.id)  # duplicates only
quality.assess_suspect_annotations(dataset.id, predictions, SuspicionThresholds(min_confidence=0.7))
```

| Llamada | de superficie |
| --- | --- |
| *SDK | *`QualityService.assess_suspect_annotations(dataset_id, predictions=None, thresholds=None)` |
| RESTO | *`POST /datasets/{id}/suspect-annotations?min_confidence=&match_iou=&...` con ente *`{"predictions": [...]}` |
| CLI | *`visionset dataset suspect-annotations -p PROJECT [--predictions FILE] [--min-confidence X ...] [--json]` |
| *MCP | *`get_suspect_annotations(project, predictions?, min_confidence?, ...)` |

Todo cuatro regreso el mismo informe para el mismo estado, predicciones y umbrales. El resto utiliza *`POST`
sólo porque el viaje de predicciones en el ente;  es un leído. Las #CLI salidas 0 siempre que el informe
estuvo producido.

### Dónde la evidencia proviene

- **Predicciones los pases de visita en.** *VisionSet Tiendas ninguna predicción aparte de #sello, y este
  informe no corre ningún modelo, así que ningún *runtime la admisión está consultada: corrido un modelo aun así tú ya
  (*pre-marcaje a un proyecto de arañazo, un guión, otra herramienta) y pasar qué  dijo. Cada
  predicción nombra su *`model` (un punto de asistencia *id o nombre de conexión, como  escoges), un distinto *`id`
  dentro de aquel modelo, un *`unit_id`, un *`label_class`, un *`bbox` en los píxeles de la ventaja y un opcionales
  *`confidence` en [0, 1]. *`unit_id` Es la ventaja de un miembro de tronco *id o el *id de una ocurrencia de marco de
  uno; cualquier cosa más está rechazada con *`ASSET_NOT_IN_DATASET` (404 encima RESTO). Cada modelo está pesado
  en su propio.
- **El revisado los etiqueta**, para duplicados. Esto No necesita ninguna predicción.
- ***Embeddings No es utilizado.** Encontrando una #sello cuyos carices de cosecha a diferencia del resto de su imagen
  de necesidades de la clase *embeddings. *VisionSet Les almacena (#1769) pero ningún hallazgo les lee todavía, así que ninguno
  es *embedding-basado y ninguno está en para uno.

**Qué está revisado.** Cada #sello en un miembro de tronco, exceptúa uno cuyo trabajo aguanta su ventaja en
*`unannotated`, *`pre_labeled` o *`skipped` (el [*keyframe *rule](annotations.md#keyframes-a-judged-annotation-at-an-occurrence)):
nadie lo juzgó, así que  está contado en *`unreviewed` y nunca pesó. Un caso típico es un modelo
*pre-etiquetar escrito por un lote de corrección abierto a una ventaja ya en el tronco. Una #sello cuyo trabajo
ya no existe (su lote estuvo eliminado) es *unreviewed también, y así que es la #sello de un modelo escrito sin
 trabajo; una persona es o la #sello de una importación escrito sin el trabajo está revisado.

### El protocolo

Emparejando es [la predicción *comparison](#comparing-predictions-with-confirmed-annotations) es, por
modelo y por unidad, bajo *`box_iou` con *`iou_threshold = match_iou` y
*`min_confidence = min_confidence`: predicciones bajo el mínimos o sin un marcador no es
evidencia, paresdeclase misma están emparejados primero, y qué queda es *paired a través de clases.

| Clase | Cuándo | Marcador | *`model` |
| --- | --- | --- | --- |
| *`class` | una predicción de otra clase es *paired con la #sello (*IoU al menos *`match_iou`) | confianza × *IoU | el modelo |
| *`geometry` | una prediccióndeclase misma está emparejada, pero en *IoU bajo *`geometry_iou` | confianza × (1 − *IoU) | el modelo |
| *`duplicate` | dos #sellodeclase misma encima una ventaja *overlap en *IoU al menos *`duplicate_iou` | *IoU | *null |

| Umbral | *Default | Gama |
| --- | --- | --- |
| *`min_confidence` | 0.5 | 0 a 1 |
| *`match_iou` | 0.3 | encima 0, como máximo 1, y bajo *`geometry_iou` |
| *`geometry_iou` | 0.7 | encima 0, como máximo 1 |
| *`duplicate_iou` | 0.8 | encima 0, como máximo 1 |

Cada umbral es opcional; un omitido uno toma su *default. Un valor fuera de gama, no finito, o
*`match_iou` no bajo *`geometry_iou` está rechazado con *`INVALID_SUSPICION_THRESHOLDS` (422 encima RESTO)
antes de que cualquier cosa está leída. Dos predicciones de un modelo con uno *id, más de 100,000 predicciones, o un *`model` o
*`label_class` más largos que 255 caracteres son un error de validación  (*`VALIDATION_ERROR` encima RESTO y
*MCP, un error de uso del CLI).

Un duplicado está informado una vez por par: *`annotation_id` es el par  más bajo *id y *`related_id` el
otro. Para *`class` y *`geometry`, *`related_id` es la predicción  *id y *`unit_id` la unidad
 nombró, así que una ventaja asomada en dos ocurrencias mantiene la ocurrencia cada hallazgo provino. Las
cajas únicas están medidas: una #sello revisada de cualquier otra geometría está contada en *`unmeasured` y nunca
*flagged, y así que es una caja cuya área no es positiva o demasiado grande a suma.

### Qué un informe de sospechoso lleva

*`version` (Actualmente 1), *`subject_id` (el *dataset  *id), *`annotations` (revisado etiqueta pesado),
*`unreviewed`, *`unmeasured`, *`models` (ordenado, distinto), *`predictions` (cuántos estuvieron pasados),
el *`thresholds`, *`count` y el exactos por-amables *`class_count`, *`geometry_count` y
*`duplicate_count`, *`flagged` (distintos *`annotation_id`s), *`findings`, *`truncated` y *`limits`.
Cada hallazgo ha *`kind`, *`score` (redondeado a 4 sitios), *`annotation_id`, *`asset_id`, *`unit_id`,
*`label_class`, *`related_id`, *`related_class`, *`model`, *`iou`, *`confidence` y *`reason`.

Los hallazgos son *ranked por marcador, más alto primero, entonces por amable, anotación *id, narró *id, modelo y unidad
*id, tan iguales *workspace el estado y las entradas dan bytes iguales en cualquier orden de entrada. Como máximo 20 está listado;
las cuentas son exactas y *`truncated` dice cuándo la lista estuvo cortada. El informe No lleva ningún tiempo.

### Evaluándolo

Un *ranking vale qué  encuentra antes de unas carreras de persona fuera de tiempo. Para  medirlo encima vuestro dato:

1. Inicio de un *dataset cuyas #sello  confías en, o un público autorizó un, y copiarlo.
2. Inyecta errores sabidos a la copia: cambio la clase de algunas #sello, turno o *resize algunas cajas,
   y duplicados algunas #sello con un offset pequeño. Mantener una lista de qué  cambiaste.
3. Corrido el modelo  quieres utilizar tan evidencia sobre las imágenes de la copia y pasar sus predicciones en.
4. Leído el *ranking y contar cuántos inyectaron los errores parecen en el superiores **k* (precisión en **k*)
   y cuántos de todo inyectó los errores parecen en absoluto (retira). *Untouched #Sello que la fila alto es
   cualquier ruido o errores reales la fuente ya tuvo: cariz en ellos.

Fila cada clase en su propio (filtro *`findings` por *`kind`). Los tres marcadores no son encima una escala:
un duplicado es es un *IoU, el otros pesan la confianza de un modelo. Sólo la copa 20 hallazgos están listados,
así que un *ranking más largos que aquello no puede ser leído a través del informe.

**La confianza no es calibrada.** *`confidence` Es cualquier cosa el modelo informó, pasado a través de
sin cambios. Un *`class` o *`geometry` el marcador multiplica él por un *overlap, así que  ordena hallazgos de un
modelo; no es la probabilidad que una #sello es mal, y marcadores de dos modelos no son
comparables.

Un hallazgo es sólo tan bien como el modelo detrás lo; un modelo débil cria sospechas débiles.

### Medido en un sintético *fixture

El método seleccionado es el  encima: la comparación de predicción está emparejando, un marcador por amable, y
el *default umbrales. No otro método estuvo comparado. *`tests/kernel/test_suspect_annotation_evaluation.py`
Carreras el protocolo en un sembrado sintético *fixture: ningún contenido de imagen, ningún modelo real, ningún público
*dataset. Los números abajo describen que *fixture sólo.  Dicen nada sobre un detector real.

- **#Sello limpias:** 80 ventajas de 640 × 480, dos a cuatro boxea cada cual, de clases *`car`, *`person` y
  *`van`, uno por verjade160 píxeles celda, así que ellos  no *overlap. Cada quinta ventaja también tiene un
  pardeclase misma legítimo *overlapping en *IoU 0.33 a 0.82.
- **Inyectó errores**, 12 por amables en #sello distintas: una clase cambió a otro; una caja movió
  de lado por 25 a 50 % de su ancho o crecido 1.4 a 1.9 tiempo sobre su centro; y una copiadeclase
  misma movida por hasta 5 % de cada lado.
- **Detector simulado**, el cual ve los objetos limpios sólo:  pierde 5 % de ellos; pronostica
  otra clase para 4 % en confianza 0.5 a 0.75, *otherwise la clase derecha en una confianza
  triangular encima 0.55 a 0.99 (modo 0.9); movimientos cada borde por ruido Gaussiano (*σ 4 % del lado para
  #puesto, 5 % en escala de registro para medida); y añade uno 30-píxel caja de fondo a 30 % de ventajas en
  confianza 0.3 a 0.7.
- **Puntuando:** para cada clase, el marcador de una #sello es su hallazgo más alto de aquella clase, 0 sin uno;
  unas cuentas duplicadas para ambas #sello de su par. El inyectó los errores de aquella clase son *ranked
  contra el 212 etiqueta nada tocó; la #sello unos duplicados de copia es tampoco. *K Es 12.
  La precisión mediana es el paso -área sensata bajo la precisión-retirar curva, con las #sello de marcadora
  igual recuperaron juntas. El *outscore la tasa es la acción  de (inyectado, limpio) los pares en qué la
  #sello inyectada puntúa más altos, liga contar mitad (*ROC *AUC).

| La clase | Inyectó *flagged | Limpio *flagged | Precisión en 12 | precisión Mediana | *Outscore tasa |
| --- | --- | --- | --- | --- | --- |
| *`class` | 10 de 12 | 9 de 212 | 0.8333 | 0.8194 | 0.9123 |
| *`geometry` | 11 de 12 | 2 de 212 | 0.9167 | 0.9167 | 0.9579 |
| *`duplicate` | 12 de 12 | 3 de 212 | 0.75 | 0.8856 | 0.9941 |

La prueba clava estos números y requiere cada amable de lograr al menos 0.7 precisión en *K, 0.75
precisión mediana y un 0.9 *outscore tasa. Un detector que pronostica clases y cajas aleatorias cae
abajo todo tres para *`class` y *`geometry`. Sin la ponderación de confianza, *`class` gotas a 0.5
precisión en *K. Qué el *fixture perdido asoma los límites del método:

- Un error de clase es invisible cuándo el detector hace la misma equivocación. Junto a un vecinodeclase misma
  legítimo también puede acaecer un *`geometry` hallazgo: paresdeclase misma están emparejados primero,
  así que la predicción del vecino toma la #sello.
- Una caja movida o crecido pasado *`match_iou` es ya no *paired con su predicción, así que no es un
  *`geometry` hallazgo. La comparación ve un perder y un falso positivo en cambio.
- Dos de las #sello limpias *flagged como mentira de duplicados bajo un inyectó caja movida: el par es real,
  pero unos nombres de hallazgo duplicados tanto #sello y no puede decir cuál es mal. El tercio es a medias de un
  par llenado legítimo en *IoU 0.81, por encima de *`duplicate_iou`; una copia inyectada de su socio
  *overlaps lo demasiado.
- Limpio *`class` los hallazgos provienen las confusiones propias del detector, en confianza hasta 0.75.

## Anotaciones desaparecidas

El informedeanotación desaparecida sugiere objeta un modelo encontrado que ninguna #sello en un *dataset  portadas
de tronco.  Es un leído-diagnóstico único junto al informe de calidad, gusta
[sospechoso *annotations](#suspect-annotations): **cada sugerencia es una sugerencia , no una omisión
confirmada**, y su *`reason` dice tan. Nada está escrito: ninguna #sello está añadida, ningún progreso o revisar
movimientos estatales, y una sugerencia nunca acaece una #sello en su propio. Unos carices de persona y #sello a través de
la corrección normal-lote *workflow.

```python
evidence = MissingEvidence(predictions=(...), negatives=(...), ignored=(...))
quality.assess_missing_annotations(dataset.id, evidence)
quality.assess_missing_annotations(
    dataset.id, evidence, MissingThresholds(class_confidence={"person": 0.7})
)
```

| Llamada | de superficie |
| --- | --- |
| *SDK | *`QualityService.assess_missing_annotations(dataset_id, evidence=None, thresholds=None)` |
| *SDK, dentro de un alcance | *`QualityService.assess_scoped_missing_annotations(project_id, scope, evidence=None, thresholds=None, *, expected_revision=None, expected_schema_version=None)`: ve [descubrimiento dentro de un *scope](#discovery-within-a-scope) |
| RESTO | ninguno: un [pretendido *limit](surfaces.md#intended-limits) |
| CLI | *`visionset dataset missing-annotations -p PROJECT [--predictions FILE] [--min-confidence X] [--class-confidence CLASS=X ...] [--json]` |
| *MCP | *`get_missing_annotations(project, predictions?, negatives?, ignored?, min_confidence?, class_confidence?, ...)` |

Todo tres regreso el mismo informe para el mismo estado, evidencia y umbrales. Las #CLI salidas 0
siempre que el informe estuvo producido. Su *`FILE` es *`{"predictions": [...], "negatives": [...],
"ignored": [...]}`; un sospechoso-lima de predicciones de la anotación está aceptada como  es.

### Qué la evidencia es

- **Predicciones los pases de visita en**, en la misma forma como
  [sospechoso *annotations](#where-the-evidence-comes-from): *`model`, un *`id` distinto dentro del modelo,
  *`unit_id`, *`label_class`, *`bbox` y *`confidence`. El informe No corre ningún modelo, así que ningún *runtime
  la admisión está consultada aquí: el detector  corres, y su admisión, estancia vuestra elección explícita.
  Cada modelo está pesado en su propio.
- ***Negatives Unos estados de persona**: las regiones revisadas y encontrados para aguantar ningún objeto de *`label_class`
  (cada clase cuándo  es *null), o el marco entero cuándo *`bbox` es *null.
- **Ignoró regiones**: sitios ninguna sugerencia tendría que provenir, como una multitud, un cartel o un
  reflejo, en la misma forma.

Cada *`unit_id` es la ventaja de un miembro de tronco *id o una ocurrencia de marco de uno; cualquier cosa más está rechazada
con *`ASSET_NOT_IN_DATASET`. Una región aplica a su ventaja en cada ocurrencia de él. Como máximo 100,000
predicciones y 10,000 *negatives e ignoró regiones cada está aceptado.

**Qué lejos una persona juzgó cada ventaja** decide lo que una predicción encima  puede significar:

| Ventaja | Cuándo | Una predicción encima él |
| --- | --- | --- |
| *`labeled` | al menos uno de sus #sello estuvo juzgado (el [sospechoso-anotación *rule](#where-the-evidence-comes-from)) | puede ser un *`missing` sugerencia |
| *`reviewed_empty` | no tiene ninguna #sello, y un trabajo lo resolvió tan *`annotated` o *`accepted` | sólo puede ser un *`reviewed_negative` sugerencia |
| *`unreviewed` | tampoco:  es *unlabeled, o los controles sólo etiqueta nadie juzgó | está contado en *`tally.on_unreviewed` y nunca sugirió |

Un *unreviewed la ventaja es marcaje inacabado , no una omisión, así que  queda a la anotación
*workflow.

### Cómo una predicción acaece una sugerencia

Para cada modelo y cada unidad, en orden, cada tierras de predicción en exactamente uno coloca:

1. Bajo la confianza de su clase (*`class_confidence`, más *`min_confidence`), o sin un marcador:
   *`below_confidence`.
2. Una caja que no es medible, más pequeño que *`min_area` píxeles cuadrados, o completamente fuera del marco
   cuándo la ventaja graba su medida: *`rejected_geometry`.
3. Clase-supresión duplicada consciente, más seguro primero: una caja *overlapping una caja mantenida de la misma
   clase en *IoU *`duplicate_iou` o más es *`suppressed`. Otras clases nunca suprimen cada cual otro.
4. En un *`unreviewed` ventaja: *`on_unreviewed`.
5. [La predicción *comparison](#comparing-predictions-with-confirmed-annotations) está emparejando bajo
   *`box_iou` con *`iou_threshold = match_iou`, contra **cada #sello almacenada** en la ventaja, juzgado
   o no: una #sello pendiente ya cubre qué  cubre. Paresdeclase misma son *`matched`; una
   predicción dejó encima y *paired con una #sello de otra clase es un *`class_mismatch`, el cual es
   [un sospechoso *annotation](#suspect-annotations), no un desaparecido un.
6. Qué queda y mentiras en una región ignorada (al menos *`region_cover` de su interior de caja él, y la clase de la
   región, si cualquiera, su propio): *`ignored`.
7. El resto es una sugerencia : *`reviewed_negative` en un *`reviewed_empty` ventaja o dentro de un declarado
   negativo, *`missing` *otherwise.

| Umbral | *Default | Gama |
| --- | --- | --- |
| *`min_confidence` | 0.5 | 0 a 1 |
| *`class_confidence` | ninguno | un nombre de clase de 1 a 255 caracteres y un valor de 0 a 1; como máximo 1,000 clases |
| *`match_iou` | 0.5 | encima 0, como máximo 1 |
| *`duplicate_iou` | 0.7 | encima 0, como máximo 1 |
| *`region_cover` | 0.5 | encima 0, como máximo 1 |
| *`min_area` | 0 | 0 o más, finitos |

Un umbral omitido toma su *default. Un valor fuera de gama o no finito está rechazado con
*`INVALID_MISSING_THRESHOLDS` antes de que cualquier cosa está leída. Predicción repetida *ids dentro de un modelo, o
listas sobre sus tapones, es un error de validación. Las cajas únicas están medidas.

### Qué un informedeanotación desaparecida lleva

*`version` (Actualmente 1), *`subject_id` (el *dataset  *id), *`labeled_assets`,
*`reviewed_empty_assets` y *`unreviewed_assets`, *`models` (ordenado, distinto), *`predictions`,
*`negatives` y *`ignored_regions` (cuántos estuvieron pasados), el *`thresholds`, el *`tally`
(*`below_confidence`, *`rejected_geometry`, *`suppressed`, *`on_unreviewed`, *`matched`,
*`class_mismatch`, *`ignored`), *`count` con el exactos *`missing_count` y *`negative_count`,
*`suggestions`, *`truncated` y *`limits`. La cuenta y *`count` añadir hasta *`predictions`.

Cada sugerencia ha *`kind`, *`score` (la confianza, redondeado a 4 sitios), *`model`,
*`prediction_id`, *`asset_id`, *`unit_id` (la ventaja u ocurrencia de marco la predicción nombró, así que una
ventaja asomada en dos ocurrencias mantiene la ocurrencia cada sugerencia provino; cada ocurrencia es
su unidad propia , así que uno objeta pronosticado en dos ocurrencias es dos sugerencias ), *`label_class`,
*`bbox`, *`confidence`, *`overlap` (el más altos *IoU de su caja con cualquier #sello almacenada en la ventaja, 0
sin un) y *`reason`. Cada *`missing` filas de sugerencia antes de cada *`reviewed_negative` un,
entonces por marcador, más alto primero, entonces por unidad *id, predicción *id y modelo, estado tan igual y las entradas
dan bytes iguales en cualquier orden de entrada. Como máximo 20 está listado; las cuentas son exactas y *`truncated`
dice cuándo la lista estuvo cortada. El informe No lleva ningún tiempo.

### Descubrimiento dentro de un alcance

*`assess_scoped_missing_annotations` Aplica la misma regla a una parte de un proyecto en vez del
tronco entero, así que una persona puede pedir encima demanda sobre la imagen o lote delante de ellos.  Está
leído-único y *stateless como el *dataset informe: nada está escrito, ningún estado está añadido a un lote,
trabajo o ventaja, y nada sobre una carrera está almacenado.  Es en el *SDK sólo; el editor, acotado atropella
 selecciones y lotes, y las otras superficies están seguidas por
[#1900*](https://github.com/Robomous/VisionSet/issues/1900),
[#1901*](https://github.com/Robomous/VisionSet/issues/1901) y
[#1902*](https://github.com/Robomous/VisionSet/issues/1902).

```python
scope = DiscoveryScope.selection(batch.id, asset_ids=[asset.id])
report = quality.assess_scoped_missing_annotations(project.id, scope, evidence)
again = quality.assess_scoped_missing_annotations(
    project.id, scope, evidence, expected_revision=report.scope_revision
)
```

| Modo | de | Unidades | de Nombres de alcance | *Schema una clase está comprobada en contra |
| --- | --- | --- | --- | --- |
| *`DiscoveryScope.asset(asset_id, occurrence_ids=())` | una ventaja del proyecto | la ventaja en cada ocurrencia, o sólo las ocurrencias nombraron | *`diagnostic` | el proyecto  activo *schema |
| *`DiscoveryScope.batch(batch_id)` | un lote del proyecto | cada miembro | por estado de lote, bajo | el alfiler del lote |
| *`DiscoveryScope.selection(batch_id, asset_ids=(), occurrence_ids=())` | ventajas y ocurrencias de marco interior un lote | las ventajas en cada ocurrencia, y las ocurrencias nombraron | por estado de lote, bajo | el alfiler del lote |
| *`DiscoveryScope.release(release_id)` | una emisión del proyecto  *dataset | cada miembro, con su congelado etiqueta | *`diagnostic` | la emisión  *schema versión y clases |

| Lote Modo | estatal | Qué  significa |
| --- | --- | --- |
| *`draft` | rechazó: *`DISCOVERY_SCOPE_NOT_READY` | ningún *schema está clavado antes de que aprobación |
| *`approved`, *`in_annotation` | *`editable` | el lote es abierto: una persona etiqueta qué está encontrado en el lote él, a través de la anotación normal escribe |
| *`completed` | *`diagnostic` | la obra resuelta es adelante-único: qué está encontrado está corregido a través de un [corrección *batch](batches.md#corrections-open-on-the-labels-that-are-already-there) |

Descubrimiento él nunca escribe en cualquier modo, y el modo concede nada: cada escribir todavía pasa por
 el lote, trabajo y ventaja-puertas de progreso. Una ventaja solitaria es *`diagnostic` porque  nombra ningún
lote para obrar en; para buscar omisiones en un lote abierto, uso una selección. Una emisión está juzgada en
las #sello  congeló, no encima hoy es: un miembro con #sello es *`labeled`, un vacío uno
*`reviewed_empty`, y un miembro el publicar consentido a tan *unreviewed es *`unreviewed`. La emisión
y su manifestar es sólo leído.

La evidencia es igual como el *dataset el informe es. Una predicción, región negativa o ignorada que nombra una
unidad fuera del alcance no es pesado:  está contado en *`outside_scope`, así que una lima de predicciones
puede ser pasada a varios *scoped carreras.

**Negativas.** Un alcance fuera del proyecto lee tan desaparecido, nunca tan prohibido:  hay no
por-autorización de persona, así que otro proyecto es o *workspace  lote, la ventaja o la emisión es
*`BATCH_NOT_FOUND`, *`ASSET_NOT_FOUND` o *`RELEASE_NOT_FOUND`, y un proyecto desconocido es
*`PROJECT_NOT_FOUND`.

| Código | Cuando |
| --- | --- |
| *`ASSET_NOT_IN_BATCH` | una selección nombra una ventaja su lote no aguanta |
| *`FRAME_OCCURRENCE_NOT_FOUND` | una ocurrencia nombrada no existe, no es el *scoped la ventaja es, o no es en el lote de la selección. Estos leen igual, y el mensaje resuena no *id, así que una visita no puede decir una ocurrencia desconocida de uno de otro proyecto |
| *`DISCOVERY_SCOPE_NOT_READY` | un lote de borrador, o un alcance de ventaja en un proyecto sin *schema |
| *`EMPTY_DISCOVERY_SCOPE` | una selección que nombra nada. Evidencia que nombra nada no es rechazado:  da un informe vacío |
| *`LABEL_CLASS_NOT_IN_SCHEMA` | un en-predicción de alcance nombra una clase el alcance  *schema no declara, como una clase publicada después de un lote completó |
| *`DISCOVERY_SCOPE_STALE` | *`expected_schema_version` no es el alfiler del alcance, o *`expected_revision` no es su *`scope_revision` ahora |

**El informe** es un *`ScopedMissingReport`: el *`scope` como dado (*ids ordenado y distinto), *`mode`,
*`project_id`, el *`schema_version` comprobado en contra, *`scope_revision`, *`evidence_revision`,
*`outside_scope`, y *`report`, el [desaparecido-anotación *report](#what-a-missing-annotation-report-carries)
de las ventajas del alcance, cuyo *`subject_id` es la ventaja, lote o liberar *id.

- *`scope_revision` Es un *SHA-256 digiere de qué estuvo leído: el alcance, el modo, el estado de lote, el
  *schema versión, una emisión es manifestar *hash, las unidades y las ocurrencias nombraron con la ventaja
  cada cual pertenece a, y para cada ventaja su medida de marco, qué lejos una persona lo juzgó y cada
  #sello  *id,
  [*revision](annotations.md#keyframes-a-judged-annotation-at-an-occurrence), *provenance y
  confianza. No lleva ningún tiempo.
- *`evidence_revision` Es un *SHA-256 digiere de la evidencia suministrada, en cualquier orden, y los
  umbrales.

**Repite carreras.** Las revisiones iguales dan un informe igual, byte para byte, en cualquier orden de entrada. Una
sugerencia una persona aceptó acaece una #sello, el cual empareja la predicción en la carrera próxima, así que
 está ido y *`scope_revision` ha cambiado. Una sugerencia una persona rehusó vuelve a no ser que el
rechazo está pasado como negativo, el cual lo hace un *`reviewed_negative` sugerencia; el
*`evidence_revision` cambios y el *`scope_revision`  no. Cualquier cambio a una #sello, una reseña,
el estado de lote o el alfiler cambia *`scope_revision`, y una visita que pases la revisión  lee
tan *`expected_revision` está rechazado con *`DISCOVERY_SCOPE_STALE` en vez de suplente en un *stale
respuesta. Nada recuerda lo que una carrera más temprana asomó.

### Medido encima aguantado-fuera de omisiones

El método seleccionado es el  encima en su *default umbrales. No otro método estuvo comparado.
*`tests/kernel/test_missing_annotation_evaluation.py` Carreras él en un sembrado sintético *fixture: ningún
contenido de imagen, ningún modelo real, ningún público *dataset. Los números describen que *fixture únicos y decir
nada sobre un detector real.

- **#Sello:** 80 juzgó ventajas de 640 × 480, dos a cuatro boxea cada cual de clases *`car`, *`person` y
  *`van`, uno por verjade160 píxeles celda. Cada cuarta ventaja también aguanta una multitud de tres ladodecajas
  de clase misma por lado, vecinos *overlapping en *IoU 0.29 a 0.54. Diez más las ventajas están confirmadas
  vacías.
- **Aguantado-fuera de omisiones:** 24 #sello sacaron, 8 de ellos de multitudes y 16 en otro lugar, nunca la última #sello de una
  ventaja.  Son el *positives.
- **Detector simulado**, el cual ve cada objeto, aguantó fuera o no:  pierde 5 %; pronostica otra
  clase para 4 % en confianza 0.5 a 0.75, *otherwise la clase derecha en una confianza triangular
  encima 0.55 a 0.99 (modo 0.9); movimientos cada borde por ruido Gaussiano (*σ 4 % del lado para #puesto,
  5 % en escala de registro para medida); pronostica una segunda caja para 10 % de objetos en 0.8 tiempo la
  confianza; añade uno 30-píxel caja de fondo a 30 % de ventajas en confianza 0.3 a 0.7; y
  dispara sobre un cartel en una celda vacía de cada décima ventaja, el cual está pasado como una región ignorada.
- **Puntuando:** un *`missing` la sugerencia encuentra un aguantado-fuera objeto de su clase en su ventaja en *IoU 0.5
  o más, cada objeto como máximo una vez, *greedily por *IoU. La precisión es la acción  de sugerencias que
  encuentra uno, retirar la acción de aguantado-fuera de los objetos encontraron. Las sugerencias son *ranked por marcador; precisión
  en *K (*K = 24) y precisión mediana (el paso-área sensata bajo la precisión-retirar curva, los lazos
  recuperaron juntos) leyó que *ranking.

| Los encuadres | Sugirieron | Fundar | Encontrado en Precisión | de multitudes | Retira | Precisión en 24 | precisión Mediana |
| --- | --- | --- | --- | --- | --- | --- | --- |
| *defaults | 45 | 24 de 24 | 8 de 8 | 0.5333 | 1.0 | 0.8333 | 0.9017 |
| *`duplicate_iou` 1.0 (ninguna supresión) | 68 | 24 de 24 | 8 de 8 | 0.3529 | 1.0 | 0.6667 | 0.6442 |
| *`min_confidence` 0.7 | 20 | 20 de 24 | 7 de 8 | 1.0 | 0.8333 | 0.8333 | 0.8333 |

La prueba clava estos números y requiere el *defaults para lograr 0.5 precisión, 0.8 retira y 0.75
precisión mediana; un detector que pronostica clases y cajas aleatorias encuentra nada. La supresión
saca 23 mismo-clase cajas duplicadas en el *defaults sin perder un aguantado-fuera objeto. Nada en un marco
vacío confirmado y nada en una región ignorada acaecía un *`missing` sugerencia. Qué el *fixture espectáculos
sobre los límites del método:

- En el *defaults, 18 de las 21 sugerencias que encuentra nada es cajas de fondo  puntuando 0.5 a
  0.7. La confianza del detector es el defensa único en contra les, y un por-clase
  *`class_confidence` es el @knob; en 0.7 ellos todos van, con 4 aguantados-fuera de objetos.
- El otros 3 son un *labeled la segunda caja del objeto *overlapping el primer bajo *`duplicate_iou`: la
  #sello empareja una caja, y el otro queda encima.
- Un aguantado-fuera objetar el detector pierde, o nombres con otra clase junto a una #sello él entonces pares
  con, no puede ser sugerido. La confianza no es calibrada, tan marcadores de dos modelos no son
  comparables.
- Dos objetos reales de una clase *overlapping en *`duplicate_iou` o más derrumbamiento a una predicción
  antes de emparejar, así que el segundo nunca es sugirió.

### Descubrimiento verificado *fixtures

Puntuando las sugerencias en contra aguantadas-fuera de los objetos necesita remisiones nadie duda y un aguantado-fuera puesto el
método nunca adaptado a. *`visionset.kernel.domain.discovery_fixtures` Estados tanto como manifestar de
valores, sin medios de comunicación y ningún modelo.  Es un *SDK módulo y un guión; sin descanso, CLI o *MCP la superficie
lo lee.

- ***Provenance:** Un *fixture es sintético, con la semilla que lo reconstruye, o público, con su
  fuente *URL, y siempre lleva una licencia. *`scripts/build_discovery_fixture.py` Escribe el
  sintético un: multitudes densas, escenas escasas, objetos pequeños y *occluded pares, cajas y polígonos,
  con regiones ignoradas y negativas. El contenido de una imagen *hash es el *SHA-256 de su descripción
  de escena, y la misma semilla da igual manifestar byte para byte. Las máscaras se mantienen con el
  modelo, el generador  no *emit les.
- **Particiones y denominadores:** cada imagen es *`adaptive`, los cuales pueden alimentar bancos de ejemplo y
  calibración, o *`held_out`, el cual es sólo puntuado. El manifestar declara por partición las
  imágenes, las remisiones y cuántos están verificados, ambiguos o *unverified, y un manifestar de quién
  declaró las cuentas difieren de sus remisiones está rechazada. Retira está medido encima verificó
  remisiones sólo.
- ***Completeness Y verificación:** un aguantado-fuera la imagen tiene que ser marcada completo (cada objeto en él
  es una remisión) y puede aguantar ningún *unverified remisión. Una remisión verificada nombra quién lo comprobó;
  un *`ambiguous` uno nunca es un golpe ni un perder.
- **Aislamiento:** *`DiscoveryFixture.assert_isolated()` cria *`BenchmarkLeakage` cuándo un aguantado-fuera y
  un *adaptive la imagen comparte un grupo, una fuente o los bytes de una imagen, el mismo control el
  [secuencia *benchmark](performance.md#benchmarking-sequence-auto-labeling) aplica a su ruptura.
- **Emparejando:** la regla está declarada una vez por *fixture y pasado a *`judge(rule, image, class, box,
  geometry)`: clase-consciente o no, un *overlap umbral, y una portada de región para regiones ignoradas y
  negativas. Una máscara o remisión de polígono está medida bajo su propio métrico contra una predicción de
  la misma geometría, y por cajas *IoU contra su alcance *otherwise. Una predicción es *`ambiguous`,
  fuera de cada denominador, cuándo su remisión mejor se es ambiguo, cuándo una remisión
  de subcampeón *overlaps lo dentro *`threshold_band` del umbral y dentro *`tie_margin` del
  mejor, o cuándo su *overlap es dentro de *`threshold_band` bajo el umbral. *Otherwise  Es un
  *`match`, *`ignored`, *`negative` o *`unmatched`. Una predicción *overlapping una remisión ambigua
  bajo aquella banda está juzgada como cualquier otro, así que  puede ser *`unmatched`.

## Reseña *queues

Una reseña *queue candidatos de reseña de los órdenes para una persona para mirar en: qué #sello de sospechoso, objeto
desaparecido sugerido u otra tarea para abrir primero. Él filas sólo lo que los suministros de visita, bajo pesos
la visita puede cambiar, y está leído sólo como los informes encima: **cada elemento es un candidato para
revisar , no un error confirmado**. Nada es *labeled, ninguna ventaja, lote, trabajo o movimientos de anotación, y
#ninguno carreras de modelo, tan *runtime la admisión se queda el paso explícito  es *wherever las predicciones están hechas.
Él  no *retrain cualquier cosa y hace ninguna reclamación sobre un modelo entrenado en qué está revisado.

```python
evidence = review_evidence(suspect=suspect_report, missing=missing_report, reviewed=done)
quality.rank_review_queue(dataset.id, evidence)
quality.rank_review_queue(
    dataset.id,
    evidence,
    ReviewQueueParameters(size=20, weights=ReviewWeights(diversity=2.0), max_per_sequence=3),
    embedding_model=model,
)
```

| Llamada | de superficie |
| --- | --- |
| *SDK | *`QualityService.rank_review_queue(dataset_id, evidence=None, parameters=None, *, embedding_model=None)` |
| RESTO | *`POST /datasets/{id}/review-queue?size=&seed=&...` con ente *`{"candidates": [...], "suspect_report": REPORT, "missing_report": REPORT, "reviewed": [...], "reopen": [...], "reopen_all": false}` |
| CLI | *`visionset dataset review-queue -p PROJECT [--evidence FILE] [--size N] [--seed N] [--reopen KEY ...] [--reopen-all] [--vectors] [--json]` |
| *MCP | *`get_review_queue(project, candidates?, suspect_report?, missing_report?, reviewed?, reopen?, reopen_all?, size?, seed?, ...)` |

Cada regresos de superficie igual *queue para el mismo estado, evidencia y parámetros. Las #CLI salidas 0
siempre que el *queue estuvo producido; su *`FILE` es *`{"candidates": [...], "suspect": REPORT,
"missing": REPORT, "reviewed": [...], "reopen": [...]}`, donde cada cual *`REPORT` es el *`--json`
salida de *`dataset suspect-annotations` o *`dataset missing-annotations`. *`--vectors`, y
*`use_vectors` sobre *MCP y RESTO, diversidad de medida con el comisariado *embedding el modelo es almacenó
vectores. Encima DESCANSAR un *malformed informe, un repetido clave o un *`reopen` tono que no fue revisado es
422 *`VALIDATION_ERROR`.

### Qué un candidato es

Un candidato tiene un *`key` distinto dentro de la evidencia (1 a 1,024 caracteres), un *`kind` (cualquier #sello
de 1 a 64 caracteres), un *`unit_id` (la ventaja de un miembro de tronco *id o una ocurrencia de marco de uno; cualquier cosa
más está rechazada con *`ASSET_NOT_IN_DATASET`), un *`label_class`, y opcionalmente el *`annotation_id`
 es aproximadamente, un *`model`, un *`reason`, y su evidencia:

- *`probabilities`: Una **distribución de clase llena**, al menos dos clases cuya suma de probabilidades a 1
  dentro 0.001;
- *`disagreement`: qué fuertemente la evidencia discrepa con qué está almacenado, en [0, 1];
- *`confidence`: un modelo está informado confianza  en su #sello propia, en [0, 1].

*`review_evidence` Complexiones la evidencia de candidatos  aguantas y de qué un
[*suspect](#suspect-annotations) y un [desaparecido-*annotation](#missing-annotations) lista de informe. Un
hallazgo acaece un *`suspect_class`, *`suspect_geometry` o *`suspect_duplicate` candidato *keyed
*`suspect/KIND/MODEL/ANNOTATION/RELATED` (*`-` para ningún modelo) y una sugerencia un *`missing` candidato
*keyed *`missing/MODEL/PREDICTION`; cada cual lleva el marcador de su informe como *`disagreement`, su razón, y
su unidad *id, así que una ocurrencia mantiene su identidad propia. Un *`reviewed_negative` la sugerencia contradice
lo que una persona declaró, así que  acaece un *`missing_reviewed_negative` candidato que es ya
revisó. Cada listas de informe como máximo 20 entradas: *`sources` récords cada informe utilizado con su
exacto *`count`, cuántos lo *`listed` y si  era *`truncated`. Para un más largo *queue, complexión los
candidatos de vuestra evidencia propia. Como máximo 10,000 candidatos y 10,000 revisó los tonos están aceptados.

### Revisó candidatos y reapertura

*`reviewed` Nombres los tonos una persona ya revisó;  quedan fuera del *queue y contados en
*`reviewed_excluded`. *`reopen` Los nombres revisaron tonos a *queue otra vez, y *`reopen_all` reabre cada un;
un elemento reabierto dice tan en *`reopened` y su razón. Un *`reopen` tono que no fue revisado es un
error de validación. Un candidato cuyo *`annotation_id` es ya no almacenado en su ventaja estuvo obrada encima
desde su evidencia estuvo reunida, o nunca fue uno de sus #sello:  está contado en *`gone`, nunca
*queued, así que un *mistyped *id gotas su candidato más que rechazar la llamada.

### Cómo el *queue es *ranked

El *queue está construido *greedily, como máximo *`size` elementos. En cada paso cada candidato abierto coge tres
componentes , cada normalizado en su propio a [0, 1]:

| Componente | el valor Crudo | Normalizado |
| --- | --- | --- |
| *`uncertainty` | la entropía normalizada de *`probabilities` (*`uncertainty=entropy`, el *default) o uno *minus el margen entre su copa dos (*`margin`); sin una distribución llena, el *proxy *`disagreement`, más uno *minus *`confidence`, más 0 | *min-*max sobre los candidatos elegibles; 0 para todo cuando  son iguales |
| *`diversity` | la distancia al elemento más cercano ya *queued: codicioso *k-centrar | dividido por el más grande tal distancia entre los candidatos abiertos; 1 para todo el mundo en el primer paso |
| *`coverage` | cuántos de su clase y su grupo (la secuencia  sienta en, o su ventaja cuándo  es en ninguno) el *queue no aguanta todavía | dividido por la mayoría de candidato muy abierto añade |

El candidato con el más alto *weighted malo del tres está tomado. Un lazo, después de redondear el marcador
a 9 sitios, va al candidato más temprano en una permutación de los tonos dibujados de *`seed`, y el
elemento dice *`tied`. *`max_per_class` Y *`max_per_sequence` tapón cuántos elementos una clase o una
secuencia pueden tomar; un candidato que pasaría un tapón no es abrir, y cuándo los tapones paran el
*queue antes de que *`size` el resto está contado en *`held_by_quota`.

La distancia entre dos candidatas es a medias el *cosine distancia de sus ventajas' almacenados vectoresdeimagen
entera bajo *`embedding_model` (*`vector`), o la acción de ventaja, clase y grupo  difieren en
(*`categorical`). Los dos no son en balanza comparable, así que uno *queue utiliza uno de ellos: vectores sólo
cuándo la ventaja de cada candidato elegible aguanta un utilizable un, categórico *otherwise. Los vectores están leídos
sólo para los candidatos' ventajas, y sólo cuándo  hay como máximo 500; *`vector_reason` dice por qué ninguno
estuvo utilizado. La secuencia de una ocurrencia
de marco es su fuente; una unidad de ventaja es es la fuente de su primera ocurrencia.

| Parámetro | *Default | Gama |
| --- | --- | --- |
| *`size` | 50 | 1 a 500 |
| *`weights` (*`uncertainty`, *`diversity`, *`coverage`) | 1, 1, 1 | cada cual 0 a 1,000, al menos uno encima 0 |
| *`seed` | 0 | 0 a 2,147,483,647 |
| *`uncertainty` | *`entropy` | *`entropy` o *`margin` |
| *`max_per_class`, *`max_per_sequence` | ninguno | 1 a 10,000 |

Un valor fuera de gama o no finito, o cada peso 0, está rechazado con
*`INVALID_REVIEW_QUEUE_PARAMETERS` antes de que cualquier cosa está leída. Ninguno del *defaults está calibrado. La
incertidumbre cruda está redondeada a 9 sitios antes de que  está normalizado, tan los valores iguales pero para ruido de flotador
normaliza igualmente. Cada paso pesa cada candidato abierto, así que el coste crece con *`size` tiempo el
número de candidatos: segundos, no milisegundos, en 10,000 candidatos y un *`size` de 500.

### Qué una reseña *queue lleva

*`version` (Actualmente 1), *`subject_id` (el *dataset  *id), el *`parameters`, un leído-único *`note`,
*`workspace_revision` (un digerir de qué estuvo leído: la ventaja de cada candidato, revisión de #sello y
secuencia, y los vectores utilizados), *`evidence_revision` (un digerir de la evidencia suministrada, en cualquier
orden), *`sources`, *`embedding_model`, *`vectors` (candidatos elegibles' ventajas con un vector) y
*`vector_reason`, entonces las cuentas *`candidates`, *`gone`, *`reviewed_excluded`, *`eligible`,
*`reopened`, *`queued`, *`remaining`, *`held_by_quota` y *`ties`, *`uncertainty_sources` (cuántos
candidatos elegibles tomaron cada fuente), y *`items`. Parámetros y revisiones iguales dan un iguales
*queue; el *queue lleva ningún tiempo.

Cada elemento tiene su *`rank`, *`key`, *`kind`, *`unit_id`, *`asset_id`, *`annotation_id` con su actual
*`annotation_revision`, *`sequence_id`, *`label_class`, *`model`, *`score` (el *weighted malo, redondeado
a 4 sitios), el tres *`components`, el crudo *`uncertainty` y su *`uncertainty_source`
(*`entropy`, *`margin`, *`disagreement`, *`confidence` o *`none`), el *`distance` al elemento
más temprano más cercano con su *`distance_basis`, *`adds_class` y *`adds_group`, *`tied`, *`reopened`, un
*`reason`, y el candidato  propio *`evidence` texto.

### Medido en un grupo de reseña sintético

El método seleccionado es el  encima. *`tests/kernel/test_review_queue_evaluation.py` Compara cuatro
*orderings de uno sembró grupo de candidato sintético: ningún contenido de imagen, ningún modelo real, ningún *annotator
y no público *dataset. Los números describen aquel grupo sólo.

- **Grupo:** 12 secuencias de 10 marcos, cada marco con un 16-vector de unidad dimensional cercano el centro de su
  secuencia, dos candidatos un marco (240), de clases *`car`, *`person`, *`van` y *`bike` en
  acciones 0.5, 0.25, 0.15 y 0.1. Los errores están dibujados a razón de 0.06 por *default, 0.45 en seis
  sembró clase y secuencia duras pares, y 0.7 en uno **cercano-secuencia duplicada** de quién 20
  candidatos son todo *`car`, cuyos marcos casi coinciden, y cuya evidencia es un cercano-distribución
  plana; 30 candidatos son errores , 9 de ellos en aquella secuencia. Un grupo de error es una secuencia  y la clase que aguanta un error;  hay 14.
- **Evidencia simulada:** 40 % de los otros candidatos llevan una distribucióndecuatro clases cuya acción
  superior es 0.3 a 0.75 para un error y 0.45 a 0.95 *otherwise, 40 % un *`disagreement` de 0.35 a
  0.95 o 0.05 a 0.8, y 20 % un *`confidence` de 0.3 a 0.8 o 0.45 a 0.99, así que la evidencia
  *overlaps.
- ***Orderings:** Un orden aleatorio (el malo de 20 semillas), el *queue con pesos 1, 0, 0
  (la incertidumbre única), 0, 1, 0 (la diversidad única), y el *defaults 1, 1, 1, todo con vectores y
  semilla 0.
- **Puntuando en *K = 20 y 40:** precisión en *K es la acción del primer *K aquello es errores ;
  cobertura la acción de grupos de error con un error entre ellos; y **esfuerzo simulado por el error
  encontrado** tasa el primer *K en orden bajo un hecho-modelo costado arriba, nunca medido *annotator dato:
  1 para revisar un elemento, 0.5 más cuándo  es en otra secuencia que el anterior un, y 1, 2 o
  3 más para corregir una clase, una geometría o un objeto desaparecido. "Cercano-los duplicados" cuenta elementos del
   cercanos-secuencia duplicada.

| Ordenando | Precisión en 20 | Cobertura en 20 | esfuerzo Simulado por error en 20 | Cercano-duplicados en 20 | Precisión en 40 | Cobertura en 40 | esfuerzo Simulado por error en 40 | Cercano-duplicados en 40 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| aleatorios (malos de 20 semillas) | 0.1375 | 0.1714 | 12.4545 | 1.95 | 0.135 | 0.3143 | 12.662 | 3.85 |
| incertidumbre sólo (pesos 1, 0, 0) | 0.6 | 0.4286 | 3.875 | 12 | 0.45 | 0.5714 | 4.9722 | 18 |
| diversidad sólo (pesos 0, 1, 0) | 0.05 | 0.0714 | 31.5 | 1 | 0.075 | 0.2143 | 21.8333 | 1 |
| combinados (*defaults 1, 1, 1) | 0.4 | 0.5 | 5.8125 | 1 | 0.3 | 0.6429 | 7.0417 | 1 |

La prueba clava estos números y la mesa, requiere el combinó *queue para cubrir más grupos de error
que incertidumbre sólo y para batir el orden aleatorio en ambas precisión y cobertura, y comprueba
que un grupo cuyos errores son *shuffled fuera de la evidencia pierde que precisión. Qué los espectáculos
de grupo, y qué él  no:

- La incertidumbre sólo pasa 12 de sus primeros 20 elementos encima uno cercano-secuencia duplicada y encuentra 6 de
  los 9 errores de aquella secuencia, los cuales son uno  equivocación repetida. El combinado *queue toma un elemento
  allí y propagaciones encima más secuencias y clases: cobertura más alta, precisión más baja y un esfuerzo
  simulado más alto por error encontró. Qué comercio adapta una reseña depende encima si repitió los errores
  valen encontrar uno por uno; los pesos son el @knob .
- La diversidad sólo ignora la evidencia y  peor que #casualidad en este grupo: *k-favores de centro
  enmarca lejos del resto, y los errores aquí no son.
- La incertidumbre *proxies está mezclado encima una escala, así que un grupo cuyos candidatos llevan clases diferentes
  de filas de evidencia les en contra cada cual otro como si  eran comparables; no son calibrados.
- El modelo de coste está inventado para hacer la columna de esfuerzo *computable. No es una medida de cualquier
  *annotator, y ninguna curva de aprendizaje estuvo corrida, así que nada aquí dice que revisando en este orden
  entrena un modelo mejor.

## *Embedding Evidencia

El *embedding-informe de evidencia dice que qué miembros de tronco llevan almacenados *embeddings y cuál almacenó
los vectores son *stale.  Es un separado, leído-informe único junto al informe de calidad, no separar de él,
y tampoco añade un asunto de calidad ni cambia *`DatasetStats`. **Un *stale el vector es evidencia , no un
defecto**: nada es *recomputed, eliminado o movido, y un *stale estancias de vector almacenaron, como *embedding
siempre lo deja.

```python
quality.assess_embeddings(dataset.id, model)  # the default region rule
quality.assess_embeddings(dataset.id, model, RegionExtraction(mask_outside=True))
```

| Llamada | de superficie |
| --- | --- |
| *SDK | *`QualityService.assess_embeddings(dataset_id, model, extraction=DEFAULT_REGION_EXTRACTION)` |
| RESTO | *`GET /datasets/{id}/embeddings?context_margin=&min_side=&square=&mask_outside=` |
| CLI | *`visionset dataset embeddings -p PROJECT [--context-margin F --min-side N --no-square --mask-outside] [--json]` |
| *MCP | *`get_embedding_evidence(project, context_margin?, min_side?, square?, mask_outside?)` |

El *SDK jueces contra el *`EmbeddingModel`  está dado; RESTO, el CLI y *MCP juez contra el
comisariado *SigLIP 2 modelo, cuya identidad está sabida sin cargar sus pesos. La regla de región
toma los mismos cuatro parámetros, y el mismo *defaults, como listando una ventaja  *embeddings. Un
desconocido *dataset es *`DATASET_NOT_FOUND`.

Un vector es **corriente ** cuándo su tono es uno  su ventaja o uno de sus anotaciones cogería ahora
bajo el modelo y gobernar nombrado, el mismo juicio como listando una ventaja  *embeddings, y
***stale** *otherwise. Sólo que el modelo está juzgado: un vector de cualquier otro modelo es *stale.

### Qué la evidencia lleva

*`version` (Actualmente 1), *`subject_id` (el *dataset  *id), *`model` y *`extraction` (qué  estuvo
juzgado en contra), entonces:

| Cuentas | de campo |
| --- | --- |
| *`assets` | miembros de tronco |
| *`assets_current` | los miembros que aguantan al menos uno vector actual |
| *`assets_stale_only` | los miembros que aguantan vectores, ninguno actual |
| *`assets_without` | los miembros que aguantan ningún vector; la tres partición *`assets` |
| *`regions_eligible` | 2#D regiones *embedding computaría hoy: en una imagen unos estands de persona confirmaron para, con píxeles a cosecha |
| *`regions_current` | regiones elegibles cuyo tono actual está almacenado |
| *`vectors_stored`, *`vectors_stale` | almacenó vectores, y cuántos de ellos son *stale |
| *`provenance` | almacenó vectores por *`model_id`, *`revision` y *`preprocessing_hash`, ordenados por aquellos |
| *`stale`, *`stale_total`, *`truncated` | como máximo 20 *stale los vectores ordenaron por ventaja *id entonces clave, la cuenta exacta, y si la lista está cortada |

Cada *stale la fila ha *`key`, *`asset_id`, *`annotation_id` y *`occurrence_id` (*null para un vectordeventaja
entera), *`kind` y un *`reason`, probado en este orden:

| Significado | de razón |
| --- | --- |
| *`model_changed` | el modelo del vector *id, revisión o *preprocessing *hash no es el modelo juzgó |
| *`content_changed` | un vectordeventaja entera de aquel modelo cuyo tono difiere. Defensivo: el contenido de una ventaja *hash nunca cambia una vez almacenado, así que ninguna corriente escribe la ruta lo produce |
| *`annotation_gone` | su anotación está eliminada, o ya no tiene una 2D región |
| *`occurrence_changed` | su anotación es ahora observada en otra ocurrencia, o en ninguno |
| *`region_changed` | su geometría movió, o la regla de región difiere del  estuvo computado debajo |

La razón está derivada del descriptor almacenado sólo, sin *blob leído y ninguna carrera de modelo. La
región gobierna un vector estuvo computado debajo no es almacenado, así que una geometría movida y otra regla son
una razón, *`region_changed`. Añadiendo una razón o un campo no cambia *`version`; sacando,
rebautizando o *re-significado uno hace.

### Coste

El informe lee descriptors y anotaciones, nunca los bytes de un vector.  Carga el
récord de ventaja de cada miembro arriba frente, como el otro *dataset informes , así que su memoria crece con el número de miembros.
Entonces anda los miembros en *id orden, leyendo descriptors 500 miembros a la vez y las anotaciones de
un miembro a la vez, y mantiene como máximo 40 *stale filas entre miembros, así que la memoria no crece
con el número de anotaciones o *stale vectores. La obra hace: una anotación leída por miembro, una
observación leída por 2D anotación, y una computación de cosecha por región de una imagen confirmada, así que
 toma tiempo en proporción a las #sello del tronco. Ningún ató tapones tampoco todavía; *analytics que reutilización esto
leído sobre grande *datasets necesidad una consulta acotada primero (#1847). El navegador no lo asoma.

## *Embedding *outliers

El *embedding-*outlier el informe puntúa el almacenó vectores de un *dataset  tronco contra sus
vecinos y lista los diferentes les.  Es un separado, leído-informe único junto al informe
de calidad, no separar de él: **un *outlier es una señal, no un defecto confirmado**. Un raro pero escena válida
(el marco de nieve único, el paseo de noche) es exactamente qué  encuentra, así que nada rechaza, rehusa,
saca o *relabels cualquier cosa encima uno, y cada fila tiene severidad *`info`.

```python
quality.assess_embedding_outliers(dataset.id, model)  # the defaults below
quality.assess_embedding_outliers(dataset.id, model, OutlierParameters(k=10))
quality.assess_embedding_outliers(dataset.id, model, kind=EmbeddingSubjectKind.REGION)
```

| Llamada | de superficie |
| --- | --- |
| *SDK | *`QualityService.assess_embedding_outliers(dataset_id, model, parameters=None, *, kind=ASSET, extraction=DEFAULT_REGION_EXTRACTION)` |
| RESTO | *`GET /datasets/{id}/outliers?kind=&method=&k=&max_lof=&max_knn_distance=&context_margin=&min_side=&square=&mask_outside=` |
| CLI | *`visionset dataset outliers -p PROJECT [--kind asset\|region] [--method lof\|knn] [--k N] [--max-lof X] [--max-knn-distance X] [--json]` |
| *MCP | *`get_embedding_outliers(project, kind?, method?, k?, max_lof?, max_knn_distance?, ...)` |

Todo cuatro regreso el mismo informe para el mismo estatal y parámetros; las #CLI salidas 0 siempre que el
informe estuvo producido. Como con [*embedding *evidence](#embedding-evidence), el *SDK jueces contra el
*`EmbeddingModel`  está dado, cuya revisión tiene que ser clavada, y RESTO, el CLI y *MCP contra el
comisariado *SigLIP 2 modelo. No corre ningún modelo: los vectores ya tienen que ser almacenados, por *embedding el *dataset
primero.

### Qué vectores están juzgados

Un vector está juzgado sólo cuándo  es **actual**: su tono es el  su ventaja, o su región,
cogería ahora bajo el modelo y la regla de región nombraron, el juicio *embedding marcas de evidencia.
*`kind=asset` (El *default) juzga vectoresdeimagen entera entre ellos; *`kind=region` vectores
de región de los jueces entre ellos, bajo los cuatro parámetros de la regla de región. Los dos nunca son mezclados.
Un *stale el vector de aquella clase está contado en *`stale` y nunca juzgado, y un vector actual que
no puede ser comparado (todo cero, o de una dimensión menos vectores tienen) está contado en *`unusable`.

### Cómo un vector está puntuado

Las distancias son *cosine distancias, uno *minus el *cosine del ángulo entre dos vectores, así que 0 para
la misma dirección y 2 para opuesto unos; la #periodo no importa. Cada par está comparado, en Pitón
pura, y cada vector  *`k` los vecinos más cercanos están tomados por distancia, entonces por @subject *id, así que un
lazo está roto la misma manera  en todas partes. Dos marcadores están computados para cada vector:

- ***`knn_distance`**: La distancia mala a su *`k` vecinos más cercanos.  Mide qué lejos un vector
  es del resto, en plazos absolutos.
- ***`lof`**, el Local *Outlier Factor: la densidad local mala de sus vecinas dividió por su propio,
  donde una densidad local es el *inverse del malo *reachability distancia al *`k` vecinos
  más cercanos. Aproximadamente 1 significa tan denso como su barrio; bien encima 1 significa *sparser que sus
  vecinos son. Un piso de 1*e-10 mantiene la densidad de los duplicados exactos finitos, pero no pequeños:
  ver los duplicados limitan abajo. *LOF Tiene no superior atado, y los valores en los millones ocurren.

*`method` Escoge qué banderas de marcador; ambos son siempre informados, y *`score` es el aquel *flagged.

| Parámetro | *Default | Gama |
| --- | --- | --- |
| *`method` | *`lof` | *`lof` o *`knn` |
| *`k` | 5 | 1 a 50 |
| *`max_lof` | 1.5 | 1 a 100 |
| *`max_knn_distance` | 0.5 | 0 a 2 |

Cada parámetro es opcional; un omitido uno toma su *default. Un valor fuera de gama o no finito
está rechazado con *`INVALID_OUTLIER_PARAMETERS` (422 encima RESTO), y ningún vector está leído antes de los
parámetros están validados; un *`method` o
*`kind` fuera de su vocabulario es un error de validación . *`lof` Es el *default porque el
[*evaluation](#evaluation-protocol) encontrado que él banderas *outliers en barrios estancos y
difusos igualmente, mientras un fijos *`max_knn_distance` cualquiera pierde un *outlier junto a un grupo
estanco o banderas los miembros de un difusos un, y un valor bueno depende en el *embedding modelo.

### Cuándo nada está juzgado

*`status` Dice si cualquier cosa estuvo juzgada:

| *`status` | Cuándo | Banderas |
| --- | --- | --- |
| *`judged` | al menos *`k + 1` vectores comparables, y como máximo 500 actuales unos | como puntuables |
| *`not_enough_vectors` | menos que *`k + 1` vectores comparables | ninguno |
| *`too_many_vectors` | más de 500 vectores actuales | ninguno, y ningún vector está leído |

Un grupo demasiado pequeño al juez nunca es *flagged: cada vector necesita *`k` vecinos, y con menos los
marcadores describirían el grupo, no un vector. *`reason` Dice qué caso  era y es *null cuándo
*`status` es *`judged`.

### Qué el informe lleva

*`version` (Actualmente 1), *`evidence_version` (el [*embedding *evidence](#embedding-evidence)
versión cuya regla de moneda escogió los vectores), *`subject_id` (el *dataset  *id), *`model`, *`kind`,
*`extraction` y *`parameters` (qué  estuvo juzgado en contra), *`status`, *`reason`, *`current`,
*`stale`, *`unusable`, *`compared` (los vectores juzgaron; 0 a no ser que *`judged`), *`digest` (un *SHA-256 del
ordenó los temas y los tonos compararon, así que un reestrenados puede decir la misma entrada de un cambiado un),
*`flagged` (exacto), *`outliers`, *`truncated` y *`limits`. Cada *outlier ha *`asset_id`,
*`annotation_id` y *`occurrence_id` (*null para un vectordeimagen entera; una región mantiene la ocurrencia
 está observado en), *`key`, *`severity` (siempre *`info`), *`score`, *`knn_distance`, *`lof` (cada redondeado
a 4 sitios) y un *`reason` nombrando el marcador, el umbral y que  es una señal . Como máximo 20
*outliers está listado, marcador más alto primero, entonces por ventaja *id, anotación *id y tono; el informe
no lleva ningún tiempo, así que los mismos vectores y los parámetros dan los mismos bytes. Añadiendo un campo no cambia
 *`version`; sacando, rebautizando o *re-significando un campo, un marcador o un estado hace.

### Límites

- **Como máximo 500 vectores por llamada, por diseñar por ahora.** Cada par está comparado por *brute fuerza en
  Pitón pura, así que el tiempo crece con la plaza de los vectores: 500 vectores de 768 dimensiones
  toman aproximadamente 2.5 segundos de puntuar en un portátil, además leyéndoles. Por encima del atado la llamada
  contesta *`too_many_vectors` más que muestreo, así que ningún resultado silenciosamente cubre parte de un *dataset.
  Un índicedevecino cercano acotado es qué  impulso él.
- **Una señal, no un veredicto.** Bajo *`lof`, un raro pero escena válida con menos que *`k` miembros de
  su propios es *flagged, porque nada cercano se lo parece a (18 de 27 tales miembros en el
  [*evaluation](#evaluation-protocol)); uno con al menos *`k + 1` los miembros cercanos es normalmente no.
  Criando *`k` marcas los grupos raros más grandes parecen *outliers también. *`knn` En su *default *flagged ninguno
  de aquellos 27.
- **Los duplicados exactos hinchan su cercanos-gemelos.** Cuándo *`k` o más los vectores son idénticos, como los
  vectores de *`DUPLICATE_CONTENT` las ventajas son, su densidad local es casi infinita, así que un
  vector que es meramente cerrar a ellos coge un *LOF en los millones y *outranks un reales *outlier,
  aun así pequeños su *`knn_distance`. Leído el informe de calidad  *`DUPLICATE_CONTENT` primero, o
  sacar los duplicados, antes de leer la lista, y cariz en *`knn_distance` junto a *`lof`.
- **Evaluado en 32 dimensiones sólo.** El *defaults estuvo evaluado encima 32-vectores sintéticos
  dimensionales; en bajo-dimensional *embeddings  pueden bandera más.
- **Único como bueno como el *embedding modelo.** Dos imágenes los mapas de modelo cierran juntos es
  vecinos cualquier  asoman.
- El navegador no lo asoma.

## *Embedding Unicidad y representatividad

La unicidad e informe de representatividad puntúa el almacenó vectores de un *dataset  tronco dos
maneras, independientemente, y dice qué vectores son raros y cuáles son típicos.  Es un separado,
leído-informe único junto al informe de calidad y el [*embedding *outliers](#embedding-outliers):
**la rareza no es un defecto**. Un vector raro es a menudo exactamente la escena inusual un *dataset tendría que
mantener, así que cada fila tiene severidad *`info`, nada rechaza, rehusa, saca o *relabels cualquier cosa en
un marcador, y nada es nunca sugerido para *deletion. Cada *default abajo es *uncalibrated:  estuvo
escogido para ser razonable, no cabido a dato real.

```python
quality.assess_embedding_representativeness(dataset.id, model)  # the defaults below
quality.assess_embedding_representativeness(
    dataset.id,
    model,
    RepresentativenessParameters(group_by=RepresentativenessGrouping.LABEL_CLASS),
    kind=EmbeddingSubjectKind.REGION,
)
```

| Llamada | de superficie |
| --- | --- |
| *SDK | *`QualityService.assess_embedding_representativeness(dataset_id, model, parameters=None, *, kind=ASSET, extraction=DEFAULT_REGION_EXTRACTION)` |
| RESTO | *`GET /datasets/{id}/representativeness?kind=&k=&clusters=&min_group_size=&coverage_radius=&seed=&group_by=&context_margin=&min_side=&square=&mask_outside=` |
| CLI | *`visionset dataset representativeness -p PROJECT [--kind asset\|region] [--group-by none\|label_class] [--k N] [--clusters N] [--min-group-size N] [--coverage-radius X] [--seed N] [--json]` |
| *MCP | *`get_embedding_representativeness(project, kind?, k?, clusters?, min_group_size?, coverage_radius?, seed?, group_by?, ...)` |

Todo cuatro regreso el mismo informe para el mismo estatal y parámetros; las #CLI salidas 0 siempre que el
informe estuvo producido. Las reglas de modelo son aquellas  de [*embedding *outliers](#embedding-outliers): el
*SDK marcadores contra el *`EmbeddingModel`  está dado, cuya revisión tiene que ser clavada, y RESTO, el
CLI y *MCP contra el comisariado *SigLIP 2 modelo. No corre ningún modelo: los vectores ya tienen que ser almacenados.

### Qué vectores están puntuados, y en qué grupo

Moneda, *`kind`, *`stale` y *`unusable` malo qué  hacen para *embedding *outliers: vectores actuales
únicos de uno amable está puntuado, un *stale uno está contado y nunca puntuado, y un vector que no puede
ser comparado (todo cero, o de una dimensión menos vectores tienen) está contado en *`unusable`.

*`group_by=none` (El *default) puntúa todos los vectores como uno agrupa. *`group_by=label_class` Marcadores los
vectores de región de cada clase de anotación entre ellos, así que una clase está juzgada contra sus miembros
propios sólo;  necesita *`kind=region`, porque un vectordeimagen entera tiene no clase sola, y
*`kind=asset` con *`group_by=label_class` está rechazado con *`INVALID_REPRESENTATIVENESS_PARAMETERS`. Cada
grupo está juzgado por separado y por la misma reglademedida mínima. Las listas de informe como máximo 20 grupos,
más grandes primero, y *`groups_total` es exacto.

**Desaparecido *embeddings.** *`missing` Cuentas los miembros que aguanta no vector actual bajo el modelo:
cada ventaja del *dataset sin uno para *`kind=asset`, y cada confirmado 2D región sin uno
para *`kind=region`.  Está informado para el informe entero y para cada grupo (el grupo de una región es su
clase), incluyendo un grupo con nada para puntuar, así que una clase que nunca fue *embedded aparece tan
desaparecido más que en absoluto.

**La ruptura y la secuencia no son ofrecidas.** Una ruptura existe sólo en una emisión publicada, y este
informe lee el tronco, así que  tiene ninguno para agrupar por. Una secuencia es una fuente   ocurrencias de marco,
el cual los servicios este informe lee a través de no expone para un conjunto de ventajas, y una ventaja puede
sentar en varias secuencias; la agrupación por cualquiera tendría que ser inventada. No son.

### Cómo un vector está puntuado

Las distancias son *cosine distancias, en cuanto a [*embedding *outliers](#embedding-outliers), computó
*pairwise en Pitón pura sobre la unidad del grupo-normalizó vectores.

- ***`uniqueness`** Es la distancia mala al vector  *`k` más cercano otros vectores (lazos por distancia,
  entonces por orden @subject), de 0 a 2. Más alto es más raro. Un vector con *`k` o gemelos más idénticos
  puntúa 0; uno con menos que *`k` los gemelos es más cercanos 0 que un vector solitario pero no 0.
- ***`representativeness`** Proviene un sembrado esférico *k-medios. Los vectores de unidad del grupo son
  *clustered; cada grupo  ***medoid** es el miembro con la distancia mala más pequeña a los miembros del
   grupo (lazos por orden @subject), y la representatividad de un vector es *`1 - d / 2`, donde *`d` es
  su *cosine distancia a su grupo propio  *medoid.  Corre de 0 a 1, más alto es más típico, y
  el *medoid marcadores 1. La fila lleva su *`cluster`.
- ***`coverage`** De un grupo es la acción  de sus vectores dentro de *`coverage_radius` de algún *medoid.

Los dos están definidos por separado: un vector puede ser único y bien representado (un vector solitario que
semillas un grupo de uno es su propio *medoid, así que  puntúa 1 para representatividad y filas quietas
primero para unicidad), y un vector típico puede distar mucho de su *medoid en un grupo difuso. Leído
les lado por lado.

**El *clustering es determinista.** Los vectores están ordenados por nombre @subject. Los centros están sembrados por
*k-medios++ de un *SplitMix64 la corriente empezada de nuevo de *`seed` para cada grupo (el estado es *`seed`;
cada sorteo añade *`0x9E3779B97F4A7C15` a él *modulo 2^64, entonces toma *`z = (z ^ z>>30) * 0xBF58476D1CE4E5B9`,
*`z = (z ^ z>>27) * 0x94D049BB133111EB`, cada *modulo 2^64, y regresa *`z ^ z>>31`; el primer sorteo para semillas 0 es
*`0xe220a8397b1dcdaf`). Un sorteo bajo un atado *`n` es la salida *modulo *`n`, y un sorteo en [0, 1) es la
salida movió bien por 11 bits, encima 2^53. El primer centro está dibujado uniformemente, cada cual
luego con el peso proporcional a la distancia cuadrada al más cercano escogido uno; cuándo cada
vector restante duplica un escogido uno, el más bajo *unchosen la #puesto está tomada. Entonces como máximo 30
rondas del algoritmo de Lloyd: cada vector va al centro de más alto *cosine (el centro más bajo en
un lazo), y cada movimientos de centro a la suma normalizada de sus miembros, manteniendo su #puesto vieja cuándo
aquella suma es cero. Un centro dejó sin los miembros está movido al vector más lejano de su centro
propio, una vez por vector; un grupo todavía vacío después de la última ronda está caída, así que menos grupos
que pedidos puede volver (vectores idénticos siempre marca un). Los grupos están numerados por su
más bajos-miembro nombrado. Los mismos vectores, parámetros y *`seed` dar los mismos bytes; otra semilla puede
dar otra partición.

Cada grupo informa *`id`, *`size`, *`share` del grupo, su *`medoid` (una fila como el otros) y
*`mean_distance`, el malos sobre sus miembros de la distancia al *medoid. Un grupo pequeño es una
**minoría **, informado con su medida y acción y nunca *flagged. Cada grupo lista su
*`most_unique` filas (unicidad más alta primero) y su *`least_represented` filas (representatividad
más baja primero), entonces por orden @subject, como máximo 20 cada cual; *`truncated` dice una lista estuvo cortada.
Cada fila lleva *`asset_id`, *`annotation_id` y *`occurrence_id` (*null para un vectordeimagen entera),
*`key`, *`severity` (siempre *`info`), ambos marcadores redondearon a 4 sitios, *`cluster` y un *`reason`.

| Parámetro | *Default | Gama |
| --- | --- | --- |
| *`k` | 5 | 1 a 50 |
| *`clusters` | *`min(8, compared // min_group_size)` por grupo | 1 a 50; *capped en la medida del grupo |
| *`min_group_size` | 5 | 2 a 500 |
| *`coverage_radius` | 0.3 | 0 a 2 |
| *`seed` | 0 | 0 a 2147483647 |
| *`group_by` | *`none` | *`none` o *`label_class` |

Cada parámetro es opcional. Un valor fuera de gama o no finito está rechazado con
*`INVALID_REPRESENTATIVENESS_PARAMETERS` (422 encima RESTO), y ningún vector está leído antes de los
parámetros están validados; un *`group_by` o *`kind` fuera de su vocabulario es un error de validación .

### Cuándo nada está puntuado

Unas necesidades de grupo al menos *`max(min_group_size, k + 1)` vectores comparables, así que cada vector tiene *`k`
los vecinos y un grupo tiene empresa. Un grupo más pequeño no es puntuado: su *`status` es
*`not_enough_vectors` con un *`reason`, y no tiene ningún grupo, ninguna cobertura y ninguna fila. En la copa,
*`status` es:

| *`status` | Cuándo | Marcadores |
| --- | --- | --- |
| *`judged` | al menos uno agrupa estuvo puntuado, y  hay como máximo 500 vectores actuales | por agrupar |
| *`not_enough_vectors` | ningún grupo hubo bastante vectores comparables | ninguno |
| *`too_many_vectors` | más de 500 vectores actuales | ninguno, y ningún vector está leído |

### Qué el informe lleva

*`version` (Actualmente 1), *`evidence_version`, *`subject_id`, *`model`, *`kind`, *`extraction` y
*`parameters` (qué  estuvo puntuado en contra), *`status`, *`reason` (*null cuándo *`judged`), *`current`,
*`stale`, *`unusable`, *`compared` (los vectores de los grupos que estuvo puntuado), *`missing`, *`digest`
(un *SHA-256 del ordenó los temas y los tonos comparados), *`groups_total`, *`groups`, *`truncated` y
*`limits`. Cada grupo ha *`label` (la clase, *null cuando no agrupado), *`status`, *`reason`,
*`compared`, *`missing`, *`coverage` (*null a no ser que puntuable), *`clusters`, *`most_unique`,
*`least_represented` y *`truncated`. El informe No lleva ningún tiempo. Añadiendo un campo no cambia
*`version`; sacando, rebautizando o *re-significando un campo, un marcador o un estado hace.

### Límites

- **Cada *default es *uncalibrated.** *`k`, la cuenta de grupo, *`min_group_size` y
  *`coverage_radius` es puntos de partida razonables en dato sintético (ve
  [Evaluación *protocol](#evaluation-protocol)), no medido en real *embeddings, cuyas distancias
  dependen en el modelo. Tratar los marcadores como *ranking para mirar en, no un umbral para obrar encima.
- **El número de grupos tiene que ser escogido.** El *default es una función de la medida del grupo, no
  de su estructura, y menos grupos que el dato tiene escondrijo una minoría: con la escena de minoría de
  la evaluación bajo izquierdo fuera de la cuenta, ningún *medoid cayó en él. Cria *`clusters`, o leer el
  *`most_unique` filas, los cuales no dependen encima lo.
- **Los grupos esféricos están asumidos.** *k-Particiones de medios por centro más cercano, tan *elongated o
  *nested los grupos están cortados arbitrariamente, y el *medoid de tal grupo puede distar mucho de muchos de sus
  miembros.
- **La partición depende en la semilla.**  Es igual para la misma semilla, y puede diferir para
  otro; *`seed` es un parámetro así que una carrera puede ser repetida, no una reclamación que una partición es bien.
  Un vector aislado puede sembrar un grupo de su propio, acaeciendo su propio *medoid y puntuando 1 para
  representatividad, así que un *`least_represented` la lista lo puede perder; *`most_unique` lo encuentra.
- **Agrupación de clase es de vectores de región sólo**, y una clase con menos que el mínimo está listado
  y no puntuado. Agrupación por partido o la secuencia no es ofrecida, para las razones encima.
- **Como máximo 500 vectores por llamada, por diseñar por ahora**, en cuanto a *embedding *outliers: cada par está
  comparado en Pitón pura, y el *clustering añade unos cuantos pases sobre los vectores. 500 vectores de
  768 dimensiones toman aproximadamente 3 segundos de puntuar en un portátil con el *default grupos, además
  leyéndoles, y un poco más con 50 grupos. Por encima del atado la llamada contesta
  *`too_many_vectors` más que muestreo.
- **Los duplicados exactos** pesan en cada marcador:  tienen unicidad 0, y un grupo duplicado grande
  estira un *medoid. Leído el informe de calidad  *`DUPLICATE_CONTENT` primero.
- **Único como bueno como el *embedding modelo**, y el navegador no lo asoma.

## *Embedding Subconjuntos

El preestreno de subconjunto recomienda un subconjuntodiverso, representativo de un *dataset es almacenó vectores bajo
un presupuesto, para una persona para revisar.  Es un leído-informe único junto al
[unicidad y *representativeness](#embedding-uniqueness-and-representativeness) informe, y
**sólo un preestreno**: el *dataset nunca es cambiado, nada está eliminado, movido o reasignado a una
ruptura, y #ninguno ofertas de llamada para aplicar el subconjunto. Aplicándolo, si nunca, es una acción separada una persona
apechuga con propósito, y cada informe dice tan en *`preview` y *`note`. Cada *default abajo es
*uncalibrated: escogido para ser razonable en dato sintético, no cabido a real *embeddings.

```python
quality.preview_embedding_subset(dataset.id, model, SubsetParameters(budget=50))
quality.preview_embedding_subset(
    dataset.id,
    model,
    SubsetParameters(budget=50, method=SubsetMethod.FACILITY, min_per_class=2, max_per_class=10),
    kind=EmbeddingSubjectKind.REGION,
)
```

| Llamada | de superficie |
| --- | --- |
| *SDK | *`QualityService.preview_embedding_subset(dataset_id, model, parameters, *, kind=ASSET, extraction=DEFAULT_REGION_EXTRACTION)` |
| RESTO | *`GET /datasets/{id}/subset?budget=&kind=&method=&seed=&min_per_class=&max_per_class=&context_margin=&min_side=&square=&mask_outside=` |
| CLI | *`visionset dataset subset -p PROJECT --budget N [--kind asset\|region] [--method kcenter\|facility] [--seed N] [--min-per-class N] [--max-per-class N] [--json]` |
| *MCP | *`get_embedding_subset(project, budget, kind?, method?, seed?, min_per_class?, max_per_class?, ...)` |

Todo cuatro regreso el mismo informe para el mismo estatal y parámetros; las #CLI salidas 0 siempre que el
preestreno estuvo producido. Las reglas de modelo son aquellas  de [*embedding *outliers](#embedding-outliers): el
*SDK escoge entre los vectores del *`EmbeddingModel`  está dado, cuya revisión tiene que ser clavada,
y RESTO, el CLI y *MCP entre aquellos del comisariado *SigLIP 2 modelo. No corre ningún modelo: los vectores ya
tienen que ser almacenados.

### Qué vectores están escogidos entre

Moneda, *`kind`, *`stale` y *`unusable` malo qué  hacen para
[*embedding unicidad y *representativeness](#which-vectors-are-scored-and-in-which-group): vectores
actuales únicos de uno amable está escogido entre, un *stale uno está contado y nunca escogido, y uno aquello
no puede ser comparado está contado en *`unusable`. *`missing` Cuentas los miembros que aguanta no vector
actual bajo el modelo (cada ventaja sin uno para *`kind=asset`, cada confirmado 2D región sin
uno para *`kind=region`), así que un *dataset aquello era sólo en parte *embedded dice cuánto el preestreno no
podría ver. Un tema es un vector : para regiones  es una anotación , y un elegir nombres su *`asset_id`,
*`annotation_id`, *`occurrence_id` y *`key`.

### Cómo un subconjunto está escogido

Las distancias son *cosine distancias encima unidad-normalizó vectores, computó *pairwise en Pitón pura en cuanto a
 [*embedding *outliers](#embedding-outliers). Los vectores están ordenados por nombre @subject, cada lazo va
al más temprano un, y *`budget` los temas están escogidos uno  a la vez:

- ***`kcenter`** (El *default) es más lejano-primer *traversal. El primer centro está dibujado de *`seed`
  (el *SplitMix64 la corriente describió debajo
  [*representativeness](#embedding-uniqueness-and-representativeness): un sorteo bajo *`n` es la salida *modulo *`n`, sobre los
  temas elegibles en orden de nombre), y cada cual luego es el @subject cuya distancia al más cercano
  escogido uno es más grande.
- ***`facility`** Es ubicación de facilidad codiciosa. La semejanza de dos temas es *`1 - d / 2`; un
  tema está cubierto por su la mayoría de similar escogido uno, y cada cual luego elige es el @subject aquello añade la cobertura
   más total.  Está evaluado perezosamente, el cual da igual elige tan escaneando cada
  candidato cada vez.  Es determinista e ignora *`seed`.

Los mismos vectores, parámetros y *`seed` da igual elige, cualquier cosa ordena los vectores entraron.

**Constreñimientos de clase** aplican a vectores de región, por la clase de cada anotación.  Están aplicados en
dos fases. Mientras cualquier clase está debida elige, sólo los miembros de debió las clases compiten, todavía por el criterio propio del
método; entonces todo el mundo bajo el tapón compite hasta el presupuesto está pasado.

- *`min_per_class` Es **proteccióndeclase rara**: cada clase coge al menos esto muchos elige, o todo de
  sus miembros cuándo  tiene menos, en qué caso la clase está informada *`short`. El *default es 1 para
  vectores de región, así que ninguna clase está caída del preestreno; también rechaza un presupuesto más pequeño que
  el número de clases, el cual *`min_per_class=0` (dejado) gira fuera.
- *`max_per_class` Tapones el elige de cualquiera clase.

Vectoresdeimagen entera tienen no clase sola, así que *`kind=asset` con cualquier constreñimiento está rechazado con
*`INVALID_SUBSET_PARAMETERS`; no tiene ninguna clase *default tampoco, y *`min_per_class` lee tan *null.

**Los constreñimientos nunca son relajados silenciosamente.** Una petición los vectores no pueden satisfacer está rechazado con
*`INVALID_SUBSET_PARAMETERS` (422 encima RESTO, salida 1 en el CLI), y el mensaje nombra el constreñimiento
y los números  estuvo juzgado en contra: *`budget=40 is more than the 9 comparable vectors`,
*`min_per_class=2 over 3 class(es) needs 6 picks, more than budget=3`, *`max_per_class=2 over 3
class(es) allows 6 picks, fewer than budget=8`, o *`min_per_class=4 is above max_per_class=2`.
Nada está leído antes de los parámetros y la clase están validados.

**Ruptura y constreñimientos de secuencia no son ofrecidas.** Una ruptura existe sólo en una emisión publicada,
y este informe lee el tronco, así que  tiene ninguno para apremiar. Una secuencia es una fuente   ocurrencias
de marco, el cual los servicios este informe lee a través de no expone para un conjunto de ventajas, y una
ventaja puede sentar en varias secuencias; un constreñimiento de secuencia tendría que ser inventado. Los marcos de una
secuencia son cercanos-duplicados de cada otro, así que la redundancia midió abajo es la cosa más cercana a
un.

| Parámetro | *Default | Gama |
| --- | --- | --- |
| *`budget` | requirió | 1 a 500 |
| *`method` | *`kcenter` | *`kcenter` o *`facility` |
| *`seed` | 0 | 0 a 2147483647 |
| *`min_per_class` | 1 para *`region`, ninguno para *`asset` | 0 a 500; como máximo *`max_per_class` |
| *`max_per_class` | ninguno | 1 a 500 |

Un valor fuera de gama está rechazado con *`INVALID_SUBSET_PARAMETERS` antes de cualquier vector está leído.

### Cuándo nada está escogido

*`status` Es *`judged` cuándo *`budget` los temas estuvieron escogidos, *`not_enough_vectors` cuándo ningún vector puede ser
comparado (nada está escogido, con un *`reason`), y *`too_many_vectors` cuando más de 500 vectores
actuales existen, en qué caso ninguno está leído y nada está escogido. Un presupuesto por encima de los vectores
comparables no es un estado:  está rechazado tan encima.

### Qué el informe lleva

*`version` (Actualmente 1), *`evidence_version`, *`subject_id`, *`model`, *`kind`, *`extraction` y
*`parameters` (con el mínimo de clase resolvió: *null para *`asset`), *`preview` (siempre cierto), *`note`,
*`status`, *`reason`, *`current`, *`stale`, *`unusable`, *`compared`, *`missing`, *`digest` (un *SHA-256 del
 ordenó los temas y los tonos comparados), *`selected`, *`picks`, *`classes`, *`quality` y *`baselines`.

Cada cual elige, en el orden  estuvo escogido, ha *`asset_id`, *`annotation_id`, *`occurrence_id`, *`key`,
*`label_class` (*null para vectoresdeimagen entera), *`rank` de 1, *`distance` (el *cosine distancia al
tema más cercano escogido antes de que lo, *null para el primero, redondeado a 4 sitios) y un *`reason`. Todo el
elige está listado:  hay como máximo *`budget`, el cual es como máximo 500. *`classes` Listas cada clase
entre los vectores de región comparados con su *`members`, *`selected` y *`short`, aquellos *`short` primero.
El informe No lleva ningún tiempo. Añadiendo un campo no cambia *`version`; sacando, rebautizando o
*re-significando un campo, un marcador o un estado hace.

*`quality` Medidas la selección, y *`baselines` dos muestras de la misma medida dibujada de una corriente
del mismo *`seed` aquello es distinto de la selección es (la semilla con una sal fija), así que  son
deterministas todavía nunca *replay los sorteos de la selección: *`random`, y entre vectores de región *`stratified`, el cual da
cada clase su acción proporcional (restos más grandes, lazos por nombre de clase). Cada cual tiene:

- *`coverage_radius`, la distancia más grande de cualquier vector comparado al miembro más cercano (más bajo es
  mejor; *k-el centro lo minimiza *greedily);
- *`mean_distance`, el malo de aquellas distancias más cercanas;
- *`classes_selected` de *`classes_present`;
- *`redundancy`, la acción del conjunto con otro miembro dentro de un *cosine distancia de 0.1 (más bajo es
  mejor).

### Límites

- **Cada *default es *uncalibrated.** El radio de 0.1 para redundancia, *`kcenter` como el método y un
  mínimo de clase de 1 es los puntos de partida evaluaron en dato sintético (ve
  [Evaluación *protocol](#evaluation-protocol)), no medido en real *embeddings, cuyas distancias
  dependen en el modelo.
- ***K-El centro es *outlier-sensible.** Más lejano-primer logra los vectores más aislados primero, escenas
  tan raras, y cualquier cosa aquello es un artefacto  del modelo o el dato, está elegido temprano: en la
  evaluación, mitad del inyectado *outliers (6 de 12) era entre un presupuesto de cinco elige.  Protege cobertura,
  no *typicality. Par él con el [*outliers](#embedding-outliers) informe y revisar el elige.
- **Diversidad de comercios de ubicación de facilidad para *typicality.**  Va donde el dato es, así que  tiene distancias
  malas más bajas y, en la evaluación, elige vecinos de qué él ya controles (redundancia
  más alta). Su coste es cuadrático en los vectores por
  elegir antes de la evaluación perezosa, así que  es acotado por los mismos 500 vectores.
- **Un preestreno no es una ruptura.** El subconjunto dice qué estand de vectores para el resto debajo un modelo;
  no sabe qué imágenes están filtradas, etiquetó erróneamente o duplicó. Leído el informe de calidad
  primero.
- **Como máximo 500 vectores por llamada, por diseñar por ahora.** El *pairwise las distancias dominan: 500 vectores
  de 768 dimensiones toman aproximadamente 3 segundos en un portátil con cualquier método y cualquier presupuesto hasta 500,
  además leyéndoles, y aproximadamente 17 *MiB allende los vectores ellos. Por encima del atado la llamada
  contesta *`too_many_vectors` más que muestreo.
- **Constreñimientos de clase son de vectores de región sólo**, y ruptura y constreñimientos de secuencia no son
  ofrecidas, para las razones encima.
- **Los duplicados exactos** son legítimos elige cuándo el presupuesto *outruns los vectores distintos, y *`distance`
  es entonces 0. Leído el informe de calidad  *`DUPLICATE_CONTENT` primero.
- **Único como bueno como el *embedding modelo**, y el navegador no lo asoma.

## Búsqueda de semejanza

Filas de búsqueda de la semejanza un *dataset  imágenes, o regiones, por cómo cercanos su almacenados *embeddings es a
una ventaja o región que es ya *embedded.  Está leído-único: no corre ningún modelo, lee ningún peso,
carga nada y cambia ninguna anotación, *embedding u otra fila.  Es la superficie de consulta  de
[el vector exacto *index](architecture/decisions/a-vector-index-is-an-exact-scan-over-stored-embeddings.md).
Una búsqueda por una descripción inglesa en vez de un *embedded el tema es [texto *search](#text-search),
el forma aquello corre un modelo.

```python
from visionset.kernel.domain import SimilarityQuery, SimilaritySubject
from visionset.kernel.services import VectorIndexService

query = SimilarityQuery(subject=SimilaritySubject(asset_id=asset.id), limit=20)
page = VectorIndexService(workspace).search(project.id, query, model)
```

| Llamada | de superficie |
| --- | --- |
| *SDK | *`VectorIndexService.search(project_id, SimilarityQuery, model)` |
| RESTO | *`POST /projects/{id}/embeddings/search` con *`asset_id` o *`annotation_id` (y *`occurrence_id`), *`release_id`, *`filters`, *`exclude_self`, *`limit`, *`cursor` y la cuatro región-campos de regla |
| CLI | *`visionset embed search -p PROJECT --asset ID \| --annotation ID [--occurrence ID] [--release TAG] [--class C] [--geometry G] [--split S] [--include-self] [--limit N] [--cursor C] [--context-margin F] [--min-side N] [--no-square] [--mask-outside] [--json]` |
| *MCP | *`search_similar(project, asset_id? \| annotation_id?, occurrence_id?, tag?, classes?, geometry_kinds?, splits?, exclude_self?, limit?, cursor?, ...)` |

El *SDK búsquedas los vectores del *`EmbeddingModel`  está dado; RESTO, el CLI y *MCP búsqueda los
vectores del comisariados *SigLIP 2 modelo, cuya identidad está sabida sin cargar sus pesos.

### El tema

Una búsqueda nombra su tema **por remisión sólo**: una ventaja del proyecto, o una anotación de
él, cuya corriente **propia** el vector almacenado bajo el modelo es el vector de consulta. Un vector es actual
como [*embedding *evidence](#embedding-evidence) lo juzga. Un tema sin vector actual, nunca
*embedded o *stale, es *`EMBEDDING_NOT_FOUND`: *embed lo primero. Una imagen o cosecha que no es en el
proyecto no puede ser un tema; corriendo el modelo en bytes exteriores es una decisión separada.

La búsqueda es **misma-amable**: un tema de ventaja está comparado con vectoresdeimagen entera, y un
tema de anotación con vectores de región bajo la regla de región dada (los cuatro parámetros de
*embedding, con su *defaults). no hay ninguna cruz-búsqueda amable. *`occurrence_id`, cuándo dado, es un
control que la anotación está observada en aquella ocurrencia de marco ahora; otro es *`EMBEDDING_INVALID`,
y así que es una anotación sin región de píxeles, como una etiqueta de clasificación. El tema necesita
no ser en el alcance  busca.

### Candidatos, filtros y marcadores

Los candidatos son el alcance  es: el proyecto  *dataset tronco por *default, o las imágenes de una emisión
(*`release_id`, *`--release TAG`, *`tag`). Los filtros toman el *analytics forma de filtro y está aplicado
**antes de *ranking**, así que un filtrado-fuera el vector nunca parece y nunca toma un sitio en una página:

| Región | de búsqueda | de Ventaja de filtro búsqueda |
| --- | --- | --- |
| *`classes`, *`geometry_kinds` | los controles de imagen al menos uno etiqueta el filtro admite | la anotación propia de la región es de aquella clase y amable |
| *`splits` | la imagen es en uno de aquellos pliegues; una emisión publicada con una receta de ruptura sólo | rechazó |

*`exclude_self` (*default Cierto; *`--include-self` turnos él fuera en el CLI) cae la
ventaja propia del tema de una búsqueda de ventaja y el vector propio del tema de una búsqueda de región.

Una **búsqueda de región sobre una emisión está rechazada** con *`EMBEDDING_INVALID`: el índice aguanta las
regiones de las anotaciones actuales del proyecto, y las #sello de una emisión son una copia congelada que puede
diferir, así que un golpe de región no podría ser dicho para pertenecer a la emisión. Búsqueda una emisión por ventaja, o
buscar el *dataset  regiones. Un filtro de ruptura sobre el *dataset  tronco, o sobre una emisión publicada
sin una receta de ruptura, es *`EMBEDDING_INVALID`, tan *analytics informes tal alcance como habiendo ningún
pliegue: los pliegues existen sólo en una emisión publicada con una receta de ruptura, y desde una búsqueda de región sobre
una emisión está rechazada, filtro por partido en una búsqueda de ventaja de tal emisión.

El **marcador** es el *cosine del dos almacenó *`float32` vectores en *`[-1, 1]`; **más alto es
más cercano**, y 1 es la misma dirección.  Es exacto: la búsqueda es el escáner exacto , así que  es su oráculo
propio  y no aproximado-el índice retira aplica. **Caída** de lazos por ventaja *id, anotación *id y
ocurrencia *id ascendente, un ausente *id primero, entonces el *embedding tono, así que orden de llegada nunca
decide. Una región observada en dos ocurrencias de marco de una imagen es dos golpes, cada nombrando su
*`occurrence_id`.

### Qué un resultado lleva

*`identity` Y *`version` del índice que *ranked (*`VECTOR_INDEX_VERSION`, 1), *`metric`
(*`cosine`), *`score` (una declaracióndeuna líneas del significado del marcador), *`model`, *`extraction` (la
regla de región, *null para una búsqueda de ventaja), *`subject_kind`, *`scope` y su *`evidence_revision`, entonces
*`size` (vectores actuales *indexed; el índice está construido para la llamada de vectores actuales sólo, así que un
*stale el vector nunca es en él), *`considered` (aquellos el alcance, filtros y *`exclude_self` dejados
a través de), *`hits` (cada cual con *`key`, *`asset_id`, *`annotation_id`, *`occurrence_id` y *`score`, más
primero) y *`next_cursor`.

### Páginas y cursores

*`limit` Es 1 a 200, *default 50; un valor exterior es *`VALIDATION_ERROR`. Una página que logra fila
1,000 lleva ningún cursor: unas páginas de búsqueda a profundidad 1,000 y no más lejano. Un cursor está atado al
tema, alcance, filtros, *`exclude_self`, regla de región, modelo y *`limit`; uno utilizado con cualquier cosa
más, *malformed o alterado, es *`ANALYTICS_TOKEN_INVALID`. Los filtros están comparados como conjuntos, así que nombrando
las mismas clases en otro orden, o uno dos veces, mantiene un cursor válido. Es también atado a la identidad de índice
y la revisión de evidencia del alcance cuándo  estuvo emitido, así que un vector *embedded o sacado, o una #sello
cuya clase, geometría o revisar cambiado, lo hace *`ANALYTICS_SELECTION_STALE`: búsqueda otra vez. Las
páginas de una buscan, leídos con evidencia sin cambios, concatena al página grande.

### Pretendió límites

- **Por remisión sólo.** Ninguna búsqueda por una imagen cargada o arbitraria, y ninguna consulta por un vector;
  el otro tema es un [*text](#text-search).
- **Mismo-amable sólo.** Ninguna ventaja-a-región o región-a-búsqueda de ventaja.
- **Ninguna búsqueda de región sobre una emisión.** Búsqueda las imágenes de una emisión por ventaja.
- **El índice está construido para cada llamada.** Nada es *cached y ningún estado escondido está mantenido: cada
  búsqueda lee cada vector actual del modelo, filas y cae el índice. Encima una máquina
  ([*performance](performance.md#similarity-search)) una búsqueda tomó aproximadamente 0.4 *s en 1,000 vectores de ventaja
  y aproximadamente 4 *s en 10,000 (*medians) sobre un tronco cuyas imágenes llevan uno boxea cada cual; un tronco con más
  las #sello por imagen paga más, como la evidencia del alcance lee una lista de anotación por miembro y
  juzga cada #sello contra los filtros. 100,000 no fue medido a través del servicio, y una
  búsqueda de región no fue medida. El coste crece *linearly con los vectores del proyecto y los miembros del
   alcance, cualquier *`limit` pide.
- **Profundidad 1,000.** Parón de páginas en fila 1,000.
- **Exacto sólo.** Ningún índice aproximado; un más tardío uno sería medido contra esta búsqueda.

## Búsqueda de texto

Filas de búsqueda del texto un *dataset  imágenes, o regiones, por cómo cercanos su almacenados *embeddings es a una
descripción inglesa.  Es [semejanza *search](#similarity-search) con un tema de texto: los mismos
candidatos, alcance, filtros, marcador, lazos, páginas, cursores y resultado, con el texto resonó.  Está
leído-único: la torre de texto del texto de/imagen admitida *encoder codifica la consulta una vez, en memoria;
nada está cargado, almacenado o *logged, y ninguna anotación, *embedding u otros cambios de fila.

```python
from visionset.inference import text_session
from visionset.kernel.domain import SimilarityQuery
from visionset.kernel.services import VectorIndexService

query = SimilarityQuery.checked(text="two red cars on a wet road", limit=20)
with text_session() as encoder:
    page = VectorIndexService(workspace).search(
        project.id, query, encoder.pair.image, encoder=encoder
    )
```

| Llamada | de superficie |
| --- | --- |
| *SDK | *`VectorIndexService.search(project_id, SimilarityQuery.checked(text=..., kind=...), model, encoder=...)`; *`visionset.inference.text_session()` controles el comisariados *encoder |
| RESTO | *`POST /projects/{id}/embeddings/search` con *`text` y, opcionalmente, *`kind` (*`asset` o *`region`), junto a los otros campos de búsqueda |
| CLI | *`visionset embed search -p PROJECT --text TEXT [--regions] [...the other search options]` |
| *MCP | *`search_similar(project, text, kind?, ...)` |

Resto, el CLI y *MCP búsqueda el comisariado *SigLIP los vectores de 2 modelo con la torre
de texto propio de aquel punto de asistencia; el *SDK búsquedas los vectores del *`EmbeddingModel`  está dado con el *encoder  está dado.

### Matriz de modelo soportado

| *Encoder | Vectores de imagen su texto está comparado con | búsqueda de | Texto de lado de Texto |
| --- | --- | --- | --- |
| *`google/siglip2-base-patch16-224` en *`75de2d55ec2d0b4efc50b3e9ad70dba96a7b2fa2`, admitió | el comisariado *embedder es: aquel punto de asistencia y revisión bajo su imagen *preprocessing *hash | la torre de texto del mismo punto de asistencia y Gemma *tokenizer, *`tokenizer.json` clavado por su *SHA-256 en el comisariado manifiesta | apoyado, inglés |
| el mismo punto de asistencia, admisión no *`admitted` | ninguno | ninguno | rechazó, *`TEXT_ENCODER_UNSUPPORTED` |
| cualquiera otro punto de asistencia o revisión: otro *SigLIP 2 medidas, *NaFlex variantes, *SigLIP 1, CLIP y el resto | ninguno | ninguno | rechazó, *`TEXT_ENCODER_UNSUPPORTED` |

Un *encoder nombres su par: la identidad del lado de texto (modelo *id, revisión y un texto *preprocessing
*hash) y la imagen *`EmbeddingModel` sus tierras de texto en. Unos residuos de búsqueda, **antes de que cualquier cosa está
leída o corrido**, un *encoder aquello no es admitido o cuyo lado de imagen no es exactamente el modelo de los
vectores buscó, el mismo modelo *id, revisión e imagen *preprocessing *hash: los espacios incompatibles nunca
son comparó. El comisariado *encoder residuos otro punto de asistencia en construcción, antes de cualquier lima está
leída. Admitiendo otro par es una admisión de modelo  con su evaluación propia, nunca un encuadre.

### El contrato de consulta

| Respuesta | de entrada |
| --- | --- |
| texto inglés, *trimmed, 1 a 300 caracteres y como máximo 64 *tokens | espacio |
| buscado una vez *trimmed, más largo que 300 caracteres, o más de 64 *tokens del punto de asistencia  *tokenizer, fin-de-la secuencia incluida | *`TEXT_QUERY_INVALID`; nunca truncó |
| *anywhere en el texto, dirigiendo y final incluido: un carácter de control (*Unicode *`Cc`: *NUL, tabulador, *newline, evasión y el resto), un carácter de formato (*`Cf`: espaciosdecero anchos y *joiners, el byte-marca de orden, marcas bidireccionales y *overrides), una línea o párrafo *separator (*`Zl`, *`Zp`) o un solitario *surrogate | *`TEXT_QUERY_INVALID`; nunca *trimmed fuera |
| no una serie | *`TEXT_QUERY_INVALID` en el *SDK; *`VALIDATION_ERROR` encima RESTO y *MCP, cuyos campos son escribió |
| *`text` junto a *`asset_id`, *`annotation_id` o *`occurrence_id`, o *`kind` sin *`text` | *`EMBEDDING_INVALID` |
| una lengua otro que inglés | buscado, no detectado y no rechazado: el punto de asistencia estuvo entrenado en dato multilingüe, pero no otra lengua estuvo medida aquí, así que sus resultados son ***unverified** |

El 300-el carácter ató está comprobado primero, sin el *tokenizer; el 64-*token la ventana está contada
por el punto de asistencia  propio *tokenizer una vez el *encoder está cargado, después del proyecto, el alcance y el cursor
están comprobados. Los pesos desaparecidos son *`INFERENCE_CONNECTION_NOT_SET_UP`; nada descarga.

### Cómo un texto está codificado

*Whitespace Derrumbamiento de carreras a uno espacial y el texto es más bajo-*cased, tan *SigLIP 2 estuvo entrenado en
más bajo-*cased texto y su *tokenizer no baja-caso. **Ninguna plantilla puntual** está aplicada: cero-la
clasificación disparada envuelve un nombre de clase en *`this is a photo of {label}.`, y un *retrieval la consulta es ya
una descripción. La Gemma *tokenizer anexa un fin-de-secuencia *token y ningún comienzo un, y el
*ids está acolchado a 64 como el modelo estuvo entrenado. El vector es *`get_text_features(...).pooler_output`
en *float32, no normalizado, como los vectores de imagen almacenados no son; el marcador es un *cosine, el cual no
depende en la #periodo. El texto *preprocessing *hash es el *SHA-256 de estas reglas (esquema
*`visionset.siglip-text-query.v1`) y del clavado *`tokenizer.json`. Las carreras de texto en el proceso es
una modelo compartido en *float32, aguantó uno corrido a la vez con *embedding carreras sólo mientras el texto está
codificado, así que el resto de una búsqueda nunca espera encima lo.

### Qué un resultado de texto lleva

Todo un [semejanza *result](#what-a-result-carries) lleva, con *`subject_kind` el *`kind`
pedido (*`asset` por *default), y *`text`: el texto como buscado (*trimmed), *`model` (la identidad del
 lado de texto), *`language` (*`en`) y *`limits` (una frase de este contrato). *`text` Es *null para una
búsqueda por una ventaja o región. *`exclude_self` Tiene no *self para caer. Un cursor es también atado al
texto, su *`kind` y la identidad del lado de texto. El texto está aguantado para la llamada y resonado en la
respuesta sólo: no es escrito al *workspace, un *embedding o un registro, y un cursor lleva sólo un
digerir de él.

### Evaluando búsqueda de texto

*`scripts/eval_text_search.py` Medidas *retrieval en un aguantados-fuera del conjunto sintético juzgado por
construcción; nada está cabido o puso a punto encima lo. Cada imagen es una tierra gris ligera  con uno, dos o
tres formas planas de uno amable y un color, todo en su mitad izquierda o derecha, dibujado con Almohada de
la semilla: cuatro factores, *`shape` (círculo, plaza, triángulo), *`colour` (rojo, verde, azul, amarillo),
*`count` (un a tres) y *`side` (dejado, derecho), 72 combinaciones, cada dibujados *`--per-caption` tiempo
con su sombra de tierra propia, medidas y sitios. Cada combinación es una consulta , su generado *caption
(*`two red circles on the left`), leído tan escrito. Las** imágenes pertinentes de **una consulta son su combinación
propia es; su **duro *negatives** diferir en exactamente un factor, un *swapped color, forma, cuenta o
lado. RECALL@K Es la acción de consultas con una imagen pertinente en el primer *K, y *nDCG@10 usos pertinencia
binaria sobre cada imagen pertinente. Duro superior-1 es la acción de consultas de quién primera imagen es un duro
negativo; cada columna de factor es la acción  de quién primera imagen está de acuerdo con la consulta en aquel factor.

*`siglip` Carreras el *SDK ruta: las imágenes son *ingested, promovidos, *embedded por el comisariados *embedder y
buscados con *`VectorIndexService.search` y el texto comisariado *encoder. *`pixels` Es un piso sin
modelo, la acción de los píxeles de una imagen dentro 60 de la palabra de color de la consulta; *`chance` es la expectativa
exacta de un uniformemente aleatorio *ranking. Medido encima 2026-12-18 en *`3584503e` más este cambio,
semilla 1772, dos imágenes por *caption (144 imágenes, 72 consultas), 224 *px, encima una máquina de Linux (12.º *Gen
*Intel Núcleo *i7-12700*K, 20 lógico *CPUs), Pitón 3.13, *CPU sólo, con
*`python scripts/eval_text_search.py`:

| Consultas | de | Imágenes del método | *R@1 | *R@5 | *R@10 | *nDCG@10 | Duros superiores-1 | Forma | de Color | Lado | de Cuenta |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| *siglip | 144 | 72 | 0.5278 | 1.0 | 1.0 | 0.786 | 0.4722 | 1.0 | 1.0 | 1.0 | 0.5278 |
| píxeles | 144 | 72 | 0.0556 | 0.1944 | 0.3333 | 0.1548 | 0.2778 | 1.0 | 0.3333 | 0.3333 | 0.5 |
| #casualidad | 144 | 72 | 0.0139 | 0.0685 | 0.1345 | 0.0387 | 0.1111 | 0.25 | 0.3333 | 0.3333 | 0.5 |

Dos carreras dieron la misma mesa. Con *`--per-caption 4` (288 imágenes) *SigLIP 2 dio *R@1 0.5278, *R@5
0.9861, *R@10 1.0 y *nDCG@10 0.744, con las mismas columnas de factor. *Embedding Las 144 imágenes tomaron aproximadamente
16 *s y las 72 búsquedas aproximadamente 6 *s.

Qué estos números dicen, y  no: en este conjunto *SigLIP 2  primera imagen siempre tiene el color pedido,
forma y cuenta, y el lado pedido sólo tan a menudo tan #casualidad; cada fila-1 pierde es el *swapped-el lado
duro negativo. **Izquierdo y derecho no es leído**, así que una consulta que depende encima dónde algo es en
el marco no es apoyado en práctica. El piso de color asoma color qué lejano sólo va. El conjunto es
formas sintéticas planas , no fotografías, y estuvo medido en inglés sólo; búsqueda de región, otras
lenguas, la negación y el dato real no fueron evaluados, y nada aquí calibra un marcador.
*`--photos DIR` (O *`VISIONSET_TEXT_SEARCH_PHOTOS`) corre igual *metrics en fotografías  suministras,
con *`DIR/captions.json` mapeo cada nombre de lima a su inglés *captions; nada de ellos está
cometido, y no tal carrera está grabada aquí.

### Límites de búsqueda del texto

- **Un par, inglés.** Sólo el admitido *SigLIP 2 par de base; las consultas multilingües son *unverified.
- **No relaciones espaciales.** Izquierdo y bien era en #casualidad en la evaluación encima.
- **64 *tokens, nunca truncó.** Una descripción más larga está rechazada; lo acorta.
- **No plantillas puntuales o *ensembles.** La consulta está leída tan escrita, más bajo-*cased.
- **Los marcadores son *uncalibrated *cosines.** No una probabilidad, no comparable entre dos consultas, y
  ningún umbral está ofrecido: una página es los vectores más cercanos , pertinente o no.
- **Almacenó vectores sólo.** Una imagen o región sin un vector actual nunca es encontrado; *embed primero.
- **El coste de búsqueda de semejanza, plus un pase de delantero de la torre de texto**, y el modelo carga el
  primer tiempo un proceso codifica un texto.

## Duplicados cercanos

El cercano-listas de informe duplicado, para un alcance, las imágenes que es **duplicados exactos** (un
contenido digiere) y los grupos de imágenes o regiones que es **duplicados cercanos** (almacenó vectores
al menos un *cosine umbral aparte).  Está leído-único, un informe separado junto al informe de calidad:
no corre ningún modelo, lee ningún peso, añade ningún asunto de calidad y elimina, fusiona o *re-rupturas
nada. Un grupo es evidencia  para una persona para revisar, nunca un veredicto. La regla es
[un cercano-el grupo duplicado es un anclado *clique](architecture/decisions/a-near-duplicate-group-is-an-anchored-clique.md).

```python
from visionset.kernel.domain import NearDuplicateQuery

report = quality.assess_near_duplicates(project.id, NearDuplicateQuery(threshold=0.97), model)
```

| Llamada | de superficie |
| --- | --- |
| *SDK | *`QualityService.assess_near_duplicates(project_id, NearDuplicateQuery, model)` |
| RESTO | *`POST /projects/{id}/embeddings/near-duplicates` con *`kind`, *`release_id`, *`threshold`, *`candidates`, *`limit` y la cuatro región-campos de regla |
| CLI | *`visionset embed near-duplicates -p PROJECT [--regions] [--release TAG] [--threshold F] [--candidates N] [--limit N] [--context-margin F] [--min-side N] [--no-square] [--mask-outside] [--json]` |
| *MCP | *`find_near_duplicates(project, kind?, tag?, threshold?, candidates?, limit?, ...)` |

El *SDK compara los vectores del *`EmbeddingModel`  está dado; RESTO, el CLI y *MCP comparar
aquellos del comisariados *SigLIP 2 modelo. Cada superficie comprueba #el @knob de la consulta primero
(*`VALIDATION_ERROR`), entonces el proyecto y la emisión, entonces qué puede ser comparado.

### Qué está comparado

| Significado | de @knob |
| --- | --- |
| *`kind` | *`asset` (*default) compara imágenes enteras; *`region` compara las regiones de las2 #D #sello del tronco bajo la regla de región dada. Nunca a través de alcance |
| de clases | el proyecto  *dataset tronco, o las imágenes de una emisión (*`release_id`, *`--release`, *`tag`). Una comparación de región sobre una emisión es *`EMBEDDING_INVALID`, en cuanto a [semejanza *search](#candidates-filters-and-scores) |
| *`threshold` | 0.5 a 1, *default 0.95: el más bajo *cosine de un par cercano, *inclusive |
| *`candidates` | 1 a 50, *default 10: cuántos vectores más cercanos cada vector recupera del índice exacto |
| *`limit` | 1 a 200, *default 50: los grupos más exactos, puentes y grupos cercanos listaron, cada cual |

Los **vectores** actuales únicos están comparados, como [*embedding *evidence](#embedding-evidence) les juzga;
*embed primero con *`visionset embed run`. Un holding de alcance más de 1,000 vectores es
*`EMBEDDING_INVALID`: comparar una emisión, o las imágenes más que las regiones. La cuenta está
tomada del almacenó descriptors, así que un *oversized el alcance está rechazado antes de cualquier vector está leído,
y sólo los vectores propios del alcance son *indexed.

**Los duplicados exactos** son los miembros  compartiendo un contenido *hash, el agrupando *`DUPLICATE_CONTENT`
usos. Acción de bytes idénticos un vector, así que nunca son un par cercano; el informe cercano les nombra
una vez, por el miembro más bajo *id. Los grupos exactos están listados para imágenes sólo.

**Duplicados cercanos.** Cada vector recupera su *`candidates` más cercano, y cada par al menos el
umbral es un borde de candidato . Los grupos están construidos par más fuerte  primero: un par de dos temas en
ningún grupo todavía siembra un grupo, el cual entonces toma el @subject cuyo marcador más débil a cada miembro es
más alto, mientras aquello aclara el umbral. **Cada par dentro de un grupo es al menos el
umbral**, y cada cual tal marcador está computado, también para pares *retrieval no regresó. Un tema es
en uno agrupa como máximo. Un par al menos el umbral que no es interior un grupo es un **puente **,
y un grupo unos tactos de puente es *`chained`: algo cercano un miembro no es cercano todo de ellos.
La semejanza nunca es tratada como *transitive, así que una cacerola lenta de quién primera y última los marcos difieren es
los grupos unieron por puentes, no uno agrupa.

### Qué un informe lleva

*`version` (Actualmente 1), *`identity` y *`index_version` del índice los candidatos provinieron,
*`metric` (*`cosine`), *`score`, *`model`, *`extraction` (*null para imágenes), *`subject_kind`, *`scope`,
*`evidence_revision`, *`threshold`, *`candidates`, entonces:

| Significado | de campo |
| --- | --- |
| *`vectors` | los vectores actuales compararon |
| *`unembedded` | las imágenes del alcance, o 2#D #sello, aguantando ningún vector actual; no comparado |
| *`saturated` | vectores que recuperó *`candidates` vecinos, todo al menos el umbral, mientras más los vectores quedaron *unretrieved: cria *`candidates` y comparar otra vez para ser seguro ningún par estuvo perdido. Un vector que recuperó cada otro vector del alcance nunca es saturado |
| *`exact`, *`exact_total` | grupos de *`content_hash` y *`asset_ids` |
| *`groups`, *`groups_total` | cada cual con *`members` (*`key`, *`asset_id`, *`annotation_id`, *`occurrence_id`), cada *`pairs` entrada (*`left`, *`right`, *`score`), *`min_score`, *`max_score` y *`chained`; semilla más fuerte primer |
| *`bridges`, *`bridges_total` | pares al menos el umbral a través de grupos, el marcador que desciende |
| *`truncated` | alguna lista estuvo cortada en *`limit`; los totales son exactos |

Igual almacenado estatal y una consulta igual da un informe igual: caída de lazos por ventaja, anotación y
ocurrencia *id, entonces tono, nunca por los vectores de orden estuvieron almacenados en.

### Evaluando duplicados cercanos

*`scripts/eval_near_duplicates.py` Precisión de par de las medidas y retirar en *labeled pares de
imágenes sintéticas. Cada cual escena sembrada (un gradiente y cinco a ocho formas planas) da un *`base`;
tres imágenes *labeled como sus duplicados cercanos: el luego *`frame` de una cacerola lenta (las formas movieron uno a
tres píxeles, luz 3 % más brillante), un *`crop` (el central 85 % *scaled atrás arriba) y un *`reencode`
(*JPEG calidad 70: otros bytes, el mismo cuadro); un *`sibling` duro negativo (el mismo fondo,
paleta y clases de forma pusieron fuera de nuevo); y un *`exact` copia de los bytes de la base. *Positives Es los
seis pares dentro la base de una escena, marco, cosecha y *reencode; duro *negatives es aquellos cuatro contra
la escena  *sibling; cada otro par es un fácil negativo. Un par pronosticado es cualquier par  los nombres
de informe, en un grupo o como puente. Para medir vuestro dato propio, pares de #sello la misma manera (marcos
adyacentes, cosechas, *re-codifica, y objetos distintos que el cariz parecido) y puntuar el informe en contra
les; un umbral está escogido por modelo y por amable de duplicado, nunca tomado de ahí.

Medido encima 2026-12-16, 16 escenas (80 imágenes), *`candidates` 10, encima una máquina de Linux con 20
lógico *CPUs, Pitón 3.13, *CPU sólo. El guión almacena cada copia exacta como su ventaja de base, tan
*ingest tiendas bytes idénticos una vez, así que ninguna copia exacta logró la comparación de vector. Con *SigLIP 2 (*`google/siglip2-base-patch16-224`):

| Precisión | de umbral | Retira | Dura *FP | Fácil *FP | cosecha~de | base~de marco de base | base~*reencode |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.85 | 0.037 | 0.948 | 60/64 | 2298/3000 | 1.0 | 1.0 | 0.938 |
| 0.95 | 0.283 | 0.625 | 39/64 | 113/3000 | 1.0 | 1.0 | 0.313 |
| 0.97 | 0.652 | 0.448 | 16/64 | 7/3000 | 1.0 | 0.813 | 0.0 |
| 0.99 | 1.0 | 0.156 | 0/64 | 0/3000 | 0.938 | 0.0 | 0.0 |

En 0.90 y 0.92 el informe aguantado más de 200 puentes y estuvo cortado, así que aquellas filas no fueron puntuadas;
en 0.80 cada par aclaró el umbral. Con *`candidates` 50 el retirar en 0.95 y 0.97 era igual
, y ningún vector era saturado: el perdido *re-codifica puntuado bajo el umbral, no fueron perdidos
 por *retrieval. El modelo-píxel libre *baseline (un centrado 16 por 16 *greyscale *thumbnail,
*`--embedder pixels`, el cual vive en el guión y no en el *kernel):

| Precisión | de umbral | Retira | Dura *FP | Fácil *FP | cosecha~de | base~de marco de base | base~*reencode |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.85 | 0.667 | 0.75 | 7/64 | 29/3000 | 1.0 | 0.5 | 1.0 |
| 0.90 | 0.939 | 0.635 | 4/64 | 0/3000 | 1.0 | 0.25 | 1.0 |
| 0.95 | 1.0 | 0.563 | 0/64 | 0/3000 | 1.0 | 0.125 | 1.0 |
| 0.99 | 1.0 | 0.271 | 0/64 | 0/3000 | 0.313 | 0.0 | 1.0 |

Qué estos números dicen, y  no: en formas sintéticas planas *SigLIP 2 marcadores casi cada par
alto, así que  separa una escena de su cariz-parecido *sibling mal, y  puntúa un *JPEG *re-codificar
del color plano más bajo que una cosecha. El píxel *baseline coge *re-codifica y marcos y pierde
cosechas. Ambos son artefactos  de este *fixture tanto como de los métodos;  asoman que el umbral
y el método tienen que ser escogidos en *labeled pares de vuestro dato propio. **Ningún umbral aquí está
calibrado de verdad imágenes**, ningún dato real estuvo medido, y comparación de región no fue evaluada.
El informe él tomó debajo 0.25 *s para 80 vectores de 768 valores.

### Cercano-límites duplicados

- **Por almacenó vectores sólo.** Nada es *embedded por el informe; un tema sin un vector
  actual está contado en *`unembedded` y no comparado.
- **1,000 vectores, y lentos cercanos el tapón.** Cada consultas de vector el alcance entero, así que cada par está
  puntuado de ambos fines y la obra crece con la plaza del alcance. Encima una máquina (*Intel
  Núcleo *i7-12700*K, Pitón 3.13, solo-roscado, otra obra que corre) un informe encima 1,000 vectores
  de imagen de 768 valores tomaron aproximadamente 22 *s; un alcance más grande está rechazado.
- **Grupos codiciosos.** Un grupo es un anclado *clique, no cada máximo *clique: un puesto una persona
  llamaría uno agrupa puede volver como dos grupos unieron por un puente.
- **No *perceptual *hash.**  Necesitaría un descodificador de imagen en el *kernel; ver la decisión.
- **Ninguna comparación de región sobre una emisión**, y no grupos exactos para regiones.
- **Nada obra encima lo.** Ningún *deletion, fusiona, cambio de ruptura o cambio de #sello sigue de un informe.

## *Embedding Proyección

El informe de proyección dibuja un *dataset es almacenó vectores en un plano, para una persona para mirar en: un
esparcir de los vectores en dos dimensiones, con una muestraacotada, sembrada cuándo allí es muchos, y
bastante *metadata para  reproducirlo y para decir cuándo  ha ido *stale.  Está leído-único: nada en el
*dataset está cambiado, y *`read_only` y *`note` decir tan en cada informe.

**Una proyección es un cuadro  y nunca una semejanza.** Distancia en el plano no es distancia entre
vectores: los puntos cierran juntos puede ser lejos aparte en los vectores, y el revés.  No fila,
filtro, selecciona o *deduplicate por él. La semejanza es el *cosine del almacenó vectores, el cual el
[*outlier](#embedding-outliers), [*representativeness](#embedding-uniqueness-and-representativeness)
y [*subset](#embedding-subsets) informes y la respuesta de índice del vector. Una selección hecha en los
mapas de trama atrás a través de cada punto  *`asset_id`, *`annotation_id` y *`occurrence_id`: para vectores
de región a la anotación y su ocurrencia, pero para vectoresdeimagen entera (*`kind=asset`) la
anotación y la ocurrencia son *null, así que unos mapas de selección a ventajas.

```python
quality.project_embeddings(dataset.id, model, ProjectionParameters(limit=300, seed=7))
quality.project_embeddings(
    dataset.id, model, ProjectionParameters(min_per_class=3), kind=EmbeddingSubjectKind.REGION
)
```

| Llamada | de superficie |
| --- | --- |
| *SDK | *`QualityService.project_embeddings(dataset_id, model, parameters=None, *, kind=ASSET, extraction=DEFAULT_REGION_EXTRACTION)` |
| RESTO | *`GET /datasets/{dataset_id}/projection?kind=&method=&limit=&k=&seed=&min_per_class=` más la regla de extracción de la región |
| CLI | *`visionset dataset projection -p PROJECT [--kind asset\|region] [--method pca] [--limit N] [--k N] [--seed N] [--min-per-class N] [--json]` |
| *MCP | *`get_embedding_projection(project, kind?, method?, limit?, k?, seed?, min_per_class?, ...)` |
| Navegador | el **Embedding mapa* del *Dataset la sección es [*Analytics *view](analytics.md#the-embedding-map) |

El *SDK, RESTO, el CLI y *MCP regreso el mismo informe para el mismo estatal y parámetros; las #CLI
salidas 0 siempre que la proyección estuvo producida. Un desconocido *`method`, un valor fuera de gama, o
*`min_per_class` con *`kind=asset` está rechazado con *`INVALID_PROJECTION_PARAMETERS` (422 encima RESTO, un
desconocido *dataset 404 *`DATASET_NOT_FOUND`). Las reglas de modelo son aquellas  de
[*embedding *outliers](#embedding-outliers): el *SDK lee los vectores del *`EmbeddingModel`  está
dado, cuya revisión tiene que ser clavada, y RESTO, el CLI y *MCP aquellos del comisariados *SigLIP 2 modelo.
No corre ningún modelo: los vectores ya tienen que ser almacenados.

### Método

| Vectores | de método | Ofrecidos |
| --- | --- | --- |
| *`pca` | *SigLIP 2 (*`google/siglip2-base-patch16-224`), enteros-imagen y región | sí |
| *`umap` | ninguno | ningún: pendiente una decisión de dependencia |

*PCA Sobre el almacenado *SigLIP 2 vectores es la combinación única  admitió: el modelo comisariado es el
único uno *embeddings está almacenado para, y no otro método ha sido evaluado. El informe graba el
método en *`parameters.method`, y cualquiera otro valor está rechazado.

*`method` Es *`pca`, el método único embarcó: análisis de componente principal de la unidad-normalizó
vectores, a los dos componentes principales, en Pitón pura sin biblioteca numérica. El *pairwise
*cosine las distancias dan la matriz de Gramo de los vectores de unidad, el cual es doble-centró; su dos principal
*eigenvectors está encontrado por iteración de poder (como máximo 300 pasos, parando cuándo un iterar movimientos menos de
 1*e-9) de un inicio dibujado de *`seed`, cada cual más tarde uno con el más temprano unos proyectaron fuera. Las coordenadas de un
punto son sus entradas de aquellos *eigenvectors *scaled por las raíces cuadradas de su
*eigenvalues, redondeados a 6 sitios.

**Reproducibilidad.** Los mismos vectores, parámetros, *`seed` y *`runtime` dar las mismas coordenadas,
cualquier cosa ordena los vectores entraron: los temas están ordenados por nombre y el único *randomness es el
*SplitMix64 la corriente describió debajo
[*representativeness](#embedding-uniqueness-and-representativeness). Un *eigenvector es sólo definido
hasta su signo, así que  está fijado: la entrada de magnitud más grande (la #puesto más baja en un lazo) es
positivo. Cuándo nada es *sampled *`seed` sólo elige el inicio de la iteración, y un resultado con
*`converged` cierto no depende encima lo: otras semillas no movieron ningún punto por 1*e-4 en la evaluación. Cuándo
dos varianzas principales vecinas son iguales o casi así que (un polígono regular de vectores, tres
vectores ortogonales), un eje es sólo definido hasta una rotación dentro de aquel plano, y el inicio
lo decide; *`converged` es entonces falso (ve abajo). *`runtime`
Récords el *VisionSet versión, la versión de Pitón y un *`algorithm` serie que cambios siempre que la
aritmética podría mover una coordenada; un informe es comparable sólo con uno aquello acuerda encima todo tres.

***UMAP No es embarcado.** El asunto pidió para evaluar un sembró *UMAP como un opcional *nonlinear
método. No es ofrecido:  necesita una dependencia (*`umap-learn` trae *numba y *scikit-aprender) y
este proyecto añade ninguno sin una decisión, y un *nonlinear el método necesitaría su evidencia de
reproducibilidad propia (*UMAP  los resultados dependen encima biblioteca y versiones de BLAS, y las carreras paralelas son sólo sembradas
reproducibles cuándo corridos solos-roscados). *`method` Es un *enum así que un segundo valor puede ser añadido sin
cambiar el contrato; *`runtime`  entonces también récord que la versión de la biblioteca. Hasta entonces una trama asoma las dos direcciones lineales de varianza más suma, no
un colector.

### Qué vectores están proyectados

*`current`, *`stale`, *`unusable` y *`missing` malo qué  hacen para
[*embedding *subsets](#which-vectors-are-chosen-among): vectores actuales únicos de uno amable está
proyectado, un *stale uno está contado y nunca proyectado, y *`missing` cuentas los miembros que aguanta no
vector actual bajo el modelo.

**Muestreo acotado.** Cada par de vectores está comparado, así que unos proyectos de llamada como máximo *`limit` vectores
(como máximo 500). Cuando más es actual, una muestra sembrada está dibujada de sus descriptors primero, y
sólo los vectores de la muestra están leídos. Para vectores de región cada clase primero coge *`min_per_class` de sus
miembros (todo de ellos cuándo  tiene menos), dibujado por semillas, así que una clase rara sobrevive; el resto del
*`limit` es entonces llenado uniformemente de cada vector no todavía dibujado.

**Más clases que *`limit`.** Cuándo *`min_per_class` queda en su *default y las clases' los mínimos
pueden no todo aptos en *`limit` (más clases que vectores la llamada puede proyectar), el mínimo es
*guaranteed a un subconjunto sembrado de las clases, dibujados en un orden sembrado y tomado mientras  cupieron, y
las otras clases son *sampled gusta todo más. *`guaranteed_classes` Dice cuántas clases cogían
su mínimo , fuera del *`classes` listó. Un *`min_per_class` dado explícitamente aquello  no cabido
está rechazado con *`INVALID_PROJECTION_PARAMETERS` y los números, y el mensaje sugiere un más grande
*`limit` sólo mientras uno es posible. Vectoresdeimagen entera No tienen ninguna
clase, así que *`min_per_class` con *`kind=asset` está rechazado, y  lee tan *null. *`current` Cuentas cada
vector actual, *`sampled` cuántos estuvo dibujado, *`unusable` aquellos de ellos que no puede ser comparado (un
vector de cero, o uno de otra dimensión que la mayoría), y *`compared` los puntos proyectaron. El sorteo
viene antes del *comparability control, tan *`compared` puede ser bajo *`limit` y una clase puede tener menos
puntos que su mínimo, incluso ninguno: en *`classes`, *`members` cuentas los vectores actuales de la clase y
*`projected` los que son puntos .

**Un *stale la proyección está identificada.** *`digest` Es un *SHA-256 del ordenado somete comparado, cada
nombrado por su ventaja, anotación y *embedding tono, y para vectores de región su clase; unos controles claves el
modelo y el contenido (o, para una región, la geometría y la regla de extracción), así que un *re-*embedded,
vector editado o reemplazado lo cambia, y tan hace *relabelling una región. Un cliente que aguanta una proyección más temprana pide otra vez y compara *`digest`, *`parameters` y
*`runtime`: todo tres igual significa las mismas coordenadas, y un diferentes *`digest` significa la trama ya no
 asoma el *dataset. Un vector fuera de la muestra que los cambios no cambia *`digest`, y
una muestra que es el entero *dataset es tan *stale como el *dataset es.

### Calidad de una proyección

*`quality` Está computado exactamente en la muestra y lleva:

- *`trustworthiness` En *`k` (*default 5), de *Venna y *Kaski: 1 *minus la fila-*weighted acción de
  puntos que introdujo un punto  *`k` vecinos más cercanos en el plano sin ser entre su *`k`
  más cercano en los vectores. 1 es un plano que mantuvo cada barrio; el marcador de un diseño aleatorio
  es aproximadamente 0.5. Los lazos en cualquier espacio van al nombre @subject más bajo.  Necesita *`2k + 1` puntos: un
  *`limit` bajo aquel está rechazado con *`INVALID_PROJECTION_PARAMETERS`, y menos vectores comparables
  que aquello hacen el estado *`not_enough_vectors`.
- *`explained_variance_ratio`, la acción de los vectores' varianza cada cual de los dos componentes lleva.
  Su suma es cuánto del dato el cuadro puede aguantar en absoluto.
- *`converged`, falso cuándo iteración de poder parada en su tapón (ruido isótropo), o cuándo la
  varianza del primer y segundo, o del segundo y tercio, los componentes difieren por menos de uno
  separa en un millón, así que el plano o un eje no es únicos. Las coordenadas son entonces deterministas
  para la semilla pero depender encima lo, y la varianza explicada es abajo o las hachas arbitrarias.

### Cuándo nada está proyectado

*`status` Es *`projected` o *`not_enough_vectors`, con un *`reason`: menos vectores comparables que
*`2k + 1`, o vectores que todos señalan la misma manera una vez normalizada, así que ninguna dirección lleva
varianza.  hay no
*`too_many_vectors`: más vectores que *`limit` es *sampled en cambio.

| Parámetro | *Default | Gama |
| --- | --- | --- |
| *`method` | *`pca` | *`pca` |
| *`limit` | 500 | 3 a 500; al menos *`2k + 1` |
| *`k` | 5 | 1 a 50 |
| *`seed` | 0 | 0 a 2147483647 |
| *`min_per_class` | 1 para *`region`, ninguno para *`asset` | 0 a 500 |

Un valor fuera de gama, o *`limit` bajo *`2k + 1`, está rechazado con *`INVALID_PROJECTION_PARAMETERS` (422;
salida 1 en el CLI) antes de cualquier vector está leído.

### Qué el informe lleva

*`version` (Actualmente 1), *`evidence_version`, *`subject_id`, *`model`, *`kind`, *`extraction`,
*`parameters` (con el mínimo de clase resuelto), *`read_only` (siempre cierto), *`note`, *`status`,
*`reason`, *`current`, *`sampled`, *`stale`, *`unusable`, *`compared`, *`missing`, *`digest`, *`runtime`,
*`points`, *`classes`, *`guaranteed_classes` y *`quality`. Cada punto ha *`asset_id`, *`annotation_id`, *`occurrence_id`,
*`key`, *`label_class` (*null para vectoresdeimagen entera), *`x` y *`y`, en ordendenombre @subject. *`classes`
Listas cada clase entre los vectores de región actuales con su *`members` y cuántos son *`projected`.
El informe No lleva ningún tiempo. Añadiendo un campo no cambia *`version`; sacando, rebautizando o
*re-significando un campo, un marcador o un estado hace.

### Límites

- **El navegador dibuja el *defaults sólo.** Su [*embedding *map](analytics.md#the-embedding-map) deja una
  persona escoge #sello o imágenes enteras y no otro parámetro, y tiene ninguno para una emisión.
- ***PCA Es lineal.**  Asoma las direcciones de varianza más suma; grupos que difiere a lo largo de
  otras direcciones *overlap, y en reales *embeddings los dos componentes a menudo llevan una acción pequeña de
  la varianza (ve *`explained_variance_ratio`). Ningún *nonlinear el método está embarcado; ve encima.
- **Un plano no es una semejanza** y los barrios son sólo mantenido así como *`trustworthiness` dice.
  Leído que marcador antes de leer un grupo a una trama.
- **El sorteo precede el *comparability control.** Un vector dibujado que resulta *unusable no es
  reemplazado, tan *`compared` puede caer bajo *`limit`, y una clase aguantó a su mínimo puede acabar con
  menos puntos que que, o ninguno (*`projected` en *`classes`).
- **Una muestra es una muestra .** Por encima de *`limit` vectores, una trama asoma un subconjunto sembrado que mantiene cada
  clase de región  mínimo y es *otherwise uniforme; una clase grande está adelgazada, tan cuentas en la
  trama no es el *dataset  cuentas.
- **Cada *default es *uncalibrated** y estuvo evaluado en dato sintético sólo (ve
  [Evaluación *protocol](#evaluation-protocol)), no en real *embeddings.
- **Como máximo 500 vectores por llamada.** El *pairwise las distancias dominan: 500 vectores de 768 dimensiones
  toman aproximadamente 4 segundos en un portátil incluso en el caso peor donde iteración de poder logra su tapón,
  además leyéndoles, y aproximadamente 20 *MiB allende los vectores ellos.
- **El signo y la rotación del plano es convenciones**, fijado de modo que los informes comparan; no lee
   un eje como significar.

## Escape de ruptura

La ruptura-listas de informe del escape, para uno libera publicado con una receta de ruptura, los **pares de
ventajas en dos pliegues diferentes que puede ser una muestra**. La receta mantiene los bytes idénticos en uno
pliegan, y una receta agrupada mantiene una #sello de grupo o un bloque de secuencia junto, pero nada mantiene
marcos vecinos de una secuencia, una escena, o dos cercano-imágenes idénticas aparte. El informe está
leído-único, un informe separado junto al informe de calidad y el [ruptura *report](releases.md#what-the-cut-came-to):
no corre ningún modelo, lee ningún peso y reasigna, elimina o mueve nada. Un hallazgo es evidencia
para una persona para revisar.

```python
from visionset.kernel.domain import AnalyticsScopeKind, AnalyticsScopeRef, SplitLeakageQuery

scope = AnalyticsScopeRef(kind=AnalyticsScopeKind.RELEASE, id=release.id)
report = quality.assess_split_leakage(project.id, SplitLeakageQuery(scope=scope), model)
```

| Llamada | de superficie |
| --- | --- |
| *SDK | *`QualityService.assess_split_leakage(project_id, SplitLeakageQuery, model=None)` |
| RESTO | ninguno: un [pretendido *limit](surfaces.md#intended-limits) |
| CLI | *`visionset release split-leakage TAG -p PROJECT [--threshold F] [--candidates N] [--limit N] [--evidence KIND ...] [--json]` |
| *MCP | *`find_split_leakage(project, tag, threshold?, candidates?, limit?, evidence?)` |

El *SDK compara los vectores del *`EmbeddingModel`  está dado, o ninguno cuando *`model` está
omitido; el CLI y *MCP comparar aquellos del comisariados *SigLIP 2 modelo. Cada superficie comprueba los
@knob primero (*`VALIDATION_ERROR`), entonces el proyecto y la emisión. Un *dataset el alcance no tiene ningún pliegue
y es *`NO_SPLIT_RECIPE`, como es una emisión publicada sin una receta.

### Evidencia, y qué pares están listados

Un hallazgo es un par  de ventajas en dos pliegues diferentes, con cada clase de evidencia  aguanta,
más fuerte primero:

| Evidencia | Las dos ventajas |
| --- | --- |
| *`exact_identity` | control el mismo contenido digiere. La receta mantiene los bytes idénticos en uno pliegan, así que esto es un control de consistencia :  dispara sólo en un forjado o corrupto manifiesta |
| *`shared_sequence` | ocurrir en una secuencia (una imagen o punto-fuente de secuencia de la nube, o el clip una importación de vídeo les cortó de), o llevar uno agrupa #sello. [Dónde las #puesto de clip son *read](#where-the-clip-positions-are-read) dice cuándo |
| *`near_duplicate` | control vectores de imagen actual del modelo cuyo *cosine es al menos *`threshold` |

Listando cada par de una secuencia larga partida a través de los pliegues enterrarían el informe, así que los pares
listaron es: cada par de bytes idénticos a través de pliegues; cada par de **vecino aguantó #puesto**
de una secuencia cuyas ventajas sientan en pliegues diferentes (la misma definición de vecino como el informe
de ruptura  *`sequence_boundaries`, aunque un par dos acción de secuencias está listada una vez aquí); para cada #sello de grupo aguantada en dos pliegues, un par por par de pliegues, la
ventaja más baja *id de cada; y cada par a través de pliegues el índice de vector exacto recupera al menos el
umbral. **Dos ventajas de una pliegan nunca es un hallazgo**, cualquier cosa  comparten.

Reutilización de duplicados cercanos el [cercano-*duplicate](#near-duplicates) *retrieval: cada vector de imagen actual
recupera su *`candidates` más cercano **entre los vectores de los otros pliegues**, tan mismos-vecinos
de pliegue nunca uso arriba del atado, y cada marcador es el índice   aritmética propia. Acción de
bytes idénticos un vector, nombrado por la ventaja más baja *id aguantándoles, en el pliegue de aquella ventaja. Un par listado
de quién dos imágenes tanto aguantar un vector lleva su *cosine como *`similarity`, si o no  aclara
el umbral, así que un marco adyacente que es también un duplicado cercano dice ambos.

| Significado | de @knob |
| --- | --- |
| alcance | una emisión con una receta de ruptura (*`TAG` en el CLI, *`tag` en *MCP) |
| *`threshold` | 0.5 a 1, *default 0.95: el más bajo *cosine de un par cercano, *inclusive |
| *`candidates` | 1 a 50, *default 10: cuántos vectores más cercanos de los otros pliegues cada vector recupera |
| *`limit` | 1 a 200, *default 50: el más los hallazgos listaron |
| *`evidence` | las clases un hallazgo listado tiene que aguantar al menos uno de (*`--evidence`, *repeatable, en el CLI); *default todo tres |

### Dónde las #puesto de clip están leídas

| Imagen | de emisión y punto-secuencias de nube, clip de | Vídeo de #sello de grupo #puesto |
| --- | --- | --- |
| receta de secuencia (manifiesta versión 15 y más tardío) | el manifestar | el manifestar |
| cualquiera otra receta, cualesquiera manifiestan versión | el manifestar | el *workspace  ocurrencias de marco, cuándo el informe está computado |

Un *workspace la lectura no es separar de la emisión:  puede cambiar si un clip que comparte aquellos marcos está
importado más tarde.

### Qué una ruptura-informe de escape lleva

*`version` (Actualmente 2), *`scope`, *`assets` (las ventajas de la emisión en un pliegue), *`threshold`,
*`candidates`, *`evidence` (el filtro aplicado), entonces:

| Significado | de campo |
| --- | --- |
| *`near_duplicate_status` | *`computed`; *`model_absent` (ningún modelo dado); *`no_vectors` (ninguna imagen de la emisión aguanta un vector actual del modelo); o *`too_many_vectors` (más de 1,000, así que ninguno estuvo leído). Cualquier cosa pero *`computed` significa ningún par estuvo juzgado por sus vectores, y no *`near_duplicate` el hallazgo dice nada sobre duplicados cercanos |
| *`shared_sequence_status` | dónde las #puesto de clip provinieron: *`manifest` (congelado por una receta de secuencia); *`workspace` (leído ahora); o *`not_determinable` (las #puesto de al menos una ventaja no podría ser encontrada, así que un bajo o cero *`shared_sequence_total` no gobierna fuera compartió clips) |
| *`unplaced` | ventajas en un pliegue que el *workspace ya no controles, o aquello estuvo dibujado de una fuente de vídeo y tener ninguna #puesto grabada; 0 bajo *`manifest` |
| *`model`, *`identity` | el modelo comparó, y la identidad del índice los candidatos provinieron; *null cuándo ninguno estuvo construido |
| *`vectors`, *`unembedded`, *`saturated` | los vectores actuales comparados (0 a no ser que *`near_duplicate_status` es *`computed`), holding de imágenes ninguno, y vectores de quién último candidato recuperado todavía aclaró el umbral, en cuanto a [cercano *duplicates](#what-a-report-carries) |
| *`findings` | cada cual con *`split_pair` (*`train`, *`val`, *`test` orden), *`left` y *`right` (*`asset_id`, *`fold`, *`content_hash`; dejado en el pliegue más temprano), *`evidence`, *`similarity` (*null cuándo cualquier imagen no aguanta ningún vector), *`sequence` (*`source_id` y el más cercano *`left_position` y *`right_position` la dos acción) y *`group_label` |
| *`findings_total` | los hallazgos *`evidence` admite, antes de *`limit` |
| *`exact_identity_total`, *`shared_sequence_total`, *`near_duplicate_total` | cada hallazgo que aguanta que clase de evidencia, cualquier *`evidence` admite |
| *`truncated` | los hallazgos estuvieron cortados en *`limit`; los totales son exactos |

**Orden.** La evidencia más fuerte primero (*`exact_identity`, entonces *`shared_sequence`, entonces
*`near_duplicate`), entonces *`similarity` descendiendo con un *unscored par último, entonces el par de pliegue,
entonces el izquierdo y la ventaja derecha *id. Una emisión igual, igual almacenó los vectores y una consulta igual
dan un informe igual. no hay ninguna página, así que una secuencia larga partida a través de los pliegues pueden pulsar cada
*`near_duplicate`-pasado de hallazgo único el más grande *`limit`: cuándo *`near_duplicate_total` es por encima de los
duplicados cercanos listaron, pide otra vez con *`evidence` conjunto a *`near_duplicate` sólo. Una emisión de 400
marcos que alternan entre dos pliegues da 399 hallazgos de secuencia, y un solitarios cercanos-el par duplicado
junto a él aparece sólo tan.

### Evaluando escape de ruptura

*`scripts/eval_split_leakage.py` Precisión de par de las medidas y retirar en *labeled cariz y filtraciones
sintéticos-*alikes. Cada cual escena sembrada (dibujado tan en el [cercano-duplicado *evaluation](#evaluating-near-duplicates))
da un clip de cuatro marcos de una cacerola lenta, importado como una secuencia de imagen, y tres *standalone
imágenes: un *`crop` y un *`reencode` de marco 0, los cuales son filtraciones  sin secuencia, y un *`sibling`,
un cariz legítimo-parecido aquello es otra escena . El *dataset está publicado con un ***ungrouped**
0.6/0.2/0.2 receta, así que los marcos de cada clip esparcin a través de pliegues. Los pares únicos en dos pliegues diferentes
están juzgados: una filtración es dos imágenes  de una escena, tampoco de ellos su *sibling; unos pares negativos duros
la imagen de una escena con su *sibling; cada otro par es un fácil negativo. Un par pronosticado es cualquier
hallazgo . Porque una secuencia lista sus #puesto vecinas, no cada par de él, el guión
también informa **la ventaja retira**: la acción de filtrar las imágenes nombraron por al menos uno hallazgo cierto.

Medido encima 2026-12-17, 16 escenas (112 imágenes: tren 67, *val 23, prueba 22), *`candidates` 10, encima
una máquina de Linux (*Intel Núcleo *i7-12700*K, 20 lógico *CPUs), Pitón 3.13, *CPU sólo. Sin un modelo
(*`--embedder none`), en cada umbral:

| La precisión | Retira | la ventaja retira | Dura *FP | Fácil *FP | marco~de | cosecha~de marco de marco | marco~*reencode |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1.0 | 0.215 | 0.489 | 0/51 | 0/3340 | 0.519 | 0.0 | 0.0 |

Con el modelo-píxel libre *baseline (*`--embedder pixels`, el cual vive en el cercano-guión duplicado
y no en el *kernel):

| Precisión | de umbral | Retira | la ventaja retira | Dura *FP | Fácil *FP | marco~de | cosecha~de marco de marco | marco~*reencode |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.85 | 0.94 | 0.723 | 0.911 | 2/51 | 4/3340 | 0.907 | 0.429 | 0.839 |
| 0.90 | 1.0 | 0.677 | 0.889 | 0/51 | 0/3340 | 0.870 | 0.343 | 0.839 |
| 0.95 | 1.0 | 0.485 | 0.744 | 0/51 | 0/3340 | 0.667 | 0.114 | 0.710 |
| 0.99 | 1.0 | 0.285 | 0.600 | 0/51 | 0/3340 | 0.519 | 0.0 | 0.290 |

Con *SigLIP 2 (*`google/siglip2-base-patch16-224`), los informes en 0.85, 0.90 y 0.95 aguantó 803,
796 y 335 hallazgos y estuvo cortado en 200, así que no fueron puntuados:

| Precisión | de umbral | Retira | la ventaja retira | Dura *FP | Fácil *FP | marco~de | cosecha~de marco de marco | marco~*reencode |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.97 | 0.824 | 0.646 | 0.822 | 14/51 | 4/3340 | 1.0 | 0.857 | 0.0 |
| 0.99 | 1.0 | 0.338 | 0.622 | 0/51 | 0/3340 | 0.815 | 0.0 | 0.0 |

**Método seleccionado.** Secuencia y evidencia de grupo es exactos y compara grabó #puesto y
#sello ([dónde  son *read](#where-the-clip-positions-are-read)), así que lleva no falso positivo
en este *fixture; su par retira es acotado por listar vecinos sólo.
Reutilización de duplicados cercanos el cercano-duplicado *retrieval con exacto *rescoring y el compartido 0.95
*default umbral, restringido a otros pliegues, más que un método nuevo. Qué los números dicen, y
 no: sin modelo, los clips únicos están cogidos, y cosechas y *re-codifica está perdido; una comparación
de vector les añade en un coste en cariz-*alikes aquello depende en el método y el umbral, y
*SigLIP 2 marcadores formas sintéticas planas tan igualmente que su gama útil en este *fixture los inicios cercanos
0.97. **Ningún umbral aquí está calibrado de verdad imágenes**, y no el dato real estuvo medido: escoger
el umbral en *labeled pares de vuestro dato propio. Cada informe tomó debajo 0.2 *s para 112 vectores.

### Ruptura-límites de escape

- **Una emisión con una receta de ruptura sólo.** Los pliegues existen en ninguna parte más; un *dataset está rechazado.
- **Imágenes sólo, por almacenó vectores sólo.** Las regiones no son comparadas; nada es *embedded, y una
  imagen sin vector actual está contada en *`unembedded`. Encima 1,000 vectores ninguno está leído, y
  *`near_duplicate_status` dice tan mientras el manifestar es la evidencia es todavía informó.
- **Vecinos, no cada par.** Una secuencia partida a través de los pliegues está informado en sus fronteras;
  marcos más allá aparte en dos pliegues están implicados, no listados. Una #sello de grupo está informada una vez por
  par de pliegues.
- **La emisión como congelado, excepto clips de vídeo.** Imagen y punto-secuencias de nube y #sello
  de grupo son el manifestar es. #Puesto de clip del vídeo son el *workspace es a no ser que una receta de secuencia
  les congeló ([dónde  son *read](#where-the-clip-positions-are-read)). Una #sello de grupo es el
  *importer  *declaration, y enmarca *ingested como *stills llevar ninguna secuencia.
- **Nada obra encima lo.** #Ninguno cambios de pliegue y nada está eliminado; publicar otra emisión con
  otra receta (*`--group-by sequence` o *`group_label`) para cambiar el corte.

## Protocolo de evaluación

Los diagnósticos estuvieron evaluados en dato sintético determinista con #sello sabidas, en su
documentados *defaults. El *kernel  las pruebas reconstruyen el dato, *recompute cada número abajo y fallar
cuándo uno ya no empareja esta página (*`tests/kernel/test_quality_signal_evaluation.py`,
*`tests/kernel/test_representativeness_evaluation.py` y *`tests/kernel/test_subset_evaluation.py`).

### *Embedding *outliers

**Dato.** Vectores de 32 dimensiones alrededor de direcciones de unidad aleatoria, para cada de las semillas 1, 2 y 3: cuatro escenas
comunes de 60 miembros alrededor de direcciones aleatorias, con por-coordinar propagaciones Gaussianas de 0.01,
0.03, 0.08 y 0.15 (estancos a difusos); tres raro pero escenas legítimas de 8 miembros con extender
0.02; 6 **global** *outliers, cada cual una dirección aleatoria; y 6 **local** *outliers, cada cual un paso de
0.35 en una dirección aleatoria del centro de uno de las dos escenas más estancas. Sólo el global y
local *outliers es *positives. **Método.** Cada método en su *defaults (*`k=5`, *`max_lof=1.5` o
*`max_knn_distance=0.5`); la precisión es *outliers *flagged encima todo *flagged, retira *outliers
*flagged encima todo *outliers, *summed sobre las tres semillas.

| Parámetros | de método | Lugareño encontrado | Global Precisión | de banderas | Falsa encontrada | Retira |
| --- | --- | --- | --- | --- | --- | --- |
| *`lof` | *k=5, *max_*lof=1.5 | 18 de 18 | 18 de 18 | 1 | 0.97 | 1.00 |
| *`knn` | *k=5, *max_*knn_distancia=0.5 | 18 de 18 | 0 de 18 | 0 | 1.00 | 0.50 |

Ningún miembrodeescena rara era *flagged por cualquier método. *`knn` Encuentra cada global *outlier y pierde
cada lugareño un: un paso que dista mucho de una escena estanca es todavía cercana en plazos absolutos, y cualquier
umbral abajo bastante para  cogerlo miembros de banderas de la escena difusa. Aquello es por qué *`lof` es el
*default. El *`lof` la bandera falsa es una miembro  de una escena común.

**Las escenas raras más pequeñas que *`k`.** El mismo dato con escenas raras de 3 miembros en vez de 8:

| Método | miembrosdeescena Rara *flagged |
| --- | --- |
| *`lof` | 18 de 27 |
| *`knn` | 0 de 27 |

Una escena legítima con menos que *`k` los miembros parece un grupo de *outliers a *`lof`, el cual
es por qué un *outlier es una señal para una persona para mirar en y nunca una razón para sacar cualquier cosa.

### Unicidad y representatividad

El asunto detrás del informe pidió para comparar sembrado *k-medios con una densidad-basado alternativo si
aquello está justificado. **Dato.** Para cada de las semillas 1, 2 y 3, vectores de 32 dimensiones alrededor cuatro
unidad aleatoria direcciones: escenas de 60, 60, 40 y 8 miembros con por-coordinar propagaciones Gaussianas de
0.02, 0.05, 0.08 y 0.02, el último ser la minoría. **Métodos.** *Sembrado *k-medios *medoids* es el
informe embarcado con *`clusters` como dado y el *default semilla. *Cumbres de densidad* es una alternativa
intencionadamente sencilla : la densidad de un vector es el número de vectores dentro de *`coverage_radius`, su
separación la distancia al vector más denso más cercano, y las cumbres son los vectores  de separación
de tiempo de densidad más grande, sin poner a punto. Cada método elige tan muchos representantes como *`clusters`.
Una escena está pegada cuándo una representante es uno de sus miembros, y la cobertura es la acción  de todos los  vectores
dentro de *`coverage_radius` (0.3) de un representante.

| Escenas | de | Representantes del método golpe | de escena de Minoría pegado | Cobertura |
| --- | --- | --- | --- | --- |
| sembrado *k-medios *medoids | 4 | 12 de 12 | 3 de 3 | 1.00 |
| densidad cumbres | 4 | 9 de 12 | 0 de 3 | 0.95 |
| sembró *k-medios *medoids | 3 | 9 de 12 | 0 de 3 | 0.95 |
| densidad cumbres | 3 | 9 de 12 | 0 de 3 | 0.95 |

Con el número derecho de representantes, *k-medios *medoids logrados cada escena que incluye la
minoría, y el *untuned cumbres de densidad puestas varias cumbres en las escenas densas y ninguno en la
minoría. Con uno menos, ambos perdieron la minoría. Aquello es por qué los grupos de informe con *k-medios:
 extiende representantes sobre el dato en vez de *piling les encima las partes más densas. El precio es
lo que  los límites encima nombre: la cuenta tiene que ser grupos escogidos , esféricos  está asumido, y la
partición depende en la semilla. La comparación es sintética y el alternativo *untuned, así que
 justifica la elección para este *fixture y nada más.

### Subconjuntos diversos

El asunto detrás del preestreno pidió para comparar sembrado codicioso *k-centro con facilidad-cobertura
de ubicación en contra sembrada muestreo aleatorio y estratificado. **Dato.** Para cada de las semillas 1, 2 y 3,
vectores de 32 dimensiones alrededor cuatro unidad aleatoria direcciones, cada cual una clase: *`road`, 60 miembros con
por-coordinar propagación Gaussiana 0.02; *`car`, 60 con 0.05; *`tree`, 40 con 0.08; y *`sign`, 8 con
0.02, el raro un. **Métodos.** El informe embarcado en el presupuesto dado encima vectores de región con el
*default mínimo de clase de 1 y la semilla de la escena como la semilla de subconjunto, para *`kcenter` y *`facility`,
y su propio *`random` y *`stratified` *baselines de la misma medida, así que cada *baseline es el malo de
tres muestras diferentes. Radio de cobertura, redundancia y distancia malas son el
medio  sobre las tres semillas; las clases es el total  sobre las semillas de las clases que aguantan un elegir, del
 cuatro por semillas.

| Radio | de | Cobertura de Método de presupuesto | Redundancia de | Clases | de distancia Mala |
| --- | --- | --- | --- | --- | --- |
| 4 | *kcenter | 0.26 | 0.075 | 12 de 12 | 0.00 |
| 4 | facilidad | 0.20 | 0.059 | 12 de 12 | 0.00 |
| 4 | aleatorio | 0.94 | 0.247 | 8 de 12 | 0.00 |
| 4 | estratificó | 0.87 | 0.103 | 9 de 12 | 0.50 |
| 8 | *kcenter | 0.19 | 0.062 | 12 de 12 | 0.00 |
| 8 | facilidad | 0.18 | 0.046 | 12 de 12 | 0.33 |
| 8 | aleatorio | 0.64 | 0.082 | 10 de 12 | 0.50 |
| 8 | estratificó | 0.85 | 0.095 | 9 de 12 | 0.75 |
| 16 | *kcenter | 0.15 | 0.051 | 12 de 12 | 0.00 |
| 16 | facilidad | 0.14 | 0.038 | 12 de 12 | 0.50 |
| 16 | aleatorio | 0.42 | 0.062 | 11 de 12 | 0.71 |
| 16 | estratificó | 0.19 | 0.048 | 12 de 12 | 0.69 |

Ambos métodos logran cada clase en cada presupuesto, el cual el *default clase garantías mínimas, mientras
clases de hojas de muestreo aleatorias sin un elegir hasta el presupuesto es 16 (un radio de cobertura cercano 0.9
es una escena dejó *unrepresented) y el muestreo estratificado hace hasta el presupuesto es bastante grande para
dar cada clase una acción. El muestreo aleatorio cierra en en la cobertura mediana de la selección como el
presupuesto crece pero no en su radio, el cual es el caso peor  sobre las escenas. Ubicación de facilidad tiene el radio de cobertura más bajo y distancia mala por todas partes; *k-el centro tiene
ninguno de la redundancia aquí, porque más lejano-primeras propagaciones su elige, mientras pilas
de ubicación de la facilidad varios elige a las escenasdensas, estancas. Aquello es por qué *`kcenter` es el *default:
el preestreno es para revisar un conjunto diverso, así que un conjunto sin cercano-duplicados que nunca deja una
escena fuera gana sobre la media ligeramente más estanca. Ubicación de facilidad es allí para cuándo las
distancias al vector típico importan más.

***Outlier Sensibilidad.** Las mismas escenas con 4 vectores más lejanos, cada cual una dirección aleatoria, por semillas,
vectoresdeimagen entera, un presupuesto de 5, y el número del 12 inyectó *outliers entre el elige:

| Método | *Outliers elegido |
| --- | --- |
| *kcenter | 5 de 12 |
| facilidad | 2 de 12 |
| aleatorio | 0 de 12 |

*K-El centro pone sobre un tercer de su elige en vectores que es diferente todo, porque más lejano-primer
les logra primero; ubicación de facilidad mayoritariamente pasa el presupuesto en las escenas. Aquello es el límite
nombró encima, y por qué el preestreno es para una persona para leer.

***Runtime Y memoria.** 500 vectores de 768 dimensiones, 8 clases, un presupuesto de 250, midió una vez en
un portátil: aproximadamente 3 segundos para cualquier método, casi todo de él el *pairwise distancias, y un presupuesto
de 50 o de 500 cambió él por menos de un segundo; aproximadamente 17 *MiB de asignaciones allende los vectores
(el proceso *peaked cercano 130 *MiB, la entrada generada incluida). La prueba afirma sólo un techo
suelto, así que una máquina lenta no lo falla.

El dato es sintético y los números son para estas escenas:  asoman que el preestreno computa
lo que esta página describe y que el *defaults separar los casos construyeron aquí, no una exactitud en
imágenes reales.

### *Embedding Proyecciones

El asunto detrás de la proyección pidió *PCA como determinista *baseline, preservación de barrio
y *runtime y memoria, con muestreo que mantiene clases raras. **Dato.** Para cada de las semillas 1, 2
y 3, vectores de 32 dimensiones alrededor cuatro unidad aleatoria direcciones, cada cual una clase: *`road`, 60
miembros con por-coordinar propagación Gaussiana 0.02; *`car`, 60 con 0.05; *`tree`, 40 con 0.08; y
*`sign`, 8 con 0.02, el raro un. **Método.** El informe embarcado encima vectores de región con *`k` 5 y
la semilla de la escena, en el dado *`limit`; en 168 nada es *sampled. El diseño aleatorio es una plaza
uniforme sembrada  puntuado con el mismo *trustworthiness en la misma muestra. Todo es el malo sobre
las tres semillas. Acuerdo de clase es la acción  de puntos cuya clase más cercana *centroid en el plano es
su clase propia .

| El límite | Proyectó | *Trustworthiness | diseño Aleatorio | acuerdo de | Clase de varianza Explicado |
| --- | --- | --- | --- | --- | --- |
| 40 | 40 | 0.933 | 0.510 | 0.843 | 1.000 |
| 100 | 100 | 0.904 | 0.513 | 0.814 | 1.000 |
| 168 | 168 | 0.887 | 0.509 | 0.825 | 1.000 |

*PCA Mantiene los barrios lejos mejores que un diseño aleatorio, el cual puntúa aproximadamente 0.5, y las cuatro
escenas sabidas se quedan separadas en el plano. *Trustworthiness Caídas un poco tan más los puntos están
proyectados, y los dos componentes aguantan aproximadamente cuatro *fifths de la varianza de estas cuatro escenas.

**Reproducibilidad.** La misma entrada, los parámetros y la semilla dan coordenadas idénticas. Con nada
*sampled, la semilla sólo elige el inicio de iteración de poder, y las semillas 1, 2 y 3 encima una escena
no movió ningún punto por 1*e-4. La prueba afirma ambos.

**Retencióndeclase rara.** Las mismas escenas con *`sign` corte a 3 miembros, un *`limit` de 30 de los 163
vectores, y siembra 1 a 12:

| El mínimo por clase | Siembra mantener la clase rara | los miembros Raros mantenidos |
| --- | --- | --- |
| 1 | 12 de 12 | 1.25 de 3 |
| 0 | 6 de 12 | 0.58 de 3 |

Sin un mínimo de clase la muestra es uniforme y pierde la clase rara por la mitad las semillas; el *default
el mínimo mantiene él en todo de ellos. El mínimo es un piso , no una acción, así que una clase rara se queda delgada.

***Runtime Y memoria.** 500 vectores de 768 dimensiones de ruido isótropo, el caso peor porque iteración
de poder entonces corre a su tapón de 300 pasos para ambos componentes (*`converged` es falso y el
*trustworthiness es aproximadamente 0.57), midió una vez en un portátil: aproximadamente 4 segundos, casi todo de él el
*pairwise distancias y la iteración, y aproximadamente 20 *MiB de asignaciones allende los vectores para 500
vectores de 32 dimensiones. Las pruebas afirman techos sueltos únicos (30 segundos y 200 *MiB), así que una máquina
lenta no les falla.

***UMAP.** No evaluado: no es embarcado, para las razones debajo
[*Method](#method). La comparación el asunto pidió esperas en una decisión de dependencia.

El dato es sintético y los números son para estas escenas:  asoman que la proyección computa
lo que esta página describe, no una exactitud en imágenes reales.

### Señales de imagen

**Dato.** El *textured patrón de prueba en 256 por 192 píxeles: 20 imágenes limpias (semillas 0 a 19); 4
cada (semillas 0 a 3) empañados (radio Gaussiano 4), oscurecido (cada valor dividido por 8), *brightened
(225 más un noveno de cada valor), *flattened (120 más un treinta-segundo de cada valor) y dos
tercios *blacked fuera (*clipped); y 4 imágenes minúsculas de 32 por 24. **Método.** *Default Umbrales; para
cada degradación, retira es la acción de sus imágenes que crian su código esperado y precisión la
acción de todas las  imágenes que crian que código que lleva la degradación. La última fila cuenta cualquier código.

| Degradación | código Esperado | la | precisión Criada | Retira |
| --- | --- | --- | --- | --- |
| borroso | *`IMAGE_BLURRY` | 4 de 4 | 0.36 | 1.00 |
| oscuro | *`IMAGE_UNDEREXPOSED` | 4 de 4 | 1.00 | 1.00 |
| brillante | *`IMAGE_OVEREXPOSED` | 4 de 4 | 1.00 | 1.00 |
| plano | *`IMAGE_LOW_CONTRAST` | 4 de 4 | 0.33 | 1.00 |
| *clipped | *`IMAGE_CLIPPED` | 4 de 4 | 1.00 | 1.00 |
| minúsculo | *`IMAGE_TOO_SMALL` | 4 de 4 | 1.00 | 1.00 |
| cualquier degradación | cualquier código | 24 de 24 | 1.00 | 1.00 |

Ninguna imagen limpia crió un código. Las precisiones bajas son códigos  crió junto: oscurecido, *brightened
y *flattened las imágenes también pierden contraste, y *flattened unos, algunos *brightened unos y uno minúsculo uno
también leído como *blurry, porque una imagen plana tiene ningún borde para medir. Un marco oscuro real de un paseo
de noche está medido exactamente como el patrón oscurecido es: la señal no puede decir un defecto de exposición
de una escena que es oscuro.

### Qué la evaluación no asoma

El dato es sintético, así que los números dicen que el código computa lo que esta página describe y que el
*defaults separar los casos construyeron aquí; no son una exactitud medida en imágenes reales o reales
*embeddings, cuyos barrios difieren por modelo. Para medir los diagnósticos por tu cuenta dato,
sigue [Evaluando *it](#evaluating-it) encima con *outliers o degradaciones te inyectas,
y mantener las #sello.

## Cómo  cabe con editorial y exportador

```mermaid
flowchart LR
    Trunk["dataset trunk"]
    Guards["publish guards\nempty, schema, emptied members,\nunreviewed work"]
    Report["QualityReport"]
    Release["release\n(frozen manifest)"]
    Verify["verify"]
    Rows["export compatibility rows"]
    Split["split report"]
    Export["export\nconsent: allow_lossy"]

    Trunk -->|publish| Guards
    Guards -->|passes| Release
    Guards -.->|same functions| Report
    Verify -.->|read| Report
    Rows -.->|mapped| Report
    Split -.->|mapped| Report
    Release -->|export| Export
    Rows --> Export
    Trunk -.->|scope draft| Report
    Release -.->|scope release, target| Report
```

Ley de flechas sólidas; salpicado unos son lee. El informe sienta junto a los guardias, no delante de ellos.

## Qué el informe no puede detectar

Un informe limpio significa no problema estructural y ninguno de los problemas de cobertura sabidos estuvo encontrado. No significa
 las #sello son derechas o el *dataset está cabido para utilizar.

- **Si una #sello es correcta.** Una caja en el objeto incorrecto, o la clase incorrecta, es *schema-válido.
- **Cercano-duplicados y escape nadie declaró.** Los bytes idénticos únicos están comparados, y el informe
  de ruptura sólo mantiene declarado agrupa junto. El [cercano-duplicado *report](#near-duplicates), el
  [ruptura-escape *report](#split-leakage) y el *analytics
  [*`diversity` y *`split_leakage`](analytics.md#a-result) *metrics comparar almacenado *embedding
  los vectores cuándo pedidos a.
- **Ruido de #sello e incongruencia** entre *annotators.
- **Intimidad, autorizando o seguridad del contenido.**
- **Si el *dataset portadas el mundo real.** Cuentas de clase asoman qué es *labeled, no qué falta
  .
- **Bytes en un borrador.** Alcance de borrador comprueba que un *blob es presente; alcance de emisión única *re-*hashes.

## Límites

- Alcance de borrador es más-esfuerzo bajo concurrente escribe.  Lee en una transacción pero no toma
  el escribir cerradura, así que un escribir aterrizando *mid-el informe lo puede dejar mezclando dos estados. Publica *re-controles
  sus guardias propios bajo el escribir cerradura, así que el informe puede ser *stale pero un publicar nunca es erróneamente
  dejado por él.
- El navegador asoma el *`draft` y *`release` informes pero no un *`target` informe, y lista ninguna
  evidencia *ids; una ventaja no tiene ninguna alocución de su propio en la aplicación para enlazar a. La evidencia es disponible
  a través del *SDK, RESTO, el CLI y *MCP.
- Alcance de borrador lee las anotaciones de cada miembro una ventaja a la vez, tan *`DatasetService.stats` hace.
   Es *metadata sólo, pero no liberar en un tronco muy grande.
- La evidencia es *capped en 20 *ids por asunto. *`evidence_total` Y *`count` es exacto.
- El *schema control de vulneración utiliza el proyecto  activo *schema; una emisión no es *re-validado contra
  su *schema, los cuales publican ya hizo.
- Una emisión de quién manifestar *blob está ido está informado como *`MANIFEST_ALTERED` sólo.

## Comparando predicciones con confirmó anotaciones

*`PredictionComparisonService.compare` Marcadores las predicciones de un modelo contra las #sello una persona
juzgada en un trabajo.  Es *kernel-único:  hay sin descanso, CLI, *MCP o superficie de navegador todavía.  Lee uno
*snapshot y escribe nada - ninguna anotación, progreso o *`touched_at` movimientos - y no corre ningún modelo, así que
ningún *runtime la admisión está consultada. Las predicciones son valora la visita ya controles, como las
propuestas un modelo regresado para una imagen o una secuencia.

```python
from visionset.kernel.domain.prediction_comparison import (
    GeometryMetric,
    MatchCriteria,
    PredictionSet,
)
from visionset.kernel.services.prediction_comparison_service import PredictionComparisonService

comparisons = PredictionComparisonService(workspace)
criteria = MatchCriteria(metric=GeometryMetric.BOX_IOU, iou_threshold=0.5, min_confidence=0.3)
predictions = PredictionSet(predictions=compared)  # ComparedPrediction values
comparisons.compare(job.id, predictions, criteria)  # one unit per asset of the job
comparisons.compare(job.id, predictions, criteria, source_id=source.id)  # one per occurrence
```

**Qué es verdad de tierra.** El almacenó #sello de una unidad cuya ventaja el trabajo graba una persona que juzga:
*`annotated`, *`review_pending` o *`accepted`, el [*keyframe *rule](annotations.md#keyframes-a-judged-annotation-at-an-occurrence).
*Provenance No Lo decide: la #sello de un modelo una persona confirmó es verdad de tierra, y un
*`pre_labeled` las #sello de la ventaja nunca son. Una unidad en *`unannotated`, *`pre_labeled` o *`skipped`, o cuya
ventaja el trabajo no lleva, está listado en *`skipped` con su progreso; su almacenado etiqueta cuenta en
*`skipped_annotations` y sus predicciones en *`unscored_predictions`, y tampoco introduce un marcador.
Una predicción nunca es verdad de tierra. Como con cada lectura de progreso, una ventaja un lote estuvo cortado encima
ya *labeled abre *`annotated` sin cualquiera habiendo mirado otra vez.

**Qué una unidad es.** Sin *`source_id`, una ventaja el trabajo lleva, y una predicción  *`unit_id` es la
ventaja *id. Con él, una ocurrencia de marco de aquella fuente, y *`unit_id` es la ocurrencia *id: una ventaja
asomada en dos ocurrencias es dos unidades , y sus #sello son verdad de tierra  en cada.

**El protocolo.** Cada entrada es explícita: *`metric` (*`box_iou`, *`mask_iou` o *`polygon_iou`; el
dos píxel *metrics píxeles de cuenta, un polígono encendido en centros de píxel), *`iou_threshold` en
(0, 1], y un opcionales *`min_confidence` en [0, 1]. Dentro de cada unidad:

1. Una predicción que puntúa bajo *`min_confidence`, o llevando ningún marcador cuándo uno está puesto, está listado en
   *`below_confidence` y dejó fuera. Un marcador igual al mínimo está mantenido.
2. Geometría el métrico no mide - cualquier cosa pero una caja bajo *`box_iou`, una máscara bajo
   *`mask_iou` o un polígono bajo *`polygon_iou`; una caja cuya área no es positiva o es demasiado grande para
   dos áreas para ser *summed en punto flotante; una máscara sin *foreground píxel; un polígono sin área
   o demasiado grande a *rasterize - está listado en
   *`unsupported_annotations` o *`unsupported_predictions`, nunca emparejado, nunca aproximado, y
   nunca un perder o un falso positivo.
3. Las #sello y las predicciones de la misma clase son *paired *greedily por descender *IoU, entonces anotación
   *id, entonces predicción *id. Unas cuentas de par cuándo su *IoU es al menos el umbral; cada #sello y cada
   pares de predicción como máximo una vez. Estos son *`matches`.
4. Qué queda es *paired la misma manera a través de clases. Estos son *`class_disagreements`: la
   geometría acuerda, la clase  no. Nunca cuentan tan partidos.
5. Una predicción todavía *unpaired es un falso positivo; una #sello todavía *unpaired es un perder.

**Marcadores.** Global y por clase, *`ground_truth` es partidos, desacuerdos y pierde;
*`predictions` es partidos, desacuerdos y falsos *positives. Unas cuentas de desacuerdo una vez en la clase de su
#sello y una vez en su predicción es. *`precision` Es partidos sobre predicciones, *`recall`
partidos encima verdad de tierra, y *`f1` su armónico malo; cada cual es *`null` cuándo su denominador es cero.

**Negativas.** *`JobNotFound`; *`BatchNotFound` O *`WorkspaceCorrupt` cuándo los lote o
grupo de tarea del trabajo está ido; *`SourceNotFound` para una fuente fuera del proyecto del trabajo;
*`FrameOccurrenceNotFound` para una predicción que nombra una ocurrencia la fuente no tiene, y
*`AssetNotInJob` para uno nombrando una ventaja el trabajo no lleva. Criterios fuera de gama, un desaparecido
métrico o umbral, y dos predicciones con uno *id está rechazado cuándo  están construidos.

**Determinismo.** Las unidades entran ventaja *id orden, u orden de #puesto de la ocurrencia; cada lista está ordenada por
*id. Igual *workspace el estado y las entradas dan un informe igual, cualquier cosa ordena las predicciones entraron.
El informe lleva *`version` (actualmente 1) y ningún tiempo. Un trabajo acabado o un lote cerrado pueden ser
comparados, porque  es un leído.
