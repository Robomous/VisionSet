# Lotes

Un lote agrupa activos del proyecto en una ronda de trabajo de anotación. Mientras el lote está en
borrador, puedes añadir y quitar activos. La aprobación fija la membresía, divide los activos en
tareas y fija el esquema de anotación activo. Inicia el lote aprobado para abrirlo a la anotación.

```python
from visionset.kernel.domain import BySize
from visionset.kernel.services import BatchService, ProjectService, WorkspaceService

with WorkspaceService.open("./road-signs") as workspace:
    project = ProjectService(workspace).list()[0]
    batches = BatchService(workspace)

    batch = batches.create(project.id, "city centre", asset_ids)
    batches.add_assets(batch.id, more_asset_ids)  # draft only
    batches.approve(batch.id, BySize(size=25))  # pins the schema, cuts into jobs
    batches.start(batch.id)  # open for annotation
    batches.jobs(batch.id)  # what the annotators get
    batches.complete(batch.id)  # only once every job is done
```

## El ciclo de vida es una tabla y va en un solo sentido

```
draft ──approve──> approved ──start──> in_annotation ──complete──> completed
```

`BATCH_TRANSITIONS` en `kernel/domain/batch.py` define todo lo legal; el servicio la consulta en vez
de repetirla en controles, y lo ausente lanza `InvalidTransition` indicando a dónde *puede* ir el
lote desde aquí.

`start` es siempre un acto explícito de alguien: `batches.start`, el `batch start` o `--start` de la
CLI, o un control `Start annotating` en el navegador. Abrir uno de los fotogramas o escaneos de un
lote `approved` para mirarlo nunca inicia el lote: la página de anotación se abre en solo lectura
hasta que se presiona ese control.

No hay camino de regreso a `draft`. La versión del esquema de un lote se fija al aprobarlo y sus
tareas ya están divididas según esa versión, así que reabrir la membresía invalidaría en silencio el
trabajo ya hecho. Crear otro lote es barato; descongelar uno no lo es.

## La membresía es editable en `draft` y en ningún otro estado

`add_assets` y `remove_assets` lanzan `BatchNotEditable` desde `approved` en adelante. Después de la
aprobación, el lote ya se dividió en tareas: añadir un activo lo dejaría sin ninguna tarea, y quitar
uno dejaría una tarea describiendo trabajo que ya no existe.

Vale también ante una aprobación concurrente. Una edición de membresía retiene el estado `draft` del
lote hasta que se confirma (`UnitOfWork.set_batch_state`, protegido por el estado que leyó), y
`approve` primero cambia el estado y solo después lee los miembros que va a dividir. La que se
confirme en segundo lugar ve a la otra: una edición posterior a la aprobación lanza
`BatchNotEditable`, y una aprobación posterior a una edición incluye en la división el activo que
esta añadió.

La membresía es un **conjunto**: añadir un activo que el lote ya contiene no cambia nada, y quitar
uno que no contiene no tiene efecto. El orden es aquel en que se añadieron los activos por primera
vez. Cada activo debe pertenecer al proyecto del lote; de lo contrario, `AssetNotFound`.

Se lee con `batches.assets(batch_id)`, que responde con las filas `Asset` en ese orden almacenado:
es `DatasetService.assets` sobre el trunk, aplicado a un lote. Es la forma de responder "qué reunió
realmente esa ingesta", y un miembro cuyo activo no está almacenado es `WorkspaceCorrupt` en vez de
una lista más corta sin aviso: `batch_asset.asset_id` se propaga en cascada desde `asset`, así que
eso no puede ocurrir mientras las claves foráneas estén activas, y un lote que contiene en silencio
menos de lo que dice es peor que un rechazo.

Excluir un activo tras la aprobación es otra cosa: se marca como **`skipped`**, una decisión de
progreso por activo que el registro conserva, en vez de una edición de membresía que la borre.
Alguien decidió no etiquetar ese activo, y esa decisión vale más que una lista ordenada. Los estados
de progreso en sí pertenecen al servicio de tareas; consulta [jobs.md](jobs.md).

## La aprobación fija la versión del esquema

`Batch.schema_version` es `None` mientras el lote está en borrador, y se define una sola vez al
aprobarlo a partir de la versión **activa** del proyecto. Nunca *sigue* a la versión activa:

```python
batches.approve(batch.id)  # pins version 2
schemas.create_version(project.id, wider)  # → version 3
batches.get(batch.id).schema_version  # still 2
```

Un esquema que evolucionara a mitad del lote cambiaría las reglas del trabajo ya en curso, justo lo
que el versionado busca evitar. La versión fijada es el contrato de validación para el trabajo en
curso de este lote: cada anotación escrita en sus tareas se valida contra la versión fijada, no
contra la más reciente.

Aprobar en un proyecto sin esquema lanza `SchemaNotFound`. Crear aquí la versión 1 sería una segunda
puerta a un esquema, y [schemas.md](schemas.md) tiene una sola.

## La versión fijada sigue sola a una versión que amplía

**Una versión que solo amplía el contrato mueve a ella todos los lotes abiertos**, en la misma
transacción que la publica (#381). `create_version` responde con la versión *y* con los lotes que
movió:

```python
published = schemas.create_version(project.id, [*current, LANE])
published.published.version  # 2
published.advanced_batches  # every batch that was `approved` or `in_annotation`
```

El argumento de seguridad es toda la regla: una construcción, no una política. `diff_classes`
responde *¿una anotación válida bajo la versión anterior sigue siendo válida bajo la nueva?*, y
cuando responde que sí, un contrato más amplio no puede invalidar nada de lo ya dibujado. Así que no
hay nada que un paso manual deba proteger aquí, y ese paso costaba que una clase publicada mientras
alguien anotaba le fuera invisible hasta que encontrara `repin`.

Una versión que **restringe** no mueve nada, con `allow_destructive` o sin él: no mueve el contrato
de validación de un lote abierto. Esa opción dice *publica esto*, nunca *y arrastra todos los
lotes abiertos a la nueva versión*. Cruzar una restricción es `repin`, un lote a la vez, evaluado
contra las etiquetas propias de ese lote.

`REPINNABLE_STATES` es lo que leen ambos caminos. Un borrador no tiene versión fijada (la aprobación
toma la versión activa, que de todos modos es la nueva), y la versión fijada de un lote completado
es el registro de aquello contra lo que se evaluó su trabajo terminado.

## Mover la versión fijada a mano: `repin`

La versión fijada también se mueve cuando alguien lo pide, que es como se cruza una versión que
restringe:

```python
batches.repin(batch.id)  # → pinned to 3, the current active version
```

Existe porque lo común es *añadir* una clase, y sin esto una clase de etiqueta creada tras la
aprobación es invisible en todos los lotes ya en curso: el anotador tendría que abandonar un lote
para usar la etiqueta que acaba de crear. La versión fijada protege un destino de validación estable
y las tareas divididas según él; un contrato más amplio no daña ninguno. **No** protege la
reproducibilidad de las releases, que el sistema ya trata como mixta: `publish` sella el manifiesto
con la versión *activa*, mientras que las anotaciones llevan la versión fijada en su lote.

El control es el mismo clasificador que usa `create_version`, consultado desde el otro extremo
([schemas.md](schemas.md)):

| La versión activa, frente a la fijada | Qué hace `repin` |
| --- | --- |
| Aditiva (una clase añadida, un atributo opcional, un `select` más amplio) | Se aplica, sin opción |
| Destructiva, nada en este lote etiquetado bajo lo afectado | `DestructiveSchemaChange`; reintenta con `allow_destructive=True` |
| Destructiva, y este lote contiene etiquetas bajo una clase afectada | `SchemaChangeWouldOrphan`, y **ninguna opción lo anula** |

La comprobación de huérfanos se limita a **este lote**: solo están en juego las etiquetas evaluadas
por esta versión fijada, así que una etiqueta escrita en otro lote no bloquea aquí el cambio de
versión. Ese es el único punto en que este rechazo difiere del de `SchemaService`, que abarca todo
el proyecto.

Solo es legal mientras el lote está en `approved` o `in_annotation` (`REPINNABLE_STATES` en
`kernel/domain/batch.py`). Un borrador todavía no tiene versión fijada; la de un lote completado es
**historia**, y reescribirla reescribiría el registro en vez de las reglas. Ambos rechazan con
`InvalidTransition`, consultado mediante `require_state` en `kernel/domain/transitions.py`, el
equivalente de `require_move` para las operaciones que necesitan que el lote *esté* en algún estado
en vez de que *vaya* a alguno. Cambiar la versión fijada es una de ellas: mueve la versión fijada,
no el lote, así que no aparece en ninguna fila de `BATCH_TRANSITIONS` y, de otro modo, sería la
única consulta de legalidad fuera del embudo.

Volver a fijar la versión que ya está fijada no tiene efecto: regresa el mismo lote, no se escribe
nada y no se anuncia nada. Las anotaciones ya escritas conservan la `schema_version` con la que se
sellaron; solo las escrituras nuevas se evalúan contra la nueva versión fijada.

**Esta solía ser la tercera llamada de la página de anotación, y ya no lo es.** El flujo de #233
para *añadir una clase sin salir de la tarea* era guardar → `create_version` → `repin`, y en ese
camino el cambio es aditivo por construcción, así que ahora la versión arrastra consigo al lote y no
hay una tercera llamada que hacer. Lo que le queda a este método es el caso para el que el control
siempre existió en realidad: otra persona restringió el esquema más allá de la versión fijada de
este lote, y cruzar eso es una decisión sobre las etiquetas de *este* lote. Consulta [ui.md](ui.md).

## La partición es exacta

`approve` corta el lote en segmentos, un `AnnotationJob` cada uno. La partición es siempre
**exacta**: los segmentos son disjuntos entre sí y su unión es el lote.

Ambas mitades son esenciales. Un activo en dos tareas son dos anotadores etiquetándolo sin saber uno
del otro; un activo en ninguna tarea es un lote que nunca puede completarse, porque la finalización
se deriva de sus tareas. Ambas fallas son silenciosas, y por eso `partition_assets` en
`kernel/domain/partition.py` establece el invariante en una sola función pura en vez de confiar en
cada cliente.

| Estrategia | Qué hace |
| --- | --- |
| `SingleJob()` | Una tarea para todo el lote. La predeterminada. |
| `BySize(size=n)` | Tareas de `n` activos cada una; la última toma el resto. |
| `BySegments(segments=...)` | Exactamente estos segmentos, comprobados contra el lote. |

`BySegments` se comprueba, no se da por bueno: un activo faltante, uno repetido, un activo que no
está en el lote o un segmento vacío lanzan cada uno `InvalidPartition` indicando los ID
infractores. Quien escribió los segmentos a mano tiene una lista concreta que corregir.

Un lote vacío no se puede aprobar (`EmptyBatch`): no se dividiría en ninguna tarea, y un lote se
completa cuando se completan todas sus tareas, así que nunca podría terminar.

La aprobación es **una sola transacción**. Un rechazo en cualquier punto deja un lote `draft` sin
grupo de tareas y sin tareas, nunca uno dividido a medias.

### Grupos de tareas

La aprobación crea un `TaskGroup` que contiene una tarea por segmento. El grupo es la *ronda de
trabajo*; las tareas son sus partes:

```
Batch "city centre" (60 assets)
└─ TaskGroup "round 1"
     ├─ AnnotationJob   assets 1–25
     ├─ AnnotationJob   assets 26–50
     └─ AnnotationJob   assets 51–60
```

Un activo comienza en `unannotated`, salvo que ya tenga etiquetas, en cuyo caso comienza en
`annotated`. Consulta [Las correcciones se abren sobre las etiquetas que ya
existen](#corrections-open-on-the-labels-that-are-already-there). Una ronda de revisión posterior
sería un segundo grupo junto al primero, sin cambio de esquema.

## La finalización es derivada

```python
batches.complete(batch.id)  # BatchNotComplete: 2 of 5 jobs still unfinished
```

`complete` lee las tareas y rechaza si alguna está pendiente. En el navegador, el botón **Complete**
del lote está deshabilitado, con la cantidad de fotogramas que faltan por anotar u omitir como
motivo, en vez de ofrecerse y ser rechazado; la API rechaza la misma acción con 409. Derivada no significa automática:
significa que el servicio la recalcula en vez de confiar en la palabra del
cliente, porque un lote completado es lo que permite promover sus activos anotados al Dataset.
`complete` se declara solo mientras todos los activos estén resueltos, así que un `complete`
declarado significa que todas las tareas se pueden cerrar; el servicio aun así rechaza hasta que
cada una lo esté. Pasar una tarea a `completed` es asunto del servicio de tareas (consulta
[jobs.md](jobs.md)); `complete` solo lo lee.

### Terminar cierra las tareas y el lote a la vez

```python
batches.finish(batch.id)  # FinishedBatch(batch=…, jobs_completed=2)
```

`finish` es la llamada para un lote que declara `complete`. En **una sola transacción** inicia cada
tarea `pending` y la completa, completa cada una `in_progress` y deja intactas las `completed` (cada
movimiento a través de `JOB_TRANSITIONS`), y luego completa el lote. Se aplican todas las escrituras
o ninguna. Rechaza a menos que el lote declare `complete` (`batch_actions` sobre el recuento del
lote): `InvalidTransition` cuando el lote no está en `in_annotation`, `BatchNotComplete` mientras
haya un activo sin resolver.

La decisión se toma dos veces: una en la primera lectura y otra bajo el bloqueo de escritura que la
llamada toma entonces sobre el estado del lote, sobre tareas leídas de nuevo bajo ese bloqueo. Un
activo reabierto en cualquier momento entre ambas hace que toda la llamada rechace y deja cada tarea
como estaba. Un cliente que cerrara las tareas con una solicitud a la vez no podría prometer eso:
las tareas cerradas antes del rechazo quedarían cerradas, porque el trabajo completado solo avanza.
`BatchCompleted` sigue a la confirmación, igual que con `complete`, y `jobs_completed` cuenta las
tareas que cerró esta llamada.

## Las correcciones se abren sobre las etiquetas que ya existen

Un lote `completed` no tiene salida, así que la respuesta a "este fotograma está mal" es un **lote
de corrección**: un lote nuevo sobre los mismos activos, que lleva `parent_batch_id` apuntando al
que corrige. Con qué *comienza* ese lote es el tema de esta sección, y es una política establecida
(auditoría G5): la corrección se abre sobre las etiquetas que dejó la ronda anterior.

No se copia nada. Una `Annotation` cuelga de su `asset_id` y de nada más, así que las etiquetas ya
están en el activo:

```python
parent = batches.create_correction(finished.id, "fix the three bad frames", [frame])
batches.approve(parent.id)
(job,) = batches.jobs(parent.id)

annotations.for_asset(job.id, frame)  # the earlier round's boxes, drawn and editable
```

Cada una de esas etiquetas sigue registrando la ronda que la escribió (`Annotation.job_id`) y la
versión del esquema contra la que se evaluó, y que una tarea posterior la vea no reescribe ninguna
de las dos. Una etiqueta que la corrección *edita* se vuelve a sellar con la tarea de corrección y
con la versión fijada propia de la corrección; una que deja intacta conserva ambas.

**Un activo sembrado comienza en `annotated`, no en `unannotated`.** Un activo que muestra tres
cajas mientras una galería lo filtra como "Unannotated" es una mentira, y `annotated` es además el
estado *del que* la máquina de progreso puede salir cuando alguien elimina la última caja. La regla
lee el activo, nunca el linaje: un lote común armado a mano sobre activos ya etiquetados se siembra
exactamente de la misma forma, porque una regla que preguntara "¿es esto una corrección?" se
equivocaría en cualquier caso para el que no se hubiera escrito.

Hay un activo que se lee distinto, y la regla sigue leyendo el activo: un activo cuyas etiquetas son
todas de un modelo (hiciera lo que hiciera con ellas un lote anterior) se abre en `pre_labeled`,
porque un segundo lote no debe ser lo que vuelva promovibles unas predicciones sin revisar. Aquí
solo importa la procedencia; lo que el progreso de una ronda anterior haya dicho sobre el fotograma
no se lee en absoluto. Así, un fotograma confirmado en un lote se abre en `pre_labeled` en uno
posterior armado sobre él, y se vuelve a confirmar ahí. Una edición conserva la procedencia de una
etiqueta (una caja que una persona movió sigue siendo la caja de un modelo), así que un activo cuyas
etiquetas fueron todas hechas por un modelo, ajustadas o no, se abre en `pre_labeled` en un lote
posterior. Una ejecución de reemplazo ahí aun así lo deja intacto una vez que cualquier otro lote lo
haya confirmado, esté abierto o completado, promovido o no: consulta [preetiquetado](#pre-labeling)
para ver la regla y su única excepción.

La consecuencia honesta: `annotated` está en `SETTLED_PROGRESS`, así que **una corrección en la que
todos los activos se sembraron como `annotated` puede completarse sin ninguna edición**. Esa es la
lectura que se busca: una corrección es opcional activo por activo, y la alternativa es obligar a
alguien a volver a declarar un trabajo que nadie cuestionó.

### Corregir una selección de analytics

Un [token de selección](analytics.md#evidence-revisions-and-selection-tokens) nombra activos de un
dataset o de una release, que pueden provenir de varios lotes. `CorrectionService` lo envía a
corrección como **un borrador por cada lote original**: el lote cuya promoción puso por última vez
el activo en el dataset, el que muestra `promoted_by_batch_id`. Cada borrador lleva ese lote en
`parent_batch_id` y de ahí en adelante es una corrección común.

```python
corrections = CorrectionService(workspace)
plan = corrections.plan(token, "fix small signs")  # writes nothing
if plan.can_create:
    created = corrections.create(token, "fix small signs")
```

| Interfaz | Planificar | Crear |
| --- | --- | --- |
| REST | `GET /analytics/selections/{token}/correction-plan?name=N` | `POST /analytics/selections/{token}/corrections` con `name`, 201 |
| CLI | `analytics correct TOKEN --name N --dry-run` | `analytics correct TOKEN --name N` |
| MCP | `get_selection_correction_plan` | `create_selection_corrections` |

El plan lleva `can_create`, `asset_count` (la selección completa), `batches` (`parent_batch_id`,
`parent_name`, el `name` final y el `asset_count` de cada uno) y `left_out` (`reason` y
`asset_count`). Cada activo seleccionado está en un lote o bajo un motivo, el primero que aplique:

| `reason` | El activo |
| --- | --- |
| `not_in_dataset` | ya no está en el dataset, algo que una selección sobre una release puede contener |
| `no_original_batch` | no tiene registrada una promoción por un lote |
| `in_open_batch` | ya está en un lote del proyecto que no está en `completed`; corrígelo ahí |

- Un activo visto en varias apariciones de fotograma cuenta una vez.
- Si resulta un solo lote, toma el nombre tal como se dio. Si son varios, se les añade ` - ` y el
  nombre de su padre, recortado al límite de 255 caracteres y numerado cuando dos seguirían siendo
  iguales.
- La creación vuelve a evaluar todo esto bajo el bloqueo de escritura del almacén y escribe todos
  los lotes o ninguno, de modo que dos envíos superpuestos no pueden tomar ambos un mismo activo.
  Responde los `batches` creados y `left_out`.
- Cuando todos los activos quedan fuera, `can_create` es falso y la creación se rechaza con 409
  `NOTHING_TO_CORRECT`. Enviar dos veces la misma selección termina ahí.
- Un token obsoleto o alterado se rechaza como en
  [cualquier otro lugar](analytics.md#evidence-revisions-and-selection-tokens). No se escribe
  ninguna release.

En el navegador esto es *Correct selection* en la [vista Analytics](analytics.md#the-browser-view).

El registro de la decisión es [Una selección se corrige por lote
original](architecture/decisions/a-selection-is-corrected-per-original-batch.md).

### Lo que proyecta el trunk: un conjunto por activo, nunca uno por ronda

La promoción mueve la **membresía** y nada más, y la semántica de reemplazo se desprende de eso en
vez de implementarse encima:

| Qué pasa en una corrección | Qué proyecta el trunk después |
| --- | --- |
| Se edita una caja | la caja editada, y no también la original |
| Se elimina una caja | nada: la eliminación es expresable |
| Se añade una caja | la adición, junto a lo que se conservó |
| Se deja intacto un activo | exactamente lo que dejó la ronda padre |
| Un activo está en `skipped` | exactamente lo que dejó la ronda padre: omitir es *no declarar nada*, no *eliminar* |

Así, dos lotes completados sobre un activo no acumulan dos rondas; siempre hubo un solo conjunto en
el que podían escribir. Lo que contiene el trunk es lo de quien haya escrito último, en cualquier
orden en que se promuevan los lotes: un comportamiento definido, no una condición de carrera.

**Esa proyección es en vivo**, y es la parte que sorprende: una edición dentro de un lote abierto
llega al trunk cuando se guarda, no cuando se promueve el lote. Lo que la promoción
controla es la membresía, y un activo que ya está en el trunk no necesita una segunda admisión para que sus
etiquetas se muevan. Tomar un snapshot en su lugar significaría que el trunk nombrara anotaciones
además de activos, que es la segunda fuente de verdad que `DatasetMember` existe para rechazar;
consulta [datasets.md](datasets.md).

Una **Release** no se ve afectada en ningún caso. Su manifiesto es un blob congelado y su hash es el
contrato, así que corregir el trunk después no puede alcanzar retroactivamente una ya publicada, ni
siquiera a través de `verify`, que vuelve a leer y a calcular el hash en vez de confiar en la fila.
Esa es la jerarquía de inmutabilidad haciendo su trabajo: las releases son inmutables en contenido,
los lotes `completed` son inmutables en flujo de trabajo y el trunk está vivo.

Sigue abierto, a propósito: un activo presente en varios lotes *comunes* tiene un progreso por tarea
y nada los reconcilia (F14). Esta política rige lo que escribe la promoción, no cómo se coordinan
dos lotes.

## Lo que un lote declara que permite

Cada `BatchOut` lleva `allowed_actions`, derivado en `kernel/domain/capabilities.py` de la misma
tabla y los mismos conjuntos con nombre con los que este servicio hace cumplir las reglas, nunca de
una segunda copia de ellos:

| Estado | Declara | A partir de |
| --- | --- | --- |
| `draft` | `approve`, `edit_membership`, `delete` | `BATCH_TRANSITIONS`, `EDITABLE_STATES`, `DELETABLE_STATES` |
| `approved` | `start`, `repin`, `delete` | `BATCH_TRANSITIONS`, `REPINNABLE_STATES`, `DELETABLE_STATES` |
| `in_annotation` | `complete` (una vez resueltos todos los activos), `repin`, `pre_label`, `delete` | lo anterior, más `PRE_LABELABLE_STATES` y `SETTLED_PROGRESS` sobre el recuento del lote |
| `completed` | `promote`, `create_correction` | `PROMOTABLE_STATES`, `CORRECTABLE_STATES` |

Leer un [plan de preetiquetado](#pre-labeling) no es una acción y no cambia nada, así que ninguna
fila lo declara; se responde en todos los estados de `PLANNABLE_STATES`: `draft`, `approved` e
`in_annotation`.

Seis de las nueve no cambian ningún estado y por eso no aparecen en ninguna fila de
`BATCH_TRANSITIONS`, razón por la cual esos conjuntos tienen nombre en vez de escribirse en línea.
La promoción es el caso más claro: mueve activos al trunk y deja el lote exactamente donde estaba.
`pre_label` se declara solo a partir del estado del lote: si el entorno de ejecución local está
instalado y si el esquema fijado tiene una clase en la que pueda caer una detección no son datos del
lote, y ocultar el control por cualquiera de esos motivos no dejaría dónde mostrar sus rechazos. Un
`JobOut` declara `pre_label` con el mismo criterio, a partir de que la propia tarea esté abierta y
de que lo esté el lote: es la declaración que lee un control que lanza una ejecución, ya que la
ejecución es sobre una tarea.

**`delete` se declara al final, y es la única acción que termina el lote en vez de hacerlo
avanzar.** Se retiró en #331, cuando la regla y `BatchService.delete` eran reales pero nada fuera
del SDK llegaba a ellos: `allowed_actions` es una promesa que un cliente tiene derecho a exigir, así
que declarar una acción que nada puede ejecutar obliga a todo cliente conforme a ofrecer un control
que no puede funcionar. #376 la recuperó con `DELETE /batches/{id}`, la herramienta MCP
`delete_batch` y los dos controles de desbordamiento, todo en un solo cambio, que es lo que pedía la
retirada. El control es el propio `DELETABLE_STATES`, referenciado desde `BATCH_GATES` en vez de
repetido, así que la declaración y el rechazo nunca pueden discrepar.

Así, `completed` es el único estado que no declara `delete`, y ninguna opción lo levanta; consulta
`BatchService.delete` más abajo.

`complete` se declara solo mientras todos los activos del recuento de progreso del lote estén en
`SETTLED_PROGRESS` (la condición que aplica el `complete` de cada tarea), así que todos los
endpoints que publican el lote lo declaran igual. El propio `complete` todavía puede rechazarse: la
finalización se *deriva* de las tareas, y `BatchNotComplete` responde hasta que cada tarea se haya
pasado a `completed`, algo que el recuento no dice. `finish` es la acción que un `complete`
declarado siempre admite, salvo una condición de carrera: también cierra las tareas.

## Preetiquetado

Una tarea de un lote que está en `in_annotation` puede pedirle a un modelo de prompts de texto que
etiquete sus activos **intactos**: `unannotated`, y sin ninguna anotación. La tarea es la unidad
sobre la que se ejecuta: los fotogramas de un lote se particionan en tareas, así que el conjunto de
fotogramas que alcanza una ejecución es una pregunta que solo responde una tarea, y
`JobAction.PRE_LABEL` se declara en una tarea abierta de un lote `in_annotation`. El selector
**Model** lista las conexiones cuyas ofertas declaradas responden al esquema como palabras, como la
propia lista de clases del modelo, o sin prompt, en una forma que admite el esquema fijado del lote
(un modelo al que solo se le pregunta con un clic no es una de ellas). Las demás permanecen en la
lista, deshabilitadas, cada una con el motivo (sin configurar, rechazada por el entorno de ejecución
de esta máquina, o lo que responde en su lugar), y una ejecución igualmente lee el plan del servidor
antes de lanzarse.

Un activo que ya está `pre_labeled` (salvo que a la ejecución se le pida reemplazar, ver abajo),
`annotated`, `skipped`, `review_pending` o `accepted` se pasa por alto, y también uno `unannotated`
que todavía tiene cajas de una persona de una ronda anterior que se omitió y luego se restauró: el
progreso por sí solo no demuestra que esté intacto, ya que esa secuencia no borra nada. En
cualquier caso, una ejecución nunca escribe encima de lo que una persona hizo en esta tarea, y solo
sustituye las etiquetas propias de una ejecución anterior cuando se le pide (ver más abajo el párrafo
sobre la segunda ejecución).

**Un activo que alguien empieza a trabajar mientras una ejecución sigue en curso también se pasa por
alto, sin que sea fatal.** El lote está `in_annotation`, así que ese es el caso normal y no una
condición de carrera: la ejecución lo omite y continúa, y `assets_skipped` en el resultado indica
cuántos fueron.

**El esquema fijado del lote es el prompt.** Al modelo se le pide cada clase que declara el esquema
en la que la respuesta del modelo pueda escribirse (una clase que admite una forma que el modelo
produce), con los mismos nombres de clase que usaría un anotador. Un detector con prompt de texto
responde con texto decodificado a partir de tramos sobre ese prompt, en lugar de elegir de la lista,
así que una respuesta que nombra una de las clases, comparada sin distinguir mayúsculas y
minúsculas, se escribe con la grafía del propio esquema, y una respuesta que no nombra ninguna de
ellas (lo más habitual, un tramo que cruzó el límite entre dos frases) se descarta en lugar de
asignarse por conjetura a alguna de las dos mitades; `regions_discarded` en el resultado indica
cuántas. Una región asignada cuya geometría no se superpone con un activo medido se descarta por
separado, y `regions_out_of_bounds` indica cuántas; los activos sin medir siguen siendo elegibles.
Un esquema sin ninguna clase así se rechaza de entrada; consulta
[inference.md](inference.md#what-a-connection-can-be-asked-for).

**Una clase queda fuera del prompt por cualquiera de tres motivos, y todos se publican.** No admite
ninguna forma que el modelo produzca (`no_producible_geometry`); declara un atributo obligatorio,
para el que una predicción simple no trae valor (`required_attribute`); o, para un clasificador,
otro nombre de clase se lee como la misma palabra del prompt (`name_collision`, con
`conflicts_with` nombrando las demás). Nada de esto se ve en los contadores que reporta una
ejecución (un esquema cuya clase `vehicle` requiere un `color` completa una ejecución, no etiqueta
ningún vehículo, y los conteos no dicen nada sobre el porqué), así que
`GET /batches/{id}/pre-label` responde ambas mitades antes de que empiece una ejecución:
`asked_classes` es el prompt, y `excluded_classes` nombra las demás con cada motivo que aplica a
cada una. Cada clase que declara el esquema que leyó el plan aparece en exactamente una de las dos
listas. Recibe la conexión (`?connection_id=`), porque el prompt es una propiedad del esquema **y**
del modelo (a un segmentador se le puede pedir un esquema de clases poligonales, y a un detector se
le rechaza), y responde `produces`, las formas que escribirá la ejecución; el diálogo lo vuelve a
leer cuando cambia el modelo. Un lote cuyo esquema no tiene ninguna clase que se pueda pedir se
rechaza con el mismo `SCHEMA_HAS_NO_DETECTABLE_CLASS` que responde el lanzamiento, en lugar de
reportarse como un prompt vacío. El plan es una propiedad del esquema del lote (su versión fijada,
o la versión activa en un borrador) y del modelo, así que es el mismo para todas las tareas del
lote y la ruta sigue siendo por lote. En la terminal, `visionset batch pre-label` escribe las
mismas dos líneas en stderr una sola vez, antes del primer pase hacia adelante de la primera tarea.
La herramienta MCP `get_pre_label_plan` responde las mismas dos mitades, y solo allí el plan también
viaja *dentro* del resultado: `pre_label_job` lo devuelve en `plan`, y `pre_label_batch` devuelve
una entrada `items` por tarea, cada una con el suyo, de modo que un agente que no pidió nada de lo
que esperaba nunca necesita una segunda llamada.

**Un plan se puede leer antes de aprobar el lote; una ejecución no puede empezar hasta que esté en
anotación.** El plan es una lectura (no escribe anotaciones, no encola ninguna tarea en segundo
plano, no fija ningún esquema, no cambia el estado del lote y no carga ningún modelo), así que se
responde para un lote `draft`, `approved` o `in_annotation` (`PLANNABLE_STATES`), y se rechaza para
uno `completed` con 409 `BATCH_NOT_IN_ANNOTATION`. Un lote `approved` o `in_annotation` se planifica
contra su versión fijada. Un `draft` todavía no tiene versión fijada, así que su plan usa la versión
**activa** del esquema del proyecto (`schema_version` la nombra) y declara `schema_pinned: false`;
un borrador cuyo proyecto no tiene esquema es 404 `SCHEMA_NOT_FOUND`. El plan de un borrador es
provisional: la aprobación fija la versión que esté activa en ese momento, los activos del borrador
todavía pueden cambiar, y el plan no se guarda en caché: publica una versión del esquema y el
siguiente plan la lee. Comprueba qué clases se le pedirían a un modelo y luego aprueba. Un plan no
son predicciones: en un borrador no se previsualiza ninguna salida del modelo, y el preetiquetado
sigue necesitando el lote aprobado e iniciado (el lanzamiento sobre un lote en borrador o aprobado
se rechaza con 409 `BATCH_NOT_IN_ANNOTATION`, y nada de lo que responde un modelo se guarda contra
un borrador). El lote y su esquema se comprueban antes que la conexión, así que un rechazo sobre el
lote nunca espera a la descarga de un modelo. Planificar igualmente le pregunta a la conexión qué
ofrece, lo que requiere que esté configurada (los pesos de una conexión local descargados, o 409
`INFERENCE_CONNECTION_NOT_SET_UP`), pero no carga nada; una ejecución carga los pesos en el entorno
de ejecución local. Un plan no demuestra que una ejecución vaya a tener éxito. La ruta REST,
`visionset inference plan` y `get_pre_label_plan` son una sola implementación y responden el mismo
plan.

**Lo que escribe una ejecución es cada forma en la que el modelo responde a palabras, salvo que la
solicitud diga cuáles.** Un modelo declara sus ofertas (`ConnectionOut.offers`), y una ejecución
lee las formas de las ofertas que se piden con palabras (`text_detect`): para todos los modelos que
sirve esta compilación, la misma lista que muestra `ConnectionOut.produces`; un modelo que declara
tanto una caja como un polígono responde uno de cada por cada región que encuentra, y la ejecución
escribe una anotación por región emitida sin emparejarlas entre sí, así que una ejecución así
escribe ambas formas para cada detección. `geometries` (el campo de la solicitud en ambos
lanzamientos, el parámetro de consulta `?geometries=` en el plan, el parámetro MCP, y un
`--geometry` repetible en la terminal) limita eso a las formas nombradas: una región con cualquier
otra forma se descarta y se cuenta en `regions_discarded`, y una clase solo se pide cuando admite
una de las formas nombradas, así que una clase solo de polígonos sale del prompt en cuanto salen
los polígonos. Si se omite, cada interfaz se comporta como antes de que existiera el campo. La
selección es por ejecución y no por clase, se comprueba justo después de la conexión en todas las
interfaces, y se conserva en la fila encolada, así que una ejecución reclamada más tarde ejecuta lo
que se pidió. Una región `keypoints` cuyo número de puntos no es el de la especificación de puntos
clave de su clase se descarta y se cuenta de la misma manera, en una ejecución y en un conjunto de
propuestas, y nunca se rellena, trunca ni reordena sobre el esqueleto. Nombrar una forma que el
modelo no produce se rechaza antes de que se ejecute nada (422 `GEOMETRY_NOT_PRODUCED`, con las
formas en las que sí responde), y una lista vacía es un error de validación; ninguno de los dos
casos se convierte en una ejecución que no escribe nada y reporta éxito. El plan reporta el
conjunto efectivo: `produces` es la selección cuando la hay, y `excluded_classes` mueve a
`no_producible_geometry` cada clase que solo las formas excluidas podrían contener. En el
navegador, un modelo que escribe varias formas obtiene una casilla marcada por forma en ambos
diálogos de preetiquetado, y el plan se vuelve a leer con cada marca; un modelo que escribe una sola
forma no obtiene ningún control, y la fila del selector dice qué escribe cada conexión antes de que
se elija.

**Lo que llega entra en `pre_labeled`, nunca en `annotated`.** Nadie lo juzgó, así que llega a su
propio estado editable en lugar de presentarse como trabajo de alguien (consulta
[annotations.md](annotations.md#provenance-is-the-models-own-rule-not-the-services)). Tampoco es
`review_pending`: ese estado es el envío de una persona, a la espera de un revisor que mientras
tanto no puede editarlo, y las conjeturas sin revisar de un detector necesitan corrección mucho más
a menudo de lo que el trabajo terminado de una persona necesita una segunda opinión. Un activo es
una transacción: sus etiquetas y su paso a `pre_labeled` se confirman juntos, así que una ejecución
que se detiene a medias o no tocó un activo o lo ingresó por completo.

**Rechazar una preetiqueta es borrarla.** No existe un verbo de rechazo: borrar las etiquetas del
modelo devuelve el fotograma a `unannotated`, y nada del modelo llega a una release desde él. Un
fotograma así no es un negativo revisado hasta que una persona lo marca como `annotated`, y una
etiqueta dibujada a mano después tiene procedencia `human`.

**Una segunda ejecución amplía la primera, y se le puede pedir que la rehaga.** Una ejecución
simple es una continuación y nada más: como sin la opción solo escribe sobre `unannotated`, volver
a ejecutarla después de una ejecución parcial, una interrupción, o de que una persona haya atendido
algunos activos entretanto no cuesta nada en lo ya escrito. `replace_model_labels` (el campo de la
solicitud, el parámetro MCP, y `--replace-model-labels` en la terminal) amplía ese alcance a todos
los fotogramas que sigan `pre_labeled`: las etiquetas anteriores del modelo se borran allí y las
nuevas llegan en la misma transacción, un fotograma a la vez, así que ningún fotograma queda nunca
vacío ni por un instante. Un fotograma que alguien editó, confirmó u omitió en esta tarea se pasa
por alto diga lo que diga la opción, y también un fotograma que ya está en el dataset o
`annotated`, `review_pending` o `accepted` en **cualquier otro lote**, completado o todavía abierto,
promovido o no: sus etiquetas se confirmaron allí, y una ejecución sobre otro lote no debe
borrarlas (ni las observaciones de track sobre ellas), así que la ejecución lo deja intacto y lo
cuenta en `assets_protected` y no en `assets_considered`. `review_pending` cuenta porque solo
`annotated` llega a él; un fotograma `skipped` en otro lado nunca se confirmó, así que sus
etiquetas del modelo siguen siendo reemplazables.

Lo que cuenta es la confirmación de una **persona**. Un lote creado sobre un fotograma que ya tiene
la etiqueta de una persona lo abre como `annotated` sin que nadie lo haya mirado (consulta las
[correcciones](#corrections-open-on-the-labels-that-are-already-there)); ese estado sembrado solo
cuenta una vez que su lote se completa, porque completar el lote es que alguien lo respalde, como
en #1211. Mientras ese lote está abierto, el estado sembrado no protege nada; que una persona mueva
el fotograma allí (una edición, una confirmación, un paso de revisión) sí lo protege, y también una
[confirmación masiva](jobs.md#confirming-a-jobs-pre-labeled-frames-in-bulk) de los fotogramas
preetiquetados de una tarea: alguien decidió respaldar esas etiquetas, las haya visto o no. La
diferencia se lee del registro de la tarea sobre cuándo alguien movió por última vez el fotograma
(`touched_at`), que la siembra nunca escribe. Un fotograma confirmado en un lote abierto antes de
que existiera ese registro (antes de 0.0.1b3) se lee, por lo tanto, como sembrado hasta que su lote
se completa.

La **primera** escritura de un modelo, sobre un fotograma vacío, también se rechaza cuando promover
otro lote llevaría la etiqueta del modelo al dataset como juzgada. Una ejecución pasa por alto el
fotograma sin consultar al modelo y lo cuenta en `assets_protected` cuando otro lote lo tiene
`annotated`, `review_pending` o `accepted` y ese lote está **todavía abierto**, por confirmación de
una persona, o **completado** mientras el fotograma **aún no está en el dataset**; ahí también
cuenta un estado sembrado. Las escrituras anteriores de esta misma tarea no eximen de nada en este
caso.

Hay dos casos que son límites aceptados, no protegidos:

- **Un fotograma que ya está en el dataset.** Los lotes completados ya no lo rechazan, así que una
  vez borradas sus etiquetas una ejecución puede etiquetarlo de nuevo, y esas etiquetas están en el
  dataset en cuanto se escriben. Publicar una release se rechaza mientras este lote esté abierto,
  salvo que lo consientas; completar el lote levanta esa restricción, incluso si el fotograma se
  omitió en lugar de revisarse
  ([lo que ve una release](datasets.md#what-a-release-sees-of-the-trunk)). Revisa esos fotogramas
  antes de completar el lote.
- **Un fotograma que otro lote abierto solo sembró como `annotated`.** Allí nadie lo ha confirmado,
  así que una ejecución puede etiquetarlo una vez vaciado, y ese lote puede entonces promover la
  etiqueta.

Las razones están en
[la decisión](architecture/decisions/a-model-label-never-enters-a-frame-another-batch-judged.md).

Un fotograma puede estar en varios lotes abiertos a la vez (`create` y `add_assets` no lo
rechazan), y así sigue: crear lotes superpuestos es normal, y rechazarlo trasladaría la misma
pregunta a la membresía. Lo que la superposición no debe hacer es permitir que un lote borre las
etiquetas que la persona de otro lote acaba de confirmar, y luego permitir que ese lote promueva
etiquetas que nadie juzgó (#1212). La confirmación cuenta desde el momento en que se hace, no desde
que se completa su lote, porque el borrado ocurre mientras ambos lotes están abiertos; no se
concilia nada más sobre el progreso de los dos lotes. La tarea de cada lote conserva su propio
progreso para el fotograma: etiquetarlo u omitirlo en uno lo deja `unannotated` en el otro, y
completar el primero no completa ni resuelve el segundo.

Una excepción permite que una ejecución siga pudiendo rehacer su propio trabajo: las etiquetas del
modelo que escribió la ejecución anterior de esta misma tarea siguen siendo reemplazables en un
fotograma así (un fotograma que una corrección vació y esta tarea volvió a preetiquetar), pero solo
cuando esta tarea las escribió **después** de la confirmación del fotograma en todos los demás
lotes. Un lote abierto junto a este puede confirmar exactamente las etiquetas que escribió esta
tarea, así que "son de esta misma tarea" por sí solo no basta. El orden sale de cuándo cada tarea
movió por última vez el fotograma: el registro de esta tarea es su última escritura allí, y cada
etiqueta del modelo en el fotograma data de esa escritura o de una posterior, ya que una ejecución
solo escribe sobre un fotograma vacío o reemplaza todas sus etiquetas del modelo. Un fotograma en
el que esta tarea nunca escribió, o un empate, sigue protegido. Una confirmación sin registro (un
estado sembrado que su lote completado resolvió, o una anterior al registro) no es el juicio de una
persona sobre nada que haya escrito esta tarea, así que no obstaculiza las etiquetas posteriores de
la propia tarea. Un fotograma `pre_labeled` en el que la segunda ejecución no encuentra nada vuelve
a `unannotated`. Tanto el resultado como `pre_label_run` llevan `annotations_replaced`, el conteo
de etiquetas anteriores del modelo que la ejecución sustituyó, y `assets_protected`. El
`progress.pre_labeled` de la tarea, al que apuntan el diálogo Pre-label y las descripciones de las
herramientas MCP, también cuenta los fotogramas protegidos: es una cota superior de lo que alcanza
una ejecución que reemplaza, y `assets_protected` de la ejecución terminada indica cuántos pasó por
alto.

`visionset.inference.pre_label` es la única implementación que ejecutan quien llama desde el SDK,
la API y MCP; consulta [background-jobs.md](background-jobs.md) para el tipo de tarea en segundo
plano `annotation.pre_label` con el que esto se encola por HTTP, y [mcp.md](mcp.md) para la
herramienta síncrona `pre_label_batch`.

Por HTTP, el servidor encola `annotation.pre_label` porque tiene un despachador. En la terminal, y
desde una herramienta MCP, la misma operación se ejecuta en línea porque no hay ningún worker que
reclame una tarea encolada. Una interrupción solo deja activos ingresados completos: las etiquetas
y el estado de progreso de un activo se confirman juntos, y una ejecución posterior considera solo
los activos todavía intactos (más, cuando se le pide reemplazar, los que siguen `pre_labeled`).

**Ejecuciones acotadas, cancelables y reanudables.** Una ejecución sobre una tarea se puede limitar
a una ventana de sus activos en el orden de membresía almacenado de la tarea: `asset_range`
`{start, count}` en `POST /jobs/{id}/pre-label` y en `pre_label_job` de MCP, `--range-start` y
`--range-count` en `visionset job pre-label`. Una ventana abarca de 1 a 1000 posiciones
(`MAX_PRE_LABEL_RANGE`) y termina en el último activo de la tarea; una que empiece después de él, o
que sea más ancha, se rechaza con `INVALID_PRE_LABEL_RANGE` (422) antes de escribir nada. Dentro de
la ventana, la regla de entrada no cambia. Las posiciones pertenecen a una sola tarea, así que los
lanzamientos por lote y por proyecto no aceptan rango y rechazan uno. El rango es parte de lo que
se le pide a una ejecución, así que una ejecución viva sobre otro rango es un conflicto.

Cancelar detiene una ejecución entre fotogramas: el fotograma en curso se confirma o revierte por
completo, no se escribe nada después de que se observa la detención, y la fila queda `cancelled`,
lo que libera de inmediato el único espacio de ejecución viva de la tarea. Reanudar no es una
operación aparte: volver a pedirla sobre la misma tarea ejecuta una fila nueva que recoge solo lo
que sigue intacto, así que un fotograma nunca se ingresa dos veces. Antes de su primer pase hacia
adelante, cada ejecución registra en el `result` de su propia fila, como `fingerprint`, contra qué
se hace: la versión fijada del esquema, la conexión, su modelo y revisión, los umbrales globales y
por clase, las tareas resueltas, el tipo de prompt y las formas, la política de etiquetas, si
reemplaza, el rango, y un digest de los activos de la ventana con sus hashes de contenido. Una
falla lo conserva en la fila, y una caída del proceso también. El primer cambio de etiquetas
confirmado registra ese hecho en la fila en la misma transacción; una ejecución que se sabe que no
escribió nada no obliga a las ejecuciones posteriores a usar sus entradas. Las filas interrumpidas
más antiguas sin esa evidencia siguen imponiendo sus entradas. Un éxito de tarea completa resuelve
las interrupciones anteriores, y un éxito por ventana resuelve las interrupciones anteriores solo
con el mismo fingerprint. Una ejecución de tarea completa sin resolver sigue siendo la referencia;
de lo contrario, lo es la ventana sin resolver más reciente. Una ejecución cuyo fingerprint difiere
del de esa ejecución se rechaza con `PRE_LABEL_INPUTS_STALE` (409), indicando qué cambió, al
lanzarse y de nuevo cuando empieza una fila reencolada, antes de escribir nada, así que una
ejecución interrumpida nunca se reanuda con entradas mezcladas. Pídela tal como se pidió aquella
ejecución para terminarla, o pídela con `replace_model_labels`, que sustituye sus etiquetas sin
revisar y está exenta. En ningún caso se toca nada que una persona haya juzgado.

**Una ejecución viva por tarea, y toda la selección comprobada primero.** Las tres interfaces pasan
por `visionset.inference.prelabel_run`. Un lanzamiento sobre una tarea, un lote o un proyecto
resuelve la conexión, las ofertas, cada lote, tarea y esquema fijado, y cualquier ejecución viva
pedida de otra forma *antes* de que se construya un proveedor o se escriba una fila, así que un
rechazo en una tarea rechaza el lanzamiento y no cambia nada. Una tarea tiene como máximo una
ejecución `queued` o `running`, algo que impone un índice único (migración 35) y no una lectura,
así que se cumple entre el servidor, la CLI y MCP sobre un mismo workspace. Una solicitud que pide
lo mismo (misma conexión, umbral, umbrales por clase, tarea, prompt, formas, política de etiquetas
y `replace_model_labels`) **se une** a la ejecución viva; una que pide cualquier otra cosa se
rechaza con `PRE_LABEL_RUN_CONFLICT` (409) y la ejecución queda como está: espérala, o
[cancélala](#pre-labeling), y vuelve a pedirla. REST sigue respondiendo `202` con una fila por
tarea y `joined` por elemento. Una interfaz en línea reporta cada tarea en un reporte de reparto:
`completed`, `joined`, `failed`, `cancelled` o `skipped`. Que falle una tarea es una línea del
reporte, no una excepción que oculte las demás; las tareas anteriores conservan lo que ingresaron,
así que un lanzamiento sobre varias tareas nunca es atómico. Consulta
[background-jobs.md](architecture/backend/jobs.md#one-live-pre-label-run-per-job).

**Una ejecución reporta lo que escribió, por clase.** `statistics` en el resultado lista, por clase
de etiqueta, las anotaciones que confirmó la ejecución, cuántas de cada geometría, y la confianza
del modelo en ellas: cuántas traían una (`known`) y cuántas no (`unknown`), y luego `minimum`,
`maximum` y `mean` sobre las que sí. Solo cuentan las anotaciones que escribió esta ejecución: no
cuentan una región descartada, fuera de la imagen o rechazada, un fotograma pasado por alto,
protegido o movido por alguien a mitad de la ejecución, una etiqueta existente, ni una etiqueta que
sustituyó una ejecución que reemplaza, así que los conteos por clase suman `annotations_written`.
La confianza es la puntuación propia del modelo, no una probabilidad calibrada; un modelo puede no
reportar ninguna, en cuyo caso los límites y la media son `null` en lugar de un valor inventado, y
nunca se deriva de la visibilidad de los puntos clave. Una ejecución que no escribió nada tiene
`classes` vacío. Una ejecución registrada antes de que existieran las estadísticas no tiene
`statistics` en absoluto, lo que significa "no disponible", no cero. Un lanzamiento sobre varias
tareas las suma por proyecto, con las medias ponderadas por anotación y no promediadas por tarea, y
cuenta las tareas que no las tienen como `statistics_unavailable`. Las estadísticas forman parte
del reporte de lanzamiento y del resultado registrado de la ejecución; `pre_label_run` en `JobOut`
y `BatchOut` no las incluye.

**La tarea recuerda su propia ejecución.** `JobService.latest_pre_label_run` lee de la cola la fila
`annotation.pre_label` que corresponde mostrar para esta tarea (viva o terminada) y la proyecta
como `PreLabelRun`, con el razonamiento de `ConnectionJob`: una ejecución sobrevive a la solicitud
que la lanzó, así que una recarga, una segunda pestaña o una ejecución iniciada en una terminal
solo se pueden mostrar si la propia tarea lo declara. Se cuenta en activos, la unidad con la que
trabaja este manejador, y lleva el resultado que devuelve `run` de `prelabel.py` una vez que la
tarea terminó (`stopped_early`, `assets_labeled`, `annotations_replaced`, `assets_protected`,
`regions_discarded`, `regions_out_of_bounds`), de modo que un cliente puede distinguir una
ejecución cancelada de una tarea intacta. Se deriva, nunca se almacena, y se publica en `JobOut`
como `pre_label_run`, `null` donde nunca hubo ninguna; la fila nombra ambos ID,
`annotation_job_id` para la tarea sobre la que trabaja y `job_id` para la fila de la cola que se
consulta. `BatchOut.pre_label_run` se elige de la misma manera entre las tareas del lote, leída de
la misma cola en una sola pasada por `BatchService.pre_label_runs`, y es de donde un listado de
lotes muestra una marca `pre-labeling…`.

La ejecución que se muestra es la más reciente, con una excepción: cuando esa ejecución tuvo éxito
sin procesar ningún fotograma, porque no quedaba nada por etiquetar, se muestra en su lugar la
ejecución más reciente que sí procesó al menos un fotograma, sin importar en qué estado terminó.
Así las etiquetas conservan el resumen de la ejecución que las escribió. Si ninguna ejecución
procesó nunca un fotograma, se muestra la vacía. La fila de una ejecución que se pasó por alto
sigue en la cola, así que consultarla por su propio ID responde como antes.

**Cancelar una ejecución.** Una ejecución de preetiquetado es la única operación de modelo con algo
que cancelar, y todas las interfaces llegan a la misma fila de la cola.
`JobService.cancel_pre_label(job_id)` encuentra cada fila `annotation.pre_label` viva de la tarea y
llama a `request_cancel` de la cola sobre cada una: REST cancela la fila directamente con
`POST /background-jobs/{pre_label_run.job_id}/cancel`, la CLI con
`visionset job cancel-pre-label JOB`, MCP con `cancel_pre_label`. Cada una alcanza una ejecución
iniciada por cualquier interfaz, tanto si la reclamó el despachador como si una terminal o un
agente la están ejecutando en línea. Lo que sigue es la máquina de estados de las tareas en segundo
plano, no una nueva:

| La ejecución está | Al cancelarla |
| --- | --- |
| `queued` | la deja `cancelled` de inmediato; no se toca ningún activo |
| `running` | activa `cancel_requested`; la ejecución se detiene en un límite entre activos y queda `cancelled`. La marca se lee como máximo dos veces por segundo, así que un modelo rápido puede ingresar unos fotogramas más antes, y una ejecución que ya está en su último activo queda `succeeded` |
| terminada, o no hay ninguna | no cambia nada y responde la tarea tal como está; una tarea desconocida es `JOB_NOT_FOUND` |

Una ejecución cancelada nunca deja un fotograma a medias. Las etiquetas de cada activo y su paso a
`pre_labeled` se confirman en una sola transacción, así que el fotograma en curso queda escrito o
se revierte por completo. Los fotogramas ingresados antes conservan sus etiquetas `pre_labeled`, y
no se toca nada que una persona haya juzgado. Cancelar no deshace nada: elimina o corrige esas
etiquetas como de costumbre, o vuelve a ejecutar para reanudar. Una ejecución en línea también se
detiene cuando quien la llamó cancela: un cliente MCP que cancela la solicitud `pre_label_*`, y
entonces tampoco se inicia ninguna otra tarea de una ejecución por lote o proyecto. En cambio, Ctrl-C en
la terminal interrumpe el comando: el fotograma en curso se revierte y la fila queda `failed`. Otras
dos operaciones toman la respuesta de un modelo y no tienen nada que cancelar. Una propuesta
(`POST .../proposals`, `inference propose`, `propose_annotations`) no escribe nada. Una aceptación
(`.../proposals/accept`, `inference accept`, `accept_proposals`) es una sola transacción que se
aplica completa o no se aplica.

**Más allá de una tarea, la tarea sigue siendo la unidad.** `POST /batches/{id}/pre-label` reparte
un lanzamiento entre las tareas del lote que siguen abiertas, y
`POST /projects/{id}/batches/pre-label` lo reparte entre los lotes del proyecto que están
`in_annotation` (todos, o exactamente los `batch_ids` que nombre) y, dentro de cada uno, entre las
tareas abiertas de ese lote. Por cada tarea, ambos encolan la misma fila `annotation.pre_label`
que encola `POST /jobs/{job_id}/pre-label`, o se unen a ella, y ambos responden `PreLabelFanOutOut`: un elemento por
tarea abierta, con `batch_id`, `batch_name`, `annotation_job_id`, la fila de la cola en `job`, y
`joined` cuando ya había una ejecución en curso para esa tarea. Una tarea terminada se pasa por
alto, así que un lote con todas sus tareas completas no aporta ningún elemento. Cada fila se
consulta, cancela y recuerda por tarea, y `JobOut.pre_label_run` la lee después exactamente como si
esa tarea se hubiera lanzado sola. No hay un total por lote ni por proyecto, porque ninguno es una
sola ejecución. Un lanzamiento por lote se rechaza sobre el lote (409 `BATCH_NOT_IN_ANNOTATION`
para uno que no está abierto); el lanzamiento por proyecto se rechaza entero, de entrada, y ningún
rechazo crea una fila: un lote nombrado que está fuera del proyecto (404), un lote nombrado que no
está abierto o un proyecto sin ningún lote abierto (409 `BATCH_NOT_IN_ANNOTATION`; un `batch_ids`
vacío no nombra nada y se rechaza igual), o cualquier lote seleccionado cuya versión fijada no
tenga ninguna clase en la que se pueda escribir una forma que el modelo produce (409
`SCHEMA_HAS_NO_DETECTABLE_CLASS`, nombrando el lote, para que se pueda excluir por nombre). Los
activos que no están en ningún lote no se alcanzan: las etiquetas de un modelo se escriben a través
de una tarea abierta, así que en ese caso la respuesta es crear un lote primero.
`visionset batch pre-label` y `visionset project pre-label`, y las herramientas MCP
`pre_label_batch` y `pre_label_project`, ejecutan la misma
selección en línea, una tarea tras otra.

### Elegir la tarea y el tipo de prompt

Un modelo puede responder más de una pregunta. Una ejecución, su plan y una propuesta aceptan una
`task` opcional (una de las tareas que ofrece el modelo, como `detect`, `segment` o `classify`) y
un `prompt` opcional que indica cómo se pide el esquema: `text_detect` envía los nombres de clase
como palabras, `class_list` los nombra a partir de la lista cerrada de clases del propio modelo, y
`unprompted` no pide nada, para un modelo que responde sobre la imagen completa. Si se omiten, una
ejecución pide exactamente como siempre. El plan reporta lo elegido como `prompt` y `tasks`, y
`class_geometries` lista cada clase pedida con las formas en las que se escribirá; la ejecución usa
ese mismo plan. Una tarea o un prompt que el modelo no ofrece se rechaza (`UNSUPPORTED_TASK`,
`UNSUPPORTED_PROMPT`) antes de cargar un modelo, y no se encola nada. Un modelo `class_list` cuyas
clases propias no coinciden con ninguna de las del esquema se rechaza más tarde, con
`UNSUPPORTED_PROMPT` en la primera imagen de la ejecución una vez cargado el modelo: la ejecución
falla y no escribe nada. `point_suggest` no se puede pedir sobre un esquema; responde un clic a la
vez.

Una ejecución o una propuesta que solo clasifica también acepta `label_policy`: `multi_label`, el
valor predeterminado, escribe cada clase cuya etiqueta de imagen puntúa al menos el umbral;
`single_label` escribe como máximo una etiqueta de imagen por imagen, la clase con la puntuación
más alta. `single_label` en una ejecución que además encuentra regiones se rechaza con
`UNSUPPORTED_TASK` antes de cargar un modelo. Cuando se omite `minimum_confidence`, una ejecución
que solo clasifica aplica `0.001` en lugar de `0.35`: la puntuación de una etiqueta zero-shot es
una similitud cruda entre imagen y texto, no una probabilidad, y las respuestas correctas quedan
muy por debajo del umbral de un detector (consulta
[inference.md](inference.md#what-a-connection-can-be-asked-for)). La fila de la ejecución registra
el umbral aplicado. Un modelo que devuelve más de lo que permiten la política o el umbral queda
sujeto a ambos.

### Umbrales de confianza por clase

Un umbral es un corte sobre una puntuación del modelo y nada más. La puntuación no está calibrada:
no es una probabilidad, no hay calibración disponible, y un umbral de 0.6 no significa "60% de
probabilidad de estar bien". Un umbral tampoco acepta nada nunca: todo lo que lo supera se escribe
como `pre_labeled` y espera a una persona, como toda preetiqueta.

Una ejecución toma un umbral para todas las clases (`minimum_confidence`) y puede dar a clases
nombradas un umbral propio (`class_minimum_confidence`: nombre de clase a un número en [0, 1]), que
reemplaza al global solo para esa clase. Una clase que el mapa omite conserva el umbral global, así
que una solicitud sin el mapa se comporta exactamente como antes. Una puntuación igual a su umbral
se conserva, tanto con el umbral por clase como con el global. Los nombres son nombres de clase del
esquema, comparados exactamente, sin importar cómo las llame el modelo: la ejecución primero asigna
la respuesta del modelo a una clase y la corta por el umbral de esa clase. Un umbral nunca alcanza
a una clase que la ejecución no escribiría: un nombre que la versión fijada del esquema no declara
se rechaza con `LABEL_CLASS_NOT_IN_SCHEMA`, y una clase declarada que el plan deja fuera (consulta
las clases excluidas del plan) o un valor que no es un número finito en [0, 1] se rechaza con
`INVALID_CONFIDENCE_FLOOR`, ambos antes de cargar cualquier modelo. Un lanzamiento sobre varios
lotes comprueba el esquema fijado de cada lote, así que un solo lote sin una clase nombrada rechaza
todo el lanzamiento. Bajar una clase por debajo del umbral global funciona porque al modelo se le
pide con el umbral más bajo en juego; los cortes por encima de él se hacen después.

Una anotación preetiquetada registra el umbral que superó en `inference.minimum_confidence`: el de
su clase si se definió uno, y si no, el global. `null` significa no registrado: una etiqueta escrita
antes de que existiera el campo, o por algo distinto de una ejecución de preetiquetado o una
propuesta aceptada. Sin un mapa, una ejecución escribe las mismas etiquetas que antes; ahora su
procedencia también registra el umbral global. Dos ejecuciones que solo difieren en los umbrales
por clase son solicitudes distintas: una se rechaza con `PRE_LABEL_RUN_CONFLICT` mientras la otra
está viva, y dos idénticas se unen. El payload de la fila de la ejecución lleva el mapa.

`visionset batch pre-label`, `project pre-label` y `job pre-label` aceptan
`--class-minimum-confidence CLASS=FLOOR`, repetido; `pre_label_batch`, `pre_label_project` y
`pre_label_job` aceptan `class_minimum_confidence` como un objeto. Los cuerpos REST de
`POST /batches/{id}/pre-label`, `POST /jobs/{id}/pre-label` y
`POST /projects/{id}/batches/pre-label` aceptan el mismo objeto, comprobado y rechazado como arriba,
y unido o rechazado con `PRE_LABEL_RUN_CONFLICT` (409) como cualquier otro campo.

La forma de rechazar un valor fuera de rango depende de la puerta de entrada. Por REST, un umbral
por clase fuera de [0, 1] es 422 `INVALID_CONFIDENCE_FLOOR` de la propia ejecución, mientras que un
`minimum_confidence` global fuera de rango es 422 `VALIDATION_ERROR` de la validación de la
solicitud. La CLI rechaza un umbral por clase fuera de [0, 1] como `INVALID_CONFIDENCE_FLOOR`. MCP
rechaza un umbral por clase fuera de [0, 1] en el esquema de sus argumentos, antes de la llamada,
así que no se devuelve ningún sobre de error `INVALID_CONFIDENCE_FLOOR`. Una clase declarada que la
ejecución no escribe es `INVALID_CONFIDENCE_FLOOR` en todas las puertas.

**Las propuestas aceptan los mismos umbrales.** Una solicitud de
[propuesta](#proposing-before-writing) (`POST /jobs/{job_id}/assets/{asset_id}/proposals`,
`inference propose --class-minimum-confidence CLASS=FLOOR`, `propose_annotations`) acepta
`class_minimum_confidence` con el mismo significado, límites, comprobaciones y rechazos, para un
modelo y para una cadena de modelos. En una cadena, los umbrales cortan las cajas del detector y
reemplazan el umbral del detector dondequiera que se haya definido (el `minimum_confidence` de la
solicitud o el parámetro de la etapa del detector); el umbral de un segmentador nunca es por clase.
El `origin` de la propuesta registra con qué se cortó: `class_minimum_confidence`, y
`minimum_confidence` para un modelo (`null` para una cadena, cuya etapa de detector lo registra).
Ambos forman parte del ID de cada propuesta, así que un origin reenviado con otro umbral es
`PROPOSAL_MISMATCH`; un origin creado antes de que se registraran los umbrales no lleva ninguno de
los dos y se sigue aceptando, y sus etiquetas no registran umbral. Superar un umbral no acepta
nada: una propuesta se guarda solo mediante una aceptación explícita, y la etiqueta registra
entonces el umbral de su clase, o si no el global, en `inference.minimum_confidence`. Una solicitud
sin umbrales sigue pidiendo y conservando lo mismo que antes, pero el origin de un solo modelo ahora
lleva su umbral global, así que los ID de sus propuestas difieren de los que derivaba una versión
anterior; los de una cadena no cambian.

### Proponer antes de escribir

Una ejecución escribe lo que encuentra el modelo. Una propuesta no:
`POST /jobs/{job_id}/assets/{asset_id}/proposals` (`inference propose`, `propose_annotations`) le
pregunta al modelo sobre un activo de una tarea bajo el mismo plan y devuelve lo que escribiría (la
clase, la etiqueta propia del modelo, la confianza y la geometría en los píxeles nativos del
activo), sin almacenar nada ni mover ningún progreso. Una etiqueta de imagen completa que el activo
ya tiene, la haya escrito quien la haya escrito, no se vuelve a proponer, porque aceptarla sería
`DUPLICATE_CLASSIFICATION_TAG`; con `single_label`, un activo que ya tiene cualquier etiqueta de
imagen no recibe propuesta, así que la etiqueta de una persona nunca se enfrenta con una rival.
Ambos casos se cuentan en `regions_already_tagged`. Una ejecución aplica la misma regla a un
fotograma etiquetado desde que empezó, y a una segunda etiqueta de la misma clase en una sola
respuesta; cuenta lo que descarta en `regions_discarded`. Un fotograma que una ejecución que
reemplaza encuentra etiquetado desde que empezó se omite, y conserva las etiquetas del modelo que
habría reemplazado.

Una propuesta que repite una etiqueta almacenada, como cuando se vuelve a preguntar al mismo
modelo, igualmente se devuelve y su ID aparece en `already_labeled` del conjunto. Repite una cuando
la clase y el tipo de forma son iguales y ambas se superponen al menos en 0.95 (IoU: de las cajas,
o de los píxeles que encienden dos polígonos o máscaras); una caja rotada, una polilínea, una pose
u otra forma sin esa medida debe ser idéntica. El listón es alto para que objetos distintos muy
juntos se sigan ofreciendo como nuevos. No se rechaza nada: la aceptación guarda lo que se le
envía. Lo que deja fuera las listadas es el valor predeterminado de cada interfaz:
*Accept all shown* en el navegador e `inference accept` sin `--only` las omiten e indican cuántas,
*Detect all* y *Detect and outline* empiezan con ellas excluidas, y a un agente se le indica que lo haga.
Seleccionar una a mano, o nombrarla con `--only`, la guarda. Una forma obtenida con un clic en el
navegador se marca con la misma regla, pero sigue elegida, porque una persona señaló ese objeto.

Una propuesta `text_detect` puede pedir una clase con tus propias palabras: `phrases` (`--phrase
PHRASE=CLASS`) asigna cada frase a una clase del esquema fijado, una clase sin frase se pide con su
propio nombre, y la `label` de cada propuesta es la frase con la que se encontró. Consulta
[frases](visual-prompts.md#phrases-mapped-onto-classes).

Una propuesta también puede preguntar a dos modelos, uno tras otro: las cajas de un detector
delineadas por un segmentador, un polígono por detección, con ambas etapas registradas. Consulta
[delinear lo que encuentra un detector](inference.md#outlining-what-a-detector-finds).

Aceptar guarda una selección en una sola escritura, o nada de ella: `.../proposals/accept`
(`inference accept`, `accept_proposals`) recibe de vuelta, sin cambios, el `origin` del conjunto de
propuestas y las propuestas elegidas. Con `intent: unreviewed`, el valor predeterminado, ingresan a
un activo intacto como `pre_labeled`, exactamente como lo haría una ejecución; `reviewed` indica
que una persona las miró y las acepta, y el activo queda `annotated`. De cualquier modo llevan
`provenance: model`, el `model_ref` del modelo y su `confidence`, y nunca se reemplaza una etiqueta
almacenada. Cada una también registra cómo se hizo, como `inference`: el modelo de la conexión y su
revisión exacta, la tarea cuya oferta produjo su forma, el tipo de prompt y el driver
(consulta [anotaciones](annotations.md#provenance-is-the-models-own-rule-not-the-services)). Una
ejecución de preetiquetado escribe el mismo registro. El contenido del prompt no se almacena.

Una propuesta no se conserva en ningún lado entre las dos llamadas, así que la aceptación la
comprueba. Su ID se deriva de aquello contra lo que se hizo y de lo que dice, y pasa a ser el ID de
la anotación: una propuesta editada se rechaza con `PROPOSAL_MISMATCH`, una hecha contra píxeles,
una versión fijada del esquema, una revisión de modelo o un driver que desde entonces cambiaron
con `PROPOSAL_STALE`, y aceptar la misma propuesta dos veces la guarda una sola vez y la cuenta en
`already_accepted`. Para conservar una versión modificada, escríbela como una anotación común. Dos
regiones idénticas comparten un ID y se proponen una sola vez.

De esas reglas se desprenden tres casos límite:

- La idempotencia se mantiene solo mientras la etiqueta está almacenada. Volver a aceptar después
  de que una persona borró la etiqueta la escribe otra vez.
- `unreviewed` necesita un activo intacto que [ningún otro lote proteja](#pre-labeling). Después de
  aceptar la propuesta A, aceptar `[A, B]` como `unreviewed` es `ASSET_NOT_WRITABLE` (el activo ya
  está `pre_labeled`) y no se escribe nada; acepta B como `reviewed`, o escríbela como anotación.
- Aceptar A como `reviewed` después de haberla aceptado como `unreviewed` no escribe nada
  (`already_accepted: 1`) y el activo sigue `pre_labeled`. Confirmar el fotograma es lo que lo
  mueve.

`reviewed` es la decisión de una persona. Un script o un agente lo pasa solo cuando esa persona
aceptó explícitamente estas propuestas; no escribe nada que no pudiera escribir una escritura de
anotación común.

## Qué anuncian la aprobación y la finalización

`approve` y `complete` publican cada uno un [evento de dominio](events.md): `BatchApproved`, que
lleva la versión fijada y los ID de las tareas, y `BatchCompleted`, que es el anuncio de que este
lote ya se puede promover. `finish` publica el mismo `BatchCompleted`. Ambos se disparan *después*
de que la transacción se confirma, así que un suscriptor nunca ve una partición que se revirtió y
un suscriptor que lanza una excepción no puede revertirla. `start` no anuncia nada: no congela ni
termina ningún trabajo.

## Eliminar un lote

Protegido por un parámetro, como toda operación destructiva del kernel:

```python
batches.delete(batch_id)  # ConfirmationRequired
batches.delete(batch_id, confirm=True)  # gone
```

La cascada es la de la base de datos: toda clave foránea hacia el subárbol del lote es
`ON DELETE CASCADE`, así que una sola sentencia se lleva los grupos de tareas, las tareas, su
progreso por activo y las filas de membresía.

**Las anotaciones no se tocan.** Dependen de los activos, no de los lotes, así que eliminar la
unidad de trabajo nunca elimina el trabajo. Tampoco se tocan los activos ni ningún blob; consulta
[projects.md](projects.md) para saber por qué los blobs nunca se eliminan.

**Un lote `completed` no se puede eliminar, y ninguna opción lo levanta.**

```python
batches.delete(finished_batch_id, confirm=True)  # BatchImmutable
```

`DELETABLE_STATES` es todo lo demás. `BATCH_TRANSITIONS` ya declara que un lote completado no tiene
salida; una eliminación que aun así vaciara uno sería una salida por la puerta trasera, y se
llevaría consigo el registro: qué activos se etiquetaron, contra qué versión fijada del esquema, y
cuáles se omitieron deliberadamente. La promoción, las releases y cualquier corrección posterior se
leen contra eso.

La comprobación de estado se ejecuta **antes** que la de confirmación, así que el rechazo nunca
menciona `confirm=True` como un remedio que no funcionaría.

El estado se comprueba de nuevo donde se escribe la eliminación, bajo el bloqueo de escritura: un
lote completado después de que la eliminación lo leyó lanza `BatchImmutable` en lugar de
desaparecer, y un `complete` que encuentra su lote eliminado lanza `BatchNotFound` y no anuncia
nada.

`ConfirmationRequired` y `BatchImmutable` son dos errores a propósito, y el segundo no es una
subclase del primero: de lo contrario, quien captura "necesitas una opción" y reintenta con la
opción entraría en un bucle. Es el mismo diseño que ya justifica `SchemaChangeWouldOrphan`.

## En la terminal

```bash
visionset batch list --project road-signs
visionset batch create --project road-signs --name curated --asset "$ASSET"
visionset batch show "$BATCH"
visionset batch add-assets "$BATCH" --asset "$ASSET"
visionset batch remove-assets "$BATCH" --asset "$ASSET"
visionset batch repin "$BATCH" [--allow-destructive]
visionset batch delete "$BATCH" [--yes]
visionset batch approve "$BATCH" --jobs-of 100 [--start]
visionset batch start "$BATCH"
visionset batch pre-label "$BATCH" CONNECTION [--minimum-confidence FLOAT] [--class-minimum-confidence CLASS=FLOOR]... [--replace-model-labels] [--geometry SHAPE ...]
visionset batch complete "$BATCH" [--promote]
visionset batch finish "$BATCH" [--promote]
visionset batch promote "$BATCH"
```

Cada uno es una llamada al servicio, y el listado incluye los conteos de progreso porque el nombre
y el estado de un lote no dicen si alguien empezó a trabajarlo. Su tabla muestra `PRE_LABELED`
junto a `ANNOTATED` y `SETTLED`: un lote que etiquetó un modelo marca 0 en esas dos hasta que
alguien juzga las etiquetas, así que sin ella una ejecución que funcionó parecería una que no hizo
nada. Para conservar las etiquetas del modelo sin revisión, `visionset job confirm-pre-labeled`
resuelve los activos `pre_labeled` de una tarea en una sola llamada (consulta
[jobs.md](jobs.md#confirming-a-jobs-pre-labeled-frames-in-bulk)). `--start` y `--promote` son el
siguiente comando hecho en la misma ejecución (`approve` y luego `start`, `complete` o `finish` y
luego `promote`), e `ingest --start` es `approve` (una tarea) y luego `start` sobre el lote que
llenó. No se añade ninguna transición para ellos: `start` solo necesita `approved` y `promote` solo
`completed`, así que la segunda llamada es legal siempre que la primera haya tenido éxito, y cada
una confirma por su cuenta. Si se rechaza el segundo paso, queda el estado del primero y la salida
lo nombra. Las herramientas MCP llevan el mismo par como parámetros `start` y `promote`, reportados
de vuelta como `started` y `promoted`.

**`--jobs-of N` es `BySize`; sin opción, el lote se convierte en una sola tarea.** No hay ninguna
opción para `BySegments`, y es una decisión, no una omisión: su propio contrato es que quien llama
ya decidió la división, y el único cliente que alguna vez tiene una partición exacta es un programa,
que dispone del SDK y de la API. Además, es la única partición que puede estar *mal*, con cuatro
rechazos distintos, y ponerla detrás del entrecomillado de tuplas de UUIDs de una shell es una forma
de toparse con todos. Si alguna vez se necesita, llegará como `--segments FILE.json`.

`--jobs-of` lleva `min=1` en la capa de Click, porque `BySize.size` es `gt=0` y un error de pydantic
no es un `VisionSetError`: imprimiría un traceback en lugar de una frase.

**`create`, `add-assets`, `remove-assets`, `repin`, `show` y `delete` son cada uno una llamada a
`BatchService`**, así que un usuario que solo usa la CLI puede armar, volver a fijar y descartar un
lote sin una ingesta ni un lote de corrección. `delete` pregunta salvo que se pase `--yes`, y un
lote `completed` se rechaza antes de que se haga cualquier pregunta, porque ninguna confirmación
levanta `BATCH_IMMUTABLE`. Ninguna de las dos ediciones de membresía elimina un activo.

`promote` está aquí y no bajo un grupo de dataset porque `DatasetService.promote` toma un ID de
*lote* y deriva de él el dataset: el mismo razonamiento que sigue su ruta.

## Por HTTP

La [API](api.md) es este servicio sin la mitad de curaduría.

```
GET  /projects/{id}/batches                          → 200 BatchPage
GET  /batches/{id}                                   → 200 BatchOut, with per-state counts
                                                        and the pre_label_run to show
POST /batches/{id}/approve   { "partition": … }      → 200 BatchOut
POST /batches/{id}/start                             → 200 BatchOut
POST /batches/{id}/repin?allow_destructive=          → 200 BatchOut
POST /batches/{id}/complete                          → 200 BatchOut
POST /batches/{id}/finish                            → 200 BatchFinishedOut, the batch and
                                                        jobs_completed
GET  /batches/{id}/pre-label?connection_id=&geometries=   → 200 PreLabelPlanOut, the prompt,
                                                        every class left out of it, and
                                                        `produces` (the selection, if one)
POST /batches/{id}/pre-label { "connection_id": …, "minimum_confidence": …,
                               "replace_model_labels": …, "geometries": …,
                               "label_policy": … }
                                                     → 202 PreLabelFanOutOut, one row per open
                                                        job; `POST /jobs/{id}/pre-label` is the
                                                        same launch over a single job
POST /batches/{id}/promote                           → 200 AssetPage, the assets that entered
GET  /batches/{id}/jobs                              → 200 JobPage
GET  /batches/{id}/assets?limit=&offset=&progress=&sort=   → 200 BatchAssetPage

POST   /projects/{id}/batches  { "name": …, "asset_ids": […] }  → 201 BatchOut
POST   /batches/{id}/assets    { "asset_ids": […] }             → 200 BatchMembershipOut
DELETE /batches/{id}/assets?id=&id=                             → 200 BatchMembershipOut
DELETE /batches/{id}?confirm=true                               → 204
```

`progress` se repite por estado y acota `total` junto con él; `sort=confidence` pone primero el
fotograma cuya etiqueta del modelo más débil puntúa más bajo, los sin puntuación al final, y los
empates en orden de membresía. Cada elemento lleva `annotation_count`, `min_confidence`,
`model_count` (etiquetas escritas por un modelo, con o sin puntuación), `unscored_model_count` (las
de ellas sin puntuación, que `min_confidence` no puede mostrar, ya que solo lee etiquetas con
puntuación), `classes` y `model_classes` (las clases distintas en el activo, y entre las etiquetas
del modelo, ordenadas), y junto a `allowed_actions` las `withheld_actions` que un fotograma
escribible todavía rechaza ([tareas](jobs.md#what-a-job-and-an-asset-say-they-allow)), y
`observed`: cada anotación del activo que observa un track, de cualquier fuente, con la clase a la
que ese track la limita
([anotaciones](annotations.md#a-track-observes-annotations-an-annotation-knows-nothing-of-tracks)).

**En el caso normal, un lote nace de una ingesta**, y eso no ha cambiado: una ejecución de ingesta
pone lo que reunió en un lote (`batch_name` para uno nuevo, `batch_id` para unirse a un borrador
existente; consulta [ingest.md](ingest.md)). Lo que un cliente de galería necesitaba y la API no
tenía era curar uno a mano, así que la creación llegó con #312 y la edición de membresía con
#281, y **la eliminación de un lote llegó con #376**: la última de las tres, y la que tuvo que
esperar a que alguien la pidiera.

`DELETE /batches/{id}` usa el mismo control `?confirm=true` que todas las demás rutas
destructivas, y responde 409 `BATCH_IMMUTABLE` para un lote `completed`, esté o no la opción. La
comprobación de estado se ejecuta primero, deliberadamente: un rechazo que mencionara
`confirm=true` como remedio estaría mencionando una opción que no funciona.

### Editar la membresía

Ambas rutas son solo para `draft`, que es lo que declara `edit_membership` en los `allowed_actions`
de un lote: lee la declaración, no la vuelvas a derivar. Pasado `draft` responden 409
`BATCH_NOT_EDITABLE`, y ninguna opción lo levanta: el lote ya está dividido en tareas contra un
esquema fijado, así que un activo añadido no pertenecería a ninguna tarea y uno quitado dejaría
una tarea describiendo trabajo que ya no existe. A partir de entonces, la forma de excluir un activo
es marcarlo como `skipped`.

Los ID van en un **cuerpo** para añadir y en **parámetros de consulta repetidos** para quitar: la
forma que eligió `DELETE /jobs/{id}/annotations`, porque un cuerpo de solicitud en DELETE es legal
en OpenAPI 3.1 y suficientes proxies lo eliminan como para que sea mala idea exigirlo. Ambos
rechazan una lista vacía: una edición que no nombra ningún activo sería un 200 que no hizo nada, y
quien llama lo lee como éxito.

La respuesta es el lote **y** `changed`, los ID que esta llamada realmente escribió:

```json
{ "batch": { "asset_count": 47, "…": "…" }, "changed": ["…", "…"] }
```

Ambas direcciones son idempotentes, y `changed` es lo que hace que eso sea legible en lugar de
perder información: añadir un activo que el lote ya contiene, o quitar uno que no contiene, es un
`200` con `"changed": []`. Reportar solo el estado final dejaría indistinguibles "se quitaron 3" y
"3 ya no estaban".

**Quitar la membresía no es eliminar un activo.** El activo permanece en su proyecto, conserva sus
anotaciones y su blob, y sigue en todos los demás lotes que lo incluyen. Eliminar un activo de un
proyecto no es una operación que esta API tenga.

El ciclo de vida *sí* está en la API pública, porque nada posterior es alcanzable sin él: una
anotación solo se puede escribir en un lote que está `in_annotation`. Cada paso conserva el rechazo
que este servicio ya hace: aprobar algo que no es borrador e iniciar algo sin aprobar son 409
`INVALID_TRANSITION`, un lote vacío es 409 `EMPTY_BATCH`, un proyecto sin esquema que fijar es 404
`SCHEMA_NOT_FOUND`, y un lote con una tarea sin terminar es 409 `BATCH_NOT_COMPLETE` en
`complete`. `finish` responde 409 `BATCH_NOT_COMPLETE` para un activo sin resolver y 409
`INVALID_TRANSITION` fuera de `in_annotation`.

El **listado de activos fue la primera colección paginada de la API**, y un lote de cincuenta mil
fotogramas es la razón; el listado propio del trunk es la otra. `limit` y `offset` acotan la
*respuesta*, nunca la lectura: `total` es el tamaño del lote entero, así que un cliente pagina
hasta haber visto `total` elementos en lugar de hasta que el total cambie. Cada elemento lleva la
tarea que lo contiene y el punto al que llegó, ambos null mientras el lote es un borrador, porque un
borrador no tiene tareas. Ese par es una proyección sobre `assets` y `jobs`, no una consulta nueva;
la partición es exacta, así que cada activo aparece en exactamente una tarea.


## En el navegador

La tabla Batches de Overview lista los lotes de un proyecto, y el panel de un lote junto a ella
ofrece las acciones que permite la fila de `BATCH_TRANSITIONS` en la que está el lote; nunca una
reversión, porque no existe. Un lote no muestra versión fijada del esquema hasta la aprobación, ya
que es entonces cuando se fija. El diálogo de aprobación ofrece `single` y `by_size`;
`by_segments` es del SDK y de la API. Consulta
[ui.md](ui.md#batches-and-a-machine-that-only-goes-forwards).
