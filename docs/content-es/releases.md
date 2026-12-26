# Releases

Una release es un snapshot inmutable del [dataset](datasets.md) del proyecto. Su manifiesto
registra los medios y etiquetas exactos al publicar, el esquema que los validó y, opcionalmente,
una receta de partición. Publica otra release para recoger ediciones posteriores o cambios de miembros.

```python
from visionset.kernel.domain import SplitRecipe
from visionset.kernel.services import ProjectService, ReleaseService, WorkspaceService

with WorkspaceService.open("./road-signs") as workspace:
    releases = ReleaseService(workspace)
    dataset = ProjectService(workspace).get_dataset(project.id)

    recipe = SplitRecipe(train=0.8, val=0.1, test=0.1, seed=42)
    release = releases.publish(dataset.id, "v1.0", split=recipe)
    releases.manifest(release.id)  # the frozen inventory, read back out of the blob store
    releases.verify(release.id)  # re-read and re-hash everything it names
    releases.assignment(release.id)  # the recipe, materialized over the frozen asset set
    releases.split_report(release.id)  # what that cut came to, per fold, with its warnings
    releases.preview_split(dataset.id, recipe)  # the same report before publishing; stores nothing
    releases.list(dataset.id)  # every release of that dataset, oldest first
```

## Qué congela la publicación

| Congelado en el manifiesto | Guardado en la fila de la release |
| --- | --- |
| Cada activo del trunk, por hash de contenido, con su `uri` y dimensiones | `tag`, `manifest_hash` |
| Cada anotación de esos activos, **copiada**: geometría, atributos, procedencia | `created_at`, `visionset_version` |
| La versión activa del esquema del proyecto y sus clases | `schema_version`, `asset_count`, `annotation_count`: caché de lectura |
| La receta de partición, si la hay | La receta de partición: caché de lectura, desde la versión 13 del manifiesto |
| Los activos miembros que cubrió el consentimiento, si se necesitó `allow_unreviewed` | `unreviewed_asset_count`: caché de lectura, 0 sin consentimiento |
| El mapa de profundidad de un activo, por el hash de contenido de sus muestras, con su `origin`, si lo tiene | - |
| Los activos cuyo mapa de profundidad estimado dejó fuera `exclude_estimated_depth` | `excluded_estimated_depth_count`: caché de lectura, 0 si no se dejó ninguno |

Una release con profundidad declara el `origin` de cada mapa. Publicar con `exclude_estimated_depth`
(CLI `--exclude-estimated-depth`) conserva todos los activos pero omite cada mapa estimado, así que
un dataset que solo deba tener profundidad medida puede publicarse y exportarse así; la release
declara cuántos omitió en `excluded_estimated_depth_count`, y una exportación no escribe ningún
mapa que la release no contenga. Es una opción de publicación, no un consentimiento de exportación:
lo que se exporta es la release.

Una release toma el trunk tal como está al ejecutar `publish`. La publicación se rechaza con 409
`RELEASE_HAS_UNREVIEWED_WORK` mientras un lote abierto tenga trabajo guardado sobre un activo
miembro, salvo que quien llama consienta (`allow_unreviewed`, CLI `--allow-unreviewed`); la regla,
el remedio y el efecto del consentimiento están en
[qué ve una release del trunk](datasets.md#what-a-release-sees-of-the-trunk). Con consentimiento,
se incluyen las etiquetas que un lote abierto guardó pero nadie revisó; el manifiesto nombra esos
miembros en `unreviewed_consent` (versión 14 del manifiesto). Un miembro que tenía etiquetas al
empezar un lote abierto y ahora no tiene ninguna nunca se incluye así: la publicación se rechaza
con 409 `RELEASE_HAS_DELETED_LABELS`, haya o no consentimiento, porque una lista de etiquetas vacía
se leería como un negativo revisado
([un miembro vaciado con trabajo abierto](datasets.md#a-member-emptied-under-open-work)).
Un negativo genuino, vaciado de nuevo en un lote abierto, empezó sin etiquetas y se publica como
tal. Un activo revisado como vacío es un miembro sin etiquetas y se exporta como negativo si el
formato puede expresarlo; un activo `skipped` o `pre_labeled` nunca se promueve al trunk. La
excepción es un activo ya promovido: si una corrección posterior lo marca `pre_labeled` o
`skipped`, sigue siendo miembro y se publica con las etiquetas que tenga, porque la promoción solo
añade y nada quita (ver el control de lotes abiertos arriba).

Retirar después un activo del trunk al curarlo, volver a etiquetarlo en un lote posterior o crear
una nueva versión del esquema no cambia **nada** del manifiesto. Las etiquetas son copias, no
referencias.

## Por qué dos publicaciones coinciden byte por byte

Nada propio del momento, la máquina o la identidad entra en el documento: ni marca de tiempo, ni
tag, ni ID de release. Por eso

```python
first = releases.publish(dataset.id, "v1")
second = releases.publish(dataset.id, "v2")  # nothing changed in between
assert first.manifest_hash == second.manifest_hash
```

se cumple por diseño, no porque el servicio lo organice. Tiene dos consecuencias:

- El hash del manifiesto es una huella real. Dos releases con el mismo hash contienen los mismos
  activos y etiquetas, quienquiera que las publicara y cuando fuera.
- Comparten **un blob**. El almacén se direcciona por contenido, así que el segundo `put` no hace
  nada. Vale para el mismo contenido con la misma receta de partición: la receta es parte del
  documento desde la versión 13 del manifiesto, así que dos releases de un dataset con dos recetas
  son dos documentos.

El orden es canónico, no histórico: los activos se ordenan por hash de contenido y luego por ID, y
las etiquetas de un activo, por ID. El modelo `Manifest` lo aplica él mismo al construirse: una
regla de la que depende el artefacto pertenece al artefacto, no a los hábitos de quien lo
construya. En qué lote llegó un activo, y qué día, nunca debe llegar a los bytes.

`Manifest.classes` es la única colección que *no* se ordena. El orden de clases de un esquema lo
decide su autor (determina cómo las lista una interfaz de etiquetado), así que es parte del
contrato congelado.

**El hash del manifiesto identifica un snapshot, no universalmente un contenido.**
`ManifestAsset.uri` es una ruta local del workspace, que se conserva porque un exportador nombra
sus archivos de salida a partir de ella. Las mismas imágenes importadas en otra máquina producen
un manifiesto distinto.

### La versión de formato del manifiesto

`manifest_version` nombra la forma del documento, independiente del formato de la base de datos del
workspace y de la versión del paquete. Un build escribe la **versión más baja que pueda expresar
la release**: **3** para una release de imágenes sin etiquetas 3D, **4** para una que tenga alguna,
**5** si tiene un activo de nube de puntos, **6** un activo con etiqueta de grupo, **7** una
anotación que un track observa, **8** una caja rotada (`obb`), **9** un activo de una fuente de
secuencia de imágenes o una observación de momento desconocido, **10** una `mask`, **11** un
activo de una secuencia de nubes de puntos o un track que observa un escaneo, **12** una etiqueta
`keypoints` o clases con especificación de puntos clave, **13** una publicada con receta de
partición, **14** si al publicar se consintió trabajo sin revisar, **15** una publicada con una
receta que [corta secuencias](#keeping-a-sequences-neighbours-apart), **16** si tenía un activo con
mapa de profundidad antes de registrarse los orígenes, **17** si tiene ahora un mapa de
profundidad o dejó fuera uno estimado, y **18** si sus clases designan los
[atributos de una región de texto](schemas.md#text-regions).

| Versión | Desde | Qué cambió |
| --- | --- | --- |
| 1 | la primera release | - |
| 2 | #584 | `LabelClass.geometries` pasó a plural; el `geometry` singular de una clase de versión 1 aún se carga |
| 3 | #352 | una polilínea puede llevar `visibility` por vértice |
| 4 | #1038, #1045 | las geometrías `polyline_3d` y `cuboid_3d`, y una `calibration` en cada activo que la tenga |
| 5 | #1046 | el `modality` de un activo y, en uno de nube de puntos, sus metadatos `point_cloud` y el `frame` del escaneo |
| 6 | #1147 | el `group_label` de un activo, el grupo en que lo puso su importador |
| 7 | #1181 | `tracks`, cada uno con sus observaciones que contiene la release |
| 8 | #1160 | la geometría `obb`, un rectángulo de píxeles rotado |
| 9 | #1199 | `sources`, cada fuente de secuencia de imágenes con las apariciones que contiene la release; un `timestamp` puede ser `null` |
| 10 | #1162 | la geometría `mask`, un ráster codificado por longitud de series |
| 11 | #1189 | el `kind` de una fuente, `point_cloud_sequence` para una secuencia de nubes de puntos, y tracks sobre sus escaneos |
| 12 | #1158 | la geometría `keypoints` y la especificación de puntos clave de la clase |
| 13 | #1315 | la receta `split` de la release |
| 14 | #1326 | `unreviewed_consent`, los miembros que cubrió el consentimiento de trabajo sin revisar |
| 15 | #1456 | `group_by: "sequence"` y `block_size` de una receta y, con ella, `clip_frames` de cada fotograma de video |
| 16 | #1714 | el `depth` de un activo de imagen: el blob de su mapa de profundidad, su cantidad y rango de píxeles válidos, y su `source` |
| 17 | #1792 | el `origin` de un mapa de profundidad (`measured`, `imported` o `estimated`), y `excluded_estimated_depth`, los activos cuyo mapa estimado omitió la publicación |
| 18 | #1713 | la designación `text` de una clase: los atributos con la transcripción, legibilidad y orden de lectura de una región de texto |

Un documento antiguo conserva la versión con que se escribió, así que sus bytes y hash no cambian y
`verify` sigue pasando. La versión 3 no cambia bytes previos: una polilínea de visibilidad
desconocida **omite** la clave en vez de escribir `null`, así que se serializa igual que en la
versión 2. Lo que anuncia el salto es que un documento de versión 3 *puede* llevar la clave.

**El número se comprueba contra el build y contra el contenido.** Un build rechaza un
`manifest_version` superior al suyo, y una clave que no conoce, porque el manifiesto se lee con las
claves desconocidas prohibidas: entender a medias una evidencia fijada por hash es peor que
rechazarla (ver abajo). Los builds anteriores a #1315 no comparaban la versión, solo las claves. El
número también se coteja con el contenido del manifiesto: un documento de versión inferior a 4 con
una calibración, o inferior a 5 con un activo de nube de puntos, se rechaza, porque su versión
declara una forma que no puede expresar lo que contiene. Así que un build de versión 2 rechaza un
manifiesto de versión 3 solo si este lleva `visibility`; uno sin visibilidad registrada en ninguna
parte se carga allí sin cambios.

La versión 4 tampoco cambia bytes existentes. La `calibration` de un activo solo se incrusta si
este lleva una etiqueta 3D, y si no se **omite** (aunque su fuente esté calibrada), y una release
sin etiquetas 3D aún se escribe como versión 3. Así, una release 2D publicada ahora tiene el
mismo hash que antes de existir las etiquetas 3D, y un build de versión 3 solo rechaza las que
tienen alguna. Un manifiesto con calibración bajo una versión inferior a 4, o con una etiqueta 3D
en un activo sin calibración junto a ella, no se carga.

La versión 5 tampoco cambia bytes existentes. `modality` se **omite** cuando es `image`, así que una
release de imágenes aún se escribe como versión 3 o 4 con su hash de siempre. Un activo de
nube de puntos lleva `"modality": "point_cloud"`, sus metadatos `point_cloud` (formato, número de
puntos, límites, campos) y el `frame` que declara su fuente, y nunca una `calibration` ni un tamaño
en píxeles; un manifiesto con un activo así bajo una versión inferior a 5 no se carga, ni tampoco una
etiqueta en espacio de píxeles (`bbox`, `polygon`, `polyline`) sobre un escaneo.

La versión 6 tampoco cambia bytes existentes. `group_label` se **omite** si un activo no tiene, así
que una release de activos sin etiqueta de grupo conserva su versión y hash. La etiqueta se copia
diga lo que diga la receta de partición de la release: el documento es función del contenido, y una
receta no es contenido. Un manifiesto con etiqueta de grupo bajo una versión inferior a 6 no se
carga.

La versión 7 tampoco cambia bytes existentes. `tracks` se **omite** cuando ningún track observa una
anotación que copie la release, así que una release sin tracks conserva su versión y hash. Un track
se lista con su `id`, `source_id`, `label_class` y `external_id`, solo con las observaciones cuyo
activo **y** anotación contiene la release (un fotograma ausente simplemente falta), y uno
que quede sin ninguna no se lista. Cada observación es la `position` y el `timestamp` de la
aparición, su `asset_id` y su `annotation_id`. Las observaciones se ordenan por posición, nunca por
cuándo se registraron, y los tracks por fuente, luego por la primera posición en que se observa
cada uno y luego por ID, así que dos publicaciones de un dataset intacto aún coinciden
byte por byte. Un activo que aparece en dos posiciones figura en ambas, una vez por anotación. Un
manifiesto con tracks bajo una versión inferior a 7, o una observación que nombre una anotación que
el documento no contiene, no se carga. Una exportación entrega a su formato los tracks recortados
a las anotaciones que lleva.

La versión 8 tampoco cambia bytes existentes. Añade una geometría y ninguna clave en otra parte, así que una
release sin cajas rotadas conserva su versión y hash; un manifiesto con un `obb` bajo una versión
inferior a 8 no se carga. La caja se copia en su escritura canónica (ver
[anotaciones](annotations.md#a-rotated-box-is-a-centre-a-size-and-an-angle)), así que dos
publicaciones de un dataset intacto aún coinciden byte por byte.

La versión 9 tampoco cambia bytes existentes. `sources` se **omite** cuando la release no contiene ningún
activo de una fuente `image_sequence`, así que conserva su versión y hash. Una fuente se lista con
su `source_id` y cada aparición cuyo activo contiene la release, observada o no, cada una como
`position`, `timestamp` y `asset_id`, en orden de posición; las fuentes se ordenan por ID. Una
posición sin activo en la release falta, así que un exportador escribe cada fotograma contenido y
deja como huecos solo esas posiciones. Una fuente de video no se lista: sus fotogramas son los de su
propio clip. Un `timestamp`, aquí o en una observación, es `null` donde la fuente no registró el
momento, como en una tarea de CVAT, lo que no es el mismo documento que `0`. Un manifiesto con
`sources` o una marca de tiempo `null` bajo una versión inferior a 9, una aparición que nombre un
activo que el manifiesto no contiene, o una observación que discrepe de la aparición que su fuente lista en esa
posición, no se carga. Una exportación recorta `sources` a los activos que entrega a su formato,
igual que los tracks.

La versión 10 tampoco cambia bytes existentes. Añade una geometría y ninguna clave en otra parte,
así que una release sin `mask` conserva su versión y hash; un manifiesto con una `mask` bajo una
versión inferior a 10 no se carga, y un build anterior a la geometría rechaza un manifiesto de
versión 10, pues no conoce el tipo `mask`. La máscara se copia en su escritura canónica (ver
[anotaciones](annotations.md#a-mask-is-run-length-encoded-pixels-over-the-whole-asset)), así que dos
publicaciones de un dataset intacto aún coinciden byte por byte. Tres exportadores
escriben la máscara entera, [`coco`](#the-coco-format) como RLE,
[`segmentation-png`](#the-segmentation-png-format) como PNG de índices de clase y
[`coco-panoptic`](#the-coco-panoptic-format) como un segmento de un mapa de segmentos RGB; las
demás exportaciones reportan cada una como **descartada**, nunca degradada.

La versión 11 tampoco cambia bytes existentes. Una fuente en `sources` gana un `kind`, **omitido** en una
secuencia de imágenes, así que una release sin secuencias de nubes de puntos conserva su versión y
hash. Una secuencia de nubes de puntos, como una escena de nuScenes importada, se lista como una de
imágenes con `kind` igual a `point_cloud_sequence`, y sus tracks observan etiquetas `cuboid_3d`
sobre sus escaneos. Un manifiesto que liste una secuencia de nubes de puntos, o un track que observe
un escaneo, bajo una versión inferior a 11 no se carga, ni tampoco una fuente que liste un activo
de la otra modalidad. Los formatos que escriben tracks, [`mot`](#the-motchallenge-format) y
[`cvat-video`](#the-cvat-xml-formats), solo abren imágenes: reportan los escaneos como
**descartados** por modalidad y no escriben nada para ellos.

La versión 12 tampoco cambia bytes existentes. Una release sin etiquetas `keypoints`, y sin clases con
especificación de puntos clave, conserva su versión, bytes y hash; un manifiesto que use cualquiera
de ellas bajo una versión inferior a 12 no se carga, y un build anterior a ellas rechaza un
manifiesto de versión 12. La especificación es parte de cada clase del manifiesto, omitida si no se
define, y el control de la release recomprueba el conteo de cada etiqueta keypoints contra
el esquema activo (ver
[esquemas](schemas.md#a-keypoints-class-may-name-its-points-and-join-them)). Dos exportadores
escriben los puntos clave enteros: [`coco`](#the-coco-format) como filas de puntos clave y
[`ultralytics`](#ultralytics) como dataset de pose. Las demás exportaciones reportan cada clase así
como **descartada**, nunca degradada, y requieren consentimiento de pérdida para ella.

La versión 13 no cambia bytes de una release publicada sin receta, que conserva su versión y hash:
`split` se **omite** cuando no la hay. Una publicada con receta se escribe como versión 13 y la
lleva tal como se dio, así que el hash fija las particiones además del contenido, y un build
anterior rechaza el manifiesto. La fila conserva su copia como caché, y `verify` reporta en
`cache_mismatches` una fila cuya receta discrepe del documento. **El manifiesto es la autoridad
sobre las particiones**: `assignment`, `split_report` y cada exportación cortan según la receta del
manifiesto, así que editar una fila tras publicar no mueve ninguna partición. Un manifiesto
anterior a 13 no puede avalar la fila en ningún sentido, así que en esos se cree en la fila. Eso
incluye toda release publicada **sin** receta: su manifiesto es inferior a 13, así que `verify` no
detecta una receta escrita después en su fila, y `assignment` y las exportaciones la usarían. La
receta solo está protegida contra manipulación en releases publicadas con ella bajo este build.
`ReleaseOut.split` sirve la copia de la receta registrada en la fila, así que la API y la UI
muestran esa copia; `verify` es la comprobación de que el manifiesto concuerda.

La versión 14 no cambia bytes de una release que no necesitó consentimiento: `unreviewed_consent`
se **omite** entonces, incluso si se pasó `allow_unreviewed` y nada bloqueaba. Una publicación cuyo
consentimiento levantó el
[control de lotes abiertos](datasets.md#what-a-release-sees-of-the-trunk) se escribe como versión 14
con `unreviewed_consent.asset_ids`, cada activo miembro que un lote abierto había trabajado,
ordenados por ID y sin el tope de la lista del rechazo, y un build anterior rechaza el manifiesto.
La fila cachea el conteo como `unreviewed_asset_count`, y `verify` reporta en cualquier versión una
fila que discrepe del documento, pues un documento que no puede registrar consentimiento no
registra ninguno. Una release anterior, consentida o no, nunca se reescribe: una publicada con
consentimiento antes de la versión 14 no registra nada y su fila dice 0.

Publicar contenido que requiera una versión más nueva que la escrita por un build antiguo produce
igualmente un hash distinto, porque el número de versión es parte del documento.

Un manifiesto que este build no sabe leer (escrito por uno más nuevo, así que lleva un campo o una
versión que a este le falta) se rechaza como `WorkspaceCorrupt` y nunca se lee parcialmente, así
que `manifest`, `assignment`, `split_report` y `verify` fallan con él en vez de cortar particiones
de un documento que solo entienden a medias.

### Una etiqueta 3D viaja con su calibración

Publicar copia, junto a cada activo con una etiqueta 3D, la calibración que se le aplicaba en
ese momento (la propia del activo, o si no la de su fuente), para que la release se lea sin el
workspace. Un activo así sin calibración hace rechazar al publicar con
`CALIBRATION_MISSING` (409), y uno cuya calibración se midió a otro tamaño que el activo, con
`CALIBRATION_RESOLUTION_MISMATCH` (422). Un formato instalado escribe una geometría 3D:
[`kitti`](#the-kitti-format) escribe un `cuboid_3d` sobre un escaneo. Ningún formato escribe un
`polyline_3d`, y ninguno escribe una etiqueta 3D sobre una imagen. Los demás formatos, y `kitti`
para un `polyline_3d`, reportan la clase como **descartada**, con sus conteos de anotaciones y
activos, y requieren `allow_lossy` como cualquier otra pérdida. El descarte ocurre antes del
preprocesamiento, con o sin destino, así que un redimensionado o volteo en la receta de la
exportación nunca provoca un rechazo por una etiqueta 3D que el formato no escribiría igualmente.

### Un escaneo viaja con su marco

Un activo de nube de puntos se lee en el marco declarado por su fuente, no contra una calibración
de cámara, así que publicar copia ese marco junto a cada escaneo, etiquetado o no. Un
`cuboid_3d` sobre un escaneo tiene su yaw alrededor del eje vertical de ese marco. Ver
[sources.md](sources.md#point-cloud-directories-and-their-frame).

### Qué versión del esquema fija una release

La versión **activa** del proyecto (la más alta), con sus clases. Cada anotación copiada conserva
la versión que fijó su propio lote, y pueden diferir: dos lotes aprobados contra dos versiones
pueden promoverse ambos a un trunk. Publicar valida cada anotación copiada contra el esquema
activo antes de congelar el manifiesto. Si alguna no cumple, se rechaza con los conteos por clase
afectada; concilia ese contenido antes de publicar.

Ese control hace que los manifiestos nuevos sean internamente coherentes con el esquema. Los
exportadores aún se defienden de clases no declaradas al leer manifiestos archivados o externos mal
formados, porque esos documentos pueden no haber pasado por esta vía de publicación.

## Verificación

```python
report = releases.verify(release.id)
report.ok  # everything present and unaltered
report.missing  # content hashes with no blob at all
report.corrupt  # blobs present whose bytes no longer hash to their own name
report.checked  # how many were actually read
```

`verify` **vuelve a leer y a calcular los hashes**. `BlobStore.exists` responde si existe una ruta
*nombrada por* un hash, lo que no prueba nada sobre su contenido: un almacén direccionado por
contenido no se verifica a sí mismo, y esa es toda la razón de ser de este método. `exists` solo se
usa para distinguir un blob ausente de uno corrupto.

Se recorre cada blob que nombra el manifiesto: el de cada activo y el mapa de profundidad de cada
activo que lo tenga (versión 16 o 17 del manifiesto), así que `checked` cuenta blobs, no activos.

Primero se resuelve el manifiesto. Si sus propios bytes ya no dan `manifest_hash`, el reporte dice
`manifest_intact=False`, `checked=0`, y el recorrido se detiene: un documento alterado no es un
inventario fiable, y reportar activos ausentes basándose en una lista manipulada sería peor que no
decir nada.

El `schema_version` en caché de la fila, sus dos conteos, su `unreviewed_asset_count`, su
`excluded_estimated_depth_count` y, en manifiestos de versión 13+, su receta de partición
también se cotejan con el documento analizado. Lo que aparezca en `cache_mismatches` es
un error del build que escribió la fila, no un daño del workspace: una caché que nadie comprueba es
un dato en el que nadie puede confiar.

## Calidad

`QualityService.assess_release(release.id)` lee una release sin cambiarla: los hallazgos de
`verify`, las advertencias del reporte de partición, la cobertura de clases y, dado un formato o
destino, la pérdida de exportación que calcula `check_export`. Los únicos rechazos al publicar
siguen siendo los existentes (un tag ya usado, sin esquema, un trunk vacío, etiquetas que el
esquema rechaza, trabajo sin revisar, una etiqueta 3D sin calibración correspondiente); el reporte
no añade ninguno. Cada problema nombra el control que lo aplica o dice que solo se reporta. Ver el
[reporte de calidad](quality.md).

## La receta de partición

Declarativa y almacenada, nunca materializada en la release:

```python
SplitRecipe(train=0.8, val=0.1, test=0.1, seed=42)
```

Las fracciones deben sumar uno, lo que se comprueba con tolerancia porque `0.7 + 0.15 + 0.15` es
`0.9999999999999999` en coma flotante binaria. Una receta toda de entrenamiento es legal. Una
receta inválida no puede construirse: el rechazo es de pydantic, como toda otra regla por valor del
dominio.

`releases.assignment(release_id)` la convierte en particiones, **a partir del conjunto de activos
congelado en el manifiesto**. Leer ahí la membresía actual dejaría que un curador cambiara las
particiones de una release publicada editando luego el trunk, justo lo que una release existe para
impedir.

La asignación es determinista sin generador de números aleatorios. La clave de cada activo es
`sha256(seed:content_hash)` y se ordena por ella, así que el resultado depende de la semilla y del
conjunto: nunca del orden en que se pasan los activos, de cuántos haya ni de la implementación de
Python.

**Bytes idénticos son una unidad.** Dos activos con el mismo contenido son la clásica contaminación
entre entrenamiento y prueba, así que todos los que comparten hash de contenido caen en una
partición, con o sin agrupación. Un manifiesto que escribe `publish` nunca tiene dos: un proyecto
guarda un activo por hash de contenido (`uq_asset_project_content_hash`), e importar de nuevo los
mismos bytes reutiliza ese activo (ver
[ingest.md](ingest.md#identity-is-content-origin-is-provenance)). La regla protege un manifiesto
construido de otro modo, a mano o por una herramienta que lea el formato, y la partición depende
solo del documento. Una unidad toma la clave de su primer miembro, así que un duplicado no añade
unidad ni mueve otro activo, sin agrupación o si la copia no lleva etiqueta de grupo. Con
`group_by`, una copia que aporte etiqueta a un activo sin ella cambia la clave de esa unidad según
el grupo, y una que lleve una etiqueta existente fusiona unidades, así que ambas pueden mover otros
activos de su unidad. Usar el contenido como clave, y no el ID del activo, implica además que
reimportar en un proyecto nuevo reproduce la partición, aunque todos los ID sean nuevos.

**Releases previas a este cambio pueden recortarse distinto.** Hasta #1315 un duplicado
solo se colocaba junto a su gemelo, así que un límite de partición podía separarlos. Una release
publicada antes, cuyo manifiesto es anterior a la versión 13, se corta con la receta de su fila
según las reglas actuales, así que un manifiesto con duplicados exactos puede dar particiones
distintas de las de una exportación escrita entonces. Un manifiesto publicado no tiene ninguno, por
la razón anterior, así que esto solo afecta a uno construido de otro modo. Publica una release
nueva para fijar las particiones; la antigua conserva su manifiesto y hash.

Los conteos salen de un reparto por resto mayor sobre **unidades**, y la última partición se queda
directamente con la cola del orden. Un activo con una receta `0.8/0.1/0.1` es un activo de
entrenamiento, no un error de redondeo que lo pierde, y ningún activo puede desaparecer por una
discusión aritmética.

### Mantener un grupo en una partición

Los fotogramas vecinos no son bytes idénticos, así que usar el contenido como clave no los mantiene
juntos. Los fotogramas clave de nuScenes distan medio segundo y una escena tiene unos cuarenta; al
partir por activo, cada escena cae en las tres particiones y la validación contiene casi copias de
fotogramas de entrenamiento. En `v1.0-mini` con `0.8/0.1/0.1` y semilla 0, pasa con las diez
escenas.

Una receta puede entonces pedir agrupación:

```python
SplitRecipe(train=0.8, val=0.1, test=0.1, seed=42, group_by="group_label")
```

`group_label` es un nombre escrito en un activo en su primera llegada. Viene de una de dos partes:
una ingesta de directorio que
[declara un grupo de captura](sources.md#declaring-a-capture-group) (una llamada de ingesta es un
grupo, así que importa cada clip, escena o sesión por separado), o un importador cuyo formato
nombre uno, como la [importación de nuScenes](import.md#formats), que escribe el nombre de la
escena. Nada más lo escribe ni lo infiere. Es procedencia, como una fuente: ninguna ingesta o
importación posterior lo reescribe, y es un nombre y no un ID, así que reimportar en un proyecto
nuevo con la misma etiqueta reproduce la partición. El manifiesto lo lleva, y las particiones
se cortan solo con el documento. Con `group_by`:

- Todos los activos que comparten una etiqueta son una unidad, con clave
  `sha256(seed:group:label)`. Un activo sin etiqueta es su propia unidad, con la clave descrita
  arriba. Un grupo nunca se divide entre particiones.
- **Las unidades se fusionan transitivamente por bytes y etiquetas.** Una copia de un fotograma de
  una escena archivada bajo la etiqueta de otra hace de ambas una unidad, con clave según la menor
  de sus etiquetas; una copia sin etiqueta de un fotograma etiquetado se une a su grupo y no cambia
  ninguna clave.
- **Las fracciones se aplican a grupos, no a activos.** Diez escenas con `0.7/0.15/0.15` son siete,
  dos y una escenas, por muchos fotogramas clave que tenga cada una, así que **los tamaños de
  partición en activos son aproximados**: tan cercanos a las fracciones como iguales sean los
  grupos. Un solo grupo cae entero en la partición de mayor fracción, y una partición puede quedar
  vacía.
- Todo lo demás se mantiene: ningún activo desaparece, los empates se resuelven por etiqueta y
  luego por ID de activo, y el resultado depende solo de la semilla y el conjunto. Sobre activos
  sin etiqueta, una receta agrupada corta las mismas particiones de una sin agrupar, así que
  allí no se rechaza.

```mermaid
flowchart LR
    M["frozen manifest<br/>content hash + group_label per asset"] --> U["union-find over<br/>bytes and labels"]
    U --> K["units keyed by<br/>sha256(seed:key)"]
    K --> A["largest-remainder<br/>apportion to folds"]
    A --> F["train / val / test<br/>no unit spans folds"]
    U --> R["split_report<br/>same units, warnings"]
```

El corte lee solo el manifiesto congelado, así que se reproduce con el documento solo: la identidad
del snapshot (`manifest_hash`, que cubre los ID de activos) y la reproducibilidad de la partición
(por hash de contenido y etiqueta, que sobreviven a un workspace nuevo) son hechos separados.
Reimportar en un workspace nuevo nombra otro snapshot y corta las mismas particiones por contenido.

**La agrupación es opcional.** `group_by` es ninguno por defecto y se **omite** de una receta
almacenada que no agrupe, así que toda receta guardada antes de que existiera, y toda partición que
corta, tiene los mismos bytes y particiones de siempre.

**Los fotogramas cortados de un video solo se agrupan si la importación declara una etiqueta.** El
`source_id` de un clip es un ID por proyecto, así que una reimportación no reproduciría una
partición basada en él, y el servidor nunca ve los bytes del clip. Por eso la clave estable la
nombra quien llama: una importación de clip iniciada con `group_label` la escribe en cada fotograma
que crea, igual que una ingesta de directorio, y la etiqueta es un nombre que sobrevive a un
workspace nuevo. Iniciada sin ella, deja sus fotogramas sin etiqueta, así que una receta agrupada
los corta uno por uno y `partial_group_labels` los cuenta. La pantalla de clips del navegador aún no
ofrece un campo para la etiqueta, así que hoy se llega a ella por el SDK o
`POST /projects/{project_id}/video-imports`, o exportando fotogramas a un directorio e
importándolos bajo una. Un fotograma cuyos bytes el proyecto ya tenía conserva la etiqueta con que
llegó.

### Evitar que los vecinos de una secuencia queden en particiones distintas

Una etiqueta de grupo mantiene un clip entero en una partición, lo que corta bien muchos clips y no
corta nada con uno solo: un único clip bajo una etiqueta cae entero en entrenamiento. Además, los
fotogramas de un clip no son bytes idénticos, así que partir por activo reparte vecinos (casi
copias) entre las tres particiones. En un clip de 95 fotogramas con `0.7/0.15/0.15`, partir por
activo deja decenas de pares vecinos en dos particiones.

Una receta puede entonces cortar cada secuencia en bloques contiguos:

```python
SplitRecipe(train=0.7, val=0.15, test=0.15, seed=0, group_by="sequence", block_size=10)
```

```bash
visionset release publish -p P --tag v1 --split 0.7,0.15,0.15 --group-by sequence --block-size 10
```

Una **secuencia** es una fuente ordenada: un clip importado en el navegador o por el servidor, cuyos
fotogramas llevan su posición en la rejilla (ver [ingest.md](ingest.md)), o una secuencia importada
de imágenes o escaneos, cuyas apariciones lista el manifiesto en `sources`. Con
`group_by: "sequence"`:

- La posición `p` de una fuente cae en el bloque `p // block_size` de esa fuente. Todos los activos
  extraídos en un bloque son una unidad, con clave `sha256(seed:block:source:index)`, y las
  unidades se ordenan y reparten exactamente como los grupos. **Un bloque nunca se divide entre
  particiones**, así que dos fotogramas vecinos quedan en dos particiones solo donde termina un
  bloque y empieza el siguiente.
- **Los bloques se apoyan en la rejilla de la propia fuente**, no en las posiciones que contenga la
  release, así que quitar o añadir un fotograma nunca mueve el límite de otro bloque. Las posiciones
  son ordinales de la rejilla de extracción: a 2 fps, `block_size=10` son cinco segundos de
  material. En una fuente de cantidad exacta, una posición es una muestra al espaciado de su propio
  rango, con los huecos entre rangos sin usar, así que `block_size` cuenta esas muestras y no
  segundos.
- Los bytes idénticos unen los bloques donde aparecen, como unen grupos: un plano estático puede
  poner dos bloques de un clip en una partición. Un activo fuera de toda secuencia se corta por sí
  solo.
- `block_size` es obligatorio con `group_by: "sequence"` y se rechaza sin él. No tiene valor por
  defecto, porque el bloque que evita repartir vecinos depende de la frecuencia de extracción y de lo
  rápido que cambie la escena. Bloques más grandes dejan menos límites y fracciones más gruesas.
- Determinista: el resultado depende solo de la semilla, el tamaño de bloque y el conjunto. La
  fuente de un clip es un ID por proyecto, así que una reimportación en un workspace nuevo es otra
  secuencia y puede cortar distinto; fija las particiones publicando una vez.

Dos cortes se **rechazan** con `409 SEQUENCE_SPLIT_REFUSED` antes de escribir nada, en vez de
publicarse con una advertencia: uno donde ningún activo pertenece a una secuencia, que cortaría
fotograma por fotograma, y uno donde los bloques dejan vacía una partición con fracción positiva:
una secuencia demasiado corta para sus bloques no puede partirse honestamente. El mensaje cuenta
las secuencias, bloques y unidades, y nombra las particiones vacías; `detail` lleva lo mismo como
`reason` (`no_sequence` o `empty_folds`), `empty_folds`, `block_size`, `sequences`, `blocks`,
`joined_blocks` y `units`. Reduce `block_size`, añade fotogramas o pon en `0` la fracción de esa
partición.

El manifiesto lista los `clip_frames` (fuente, posición y marca de tiempo) de cada fotograma de
video solo con esta receta, y se escribe como versión 15; una release con cualquier otra receta
conserva sus bytes. `split_report` cuenta bloques en `groups`, activos fuera de toda secuencia en
`unlabelled_assets` y bloques unidos por bytes idénticos en `bridged_labels`.

**La vía admitida para un video.** Importa el clip en el navegador, o en cualquier interfaz con un
FFmpeg instalado ([ingesta de video en el servidor](ingest.md#server-side-video-ingest)); ambas
conservan la posición de cada fotograma. Luego publica con `--group-by sequence --block-size N`, o
en el navegador como sigue.

**En el navegador**, la partición del diálogo Publish ofrece *Keep together*: *Nothing*, *Sequence*
con los fotogramas por bloque, o *Group label*. Advierte, sin frenar la publicación, cuando se
elige *Nothing* y el dataset tiene fotogramas de una secuencia, o cuando se elige *Group label* para
un dataset así y ningún miembro tiene etiqueta. Ambas advertencias leen las estadísticas del dataset:
`sequenced_asset_count`, los miembros que comparten secuencia con otro miembro, y
`group_labelled_asset_count`.

**Lo que queda.** Los pares en los límites de bloque siguen siendo vecinos en dos particiones;
`sequence_boundaries` los cuenta. Los bloques no eliminan la fuga temporal, y las cantidades exactas
con muestreo denso acercan los vecinos. Los fotogramas extraídos de un clip fuera de VisionSet e
importados como imágenes fijas no llevan posición, así que no son una secuencia: importa cada tramo
del clip bajo su propio [grupo de captura](sources.md#declaring-a-capture-group)
(`visionset ingest DIR --group-label stretch-1`, una llamada por tramo) y parte con
`--group-by group_label`. La regla y lo que descarta están registrados en [Una partición por
secuencia corta bloques
contiguos](architecture/decisions/a-sequence-split-cuts-contiguous-blocks.md).

### En qué quedó el corte

```python
report = releases.split_report(release.id)
report.train.assets, report.train.units  # assets in the fold, and the units they were cut as
report.train.groups  # distinct group labels in the fold; 0 for a recipe that does not group
report.train.annotations  # {"car": 41, "sign": 17}, every class of the release, zeros included
report.train.requested, report.train.actual  # the recipe's fraction, and the share of assets got
report.warnings  # [SplitWarning(code="empty_fold", message=...), ...]
```

El reporte se calcula con las mismas unidades que `assignment`, sobre el manifiesto congelado, así
que no pueden discrepar. No lista ningún ID de activo. Los conteos de clase son anotaciones del
manifiesto, por nombre de clase. **Los tamaños de partición cuentan unidades, así que las
proporciones en activos son aproximadas**: una escena de cien fotogramas junto a nueve de uno es
una sola unidad, y `actual` muestra cuánto se alejaron los activos de `requested`. Las advertencias
nunca rechazan una publicación ni cambian una partición. Cada una es un `code` estable con un
mensaje, un vocabulario abierto que un cliente debe tolerar:

| Código | Se emite cuando |
| --- | --- |
| `too_few_units` | El corte tiene menos unidades que particiones con fracción positiva, así que una queda vacía con cualquier semilla o fracción. Se emite una vez, antes de los `empty_fold` que causa. |
| `empty_fold` | Una partición con fracción positiva no recibió activos. El mensaje da la causa: menos unidades que particiones (junto a `too_few_units`), o una fracción demasiado pequeña para redondear a una unidad, que se corrige con una mayor. |
| `no_group_labels` | La receta agrupa y ningún activo lleva etiqueta, así que cortó por activo. |
| `partial_group_labels` | La receta agrupa, algunos activos llevan etiqueta y algunos sin ella no comparten bytes con uno etiquetado; el mensaje cuenta ambos. Esos se cortaron uno por uno, así que fotogramas correlacionados con ellos pueden caer en otras particiones. |
| `labels_bridged` | Bytes idénticos unieron etiquetas de grupo en una unidad, así que esos grupos comparten partición. |
| `duplicates_merged` | Bytes idénticos quitaron unidades del corte, así que las fracciones cuentan menos unidades que activos o grupos declarados. |
| `no_sequences` | La receta corta secuencias y ningún activo pertenece a una. La publicación rechaza esto; el código solo llega a un reporte sobre un manifiesto construido de otro modo. |
| `unsequenced_assets` | La receta corta secuencias y algunos activos no pertenecen a ninguna ni comparten bytes con uno que sí; esos se cortaron uno por uno. |
| `blocks_bridged` | Bytes idénticos unieron bloques de secuencia en una unidad, así que esos bloques comparten partición. |
| `sequence_boundaries` | La receta corta secuencias y algunos pares de posiciones vecinas contenidas de una fuente quedan en dos particiones; el mensaje los cuenta. Todos están en un límite de bloque. |
| `class_missing_from_fold` | Una clase etiquetada en más unidades que particiones con fracción positiva falta en una no vacía de ellas; el mensaje nombra las particiones donde falta y las que la tienen. No se reporta una clase en tan pocas unidades que ningún corte podría alcanzar todas las particiones. |

`too_few_units` y `empty_fold` describen una situación desde dos lados, así que se emiten ambas: la
primera dice que ninguna semilla o fracción puede llenar todas las particiones y que el remedio son
más datos o grupos más finos, y cada `empty_fold` nombra una partición, que es la evidencia que
lista el [reporte de calidad](quality.md). Un `empty_fold` sin `too_few_units` al lado es una
fracción demasiado pequeña para la cantidad de unidades. `fold.groups` cuenta las etiquetas que
contiene una partición, así que una de validación con una escena dice `groups == 1` por muchos
fotogramas que tenga la escena.

**Lo que esto no garantiza.** Solo se mantienen juntos los duplicados exactos y los grupos
declarados. Los casi duplicados (una copia recodificada o redimensionada, una ráfaga de fotogramas
similares) tienen bytes distintos y no se detectan, y los activos correlacionados a los que nadie
dio etiqueta de grupo se separan. Los fotogramas de una fuente de video solo se mantienen separados
con una [partición por secuencia](#keeping-a-sequences-neighbours-apart) o una etiqueta de grupo
declarada. Un reporte limpio significa que ningún duplicado exacto cruza particiones, no que no
haya fuga. El [reporte de fuga entre particiones](quality.md#split-leakage) lista, para que una
persona los revise, los pares entre particiones que vincula una secuencia, una etiqueta de grupo o
vectores de imagen almacenados.

Lo que hoy necesita el usuario para mantener juntos los datos correlacionados:

- **Una etiqueta de grupo en cada activo correlacionado.** Declara una al importar cada clip,
  escena o sesión ([sources.md](sources.md#declaring-a-capture-group)); la
  [importación de nuScenes](import.md#formats) escribe una, otros importadores no. Una etiqueta solo
  se escribe en la primera llegada del activo y no se puede editar después, así que, para datos ya
  en un proyecto sin ella, impórtalos en uno nuevo con la etiqueta. `partial_group_labels` dice
  cuántos activos se cortaron solos.
- **Una etiqueta para todo lo que comparte escena.** Dos clips de un lugar son un grupo solo si
  llevan una misma etiqueta; bajo dos son dos grupos, salvo que bytes idénticos los unan.
- **Suficientes grupos para las particiones.** Las fracciones se aplican a grupos, así que tres
  particiones requieren al menos tres, y `too_few_units` avisa cuando hay menos. Una clase en menos
  grupos que particiones solo puede alcanzar algunas, y no se reporta como ausente.

Una exportación escribe estas particiones y no otras. La asignación se corta una vez, sobre todo el
manifiesto congelado, y se entrega al plugin de formato como `assignment=` junto al manifiesto; el
plugin ubica cada activo según ella y nunca corta la suya. Esto importa cuando una release tiene
imágenes y escaneos: un formato de imagen solo recibe las imágenes, y un corte por conteo sobre
menos activos trazaría otros límites, así que sus particiones dejarían de coincidir con
`assignment` y una variante aumentada, generada para un activo de entrenamiento, podría caer en
`val`. Un plugin cuyo `export` no acepte la palabra clave se llama sin ella, como antes.

Los bytes idénticos también vinculan bloques. Un fotograma que tienen dos fuentes de secuencia es
un solo activo, y una partición no puede contener la mitad de las unidades de un activo, así que
los bloques unidos por contenido compartido forman una unidad y caen en una partición. La causa
habitual es reimportar un clip a una segunda frecuencia, y las particiones salen entonces alejadas
de las fracciones pedidas; las advertencias dicen cuántos bloques se unieron y cuántas unidades se
fusionaron. La agrupación es la protección contra fugas y sigue activa. La ingesta avisa cuando un
clip comparte fotogramas con una fuente anterior
([Fotogramas compartidos con fuentes anteriores](ingest.md#shared-frames-with-earlier-sources)), y
no se prometen las fracciones exactas cuando el contenido compartido las hace inalcanzables.

### Previsualizar una partición

Una partición se juzga mejor mirándola, y una release es lo que no conviene usar para mirar: es
inmutable y no se puede eliminar, así que cada candidata publicada para ver su corte queda en el
proyecto bajo su tag. `preview_split` construye el snapshot que una publicación congelaría ahora,
con las mismas comprobaciones, y devuelve el reporte que daría `split_report` para una release
publicada con esa receta. No almacena ninguna release, blob, tarea en segundo plano, evento ni
entrada del registro de cambios. Desde la CLI, `visionset release split-preview` muestra la
cobertura de las particiones tras importar fuentes que comparten fotogramas, antes de que exista
alguna release.

```python
preview = releases.preview_split(dataset.id, SplitRecipe(train=0.6, val=0.2, test=0.2, seed=3))
preview.asset_count, preview.annotation_count, preview.schema_version
preview.unreviewed_asset_count  # non-zero only with allow_unreviewed=True
preview.report  # the SplitReport, warnings included
```

La previsualización es **provisional**. Promover un lote, editar una etiqueta o publicar una
versión del esquema antes de la publicación real puede cambiarla, así que publica poco después de
elegir. Se rechaza por todo lo que una publicación rechazaría sobre el dataset, con el mismo
código: un dataset vacío, etiquetas borradas, trabajo sin revisar salvo con
`allow_unreviewed=True`, un bloqueo de esquema, una receta de secuencia sobre datos sin secuencias.
No comprueba que un tag esté libre, porque no toma ninguno. La receta se valida como al publicar, y
las advertencias nunca rechazan nada.

En la terminal, prueba candidatas, lee cada reporte y publica la que hayas elegido:

```bash
visionset release split-preview --project road-signs --split 0.6,0.2,0.2 --seed 1
visionset release split-preview --project road-signs --split 0.6,0.2,0.2 --seed 4
visionset release split-preview --project road-signs --split 0.6,0.2,0.2 --seed 3
```

Las dos primeras cortan este dataset de 20 imágenes con una advertencia
`class_missing_from_fold`. La semilla 1 deja `car` fuera de `val` y `test`:

```text
Preview, not a release: 20 asset(s), 19 annotation(s), schema version 1. Nothing was stored.
FOLD   ASSETS  UNITS  REQUESTED  ACTUAL
train  12      12     60.0%      60.0%
val    4       4      20.0%      20.0%
test   4       4      20.0%      20.0%

CLASS  TRAIN  VAL  TEST
car    4      0    0
sign   7      4    4
Warning: 'car' is labelled in 4 units but absent from the val, test fold(s); only train hold it [class_missing_from_fold]
```

La semilla 4 la deja fuera de `val`. La semilla 3 llega a todas las particiones con todas las
clases y sin advertencias:

```text
Preview, not a release: 20 asset(s), 19 annotation(s), schema version 1. Nothing was stored.
FOLD   ASSETS  UNITS  REQUESTED  ACTUAL
train  12      12     60.0%      60.0%
val    4       4      20.0%      20.0%
test   4       4      20.0%      20.0%

CLASS  TRAIN  VAL  TEST
car    2      1    1
sign   10     2    3
```

`release list` sigue vacío tras las tres. Publica exactamente una release con las opciones elegidas
y confirma que el corte almacenado es el que leíste:

```bash
visionset release publish --tag v1.0 --project road-signs --split 0.6,0.2,0.2 --seed 3
visionset release split-report v1.0 --project road-signs
```

`split-report` imprime las mismas particiones y conteos de clase que la previsualización con
semilla 3, siempre que el dataset no haya cambiado entretanto. `--json` imprime el documento
`SplitPreview`, con el reporte en `report`. MCP lo ofrece como `preview_split`; REST y el navegador
no, ver [surfaces.md](surfaces.md#intended-limits).

## Costo medido

En la [línea base registrada](performance.md#the-recorded-baseline), publicar 5,000 activos con
15,000 etiquetas tardó 2.7 s, verificarlos (recalcular el hash de 594 MB de blobs) 0.6 s, y calcular
las particiones 0.1 s. Una secuencia de 3,000 fotogramas con 36,000 cajas con track se publicó en
9.5 s con un pico de RSS de 272 MiB. Una exportación `ultralytics` de las 5,000 imágenes se escribió
en 1.7 s, y el zip que añade la tarea en segundo plano tardó otros 11 s. Mientras ambos existen,
una exportación necesita cerca del doble de su tamaño en disco libre. Los umbrales y tamaños no
probados están en [performance.md](performance.md#thresholds).

## Lo que deliberadamente no está

- **No hay `delete`.** Una release es el artefacto inmutable. Solo la elimina borrar su proyecto,
  cuya cascada la arrastra; aun así, el blob del manifiesto sobrevive, porque
  [los blobs nunca se borran](projects.md).
- **No hay `confirm=`.** Ese control sirve para destruir datos, y publicar no destruye nada. No es
  una tercera excepción a `ConfirmationRequired`.
- **No hay entrada en el registro de cambios.** El [registro del dataset](datasets.md) anota las
  mutaciones del trunk, y publicar no muta nada en él. «Hubo una release» es un
  [evento de dominio](events.md) (`ReleasePublished`, con el hash del manifiesto), no una entrada
  de curaduría.
- **No hay ninguna mutación.** `Release` es un modelo congelado, así que el rechazo pertenece al
  tipo y no a un método de servicio que se podría olvidar.

## Exportación

`Exporter.export(release, manifest, dest)` recibe el manifiesto junto a la release en vez de sacarlo
de ella: una `Release` solo *nombra* su documento, así que un exportador que recibiera solo la
release tendría un hash y ninguna forma de resolverlo. El cliente lo resuelve con
`ReleaseService.manifest`. La normalización de coordenadas que exija un formato ocurre en el
exportador, nunca en el dominio.

### El kernel recibe un plugin; no lo busca

`ReleaseService.export(release_id, exporter, dest, *, allow_lossy=False, allow_non_empty=False)` recibe una **instancia de
`Exporter`**, nunca un nombre de formato, y esto es estructural, no estilístico: import-linter
prohíbe que `visionset.kernel` importe `visionset.formats`. Por eso, resolver un nombre a una
implementación le corresponde a quien armó la llamada.

Eso ocurre en `visionset.formats.registry`: `exporters()` recorre el grupo de puntos de entrada
`visionset.formats` y `pick(installed, name)` rechaza un nombre desconocido con
`ExportFormatNotFound`. El descubrimiento usa `importlib.metadata`, nunca un mapa fijo en el código
ni una cadena `if fmt == "coco"`, porque esa es toda la promesa de los plugins: una distribución de
terceros se registra en el mismo grupo y es indistinguible de una integrada. El grupo también
contiene importadores, así que el resultado se filtra con `isinstance(plugin, Exporter)` y no con
una convención de nombres.

### `lossy` lo declara el formato, una sola vez

`Exporter.lossy` declara que el formato descarta información que el kernel puede representar: una
variante de geometría, un tipo de atributo, la procedencia por anotación. Es una propiedad del
**formato** y no de una release en particular: un formato de solo cajas pierde un polígono, tenga
el dataset actual alguno o no, y preguntarlo por release obligaría a responder de nuevo en cada
exportación, con respuestas distintas según cambiaran los datos.

Una exportación que perdería algo lanza `LossyExportNotConsented`, salvo que el cliente pase
`allow_lossy=True`. Es una tercera palabra junto a `confirm=` y `allow_destructive=`, y las tres
nunca comparten un `except`: `confirm=` protege contra destruir datos, `allow_destructive=` contra
estrechar un contrato, y esta contra emitir una *copia* incompleta de algo que queda exactamente
como estaba. El rechazo ocurre antes de crear nada, así que una exportación rechazada no deja un
directorio a medio escribir.

### Qué puede representar un formato y qué contiene esta release

`lossy` es una afirmación general que nadie puede comprobar. `Exporter.supported_geometries` es su
mitad comprobable: el conjunto de miembros de `GeometryType` que el formato puede escribir. A su
lado está `supported_modalities`: las modalidades de activo que el formato puede escribir, que se
evalúan más abajo.

`ReleaseService.check_export(release_id, exporter)` evalúa el **manifiesto congelado** de una
release contra la declaración de un formato y devuelve un `ExportCompatibility`:

```json
{
  "release_id": "…", "format": "yolov5-yaml", "compatible": false,
  "format_is_lossy": true, "consent_required": true,
  "excluded_annotations": 40, "excluded_assets": 40,
  "degraded_annotations": 1204, "degraded_assets": 310,
  "classes": [
    {"label_class": "lane", "geometry": "polygon", "status": "degraded",
     "annotations": 1204, "assets": 310,
     "reason": "yolov5-yaml writes a polygon as its bounding box; the shape is lost",
     "cropped_by": null},
    {"label_class": "sign", "geometry": "bbox", "status": "supported",
     "annotations": 8800, "assets": 2400, "reason": null, "cropped_by": null},
    {"label_class": "weather", "geometry": "classification_tag", "status": "dropped",
     "annotations": 40, "assets": 40,
     "reason": "yolov5-yaml cannot place a classification_tag and drops it",
     "cropped_by": null}
  ],
  "dropped_modalities": [],
  "untagged_assets": 0
}
```

**Una fila por `(label_class, geometry)`, no por clase.** Una clase acepta un *conjunto* de
geometrías ([schemas.md](schemas.md)), y la respuesta de un formato puede variar entre ellas: una
clase etiquetada con cajas y con contornos es, para YOLO, una mitad escrita completa y otra escrita
reducida. Aporta dos filas. Una sola fila podría llevar solo uno de esos veredictos y describiría
mal la mitad de su propia salida, eligiera el que eligiera: el mismo defecto que tenía
`compatible: bool` antes de que lo reemplazaran tres estados, un nivel más abajo.

La única excepción es una receta cuyo cambio de tamaño recorta (`fill` o `center_crop`): las
etiquetas que elimina o recorta pasan a filas `dropped` y `degraded` propias, con `cropped_by`
nombrando la estrategia, así que una clase puede tener hasta tres filas para una geometría, y el
conteo de cada fila son las etiquetas que corresponden a su estado. `cropped_by` es nulo en las demás
filas. Ver [preprocessing.md](preprocessing.md#cropping-what-survives-the-cut).

Una clase declarada en el esquema que nadie usó igual recibe una fila por geometría, en cero. Cero
no excluye nada, así que nunca vuelve incompatible un reporte, por poco soportada que esté su forma.

### Descartado no es degradado, y una sola palabra para ambos era mentira

`status` tiene tres valores, y el motivo es #158. Hasta entonces una clase era `supported: true` o
`supported: false`, y dos partes del sistema, cada una internamente coherente, leían esa única
palabra con dos intenciones distintas:

- `_compatibility` leía «no está en `supported_geometries`» como **no estará en la salida**, y lo
  contaba en `excluded_annotations`.
- Los exportadores de YOLO y VOC leían la misma declaración como **conviértelo en algo que pueda
  escribir**, y emitían el polígono como su caja delimitadora alineada a los ejes: una capacidad
  real que #62 y #414 incluyeron a propósito, documentada en los docstrings de ambos módulos.

Así, a un usuario que exportaba una release de 3 cajas, 2 polígonos y 1 tag se le decía que se
perderían tres anotaciones, daba su consentimiento y recibía **cuatro filas de etiquetas donde la
API contenía dos cajas exportables**. Las dos extra llevaban el nombre de clase del propio polígono
y estaban bien formadas en todo lo que un validador puede comprobar: cada índice real, cada
coordenada dentro del rango. Nada estaba corrupto; simplemente no era lo que prometía el reporte.

La solución es de vocabulario, no de capacidad. `Exporter` declara dos conjuntos de geometrías:

- **`supported_geometries`**: se escriben tal como son.
- **`degraded_geometries`**: se escriben habiendo perdido algo que el kernel podía representar.
  `{obb, polygon}` para `yolov5-yaml`, `darknet` y `voc`, cada una escrita como su caja
  delimitadora alineada a los ejes; `{polygon}` para `segmentation-png` y `coco-panoptic`, que
  rasterizan un polígono en sus mapas de píxeles; y vacío para `coco`, que escribe tal cual una
  caja, un polígono, una máscara (como RLE) y puntos clave, y descarta una caja rotada, una
  polilínea, un tag de clasificación y las geometrías 3D; para `yolo-obb` y `dota`, que escriben
  tal cual una caja rotada y descartan todo lo demás; para `labelme`, que escribe tal cual cajas y
  polígonos y descarta todo lo demás; para `createml`, `open-images` y `tfrecord`, que escriben
  tal cual las cajas y descartan todo lo demás; y para `cvat-images` y `cvat-video`, que escriben
  una caja rotada como una caja de CVAT con su `rotation`. Los dos conjuntos son disjuntos, y gana
  `supported` si un plugin declara ambos, porque resolver una contradicción hacia la afirmación más
  débil reportaría una pérdida que no ocurre.

Una geometría que no está en ningún conjunto se **descarta**. `excluded_annotations` cuenta solo
las descartadas (el número de lo que desaparece es el que vale la pena tener con ese nombre), y
`degraded_annotations` va a su lado. `compatible` es falso en ambos casos, así que **el control
`allow_lossy` no se movió**: un polígono aplanado a una caja perdió su forma, y el consentimiento
que siempre exigió sigue siendo obligatorio. Solo la contabilidad se volvió veraz.

Lo que conviene conservar es su protección: `tests/formats/test_report_agreement.py`
exporta la misma release con **todos los formatos instalados** y cuenta las anotaciones en los
archivos de etiquetas, documentos XML y JSON de COCO escritos. Verifica que `excluded_annotations`
sea igual a lo que realmente falta en los artefactos, en vez de repetir un número esperado. Un
cuarto exportador o bien incorpora ahí un contador o se declara que no escribe, y la prueba falla
hasta que alguien elija: así deja de ser posible un formato que convierte en silencio.

Hay tres propiedades más, que son decisiones y no detalles.

**Una clase con cero anotaciones no excluye nada**, sea cual sea su estado. Un esquema que declara
`mask` y no contiene máscaras se conserva completo en un formato que no puede escribirlas. La fila
se publica igual, con sus ceros, porque «este formato no puede escribir máscaras y no tienes
ninguna» es una respuesta que alguien está buscando.

**Los conteos son por clase y hay dos.** `annotations` es lo que se perdería y `assets` es la
amplitud de la pérdida: mil etiquetas en mil imágenes y las mismas mil en diez dan el mismo total y
un dataset muy distinto, que es el argumento que ya hace `DatasetStats`.

**Se calcula desde el manifiesto, nunca de la membresía en vivo.** Una exportación describe
una release, y una release es un snapshot: quitar después un activo del trunk al curarlo no cambia
la respuesta. Por eso un mismo documento puede mostrarse en un diálogo de consentimiento,
adjuntarse a un rechazo y escribirse en la salida sin tres oportunidades de discrepar.

**La modalidad se evalúa primero, desde el manifiesto.** Un `ManifestAsset` de la versión 5
registra su modalidad, y un activo cuya modalidad el formato no lista en `supported_modalities`
queda completo fuera de la salida. Recibe una fila por modalidad en `dropped_modalities`
(`modality`, `assets`, `annotations` y un `reason`), se cuenta en `excluded_assets` y
`excluded_annotations`, y vuelve incompatible el reporte, así que la exportación necesita
`allow_lossy`. Sus etiquetas no aparecen en ninguna fila de `classes`, que solo evalúan lo que
llega al formato, y la exportación nunca entrega ese activo al plugin ni lee su blob: una
exportación de imágenes no se rechaza porque falte el blob de un escaneo. Un plugin que no declara
`supported_modalities`, como ocurría con todos antes de que existieran los escaneos, escribe
imágenes: se sigue descubriendo, y los escaneos de una release se reportan descartados para él en
vez de romper la exportación. `kitti` es el único formato instalado que escribe una nube de puntos,
y no escribe nada más, así que reporta las imágenes de una release descartadas por conteo, y todos
los demás formatos reportan descartados sus escaneos.
Se rechaza, como se explica abajo, una release cuyas etiquetas están todas en activos que un
formato no puede abrir; una sin ninguna etiqueta aún se exporta, y si no reciben ningún activo, los
dialectos `ultralytics`, `yolo-obb`, `yolov5-yaml` y `darknet` no escriben descriptor, porque no
existe ninguna partición que su clave `train` pueda nombrar.

**Un formato solo de tracks descarta lo que ningún track observa.** Un formato puede declarar
`tracked_only`, como hacen [`mot`](#the-motchallenge-format) y
[`cvat-video`](#the-cvat-xml-formats), porque una fila MOT o una forma de track de CVAT es una
observación de un track. Una etiqueta que ese formato escribiría en otro caso y que ningún track de
la release observa deja su fila por una fila `dropped` propia, con sus conteos y un motivo que dice
que ningún track la observa; así, una caja sin track se cuenta en `excluded_annotations` y pide
consentimiento como cualquier otra pérdida.

**Un formato de un solo tag conserva un tag por activo.** Un formato puede declarar `single_tag`,
como hace [`classification-dir`](#the-classification-dir-format), porque un directorio de clases da
a una imagen una sola clase. De los tags de un activo se conserva el primero por nombre de clase en
orden de puntos de código; cada uno de los demás deja su fila por una fila `dropped` propia, contada
en `excluded_annotations`. Un activo sin tag que conservar no se escribe y se cuenta en
`untagged_assets`, salvo que una [selección de clases](#class-selection) le haya quitado todos sus
tags; también se cuenta en `excluded_assets` solo si además lleva una etiqueta que el formato
descarta. Un `untagged_assets` distinto de cero vuelve incompatible el reporte y se nombra en el
rechazo, así que cualquiera de las dos pérdidas pide consentimiento.

### Solo se exige consentimiento ante una pérdida real de la release

`export` rechaza con `LossyExportNotConsented` cuando el reporte indica que esta release perdería
algo: una etiqueta descartada o reducida, un activo omitido, o una faceta que sus etiquetas
escritas contienen y que cubre la declaración `lossy` del formato. Un formato declara qué cubre esa
declaración en `loses`, un conjunto de `ExportFacet`: atributos, confianza, procedencia (cualquiera
salvo `human`, o un `model_ref`), tracks, secuencias, grupos, calibración, nombres de puntos clave,
visibilidad de vértices (una polilínea que registra un estado por punto) y vértices sin evaluar
(una polilínea que registra `unlabeled` para un punto); el reporte lista en `uncarried` las que
contiene esta release. `ultralytics`, `yolo-obb`, `coco-panoptic`, `tusimple`, `culane`,
`curvelanes` y `bdd100k-lane` las declaran todas, así que una release solo de cajas rotadas con
etiquetas humanas se exporta a `yolo11-obb` sin preguntar; un formato que pierde toda la visibilidad
de vértices la reporta sola, sin vértices sin evaluar al lado. `openlane-2d` declara todas las
facetas salvo la visibilidad de vértices, los tracks y las secuencias que escribe, y agrega tracks
y secuencias para una release que contiene una secuencia que no puede disponer como segmento, así
que las facetas que un formato pierde solo en algunas releases se nombran solo en esas.
Un formato con pérdida que no nombra nada de lo que pierde pregunta siempre, porque su pérdida no se
puede comprobar; un formato que se declara sin pérdida igual no puede descartar en silencio una
geometría que nunca afirmó escribir.

El mapa de profundidad de una imagen se reporta diga lo que diga `lossy`. Una release que contiene
uno nombra `depth` en `uncarried` para un formato que no escribe mapas de profundidad, `coco`
incluido, y para una exportación a través de una receta de preprocesamiento con un paso cuya regla
de profundidad es `dropped`
([mapas de profundidad en una receta](preprocessing.md#depth-maps-through-a-recipe));
nombra `depth_precision` para un formato que cuantiza el mapa, como hace `kitti-depth`. Ambos piden
consentimiento. Una release sin mapas de profundidad reporta y exporta exactamente como antes de que
existiera la profundidad. Ver [los formatos de profundidad](#the-depth-formats).

La transcripción de una región de texto se reporta igual. Una release cuyas etiquetas escritas
incluyen una de una clase que designa texto nombra `transcription` en `uncarried` para todos los
formatos salvo los que declaran `writes_text` o `keeps_text_attributes`, y pide consentimiento.
`coco` y `cvat-images` escriben completos todos los atributos de cadena y booleanos y los leen de
vuelta, así que la cadena y su legibilidad sobreviven y no se pregunta nada por ellas; una entrada
de `format_notes` indica que no se escribe la designación de texto de la clase, así que una
importación no crea ninguna clase de texto. Ver [el formato ICDAR 2015](#the-icdar-2015-format).

El reporte declara esa regla como un campo. `consent_required` es `not compatible`, o `uncarried`
no vacío, o un formato con pérdida sin `loses`, calculado una sola vez donde se arma el reporte, y
`export` se controla por ese campo y por nada más, así que `check_export` y el rechazo no pueden
discrepar. `compatible` conserva su significado, el veredicto sobre *esta release*: un formato con
pérdida ante una release que conserva completa pero cuyas etiquetas tienen atributos reporta
`compatible: true, consent_required: true` y nombra `attributes` en `uncarried`. Quien pregunte
«¿`export_release` pasará sin `allow_lossy`?» debe leer `consent_required`, nunca `compatible`.
`tests/kernel/test_export_consent_parity.py` obliga a ambos a una sola respuesta para cada formato
registrado. El campo es aditivo en la respuesta HTTP, y un archivo de reporte escrito antes de que
existiera se lee con el campo derivado por esa misma regla; un cliente que lo ignore se comporta
como antes.

`format_notes` lista lo que cada exportación del formato escribe en vez de algo que ninguna
release contiene, en palabras del propio exportador; no pide consentimiento. `kitti` nombra ahí su
calibración de relleno, así que `export --check` y `check_export` lo declaran antes de que se
escriban los archivos.

El rechazo lleva el reporte, así que el cliente puede decir a qué consiente sin preguntar dos
veces: `LossyExportNotConsented.compatibility` en Python, y `detail.compatibility` en el 409 de la
API, en la envoltura de error de MCP y en el rechazo `--json` de la CLI.

### Una exportación sin etiquetas se rechaza, haya o no consentimiento

El consentimiento acepta una pérdida. Una exportación que descartaría **todas** las etiquetas de la
release (cada fila del reporte `dropped`, sea por el formato, el destino, una regla de solo tracks o
de un solo tag, o la modalidad) no es una copia con pérdida de la release, sino un conjunto de
imágenes que se leen como negativos, así que `export` y `require_export_consent` la rechazan con
`409 EXPORT_SOURCE_UNREADABLE` antes de escribir nada, con o sin `allow_lossy`, y antes de cualquier
rechazo de receta, y `assess_recipe` y `check_export` responden con ese rechazo. Una receta que la
exportación rechaza se rechaza también antes de pedir consentimiento; `check_export` lo lanza,
salvo un paso que la tarea del destino no puede atender (`AUGMENTATION_INCOMPATIBLE`), que responde
como `refusal` en el reporte. El mensaje cuenta las etiquetas y nombra las geometrías (o la
modalidad) que un destino o formato debe admitir en su lugar, y el catálogo de destinos de
exportación lista cuáles las admiten: `yolo-obb`, `dota` y los destinos `*-obb` para cajas rotadas,
`segmentation-png` para máscaras. Cuando un formato solo de tracks descarta etiquetas porque ningún
track las observa, el mensaje también las cuenta e indica observarlas en tracks y publicar de nuevo
([desde cajas dibujadas sin track](#from-boxes-drawn-without-a-track)).
`check_export` igual responde con el reporte, con todas las filas `dropped`, su `refusal` con la
frase de la exportación y `consent_required` en falso, porque ningún consentimiento lo resuelve. Un
destino descarta una forma que no admite aun cuando su formato la escribiría reducida (`yolov4` o el
destino `voc` ante un polígono, que el formato `darknet` o `voc` escribe como su caja), porque al
plugin nunca se le entrega. Una release sin ninguna etiqueta, con todos sus activos como negativos
revisados, no se rechaza, y una exportación que escribe alguna etiqueta pide consentimiento por
el resto exactamente como antes. La regla se aplica en el servicio de releases, así que el SDK, REST,
la CLI y MCP rechazan igual.

### Cada exportación escribe su propio reporte

Una exportación exitosa escribe **`visionset-export-report.json`** en la raíz de `dest`: el mismo
documento, clave por clave. Es un archivo del kernel y no del formato, así que se escribe *después*
de que corre el plugin (un plugin que limpie su propio subdirectorio se lo llevaría) y se
**excluye de `ExportResult.file_count` en ambos sentidos**: no se cuenta al escribirlo y se omite si
una ejecución anterior dejó uno. Así se mantiene cierto que «un exportador que no escribe nada
reporta cero», y exportar dos veces en el mismo directorio es coherente consigo mismo.

### Selección de clases

Una exportación puede escribir solo algunas clases de una release. `--include-class NAME` conserva
las clases nombradas y `--exclude-class NAME` las quita; ambas se pueden repetir y nunca se
combinan. Funcionan con `--check`, `--json`, `--target`, `--format` y `--recipe`, y `recipe assess`
admite las mismas dos opciones. `check_export`, `export_release` y `assess_recipe` de MCP reciben
`include_classes` y `exclude_classes` como listas de nombres, y por REST los parámetros de consulta
repetibles `include_class` y `exclude_class` van en `GET /releases/{id}/export-compatibility`,
`POST /releases/{id}/recipe-assessment` y `POST /releases/{id}/export`. La pantalla de exportación
del navegador aún no la ofrece; la API REST sí.

```
$ visionset export --project road-signs --release v1 --target yolo11 --check --exclude-class person
CLASS  GEOMETRY  STATUS     ANNOTATIONS  ASSETS  REASON
car    bbox      supported  1            1
truck  bbox      supported  1            1
Classes: 2 exported, 1 excluded by request (2 annotation(s) on 2 asset(s)). Not a loss; needs no --allow-lossy.
Exported, in release order: car, truck.
Excluded: person (2 on 2 asset(s)).
ultralytics carries everything this release holds.
```

Los nombres se resuelven contra las clases **congeladas** de la release, las de su manifiesto, nunca
contra el esquema en vivo, así que una clase renombrada o eliminada tras publicar aún se resuelve por el
nombre con el que se publicó. El formato recibe las clases retenidas en el orden congelado de la
release y las numera según sus propias reglas: manda el vocabulario de clases escrito en la salida.
Los dialectos YOLO numeran las clases retenidas de forma contigua desde 0 en ese orden, así que
excluir una clase intermedia renumera las siguientes. Para `car`, `person` y `truck`,
`--format ultralytics` escribe `0: "car"`, `1: "person"`, `2: "truck"` en `data.yaml`; con
`--exclude-class person` escribe `0: "car"`, `1: "truck"`. Una línea de etiqueta
`2 0.625000 0.166667 0.125000 0.166667` pasa a ser `1 0.625000 0.166667 0.125000 0.166667`, y un
archivo con una línea `person` y una línea `car` conserva solo la línea `car`. Otros formatos
numeran según sus reglas (por ejemplo, los ID de categoría de COCO desde 1), así que el reporte
nombra las clases retenidas y nunca un número.

Cada activo se entrega al formato, y las particiones son las de la propia release. Uno que
quede sin etiquetas se escribe como negativo donde el formato escribe
negativos, como un archivo de etiquetas vacío en los dialectos de detección YOLO. La única excepción
es un árbol de directorios por clase (clasificación de `ultralytics`), que no tiene directorio para
una imagen sin tag y no la escribe: se omite una imagen a la que la selección le quitó todos sus
tags. Eso también fue pedido, así que se cuenta en `affected_assets` y no en `untagged_assets`, y no
pide consentimiento; una imagen que no tenía tags antes de la selección se sigue contando en
`untagged_assets` y sigue pidiéndolo. Las etiquetas y tracks de las clases excluidas se quitan de lo
que ve el formato; la release no se toca, y su `manifest_hash` es el mismo después. El recorte se
aplica al manifiesto antes de entregarlo al plugin, así que una [receta](#a-recipe-at-export), el
balanceo de clases y la aumentación trabajan solo con las anotaciones retenidas. Un balanceo
`class_target` que nombre una clase excluida se rechaza en vez de planificarse, así que un reporte
de balanceo nunca nombra una clase eliminada; un balanceo uniforme apunta solo a las clases
retenidas.

**Excluir una clase es un pedido, no una pérdida.** Nunca aparece en `excluded_annotations` ni en
`excluded_assets`, nunca vuelve `compatible` falso ni `consent_required` verdadero, y no necesita
`--allow-lossy`. También vale lo inverso: `allow_lossy` no sustituye una selección ni aprueba nada
sobre ella. Lo que el formato mismo no puede representar se sigue evaluando, sobre la exportación
reducida.

Una selección se rechaza con `INVALID_CLASS_SELECTION` (422) cuando un nombre no es una clase
congelada, cuando se dan a la vez `include` y `exclude`, cuando un nombre está en blanco, cuando no
deja ninguna clase, cuando eliminaría todas las etiquetas de una release que las tiene, o cuando la
receta de la exportación tiene un objetivo de balanceo en una clase que elimina. No se escribe nada:
la CLI imprime `Error: ...`, sale con 1 y no crea el directorio de salida, y por REST el rechazo
llega antes de que exista una tarea. La tarea de exportación en cola lleva la selección por valor en
su payload, como `class_selection: {include, exclude}`, validada antes de crear la tarea; la
comprobación previa y el worker aplican la misma selección.

El registro es `class_selection`, una clave del reporte de compatibilidad: en el nivel superior de
lo que responden `check_export`, `export --check --json` y
`GET /releases/{id}/export-compatibility`, y de `visionset-export-report.json` (que una exportación
REST escribe en su archivo comprimido), y bajo `compatibility` en el resultado de una exportación
(`export --json`, `export_release` de MCP):

| Campo | Significado |
| --- | --- |
| `include`, `exclude` | El pedido normalizado: sin espacios extremos, sin duplicados y ordenado |
| `exported_classes` | Los nombres de clase retenidos, en el orden congelado de la release |
| `excluded_classes` | Cada clase eliminada como `{name, annotations, assets}`, en orden congelado; una sin uso cuenta cero |
| `removed_annotations` | Anotaciones de las clases eliminadas |
| `affected_assets` | Activos que perdieron al menos una etiqueta |
| `removed_tracks` | Tracks de las clases eliminadas |

La clave está ausente, no nula, en una exportación de todas las clases. Un reporte con selección es
`report_version` 5; uno sin ella escribe la versión de siempre, 3, o 4 cuando una receta lee
etiquetas.

### Una receta en la exportación

`ReleaseService.export(..., recipe=, recipe_name=, drivers=)` aplica una
[receta de preprocesamiento](preprocessing.md): cada imagen se redimensiona como indica la receta, y
las variantes aumentadas de las imágenes de entrenamiento se escriben junto a sus originales como
`<hash>-aug<k>`. La receta es un valor del que la exportación toma un snapshot (el reporte lleva la
especificación con la que corrió, su hash, la versión de Pillow, los drivers, el plan de cada
variante y, en una receta que [balancea clases](preprocessing.md#balancing-classes), las etiquetas
de entrenamiento de cada clase antes y después; consulta
[el reporte](preprocessing.md#naming-counting-and-the-report), versión 3), así que editar o borrar
después la receta guardada no cambia nada aquí. El balanceo cambia cuántas variantes recibe una
imagen de entrenamiento, nunca la release, su manifiesto ni la partición de un activo. El recorte
anterior corre primero y la receta corre sobre lo que queda, así que una geometría que el destino
descarta nunca puede hacer que un paso rechace; el consentimiento se pide antes de cualquier
transformación. `check_export(..., recipe=)` rechaza ahora lo que la exportación rechazaría:
`AugmentationRequiresSplit` para una receta con aumentación sobre una release publicada sin
particiones, `PreprocessingStepUnsupportedGeometry` para un paso que no puede mover una geometría
que la exportación llevaría, y `AugmentationIncompatible` para cualquier otro paso que el
[resolvedor de compatibilidad](preprocessing.md#which-step-serves-which-label) rechace, entre otros
motivos, porque el destino entrena una etiqueta para una tarea que la operación no atiende. Una receta lee y
escribe imágenes, así que una exportación que entregaría un escaneo al formato rechaza la receta, en la
comprobación y en la exportación, con `ExportSourceUnreadable`. `ExportResult` separa
`source_file_count` de `augmented_file_count`, y `preprocessing` en el reporte asocia cada imagen
escrita con su activo de origen.

`ReleaseService.assess_recipe(release_id, exporter, recipe, target=, drivers=)` hace la misma
pregunta sobre una receta en borrador y responde en vez de lanzar una excepción: los veredictos del resolvedor y
luego o los archivos que la exportación escribiría o el rechazo que lanzaría con `allow_lossy`, como
su código de error y mensaje. Ejecuta la transformación que ejecuta `check_export`, y luego el
formato mismo en un directorio temporal, y solo captura los rechazos de receta listados arriba, así
que ambos no pueden discrepar. `source_files` y `augmented_files` son iguales a
`source_file_count` y `augmented_file_count` de la exportación, porque ambos cuentan las imágenes
que lee el formato. El consentimiento no se evalúa: la pérdida por la que un formato con pérdida o un
cambio de tamaño con recorte pide `allow_lossy` es la respuesta de `check_export`. Una release
desconocida o un manifiesto dañado siguen lanzando una excepción. Por REST es
`POST /releases/{id}/recipe-assessment`, con la especificación como cuerpo, en la forma en que se
guarda una receta, y el `target` o `format` de la exportación; `recipe assess` de la CLI y
`assess_recipe` de MCP responden desde la misma llamada. Ver
[preprocessing.md](preprocessing.md#which-step-serves-which-label).

El reporte que escribe una exportación con aumentación registra el plan de cada variante, para poder
comprobarlo después: `replay_report(raw, drivers)` en `visionset.kernel.services` lee un reporte de
cualquier versión y lo reproduce contra los drivers instalados, que es lo que llaman
`visionset recipe replay` y `replay_export_report` de MCP. Ver
[determinismo](preprocessing.md#determinism-and-its-scope).

### Destinos de exportación

La unidad de exportación que ve el usuario es el **destino**: el modelo que entrenará la release. Un
destino se resuelve en exactamente un formato (el *dialecto* que escribe la gramática de su
descriptor), y un modelo con dos entrenadores posibles recibe dos destinos con nombre, nunca un
selector en tiempo de ejecución. Cada formato instalado declara en el puerto `Exporter` los destinos
para los que escribe, y un formato que no es de un entrenador declara un destino con su propio
nombre, familia `other`, así que toda exportación se direcciona igual. El kernel deriva el catálogo
de esas declaraciones; `GET /export-targets`, `visionset target list` y la herramienta
`list_export_targets` presentan la misma derivación, y nada mantiene una lista a mano. El registro
rechaza un destino declarado por dos formatos instalados (`ExportTargetConflict`) y un destino que
promete una geometría que su formato nunca escribe (`InvalidExportTarget`), al descubrir los plugins y
no en la primera exportación.

El catálogo que incluye este build, generado desde las declaraciones con
`scripts/export_target_catalog.py` y mantenido al día por un control de desviación:

<!-- export-targets:begin — generated by scripts/export_target_catalog.py; do not edit -->
| Destino | Etiqueta | Familia | Formato | Tareas | Geometrías | Tamaño recomendado | Estrategia |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `bdd100k-lane` | bdd100k-lane | `other` | `bdd100k-lane` | — | polyline | — | — |
| `classification` | classification | `other` | `classification` | — | classification_tag | — | — |
| `classification-dir` | classification-dir | `other` | `classification-dir` | — | classification_tag | — | — |
| `coco` | coco | `other` | `coco` | — | bbox, keypoints, mask, polygon | — | — |
| `coco-panoptic` | coco-panoptic | `other` | `coco-panoptic` | — | mask, polygon | — | — |
| `createml` | createml | `other` | `createml` | — | bbox | — | — |
| `culane` | culane | `other` | `culane` | — | polyline | — | — |
| `curvelanes` | curvelanes | `other` | `curvelanes` | — | polyline | — | — |
| `cvat-images` | cvat-images | `other` | `cvat-images` | — | bbox, classification_tag, obb, polygon, polyline | — | — |
| `cvat-video` | cvat-video | `other` | `cvat-video` | — | bbox, obb, polygon, polyline | — | — |
| `depth-tiff` | depth-tiff | `other` | `depth-tiff` | — | depth map | — | — |
| `dota` | dota | `other` | `dota` | — | obb | — | — |
| `icdar2015` | icdar2015 | `other` | `icdar2015` | — | bbox, obb, polygon | — | — |
| `kitti` | kitti | `other` | `kitti` | — | cuboid_3d | — | — |
| `kitti-depth` | kitti-depth | `other` | `kitti-depth` | — | depth map | — | — |
| `labelme` | labelme | `other` | `labelme` | — | bbox, polygon | — | — |
| `mot` | mot | `other` | `mot` | — | bbox | — | — |
| `open-images` | open-images | `other` | `open-images` | — | bbox | — | — |
| `openlane-2d` | openlane-2d | `other` | `openlane-2d` | — | polyline | — | — |
| `segmentation-png` | segmentation-png | `other` | `segmentation-png` | — | mask, polygon | — | — |
| `tfrecord` | tfrecord | `other` | `tfrecord` | — | bbox | — | — |
| `tusimple` | tusimple | `other` | `tusimple` | — | polyline | — | — |
| `voc` | voc | `other` | `voc` | — | bbox | — | — |
| `yolo-depth` | yolo-depth | `other` | `yolo-depth` | — | depth map | — | — |
| `yolo-obb` | yolo-obb | `other` | `yolo-obb` | — | obb | — | — |
| `yolo11` | YOLO11 | `ultralytics-yolo` | `ultralytics` | classify, detect, pose, segment | bbox, classification_tag, keypoints, polygon | 640×640 | letterbox |
| `yolo11-obb` | YOLO11-OBB | `ultralytics-yolo` | `yolo-obb` | obb | obb | 640×640 | letterbox |
| `yolo12` | YOLO12 | `ultralytics-yolo` | `ultralytics` | classify, detect, pose, segment | bbox, classification_tag, keypoints, polygon | 640×640 | letterbox |
| `yolo12-obb` | YOLO12-OBB | `ultralytics-yolo` | `yolo-obb` | obb | obb | 640×640 | letterbox |
| `yolo26` | YOLO26 | `ultralytics-yolo` | `ultralytics` | classify, detect, pose, segment | bbox, classification_tag, keypoints, polygon | 640×640 | letterbox |
| `yolo26-depth` | YOLO26-Depth | `ultralytics-yolo` | `yolo-depth` | depth | depth map | 640×640 | letterbox |
| `yolo26-obb` | YOLO26-OBB | `ultralytics-yolo` | `yolo-obb` | obb | obb | 640×640 | letterbox |
| `yolov10` | YOLOv10 | `ultralytics-yolo` | `ultralytics` | detect | bbox | 640×640 | letterbox |
| `yolov3` | YOLOv3 | `ultralytics-yolo` | `ultralytics` | detect | bbox | 640×640 | letterbox |
| `yolov4` | YOLOv4 | `community-yolo` | `darknet` | detect | bbox | 416×416 | stretch |
| `yolov5` | YOLOv5 | `ultralytics-yolo` | `ultralytics` | classify, detect, segment | bbox, classification_tag, polygon | 640×640 | letterbox |
| `yolov6` | YOLOv6 | `ultralytics-yolo` | `ultralytics` | detect | bbox | 640×640 | letterbox |
| `yolov7` | YOLOv7 | `community-yolo` | `yolov5-yaml` | detect | bbox | 640×640 | letterbox |
| `yolov8` | YOLOv8 | `ultralytics-yolo` | `ultralytics` | classify, detect, pose, segment | bbox, classification_tag, keypoints, polygon | 640×640 | letterbox |
| `yolov8-obb` | YOLOv8-OBB | `ultralytics-yolo` | `yolo-obb` | obb | obb | 640×640 | letterbox |
| `yolov9` | YOLOv9 | `ultralytics-yolo` | `ultralytics` | detect, segment | bbox, polygon | 640×640 | letterbox |
<!-- export-targets:end -->

`tasks` es el vocabulario del entrenador limitado a lo que una exportación para el destino atiende:
cada tarea que lista se alimenta de una geometría que lleva, y una prueba lo verifica para todos los
destinos instalados. Por eso no se lista una tarea de entrenador para la que ningún formato escribe:
`semantic` no aparece en ningún destino, `depth` solo en `yolo26-depth`, que escribe
[`yolo-depth`](#the-depth-formats), y la tarea `obb` de los entrenadores YOLOv8, 11, 12 y 26 la
atienden sus propios destinos, `yolov8-obb`, `yolo11-obb`, `yolo12-obb` y `yolo26-obb`, que escribe
[`yolo-obb`](#the-rotated-box-formats), y no `yolov8`, `yolo11`, `yolo12` ni `yolo26`, que el
dialecto `ultralytics` escribe sin ángulo. `geometries` es lo que lleva una exportación dirigida al
destino, que nunca es más amplio que lo que escribe el formato y es más estrecho donde el entrenador
no tiene tarea para una forma. `mask` no tiene tarea de entrenador pero es exportable:
`segmentation-png` la escribe como PNG de índices de clase, la vía de salida de las máscaras
semánticas; no se declara ningún destino YOLO semántico. Los puntos clave, y por tanto `pose`, los
escriben los destinos que listan `keypoints`.

**Un destino estrecha su formato.** `check_export`, `require_export_consent` y `export` admiten un
`target` opcional, y una geometría que el formato escribe completa pero para la que el entrenador del
destino no tiene tarea se reporta `dropped` con un motivo que nombra el destino, consentida por el
mismo control `allow_lossy` que cualquier otra pérdida. La exportación cumple entonces el descarte
que promete el reporte: al plugin se le entrega el manifiesto sin todas las anotaciones que el
destino no lleva, porque el puerto no tiene una palabra para un destino y una promesa del reporte no
debe depender de que cada plugin lea una declaración que no puede ver. El vocabulario de clases queda
completo, porque el índice de clase es del esquema congelado. El reporte y `ExportResult` registran
`target` (`null` cuando la exportación se dirigió solo a un formato), así que quien lea
`visionset-export-report.json` sabe qué pregunta responde.

**La tarea de cada exportación se deriva, nunca se elige.** `segment` cuando el destino la admite y
el manifiesto contiene algún polígono; si no, `classify` cuando el destino la admite y el manifiesto
contiene tags de clasificación y ninguna caja ni polígono; si no, `detect`. Como el manifiesto que
una exportación dirigida a un destino entrega al plugin ya contiene solo lo que el destino lleva, la
derivación y la declaración no pueden discrepar: una exportación `yolov10` de una release con
polígonos es un layout `detect` de sus cajas, y el reporte dice que los polígonos se descartaron.

### Los dialectos YOLO

Tres formatos escriben un dataset de detección YOLO y solo difieren en la gramática del descriptor;
el cuarto layout YOLO, OBB de Ultralytics, lo escribe [`yolo-obb`](#the-rotated-box-formats). Cada
uno es un *dialecto*: el identificador `format_name` de la API pública nombra la gramática del
descriptor, y el modelo que alguien entrenará (el *destino*) se resuelve en exactamente un dialecto.
`ultralytics` es lo que lee todo entrenador de YOLOv3 a YOLO26 de la línea Ultralytics;
`yolov5-yaml` es la gramática anterior que lee YOLOv7; `darknet` es el layout del framework Darknet
que lee YOLOv4. `yolo`, el nombre anterior de `ultralytics`, se acepta como alias hasta la versión
siguiente a la próxima, y luego se elimina. Todas las interfaces lo resuelven al mismo plugin y
reportan `format_name` como `ultralytics`; solo la CLI advierte, porque
`visionset export --format yolo` tiene un stderr donde decirlo.
`POST /releases/{id}/export?format=yolo` y `export_release(format="yolo")` lo aceptan en silencio,
sin texto de obsolescencia en la respuesta: una advertencia no tiene campo donde ir en un 202 ni en
el resultado de una herramienta.

El layout que comparten:

```
data.yaml
images/train/<content-hash>.png     labels/train/<content-hash>.txt
images/val/…                        labels/val/…
images/test/…                       labels/test/…
visionset-export-report.json
```

Cuatro decisiones de v1 no se conservan a propósito, y cada una era una forma de equivocarse en
silencio.

**Las clases vienen del esquema congelado, nunca de las anotaciones presentes.** v1 construía su
índice de clases ordenando los nombres que hallaba en las etiquetas, así que una clase aún sin usar
desaparecía de `data.yaml`; peor aún, dibujar la primera caja de una clase nueva *renumeraba todas
las demás*. Un modelo entrenado con una exportación y evaluado con la siguiente queda entonces mal
sin nada que lo reporte. Aquí el orden es `Manifest.classes`, el orden del esquema definido por el
proyecto y congelado al publicar, y cada clase recibe un índice, se use o no. Los índices son
posiciones en ese orden, así que son contiguos desde cero por construcción: ninguna clase tiene un
número propio que pueda dejar un hueco.

**Un error de lectura aborta.** v1 envolvía la lectura de la imagen en `except Exception: pass` y
escribía igual el archivo de etiquetas, así que un objeto perdido producía un conjunto de
entrenamiento al que le faltaba en silencio una imagen y con etiquetas que no apuntaban a nada. Toda
lectura pasa por el `ContentReader` que compone el kernel, y un blob faltante o indecodificable es
`409 EXPORT_SOURCE_UNREADABLE` y nombra el activo.

**Se requieren las dimensiones en píxeles.** v1 extraía `"WxH"` de una cadena y recurría a `(1, 1)`,
que no falla: divide por uno y escribe coordenadas en píxeles crudos en un archivo cuyo contrato
entero es que cada número sea una fracción. Un activo sin tamaño registrado se rechaza nombrándolo.

**Los archivos se nombran por hash de contenido.** v1 usaba el nombre de archivo original con un
sufijo `_2` para evitar duplicados, lo que hace depender la correspondencia del orden de iteración y
permite que una imagen importada desde dos directorios aparezca dos veces. Un hash es estable entre
máquinas y ejecuciones y no puede colisionar. El costo es que los nombres no son legibles para
personas, algo que un directorio destinado a un entrenador no necesita.

#### `ultralytics`

El descriptor tiene una clave por partición presente, `names` como mapeo desde el índice, y ninguna
clave `path`:

```yaml
train: images/train
val: images/val
test: images/test
names:
  0: "sign"
  1: "lane"
```

No hay `nc`; el entrenador cuenta el mapeo. El entrenador requiere tanto `train` como `val`, así que
una release publicada sin receta (un solo conjunto sin dividir) igual declara `val` y la apunta a las
imágenes de entrenamiento: eso dice «no hay conjunto reservado», mientras que omitir la clave diría
«este archivo está mal formado». `test` solo se escribe cuando contiene algo.

**No hay clave `path`, así que la exportación es portable.** Ultralytics resuelve un `path: .`
explícito contra el directorio de trabajo del proceso que carga (#1670). Sin él, `check_det_dataset`
usa el directorio que contiene el yaml, así que las rutas de las particiones se resuelven desde donde
esté la exportación: movida, renombrada, extraída de un archivo comprimido o en una ruta con
espacios. No se escribe ninguna ruta absoluta, y exportaciones equivalentes escriben bytes idénticos.
Entrena desde cualquier directorio pasando la ruta absoluta del descriptor, sin editarlo:

```bash
cd /anywhere && yolo detect train data=/data/road-signs-yolo/data.yaml model=yolo11n.pt
```

Esto se verificó con `check_det_dataset` de Ultralytics 8.4.231; otros consumidores que exijan una
clave `path` deben agregarla por su lado. Los descriptores escritos antes con `path: .` aún se
importan. `images/` → `labels/` es una sustitución de cadena en la ruta de imagen resuelta, no una
ubicación configurada, así que esos dos nombres de directorio son determinantes.

**La tarea se deriva de la release, nunca se elige.** Cada exportación se escribe para una de las
tareas del entrenador:

- `pose` cuando la release contiene alguna etiqueta de puntos clave; consulta
  [más abajo](#a-pose-export);
- `segment` cuando la release contiene algún polígono: cada polígono se escribe como sus vértices y
  cada caja como sus cuatro esquinas, así que nada localizado se reduce;
- `classify` cuando la release contiene tags de clasificación y ninguna caja ni polígono: la
  exportación es entonces el árbol de clases que lee el entrenador, `<fold>/<class>/<image>`, una
  copia de la imagen por cada tag que lleva, con un directorio por cada clase que admite tags, se
  haya usado o no, y sin `data.yaml`;
- `detect` en otro caso: `class cx cy w h` por caja, limitado a la imagen.

`supported_geometries` es `{bbox, polygon, classification_tag, keypoints}` y `degraded_geometries`
está vacío, así que una caja rotada se descarta: el layout de cajas orientadas que lee ultralytics es
[`yolo-obb`](#yolo-obb), un formato propio. Un tag junto a una etiqueta localizada no tiene layout
donde ir y no se escribe, así que el formato también declara
`solitary_geometries = {classification_tag}`: siempre que una caja o un polígono llega a la salida,
el reporte lista cada fila de tag como **descartada** y la cuenta en `excluded_annotations`, que es
lo que contienen los archivos de etiquetas. Una exportación de solo tags es un árbol de clases, y un
activo sin tag no se escribe: el reporte lo cuenta en `untagged_assets`. `lossy = True` con `loses`
nombrando cada faceta, así que se pide consentimiento solo cuando la release contiene una. Un activo
sin nada recibe un archivo de etiquetas **vacío** y no ninguno: ultralytics lee un archivo faltante
como «nadie miró» y uno vacío como «alguien miró y aquí no hay nada», y un detector necesita lo
segundo.

##### Una exportación de pose

Cuando la release contiene una etiqueta de puntos clave, cada fila de etiqueta es
`class cx cy w h x1 y1 v1 ... xN yN vN`, normalizada y limitada a la imagen, y el descriptor agrega
`kpt_shape: [N, 3]`:

```yaml
train: images/train
val: images/val
kpt_shape: [17, 3]
names:
  0: "person"
```

- **La caja se deriva.** El dominio guarda una etiqueta de puntos clave solo como sus puntos, así que
  la caja es la extensión ajustada de los puntos etiquetados (visibilidad `1` o `2`), limitada a la
  imagen; una etiqueta sin puntos etiquetados tiene una caja vacía en el origen. Al importar, la caja
  de la fila es una pérdida de `geometry`, nunca una segunda etiqueta.
- **La visibilidad es la de COCO.** `v` es el `0`, `1` o `2` guardado; una etiqueta que no registra
  visibilidad escribe `2` en cada punto, y un punto sin etiquetar se escribe `0 0 0`.
- **Sin nombres de puntos, sin esqueleto, sin `flip_idx`.** El formato no tiene lugar para los dos
  primeros, y el dominio no registra ningún emparejamiento izquierda-derecha para el tercero, así que
  la aumentación por volteo de un entrenador necesita un `flip_idx` agregado a mano. Es parte de por
  qué `lossy = True`.
- **Solo puntos clave, un solo conteo.** `kpt_shape` es un conteo para todo el archivo y una fila de
  pose tiene una sola forma, así que la exportación se rechaza con `409 EXPORT_SOURCE_UNREADABLE`,
  antes de escribir nada, cuando hay una caja o un polígono junto a los puntos clave o dos conteos de
  puntos; el mensaje nombra las clases. Un tag junto a ellos se descarta y se reporta, como junto a
  una caja. Para escribir en cambio las cajas de esa release, dirige la exportación a un destino sin
  pose (`yolov5`, `yolov9`, ...), que descarta los puntos clave y deriva `detect` o `segment`.
- **Qué destinos la llevan.** `yolo26`, `yolo12`, `yolo11` y `yolov8`, aquellos cuyo entrenador tiene
  una tarea de pose, listan `keypoints` en sus geometrías; los demás destinos la descartan.

Al leerla de vuelta con el importador `ultralytics`, una exportación de pose conserva el índice de
clase, el orden de los puntos, la visibilidad y las coordenadas con los seis decimales del escritor
de un lado normalizado (con un margen de media millonésima del ancho o alto de la imagen); los nombres de los
puntos vuelven como `kp1` a `kpN` y el esqueleto se pierde.

#### `yolov5-yaml`

El descriptor no tiene clave `path`, cada ruta de partición empieza con `./` y se resuelve contra
el directorio del yaml, `nc` es un entero y `names` es una lista:

```yaml
train: ./images/train
val: ./images/val
test: ./images/test
nc: 2
names: ["sign", "lane"]
```

Solo detección, siempre. `supported_geometries` es `{bbox}` y `degraded_geometries` es
`{obb, polygon}`: un polígono o una caja rotada se escriben como su caja delimitadora alineada a
los ejes; el reporte los cuenta como escritos en forma reducida y dice qué clases y cuántos. Un tag
de clasificación no tiene ubicación y se descarta; no se le inventa una caja.

#### `darknet`

El descriptor es `obj.data`, una lista de líneas `key = value`, junto a `obj.names` (una clase por
línea, en el orden del esquema congelado de la release) y las listas de imágenes `train.txt` y
`valid.txt`:

```text
classes = 2
train = train.txt
valid = valid.txt
names = obj.names
backup = backup/
```

Las listas tienen una ruta de imagen por línea, relativa a la raíz de la exportación
(`images/train/<hash>.jpg`), y Darknet halla cada etiqueta cambiando `images` por `labels` en esa
ruta, la disposición que ya escriben los demás dialectos. `valid.txt` se escribe siempre: una
release sin partición de validación lo apunta a la lista de entrenamiento, como `yolov5-yaml` apunta
`val` a las imágenes de entrenamiento. Darknet no tiene clave de prueba, así que las imágenes de
prueba se escriben en `images/test` sin figurar en ningún archivo.

Solo detección, siempre, con las mismas capacidades que `yolov5-yaml`: un polígono o una caja
rotada se escriben como su caja delimitadora alineada a los ejes y se reportan como reducidos, y un
tag de clasificación se descarta. El único destino es `yolov4`; `yolov3` se queda con
`ultralytics`.

### Los formatos de cajas rotadas

Dos formatos escriben cajas rotadas (`obb`), y solo cajas rotadas: `yolo-obb` para los modelos de
cajas orientadas de la línea Ultralytics (`yolo11n-obb` y sus hermanos) y `dota` para el benchmark
DOTA y las herramientas que lo leen. Los [formatos XML de CVAT](#the-cvat-xml-formats) también
escriben una caja rotada como tal, junto a sus otras geometrías. **La detección YOLO normal es otro
formato**: una fila `class cx cy w
h` no tiene ángulo, así que `ultralytics`, `yolov5-yaml` y `darknet` descartan una caja rotada o
escriben la caja alineada a los ejes que la encierra y la reportan degradada. Aquí la caja rotada es
nativa (`supported_geometries` es `{obb}` y `degraded_geometries` está vacío) y toda otra geometría
se **descarta y se reporta descartada**. Nada se convierte al salir: un polígono de cuatro puntos
que resulta ser un rectángulo es un polígono y se descarta como cualquiera. Ambos declaran
`lossy = True` y un destino con el nombre del formato, en la familia `other`. `yolo-obb` declara
además los entrenadores OBB de Ultralytics, `yolov8-obb`, `yolo11-obb`, `yolo12-obb` y
`yolo26-obb`, cada uno con la tarea `obb` y las pistas de letterbox 640x640 de los destinos
`ultralytics`; los destinos `ultralytics` conservan sus nombres y no listan la tarea `obb`.

Una caja se escribe como las cuatro esquinas que da `obb_corners`, en orden alrededor del
rectángulo, y se relee con `obb_from_corners`, que admite cualquier esquina inicial en cualquier
sentido y devuelve la caja canónica (consulta
[anotaciones](annotations.md#a-rotated-box-is-a-centre-a-size-and-an-angle)). Las esquinas **no se
recortan** a la imagen: recortar una esquina de una caja que cruza el borde la dobla en un
cuadrilátero que ya no es un rectángulo, y el convertidor DOTA de Ultralytics tampoco recorta. Se
escriben con dígitos suficientes (doce decimales de fracción para `yolo-obb`, nueve de píxel para
`dota`, sin ceros finales) para que **una ida y vuelta devuelva cada esquina dentro de `1e-6` del
lado más largo de la caja**, y el ángulo igual módulo la forma canónica; una caja con ángulo
canónico en `-pi/2` puede volver apenas dentro de `pi/2`, que es el mismo rectángulo. Ese es el caso
exacto del importador, así que una exportación se relee sin pérdida. Un archivo escrito en otra
parte, con menos decimales o píxeles enteros dibujados a mano, se ajusta: las esquinas a no más de
un sexto del lado corto del rectángulo más cercano cada una (o a una unidad de su último decimal,
para una caja demasiado pequeña para juzgar) se importan como ese rectángulo y una pérdida
`geometry`, y todo lo más lejano es una etiqueta perdida (consulta
[importación](import.md#formats)). Cada imagen recibe un archivo de etiquetas, vacío cuando no tiene
cajas rotadas.

#### `yolo-obb`

La disposición de detección de `ultralytics` (`images/<fold>/<content-hash>.<ext>`,
`labels/<fold>/<content-hash>.txt` y el mismo `data.yaml`: sin `path`, una clave por partición
presente y `names` por índice en el orden del esquema congelado de la release) con una fila por caja
rotada:

```text
0 0.34375 0.416666666667 0.65625 0.416666666667 0.65625 0.583333333333 0.34375 0.583333333333
```

un índice de clase y cuatro esquinas `x y`, cada una como fracción del ancho o alto de la imagen:
aquí, una caja de 20 por 8 píxeles en ángulo 0 sobre una imagen de 64 por 48. Una release sin
receta apunta `val` a las imágenes de entrenamiento, como `ultralytics`.

#### `dota`

La disposición propia del benchmark, primero la partición, sin lista de clases:

```
train/images/<content-hash>.png     train/labelTxt/<content-hash>.txt
val/…                               val/…
test/…                              test/…
```

Una fila por caja rotada: las esquinas en píxeles, el nombre de clase como token de categoría y luego
`difficult`:

```text
24 18 56 10 62 34 30 42 large-vehicle 0
```

No se escribe encabezado `imagesource:` ni `gsd:`. Una categoría es un token sin espacios y una fila
no puede entrecomillarlo, así que cada secuencia de espacios en un nombre de clase se escribe como
un solo guion, la grafía de DOTA: `baseball diamond` se escribe `baseball-diamond`. El reporte de
exportación no lista el cambio de nombre, y una importación de la salida nombra la clase
`baseball-diamond`, porque nada en el archivo registra la grafía original. Dos clases escritas que
compartirían categoría, como `small vehicle` y `small-vehicle`, hacen rechazar la exportación con
`ExportSourceUnreadable`, que nombra ambas, en vez de fusionarse. `yolo-obb` conserva los nombres,
porque están en `data.yaml`. `difficult` es `1` para una caja con un atributo booleano llamado
`difficult` en true y `0` en caso contrario, y una importación lo relee en ese atributo (consulta
[import.md](import.md#formats)).

### El formato ICDAR 2015

`icdar2015` es el único formato que lleva la transcripción de una región de texto
([#1713](https://github.com/Robomous/VisionSet/issues/1713),
[Regiones de texto](schemas.md#text-regions)). Escribe el ground truth de la tarea de texto
incidental en escenas de ICDAR 2015, primero la partición, un archivo por imagen y sin lista de
clases:

```
train/images/<content-hash>.png     train/gt/gt_<content-hash>.txt
val/…                               val/…
test/…                              test/…
```

Una fila por región de texto: cuatro esquinas en píxeles enteros en orden alrededor de la región y
la transcripción como resto de la línea, comas incluidas. `###` marca una región a ignorar:

```text
377,117,463,117,465,130,378,130,Genaxis Theatre
61,1,45,2,46,9,41,8,###
```

Una etiqueta solo se escribe cuando su clase designa una transcripción y está dibujada como `bbox`,
`obb` o `polygon`. Una etiqueta de otra clase o geometría se descarta y el reporte lo dice; nunca se
escribe con una cadena inventada. Lo que una fila no puede decir se rechaza o se reporta, no se
fuerza:

- Una región cuyo atributo booleano de legibilidad es `false` se escribe como `###`. Una
  transcripción que además lleve no se escribe, y `format_notes` cuenta esas regiones. Una
  transcripción vacía es una lectura de nada y se escribe como último campo vacío, nunca como `###`.
- Una región sin transcripción que no esté marcada como ilegible se rechaza con
  `ExportSourceUnreadable`, porque ninguna grafía dice «aún sin leer» y `###` la daría por ilegible.
  La verificación indica antes la cantidad en `format_notes`.
- Una transcripción exactamente `###` se rechaza, ya que el formato no tiene escape, y también una
  con un salto de línea, porque una fila es una línea.
- Las esquinas se redondean (mitad hacia arriba) a píxeles enteros, como las escribe el formato, y
  `format_notes` lo dice. Un `bbox` y un `obb` se escriben como sus cuatro esquinas y un `polygon`
  de cuatro vértices tal cual; un polígono con otra cantidad se escribe como su caja delimitadora,
  que el reporte cuenta como degradada solo para esos polígonos.
- El orden de lectura, los demás atributos y la transcripción de una región ilegible no se
  escriben, así que una release que contenga alguno nombra `attributes` como no transportado y pide
  `allow_lossy`. Los dos atributos que crea una importación, `text` y `legible`, no son pérdida: un
  dataset importado se exporta sin preguntar.
- La verificación reporta los tres rechazos anteriores como `refusal`, con la frase que lanza la
  exportación, y no pide consentimiento para una release que rechaza.

Una importación lee cada fila como un `polygon` de cuatro puntos de una clase, `word`, cuyo atributo
`text` es la transcripción y cuyo atributo `legible` es `true`, o `false` para una fila `###`, que
no lleva transcripción; la clase designa ambos. Un cuadrilátero se conserva como está escrito y
nunca se ajusta a un rectángulo, así que un `bbox` u `obb` exportado y releído son las mismas cuatro
esquinas como polígono. Consulta [import.md](import.md#formats).

**`coco` y `cvat-images` conservan la cadena, no la designación.** Ambos escriben cada atributo
entero y lo releen, así que una transcripción y una legibilidad booleana sobreviven a una
exportación y una importación, y el reporte no pide nada por ellas. Lo que no pueden escribir es la
designación `text` de la clase, así que la importación crea un atributo de cadena común y ninguna
clase de texto; `format_notes` lo dice.

**Todos los demás formatos preguntan.** El reporte de compatibilidad añade la faceta
`transcription` a `uncarried` cuando una etiqueta que se escribiría es de una clase que designa
texto y el exportador no declara `writes_text` ni `keeps_text_attributes`, sea cual sea su `lossy` o
`loses`, y la faceta pide consentimiento. Una etiqueta descartada por su geometría no se cuenta
además como transcripción perdida.

### El formato COCO

`coco` escribe JSON de instancias COCO, **un archivo por partición**, en
`annotations/instances_<fold>.json`, junto a la misma disposición `images/<fold>/` de YOLO.

**v1 tenía dos exportadores COCO y ninguno describía un dataset.** Uno omitía toda anotación que no
fuera una caja, el otro toda la que no fuera un polígono, así que un proyecto con ambas (el caso
normal, hoy expresable en una sola clase, ya que declara un *conjunto* de geometrías) tenía que
elegir una exportación y perder en silencio la otra mitad. Aquí hay un solo exportador: COCO
siempre llevó ambas, y `bbox` es obligatorio en cada anotación, tenga o no además
`segmentation`.

**`area` es el área del propio polígono, por la fórmula del área de Gauss, no la de su caja
delimitadora.** v1 escribía `width * height` para una segmentación, lo que sobrestima un triángulo
exactamente al doble y cualquier forma cóncava en más. Ese número no es decoración: `pycocotools`
agrupa con él las detecciones en pequeñas/medianas/grandes, así que toda evaluación contra ese
archivo reporta el desglose equivocado sin que nada lo diga.

**Una máscara se escribe como RLE comprimido**, `{"size": [height, width], "counts": "..."}` (los
conteos almacenados, byte por byte la cadena que codifica `pycocotools`), con `bbox` la menor caja
alineada a píxeles alrededor de sus píxeles y `area` su cantidad de píxeles, los dos números que
`pycocotools` calcula del mismo RLE. Una exportación se relee píxel por píxel. Una máscara de tamaño
distinto al de su imagen hace rechazar la exportación por activo, en vez de escribirse contra el
marco equivocado.

**Los puntos clave son filas de puntos clave COCO, en el mismo archivo que todo lo demás.** La
categoría de una clase de puntos clave lleva `keypoints`, los nombres de punto de su especificación
en orden, y `skeleton`, las aristas como pares **con base 1** (las de la especificación usan base
0); una clase de puntos clave sin especificación recibe los nombres `kp1` a `kpN` y un esqueleto
vacío, y se rechaza con `409 EXPORT_SOURCE_UNREADABLE` cuando sus etiquetas no coinciden en `N`,
porque una categoría nombra una sola lista. Una fila lleva `keypoints` como un trío `x, y, v` por
punto, `num_keypoints` (los puntos con `v` en `1` o `2`), `bbox` (la extensión justa de esos puntos,
recortada a la imagen: el dominio no guarda caja junto a los puntos), `area` (la de esa caja), un
`segmentation` vacío e `iscrowd` `0`. `v` es la visibilidad almacenada; una etiqueta que no la
registra escribe `2` en cada punto, y un punto sin etiquetar se escribe `0, 0, 0`, así que su
posición almacenada no se conserva: nadie la juzgó. Una release puede mezclar clases libremente: una
clase de cajas y una de puntos clave caen en el mismo `instances_<fold>.json`.

Al releerla, una fila de puntos clave es una etiqueta de puntos clave (clase, orden de puntos,
coordenadas a cuatro decimales, visibilidad y especificación, todo como se escribió) y su caja y
cualquier segmentación son una pérdida `geometry` al importar, no una segunda etiqueta. Una
etiqueta sin visibilidad se relee con cada punto en `2`, y una clase sin especificación se relee con
la de `kp1` a `kpN`.

**Este formato no tiene pérdida, y por eso vale tener un segundo.** `supported_geometries` es
`{bbox, polygon, mask, keypoints}`, y todo aquello para lo que COCO no tiene campo (atributos,
confianza, procedencia, el propio ID de la anotación) va en un objeto `"visionset"` en cada
anotación. COCO es JSON y todo lector tolera claves que no conoce; un objeto anidado no puede chocar
con un campo COCO futuro como podrían cuatro claves de nivel superior. Así, una release de cajas y
polígonos se exporta **limpia, sin ningún consentimiento**, y el reporte de #65 es lo que rechaza
una release con un tag de clasificación, que COCO de verdad no tiene dónde poner.

Decisiones menores, todas visibles para un lector:

- **Los ID de categoría tienen base 1**, convención de COCO y no nuestra: el ID 0 suele ser el fondo
  y `pycocotools` trata un ID de categoría faltante como error. El orden es el del esquema
  congelado, así que una clase sin uso conserva su ID.
- **Los ID de imagen y anotación reinician en 1 en cada partición.** `pycocotools` carga un archivo
  a la vez y cada uno es su propio dataset; ID continuos entre particiones dejarían
  `instances_val.json` empezando en un número arbitrario, que se lee como un archivo con filas
  faltantes.
- **Una caja recibe un `segmentation` vacío**, no su propio rectángulo. Una caja dice dónde está
  algo, no qué forma tiene, y escribir el rectángulo afirmaría que el objeto lo llena, lo que un
  consumidor de máscaras toma literalmente.
- **`iscrowd` siempre es 0**, incluido el de una máscara. Un `1` marca una región que cubre muchas
  instancias, que `COCOeval` ignora en vez de emparejar; VisionSet no tiene indicador de multitud,
  una máscara es un objeto, y `pycocotools` decodifica un `segmentation` RLE diga lo que diga
  `iscrowd`. Por tanto, una región de multitud importada de COCO se exporta como máscara común, con
  el indicador ya reportado como perdido al importar.
- **`info` lleva la release**: tag, momento de publicación y hash del manifiesto,
  así que una exportación se rastrea hasta una release que puede volver a verificarse. Nada lee el
  reloj, y por eso dos exportaciones de una release son idénticas byte por byte.
- **`licenses` tiene una entrada llamada `unspecified`.** VisionSet no registra en ningún lugar
  información de licencia de un activo, así que inventar una sería una afirmación que nadie hizo.

### El formato segmentation-png

`segmentation-png` escribe segmentación semántica como PNG de índices de clase:
`images/<fold>/<hash>.<ext>` junto a `masks/<fold>/<hash>.png`, una máscara por imagen, y
`segmentation.json` en la raíz: el descriptor que exige el [importador
`segmentation-png`](import.md#formats), así que una exportación se relee sin adivinar nada. Cada
clase cuyas geometrías declaradas incluyen `mask` o `polygon` recibe un ID, desde `1` en el orden
del esquema congelado, como las categorías de COCO; una clase que nunca puede llegar a una máscara,
solo de cajas o de tags, no recibe ninguno, como `classification` solo lista clases que admiten
tags. `0` es el fondo y ningún ID significa ignorar. Una máscara es un PNG en escala de grises de 8
bits (`L`) cuyo nivel de gris es el ID, o de 16 bits (`I;16`) cuando hay más de 255 ID. La máscara
de una imagen sin etiquetas es todo fondo, así que una imagen sin nada se relee como tal.

```json
{
  "format": "segmentation-png",
  "version": 1,
  "encoding": "index",
  "classes": {"1": "road", "2": "car"},
  "background": [0],
  "ignore": [],
  "images": "images",
  "masks": "masks",
  "splits": ["train", "val"],
  "visionset": {"release_id": "...", "release_tag": "v1", "manifest_hash": "...", "overlaps": []}
}
```

`supported_geometries` es `{mask}`: los píxeles de una máscara se escriben exactos.
`degraded_geometries` es `{polygon}`: un polígono se rasteriza al tamaño de la imagen, encendiendo
cada píxel cuyo centro contiene, así que se pierde lo más fino que un píxel. Una caja se descarta
(dice dónde está algo, no qué píxeles cubre), igual que un tag y toda otra geometría. Un mapa de
clases contiene una clase por píxel, así que lo que no puede decir es contenido, no geometría:
varias máscaras de una clase en una imagen se escriben como su unión, una sola región al reimportar,
y un píxel que reclaman dos clases conserva el ID **menor**. Cada imagen con píxeles disputados se
lista en `visionset.overlaps` con la cantidad de píxeles disputados y las clases involucradas,
incluida la que los conservó. Atributos, confianza y procedencia no tienen dónde ir, así que
`lossy` es true. Los mapas de segmentos panópticos de COCO son de
[`coco-panoptic`](#the-coco-panoptic-format), y no se escriben máscaras RGB codificadas por color.

### Los formatos de profundidad

`depth-tiff`, `kitti-depth` y `yolo-depth` escriben el [mapa de
profundidad](architecture/decisions/a-depth-map-is-a-per-asset-raster-not-an-annotation.md) de una
imagen junto a ella: `images/<fold>/<hash>.<ext>`, `depth/<fold>/<hash>.tiff`, `.png` o `.npy` para
cada imagen que tenga uno, una lista de partición `<fold>.txt` que nombra cada imagen y su mapa de
profundidad (`yolo-depth` no escribe ninguna), y `depth.json` en la raíz, que declara la unidad
(`m`), el eje (`z`), la codificación y los `sources` y `origins` (`measured`, `imported` o
`estimated`) de cada mapa por su ruta, que releen los [importadores](import.md#formats) de los dos
primeros. Ninguno escribe una etiqueta: las etiquetas de una release se reportan descartadas y piden
consentimiento, y una release con un mapa de profundidad no se rechaza por no escribir ninguna. Su
destino declara `carries_depth` en vez de una geometría, y `GET /formats`, `GET /formats/matrix` y
`GET /export-targets` llevan el mismo dato como `depth`.

- `depth-tiff` escribe cada mapa como TIFF float de 32 bits y un canal con los metros almacenados,
  NaN donde no se midió nada. Es exacto: una reimportación almacena los mismos bytes.
- `kitti-depth` escribe el PNG de 16 bits de depth completion de KITTI, la cuenta
  `round(metres * 256)` y `0` para sin medición, así que un valor vuelve dentro de 1/512 m y se
  pierden los valores float exactos. Una distancia mayor que `65535 / 256` m, o de 1/512 m o menos,
  no tiene más cuenta que `0`, así que se escribe como sin medición; `depth.json` cuenta esos
  píxeles por mapa en `visionset.unrepresentable_pixels` y `format_notes` declara cuántos mapas los
  tienen. El reporte nombra `depth_precision` en `uncarried`, así que una exportación necesita
  consentimiento.
- `yolo-depth` es la disposición que lee el entrenador de profundidad de Ultralytics, y su destino
  `yolo26-depth` es el único que lista la tarea `depth`. Cada mapa es un NPY `float32` 2D
  little-endian con los metros almacenados, NaN donde no se midió nada, que Ultralytics lee como su
  propio `0`; es exacto, así que nada pide consentimiento salvo las etiquetas que descarta. Un
  `data.yaml` nombra las particiones como directorios de imágenes `train`, `val` y `test` y la única
  clase `depth`, y no se escribe `<fold>.txt`, porque Ultralytics lee una lista de partición solo
  como imágenes. Una imagen sin mapa se escribe y el entrenador la omite; `format_notes` cuenta esas
  imágenes y los mapas con una distancia de 0.001 m o menos, que la pérdida y las métricas de
  Ultralytics cuentan como sin medición. No se escribe `max_depth`, así que su validador puntúa
  distancias bajo su valor predeterminado de 100 m. El `DepthDataset` de Ultralytics relee cada mapa
  como los metros almacenados y su entrenador entrena un modelo de profundidad YOLO26 durante una
  época con la exportación en CI
  ([`test_ultralytics_roundtrip.py`](../../tests/formats/test_ultralytics_roundtrip.py),
  [`test_ultralytics_train_smoke.py`](../../tests/formats/test_ultralytics_train_smoke.py)). No
  tiene importador.

Una receta de preprocesamiento lleva cada mapa con su imagen, por vecino más cercano, a través de
cada paso cuya regla de profundidad dice cómo, y cada archivo escrito, variantes incluidas, recibe
su propio mapa con su nombre: `depth/<fold>/<hash>-aug<k>.<suffix>`. Un paso cuya regla es `dropped`
(`perspective` o `mosaic`) escribe sus variantes sin mapa y el reporte nombra `depth`; consulta
[Mapas de profundidad a través de una receta](preprocessing.md#depth-maps-through-a-recipe).

### El formato coco-panoptic

`coco-panoptic` escribe segmentación panóptica COCO, independiente de los archivos de instancias de
`coco`: `annotations/panoptic_<fold>.json`, un PNG RGB por imagen en
`annotations/panoptic_<fold>/` llamado `<hash>.png`, y las imágenes en `images/<fold>/`. El
[importador `coco-panoptic`](import.md#formats) lo relee, como lee la propia publicación de COCO.

El JSON lleva `info` (tag, fecha y hashes de la release, como lo escribe `coco`),
una licencia `unspecified`, `images` (ID desde `1` por partición, en orden del manifiesto, con
`file_name`, `width` y `height`), `categories` y `annotations`, una por imagen con su `image_id`, el
`file_name` de su PNG y `segments_info`. Cada clase cuyas geometrías declaradas incluyen `mask` o
`polygon` es una categoría, con ID desde `1` en el orden del esquema congelado, como los numera
`segmentation-png`; `supercategory` es el nombre de la clase, pues VisionSet no tiene jerarquía de
clases, e `isthing` es `1`, pues VisionSet no tiene indicador thing/stuff y una máscara es un
objeto. No se escribe `color`.

Cada máscara o polígono de una imagen es un segmento, con ID desde `1` en el orden que el manifiesto
da a las anotaciones de la imagen, así que dos exportaciones de una release coinciden byte por byte.
El PNG guarda el ID de segmento de cada píxel como `R + 256 × G + 65536 × B`, y `0` (void) donde no
hay segmento, así que el PNG de una imagen sin etiquetas es todo void. Cada entrada de
`segments_info` es `id`, `category_id`, `area` (píxeles del segmento), `bbox`
(`[x, y, width, height]`, la menor caja alineada a píxeles que lo contiene) e `iscrowd` `0`.

`supported_geometries` es `{mask}`: los píxeles de una máscara se escriben exactos.
`degraded_geometries` es `{polygon}`: un polígono se rasteriza al tamaño de la imagen, encendiendo
cada píxel cuyo centro contiene. Una caja, un tag y toda otra geometría se descartan. Un mapa
panóptico da a cada píxel un segmento y, a diferencia de un mapa de clases, separa los segmentos de
una clase, así que nada se fusiona: un activo donde dos máscaras o polígonos reclaman un píxel
**hace rechazar la exportación**, con un error que nombra el activo y ambas anotaciones, y también
una máscara o polígono que no cubre ningún píxel (un segmento panóptico contiene al menos uno) y una
máscara de tamaño distinto al de su imagen. Cada imagen se verifica antes de escribir el primer
archivo, así que un rechazo deja vacía la salida del escritor. Resuelve el solapamiento o exporta a
`coco`, que conserva las máscaras solapadas. Atributos, confianza y procedencia no tienen dónde ir,
así que `lossy` es true.

Lo verificado está en la
[matriz de verificación](architecture/backend/formats.md#verification-matrix): fixtures e idas y
vueltas construidas en las pruebas. No se ejecuta panopticapi ni otro lector externo.

### El formato Pascal VOC

`voc` escribe un XML por imagen en `Annotations/`, las imágenes en `JPEGImages/` y las particiones
como **listados** en `ImageSets/Main/<fold>.txt`.

Esta es la diferencia estructural con sus dos hermanos, y decide la disposición: **VOC
particiona por listado y no por directorio.** El archivo de una partición nombra stems, y un lector
resuelve cada uno contra el único `JPEGImages/`, así que cada imagen vive en un directorio plano sea
cual sea su partición. Ponerlas en directorios por partición, como hacen YOLO y COCO, volvería
erróneas todas las rutas de esos archivos.

**Las coordenadas tienen base 1 y son inclusivas, que es lo que significa "Pascal VOC".** Las
anotaciones del devkit original indexan desde 1, y el código de evaluación escrito contra ellas
resta uno: el cargador VOC de detectron2 hace exactamente eso, con un comentario que dice por qué.
Una caja almacenada como `x=8, width=16` cubre los píxeles 8..23 en base 0 y se escribe
`<xmin>9</xmin><xmax>24</xmax>`: dieciséis píxeles, contados como los cuenta el formato. Escribir
los números del dominio tal cual quedaría desfasado en uno para todo consumidor que asuma el devkit,
y el desfase en uno es el error que nadie nota.

Las cajas además se **redondean hacia afuera** (`floor` en el borde cercano, `ceil` en el lejano)
para que la caja de enteros cubra cada píxel que toca la caja float. Redondear al más cercano
encogería una caja hasta un píxel por lado, lo que más pesa en los objetos pequeños, donde un
detector ya es peor. Se recortan a la imagen por la misma razón que las de YOLO, y una caja cuya
extensión se anula al redondear igual obtiene `xmax >= xmin`, porque una caja invertida da a un
lector un área negativa y no un error.

`lossy = True` y `supported_geometries` es `{bbox}`; `degraded_geometries` es `{obb, polygon}`,
cada una escrita como su caja delimitadora alineada a los ejes. La razón no es la de YOLO: un
`<object>` VOC tiene un conjunto fijo de hijos que sus consumidores indexan por nombre de tag, así
que no hay dónde poner un atributo, una confianza ni una procedencia, mientras COCO puede llevar los
tres precisamente porque los lectores JSON ignoran claves que no conocen.

Dos valores son constantes y no mediciones, y ambos se dicen en voz alta, sin disfrazarlos:
`<depth>3</depth>`, porque VisionSet registra el ancho y alto de un activo y no su cantidad de
canales, mientras los lectores VOC esperan el elemento; y `<difficult>0</difficult>` en cada objeto,
que importa más de lo que parece: la evaluación de VOC *excluye* los objetos marcados `1` tanto del
ground truth como de los falsos positivos, así que escribir uno en cualquier parte cambiaría en
silencio lo que significa un puntaje.

**No hay smoke test con lector de referencia** para este formato, a diferencia de los otros
dos. El devkit de VOC es MATLAB y cada consumidor en Python analiza el XML por su cuenta, así que no
hay cargador al que valga atar un job de CI: el documento es el contrato, y las pruebas golden-file
lo verifican como texto.

### El formato LabelMe

`labelme` escribe un documento JSON de LabelMe junto a cada imagen: `<hash>.<ext>` y `<hash>.json`
en la raíz de la exportación de una release sin receta de partición, y en `<fold>/` si la tiene. El
[importador `labelme`](import.md#formats) relee ambas disposiciones.

Cada documento tiene todas las claves que lee el cargador de LabelMe y nada más: `version`
(`5.5.0`, el esquema escrito y no la herramienta que lo escribió), `flags` (`{}`), `shapes`,
`imagePath` (el nombre de archivo de la imagen, relativo al documento), `imageData` (`null`: la
imagen se enlaza, nunca se incrusta), `imageHeight` e `imageWidth`. Una caja es un `rectangle` de
sus esquinas superior izquierda e inferior derecha, `[[x, y], [x + width, y + height]]`, y un
polígono un `polygon` de sus vértices; cada coordenada se escribe como está almacenada, en píxeles,
sin redondear. Los `flags` de un shape son sus valores de atributos booleanos y su `description` su
atributo de cadena `description` (vacío si no hay); `group_id` y `mask` son `null`.

`lossy = True` y `supported_geometries` es `{bbox, polygon}`, sin nada degradado: cajas rotadas,
polilíneas, máscaras, tags y geometría 3D se descartan y reportan, y la confianza, la procedencia y
todo valor de atributo que no sea booleano ni `description` no tienen dónde ir. Una exportación se
abre en el lector de LabelMe 7.9.1 sin reparación; no se probaron otras versiones.

### El formato Create ML

`createml` escribe el JSON de anotaciones de **detección de objetos** de Apple Create ML, y solo
eso: sus otras tareas (carpetas de clasificación, pose de manos, actividad, etc.) no se escriben.
Cada carpeta de la exportación es una fuente de datos de Create ML (sus imágenes como `<hash>.<ext>`
junto a un `annotations.json`), en la raíz de la exportación de una release sin receta de partición,
y en `<fold>/` si la tiene. El [importador `createml`](import.md#formats) relee ambas disposiciones.

El archivo es un arreglo JSON con una entrada por imagen, etiquetada o no:

```json
[
  {
    "image": "<hash>.png",
    "annotations": [
      {"label": "sign", "coordinates": {"x": 12.35, "y": 3.65, "width": 4.1, "height": 1.9}}
    ]
  }
]
```

`x` e `y` son el **centro** de la caja, en píxeles de la imagen almacenada, con `y` creciendo hacia
abajo; `width` y `height` son su extensión, escrita como está almacenada. VisionSet guarda una caja
por su esquina superior izquierda, así que el centro es `x + width / 2` e `y + height / 2`,
redondeado a diez decimales para que el archivo no tenga ruido float como `12.350000000000001`; el
importador resta la mitad de la extensión y redondea igual, así que una caja almacenada con diez
decimales como máximo se relee exacta. Una caja que cruza el borde de la imagen se escribe tal cual,
centro incluido, sin recortar nunca.

`lossy = True` y `supported_geometries` es `{bbox}`, sin nada degradado: polígonos, cajas rotadas,
polilíneas, máscaras, tags y geometría 3D se descartan y reportan, y atributos, confianza y
procedencia no tienen dónde ir. El archivo no registra tamaño de imagen, que un lector toma de la
propia imagen. La salida se comprobó contra el esquema documentado, no se abrió en Create ML, que
solo se ejecuta en macOS.

### El formato Open Images

`open-images` escribe las **anotaciones de cajas** de Open Images, como las publican V4 a V7, y nada
más de ese dataset: ni etiquetas de imagen, ni máscaras de segmentación, ni relaciones visuales. La
exportación contiene `class-descriptions-boxable.csv`, un `<split>-annotations-bbox.csv` por cada
partición con imágenes y las imágenes como `<split>/<hash>.<ext>`, con el hash de contenido como
`ImageID`. Una release sin receta de partición es toda `train`; con ella, `val` se escribe
`validation`, como lo llama Open Images. El [importador `open-images`](import.md#formats) lo relee.

```text
LabelName,DisplayName
sign,sign
```

```text
ImageID,Source,LabelName,Confidence,XMin,XMax,YMin,YMax,IsOccluded,IsTruncated,IsGroupOf,IsDepiction,IsInside
<hash>,,sign,1,0.25,0.75,0.25,0.75,1,-1,0,-1,-1
```

VisionSet no tiene MID de Open Images, así que `LabelName` y `DisplayName` son ambos el nombre de la
clase. `XMin` y `XMax` son los bordes izquierdo y derecho de la caja divididos por el ancho
registrado de la imagen, `YMin` e `YMax` el superior y el inferior divididos por su alto, con `y`
creciendo hacia abajo; el borde lejano se redondea primero a diez decimales de píxel y cada fracción
se escribe como el decimal más corto que se relee como el mismo float, así que el importador,
redondeando de nuevo a diez decimales de píxel, recupera exacta una caja almacenada con diez
decimales como máximo. Una caja que cruza el borde de su imagen se escribe tal cual, con fracciones
menores que `0` o mayores que `1`, sin recortar nunca.

`Source` queda en blanco, porque nombra cómo dibujó Google una caja. `Confidence` es la confianza de
la etiqueta, o `1` (ground truth) cuando no tiene. `IsOccluded`, `IsTruncated`, `IsGroupOf`,
`IsDepiction` e `IsInside` son `1` o `0` según un atributo booleano de exactamente ese nombre, que
el importador también crea, y `-1`, el desconocido de Open Images, en otro caso.

`lossy = True` y `supported_geometries` es `{bbox}`, sin nada degradado: polígonos, cajas rotadas,
polilíneas, máscaras, tags y geometría 3D se descartan y reportan, y los demás atributos y la
procedencia no tienen dónde ir. Una prueba lee la exportación solo con el módulo `csv` de Python y
Pillow, según la especificación de columnas publicada; no se ejecutó ninguna herramienta de Open
Images contra ella.

### El formato TensorFlow Object Detection

`tfrecord` escribe el **esquema de dataset `tf.train.Example` de la TensorFlow Object Detection
API** (no un TFRecord arbitrario, que es solo un contenedor) sin TensorFlow ni protobuf: el
encuadre de registros (longitud, CRC32C enmascarado de la longitud, datos, CRC32C enmascarado de los
datos) y el formato binario de protobuf se escriben a mano. La exportación contiene
`label_map.pbtxt` y un `<split>.tfrecord` sin comprimir por cada partición con imágenes, `train`
para una release sin receta de partición, `train`, `val` y `test` con ella. Cada imagen es un
registro, tenga o no una caja. El [importador `tfrecord`](import.md#formats) lo relee, y también lee
archivos de registros comprimidos con GZIP y fragmentados (sharded).

```text
item {
  id: 1
  name: "sign"
}
```

Los ID del mapa de etiquetas van desde `1` en orden de nombre de clase, así que las mismas clases
reciben siempre los mismos ID; `0` es el fondo que reserva la API. Las características de cada
registro son:

| Característica | Tipo | Valor |
| --- | --- | --- |
| `image/encoded` | bytes | los bytes propios de la imagen, JPEG o PNG |
| `image/format` | bytes | `jpeg` o `png` |
| `image/filename` | bytes | `<hash>.<ext>` |
| `image/source_id` | bytes | el hash de contenido |
| `image/height`, `image/width` | int64 | el tamaño registrado |
| `image/object/bbox/xmin`, `xmax`, `ymin`, `ymax` | float | por caja, sus bordes divididos por el ancho o el alto |
| `image/object/class/text` | bytes | por caja, el nombre de la clase |
| `image/object/class/label` | int64 | por caja, el ID de la clase en el mapa de etiquetas |
| `image/object/difficult`, `truncated`, `is_crowd` | int64 | por caja, `1` o `0`, solo cuando una caja de la imagen lleva un atributo booleano de ese nombre |

Una caja se recorta a su imagen, pues la API espera fracciones en `[0, 1]`; su borde lejano se
redondea primero a tres decimales de píxel. Las fracciones son float32, así que el importador
redondea cada esquina de vuelta a tres decimales de píxel: una caja cuyas esquinas tienen como
máximo tres decimales se relee exacta en una imagen de hasta 16,384 píxeles por lado, y cualquier
otra, dentro de media milésima de píxel más el tamaño sobre 2^25. Una caja sin un atributo de
indicador se escribe `0` junto a una que sí lo tiene, y se relee `false`.

`lossy = True` y `supported_geometries` es `{bbox}`, sin nada degradado: polígonos, cajas rotadas,
polilíneas, máscaras, tags y geometría 3D se descartan y reportan, y la confianza, los demás
atributos y la procedencia no tienen dónde ir. Las máscaras de instancia y los puntos clave no se
escriben en esta versión, adrede. Una imagen WebP hace rechazar la exportación, porque la API
decodifica JPEG y PNG. Una prueba decodifica la exportación con su propio analizador de TFRecord y
protobuf, según los nombres de características publicados; no se ejecutó TensorFlow contra ella.

### El formato de clasificación

El único formato instalado cuyo contenido *son* tags, y el único que no los descarta. Escribe las
imágenes como YOLO (`images/<fold>/<content-hash>.<ext>`) más dos archivos en la raíz:
`labels.csv`, y `classes.txt`, que nombra el espacio de etiquetas.

`labels.csv` tiene tres columnas, `image,fold,class`, y **una fila por anotación de tag**. Una
imagen con tres tags aparece tres veces, bajo una ruta, una por tag; sus bytes se escriben una vez.
El kernel no exige unicidad `(asset, class)` para un tag de clasificación, así que dos anotaciones
de la misma clase en una imagen producen dos filas idénticas: el conteo sigue exactamente las
anotaciones, duplicados incluidos, en vez de deduplicar un espacio de etiquetas que este formato no
posee. La alternativa obvia, una carpeta por clase, que leen casi todas las herramientas
de una sola etiqueta, no puede expresar nada de esto: una imagen con varios tags tendría que
copiarse en cada directorio de clase, duplicando los bytes y haciendo que una imagen parezca varios
ejemplos. Además, discreparía del reporte previo a la exportación, que cuenta anotaciones y no
imágenes. Esa disposición de una etiqueta es un formato aparte,
[`classification-dir`](#the-classification-dir-format), que escribe un tag por imagen y reporta el
resto.

`image` es relativo a la raíz de la exportación, así que el directorio puede moverse a una máquina
de entrenamiento y la ruta sigue siendo válida. `fold` se puede derivar de esa ruta y se escribe
igual, para que un consumidor que lea una partición filtre una columna en vez de analizar una ruta.
El archivo se escribe con el módulo `csv` de Python, no uniendo cadenas: un nombre de clase se
normaliza pero no se restringe más, y uno con una coma desplazaría todas las columnas siguientes de
una fila armada a mano sin dejar de analizarse.

`classes.txt` contiene cada clase *que admite tags* declarada por la release, una por línea, en el
orden de autoría del esquema, incluidas las clases sin nada etiquetado. Filtrar a las clases que
admiten tags es una desviación real de YOLO y COCO, que nombran toda clase declarada sin filtrar:
listar aquí una clase solo de bbox dejaría que un entrenador asignara una salida a una clase que
este formato nunca puede emitir. Así, este formato sigue el índice de clases de YOLO en la mitad
*del-esquema-no-de-los-datos* de su regla (derivar la lista de las anotaciones presentes es lo que
la cambia en silencio entre dos releases de un proyecto) y se desvía en la mitad
*cada-clase-tiene-un-lugar*, que es la que mantiene estable el índice de línea. Por tanto, un cambio
de esquema aditivo que añada `classification_tag` a una clase existente puede insertar un nombre en
medio del vocabulario y desplazar cada línea posterior entre dos releases de un proyecto.
`labels.csv` nombra una clase por cadena, nunca por índice, así que el orden de líneas no forma
parte del contrato de este formato: un consumidor que quiera una etiqueta entera estable construye
su propio mapa de nombre a índice desde `classes.txt` y no puede asumir que ese mapa se mantenga
entre releases.

`lossy = True`, porque una fila es una ruta y un nombre de clase: atributos, confianza, procedencia
y el ID de la anotación no tienen dónde ir. `supported_geometries` es `{classification_tag}` y
`degraded_geometries` está **vacío**: una caja no se reduce a un tag de imagen. Tres cajas de una
clase en una imagen emitirían tres filas idénticas, y un reporte que las contara sería veraz sobre
un archivo que no lo es. Cajas, polígonos y polilíneas se descartan, y el reporte de compatibilidad
los nombra por clase con un conteo antes de escribir nada.

Un activo sin tags recibe sus bytes y ninguna fila. Aquí no hay archivo por imagen que dejar vacío,
así que la ausencia en `labels.csv` es la única forma de expresarlo, y es la honesta.

### El formato classification-dir

`classification-dir` escribe la disposición convencional de directorios por clase de una etiqueta,
`<fold>/<class>/<content-hash>.<ext>`, con las particiones `train`, `val` y `test` que asigna la
partición de la release (todo en `train` sin receta). Es independiente de
[`classification`](#the-classification-format), cuyo CSV multietiqueta no lee ni cambia, y el
[importador `classification-dir`](import.md#formats) lo relee.

Cada clase que declara un tag de clasificación recibe un directorio en cada partición donde se
escribe una imagen, se haya etiquetado algo con ella o no, así que un cargador que numera las clases
por nombre de directorio ordenado (como `torchvision.datasets.ImageFolder`) las numera igual en cada
partición, y una clase vacía se conserva como directorio vacío. `ImageFolder` rechaza un directorio
de clase sin imágenes salvo que reciba `allow_empty=True`. Una clase que no admite tags no recibe
directorio.

Cada imagen se escribe una vez, como sus bytes almacenados, sin copiarse a un segundo directorio de
clase. El formato declara `single_tag`: una imagen con varios tags se escribe bajo el primero por
nombre de clase, y el
[reporte](#what-a-format-can-carry-and-what-this-release-actually-holds) cuenta los demás
descartados; una imagen sin tag no se escribe y se cuenta en `untagged_assets`. `lossy = True`, así
que nada de esto ocurre sin `allow_lossy`, y las cajas, toda otra geometría, atributos, confianza y
procedencia también se descartan.

Un nombre de clase debe ser un único nombre de directorio portable: la exportación se rechaza para
un nombre no normalizado en NFC, con un carácter de control, una `/` o una `\`, que empiece con
punto o tenga espacios alrededor, y para dos nombres iguales ignorando mayúsculas y minúsculas, que
un sistema de archivos que no las distingue guardaría como un solo directorio.

### Los formatos de carril

Cinco plugins (`tusimple`, `curvelanes`, `bdd100k-lane`, `culane`, `openlane-2d`) sobre la geometría
`polyline` que agregó #223. Adaptan la carga de trabajo real del predecesor de VisionSet y hacen del
dataset de carriles un producto de primera clase de esta herramienta, no algo para lo que escribes
un script.

Los cinco declaran `lossy = True`. Un archivo de carriles tiene campos para un *carril*, y ninguno
admite los atributos arbitrarios de una anotación, su confianza, procedencia o ID. Cuatro escriben
los vértices que recibieron, así que `polyline` está en `supported_geometries`; **TuSimple no**,
porque su formato de archivo es "la X donde el carril cruza cada una de estas filas": el carril
entra como vértices y sale como muestras sobre una rejilla fija. Ese es el tercer estado
(transportado, pero reducido), y por eso `tusimple` declara `polyline` en `degraded_geometries` y
los otros cuatro no.

La `visibility` por vértice de una polilínea llega **solo a `openlane-2d`**, el único formato de
carril con un campo por punto. El indicador de OpenLane es binario, así que `visible` escribe `1`,
`occluded` escribe `0` y `unlabeled` escribe `1`, igual que un carril sin visibilidad registrada,
porque OpenLane no tiene "desconocido" y un vértice sin juzgar no afirma que algo lo ocultara. Ese
`1` se lee de vuelta como visible, un juicio que nadie hizo, así que un vértice `unlabeled` se
reporta en `uncarried` como `unjudged_vertices` y requiere consentimiento, y una release con un
carril sin visibilidad recibe una frase en `format_notes` que dice que todos sus puntos se escriben
visibles. Los otros cuatro no tienen campo por vértice y la descartan, reportada como
`vertex_visibility`. `openlane-2d` es además el único formato de carril con importador, que lee `0`
como ocluido y `1` como visible; consulta [importación](import.md#formats).

`openlane-2d` escribe la disposición de OpenLane original, la que lee su evaluación 2D: `uv` como
`[[u...], [v...]]`, `category` como un entero de categoría del proyecto original, `attribute` como
la posición de izquierda a derecha del carril (`1` a `4` según `position_role`, si no `0`) y una
`visibility` flotante por punto. Una clase con el nombre de una categoría original (`white-dash`,
`left-curbside`, `category-<n>`, ...) escribe esa categoría, así que un carril importado la
conserva; cualquier otro toma su categoría del estilo y el color, y los bordes de la vía toman las
categorías de acera `20` y `21` en orden de izquierda a derecha. Cada secuencia de imágenes con un
carril en la release se escribe como `labels/<fold>/segment-<source-id>/`, con cada fotograma
nombrado por su marca de tiempo en las unidades de 10 ns de OpenLane y las imágenes correspondientes
en `images/`; una división que corta una secuencia escribe bajo cada partición la parte que le toca.
Un carril observado por un track lleva el `track_id` entero de ese track: su ID importado si es un
entero no negativo, si no el siguiente libre de su segmento. Un carril que ningún track observa
lleva `null`, porque nunca se inventa una identidad; un carril sin track se escribe una vez, en la
primera posición que contiene su activo, así que un fotograma cuyos bytes repiten los de otro no
repite sus etiquetas. OpenLane nombra los fotogramas de un segmento por su marca de tiempo, así que
una secuencia con un fotograma de tiempo desconocido, o dos fotogramas con la misma marca, se
escribe como fotogramas sueltos, todos los `track_id` en `null`, y sus tracks no sobreviven a la
exportación; el reporte nombra `tracks` y `sequences` en `uncarried` para una release así, como
nombra `sequences` para una secuencia sin ningún carril. Toda otra imagen es
`labels/<fold>/<hash>.json`. No se escribe `xyz`, e `intrinsic` y `extrinsic` son `null` porque
VisionSet no registra calibración.

El vocabulario de carriles es una convención sobre nombres de atributos (`style`, `color`,
`position_role`, cada uno un `select`), definida en `visionset/formats/lanes/_core.py` y no en el
kernel, porque el dominio no sabe qué es una vía y la misma geometría etiqueta vías de tren. Un
atributo ausente se resuelve como `other` sin rechazarse, y `position_role` recurre al nombre de la
clase, así que un esquema cuyas clases *son* las posiciones de la vía no necesita ningún atributo.
Consulta [`src/visionset/formats/lanes/README.md`](../../src/visionset/formats/lanes/README.md).

Dos de los cinco rechazan en vez de inventar: TuSimple no escribe un carril cuyos puntos no estén
ordenados por Y ascendente (su muestreo por filas no tiene sentido para un trazo que retrocede, en
cualquier punto de él) y CULane no escribe dos carriles que reclamen el mismo de sus cuatro espacios
de máscara. Valores de Y consecutivos iguales pasan la comprobación de TuSimple, y una fila que cae
en un escalón plano así toma la X de su primer punto. CULane escribe cada vértice redondeado a
píxeles enteros y pinta en la máscara solo los carriles cuya posición es uno de sus cuatro espacios;
cualquier otro carril está solo en `.lines.txt`. Ambos nombran el activo, y ambos lanzan el mismo
`ExportSourceUnreadable` que el exportador YOLO ante una clase que el esquema no declara. El rechazo
llega con la escritura ya empezada, así que con `ReleaseService.export` el destino se restaura a
como estaba (consulta [El destino es de quien llama](#the-destination-is-the-callers)).

**Los dialectos YOLO, COCO y VOC no transportan ninguna polilínea**, comprobado, no supuesto
(`test_the_general_formats_declare_polyline_truthfully`). `yolov5-yaml` y `voc` reducen un
*polígono* a su caja delimitadora, algo defendible porque un polígono encierra un área que una caja
aproxima; un trazo abierto no encierra nada, así que una caja dibujada alrededor sería una
invención. `ultralytics` escribe un polígono como sus vértices (su presencia es lo que selecciona la
disposición `segment`, y su `degraded_geometries` está vacío), pero tampoco tiene fila para un trazo
abierto. La `segmentation` de COCO es un anillo cerrado y no tiene primitiva de trazo abierto. Por
eso los cuatro reportan una clase de polilínea como **descartada**, y sus archivos de etiquetas no
contienen ningún rastro de ella.

### El formato KITTI

`kitti` escribe los escaneos de nube de puntos de una release como detección de objetos 3D de KITTI,
un conjunto por partición: `<fold>/velodyne/<content-hash>.bin`, `<fold>/label_2/<content-hash>.txt`
y `<fold>/calib/<content-hash>.txt`, la disposición que el [importador `kitti`](import.md#formats)
lee de vuelta. Declara `supported_modalities` `{point_cloud}` y `supported_geometries`
`{cuboid_3d}`, así que las imágenes de una release se reportan descartadas por cantidad, y una
`polyline_3d` o un tag de clasificación en un escaneo se reportan descartados por clase.
`lossy = True`: atributos, procedencia e ID no tienen adónde ir. Una confianza se escribe como la
columna 16, la puntuación de KITTI.

**Las cajas están en un marco de cámara canónico, no en el del sensor.** Un cuboide se almacena en
el marco declarado de su escaneo, una caja de `label_2` está en un marco de cámara rectificado y una
release no contiene calibración de cámara para un escaneo (consulta [el registro de
decisión](architecture/decisions/three-dimensional-labels-are-calibrated-image-labels.md)). Cada
caja se convierte con una calibración fija, escrita junto a cada fotograma: `Tr_velo_to_cam` es el
intercambio de ejes nominal de KITTI sin desplazamiento (`x_cam = -y_lidar`, `y_cam = -z_lidar`,
`z_cam = x_lidar`) y `R0_rect` es la identidad. El centro baja `h / 2` hasta la cara inferior, el
tamaño `(l, w, h)` pasa a `h w l`, y `rotation_y = -yaw - pi/2`, envuelto en `[-pi, pi]`; `alpha` es
`rotation_y` menos el ángulo del rayo a la caja, `atan2(x, z)`. Las cajas concuerdan con la
calibración que las acompaña, e importar la exportación devuelve las mismas cajas con un margen de 2
micrómetros (`y` y `h` se escriben con precisión de micrómetro y el importador recalcula el centro a
partir de ambos), pero no están en el marco de cámara del equipo original, y proyectarlas en las
imágenes originales las ubicaría mal. Un ángulo escrito permanece en `[-pi, pi]` tras redondear: el
propio `pi` se escribe `3.141592`. No hay imagen, así que `P0` a `P3` son `[I | 0]`,
`Tr_imu_to_velo` es la identidad, la caja 2D son ceros, el truncamiento es `0` y la oclusión es `3`,
el desconocido de KITTI.

**La calibración es ficticia: desactiva el recorte por campo de visión.** Una importación de KITTI o
nuScenes no conserva la calibración de cámara de la fuente, así que ninguna release tiene una que
transportar, y la [matriz de formatos](architecture/backend/formats.md) anota esto en la fila de
exportación `kitti`. Las cajas y los puntos concuerdan con los `R0_rect` y `Tr_velo_to_cam`
escritos, pero `P2 = [I | 0]` no es ninguna cámara: un cargador que solo conserva los puntos que se
proyectan en la imagen, con `u >= 0`, `v >= 0` y profundidad positiva a través de `P2`, solo
conserva los que están delante, a la derecha y debajo del lidar, y descarta el resto de cada
escaneo. Desactiva ese recorte; en la configuración del dataset KITTI de OpenPCDet es
`FOV_POINTS_ONLY: False`. La exportación tampoco es un árbol KITTI listo para usar: los fotogramas
se nombran por hash de contenido en carpetas por partición sin `ImageSets/*.txt` ni `image_2`, así
que un cargador tipo OpenPCDet necesita un adaptador, y una exportación con origen nuScenes tiene la
misma disposición.

**Un `.bin` está en los ejes adelante-izquierda-arriba del lidar.** Un escaneo en `lidar_flu` se
escribe tal como está almacenado; uno en `lidar_rfu` o `camera_rdf` se convierte a `lidar_flu`,
puntos y cajas por igual, con la permutación de ejes de su marco, que conserva el yaw de cada
cuboide. Las coordenadas se escriben en las unidades propias del escaneo, que KITTI lee como metros.
Cada punto es float32 `x, y, z, intensity`, decodificado del PCD almacenado, cuyos campos se leen
por nombre y en cualquier tipo numérico: un escaneo importado de KITTI se reescribe byte por byte.
La intensidad se escribe tal como está, sin normalizar: la reflectancia propia de KITTI va de 0 a 1,
mientras que un escaneo importado de nuScenes trae de 0 a 255. Un punto con una coordenada no finita
se omite, y una intensidad ausente o no finita se escribe como `0`. Tres tipos de escaneo se
rechazan por activo con `ExportSourceUnreadable` en vez de escribirse mal: un escaneo PLY, un PCD
comprimido con LZF (`binary_compressed`) y un escaneo cuyas coordenadas se almacenan más anchas que
float32 y quedan a 8192 o más del origen, como las de un escaneo georreferenciado, que un `.bin`
float32 redondearía.

El nombre de clase es el primer token de KITTI, así que un espacio en blanco dentro de él se escribe
como `_`; dos nombres de clase que se volverían un solo token hacen rechazar la exportación, como
una clase escrita `DontCare`, que los lectores de KITTI tratan como una región a ignorar y el
importador descarta. Se rechaza una receta de preprocesamiento para este formato, porque transforma
imágenes.

### El formato MOTChallenge

`mot` escribe las cajas seguidas por tracks de una release como secuencias MOTChallenge
(MOT16/17/20), una por cada fuente que observa un track publicado: `<source-id>/seqinfo.ini`, todos
los fotogramas que la release contiene de esa fuente, observados o no, como
`<source-id>/img1/<frame:06d><ext>`, y `<source-id>/gt/gt.txt` con `<source-id>/gt/labels.txt`, la
disposición que el [importador `mot`](import.md#formats) lee de vuelta. El fotograma `n` es la
aparición en la posición `n - 1`, así que solo una posición sin fotograma en la release es un hueco
en `img1/`, y los fotogramas posteriores conservan sus números; `seqLength` llega hasta la última
posición contenida. Una fuente de video no figura en el manifiesto, y una release publicada antes de
la versión 9 no lista ninguna fuente, así que para un clip, o cualquier secuencia de una release
así, solo se escriben los fotogramas observados. Una fila es
`frame,id,bb_left,bb_top,bb_width,bb_height,conf,class,visibility`: la caja en píxeles tal como está
almacenada, `conf` `1` para una etiqueta sin confianza y su confianza en otro caso, `class` la
posición (desde 1) de la clase en el esquema de la release, que `labels.txt` lista en ese orden, y
visibilidad `-1` (desconocida). Un track cuyo ID importado es un entero positivo escrito sin ceros a
la izquierda lo conserva; los demás se numeran después del mayor de esos ID de su secuencia, en el
orden del manifiesto, así que no hay dos tracks de una secuencia con el mismo ID y los ID nunca
cruzan secuencias.

El manifiesto no contiene nombre de secuencia ni tasa de fotogramas, así que una secuencia se nombra
por el ID de su fuente y `frameRate` es la última posición escrita dividida por su marca de tiempo,
redondeada a seis decimales: una secuencia MOT importada o un clip devuelve su propia tasa, y una
temporización no uniforme conserva sus números de fotograma y pierde el espaciado. Una secuencia de
temporización desconocida (`null`, como la de una tarea de CVAT) se rechaza con
`ExportSourceUnreadable` nombrando el primer fotograma así, y también, con otro mensaje, una cuyos
fotogramas posteriores al primero estén todos en la marca de tiempo `0`, o cuyos fotogramas difieran
en tamaño en píxeles o tipo de imagen, porque `seqinfo.ini` tiene uno de cada uno. Declara
`supported_geometries` `{bbox}` y `tracked_only`, así que una caja que ningún track observa se
reporta descartada (consulta [descartado no es
degradado](#dropped-is-not-degraded-and-one-word-for-both-was-a-lie)); un fotograma cuyas etiquetas
están todas sin track se escribe igual cuando su fuente está listada, sin ellas. `lossy = True`:
atributos, procedencia, el nombre de la fuente y una confianza de exactamente `0` o `1` no tienen
adónde ir (`0` se lee de vuelta como entrada ignorada, `1` como ground truth). No se aplica la
receta de partición de la release, porque una secuencia no se corta entre particiones, y las
variantes aumentadas no observan ningún track y no se escriben. MOTS, cuyas filas son máscaras de
instancia, no se escribe.

#### A partir de cajas dibujadas sin track

Una caja dibujada a mano, o escrita por una ejecución de preetiquetado, es una anotación corriente.
Hasta que un track la observa, `track list` no muestra nada para su fuente, YOLO o COCO la exportan
sin identidad y `mot` la descarta. Nada vincula cajas en tracks por sí solo: lo hace una persona,
fotograma a fotograma, en una tarea que aún pueda escribirlos ([cómo un track observa
anotaciones](annotations.md#a-track-observes-annotations-an-annotation-knows-nothing-of-tracks)).
`track propose` no vincula cajas ya dibujadas. Una ejecución de seguimiento se detiene antes del
primer fotograma que tenga cualquier etiqueta ([seguimiento a través de una
secuencia](inference.md#tracking-through-a-sequence)), así que sobre un clip etiquetado desde su
primer fotograma no propone nada:

```text
$ visionset track propose "$JOB" --connection multi --source "$SOURCE" --start 0 --end 5
…
Proposed 0 track(s) over 0 occurrence(s); 0 detection(s) in no proposed track. Stopped before position 0 (annotated). Nothing written.
```

Este recorrido usa un clip cuya tarea abierta tiene dos autos y una furgoneta dibujados en los
primeros fotogramas, y un auto más que nadie va a seguir.
`tests/formats/test_mot_from_existing_boxes.py` ejecuta los mismos comandos. Primero busca la
aparición de cada fotograma y la caja de cada objeto. `annotation list` solo imprime ID; `--json`
da la geometría de cada caja, que distingue dos cajas de una clase:

```text
$ visionset track occurrences --source "$SOURCE"
ID                                    POSITION  TIMESTAMP  ASSET
43ce8eab-2029-4216-9fb0-8381aa768150  0         0          278e78a8-9b08-48e6-82ac-5055c1a7fc5e
130299b9-e890-488d-b933-55ec71e0b07b  1         0.1        4d03206c-c5f9-497e-8fba-ea1e09a9b433
aba44e77-eac2-4fc3-9b5a-7784aec45b30  2         0.2        6c93d740-eaf8-447a-89a1-8dac04397d97
…
$ visionset annotation list "$JOB" 278e78a8-9b08-48e6-82ac-5055c1a7fc5e --json
```

Luego inicia un track por objeto en su primera caja y observa la caja de ese objeto en cada
fotograma posterior. `track start` crea el track con la clase de la caja y observa la caja, en una
sola escritura:

```text
$ visionset track start --job "$JOB" --occurrence 43ce8eab-… --annotation 87d28c92-…
ID                                    CLASS  EXTERNAL_ID  OBSERVATIONS  FIRST  LAST
2f1270ee-4f77-4fde-94c4-86cc00c211c3  car    -            1             0      0
…
$ visionset track observe 2f1270ee-… --job "$JOB" --occurrence 130299b9-… --annotation 3ecf4faa-…
$ visionset track observe 2f1270ee-… --job "$JOB" --occurrence aba44e77-… --annotation 46ff2179-…
$ visionset track list --source "$SOURCE"
ID                                    CLASS  EXTERNAL_ID  OBSERVATIONS  FIRST  LAST
2f1270ee-4f77-4fde-94c4-86cc00c211c3  car    -            3             0      2
fe027f99-6102-4ab2-bbfa-11eeb4141c60  car    -            3             0      2
47dbab45-edc3-4567-89c4-6068fdce256c  van    -            2             0      1
```

`track start --json` imprime el track como JSON, con su `id`, para un script. `track show TRACK`
lista las observaciones. Se rechaza una caja de otra clase (`TRACK_CLASS_MISMATCH`), igual que una
en el activo de otro fotograma (`ANNOTATION_NOT_AT_OCCURRENCE`). Una caja se observa una vez: cuando
dos posiciones son un mismo activo, porque los bytes de los fotogramas son idénticos, el objeto
necesita una caja por posición (`ANNOTATION_ALREADY_OBSERVED`). Una caja en un fotograma
`pre_labeled` se rechaza con `ASSET_NOT_JUDGED`, porque nadie la ha juzgado. Edita el fotograma,
márcalo como `annotated` o confirma todos los fotogramas preetiquetados de la tarea con
`job confirm-pre-labeled "$JOB"`, y luego obsérvala. La caja conserva su procedencia `model`.

Termina el lote, publica y revisa la exportación antes de escribirla:

```text
$ visionset batch finish "$BATCH" --promote
$ visionset release publish --project street --tag v1
$ visionset export --project street --release v1 --format mot --check
CLASS  GEOMETRY  STATUS     ANNOTATIONS  ASSETS  REASON
car    bbox      supported  6            3
car    bbox      dropped    1            1       mot writes a label only where a track observes it, and drops it here: no track observes these 1
van    bbox      supported  2            2
mot would drop 1 annotation(s) across 1 asset(s), and write 0 annotation(s) across 0 asset(s) in a reduced form.
Re-run without --check and with --allow-lossy to export anyway.
$ visionset export --project street --release v1 --format mot --out street-mot --allow-lossy
$ cat street-mot/*/gt/gt.txt
1,1,2,4,12,10,1,1,-1
1,2,10,30,16,12,1,2,-1
1,3,40,20,14,12,1,1,-1
2,1,4,4,12,10,1,1,-1
2,2,13,30,16,12,1,2,-1
2,3,38,20,14,12,1,1,-1
3,1,6,4,12,10,1,1,-1
3,3,36,20,14,12,1,1,-1
```

Cada objeto conserva un ID en todos los fotogramas, y los dos autos tienen dos ID. Los ID son
enteros numerados por secuencia y por exportación, en el orden del manifiesto, no valores
almacenados, así que excluir un track con una selección de clases puede renumerar los demás. El auto
sin track no se escribe, y el reporte lo cuenta en `excluded_annotations`. De todos modos, `mot`
pide `--allow-lossy` en cada exportación, porque atributos, procedencia y el nombre de una fuente no
tienen adónde ir. Una fuente de video solo escribe sus fotogramas observados en `img1/`, así que una
posición que ningún track observa es un hueco en la numeración de fotogramas.

La misma release se exporta a YOLO solo con clase y caja, sin columna de ID. Su reporte nombra
`tracks` en `uncarried`, así que esa exportación también necesita `--allow-lossy`. `cvat-video`
también transporta los tracks. Una [selección de clases](#class-selection) conserva solo los tracks
y cajas de las clases elegidas, y no da consentimiento a ninguna otra pérdida.

**Cuando el lote ya está completo,** sus tareas no admiten más escrituras, así que ahí `track start`
se rechaza con `BATCH_NOT_IN_ANNOTATION`. Vincula las cajas en un [lote de
corrección](batches.md#corrections-open-on-the-labels-that-are-already-there) sobre los mismos
fotogramas y vuelve a publicar:

```text
$ visionset batch correct "$BATCH" --name link-tracks --asset "$ASSET0" --asset "$ASSET1" --asset "$ASSET2"
$ visionset batch approve "$CORRECTION"
$ visionset batch start "$CORRECTION"
$ visionset job start "$CORRECTION_JOB"
$ visionset track start --job "$CORRECTION_JOB" --occurrence … --annotation …   # and track observe, as above
$ visionset batch finish "$CORRECTION" --promote
Batch … is now completed, closing 1 job(s) with it.
Promoted 0 asset(s) into the dataset.
$ visionset release publish --project street --tag v2
```

`Promoted 0 asset(s)` es lo esperado. Los fotogramas y las cajas ya están en el dataset, y una
release lee los tracks que observan las cajas que copia, así que `v2` lleva los tracks. `v1` es
inmutable. Sigue rechazando una exportación `mot`, porque ningún track observa ninguna de sus cajas,
y el rechazo lo dice.

### Los formatos XML de CVAT

Dos formatos escriben XML 1.1 de CVAT, uno por dialecto, y los [importadores `cvat-images` y
`cvat-video`](import.md#formats) leen cada uno de vuelta. Ninguno es un "CVAT XML" genérico: cada
uno escribe solo su dialecto. Ambos escriben coordenadas en píxeles tal como están almacenadas, con
precisión completa en vez de los dos decimales de CVAT, una caja como `xtl = x`, `xbr = x + width`,
y los `points` de polígonos y polilíneas como `x,y;x,y;...`. `<meta><task>` nombra las clases de la
release en el orden del esquema, el `<type>` de cada etiqueta como el nombre de CVAT de su única
geometría (`rectangle`, `polygon`, `polyline`, `tag`) o `any` cuando declara varias, y sus
definiciones de atributos: un atributo `string` como `text`, `number` como `number` sin rango,
`boolean` como `checkbox` y `select` como `select` con sus opciones. Los valores de atributos de una
forma van como hijos `<attribute name>`, un booleano como `true` o `false`. La procedencia solo
sobrevive como el `source` de CVAT: `human` como `manual`, `model` como `auto` e `import` como
`file`. Toda forma es `occluded="0"` y `z_order="0"`. Una caja rotada (`obb`) es un `<box>` de su
ancho y alto alrededor de su centro, `xtl = cx - width / 2` e `ybr = cy + height / 2`, y un
`rotation` de su ángulo en grados en `[0, 360)`, en sentido horario en pantalla como CVAT gira una
caja (consulta [importación](import.md#formats)); una caja rotada con ángulo 0 no escribe
`rotation`, igual que CVAT, así que se lee como una caja alineada a los ejes. Al importarla, una
caja rotada conserva su centro y tamaño salvo redondeo de punto flotante y su ángulo con un margen
de `1e-9` radianes, porque se escribe con precisión completa; CVAT mismo redondea `rotation` y las
coordenadas a dos decimales, así que una caja guardada de nuevo por CVAT se mueve hasta `0.005`
grados y `0.005` píxeles. Un nombre o valor con un carácter de control que XML 1.0 no puede
transportar hace rechazar la exportación con `ExportSourceUnreadable` antes de escribir nada. Ambos
declaran `lossy = True`: la confianza, la visibilidad por vértice de una polilínea y el modelo
detrás de una etiqueta no tienen adónde ir.

`cvat-images` escribe `annotations.xml` y las imágenes en `images/`, nombradas por hash de
contenido, como CVAT for images 1.1: un `<image>` por activo con su `id` en el orden del manifiesto,
su `name`, `width` y `height`, y un `subset` que es su partición según la receta de partición de la
release o `default` si no hay una. Escribe íntegras las cajas, cajas rotadas, polígonos, polilíneas
y tags de clasificación (`<tag>`), así que sus `supported_geometries` son esas cinco y nada se
degrada.

`cvat-video` escribe CVAT for video 1.1, una tarea por cada fuente que observa un track publicado:
`<source-id>/annotations.xml` y todos los fotogramas que la release contiene de esa fuente,
observados o no, como `<source-id>/images/frame_<position:06d><ext>`. `<size>` llega hasta la última
posición contenida, y `<original_size>` es el único tamaño de los fotogramas; fotogramas de dos
tamaños o dos tipos de imagen hacen rechazar la exportación, lo que se comprueba para todas las
tareas antes de escribir ninguna. Solo falta una posición sin fotograma en la release: una que la
fuente nunca tuvo, o cuyo activo no está en el dataset. El importador, que identifica los fotogramas
por nombre, lee de vuelta una tarea así, pero CVAT, que numera las imágenes de una tarea una vez
ordenadas, desplazaría todos los fotogramas posteriores a ese hueco; una fuente publicada entera no
tiene ninguno. Una fuente de video no figura en el manifiesto, y una release publicada antes de la
versión 9 no lista ninguna fuente, así que para un clip, o cualquier secuencia de una release así,
solo se escriben los fotogramas observados. Las definiciones de atributos se escriben
`mutable="True"`, porque un valor puede cambiar de un fotograma a otro. Un track cuyo ID importado
es un entero no negativo escrito sin ceros a la izquierda lo conserva, y los demás se numeran
después del mayor de esos ID de su tarea. Cada observación es una forma con
`keyframe="1" outside="0"`; donde un track no continúa en el fotograma siguiente, sigue un fotograma
clave `outside="1"`, porque de lo contrario CVAT arrastra el track a través de un hueco y hasta el
final de la tarea. Un track de CVAT contiene un solo tipo de elemento de forma, así que un track que
observa dos hace rechazar la exportación; una caja y una caja rotada son ambas un `<box>` y pueden
compartir track. Declara `{bbox, obb, polygon, polyline}` y `tracked_only`, así que una etiqueta que
ningún track observa, y todo tag de clasificación, se reporta descartada. No se aplica la receta de
partición, y las variantes aumentadas no observan ningún track.

### El destino es de quien llama

`ReleaseService.export` comprueba `dest` antes de escribir, así que todas las interfaces rechazan
las mismas rutas con los mismos códigos:

- debe ser **absoluta**: una ruta relativa o con `~` es `EXPORT_DESTINATION_REFUSED`. La CLI
  resuelve primero `--out` contra su directorio de trabajo; MCP pasa `dest` tal como se da;
- debe estar **fuera del workspace**: se rechazan la raíz del workspace, todo lo que está debajo y
  cualquier directorio que la contenga, así que una exportación no puede escribir junto a
  `visionset.db` y `blobs/` ni recorrerlos al contar. Las rutas se comparan por identidad de
  archivo, y se rechaza otra grafía del mismo directorio en sistemas que no distinguen mayúsculas.
  Solo la tarea de exportación de la interfaz REST, al pasar `owned_by_workspace`, escribe dentro
  del workspace, en su propio `exports/`, que construye en un directorio temporal hermano y luego
  intercambia;
- un **archivo**, o un directorio que no se puede crear o leer, es `EXPORT_DESTINATION_REFUSED` con
  el motivo del sistema operativo;
- un directorio que **ya contiene archivos** es `EXPORT_DESTINATION_NOT_EMPTY`, salvo que quien
  llama pase `allow_non_empty` (`--allow-non-empty` en la CLI; el sobre de MCP lleva
  `retry_with: "allow_non_empty"`). De lo contrario, dos exportaciones en un directorio se
  mezclarían (los archivos `val`/`test` de una release particionada junto al `train` de una sin
  partición) bajo un reporte que solo nombra la segunda;
- un directorio **en el que otra exportación está escribiendo** (o uno dentro o alrededor de él) es
  `EXPORT_DESTINATION_REFUSED`, y la exportación rechazada no escribe nada. Cuando esa exportación
  ya escribió un archivo, la comprobación de vacío anterior responde antes con
  `EXPORT_DESTINATION_NOT_EMPTY`, y reintentar con `allow_non_empty` encuentra entonces
  `EXPORT_DESTINATION_REFUSED` hasta que la otra exportación termine. Comprobado el destino,
  `ReleaseService.export` lo crea si falta y lo reserva durante toda la ejecución, con un bloqueo
  consultivo (`flock`) sobre el propio directorio y uno compartido sobre cada directorio superior,
  así que los destinos anidados entran en conflicto y los hermanos no. El bloqueo nombra el
  directorio, no una grafía de su ruta. Vale entre dos exportaciones de un proceso, o de dos, sea
  cual sea la interfaz o el workspace. El sistema operativo lo libera cuando su titular termina o es
  terminado, así que una caída no deja una reserva obsoleta, y nada se escribe dentro ni junto al
  directorio para sostenerlo. El vacío se vuelve a comprobar bajo la reserva, así que se detecta una
  exportación terminada entretanto. La tarea de exportación REST construye en su propio directorio
  `.tmp-`, así que sus ejecuciones nunca se topan con el bloqueo.

Aun con consentimiento, el directorio **no** se vacía (borrar archivos bajo una ruta que nombró
quien llama no le corresponde al kernel), así que los conteos de `ExportResult` describen entonces
el directorio tras ejecutarse el plugin, no solo esta ejecución. La tarea de exportación REST, en
cambio, reemplaza su propia ruta, construyendo en un directorio temporal hermano e intercambiándolo,
pues ella misma construyó la ruta. Una exportación al directorio de quien llama se escribe en el
sitio, pero una exportación que **falla** (un rechazo que el plugin lanza a media escritura, como el
carril sin ordenar de TuSimple o una exportación de pose sobre geometrías mixtas, un error al
escribir o una cancelación) la limpia el propio `ReleaseService.export`, antes de soltar la reserva:
un directorio que creó y halló vacío bajo la reserva se elimina, y de lo contrario solo se elimina
lo que la ejecución agregó, así que los archivos que ya estaban permanecen, la salida terminada de
otra exportación permanece y un reintento no encuentra `EXPORT_DESTINATION_NOT_EMPTY`. Donde no se
puede bloquear un directorio (Windows, o un sistema de archivos de red como NFS), la exportación
registra una advertencia y corre sin reserva, y dos exportaciones al mismo directorio aún pueden
descartar la salida de la otra. Esto vale en todas las interfaces (REST, CLI, MCP, SDK), porque
todas pasan por el servicio. Un exportador llamado directamente, sin el servicio, no tiene esa
limpieza y puede dejar archivos. Solo un proceso terminado a media exportación deja un directorio
parcial: bórralo, o elige uno nuevo, y vuelve a exportar.

Luego se **comprueba el hash** de cada blob de imagen de la release, como hace `verify`, y uno
ausente, ilegible o alterado es `EXPORT_SOURCE_UNREADABLE` nombrando el activo, antes de crear
`dest`, así que una exportación rechazada no escribe nada. La receta se comprueba antes que `dest`,
así que reintentar con `allow_non_empty` no topa después con un rechazo de receta. La comprobación
de hash precede a la copia en vez de abarcarla: un blob reescrito entretanto no se detecta.

Cuenta `ReleaseService` y no el plugin, a propósito: un número reportado por lo que describe no se
puede comprobar, y un exportador que no escribe nada debe reportar cero en vez de decir lo que
pretendía hacer.

## En la terminal

```bash
visionset release publish --tag v1.0 --project road-signs --split 0.7,0.15,0.15 --seed 42
visionset release list --project road-signs
visionset release verify v1.0 --project road-signs
visionset release split-preview --project road-signs --split 0.7,0.15,0.15 --seed 42
visionset release split-report v1.0 --project road-signs
visionset release quality v1.0 --project road-signs --format coco
visionset export --project road-signs --release v1.0 --target yolo11 --out ./out
visionset export --project road-signs --release v1.0 --format coco --out ./out
visionset export --project road-signs --release v1.0 --target yolo11 --recipe yolo-640 --out ./out
visionset target list
```

`--split` es **una** opción y no tres, porque una partición es un solo concepto, `0.7,0.15,0.15` es
como se escribe en todas partes, y un indicador implica un solo rechazo que redactar. `--seed` va
aparte; no es una fracción, y sin `--split` se rechaza con salida 2 porque no cambiaría nada.
`--group-by group_label` [mantiene un grupo en una partición](#keeping-a-group-in-one-fold) y se
rechaza igual sin `--split`. Una cadena que no son tres números es salida 2, un error de uso.
Fracciones que no suman la unidad, o `--group-by sequence` sin `--block-size`, son el
`VALIDATION_ERROR` que responden REST y MCP para la misma receta, con salida 1: `SplitRecipe`
decide, y la CLI reporta su rechazo como cualquier otro.

**Un tag de release distingue mayúsculas donde un nombre de proyecto no.** Ambas comparaciones
están en el kernel junto al índice que las impone (`ReleaseService.get_by_tag`,
`ProjectService.get_by_name`), porque son opuestas y una interfaz que rederivara una acabaría
eligiendo la equivocada.

**`release publish --split` advierte en stderr** (no con `--json`, cuyos clientes llaman
`split-report`) cuando el corte que almacenó tiene una [advertencia](#what-the-cut-came-to), y
publica igual; `release split-report TAG` imprime los activos, unidades, grupos (solo en recetas
agrupadas), proporción solicitada y real de cada partición y anotaciones por clase, y las
advertencias, y `--json` da el cuerpo REST. Una release sin receta es salida 1 con
`NO_SPLIT_RECIPE`.

**`release verify` sale con 1 cuando la respuesta es no.** Nada se rechazó (la comprobación corrió y
encontró daño), pero una salida distinta de cero es lo que `grep` y `diff` ya significan, y la única
forma de que un script decida según el resultado sin analizar la salida:

```bash
visionset release verify v1.0 --project road-signs && ./train.sh
```

Para `export`, la CLI resuelve el nombre mediante el registro de plugins y entrega la *instancia* a
`ReleaseService.export`, porque el kernel tiene prohibido importar el registro. Resuelve un formato
con `pick` y un destino con `resolve_target`, nunca con una búsqueda en un dict: un `KeyError` está
fuera del árbol `VisionSetError` y un error de tecleo respondería con un traceback en vez de la
lista de nombres instalados. `visionset format list` y `visionset target list` imprimen esas listas
sin abrir ningún workspace, y `visionset format matrix` agrega los importadores y las pruebas
registradas para cada formato (consulta la [matriz de
verificación](architecture/backend/formats.md#verification-matrix)).

**`--target` y `--format` son una sola elección.** Un destino es el modelo que la release va a
entrenar y se resuelve al formato que escribe para él; un formato no apunta a ningún entrenador. Dar
ambos, o ninguno, es un error de uso con salida 2, pues el error está en la línea de comandos y aún
no se abrió nada. `--format yolo`, el antiguo nombre de `ultralytics`, sigue funcionando durante una
release e imprime en stderr una línea de obsolescencia que nombra el nombre actual.

`--allow-lossy` es la tercera palabra de control, nunca fusionada con `--yes` ni
`--allow-destructive`. Los formatos son [los dialectos YOLO](#the-yolo-dialects),
[COCO](#the-coco-format) y [VOC](#the-pascal-voc-format), más abajo.

Si una exportación omite o reduce algo, los nombres van a **stderr** con el resto de la prosa, así
que `visionset export … | xargs` sigue recibiendo exactamente el directorio. Una clase descartada
aparece en una línea `Not carried by`, una reducida en su propia línea:

```
Written in a reduced form by yolov5-yaml: lane (2). See visionset-export-report.json.
```

`--json` lleva todo el reporte bajo `compatibility`, para quien nunca abre el directorio.

**`export --check` permite ver ese reporte antes de comprometerte** (#163). Hasta que llegó,
`check_export` era accesible por HTTP y desde MCP y desde ningún lugar en la terminal, así que solo
se podía saber el costo de una exportación intentándola y leyendo un rechazo que no nombraba ni las
clases ni los conteos:

```bash
$ visionset export --check -p road-signs --release v1.0 -f yolov5-yaml
CLASS  GEOMETRY  STATUS     ANNOTATIONS  ASSETS  REASON
lane   polygon   degraded   2            2       yolov5-yaml writes a polygon as its bounding box; the shape is lost
sign   bbox      supported  4            4
yolov5-yaml would drop 0 annotation(s) across 0 asset(s), and write 2 annotation(s) across 2 asset(s) in a reduced form.
Re-run without --check and with --allow-lossy to export anyway.
```

Salida **1**, según el precedente de `release verify`, y según `consent_required`, el campo que
controla `export` (consulta [El consentimiento se exige solo para una pérdida que esta release
sufriría](#consent-is-required-only-for-a-loss-this-release-would-suffer)): un formato con pérdida
que no nombra nada que pierda sale con 1 aquí aun con la tabla limpia, porque si no,
`--check && export` prometería algo que la exportación rechaza. Un formato que transporta la release
entera sale con 0 con `coco carries everything this release holds.`, y uno que no escribiría ninguna
de sus etiquetas sale con 1 con [el
rechazo](#an-export-of-no-labels-is-refused-whatever-the-consent) en vez de la línea
`--allow-lossy`, pues ningún consentimiento lo resuelve:

```bash
$ visionset export --check -p road-signs --release v1.0 -f dota
CLASS  GEOMETRY  STATUS   ANNOTATIONS  ASSETS  REASON
lane   polygon   dropped  2            2       dota cannot place a polygon and drops it
sign   bbox      dropped  4            4       dota cannot place a bbox and drops it
dota would drop 6 annotation(s) across 4 asset(s), and write 0 annotation(s) across 0 asset(s) in a reduced form.
format 'dota' would write none of the 6 label(s) release 'v1.0' holds, and no consent accepts an export of no labels; export to a target or format that carries bbox, polygon, as the export target catalog lists.
```

Una pérdida que ninguna fila puede mostrar se nombra en su propia línea: sobre la misma release de
etiquetas importadas, la tabla del destino `yolo11` es toda `supported`, y `--check` igual sale con
1 con `ultralytics does not write the provenance this release holds.`, la faceta `uncarried`. Las
`format_notes` de un formato se imprimen sobre el resumen, y una exportación rechazada no imprime ni
las notas ni el resumen.

El rechazo de un `export` real ahora también nombra el indicador que una persona escribe. La frase
del kernel dice `allow_lossy`, que es el parámetro del servicio; `_HINTS` de `cli/_errors.py` agrega
`--allow-lossy` y `--check` debajo, así la interfaz aporta un remedio sin torcer un mensaje del
dominio hacia un cliente. Consulta [cli.md](cli.md#visionset-release-and-visionset-export).

## Por HTTP

La [API](api.md) es este servicio, una ruta por método, más la lista de formatos.

```
POST /datasets/{id}/releases  { "tag": …, "split"? }  → 201 ReleaseOut
GET  /datasets/{id}/releases                          → 200 ReleasePage
GET  /releases/{id}                                   → 200 ReleaseOut
GET  /releases/{id}/manifest                          → 200 application/json, raw
GET  /releases/{id}/verify                            → 200 ReleaseVerificationOut
GET  /releases/{id}/assignment                        → 200 SplitAssignmentOut
GET  /releases/{id}/split-report                      → 200 SplitReportOut
GET  /releases/{id}/quality?target=|format=            → 200 QualityReportOut
GET  /releases/{id}/export-compatibility?target=|format=&recipe=   → 200 ExportCompatibilityOut
POST /releases/{id}/export?target=|format=&allow_lossy=&recipe=    → 202 BackgroundJobOut
GET  /formats                                                 → 200 FormatPage
GET  /export-targets                                          → 200 ExportTargetPage
```

**`target` y `format` son alias de query, y se da exactamente uno.** Ambos o ninguno es un 422
`VALIDATION_ERROR` cuyo único error tiene `loc: ["query"]` y el mensaje
`give exactly one of target and format`, y el cliente decide por código y ubicación, como en toda
solicitud mal formada. Un destino desconocido es 404 `EXPORT_TARGET_NOT_FOUND` que nombra los
instalados; un destino que declaran dos formatos instalados es 500 `EXPORT_TARGET_CONFLICT`.

**La descarga del manifiesto son los bytes crudos del almacén de blobs**, no
`ReleaseService.manifest()` reserializado, y ese es el propósito de la ruta, no una optimización. Un
manifiesto es evidencia fijada por hash: lo que llega debe dar el `manifest_hash`, y una ida y
vuelta por el codificador JSON de este build pondría un segundo serializador entre un cliente y los
bytes *de los que* es el hash. El `ETag` es ese digest y la respuesta es
`Cache-Control: …, immutable`, ambos honestos porque un documento nombrado por su propio hash no
puede cambiar.

**`verify` es un GET y no es gratis.** No cambia nada, que es lo que decide el método, pero vuelve a
leer y a calcular el hash de cada blob que la release nombra. Responde con un reporte y no con un
veredicto, porque "¿sigue intacta?" tiene más de dos respuestas útiles y quien mira un workspace
dañado necesita la lista. `missing` y `corrupt` son listas separadas porque son fallas distintas con
remedios distintos, y `ok` se publica como un campo simple para que un cliente no vuelva a derivar
la conjunción de forma ligeramente distinta a la nuestra.

**`split` es `{train, val, test, seed?, group_by?}`**, y `ReleaseOut.split` responde los cinco, con
`group_by` en `null` para una receta que no agrupa. `group_by` acepta `"group_label"` y nada más;
otro valor es un 422 `VALIDATION_ERROR`.

**Una release sin receta de partición no tiene asignación ni reporte de partición**, y eso es un
`404 NO_SPLIT_RECIPE` y no una respuesta vacía. Sin receta hay un solo conjunto sin dividir;
responder todo entrenamiento sería indistinguible de una receta real que lo dijera. Una release
desconocida es el otro 404, `RELEASE_NOT_FOUND`, y el código es lo que distingue "no existe tal
release" de "esa release se divide en una sola partición".

**La exportación se encola**; este documento decía lo contrario. La limitación era que lanzar y
consultar periódicamente necesita una fila que consultar y una fila necesita una tabla; #328 le dio
al producto una genérica, así que el argumento caducó. `ultralytics` escribe un archivo por imagen y
copia los píxeles, minutos de trabajo tras una solicitud que no puede reportar avance y con el
timeout de cada proxy por delante.

```
POST /releases/{id}/export?format=ultralytics   →  202 Accepted
                                            Location: /background-jobs/{job_id}

GET  /background-jobs/{job_id}           →  200 { "state": "running",   … }
GET  /background-jobs/{job_id}           →  200 { "state": "succeeded", "result": { … } }
GET  /background-jobs/{job_id}/artifact  →  200 application/zip
```

**Todo lo que se puede decir a quien llama se dice ahora**, la mitad sobreviviente de la forma
anterior: un formato desconocido es un 404 y una exportación con pérdida sin consentimiento es un
409, ambos en *esta* solicitud, y ninguno crea una tarea. Así, quien tiene un ID de tarea tiene una
que correrá. La comprobación de consentimiento ocurre entonces dos veces (una aquí como respuesta,
otra en el worker como garantía), que es el mismo trato que ya hacen una comprobación previa de
unicidad y su índice único.

La salida se construye en `<workspace>/exports/<release_id>/<format>/`, un directorio propiedad del
servidor como `uploads/`, y el manejador lo reemplaza en cada ejecución para que el zip describa
*esta* exportación y no la anterior. Cada ejecución construye en un hermano `.tmp-`, intercambia el
directorio y al final renombra el zip, así que el zip que nombra una tarea siempre está completo y
una ejecución fallida deja la exportación anterior. Dos ejecuciones concurrentes de una release y
formato no necesitan bloqueo, pero si difieren en destino o receta, el directorio y el zip pueden
venir de ejecuciones distintas, cada uno completo. Si se termina el proceso entre los dos
renombrados del directorio, no queda ningún directorio en la ruta final; al arrancar, el servidor
restaura el nombre del `.tmp-<format>-<token>.old` retirado cuando nada tomó su lugar, y elimina
otros restos `.tmp-` un día después de su último cambio (consulta
[persistence.md](persistence.md#temporary-files-a-killed-process-leaves-behind)). El zip es hermano
de ese directorio, no está dentro, así que reexportar no puede meter el anterior en el nuevo.

**Nada caduca, y es política, no un vacío.** Una exportación queda en `<workspace>/exports/` hasta
que alguien la borra: sin TTL, límite de tamaño, proceso de limpieza ni ruta `DELETE`. VisionSet es
local-first y el disco es del usuario: una herramienta que eliminara en silencio un conjunto de
entrenamiento que alguien exportó, según un calendario que no eligió, resolvería un problema no
reportado con una acción irreversible. Es la postura de los blobs y las cargas preparadas, declarada
aquí para que "las exportaciones nunca se limpian" se lea como una respuesta y no como una omisión.
Un despliegue que quiera una política la define: el directorio son archivos corrientes bajo una ruta
que eligió el operador, y `find`, un cron o una regla de retención del volumen la expresan mejor que
el producto. Reexportar es gratis, así que borrar todo es seguro.

**Qué formatos existen es una propiedad del despliegue**, así que lo responde `GET /formats` y no
este documento. `lossy` está en la fila para que un cliente sepa antes del POST si la exportación
necesitará `allow_lossy=true`, en vez de descubrirlo al recibir un 409; `geometries` y `modalities`
junto a él son lo que el formato declara que puede escribir, y `targets` nombra los modelos para los
que escribe. `GET /export-targets` es la misma instalación vista desde el entrenador, una fila por
destino con su `format`, `tasks`, `geometries` y `hints`, aplanada para que un cliente dibuje un
control a partir de una lectura. La tarea que lanza una exportación lleva `target` y `format` en su
payload y su resultado, y el zip igual se deposita en `<workspace>/exports/<release_id>/<format>/`.

**`export-compatibility` es la verificación previa, y es opcional.** La misma release, el mismo
nombre de formato y el mismo documento con el que la exportación rechaza y que escribe en su propia
salida: un cliente con diálogo de consentimiento pregunta primero; uno que prefiere el rechazo no
necesita hacerlo. Es un GET: no escribe nada y una release es inmutable, así que la respuesta es
igual de estable. El 409 lleva el cuerpo idéntico bajo `detail.compatibility`.

## Errores

| Error | Cuándo |
| --- | --- |
| `DatasetNotFound` | Ningún dataset tiene ese ID en este workspace; uno de *otro* workspace se lee como inexistente, no como prohibido. |
| `ReleaseNotFound` | Ninguna release tiene ese ID en este workspace. |
| `SchemaNotFound` | El proyecto no tiene esquema: no hay versión que fijar. Se comprueba antes que el vacío. |
| `EmptyRelease` | El dataset no tiene activos. Una release de nada es un artefacto con el que nadie puede entrenar. Cero *anotaciones* está bien: las imágenes sin etiquetar son datos de entrenamiento legítimos. |
| `InvalidName` | El tag de release queda en blanco al recortarlo, supera 128 caracteres o no es un slug: debe empezar con letra o dígito y contener solo letras, dígitos, `.`, `_`, `+` y `-`, porque puede volverse un componente de ruta en una exportación. Solo se comprueba al publicar; buscarlo nunca lo rechaza por su forma. Los tags distinguen mayúsculas. |
| `ReleaseTagTaken` | Este dataset ya tiene una release con esa etiqueta. **Distingue mayúsculas**: es un identificador como una etiqueta de git, así que `v1.0` y `V1.0` son dos releases. Lo imponen una comprobación previa y un índice único, este último para que una carrera no eluda la primera. |
| `NoSplitRecipe` | Se pidió `assignment` o `split_report` a una release publicada sin receta. No es un error de la release: sin receta hay un solo conjunto sin dividir, e inventar una respuesta de todo entrenamiento sería indistinguible de una real. |
| `UnserializableManifest` | Un manifiesto contiene un número NaN o infinito. La geometría de anotación los rechaza al escribir; esto cubre valores que llegan a un manifiesto por otra vía; el JSON canónico no puede expresarlos, y escribir `null` o el token suelto `NaN` perdería datos o produciría un documento ilegible para otras herramientas. |
| `CalibrationMissing` | Un activo con una etiqueta 3D no tiene calibración, ni propia ni de su fuente. 409. |
| `CalibrationResolutionMismatch` | Un activo con una etiqueta 3D tiene una calibración medida en otro tamaño que el del activo. 422. |
| `WorkspaceCorrupt` | El blob del manifiesto desapareció o no es un manifiesto legible, o el trunk contiene un activo que no está almacenado. Son garantías que fallan, no entidades que faltan. |
| `ExportSourceUnreadable` | La release nombra bytes que una exportación no puede usar: el blob desapareció, ya no coincide con su hash de contenido, no es una imagen que el formato pueda escribir o es un escaneo que `kitti` no puede decodificar; también una receta para una exportación que escribe escaneos, y una release para la que el formato no tiene disposición, como una exportación de pose `ultralytics` que además contiene cajas o dos conteos de puntos clave, o una clase de puntos clave `coco` sin especificación cuyas etiquetas discrepan en el conteo. **409, no 500**: la solicitud está bien y el estado almacenado no, así que el mensaje nombra el activo y llega a quien llama. Para un blob ausente o alterado el remedio es `verify` y restaurarlo; para la receta, exportar sin ella. Una versión anterior de esta herramienta lo ignoraba en silencio y entregaba un conjunto de entrenamiento con una imagen menos. |
| `ExportBudgetExceeded` | Una exportación con receta entregaría a su formato más archivos, o un tamaño estimado mayor, que el [presupuesto de exportación](preprocessing.md#the-export-budget) (por defecto 100,000 archivos y 64 GiB). Se rechaza en la verificación previa y en el worker de la tarea, antes de escribir; una exportación sin receta no está sujeta a él. 409. |
| `ExportDestinationRefused` | El directorio es relativo, está dentro del workspace o lo contiene, es un archivo, no se puede crear o leer, u otra exportación está escribiendo en él. No se puede anular; el remedio es otra ruta o esperar a la otra exportación. |
| `ExportDestinationNotEmpty` | El directorio ya contiene archivos y quien llama no pasó `allow_non_empty`. Se puede anular; los archivos se conservan y se cuentan. |
| `ExportFormatNotFound` | No hay nada instalado con ese nombre de formato. Lo lanza el registro de `visionset.formats`, no este servicio: el kernel nunca ve un nombre. |
| `ExportTargetNotFound` | Ningún formato instalado declara un destino con ese nombre. Lo lanza `resolve_target` en el puerto, sobre los exportadores que pasó la interfaz; el mensaje nombra los destinos instalados. |
| `ExportTargetConflict` | Dos formatos instalados declaran un mismo nombre de destino. Defecto de la instalación, no de la solicitud (500 por HTTP), y el remedio es quitar una de las distribuciones o exportar por nombre de formato. |
| `InvalidExportTarget` | Un formato instalado declara un destino que promete una geometría que el formato nunca escribe. Se rechaza al escanear el registro: un plugin defectuoso hace fallar cada listado y no una exportación. |
| `LossyExportNotConsented` | El formato elegido no puede transportar todo lo que contiene la release, y quien llama no pasó `allow_lossy`. Se lanza cuando el reporte de esta release no está limpio, nombra una faceta en `uncarried` o viene de un formato con pérdida que no dice qué pierde, y lleva ese reporte. Se puede reintentar con el indicador, así que el cliente debe decidir por el código, nunca por el 409. |
| `PreprocessingRecipeNotFound` | El proyecto de la release no tiene receta con el nombre que recibió la exportación. Se resuelve con el proyecto del dataset de la release. |
| `AugmentationRequiresSplit` | La receta pide variantes aumentadas y la release se publicó sin receta de partición, así que no hay partición de entrenamiento que aumentar. Se lanza en la verificación previa y al exportar. |
| `PreprocessingStepUnsupportedGeometry` | Un paso de la receta no puede transformar una geometría que la exportación llevaría: `rot90` o `rotate` sobre una polilínea, un redimensionado `fill` o `center_crop` sobre una polilínea, una caja rotada o puntos clave, un redimensionado, volteo o giro sobre una etiqueta 3D, `coarse_dropout` sobre cualquier cosa salvo una caja, caja rotada o puntos clave, `shear` o `random_resized_crop` sobre una caja rotada, `perspective` sobre una caja o caja rotada, o `random_crop`, `random_resized_crop` u `object_safe_crop` sobre un tag de clasificación. Es un rechazo, nunca un consentimiento: una etiqueta que no puede seguir a su imagen no es algo que se consienta. Lleva el paso, la geometría y el primer activo. |
| `AugmentationIncompatible` | El [resolutor de compatibilidad](preprocessing.md#which-step-serves-which-label) rechaza un paso de la receta para una etiqueta que la exportación llevaría, por un motivo distinto de una partición ausente, una geometría que el paso no puede mover, un escaneo o un driver faltante: hoy, que el destino de la exportación entrene la etiqueta para una tarea que la operación no atiende. Lleva todas las entradas rechazadas, no solo la primera. Se lanza en la verificación previa y al exportar. |
| `PreprocessingDriverNotFound` | Ningún driver instalado aplica un tipo de paso que la receta contiene. Depende de la instalación, no de la solicitud, 500 por HTTP; el mensaje lista los tipos instalados. |


## En el navegador

La pantalla de dataset de `@visionset/ui-core` contiene las estadísticas, la cronología de releases,
el diálogo de publicación, las [recetas de preprocesamiento](preprocessing.md) del proyecto y la
exportación, dirigida a un modelo de destino, con una receta elegida a su lado. Toma tres cosas de
esta página sin redecidirlas: una release es inmutable, así que nada ofrece editarla; la
verificación es **a pedido**, porque vuelve a leer cada blob; y las fracciones de una partición se
comparan con la misma tolerancia que usa el kernel, ya que `0.7 + 0.15 + 0.15` no es `1.0`.

El consentimiento de exportación es `allow_lossy` y nunca `confirm`; consulta
[ui.md](ui.md#the-dataset-its-releases-and-getting-the-data-out).
