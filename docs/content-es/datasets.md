# *Datasets

Un proyecto  *dataset, o *tronco*, es la colección comisariada de las ventajas disponibles para emisión.
Cada inicios de proyecto con uno vacío *dataset. Promueve completó lotes para añadir ventajas elegibles,
y sacar ventajas individualmente como  comisarías la colección.

*`DatasetService` Cambios de afiliación de los récords en un anexar-registro único. Uso
[*releases](releases.md) para congelar un *snapshot del tronco y sus #sello.

```python
from visionset.kernel.services import DatasetService, ProjectService, WorkspaceService

with WorkspaceService.open("./road-signs") as workspace:
    datasets = DatasetService(workspace)
    dataset = ProjectService(workspace).get_dataset(project.id)

    datasets.promote(batch.id)  # the batch must be `completed`
    datasets.assets(dataset.id)  # what is in the trunk, in arrival order
    datasets.remove_asset(dataset.id, asset.id)  # curate it back out
    datasets.changes(dataset.id)  # everything that was done, oldest first
```

## La obra entra a través de una puerta: un lote completado

```python
datasets.promote(batch_id)  # BatchNotComplete unless the batch is `completed`
```

No un lote aprobado, no uno que meramente los carices acabaron. *`BatchService.complete` Ya
deriva conclusión de los trabajos más que tomar la palabra de una visita - ver
[lotes.*md](batches.md) - Así que este servicio apoya en aquel *derivation en vez de *re-derivándolo.
Pidiendo sólo si el lote logró *`completed` es bastante, porque lográndolo *significó* cada
trabajo estuvo hecho y cada ventaja resolvió.

*`BatchNotComplete` Es el mismo error *`BatchService.complete` cria, intencionadamente. Ambos dicen
"la obra de este lote no es hecho" y ambos están fijados por acabarlo; un segundo nombre de error sólo
haría una superficie coge dos palabras para una condicionan.  Es la misma elección
*`BatchNotInAnnotation` representa para *`JobService` y *`AnnotationService`.

### Qué ventajas: *`PROMOTABLE_PROGRESS`

*`{annotated, accepted}` - En *`kernel/domain/task.py`, junto a *`SETTLED_PROGRESS`.

Los dos conjuntos son iguales hoy excepto uno estatal, y la diferencia es el punto entero :

| Set | Significa |
| --- | --- |
| *`SETTLED_PROGRESS` | no bloquea el **trabajo** de completar. *`{annotated, skipped, accepted}` |
| *`PROMOTABLE_PROGRESS` | Pertenece en el **tronco**. *`{annotated, accepted}` |

*`skipped` Es el el estado resuelto dejó fuera.  Es una persona   decisión *en contra* marcaje que
ventaja - grabado más que borrado del lote, el cual es exactamente por qué *`remove_assets` residuos
después de que aprobación - y promoviéndolo pondría atrás lo que aquella persona mantuvo fuera.

*`PROMOTABLE_PROGRESS` Está escrito fuera más que derivado como *`SETTLED_PROGRESS - {skipped}`. Una
sustracción tranquilamente promovería el luego resuelto estatal alguien añade; si un estado pertenece
en el tronco tiene que tiene que ser decidido, no heredado. Cada *promotable mosto estatal todavía ser un
resuelto un - el ascenso sólo pasa de un lote completado - y una prueba afirma que dirección.

### El tronco lleva ventajas; paseo de anotaciones a lo largo de

 Hay ninguna fila de afiliación para una #sello, y  nunca habrá. Un *`Annotation` cuelga de su
*`asset_id`, así que admitiendo la ventaja admite todo dibujado encima lo. *`DatasetMember` Es
*`(dataset_id, asset_id)` y aquello es todo   es - una segunda mesa sería una segunda cosa  para mantener
en paso con el primero, con nada obtuvo.

Dos consecuencias, ambas póliza resuelta (auditoría *G5) y ambos obrado a través de en
[lotes.*md](batches.md#what-the-trunk-projects-one-set-per-asset-never-one-per-round):

- **El tronco proyecta una anotación puesta por ventaja, nunca uno por redondo.** Un lote de corrección
  sobre una ventaja promovida abre en las #sello ya allí y les edita en sitio, así que
  * reemplaza* más que acumular - y eliminando una caja es por tanto expresable. Dos
  completó lotes encima una ventaja aguanta cualquier cosa el último **escritor** dejó, en cualquier orden
  de ascenso.
- **La proyección es viva.** Un editar dentro de un lote abierto logra el tronco cuándo  está salvado,
  no cuando el lote está promovido; la afiliación es las puertas de ascenso de la cosa . *Snapshotting Significaría
   el tronco que nombra anotaciones también, el cual es la segunda mesa  estos residuos de sección. Un
  publicado *`Release` es no afectado - su manifestar es un congelado *blob y su *hash es el
  contrato.

### Qué ventajas unen: revisado, no meramente *labeled

| Una ventaja en el lote | Une el tronco | En una emisión y una exportación |
| --- | --- | --- |
| *`annotated` con #sello | sí | sus #sello |
| *`annotated` sin #sello - una persona lo revisó y dibujó nada | sí | un miembro con una lista de #sello vacía; los exportadores escriben él como negativo donde el formato tiene una manera de decir tan |
| *`accepted` | sí | sus #sello |
| *`skipped` | ningún | ausentes |
| *`pre_labeled` - únicos un modelo  *unreviewed etiqueta | no; también mantiene el lote de completar | ausente |
| *`unannotated` | no;  mantiene el lote de completar | ausente |

La mesa describe ascenso. Una ventaja ya en el tronco no es sacado cuándo una corrección
más tardía lo marca *`skipped` o *`pre_labeled`:  se queda un miembro y está liberado.

Una #sello no hace una ventaja *promotable, y la carencia de uno no lo hace *unpromotable:
el progreso declara hace. Un formato  negativo-la muestra que maneja es su propio; si una ventaja
vacía está escrita, y qué, está declarado por formato en [*releases](releases.md#exporting).

### Orden

Tierras de afiliación en el orden de ventaja de** el **lote - cuál es *ingest orden - no en el orden los
trabajos pasan para ser andados. Cómo un lote era *partitioned a los segmentos es un detalle de implementación
de cómo la obra estuvo cortada arriba, y tiene no empresarial decidiendo cómo el *dataset lee. Un ascenso
más tardío anexa; nunca remodela qué es ya allí.

### *Idempotency

Promoviendo el mismo lote dos veces añade nada el segundo tiempo, regresa *`[]`, y **anexa ninguna
entrada al registro** - un anexar-récord único de las mutaciones no tendrían que llenar arriba con llamadas que
cambió nada. Aquello también hace un *re-corrido después de un fallo parcial seguro.

El *idempotency es una unión contra qué es *actualmente* en el tronco, y no tiene ninguna memoria de
traslados: promoviendo un lote otra vez pone una ventaja atrás que un *curator tomó fuera de él. Aquello es
la manera documentada  atrás. Los ascensos que filtran alternativos a través del registro de cambio - haría
 la auditoría carga récord-aguantando para comportamiento, de modo que leyéndolo incorrecto y haciendo la cosa
incorrecta acaecida el mismo bug. Respuestas de ascenso sólo *qué  este lote tiene que el tronco
no*.

En un terminal que la puerta es *`visionset batch promote BATCH_ID`, el cual imprime el *ids de las ventajas
 admitió - ninguno, cuándo  había ninguno para admitir, porque el ascenso es una unión  y una segunda llamada es un
no-*op. *`visionset dataset remove-asset ASSET_ID --project P` Toma una ventaja fuera, y
*`visionset dataset changes --project P` lee el registro encima, una página a la vez.

### Qué superficie logra *curation

| Operación | *SDK | Navegador | de RESTO | CLI | *MCP |
| --- | --- | --- | --- | --- | --- |
| Promover un lote | *`promote` | *`POST /batches/{id}/promote` | sí | *`batch promote` | *`promote_batch` |
| Sacar una ventaja | *`remove_asset` | *`DELETE /datasets/{id}/assets/{asset_id}` | sí | *`dataset remove-asset ASSET_ID --project P` | ningún |
| Leído el registro de afiliación | *`changes` | *`GET /datasets/{id}/changes` | la *#panel* de Cambios | *`dataset changes --project P [--limit N] [--offset N]` | *`list_dataset_changes` |
| Abrir un lote de corrección | *`create_correction` | *`POST /batches/{id}/corrections` | sí | *`batch correct BATCH --name N` | *`create_correction_batch` |
| [Correcto un *analytics *selection](batches.md#correcting-an-analytics-selection) | *`CorrectionService.create` | *`POST /analytics/selections/{token}/corrections` | sí | *`analytics correct TOKEN --name N` | *`create_selection_corrections` |

El traslado es intencionadamente no un *MCP herramienta: qué un *dataset tendría que contener es el juicio de una persona,
no un paso en producir un, así que editando la afiliación del tronco no es un agente *workflow
([*mcp.*md](mcp.md#what-is-not-here-and-why)). Los #CLI y el RESTO sacan sin puntuales, porque
el traslado destruye nada. El CLI y *MCP leído el registro más viejo primero, 100 entradas una página por
*default y como máximo 1000; *`total` cuentas el registro entero. El navegador lo lee, más nuevo primero, en
la* #panel de Cambios de *la copia laborable; no tiene ninguna vista de él más allá aquello.

### Qué una emisión ve del tronco

Congelaciones editoriales las #sello vivas de cada miembro, así que una emisión tomada mientras un lote es abierto
podría contener etiqueta nadie ha revisado: una caja editada como editado, una caja eliminada como ido,
y la propuesta de un modelo como  está. Editorial por eso **residuos** en aquel caso, con 409
*`RELEASE_HAS_UNREVIEWED_WORK` (CLI salida 1, *MCP error *envelope), a no ser que los consentimientos de visita. Un
miembro cuyas #sello eran todos  eliminados en un lote abierto está rechazado francamente, consentimiento o no
([*below](#a-member-emptied-under-open-work)).

La regla. Cualquier lote en el *dataset  proyecto que no es *`completed` - una corrección o un
lote normal - bloques cuándo uno de sus trabajos aguanta un miembro actual del *dataset con un
movimiento grabado: *`annotation_job_asset.touched_at` está puesto, el cual una #sello salva, *deletion, propuesta
de modelo, *skip, cambio de progreso o la pista editan (observa, inicio, *unobserve, fusiona, ruptura,
eliminar) escribe y la aprobación que siembra nunca hace. Nada más está leído. Un lote de borrador (ningún trabajo
todavía), un aprobado o empezó uno nadie ha obrado, un completado uno, y no el lote abierto en absoluto
bloquea nada. Un miembro
sacado del *dataset no cuenta. Un lote aquello ha sido obrado y entonces puesto atrás
como  era bloques quietos , porque el récord de obra es qué está leído, no las #sello. Un movimiento
grabado antes de aquella columna existida (antes de que 0.0.1*b3) lee tan *untouched.

La negativa  *`detail` listas los lotes bloqueadores (*`batch_id`, *`batch_name`, *`asset_count`, y hasta
 20 *`asset_ids`), como máximo 20 lotes, con *`batch_total`, el número de lotes bloqueadores, y
*`asset_total`, las ventajas distintas a través de todo de ellos; ambos totales son exactos. Nada está escrito:
ninguna fila de emisión, ninguna etiqueta, ningún manifestar *blob. Las carreras de control bajo la tienda es escribe cerradura, así que un
editar salvado mientras un publicar está decidiendo esperas para él en vez de resbalar en después.

**Remedio:** llegada el lote y promoverlo, entonces publicar otra vez; o dejarlo *untouched.

**Acabando impulsos el guardia, por diseño.** El tronco es una proyección viva  de las #sello, y
completando un lote es lo que  fines su reclamación en una emisión. Completando  lo para bloqueando incluso cuándo
la obra en él era *skipped o nunca revisó: una propuesta de modelo movió a *skipped antes de completar, o
un editar nadie mirado en otra vez, estancias en el tronco como  está, y una emisión más tardía incluye él
sin consentimiento. Esto es la póliza resuelta , no un pendiente un: la conclusión corre no control extra, y
*skipping gotas ninguna #sello. Reseña la obra antes de completar el lote.

A *snapshot la obra salvada como  está en todo caso, consentimiento: *`allow_unreviewed: true` en *`POST
/datasets/{id}/releases`, *`--allow-unreviewed` en *`visionset release publish`, *`allow_unreviewed`
en el *MCP *`publish_release` herramienta, o el *Publicar en todo caso* *tick en el navegador es publica diálogo, el cual
envía la misma bandera una vez y no lo recuerda.  Es la persona responsable   decisión, no un agente es. Las
#sello congeladas es los publicando habría congelado sin el guardia, y **el manifestar
récords el consentimiento**: cuándo consentimiento *lifted el guardia,  lleva *`unreviewed_consent.asset_ids`,
cada miembro la negativa habría contado, *uncapped y ordenado, y está escrito como manifiesta
versión 14, así que la emisión  *hash difiere de uno de las mismas #sello publicó sin él. La
fila de emisión *caches la cuenta como *`unreviewed_asset_count` (*`ReleaseOut`, el CLI y *MCP documentos
de emisión), y *`verify` cruz-controles él. El consentimiento dado cuándo nada bloqueó graba nada, y
el manifestar es qué  habría sido sin la bandera. Una emisión publicó más tarde, después del
lote está completado y promovido, es una emisión diferente con un diferente manifestar *hash; el
más temprano uno no cambia.

#### Un miembro *emptied bajo obra abierta

Un miembro que llevó #sello cuándo un lote abierto empezó y lleva ninguno ahora sería congelado con una
lista de #sello vacía, el cual lee como revisado negativo a pesar de que nadie ha revisado el *deletion.
El consentimiento no puede hacer que cierto, residuos tan **editoriales** él cualquier cosa *`allow_unreviewed` dice, con
409 *`RELEASE_HAS_DELETED_LABELS` (CLI salida 1, *MCP error *envelope, ningún *`retry_with`).

La regla. Un lote que no es *`completed` bloques cuándo uno de sus trabajos aguanta un miembro actual con
un movimiento grabado (*`touched_at`, tan encima), la ventaja llevó al menos una anotación cuándo aquel trabajo
estuvo cortado encima él en aprobación (*`annotation_job_asset.began_labeled`), y  lleva ninguno ahora. Cómo
las #sello fueron no importa - una anotación elimina, o eliminando una pista con sus anotaciones -
porque la regla compara lo que el trabajo empezó con en contra lo que los
controles de ventaja en publicar. Un genuino negativo que alguien *labeled y aclaró otra vez en el lote
abierto empezó con nada, así que no es rechazado, y con consiente  está liberado como negativo
otra vez. Este guardia está comprobado antes del guardia de consentimiento, y su *`detail` tiene la misma forma.

**Remedio:** llegada el lote, el cual confirma el *deletion (impulsos de conclusión este guardia también, por la misma
 póliza resuelta); #sello la ventaja otra vez; o sacar él del *dataset. Job rema escrito
antes de *workspace formato 30 lleva no *`began_labeled` y nunca bloquea aquí.

## Comisariando: *`remove_asset`

```python
datasets.remove_asset(dataset.id, asset.id)  # True if it was in there, False if not
```

Sacando una ventaja el *dataset no aguanta es un no-*op regresando *`False`, y escribe ninguna entrada -
el mismo leyendo *`BatchService.remove_assets` da una afiliación edita aquello cambia nada.

**La afiliación es todo  aquello va.** Las estancias de ventaja, su estancia de anotaciones, y su *blob estancias:
el contenido es *hash-dirigido y compartido, así que ningún *dataset puede saber si  es el último dueño , y
*`BlobStore` tiene no *`delete` en absoluto. Una Emisión que ya nombró la ventaja es *untouched - una
emisión es un *snapshot, y comisariando el tronco después no logra atrás a él.

###  hay no *`confirm=` aquí

*`remove_asset` Es la segunda excepción documentada a la regla en *`ConfirmationRequired`
*docstring, junto a *`AnnotationService.delete`. *Curation Es un *curator es edita bucle, no la
destrucción de un *lifecycle entidad: nada está destruido, y la entrada de registro  anexa es lo que
marcas el estado antes del traslado todavía una cosa en el récord - tan *re-promoviendo es una decisión
informada más que un deshacer nadie mantuvo.

Una exención es una decisión  escrito abajo en *`errors.py`.  hay ningún tercer un.

## Calidad del tronco

*`QualityService.assess_dataset(dataset.id)` Informes lo que un publicar del tronco, como  está, congelaría
 y residuos: un tronco vacío, etiqueta el activo *schema rehusa, *unreviewed obra en un lote
abierto, perdiendo medios de comunicación, clases sin ejemplos y ventajas nadie *labeled o resuelto como vacío.
 Lee *metadata sólo y cambia nada. Un revisado-la ventaja vacía es una muestra negativa válida  y no
es *flagged. Ver el [calidad *report](quality.md).

## El registro de cambio

```python
datasets.changes(dataset.id)  # oldest first
```

Cada mutación anexa uno *`DatasetChange`; nada nunca actualizaciones o elimina uno. Las entradas llevan
un *timezone-UTC consciente *`occurred_at`, un *`actor`, y el *ids la operación era aproximadamente:

| *`operation` | Escrito cuándo | *`subject_ids` |
| --- | --- | --- |
| *`promote` | las ventajas introdujeron el tronco | el lote, entonces las ventajas  contribuyó |
| *`remove_asset` | una ventaja lo dejó | el ventaja |

Manteniendo el lote en el promover la entrada es lo que  marcas la respuesta de registro *donde esto provino* y
no sólo *qué cambiado* - sin una columna que sólo uno de las dos operaciones nunca podrían llenar.

*`DatasetOperation` (En *`kernel/domain/dataset.py`) es el *enum un **escritor** elige de.
*`DatasetChange.operation` Es intencionadamente un sencillo *`str`, no que *enum: un registro *outlives la complexión
que lo escribió, y angostando el campo haría una entrada que nombra una operación esta complexión nunca
ha oído de fallar para cargar - girando un récordadelantecompatible a un ilegible un.

*`actor` Es cualquier cosa los pases de visita. Resto, el CLI y *MCP pase su nombre de superficie - *`rest`,
*`cli` o *`mcp`, los valores de *`DatasetActor` - no una persona: *`AuthProvider` verifica *tokens y
 no todavía resolver cualquiera, y un *credential nunca es grabó. Un directo *SDK llamada que pasa
ninguno escribe *`null`.

## Qué el tronco no depende encima

Eliminando el **lote** que alimentó  deja afiliación y el registro sólo: los miembros cuelgan del
*dataset y la ventaja, nunca de la unidad de obrar aquello les produjo. Eliminando el **proyecto**
toma todo, *dataset incluido - ver [proyectos.*md](projects.md).

## Nombrando

*`DatasetService` Nunca nombra un *dataset. *`Dataset.name` Espejos su proyecto es y movimientos con él
debajo *`ProjectService.rename`, en una transacción. Una puerta por entidad.

## Encima HTTP

El [*API](api.md) es este servicio, plus una ruta que vidas en otro lugar.

```
GET    /projects/{id}/dataset                        → 200 DatasetOut
GET    /datasets/{id}                                → 200 DatasetOut
GET    /datasets/{id}/stats                          → 200 DatasetStatsOut
GET    /datasets/{id}/assets?limit=&offset=          → 200 AssetPage
DELETE /datasets/{id}/assets/{asset_id}              → 204
GET    /datasets/{id}/changes                        → 200 DatasetChangePage
GET    /datasets/{id}/quality                        → 200 QualityReportOut
GET    /datasets/{id}/image-signals                  → 200 ImageSignalReportOut
GET    /datasets/{id}/outliers                       → 200 EmbeddingOutlierReportOut
GET    /datasets/{id}/representativeness             → 200 EmbeddingRepresentativenessReportOut
GET    /datasets/{id}/subset                         → 200 EmbeddingSubsetReportOut
POST   /datasets/{id}/suspect-annotations            → 200 SuspectAnnotationReportOut
POST   /datasets/{id}/review-queue                   → 200 ReviewQueueOut
POST   /batches/{id}/promote                         → 200 AssetPage
```

**La ruta de colección es singular**, porque la relación es. Un proyecto ha exactamente uno
*dataset, creado en la misma transacción como el proyecto, y *`GET /projects/{id}/dataset` es una
*ruta* de descubrimiento más que un listado - la manera un cliente que aguanta un proyecto *id coge el *dataset
*id cada otra ruta quiere.

**El ascenso cuelga del lote, no del *dataset.** *`promote` Toma un lote *id y deriva
el *dataset de él, así que un *`dataset_id` en la ruta sería un segmento  ningún servicio nunca comprueba -
y un parámetro de ruta nadie valida es una mentira un cliente finalmente confiará encima.  Es también
dónde las vidas de negativa: promoviendo es lo que un lote completado es *para*.

**El listado de ventaja es el *API  segundo *paged colección**, después del lote un. El tronco
acumula cada lote un proyecto nunca completado, así que  es la otra colección  que puede aguantar
cincuenta mil elementos. El mismo *caveat aplica: *`limit`/*`offset` atado la **respuesta, no el
leído** - *`total` es la medida del tronco entero, así que unas páginas de cliente hasta que  ha visto *`total`
elementos más que hasta *`total` movimientos, y un pasado de offset el fin es *`200` con una lista vacía.

**Cada cual el miembro listado dice donde  provino.** *`class_counts` Es el por-cuenta de #sello de la clase en
aquella ventaja (*`label_classes` estancias como el *bare nombres). *`promoted_by_batch_id` Y *`promoted_at` está
leído del *`promote` entrada en el registro de cambio que trajo la ventaja en - el más tardío un, para una
ventaja sacada y promovió otra vez - y es *`null` cuándo ninguna entrada lo nombra, desde una fila de miembro
lleva no *timestamp de su propio. *`release_tags` Listas, más viejos primero, las emisiones de quién manifestar
nombres la ventaja; el coste es uno  manifiesta leído por emisión del *dataset, no uno por miembro.

***`DELETE` Respuestas 204 si o no la ventaja era una miembro .** Un *id aquello nunca fue en las
hojas de tronco él en exactamente el estatal la visita pidió, e informando que como 404 haría
 un *retry de una petición exitosa parece un fallo. Es también el elimina en el *API
con **ningún *`confirm` puerta**, para la razón encima: *curation destruye nada.

*`DatasetStatsOut.classes` Es una lista de filas más que un objeto abierto, así que un cliente generado
coge un tipo real  en vez de un *`Record<string, number>` - el *`ProgressCounts` razón, exceptúa
que el trucodecampo fijo es inutilizable aquí porque las clases provienen un *schema alguien
*authored. Una clase el *schema declara pero nadie utilizó es **ausente**: qué clases existen es un
hecho sobre el *schema, y *`GET /projects/{id}/schema` es dónde para  leerlo.

*`DatasetChangeOut.operation` Estancias un abiertos *`str` en el cable así como en el ámbito. Una entrada
escrita por un más tardío *VisionSet, nombrando una operación esta complexión nunca ha oído de, mosto todavía ser
legible; escribiéndolo como un *enum aquí pondría el estrechamiento atrás una capa arriba.

## Errores

| Error | Cuando |
| --- | --- |
| *`BatchNotFound` | Ningún lote con aquel *id en este *workspace - incluyendo un en un *diferente* *workspace, el cual lee tan desaparecido más que tan prohibido. |
| *`BatchNotComplete` | *`promote` Estuvo dado un lote aquello no ha logrado *`completed`. |
| *`DatasetNotFound` | Ningún *dataset con aquel *id en este *workspace. Distinto del *`WorkspaceCorrupt` un proyecto sin *dataset cria: aquello uno es el 1 :1 ruptura invariable encima disco. |
| *`WorkspaceCorrupt` | Un miembro nombra una ventaja que no es almacenado, o un *dataset nombres un proyecto que no es. Ambos son *`ON DELETE CASCADE` las garantías que fallan - un *dataset que tranquilamente aguantados menos de  dice construiría una Emisión que es corto, con nada diciendo por qué. |
