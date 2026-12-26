# Datasets

El dataset de un proyecto, o *trunk*, es la colección curada de activos disponibles para una
release. Cada proyecto empieza con un dataset vacío. Promueve lotes completados para añadir los
activos elegibles y quita activos uno por uno mientras curas la colección.

`DatasetService` registra los cambios de membresía en un registro de solo anexado. Usa las
[releases](releases.md) para congelar un snapshot del trunk y sus etiquetas.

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

## El trabajo entra por un solo control: un lote completado

```python
datasets.promote(batch_id)  # BatchNotComplete unless the batch is `completed`
```

No un lote aprobado, ni uno que simplemente parezca terminado. `BatchService.complete` ya deriva
la finalización de las tareas en lugar de fiarse de la palabra de quien llama (consulta
[batches.md](batches.md)), así que este servicio se apoya en esa derivación en vez de repetirla.
Basta preguntar si el lote llegó a `completed`, porque llegar ahí *significó* que cada tarea
terminó y cada activo quedó resuelto.

`BatchNotComplete` es el mismo error que lanza `BatchService.complete`, a propósito. Ambos dicen
«el trabajo de este lote no está terminado» y ambos se corrigen terminándolo; un segundo nombre de
error solo haría que una interfaz atrapara dos palabras para una misma condición. Es la misma
decisión que representa `BatchNotInAnnotation` para `JobService` y `AnnotationService`.

### Qué activos: `PROMOTABLE_PROGRESS`

`{annotated, accepted}`, en `kernel/domain/task.py`, junto a `SETTLED_PROGRESS`.

Hoy ambos conjuntos solo difieren en un estado, y esa diferencia es lo importante:

| Conjunto | Significa |
| --- | --- |
| `SETTLED_PROGRESS` | No impide que la **tarea** se complete. `{annotated, skipped, accepted}` |
| `PROMOTABLE_PROGRESS` | Pertenece al **trunk**. `{annotated, accepted}` |

`skipped` es el único estado resuelto que queda fuera. Es la decisión de una persona de *no*
etiquetar ese activo (registrada en lugar de borrada del lote, y es exactamente por eso que
`remove_assets` se niega después de la aprobación), y promoverlo devolvería lo que esa persona
dejó fuera.

`PROMOTABLE_PROGRESS` se escribe explícitamente en lugar de derivarse como
`SETTLED_PROGRESS - {skipped}`. Una resta promovería en silencio el próximo estado resuelto que
alguien añada; que un estado pertenezca al trunk debe decidirse, no heredarse. Aun así, todo
estado promovible debe ser un estado resuelto (la promoción solo ocurre desde un lote
completado), y una prueba verifica esa dirección.

### El trunk lleva activos; las anotaciones viajan con ellos

No hay fila de membresía para una etiqueta, ni la habrá. Una `Annotation` cuelga de su
`asset_id`, así que admitir el activo admite todo lo dibujado sobre él. `DatasetMember` es
`(dataset_id, asset_id)` y nada más; una segunda tabla sería una segunda cosa que mantener
sincronizada con la primera, sin ganar nada.

Dos consecuencias, ambas política establecida (auditoría G5) y ambas desarrolladas en
[batches.md](batches.md#what-the-trunk-projects-one-set-per-asset-never-one-per-round):

- **El trunk proyecta un conjunto de anotaciones por activo, nunca uno por ronda.** Un lote de
  corrección sobre un activo promovido se abre con las etiquetas que ya existen y las edita en el
  sitio, así que las *reemplaza* en lugar de acumularlas; por lo tanto, borrar una caja se puede
  expresar. Dos lotes completados sobre un mismo activo contienen lo que dejó el último que
  **escribió**, en cualquier orden de promoción.
- **La proyección está viva.** Una edición dentro de un lote abierto llega al trunk cuando se
  guarda, no cuando se promueve el lote; lo que controla la promoción es la membresía. Hacer
  snapshots implicaría que el trunk también nombrara anotaciones, que es la segunda tabla que esta
  sección rechaza. Una `Release` publicada no se ve afectada: su manifiesto es un blob congelado y
  su hash es el contrato.

### Qué activos se incorporan: revisados, no solo etiquetados

| Un activo del lote | Entra al trunk | En una release y una exportación |
| --- | --- | --- |
| `annotated` con etiquetas | sí | sus etiquetas |
| `annotated` sin etiquetas: una persona lo revisó y no dibujó nada | sí | un miembro con una lista de etiquetas vacía; los exportadores lo escriben como negativo donde el formato permite declararlo |
| `accepted` | sí | sus etiquetas |
| `skipped` | no | ausente |
| `pre_labeled`: solo las etiquetas sin revisar de un modelo | no; además impide que el lote se complete | ausente |
| `unannotated` | no; impide que el lote se complete | ausente |

La tabla describe la promoción. Un activo que ya está en el trunk no se quita cuando una
corrección posterior lo marca como `skipped` o `pre_labeled`: sigue siendo miembro y se publica.

Una etiqueta no hace que un activo sea promovible, y su falta no lo hace no promovible: eso lo
decide el estado de progreso. El manejo de las muestras negativas es propio de cada formato; si
se escribe un activo vacío, y cómo, se declara por formato en [releases](releases.md#exporting).

### Orden

La membresía se incorpora en el orden de activos del **lote** (que es el orden de ingesta), no en
el orden en que se recorran las tareas. Cómo se dividió un lote en segmentos es un detalle de
implementación de cómo se repartió el trabajo, y no le corresponde decidir cómo se lee el dataset.
Una promoción posterior anexa; nunca reordena lo que ya está.

### Idempotencia

Promover el mismo lote dos veces no añade nada la segunda vez, devuelve `[]` y **no anexa ninguna
entrada al registro**: un registro de mutaciones de solo anexado no debe llenarse de llamadas que
no cambiaron nada. Eso también hace segura una repetición después de un fallo parcial.

La idempotencia es una unión contra lo que está *actualmente* en el trunk, y no tiene memoria de
las eliminaciones: promover un lote otra vez sí devuelve un activo que un curador había quitado.
Es la forma documentada de recuperarlo. La alternativa, filtrar las promociones a través del
registro de cambios, haría que el registro de auditoría sostuviera el comportamiento, de modo que
leerlo mal y actuar mal se volverían el mismo error. La promoción solo responde *qué tiene este
lote que el trunk no tiene*.

En la terminal, ese control es `visionset batch promote BATCH_ID`, que imprime los ID de los
activos que admitió (ninguno, cuando no había ninguno que admitir, porque la promoción es una
unión y una segunda llamada no hace nada). `visionset dataset remove-asset ASSET_ID --project P`
quita un activo, y `visionset dataset changes --project P` lee el registro anterior, una página a
la vez.

### Qué interfaz llega a la curaduría

| Operación | SDK | REST | Navegador | CLI | MCP |
| --- | --- | --- | --- | --- | --- |
| Promover un lote | `promote` | `POST /batches/{id}/promote` | sí | `batch promote` | `promote_batch` |
| Quitar un activo | `remove_asset` | `DELETE /datasets/{id}/assets/{asset_id}` | sí | `dataset remove-asset ASSET_ID --project P` | no |
| Leer el registro de membresía | `changes` | `GET /datasets/{id}/changes` | el panel *Changes* | `dataset changes --project P [--limit N] [--offset N]` | `list_dataset_changes` |
| Abrir un lote de corrección | `create_correction` | `POST /batches/{id}/corrections` | sí | `batch correct BATCH --name N` | `create_correction_batch` |
| [Corregir una selección de analítica](batches.md#correcting-an-analytics-selection) | `CorrectionService.create` | `POST /analytics/selections/{token}/corrections` | sí | `analytics correct TOKEN --name N` | `create_selection_corrections` |

A propósito, quitar activos no es una herramienta MCP: qué debe contener un dataset es criterio de
una persona, no un paso para producirlo, así que editar la membresía del trunk no es un flujo de
trabajo de agentes ([mcp.md](mcp.md#what-is-not-here-and-why)). La CLI y REST quitan sin pedir
confirmación, porque quitar no destruye nada. La CLI y MCP leen el registro del más antiguo al más
reciente, con 100 entradas por página de forma predeterminada y como máximo 1000; `total` cuenta
el registro completo. El navegador lo lee, del más reciente al más antiguo, en el panel *Changes*
de la copia de trabajo; no tiene otra vista de él.

### Qué ve del trunk una release

Publicar congela las etiquetas vivas de cada miembro, así que una release tomada mientras un lote
está abierto podría contener etiquetas que nadie revisó: una caja editada tal como se editó, una
caja borrada como ausente y la propuesta de un modelo tal como está. Por eso, en ese caso,
publicar **se rechaza**, con 409 `RELEASE_HAS_UNREVIEWED_WORK` (CLI: código de salida 1, MCP:
sobre de error), salvo que quien llama dé su consentimiento. Un miembro cuyas etiquetas se
borraron todas en un lote abierto se rechaza de plano, con o sin consentimiento
([más abajo](#a-member-emptied-under-open-work)).

La regla. Cualquier lote del proyecto del dataset que no esté `completed` (un lote de corrección o
uno normal) bloquea cuando una de sus tareas contiene un miembro actual del dataset con un
movimiento registrado: `annotation_job_asset.touched_at` está establecido, algo que escriben
guardar o borrar una etiqueta, una propuesta de un modelo, un skip, un cambio de progreso o una
edición de track (observe, start, unobserve, merge, split, delete) y que la siembra de la
aprobación nunca escribe. No se lee nada más. Un lote en borrador (sin tareas todavía), uno
aprobado o iniciado en el que nadie trabajó, uno completado y la ausencia de cualquier lote
abierto no bloquean nada. Un miembro quitado del dataset no cuenta. Un lote en el que se trabajó
y que luego se dejó como estaba igual bloquea, porque lo que se lee es el registro del trabajo, no
las etiquetas. Un movimiento registrado antes de que existiera esa columna (antes de 0.0.1b3) se
lee como no tocado.

El campo `detail` del rechazo enumera los lotes que bloquean (`batch_id`, `batch_name`,
`asset_count` y hasta 20 `asset_ids`), como máximo 20 lotes, con `batch_total`, la cantidad de
lotes que bloquean, y `asset_total`, los activos distintos entre todos ellos; ambos totales son
exactos. No se escribe nada: ni fila de release, ni tag, ni blob de manifiesto. La
verificación se ejecuta bajo el bloqueo de escritura del almacén, así que una edición guardada
mientras una publicación está decidiendo espera a que termine en lugar de colarse después.

**Solución:** termina el lote y promuévelo, y luego publica de nuevo; o déjalo sin tocar.

**Terminar levanta la protección, por diseño.** El trunk es una proyección viva de las etiquetas, y
completar un lote es lo que pone fin a su reclamo sobre una release. Completarlo hace que deje de
bloquear aun cuando haya trabajo en él que se omitió o nunca se revisó: una propuesta de modelo
pasada a skipped antes de completar, o una edición que nadie volvió a mirar, permanece en el trunk
tal como está, y una release posterior la incluye sin consentimiento. Esta es la política
establecida, no una pendiente: completar no ejecuta ninguna verificación adicional, y omitir no
descarta etiquetas. Revisa el trabajo antes de completar el lote.

Para hacer de todos modos un snapshot del trabajo guardado tal como está, da tu consentimiento:
`allow_unreviewed: true` en `POST /datasets/{id}/releases`, `--allow-unreviewed` en
`visionset release publish`, `allow_unreviewed` en la herramienta MCP `publish_release`, o la
casilla *Publish anyway* del diálogo de publicación del navegador, que envía el mismo indicador
una sola vez y no lo recuerda. Es una decisión de la persona responsable, no de un agente. Las
etiquetas congeladas son las que la publicación habría congelado sin la protección, y **el
manifiesto registra el consentimiento**: cuando el consentimiento levantó la protección, lleva
`unreviewed_consent.asset_ids`, con cada miembro que el rechazo habría contado, sin límite y
ordenados, y se escribe como manifiesto versión 14, así que el hash de la release difiere del de
una con las mismas etiquetas publicada sin él. La fila de la release guarda en caché la cantidad
como `unreviewed_asset_count` (`ReleaseOut`, los documentos de release de la CLI y MCP), y
`verify` la comprueba. Un consentimiento dado cuando nada bloqueaba no registra nada, y el
manifiesto es el que habría sido sin el indicador. Una release publicada más tarde, después de
completar y promover el lote, es una release distinta con un hash de manifiesto distinto; la
anterior no cambia.

#### Un miembro vaciado con trabajo abierto

Un miembro que tenía etiquetas cuando empezó un lote abierto y ahora no tiene ninguna quedaría
congelado con una lista de etiquetas vacía, que se lee como un negativo revisado aunque nadie
haya revisado el borrado. El consentimiento no puede volver eso cierto, así que publicar **lo
rechaza** diga lo que diga `allow_unreviewed`, con 409 `RELEASE_HAS_DELETED_LABELS` (CLI: código
de salida 1, MCP: sobre de error, sin `retry_with`).

La regla. Un lote que no esté `completed` bloquea cuando una de sus tareas contiene un miembro
actual con un movimiento registrado (`touched_at`, como arriba), el activo tenía al menos una
anotación cuando esa tarea se creó sobre él en la aprobación (`annotation_job_asset.began_labeled`)
y ahora no tiene ninguna. No importa cómo desaparecieron las etiquetas (borrar una anotación, o
borrar un track con sus anotaciones), porque la regla compara con qué empezó la tarea contra lo
que contiene el activo al publicar. Un negativo genuino que alguien etiquetó y volvió a limpiar en
el lote abierto empezó sin nada, así que no se rechaza, y con consentimiento se publica de nuevo
como negativo. Esta protección se verifica antes que la de consentimiento, y su `detail` tiene la
misma forma.

**Solución:** termina el lote, lo que confirma el borrado (completar también levanta esta
protección, por la misma política establecida); etiqueta el activo de nuevo; o quítalo del
dataset. Las filas de tareas escritas antes del formato de workspace 30 no tienen `began_labeled`
y nunca bloquean aquí.

## Curaduría: `remove_asset`

```python
datasets.remove_asset(dataset.id, asset.id)  # True if it was in there, False if not
```

Quitar un activo que el dataset no contiene no hace nada, devuelve `False` y no escribe ninguna
entrada: la misma lectura que `BatchService.remove_assets` da a una edición de membresía que no
cambia nada.

**Solo se va la membresía.** El activo permanece, sus anotaciones permanecen y su blob permanece:
el contenido se direcciona por hash y se comparte, así que ningún dataset puede saber si es el
último propietario, y `BlobStore` ni siquiera tiene `delete`. Una Release que ya nombraba el
activo no se toca: una release es un snapshot, y curar el trunk después no la alcanza.

### Aquí no hay `confirm=`

`remove_asset` es la segunda excepción documentada a la regla del docstring de
`ConfirmationRequired`, junto con `AnnotationService.delete`. La curaduría es el ciclo de edición
de un curador, no la destrucción de una entidad del ciclo de vida: no se destruye nada, y la
entrada de registro que anexa es lo que hace que el estado anterior a la eliminación siga
constando, así que volver a promover es una decisión informada y no un deshacer que nadie guardó.

Una exención es una decisión escrita en `errors.py`. No hay una tercera.

## Calidad del trunk

`QualityService.assess_dataset(dataset.id)` reporta qué congelaría y qué rechazaría una
publicación del trunk en su estado actual: un trunk vacío, etiquetas que el esquema activo
rechaza, trabajo sin revisar en un lote abierto, archivos multimedia faltantes, clases sin
ejemplos y activos que nadie etiquetó ni resolvió como vacíos. Solo lee metadatos y no cambia
nada. Un activo vacío y revisado es una muestra negativa válida y no se señala. Consulta el
[reporte de calidad](quality.md).

## El registro de cambios

```python
datasets.changes(dataset.id)  # oldest first
```

Cada mutación anexa un `DatasetChange`; nada actualiza ni borra uno jamás. Las entradas llevan un
`occurred_at` en UTC con zona horaria, un `actor` y los ID sobre los que trató la operación:

| `operation` | Se escribe cuando | `subject_ids` |
| --- | --- | --- |
| `promote` | entraron activos al trunk | el lote y luego los activos que aportó |
| `remove_asset` | un activo salió de él | ese activo |

Conservar el lote en la entrada de promoción es lo que permite que el registro responda *de dónde
vino esto* y no solo *qué cambió*, sin una columna que solo una de las dos operaciones podría
llenar.

`DatasetOperation` (en `kernel/domain/dataset.py`) es el enum del que elige quien **escribe**.
`DatasetChange.operation` es a propósito un `str` simple, no ese enum: un registro sobrevive a la
compilación que lo escribió, y restringir el campo haría que una entrada con el nombre de una
operación que esta compilación nunca vio no se pudiera cargar, convirtiendo un registro
compatible hacia adelante en uno ilegible.

`actor` es lo que pase quien llama. REST, la CLI y MCP pasan el nombre de su interfaz (`rest`,
`cli` o `mcp`, los valores de `DatasetActor`), no una persona: `AuthProvider` verifica tokens y
todavía no resuelve a nadie, y nunca se registra una credencial. Una llamada directa al SDK que no
pase ninguno escribe `null`.

## De qué no depende el trunk

Borrar el **lote** que lo alimentó deja intactos la membresía y el registro: los miembros cuelgan
del dataset y del activo, nunca de la unidad de trabajo que los produjo. Borrar el **proyecto** se
lleva todo, incluido el dataset (consulta [projects.md](projects.md)).

## Nombres

`DatasetService` nunca le pone nombre a un dataset. `Dataset.name` refleja el de su proyecto y
cambia junto con él bajo `ProjectService.rename`, en una sola transacción. Una puerta por entidad.

## Por HTTP

La [API](api.md) es este servicio, más una ruta que vive en otra parte.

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

**La ruta de la colección está en singular**, porque la relación lo es. Un proyecto tiene
exactamente un dataset, creado en la misma transacción que el proyecto, y
`GET /projects/{id}/dataset` es una ruta de *descubrimiento* y no un listado: la forma en que un
cliente que tiene un ID de proyecto obtiene el ID de dataset que piden todas las demás rutas.

**La promoción cuelga del lote, no del dataset.** `promote` recibe un ID de lote y deriva de él el
dataset, así que un `dataset_id` en la ruta sería un segmento que ningún servicio verifica nunca,
y un parámetro de ruta que nadie valida es una mentira en la que un cliente terminará confiando.
También es donde vive el rechazo: promover es *para lo que sirve* un lote completado.

**El listado de activos es la segunda colección paginada de la API**, después de la de lotes. El
trunk acumula cada lote que un proyecto haya completado, así que es la otra colección que puede
contener cincuenta mil elementos. Se aplica la misma salvedad: `limit`/`offset` acotan la
**respuesta, no la lectura**. `total` es el tamaño de todo el trunk, así que un cliente pagina
hasta haber visto `total` elementos, y no hasta que `total` cambie, y un offset más allá del final
es `200` con una lista vacía.

**Cada miembro listado dice de dónde vino.** `class_counts` es la cantidad de etiquetas por clase
de ese activo (`label_classes` se mantiene como los nombres sin más). `promoted_by_batch_id` y
`promoted_at` se leen de la entrada `promote` del registro de cambios que trajo el activo (la más
reciente, para un activo quitado y promovido otra vez), y son `null` cuando ninguna entrada lo
nombra, ya que una fila de miembro no tiene marca de tiempo propia. `release_tags` enumera, de la
más antigua a la más reciente, las releases cuyo manifiesto nombra el activo; el costo es una
lectura de manifiesto por release del dataset, no una por miembro.

**`DELETE` responde 204 tanto si el activo era miembro como si no.** Un ID que nunca estuvo en el
trunk lo deja exactamente en el estado que pidió quien llama, y reportarlo como 404 haría que el
reintento de una solicitud exitosa pareciera un fallo. También es el único borrado de la API
**sin control `confirm`**, por la razón anterior: la curaduría no destruye nada.

`DatasetStatsOut.classes` es una lista de filas en lugar de un objeto abierto, para que un cliente
generado obtenga un tipo real en vez de un `Record<string, number>`: la razón de `ProgressCounts`,
salvo que aquí el truco de los campos fijos no está disponible porque las clases vienen de un
esquema que alguien redactó. Una clase que el esquema declara pero nadie usó está **ausente**: qué
clases existen es un hecho del esquema, y `GET /projects/{id}/schema` es donde se lee.

`DatasetChangeOut.operation` sigue siendo un `str` abierto en la respuesta HTTP, igual que en el
dominio. Una entrada escrita por un VisionSet posterior, con una operación que esta compilación
nunca vio, debe seguir siendo legible; tiparla aquí como enum volvería a poner la restricción una
capa más arriba.

## Errores

| Error | Cuándo |
| --- | --- |
| `BatchNotFound` | No hay ningún lote con ese ID en este workspace, incluido uno de un workspace *distinto*, que se lee como inexistente y no como prohibido. |
| `BatchNotComplete` | `promote` recibió un lote que no llegó a `completed`. |
| `DatasetNotFound` | No hay ningún dataset con ese ID en este workspace. Es distinto del `WorkspaceCorrupt` que lanza un proyecto sin dataset: ese es el invariante 1:1 roto en el disco. |
| `WorkspaceCorrupt` | Un miembro nombra un activo que no está almacenado, o un dataset nombra un proyecto que no existe. Ambos son fallos de garantías `ON DELETE CASCADE`: un dataset que en silencio contuviera menos de lo que declara construiría una Release incompleta, sin nada que diga por qué. |
