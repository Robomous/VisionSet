# Reporte de calidad

El reporte de calidad dice qué está mal, o qué conviene saber, de un dataset antes de publicarlo, de
una release antes de entrenar con ella y de una release antes de exportarla para un formato o
entrenador. Es una lectura de comprobaciones que el kernel ya hace, no un segundo validador. Donde
una regla tiene un control duro, el reporte llama a la misma función que el control, así que ambos
no pueden discrepar. Todo lo demás se marca como solo de reporte.

El reporte nunca cambia datos ni corrige nada. No añade ningún rechazo propio: publicar rechaza
exactamente lo que rechazan sus controles, y el reporte te lo avisa de antemano. Un `remedy` es un
consejo: la corrección se hace donde está el trabajo (anotar, completar o promover lotes, editar la
membresía del dataset, publicar un esquema), por la CLI, REST, MCP o el navegador.

```python
from visionset.kernel.services import QualityService

quality = QualityService(workspace)
quality.assess_dataset(dataset.id)  # scope "draft": what a publish would freeze right now
quality.assess_release(release.id)  # scope "release": the frozen manifest and its media
quality.assess_release(release.id, exporter=exporter, target=target)  # scope "target"
```

## Alcances

| Alcance | Juzga | Lee |
| --- | --- | --- |
| `draft` | El trunk vivo de un dataset, el conjunto que una publicación congelaría. | Solo metadatos. De un blob se comprueba que exista; nunca se decodifica ni se calcula su hash. |
| `release` | Una release publicada y su manifiesto congelado. | El manifiesto y, como hace [`verify`](releases.md#verification), cada blob que nombra. |
| `target` | Una release más un formato de exportación o destino de entrenador. | Todo lo que lee `release`, más las filas que devuelve [`check_export`](releases.md#what-a-format-can-carry-and-what-this-release-actually-holds). |

El `scope` de un problema es donde se encontró. El `scope` del reporte es lo que se pidió.

## Severidad

| Severidad | Significado |
| --- | --- |
| `blocking` | Hoy se rechaza una publicación o exportación, o fallaría o produciría una salida no confiable, hasta que esto se resuelva. |
| `warning` | Un problema conocido de cobertura, metadatos o pérdida al exportar. Nada lo rechaza, o el rechazo se levanta con una opción de consentimiento. |
| `info` | Un dato que conviene saber, nunca un defecto. |

## Qué contiene un problema

| Campo | Significado |
| --- | --- |
| `code` | Un nombre estable en `UPPER_SNAKE`. El vocabulario es abierto: un cliente tolera un código que añada una versión posterior. |
| `severity`, `scope` | Como arriba. |
| `message`, `remedy` | Qué se encontró y qué hace una persona al respecto. |
| `count` | De cuántas cosas trata el problema. La unidad depende del código: activos, anotaciones, clases. |
| `evidence`, `evidence_total` | A lo sumo 20 ID ordenados (ID de activos, nombres de clase, hashes de contenido, `class:geometry`) y cuántos hay en total. `truncated` es true cuando la lista se corta. En `UNREVIEWED_WORK` los ID salen del subconjunto que lista el propio rechazo de publicación (a lo sumo 20 lotes, a lo sumo 20 activos cada uno), no de los primeros 20 globales; `count` y `evidence_total` son el número exacto de activos. |
| `guard` | El código de error del control duro que rechaza por este problema, o null cuando solo lo dice el reporte. `enforced` es `guard != null`. |
| `consent` | La opción que permite que la acción controlada siga adelante: `allow_unreviewed` o `allow_lossy`. Concederla es decisión de la persona responsable. |

El reporte contiene `version` (actualmente 1), `scope`, `subject_id` (el ID del dataset o de la
release), `format` y `target` en un reporte `target`, `assets`, `issues`, `counts` por severidad,
`class_counts`, `truncated` y `limits`. No lleva hora. Los problemas se ordenan por severidad, luego
código y luego evidencia, así que un mismo estado del workspace da los mismos bytes (un reporte de
release también lee los registros actuales de lotes, consulta [más abajo](#negative-samples-are-valid)), e insertar los miembros en otro orden da el mismo reporte.
Añadir un código no cambia `version`; eliminar, renombrar o cambiar el significado de uno sí.

## Quién es responsable de cada comprobación

Un responsable por código. Un *control duro* rechaza por sí mismo; *solo de reporte* significa que
este reporte es el único lugar donde se hace el hallazgo, y nada rechaza por él.

| Código | Severidad | Se halla en | Lo impone | Origen del veredicto |
| --- | --- | --- | --- | --- |
| `DATASET_EMPTY` | blocking | draft | `EMPTY_RELEASE` al publicar | el trunk está vacío |
| `SCHEMA_MISSING` | blocking | draft | `SCHEMA_NOT_FOUND` al publicar | el proyecto no tiene esquema |
| `ANNOTATION_SCHEMA_VIOLATION` | blocking | draft | `RELEASE_CONTENT_WOULD_VIOLATE_SCHEMA` al publicar | la función que la publicación llama para juzgar las etiquetas contra el esquema activo; la evidencia son los nombres de clase |
| `MEMBER_EMPTIED_UNDER_OPEN_WORK` | blocking | draft | `RELEASE_HAS_DELETED_LABELS` al publicar, sin consentimiento | la función que llama la publicación; la misma regla. Ningún consentimiento lo levanta: termina el lote, vuelve a etiquetar los activos o quítalos del dataset. La evidencia son ID de activos; los ID de los lotes abiertos están en el `detail` del rechazo de publicación |
| `UNREVIEWED_WORK` | blocking | draft | `RELEASE_HAS_UNREVIEWED_WORK` al publicar, consentimiento `allow_unreviewed` | la función que llama la publicación; la misma regla, el mismo límite, y omite el trabajo sobre un miembro que reporta `MEMBER_EMPTIED_UNDER_OPEN_WORK`. El remedio es completar o corregir los lotes abiertos (o volver a etiquetar o quitar los activos). La evidencia son ID de activos; los ID de los lotes abiertos están en el `detail` del rechazo de publicación, no en el reporte |
| `CALIBRATION_MISSING`, `CALIBRATION_RESOLUTION_MISMATCH` | blocking | draft | los mismos códigos al publicar | la construcción del activo congelado |
| `MEDIA_MISSING` | blocking | draft, release | solo de reporte | draft: falta el blob. Release: el `missing` de `verify` |
| `MEDIA_CORRUPT` | blocking | release | solo de reporte | el `corrupt` de `verify` |
| `MANIFEST_ALTERED` | blocking | release | solo de reporte | el `manifest_intact` de `verify`; se reporta solo, pues no vale la pena recorrer un manifiesto alterado |
| `RELEASE_CACHE_MISMATCH` | warning | release | solo de reporte | el `cache_mismatches` de `verify`; un defecto de la construcción, no un daño |
| `UNLABELED_ASSET` | warning | draft, release | solo de reporte | consulta [más abajo](#negative-samples-are-valid) |
| `NO_ANNOTATIONS` | warning | draft, release | solo de reporte | ningún activo tiene una anotación |
| `CLASS_WITHOUT_EXAMPLES` | warning | draft, release | solo de reporte | una clase del esquema sin anotaciones, una vez que alguna otra clase tiene alguna. Un borrador usa el esquema activo del proyecto; una release usa las clases que congeló su manifiesto |
| `DUPLICATE_CONTENT` | warning | draft, release | solo de reporte | bytes idénticos en más de un activo; la evidencia es el hash de contenido |
| `ASSET_SIZE_MISSING` | warning | draft, release | solo de reporte | una imagen sin ancho o alto registrado |
| `EXPORT_CLASS_DROPPED` | warning | target | `LOSSY_EXPORT_NOT_CONSENTED`, consentimiento `allow_lossy` | las filas de compatibilidad de exportación con estado `dropped`; la evidencia es `class:geometry` |
| `EXPORT_CLASS_DEGRADED` | warning | target | `LOSSY_EXPORT_NOT_CONSENTED`, consentimiento `allow_lossy` | las filas con estado `degraded` |
| `EXPORT_MODALITY_DROPPED` | warning | target | `LOSSY_EXPORT_NOT_CONSENTED`, consentimiento `allow_lossy` | activos de una modalidad que el formato no puede escribir |
| `EXPORT_ASSETS_UNTAGGED` | warning | target | solo de reporte | activos que un formato de tag único recibe sin tag |
| `SPLIT_TOO_FEW_UNITS`, `SPLIT_EMPTY_FOLD`, `SPLIT_NO_GROUP_LABELS`, `SPLIT_PARTIAL_GROUP_LABELS`, `SPLIT_LABELS_BRIDGED`, `SPLIT_DUPLICATES_MERGED`, `SPLIT_CLASS_MISSING_FROM_FOLD`, `SPLIT_NO_SEQUENCES`, `SPLIT_UNSEQUENCED_ASSETS`, `SPLIT_BLOCKS_BRIDGED`, `SPLIT_SEQUENCE_BOUNDARIES` | warning | release | solo de reporte | las advertencias del [reporte de partición](releases.md#what-the-cut-came-to), un problema por código: `count` es cuántas advertencias lo llevaban, `message` une las suyas y `SPLIT_EMPTY_FOLD` lista como evidencia los nombres de las particiones vacías. `SPLIT_TOO_FEW_UNITS`, `SPLIT_PARTIAL_GROUP_LABELS`, `SPLIT_NO_SEQUENCES`, `SPLIT_UNSEQUENCED_ASSETS` y `SPLIT_SEQUENCE_BOUNDARIES` tienen su propio remedio; las demás comparten uno |
| `SPLIT_NOT_DEFINED` | info | release | solo de reporte | la release se publicó sin receta de partición |

Las filas de exportación se asignan, nunca se recalculan: el alcance `target` llama al mismo
`check_export` que llaman una exportación y su diálogo de consentimiento. Una clase descartada sin
anotaciones no excluye nada y no se reporta.

### Las muestras negativas son válidas

Un activo del trunk sin anotaciones no es sospechoso en sí. Un activo que una persona resolvió como
`annotated` o `accepted` sin nada dibujado es una muestra negativa revisada y vacía, y el reporte
nunca lo marca. `UNLABELED_ASSET` es un activo sin anotaciones que ninguna tarea ha resuelto así.
Los activos que un lote omitió nunca llegan al trunk, y los miembros eliminados no se cuentan.

Un manifiesto congelado no registra por qué un activo no tiene etiquetas, así que una release se
juzga con la misma regla contra los registros de lotes que el workspace contiene **ahora**. Por eso
el estado de revisión en un reporte de release refleja los registros actuales de lotes, no solo la
release congelada, y puede cambiar entre dos llamadas aunque la release no pueda.

### Duplicados

Dentro de un proyecto, bytes idénticos son un solo activo, así que `DUPLICATE_CONTENT` solo se activa
con datos que eludieron esa regla, como un manifiesto hecho a mano o importado. Es solo por hash
exacto; las imágenes parecidas con otros bytes van en el
[reporte de casi duplicados](#near-duplicates), aparte.

## Cómo leerlo

| Interfaz | Borrador | Release o destino |
| --- | --- | --- |
| SDK | `QualityService.assess_dataset(dataset_id)` | `QualityService.assess_release(release_id, exporter=, target=)` |
| REST | `GET /datasets/{id}/quality` | `GET /releases/{id}/quality?format=\|target=` (a lo sumo uno) |
| CLI | `visionset dataset quality -p PROJECT [--json]` | `visionset release quality TAG -p PROJECT [--format F \| --target T] [--json]` |
| MCP | `get_quality_report(project)` | `get_quality_report(project, tag, target?, format?)` |

Las cuatro devuelven los mismos conteos, severidades y códigos para el mismo estado. La CLI sale
con 0 siempre que se produjo el reporte, haya encontrado lo que sea: la respuesta son los conteos,
y un código de salida distinto de cero significa que falló el propio comando (una release o formato
desconocido, o un error de uso).

El navegador muestra los reportes `draft` y `release` como un panel *Quality* en la barra lateral
(rail) de la sección Dataset (consulta [la sección del
dataset](ui.md#the-dataset-its-releases-and-getting-the-data-out)): los conteos, el mensaje, remedio
y conteo de cada hallazgo, si un control rechaza por él y un enlace a Overview o Classes, donde se
hace el remedio. El reporte de una release se lee solo cuando se pide, porque vuelve a leer cada
blob. El navegador no tiene reporte `target`; la comprobación previa del panel Export lee las mismas
filas de compatibilidad. El navegador no lista ID de evidencia.

## Señales de imagen

El reporte de señales de imagen mide los píxeles de cada imagen del trunk de un dataset y lista las
que quedan fuera de un umbral. Es un reporte aparte, de solo lectura, junto al de calidad y no parte
de él: una **señal es un hecho medido, no un defecto confirmado**. Un fotograma oscuro de una
conducción nocturna o uno borroso de un objeto rápido pueden ser justo los datos de entrenamiento
que quieres, así que nada rechaza, descarta, elimina ni reetiqueta una imagen por una señal, y toda
señal tiene severidad `info`.

```python
quality.assess_image_signals(dataset.id)  # the defaults below
quality.assess_image_signals(dataset.id, ImageSignalThresholds(min_short_edge=320))
```

| Interfaz | Llamada |
| --- | --- |
| SDK | `QualityService.assess_image_signals(dataset_id, thresholds=None)` |
| REST | `GET /datasets/{id}/image-signals?min_short_edge=&max_aspect_ratio=&...` |
| CLI | `visionset dataset image-signals -p PROJECT [--min-short-edge N ...] [--json]` |
| MCP | `get_image_signals(project, min_short_edge?, ...)` |

Las cuatro devuelven el mismo reporte para el mismo estado y umbrales. La CLI sale con 0 siempre
que se produjo el reporte.

### Qué se mide

Cada imagen se decodifica como lo hace la ingesta, con su orientación EXIF aplicada, así que `width`
y `height` son el tamaño que muestra un visor. Las demás medidas se toman sobre una copia en escala
de grises: la imagen se convierte a luma de 8 bits (0.299 R + 0.587 G + 0.114 B) y luego se reduce
promediando por bloques hasta que su lado largo mida a lo sumo 512 píxeles, sin ampliarla nunca, de
modo que un umbral significa lo mismo a cualquier resolución.

- **La nitidez** es la varianza del laplaciano de 4 vecinos (kernel `0 1 0 / 1 -4 1 / 0 1 0`) de la
  copia en grises, sin su borde de un píxel. Cada respuesta se guarda desplazada en 128 y limitada a
  0-255, así que un borde más fuerte que 128 cuenta como 128 y la varianza es a lo sumo 16384.
- **El brillo** es el valor de gris medio, de 0 a 255, y **el contraste** su desviación estándar
  poblacional.
- **El recorte** es la proporción de píxeles de la copia con gris de 0 a 2 o de 253 a 255.

| Código | Valor medido | Umbral | Predeterminado | Rango |
| --- | --- | --- | --- | --- |
| `IMAGE_TOO_SMALL` | el lado más corto, en píxeles | menor que `min_short_edge` | 64 | 1 a 100000 |
| `IMAGE_ASPECT_EXTREME` | lado largo dividido entre lado corto | mayor que `max_aspect_ratio` | 4 | 1 a 1000 |
| `IMAGE_BLURRY` | varianza del laplaciano (nitidez) | menor que `min_sharpness` | 25 | 0 a 16384 |
| `IMAGE_UNDEREXPOSED` | brillo medio, 0 a 255 | menor que `min_brightness` | 40 | 0 a 255 |
| `IMAGE_OVEREXPOSED` | brillo medio, 0 a 255 | mayor que `max_brightness` | 215 | 0 a 255 |
| `IMAGE_CLIPPED` | proporción de píxeles en 0-2 o 253-255 | mayor que `max_clipped_fraction` | 0.25 | 0 a 1 |
| `IMAGE_LOW_CONTRAST` | desviación estándar del brillo | menor que `min_contrast` | 10 | 0 a 128 |
| `IMAGE_UNMEASURABLE` | ninguno: falta el blob o no se decodifica | | | |

Una imagen puede generar varios códigos: un fotograma muy oscuro suele tener además bajo contraste y
poca nitidez. Todos los umbrales son opcionales; uno omitido toma su valor predeterminado. Un valor
fuera de rango, un valor no finito o `min_brightness` no menor que `max_brightness` se rechaza con
`INVALID_IMAGE_SIGNAL_THRESHOLDS` (422 por REST) antes de medir nada. Los valores predeterminados
son laxos a propósito, para que el reporte empiece silencioso; hazlos más estrictos según la cámara
y el caso de uso.

### Qué contiene el reporte

El reporte contiene `version` (actualmente 1), `subject_id` (el ID del dataset), `assets` (miembros
del trunk), `measured` (imágenes decodificadas), `skipped` (miembros que no son imágenes, como
escaneos de nube de puntos), `flagged` (activos distintos con al menos una señal), los `thresholds`
contra los que se midió, `signals`, `truncated` y `limits`. Cada señal tiene `code`, `severity`
(siempre `info`), `message`, `remedy`, `count` (exacto) y a lo sumo 20 filas de `evidence` ordenadas
por ID de activo, cada una con `asset_id`, `measured` y `threshold` (ambos null en
`IMAGE_UNMEASURABLE`). Las señales se ordenan por código. El reporte no lleva hora, así que las
mismas imágenes y umbrales dan los mismos bytes. Añadir un código no cambia `version`; eliminar,
renombrar o cambiar el significado de un código o una medida sí.

Un archivo multimedia faltante o dañado es aquí `IMAGE_UNMEASURABLE` y nunca un fallo; donde eso es
un hallazgo es en `MEDIA_MISSING` y `MEDIA_CORRUPT` del reporte de calidad.

### Profundidad de bits y color

Toda medida es sobre 8 bits. Una imagen en color, de paleta o con alfa se convierte a luma como
arriba; el alfa se ignora, así que cuenta el color guardado bajo un píxel transparente. Un PNG con
16 bits por canal de color se reduce a 8 bits por canal al decodificarlo, y mide exactamente como su
versión de 8 bits. **Un PNG en escala de grises de 16 bits no se escala:** toda muestra por encima
de 255 se lee como blanco, así que esa imagen se mide como brillante y recortada muestre lo que
muestre, y sus señales de exposición, recorte, contraste y nitidez no dicen nada sobre ella. JPEG
aquí siempre es de 8 bits. Las pruebas del kernel verifican cada uno de estos comportamientos,
incluido el de grises de 16 bits.

### Qué no pueden decirte las señales de imagen

- **Si una imagen es inusual para este dataset.** Eso es una pregunta sobre embeddings guardados,
  no sobre píxeles: consulta [valores atípicos de embeddings](#embedding-outliers). Los grupos de
  casi duplicados de vectores guardados son la métrica de analítica
  [`diversity`](analytics.md#a-result), no una señal.
- **Si una señal importa.** Un umbral es un número, no un juicio sobre el caso de uso.
- **Defectos locales.** Toda medida es sobre la imagen completa, así que un fondo nítido tras un
  sujeto borroso se lee como nítido.
- **El ruido y los artefactos de compresión** elevan la medida de nitidez en vez de bajarla.

El reporte decodifica cada blob de imagen del trunk, de a uno, así que en un dataset grande tarda más
que el reporte de calidad del borrador. El navegador no lo muestra.

## Anotaciones sospechosas

El reporte de anotaciones sospechosas ordena las etiquetas revisadas del trunk de un dataset según
la evidencia de que podrían estar mal. Es un diagnóstico aparte, de solo lectura, junto al reporte
de calidad y no parte de él: **cada hallazgo es una sospecha, no un error confirmado**, y su
`reason` lo dice. Nada edita, borra, reetiqueta ni degrada una etiqueta por un hallazgo; una persona
mira y decide, con el flujo normal de lote de corrección.

```python
predictions = SuspectPredictions(predictions=(...))  # SuspectPrediction values
quality.assess_suspect_annotations(dataset.id)  # duplicates only
quality.assess_suspect_annotations(dataset.id, predictions, SuspicionThresholds(min_confidence=0.7))
```

| Interfaz | Llamada |
| --- | --- |
| SDK | `QualityService.assess_suspect_annotations(dataset_id, predictions=None, thresholds=None)` |
| REST | `POST /datasets/{id}/suspect-annotations?min_confidence=&match_iou=&...` con cuerpo `{"predictions": [...]}` |
| CLI | `visionset dataset suspect-annotations -p PROJECT [--predictions FILE] [--min-confidence X ...] [--json]` |
| MCP | `get_suspect_annotations(project, predictions?, min_confidence?, ...)` |

Las cuatro devuelven el mismo reporte para el mismo estado, predicciones y umbrales. REST usa `POST`
solo porque las predicciones viajan en el cuerpo; es una lectura. La CLI sale con 0 siempre que se
produjo el reporte.

### De dónde sale la evidencia

- **Predicciones que pasa quien llama.** VisionSet no guarda predicciones aparte de las etiquetas, y
  este reporte no ejecuta ningún modelo, así que no se consulta ninguna admisión de runtime: ejecuta
  un modelo del modo en que ya lo haces (preetiquetado en un proyecto desechable, un script, otra
  herramienta) y pasa lo que dijo. Cada predicción nombra su `model` (un ID de checkpoint o nombre
  de conexión, a tu elección), un `id` distinto dentro de ese modelo, un `unit_id`, un
  `label_class`, un `bbox` en píxeles del activo y un `confidence` opcional en [0, 1]. `unit_id` es
  el ID de activo de un miembro del trunk o el ID de una aparición de fotograma de uno; cualquier
  otra cosa se rechaza con `ASSET_NOT_IN_DATASET` (404 por REST). Cada modelo se pondera por
  separado.
- **Las propias etiquetas revisadas**, para duplicados. Esto no necesita predicciones.
- **No se usan embeddings.** Hallar una etiqueta cuyo recorte no se parece al resto de su clase
  requiere embeddings de imagen. VisionSet los guarda (#1769) pero ningún hallazgo los lee todavía,
  así que ninguno se basa en embeddings ni los sustituye.

**Qué está revisado.** Toda etiqueta de un miembro del trunk, excepto aquella cuya tarea tiene su
activo en `unannotated`, `pre_labeled` o `skipped` (la [regla de fotogramas clave](annotations.md#keyframes-a-judged-annotation-at-an-occurrence)):
nadie la juzgó, así que se cuenta en `unreviewed` y nunca se pondera. Un caso típico es la
preetiqueta de un modelo que un lote de corrección abierto escribió en un activo que ya está en el
trunk. Una etiqueta cuya tarea ya no existe (se borró su lote) tampoco está revisada, ni la de un
modelo escrita sin tarea; la de una persona o de una importación escrita sin tarea sí.

### El protocolo

El emparejamiento es el de [la comparación de predicciones](#comparing-predictions-with-confirmed-annotations),
por modelo y por unidad, bajo `box_iou` con `iou_threshold = match_iou` y
`min_confidence = min_confidence`: las predicciones por debajo del mínimo o sin puntuación no son
evidencia, primero se emparejan los pares de la misma clase y lo que queda se empareja entre clases.

| Tipo | Cuándo | Puntuación | `model` |
| --- | --- | --- | --- |
| `class` | una predicción de otra clase se empareja con la etiqueta (IoU de al menos `match_iou`) | confianza × IoU | el modelo |
| `geometry` | se empareja una predicción de la misma clase, pero con IoU menor que `geometry_iou` | confianza × (1 − IoU) | el modelo |
| `duplicate` | dos etiquetas de la misma clase en un activo se solapan con IoU de al menos `duplicate_iou` | IoU | null |

| Umbral | Predeterminado | Rango |
| --- | --- | --- |
| `min_confidence` | 0.5 | 0 a 1 |
| `match_iou` | 0.3 | mayor que 0, a lo sumo 1, y menor que `geometry_iou` |
| `geometry_iou` | 0.7 | mayor que 0, a lo sumo 1 |
| `duplicate_iou` | 0.8 | mayor que 0, a lo sumo 1 |

Todos los umbrales son opcionales; uno omitido toma su valor predeterminado. Un valor fuera de rango,
no finito, o `match_iou` no menor que `geometry_iou` se rechaza con `INVALID_SUSPICION_THRESHOLDS`
(422 por REST) antes de leer nada. Dos predicciones de un modelo con un mismo ID, más de 100,000
predicciones, o un `model` o `label_class` de más de 255 caracteres son un error de validación
(`VALIDATION_ERROR` por REST y MCP, un error de uso en la CLI).

Un duplicado se reporta una vez por par: `annotation_id` es el ID menor del par y `related_id` el
otro. En `class` y `geometry`, `related_id` es el ID de la predicción y `unit_id` la unidad que
nombró, así que un activo mostrado en dos apariciones conserva la aparición de donde salió cada
hallazgo. Solo se miden cajas: una etiqueta revisada de cualquier otra geometría se cuenta en
`unmeasured` y nunca se marca, igual que una caja cuya área no es positiva o es demasiado grande
para sumar.

### Qué contiene un reporte de sospechas

`version` (actualmente 1), `subject_id` (el ID del dataset), `annotations` (etiquetas revisadas
ponderadas), `unreviewed`, `unmeasured`, `models` (ordenados, distintos), `predictions` (cuántas se
pasaron), los `thresholds`, `count` y los exactos por tipo `class_count`, `geometry_count` y
`duplicate_count`, `flagged` (`annotation_id` distintos), `findings`, `truncated` y `limits`. Cada
hallazgo tiene `kind`, `score` (redondeado a 4 decimales), `annotation_id`, `asset_id`, `unit_id`,
`label_class`, `related_id`, `related_class`, `model`, `iou`, `confidence` y `reason`.

Los hallazgos se ordenan por puntuación, de mayor a menor, luego por tipo, ID de anotación, ID
relacionado, modelo e ID de unidad, así que un mismo estado del workspace y mismas entradas dan los
mismos bytes en cualquier orden de entrada. Se listan a lo sumo 20; los conteos son exactos y
`truncated` dice cuándo se cortó la lista. El reporte no lleva hora.

### Cómo evaluarlo

Un ordenamiento vale lo que encuentra antes de que a una persona se le acabe el tiempo. Para medirlo
con tus datos:

1. Parte de un dataset en cuyas etiquetas confíes, o de uno público con licencia, y cópialo.
2. Inyecta errores conocidos en la copia: cambia la clase de algunas etiquetas, desplaza o
   redimensiona algunas cajas y duplica algunas etiquetas con un pequeño desfase. Anota qué
   cambiaste.
3. Ejecuta el modelo que quieras usar como evidencia sobre las imágenes de la copia y pasa sus
   predicciones.
4. Lee el ordenamiento y cuenta cuántos errores inyectados aparecen en los primeros *k* (precisión
   en *k*) y cuántos de todos los inyectados aparecen (recall). Las etiquetas intactas que quedan
   arriba son ruido o errores reales que la fuente ya tenía: míralas.

Ordena cada tipo por separado (filtra `findings` por `kind`). Las tres puntuaciones no comparten
escala: la de un duplicado es un IoU, las otras ponderan la confianza de un modelo. Solo se listan
los primeros 20 hallazgos, así que un ordenamiento más largo no se puede leer en el reporte.

**La confianza no está calibrada.** `confidence` es lo que reportó el modelo, sin cambios. Una
puntuación `class` o `geometry` la multiplica por un solapamiento, así que ordena hallazgos de un
modelo; no es la probabilidad de que una etiqueta esté mal, y las puntuaciones de dos modelos no son
comparables.

Un hallazgo es tan bueno como el modelo que lo respalda; un modelo débil genera sospechas débiles.

### Medido en un fixture sintético

El método elegido es el de arriba: el emparejamiento de la comparación de predicciones, una
puntuación por tipo y los umbrales predeterminados. No se comparó ningún otro método.
`tests/kernel/test_suspect_annotation_evaluation.py` ejecuta el protocolo sobre un fixture sintético
con semilla: sin contenido de imagen, sin modelo real, sin dataset público. Las cifras siguientes
solo describen ese fixture. No dicen nada sobre un detector real.

- **Etiquetas limpias:** 80 activos de 640 × 480, de dos a cuatro cajas cada uno, de las clases
  `car`, `person` y `van`, una por celda de una cuadrícula de 160 píxeles, así que no se solapan.
  Uno de cada cinco activos tiene además un par legítimo de la misma clase que se solapa con IoU de
  0.33 a 0.82.
- **Errores inyectados**, 12 por tipo en etiquetas distintas: una clase cambiada por otra; una caja
  desplazada lateralmente de un 25 a un 50 % de su ancho o agrandada de 1.4 a 1.9 veces respecto a
  su centro; y una copia de la misma clase desplazada hasta un 5 % de cada lado.
- **Detector simulado**, que solo ve los objetos limpios: omite el 5 % de ellos; predice otra clase
  en el 4 % con confianza de 0.5 a 0.75, y en los demás la clase correcta con una confianza de
  distribución triangular entre 0.55 y 0.99 (moda 0.9); mueve cada borde con ruido gaussiano (σ 4 %
  del lado en posición, 5 % en escala logarítmica en tamaño); y añade una caja de fondo de 30
  píxeles al 30 % de los activos con confianza de 0.3 a 0.7.
- **Puntuación:** en cada tipo, la puntuación de una etiqueta es su hallazgo más alto de ese tipo, 0
  si no tiene; un duplicado cuenta para las dos etiquetas de su par. Los errores inyectados de ese
  tipo se ordenan contra las 212 etiquetas que nada tocó; la etiqueta que duplica una copia no cuenta
  como inyectada ni como limpia. K es 12. La precisión media es el área escalonada bajo la curva
  precisión-recall, recuperando juntas las etiquetas con igual puntuación. La tasa de superación es
  la proporción de pares (inyectada, limpia) en los que la inyectada puntúa más, contando los
  empates como medio (ROC AUC).

| Tipo | Inyectadas marcadas | Limpias marcadas | Precisión en 12 | Precisión media | Tasa de superación |
| --- | --- | --- | --- | --- | --- |
| `class` | 10 de 12 | 9 de 212 | 0.8333 | 0.8194 | 0.9123 |
| `geometry` | 11 de 12 | 2 de 212 | 0.9167 | 0.9167 | 0.9579 |
| `duplicate` | 12 de 12 | 3 de 212 | 0.75 | 0.8856 | 0.9941 |

La prueba fija estas cifras y exige que cada tipo alcance al menos 0.7 de precisión en K, 0.75 de
precisión media y 0.9 de tasa de superación. Un detector que predice cajas y clases al azar queda
por debajo de las tres en `class` y `geometry`. Sin la ponderación por confianza, `class` baja a 0.5
de precisión en K. Lo que el fixture no detectó muestra los límites del método:

- Un error de clase es invisible cuando el detector comete la misma equivocación. Junto a un vecino
  legítimo de la misma clase también puede volverse un hallazgo `geometry`: los pares de la misma
  clase se emparejan primero, así que la predicción del vecino se queda con la etiqueta.
- Una caja movida o agrandada más allá de `match_iou` ya no se empareja con su predicción, así que
  no es un hallazgo `geometry`. La comparación ve en cambio una omisión y un falso positivo.
- Dos de las etiquetas limpias marcadas como duplicadas están bajo una caja movida inyectada: el
  par es real, pero un hallazgo de duplicado nombra ambas etiquetas y no puede decir cuál está mal.
  La tercera es la mitad de un par legítimo muy junto con IoU 0.81, por encima de `duplicate_iou`;
  una copia inyectada de su pareja también la solapa.
- Los hallazgos `class` sobre etiquetas limpias vienen de las confusiones del propio detector, con
  confianza de hasta 0.75.

## Anotaciones faltantes

El reporte de anotaciones faltantes sugiere objetos que halló un modelo y que ninguna etiqueta del
trunk de un dataset cubre. Es un diagnóstico de solo lectura junto al reporte de calidad, como las
[anotaciones sospechosas](#suspect-annotations): **cada sugerencia es una sugerencia, no una omisión
confirmada**, y su `reason` lo dice. No se escribe nada: no se añade ninguna etiqueta, no se mueve
ningún estado de progreso o revisión, y una sugerencia nunca se vuelve etiqueta por sí sola. Una
persona mira y etiqueta con el flujo normal de lote de corrección.

```python
evidence = MissingEvidence(predictions=(...), negatives=(...), ignored=(...))
quality.assess_missing_annotations(dataset.id, evidence)
quality.assess_missing_annotations(
    dataset.id, evidence, MissingThresholds(class_confidence={"person": 0.7})
)
```

| Interfaz | Llamada |
| --- | --- |
| SDK | `QualityService.assess_missing_annotations(dataset_id, evidence=None, thresholds=None)` |
| SDK, en un alcance | `QualityService.assess_scoped_missing_annotations(project_id, scope, evidence=None, thresholds=None, *, expected_revision=None, expected_schema_version=None)`: consulta [detección en un alcance](#discovery-within-a-scope) |
| REST | ninguna: un [límite intencional](surfaces.md#intended-limits) |
| CLI | `visionset dataset missing-annotations -p PROJECT [--predictions FILE] [--min-confidence X] [--class-confidence CLASS=X ...] [--json]` |
| MCP | `get_missing_annotations(project, predictions?, negatives?, ignored?, min_confidence?, class_confidence?, ...)` |

Las tres devuelven el mismo reporte para el mismo estado, evidencia y umbrales. La CLI sale con 0
siempre que se produjo el reporte. Su `FILE` es `{"predictions": [...], "negatives": [...],
"ignored": [...]}`; un archivo de predicciones de anotaciones sospechosas se acepta tal cual.

### Cuál es la evidencia

- **Predicciones que pasa quien llama**, con la misma forma que en
  [anotaciones sospechosas](#where-the-evidence-comes-from): `model`, un `id` distinto dentro del
  modelo, `unit_id`, `label_class`, `bbox` y `confidence`. El reporte no ejecuta ningún modelo, así
  que aquí no se consulta ninguna admisión de runtime: el detector que ejecutes, y su admisión,
  siguen siendo tu elección explícita. Cada modelo se pondera por separado.
- **Negativos que declara una persona**: regiones revisadas en las que no hay ningún objeto de
  `label_class` (de ninguna clase cuando es null), o la imagen entera cuando `bbox` es null.
- **Regiones ignoradas**: lugares de donde no debe salir ninguna sugerencia, como una multitud, un
  póster o un reflejo, con la misma forma.

Cada `unit_id` es el ID de activo de un miembro del trunk o una aparición de fotograma de uno;
cualquier otra cosa se rechaza con `ASSET_NOT_IN_DATASET`. Una región se aplica a su activo en todas
sus apariciones. Se aceptan a lo sumo 100,000 predicciones y hasta 10,000 tanto de negativos como de
regiones ignoradas.

**Hasta dónde juzgó una persona cada activo** decide qué puede significar una predicción sobre él:

| Activo | Cuándo | Una predicción sobre él |
| --- | --- | --- |
| `labeled` | al menos una de sus etiquetas fue juzgada (la [regla de anotaciones sospechosas](#where-the-evidence-comes-from)) | puede ser una sugerencia `missing` |
| `reviewed_empty` | no tiene etiquetas y una tarea lo resolvió como `annotated` o `accepted` | solo puede ser una sugerencia `reviewed_negative` |
| `unreviewed` | ninguna de las dos: no tiene etiquetas, o solo tiene etiquetas que nadie juzgó | se cuenta en `tally.on_unreviewed` y nunca se sugiere |

Un activo sin revisar es etiquetado sin terminar, no una omisión, así que se deja al flujo de
anotación.

### Cómo una predicción se vuelve sugerencia

Para cada modelo y cada unidad, en orden, cada predicción cae en exactamente un lugar:

1. Por debajo de la confianza de su clase (`class_confidence`, o si no `min_confidence`), o sin
   puntuación: `below_confidence`.
2. Una caja no medible, menor que `min_area` píxeles cuadrados, o del todo fuera de la imagen cuando
   el activo registra su tamaño: `rejected_geometry`.
3. Supresión de duplicados por clase, de mayor a menor confianza: una caja que se solapa con una
   caja conservada de la misma clase con IoU de `duplicate_iou` o más es `suppressed`. Clases
   distintas nunca se suprimen entre sí.
4. En un activo `unreviewed`: `on_unreviewed`.
5. El emparejamiento de [la comparación de predicciones](#comparing-predictions-with-confirmed-annotations)
   bajo `box_iou` con `iou_threshold = match_iou`, contra **toda etiqueta guardada** en el activo,
   juzgada o no: una etiqueta pendiente ya cubre lo que cubre. Los pares de la misma clase son
   `matched`; una predicción sobrante emparejada con una etiqueta de otra clase es un
   `class_mismatch`, que es [una anotación sospechosa](#suspect-annotations), no una faltante.
6. Lo que queda y está en una región ignorada (al menos `region_cover` de su caja dentro, y la
   clase de la región, si tiene, es la suya): `ignored`.
7. El resto es una sugerencia: `reviewed_negative` en un activo `reviewed_empty` o dentro de un
   negativo declarado, `missing` en caso contrario.

| Umbral | Predeterminado | Rango |
| --- | --- | --- |
| `min_confidence` | 0.5 | 0 a 1 |
| `class_confidence` | ninguno | un nombre de clase de 1 a 255 caracteres y un valor de 0 a 1; a lo sumo 1,000 clases |
| `match_iou` | 0.5 | mayor que 0, a lo sumo 1 |
| `duplicate_iou` | 0.7 | mayor que 0, a lo sumo 1 |
| `region_cover` | 0.5 | mayor que 0, a lo sumo 1 |
| `min_area` | 0 | 0 o más, finito |

Un umbral omitido toma su valor predeterminado. Un valor fuera de rango o no finito se rechaza con
`INVALID_MISSING_THRESHOLDS` antes de leer nada. Los ID de predicción repetidos dentro de un modelo,
o las listas que superan sus límites, son un error de validación. Solo se miden cajas.

### Qué contiene un reporte de anotaciones faltantes

`version` (actualmente 1), `subject_id` (el ID del dataset), `labeled_assets`,
`reviewed_empty_assets` y `unreviewed_assets`, `models` (ordenados, distintos), `predictions`,
`negatives` e `ignored_regions` (cuántos se pasaron), los `thresholds`, el `tally`
(`below_confidence`, `rejected_geometry`, `suppressed`, `on_unreviewed`, `matched`,
`class_mismatch`, `ignored`), `count` con los exactos `missing_count` y `negative_count`,
`suggestions`, `truncated` y `limits`. El tally y `count` suman `predictions`.

Cada sugerencia tiene `kind`, `score` (la confianza, redondeada a 4 decimales), `model`,
`prediction_id`, `asset_id`, `unit_id` (el activo o aparición de fotograma que nombró la predicción,
así que un activo mostrado en dos apariciones conserva la aparición de donde salió cada sugerencia;
cada aparición es su propia unidad, así que un objeto predicho en dos apariciones son dos
sugerencias), `label_class`, `bbox`, `confidence`, `overlap` (el IoU más alto de su caja con
cualquier etiqueta guardada del activo, 0 si no hay ninguna) y `reason`. Toda sugerencia `missing`
va antes que toda `reviewed_negative`, luego por puntuación, de mayor a menor, y luego por ID de
unidad, ID de predicción y modelo, así que un mismo estado y mismas entradas dan los mismos bytes en
cualquier orden de entrada. Se listan a lo sumo 20; los conteos son exactos y `truncated` dice
cuándo se cortó la lista. El reporte no lleva hora.

### Detección en un alcance

`assess_scoped_missing_annotations` aplica la misma regla a una parte de un proyecto en vez de a todo
el trunk, así que una persona puede preguntar bajo demanda por la imagen o el lote que tiene delante.
Es de solo lectura y sin estado, como el reporte del dataset: no se escribe nada, no se añade estado
a un lote, tarea o activo, y no se guarda nada sobre una ejecución. Está solo en el SDK; el editor,
las ejecuciones acotadas sobre selecciones y lotes, y las demás interfaces se siguen en
[#1900](https://github.com/Robomous/VisionSet/issues/1900),
[#1901](https://github.com/Robomous/VisionSet/issues/1901) y
[#1902](https://github.com/Robomous/VisionSet/issues/1902).

```python
scope = DiscoveryScope.selection(batch.id, asset_ids=[asset.id])
report = quality.assess_scoped_missing_annotations(project.id, scope, evidence)
again = quality.assess_scoped_missing_annotations(
    project.id, scope, evidence, expected_revision=report.scope_revision
)
```

| Alcance | Nombra | Unidades | Modo | Esquema contra el que se comprueba una clase |
| --- | --- | --- | --- | --- |
| `DiscoveryScope.asset(asset_id, occurrence_ids=())` | un activo del proyecto | el activo en todas sus apariciones, o solo las apariciones nombradas | `diagnostic` | el esquema activo del proyecto |
| `DiscoveryScope.batch(batch_id)` | un lote del proyecto | todos los miembros | según el estado del lote, abajo | la versión fijada del lote |
| `DiscoveryScope.selection(batch_id, asset_ids=(), occurrence_ids=())` | activos y apariciones de fotograma dentro de un lote | los activos en todas sus apariciones y las apariciones nombradas | según el estado del lote, abajo | la versión fijada del lote |
| `DiscoveryScope.release(release_id)` | una release del dataset del proyecto | todos los miembros, con sus etiquetas congeladas | `diagnostic` | la versión de esquema y las clases de la release |

| Estado del lote | Modo | Qué significa |
| --- | --- | --- |
| `draft` | rechazado: `DISCOVERY_SCOPE_NOT_READY` | no se fija ningún esquema antes de la aprobación |
| `approved`, `in_annotation` | `editable` | el lote está abierto: una persona etiqueta lo hallado en el propio lote, con las escrituras de anotación normales |
| `completed` | `diagnostic` | el trabajo cerrado solo avanza: lo hallado se corrige con un [lote de corrección](batches.md#corrections-open-on-the-labels-that-are-already-there) |

La detección en sí nunca escribe en ningún modo, y el modo no concede nada: cada escritura sigue
pasando por los controles de lote, tarea y progreso de activo. Un activo suelto es `diagnostic`
porque no nombra ningún lote donde actuar; para buscar omisiones en un lote abierto, usa una
selección. Una release se juzga con las etiquetas que congeló, no con las de hoy: un miembro con
etiquetas es `labeled`, uno vacío `reviewed_empty`, y un miembro que la publicación admitió como no
revisado es `unreviewed`. La release y su manifiesto solo se leen.

La evidencia es la misma que la del reporte del dataset. Una predicción, negativo o región ignorada
que nombre una unidad fuera del alcance no se pondera: se cuenta en `outside_scope`, así que un
mismo archivo de predicciones puede pasarse a varias ejecuciones con alcance.

**Rechazos.** Un alcance fuera del proyecto se lee como inexistente, nunca como prohibido: no hay
autorización por persona, así que el lote, activo o release de otro proyecto o workspace es
`BATCH_NOT_FOUND`, `ASSET_NOT_FOUND` o `RELEASE_NOT_FOUND`, y un proyecto desconocido es
`PROJECT_NOT_FOUND`.

| Código | Cuándo |
| --- | --- |
| `ASSET_NOT_IN_BATCH` | una selección nombra un activo que su lote no contiene |
| `FRAME_OCCURRENCE_NOT_FOUND` | una aparición nombrada no existe, no es del activo del alcance, o no está en el lote de la selección. Se leen igual, y el mensaje no repite ningún ID, así que quien llama no puede distinguir una aparición desconocida de una de otro proyecto |
| `DISCOVERY_SCOPE_NOT_READY` | un lote en borrador, o un alcance de activo en un proyecto sin esquema |
| `EMPTY_DISCOVERY_SCOPE` | una selección que no nombra nada. La evidencia que no nombra nada no se rechaza: da un reporte vacío |
| `LABEL_CLASS_NOT_IN_SCHEMA` | una predicción dentro del alcance nombra una clase que el esquema del alcance no declara, como una clase publicada después de completarse un lote |
| `DISCOVERY_SCOPE_STALE` | `expected_schema_version` no es la versión fijada del alcance, o `expected_revision` no es su `scope_revision` actual |

**El reporte** es un `ScopedMissingReport`: el `scope` tal como se dio (ID ordenados y distintos),
`mode`, `project_id`, el `schema_version` contra el que se comprobó, `scope_revision`,
`evidence_revision`, `outside_scope` y `report`, el
[reporte de anotaciones faltantes](#what-a-missing-annotation-report-carries) de los activos del
alcance, cuyo `subject_id` es el ID del activo, lote o release.

- `scope_revision` es un digest SHA-256 de lo que se leyó: el alcance, el modo, el estado del lote,
  la versión del esquema, el hash del manifiesto de una release, las unidades y las apariciones
  nombradas con el activo al que pertenece cada una, y de cada activo su tamaño de fotograma, hasta
  dónde lo juzgó una persona y el ID,
  [revisión](annotations.md#keyframes-a-judged-annotation-at-an-occurrence), procedencia y
  confianza de cada etiqueta. No lleva hora.
- `evidence_revision` es un digest SHA-256 de la evidencia suministrada, en cualquier orden, y de
  los umbrales.

**Ejecuciones repetidas.** Revisiones iguales dan un reporte igual, byte por byte, en cualquier
orden de entrada. Una sugerencia que una persona aceptó se vuelve etiqueta, que coincide con la
predicción en la siguiente ejecución, así que desaparece y `scope_revision` cambió. Una sugerencia
que una persona rechazó vuelve salvo que el rechazo se pase como negativo, lo que la convierte en
una sugerencia `reviewed_negative`; cambia la `evidence_revision` y no la `scope_revision`.
Cualquier cambio en una etiqueta, una revisión, el estado del lote o la versión fijada cambia
`scope_revision`, y a quien pasa como `expected_revision` la revisión que leyó se le rechaza con
`DISCOVERY_SCOPE_STALE` en vez de dejar que actúe sobre una respuesta desactualizada. Nada recuerda
lo que mostró una ejecución anterior.

### Medido sobre omisiones reservadas

El método elegido es el de arriba con sus umbrales predeterminados. No se comparó ningún otro.
`tests/kernel/test_missing_annotation_evaluation.py` lo ejecuta sobre un fixture sintético con
semilla: sin contenido de imagen, sin modelo real, sin dataset público. Las cifras describen solo
ese fixture y no dicen nada sobre un detector real.

- **Etiquetas:** 80 activos juzgados de 640 × 480, de dos a cuatro cajas cada uno de las clases
  `car`, `person` y `van`, una por celda de una cuadrícula de 160 píxeles. Uno de cada cuatro
  activos contiene además una multitud de tres cajas de la misma clase lado a lado, con vecinas que
  se solapan con IoU de 0.29 a 0.54. Otros diez activos están confirmados como vacíos.
- **Omisiones reservadas:** 24 etiquetas quitadas, 8 de ellas de multitudes y 16 de otras partes,
  nunca la última etiqueta de un activo. Son los positivos.
- **Detector simulado**, que ve todos los objetos, reservados o no: omite el 5 %; predice otra clase
  en el 4 % con confianza de 0.5 a 0.75, y en los demás la clase correcta con una confianza de
  distribución triangular entre 0.55 y 0.99 (moda 0.9); mueve cada borde con ruido gaussiano (σ 4 %
  del lado en posición, 5 % en escala logarítmica en tamaño); predice una segunda caja para el 10 %
  de los objetos con 0.8 veces la confianza; añade una caja de fondo de 30 píxeles al 30 % de los
  activos con confianza de 0.3 a 0.7; y se dispara sobre un póster en una celda vacía de uno de cada
  diez activos, que se pasa como región ignorada.
- **Puntuación:** una sugerencia `missing` halla un objeto reservado de su clase en su activo con
  IoU de 0.5 o más, cada objeto a lo sumo una vez, de forma voraz por IoU. La precisión es la
  proporción de sugerencias que hallan uno; el recall, la de objetos reservados hallados. Las
  sugerencias se ordenan por puntuación; la precisión en K (K = 24) y la precisión media (el área
  escalonada bajo la curva precisión-recall, recuperando juntos los empates) leen ese ordenamiento.

| Ajustes | Sugeridas | Halladas | Halladas en multitudes | Precisión | Recall | Precisión en 24 | Precisión media |
| --- | --- | --- | --- | --- | --- | --- | --- |
| predeterminados | 45 | 24 de 24 | 8 de 8 | 0.5333 | 1.0 | 0.8333 | 0.9017 |
| `duplicate_iou` 1.0 (sin supresión) | 68 | 24 de 24 | 8 de 8 | 0.3529 | 1.0 | 0.6667 | 0.6442 |
| `min_confidence` 0.7 | 20 | 20 de 24 | 7 de 8 | 1.0 | 0.8333 | 0.8333 | 0.8333 |

La prueba fija estas cifras y exige que los valores predeterminados alcancen 0.5 de precisión, 0.8
de recall y 0.75 de precisión media; un detector que predice cajas y clases al azar no halla nada.
Con los predeterminados, la supresión elimina 23 cajas duplicadas de la misma clase sin perder un
objeto reservado. Nada en un fotograma confirmado como vacío y nada en una región ignorada se volvió
una sugerencia `missing`. Lo que el fixture muestra sobre los límites del método:

- Con los predeterminados, 18 de las 21 sugerencias que no hallan nada son cajas de fondo con
  puntuación de 0.5 a 0.7. La confianza del detector es la única defensa contra ellas, y un
  `class_confidence` por clase es el ajuste para eso; con 0.7 desaparecen todas, junto con 4 objetos
  reservados.
- Las otras 3 son la segunda caja de un objeto etiquetado que se solapa con la primera por debajo de
  `duplicate_iou`: la etiqueta coincide con una caja y la otra sobra.
- Un objeto reservado que el detector omite, o que nombra con otra clase junto a una etiqueta con
  la que entonces se empareja, no puede sugerirse. La confianza no está calibrada, así que las
  puntuaciones de dos modelos no son comparables.
- Dos objetos reales de una clase que se solapan con `duplicate_iou` o más se funden en una sola
  predicción antes del emparejamiento, así que el segundo nunca se sugiere.

### Fixtures de detección verificados

Puntuar sugerencias contra objetos reservados requiere referencias que nadie dude y un conjunto
reservado al que el método nunca se adaptó. `visionset.kernel.domain.discovery_fixtures` declara
ambos como un manifiesto de valores, sin archivos multimedia ni modelo. Es un módulo del SDK y un
script; ninguna interfaz REST, CLI o MCP lo lee.

- **Procedencia:** un fixture es sintético, con la semilla que lo reconstruye, o público, con su
  URL de origen, y siempre lleva una licencia. `scripts/build_discovery_fixture.py` escribe el
  sintético: multitudes densas, escenas dispersas, objetos pequeños y pares ocluidos, cajas y
  polígonos, con regiones ignoradas y negativas. El hash de contenido de una imagen es el SHA-256
  de la descripción de su escena, y la misma semilla da el mismo manifiesto byte por byte. El modelo
  admite máscaras; el generador no las emite.
- **Particiones y denominadores:** cada imagen es `adaptive`, que puede alimentar bancos de ejemplos
  y calibración, o `held_out`, que solo se puntúa. El manifiesto declara por partición las imágenes,
  las referencias y cuántas están verificadas, ambiguas o sin verificar, y se rechaza un manifiesto
  cuyos conteos declarados difieren de sus referencias. El recall se mide solo sobre referencias
  verificadas.
- **Completitud y verificación:** una imagen reservada debe marcarse como completa (cada objeto de
  ella es una referencia) y no puede contener referencias sin verificar. Una referencia verificada
  nombra quién la comprobó; una `ambiguous` nunca es acierto ni fallo.
- **Aislamiento:** `DiscoveryFixture.assert_isolated()` lanza `BenchmarkLeakage` cuando una imagen
  reservada y una adaptativa comparten un grupo, una fuente o los bytes de una imagen, la misma
  comprobación que el [benchmark de secuencias](performance.md#benchmarking-sequence-auto-labeling)
  aplica a su partición.
- **Emparejamiento:** la regla se declara una vez por fixture y se pasa a
  `judge(rule, image, class, box, geometry)`: por clase o no, un umbral de solapamiento y una
  cobertura de región para regiones ignoradas y negativas. Una referencia de máscara o polígono se
  mide con su propia métrica contra una predicción de la misma geometría, y si no, por IoU de caja
  contra su extensión. Una predicción es `ambiguous`, fuera de todo denominador, cuando su mejor
  referencia es ambigua, cuando la segunda mejor referencia la solapa a no más de `threshold_band`
  del umbral y a no más de `tie_margin` de la mejor, o cuando su solapamiento está a no más de
  `threshold_band` por debajo del umbral. En otro caso es `match`, `ignored`, `negative` o
  `unmatched`. Una predicción que solapa una referencia ambigua por debajo de esa banda se juzga
  como cualquier otra, así que puede ser `unmatched`.

## Colas de revisión

Una cola de revisión ordena candidatos a revisión para que una persona los mire: qué etiqueta
sospechosa, objeto faltante sugerido u otra tarea abrir primero. Ordena solo lo que suministra quien
llama, con pesos que este puede cambiar, y es de solo lectura como los reportes de arriba: **cada
elemento es un candidato a revisar, no un error confirmado**. No se etiqueta nada, no se mueve
ningún activo, lote, tarea o anotación, y no se ejecuta ningún modelo, así que la admisión de
runtime sigue siendo un paso explícito, como lo es dondequiera que se hagan predicciones. No
reentrena nada ni afirma nada sobre un modelo entrenado con lo revisado.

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

| Interfaz | Llamada |
| --- | --- |
| SDK | `QualityService.rank_review_queue(dataset_id, evidence=None, parameters=None, *, embedding_model=None)` |
| REST | `POST /datasets/{id}/review-queue?size=&seed=&...` con cuerpo `{"candidates": [...], "suspect_report": REPORT, "missing_report": REPORT, "reviewed": [...], "reopen": [...], "reopen_all": false}` |
| CLI | `visionset dataset review-queue -p PROJECT [--evidence FILE] [--size N] [--seed N] [--reopen KEY ...] [--reopen-all] [--vectors] [--json]` |
| MCP | `get_review_queue(project, candidates?, suspect_report?, missing_report?, reviewed?, reopen?, reopen_all?, size?, seed?, ...)` |

Cada interfaz devuelve la misma cola para el mismo estado, evidencia y parámetros. La CLI sale con 0
siempre que se produjo la cola; su `FILE` es `{"candidates": [...], "suspect": REPORT,
"missing": REPORT, "reviewed": [...], "reopen": [...]}`, donde cada `REPORT` es la salida `--json`
de `dataset suspect-annotations` o `dataset missing-annotations`. `--vectors`, y `use_vectors` en
MCP y REST, miden la diversidad con los vectores guardados del modelo de embeddings curado. Por
REST, un reporte mal formado, una clave repetida o una clave de `reopen` que no estaba revisada es
un 422 `VALIDATION_ERROR`.

### Qué es un candidato

Un candidato tiene una `key` distinta dentro de la evidencia (1 a 1,024 caracteres), un `kind`
(cualquier etiqueta de 1 a 64 caracteres), un `unit_id` (el ID de activo de un miembro del trunk o
una aparición de fotograma de uno; cualquier otra cosa se rechaza con `ASSET_NOT_IN_DATASET`), un
`label_class` y opcionalmente el `annotation_id` del que trata, un `model`, un `reason` y su
evidencia:

- `probabilities`: una **distribución completa de clases**, al menos dos clases cuyas
  probabilidades suman 1 con un margen de 0.001;
- `disagreement`: cuánto discrepa la evidencia de lo guardado, en [0, 1];
- `confidence`: la confianza que reporta un modelo en su propia etiqueta, en [0, 1].

`review_evidence` construye la evidencia a partir de los candidatos que tienes y de lo que listan un
reporte de [sospechas](#suspect-annotations) y uno de
[anotaciones faltantes](#missing-annotations). Un hallazgo se vuelve un candidato `suspect_class`,
`suspect_geometry` o `suspect_duplicate` con clave `suspect/KIND/MODEL/ANNOTATION/RELATED` (`-` sin
modelo) y una sugerencia un candidato `missing` con clave `missing/MODEL/PREDICTION`; cada uno lleva
la puntuación de su reporte como `disagreement`, su razón y su ID de unidad, así que una aparición
conserva su propia identidad. Una sugerencia `reviewed_negative` contradice lo que declaró una
persona, así que se vuelve un candidato `missing_reviewed_negative` ya revisado. Cada reporte lista
a lo sumo 20 entradas: `sources` registra cada reporte usado con su `count` exacto, cuántas `listed`
y si quedó `truncated`. Para una cola más larga, construye los candidatos con tu propia evidencia.
Se aceptan a lo sumo 10,000 candidatos y 10,000 claves revisadas.

### Candidatos revisados y reapertura

`reviewed` nombra las claves que una persona ya revisó; quedan fuera de la cola y se cuentan en
`reviewed_excluded`. `reopen` nombra claves revisadas que volver a encolar, y `reopen_all` las reabre
todas; un elemento reabierto lo dice en `reopened` y en su razón. Una clave de `reopen` que no estaba
revisada es un error de validación. Un candidato cuyo `annotation_id` ya no está guardado en su
activo se atendió después de reunir su evidencia, o nunca fue una de sus etiquetas: se cuenta en
`gone` y nunca se encola, así que un ID mal escrito descarta su candidato en vez de rechazar la
llamada.

### Cómo se ordena la cola

La cola se construye de forma voraz, a lo sumo `size` elementos. En cada paso, cada candidato
abierto recibe tres componentes, cada uno normalizado por sí solo a [0, 1]:

| Componente | Valor bruto | Normalizado |
| --- | --- | --- |
| `uncertainty` | la entropía normalizada de `probabilities` (`uncertainty=entropy`, el predeterminado) o uno menos el margen entre sus dos primeras (`margin`); sin distribución completa, el sustituto `disagreement`, si no uno menos `confidence`, si no 0 | min-max sobre los candidatos elegibles; 0 para todos cuando son iguales |
| `diversity` | la distancia al elemento ya encolado más cercano: k-center voraz | dividida entre la mayor de esas distancias entre los candidatos abiertos; 1 para todos en el primer paso |
| `coverage` | cuántos de los dos, su clase y su grupo (la secuencia en que está, o su activo cuando no está en ninguna), no contiene todavía la cola | dividido entre lo máximo que añade cualquier candidato abierto |

Se toma el candidato con la mayor media ponderada de los tres. Un empate, tras redondear la
puntuación a 9 decimales, va al candidato anterior en una permutación de las claves derivada de
`seed`, y el elemento dice `tied`. `max_per_class` y `max_per_sequence` limitan cuántos elementos
puede tomar una clase o una secuencia; un candidato que superaría un límite no está abierto, y
cuando los límites detienen la cola antes de `size` los demás se cuentan en `held_by_quota`.

La distancia entre dos candidatos es la mitad de la distancia coseno de los vectores de imagen
completa guardados de sus activos con `embedding_model` (`vector`), o la proporción de activo, clase
y grupo en que difieren (`categorical`). Las dos no tienen escalas comparables, así que una cola usa
una de ellas: vectores solo cuando el activo de cada candidato elegible tiene uno utilizable,
categórica en otro caso. Los vectores se leen solo de los activos de los candidatos, y solo cuando
hay a lo sumo 500; `vector_reason` dice por qué no se usó ninguno. La secuencia de una aparición de
fotograma es su fuente; la de una unidad de activo es la fuente de su primera aparición.

| Parámetro | Predeterminado | Rango |
| --- | --- | --- |
| `size` | 50 | 1 a 500 |
| `weights` (`uncertainty`, `diversity`, `coverage`) | 1, 1, 1 | cada uno de 0 a 1,000, al menos uno mayor que 0 |
| `seed` | 0 | 0 a 2,147,483,647 |
| `uncertainty` | `entropy` | `entropy` o `margin` |
| `max_per_class`, `max_per_sequence` | ninguno | 1 a 10,000 |

Un valor fuera de rango o no finito, o todos los pesos en 0, se rechaza con
`INVALID_REVIEW_QUEUE_PARAMETERS` antes de leer nada. Ningún valor predeterminado está calibrado. La
incertidumbre bruta se redondea a 9 decimales antes de normalizarla, así que valores iguales salvo
ruido de coma flotante se normalizan igual. Cada paso pondera todos los candidatos abiertos, así que
el costo crece con `size` multiplicado por el número de candidatos: segundos, no milisegundos, con
10,000 candidatos y un `size` de 500.

### Qué contiene una cola de revisión

`version` (actualmente 1), `subject_id` (el ID del dataset), los `parameters`, una `note` de solo
lectura, `workspace_revision` (un digest de lo que se leyó: el activo, la revisión de etiqueta y la
secuencia de cada candidato, y los vectores usados), `evidence_revision` (un digest de la evidencia
suministrada, en cualquier orden), `sources`, `embedding_model`, `vectors` (activos de candidatos
elegibles con un vector) y `vector_reason`, luego los conteos `candidates`, `gone`,
`reviewed_excluded`, `eligible`, `reopened`, `queued`, `remaining`, `held_by_quota` y `ties`,
`uncertainty_sources` (cuántos candidatos elegibles usaron cada fuente) e `items`. Revisiones y
parámetros iguales dan una cola igual; la cola no lleva hora.

Cada elemento tiene su `rank`, `key`, `kind`, `unit_id`, `asset_id`, `annotation_id` con su
`annotation_revision` actual, `sequence_id`, `label_class`, `model`, `score` (la media ponderada,
redondeada a 4 decimales), los tres `components`, la `uncertainty` bruta y su `uncertainty_source`
(`entropy`, `margin`, `disagreement`, `confidence` o `none`), la `distance` al elemento anterior más
cercano con su `distance_basis`, `adds_class` y `adds_group`, `tied`, `reopened`, un `reason` y el
texto de `evidence` del propio candidato.

### Medido sobre un conjunto de revisión sintético

El método elegido es el de arriba. `tests/kernel/test_review_queue_evaluation.py` compara cuatro
ordenamientos de un mismo conjunto de candidatos sintético con semilla: sin contenido de imagen, sin
modelo real, sin anotador y sin dataset público. Las cifras describen solo ese conjunto.

- **Conjunto:** 12 secuencias de 10 fotogramas, cada fotograma con un vector unitario de 16
  dimensiones cercano al centro de su secuencia, dos candidatos por fotograma (240), de las clases
  `car`, `person`, `van` y `bike` en proporciones 0.5, 0.25, 0.15 y 0.1. Los errores se sortean a
  una tasa de 0.06 por defecto, 0.45 en seis pares difíciles de secuencia y clase elegidos con la
  semilla, y 0.7 en una **secuencia casi duplicada** cuyos 20 candidatos son todos `car`, cuyos
  fotogramas casi coinciden y cuya evidencia es una distribución casi plana; 30 candidatos son
  errores, 9 de ellos en esa secuencia. Un clúster de errores es una secuencia y clase que contiene
  un error; hay 14.
- **Evidencia simulada:** el 40 % de los demás candidatos tiene una distribución de cuatro clases
  cuya mayor probabilidad es de 0.3 a 0.75 en un error y de 0.45 a 0.95 en otro caso, el 40 % un
  `disagreement` de 0.35 a 0.95 o de 0.05 a 0.8, y el 20 % un `confidence` de 0.3 a 0.8 o de 0.45 a
  0.99, así que la evidencia se solapa.
- **Ordenamientos:** un orden aleatorio (la media de 20 semillas), la cola con pesos 1, 0, 0 (solo
  incertidumbre), 0, 1, 0 (solo diversidad) y los predeterminados 1, 1, 1, todos con vectores y
  semilla 0.
- **Puntuación en K = 20 y 40:** la precisión en K es la proporción de los primeros K que son
  errores; la cobertura, la de clústeres de errores con un error entre ellos; y el **esfuerzo
  simulado por error hallado** valora los primeros K en orden con un modelo de costo inventado,
  nunca datos medidos de anotadores: 1 por revisar un elemento, 0.5 más cuando es de otra secuencia
  que el anterior, y 1, 2 o 3 más por corregir una clase, una geometría o un objeto faltante. "Casi
  duplicados" cuenta los elementos de la secuencia casi duplicada.

| Ordenamiento | Precisión en 20 | Cobertura en 20 | Esfuerzo simulado por error en 20 | Casi duplicados en 20 | Precisión en 40 | Cobertura en 40 | Esfuerzo simulado por error en 40 | Casi duplicados en 40 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| aleatorio (media de 20 semillas) | 0.1375 | 0.1714 | 12.4545 | 1.95 | 0.135 | 0.3143 | 12.662 | 3.85 |
| solo incertidumbre (pesos 1, 0, 0) | 0.6 | 0.4286 | 3.875 | 12 | 0.45 | 0.5714 | 4.9722 | 18 |
| solo diversidad (pesos 0, 1, 0) | 0.05 | 0.0714 | 31.5 | 1 | 0.075 | 0.2143 | 21.8333 | 1 |
| combinado (predeterminados 1, 1, 1) | 0.4 | 0.5 | 5.8125 | 1 | 0.3 | 0.6429 | 7.0417 | 1 |

La prueba fija estas cifras y la tabla, exige que la cola combinada cubra más clústeres de errores
que la incertidumbre sola y supere al orden aleatorio en precisión y en cobertura, y comprueba que
un conjunto cuyos errores se barajan respecto a la evidencia pierde esa precisión. Qué muestra el
conjunto y qué no:

- La incertidumbre sola gasta 12 de sus primeros 20 elementos en una secuencia casi duplicada y
  halla 6 de los 9 errores de esa secuencia, que son una misma equivocación repetida. La cola
  combinada toma un elemento allí y se reparte entre más secuencias y clases: mayor cobertura, menor
  precisión y mayor esfuerzo simulado por error hallado. Qué intercambio conviene a una revisión
  depende de si vale la pena hallar los errores repetidos uno por uno; los pesos son el ajuste para
  eso.
- La diversidad sola ignora la evidencia y rinde peor que el azar en este conjunto: k-center
  favorece fotogramas lejanos del resto, y aquí los errores no lo son.
- Los sustitutos de incertidumbre se mezclan en una misma escala, así que un conjunto cuyos
  candidatos traen distintos tipos de evidencia los ordena entre sí como si fueran comparables; no
  están calibrados.
- El modelo de costo se inventó para poder calcular la columna de esfuerzo. No es una medición de
  ningún anotador, y no se trazó ninguna curva de aprendizaje, así que nada aquí dice que revisar en
  este orden entrene un modelo mejor.

## Evidencia de embeddings

El reporte de evidencia de embeddings dice qué miembros del trunk tienen embeddings guardados y qué
vectores guardados están desactualizados. Es un reporte aparte, de solo lectura, junto al de calidad
y no parte de él, y no añade un problema de calidad ni cambia `DatasetStats`. **Un vector
desactualizado es evidencia, no un defecto**: nada se recalcula, borra ni mueve, y un vector
desactualizado sigue guardado, como siempre lo deja la generación de embeddings.

```python
quality.assess_embeddings(dataset.id, model)  # the default region rule
quality.assess_embeddings(dataset.id, model, RegionExtraction(mask_outside=True))
```

| Interfaz | Llamada |
| --- | --- |
| SDK | `QualityService.assess_embeddings(dataset_id, model, extraction=DEFAULT_REGION_EXTRACTION)` |
| REST | `GET /datasets/{id}/embeddings?context_margin=&min_side=&square=&mask_outside=` |
| CLI | `visionset dataset embeddings -p PROJECT [--context-margin F --min-side N --no-square --mask-outside] [--json]` |
| MCP | `get_embedding_evidence(project, context_margin?, min_side?, square?, mask_outside?)` |

El SDK juzga contra el `EmbeddingModel` que recibe; REST, la CLI y MCP juzgan contra el modelo
SigLIP 2 curado, cuya identidad se conoce sin cargar sus pesos. La regla de región admite los mismos
cuatro parámetros, con los mismos valores predeterminados, que el listado de embeddings de un activo.
Un dataset desconocido es `DATASET_NOT_FOUND`.

Un vector está **vigente** cuando su clave es una que su activo o una de sus anotaciones obtendría
ahora con el modelo y la regla nombrados, el mismo juicio que al listar los embeddings de un activo,
y **desactualizado** en otro caso. Solo se juzga ese modelo: un vector de cualquier otro modelo está
desactualizado.

### Qué contiene la evidencia

`version` (actualmente 1), `subject_id` (el ID del dataset), `model` y `extraction` (contra qué se
juzgó), y luego:

| Campo | Cuenta |
| --- | --- |
| `assets` | miembros del trunk |
| `assets_current` | miembros con al menos un vector vigente |
| `assets_stale_only` | miembros con vectores, ninguno vigente |
| `assets_without` | miembros sin vector; los tres se reparten `assets` |
| `regions_eligible` | regiones 2D cuyo embedding se calcularía hoy: en una imagen que una persona tiene confirmada, con píxeles que recortar |
| `regions_current` | regiones elegibles cuya clave vigente está guardada |
| `vectors_stored`, `vectors_stale` | vectores guardados y cuántos de ellos están desactualizados |
| `provenance` | vectores guardados por `model_id`, `revision` y `preprocessing_hash`, ordenados por ellos |
| `stale`, `stale_total`, `truncated` | a lo sumo 20 vectores desactualizados ordenados por ID de activo y luego clave, el conteo exacto y si la lista se cortó |

Cada fila desactualizada tiene `key`, `asset_id`, `annotation_id` y `occurrence_id` (null en un
vector de activo completo), `kind` y un `reason`, probados en este orden:

| Razón | Significado |
| --- | --- |
| `model_changed` | el ID de modelo, la revisión o el hash de preprocesamiento del vector no es el del modelo juzgado |
| `content_changed` | un vector de activo completo de ese modelo cuya clave difiere. Defensivo: el hash de contenido de un activo nunca cambia una vez guardado, así que ninguna escritura actual lo produce |
| `annotation_gone` | su anotación se borró o ya no tiene una región 2D |
| `occurrence_changed` | su anotación ahora se observa en otra aparición, o en ninguna |
| `region_changed` | su geometría se movió, o la regla de región difiere de aquella con la que se calculó |

La razón se deriva solo del descriptor guardado, sin leer ningún blob ni ejecutar ningún modelo. La
regla de región con la que se calculó un vector no se guarda, así que una geometría movida y otra
regla son una sola razón, `region_changed`. Añadir una razón o un campo no cambia `version`;
eliminar, renombrar o cambiar el significado de uno sí.

### Costo

El reporte lee descriptores y anotaciones, nunca los bytes de un vector. Carga de entrada el
registro de activo de cada miembro, como los demás reportes de dataset, así que su memoria crece con
el número de miembros. Luego recorre los miembros en orden de ID, leyendo descriptores de 500
miembros a la vez y anotaciones de un miembro a la vez, y conserva a lo sumo 40 filas
desactualizadas entre miembros, así que la memoria no crece con el número de anotaciones ni de
vectores desactualizados. El trabajo sí: una lectura de anotaciones por miembro, una de observación
por anotación 2D y un cálculo de recorte por región de una imagen confirmada, así que tarda en
proporción a las etiquetas del trunk. Ni la memoria ni el trabajo tienen todavía un límite; la
analítica que reutilice esta lectura en datasets grandes necesita primero una consulta acotada
(#1847). El navegador no lo muestra.

## Valores atípicos de embeddings

El reporte de valores atípicos de embeddings puntúa los vectores guardados del trunk de un dataset
frente a sus vecinos y lista los que no se parecen a ellos. Es un reporte aparte, de solo lectura,
junto al de calidad y no parte de él: **un valor atípico es una señal, no un defecto confirmado**.
Una escena rara pero válida (el único fotograma con nieve, la única conducción nocturna) es justo lo
que encuentra, así que nada rechaza, descarta, elimina ni reetiqueta nada por uno, y toda fila tiene
severidad `info`.

```python
quality.assess_embedding_outliers(dataset.id, model)  # the defaults below
quality.assess_embedding_outliers(dataset.id, model, OutlierParameters(k=10))
quality.assess_embedding_outliers(dataset.id, model, kind=EmbeddingSubjectKind.REGION)
```

| Interfaz | Llamada |
| --- | --- |
| SDK | `QualityService.assess_embedding_outliers(dataset_id, model, parameters=None, *, kind=ASSET, extraction=DEFAULT_REGION_EXTRACTION)` |
| REST | `GET /datasets/{id}/outliers?kind=&method=&k=&max_lof=&max_knn_distance=&context_margin=&min_side=&square=&mask_outside=` |
| CLI | `visionset dataset outliers -p PROJECT [--kind asset\|region] [--method lof\|knn] [--k N] [--max-lof X] [--max-knn-distance X] [--json]` |
| MCP | `get_embedding_outliers(project, kind?, method?, k?, max_lof?, max_knn_distance?, ...)` |

Las cuatro devuelven el mismo reporte para el mismo estado y parámetros; la CLI sale con 0 siempre
que se produjo el reporte. Como con la [evidencia de embeddings](#embedding-evidence), el SDK juzga
contra el `EmbeddingModel` que recibe, cuya revisión debe estar fijada, y REST, la CLI y MCP contra
el modelo SigLIP 2 curado. No ejecuta ningún modelo: los vectores deben estar ya guardados, tras
generar antes los embeddings del dataset.

### Qué vectores se juzgan

Un vector se juzga solo cuando está **vigente**: su clave es la que su activo, o su región,
obtendría ahora con el modelo y la regla de región nombrados, el juicio que hace la evidencia de
embeddings. `kind=asset` (el predeterminado) juzga los vectores de imagen completa entre sí;
`kind=region` juzga los vectores de región entre sí, con los cuatro parámetros de la regla de
región. Los dos nunca se mezclan. Un vector desactualizado de ese tipo se cuenta en `stale` y nunca
se juzga, y un vector vigente que no puede compararse (todo ceros, o de una dimensión menos
frecuente) se cuenta en `unusable`.

### Cómo se puntúa un vector

Las distancias son distancias coseno, uno menos el coseno del ángulo entre dos vectores, así que 0
es la misma dirección y 2, direcciones opuestas; la longitud no importa. Se compara cada par, en
Python puro, y los `k` vecinos más cercanos de cada vector se toman por distancia y luego por ID de
sujeto, así que un empate se resuelve igual en todas partes. Se calculan dos puntuaciones por
vector:

- **`knn_distance`**: la distancia media a sus `k` vecinos más cercanos. Mide cuán lejos está un
  vector del resto, en términos absolutos.
- **`lof`**, el Local Outlier Factor: la densidad local media de sus vecinos dividida entre la suya,
  donde una densidad local es el inverso de la distancia de alcanzabilidad media a los `k` vecinos
  más cercanos. Cerca de 1 significa tan denso como su vecindario; muy por encima de 1, más disperso
  que sus vecinos. Un mínimo de 1e-10 mantiene finita, pero no pequeña, la densidad de duplicados
  exactos: consulta abajo el límite de duplicados. LOF no tiene cota superior, y hay valores de
  millones.

`method` elige qué puntuación marca; siempre se reportan ambas, y `score` es la que marcó.

| Parámetro | Predeterminado | Rango |
| --- | --- | --- |
| `method` | `lof` | `lof` o `knn` |
| `k` | 5 | 1 a 50 |
| `max_lof` | 1.5 | 1 a 100 |
| `max_knn_distance` | 0.5 | 0 a 2 |

Todos los parámetros son opcionales; uno omitido toma su valor predeterminado. Un valor fuera de
rango o no finito se rechaza con `INVALID_OUTLIER_PARAMETERS` (422 por REST), y no se lee ningún
vector antes de validar los parámetros; un `method` o `kind` fuera de su vocabulario es un error de
validación. `lof` es el predeterminado porque la [evaluación](#evaluation-protocol) halló que marca
valores atípicos en vecindarios compactos y difusos por igual, mientras que un `max_knn_distance`
fijo omite un atípico junto a un grupo compacto o marca los miembros de uno difuso, y un buen valor
depende del modelo de embeddings.

### Cuando no se juzga nada

`status` dice si se juzgó algo:

| `status` | Cuándo | Marcas |
| --- | --- | --- |
| `judged` | al menos `k + 1` vectores comparables, y a lo sumo 500 vigentes | según la puntuación |
| `not_enough_vectors` | menos de `k + 1` vectores comparables | ninguna |
| `too_many_vectors` | más de 500 vectores vigentes | ninguna, y no se lee ningún vector |

Un grupo demasiado pequeño para juzgarse nunca se marca: cada vector necesita `k` vecinos, y con
menos las puntuaciones describirían el grupo, no un vector. `reason` dice cuál fue el caso y es null
cuando `status` es `judged`.

### Qué contiene el reporte

`version` (actualmente 1), `evidence_version` (la versión de la
[evidencia de embeddings](#embedding-evidence) cuya regla de vigencia eligió los vectores),
`subject_id` (el ID del dataset), `model`, `kind`, `extraction` y `parameters` (contra qué se
juzgó), `status`, `reason`, `current`, `stale`, `unusable`, `compared` (los vectores juzgados; 0
salvo `judged`), `digest` (un SHA-256 de los sujetos y claves comparados, ordenados, para que una
nueva ejecución distinga la misma entrada de una cambiada), `flagged` (exacto), `outliers`,
`truncated` y `limits`. Cada valor atípico tiene `asset_id`, `annotation_id` y `occurrence_id`
(null en un vector de imagen completa; una región conserva la aparición en que se observa), `key`,
`severity` (siempre `info`), `score`, `knn_distance`, `lof` (cada uno redondeado a 4 decimales) y un
`reason` que nombra la puntuación, el umbral y que es una señal. Se listan a lo sumo 20 valores
atípicos, de mayor a menor puntuación y luego por ID de activo, ID de anotación y clave; el reporte
no lleva hora, así que los mismos vectores y parámetros dan los mismos bytes. Añadir un campo no
cambia `version`; eliminar, renombrar o cambiar el significado de un campo, una puntuación o un
estado sí.

### Límites

- **A lo sumo 500 vectores por llamada, por diseño por ahora.** Cada par se compara por fuerza bruta
  en Python puro, así que el tiempo crece con el cuadrado del número de vectores: 500 vectores de
  768 dimensiones tardan unos 2.5 segundos en puntuarse en una laptop, además de leerlos. Por encima
  del límite la llamada responde `too_many_vectors` en vez de muestrear, así que ningún resultado
  cubre sin avisar solo parte de un dataset. Un índice acotado de vecinos más cercanos es lo que lo
  levantaría.
- **Una señal, no un veredicto.** Con `lof`, una escena rara pero válida con menos de `k` miembros
  propios se marca, porque nada cercano se le parece (18 de 27 de esos miembros en la
  [evaluación](#evaluation-protocol)); una con al menos `k + 1` miembros cercanos normalmente no.
  Subir `k` hace que grupos raros más grandes también parezcan atípicos. `knn` con su valor
  predeterminado no marcó ninguno de esos 27.
- **Los duplicados exactos inflan a sus casi gemelos.** Cuando `k` o más vectores son idénticos, como
  los de activos `DUPLICATE_CONTENT`, su densidad local es casi infinita, así que un vector que solo
  está cerca de ellos obtiene un LOF de millones y supera a un atípico real, por pequeña que sea su
  `knn_distance`. Lee primero `DUPLICATE_CONTENT` en el reporte de calidad, o quita los duplicados,
  antes de leer la lista, y mira `knn_distance` junto a `lof`.
- **Evaluado solo en 32 dimensiones.** Los valores predeterminados se evaluaron con vectores
  sintéticos de 32 dimensiones; en embeddings de baja dimensión pueden marcar más.
- **Solo tan bueno como el modelo de embeddings.** Dos imágenes que el modelo ubica cerca son
  vecinas muestren lo que muestren.
- El navegador no lo muestra.

## Unicidad y representatividad de embeddings

El reporte de unicidad y representatividad puntúa los vectores guardados del trunk de un dataset de
dos formas, independientes, y dice qué vectores son raros y cuáles típicos. Es un reporte aparte, de
solo lectura, junto al de calidad y los [valores atípicos de embeddings](#embedding-outliers): **la
rareza no es un defecto**. Un vector raro suele ser justo la escena inusual que un dataset debe
conservar, así que toda fila tiene severidad `info`, nada rechaza, descarta, elimina ni reetiqueta
nada por una puntuación, y nunca se sugiere borrar nada. Ningún valor predeterminado de abajo está
calibrado: se eligieron para ser razonables, no ajustados a datos reales.

```python
quality.assess_embedding_representativeness(dataset.id, model)  # the defaults below
quality.assess_embedding_representativeness(
    dataset.id,
    model,
    RepresentativenessParameters(group_by=RepresentativenessGrouping.LABEL_CLASS),
    kind=EmbeddingSubjectKind.REGION,
)
```

| Interfaz | Llamada |
| --- | --- |
| SDK | `QualityService.assess_embedding_representativeness(dataset_id, model, parameters=None, *, kind=ASSET, extraction=DEFAULT_REGION_EXTRACTION)` |
| REST | `GET /datasets/{id}/representativeness?kind=&k=&clusters=&min_group_size=&coverage_radius=&seed=&group_by=&context_margin=&min_side=&square=&mask_outside=` |
| CLI | `visionset dataset representativeness -p PROJECT [--kind asset\|region] [--group-by none\|label_class] [--k N] [--clusters N] [--min-group-size N] [--coverage-radius X] [--seed N] [--json]` |
| MCP | `get_embedding_representativeness(project, kind?, k?, clusters?, min_group_size?, coverage_radius?, seed?, group_by?, ...)` |

Las cuatro devuelven el mismo reporte para el mismo estado y parámetros; la CLI sale con 0 siempre
que se produjo el reporte. Las reglas de modelo son las de los
[valores atípicos de embeddings](#embedding-outliers): el SDK puntúa contra el `EmbeddingModel` que
recibe, cuya revisión debe estar fijada, y REST, la CLI y MCP contra el modelo SigLIP 2 curado. No
ejecuta ningún modelo: los vectores deben estar ya guardados.

### Qué vectores se puntúan y en qué grupo

La vigencia, `kind`, `stale` y `unusable` significan lo mismo que en los valores atípicos de
embeddings: solo se puntúan los vectores vigentes de un tipo, uno desactualizado se cuenta y nunca
se puntúa, y uno que no puede compararse (todo ceros, o de una dimensión menos frecuente) se cuenta
en `unusable`.

`group_by=none` (el predeterminado) puntúa todos los vectores como un grupo. `group_by=label_class`
puntúa entre sí los vectores de región de cada clase de anotación, así que una clase se juzga solo
contra sus propios miembros; requiere `kind=region`, porque un vector de imagen completa no tiene una
clase única, y `kind=asset` con `group_by=label_class` se rechaza con
`INVALID_REPRESENTATIVENESS_PARAMETERS`. Cada grupo se juzga por separado y con la misma regla de
tamaño mínimo. El reporte lista a lo sumo 20 grupos, del más grande al más chico, y `groups_total`
es exacto.

**Embeddings faltantes.** `missing` cuenta los miembros sin vector vigente con el modelo: cada activo
del dataset sin uno en `kind=asset`, y cada región 2D confirmada sin uno en `kind=region`. Se reporta
para todo el reporte y para cada grupo (el grupo de una región es su clase), incluido un grupo sin
nada que puntuar, así que una clase que nunca tuvo embeddings aparece como faltante en vez de no
aparecer.

**No se ofrecen partición ni secuencia.** Una partición solo existe en una release publicada, y este
reporte lee el trunk, así que no tiene ninguna por la que agrupar. Una secuencia son las apariciones
de fotograma de una fuente, que los servicios por los que lee este reporte no exponen para un
conjunto de activos, y un activo puede estar en varias secuencias; agrupar por cualquiera de ellas
tendría que inventarse. No se ofrecen.

### Cómo se puntúa un vector

Las distancias son distancias coseno, como en los
[valores atípicos de embeddings](#embedding-outliers), calculadas por pares en Python puro sobre los
vectores del grupo normalizados a la unidad.

- **`uniqueness`** es la distancia media a los `k` otros vectores más cercanos del vector (empates
  por distancia y luego por orden de sujeto), de 0 a 2. Más alto es más raro. Un vector con `k` o
  más gemelos idénticos puntúa 0; uno con menos de `k` gemelos está más cerca de 0 que un vector
  solitario, pero no es 0.
- **`representativeness`** sale de un k-means esférico con semilla. Los vectores unitarios del grupo
  se agrupan en clústeres; el **medoide** de cada clúster es el miembro con la menor distancia media
  a los miembros del clúster (empates por orden de sujeto), y la representatividad de un vector es
  `1 - d / 2`, donde `d` es su distancia coseno al medoide de su propio clúster. Va de 0 a 1, más
  alto es más típico, y el medoide puntúa 1. La fila lleva su `cluster`.
- **`coverage`** de un grupo es la proporción de sus vectores a no más de `coverage_radius` de algún
  medoide.

Las dos se definen por separado: un vector puede ser único y estar bien representado (un vector
solitario que inicia un clúster de uno es su propio medoide, así que puntúa 1 en representatividad y
aun así queda primero en unicidad), y un vector típico puede estar lejos de su medoide en un clúster
difuso. Léelas juntas.

**El agrupamiento es determinista.** Los vectores se ordenan por nombre de sujeto. Los centros se
siembran con k-means++ desde un flujo SplitMix64 reiniciado desde `seed` en cada grupo (el estado es
`seed`; cada sorteo le suma `0x9E3779B97F4A7C15` módulo 2^64, luego toma
`z = (z ^ z>>30) * 0xBF58476D1CE4E5B9`, `z = (z ^ z>>27) * 0x94D049BB133111EB`, cada uno módulo
2^64, y devuelve `z ^ z>>31`; el primer sorteo con semilla 0 es `0xe220a8397b1dcdaf`). Un sorteo
bajo una cota `n` es la salida módulo `n`, y un sorteo en [0, 1) es la salida desplazada 11 bits a
la derecha, dividida entre 2^53. El primer centro se sortea de forma uniforme, cada uno de los
siguientes con peso proporcional al cuadrado de la distancia al centro elegido más cercano; cuando
todos los vectores restantes duplican uno elegido, se toma la posición más baja sin elegir. Luego, a
lo sumo 30 rondas del algoritmo de Lloyd: cada vector va al centro de mayor coseno (el de menor
índice si hay empate), y cada centro se mueve a la suma normalizada de sus miembros, conservando su
posición anterior cuando esa suma es cero. Un centro que se queda sin miembros se mueve al vector
más lejano de su propio centro, una vez por vector; un clúster aún vacío tras la última ronda se
descarta, así que pueden volver menos clústeres de los pedidos (vectores idénticos siempre forman
uno). Los clústeres se numeran por su miembro de nombre menor. Los mismos vectores, parámetros y
`seed` dan los mismos bytes; otra semilla puede dar otra partición.

Cada clúster reporta `id`, `size`, `share` del grupo, su `medoid` (una fila como las demás) y
`mean_distance`, la media entre sus miembros de la distancia al medoide. Un clúster pequeño es una
**minoría**, reportada con su tamaño y proporción y nunca marcada. Cada grupo lista sus filas
`most_unique` (mayor unicidad primero) y sus filas `least_represented` (menor representatividad
primero), y luego por orden de sujeto, a lo sumo 20 de cada una; `truncated` dice que una lista se
cortó. Cada fila lleva `asset_id`, `annotation_id` y `occurrence_id` (null en un vector de imagen
completa), `key`, `severity` (siempre `info`), ambas puntuaciones redondeadas a 4 decimales,
`cluster` y un `reason`.

| Parámetro | Predeterminado | Rango |
| --- | --- | --- |
| `k` | 5 | 1 a 50 |
| `clusters` | `min(8, compared // min_group_size)` por grupo | 1 a 50; limitado al tamaño del grupo |
| `min_group_size` | 5 | 2 a 500 |
| `coverage_radius` | 0.3 | 0 a 2 |
| `seed` | 0 | 0 a 2147483647 |
| `group_by` | `none` | `none` o `label_class` |

Todos los parámetros son opcionales. Un valor fuera de rango o no finito se rechaza con
`INVALID_REPRESENTATIVENESS_PARAMETERS` (422 por REST), y no se lee ningún vector antes de validar
los parámetros; un `group_by` o `kind` fuera de su vocabulario es un error de validación.

### Cuando no se puntúa nada

Un grupo necesita al menos `max(min_group_size, k + 1)` vectores comparables, para que cada vector
tenga `k` vecinos y un clúster tenga compañía. Un grupo más pequeño no se puntúa: su `status` es
`not_enough_vectors` con un `reason`, y no tiene clústeres, cobertura ni filas. En el nivel
superior, `status` es:

| `status` | Cuándo | Puntuaciones |
| --- | --- | --- |
| `judged` | se puntuó al menos un grupo, y hay a lo sumo 500 vectores vigentes | por grupo |
| `not_enough_vectors` | ningún grupo tenía suficientes vectores comparables | ninguna |
| `too_many_vectors` | más de 500 vectores vigentes | ninguna, y no se lee ningún vector |

### Qué contiene el reporte

`version` (actualmente 1), `evidence_version`, `subject_id`, `model`, `kind`, `extraction` y
`parameters` (contra qué se puntuó), `status`, `reason` (null cuando es `judged`), `current`,
`stale`, `unusable`, `compared` (los vectores de los grupos puntuados), `missing`, `digest` (un
SHA-256 de los sujetos y claves comparados, ordenados), `groups_total`, `groups`, `truncated` y
`limits`. Cada grupo tiene `label` (la clase, null sin agrupar), `status`, `reason`, `compared`,
`missing`, `coverage` (null salvo si se puntuó), `clusters`, `most_unique`, `least_represented` y
`truncated`. El reporte no lleva hora. Añadir un campo no cambia `version`; eliminar, renombrar o
cambiar el significado de un campo, una puntuación o un estado sí.

### Límites

- **Ningún valor predeterminado está calibrado.** `k`, el número de clústeres, `min_group_size` y
  `coverage_radius` son puntos de partida razonables sobre datos sintéticos (consulta el
  [protocolo de evaluación](#evaluation-protocol)), no medidos sobre embeddings reales, cuyas
  distancias dependen del modelo. Trata las puntuaciones como un ordenamiento que mirar, no como un
  umbral sobre el que actuar.
- **El número de clústeres hay que elegirlo.** El predeterminado es función del tamaño del grupo, no
  de su estructura, y con menos clústeres de los que tienen los datos se oculta una minoría: dejando
  fuera del conteo la escena minoritaria de la evaluación de abajo, ningún medoide cayó en ella.
  Sube `clusters`, o lee las filas `most_unique`, que no dependen de él.
- **Se suponen clústeres esféricos.** k-means reparte por centro más cercano, así que los grupos
  alargados o anidados se cortan arbitrariamente, y el medoide de un clúster así puede estar lejos
  de muchos de sus miembros.
- **La partición depende de la semilla.** Es la misma con la misma semilla y puede diferir con otra;
  `seed` es un parámetro para poder repetir una ejecución, no una afirmación de que una partición
  sea la correcta. Un vector aislado puede iniciar un clúster propio, volverse su propio medoide y
  puntuar 1 en representatividad, así que una lista `least_represented` puede no incluirlo;
  `most_unique` lo encuentra.
- **Se agrupan por clase solo vectores de región**, y una clase con menos del mínimo se lista y no
  se puntúa. No se ofrece agrupar por partición ni secuencia, por las razones de arriba.
- **A lo sumo 500 vectores por llamada, por diseño por ahora**, como en los valores atípicos de
  embeddings: cada par se compara en Python puro, y el agrupamiento añade unas pasadas sobre los
  vectores. 500 vectores de 768 dimensiones tardan unos 3 segundos en puntuarse en una laptop con
  los clústeres predeterminados, además de leerlos, y algo más con 50 clústeres. Por encima del
  límite la llamada responde `too_many_vectors` en vez de muestrear.
- **Los duplicados exactos** pesan en toda puntuación: tienen unicidad 0, y un grupo duplicado
  grande atrae un medoide. Lee primero `DUPLICATE_CONTENT` en el reporte de calidad.
- **Solo tan bueno como el modelo de embeddings**, y el navegador no lo muestra.

## Subconjuntos de embeddings

La vista previa de subconjunto recomienda, para revisión humana, un subconjunto diverso y
representativo de los vectores almacenados de un dataset dentro de un presupuesto. Es un reporte de
solo lectura junto al de [unicidad y
representatividad](#embedding-uniqueness-and-representativeness), y **solo una vista previa**: el
dataset nunca cambia, nada se elimina, se mueve ni se reasigna a una partición, y ninguna llamada
ofrece aplicar el subconjunto. Aplicarlo, si llega a hacerse, es una acción aparte que una persona
realiza a propósito, y cada reporte lo dice en `preview` y `note`. Ningún valor predeterminado está
calibrado: se eligieron para ser razonables con datos sintéticos, no se ajustaron a embeddings
reales.

```python
quality.preview_embedding_subset(dataset.id, model, SubsetParameters(budget=50))
quality.preview_embedding_subset(
    dataset.id,
    model,
    SubsetParameters(budget=50, method=SubsetMethod.FACILITY, min_per_class=2, max_per_class=10),
    kind=EmbeddingSubjectKind.REGION,
)
```

| Interfaz | Llamada |
| --- | --- |
| SDK | `QualityService.preview_embedding_subset(dataset_id, model, parameters, *, kind=ASSET, extraction=DEFAULT_REGION_EXTRACTION)` |
| REST | `GET /datasets/{id}/subset?budget=&kind=&method=&seed=&min_per_class=&max_per_class=&context_margin=&min_side=&square=&mask_outside=` |
| CLI | `visionset dataset subset -p PROJECT --budget N [--kind asset\|region] [--method kcenter\|facility] [--seed N] [--min-per-class N] [--max-per-class N] [--json]` |
| MCP | `get_embedding_subset(project, budget, kind?, method?, seed?, min_per_class?, max_per_class?, ...)` |

Las cuatro dan el mismo reporte con igual estado y parámetros; la CLI termina con 0
si se produjo la vista previa. Las reglas de modelo son las de los
[valores atípicos de embeddings](#embedding-outliers): el SDK elige entre los vectores del
`EmbeddingModel` que recibe, cuya revisión debe estar fijada, y REST, la CLI y MCP entre los del
modelo SigLIP 2 curado. No ejecuta ningún modelo: los vectores ya deben estar almacenados.

### Entre qué vectores se elige

La vigencia, `kind`, `stale` y `unusable` significan lo mismo que en
[unicidad y representatividad de embeddings](#which-vectors-are-scored-and-in-which-group): solo se
elige entre vectores vigentes de un mismo tipo, uno desactualizado se cuenta y nunca se elige, y
uno que no se puede comparar se cuenta en `unusable`. `missing` cuenta los miembros que no tienen
un vector vigente con el modelo (cada activo sin uno para `kind=asset`, cada región 2D confirmada
sin uno para `kind=region`), así que un dataset con embeddings parciales dice cuánto no
pudo ver la vista previa. Un sujeto es un vector: para las regiones es una anotación, y cada
elemento elegido indica su `asset_id`, `annotation_id`, `occurrence_id` y `key`.

### Cómo se elige un subconjunto

Las distancias son distancias coseno sobre vectores normalizados a la unidad, calculadas por pares
en Python puro como en [valores atípicos de embeddings](#embedding-outliers). Los vectores se
ordenan por nombre del sujeto, todo empate favorece al anterior, y los `budget` sujetos se eligen
de uno en uno:

- **`kcenter`** (el predeterminado) es un recorrido del más lejano primero. El primer centro se
  sortea a partir de `seed` (el flujo SplitMix64 descrito en
  [representatividad](#embedding-uniqueness-and-representativeness): una extracción por debajo de
  `n` es la salida módulo `n`, sobre los sujetos elegibles en orden de nombre), y cada siguiente es
  el sujeto cuya distancia al elegido más cercano es la mayor.
- **`facility`** es una ubicación de instalaciones voraz. La similitud de dos sujetos es
  `1 - d / 2`; un sujeto queda cubierto por su elegido más similar, y cada siguiente elección es el
  sujeto que añade más cobertura total. Se evalúa de forma perezosa, con las mismas
  elecciones que al recorrer todos los candidatos cada vez. Es determinista e ignora `seed`.

Los mismos vectores, parámetros y `seed` dan las mismas elecciones, sea cual sea el orden
de los vectores.

**Las restricciones de clase** se aplican a los vectores de región, según la clase de cada
anotación. Se imponen en dos fases. Mientras se deban elecciones a una clase, solo compiten
los miembros de las clases en deuda, todavía según el criterio propio del método; después compiten
todos los que estén bajo el tope hasta agotar el presupuesto.

- `min_per_class` es la **protección de clases raras**: cada clase recibe al menos esa cantidad de
  elecciones, o todos sus miembros cuando tiene menos, en cuyo caso la clase se reporta como
  `short`. El valor predeterminado es 1 para vectores de región, así que ninguna clase falta
  en la vista previa; también rechaza un presupuesto menor que el número de clases, lo que
  `min_per_class=0` (permitido) desactiva.
- `max_per_class` limita las elecciones de cualquier clase.

Los vectores de imagen completa no tienen una sola clase, así que `kind=asset` con cualquiera de las
dos restricciones se rechaza con `INVALID_SUBSET_PARAMETERS`; tampoco tiene un valor de clase
predeterminado, y `min_per_class` se lee como null.

**Las restricciones nunca se relajan sin aviso.** Una solicitud imposible de cumplir con los vectores
se rechaza con `INVALID_SUBSET_PARAMETERS` (422 por REST, código de salida 1 en la CLI), y el
mensaje nombra la restricción y los números con los que se juzgó:
`budget=40 is more than the 9 comparable vectors`,
`min_per_class=2 over 3 class(es) needs 6 picks, more than budget=3`, `max_per_class=2 over 3
class(es) allows 6 picks, fewer than budget=8` o `min_per_class=4 is above max_per_class=2`.
No se lee nada antes de validar los parámetros y el tipo.

**No hay restricciones de partición ni de secuencia.** Una partición solo existe en una
release publicada, y este reporte lee el trunk, así que no tiene ninguna que restringir. Una
secuencia son las apariciones de fotogramas de una fuente, que los servicios mediante los que lee
este reporte no exponen para un conjunto de activos, y un activo puede pertenecer a varias
secuencias; habría que inventar una restricción de secuencia. Los fotogramas de una misma secuencia
son casi duplicados entre sí, así que la redundancia medida más abajo es lo más parecido a una.

| Parámetro | Predeterminado | Rango |
| --- | --- | --- |
| `budget` | obligatorio | 1 a 500 |
| `method` | `kcenter` | `kcenter` o `facility` |
| `seed` | 0 | 0 a 2147483647 |
| `min_per_class` | 1 para `region`, ninguno para `asset` | 0 a 500; como máximo `max_per_class` |
| `max_per_class` | ninguno | 1 a 500 |

Un valor fuera de rango se rechaza con `INVALID_SUBSET_PARAMETERS` antes de leer ningún vector.

### Cuando no se elige nada

`status` es `judged` cuando se eligieron `budget` sujetos, `not_enough_vectors` cuando no se puede
comparar ningún vector (no se elige nada, con un `reason`), y `too_many_vectors` cuando existen más
de 500 vectores vigentes, y entonces no se lee ni se elige ninguno. Un presupuesto superior a los
vectores comparables no es un estado: se rechaza como se indica arriba.

### Qué contiene el reporte

`version` (actualmente 1), `evidence_version`, `subject_id`, `model`, `kind`, `extraction` y
`parameters` (con el mínimo de clase resuelto: null para `asset`), `preview` (siempre true), `note`,
`status`, `reason`, `current`, `stale`, `unusable`, `compared`, `missing`, `digest` (un SHA-256 de
los sujetos y claves comparados, ordenados), `selected`, `picks`, `classes`, `quality` y
`baselines`.

Cada elección, en el orden en que se hizo, tiene `asset_id`, `annotation_id`, `occurrence_id`,
`key`, `label_class` (null para vectores de imagen completa), `rank` desde 1, `distance` (la
distancia coseno al sujeto más cercano elegido antes, null para el primero, redondeada a 4
decimales) y un `reason`. Se listan todas las elecciones: hay como máximo `budget`, que es como
máximo 500. `classes` lista cada clase presente entre los vectores de región comparados con sus
`members`, `selected` y `short`, primero las `short`. El reporte no lleva hora. Añadir un campo no
cambia `version`; eliminar, renombrar o cambiar el significado de un campo, una puntuación o un
estado sí la cambia.

`quality` mide la selección, y `baselines` dos muestras del mismo tamaño extraídas de un flujo con
la misma `seed` pero distinto del de la selección (la semilla con una sal fija), así que son
deterministas pero nunca repiten las extracciones de la selección: `random` y, entre los vectores de
región, `stratified`, que da a cada clase su parte proporcional (restos mayores, empates por nombre
de clase). Cada una tiene:

- `coverage_radius`, la mayor distancia desde cualquier vector comparado hasta el miembro más
  cercano (menor es mejor; k-center la minimiza de forma voraz);
- `mean_distance`, la media de esas distancias al más cercano;
- `classes_selected` de `classes_present`;
- `redundancy`, la proporción del conjunto que tiene otro miembro a una distancia coseno de 0.1 o
  menos (menor es mejor).

### Límites

- **Ningún valor predeterminado está calibrado.** El radio de 0.1 para la redundancia, `kcenter`
  como método y un mínimo de clase de 1 son puntos de partida evaluados con datos sintéticos
  (consulta el [protocolo de evaluación](#evaluation-protocol)), no medidos con embeddings reales,
  cuyas distancias dependen del modelo.
- **K-center es sensible a los valores atípicos.** El recorrido del más lejano primero llega antes a
  los vectores más aislados, así que las escenas raras, y cualquier artefacto del modelo o de los
  datos, se eligen pronto: en la evaluación, 5 de los 12 valores atípicos inyectados
  estaban entre un presupuesto de cinco elecciones. Protege la cobertura, no la tipicidad. Combínalo
  con el reporte de [valores atípicos](#embedding-outliers) y revisa las elecciones.
- **La ubicación de instalaciones cambia diversidad por tipicidad.** Va adonde están los datos,
  así que tiene distancias medias más bajas y, en la evaluación, elige vecinos de lo que ya tiene
  (mayor redundancia). Sin la evaluación perezosa, su costo por elección es
  cuadrático en los vectores, así que rigen los mismos 500.
- **Una vista previa no es una partición.** El subconjunto dice qué vectores representan al resto
  con un modelo; no sabe qué imágenes se filtraron entre particiones, están mal etiquetadas o
  duplicadas. Lee primero el reporte de calidad.
- **Como máximo 500 vectores por llamada, por diseño por ahora.** Dominan las distancias por pares:
  500 vectores de 768 dimensiones tardan unos 3 segundos en una laptop con cualquiera de los métodos
  y cualquier presupuesto hasta 500, sin contar su lectura, y ocupan unos 17 MiB además de los
  vectores. Por encima del límite, la llamada responde `too_many_vectors` en lugar de muestrear.
- **Las restricciones de clase son solo para vectores de región**, y no se ofrecen restricciones de
  partición ni de secuencia, por lo ya dicho.
- **Los duplicados exactos** son elecciones legítimas cuando el presupuesto supera a los vectores
  distintos, y entonces `distance` es 0. Lee primero `DUPLICATE_CONTENT` en el reporte de calidad.
- **Solo es tan bueno como el modelo de embeddings**, y el navegador no lo muestra.

## Búsqueda por similitud

La búsqueda por similitud ordena las imágenes o regiones de un dataset según lo cerca que estén sus
embeddings almacenados de un activo o región que ya tiene embedding. Es de solo lectura: no ejecuta
ningún modelo, no lee pesos, no carga nada y no cambia ninguna anotación, embedding ni otra fila.
Es la interfaz de consulta del
[índice vectorial
exacto](architecture/decisions/a-vector-index-is-an-exact-scan-over-stored-embeddings.md).
Una búsqueda mediante una descripción en inglés en lugar de un sujeto con embedding es la
[búsqueda por texto](#text-search), la única forma que ejecuta un modelo.

```python
from visionset.kernel.domain import SimilarityQuery, SimilaritySubject
from visionset.kernel.services import VectorIndexService

query = SimilarityQuery(subject=SimilaritySubject(asset_id=asset.id), limit=20)
page = VectorIndexService(workspace).search(project.id, query, model)
```

| Interfaz | Llamada |
| --- | --- |
| SDK | `VectorIndexService.search(project_id, SimilarityQuery, model)` |
| REST | `POST /projects/{id}/embeddings/search` con `asset_id` o `annotation_id` (y `occurrence_id`), `release_id`, `filters`, `exclude_self`, `limit`, `cursor` y los cuatro campos de la regla de región |
| CLI | `visionset embed search -p PROJECT --asset ID \| --annotation ID [--occurrence ID] [--release TAG] [--class C] [--geometry G] [--split S] [--include-self] [--limit N] [--cursor C] [--context-margin F] [--min-side N] [--no-square] [--mask-outside] [--json]` |
| MCP | `search_similar(project, asset_id? \| annotation_id?, occurrence_id?, tag?, classes?, geometry_kinds?, splits?, exclude_self?, limit?, cursor?, ...)` |

El SDK busca en los vectores del `EmbeddingModel` que recibe; REST, la CLI y MCP buscan en los
vectores del modelo SigLIP 2 curado, cuya identidad se conoce sin cargar sus pesos.

### El sujeto

Una búsqueda nombra su sujeto **solo por referencia**: un activo del proyecto, o una anotación de
él, cuyo propio vector **vigente** almacenado con el modelo es el vector de consulta. La vigencia de
un vector se juzga como en la [evidencia de embeddings](#embedding-evidence). Un sujeto sin vector
vigente, sin embedding o desactualizado, es `EMBEDDING_NOT_FOUND`: genera su embedding primero. Una
imagen o recorte que no esté en el proyecto no puede ser sujeto; ejecutar el modelo sobre bytes
externos es una decisión aparte.

La búsqueda es **del mismo tipo**: un sujeto que es un activo se compara con vectores de imagen
completa, y una anotación con vectores de región según la regla de región indicada (los cuatro
parámetros del embedding, con sus valores predeterminados). No hay búsqueda entre tipos.
`occurrence_id`, cuando se indica, comprueba que la anotación se observe ahora en esa aparición de
fotograma; otro valor es `EMBEDDING_INVALID`, igual que una anotación sin región de píxeles, como un
tag de clasificación. El sujeto no tiene que estar en el ámbito buscado.

### Candidatos, filtros y puntuaciones

Los candidatos son los del ámbito: el trunk del dataset del proyecto de forma predeterminada, o las
imágenes de una release (`release_id`, `--release TAG`, `tag`). Los filtros tienen la forma de los
filtros de analytics y se aplican **antes de ordenar**, así que un vector filtrado nunca aparece ni
ocupa nunca un lugar en una página:

| Filtro | Búsqueda de activos | Búsqueda de regiones |
| --- | --- | --- |
| `classes`, `geometry_kinds` | la imagen contiene al menos una etiqueta que el filtro admite | la anotación propia de la región es de esa clase y tipo |
| `splits` | la imagen está en una de esas particiones; solo en una release publicada con receta de partición | rechazado |

`exclude_self` (true de forma predeterminada; `--include-self` lo desactiva en la CLI) descarta el
propio activo del sujeto en una búsqueda de activos y el propio vector del sujeto en una de regiones.

Una **búsqueda de regiones sobre una release se rechaza** con `EMBEDDING_INVALID`: el índice contiene
las regiones de las anotaciones actuales del proyecto, y las etiquetas de una release son una copia
congelada que puede diferir, así que no podría decirse que un resultado de región pertenezca a la
release. Busca en una release por activo, o busca en las regiones del dataset. Un filtro de
partición sobre el trunk del dataset, o sobre una release publicada sin receta de partición, es
`EMBEDDING_INVALID`, ya que analytics reporta que ese ámbito no tiene particiones: solo existen en
una release publicada con receta de partición y, como sobre una release no se buscan regiones,
filtra por partición en una búsqueda de activos de esa release.

La **puntuación** es el coseno de los dos vectores `float32` almacenados, en `[-1, 1]`; **cuanto
más alta, más cerca**, y 1 es la misma dirección. Es exacta: la búsqueda es el recorrido exacto, así
que es su propio oráculo y no se aplica ningún recall de índice aproximado. **Los empates** se
resuelven por ID de activo, ID de anotación e ID de aparición en orden ascendente, con un ID ausente
primero, y luego por la clave del embedding, así que el orden de llegada nunca decide. Una
región observada en dos apariciones de fotograma de una imagen son dos resultados, cada uno con su
`occurrence_id`.

### Qué contiene un resultado

`identity` y `version` del índice que ordenó (`VECTOR_INDEX_VERSION`, 1), `metric` (`cosine`),
`score` (una declaración de una línea sobre el significado de la puntuación), `model`, `extraction`
(la regla de región, null para una búsqueda de activos), `subject_kind`, `scope` y su
`evidence_revision`, después `size` (vectores vigentes indexados; el índice se crea para la
llamada solo con vectores vigentes, así que nunca contiene uno desactualizado), `considered` (los
que dejaron pasar el ámbito, los filtros y `exclude_self`), `hits` (cada uno con `key`, `asset_id`,
`annotation_id`, `occurrence_id` y `score`, el mejor primero) y `next_cursor`.

### Páginas y cursores

`limit` va de 1 a 200, con 50 como valor predeterminado; un valor fuera de rango es
`VALIDATION_ERROR`. Una página que llega a la posición 1,000 no lleva cursor: una búsqueda pagina
hasta la profundidad 1,000 y no más. Un cursor queda ligado al sujeto, el ámbito, los filtros,
`exclude_self`, la regla de región, el modelo y `limit`; uno usado con cualquier otra cosa, mal
formado o alterado, es `ANALYTICS_TOKEN_INVALID`. Los filtros se comparan como conjuntos, así que
nombrar las mismas clases en otro orden, o una dos veces, mantiene válido el cursor. También queda
ligado a la identidad del índice y a la revisión de la evidencia del ámbito al emitirlo, así que un
vector generado o eliminado, o una etiqueta cuya clase, geometría o revisión cambió, lo convierte en
`ANALYTICS_SELECTION_STALE`: busca de nuevo. Las páginas de una búsqueda, leídas con la evidencia sin
cambios, concatenadas forman la única página grande.

### Límites previstos

- **Solo por referencia.** No hay búsqueda por una imagen cargada o arbitraria ni consulta mediante
  un vector; el único otro sujeto es un [texto](#text-search).
- **Solo del mismo tipo.** No hay búsqueda de activo a región ni de región a activo.
- **No hay búsqueda de regiones sobre una release.** Busca las imágenes de una release por activo.
- **El índice se construye en cada llamada.** No se guarda nada en caché ni hay estado oculto: cada
  búsqueda lee todos los vectores vigentes del modelo, ordena y desecha el índice. En una máquina
  ([rendimiento](performance.md#similarity-search)), una búsqueda tardó unos 0.4 s con 1,000 vectores
  de activos y unos 4 s con 10,000 (medianas) sobre un trunk cuyas imágenes tienen una caja cada una;
  un trunk con más etiquetas por imagen paga más, ya que la evidencia del ámbito lee una lista de
  anotaciones por miembro y juzga cada etiqueta según los filtros. No se midieron 100,000 a través
  del servicio, ni tampoco una búsqueda de regiones. El costo crece linealmente con los vectores del
  proyecto y los miembros del ámbito, pida lo que pida `limit`.
- **Profundidad 1,000.** Las páginas se detienen en la posición 1,000.
- **Solo exacta.** No hay índice aproximado; uno posterior se mediría contra esta búsqueda.

## Búsqueda por texto

La búsqueda por texto ordena las imágenes o regiones de un dataset según lo cerca que estén sus
embeddings almacenados de una descripción en inglés. Es la
[búsqueda por similitud](#similarity-search) con un texto como sujeto: los mismos candidatos,
ámbito, filtros, puntuación, empates, páginas, cursores y resultado, con el texto repetido. Es de
solo lectura: la torre de texto del único codificador de imagen y texto admitido codifica la
consulta una vez, en memoria; nada se carga, almacena ni registra, y ninguna anotación, embedding ni
otra fila cambia.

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

| Interfaz | Llamada |
| --- | --- |
| SDK | `VectorIndexService.search(project_id, SimilarityQuery.checked(text=..., kind=...), model, encoder=...)`; `visionset.inference.text_session()` contiene el codificador curado |
| REST | `POST /projects/{id}/embeddings/search` con `text` y, opcionalmente, `kind` (`asset` o `region`), junto a los demás campos de búsqueda |
| CLI | `visionset embed search -p PROJECT --text TEXT [--regions] [...the other search options]` |
| MCP | `search_similar(project, text, kind?, ...)` |

REST, la CLI y MCP buscan en los vectores del modelo SigLIP 2 curado con la torre de texto del mismo
checkpoint; el SDK busca en los vectores del `EmbeddingModel` que recibe con el codificador que
recibe.

### Matriz de modelos admitidos

| Codificador | Vectores de imagen con los que se compara su texto | Lado de texto | Búsqueda por texto |
| --- | --- | --- | --- |
| `google/siglip2-base-patch16-224` en `75de2d55ec2d0b4efc50b3e9ad70dba96a7b2fa2`, admitido | los del generador de embeddings curado: ese checkpoint y revisión con su hash de preprocesamiento de imagen | la torre de texto y el tokenizador Gemma del mismo checkpoint, con `tokenizer.json` fijado por su SHA-256 en el manifiesto curado | admitida, en inglés |
| mismo checkpoint, admisión distinta de `admitted` | ninguno | ninguno | rechazada, `TEXT_ENCODER_UNSUPPORTED` |
| cualquier otro checkpoint o revisión: otros tamaños de SigLIP 2, variantes NaFlex, SigLIP 1, CLIP y los demás | ninguno | ninguno | rechazada, `TEXT_ENCODER_UNSUPPORTED` |

Un codificador nombra su par: la identidad del lado de texto (ID de modelo, revisión y un hash de
preprocesamiento de texto) y el `EmbeddingModel` de imagen en cuyo espacio cae su texto. Una
búsqueda rechaza, **antes de leer o ejecutar nada**, un codificador que no esté admitido o cuyo lado
de imagen no sea exactamente el modelo de los vectores buscados, con el mismo ID de modelo, revisión
y hash de preprocesamiento de imagen: nunca se comparan espacios incompatibles. El codificador curado
rechaza otro checkpoint al construirse, antes de leer ningún archivo. Admitir otro par es una
admisión de modelo con su propia evaluación, nunca un ajuste.

### El contrato de la consulta

| Entrada | Respuesta |
| --- | --- |
| Texto en inglés, de 1 a 300 caracteres tras quitar los espacios de los extremos y como máximo 64 tokens | se busca |
| en blanco al quitar los espacios de los extremos, de más de 300 caracteres o de más de 64 tokens del tokenizador del checkpoint, incluido el de fin de secuencia | `TEXT_QUERY_INVALID`; nunca se trunca |
| en cualquier parte del texto, incluidos el principio y el final: un carácter de control (Unicode `Cc`: NUL, tabulación, salto de línea, escape y los demás), un carácter de formato (`Cf`: espacios y uniones de ancho cero, la marca de orden de bytes, marcas y anulaciones bidireccionales), un separador de línea o de párrafo (`Zl`, `Zp`) o un sustituto suelto | `TEXT_QUERY_INVALID`; nunca se descarta al recortar |
| no es una cadena | `TEXT_QUERY_INVALID` en el SDK; `VALIDATION_ERROR` por REST y MCP, cuyos campos tienen tipo |
| `text` junto a `asset_id`, `annotation_id` u `occurrence_id`, o `kind` sin `text` | `EMBEDDING_INVALID` |
| un idioma distinto del inglés | se busca, no se detecta ni se rechaza: el checkpoint se entrenó con datos multilingües, pero aquí no se midió ningún otro idioma, así que sus resultados **no están verificados** |

El límite de 300 caracteres se comprueba primero, sin el tokenizador; la ventana de 64 tokens la
cuenta el propio tokenizador del checkpoint una vez cargado el codificador, después de comprobar el
proyecto, el ámbito y el cursor. Si faltan los pesos, es `INFERENCE_CONNECTION_NOT_SET_UP`; nada se
descarga.

### Cómo se codifica un texto

Las secuencias de espacios en blanco se reducen a un espacio y el texto pasa a minúsculas, porque
SigLIP 2 se entrenó con texto en minúsculas y su tokenizador no lo convierte. **No se aplica ninguna
plantilla de prompt**: la clasificación zero-shot envuelve un nombre de clase en
`this is a photo of {label}.`, y una consulta de recuperación ya es una descripción. El tokenizador
Gemma añade un token de fin de secuencia y ninguno de inicio, y los ID se rellenan hasta 64, como se
entrenó el modelo. El vector es `get_text_features(...).pooler_output` en float32, sin normalizar,
igual que los vectores de imagen almacenados; la puntuación es un coseno, que no depende de la
longitud. El hash de preprocesamiento de texto es el SHA-256 de estas reglas (esquema
`visionset.siglip-text-query.v1`) y del `tokenizer.json` fijado. El texto se procesa en float32 en
el único modelo compartido del proceso, que se reserva para una ejecución a la vez, incluidas las de
embeddings, solo mientras se codifica el texto, así que el resto de la búsqueda nunca espera por él.

### Qué contiene un resultado de texto

Lo mismo que un [resultado de similitud](#what-a-result-carries), con `subject_kind` igual
al `kind` pedido (`asset` de forma predeterminada), y `text`: el texto tal como se buscó (sin
espacios en los extremos), `model` (la identidad del lado de texto), `language` (`en`) y `limits`
(una frase de este contrato). `text` es null en una búsqueda por un activo o una región.
`exclude_self` no tiene nada propio que descartar. Un cursor también queda ligado al texto, a su
`kind` y a la identidad del lado de texto. El texto se conserva durante la llamada y solo se repite
en la respuesta: no se escribe en el workspace, en un embedding ni en un log, y un cursor lleva solo
un digest de él.

### Evaluación de la búsqueda por texto

`scripts/eval_text_search.py` mide la recuperación en un conjunto sintético reservado, juzgado por
construcción; nada se ajusta con él. Cada imagen es un fondo gris claro con una, dos o tres figuras
planas de un mismo tipo y color, todas en su mitad izquierda o derecha, dibujadas con Pillow a partir
de la semilla: cuatro factores, `shape` (círculo, cuadrado, triángulo), `colour` (rojo, verde, azul,
amarillo), `count` (de una a tres) y `side` (izquierda, derecha), 72 combinaciones, cada una dibujada
`--per-caption` veces con su propio tono de fondo, tamaños y posiciones. Cada combinación es una
consulta, su descripción generada (`two red circles on the left`), leída tal como está escrita. Las
imágenes **relevantes** de una consulta son las de su propia combinación; sus **negativos difíciles**
difieren en exactamente un factor: color, figura, cantidad o lado cambiados. Recall@K es la
proporción de consultas con una imagen relevante entre las primeras K, y nDCG@10 usa relevancia
binaria sobre todas las imágenes relevantes. El top-1 difícil es la proporción de consultas cuya
primera imagen es un negativo difícil; cada columna de factor es la proporción en que la primera
imagen coincide con la consulta en ese factor.

`siglip` recorre la ruta del SDK: las imágenes se importan, se promueven, reciben embeddings del
generador curado y se buscan con `VectorIndexService.search` y el codificador de texto curado.
`pixels` es un mínimo sin modelo, la proporción de píxeles de una imagen a menos de 60 de la palabra
de color de la consulta; `chance` es la esperanza exacta de un orden uniformemente aleatorio. Medido
el 2026-12-18 en `3584503e` más este cambio, semilla 1772, dos imágenes por descripción (144
imágenes, 72 consultas), 224 px, en una máquina Linux (Intel Core i7-12700K de 12.ª generación, 20
CPU lógicas), Python 3.13, solo CPU, con `python scripts/eval_text_search.py`:

| Método | Imágenes | Consultas | R@1 | R@5 | R@10 | nDCG@10 | Top-1 difícil | Color | Figura | Cantidad | Lado |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| siglip | 144 | 72 | 0.5278 | 1.0 | 1.0 | 0.786 | 0.4722 | 1.0 | 1.0 | 1.0 | 0.5278 |
| pixels | 144 | 72 | 0.0556 | 0.1944 | 0.3333 | 0.1548 | 0.2778 | 1.0 | 0.3333 | 0.3333 | 0.5 |
| chance | 144 | 72 | 0.0139 | 0.0685 | 0.1345 | 0.0387 | 0.1111 | 0.25 | 0.3333 | 0.3333 | 0.5 |

Dos ejecuciones dieron la misma tabla. Con `--per-caption 4` (288 imágenes), SigLIP 2 dio R@1 0.5278,
R@5 0.9861, R@10 1.0 y nDCG@10 0.744, con las mismas columnas de factores. Los embeddings de
las 144 imágenes tomaron unos 16 s y las 72 búsquedas unos 6 s.

Qué dicen y qué no estos números: en este conjunto, la primera imagen de SigLIP 2 siempre tiene el
color, la figura y la cantidad pedidos, y el lado pedido solo con la frecuencia del azar; cada fallo
en la posición 1 es el negativo difícil del lado cambiado. **No se leen izquierda y derecha**, así
que en la práctica no sirve una consulta que dependa de dónde está algo en el encuadre. El mínimo de
color muestra hasta dónde llega el color por sí solo. El conjunto son figuras sintéticas planas, no
fotografías, y se midió solo en inglés; no se evaluaron la búsqueda de regiones, otros idiomas, la
negación ni datos reales, y nada aquí calibra una puntuación. `--photos DIR` (o
`VISIONSET_TEXT_SEARCH_PHOTOS`) ejecuta las mismas métricas sobre fotografías que tú aportes, con
`DIR/captions.json` asignando a cada nombre de archivo sus descripciones en inglés; nada de ellas se
confirma en el repositorio, y aquí no se registra ninguna ejecución de ese tipo.

### Límites de la búsqueda por texto

- **Un par, en inglés.** Solo el par base SigLIP 2 admitido; las consultas multilingües no están
  verificadas.
- **Sin relaciones espaciales.** Izquierda y derecha quedaron al nivel del azar en la evaluación
  anterior.
- **64 tokens, nunca truncados.** Una descripción más larga se rechaza; acórtala.
- **Sin plantillas de prompt ni ensambles.** La consulta se lee como está escrita, en minúsculas.
- **Las puntuaciones son cosenos sin calibrar.** No son una probabilidad, no son comparables entre
  dos consultas y no se ofrece ningún umbral: una página son los vectores más cercanos, relevantes o
  no.
- **Solo vectores almacenados.** Una imagen o región sin vector vigente nunca se encuentra; genera
  primero su embedding.
- **El costo de la búsqueda por similitud, más una pasada hacia adelante de la torre de texto**, y la
  carga del modelo la primera vez que un proceso codifica un texto.

## Casi duplicados

El reporte de casi duplicados lista, para un ámbito, las imágenes que son **duplicados exactos** (un
mismo digest de contenido) y los grupos de imágenes o regiones que son **casi duplicados** (vectores
almacenados cuya similitud de coseno alcanza al menos un umbral). Es de solo lectura, aparte
del de calidad: no ejecuta ningún modelo, no lee pesos, no añade ningún problema de calidad y no
elimina, fusiona ni cambia particiones. Un grupo es evidencia para revisión humana, nunca un
veredicto. La regla es que
[un grupo de casi duplicados es un clique
anclado](architecture/decisions/a-near-duplicate-group-is-an-anchored-clique.md).

```python
from visionset.kernel.domain import NearDuplicateQuery

report = quality.assess_near_duplicates(project.id, NearDuplicateQuery(threshold=0.97), model)
```

| Interfaz | Llamada |
| --- | --- |
| SDK | `QualityService.assess_near_duplicates(project_id, NearDuplicateQuery, model)` |
| REST | `POST /projects/{id}/embeddings/near-duplicates` con `kind`, `release_id`, `threshold`, `candidates`, `limit` y los cuatro campos de la regla de región |
| CLI | `visionset embed near-duplicates -p PROJECT [--regions] [--release TAG] [--threshold F] [--candidates N] [--limit N] [--context-margin F] [--min-side N] [--no-square] [--mask-outside] [--json]` |
| MCP | `find_near_duplicates(project, kind?, tag?, threshold?, candidates?, limit?, ...)` |

El SDK compara los vectores del `EmbeddingModel` que recibe; REST, la CLI y MCP comparan los del
modelo SigLIP 2 curado. Cada interfaz valida primero los controles de la consulta
(`VALIDATION_ERROR`), luego el proyecto y la release, y después qué se puede comparar.

### Qué se compara

| Control | Significado |
| --- | --- |
| `kind` | `asset` (predeterminado) compara imágenes completas; `region` compara las regiones de las etiquetas 2D del trunk según la regla de región indicada. Nunca entre tipos |
| ámbito | el trunk del dataset del proyecto, o las imágenes de una release (`release_id`, `--release`, `tag`). Comparar regiones sobre una release es `EMBEDDING_INVALID`, como en la [búsqueda por similitud](#candidates-filters-and-scores) |
| `threshold` | de 0.5 a 1, 0.95 predeterminado: el coseno más bajo de un par cercano, inclusive |
| `candidates` | de 1 a 50, 10 predeterminado: cuántos vectores más cercanos recupera cada vector del índice exacto |
| `limit` | de 1 a 200, 50 predeterminado: el máximo de grupos exactos, grupos cercanos y puentes listados, cada uno |

Solo se comparan vectores **vigentes**, según los juzga la
[evidencia de embeddings](#embedding-evidence); genera primero los embeddings con
`visionset embed run`. Un ámbito con más de 1,000 vectores es `EMBEDDING_INVALID`: compara una
release, o las imágenes en lugar de las regiones. El conteo se toma de los descriptores almacenados,
así que un ámbito demasiado grande se rechaza antes de leer ningún vector, y solo se indexan los
vectores del propio ámbito.

Los **duplicados exactos** son los miembros que comparten un hash de contenido, la agrupación que usa
`DUPLICATE_CONTENT`. Los bytes idénticos comparten un vector, así que nunca son un par cercano; el
reporte de cercanos los nombra una vez, por el ID de miembro más bajo. Los grupos exactos se listan
solo para imágenes.

**Casi duplicados.** Cada vector recupera sus `candidates` más cercanos, y cada par que alcanza al
menos el umbral es una arista candidata. Los grupos se construyen con el par más fuerte primero: un
par de dos sujetos que aún no están en ningún grupo inicia un grupo, que luego toma al sujeto cuya
puntuación más débil con cada miembro sea la más alta, mientras esta alcance el umbral. **Cada par
dentro de un grupo alcanza al menos el umbral**, y cada una de esas puntuaciones se calcula, también
en pares que la recuperación no devolvió. Un sujeto está como máximo en un grupo. Un par que alcanza
al menos el umbral y no está dentro de un mismo grupo es un **puente**, y un grupo tocado por un
puente está `chained`: algo cercano a un miembro no es cercano a todos. La similitud nunca se trata
como transitiva, así que un paneo lento cuyo primer y último fotograma difieren son grupos unidos
por puentes, no un grupo.

### Qué contiene un reporte

`version` (actualmente 1), `identity` e `index_version` del índice del que salieron los candidatos,
`metric` (`cosine`), `score`, `model`, `extraction` (null para imágenes), `subject_kind`, `scope`,
`evidence_revision`, `threshold`, `candidates`, y después:

| Campo | Significado |
| --- | --- |
| `vectors` | vectores vigentes comparados |
| `unembedded` | las imágenes del ámbito, o etiquetas 2D, sin vector vigente; no se comparan |
| `saturated` | vectores que recuperaron `candidates` vecinos, todos al menos en el umbral, mientras quedaban más vectores sin recuperar: sube `candidates` y compara de nuevo para asegurarte de no haber perdido ningún par. Un vector que recuperó todos los demás vectores del ámbito nunca está saturado |
| `exact`, `exact_total` | grupos de `content_hash` y `asset_ids` |
| `groups`, `groups_total` | cada uno con `members` (`key`, `asset_id`, `annotation_id`, `occurrence_id`), cada entrada de `pairs` (`left`, `right`, `score`), `min_score`, `max_score` y `chained`; la semilla más fuerte primero |
| `bridges`, `bridges_total` | pares al menos en el umbral entre grupos, por puntuación descendente |
| `truncated` | alguna lista se cortó en `limit`; los totales son exactos |

Un mismo estado almacenado y una misma consulta dan un mismo reporte: los empates se resuelven por ID
de activo, de anotación y de aparición, luego por clave, nunca por el orden en que se almacenaron los
vectores.

### Evaluación de casi duplicados

`scripts/eval_near_duplicates.py` mide la precisión y el recall de pares sobre pares etiquetados de
imágenes sintéticas. Cada escena con semilla (un degradado y de cinco a ocho figuras planas) da una
`base`; tres imágenes etiquetadas como sus casi duplicados: el siguiente `frame` de un paneo lento
(figuras desplazadas de uno a tres píxeles, luz 3 % más brillante), un `crop` (el 85 % central
reescalado al tamaño original) y un `reencode` (calidad JPEG 70: otros bytes, la misma imagen); un
negativo difícil `sibling` (el mismo fondo, paleta y tipos de figura dispuestos de nuevo); y una
copia `exact` de los bytes de la base. Los positivos son los seis pares entre la base, el fotograma,
el recorte y la recodificación de una escena; los negativos difíciles son esos cuatro contra la
hermana de la escena; cualquier otro par es un negativo fácil. Un par predicho es cualquier par que
nombre el reporte, en un grupo o como puente. Para medir tus datos, etiqueta pares
igual (fotogramas adyacentes, recortes, recodificaciones y objetos distintos que se parezcan) y
puntúa el reporte contra ellos; el umbral se elige por modelo y por tipo de duplicado, nunca se toma
de aquí.

Medido el 2026-12-16, 16 escenas (80 imágenes), `candidates` 10, en una máquina Linux con 20 CPU
lógicas, Python 3.13, solo CPU. El script almacena cada copia exacta como su activo base, igual que
la ingesta almacena una sola vez los bytes idénticos, así que ninguna copia exacta llegó a la
comparación de vectores. Con SigLIP 2 (`google/siglip2-base-patch16-224`):

| Umbral | Precisión | Recall | FP difícil | FP fácil | base~frame | base~crop | base~reencode |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.85 | 0.037 | 0.948 | 60/64 | 2298/3000 | 1.0 | 1.0 | 0.938 |
| 0.95 | 0.283 | 0.625 | 39/64 | 113/3000 | 1.0 | 1.0 | 0.313 |
| 0.97 | 0.652 | 0.448 | 16/64 | 7/3000 | 1.0 | 0.813 | 0.0 |
| 0.99 | 1.0 | 0.156 | 0/64 | 0/3000 | 0.938 | 0.0 | 0.0 |

Con 0.90 y 0.92 el reporte contenía más de 200 puentes y se cortó, así que esas filas no se
puntuaron; con 0.80 todos los pares alcanzaron el umbral. Con `candidates` 50, el recall en 0.95 y
0.97 fue el mismo y ningún vector quedó saturado: las recodificaciones perdidas puntuaron por debajo
del umbral, no las perdió la recuperación. La línea base de píxeles sin modelo (una miniatura
centrada de 16 por 16 en escala de grises, `--embedder pixels`, que vive en el script y no en el
kernel):

| Umbral | Precisión | Recall | FP difícil | FP fácil | base~frame | base~crop | base~reencode |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.85 | 0.667 | 0.75 | 7/64 | 29/3000 | 1.0 | 0.5 | 1.0 |
| 0.90 | 0.939 | 0.635 | 4/64 | 0/3000 | 1.0 | 0.25 | 1.0 |
| 0.95 | 1.0 | 0.563 | 0/64 | 0/3000 | 1.0 | 0.125 | 1.0 |
| 0.99 | 1.0 | 0.271 | 0/64 | 0/3000 | 0.313 | 0.0 | 1.0 |

Qué dicen y qué no estos números: con figuras sintéticas planas, SigLIP 2 puntúa alto casi todos los
pares, así que distingue mal una escena de su hermana parecida, y puntúa una recodificación JPEG de
color plano más bajo que un recorte. La línea base de píxeles detecta recodificaciones y fotogramas
y pierde los recortes. Ambos son artefactos de este conjunto tanto como de los métodos; muestran que
el umbral y el método deben elegirse con pares etiquetados de tus propios datos. **Ningún umbral de
aquí está calibrado para imágenes reales**, no se midieron datos reales y no se evaluó la
comparación de regiones. El reporte tardó menos de 0.25 s con 80 vectores de 768 valores.

### Límites de los casi duplicados

- **Solo por vectores almacenados.** El reporte no genera embeddings; un sujeto sin vector vigente se
  cuenta en `unembedded` y no se compara.
- **1,000 vectores, y lento cerca del tope.** Cada vector consulta todo el ámbito, así que cada par
  se puntúa desde ambos extremos y el trabajo crece con el cuadrado del ámbito. En una máquina
  (Intel Core i7-12700K, Python 3.13, un solo hilo, con otro trabajo en curso), un reporte sobre
  1,000 vectores de imagen de 768 valores tardó unos 22 s; un ámbito mayor se rechaza.
- **Grupos voraces.** Un grupo es un clique anclado, no cada clique maximal: un conjunto que una
  persona llamaría un grupo puede volver como dos grupos unidos por un puente.
- **Sin hash perceptual.** Necesitaría un decodificador de imágenes en el kernel; consulta la
  decisión.
- **Sin comparación de regiones sobre una release**, ni grupos exactos de regiones.
- **Nada actúa sobre él.** Un reporte no provoca ninguna eliminación, fusión, cambio de partición ni
  cambio de etiqueta.

## Proyección de embeddings

El reporte de proyección dibuja los vectores almacenados de un dataset sobre un plano, para que una
persona los vea: un diagrama de dispersión de los vectores en dos dimensiones, con una muestra
acotada y con semilla cuando son muchos, y metadatos suficientes para reproducirlo y saber cuándo
quedó desactualizado. Es de solo lectura: no se cambia nada en el dataset, y `read_only` y `note` lo
dicen en cada reporte.

**Una proyección es una imagen y nunca una similitud.** La distancia en el plano no es la distancia
entre vectores: puntos cercanos entre sí pueden estar lejos en los vectores, y al revés. No ordenes,
filtres, selecciones ni deduplices según ella. La similitud es el coseno de los vectores
almacenados, que responden los reportes de [valores atípicos](#embedding-outliers),
[representatividad](#embedding-uniqueness-and-representativeness) y
[subconjuntos](#embedding-subsets) y el índice vectorial. Una selección hecha en el gráfico se
traduce de vuelta mediante el `asset_id`, `annotation_id` y `occurrence_id` de cada punto: en los
vectores de región, a la anotación y su aparición; en cambio, en los vectores de imagen completa
(`kind=asset`) la anotación y la aparición son null, así que se traduce en activos.

```python
quality.project_embeddings(dataset.id, model, ProjectionParameters(limit=300, seed=7))
quality.project_embeddings(
    dataset.id, model, ProjectionParameters(min_per_class=3), kind=EmbeddingSubjectKind.REGION
)
```

| Interfaz | Llamada |
| --- | --- |
| SDK | `QualityService.project_embeddings(dataset_id, model, parameters=None, *, kind=ASSET, extraction=DEFAULT_REGION_EXTRACTION)` |
| REST | `GET /datasets/{dataset_id}/projection?kind=&method=&limit=&k=&seed=&min_per_class=` más la regla de extracción de región |
| CLI | `visionset dataset projection -p PROJECT [--kind asset\|region] [--method pca] [--limit N] [--k N] [--seed N] [--min-per-class N] [--json]` |
| MCP | `get_embedding_projection(project, kind?, method?, limit?, k?, seed?, min_per_class?, ...)` |
| Navegador | el *Embedding map* de la [vista Analytics](analytics.md#the-embedding-map) de la sección Dataset |

El SDK, REST, la CLI y MCP dan el mismo reporte con igual estado y parámetros; la CLI
termina con 0 si se produjo la proyección. Un `method` desconocido, un valor fuera de rango
o `min_per_class` con `kind=asset` se rechaza con `INVALID_PROJECTION_PARAMETERS` (422 por REST, y un
dataset desconocido es 404 `DATASET_NOT_FOUND`). Las reglas de modelo son las de los
[valores atípicos de embeddings](#embedding-outliers): el SDK lee los vectores del `EmbeddingModel`
que recibe, cuya revisión debe estar fijada, y REST, la CLI y MCP los del modelo SigLIP 2 curado.
No ejecuta ningún modelo: los vectores ya deben estar almacenados.

### Método

| Método | Vectores | Se ofrece |
| --- | --- | --- |
| `pca` | SigLIP 2 (`google/siglip2-base-patch16-224`), imagen completa y región | sí |
| `umap` | ninguno | no: pendiente de una decisión sobre dependencias |

PCA sobre los vectores SigLIP 2 almacenados es la única combinación admitida: el modelo curado es el
único para el que se almacenan embeddings, y no se evaluó otro método. El reporte
registra el método en `parameters.method`, y cualquier otro valor se rechaza.

`method` es `pca`, el único método incluido: análisis de componentes principales de los vectores
normalizados a la unidad, reducidos a los dos primeros componentes, en Python puro sin biblioteca
numérica. Las distancias coseno por pares dan la matriz de Gram de los vectores unitarios, que se
centra doblemente; sus dos vectores propios principales se hallan por iteración de potencias (como
máximo 300 pasos, hasta que un iterado se mueva menos de 1e-9) desde un punto inicial sorteado con
`seed`, proyectando fuera de cada uno los anteriores. Las coordenadas de un punto son sus entradas
en esos vectores propios escaladas por las raíces cuadradas de sus valores propios, redondeadas a 6
decimales.

**Reproducibilidad.** Los mismos vectores, parámetros, `seed` y `runtime` dan las mismas
coordenadas, en cualquier orden de los vectores: los sujetos se ordenan por nombre y la única
aleatoriedad es el flujo SplitMix64 descrito en
[representatividad](#embedding-uniqueness-and-representativeness). Un vector propio solo está
definido salvo su signo, así que este se fija: la entrada de mayor magnitud (la de posición más baja
en caso de empate) es positiva. Cuando no se muestrea nada, `seed` solo elige el inicio de la
iteración, y un resultado con `converged` en true no depende de él: otras semillas no movieron
ningún punto en 1e-4 en la evaluación. Cuando dos varianzas principales vecinas son iguales o casi
(un polígono regular de vectores, tres vectores ortogonales), un eje solo está definido salvo una
rotación dentro de ese plano, y el punto inicial la decide; entonces `converged` es false (ver más
abajo). `runtime` registra la versión de VisionSet, la versión de Python y una cadena `algorithm`
que cambia siempre que la aritmética pueda mover una coordenada; solo se comparan reportes
que coincidan en las tres.

**UMAP no se incluye.** El issue pedía evaluar un UMAP con semilla como método no lineal opcional.
No se ofrece: necesita una dependencia (`umap-learn` arrastra numba y scikit-learn) y este proyecto
no añade ninguna sin una decisión, y un método no lineal necesitaría su propia evidencia de
reproducibilidad (los resultados de UMAP dependen de las versiones de las bibliotecas y de BLAS, y
las ejecuciones paralelas solo son reproducibles con semilla si se ejecutan en un solo hilo).
`method` es un enum para poder añadir un segundo valor sin cambiar el contrato; `runtime` registraría
entonces también la versión de esa biblioteca. Hasta entonces, un gráfico muestra las dos direcciones
lineales de mayor varianza, no una variedad.

### Qué vectores se proyectan

`current`, `stale`, `unusable` y `missing` significan lo mismo que en los
[subconjuntos de embeddings](#which-vectors-are-chosen-among): solo se proyectan vectores vigentes de
un mismo tipo, uno desactualizado se cuenta y nunca se proyecta, y `missing` cuenta los miembros que
no tienen un vector vigente con el modelo.

**Muestreo acotado.** Se compara cada par de vectores, así que una llamada proyecta como máximo
`limit` vectores (como máximo 500). Si hay más vigentes, primero se extrae una muestra con
semilla de sus descriptores, y solo se leen los vectores de la muestra. Para los vectores de región,
cada clase recibe primero `min_per_class` de sus miembros (todos si tiene menos), sorteados con la
semilla, para que una clase rara sobreviva; el resto de `limit` se llena luego de forma uniforme con
cualquier vector aún no sorteado.

**Más clases que `limit`.** Cuando `min_per_class` queda en su valor predeterminado y los mínimos de
las clases no caben todos en `limit` (más clases que vectores que la llamada puede proyectar), el
mínimo se garantiza a un subconjunto de clases con semilla, sorteadas en un orden con semilla y
tomadas mientras quepan, y las demás clases se muestrean como todo lo demás. `guaranteed_classes`
dice cuántas clases recibieron su mínimo, de las `classes` listadas. Un `min_per_class` indicado
explícitamente que no quepa se rechaza con `INVALID_PROJECTION_PARAMETERS` y los números, y el
mensaje sugiere un `limit` mayor solo mientras sea posible. Los vectores de imagen completa no
tienen clase, así que `min_per_class` con `kind=asset` se rechaza, y se lee como null. `current`
cuenta los vectores vigentes, `sampled` cuántos se sortearon, `unusable` los de estos que no se
pueden comparar (un vector cero, o uno de una dimensión distinta a la de la mayoría) y `compared`
los puntos proyectados. El sorteo ocurre antes de comprobar la comparabilidad, así que `compared`
puede quedar por debajo de `limit` y una clase puede tener menos puntos que su mínimo, incluso
ninguno: en `classes`, `members` cuenta los vectores vigentes de la clase y `projected` los que son
puntos.

**Una proyección desactualizada se identifica.** `digest` es un SHA-256 de los sujetos comparados,
ordenados, cada uno nombrado por su activo, anotación y clave de embedding y, en los vectores de
región, su clase; una clave contiene el modelo y el contenido (o, para una región, la geometría y la
regla de extracción), así que un vector regenerado, editado o reemplazado lo cambia, igual que
reetiquetar una región. Un cliente con una proyección anterior la pide de nuevo y compara `digest`,
`parameters` y `runtime`: si los tres son iguales, las coordenadas son las mismas, y un `digest`
distinto significa que el gráfico ya no muestra el dataset. Cambiar un vector fuera de la muestra no
cambia `digest`, y una muestra que es el dataset completo está tan desactualizada como el dataset.

### Calidad de una proyección

`quality` se calcula de forma exacta sobre la muestra y contiene:

- `trustworthiness` en `k` (5 de forma predeterminada), de Venna y Kaski: 1 menos la proporción,
  ponderada por posición, de puntos que entraron en los `k` vecinos más cercanos de un punto en el
  plano sin estar entre sus `k` más cercanos en los vectores. 1 es un plano que conservó todos los
  vecindarios; la puntuación de una disposición aleatoria es de unos 0.5. Los empates en
  ambos espacios favorecen al nombre de sujeto menor. Necesita `2k + 1` puntos: un `limit` menor
  se rechaza con `INVALID_PROJECTION_PARAMETERS`, y menos vectores comparables que eso dejan el
  estado en `not_enough_vectors`.
- `explained_variance_ratio`, la proporción de la varianza de los vectores que contiene cada uno de
  los dos componentes. Su suma es cuánto de los datos puede contener la imagen como máximo.
- `converged`, false cuando la iteración de potencias se detuvo en su tope (ruido isotrópico), o
  cuando las varianzas del primer y segundo componente, o del segundo y tercero, difieren en menos de
  una parte en un millón, así que el plano o un eje no es único. Las coordenadas son entonces
  deterministas para la semilla pero dependen de ella, y la varianza explicada es baja o los ejes son
  arbitrarios.

### Cuando no se proyecta nada

`status` es `projected` o `not_enough_vectors`, con un `reason`: menos vectores comparables que
`2k + 1`, o vectores que una vez normalizados apuntan todos en la misma dirección, así que ninguna
dirección tiene varianza. No existe `too_many_vectors`: si hay más vectores que `limit`, se
muestrean.

| Parámetro | Predeterminado | Rango |
| --- | --- | --- |
| `method` | `pca` | `pca` |
| `limit` | 500 | 3 a 500; al menos `2k + 1` |
| `k` | 5 | 1 a 50 |
| `seed` | 0 | 0 a 2147483647 |
| `min_per_class` | 1 para `region`, ninguno para `asset` | 0 a 500 |

Un valor fuera de rango, o un `limit` menor que `2k + 1`, se rechaza con
`INVALID_PROJECTION_PARAMETERS` (422; código de salida 1 en la CLI) antes de leer ningún vector.

### Qué contiene el reporte

`version` (actualmente 1), `evidence_version`, `subject_id`, `model`, `kind`, `extraction`,
`parameters` (con el mínimo de clase resuelto), `read_only` (siempre true), `note`, `status`,
`reason`, `current`, `sampled`, `stale`, `unusable`, `compared`, `missing`, `digest`, `runtime`,
`points`, `classes`, `guaranteed_classes` y `quality`. Cada punto tiene `asset_id`, `annotation_id`,
`occurrence_id`, `key`, `label_class` (null para vectores de imagen completa), `x` e `y`, en orden de
nombre de sujeto. `classes` lista cada clase de los vectores de región vigentes con sus
`members` y cuántos están `projected`. El reporte no lleva hora. Añadir un campo no cambia
`version`; eliminar, renombrar o cambiar el significado de un campo, una puntuación o un estado sí.

### Límites

- **El navegador solo dibuja los valores predeterminados.** Su [mapa de
  embeddings](analytics.md#the-embedding-map) permite elegir imágenes completas o etiquetas y ningún
  otro parámetro, y no hay mapa para una release.
- **PCA es lineal.** Muestra las direcciones de mayor varianza; los clústeres que difieren en otras
  direcciones se superponen, y con embeddings reales los dos componentes suelen contener una parte
  pequeña de la varianza (consulta `explained_variance_ratio`). No se incluye ningún método no
  lineal; ver más arriba.
- **Un plano no es una similitud** y los vecindarios solo se conservan en la medida que indica
  `trustworthiness`. Lee esa puntuación antes de ver un clúster en un gráfico.
- **El sorteo precede a la comprobación de comparabilidad.** Un vector sorteado que resulte
  inutilizable no se reemplaza, así que `compared` puede quedar por debajo de `limit`, y una clase
  con mínimo garantizado puede terminar con menos puntos que ese mínimo, o ninguno (`projected` en
  `classes`).
- **Una muestra es una muestra.** Por encima de `limit` vectores, un gráfico muestra un subconjunto
  con semilla que conserva el mínimo de cada clase de región y por lo demás es uniforme; una clase
  grande queda reducida, así que los conteos del gráfico no son los del dataset.
- **Ningún valor predeterminado está calibrado** y solo se evaluaron con datos sintéticos (consulta
  el [protocolo de evaluación](#evaluation-protocol)), no con embeddings reales.
- **Como máximo 500 vectores por llamada.** Dominan las distancias por pares: 500 vectores de 768
  dimensiones tardan unos 4 segundos en una laptop incluso en el peor caso, en que la iteración de
  potencias llega a su tope, sin contar su lectura, y unos 20 MiB además de los vectores.
- **El signo y la rotación del plano son convenciones**, fijadas para que los reportes sean
  comparables; no interpretes un eje como un significado.

## Fuga entre particiones

El reporte de fuga entre particiones lista, para una release publicada con una receta de partición,
los **pares de activos en dos particiones distintas que pueden ser una sola muestra**. La receta
mantiene los bytes idénticos en una misma partición, y una receta agrupada mantiene junto una
etiqueta de grupo o un bloque de secuencia, pero nada mantiene juntos los fotogramas vecinos de una
secuencia, una misma escena o dos imágenes casi idénticas. El reporte es de solo lectura, aparte del
de calidad y del [reporte de partición](releases.md#what-the-cut-came-to): no ejecuta ningún modelo,
no lee pesos y no reasigna, elimina ni mueve nada. Un hallazgo es evidencia para que la revise una
persona.

```python
from visionset.kernel.domain import AnalyticsScopeKind, AnalyticsScopeRef, SplitLeakageQuery

scope = AnalyticsScopeRef(kind=AnalyticsScopeKind.RELEASE, id=release.id)
report = quality.assess_split_leakage(project.id, SplitLeakageQuery(scope=scope), model)
```

| Interfaz | Llamada |
| --- | --- |
| SDK | `QualityService.assess_split_leakage(project_id, SplitLeakageQuery, model=None)` |
| REST | ninguna: un [límite previsto](surfaces.md#intended-limits) |
| CLI | `visionset release split-leakage TAG -p PROJECT [--threshold F] [--candidates N] [--limit N] [--evidence KIND ...] [--json]` |
| MCP | `find_split_leakage(project, tag, threshold?, candidates?, limit?, evidence?)` |

El SDK compara los vectores del `EmbeddingModel` que recibe, o ninguno cuando se omite `model`; la
CLI y MCP comparan los del modelo SigLIP 2 curado. Cada interfaz valida primero los controles
(`VALIDATION_ERROR`), luego el proyecto y la release. Un ámbito de dataset no tiene particiones y es
`NO_SPLIT_RECIPE`, igual que una release publicada sin receta.

### La evidencia y qué pares se listan

Un hallazgo es un par de activos en dos particiones distintas, con cada tipo de evidencia que
presenta, la más fuerte primero:

| Evidencia | Los dos activos |
| --- | --- |
| `exact_identity` | tienen el mismo digest de contenido. La receta mantiene los bytes idénticos en una partición, así que es una comprobación de consistencia: solo se activa con un manifiesto falsificado o corrupto |
| `shared_sequence` | aparecen en una misma secuencia (una fuente de secuencia de imágenes o nubes de puntos, o el clip del que los cortó una importación de video), o llevan una misma etiqueta de grupo. [Dónde se leen las posiciones de clip](#where-the-clip-positions-are-read) dice cuándo |
| `near_duplicate` | tienen vectores de imagen vigentes del modelo cuyo coseno es al menos `threshold` |

Listar todos los pares de una secuencia larga repartida entre particiones sepultaría el reporte, así
que se listan: cada par de bytes idénticos entre particiones; cada par de **posiciones ocupadas
contiguas** de una secuencia cuyos activos estén en particiones distintas (la misma definición de
vecino que `sequence_boundaries` del reporte de partición, aunque aquí un par que dos secuencias
comparten se lista una vez); para cada etiqueta de grupo presente en dos particiones, un par por
cada par de particiones, formado por el activo de menor ID de cada una; y cada par entre particiones
que el índice vectorial exacto recupere al menos en el umbral. **Dos activos de una misma partición
nunca son un hallazgo**, compartan lo que compartan.

Los casi duplicados reutilizan la recuperación de [casi duplicados](#near-duplicates): cada vector
de imagen vigente recupera sus `candidates` más cercanos **entre los vectores de las otras
particiones**, así que los vecinos de la misma partición nunca consumen el límite, y cada puntuación
es la aritmética del propio índice. Los bytes idénticos comparten un vector, nombrado por el menor
ID de activo que los contiene, en la partición de ese activo. Un par listado cuyas dos imágenes
tengan un vector lleva su coseno como `similarity`, alcance o no el umbral, así que un fotograma
adyacente que también es casi duplicado dice ambas cosas.

| Control | Significado |
| --- | --- |
| ámbito | una release con receta de partición (`TAG` en la CLI, `tag` en MCP) |
| `threshold` | de 0.5 a 1, 0.95 predeterminado: el coseno más bajo de un par cercano, inclusive |
| `candidates` | de 1 a 50, 10 predeterminado: cuántos vectores más cercanos de las otras particiones recupera cada vector |
| `limit` | de 1 a 200, 50 predeterminado: el máximo de hallazgos listados |
| `evidence` | los tipos de los que un hallazgo listado debe tener al menos uno (`--evidence`, repetible, en la CLI); los tres de forma predeterminada |

### Dónde se leen las posiciones de clip

| Release | Secuencias de imágenes y nubes de puntos, etiquetas de grupo | Posiciones en clips de video |
| --- | --- | --- |
| receta de secuencia (versión de manifiesto 15 y posteriores) | el manifiesto | el manifiesto |
| cualquier otra receta, cualquier versión de manifiesto | el manifiesto | las apariciones de fotogramas del workspace, al calcular el reporte |

La lectura del workspace no es parte de la release: puede cambiar si después se importa un clip
que comparte esos fotogramas.

### Qué contiene un reporte de fuga

`version` (actualmente 2), `scope`, `assets` (los activos de la release en una partición),
`threshold`, `candidates`, `evidence` (el filtro aplicado), y después:

| Campo | Significado |
| --- | --- |
| `near_duplicate_status` | `computed`; `model_absent` (no se dio modelo); `no_vectors` (ninguna imagen de la release tiene un vector vigente del modelo); o `too_many_vectors` (más de 1,000, así que no se leyó ninguno). Cualquier valor distinto de `computed` significa que ningún par se juzgó por sus vectores, y la falta de hallazgos `near_duplicate` no dice nada sobre los casi duplicados |
| `shared_sequence_status` | de dónde salieron las posiciones de clip: `manifest` (congeladas por una receta de secuencia); `workspace` (leídas ahora); o `not_determinable` (no se hallaron las posiciones de al menos un activo, así que un `shared_sequence_total` bajo o cero no descarta clips compartidos) |
| `unplaced` | activos en una partición que el workspace ya no contiene, o que se extrajeron de una fuente de video y no tienen posición registrada; 0 con `manifest` |
| `model`, `identity` | el modelo comparado y la identidad del índice del que salieron los candidatos; null cuando no se construyó ninguno |
| `vectors`, `unembedded`, `saturated` | vectores vigentes comparados (0 salvo que `near_duplicate_status` sea `computed`), imágenes sin vector, y vectores cuyo último candidato recuperado aún alcanzaba el umbral, como en los [casi duplicados](#what-a-report-carries) |
| `findings` | cada uno con `split_pair` (orden `train`, `val`, `test`), `left` y `right` (`asset_id`, `fold`, `content_hash`; a la izquierda la partición anterior), `evidence`, `similarity` (null cuando alguna imagen no tiene vector), `sequence` (`source_id` y las `left_position` y `right_position` más cercanas que comparten) y `group_label` |
| `findings_total` | los hallazgos que `evidence` admite, antes de `limit` |
| `exact_identity_total`, `shared_sequence_total`, `near_duplicate_total` | cada hallazgo con ese tipo de evidencia, admita lo que admita `evidence` |
| `truncated` | los hallazgos se cortaron en `limit`; los totales son exactos |

**Orden.** La evidencia más fuerte primero (`exact_identity`, luego `shared_sequence`, luego
`near_duplicate`), después `similarity` descendente con los pares sin puntuación al final, después el
par de particiones y por último los ID de activo izquierdo y derecho. Una misma release, unos mismos
vectores almacenados y una misma consulta dan un mismo reporte. No hay páginas, y una secuencia
larga repartida entre particiones puede empujar cada hallazgo solo `near_duplicate` más allá del
mayor `limit`: cuando `near_duplicate_total` supere los casi duplicados listados, consulta de nuevo
con `evidence` en `near_duplicate` únicamente. Una release de 400 fotogramas que alternan entre dos
particiones da 399 hallazgos de secuencia, y un par casi duplicado aislado junto a ella solo aparece
así.

### Evaluación de la fuga entre particiones

`scripts/eval_split_leakage.py` mide la precisión y el recall de pares sobre fugas y parecidos
sintéticos etiquetados. Cada escena con semilla (dibujada como en la
[evaluación de casi duplicados](#evaluating-near-duplicates)) da un clip de cuatro fotogramas de un
paneo lento, importado como una secuencia de imágenes, y tres imágenes sueltas: un `crop` y un
`reencode` del fotograma 0, fugas sin secuencia, y un `sibling`, un parecido legítimo que es
otra escena. El dataset se publica con receta **sin agrupar** 0.6/0.2/0.2, así que los fotogramas
de cada clip se dispersan entre particiones. Solo se juzgan pares en dos particiones distintas: una
fuga son dos imágenes de una escena, sin que ninguna sea su hermana; un negativo difícil empareja una
imagen de una escena con su hermana; cualquier otro par es un negativo fácil. Un par predicho es
cualquier hallazgo. Como una secuencia lista sus posiciones contiguas, no cada par de ella, el script
también reporta el **recall de activos**: la proporción de imágenes con fuga nombradas por al menos
un hallazgo verdadero.

Medido el 2026-12-17, 16 escenas (112 imágenes: train 67, val 23, test 22), `candidates` 10, en una
máquina Linux (Intel Core i7-12700K, 20 CPU lógicas), Python 3.13, solo CPU. Sin modelo
(`--embedder none`), en todos los umbrales:

| Precisión | Recall | Recall de activos | FP difícil | FP fácil | frame~frame | crop~frame | frame~reencode |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1.0 | 0.215 | 0.489 | 0/51 | 0/3340 | 0.519 | 0.0 | 0.0 |

Con la línea base de píxeles sin modelo (`--embedder pixels`, que vive en el script de casi
duplicados y no en el kernel):

| Umbral | Precisión | Recall | Recall de activos | FP difícil | FP fácil | frame~frame | crop~frame | frame~reencode |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.85 | 0.94 | 0.723 | 0.911 | 2/51 | 4/3340 | 0.907 | 0.429 | 0.839 |
| 0.90 | 1.0 | 0.677 | 0.889 | 0/51 | 0/3340 | 0.870 | 0.343 | 0.839 |
| 0.95 | 1.0 | 0.485 | 0.744 | 0/51 | 0/3340 | 0.667 | 0.114 | 0.710 |
| 0.99 | 1.0 | 0.285 | 0.600 | 0/51 | 0/3340 | 0.519 | 0.0 | 0.290 |

Con SigLIP 2 (`google/siglip2-base-patch16-224`), los reportes en 0.85, 0.90 y 0.95 contenían 803,
796 y 335 hallazgos y se cortaron en 200, así que no se puntuaron:

| Umbral | Precisión | Recall | Recall de activos | FP difícil | FP fácil | frame~frame | crop~frame | frame~reencode |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.97 | 0.824 | 0.646 | 0.822 | 14/51 | 4/3340 | 1.0 | 0.857 | 0.0 |
| 0.99 | 1.0 | 0.338 | 0.622 | 0/51 | 0/3340 | 0.815 | 0.0 | 0.0 |

**Método elegido.** La evidencia de secuencia y grupo es exacta y compara posiciones y etiquetas
registradas ([dónde se leen](#where-the-clip-positions-are-read)), así que no da ningún falso
positivo en este conjunto; su recall de pares está acotado porque solo lista vecinos. Los casi
duplicados reutilizan la recuperación de casi duplicados con repuntuación exacta y el umbral
predeterminado compartido de 0.95, restringida a las otras particiones, en lugar de un método nuevo.
Qué dicen y qué no estos números: sin modelo, solo se detectan clips, y se pierden recortes y
recodificaciones; una comparación de vectores los añade a un costo en parecidos que depende del
método y del umbral, y SigLIP 2 puntúa las figuras sintéticas planas tan parecidas que su rango útil
en este conjunto empieza cerca de 0.97. **Ningún umbral de aquí está calibrado para imágenes
reales**, y no se midieron datos reales: elige el umbral con pares etiquetados de tus datos.
Cada reporte tardó menos de 0.2 s con 112 vectores.

### Límites de la fuga entre particiones

- **Solo una release con receta de partición.** No hay particiones en otro lugar; un dataset se
  rechaza.
- **Solo imágenes, solo por vectores almacenados.** No se comparan regiones; no se generan
  embeddings, y una imagen sin vector vigente se cuenta en `unembedded`. Con más de 1,000 vectores no
  se lee ninguno, y `near_duplicate_status` lo dice, mientras la evidencia del manifiesto se sigue
  reportando.
- **Vecinos, no cada par.** Una secuencia repartida entre particiones se reporta en sus fronteras;
  los fotogramas más alejados en dos particiones quedan implícitos, no listados. Una etiqueta de
  grupo se reporta una vez por par de particiones.
- **La release tal como se congeló, salvo los clips de video.** Las secuencias de imágenes y nubes de
  puntos y las etiquetas de grupo son las del manifiesto. Las posiciones en clips de video son las
  del workspace, salvo que las haya congelado una receta de secuencia
  ([dónde se leen](#where-the-clip-positions-are-read)). Una etiqueta de grupo es la declaración de
  quien importa, y los fotogramas importados como imágenes fijas no llevan secuencia.
- **Nada actúa sobre él.** Ninguna partición cambia y nada se elimina; publica otra release con otra
  receta (`--group-by sequence` o `group_label`) para cambiar el corte.

## Protocolo de evaluación

Los diagnósticos se evaluaron con datos sintéticos deterministas con etiquetas conocidas, con sus
valores predeterminados documentados. Las pruebas del kernel reconstruyen los datos, recalculan cada
número de abajo y fallan cuando alguno deja de coincidir con esta página
(`tests/kernel/test_quality_signal_evaluation.py`,
`tests/kernel/test_representativeness_evaluation.py` y `tests/kernel/test_subset_evaluation.py`).

### Valores atípicos de embeddings

**Datos.** Vectores de 32 dimensiones alrededor de direcciones unitarias aleatorias, para cada una de
las semillas 1, 2 y 3: cuatro escenas comunes de 60 miembros alrededor de direcciones aleatorias, con
dispersiones gaussianas por coordenada de 0.01, 0.03, 0.08 y 0.15 (de compacta a difusa); tres
escenas raras pero legítimas de 8 miembros con dispersión 0.02; 6 valores atípicos **globales**, cada
uno una dirección aleatoria; y 6 atípicos **locales**, cada uno un paso de 0.35 en una dirección
aleatoria desde el centro de una de las dos escenas más compactas. Solo los atípicos globales y
locales son positivos. **Método.** Cada método con sus valores predeterminados (`k=5`, `max_lof=1.5`
o `max_knn_distance=0.5`); la precisión son los atípicos marcados sobre todo lo marcado, el recall
los atípicos marcados sobre todos los atípicos, sumados en las tres semillas.

| Método | Parámetros | Globales hallados | Locales hallados | Marcas falsas | Precisión | Recall |
| --- | --- | --- | --- | --- | --- | --- |
| `lof` | k=5, max_lof=1.5 | 18 de 18 | 18 de 18 | 1 | 0.97 | 1.00 |
| `knn` | k=5, max_knn_distance=0.5 | 18 de 18 | 0 de 18 | 0 | 1.00 | 0.50 |

Ninguno de los métodos marcó miembros de escenas raras. `knn` halla todos los atípicos globales y
pierde todos los locales: un paso que queda lejos de una escena compacta sigue estando cerca en
términos absolutos, y cualquier umbral lo bastante bajo para detectarlo marca miembros de la escena
difusa. Por eso `lof` es el predeterminado. La única marca falsa de `lof` es un miembro de una escena
común.

**Escenas raras más pequeñas que `k`.** Los mismos datos con escenas raras de 3 miembros en lugar
de 8:

| Método | Miembros de escenas raras marcados |
| --- | --- |
| `lof` | 18 de 27 |
| `knn` | 0 de 27 |

Para `lof`, una escena legítima con menos de `k` miembros parece un clúster de atípicos, por lo que
un atípico es una señal para que una persona la vea y nunca una razón para eliminar nada.

### Unicidad y representatividad

El issue del reporte pedía comparar k-means con semilla con una alternativa basada en densidad si se
justificaba. **Datos.** Para cada una de las semillas 1, 2 y 3, vectores de 32 dimensiones alrededor
de cuatro direcciones unitarias aleatorias: escenas de 60, 60, 40 y 8 miembros con dispersiones
gaussianas por coordenada de 0.02, 0.05, 0.08 y 0.02, siendo la última la minoritaria. **Métodos.**
Los *medoides de k-means con semilla* son el reporte incluido con `clusters` como se indica y la
semilla predeterminada. Los *picos de densidad* son una alternativa deliberadamente simple: la
densidad de un vector es el número de vectores dentro de `coverage_radius`, su separación la
distancia al vector más denso más cercano, y los picos son los vectores con mayor producto de
densidad y separación, sin ajuste. Cada uno elige tantos representantes como `clusters`. Una escena
se acierta cuando un representante es uno de sus miembros, y la cobertura es la proporción de todos
los vectores a menos de `coverage_radius` (0.3) de un representante.

| Método | Representantes | Escenas acertadas | Escena minoritaria acertada | Cobertura |
| --- | --- | --- | --- | --- |
| medoides de k-means con semilla | 4 | 12 de 12 | 3 de 3 | 1.00 |
| picos de densidad | 4 | 9 de 12 | 0 de 3 | 0.95 |
| medoides de k-means con semilla | 3 | 9 de 12 | 0 de 3 | 0.95 |
| picos de densidad | 3 | 9 de 12 | 0 de 3 | 0.95 |

Con el número correcto de representantes, los medoides de k-means llegaron a todas las escenas,
incluida la minoritaria, y los picos de densidad sin ajustar pusieron varios picos en las escenas
densas y ninguno en la minoritaria. Con uno menos, ambos perdieron la minoritaria. Por eso el
reporte agrupa con k-means: reparte los representantes por los datos en lugar de amontonarlos en las
partes más densas. El precio es el que nombran los límites anteriores: hay que elegir el número, se
asumen clústeres esféricos y la partición en clústeres depende de la semilla. La comparación es
sintética y la alternativa no se ajustó, así que solo justifica la elección para este conjunto.

### Subconjuntos diversos

El issue de la vista previa pedía comparar el k-center voraz con semilla y la cobertura por
ubicación de instalaciones con el muestreo aleatorio y estratificado con semilla. **Datos.** Para
cada una de las semillas 1, 2 y 3, vectores de 32 dimensiones alrededor de cuatro direcciones
unitarias aleatorias, cada una una clase: `road`, 60 miembros con dispersión gaussiana por coordenada
de 0.02; `car`, 60 con 0.05; `tree`, 40 con 0.08; y `sign`, 8 con 0.02, la rara. **Métodos.** El
reporte incluido con el presupuesto dado sobre vectores de región, con el mínimo de clase
predeterminado de 1 y la semilla de la escena como semilla del subconjunto, para `kcenter` y
`facility`, y sus propias líneas base `random` y `stratified` del mismo tamaño, así que cada línea
base es la media de tres muestras distintas. Radio de cobertura, distancia media y
redundancia son medias de las tres semillas; las clases son el total, sobre las semillas, de las
clases con alguna elección, de las cuatro por semilla.

| Presupuesto | Método | Radio de cobertura | Distancia media | Clases | Redundancia |
| --- | --- | --- | --- | --- | --- |
| 4 | kcenter | 0.26 | 0.075 | 12 de 12 | 0.00 |
| 4 | facility | 0.20 | 0.059 | 12 de 12 | 0.00 |
| 4 | random | 0.94 | 0.247 | 8 de 12 | 0.00 |
| 4 | stratified | 0.87 | 0.103 | 9 de 12 | 0.50 |
| 8 | kcenter | 0.19 | 0.062 | 12 de 12 | 0.00 |
| 8 | facility | 0.18 | 0.046 | 12 de 12 | 0.33 |
| 8 | random | 0.64 | 0.082 | 10 de 12 | 0.50 |
| 8 | stratified | 0.85 | 0.095 | 9 de 12 | 0.75 |
| 16 | kcenter | 0.15 | 0.051 | 12 de 12 | 0.00 |
| 16 | facility | 0.14 | 0.038 | 12 de 12 | 0.50 |
| 16 | random | 0.42 | 0.062 | 11 de 12 | 0.71 |
| 16 | stratified | 0.19 | 0.048 | 12 de 12 | 0.69 |

Ambos métodos llegan a todas las clases con cualquier presupuesto, lo que garantiza el mínimo de
clase predeterminado, mientras que el muestreo aleatorio deja clases sin elecciones hasta que el
presupuesto es 16 (un radio de cobertura cercano a 0.9 es una escena sin representar) y el muestreo
estratificado lo hace hasta que el presupuesto alcanza para dar una parte a cada clase. El muestreo
aleatorio se acerca a la cobertura media de la selección al crecer el presupuesto, pero no a su
radio, que es el peor caso entre las escenas. La ubicación de instalaciones tiene siempre el menor
radio de cobertura y distancia media; k-center no tiene nada de redundancia aquí, porque el
recorrido del más lejano primero reparte sus elecciones, y la ubicación de instalaciones amontona
varias en las escenas densas y compactas. Por eso `kcenter` es el predeterminado: la vista previa es
para revisar un conjunto diverso, así que un conjunto sin casi duplicados que nunca deja fuera una
escena gana frente a una media algo más ajustada. La ubicación de instalaciones sirve cuando
importan más las distancias al vector típico.

**Sensibilidad a los atípicos.** Las mismas escenas con 4 vectores más por semilla, cada uno una
dirección aleatoria, vectores de imagen completa, un presupuesto de 5, y el número de los 12 atípicos
inyectados entre las elecciones:

| Método | Atípicos elegidos |
| --- | --- |
| kcenter | 5 de 12 |
| facility | 2 de 12 |
| random | 0 de 12 |

K-center pone cerca de un tercio de sus elecciones en vectores que no se parecen a nada, porque el
recorrido del más lejano primero llega antes a ellos; la ubicación de instalaciones gasta el
presupuesto sobre todo en las escenas. Es el límite nombrado antes, y la razón de que la vista
previa sea para que la lea una persona.

**Tiempo y memoria.** 500 vectores de 768 dimensiones, 8 clases, un presupuesto de 250,
medido una vez en una laptop: unos 3 segundos con cualquiera de los métodos, casi todo en las
distancias por pares, y un presupuesto de 50 o de 500 lo cambió en menos de un segundo; unos 17 MiB
de asignaciones además de los vectores (el pico del proceso fue de cerca de 130 MiB, incluida la
entrada generada). La prueba solo verifica un techo holgado, así que una máquina lenta no la hace
fallar.

Los datos son sintéticos y los números son de estas escenas: muestran que la vista previa calcula lo
que describe esta página y que los predeterminados separan estos casos, no una
exactitud con imágenes reales.

### Proyecciones de embeddings

El issue de la proyección pedía PCA como línea base determinista, conservación de
vecindarios, y tiempo y memoria, con un muestreo que conserve las clases raras. **Datos.** Para cada
una de las semillas 1, 2 y 3, vectores de 32 dimensiones alrededor de cuatro direcciones unitarias
aleatorias, cada una una clase: `road`, 60 miembros con dispersión gaussiana por coordenada de 0.02;
`car`, 60 con 0.05; `tree`, 40 con 0.08; y `sign`, 8 con 0.02, la rara. **Método.** El reporte
incluido sobre vectores de región con `k` 5 y la semilla de la escena, con el `limit` dado; en 168 no
se muestrea nada. La disposición aleatoria es un cuadrado uniforme con semilla puntuado con la misma
trustworthiness sobre la misma muestra. Todo es la media de las tres semillas. La concordancia de
clase es la proporción de puntos cuyo centroide de clase más cercano en el plano es el de su clase.

| Límite | Proyectados | Trustworthiness | Disposición aleatoria | Varianza explicada | Concordancia de clase |
| --- | --- | --- | --- | --- | --- |
| 40 | 40 | 0.933 | 0.510 | 0.843 | 1.000 |
| 100 | 100 | 0.904 | 0.513 | 0.814 | 1.000 |
| 168 | 168 | 0.887 | 0.509 | 0.825 | 1.000 |

PCA conserva los vecindarios mucho mejor que una disposición aleatoria, que puntúa unos 0.5, y las
cuatro escenas conocidas quedan separadas en el plano. La trustworthiness baja un poco al proyectar
más puntos, y los dos componentes contienen unos cuatro quintos de la varianza de estas cuatro
escenas.

**Reproducibilidad.** La misma entrada, parámetros y semilla dan coordenadas idénticas. Sin
muestreo, la semilla solo elige el inicio de la iteración de potencias, y las semillas 1, 2 y 3 en
una escena no movieron ningún punto en 1e-4. La prueba verifica ambas cosas.

**Conservación de clases raras.** Las mismas escenas con `sign` recortada a 3 miembros, un `limit` de
30 de los 163 vectores, y semillas de la 1 a la 12:

| Mínimo por clase | Semillas que conservan la clase rara | Miembros raros conservados |
| --- | --- | --- |
| 1 | 12 de 12 | 1.25 de 3 |
| 0 | 6 de 12 | 0.58 de 3 |

Sin un mínimo de clase, la muestra es uniforme y pierde la clase rara en la mitad de las semillas;
el mínimo predeterminado la conserva en todas. El mínimo es una cota inferior, no una proporción,
así que una clase rara sigue siendo escasa.

**Tiempo y memoria.** 500 vectores de 768 dimensiones de ruido isotrópico, el peor caso
porque entonces la iteración de potencias llega a su tope de 300 pasos en ambos componentes
(`converged` es false y la trustworthiness es de cerca de 0.57), medido una vez en una laptop: unos 4
segundos, casi todo en las distancias por pares y la iteración, y unos 20 MiB de asignaciones además
de los vectores para 500 vectores de 32 dimensiones. Las pruebas solo verifican techos holgados (30
segundos y 200 MiB), así que una máquina lenta no las hace fallar.

**UMAP.** No evaluado: no se incluye, por lo dicho en [Método](#method). La comparación
pedida en el issue espera una decisión sobre dependencias.

Los datos son sintéticos y los números son de estas escenas: muestran que la proyección calcula lo
que describe esta página, no una exactitud con imágenes reales.

### Señales de imagen

**Datos.** El patrón de prueba con textura a 256 por 192 píxeles: 20 imágenes limpias (semillas 0 a
19); 4 de cada tipo (semillas 0 a 3) desenfocadas (radio gaussiano 4), oscurecidas (cada valor
dividido entre 8), aclaradas (225 más un noveno de cada valor), aplanadas (120 más un treintaidosavo
de cada valor) y con dos tercios en negro (recortadas); y 4 imágenes diminutas de 32 por 24.
**Método.** Umbrales predeterminados; para cada degradación, el recall es la proporción de sus
imágenes que generan su código esperado y la precisión la proporción de todas las imágenes que
generan ese código que tienen la degradación. La última fila cuenta cualquier código.

| Degradación | Código esperado | Generado | Precisión | Recall |
| --- | --- | --- | --- | --- |
| desenfocada | `IMAGE_BLURRY` | 4 de 4 | 0.36 | 1.00 |
| oscura | `IMAGE_UNDEREXPOSED` | 4 de 4 | 1.00 | 1.00 |
| clara | `IMAGE_OVEREXPOSED` | 4 de 4 | 1.00 | 1.00 |
| plana | `IMAGE_LOW_CONTRAST` | 4 de 4 | 0.33 | 1.00 |
| recortada | `IMAGE_CLIPPED` | 4 de 4 | 1.00 | 1.00 |
| diminuta | `IMAGE_TOO_SMALL` | 4 de 4 | 1.00 | 1.00 |
| cualquier degradación | cualquier código | 24 de 24 | 1.00 | 1.00 |

Ninguna imagen limpia generó un código. Las precisiones bajas son códigos generados juntos:
las imágenes oscurecidas, aclaradas y aplanadas también pierden contraste, y las aplanadas, algunas
aclaradas y una diminuta también se leen como desenfocadas, porque una imagen plana no tiene bordes
que medir. Un fotograma oscuro real de una conducción nocturna se mide exactamente como el patrón
oscurecido: la señal no distingue un defecto de exposición de una escena oscura.

### Lo que la evaluación no muestra

Los datos son sintéticos, así que los números dicen que el código calcula lo que describe esta página
y que los predeterminados separan estos casos; no son una exactitud medida con
imágenes o embeddings reales, cuyos vecindarios difieren según el modelo. Para medir los diagnósticos
con tus datos, sigue [Cómo evaluarlo](#evaluating-it) más arriba con atípicos o
degradaciones que inyectes tú, y conserva las etiquetas.

## Cómo encaja con la publicación y la exportación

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

Las flechas sólidas actúan; las punteadas son lecturas. El reporte está junto a los controles, no
delante de ellos.

## Qué no puede detectar el reporte

Un reporte limpio significa que no se halló ningún problema estructural ni ninguno de los problemas
de cobertura conocidos. No significa que las etiquetas sean correctas ni que el dataset sea apto
para su uso.

- **Si una etiqueta es correcta.** Una caja sobre el objeto equivocado, o la clase equivocada, es
  válida según el esquema.
- **Casi duplicados y fugas que nadie declaró.** Solo se comparan bytes idénticos, y el reporte de
  partición solo mantiene juntos los grupos declarados. El
  [reporte de casi duplicados](#near-duplicates), el
  [reporte de fuga entre particiones](#split-leakage) y las métricas
  [`diversity` y `split_leakage`](analytics.md#a-result) de analytics comparan los vectores de
  embeddings almacenados cuando se les pide.
- **Ruido e inconsistencia en las etiquetas** entre anotadores.
- **Privacidad, licencias o seguridad del contenido.**
- **Si el dataset cubre el mundo real.** Los conteos por clase muestran lo etiquetado, no lo que
  falta.
- **Los bytes en un borrador.** El ámbito borrador comprueba que el blob esté presente; solo el
  ámbito de release recalcula el hash.

## Límites

- El ámbito borrador es de mejor esfuerzo ante escrituras concurrentes. Lee en una transacción pero
  no toma el bloqueo de escritura, así que una escritura durante el reporte puede dejarlo mezclando
  dos estados. La publicación vuelve a comprobar sus propios controles bajo el bloqueo de escritura,
  así que el reporte puede estar desactualizado, pero nunca hace que se permita por error una
  publicación.
- El navegador muestra los reportes `draft` y `release` pero no uno `target`, y no lista ID de
  evidencia; un activo no tiene una dirección propia en la app a la que enlazar. La evidencia se
  obtiene con el SDK, REST, la CLI y MCP.
- El ámbito borrador lee las anotaciones de cada miembro activo por activo, como hace
  `DatasetService.stats`. Solo lee metadatos, pero no es gratis en un trunk muy grande.
- La evidencia está limitada a 20 ID por problema. `evidence_total` y `count` son exactos.
- La comprobación de violaciones del esquema usa el esquema activo del proyecto; una release no se
  vuelve a validar contra su esquema, cosa que la publicación ya hizo.
- Una release sin su blob de manifiesto se reporta solo como `MANIFEST_ALTERED`.

## Comparar predicciones con anotaciones confirmadas

`PredictionComparisonService.compare` puntúa las predicciones de un modelo frente a las etiquetas que
una persona juzgó en una tarea. Es solo del kernel: todavía no hay interfaz REST, CLI, MCP ni de
navegador. Lee un snapshot y no escribe nada (no cambia ninguna anotación, progreso ni `touched_at`)
ni ejecuta modelos, así que no se consulta la admisión de runtime. Las predicciones son
valores que quien llama ya tiene, como las propuestas que un modelo devolvió para una imagen o una
secuencia.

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

**Qué es la verdad de referencia.** Las etiquetas almacenadas de una unidad cuyo activo la tarea
registra como juzgado por una persona: `annotated`, `review_pending` o `accepted`, la [regla de
fotogramas clave](annotations.md#keyframes-a-judged-annotation-at-an-occurrence). La procedencia no
lo decide: la etiqueta de un modelo que una persona confirmó es verdad de referencia, y las
etiquetas de un activo `pre_labeled` nunca lo son. Una unidad en `unannotated`, `pre_labeled` o
`skipped`, o cuyo activo la tarea no lleva, se lista en `skipped` con su progreso; sus etiquetas
almacenadas cuentan en `skipped_annotations` y sus predicciones en `unscored_predictions`, y ninguna
entra en una puntuación. Una predicción nunca es verdad de referencia. Como en toda lectura de
progreso, un activo que ya estaba etiquetado cuando se armó el lote se abre como `annotated` sin que
nadie lo haya vuelto a mirar.

**Qué es una unidad.** Sin `source_id`, un activo que la tarea lleva, y el `unit_id` de una
predicción es el ID del activo. Con él, una aparición de fotograma de esa fuente, y `unit_id` es el
ID de la aparición: un activo mostrado en dos apariciones son dos unidades, y sus etiquetas son
verdad de referencia en cada una.

**El protocolo.** Cada entrada es explícita: `metric` (`box_iou`, `mask_iou` o `polygon_iou`; las dos
métricas de píxeles cuentan píxeles, un polígono encendido en los centros de píxel), `iou_threshold`
en (0, 1], y un `min_confidence` opcional en [0, 1]. Dentro de cada unidad:

1. Una predicción puntuada por debajo de `min_confidence`, o sin puntuación cuando este se indica,
   se lista en `below_confidence` y se deja fuera. Una puntuación igual al mínimo se conserva.
2. La geometría que la métrica no mide (cualquier cosa que no sea una caja con `box_iou`, una máscara
   con `mask_iou` o un polígono con `polygon_iou`; una caja cuya área no sea positiva o sea demasiado
   grande para sumar dos áreas en coma flotante; una máscara sin píxeles de primer plano; un polígono
   sin área o demasiado grande para rasterizarlo) se lista en `unsupported_annotations` o
   `unsupported_predictions`, nunca se empareja, nunca se aproxima y nunca es una omisión ni un falso
   positivo.
3. Las etiquetas y predicciones de la misma clase se emparejan de forma voraz por IoU descendente,
   luego ID de anotación, luego ID de predicción. Un par cuenta cuando su IoU es al menos el umbral;
   cada etiqueta y cada predicción se emparejan como máximo una vez. Son las `matches`.
4. Lo que queda se empareja igual entre clases. Son las `class_disagreements`: la geometría coincide,
   la clase no. Nunca cuentan como coincidencias.
5. Una predicción aún sin pareja es un falso positivo; una etiqueta aún sin pareja es una omisión.

**Puntuaciones.** En total y por clase, `ground_truth` son coincidencias, discrepancias y omisiones;
`predictions` son coincidencias, discrepancias y falsos positivos. Una discrepancia cuenta una vez en
la clase de su etiqueta y una vez en la de su predicción. `precision` son coincidencias sobre
predicciones, `recall` coincidencias sobre verdad de referencia, y `f1` su media armónica; cada una
es `null` cuando su denominador es cero.

**Rechazos.** `JobNotFound`; `BatchNotFound` o `WorkspaceCorrupt` cuando el lote o el grupo de
tareas de la tarea ya no existe; `SourceNotFound` para una fuente ajena al proyecto de la tarea;
`FrameOccurrenceNotFound` para una predicción que nombra una aparición que la fuente no tiene, y
`AssetNotInJob` para una que nombra un activo que la tarea no lleva. Los criterios fuera de rango, la
falta de métrica o umbral y dos predicciones con un mismo ID se rechazan al construirlos.

**Determinismo.** Las unidades salen en orden de ID de activo, o de posición de aparición; cada lista
se ordena por ID. Un mismo estado del workspace y unas mismas entradas dan un mismo reporte, sea cual
sea el orden de las predicciones. El reporte lleva `version` (actualmente 1) y ninguna hora. Se puede
comparar una tarea terminada o un lote cerrado, porque es una lectura.
