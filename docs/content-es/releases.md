# Emisiones

Una emisión es un inmutable *snapshot del proyecto es [*dataset](datasets.md). Su manifestar
récords los medios de comunicación exactos y #sello en publicación, el *schema utilizado para  validarles, y una
receta de ruptura opcional. Publicar una emisión nueva para captar más tarde edita o cambios de afiliación.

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

## Qué congelaciones editoriales

| Congelado al manifestar | Continuado la fila de emisión |
| --- | --- |
| Cada ventaja en el tronco, por contentar *hash, con su *`uri` y dimensiones | *`tag`, *`manifest_hash` |
| Cada anotación en aquellas ventajas, **copiados** - geometría, atributos, *provenance | *`created_at`, *`visionset_version` |
| El proyecto  activo *schema versión y sus clases | *`schema_version`, *`asset_count`, *`annotation_count` - un leer *cache |
| La receta de ruptura, cuándo  hay uno | La receta de ruptura - un leído *cache, de manifestar versión 13 |
| Las ventajas de miembro consienten cubiertas, cuándo un publicar necesitado *`allow_unreviewed` | *`unreviewed_asset_count` - un leído *cache, 0 sin consentir |
| el mapa de profundidad de Una ventaja, por el contenido *hash de sus muestras, con su *`origin`, cuándo  lleva un | - |
| Las ventajas de quién mapa de profundidad estimado *`exclude_estimated_depth` dejado fuera de | *`excluded_estimated_depth_count` - un leído *cache, 0 cuando ninguno quedó fuera |

Una profundidad de holding de la emisión declara cada mapa  *`origin`. Publicando con *`exclude_estimated_depth`
(CLI *`--exclude-estimated-depth`) mantiene cada ventaja pero deja cada cual mapa estimado fuera, así que un *dataset
que tiene que aguantar profundidad medida sólo puede ser publicada y exportada tan; la emisión dice cuántos
 dejó fuera en *`excluded_estimated_depth_count`, y una exportación no escribe ningún mapa la emisión no aguanta.
 Es un publicar opción, no un consentimiento de exportación: la emisión es qué está exportado.

Una emisión toma el tronco como  es cuándo *`publish` carreras. Editorial está rechazado con 409
*`RELEASE_HAS_UNREVIEWED_WORK` mientras un lote abierto ha salvado obra en una ventaja
de miembro, a no ser que los consentimientos de visita (*`allow_unreviewed`, CLI *`--allow-unreviewed`); la regla, el
remedio y qué consentimiento es en [qué una emisión ve del *trunk](datasets.md#what-a-release-sees-of-the-trunk).
Con consentimiento, etiqueta un lote abierto ha salvado pero nadie ha revisado está incluido; el manifestar
nombres aquellos miembros en *`unreviewed_consent` (manifiesta versión 14). Un miembro que tuvo #sello cuándo un
lote abierto empezó y tiene ninguno ahora nunca es incluido que manera: residuos editoriales con 409
*`RELEASE_HAS_DELETED_LABELS` cualquier cosa el consentimiento, porque una lista de #sello vacía leería como
revisado negativo ([un miembro *emptied bajo abierto *work](datasets.md#a-member-emptied-under-open-work)).
Un genuino negativo aclarado otra vez en un lote abierto empezó sin #sello y está liberado como uno. Una ventaja revisó tan vacía es un miembro sin #sello y exportaciones como
negativos donde el formato puede decir tan; un *`skipped` o *`pre_labeled` la ventaja nunca es promovida al
tronco. La excepción es una ventaja  ya promovió: si una corrección más tarde lo marca *`pre_labeled` o
*`skipped`,  se queda un miembro y está liberado con cualesquier #sello  aguanta, porque el ascenso sólo
añade y nada saca (ve el guardiadelote abierto encima).

Comisariando una ventaja fuera del tronco después, marcaje uno de aquellas ventajas otra vez en un lote
más tardío, o creando un nuevo *schema la versión cambia **ninguno** del manifestar. Las #sello son copias ,
no remisiones.

## Por qué dos publica acuerda byte para byte

Nada cronometra-, máquina- o identidad-concreto va dentro del documento: ningún *timestamp, ninguna etiqueta, ninguna
emisión *id. Aquello es por qué

```python
first = releases.publish(dataset.id, "v1")
second = releases.publish(dataset.id, "v2")  # nothing changed in between
assert first.manifest_hash == second.manifest_hash
```

Controles como hacienda del diseño más que tan algo el servicio arregla. Dos
caída de consecuencias fuera de él:

- El manifestar *hash es un real *fingerprint. Dos emisiones con el mismo *hash contener las mismas
  ventajas y las mismas #sello, quienquiera les publicó y siempre que.
-  Comparten **uno *blob**. La tienda es contenido -dirigido, así que el segundo *`put` es un no-*op. Aquellos
  controles para el mismo contenido bajo la misma receta de ruptura: la receta es parte  del documento de
  manifestar versión 13, así que dos emisiones de uno *dataset debajo dos recetas son dos documentos .

Ordenando es canónico más que histórico: clase de ventajas por contentar *hash y entonces por *id, y la clase de #sello de una
ventaja por *id. El *`Manifest` el modelo aplica que él, encima construcción - una regla el
artefacto depende encima pertenece al artefacto, no a los hábitos de quienquiera construye uno. Qué lote
una ventaja llegada en, y en qué día, el mosto nunca logra los bytes.

*`Manifest.classes` Es el colección que no *es* ordenado. Un *schema  orden de clase es
*authored -  conduce cómo una superficie de marcaje les lista - tan  es parte  del contrato congelado.

**El manifestar *hash es un *snapshot identidad, no una identidad de contenido universal.** *`ManifestAsset.uri`
Es un *workspace-ruta local, mantenido porque un exportador nombra sus limas de salida de él. Las mismas
imágenes *ingested en otra máquina produce un diferente manifiesta.

### El manifestar es versión de formato propio

*`manifest_version` Nombres la forma del documento él, independiente del *workspace
el formato de la base de datos y de la versión de envase. Una complexión escribe la **versión más baja que puede
expresar la emisión**: **3** para una emisión de imágenes sin 3D #sello, **4** para uno aquello aguanta
cualquiera, **5** para uno aquello aguanta un punto-ventaja de nube, **6** para uno aquello aguanta una ventaja con una
#sello de grupo, **7** para uno aquello aguanta una anotación una pista observa, **8** para uno aquello
aguanta un *rotated caja (*`obb`), **9** para uno aquello aguanta una ventaja de una imagen-fuente de secuencia o
una observación de quién cronometrando es desconocido, **10** para uno aquello aguanta un *`mask`, **11** para uno
aquello aguanta una ventaja de un punto-secuencia de nube o una pista que observa un escáner, y **12** para uno
aquello aguanta un *`keypoints` la #sello o cuyas clases llevan un *keypoint *spec, **13** para uno
publicado con una receta de ruptura, **14** para uno de quién publica consentido a *unreviewed obra,
**15** para uno publicado con una receta que [cortes *sequences](#keeping-a-sequences-neighbours-apart),
**16** para uno aquello aguantó una ventaja que lleva un mapa de profundidad antes de orígenes estuvo grabado, **17**
para uno aquello aguanta un mapa de profundidad ahora, o dejó un estimado uno fuera, y **18** para uno cuyas clases
designan un [región de texto  *attributes](schemas.md#text-regions).

| Versión | Desde | Qué cambiado |
| --- | --- | --- |
| 1 | la primera emisión | - |
| 2 | #584 | *`LabelClass.geometries` acaecía plural; una versión-1 clase  singular *`geometry` cargas quietas |
| 3 | #352 | un *polyline puede llevar por-vértice *`visibility` |
| 4 | #1038, #1045 | el *`polyline_3d` y *`cuboid_3d` geometrías, y un *`calibration` en cada ventaja que lleva uno |
| 5 | #1046 | una ventaja  *`modality`, y en un punto-ventaja de nube su *`point_cloud` *metadata y el escáner *`frame` |
| 6 | #1147 | una ventaja  *`group_label`, el grupo su *importer colocado él en |
| 7 | #1181 | *`tracks`, cada cual con las observaciones de él la emisión aguanta |
| 8 | #1160 | el *`obb` geometría, un *rotated rectángulo de píxel |
| 9 | #1199 | *`sources`, cada imagen-fuente de secuencia con las ocurrencias los controles de emisión; un *`timestamp` puede ser *`null` |
| 10 | #1162 | el *`mask` geometría, una carrera-la #periodo codificó *raster |
| 11 | #1189 | una fuente  *`kind`, *`point_cloud_sequence` para un punto-secuencia de nube, y pistas sobre sus escáners |
| 12 | #1158 | el *`keypoints` geometría y la clase *keypoint *spec |
| 13 | #1315 | la emisión  *`split` receta |
| 14 | #1326 | *`unreviewed_consent`, el consentimiento de miembros a *unreviewed la obra cubrió |
| 15 | #1456 | una receta  *`group_by: "sequence"` y *`block_size`, y debajo lo cada marco de vídeo  *`clip_frames` |
| 16 | #1714 | una ventaja de imagen  *`depth`: el *blob de su mapa de profundidad, su cuenta de píxel válida y gama, y su *`source` |
| 17 | #1792 | un mapa de profundidad  *`origin` (*`measured`, *`imported` o *`estimated`), y *`excluded_estimated_depth`, las ventajas de quién mapa estimado el publicar dejado fuera |
| 18 | #1713 | una clase  *`text` señalamiento: los atributos que aguantan la transcripción de una región de texto, *legibility y leyendo orden |

Un documento más viejo mantiene la versión  estuvo escrito con, así que sus bytes y su *hash nunca movimiento y
*`verify` pases quietos. Versión 3 cambios ningún byte de existir: un *polyline con la visibilidad desconocida
**omite** el tono más que escribir *`null`, así que él *serializes exactamente como él  debajo versión 2.
Qué el golpe anuncia es que una versión-3 documento *puede* llevar el tono.

**El número está comprobado contra la complexión y contra el contenido.** Una complexión rechaza un
*`manifest_version` por encima de su propio, y un tono no sabe, porque un manifestar está leído con
los tonos desconocidos prohibidos - medios-comprensivos *hash-la evidencia clavada es peor que rechazándolo (ve
abajo). Complexiones antes de que #1315 no comparó la versión, sólo los tonos. El número es también comprobado
contra el manifestar es contenido propio: un
documento abajo versión 4 aquello lleva una calibración, o abajo versión 5 aquello aguanta un punto-ventaja
de nube, está rechazado, porque su versión alega una forma que no puede expresar qué  aguanta. Así que una
versión-2 complexión rechaza una versión-3 manifiesta sólo cuándo aquello manifiesta lleva un *`visibility`; uno
sin visibilidad grabó *anywhere las cargas allí sin cambios.

Versión 4 cambios ningún byte de existir tampoco. Una ventaja  *`calibration` es *embedded sólo cuándo la
ventaja lleva una 3D #sello, y **omitido** *otherwise - incluso cuándo su fuente está calibrada - y una
emisión sin 3D #sello es todavía escrito tan versión 3. Así que una 2D emisión publicó ahora *hashes
exactamente como él  antes 3#D #sello existieron, y sólo un holding de emisión uno está rechazado por una
versión-3 complexión. Un manifestar aquello lleva una calibración bajo una versión abajo 4, o una 3D #sello en
una ventaja sin calibración junto a él, no carga.

Versión 5 cambios ningún byte de existir tampoco. *`modality` Está **omitido** cuándo  es *`image`, así que una
emisión de imágenes es todavía escrito tan versión 3 o 4 con el *hash lo siempre tuvo. Un punto-ventaja
de nube lleva *`"modality": "point_cloud"`, su *`point_cloud` *metadata (formato, cuenta de punto,
*bounds, campos) y el *`frame` su fuente declara, y nunca un *`calibration` o una medida de píxel; un
manifestar holding uno bajo una versión abajo 5 no carga, y tampoco hace un píxel-#sello espacial
(*`bbox`, *`polygon`, *`polyline`) en un escáner.

Versión 6 cambios ningún byte de existir tampoco. *`group_label` Está **omitido** cuándo una ventaja tiene ninguno,
así que una emisión de *unlabelled las ventajas mantiene la versión y el *hash lo tuvo. La #sello está copiada
cualquier cosa  la receta de ruptura de la emisión dice: el documento es una función  de contenido, y una receta no
es contentar. Un manifestar llevando una #sello de grupo bajo una versión abajo 6 no carga.

Versión 7 cambios ningún byte de existir tampoco. *`tracks` Está **omitido** cuándo ninguna pista observa una
anotación las copias de emisión, así que un *untracked la emisión mantiene la versión y el *hash lo tuvo. Una
pista está listada como su *`id`, *`source_id`, *`label_class` y *`external_id`, con único las
observaciones cuya ventaja **y** anotación los controles de emisión - un marco la emisión no contiene
 es sencillamente ausente, y una pista dejó con ninguno no es listado. Cada observación es la
ocurrencia   *`position` y *`timestamp`, su *`asset_id` y su *`annotation_id`. Clase de observaciones
por #puesto, nunca por cuándo  estuvieron grabados, y pistas por fuente, entonces la #puesto cada cual es
primero observado en, entonces *id, así que dos publica de un sin cambios *dataset todavía acordar byte para byte. Una
ventaja que ocurre en dos #puesto parece bajo ambos, una vez por anotación. Un manifestar llevando
pistas bajo una versión abajo 7, o una observación que nombra una anotación el documento no aguanta,
no carga. Una exportación entrega su formato las pistas cortadas a las anotaciones  lleva.

Versión 8 cambios ningún byte de existir tampoco.  Añade una geometría y no clave *anywhere más, así que una
emisión sin *rotated la caja mantiene la versión y el *hash lo tuvo; un manifestar aguantando un *`obb`
bajo una versión abajo 8 no carga. La caja está copiada en su ortografía canónica (ve
[*annotations](annotations.md#a-rotated-box-is-a-centre-a-size-and-an-angle)), así que dos publica de
un sin cambios *dataset todavía acordar byte para byte.

Versión 9 cambios ningún byte de existir tampoco. *`sources` Está **omitido** cuándo la emisión no aguanta ninguna
ventaja de un *`image_sequence` fuente, así que tal emisión mantiene la versión y el *hash lo tuvo. Una
fuente está listada como su *`source_id` con cada ocurrencia cuya ventaja los controles de emisión, observados
o no, cada cual como *`position`, *`timestamp` y *`asset_id`, en orden de #puesto; clase de fuentes por *id. Una
#puesto la emisión no aguanta ninguna ventaja para es ausente, así que un exportador escribe cada marco aguantado y
hojas sólo aquellos coloca tan vacíos. Una fuente de vídeo no es listada: sus marcos son su clip propio  es.
Un *`timestamp`, aquí o en una observación, es *`null` donde la fuente grabó no cronometrar, como *CVAT
tarea  - cuál no es el mismo documento como *`0`. Un manifestar llevando *`sources` o un *`null`
*timestamp bajo una versión abajo 9, una ocurrencia que nombra una ventaja no aguanta, o una
observación que discrepa con la ocurrencia sus listas de fuente en aquella #puesto, no carga.
Una exportación corta *`sources` a las ventajas  entrega su formato, como  corta pistas.

Versión 10 cambios ningún byte de existir tampoco.  Añade una geometría y no clave *anywhere más, así que una
emisión que aguanta ningún *`mask` mantiene la versión y el *hash lo tuvo; un manifestar aguantando un *`mask` bajo
una versión abajo 10 no carga, y una complexión que *predates la geometría rechaza una versión-10
manifiesta, desde entonces no sabe el *`mask` tipo. La máscara está copiada en su ortografía canónica (ve
[*annotations](annotations.md#a-mask-is-run-length-encoded-pixels-over-the-whole-asset)), así que dos
publica de un sin cambios *dataset todavía acordar byte para byte. Tres exportadores escriben una totalidad de máscara,
[*`coco`](#the-coco-format) como *RLE, [*`segmentation-png`](#the-segmentation-png-format) como
clase-índice *PNG y [*`coco-panoptic`](#the-coco-panoptic-format) como un segmento de un *RGB mapa
de segmento; cada otra exportación informa cada cual uno **cayó**, nunca degradó.

Versión 11 cambios ningún byte de existir tampoco. Una fuente en *`sources` beneficios un *`kind`, **omitidos** para una
secuencia de imagen, así que una emisión que aguanta ningún punto-secuencia de nube mantiene la versión y el *hash lo tuvo.
Un punto-secuencia de nube, como un importado *nuScenes escena, está listado como una secuencia de imagen con
*`kind` conjunto a *`point_cloud_sequence`, y sus pistas observan *`cuboid_3d` #sello en sus escáners. Un
manifestar listando un punto-secuencia de nube, o una pista que observa un escáner, bajo una versión abajo 11 no
carga, y tampoco hace una fuente que lista una ventaja de la otra modalidad. Los formatos que escribe
pistas, [*`mot`](#the-motchallenge-format) y [*`cvat-video`](#the-cvat-xml-formats), imágenes abiertas
sólo:  informan los escáners **cayeron** por modalidad y escribir nada para ellos.

Versión 12 cambios ningún byte de existir tampoco. Una emisión que aguanta ningún *`keypoints` #sello, y ninguno de
de quién clases lleva un *keypoint *spec, mantiene la versión, bytes y *hash lo tuvo; un manifestar utilizando
tampoco bajo una versión abajo 12 no carga, y una complexión que *predates les rechaza una versión-12
manifiesta. El *spec es parte de cada clase en el manifestar, omitido cuándo *unset, y la puerta de emisión
*re-controles cada *keypoints la cuenta de la #sello contra el activo *schema (ve
[*schemas](schemas.md#a-keypoints-class-may-name-its-points-and-join-them)). Dos exportadores escriben
*keypoints totalidad: [*`coco`](#the-coco-format) como *keypoint filas y [*`ultralytics`](#ultralytics) como
posar *dataset. Cada otra exportación informa cada cual tal clase **cayó**, nunca degradado, y necesita
consentimiento disipado para él.

Versión 13 cambios ningún byte de una emisión publicada sin una receta, el cual mantiene la versión y el
*hash lo tuvo: *`split` está **omitido** cuándo  hay ninguno. Una emisión publicada con uno está escrito tan
versión 13 y lleva la receta como  estuvo dado, así que el *hash alfileres los pliegues así como el contenido,
y una complexión que *predates  rechaza el manifestar. La fila mantiene su copia como *cache, y *`verify`
informes una fila cuya receta discrepa con el documento en *`cache_mismatches`. **El manifestar es la
potestad para los pliegues**: *`assignment`, *`split_report` y cada exportación cortada por el manifestar es receta,
así que una fila editada después de que la publicación no mueve ningún pliegue. Un manifestar más viejo que 13 puede no *vouch para la fila
cualquier manera, tan para aquella la fila está tomada en su palabra. Aquello incluye cada emisión publicada
**sin** una receta: su manifestar es abajo 13, así que una receta escrita a su fila después no es
detectada por *`verify`, y *`assignment` y las exportaciones lo utilizarían. La receta es *tamper-evidente sólo
para una emisión publicada con uno bajo esta complexión. *`ReleaseOut.split` Sirve la fila está grabada copia
de la receta, así que el *API y el *UI espectáculo que copia; *`verify` es el control que el manifestar acuerda.

Versión 14 cambios ningún byte de una emisión que necesitó ningún consentimiento: *`unreviewed_consent` está
**omitido** entonces, incluyendo cuándo *`allow_unreviewed` estuvo pasado y nada bloqueó. Un publicar de quién
consentimiento *lifted el [abierto-lote *guard](datasets.md#what-a-release-sees-of-the-trunk) está escrito tan
versión 14 con *`unreviewed_consent.asset_ids`, cada ventaja de miembro un lote abierto había obrado, ordenado
por *id y no *capped como la lista de la negativa es, y una complexión que *predates  rechaza el manifestar.
La fila *caches la cuenta como *`unreviewed_asset_count`, y *`verify` informes una fila que discrepa con
el documento en cualquier versión, desde un documento que puede no el consentimiento récord graba ninguno. Una emisión
más temprana, consentido o no, nunca es reescrito: uno publicado con consentir antes de que versión 14 graba
nada y su fila lee 0.

Contenido editorial que necesidades una versión más nueva que una complexión más vieja escribieron todavía produce un
diferente manifestar *hash, porque el número de versión es parte  del documento.

Un manifestar esta complexión no sabe cómo para leer - escrito por una complexión más nueva, así que  lleva un campo
o una versión esto una carencias - está rechazado como *`WorkspaceCorrupt` y nunca leído parcialmente, tan
*`manifest`, *`assignment`, *`split_report` y *`verify` falla encima él más que cortar pliegues de un
documento sólo a medias entienden.

### Una 3D #sello viajes con su calibración

Copias editoriales, junto a cada ventaja que lleva una 3D #sello, la calibración que aplicado a él
en aquel momento - la ventaja  propio *override, más su fuente es - así que la emisión puede ser leída
sin el *workspace. Una ventaja que lleva un sin la calibración rechaza el publicar con
*`CALIBRATION_MISSING` (409), y uno cuya calibración estuvo medida en otra medida que la
ventaja con *`CALIBRATION_RESOLUTION_MISMATCH` (422). Uno el formato instalado escribe una 3D geometría:
[*`kitti`](#the-kitti-format) escribe un *`cuboid_3d` en un escáner. Ningún formato escribe un *`polyline_3d`, y
ninguno escribe una 3D #sello en una imagen. Cada otro formato, y *`kitti` para un *`polyline_3d`, informa la
clase **cayó**, con su anotación y cuentas de ventaja, y necesita *`allow_lossy` como cualquier otra
pérdida. La gota pasa antes de *pre-procesando, con o sin un objetivo, así que un *resize o dedo en la receta de la
exportación nunca residuos sobre una 3D #sello el formato no escribiría en todo caso.

### Unos viajes de escáner con su marco

Un punto-ventaja de nube está leída en su fuente está declarada marco , no contra una calibración de cámara, copias
tan editoriales que marco junto a cada escáner, etiquetado o no. Un *`cuboid_3d` en un escáner tiene su
*yaw sobre aquel marco es arriba de axial. Ve [fuentes.*md](sources.md#point-cloud-directories-and-their-frame).

### Qué *schema versión unos alfileres de emisión

La** versión activa de **el proyecto - el más alto un - con sus clases. Cada cual la anotación copiada
todavía lleva la versión su lote propio clavó, y aquellos pueden diferir: dos lotes aprobaron
en contra dos versiones pueden ambos ser promovidos a un tronco. Editorial valida cada anotación
copiada contra el activo *schema antes de congelar el manifestar. Si cualesquiera no conforman,
 rechaza con las cuentas de clase afectadas; reconcilia que contenido antes de editorial.

Aquellas marcas de puerta de la publicación nuevamente creadas manifiesta internamente *schema-compatible. Los exportadores todavía
defienden contra *undeclared clases cuándo leyendo *archived o *externally suministrados *malformed manifiesta,
porque aquellos documentos no pueden haber venido a través de esta ruta de publicación.

## Verificación

```python
report = releases.verify(release.id)
report.ok  # everything present and unaltered
report.missing  # content hashes with no blob at all
report.corrupt  # blobs present whose bytes no longer hash to their own name
report.checked  # how many were actually read
```

*`verify` ***re-Lee y *re-*hashes**. *`BlobStore.exists` Respuestas si una ruta *nombrada por* un *hash
es allí, el cual prueba nada sobre qué es en él - un contenido-la tienda dirigida no se
verifica, y aquello es la razón entera  este método existe. *`exists` Está utilizado sólo para decir un desaparecido
*blob de un corrupto un.

Cada *blob el manifestar los nombres está andado: cada ventaja  propio, y el mapa de profundidad de cada ventaja que
lleva un (manifiesta versión 16 o 17), tan *`checked` cuentas *blobs más que ventajas.

El manifestar está resuelto primero. Si sus bytes propios ya no *hash a *`manifest_hash`, el informe
dice *`manifest_intact=False`, *`checked=0`, y las parones de paseo: un documento aquello ha sido alterado
no es un valor de inventario que confía en, e informando las ventajas que pierden en la fuerza de un *tampered
la lista sería peor que refrán nada.

La fila  *cached *`schema_version`, sus dos cuentas, su *`unreviewed_asset_count`, su
*`excluded_estimated_depth_count` y, para un manifestar de versión 13 o más tarde, su receta de ruptura está
comprobada contra el *parsed documento también.
Cualquier cosa en *`cache_mismatches` es un bug en la complexión que escribió la fila, no averiar al
*workspace - un *cache nadie comprueba es un hecho nadie puede confiar en.

## Calidad

*`QualityService.assess_release(release.id)` Lee una emisión sin cambiarlo: *`verify`  hallazgos,
los avisos del informe de ruptura, cobertura de clase y, dado un formato u objetivo, la pérdida de exportación
*`check_export` computa. Las negativas únicas en publicar los tiempos quedan el existiendo unos (una etiqueta ya tomada,
ningún *schema, un tronco vacío, etiqueta el *schema rehusa, *unreviewed obra, una 3D #sello sin una calibración
de emparejar); el informe añade ninguno. Cada asunto nombra el guardia
que lo aplica o dice  es informe -único. Ver el [calidad *report](quality.md).

## La receta de ruptura

Declarativo y almacenado, nunca materializado a la emisión:

```python
SplitRecipe(train=0.8, val=0.1, test=0.1, seed=42)
```

Las fracciones tienen que añadir hasta uno, comprobado con una tolerancia porque *`0.7 + 0.15 + 0.15` es
*`0.9999999999999999` en punto flotante binario. Un todo-receta de tren es legal. Una receta nula
no puede ser construida en absoluto - la negativa es *pydantic es, como cada otro por-regla de valor en el
ámbito.

*`releases.assignment(release_id)` Turnos él a pliegues, **del manifestar es conjunto de fondo bloqueado**.
Leyendo la afiliación viva allí dejaría un *curator cambio los pliegues de una emisión publicada por editar
el tronco después, el cual es precisamente lo que una emisión existe para hacer imposible.

La tarea es determinista sin un generador de número aleatorio. Cada ventaja es *keyed por
*`sha256(seed:content_hash)` y ordenado por aquel tono, así que el resultado depende en la semilla y en el
conjunto - nunca en las ventajas de orden están pasadas en, en cuántos  hay, o en la implementación
de Pitón.

**Los bytes idénticos son una unidad .** Dos ventajas que aguantan el mismo contenido es la contaminación de/prueba
de tren clásica , así que cada ventaja que comparte un contenido *hash las tierras en una pliegan, con o sin agrupar.
Un manifestar que *`publish` escribe nunca aguanta dos: un proyecto almacena una ventaja por contentar *hash
(*`uq_asset_project_content_hash`), y *ingesting los mismos bytes otra vez reutilizaciones que ventaja - ver
[*ingest.*md](ingest.md#identity-is-content-origin-is-provenance). Los guardias de regla un manifestar construido
cualquiera otra manera, a mano o por una herramienta que lee el formato, y la ruptura depende en el documento
sólo. Una unidad es *keyed como su primer miembro es, así que
un duplicado no añade ninguna unidad y mueve no otra ventaja - sin agrupar, o para una copia que lleva ninguna
#sello. Bajo *`group_by`, una copia que trae una #sello a un *unlabelled ventaja *re-tonos que unidad por el
grupo, y uno llevando una #sello de existir fusiona unidades, así que cualesquiera pueden mover otras ventajas de su unidad.
*Keying Encima contenido más que la ventaja *id también
significa un *re-*ingest a un proyecto fresco reproduce la ruptura, cada *id siendo nuevo.

**Las emisiones cortadas antes de este cambiados puede *re-cortado de manera diferente.** Hasta que #1315 un duplicado era sólo colocado
luego a su gemelo, así que una frontera de pliegue les podría separar. Una emisión publicó antes que, de quién
manifiesta es más viejo que versión 13, está cortado por la receta de su fila bajo las reglas actuales, así que un
manifestar aguantando los duplicados exactos pueden salir con otros pliegues que una exportación escrita atrás entonces.
Un publicado manifiesta aguanta ninguno, para la razón encima, así que esto logra sólo uno construyó otra manera.
Publicar una emisión nueva para clavar los pliegues; el viejo uno mantiene su manifestar y su *hash.

Las cuentas provienen más grandes-resto *apportionment sobre **unidades**, con el último pliegue que toma la cola
del ordenando francamente. Una ventaja bajo un *`0.8/0.1/0.1` la receta es una  entrenando ventaja, no un error
de redondear que lo pierde, y ninguna ventaja puede ir perder a una riña aproximadamente aritmética.

### Manteniendo un grupo en uno pliega

Los marcos vecinos no son bytes idénticos, tan *keying encima el contenido no les mantiene junto.
*nuScenes *keyframes Es a medias un segundo aparte y unos controles de escena aproximadamente cuarenta de ellos; partido por ventaja,
cada tierras de escena en todo tres pliegues y la validación aguanta cercanos-copias de entrenar marcos. En
*`v1.0-mini` bajo *`0.8/0.1/0.1` con semillas 0, todo diez escenas hacen.

Una receta por tanto puede pedir agrupando:

```python
SplitRecipe(train=0.8, val=0.1, test=0.1, seed=42, group_by="group_label")
```

*`group_label` Es un nombre escrito en una ventaja al principio llegada.  Proviene uno de dos sitios: un
directorio *ingest que [declara una captura *group](sources.md#declaring-a-capture-group) - un
*ingest la llamada es un grupo , así que *ingest cada clip, escena o sesión en su propios - o un *importer cuyo
formato nombra uno, como el [*nuScenes *import](import.md#formats) escribe el nombre de la escena. Nada
más lo escribe, y nada lo infiere.  Es *provenance, como una fuente:
nunca reescrito por un más tardío *ingest o importación, y un nombre más que un *id,
así que un *re-*ingest a un proyecto fresco bajo la misma #sello reproduce la ruptura. El manifestar
lo lleva, así que los pliegues están cortados del documento sólo. Con *`group_by`:

- Cada ventaja que comparte una #sello es una unidad sola , *keyed por *`sha256(seed:group:label)`. Una ventaja
  sin #sello es una unidad de su propio, *keyed exactamente tan encima. Un grupo nunca *straddles un pliegue.
- **Las unidades fusionan *transitively sobre bytes y #sello.** Una copia del marco de una escena archivado bajo
  la #sello de otra escena hace las dos escenas una unidad, *keyed por el más pequeño de sus #sello; un
  *unlabelled la copia de un marco etiquetado une que el grupo del marco y cambia no clave.
- **Las fracciones aplican a grupos, no ventajas.** Diez escenas bajo *`0.7/0.15/0.15` es siete, dos
  y una escenas, aun así muchos *keyframes cada controles, así que **medidas de pliegue en ventajas son aproximadas** -
  tan cercanos a las fracciones como los grupos son iguales. Una totalidad de tierras de grupo sola en el pliegue con
  la fracción más grande, y un pliegue puede ser vacío.
- Todo más aguanta sin cambios: ninguna ventaja va perder, pausa de lazos en la #sello y entonces la
  ventaja *id, y el resultado depende sólo en la semilla y el conjunto. Sobre ventajas que lleva ninguna #sello,
  unos cortes de receta agrupados exactamente los pliegues un *ungrouped uno , así que no es rechazado allí.

```mermaid
flowchart LR
    M["frozen manifest<br/>content hash + group_label per asset"] --> U["union-find over<br/>bytes and labels"]
    U --> K["units keyed by<br/>sha256(seed:key)"]
    K --> A["largest-remainder<br/>apportion to folds"]
    A --> F["train / val / test<br/>no unit spans folds"]
    U --> R["split_report<br/>same units, warnings"]
```

El corte lee sólo el congelado manifiesta, así que  es reproducible del documento sólo: el
*snapshot  identidad (*`manifest_hash`, el cual cubre ventaja *ids) y la reproducibilidad de la ruptura
(por contentar *hash y #sello, los cuales sobreviven un frescos *workspace) es hechos separados. Un *re-*ingest a
un fresco *workspace nombres un diferentes *snapshot y corta los mismos pliegues por contenido.

**La agrupación es optar-en.** *`group_by` *defaults A ninguno y está **omitido** de una receta almacenada que
no agrupa, así que cada receta almacenada antes de que  existió - y cada partido  corta - es los mismos
bytes y los mismos pliegues siempre era.

**Los marcos cortados de un clip de vídeo está agrupado sólo cuándo la importación declara una #sello.** Un clip
*`source_id` es un por-proyectar *id, así que un *re-la importación no reproduciría una ruptura *keyed encima lo, y los bytes propios del
clip nunca son visto por el servidor. El tono estable es por tanto uno los nombres de visita:
una importación de clip empezada con *`group_label` lo escribe encima cada marco  crea, exactamente como
directorio *ingest , y la #sello es un nombre  que sobrevive un fresco *workspace. Una importación de clip
empezada sin uno deja sus marcos *unlabelled, así que una receta agrupada les corta uno por uno y
*`partial_group_labels` les cuenta. La pantalla de clip del navegador ofrece ningún campo para la #sello todavía, tan
hoy  está logrado a través del *SDK o *`POST /projects/{project_id}/video-imports`, o por marcos
exportadores a un directorio y *ingesting les debajo uno. Un marco cuyos bytes el proyecto ya aguantado
mantiene la #sello  llegó con.

### Manteniendo los vecinos de una secuencia aparte

Una #sello de grupo mantiene un clip entero en uno pliega, el cual es el corte derecho  para muchos clips y ningún corte en absoluto
 para uno: un clip solo debajo uno etiqueta totalidad de tierras en tren. Los marcos de un clip son también no
bytes idénticos, así que un por-ruptura de ventaja esparci vecinos - cercanos-copias - a través de todo tres pliegues.
En un clipde95 marcos bajo *`0.7/0.15/0.15`, un por-docenas de hojas de ruptura de ventaja de pares vecinos en
dos pliegues.

Una receta puede por tanto cortada cada secuencia a bloques contiguos:

```python
SplitRecipe(train=0.7, val=0.15, test=0.15, seed=0, group_by="sequence", block_size=10)
```

```bash
visionset release publish -p P --tag v1 --split 0.7,0.15,0.15 --group-by sequence --block-size 10
```

Una **secuencia** es una fuente ordenada : un clip importado en el navegador o *ingested por el servidor, cuyos marcos llevan su
#puesto de verja (ve [*ingest.*md](ingest.md)), o una imagen importada o secuencia de escáner, cuyas
ocurrencias el manifestar listas en *`sources`. Con *`group_by: "sequence"`:

- Colocar *`p` de unas caídas de fuente en bloquear *`p // block_size` de aquella fuente. Cada ventaja dibujada en
  uno bloquea es una unidad, *keyed por *`sha256(seed:block:source:index)`, y las unidades están ordenadas y
  *apportioned exactamente tan los grupos son. **Un bloque nunca *straddles un pliegue**, así que dos marcos
  vecinos sientan en dos pliegues sólo dónde uno bloquea fines y el próximos empieza.
- **Los bloques sientan en la verja propia de la fuente**, no en las #puesto la emisión pasa para aguantar, así que
  cayendo o añadiendo un marco nunca mueve la frontera de otro bloque. Las #puesto son extracción -ordinales
  de verja: en 2 *fps, *`block_size=10` es cinco segundos de imágenes. En una fuentedecuenta exacta una
  #puesto es una muestra  en su gama  propio espaciando, con los vacíos entre gamas dejaron *unused, tan
  *`block_size` cuentas aquellas muestras más que segundos.
- Los bytes idénticos unen los bloques  aparecen en, como  unen grupos - un tiro estático puede poner dos
  bloques de un clip en uno pliega. Una ventaja en ninguna secuencia está cortada en su propio.
- *`block_size` Está requerido con *`group_by: "sequence"` y rechazado sin él.  Tiene no *default,
  porque el bloque que mantiene los vecinos aparte depende en la tasa de extracción y encima qué rápidamente los
  cambios de escena. Los bloques más grandes dejan menos fronteras y fracciones más toscas.
- Determinista: el resultado depende sólo en la semilla, la medida de bloque y el conjunto. La fuente de un clip
  es un por-proyectar *id, así que un *re-importación a un fresco *workspace es una secuencia diferente y puede cortar
  de manera diferente; alfiler los pliegues por editoriales una vez.

Dos cortes están **rechazados** con *`409 SEQUENCE_SPLIT_REFUSED` antes de que cualquier cosa está escrita, más que
publicado con un aviso: un dónde ninguna ventaja sienta en una secuencia, el cual cortaría marco por marco,
y un dónde los bloques dejan un pliegue con una fracción positiva vacía - una secuencia demasiado corto para sus
bloques no pueden ser partidos honestamente. El mensaje cuenta las secuencias, bloques y unidades, y nombra los
pliegues vacíos; *`detail` lleva el mismo tan *`reason` (*`no_sequence` o *`empty_folds`), *`empty_folds`,
*`block_size`, *`sequences`, *`blocks`, *`joined_blocks` y *`units`. Más bajo *`block_size`, añadir marcos, o puestos que la fracción del pliegue a *`0`.

El manifestar listas cada marco de vídeo  *`clip_frames` (fuente, #puesto y *timestamp) bajo esta
receta sólo, y está escrito tan versión 15; una emisión bajo cualquier otra receta mantiene los bytes
 tuvo. *`split_report` Bloques de cuentas en *`groups`, ventajas en ninguna secuencia en *`unlabelled_assets`, y
los bloques unieron por bytes idénticos en *`bridged_labels`.

**La ruta soportada para un vídeo.** *Ingest El clip en el navegador, o en cualquier superficie con un
instalado *FFmpeg ([servidor-vídeo de lado *ingest](ingest.md#server-side-video-ingest)); cualquiera mantiene la #puesto de cada marco. Entonces
publicar con *`--group-by sequence --block-size N`, o en el navegador tan abajo.

**En el navegador**, el Publicar las ofertas de ruptura del diálogo *Mantienen juntas*: *Nada*, *Secuencia* con los
marcos por bloque, o *#sello de Grupo*.  Advierte, sin aguantar el publicar atrás, cuándo *Nada* está
escogido y el *dataset marcos de controles de una secuencia, o cuándo *#sello de Grupo* está escogida para tal *dataset
y ningún miembro tiene una #sello. Ambos leído el *dataset  *stats: *`sequenced_asset_count`, los miembros que comparten
una secuencia con otro miembro, y *`group_labelled_asset_count`.

**Qué estas hojas.** Los pares en fronteras de bloque son vecinos quietos en dos pliegues;
*`sequence_boundaries` les cuenta. Los bloques no eliminan *temporal escape, y densamente *sampled
vecinos de marca de cuentas exactos más cercanos. Los marcos extrajeron de un clip fuera de *VisionSet y *ingested como
*stills llevar ninguna #puesto, así que no son una secuencia: *ingest cada tramo del clip bajo su propio
[captura *group](sources.md#declaring-a-capture-group) (*`visionset ingest DIR --group-label
stretch-1`, una llamada por tramo) y partido con *`--group-by group_label` en cambio. La regla y qué  gobierna fuera consta en
[Una ruptura de secuencia corta contigua *blocks](architecture/decisions/a-sequence-split-cuts-contiguous-blocks.md).

### Qué el corte vino a

```python
report = releases.split_report(release.id)
report.train.assets, report.train.units  # assets in the fold, and the units they were cut as
report.train.groups  # distinct group labels in the fold; 0 for a recipe that does not group
report.train.annotations  # {"car": 41, "sign": 17}, every class of the release, zeros included
report.train.requested, report.train.actual  # the recipe's fraction, and the share of assets got
report.warnings  # [SplitWarning(code="empty_fold", message=...), ...]
```

El informe está computado de las mismas unidades como *`assignment`, sobre el congelados manifiesta, así que los dos
no pueden discrepar. No lista ninguna ventaja *id. Cuentas de clase son anotaciones  en el manifestar, por nombre
de clase. **Unidades de cuenta de medidas de pliegue, tan las proporciones en ventajas son aproximadas**: una escena de cien
marcos junto a nueve de uno es una unidad sola , y *`actual` espectáculos qué lejos las ventajas fueron a la deriva de
*`requested`. Los avisos nunca rechazan un publicar y nunca cambiar un pliegue. Cada cual es un estable *`code` con un
mensaje, un vocabulario abierto un cliente tiene que tolerar:

| El código | Criado cuando |
| --- | --- |
| *`too_few_units` | El corte tiene menos unidades que pliegues con una fracción positiva, así que un pliegue se queda vacío cualquier cosa la semilla o las fracciones. Criado una vez, antes del *`empty_fold`s  causa. |
| *`empty_fold` | Un pliegue con una fracción positiva recibió ninguna ventaja. El mensaje da la causa: menos unidades que pliegues (junto a *`too_few_units`), o una fracción demasiado pequeño a ronda a una unidad, el cual una fracción más grande fija. |
| *`no_group_labels` | Los grupos de receta y ninguna ventaja lleva una #sello, así que  cortó por ventaja. |
| *`partial_group_labels` | Los grupos de receta, algunas ventajas llevan una #sello, y algunos *unlabelled unos no comparten ningún byte con una ventaja etiquetada; el mensaje cuenta ambos. Aquellos estuvieron cortados uno por uno, tan los marcos correlativos con ellos pueden aterrizar en otros pliegues. |
| *`labels_bridged` | Bytes idénticos #sello de grupo unido a una unidad, así que aquellos grupos comparten un pliegue. |
| *`duplicates_merged` | Los bytes idénticos sacaron unidades del corte, así que las fracciones cuentan menos unidades que ventajas o declaró grupos. |
| *`no_sequences` | Las secuencias de cortes de la receta y ninguna ventaja sienta en uno. Un publicar rechaza esto; el código logra sólo un informe sobre un manifestar construido otra manera. |
| *`unsequenced_assets` | Las secuencias de cortes de la receta y algunas ventajas sientan en ninguno y compartir ningún byte con uno aquello hace; aquellos estuvieron cortados uno por uno. |
| *`blocks_bridged` | Bytes idénticos bloques de secuencia unida a una unidad, así que aquellos bloques comparten un pliegue. |
| *`sequence_boundaries` | Las secuencias de cortes de la receta y algunos pares de vecinos aguantó las #puesto de una fuente sientan en dos pliegues; el mensaje les cuenta. Cada tal par es en una frontera de bloque. |
| *`class_missing_from_fold` | Una clase etiquetada en más unidades que  hay pliegues con una fracción positiva es ausente de un no-vacío uno de ellos; el mensaje nombra los pliegues  es ausente de y los que loaguantan. Una clase en pocas bastantes unidades que ningún corte podría lograr cada pliegue no es informado. |

*`too_few_units` Y *`empty_fold` describe una situación de dos lados, así que ambos están criados: el
primero dice ninguna semilla o la fracción pueden llenar cada pliegue y el remedio es más dato o grupos más finos, y
cada *`empty_fold` nombres un pliegue, el cual es la evidencia  el [calidad *report](quality.md) listas. Un
*`empty_fold` sin *`too_few_units` junto a  es una fracción  demasiado pequeño para el número de unidades.
*`fold.groups` Cuentas las #sello unos controles de pliegue, así que un pliegue de validación de una escena lee *`groups == 1`
aun así muchos enmarca que la escena tiene.

**Qué esto no garantiza.** Duplicados exactos únicos y declaró los grupos están mantenidos juntos.
Cercano-duplicados (un *re-codificados o *resized copia, una explosión de marcos similares) tiene bytes diferentes y
no es detectado, y ventajas correlativas nadie dio una #sello de grupo está cortada aparte. Los marcos de una fuente
de vídeo están mantenidos aparte sólo bajo un [secuencia *split](#keeping-a-sequences-neighbours-apart) o una
#sello de grupo declarada. Un informe limpio significa no duplicado exacto *straddles un pliegue, no que ningún escape existe.
El [ruptura-escape *report](quality.md#split-leakage) listas los pares a través de pliegues que una
secuencia, una #sello de grupo o vectores de imagen almacenada ligan juntos, para una persona para revisar.

Qué manteniendo dato correlativo necesidades juntas del usuario, hoy:

- **Una #sello de grupo en cada ventaja correlativa.** Declara un cuándo *ingesting cada clip, escena o
  sesión ([fuentes.*md](sources.md#declaring-a-capture-group)); El
  [*nuScenes *import](import.md#formats) escribe uno, otro *importers  no. Una #sello es sólo escrita
  en la primera llegada de una ventaja y no puede ser editado después, tan para datos ya en un proyecto
  sin uno, *ingest él a un proyecto fresco con la #sello. *`partial_group_labels` Dice cuántas
  ventajas estuvieron cortadas sólo.
- **Una #sello para todo aquello comparte una escena.** Dos clips de uno colocan es uno agrupa sólo cuándo
   llevan uno etiqueta; debajo dos #sello  son dos grupos  a no ser que puente de bytes idénticos les.
- **Bastantes grupos para los pliegues.** Las fracciones aplican a grupos, así que tres pliegues necesitan al menos
  tres, y *`too_few_units` dice cuándo  hay menos. Una clase aguantada por menos grupos que los pliegues sólo
  pueden lograr algunos de ellos, y no es informado como desaparecido.

Una exportación escribe estos pliegues y ningún otros. La tarea está cortada una vez, sobre el entero congelado
manifiesta, y entregado al formato *plugin tan *`assignment=` junto al manifestar; el *plugin
sitios cada ventaja por él y nunca corta su propio. Aquellos asuntos cuándo unas imágenes de controles de la emisión y
escáners: un formato de imagen está entregado sólo las imágenes, y un corte por contar encima menos ventajas dibujarían
otras fronteras, así que sus pliegues  pararían emparejar *`assignment` y una variante aumentada, generado
para una ventaja de tren, podría aterrizar en *`val`. Un *plugin cuyo *`export` no toma la palabra clave se apellida
 sin él, tan antes.

Los bytes idénticos también atan bloques. Un marco que dos fuentes de secuencia tanto el control es una ventaja, y un
pliegue no puede contener medio de las unidades de una ventaja, tan los bloques unieron por forma de contenido compartido una unidad y
la tierra en una pliega. *Re-*ingesting Un clip en una segunda tasa es la causa habitual, y los pliegues entonces salen
 fuera del pidió fracciones; los avisos nombran cuántos bloques eran *bridged y cuántas
unidades fusionaron. La agrupación es la protección de escape  y estancias encima. *Ingest Te dices cuándo unos marcos
de acciones del clip con una fuente más temprana ([Compartido enmarca con más temprano
*sources](ingest.md#shared-frames-with-earlier-sources)), y las fracciones exactas no son prometidas
cuándo el compartiendo les hace *unreachable.

### *Previewing Una ruptura

Una ruptura es más fácil de juzgar por mirar en él, y una emisión es la cosa incorrecta para mirar  con:  es
inmutable y tiene ningún eliminar, así que cada candidato publicó para ver qué  cortó estancias en el proyecto
bajo su etiqueta. *`preview_split` Complexiones el *snapshot un publica congelaría ahora, a través de los mismos
controles, y regresa el informe *`split_report` daría para una emisión publicada con aquella receta.
No almacena ninguna emisión, *blob, trabajo, caso o cambio-entrada de registro. Del CLI, *`visionset release
split-preview` espectáculos la cobertura de pliegue después de fuentes que marcos de acción han sido *ingested, antes de cualquier
emisión existe.

```python
preview = releases.preview_split(dataset.id, SplitRecipe(train=0.6, val=0.2, test=0.2, seed=3))
preview.asset_count, preview.annotation_count, preview.schema_version
preview.unreviewed_asset_count  # non-zero only with allow_unreviewed=True
preview.report  # the SplitReport, warnings included
```

El preestreno es **provisional**. Promoviendo un lote, editando una #sello o publicando un *schema versión
antes del real publica lo puede cambiar, así que publica pronto después de escoger.  Está rechazado para cualquier
un publica rechazaría sobre el *dataset, con el mismo código: un vacío *dataset, eliminó #sello,
*unreviewed obra a no ser que *`allow_unreviewed=True`, un *schema bloqueador, una receta de secuencia sobre datos
sin secuencias. No comprueba que una etiqueta es gratis, porque  toma ninguno. La receta está
validada como  es para un publicar, y los avisos nunca rechazan cualquier cosa.

En una terminal, probar candidatos, leídos cada informe, entonces publicar el  escogiste:

```bash
visionset release split-preview --project road-signs --split 0.6,0.2,0.2 --seed 1
visionset release split-preview --project road-signs --split 0.6,0.2,0.2 --seed 4
visionset release split-preview --project road-signs --split 0.6,0.2,0.2 --seed 3
```

El primer dos cortado este 20-imagen *dataset con un *`class_missing_from_fold` aviso. Semilla 1 hojas *`car`
fuera de *`val` y *`test`:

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

Semilla 4 hojas él fuera de *`val`. Semilla 3 logra cada pliegue con cada clase y ningún aviso:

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

*`release list` Es todavía vacío después de todo tres. Publica exactamente uno libera con las opciones
 escogiste, y confirmar el corte almacenado es el   leíste:

```bash
visionset release publish --tag v1.0 --project road-signs --split 0.6,0.2,0.2 --seed 3
visionset release split-report v1.0 --project road-signs
```

*`split-report` Huellas los mismos pliegues y cuentas de clase como la semilla 3 preestreno, mientras el *dataset
no cambió en entre. *`--json` Huellas el *`SplitPreview` documento, el informe bajo *`report`.
*MCP Lo ofrece tan *`preview_split`; RESTO y el navegador  no, ve
[superficies.*md](surfaces.md#intended-limits).

## Coste medido

En el [grabado *baseline](performance.md#the-recorded-baseline), publicando 5,000 ventajas con
15,000 #sello tomaron 2.7 *s, verificándoles (*re-*hashing 594 MB de *blobs) 0.6 *s, y computando la
ruptura pliega 0.1 *s. Una secuenciade3,000 marcos con 36,000 siguió las cajas publicaron en 9.5 *s en 272 *MiB
RSS de cumbre. Un *`ultralytics` la exportación de las 5,000 imágenes escribió en 1.7 *s, y la cremallera el trabajo
de fondo añade tomó otro 11 *s. Mientras ambos existen, unas necesidades de exportación aproximadamente dos veces su medida propia en disco
libre. Umbrales y *untested las medidas son en [actuación.*md](performance.md#thresholds).

## Qué es intencionadamente no aquí

- **No *`delete`.** Una emisión es el artefacto inmutable . La cosa única que saca uno está
  eliminando su proyecto, cuyo *cascade toma él - e incluso entonces el manifestar *blob sobrevive, porque
  [*blobs nunca es *deleted](projects.md).
- **No *`confirm=`.** Aquel guardia es para destruir dato, y publicando destruye nada. Esto no
  es una tercera exención de *`ConfirmationRequired`.
- **Ningún cambio-entrada de registro.** El [*dataset *log](datasets.md) mutaciones de récords del tronco, y
  publicando muta nada en él. "Una emisión pasó" es un [ámbito *event](events.md) -
  *`ReleasePublished`, llevando el manifestar *hash - no un *curation entrada.
- **Ninguna mutación en absoluto.** *`Release` Es un modelo congelado, así que la negativa pertenece al tipo más que
   a un método de servicio que podría ser olvidado.

## Exportador

*`Exporter.export(release, manifest, dest)` Toma el manifestar junto a la emisión más que fuera
lo: un *`Release` nombres *únicos* su documento, así que un exportador dado la emisión sólo aguantaría un
*hash y ninguna manera de resolverlo. *`ReleaseService.manifest` Es lo que una visita resuelve él con.
Normalización de coordenada un formato requiere pasa en el exportador, nunca en el ámbito.

### El *kernel toma un *plugin; no encuentra uno

*`ReleaseService.export(release_id, exporter, dest, *, allow_lossy=False, allow_non_empty=False)` Toma un ***`Exporter`
caso**, nunca un nombre de formato, y aquello es estructural más que estilístico: importación-*linter
prohíbe *`visionset.kernel` de importador *`visionset.formats` en absoluto. Resolviendo un nombre a una
implementación por tanto pertenece a quienquiera compuso la llamada.

*`visionset.formats.registry` Es donde aquello pasa - *`exporters()` escáners el
*`visionset.formats` entrada-grupo de punto y *`pick(installed, name)` residuos un desconocidos uno con
*`ExportFormatNotFound`. El descubrimiento es *`importlib.metadata`, nunca un *hardcoded mapa y nunca un
*`if fmt == "coco"` cadena, porque aquello es el entero *plugin promesa: un tercer-registros de
distribución de la fiesta al mismo grupo y es *indistinguishable de un construido-en. El grupo lleva
*importers también, así que qué vuelve está filtrado por *`isinstance(plugin, Exporter)` más que por una
convención de nombrar.

### *`lossy` Está declarado por el formato, una vez

*`Exporter.lossy` Dice la información de gotas del formato el *kernel puede representar - una variante
de geometría, una clase de atributo, por-anotación *provenance.  Es una hacienda  del **formato** y
no de una emisión particular: un *bbox-el formato único pierde un polígono si o no hoy  *dataset
pasa para aguantar uno, y pidiendo por la emisión significaría *re-contestando en cada exportación y cogiendo
una respuesta diferente como el dato fue a la deriva.

Una exportación que perdería algo cria *`LossyExportNotConsented` a no ser que la visita pasa
*`allow_lossy=True`. Aquello es una tercera palabra  junto a *`confirm=` y *`allow_destructive=`, y los
tres nunca son uno *`except`: *`confirm=` los guardias que destruyen dato, *`allow_destructive=` los guardias
que angostan un contrato, y estos guardias *emitting una copia *incompleta* de algo aquello se queda
exactamente como  era. La negativa pasa antes de que cualquier cosa está creada, así que una exportación rechazada deja no
media-directorio escrito detrás.

### Qué un formato puede llevar, y lo que esta emisión de hecho controles

*`lossy` Es una manta alega nadie puede comprobar. *`Exporter.supported_geometries` Es el *checkable
mitad de él: el conjunto de *`GeometryType` miembros el formato puede escribir. *`supported_modalities` Sienta
junto a él: las modalidades de ventaja el formato puede escribir, juzgó abajo.

*`ReleaseService.check_export(release_id, exporter)` Jueces una emisión está **congelada manifiesta**
en contra un formato  *declaration y regresa un *`ExportCompatibility`:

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

**Uno rema por *`(label_class, geometry)`, no por clase.** Una clase acepta un *conjunto* de
geometrías ([*schemas.*md](schemas.md)), y la respuesta de un formato puede diferir a través de él: una clase
etiquetó ambos como cajas y tan los esbozos es, a *YOLO, uno a medias escrito entero y uno a medias
escrito redujo.  Contribuye dos filas. Una fila sola podría llevar sólo uno de aquellos veredictos
y describiría a medias su salida propia erróneamente *whichever lo elegido - el mismo defecto
*`compatible: bool` hubo antes tres estados lo reemplazaron, uno nivela abajo.

El la excepción es una receta  cuyo *resize cosechas (*`fill` o *`center_crop`): las #sello  corta
fuera o los cortes abajo mueven a *`dropped` y *`degraded` filas de su propios con *`cropped_by` nombrando
la estrategia, así que una clase puede tener hasta tres filas para una geometría y la cuenta de cada fila es
las #sello que cumple su estado. *`cropped_by` Es *null en cada otra fila. Ve
[*preprocessing.*md](preprocessing.md#cropping-what-survives-the-cut).

Una clase el *schema declara y nadie utilizó todavía coge una fila por geometría, en cero. El cero
excluye nada, así que nunca hace un informe incompatible aun así *unsupported su forma es.

### Caído no es degradado, y una palabra para ambos era una mentira

*`status` Tiene tres valores, y la razón es #158. Hasta entonces una clase era *`supported: true` o
*`supported: false`, y que la palabra sola estuvo leída con dos diferente *intents por dos partes del
sistema que era cada cual internamente compatible:

- *`_compatibility` Lee "no en *`supported_geometries`" como **no será en la salida**, y
  contó él en *`excluded_annotations`.
- El *YOLO y *VOC los exportadores leídos el mismo *declaration como **lo convierte a algo  puedo
  escribir**, y *emitted el polígono como su axial-alineado *bounding caja - cuál es una capacidad real
  #62 y #414 intencionadamente incluido, documentado en ambos módulo *docstrings.

Así que un usuario que exporta una emisión de 3 cajas, 2 polígonos y 1 etiqueta estuvo dicho tres anotaciones serían
 perdidas, consentidos, y recibió **cuatro filas de #sello donde el *API aguantó dos *exportable cajas**. El
extra dos llevó el nombre de clase propia del polígono y era bien-formado en cada manera un *validator puede
comprobar: cada índice real, cada coordenada en gama. Nada era corrupto; sencillamente no fue qué
el informe prometió.

El fijar es vocabulario más que capacidad. *`Exporter` Declara dos conjuntos de geometría:

- ***`supported_geometries`** - Escrito como  están.
- ***`degraded_geometries`** - Escrito, habiendo perdido algo el *kernel podría representar. *`{obb,
  polygon}` Para *`yolov5-yaml`, *`darknet` y *`voc`, cada escrito como su axial-alineado *bounding caja;
  *`{polygon}` para *`segmentation-png` y *`coco-panoptic`, el cual *rasterize un polígono a sus mapas
  de píxel; y vacío
  para *`coco`, el cual escribe una caja, un polígono, una máscara (como *RLE) y *keypoints como ellos y cae un *rotated caja, un *polyline, una etiqueta de clasificación y las 3#D geometrías,
  para *`yolo-obb` y *`dota`, los cuales escriben un *rotated caja como él y caer todo más, para
  *`labelme`, el cual escribe cajas y polígonos como ellos y cae todo más, para
  *`createml`, *`open-images` y *`tfrecord`, los cuales escriben cajas como ellos y caer todo más, y para
  *`cvat-images` y *`cvat-video`, los cuales escriben un *rotated caja como *CVAT caja y su *`rotation`. Los dos conjuntos son disjuntos, y *`supported` gana si un *plugin
  dice ambos, porque resolviendo una contradicción hacia la reclamación más débil informaría una pérdida que
  no pasa.

Una geometría en tampoco puesto está **caído**. *`excluded_annotations` Las cuentas cayeron sólo -
el número que desaparece es el valor de número habiendo bajo aquel nombre - y *`degraded_annotations`
sienta junto a él. *`compatible` Es falso para cualquier, así que **el *`allow_lossy` la puerta no movió**: un
polígono *flattened a una caja ha perdido su forma, y el consentimiento él siempre requerido es todavía
requirió. Sólo la contabilidad acaecía cierta.

El guardia que viene con  es el valor de parte  manteniendo: *`tests/formats/test_report_agreement.py`
exportaciones la misma emisión a través de **cada formato instalado** y cuenta las anotaciones en las
limas de #sello escritas, #XML documentos y COCO *JSON.  Afirma *`excluded_annotations` *equals lo que
los artefactos de hecho están perdiendo, más que reafirmar un número esperado. Un cuarto exportador
tampoco aterriza un contador allí o está declarado queescribeno, y la prueba falla hasta que alguien
escoge - cuál es cómo un formato que convierte silenciosamente para ser posible.

Tres más las haciendas valen declarar, porque cada cual es una decisión  más que un detalle.

**Una clase con cero anotaciones excluye nada**, cualquier cosa su estado. Un *schema aquello declara
*`mask` y aguanta ninguna máscara está llevada totalidad  por un formato que no puede escribir uno. La fila es todavía
publicada, con sus ceros, porque "este formato no puede escribir las máscaras y tú tienen ninguno" es una
respuesta  alguien está buscando.

**Las cuentas son por clase y  hay dos de ellos.** *`annotations` Es qué sería perdido y
*`assets` es qué ancho la pérdida es - mil #sello encima mil imágenes y el mismo millar
encima diez es el mismo total y un muy diferente *dataset, el cual es la riña  *`DatasetStats`
ya marcas.

** Está computado del manifestar, nunca de afiliación viva.** Una exportación describe una emisión,
y una emisión es un *snapshot: comisariando una ventaja fuera del tronco después no mueve la
respuesta. Aquello es qué deja uno documenta ser asomado en un diálogo de consentimiento, adosado a una negativa y
escrito a la salida sin tres #casualidad para discrepar.

**La modalidad está juzgada primero, del manifestar.** Una versión-5 *`ManifestAsset` récords su modalidad,
y una ventaja cuya modalidad el formato no lista en *`supported_modalities` es ausente de la
totalidad de salida.  Coge uno  rema por modalidad en *`dropped_modalities` - *`modality`, *`assets`,
*`annotations` y un *`reason` - está contado en *`excluded_assets` y *`excluded_annotations`, y
hace el informe incompatible, así que la exportación necesita *`allow_lossy`. Sus #sello parecen en ninguna fila de
*`classes`, los cuales juzgan sólo qué logra el formato, y la exportación nunca entrega tal una ventaja al
 *plugin, ni es su *blob leído: una exportación de imagen no rechaza porque un escáner  *blob falta
. Un *plugin aquello declara no *`supported_modalities`, como cada uno hizo antes de los escáners existieron,
escribe imágenes: es todavía descubierto, y los escáners de una emisión son informó caído para él más que
 romper la exportación. *`kitti` Es el formato instalado que escribe una nube de punto, y
 escribe nada más, así que  informa las imágenes de una emisión la cuenta pasada por y cada otro formato
informa sus escáners cayeron.
Una emisión cuya cada #sello sienta en ventajas un formato no puede abrir está rechazado, tan abajo; uno aguantando
ninguna #sello en absoluto exportaciones quietas, y entregó ninguna ventaja el *`ultralytics`, *`yolo-obb`, *`yolov5-yaml` y
*`darknet` los dialectos no escriben ningún descriptor, porque ningún pliegue existe para su *`train` tono para nombrar.

**Un seguido-el formato único cae lo que ninguna pista observa.** Un formato puede declarar *`tracked_only`, como
[*`mot`](#the-motchallenge-format) y [*`cvat-video`](#the-cvat-xml-formats) , porque un *MOT fila o un
*CVAT forma de pista es una observación  de uno sigue. Una #sello
que formato  *otherwise escribir y ninguna pista en la emisión observa deja su fila para un
*`dropped` fila de su propio, con sus cuentas propias y una razón diciendo que ninguna pista lo observa, así que un
*untracked la caja está contada en *`excluded_annotations` y pide consentimiento como cualquier otra pérdida.

**Un formatodeetiqueta sola mantiene una etiqueta por ventaja.** Un formato puede declarar *`single_tag`, como
[*`classification-dir`](#the-classification-dir-format) , porque un directorio de clase da un
cuadro una clase. De las etiquetas de una ventaja, el primer por nombre de clase cifradamente-orden de punto está mantenido; cada cual
otra etiqueta deja su fila para un *`dropped` fila de su propio, contado en *`excluded_annotations`. Una
ventaja sin etiqueta para mantener no es escrita en absoluto y está contado en *`untagged_assets`, a no ser que un
[clase *selection](#class-selection) tomó su cada etiqueta;  está contado en *`excluded_assets` demasiado sólo cuándo también lleva una #sello las gotas de formato. Un no-cero
*`untagged_assets` marcas el informe incompatible y está nombrado en la negativa, así que cualquier pérdida pide
 consentimiento.

### El consentimiento está requerido sólo para una pérdida esta emisión padecería

*`export` Residuos con *`LossyExportNotConsented` cuándo el informe dice que esta emisión perdería
algo: una #sello caída o reducido, una ventaja dejó fuera, o una faceta su escrito etiqueta control que
el formato  *`lossy` *declaration portadas. Un formato dice lo que aquel *declaration portadas en
*`loses`, un conjunto de *`ExportFacet`s - atributos, confianza, *provenance (cualquier cosa pero *`human`, o un
*`model_ref`), pistas, secuencias, grupos, calibración, *keypoint nombres, visibilidad de vértice (un *polyline aquello graba uno estatal por
punto) y *unjudged vértices (un *polyline registro *`unlabeled` para un punto) - y el informe lista los estos controles de emisión en *`uncarried`. *`ultralytics`,
*`yolo-obb`, *`coco-panoptic`, *`tusimple`, *`culane`, *`curvelanes` y *`bdd100k-lane` declarar todo
de ellos, así que un puros *rotated-emisión de cajas de #sello humanas exporta a *`yolo11-obb` sin pedir;
un formato que pierde totalidad de visibilidad del vértice lo informa sólo, no *unjudged vértices junto a él.
*`openlane-2d` Declara cada faceta pero la visibilidad de vértice, pistas y secuencias  escribe, y
añade pistas y secuencias para una emisión que aguanta una secuencia no puede poner fuera como segmento, así que
las facetas un formato pierde sólo para algunas emisiones están nombradas sólo para aquellos.
Un formato disipado que nombra nada  pierde pide cada vez, desde su pérdida no puede ser comprobada; un
formato que declara él *lossless todavía puede no silenciosamente caer una geometría él nunca alegado para escribir.

El mapa de profundidad de una imagen está informado cualquier cosa el formato  *`lossy` dice. Un holding de emisión un nombres
*`depth` en *`uncarried` para un formato que escribe ningún mapa de profundidad, *`coco` incluido, y para una exportación
a través de un *pre-procesando la receta que aguanta un paso cuya regla de profundidad es *`dropped`
([mapas de Profundidad a través de un *recipe](preprocessing.md#depth-maps-through-a-recipe));
 nombra *`depth_precision` para un formato que *quantises el mapa, tan *`kitti-depth` hace. Ambos piden
consentimiento. Una emisión que aguanta #ninguno informes de mapa de la profundidad, y exportaciones, exactamente como  hizo antes de que la profundidad
existió. Ve [la profundidad *formats](#the-depth-formats).

La transcripción de una región de texto está informada la misma manera. Una emisión de quién escrito etiqueta incluir uno
de una clase que designa el texto nombra *`transcription` en *`uncarried` para cada formato pero aquellos
declarando *`writes_text` o *`keeps_text_attributes`, y  pide consentimiento. *`coco` Y *`cvat-images`
escribir cada serie y totalidad de atributo booleano y leído lo atrás, así que la serie y su *legibility
sobrevivir y nada está pedido en su cuenta; un *`format_notes` la entrada dice el
señalamiento de texto de la clase no es escrito, así que una importación hace ninguna clase de texto. Ve [el *ICDAR 2015
*format](#the-icdar-2015-format).

El informe declara que regla como campo. *`consent_required` Es *`not compatible`, o *`uncarried`
no-vacío, o un formato disipado sin *`loses`, computó una vez dónde el informe está construido, y
*`export` puertas en el campo y encima nada más, tan *`check_export` y la negativa no puede
discrepar. *`compatible` Mantiene su significado, el veredicto en *esta emisión*: un formato disipado sobre una
emisión  lleva entero pero cuyos atributos de control de las #sello informa *`compatible: true,
consent_required: true` y nombra *`attributes` en *`uncarried`. Una visita que pide "
*`export_release` pasar por sin *`allow_lossy`?" Lee *`consent_required`, nunca *`compatible`.
*`tests/kernel/test_export_consent_parity.py` Controles el dos a una respuesta para cada formato
registrado. El campo es aditivo  en el cable, y una lima de informe escrita antes de que  existió lee con el campo
derivado por aquella regla misma; un cliente que lo ignora *behaves tan antes.

*`format_notes` Listas lo que cada exportación del formato escribe en sitio de algo #ninguno controles
de emisión, en las palabras propias del exportador; no pide ningún consentimiento. *`kitti` Nombres su *placeholder
calibración allí, tan *`export --check` y *`check_export` decirlo antes de que las limas están escritas.

La negativa lleva el informe, así que una visita puede decir qué  está consintiendo a sin pedir
dos veces: *`LossyExportNotConsented.compatibility` en Pitón, y *`detail.compatibility` en el *API
409, en el *MCP error *envelope y en el CLI  *`--json` negativa.

### Una exportación de ninguna #sello está rechazada cualquier cosa el consentimiento

El consentimiento acepta una pérdida. Una exportación que caería **cada** #sello los controles de emisión - cada fila
del informe *`dropped`, si por el formato, el objetivo, un seguido-único o regladeetiqueta sola o
modalidad - no es una copia disipada de la emisión pero un conjunto de cuadros que lee tan *negatives, tan
*`export` y *`require_export_consent` residuos él con *`409 EXPORT_SOURCE_UNREADABLE` antes de que cualquier cosa
está escrita, con o sin *`allow_lossy`, y antes de cualquier negativa de receta, y *`assess_recipe`
y *`check_export` respuesta con aquella negativa. Una receta los residuos de exportación está rechazado antes de que el consentimiento
está pedido también; *`check_export` lo cria, excepto un paso la tarea del objetivo no puede servir
(*`AUGMENTATION_INCOMPATIBLE`), el cual  contesta tan *`refusal` en el informe. El
mensaje cuenta las #sello y nombra las geometrías (o la modalidad) un objetivo o el formato tienen que llevar
en cambio, y la exportación-el objetivo cataloga lista cuál : *`yolo-obb`, *`dota` y el *`*-obb` objetivos
para *rotated cajas, *`segmentation-png` para máscaras. Dónde un seguido-#sello de gotas de formato únicas porque ninguna
pista les observa, el mensaje también cuenta aquellas #sello y dice para  observarles en pistas y
publicar otra vez ([de las cajas dibujadas sin un *track](#from-boxes-drawn-without-a-track)).
*`check_export` Respuestas quietas con el informe, cada fila
*`dropped`, su *`refusal` llevando la frase de la exportación y *`consent_required` falso, desde ningún consentimiento
lo resuelve. Un objetivo cae una forma no lleva incluso dónde su formato lo escribiría reducido -
*`yolov4` o el *`voc` objetivo sobre un polígono, el cual el *`darknet` o *`voc` el formato escribe como su caja -
porque el *plugin nunca es lo entregó. Una emisión sin etiquetar en absoluto, cada ventaja un revisado
negativo, no es rechazado, y una exportación que escribe cualquier #sello pide consentimiento para el resto exactamente
tan antes. La regla está aplicada en
el servicio de emisión, así que el *SDK, RESTO, el CLI y *MCP residuos igualmente.

### Cada exportación escribe su informe propio

Una exportación exitosa escribe ***`visionset-export-report.json`** en la raíz de *`dest`: el mismo
documento, tono para clave.  Es el *kernel  la lima más que el formato es, así que  está escrito *después de*
el *plugin carreras (un *plugin aquello aclara su subdirectorio propio  *otherwise toma él a lo largo de) y está
**excluido de *`ExportResult.file_count` en ambos lados** - no contados cuándo escritos, y *skipped
cuándo una carrera más temprana dejó uno detrás. Aquello es qué mantiene "un exportador que escribe nada informa
cero" cierto, y mantiene exportar dos veces a un directorio que está de acuerdo con él.

### Selección de clase

Una exportación puede escribir sólo algunos de las clases de una emisión. *`--include-class NAME` Mantiene las clases
nombradas y *`--exclude-class NAME` les saca; cada cual es *repeatable y los dos nunca son combinó.
 Obran con *`--check`, *`--json`, *`--target`, *`--format` y *`--recipe`, y *`recipe assess`
toma las mismas dos banderas. *MCP  *`check_export`, *`export_release` y *`assess_recipe` toma
*`include_classes` y *`exclude_classes` como listas de nombres, y encima DESCANSAR el *repeatable parámetros
de consulta *`include_class` y *`exclude_class` ir en *`GET /releases/{id}/export-compatibility`,
*`POST /releases/{id}/recipe-assessment` y *`POST /releases/{id}/export`. La
pantalla de exportación del navegador no lo ofrece todavía; el RESTO *API hace.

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

Los nombres están resueltos contra la emisión está **congelada** clases , los su manifestar controles, nunca el
vivos *schema, así que una clase rebautizada o sacado después de editorial todavía resuelve por el nombre  estuvo
publicado debajo. El formato está entregado el retuvo las clases en la emisión está congelada orden, y
les numera por sus reglas propias: el vocabulario de clase escrito de la salida es autoritario. El
*YOLO los dialectos numeran el retuvo clases *contiguously de 0 en aquel orden, así que excluyendo una
clase media *renumbers los después de que lo. Para *`car`, *`person` y *`truck`, *`--format ultralytics`
escribe *`0: "car"`, *`1: "person"`, *`2: "truck"` en *`data.yaml`; con *`--exclude-class person`
 escribe *`0: "car"`, *`1: "truck"`. Una línea de #sello *`2 0.625000 0.166667 0.125000 0.166667` acaece
*`1 0.625000 0.166667 0.125000 0.166667`, y una lima que aguanta un *`person` línea y un *`car` la línea mantiene
sólo el *`car` línea. Otro número de formatos por sus reglas propias, la categoría de COCO *ids de 1 para
caso, así que el informe nombra el retuvo clases y nunca un número.

Cada ventaja está entregada al formato, y las rupturas y los pliegues son la emisión  propio. Uno dejó
sin la #sello está escrita como negativo *wherever el formato escribe *negatives, una lima de #sello vacía
en el *YOLO dialectos de detección. El la excepción es una clase -árbol de directorio (*`ultralytics`
clasificar), el cual no tiene ningún directorio para una imagen que lleva ninguna etiqueta y no lo escribe: una imagen
cuya cada etiqueta la selección sacó queda fuera. Aquello está pedido también, así que  está contado en
*`affected_assets` y no en *`untagged_assets`, y pide ningún consentimiento; una imagen que llevó ninguna etiqueta
antes de la selección es todavía contado en *`untagged_assets` y todavía pide. Las #sello y pistas del
 excluyó las clases están sacadas de qué el formato ve; la emisión no es tocada, y su
*`manifest_hash` es el mismo después. El estrechamiento está aplicado al manifestar antes del *plugin
está entregado lo, así que un [*recipe](#a-recipe-at-export), la clase que equilibra y *augmentation obra sólo en el
retuvo anotaciones. Un *`class_target` el saldo que nombra una clase excluida está rechazada más que
previsto, así que un informe de saldo nunca nombra una clase sacada; unos objetivos de saldo uniformes en el retuvo
clases sólo.

**Excluyendo una clase es una petición , no una pérdida.** Nunca parece en *`excluded_annotations` o
*`excluded_assets`, nunca hace *`compatible` falso o *`consent_required` cierto, y necesita no
*`--allow-lossy`. Los controles inversos también: *`allow_lossy` no está en para una selección y
aprueba nada aproximadamente lo. Qué el formato él no puede llevar es todavía juzgado, en la exportación
angostada.

Una selección está rechazada con *`INVALID_CLASS_SELECTION` (422) cuándo un nombre no es una clase congelada,
cuándo ambos *`include` y *`exclude` está dado, cuándo un nombre es espacio , cuándo no deja ninguna clase, cuándo
 sacaría cada #sello de una emisión que #sello de controles, o cuándo la receta de la exportación tiene un
objetivo de saldo en una clase  saca. Nada está escrito: las #CLI huellas
*`Error: ...`, sale 1 y crea ningún directorio de salida, y encima DESCANSAR la negativa viene antes de un trabajo
existe. El *queued trabajo de exportación lleva la selección por valor en su *payload, como
*`class_selection: {include, exclude}`, validado antes del trabajo está creado; el *pre-el vuelo y el
trabajador aplican la misma selección.

El récord es *`class_selection`, un tono del informe de compatibilidad: en el nivel superior de qué
*`check_export`, *`export --check --json` y *`GET /releases/{id}/export-compatibility` respuesta y de
*`visionset-export-report.json` (cuál una exportación de RESTO escribe a su archivo), y debajo
*`compatibility` en el resultado de una exportación (*`export --json`, *MCP  *`export_release`):

| Significado | de campo |
| --- | --- |
| *`include`, *`exclude` | La petición como normalizó: desnudado, *deduplicated y ordenó |
| *`exported_classes` | Los nombres de clase retenidos, en la emisión está congelada orden  |
| *`excluded_classes` | Cada clase sacada como *`{name, annotations, assets}`, en orden congelado; un *unused la clase cuenta cero |
| *`removed_annotations` | Anotaciones del sacó clases |
| *`affected_assets` | Ventajas que perdió al menos uno etiqueta |
| *`removed_tracks` | Pistas del sacó clases |

El tono es ausente, no *null, para una exportación de cada clase. Un informe que lleva una selección es
*`report_version` 5; uno sin escribe la versión siempre hizo, 3, o 4 cuándo una receta lee
#sello.

### Una receta en exportación

*`ReleaseService.export(..., recipe=, recipe_name=, drivers=)` Aplica un [*pre-procesando
*recipe](preprocessing.md): cada imagen es *resized como la receta dice, y aumentó variantes del
 tren-imágenes de pliegue están escritas junto a sus fuentes como *`<hash>-aug<k>`. La receta es un
valor  la exportación *snapshots - el informe lleva el *spec lo corrió con, su *hash, la versión
de Almohada, las #motor, el plan de cada variante y, para una receta que
[saldos *classes](preprocessing.md#balancing-classes), las #sello de tren de cada clase antes de que y
después de que (ve [el *report](preprocessing.md#naming-counting-and-the-report), versión 3) - tan editando
o eliminando la receta almacenada después cambia nada aquí. Equilibrando cambios cuántas
variantes una imagen de tren coge, nunca la emisión, su manifestar o cuáles pliegan una ventaja es en. El estrechamiento
por encima de carreras primero y la receta atropella qué queda, así que una geometría las gotas de objetivo nunca pueden
hacer unos residuos de paso; el consentimiento está pedido antes de cualquier transformar. *`check_export(..., recipe=)` Residuos
ahora lo que la exportación rechazaría: *`AugmentationRequiresSplit` para una receta de aumentar sobre una
emisión publicada sin una ruptura, *`PreprocessingStepUnsupportedGeometry` para un paso que
no puede mover una geometría la exportación llevaría, y *`AugmentationIncompatible` para cualquier otro paso el
[compatibilidad *resolver](preprocessing.md#which-step-serves-which-label) residuos - el objetivo
que entrena una #sello para una tarea el *op no sirve, entre otros. Una receta lee y escribe imágenes, así que una exportación que
entregaría el formato un escáner rechaza uno, en el control y en la exportación, con
*`ExportSourceUnreadable`. *`ExportResult` Separa *`source_file_count` de
*`augmented_file_count`, y *`preprocessing` en los mapas de informe cada imagen escrita a la ventaja
 provino.

*`ReleaseService.assess_recipe(release_id, exporter, recipe, target=, drivers=)` Pide la misma
cuestión de una receta de borrador y respuestas en vez de criar: el *resolver  veredictos, entonces cualquiera
las limas la exportación escribiría o la negativa  criaría con *`allow_lossy`, como su código
de error y mensaje.  Corre el transformar *`check_export` carreras, entonces el formato él a un
directorio de arañazo, y coge sólo las negativas de receta listaron encima, así que los dos no pueden
discrepar. *`source_files` Y *`augmented_files` igual la exportación  *`source_file_count` y
*`augmented_file_count`, porque ambos cuentan las imágenes el formato lee. El consentimiento no es juzgado:
la pérdida un formato disipado o un *cropping *resize pide *`allow_lossy` para es *`check_export`  respuesta.
Una emisión desconocida o un averiado manifiesta todavía cria. Encima DESCANSA  es
*`POST /releases/{id}/recipe-assessment`, con el *spec como el ente, en la forma una receta está
almacenada con, y la exportación  *`target` o
*`format`; el CLI  *`recipe assess` y *MCP  *`assess_recipe` respuesta de la misma llamada. Ve
[*preprocessing.*md](preprocessing.md#which-step-serves-which-label).

El informe una exportación de aumentar escribe graba el plan de cada variante, así que  puede ser comprobado más tarde:
*`replay_report(raw, drivers)` en *`visionset.kernel.services` lee un informe de cualquier versión y
*replays lo en contra las #motor instaladas, el cual es lo que  *`visionset recipe replay` y *MCP
*`replay_export_report` llamada. Ve
[*determinism](preprocessing.md#determinism-and-its-scope).

### Objetivos de exportación

La unidad queafrontausuario de la exportación es un **objetivo **: el modelo la emisión entrenará. Un objetivo
resuelve a exactamente un formato - el *dialecto* que escribe su gramática de descriptor - y un modelo
con dos casas de entrenador coge dos nombró objetivos, nunca un *runtime cambio. Cada formato instalado
declara los objetivos  escribe para en el *`Exporter` puerto, y un formato que no es un entrenador es
declara uno apunta nombrado después de que él, familiar *`other`, así que cada exportación está dirigida la misma
manera . El *kernel deriva el catalogar de aquellos *declarations; *`GET /export-targets`,
*`visionset target list` y el *`list_export_targets` herramienta todo *render el mismo *derivation, y
nada mantiene una lista a mano. El registro rechaza un objetivo declarado por dos formatos instalados
(*`ExportTargetConflict`) y un objetivo que promete una geometría su formato nunca escribe
(*`InvalidExportTarget`), en el escáner más que en la primera exportación.

El catalogar estos barcos de complexión, generados del *declarations por
*`scripts/export_target_catalog.py` y corriente aguantada por una puerta de drift:

*<!-- export-targets:begin — generated by scripts/export_target_catalog.py; do not edit -->
| #Sello | de objetivo | Geometrías | de | Tareas | de Formato Familiares | Estrategia de | medida Recomendable |
| --- | --- | --- | --- | --- | --- | --- | --- |
| *`bdd100k-lane` | *bdd100k-camino | *`other` | *`bdd100k-lane` | — | *polyline | — | — |
| *`classification` | clasificación | *`other` | *`classification` | — | etiqueta_de clasificación | — | — |
| *`classification-dir` | clasificación-*dir | *`other` | *`classification-dir` | — | etiqueta_de clasificación | — | — |
| *`coco` | *coco | *`other` | *`coco` | — | *bbox, *keypoints, máscara, polígono | — | — |
| *`coco-panoptic` | *coco-*panoptic | *`other` | *`coco-panoptic` | — | máscara, polígono | — | — |
| *`createml` | *createml | *`other` | *`createml` | — | *bbox | — | — |
| *`culane` | *culane | *`other` | *`culane` | — | *polyline | — | — |
| *`curvelanes` | *curvelanes | *`other` | *`curvelanes` | — | *polyline | — | — |
| *`cvat-images` | *cvat-imágenes | *`other` | *`cvat-images` | — | *bbox, etiqueta_de clasificación, *obb, polígono, *polyline | — | — |
| *`cvat-video` | *cvat-vídeo | *`other` | *`cvat-video` | — | *bbox, *obb, polígono, *polyline | — | — |
| *`depth-tiff` | profundidad-*tiff | *`other` | *`depth-tiff` | — | mapa de profundidad | — | — |
| *`dota` | *dota | *`other` | *`dota` | — | *obb | — | — |
| *`icdar2015` | *icdar2015 | *`other` | *`icdar2015` | — | *bbox, *obb, polígono | — | — |
| *`kitti` | *kitti | *`other` | *`kitti` | — | *cuboid_3*d | — | — |
| *`kitti-depth` | *kitti-profundidad | *`other` | *`kitti-depth` | — | mapa de profundidad | — | — |
| *`labelme` | *labelme | *`other` | *`labelme` | — | *bbox, polígono | — | — |
| *`mot` | *mot | *`other` | *`mot` | — | *bbox | — | — |
| *`open-images` | abierto-imágenes | *`other` | *`open-images` | — | *bbox | — | — |
| *`openlane-2d` | *openlane-2*d | *`other` | *`openlane-2d` | — | *polyline | — | — |
| *`segmentation-png` | segmentación-*png | *`other` | *`segmentation-png` | — | máscara, polígono | — | — |
| *`tfrecord` | *tfrecord | *`other` | *`tfrecord` | — | *bbox | — | — |
| *`tusimple` | *tusimple | *`other` | *`tusimple` | — | *polyline | — | — |
| *`voc` | *voc | *`other` | *`voc` | — | *bbox | — | — |
| *`yolo-depth` | *yolo-profundidad | *`other` | *`yolo-depth` | — | mapa de profundidad | — | — |
| *`yolo-obb` | *yolo-*obb | *`other` | *`yolo-obb` | — | *obb | — | — |
| *`yolo11` | *YOLO11 | *`ultralytics-yolo` | *`ultralytics` | clasifica, detecta, pose, segmento | *bbox, etiqueta_de clasificación, *keypoints, polígono | 640×640 | *letterbox |
| *`yolo11-obb` | *YOLO11-*OBB | *`ultralytics-yolo` | *`yolo-obb` | *obb | *obb | 640×640 | *letterbox |
| *`yolo12` | *YOLO12 | *`ultralytics-yolo` | *`ultralytics` | clasifica, detecta, pose, segmento | *bbox, etiqueta_de clasificación, *keypoints, polígono | 640×640 | *letterbox |
| *`yolo12-obb` | *YOLO12-*OBB | *`ultralytics-yolo` | *`yolo-obb` | *obb | *obb | 640×640 | *letterbox |
| *`yolo26` | *YOLO26 | *`ultralytics-yolo` | *`ultralytics` | clasifica, detecta, pose, segmento | *bbox, etiqueta_de clasificación, *keypoints, polígono | 640×640 | *letterbox |
| *`yolo26-depth` | *YOLO26-Profundidad | *`ultralytics-yolo` | *`yolo-depth` | mapa | de profundidad de la profundidad | 640×640 | *letterbox |
| *`yolo26-obb` | *YOLO26-*OBB | *`ultralytics-yolo` | *`yolo-obb` | *obb | *obb | 640×640 | *letterbox |
| *`yolov10` | *YOLOv10 | *`ultralytics-yolo` | *`ultralytics` | detectar | *bbox | 640×640 | *letterbox |
| *`yolov3` | *YOLOv3 | *`ultralytics-yolo` | *`ultralytics` | detectar | *bbox | 640×640 | *letterbox |
| *`yolov4` | *YOLOv4 | *`community-yolo` | *`darknet` | detectar | *bbox | 416×416 | tramo |
| *`yolov5` | *YOLOv5 | *`ultralytics-yolo` | *`ultralytics` | clasifica, detecta, segmento | *bbox, etiqueta_de clasificación, polígono | 640×640 | *letterbox |
| *`yolov6` | *YOLOv6 | *`ultralytics-yolo` | *`ultralytics` | detectar | *bbox | 640×640 | *letterbox |
| *`yolov7` | *YOLOv7 | *`community-yolo` | *`yolov5-yaml` | detectar | *bbox | 640×640 | *letterbox |
| *`yolov8` | *YOLOv8 | *`ultralytics-yolo` | *`ultralytics` | clasifica, detecta, pose, segmento | *bbox, etiqueta_de clasificación, *keypoints, polígono | 640×640 | *letterbox |
| *`yolov8-obb` | *YOLOv8-*OBB | *`ultralytics-yolo` | *`yolo-obb` | *obb | *obb | 640×640 | *letterbox |
| *`yolov9` | *YOLOv9 | *`ultralytics-yolo` | *`ultralytics` | detecta, segmento | *bbox, polígono | 640×640 | *letterbox |
*<!-- export-targets:end -->

*`tasks` Es el vocabulario del entrenador cortado a lo que una exportación para el objetivo sirve: cada tarea
 lista está alimentado por una geometría  lleva, y una prueba aguanta que para cada objetivo instalado. Así que la tarea de un
entrenador ningún formato escribe para no es listado: *`semantic` parece en ningún objetivo, *`depth` sólo
en *`yolo26-depth`, qué [*`yolo-depth`](#the-depth-formats) escribe, y
el *`obb` tarea del *YOLOv8, 11, 12 y 26 entrenadores está servido por sus objetivos propios, *`yolov8-obb`,
*`yolo11-obb`, *`yolo12-obb` y *`yolo26-obb`, qué [*`yolo-obb`](#the-rotated-box-formats) escribe,
más que por *`yolov8`, *`yolo11`, *`yolo12` y *`yolo26`, el cual el *`ultralytics` el dialecto escribe
sin un ángulo. *`geometries` Es lo que una exportación dirigió al objetivo lleva, el cual nunca es
más ancho que el formato escribe y más estrecho donde el entrenador no tiene ninguna tarea para una forma. *`mask` Tiene ninguna
tarea de entrenador pero es *exportable: *`segmentation-png` lo escribe tan clase-índice *PNGs, la ruta
las máscaras semánticas dejan por; ningún *YOLO el objetivo semántico está declarado. *Keypoints, y tan *`pose`, está escrito
por los objetivos que lista *`keypoints`.

**Un objetivo angosta su formato.** *`check_export`, *`require_export_consent` y *`export` cada cual toma
un opcional *`target`, y una geometría el formato escribe entero pero el entrenador del objetivo tiene ninguna tarea
para es informó *`dropped` con una razón que nombra el objetivo - consentido a través del mismo *`allow_lossy`
puerta como cada otra pérdida. La exportación entonces honra la gota las promesas de informe: el *plugin está
entregado el manifestar con cada anotación el objetivo no lleva sacado, porque el puerto no
tiene ninguna palabra para un objetivo y una promesa las marcas de informe no tienen que depender en cada *plugin leyendo un
*declaration lo no puede ver. La totalidad de estancias de vocabulario de clase, desde un índice de clase es el congelado
*schema es. El informe y el *`ExportResult` ambos récord *`target` - *`null` cuándo la exportación estuvo
dirigida a un formato sólo - así que un lector de *`visionset-export-report.json` puede decir cuáles cuestionan
 contesta.

**El por-tarea de exportación está derivada, nunca escogido.** *`segment` Cuándo el objetivo lo acepta y el
manifestar lleva cualquier polígono; *otherwise *`classify` cuándo el objetivo lo acepta y el manifestar
lleva etiquetas de clasificación y ninguna caja o polígono; *otherwise *`detect`. Porque el manifestar un
objetivo-manos de exportación dirigida al *plugin ya aguanta sólo lo que el objetivo lleva, el
*derivation y el *declaration no puede discrepar: un *`yolov10` exportación de una emisión que aguanta los polígonos es
un *`detect` diseño de sus cajas, y el informe dice que los polígonos estuvieron caídos.

### El *YOLO dialectos

Tres formatos escriben un *YOLO detección *dataset, y  difieren sólo en la gramática de descriptor; el
cuarto *YOLO diseño, *Ultralytics *OBB, está escrito por [*`yolo-obb`](#the-rotated-box-formats). Cada cual es un
*dialecto *: el identificador de cable *`format_name` nombres la gramática de descriptor, y el modelo una persona
entrenará - el *objetivo* - resuelve a exactamente un dialecto. *`ultralytics` Es lo que cada entrenador
de *YOLOv3 a *YOLO26 en el *Ultralytics la línea lee; *`yolov5-yaml` es la gramática más vieja *YOLOv7
lee; *`darknet` es el *Darknet-diseño de marco *YOLOv4 lee. *`yolo`, el nombre anterior de *`ultralytics`, está aceptado como un alias hasta la emisión después de
próximo, y entonces sacó. Cada superficie lo resuelve al mismo *plugin e informa *`format_name` como
*`ultralytics`; sólo el CLI advierte, porque *`visionset export --format yolo` tiene un *stderr para decir
tan encima. *`POST /releases/{id}/export?format=yolo` Y *`export_release(format="yolo")` aceptarlo
silenciosamente, la respuesta que lleva ningún *deprecation texto en absoluto - un aviso tiene ningún campo para aterrizar en
en un 202 o en un resultado de herramienta.

El diseño tanto acción:

```
data.yaml
images/train/<content-hash>.png     labels/train/<content-hash>.txt
images/val/…                        labels/val/…
images/test/…                       labels/test/…
visionset-export-report.json
```

Cuatro de *v1  las decisiones son intencionadamente no mantenidos, y cada cual era una manera de ser  incorrecto tranquilamente.

**Las clases provienen el congelados *schema, nunca del presente de anotaciones.** *v1 Construido su índice
de clase por ordenar los nombres  encontró en las #sello, así que una clase nadie había utilizado todavía desaparecido de
*`data.yaml` - y, peor, dibujando la primera caja de una clase nueva **renumbered cada otra clase*. Un
modelo entrenó en contra una exportación y evaluado contra el próximo es entonces mal con nada para
 informarlo. Aquí el orden es *`Manifest.classes`, el proyecto  *authored *schema el orden congelado en
publicación, y cada clase coge un índice  si o no cualquier cosa lo utiliza. Los índices son #puesto
en aquel orden, así que  son contiguos de cero por construcción - una clase no lleva ningún número de
su propio que podría dejar un vacío.

**Un fallo leído aborta.** *v1 Envuelto la imagen leída en *`except Exception: pass` y escribió la
lima de #sello en todo caso, así que uno el objeto perdido produjo una formación pone silenciosamente corta de una imagen y
llevando las #sello que señalan en nada. Cada leído pasa por el *`ContentReader` el *kernel
compone, y un desaparecido o *undecodable *blob es *`409 EXPORT_SOURCE_UNREADABLE` nombrando la ventaja.

**Dimensiones de píxel están requeridas.** *v1 *parsed *`"WxH"` Fuera de una serie y cayó atrás a *`(1, 1)`,
el cual no falla -  divide por uno y escribe coordenadas de píxel crudo a una lima cuyo contrato
entero es que cada número es una fracción . Una ventaja sin medida grabada está rechazada por nombre.

**Las limas están nombradas por contentar *hash.** *v1 Utilizado el original *filename con un *`_2` *de-duplicando
sufijo, el cual hace el mapeo depende encima orden de iteración y deja un cuadro *ingested de dos
directorios aterrizan dos veces. Un *hash es establo a través de máquinas y carreras y puede no *collide. El coste es
que los nombres no son humanos-legibles, el cual un directorio destinado para un entrenador no necesita.

#### *`ultralytics`

El descriptor tiene uno clave por plegar presente y *`names` como mapeo de índice, y no *`path` tono:

```yaml
train: images/train
val: images/val
test: images/test
names:
  0: "sign"
  1: "lane"
```

 hay no *`nc`; el entrenador cuenta el mapeo. *`train` Y *`val` es ambos requerido por el
entrenador, así que una emisión publicada sin una receta - un *undivided conjunto - quieto declara *`val` y
puntos él en las imágenes de formación: aquello dice " hay no aguantado-fuera puesto", donde omitiendo el tono
diría "que esta lima es *malformed". *`test` Está escrito sólo cuándo  tiene algo en él.

** hay no *`path` tono, así que la exportación es portátil.** Un explícito *`path: .` está resuelto por
*Ultralytics contra el directorio laborable del proceso de cargar (#1670). Sin él, *`check_det_dataset`
usos el directorio que aguanta el *yaml, así que las rutas de ruptura resuelven de *wherever la exportación sienta:
movido, rebautizado, extraído de un archivo, o en una ruta con espacios. Ninguna ruta absoluta está escrita,
y las exportaciones equivalentes escriben bytes idénticos. Tren de cualquier directorio por pasar la ruta absoluta del
 descriptor, sin editarlo:

```bash
cd /anywhere && yolo detect train data=/data/road-signs-yolo/data.yaml model=yolo11n.pt
```

Esto estuvo verificado contra *Ultralytics 8.4.231  *`check_det_dataset`; otros consumidores que requiere un
*`path` necesidad clave  añadió en su lado. Los descriptors escritos más tempranos con *`path: .` importación quieta.
*`images/` → *`labels/` Es una sustitución de serie en la
ruta de imagen resuelta, no una ubicación configurada, así que aquellos dos nombres de directorio son queaguantancarga.

**La tarea está derivada de la emisión, nunca escogido.** Uno exporta está escrito para uno de las tareas del
entrenador:

- *`pose` Cuándo la emisión aguanta cualquier *keypoints #sello - ver [*below](#a-pose-export);
- *`segment` cuándo la emisión aguanta cualquier polígono - cada polígono está escrito como sus vértices y
  cada caja como sus cuatro esquinas, así que nada localizó está reducido;
- *`classify` cuándo las etiquetas de clasificación de controles de emisión y ninguna caja o polígono - la exportación es
  entonces el árbol de clase el entrenador lee, *`<fold>/<class>/<image>`, una copia de una imagen por etiqueta
   lleva, con un directorio para cada etiqueta-clase capaz si o no cualquier cosa lo utilizó, y
  no *`data.yaml`;
- *`detect` *otherwise - *`class cx cy w h` por cajas, *clamped a la imagen.

*`supported_geometries` Es *`{bbox, polygon, classification_tag, keypoints}` y *`degraded_geometries` es
vacío, así que un *rotated la caja está caída: el diseñodecajas orientadas *ultralytics lee es
[*`yolo-obb`](#yolo-obb), un formato de su propio. Una etiqueta junto a una #sello localizada tiene ningún diseño para aterrizar en y no es escrito, así que el formato
también declara *`solitary_geometries = {classification_tag}`: siempre que una caja o el polígono logra la
salida, el informe lista cada fila de etiqueta como **caído** y cuentas él en *`excluded_annotations`,
el cual es lo que  el control de limas de la #sello. Unas etiquetas-la exportación única es un árbol de clase , y una ventaja sin la etiqueta
no es escrita: las cuentas de informe él en *`untagged_assets`. *`lossy = True` Con *`loses` nombrando cada
faceta, así que el consentimiento está pedido sólo cuándo la emisión aguanta uno. Una ventaja con nada encima  coge una **lima** de #sello vacía  más que
ninguno: *ultralytics lee una lima desaparecida como "nadie mirado" y un vacío un como "alguien mirado y
 hay nada aquí", y un detector necesita el segundo.

##### Una exportación de pose

Cuándo la emisión aguanta un *keypoints #sello, cada fila de #sello es
*`class cx cy w h x1 y1 v1 ... xN yN vN`, normalizado y *clamped a la imagen, y el
descriptor añade *`kpt_shape: [N, 3]`:

```yaml
train: images/train
val: images/val
kpt_shape: [17, 3]
names:
  0: "person"
```

- **La caja está derivada.** El ámbito mantiene un *keypoints #sello como sus puntos sólo, así que la caja es
  el alcance estanco  del *labeled puntos (visibilidad *`1` o *`2`), *clamped a la imagen; una #sello
  sin *labeled el punto tiene una caja vacía en el origen. Encima importar la caja de la fila es un *`geometry`
  pérdida, nunca una segunda #sello.
- **La visibilidad es COCO  es.** *`v` Es el almacenado *`0`, *`1` o *`2`; una #sello que graba ninguna visibilidad
  escribe *`2` para cada punto, y un *unlabeled el punto está escrito *`0 0 0`.
- **#Ninguno nombres de punto, ningún esqueleto, ningún *`flip_idx`.** El formato tiene una #hueco para ninguno del primer
  dos, y el ámbito graba no izquierdo-emparejamiento derecho para el tercio, así que el dedo de un entrenador
  *augmentation necesidades un *`flip_idx` añadidos a mano. Aquello es parte  de por qué *`lossy = True`.
- ***Keypoints Sólo, una cuenta.** *`kpt_shape` Es uno cuenta para la lima entera y una fila de pose tiene
  una forma, así que la exportación está rechazada con *`409 EXPORT_SOURCE_UNREADABLE`, antes de que cualquier cosa está
  escrita, cuándo una caja o el polígono es junto al *keypoints o dos *keypoint las cuentas son presentes; el
  mensaje nombra las clases. Una etiqueta junto a ellos está caída e informado, como junto a una caja. Para escribir
  las cajas de tal emisión en cambio, alocución la exportación a un objetivo sin pose
  (*`yolov5`, *`yolov9`, ...), El cual cae el *keypoints y deriva *`detect` o *`segment`.
- **Cuál los objetivos lollevan.** *`yolo26`, *`yolo12`, *`yolo11` y *`yolov8`, los cuyo entrenador
  tiene una tarea de pose, lista *`keypoints` en sus geometrías; cada otro objetivo lo cae.

Leído atrás por el *`ultralytics` *importer, una exportación de pose mantiene el índice de clase, el orden de punto,
la visibilidad y las coordenadas a los seis decimales del escritor de un lado normalizado (dentro de
medio un millonésimo del ancho o la cota de la imagen); los nombres de punto vuelven tan *`kp1` a *`kpN`
y el esqueleto está perdido.

#### *`yolov5-yaml`

El descriptor tiene no *`path` tono, cada ruta de ruptura empieza *`./` y resuelve contra el *yaml
directorio propio, *`nc` es un entero, y *`names` es una lista:

```yaml
train: ./images/train
val: ./images/val
test: ./images/test
nc: 2
names: ["sign", "lane"]
```

Detección sólo, siempre. *`supported_geometries` Es *`{bbox}` y *`degraded_geometries` es
*`{obb, polygon}`: un polígono o un *rotated la caja está escrita como su axial-alineado *bounding caja, y el informe lo cuenta tan
escrito en una forma reducida y dice qué clases y cuántos. Una etiqueta de clasificación No tiene ninguna
ubicación y está caído más que dado una caja inventada.

#### *`darknet`

El descriptor es *`obj.data`, una lista de *`key = value` líneas, junto a *`obj.names` (una clase por línea, en
la emisión está congelada *schema orden) y la imagen lista *`train.txt` y *`valid.txt`:

```text
classes = 2
train = train.txt
valid = valid.txt
names = obj.names
backup = backup/
```

El control de listas una ruta de imagen por línea, pariente a la raíz de exportación (*`images/train/<hash>.jpg`),
y *Darknet encuentra cada #sello por intercambio *`images` para *`labels` en aquella ruta, el cual es el diseño
los otros dialectos ya escriben. *`valid.txt` Es siempre escrito: una emisión sin puntos de
pliegue de la validación él en la lista de formación, tan *`yolov5-yaml` puntos *`val` en las imágenes de formación. *Darknet Tiene
ningún tono de prueba, así que imágenes de prueba están escritas bajo *`images/test` y listados en tampoco lima.

Detección sólo, siempre, con las mismas capacidades como *`yolov5-yaml`: un polígono o un *rotated la caja está
escrita como su axial-alineado *bounding caja e informado tan reducido, y una etiqueta de clasificación está caída. El
apunta es *`yolov4`; *`yolov3` estancias con *`ultralytics`.

### El *rotated-formatos de cajas

Dos formatos escriben *rotated cajas (*`obb`), y únicos *rotated cajas: *`yolo-obb` para los modelosdecajas
orientadas en el *Ultralytics línea (*`yolo11n-obb` y su *siblings) y *`dota` para el *DOTA *benchmark
y el *toolkits aquello lo leyó. El [*CVAT XML *formats](#the-cvat-xml-formats) también escribir un *rotated
caja como él, junto a sus otras geometrías. **Normal *YOLO la detección es un formato diferente **: un *`class cx cy w
h` la fila no tiene ningún ángulo, tan *`ultralytics`, *`yolov5-yaml` y *`darknet` tampoco caer un *rotated caja o
escribir su encerrando axial-informe y caja alineados  degradó. Aquí el *rotated la caja es nativa -
*`supported_geometries` es *`{obb}` y *`degraded_geometries` es vacío - y cada otra geometría está
**caída e informó caído**. Nada está convertido en el camino fuera: un polígonodecuatro puntos que
pasa para ser un rectángulo es un polígono , y está caído como cualquier otro. Ambos declaran *`lossy = True`
y un objetivo nombrado después del formato, en familiar *`other`. *`yolo-obb` También declara el *Ultralytics
*OBB entrenadores, *`yolov8-obb`, *`yolo11-obb`, *`yolo12-obb` y *`yolo26-obb`, cada cual con el *`obb` tarea
y el *`ultralytics` objetivos' 640*x640 *letterbox pistas; el *`ultralytics` los objetivos mantienen sus nombres
y listar ningún *`obb` tarea.

Una caja está escrita como las cuatro esquinas *`obb_corners` da, en orden alrededor del rectángulo, y leído
atrás a través de *`obb_from_corners`, el cual toma cualquier esquina de inicio en cualquier dirección y regresa la
caja canónica (ve [*annotations](annotations.md#a-rotated-box-is-a-centre-a-size-and-an-angle)).
Las esquinas no **son *clamped** al cuadro: *clamping una esquina de una caja que cruces las curvas
de borde él a un cuadrilátero que es ya no un rectángulo, y *Ultralytics' propio *DOTA convertidor
 no *clamp tampoco.  Están escritos con bastantes dígitos - doce decimales de una fracción para
*`yolo-obb`, nueve de un píxel para *`dota`, los ceros finales caídos - que **un viaje de ronda regresa cada
esquina dentro de *`1e-6` del lado más largo de la caja**, y el ángulo igual *modulo la forma canónica;
una caja cuyo ángulo canónico sienta en *`-pi/2` puede volver un cabello dentro de *`pi/2`, el cual es el mismo
rectángulo . Aquello es el *importer  caso exacto, así que una exportación lee atrás sin pérdida. Una lima escrita
en otro lugar, con menos decimales o mano-píxeles enteros dibujados, está cabido en cambio: acorrala cada cual dentro de un
sexto del lado más corto del rectángulo más cercano (o dentro una unidad de su último decimal, para una
caja demasiado pequeño de juzgar) importación como aquel rectángulo y un *`geometry` pérdida, y cualquier cosa más lejano es una
#sello perdida (ve [*import](import.md#formats)). Cada cuadro coge una lima de #sello , vacío cuándo  aguanta no *rotated caja.

#### *`yolo-obb`

El *`ultralytics` diseño de detección - *`images/<fold>/<content-hash>.<ext>`,
*`labels/<fold>/<content-hash>.txt` y el mismo *`data.yaml` - no *`path`, un tono por plegar presente y
*`names` por el índice en la emisión está congelado *schema orden - con uno rema por *rotated caja:

```text
0 0.34375 0.416666666667 0.65625 0.416666666667 0.65625 0.583333333333 0.34375 0.583333333333
```

Un índice de clase y cuatro *`x y` esquinas, cada cual una fracción del ancho o la cota del cuadro - aquí un
20 por 8 caja de píxel en ángulo 0 en un 64 por 48 cuadro. Una emisión
sin receta señala *`val` en las imágenes de formación, tan *`ultralytics` hace.

#### *`dota`

El *benchmark  diseño propio, pliegue primero, sin lista de clase:

```
train/images/<content-hash>.png     train/labelTxt/<content-hash>.txt
val/…                               val/…
test/…                              test/…
```

Uno rema por *rotated caja, las esquinas en píxeles, entonces el nombre de clase como la categoría *token, entonces
*`difficult`:

```text
24 18 56 10 62 34 30 42 large-vehicle 0
```

Ningún *`imagesource:` o *`gsd:` el encabezamiento está escrito. Una categoría es una  *whitespace-libre *token y una fila
no puede citar uno, así que cada cual corrido de *whitespace en un nombre de clase está escrito como guión solo, *DOTA
ortografía propia: *`baseball diamond` está escrito *`baseball-diamond`. El informe de exportación no lista el
rebautizar, y una importación de la salida nombra la clase *`baseball-diamond`, porque nada en la lima
graba la ortografía original. Dos clases escritas que compartiría una categoría, como
*`small vehicle` y *`small-vehicle`, residuos la exportación con *`ExportSourceUnreadable` nombrando ambos,
más que fusionarles. *`yolo-obb` Mantiene nombres como  son, desde entonces  viven en *`data.yaml`.
*`difficult` Es *`1` para una caja que lleva un atributo booleano nombró *`difficult` conjunto a cierto y *`0`
*otherwise, y una importación lo lee atrás a aquel atributo (ve [importación.*md](import.md#formats)).

### El *ICDAR 2015 formato

*`icdar2015` Es el formato que lleva la transcripción de una región de texto
([#1713*](https://github.com/Robomous/VisionSet/issues/1713),
[Texto *regions](schemas.md#text-regions)).  Escribe la verdad de tierra de *ICDAR 2015  tarea
de texto de escena incidental, pliegue primero, una lima por cuadro y ninguna lista de clase:

```
train/images/<content-hash>.png     train/gt/gt_<content-hash>.txt
val/…                               val/…
test/…                              test/…
```

Uno rema por región de texto, cuatro esquinas en píxeles enteros en orden alrededor de la región, entonces la
transcripción como el resto de la línea, las comas incluidas. *`###` Marcas una región para ignorar:

```text
377,117,463,117,465,130,378,130,Genaxis Theatre
61,1,45,2,46,9,41,8,###
```

Una #sello está escrita sólo cuándo su clase designa una transcripción y él está dibujado como *`bbox`,
*`obb` o *`polygon`. Una #sello de cualquier otra clase o la geometría está caída y el informe dice tan, nunca
escrito con una serie inventada. Qué una fila no puede decir está rechazado o informado más que dobló:

- Una región cuyo booleano *legibility el atributo es *`false` está escrito como *`###`. Una transcripción
  también lleva no es escrito, y *`format_notes` cuentas aquellas regiones. Una transcripción vacía es una
  lectura  de nada y está escrito como un último campo vacío, nunca tan *`###`.
- Una región sin transcripción que no es marcado ilegible está rechazado con
  *`ExportSourceUnreadable`, porque ninguna ortografía dice "no leer todavía" y *`###` lo llamaría
  ilegible. El control nombra la cuenta en *`format_notes` primero.
- Una transcripción de exactamente *`###` está rechazado, desde el formato no tiene ninguna evasión para él, y así que es uno
  aguantando una pausa de línea, desde una fila es una  tacha.
- Las esquinas están redondeadas a medias hasta píxeles enteros, como el formato les deletrea, y *`format_notes` dice
  tan. Un *`bbox` y un *`obb` está escrito como sus cuatro esquinas y un *`polygon` de cuatro vértices como
   está; un polígono de cualquier otra cuenta está escrito como su *bounding caja, el cual el informe cuenta tan
  degradado para aquellos polígonos sólo.
- Leyendo orden, cada otro atributo y la transcripción de una región ilegible no es
  escrita, así que un holding de emisión un nombres *`attributes` *uncarried y pide *`allow_lossy`. Los dos
  atributos unas marcas de importación, *`text` y *`legible`, no es una pérdida: un importado *dataset exportaciones
  sin pedir.
- El control informa las tres negativas encima tan *`refusal`, con la frase la exportación cria, y
  pide ningún consentimiento para una emisión  rechaza.

Una importación lee cada fila como cuatro-señalar *`polygon` de una clase, *`word`, cuyo *`text` el atributo es
la transcripción  y cuyo *`legible` el atributo es *`true`, o *`false` para un *`###` fila, el cual no
lleva ninguna transcripción; la clase designa ambos. Un cuadrilátero está mantenido tan escrito y nunca cabido a
un rectángulo, así que un *`bbox` o *`obb` exportado y leído atrás es las mismas cuatro esquinas como polígono. Ve
[importación.*md](import.md#formats).

***`coco` Y *`cvat-images` mantener la serie, no el señalamiento.** Ambos escriben cada totalidad de atributo
y leído lo atrás, así que una transcripción y un booleano *legibility sobrevivir una exportación y una importación,
y el informe pide nada para ellos. Qué no pueden escribir es la clase  *`text` señalamiento, así que
la importación hace un atributo de serie normal y ninguna clase de texto; *`format_notes` dice tan.

**Cada otro formato pide.** El informe de compatibilidad añade el *`transcription` faceta a *`uncarried`
cuándo una #sello que sería escrito es de una clase que designa el texto y el exportador declara tampoco
*`writes_text` ni *`keeps_text_attributes`, cualquier cosa el formato  *`lossy` o *`loses`, y la faceta
pide consentimiento. Una #sello unas gotas de formato para su geometría no es también contado como transcripción perdida.

### La COCO formato

*`coco` Escribe COCO casos *JSON - **una lima por partido**, bajo
*`annotations/instances_<fold>.json`, junto al mismo *`images/<fold>/` diseño *YOLO usos.

***v1 Tuvo dos COCO exportadores y tampoco describió un *dataset.** Uno *skipped cada anotación que
no fue una caja, el otro cada uno aquello no fue un polígono, así que un proyecto que aguanta ambos - el
caso normal, y ahora expresable en una clase sola desde una clase declara un *conjunto* de
geometrías - tuvo que elegir una exportación y silenciosamente perder el otro medio.  Hay un exportador aquí: COCO ha siempre llevó ambos, y
*`bbox` es un campo requerido en cada anotación si o no también tiene un *`segmentation`.

***`area` Es el área propia del polígono, por el *shoelace fórmula, no su *bounding la caja es.** *v1 Escribió
*`width * height` para una segmentación, el cual *overstates un triángulo por exactamente dos y cualquier forma
cóncava por más. Aquel número no es decoración: *`pycocotools` detecciones de cubos al/medio
 pequeño/grande por él, así que cada evaluación contra tal lima informa el desglose incorrecto y
nada dice tan.

**Una máscara está escrita como comprimió *RLE**, *`{"size": [height, width], "counts": "..."}` - el almacenó
cuentas, byte para byte la serie *`pycocotools` codifica - con *`bbox` el píxel más pequeño-caja alineada
alrededor de sus píxeles y *`area` su cuenta de píxel, los dos números *`pycocotools` computa del mismo
*RLE. Una exportación lee píxel posterior para píxel. Una máscara no la medida de su cuadro rechaza la exportación por
ventaja más que ser escrito contra el marco incorrecto.

***Keypoints Es COCO *keypoint filas, en la misma lima como todo más.** Un *keypoints la categoría de
la clase lleva *`keypoints`, su *spec  nombres de punto en orden, y *`skeleton`, su *spec  bordes como
**1-basó** pares (el *spec es es 0-basado); un *keypoints clase sin un *spec coge los nombres *`kp1` a
*`kpN` y un esqueleto vacío, y está rechazado con *`409 EXPORT_SOURCE_UNREADABLE` cuándo sus #sello
discrepan sobre *`N`, porque una categoría nombra uno lista. Una fila lleva *`keypoints` como uno
*`x, y, v` *triplet por punto, *`num_keypoints` (los puntos cuyo *`v` es *`1` o *`2`), *`bbox` (el alcance
estanco de aquellos puntos, *clamped a la imagen: el ámbito no mantiene ninguna caja junto a los puntos),
*`area` (aquella caja es), un vacío *`segmentation` y *`iscrowd` *`0`. *`v` Es la visibilidad almacenada; un
registro de #sello ninguno escribe *`2` para cada punto, y un *unlabeled el punto está escrito *`0, 0, 0`, así que
su #puesto almacenada no es mantenida - nadie lo juzgó. Una emisión puede mezclar clases libremente: una clase de caja
y un *keypoints tierra de clase en el mismo *`instances_<fold>.json`.

Leído atrás, un *keypoints la fila es una  *keypoints #sello - clase, orden de punto, coordenadas a cuatro
decimales, visibilidad y *spec todo tan escrito - y su caja y cualquier segmentación son un *`geometry`
pérdida encima importación más que una segunda #sello. Una #sello que graba ninguna visibilidad lee atrás con cada
punto *`2`, y una clase sin un *spec lee atrás con el *`kp1` a *`kpN` un.

**Este formato no es disipado, y aquello es el punto  de habiendo un segundo un.**
*`supported_geometries` Es *`{bbox, polygon, mask, keypoints}`, y todo COCO no tiene ningún campo para - atributos,
confianza, *provenance, la anotación  propio *id - paseos en un *`"visionset"` objeto en cada
anotación. COCO es *JSON y cada lector tolera tonos no sabe; uno *nested el objeto
puede no *collide con un campo de COCO del futuro la manera cuatro tonosdenivel superior podrían. Así que una emisión de cajas
y polígonos exporta **limpia, sin consentir en absoluto**, y #65  el informe es lo que  residuos una emisión
que aguanta una etiqueta de clasificación - cuál COCO sinceramente ha en ninguna parte para poner.

Decisiones más pequeñas, cada cual del cual un lector puede ver:

- **Categoría *ids es 1-basado**, la convención de COCO más que el nuestro: *id 0 es convencionalmente
  de fondo y *`pycocotools` trata una categoría desaparecida *id como un error. El orden es el congelado
  *schema es, así que una clase nadie utilizó todavía tiene su *id.
- **Imagen y anotación *ids retomar en 1 en cada pliegue.** *`pycocotools` Carga uno archiva a la vez
  y cada cual es su propio *dataset; *ids continuando a través de los pliegues dejarían *`instances_val.json`
  empezando en un número arbitrario, el cual lee como lima con las filas que pierden.
- **Una caja coge un vacío *`segmentation`**, no su rectángulo propio. Una caja dice donde algo es,
  no qué forma  es, y escribiendo el rectángulo alegaría el objeto llena él - cuál un consumidor
  de máscara toma literalmente.
- ***`iscrowd` Es siempre 0**, una máscara  incluido. Un *`1` marcas una región que cubre muchos casos,
  el cual *`COCOeval` ignora más que partidos; *VisionSet tiene ninguna bandera de multitud, una máscara es un objeto ,
  y *`pycocotools` descodifica un *RLE *`segmentation` cualquier *`iscrowd` dice. Una región de multitud importada
  de COCO por eso exportaciones como una máscara normal, la bandera ya informó perdida encima importación.
- ***`info` Lleva la emisión**: etiqueta, momento de publicación, y el manifestar *hash - así que unos rastros
  de exportación atrás a una emisión que puede ser *re-verificó. Nada lee el reloj, el cual es por qué dos
  exportaciones de uno libera es byte-idéntico.
- ***`licenses` Tiene una entrada nombró *`unspecified`.** *VisionSet Récords ninguna información de autorizar
  sobre una ventaja *anywhere, así que inventando un sería una reclamación nadie hizo.

### La segmentación-*png formato

*`segmentation-png` Escribe segmentación semántica como clase-índice *PNGs: *`images/<fold>/<hash>.<ext>`
junto a *`masks/<fold>/<hash>.png`, una máscara por cuadro, y *`segmentation.json` en el superior - el
descriptor el [*`segmentation-png` *importer](import.md#formats) requiere, así que una exportación lee atrás
con nada adivinó. Cada clase de quién declaró las geometrías incluyen *`mask` o *`polygon` coge un *id,
*`1` arriba en el congelado *schema  orden, como las categorías de COCO hacen; una clase que nunca puede lograr una
máscara, una caja-único o etiqueta-único un, coge ninguno, tan *`classification` listas etiqueta única-clases capaces.
*`0` Es de fondo y no *id es ignora. Una máscara es una 8 -mordió *greyscale (*`L`) *PNG cuyo nivel gris es
el *id, o 16-bit (*`I;16`) cuándo  hay más de 255 *ids. Un *unlabelled la máscara del cuadro es todo
de fondo, así que un cuadro con nada en él lee atrás como uno.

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

*`supported_geometries` Es *`{mask}`: los píxeles de una máscara están escritos exactamente. *`degraded_geometries` Es
*`{polygon}`: un polígono es *rasterized en la medida del cuadro, encendiendo cada píxel cuyo centro
 aguanta, así que qué es más fino que un píxel está perdido. Una caja está caída - una caja dice donde algo es, no
qué píxeles  cubre - como es una etiqueta y cada otra geometría. Un mapa de clase aguanta una clase por
píxel, tan qué no puede decir es contenido, no geometría: varias máscaras de una clase encima un cuadro está
escrito como su unión, una región en *re-importación, y un píxel dos reclamación de clases mantiene el **más bajo**
*id. Cada cuadro donde las clases disputaron los píxeles está listado bajo *`visionset.overlaps` con la
cuenta de píxel disputada y las clases implicaron, el aquello les mantuvo incluido. Atributos, confianza y *provenance haber en ninguna parte para ir, tan *`lossy` es
cierto. COCO *panoptic mapas de segmento son [*`coco-panoptic`](#the-coco-panoptic-format) es, y *RGB
color-codificó las máscaras no son escritas.

### Los formatos de profundidad

*`depth-tiff`, *`kitti-depth` y *`yolo-depth` escribir una imagen es
[profundidad *map](architecture/decisions/a-depth-map-is-a-per-asset-raster-not-an-annotation.md) junto a
su cuadro: *`images/<fold>/<hash>.<ext>`, *`depth/<fold>/<hash>.tiff`, *`.png` o *`.npy` para cada
cuadro que lleva un, un *`<fold>.txt` lista de ruptura que nombra cada cuadro y su mapa de profundidad
(*`yolo-depth` escribe ninguno), y *`depth.json` en
el superior declarando la unidad (*`m`), el eje (*`z`), el codificando, y cada mapa  *`sources` y
*`origins` (*`measured`, *`imported` o *`estimated`) por su ruta, el cual el
[*importers](import.md#formats) del primer dos leído atrás. Ninguno escribe una #sello: las #sello de una emisión son informó
caído y pedir consentimiento, y una emisión que aguanta un mapa de profundidad no es rechazado tan escritura ninguno. Su
objetivo declara *`carries_depth` en vez de una geometría, y *`GET /formats`, *`GET /formats/matrix`
y *`GET /export-targets` llevar el mismo hecho como *`depth`.

- *`depth-tiff` Escribe cada mapa como solo-canal 32-mordió flotador *TIFF del almacenó metros, *NaN donde
  nada estuvo medido.  Es exacto: un *re-la importación almacena los mismos bytes.
- *`kitti-depth` Escribe *KITTI conclusión de profundidad  16-mordió *PNG, la cuenta *`round(metres * 256)` y *`0`
  para ninguna medida, así que un valor vuelve dentro 1/512 *m y valores de flotador exacto están perdidos. Una
  distancia allende *`65535 / 256` *m, o de 1/512 *m o menos, tiene ninguna cuenta pero *`0`, así que  está escrito como
  ninguna medida; *`depth.json` cuentas aquellos píxeles por mapa bajo *`visionset.unrepresentable_pixels`
  y *`format_notes` nombres cuántos mapas aguantan uno. El informe nombra *`depth_precision` en
  *`uncarried`, así que un consentimiento de necesidades de la exportación.
- *`yolo-depth` Es el diseño *Ultralytics' entrenador de profundidad lee, y su objetivo *`yolo26-depth` es el
   apunta listar el *`depth` tarea. Cada mapa es un 2 D poco-*endian *`float32` *NPY del almacenó
  metros, *NaN donde nada estuvo medido, el cual *Ultralytics lee como propio *`0`;  es exacto, así que
  nada pide consentimiento pero las #sello  cae. Un *`data.yaml` nombres los pliegues como *`train`, *`val` y
  *`test` directorios de imagen y la clase sola *`depth`, y no *`<fold>.txt` está escrito, porque
  *Ultralytics lee una lista de ruptura como cuadros sólo. Un cuadro sin mapa está escrito y el entrenador
  *skips lo; *`format_notes` cuentas tales cuadros, y los mapas que aguantan una distancia de 0.001 *m o menos,
  el cual *Ultralytics' pérdida y *metrics cuenta como ninguna medida. Ningún *`max_depth` está escrito, así que su
  *validator distancias de marcadores bajo su *default 100 *m. *Ultralytics' *`DepthDataset` Lee cada mapa
  atrás como el almacenó los metros y su entrenador entrena un *YOLO26 modelo de profundidad una época en la exportación en
  CI ([*`test_ultralytics_roundtrip.py`](../../tests/formats/test_ultralytics_roundtrip.py),
  [*`test_ultralytics_train_smoke.py`](../../tests/formats/test_ultralytics_train_smoke.py)).  Tiene
  no *importer.

Un *pre-procesando la receta lleva cada mapa con su cuadro, más cercano-vecino, a través de cada paso
cuya regla de profundidad dice qué, y cada cual lima escrita, una variante incluida, coge su mapa propio bajo su nombre
propio: *`depth/<fold>/<hash>-aug<k>.<suffix>`. Un paso cuya regla es *`dropped`, *`perspective` o
*`mosaic`, escribe sus variantes sin uno y el informe nombra *`depth`; ve
[mapas de Profundidad a través de un *recipe](preprocessing.md#depth-maps-through-a-recipe).

### El *coco-*panoptic formato

*`coco-panoptic` Escribe COCO *panoptic segmentación, independiente de *`coco`  limas de caso:
*`annotations/panoptic_<fold>.json`, uno *RGB *PNG por cuadro bajo *`annotations/panoptic_<fold>/`
nombró *`<hash>.png`, y los cuadros bajo *`images/<fold>/`. El
[*`coco-panoptic` *importer](import.md#formats) lo lee atrás, como  lee la emisión propia de COCO.

El *JSON lleva *`info` (la etiqueta de la emisión, cita y *hashes, tan *`coco` escribe él), uno *`unspecified`
licencia, *`images` (*ids *`1` arriba por pliegue, en manifestar orden, con *`file_name`, *`width` y
*`height`), *`categories` y *`annotations`, uno por cuadro con su *`image_id`, su *PNG
*`file_name` y *`segments_info`. Cada clase de quién declaró las geometrías incluyen *`mask` o *`polygon`
es una categoría, *ids *`1` arriba en el congelado *schema  orden, tan *`segmentation-png` les numera;
*`supercategory` es el nombre propio de la clase, desde *VisionSet tiene ninguna jerarquía de clase, y *`isthing` es
*`1`, desde *VisionSet tiene ninguna bandera/de material de la cosa y una máscara es uno objeta. Ningún *`color` está escrito.

Cada máscara o el polígono en un cuadro es un segmento, su *id *`1` arriba en el manifestar es orden de las anotaciones del
cuadro, así que dos exportaciones de una liberan acuerda byte para byte. El *PNG controles el segmento de cada
píxel *id como *`R + 256 × G + 65536 × B`, y *`0` (*void) *wherever ningún segmento es, así que un
*unlabelled cuadro  *PNG es todo *void. Cada *`segments_info` la entrada es *`id`, *`category_id`, *`area`
(la cuenta de píxel del segmento), *`bbox` (*`[x, y, width, height]`, el píxel más pequeño-holding de
caja alineada él) y *`iscrowd` *`0`.

*`supported_geometries` Es *`{mask}`: los píxeles de una máscara están escritos exactamente. *`degraded_geometries` Es
*`{polygon}`: un polígono es *rasterized en la medida del cuadro, encendiendo cada píxel cuyo centro
 aguanta. Una caja, una etiqueta y cada otra geometría están caídas. Un *panoptic el mapa da cada píxel un
segmento y, a diferencia de un mapa de clase, mantiene segmentos de una clase aparte, así que nada está fusionado: una ventaja
donde dos máscaras o reclamación de polígonos un píxel **rechaza la exportación**, nombrando la ventaja y ambas
anotaciones, y así que  uno aquello no cubre ningún píxel - un *panoptic controles de segmento al menos un - y una
máscara no la medida de su cuadro. Cada cuadro está comprobado antes de la primera lima está escrita, así que una
negativa deja la salida del escritor vacío. Resolver el *overlap, o exportación a *`coco`, el cual mantiene
*overlapping máscaras. Atributos, confianza y *provenance haber en ninguna parte para ir, tan *`lossy` es cierto.

Qué ha sido comprobado es en el
[verificación *matrix](architecture/backend/formats.md#verification-matrix): *fixtures y viajes
de ronda construyeron en las pruebas. Ningún *panopticapi u otro lector externo está corrido.

### El Pascal *VOC formato

*`voc` Escribe uno XML por imagen bajo *`Annotations/`, los cuadros bajo *`JPEGImages/`, y los
pliegues como **listados** bajo *`ImageSets/Main/<fold>.txt`.

Aquel último un es la diferencia estructural  de su dos *siblings, y  decide el diseño:
***VOC rupturas por listar más que por directorio.** Las raíces de nombres de la lima de un pliegue, y un lector
resuelve cada cual en contra el *`JPEGImages/` - así que cada vidas de imagen en uno directorio plano cualquier
pliegue  es en. Poniéndoles en por-directorios de pliegue, tan *YOLO y COCO , haría cada ruta en
aquellas limas mal.

**Las coordenadas son 1-basados y *inclusive, el cual es qué "Pascal  *VOC" medio.** El original *devkit
índice de anotaciones de 1, y código de evaluación escrito en contra les resta un - *detectron2
*VOC *loader hace exactamente que, con un refrán de comentario por qué. Una caja almacenó tan *`x=8, width=16` portadas
0-basó píxeles 8..23 y está escrito *`<xmin>9</xmin><xmax>24</xmax>`: dieciséis píxeles, contó la
manera el formato les cuenta. Escribiendo los números propios del ámbito a través de sería fuera por uno contra
cada consumidor que asume el *devkit, y fuera por uno es el error  nadie nota.

Las cajas son también **redondeadas *outwards** - *`floor` en el borde cercano, *`ceil` en el lejano un - así que la
caja de entero cubre cada píxel los tactos de caja del flotador. Redondeando a más cercano encogería una caja por hasta
 un píxel en cada lado, el cual importa más para los objetos pequeños un detector es ya peor en.
 Son *clamped a la imagen para la razón *YOLO es es, y una caja cuyas rondas de alcance fuera
todavía coge *`xmax >= xmin`, porque un *inverted la caja da un lector una área negativa más que un
error.

*`lossy = True` Y *`supported_geometries` es *`{bbox}`; *`degraded_geometries` es *`{obb, polygon}`,
cada escrito como su axial-alineado *bounding caja. La razón no es *YOLO es: un *VOC *`<object>`
tiene un conjunto fijo de niños su índice de consumidores por nombre de etiqueta, tan  hay en ninguna parte para poner un
atributo, una confianza o un *provenance - donde COCO puede llevar todo tres precisamente porque *JSON
los lectores ignoran tonos no saben.

Dos valores son constantes  más que medidas, y ambos están dichos fuera de fuertes más que vistió
arriba: *`<depth>3</depth>`, porque *VisionSet récords el ancho y la cota de una ventaja y no su cuenta
de canal mientras *VOC los lectores esperan el elemento; y *`<difficult>0</difficult>` en cada objeto, el cual
importa más de  mira - *VOC  la evaluación *excluye* los objetos marcaron *`1` de ambas la verdad
de tierra y el falso *positives, así que escribiendo un *anywhere silenciosamente cambiaría lo que un marcador significa.

no **hay ninguna remisión-prueba de humo del lector** para este formato, a diferencia del otro dos. *VOC  *devkit es
*MATLAB y cada consumidor de Pitón *parses el XML él, tan  hay no *loader el valor que clava un CI
trabajo a: el documento es el contrato , y las pruebasdelima dorada loafirman tan texto.

### El *LabelMe formato

*`labelme` Escribe uno *LabelMe *JSON documento junto a cada cuadro: *`<hash>.<ext>` y *`<hash>.json`
en la copa de la exportación para una emisión sin una receta de ruptura, y debajo *`<fold>/` para uno con.
El [*`labelme` *importer](import.md#formats) lee cualquier diseño atrás.

Cada documento aguanta cada clave *LabelMe  propio *loader lee, y nada más: *`version` (*`5.5.0`,
el *schema escrito más que una herramienta que escribió él), *`flags` (*`{}`), *`shapes`, *`imagePath` (el nombre de lima del
cuadro, pariente al documento), *`imageData` (*`null`: el cuadro está enlazado, nunca
*embedded), *`imageHeight` y *`imageWidth`. Una caja es un *`rectangle` de su superior-izquierdo e inferior-esquinas
derechas, *`[[x, y], [x + width, y + height]]`, y un polígono un *`polygon` de sus vértices; cada
coordenada está escrita tan almacenada, en píxeles, *unrounded. Una forma  *`flags` es sus valores de
atributo booleanos y su *`description` su atributo de serie *`description` (vacío sin un); *`group_id`
y *`mask` es *`null`.

*`lossy = True` Y *`supported_geometries` es *`{bbox, polygon}`, con nada degradó: *rotated
cajas, *polylines, máscaras, las etiquetas y 3D geometría están caídas e informados, y confianza,
*provenance y cada atributo valora otro que un booleano y *`description` haber en ninguna parte para ir.
Una exportación abre en *LabelMe 7.9.1  lector propio sin reparación; otro *LabelMe las versiones no fueron
probadas.

### El Crear ML formato

*`createml` Escribe la manzana Crea ML  **objeto-anotación** de detección *JSON, y sólo aquello: Crea ML es
otras tareas (carpetas de clasificación, pose de mano, actividad, y tan encima) no es escrito. Cada carpeta
de la exportación es una Crea ML fuente de dato - sus cuadros como *`<hash>.<ext>` junto a uno
*`annotations.json` - en la copa de la exportación para una emisión sin una receta de ruptura, y debajo
*`<fold>/` para uno con. El [*`createml` *importer](import.md#formats) lee cualquier diseño atrás.

La lima es un *JSON variedad con una entrada por cuadro, etiquetado o no:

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

*`x` Y *`y` es el centro de **la caja**, en píxeles del cuadro como almacenado, *`y` creciendo abajo;
*`width` y *`height` es su alcance, escrito como almacenó. *VisionSet Tiendas una caja por su superior-esquina
izquierda, así que el centro es *`x + width / 2` y *`y + height / 2`, redondeado a diez sitios decimales así que
la lima aguanta ningún ruido de flotador como *`12.350000000000001`; el *importer resta a medias el alcance
y redondea la misma manera, así que una caja almacenada con como máximo diez decimales lee atrás exactamente. Una caja que
cruces el borde del cuadro está escrito como  está, centro y todo, nunca *clamped.

*`lossy = True` Y *`supported_geometries` es *`{bbox}`, con nada degradó: polígonos, *rotated
cajas, *polylines, máscaras, las etiquetas y 3D geometría están caídas e informados, y atributos,
confianza y *provenance haber en ninguna parte para ir. La lima graba ninguna medida de cuadro, el cual un lector
toma del cuadro él. La salida estuvo comprobada contra el documentado *schema, no abierto
en Crear ML él, el cual corre sólo en *macOS.

### El formato de Imágenes Abierto

*`open-images` Escribe las **anotaciones de caja** de Imágenes Abiertas, como *V4 a *V7 publicarles, y nada
más de aquel *dataset: ninguna imagen-#sello de nivel, máscaras de segmentación o relaciones visuales. La
exportación aguanta *`class-descriptions-boxable.csv`, uno *`<split>-annotations-bbox.csv` por partido que
cuadros de controles, y los cuadros como *`<split>/<hash>.<ext>`, el contenido *hash siendo el *`ImageID`.
Una emisión sin una receta de ruptura es todo *`train`; con uno, *`val` está escrito *`validation`, Imágenes tan
Abiertas lo nombra. El [*`open-images` *importer](import.md#formats) lo lee atrás.

```text
LabelName,DisplayName
sign,sign
```

```text
ImageID,Source,LabelName,Confidence,XMin,XMax,YMin,YMax,IsOccluded,IsTruncated,IsGroupOf,IsDepiction,IsInside
<hash>,,sign,1,0.25,0.75,0.25,0.75,1,-1,0,-1,-1
```

*VisionSet Aguanta no Imágenes Abiertas MID, tan *`LabelName` y *`DisplayName` es ambos el nombre de la clase.
*`XMin` Y *`XMax` es la caja queda y los bordes derechos dividieron por el cuadro está grabado ancho , *`YMin`
y *`YMax` su superior e inferior dividido por su cota, *`y` creciendo abajo; el borde lejano es primero
redondeado a diez sitios decimales de un píxel y cada fracción escrita como el más corto decimal aquello
lee atrás como el mismo flotador, así que el *importer, redondeando otra vez a diez decimales de un píxel, recupera
una caja almacenada con como máximo diez decimales exactamente. Una caja que cruces el borde de su cuadro está escrito
como  está, con fracciones bajo *`0` o por encima de *`1`, nunca *clamped.

*`Source` Es espacio, porque  nombra qué Google dibujó una caja. *`Confidence` Es la confianza de la #sello,
o *`1` - verdad de tierra - cuándo  tiene ninguno. *`IsOccluded`, *`IsTruncated`, *`IsGroupOf`, *`IsDepiction`
y *`IsInside` es *`1` o *`0` de un atributo booleano de exactamente que nombre, el cual el *importer
también crea, y *`-1`, Imágenes Abiertas' desconocidos, *otherwise.

*`lossy = True` Y *`supported_geometries` es *`{bbox}`, con nada degradó: polígonos, *rotated
cajas, *polylines, máscaras, las etiquetas y 3D geometría están caídas e informados, y cada otro atributo
y el *provenance tiene en ninguna parte para ir. Una prueba lee la exportación con Pitón  *`csv` módulo y
Almohada sólo, por la columna publicada *spec; ninguna herramienta de Imágenes Abierta estuvo corrida en contra lo.

### El *TensorFlow formato de Detección del Objeto

*`tfrecord` Escribe el ***TensorFlow Detección de Objeto *API  *`tf.train.Example` *dataset *schema** - no
un arbitrario *TFRecord, el cual es sólo un envase - sin *TensorFlow o *protobuf: el récord
enmarcando (#periodo, enmascaró *CRC32C de la #periodo, dato, enmascaró *CRC32C del dato) y el *protobuf
formato de cable está escrito a mano. La exportación aguanta *`label_map.pbtxt` y uno *uncompressed
*`<split>.tfrecord` por partido que cuadros de controles, *`train` para una emisión sin una receta de ruptura,
*`train`, *`val` y *`test` con uno. Cada cuadro es uno  récord, escrito si o no  lleva
una caja. El [*`tfrecord` *importer](import.md#formats) lo lee atrás, y también lee *GZIP-comprimido
y *sharded limas récord.

```text
item {
  id: 1
  name: "sign"
}
```

El mapa de #sello  *ids es *`1` arriba en clase-orden de nombre, así que las mismas clases siempre cogen el mismo
*ids; *`0` es el de fondo el *API reservas. Las características de cada récord son:

| Valor | de | Tipo de la característica |
| --- | --- | --- |
| *`image/encoded` | bytes | los bytes propios del cuadro, *JPEG o *PNG |
| *`image/format` | bytes | *`jpeg` o *`png` |
| *`image/filename` | bytes | *`<hash>.<ext>` |
| *`image/source_id` | bytes | el contenido *hash |
| *`image/height`, *`image/width` | *int64 | la medida grabada |
| *`image/object/bbox/xmin`, *`xmax`, *`ymin`, *`ymax` | flotador | por cajas, sus bordes dividieron por el ancho o cota |
| *`image/object/class/text` | bytes | por cajas, el nombre de clase |
| *`image/object/class/label` | *int64 | por cajas, la #sello de la clase-mapa *id |
| *`image/object/difficult`, *`truncated`, *`is_crowd` | *int64 | por cajas, *`1` o *`0`, sólo cuándo una caja del cuadro lleva un atributo booleano de aquel nombre |

Una caja es *clamped a su cuadro, como el *API espera fracciones en *`[0, 1]`; su borde lejano es primero
redondeado a tres sitios decimales de un píxel. Las fracciones son *float32, así que el *importer rondas cada
esquina atrás a tres decimales de un píxel: una caja cuyas esquinas llevan como máximo tres decimales lee
atrás exactamente en un cuadro hasta 16,384 píxeles un lado, y cualquiera otro dentro a medias un milésimo de un
píxel más la medida encima 2^25. Una caja con un atributo de bandera ausente está escrito *`0` junto a uno aquello
lo tiene, y lee atrás *`false`.

*`lossy = True` Y *`supported_geometries` es *`{bbox}`, con nada degradó: polígonos, *rotated
cajas, *polylines, máscaras, las etiquetas y 3D geometría están caídas e informados, y confianza, cada otro
atributo y el *provenance tiene en ninguna parte para ir. Máscaras de caso y *keypoints es intencionadamente no
escrito en esta versión. Un *WebP el cuadro rechaza la exportación, porque el *API descodifica *JPEG y *PNG.
Una prueba descodifica la exportación con su propio *TFRecord y *protobuf *parser, por los nombres de característica publicados;
ningún *TensorFlow estuvo corrido en contra lo.

### El formato de clasificación

El formato instalado cuyo contenido *es* etiquetas , y el único uno aquello no les cae.
 Escribe los cuadros la manera *YOLO  - *`images/<fold>/<content-hash>.<ext>` - plus dos limas en
la raíz: *`labels.csv`, y *`classes.txt` nombrando el espacio de #sello.

*`labels.csv` Tiene tres columnas, *`image,fold,class`, y **uno rema por anotación de etiqueta**. Una imagen
que lleva tres etiquetas parece tres tiempo, debajo una ruta, una vez por etiqueta; sus bytes están escritos una vez.
El *kernel aplica no *`(asset, class)` unicidad para una etiqueta de clasificación, así que dos anotaciones de
la misma clase encima un producto de imagen dos filas idénticas - la cuenta sigue las anotaciones exactamente,
duplica incluido, más que *deduplicating una #sello espacía este formato no posee. El obvio
alternativo - una carpeta por clase, el cual es lo que  la mayoría de utillajede#sello sola lee - no puede expresar cualquiera
de este: un *multi-*tagged la imagen tendría que ser copiada a cada directorio de clase, plegando los bytes
y haciendo un cuadro parece varios ejemplos. También discreparía con el *pre-informe
de exportación, el cual cuenta anotaciones más que imágenes. Aquel diseñode#sello sola es un formato separado ,
[*`classification-dir`](#the-classification-dir-format), el cual escribe una etiqueta por cuadro e informa
el resto.

*`image` Es relativo a la raíz de exportación, así que el directorio es movible a una máquina de formación y todavía
resuelve. *`fold` Es derivable de aquella ruta y está escrito en todo caso, así que una lectura de consumidor una ruptura
filtra una columna en vez de *parsing una ruta. La lima está escrita a través de Pitón  *`csv` módulo, no
por unir series: un nombre de clase está normalizado pero no *otherwise restringido, y uno aguantando una
coma movería cada columna más tardía de una mano-fila construida mientras todavía *parsing.

*`classes.txt` Es cada *etiqueta-clase* capaz la emisión declara, uno por línea, en el *authored
*schema orden, incluyendo clases nada estuvo etiquetado con. Filtrando a etiqueta-las clases capaces es una
salida real  de *YOLO y COCO, el cual ambos nombre cada clase declarada *unfiltered - listando un
*bbox-la clase única aquí dejaría un entrenador destina una salida para una clase este formato puede nunca *emit.
Así que este formato sigue *YOLO  índice de clase en el *de-el-*schema-no-el-datos* a medias de su que derivan
regla la lista del presente de anotaciones es qué silenciosamente cambia él entre dos emisiones de
una proyectan - y *departs en el *cada-clase-coge-un-mitad* de #hueco, el cual es el medio aquello mantiene un establo
de índice de la línea. Un aditivo *schema cambio que añade *`classification_tag` a una clase de existir por tanto
puede insertar un nombre *mid-vocabulario y mover cada línea más tardía a través de dos emisiones de una
proyectan. *`labels.csv` Nombres una clase por serie, nunca por índice, así que orden de línea no es separar del contrato de este
formato - un consumidor que quiere una #sello de entero estable construye su nombre propio-a-mapa de índice de
*`classes.txt` y no puede asumir aquellos controles de mapa a través de emisiones.

*`lossy = True`, porque una fila es una ruta  y un nombre de clase - atributos, confianza, *provenance y
la anotación  *id tiene en ninguna parte para ir. *`supported_geometries` Es *`{classification_tag}` y
*`degraded_geometries` es **vacío**: una caja no es reducida a una imagen-etiqueta de nivel. Tres cajas de una
clase encima una imagen  *emit tres filas idénticas, y un informe que les cuenta sería veraz
sobre una lima que no es. Cajas, polígonos y *polylines está caído, y el informe de compatibilidad
les nombra por clase con una cuenta antes de que cualquier cosa está escrita.

Una ventaja sin etiquetas coge sus bytes y ninguna fila.  hay no por-lima de imagen para dejar vacío aquí, así que
ausencia de *`labels.csv` es la ortografía disponible única y él es el sincero un.

### La clasificación-*dir formato

*`classification-dir` Escribe la clasede#sello sola convencional-diseño de directorio,
*`<fold>/<class>/<content-hash>.<ext>`, con los pliegues *`train`, *`val` y *`test` la ruptura de la emisión
asigna (todo en *`train` sin una receta).  Es independiente de
[*`classification`](#the-classification-format), cuyo *multi-etiquetar *CSV lo tampoco lee ni cambios,
y el [*`classification-dir` *importer](import.md#formats) lo lee atrás.

Cada clase que declara una etiqueta de clasificación coge un directorio  bajo cada pliegue un cuadro está escrito
a, si o
no cualquier cosa era *tagged con él, así que un *loader que clases de números por nombre de directorio ordenado - tan
*`torchvision.datasets.ImageFolder`  - números les igual en cada pliegue, y una clase vacía está
mantenida como un directorio vacío. *`ImageFolder` Residuos un directorio de clase que aguanta ningún cuadro a no ser que  está
dado *`allow_empty=True`. Una clase que no puede llevar una etiqueta coge ningún directorio .

Cada cuadro está escrito una vez, como su almacenó bytes, nunca copiados a un segundo directorio de clase. El
formato declara *`single_tag`: un cuadro con varias etiquetas está escrito bajo el primer de ellos por
nombre de clase, y el [*report](#what-a-format-can-carry-and-what-this-release-actually-holds) cuentas
el otros cayeron; un cuadro sin la etiqueta no es escrita y está contado en *`untagged_assets`.
*`lossy = True`, tan tampoco pasa sin *`allow_lossy`, y cajas, cada otra geometría,
atributos, confianza y *provenance está caído también.

Un nombre de clase tiene que ser uno  nombre de directorio portátil: la exportación está rechazada para un nombre que no es
*NFC-normalizado, aguanta un carácter de control, un *`/` o un *`\`, inicios con un punto o tiene rodear
*whitespace, y para dos nombres iguales ignorando caso, el cual un caso-insensible *filesystem aguantaría
como un directorio.

### Los formatos de camino

Cinco *plugins - *`tusimple`, *`curvelanes`, *`bdd100k-lane`, *`culane`, *`openlane-2d` - sobre el
*`polyline` geometría #223 añadió.  Son el puerto  del *workload *VisionSet  el predecesor
de hecho corrió, y  son lo que  marcas un camino *dataset un primer-producto de clase de esta herramienta más que
 una cosa  escribes un guión para.

Todo cinco declara *`lossy = True`. Una lima de camino tiene campos para un *camino*, y ninguno de ellos ha
*anywhere para poner los atributos arbitrarios de una anotación, su confianza, su *provenance o su *id.
Cuatro de ellos escriben los vértices  estuvieron dados, tan *`polyline` es en *`supported_geometries`;
***TuSimple  no**, porque su formato de lima es "el X  dónde el camino cruza cada cual de estas
filas", así que un camino entra tan vértices y sale tan muestras en una verja fija. Aquello es el tercer
estatal - llevado, pero reducido - y  es por qué *`tusimple` declara *`polyline` bajo
*`degraded_geometries` mientras el otro cuatro  no.

Un *polyline es por-vértice *`visibility` logra **sólo *`openlane-2d`**, el formato de camino con un
por-#hueco de punto. *OpenLane  la bandera es binaria, tan *`visible` escribe *`1`, *`occluded` escribe *`0`, y
*`unlabeled` escribe *`1` - tan hace un camino sin visibilidad grabó en absoluto, porque *OpenLane tiene no
"desconocido" y un *unjudged el vértice es ninguna reclamación  que cualquier cosa lo escondió. Aquel *`1` lee atrás tan visible,
un juicio nadie hizo, así que un *`unlabeled` el vértice está informado en *`uncarried` como
*`unjudged_vertices` y consentimiento de necesidades, y una emisión que aguanta un camino sin visibilidad coge un
*`format_notes` la frase que dice cada punto de él está escrito visible. El otros cuatro tienen no
por-campo de vértice y caerlo, informado como *`vertex_visibility`. *`openlane-2d` Es también
el formato de camino con un *importer, el cual lee *`0` atrás tan *occluded y *`1` como visible; ve
[*import](import.md#formats).

*`openlane-2d` Escribe río arriba *OpenLane  diseño, el su 2D evaluación lee: *`uv` como
*`[[u...], [v...]]`, *`category` un río arriba entero de categoría, *`attribute` el camino queda-a-#puesto
derecha (*`1` a *`4` de *`position_role`, más *`0`) y un flotador *`visibility` por punto. Una clase
nombrada después de un río arriba categoría (*`white-dash`, *`left-curbside`, *`category-<n>`, ...) Escribe que
categoría, así que un camino importado lo mantiene; cualquiera otro camino toma su categoría de moda y color,
y bordes de carretera toman el *curbside categorías *`20` y *`21` en izquierdos-a-orden derecho. Cada secuencia
de imagen la emisión aguanta un camino en está escrito como *`labels/<fold>/segment-<source-id>/`, cada marco
nombrado por su *timestamp en *OpenLane  10 *ns unidades, con los cuadros de emparejar bajo *`images/`; un
partido que cortes una secuencia escribe su parte de él debajo cada pliegue. Un camino una pista observa lleva que el entero de la pista *`track_id`: su importó *id cuándo aquello es un
enterononegativo , *otherwise el próximo libre uno en su segmento. Un camino ninguna pista observa lleva
*`null`, porque una identidad nunca es inventó; un *untracked el camino está escrito una vez, en la primera
#puesto que aguanta su ventaja, así que un marco cuyos bytes repiten otro es no repite sus #sello.
*OpenLane Nombres los marcos de un segmento por su *timestamp, así que una secuencia con un marco de desconocido cronometrando,
o dos marcos de uno *timestamp, está escrito como marcos solos en cambio, cada *`track_id` *`null`, y
sus pistas no sobreviven la exportación; el informe nombra *`tracks` y *`sequences` en *`uncarried`
para tal emisión, como  nombra *`sequences` para una secuencia que aguanta ningún camino. Cada otra imagen es *`labels/<fold>/<hash>.json`. Ningún *`xyz` está escrito, y *`intrinsic`
y *`extrinsic` es *`null` porque *VisionSet récords ninguna calibración.

El vocabulario de camino es una convención  encima nombres de atributo - *`style`, *`color`, *`position_role`, cada cual
un *`select` - definido en *`visionset/formats/lanes/_core.py` y no en el *kernel, porque el
ámbito no sabe lo que una carretera es y las mismas pistas de vía de #sello de geometría. Un atributo
desaparecido resuelve a *`other` más que rechazar, y *`position_role` caídas atrás al nombre
de clase, así que un *schema cuyas clases *son* las #puesto de carretera  necesita ningún atributo en absoluto. Ve
[*`src/visionset/formats/lanes/README.md`](../../src/visionset/formats/lanes/README.md).

Dos de los cinco residuos más que inventar: *TuSimple no escribirá un camino cuyos puntos no son
ordenados por ascendentes *Y - su muestreo de fila no tiene ningún significado para una ruta que pliega atrás, *anywhere
a lo largo de él - y *CULane no escribirá dos caminos que alegan el mismo uno de sus cuatro #hueco de máscara.
Igual consecutivo *Y pases *TuSimple  control, y un aterrizaje de fila en #un paso tan plano toma el X de
su primer punto. *CULane Escribe cada vértice redondeó a píxeles enteros, y pinta caminos únicos cuya
#puesto es una  de sus cuatro #hueco a la máscara; cualquiera otro camino es en *`.lines.txt` sólo. Ambos nombre la ventaja, y
ambos son igual *`ExportSourceUnreadable` el *YOLO el exportador cria para una clase el *schema no
declara. La negativa viene después del escritor ha empezado, tan a través de *`ReleaseService.export` el
destino está restaurado a qué  era (ve [El destino es la visita  *](#the-destination-is-the-callers)).

**El *YOLO dialectos, COCO y *VOC lleva no *polyline en absoluto**, y aquello está comprobado más que
asumido (*`test_the_general_formats_declare_polyline_truthfully`). *`yolov5-yaml` Y *`voc` reducir un
*polígono* a su *bounding caja, el cual es *defensible porque un polígono encierra una área una caja
aproxima; una ruta abierta encierra nada, así que una caja ronda dibujada  sería una invención .
*`ultralytics` Escribe un polígono como sus vértices - su presencia es qué selecciona el *`segment` diseño,
y su *`degraded_geometries` es vacío - pero tiene ninguna fila para una ruta abierta tampoco. COCO
*`segmentation` es una red cerrada y él tiene no abierto-la ruta primitiva. Todo cuatro por tanto informar un
*polyline clase como **caído**, y sus limas de #sello no contienen ningún rastro de uno.

### El *KITTI formato

*`kitti` Escribe el punto de una emisión-escáners de nube como *KITTI 3D objeto rupturas de detección, uno por pliegue:
*`<fold>/velodyne/<content-hash>.bin`, *`<fold>/label_2/<content-hash>.txt` y
*`<fold>/calib/<content-hash>.txt`, el diseño el [*`kitti` *importer](import.md#formats) lee
atrás.  Declara *`supported_modalities` *`{point_cloud}` y *`supported_geometries`
*`{cuboid_3d}`, así que las imágenes de una emisión son informó cuenta pasada por, y un *`polyline_3d` o una
etiqueta de clasificación en un escáner es informó clase pasada por. *`lossy = True`: Atributos, *provenance
y *ids haber en ninguna parte para ir. Una confianza está escrita como la 16.ª columna, *KITTI  marcador.

**Las cajas son en un marco de cámara canónico, no el sensor es.** Un *cuboid está almacenado en su escáner está
declarado marco , un *`label_2` la caja es en un marco de cámara rectificado, y una emisión aguanta ninguna calibración
de cámara para un escáner (ve [la decisión *record](architecture/decisions/three-dimensional-labels-are-calibrated-image-labels.md)).
Así que cada caja está convertida con uno calibración fija, y que la calibración está escrita junto a cada
marco: *`Tr_velo_to_cam` es *KITTI  intercambio axial nominal sin offset (*`x_cam = -y_lidar`,
*`y_cam = -z_lidar`, *`z_cam = x_lidar`) y *`R0_rect` es la identidad. El centro pasa por
*`h / 2` hasta abajo cara, la medida *`(l, w, h)` acaece *`h w l`, y
*`rotation_y = -yaw - pi/2`, envuelto a *`[-pi, pi]`; *`alpha` es *`rotation_y` menos el ángulo del
 rayo a la caja, *`atan2(x, z)`. Las cajas están de acuerdo con la calibración que barcos junto a ellos,
e importando la exportación regresa las mismas cajas dentro 2 *micrometres (*`y` y *`h` es cada cual escrito
al *micrometre y el *importer *recomputes el centro de ambos), pero no son en el marco de cámara del
aparejo original, y proyectándoles a las imágenes originales les colocarían erróneamente.
Unas estancias de ángulo escritas dentro de *`[-pi, pi]` después de redondear: *`pi` él está escrito *`3.141592`.
no hay ninguna imagen, así que *`P0` a *`P3` es *`[I | 0]`, *`Tr_imu_to_velo` es la identidad, la 2D caja es
ceros , el truncamiento es *`0` y la oclusión es *`3`, *KITTI  desconocido.

**La calibración es un *placeholder, y un campo-de-cosecha de vista tiene que ser girada fuera.** Un *KITTI o
*nuScenes la importación no mantiene la calibración de cámara de la fuente, así que ninguna emisión tiene uno para llevar,
y el [formato *matrix](architecture/backend/formats.md) notas el *placeholder en el *`kitti`
fila de exportación. Las cajas y los puntos están de acuerdo con el escritos *`R0_rect` y *`Tr_velo_to_cam`, pero
*`P2 = [I | 0]` es ningún cámara: un *loader aquello mantiene sólo los puntos que proyectan a la imagen, con
*`u >= 0`, *`v >= 0` y profundidad positiva a través de *`P2`, mantiene sólo aquellos adelante de, derecho de y bajo
el *lidar, y cae el resto de cada escáner. Turno que cosecha fuera; en *OpenPCDet  *KITTI *dataset
*config  es *`FOV_POINTS_ONLY: False`. La exportación es también no una gota-en *KITTI árbol: los marcos están
nombrados por contentar *hash en por-carpetas de pliegue sin *`ImageSets/*.txt` y no *`image_2`, así que un
*OpenPCDet-moda *loader necesidades un adaptador, y un *nuScenes-*sourced la exportación tiene el mismo diseño.

**Un *`.bin` es en el *lidar  delantero-izquierdo-arriba de hachas.** Un escáner en *`lidar_flu` está escrito como almacenó;
uno en *`lidar_rfu` o *`camera_rdf` está girado a *`lidar_flu`, puntos y cajas igualmente, por la permutación
axial su marco declara, el cual mantiene cada *cuboid  *yaw. Las coordenadas están escritas en las unidades propias del
escáner, el cual *KITTI lee tan metros. Cada punto es *float32 *`x, y, z, intensity`, descodificado
del almacenado *PCD, cuyos campos están leídos por nombre y cualquier tipo numérico: un escáner importado de *KITTI
está escrito byte posterior para byte. La intensidad está escrita tan almacenada, no normalizado: *KITTI  la
reflectancia propia es 0 a 1, mientras un escáner importado de *nuScenes lleva 0 a 255. Un punto con una
coordenadanofinita queda fuera, y un desaparecido o intensidadnofinita está escrita como *`0`. Tres clases de escáner están rechazadas por ventaja con
*`ExportSourceUnreadable` más que escrito erróneamente: un escáner de CHAPA, un *LZF-comprimido
(*`binary_compressed`) *PCD, y un escáner cuyas coordenadas están almacenadas más anchas que *float32 y mentira 8192
o más del origen, como el escáner georreferenciado es hacer, el cual un *float32 *`.bin`  ronda.

Un nombre de clase es *KITTI  primer *token, tan *whitespace interior uno está escrito como *`_`; dos clase nombra
que acaecería uno *token residuos la exportación, y tan hace una clase escrita *`DontCare`, el cual *KITTI
los lectores tratan como región para ignorar y el *importer gotas. Un *pre-procesando la receta está rechazada para este formato,
porque  transforma imágenes.

### El *MOTChallenge formato

*`mot` Escribe una emisión está seguida boxea tan *MOTChallenge (*MOT16/17/20) secuencias, uno por fuente una
pista liberada observa: *`<source-id>/seqinfo.ini`, cada marco los controles de emisión de aquella fuente,
observado o no, como *`<source-id>/img1/<frame:06d><ext>`, y *`<source-id>/gt/gt.txt` con
*`<source-id>/gt/labels.txt`, el diseño el [*`mot` *importer](import.md#formats) lee atrás. Marco
*`n` es la ocurrencia en colocar *`n - 1`, tan sólo una #puesto la emisión no aguanta ningún marco para es un
vacío en *`img1/`, y los marcos después de que  mantiene sus números; *`seqLength` carreras a la última #puesto
aguantada. Una fuente de vídeo no es listada en el manifestar, y una emisión publicada antes de que versión 9
listas ninguna fuente en absoluto, tan para un clip, o cualquier secuencia de tal emisión, sólo el observó los marcos
están escritos. Una fila es
*`frame,id,bb_left,bb_top,bb_width,bb_height,conf,class,visibility`: la caja en píxeles como almacenados,
*`conf` *`1` para una #sello sin confianza y su confianza *otherwise, *`class` la clase  1-#puesto
basada en la emisión  *schema, el cual *`labels.txt` listas en aquel orden, y visibilidad *`-1`
(desconocido). Una pista de quién importado *id es un entero positivo escrito sin los ceros principales lo mantiene;
cada otra pista está numerada después del más grande tal *id en su secuencia, en manifestar orden, así que #ninguno
dos pistas de una secuencia comparten un *id y *ids nunca secuencias de cruz.

El manifestar lleva ningún nombre de secuencia y ninguna tasa de marco, así que una secuencia está nombrada por su fuente *id
y *`frameRate` es la última #puesto escrita sobre su *timestamp, redondeado a seis decimales: un
importado *MOT la secuencia o un clip da su tasa propia atrás, y cronometrando que no fue uniforme mantiene sus
números de marco y pierde su espaciando. Una secuencia de quién cronometrando es desconocido (*`null`, como *CVAT la tarea es
es) está rechazado con *`ExportSourceUnreadable` nombrando el primer tal marco, y tan, con otro
mensaje, es uno cuyos marcos después del primero es todo en *timestamp *`0`, o cuyos marcos difieren en
medida de píxel o tipo de imagen, porque *`seqinfo.ini` tiene uno de cada.  Declara *`supported_geometries` *`{bbox}` y *`tracked_only`, así que una
caja ninguna pista observa es informó caído (ve
[caído no es *degraded](#dropped-is-not-degraded-and-one-word-for-both-was-a-lie)); un marco cuyas
#sello son todo *untracked es todavía escrito cuándo su fuente está listada, sin ellos.
*`lossy = True`: Atributos, *provenance, el nombre de la fuente y una confianza de exactamente *`0` o *`1`
haber en ninguna parte para ir (*`0` lee atrás como una entrada ignorada, *`1` tan verdad de tierra). La
receta de ruptura de la emisión no es aplicado, porque una secuencia no es atajar pliegues, y aumentó las variantes no observan ninguna
pista y no es escrito. *MOTS, cuyas filas son máscaras de caso , no es escrito.

#### De las cajas dibujadas sin una pista

Una caja dibujada a mano, o escrito por un *pre-etiquetar corrido, es una anotación normal. Hasta una pista
lo observa, *`track list` asoma nada para su fuente, un *YOLO o COCO exportación escribe él sin
identidad, y *`mot` lo cae. Nada enlaza cajas a pistas en su propios: una persona  él, marco
por marco, en un trabajo que todavía puede escribir los marcos
([cómo una pista observa *annotations](annotations.md#a-track-observes-annotations-an-annotation-knows-nothing-of-tracks)).
*`track propose` No enlaza las cajas ya dibujadas. Una carrera de seguir parones antes del primer marco
que lleva cualquier #sello ([siguiendo a través de un *sequence](inference.md#tracking-through-a-sequence)),
tan sobre un clip *labeled de su primer marco  propone nada:

```text
$ visionset track propose "$JOB" --connection multi --source "$SOURCE" --start 0 --end 5
…
Proposed 0 track(s) over 0 occurrence(s); 0 detection(s) in no proposed track. Stopped before position 0 (annotated). Nothing written.
```

Este paseo-a través de toma un clip cuyo trabajo abierto aguanta dos coches y una furgoneta dibujada en los primeros marcos,
y uno más automovilístico nadie seguirá. *`tests/formats/test_mot_from_existing_boxes.py` Carreras las mismas
órdenes. Primero encontrar la ocurrencia de cada marco y la caja de cada objeto. *`annotation list` Huellas *ids
sólo; *`--json` da la geometría de cada caja, el cual dice dos cajas de una clase aparte:

```text
$ visionset track occurrences --source "$SOURCE"
ID                                    POSITION  TIMESTAMP  ASSET
43ce8eab-2029-4216-9fb0-8381aa768150  0         0          278e78a8-9b08-48e6-82ac-5055c1a7fc5e
130299b9-e890-488d-b933-55ec71e0b07b  1         0.1        4d03206c-c5f9-497e-8fba-ea1e09a9b433
aba44e77-eac2-4fc3-9b5a-7784aec45b30  2         0.2        6c93d740-eaf8-447a-89a1-8dac04397d97
…
$ visionset annotation list "$JOB" 278e78a8-9b08-48e6-82ac-5055c1a7fc5e --json
```

Entonces empezar uno sigue por objeto en su primera caja, y observar la caja de aquel objeto en cada marco
más tardío. *`track start` Crea la pista con la clase de la caja y observa la caja, en uno escribe:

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

*`track start --json` Huellas la pista como *JSON, con su *`id`, para un guión. *`track show TRACK`
Listas las observaciones. Una caja de otra clase está rechazada (*`TRACK_CLASS_MISMATCH`), y así que es uno
en la ventaja de otro marco (*`ANNOTATION_NOT_AT_OCCURRENCE`). Una caja está observada una vez: dónde dos
#puesto son una ventaja , porque los marcos' los bytes son idénticos, el objeto necesita una caja para cada
#puesto (*`ANNOTATION_ALREADY_OBSERVED`). Una caja en un *`pre_labeled` el marco está rechazado con
*`ASSET_NOT_JUDGED`, porque nadie lo ha juzgado. Editar el marco, lo marca *`annotated`, o confirmar
cada *pre-*labeled marco del trabajo con *`job confirm-pre-labeled "$JOB"`, entonces observarlo. La caja
mantiene su *`model` *provenance.

Llegada el lote, publica, y comprobar la exportación antes de escribirlo:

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

Cada objeto mantiene uno *id en cada marco, y los dos coches tienen dos *ids. *Ids Es los enteros numeraron
por secuencia y por exportación, en manifestar orden, no almacenó valores, así que una selección de clase que hojas
una pista fuera puede *renumber el resto. El *untracked el coche no es escrito, y las cuentas de informe él en
*`excluded_annotations`. *`mot` Pide *`--allow-lossy` en cada exportación en todo caso, porque atributos,
*provenance y el nombre de una fuente ha en ninguna parte para ir. Una fuente de vídeo escribe sólo su observado enmarca a
*`img1/`, así que una #puesto ninguna pista observa es un vacío en los números de marco.

La misma emisión exportaciones quietas a *YOLO como clase y boxear sólo, sin *id columna. Su informe nombra
*`tracks` en *`uncarried`, de modo que la exportación también necesita *`--allow-lossy`. *`cvat-video` Lleva las pistas
también. Un [clase *selection](#class-selection) mantiene sólo el seleccionó clases' pistas y cajas, y
no consiente a cualquier otra pérdida.

**Cuándo el lote es ya completo,** sus trabajos toman ningún más escribe, tan *`track start` allí está
rechazado con *`BATCH_NOT_IN_ANNOTATION`. Enlace las cajas en un
[corrección *batch](batches.md#corrections-open-on-the-labels-that-are-already-there) sobre los mismos
 marcos, entonces publicar otra vez:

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

*`Promoted 0 asset(s)` Está esperado. Los marcos y las cajas son ya en el *dataset, y una emisión
lee las pistas que observa las cajas  copia, tan *`v2` lleva las pistas. *`v1` Es inmutable.
Todavía rechaza un *`mot` exportación, porque ninguna pista observa cualquiera de sus cajas, y la negativa dice tan.

### El *CVAT formatos de XML

Dos formatos escriben *CVAT  XML 1.1, uno por dialecto, y el [*`cvat-images` y *`cvat-video`
*importers](import.md#formats) leído cada cual atrás. Tampoco es un genérico "*CVAT XML": cada cual escribe sólo su
dialecto propio. Ambos escriben coordenadas en píxeles como almacenados, en precisión llena más que *CVAT  dos
decimales, una caja como *`xtl = x`, *`xbr = x + width`, y polígono y *polyline *`points` como
*`x,y;x,y;...`. *`<meta><task>` Nombres las clases de la emisión en *schema orden, cada #sello  *`<type>` el
*CVAT nombre de su una geometría (*`rectangle`, *`polygon`, *`polyline`, *`tag`) o *`any` cuándo  declara
muchos, y sus definiciones de atributo: un *`string` atributo como *`text`, *`number` tan *`number` sin
gama, *`boolean` como *`checkbox` y *`select` tan *`select` con sus opciones. Los valores de atributo de una forma
están escritos como *`<attribute name>` niños, un booleanos como *`true` o *`false`. *Provenance Sobrevive sólo
tan *CVAT  *`source`: *`human` como *`manual`, *`model` como *`auto` y *`import` como *`file`. Cada forma es
*`occluded="0"` y *`z_order="0"`. Un *rotated caja (*`obb`) es un *`<box>` de su ancho y cota
sobre su centro, *`xtl = cx - width / 2` y *`ybr = cy + height / 2`, y un *`rotation` de su ángulo
en grados en *`[0, 360)`, en el sentido de las agujas del reloj encima pantalla como *CVAT turnos una caja (ve
[*import](import.md#formats)); un *rotated caja en ángulo 0 escribe no *`rotation`, como *CVAT , así que
 lee atrás como un axial-caja alineada. Leído atrás por el *importer, un *rotated la caja mantiene su centro y
medida para flotar que redondea y su ángulo dentro de *`1e-9` *radians, porque  está escrito en precisión
llena; *CVAT él redondea *`rotation` y coordenadas a dos decimales, así que una caja *re-salvado por
*CVAT movimientos por hasta *`0.005` grados y *`0.005` píxeles. Un nombre o el valor que aguanta un carácter de control XML 1.0 no puede llevar
residuos la exportación con *`ExportSourceUnreadable` antes de que cualquier cosa está escrita. Ambos declaran *`lossy = True`: confianza, un *polyline es por-visibilidad
de vértice y el modelo detrás de una #sello ha en ninguna parte para ir.

*`cvat-images` Escribe *`annotations.xml` y los cuadros bajo *`images/`, nombrados por contentar *hash, como
*CVAT para imágenes 1.1: uno *`<image>` por ventaja con su *`id` en manifestar orden, su *`name`, *`width`
y *`height`, y un *`subset` aquello es su pliegue  bajo la receta de ruptura de la emisión o *`default` sin
uno.  Escribe cajas, *rotated cajas, polígonos, *polylines y etiquetas de clasificación (*`<tag>`) totalidad,
así que su *`supported_geometries` es aquellos cinco y nada está degradado.

*`cvat-video` Escribe *CVAT para vídeo 1.1, una tarea por fuente una pista liberada observa:
*`<source-id>/annotations.xml` y cada marco los controles de emisión de aquella fuente, observado o no, como
*`<source-id>/images/frame_<position:06d><ext>`. *`<size>` Carreras a la última #puesto aguantada, y
*`<original_size>` es los marcos' una medida; marcos de dos medidas o dos tipos de imagen rechazan la
exportación, comprobado para cada tarea antes de cualquier está escrito. Sólo una #puesto la emisión no aguanta ningún marco
para falta - un la fuente nunca aguantada, o cuya ventaja el *dataset no contiene. El
*importer, el cual marcos de tonos por nombre, lee tal tarea atrás, pero *CVAT, el cual numera los cuadros de
una tarea en orden ordenado, movería cada marco después de aquel vacío; una fuente liberó entera tiene
ninguno. Una fuente de vídeo no es listada en el manifestar, y una emisión publicada antes de que versión 9 listas
ninguna fuente en absoluto, tan para un clip, o cualquier secuencia de tal emisión, sólo el observó los marcos están
escritos. Definiciones de atributo están escritas
*`mutable="True"`, porque un valor puede cambiar de enmarcar para enmarcar. Una pista de quién importado *id es un enterononegativo escrito sin los ceros principales lo
mantiene, y cada otro está numerado después del más grande tal *id en su tarea. Cada observación es una forma
en *`keyframe="1" outside="0"`; dónde una pista no continúa al marco próximo, un
*`outside="1"` *keyframe sigue, porque *CVAT *otherwise lleva una pista a través de un vacío y al fin de la
tarea. Un *CVAT la pista aguanta un elemento de forma, así que una pista que observa dos residuos la exportación; una
caja y un *rotated la caja es #ambos  un *`<box>` y puede compartir una pista.
 Declara *`{bbox, obb, polygon, polyline}` y *`tracked_only`, así que una #sello ninguna pista observa, y cada etiqueta,
es informó caído. La receta de ruptura no es aplicada, y aumentó las variantes no observan ninguna pista.

### El destino es la visita  es

*`ReleaseService.export` Controles *`dest` antes de que cualquier cosa está escrita, así que cada superficie rechaza las mismas
 rutas con los mismos códigos:

- lo Tiene que ser **absoluto** - un relativo o *`~` la ruta es *`EXPORT_DESTINATION_REFUSED`. El CLI
  resuelve *`--out` contra su directorio laborable primero; *MCP pases *`dest` tan dados;
- lo tiene que ser **fuera del *workspace** - el *workspace raíz, cualquier cosa debajo lo, y cualquier directorio
  que contiene  está rechazado, así que una exportación tampoco puede escribir junto a *`visionset.db` y *`blobs/`
  ni andarles cuándo contando. Las rutas están comparadas por identidad de lima, así que una ortografía diferente del
   mismo directorio en un caso-sistema de lima insensible está rechazado también. Sólo el trabajo de exportación de
  la superficie de RESTO, pasando *`owned_by_workspace`, escribe dentro del *workspace - bajo su propio
  *`exports/`, el cual  construye en un *temp *sibling e intercambios en;
- una **lima**, o un directorio que no puede ser creado o leído, es *`EXPORT_DESTINATION_REFUSED`
  nombrando la razón del sistema operativo;
- un directorio que **ya aguanta las limas** es *`EXPORT_DESTINATION_NOT_EMPTY` a no ser que la visita
  pasa *`allow_non_empty` (*`--allow-non-empty` en el CLI; *MCP  *envelope lleva
  *`retry_with: "allow_non_empty"`). Dos exportaciones en un directorio  *otherwise mezcla - una emisión
  de ruptura  *`val`/*`test` limas junto a un *unsplit uno es *`train` - bajo un informe que nombra sólo el
  segundo;
- un directorio **otra exportación está escribiendo a** - o un interior o alrededor él - es
  *`EXPORT_DESTINATION_REFUSED`, y la exportación rechazada escribe nada. Una vez que la exportación ha escrito
  una lima, el controldedirectorio vacío por encima de respuestas primero con *`EXPORT_DESTINATION_NOT_EMPTY`, y un
  *retry con *`allow_non_empty` entonces cumple *`EXPORT_DESTINATION_REFUSED` hasta los otros regresos
  de exportación. Una vez el destino está comprobado, *`ReleaseService.export` lo crea si perdiendo y
  reservas él para la carrera entera, con una cerradura aconsejable (*`flock`) en el directorio él, y un
  compartido uno en cada directorio encima lo, tan *nested conflicto de destinos y *sibling unos  no.
  La cerradura nombra el directorio, no una ortografía de su ruta.  Aguanta entre dos exportaciones en una procesan, o dos procesos, cualquier
  superficie o *workspace les empezó. El sistema operativo lo cae cuándo sus salidas de titular o es
  asesinado, así que un accidente deja no *stale reserva, y nada está escrito a o junto al
  directorio para aguantarlo. El *emptiness el control está hecho otra vez bajo la reserva, así que una exportación
  que acabado en entre está visto. Las complexiones de trabajo de exportación de RESTO a su propios *`.tmp-` directorio, así que
Sus carreras nunca cumplen la cerradura.

Incluso con consentir el directorio no **es** *emptied - eliminando limas bajo una ruta una visita nombró
no es el *kernel es para hacer - tan *`ExportResult`  las cuentas entonces describen el directorio una vez el
*plugin ha corrido más que este corrido sólo. El trabajo de exportación del RESTO reemplaza su ruta propia en cambio,
construyendo a un *temp *sibling e intercambio él en, porque  construyó la ruta él. Una exportación al
 directorio de una visita está escrito en sitio, pero una exportación que **falla** - una negativa el *plugin cria
*mid-escribir, como *TuSimple  *unsorted camino o una exportación de pose sobre geometrías mixtas, o un error
mientras escribiendo, o una anulación - está limpiado arriba por *`ReleaseService.export` él, antes de que  deja la
reserva va: un directorio  creó y fundar vacío bajo la reserva está sacada, y
*otherwise sólo lo que la carrera añadió es, así que archiva aquello era allí estancia, otra exportación está acabada
estancias de salida , y un *retry no cumple *`EXPORT_DESTINATION_NOT_EMPTY`. Dónde la #programa o sistema
de lima no pueden cerrar un directorio - Ventanas, o un sistema de lima de la red como *NFS - los registros de exportación un aviso y corre
*unreserved, y dos exportaciones a un directorio allí puede todavía *discard cada cual otro es salida. Aquello se agarra cada superficie (RESTO, CLI, *MCP, *SDK), porque todo pasa por el
servicio. Un exportador llamó directamente, sin el servicio, posee no tal *cleanup y puede dejar limas. Sólo un
proceso asesinado *mid-la exportación deja un directorio parcial: lo elimina, o escoger un fresco un, y exportación otra vez.

Cada imagen *blob los nombres de emisión es entonces ***hash-comprobados**, el control *`verify` marcas, y un
desaparecidos, ilegibles o alteró uno es *`EXPORT_SOURCE_UNREADABLE` nombrando la ventaja - antes de *`dest`
está creado, así que una exportación rechazada escribe nada. La receta está comprobada antes de *`dest`, así que *retrying
con *`allow_non_empty`  no entonces cumplir una negativa de receta. El *hash el control precede la copia
más que cubrirlo: un *blob reescrito en entre no es cogido.

Contando es *`ReleaseService` es más que el *plugin es, intencionadamente: un número informado por la
cosa  describe no es *checkable, y un exportador que escribe nada tiene que informar cero más que
 decir qué  significó para hacer.

## En una terminal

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

*`--split` Es **una** opción más que tres, porque una ruptura es un concepto , *`0.7,0.15,0.15` es
cómo  está escrito en todas partes, y una bandera significa una negativa a palabra. *`--seed` Las estancias separan; no es
 una fracción, y sin *`--split`  está rechazado tan salida 2 porque  cambiaría nada.
*`--group-by group_label` [Mantiene un grupo en uno *fold](#keeping-a-group-in-one-fold) y está rechazado
la misma manera sin *`--split`. Una serie que no es tres números es salida  2, un error de uso. Fracciones que no añade
 arriba, o *`--group-by sequence` sin *`--block-size`, es el *`VALIDATION_ERROR` RESTO y *MCP
respuesta para la misma receta, en salida 1: *`SplitRecipe` decide, y los #CLI informes su negativa la
manera  informa cualquiera otro.

**Una etiqueta es caso -sensible donde un nombre de proyecto no es.** Ambas comparaciones viven en el *kernel junto al
 índice que les aplica (*`ReleaseService.get_by_tag`, *`ProjectService.get_by_name`), porque
 son *opposites y una superficie *re-derivando tampoco finalmente elegiría el incorrecto un.

***`release publish --split` Advierte en *stderr** (no bajo *`--json`, cuyos clientes llaman *`split-report`) cuándo el cortados lo almacenados tiene un [*warning](#what-the-cut-came-to),
y todavía publica; *`release split-report TAG` huellas las ventajas de cada pliegue, unidades, grupos (agrupó recetas sólo), acción pedida y real
y sus anotaciones por clase, entonces los avisos, y *`--json` da el ente de RESTO. Una emisión sin una
receta es salida 1 con *`NO_SPLIT_RECIPE`.

***`release verify` Salidas 1 cuándo la respuesta es núm. ** Nada rechazado - el control corrió y daño
encontrado - pero un no-cero salida es lo que  *`grep` y *`diff` ya malo, y la manera única unas ramas
de guión en el resultado sin *parsing salida:

```bash
visionset release verify v1.0 --project road-signs && ./train.sh
```

Para *`export`, el CLI resuelve el nombre a través del *plugin registro y entrega el *caso* a
*`ReleaseService.export`, porque el *kernel está prohibido de importador el registro.  Resuelve un
formato con *`pick` y un objetivo con *`resolve_target`, nunca un *dict *lookup: un *`KeyError` es fuera del
 *`VisionSetError` árbol y un *typo contestaría con un *traceback en vez de la lista de nombres
instalados. *`visionset format list` Y *`visionset target list` huella aquellas listas sin inaugurales un
*workspace en absoluto, y *`visionset format matrix` añade el *importers y las pruebas grabaron para cada
formato (ve el [verificación *matrix](architecture/backend/formats.md#verification-matrix)).

***`--target` Y *`--format` es una elección.** Un objetivo es el modelo  la emisión entrenará y
resuelve al formato que escribe para él; un formato no dirige ningún entrenador. Dando ambos, o tampoco,
es un error de uso en salida 2, porque la equivocación es en la línea de orden y nada ha sido abiertos
todavía. *`--format yolo`, el nombre anterior de *`ultralytics`, las obras quietas para una liberan e imprime un
*deprecation línea en *stderr nombrando el nombre actual.

*`--allow-lossy` Es la tercera palabra de puerta, nunca plegado a *`--yes` o *`--allow-destructive`. Los
formatos son [el *YOLO *dialects](#the-yolo-dialects), [*COCO](#the-coco-format) y
[*VOC](#the-pascal-voc-format) abajo.

Cuándo una exportación deja algo detrás o escribirlo reducido, los nombres van a ***stderr** con
el resto de la prosa, tan *`visionset export … | xargs` todavía recibe exactamente el directorio. Una
clase caída está listada en un *`Not carried by` línea, un reducido uno en su línea propia:

```
Written in a reduced form by yolov5-yaml: lane (2). See visionset-export-report.json.
```

*`--json` Lleva el informe entero bajo *`compatibility`, para la visita que nunca abre el
directorio.

***`export --check` Es cómo  ves que informe antes de cometer a cualquier cosa** (#163). Hasta que
 aterrizó, *`check_export` era *reachable encima HTTP y de *MCP y de en ninguna parte en una terminal, así que la
manera única de descubrir lo que una exportación costaría era para intentar uno y leer una negativa que nombra tampoco
las clases ni las cuentas:

```bash
$ visionset export --check -p road-signs --release v1.0 -f yolov5-yaml
CLASS  GEOMETRY  STATUS     ANNOTATIONS  ASSETS  REASON
lane   polygon   degraded   2            2       yolov5-yaml writes a polygon as its bounding box; the shape is lost
sign   bbox      supported  4            4
yolov5-yaml would drop 0 annotation(s) across 0 asset(s), and write 2 annotation(s) across 2 asset(s) in a reduced form.
Re-run without --check and with --allow-lossy to export anyway.
```

Salida **1**, en *`release verify`  precedente, y en *`consent_required`, el campo *`export` puertas encima - ver
[el consentimiento está requerido sólo para una pérdida esta emisión  *suffer](#consent-is-required-only-for-a-loss-this-release-would-suffer):
un formato disipado que nombra nada  pierde salidas 1 aquí incluso cuándo la mesa es limpia, porque *otherwise *`--check && export` prometería
algo la exportación entonces residuos. Un formato que lleva la totalidad de emisión sale 0 con
*`coco carries everything this release holds.`, y uno aquello escribiría ninguno de sus #sello sale 1
con [el *refusal](#an-export-of-no-labels-is-refused-whatever-the-consent) en sitio del
*`--allow-lossy` línea, desde ningún consentimiento lo resuelve:

```bash
$ visionset export --check -p road-signs --release v1.0 -f dota
CLASS  GEOMETRY  STATUS   ANNOTATIONS  ASSETS  REASON
lane   polygon   dropped  2            2       dota cannot place a polygon and drops it
sign   bbox      dropped  4            4       dota cannot place a bbox and drops it
dota would drop 6 annotation(s) across 4 asset(s), and write 0 annotation(s) across 0 asset(s) in a reduced form.
format 'dota' would write none of the 6 label(s) release 'v1.0' holds, and no consent accepts an export of no labels; export to a target or format that carries bbox, polygon, as the export target catalog lists.
```

Una pérdida ninguna fila puede asomar está nombrado en su línea propia: sobre la misma emisión de importó #sello, el
*`yolo11` la mesa del objetivo es todo *`supported`, y *`--check` salidas quietas 1 con
*`ultralytics does not write the provenance this release holds.`, el *`uncarried` faceta. Un formato
*`format_notes` huella por encima del resumen, y unas huellas de exportación rechazadas tampoco.

La negativa de un real *`export` ahora también nombra la bandera unos tipos de persona. El *kernel  la frase dice
*`allow_lossy`, el cual es el parámetro de servicio ; *`cli/_errors.py`  *`_HINTS` añade *`--allow-lossy` y
*`--check` debajo, el cual es la superficie  suministrando un remedio sin doblar un mensaje de ámbito
hacia una visita. Ve [*cli.*md](cli.md#visionset-release-and-visionset-export).

## Encima HTTP

El [*API](api.md) es este servicio, una ruta por método, más el listado de formato.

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

***`target` Y *`format` es alias de consulta, y exactamente uno está dado.** Ambos o tampoco es un 422
*`VALIDATION_ERROR` de quién un error ha *`loc: ["query"]` y el mensaje
*`give exactly one of target and format`, así que unas ramas de cliente en el código y la ubicación como
cada otro *malformed petición. Un objetivo desconocido es 404 *`EXPORT_TARGET_NOT_FOUND` nombrando el
instalado unos; un objetivo dos formatos instalados tanto declarar es 500 *`EXPORT_TARGET_CONFLICT`.

**El manifestar la descarga es bytes crudos  del *blob tienda**, no *`ReleaseService.manifest()`
*re-*serialized, y aquello es el punto  de la ruta más que una optimización. Un manifestar es
*hash-evidencia clavada: qué llega mosto *hash a *`manifest_hash`, y un viaje de ronda a través de esta
complexión  *JSON *encoder pondría un segundo *serializer entre un cliente y los bytes el *hash es
*de*. El *`ETag` es aquello digiere y la respuesta es *`Cache-Control: …, immutable`, ambos sincero
porque un documento nombrado por su propio *hash no puede cambiar.

***`verify` Es un COGER y no es gratis.**  Cambia nada, el cual es qué decide el método, pero
él *re-lee y *re-*hashes cada *blob los nombres de emisión.  Contesta con un informe más que un
veredicto, porque "es este quieto intacto?" Tiene más de dos respuestas útiles y alguien mirando en
un averiado *workspace necesita la lista. *`missing` Y *`corrupt` estancia listas
separadas porque  son faltas diferentes  con remedios diferentes, y *`ok` está publicado como
campo sencillo así que un cliente  no *re-derivar la conjunción ligeramente de manera diferente de nosotros.

***`split` Es *`{train, val, test, seed?, group_by?}`**, y *`ReleaseOut.split` contesta todo cinco,
*`group_by` *`null` para una receta que no agrupa. *`group_by` Toma *`"group_label"` y nada
más; otro valor es un 422  *`VALIDATION_ERROR`.

**Una emisión sin receta partida tiene ninguna tarea y ningún informe de ruptura**, y aquello es un
*`404 NO_SPLIT_RECIPE` más que una respuesta vacía. Ninguna receta significa un *undivided conjunto; contestando todo-el tren sería
*indistinguishable de una receta real que dijo tan. Una emisión desconocida es el otro 404,
*`RELEASE_NOT_FOUND`, y el código es qué dice " hay no tal emisión" de "aquella emisión
divide a uno pliega".

**La exportación es *queued**, y esto documenta utilizado para grabar el opuesto. El límite era que
lanzador-y-la urna necesita una fila para encuestar y una fila necesita una mesa; #328 dio el producto un genérico un,
así que la riña expiró. *`ultralytics` Escribe uno archiva por imagen y copia los píxeles, el cual es minutos
de obra detrás de una petición sin manera de informar progreso y cada *proxy  *timeout delante de él.

```
POST /releases/{id}/export?format=ultralytics   →  202 Accepted
                                            Location: /background-jobs/{job_id}

GET  /background-jobs/{job_id}           →  200 { "state": "running",   … }
GET  /background-jobs/{job_id}           →  200 { "state": "succeeded", "result": { … } }
GET  /background-jobs/{job_id}/artifact  →  200 application/zip
```

**Todo una visita puede ser dicha ahora es todavía dicho ahora**, el cual es el medio de la forma vieja
que sobrevivió: un formato desconocido es un 404  y un *unconsented la exportación disipada es una 409 , ambos en
*esta* petición, y tampoco crea un trabajo. Así que una visita que aguanta un trabajo *id aguanta uno aquello correrá.
El control de consentimiento por tanto pasa dos veces - una vez aquí como la respuesta, una vez en el trabajador como la
garantía - cuál es el mismo negocio  una unicidad *pre-control y su índice único ya huelga.

La salida está construida en *`<workspace>/exports/<release_id>/<format>/`, un servidor-directorio poseído
como *`uploads/`, y el *handler lo reemplaza encima cada cual corrido así que el archivo describe *esta* exportación y no el último
un. Cada complexiones de carrera a un *`.tmp-` *sibling, intercambios el directorio en y rebautiza la cremallera a colocar
último, así que la cremallera unos nombres de trabajo es siempre enteros y una carrera fallada deja la exportación anterior. Dos
carreras concurrentes de una liberan y el formato no necesita ninguna cerradura, pero si  difieren en objetivo o receta
el directorio y la cremallera pueden provenir carreras diferentes, cada totalidad. Un matar entre el
directorio  dos rebautiza deja ningún directorio en la ruta final; el inicio de un servidor-arriba la porra rebautiza
el retirado *`.tmp-<format>-<token>.old` atrás cuándo nada tomó su sitio, y saca otro *`.tmp-` sobras un día después de su
último cambio (ve [persistencia.*md](persistence.md#temporary-files-a-killed-process-leaves-behind)).
El archivo es un *sibling de aquel directorio
más que un interior de lima él, así que un *re-la exportación no puede barrer el anterior uno al nuevo un.

**Nada lo expira, y aquello es la póliza  más que un vacío.** Unas estancias de exportación en
*`<workspace>/exports/` hasta que alguien lo elimina:  hay ningún *TTL, ningún tapón de medida, ningún *sweeper, y
no *`DELETE` ruta. *VisionSet Es local-primer y el disco es el usuario  es - una herramienta que tranquilamente
sacó una formación puesta alguien había exportado, en un horario no escogieron,  sería
solucionar un problema no informaron por tomar una acción no pueden deshacer.  Es la misma
postura  *blobs y escenificado carga ya tener, y  está declarado aquí más que izquierdo implícito
de modo que "las exportaciones nunca son limpiadas arriba" lee como una respuesta en vez de una omisión. Un despliegue
que quiere una póliza posee uno: el directorio es limas sencillas  bajo una ruta el operador escogió,
y *`find`, un *cron trabajo o una regla de retención en el volumen es todo mejor colocado de expresarlo
que este producto es. *Re-Exportador es gratis, así que eliminando la parcela es segura.

**Qué formatos existen es una hacienda del despliegue**, tan *`GET /formats` respuestas él más que
 este documento. *`lossy` Es en la fila así que un cliente sabe antes de que él Postes si la exportación
necesitará *`allow_lossy=true`, en vez de descubrir él por coger un 409; *`geometries` y
*`modalities` junto a  es lo que  el formato lo declara puede escribir, y *`targets` nombra los modelos
 escribe para. *`GET /export-targets` Es la misma instalación vista del lado del entrenador, una
fila por objetivo con su *`format`, *`tasks`, *`geometries` y *`hints` - *flattened así que un cliente *renders
un control de uno leyó. El trabajo unas lanchas de exportación lleva *`target` y *`format` en su *payload
y su resultado, y el archivo es todavía puesto abajo bajo *`<workspace>/exports/<release_id>/<format>/`.

***`export-compatibility` Es el *pre-vuelo, y  es opcional.** Emisión misma, nombre de formato mismo,
y el mismo documento los residuos de exportación con y escribe a su salida propia - un cliente que asoma un
diálogo de consentimiento pide primero, uno aquello bastante sería rechazado  no tiene que. Un COGER, porque
 escribe nada y una emisión es inmutables, así que la respuesta es tan estable como la emisión es. El 409
lleva el ente idéntico bajo *`detail.compatibility`.

## Errores

| Error | Cuando |
| --- | --- |
| *`DatasetNotFound` | Ningún *dataset con aquel *id en este *workspace - incluyendo un en un *diferente* *workspace, el cual lee tan desaparecido más que tan prohibido. |
| *`ReleaseNotFound` | Ninguna emisión con aquel *id en este *workspace. |
| *`SchemaNotFound` | El proyecto tiene ningún *schema, tan  hay ninguna versión para clavar. Comprobado antes de *emptiness. |
| *`EmptyRelease` | El *dataset tiene ninguna ventaja. Una emisión de nada es un artefacto nadie puede entrenar encima. Cero *anotaciones* es bien - *unlabeled las imágenes son dato de formación legítima . |
| *`InvalidName` | La etiqueta es espacio  una vez desnudado, más largo que 128 caracteres, o no una babosa:  tiene que empezar con una letra o dígito y aguantar letras únicas, dígitos, *`.`, *`_`, *`+` y *`-`, porque una etiqueta puede acaecer un componente de ruta en una exportación. Comprobado encima publicar sólo; mirando arriba de una etiqueta nunca rechaza él para su forma. Caso de estancia de las etiquetas-sensible. |
| *`ReleaseTagTaken` | Esto *dataset ya tiene una emisión bajo aquella etiqueta. **Caso-sensible**: una etiqueta es un identificador  como un *git etiqueta, tan *`v1.0` y *`V1.0` es dos emisiones. Aplicado por un *pre-control y por un índice único, el segundo tan una raza no puede resbalar pasada el primero. |
| *`NoSplitRecipe` | *`assignment` O *`split_report` estuvo pedido de una emisión publicada sin uno. No un error en la emisión: ninguna receta significa un *undivided conjunto, e inventando un todo-respuesta de tren sería *indistinguishable de un real un. |
| *`UnserializableManifest` | Un manifestar controles un *NaN o número infinito. Geometría de anotación les rechaza encima escribir, así que estos guardias valora aquello logra un manifestar otra manera; canónico *JSON no les puede expresar, y escribiendo *`null` o el *bare *token *`NaN` perdería dato o producir un documenta no otra herramienta puede *parse. |
| *`CalibrationMissing` | Una ventaja que lleva una 3D #sello no tiene ninguna calibración, tampoco su propio ni su fuente es. 409. |
| *`CalibrationResolutionMismatch` | Una ventaja que lleva una 3D #sello tiene una calibración medida en otra medida que la ventaja. 422. |
| *`WorkspaceCorrupt` | El manifestar *blob está ido, o no es un legible manifiesta, o el tronco aguanta una ventaja que no es almacenado. Todos son garantiza fallar más que las entidades que pierden. |
| *`ExportSourceUnreadable` | Los bytes de nombres de la emisión una exportación no puede utilizar - el *blob está ido, ya no empareja su contenido *hash, no es una imagen el formato puede escribir, o es un escáner *`kitti` no puede descodificar; también una receta dada para una exportación que escribe escáners, y una emisión el formato no tiene ningún diseño para, como un *`ultralytics` exportación de pose que aguanta cajas también o dos *keypoint cuentas, o un *`coco` *keypoints clase sin un *spec cuyas #sello discrepan sobre la cuenta. **409, no 500**: la petición es bien y el estado almacenado no es, así que el mensaje nombra la ventaja y logra la visita. Para un desaparecido o alterado *blob el remedio es *`verify` y entonces restaurándolo; para la receta, exportando sin él. Una generación anterior de esta herramienta tragó esto y embarcó un conjunto de formación una imagen corta. |
| *`ExportBudgetExceeded` | Una exportación de receta entregaría su formato más limas, o una medida estimada, que el [exportación *budget](preprocessing.md#the-export-budget) deja (100,000 limas y 64 *GiB por *default). Rechazado en *pre-vuelo, y otra vez en el trabajador del trabajo de exportación, antes de que cualquier cosa está escrita; una exportación sin una receta no es aguantada a él. 409. |
| *`ExportDestinationRefused` | El directorio de exportación es relativo, interior o conteniendo el *workspace, una lima, no puede ser creado o leído, u otra exportación está escribiendo a él. No *overridable; el remedio es otra ruta , o esperando a la otra exportación. |
| *`ExportDestinationNotEmpty` | El directorio de exportación ya aguanta las limas y la visita no ha pasado *`allow_non_empty`. *Overridable; Las limas son entonces mantenidas y contó. |
| *`ExportFormatNotFound` | Nada está instalado bajo aquel nombre de formato. Criado por el registro en *`visionset.formats`, no por este servicio - el *kernel nunca ve un nombre. |
| *`ExportTargetNotFound` | Ningún formato instalado declara un objetivo bajo aquel nombre. Criado por *`resolve_target` en el puerto, sobre los exportadores la superficie pasada en; el mensaje nombra los objetivos instalados. |
| *`ExportTargetConflict` | Dos formatos instalados declaran uno apunta nombre. Un defecto de la instalación más que de la petición - 500 encima HTTP - y el remedio está sacando un de las distribuciones, o exportando por nombre de formato. |
| *`InvalidExportTarget` | Un formato instalado declara un objetivo que promete una geometría el formato nunca escribe. Rechazado en el escáner de registro, así que un defectuoso *plugin falla cada listado más que uno exporta. |
| *`LossyExportNotConsented` | El formato escogido no puede llevar todo los controles de emisión, y la visita no ha pasado *`allow_lossy`. Criado cuándo el informe propio de esta emisión no es limpiar, nombra una faceta en *`uncarried`, o proviene un formato disipado que no dice qué  pierde, y  lleva que informe. *Retryable Con la bandera, el cual es por qué una rama de mosto del cliente en el código y nunca en el 409. |
| *`PreprocessingRecipeNotFound` | El proyecto de la emisión tiene ninguna receta bajo el nombre la exportación estuvo dada. Resuelto a través del proyecto la emisión  *dataset cuelga fuera. |
| *`AugmentationRequiresSplit` | La receta pide aumentó las variantes y la emisión estuvo publicada sin una receta de ruptura, tan  hay ningún pliegue de tren para aumentar. Criado en *pre-vuelo y otra vez en exportación. |
| *`PreprocessingStepUnsupportedGeometry` | Un paso de receta no puede transformar una geometría la exportación llevaría - *`rot90` o *`rotate` sobre un *polyline, un *`fill` o *`center_crop` *resize sobre un *polyline, un *rotated caja o *keypoints, un *resize, dedo o turno sobre una 3D #sello, *`coarse_dropout` encima cualquier cosa pero una caja, un *rotated caja o *keypoints, *`shear` o *`random_resized_crop` sobre un *rotated caja, *`perspective` sobre una caja o un *rotated caja, o *`random_crop`, *`random_resized_crop` o *`object_safe_crop` sobre una etiqueta de clasificación. Una negativa, nunca un consentimiento: una #sello que no puede seguir su imagen no es algo para consentir a. Lleva el paso, la geometría y la primera ventaja. |
| *`AugmentationIncompatible` | El [compatibilidad *resolver](preprocessing.md#which-step-serves-which-label) rechaza un paso de receta para una #sello la exportación llevaría, para una razón otro que una ruptura desaparecida, una geometría el paso no puede mover, un escáner o una #motor desaparecida - hoy, el objetivo de la exportación entrenando la #sello para una tarea el *op no sirve. Lleva cada entrada rechazada, nunca sólo el primero. Criado en *pre-vuelo y otra vez en exportación. |
| *`PreprocessingDriverNotFound` | Ninguna #motor instalada aplica una clase de paso los controles de receta. Un hecho sobre la instalación más que la petición, 500 encima HTTP; el mensaje lista las clases que está instalado. |


## En el navegador

*`@visionset/ui-core`  *dataset la pantalla lleva el *stats, la emisión *timeline, el
publicar diálogo, el proyecto es [*pre-procesando *recipes](preprocessing.md) y exportación -
dirigido a un modelo de objetivo, con una receta escogida junto a él. Tres cosas  toma de esta página más que
*re-decidiendo: una emisión es inmutable, así que nada ofrece un editar; la verificación es **encima
demanda**, porque él *re-lee cada *blob; y las fracciones de una ruptura están comparadas con
la misma tolerancia el *kernel usos, desde *`0.7 + 0.15 + 0.15` no es *`1.0`.

Consentimiento de exportación es *`allow_lossy` y nunca *`confirm` - ver
[*ui.*md](ui.md#the-dataset-its-releases-and-getting-the-data-out).
