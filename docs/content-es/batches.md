# Lotes

Unas ventajas de proyecto de grupos de lote a una ronda de obra de anotación. Mientras el lote es un borrador ,
 puedes añadir y sacar ventajas. La aprobación fija afiliación, particiones las ventajas a trabajos,
y clava la anotación activa *schema. Inicio el lote aprobado para abrir él para anotación.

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

## El *lifecycle es una mesa, y  es un-manera

```
draft ──approve──> approved ──start──> in_annotation ──complete──> completed
```

*`BATCH_TRANSITIONS` En *`kernel/domain/batch.py` es la totalidad de qué es legal; el servicio
consulta él más que reafirmar él en guardias, y cualquier cosa ausente cria
*`InvalidTransition` nombrando donde el lote *puede* ir de ahí.

*`start` Es siempre alguien es ley explícita  - *`batches.start`, el CLI  *`batch start` o
*`--start`, o un *`Start annotating` control en el navegador. Inaugural uno de un *`approved` los marcos o los escáners del
 lote para mirar en él nunca empieza el lote: la página de anotación abre leída-único hasta
aquel control está pulsado.

no hay ninguna ruta atrás a *`draft`. Un lote  *schema la versión está clavada en la aprobación y sus
trabajos son ya *partitioned contra aquel alfiler, así que reabriendo la afiliación silenciosamente invalidaría
 la obra ya hecha. Haciendo otro lote es barato; *un-helado uno no es.

## La afiliación es editable en *`draft` y en ninguna parte más

*`add_assets` Y *`remove_assets` criar *`BatchNotEditable` de *`approved` *onward. Después de que
aprobación el lote ha sido cortado a trabajos: añadiendo una ventaja dejaría él en ningún trabajo, y
sacando un dejaría un trabajo que describe obra que ya no existe.

Aquellos controles contra una aprobación concurrente también. Una afiliación edita aguanta el lote  *`draft` estado
hasta que  comete (*`UnitOfWork.set_batch_state`, *guarded en el estatal lo leído), y *`approve`
movimientos el estatales primero y sólo entonces lee los miembros él particiones. *Whichever Comete el segundo
ve el otro: un editar después de que la aprobación cria *`BatchNotEditable`, y una aprobación después de un editar
particiones la ventaja  añadió.

La afiliación es un **que** añade conjunto una ventaja el lote ya los controles cambia nada, y
sacando un no aguanta es un no-*op. El orden es las ventajas de orden  era primero añadió. Cada
ventaja tiene que pertenecer al proyecto del lote, más *`AssetNotFound`.

Leyéndolo atrás es *`batches.assets(batch_id)`, el cual contesta con el *`Asset` filas en aquel
orden almacenado - *`DatasetService.assets` sobre el tronco, aplicado a un lote.  Es qué "qué
que *ingest de hecho reunir" está contestado, y un miembro cuya ventaja no es almacenada es
*`WorkspaceCorrupt` más que una lista silenciosamente más corta: *`batch_asset.asset_id` *cascades de
*`asset`, de modo que no puede pasar mientras los tonos extranjeros son encima, y un lote tranquilamente aguantando menos de
 dice es peor que una negativa.

Excluyendo una ventaja después de que la aprobación es una ley diferente :  es marcado ***`skipped`**, un por-decisión
de progreso de la ventaja el récord mantiene más que una afiliación edita aquello lo borra. Alguien
decidió no para etiquetar aquella ventaja, y que la decisión vale más de una lista ordenada. El
progreso los declara pertenece al servicio de trabajo - ver [trabajos.*md](jobs.md).

## La aprobación clava el *schema versión

*`Batch.schema_version` Es *`None` mientras un borrador, y puesto una vez en aprobación de la** versión activa de
**el proyecto. Nunca sigue ** la versión activa:

```python
batches.approve(batch.id)  # pins version 2
schemas.create_version(project.id, wider)  # → version 3
batches.get(batch.id).schema_version  # still 2
```

Un *schema aquello evolucionó *mid-el lote cambiaría las reglas debajo obran ya en vuelo, el cual es
exactamente lo que *versioning existe para impedir. El alfiler es el contrato de validación  para este lote es
en-obra de progreso: cada anotación escrita a sus trabajos está validado contra la versión clavada,
no en contra cualquier cosa es más nueva.

Aprobando un proyecto que tiene no *schema cria *`SchemaNotFound`. Creando versión 1 aquí sería
 una segunda puerta a un *schema, y [*schemas.*md](schemas.md) Ha sólo uno.

## El alfiler sigue una versión de ensanchar en su propio

**Una versión que sólo ensancha el contrato mueve cada lote abierto a él**, en la misma
 transacción que lo publica (#381). *`create_version` Respuestas con la
versión *y* los lotes  movió:

```python
published = schemas.create_version(project.id, [*current, LANE])
published.published.version  # 2
published.advanced_batches  # every batch that was `approved` or `in_annotation`
```

La riña de seguridad es la regla entera , y  es una construcción  más que una
póliza: *`diff_classes` las respuestas *hace una anotación válida bajo la estancia de
versión vieja válida bajo el nuevo un?*, y cuándo  contesta sí un contrato más ancho no puede
invalidar cualquier cosa ya dibujado. Tan  hay nada en esta ruta para un paso
manual para proteger — y lo que el coste de paso manual era que una clase publicada mientras
alguien anotaba quedado invisible a ellos hasta que  encontraron *`repin`.

Una **versión** de estrechamiento mueve nada, con *`allow_destructive` o sin él: no mueve
el contrato de validación de un lote abierto. Aquella bandera dice *publicar esto*, nunca *y arrastrar cada lote
abierto a través de él*.
Cruzando un estrechamiento es *`repin`, un lote a la vez, juzgado contra las #sello propias de
aquel lote.

*`REPINNABLE_STATES` Es lo que ambas rutas leyeron. Un borrador tiene ninguna aprobación — de alfiler toma
la versión activa, el cual es el nuevo uno en todo caso — y el alfiler de un lote completado es
el récord de qué su obra acabada estuvo juzgado en contra.

## Moviendo el alfiler a mano: *`repin`

El alfiler también mueve cuándo alguien pide, el cual es cómo una versión de estrechamiento está
cruzado:

```python
batches.repin(batch.id)  # → pinned to 3, the current active version
```

Esto existe porque el caso común está *añadiendo* una clase, y sin él una clase de #sello creada
después de que la aprobación es invisible en cada lote ya en vuelo - el *annotator tendría que abandonar
 un lote para utilizar la #sello sólo hicieron. Qué el alfiler protege es un objetivo de
validación estable y trabajos *partitioned en contra lo; tampoco está hecho daño por un contrato más ancho. No protege ****
 reproducibilidad de emisión, el cual el sistema ya trata tan mixto: *`publish` estampa el
manifestar con la *versión* activa mientras las anotaciones llevan su lote-clavó unos.

La puerta es el mismo *classifier *`create_version` usos, pedidos del otro fin
([*schemas.*md](schemas.md)):

| La versión activa, contra el clavado uno | Qué *`repin`  |
| --- | --- |
| Aditivo (una clase añadió, un atributo opcional, un más ancho *`select`) | Pasa por, ninguna bandera |
| Destructiva, nada en este lote *labeled debajo él | *`DestructiveSchemaChange`; *retry con *`allow_destructive=True` |
| Destructivo, y estas #sello de controles del lote bajo una clase afectada | *`SchemaChangeWouldOrphan`, y **ninguna bandera *overrides lo** |

El control huérfano es *scoped a **este lote**: las #sello únicas juzgaron por este alfiler es en juego, así que una
#sello escrita en algunos otro lote no bloquea un *re-clavar aquí. Aquello es el  coloca esta
negativa difiere de *`SchemaService`  proyecto-ancho un.

Legal sólo mientras el lote es *`approved` o *`in_annotation` - *`REPINNABLE_STATES` en
*`kernel/domain/batch.py`. Un borrador No tiene ningún alfiler todavía; el alfiler de un lote completado es **historia**, y
reescribiéndolo reescribiría el récord más que las reglas. Ambos residuos con
*`InvalidTransition`, pedidos a través de *`require_state` en *`kernel/domain/transitions.py` - el
*sibling de *`require_move` para las operaciones que necesidad el lote para *ser* a algún lugar más que
para *ir* a algún lugar. *Re-Clavando es uno:  mueve el alfiler, no el lote, así que  aparece en ninguna fila
de *`BATCH_TRANSITIONS` y  *otherwise ser el cuestión de licitud pedida fuera del
embudo.

*Re-Clavando a la versión ya clavada es un no-*op: el mismo lote vuelve, nada está
escrito y nada está anunciado. Las anotaciones ya escritas mantener el *`schema_version`
 estuvieron estampados con - únicos nuevos escribe está juzgado contra el alfiler nuevo.

**Esto utilizó para ser la tercera llamada de la página de anotación, y no es más.** #233 es *añadir una clase
sin dejar el trabajo* era salva → *`create_version` → *`repin`, y en aquella ruta el cambio es
aditivo  por construcción — así que la versión ahora lleva el lote a lo largo de y  hay ninguna tercera
llamada para hacer. Qué queda para este método es el caso  la puerta era siempre realmente para: alguien
más angostó el *schema pasado el alfiler de este lote, y cruzando que es una decisión sobre *las #sello de este*
lote. Ve [*ui.*md](ui.md).

## La partición es exacta

*`approve` Corta el lote a segmentos, un *`AnnotationJob` cada cual. La partición es siempre
**exacta**: los segmentos son *pairwise disjuntos y su unión es el lote .

Ambas mitades son queaguantancarga. Una ventaja en dos trabajos es dos *annotators marcaje él sin
saber sobre cada otro; una ventaja en ningún trabajo es un lote que puede nunca completo, porque
la conclusión está derivada de sus trabajos. Ambos fallos son silenciosos, el cual es por qué
*`partition_assets` en *`kernel/domain/partition.py` establece la invariante en uno función
pura más que confiar en cada visita.

| Estrategia | Qué él  |
| --- | --- |
| *`SingleJob()` | Un trabajo para el lote entero. El *default. |
| *`BySize(size=n)` | Trabajos de *`n` ventajas cada; el último toma el resto. |
| *`BySegments(segments=...)` | Exactamente estos segmentos - comprobados contra el lote. |

*`BySegments` Está comprobado, no confiado en: una ventaja desaparecida, un repetido uno, una ventaja que no es
en el lote, o un segmento vacío cada cual cria *`InvalidPartition` nombrando el ofendiendo *ids. Una
visita quién escribió los segmentos fuera a mano tiene una lista concreta para fijar.

Un lote vacío no puede ser aprobado (*`EmptyBatch`) - lo  partición a ningún trabajo en absoluto,
y un lote completa cuando todos sus trabajos completos, así que  podría nunca llegada.

La aprobación es **una transacción **. Una negativa *anywhere deja un *`draft` lote sin grupo de tarea
y ningún trabajo, nunca un medio-*partitioned un.

### Grupos de tarea

La aprobación crea un *`TaskGroup` holding un trabajo por segmento. El grupo es la *ronda  de
obra*; los trabajos son sus partes :

```
Batch "city centre" (60 assets)
└─ TaskGroup "round 1"
     ├─ AnnotationJob   assets 1–25
     ├─ AnnotationJob   assets 26–50
     └─ AnnotationJob   assets 51–60
```

Unos inicios de ventaja *`unannotated` - a no ser que ya lleva #sello, en qué caso  empieza
*`annotated`. Ve [las correcciones abren en las #sello que es ya *there](#corrections-open-on-the-labels-that-are-already-there).
Una ronda de reseña más tardía sería un segundo grupo  junto al primero, sin *schema cambio.

## La conclusión está derivada

```python
batches.complete(batch.id)  # BatchNotComplete: 2 of 5 jobs still unfinished
```

*`complete` Lee los trabajos y residuos si cualquiera es excepcional. En el navegador el**
botón Completo de **el lote está inutilizado, con el número de marcos todavía para anotar o *skip como su razón, más que
ofrecido y rechazó; el *API rechaza el mismo movimiento con 409. Derivado no significa automático
 -  significa el servicio *recomputes más que tomar la palabra de la visita, porque un lote
completado es qué deja su anotó ventajas ser promovidos al *Dataset. *`complete` Está declarado
sólo mientras cada ventaja está resuelta, así que un declarado *`complete` significa cada trabajo puede ser cerrado; el
servicio residuos quietos hasta que cada cual ha sido. Moviendo un trabajo a
*`completed` es el servicio de trabajo  empresarial - ver [trabajos.*md](jobs.md); *`complete` Sólo lo lee.

### El acabado cierra los trabajos y el lote junto

```python
batches.finish(batch.id)  # FinishedBatch(batch=…, jobs_completed=2)
```

*`finish` Es el pedir un lote que declara *`complete`. En **una transacción**  empieza cada
*`pending` trabajo y lo completa, completa cada *`in_progress` un, hojas *`completed` unos sólo -
cada movimiento a través de *`JOB_TRANSITIONS` - y entonces completa el lote. Cada escribir las tierras o ninguno
hace.  Rechaza a no ser que el lote declara *`complete` (*`batch_actions` sobre la cuenta del lote):
*`InvalidTransition` cuándo el lote no es *`in_annotation`, *`BatchNotComplete` mientras una ventaja es
*unsettled.

La decisión está hecha dos veces: una vez en el primer leído, y otra vez bajo el escribir cerrar la llamada
entonces apechuga con el lote  estatal, sobre los trabajos leídos otra vez bajo aquella cerradura. Una ventaja reabrió
*anywhere entre las dos marcas los residuos de llamada enteros y deja cada trabajo como  era. Un cliente
que cerró los trabajos una petición a la vez no podría prometer aquello: los trabajos cerraron antes de la
negativa se quedó cerrada, porque la obra completada es adelante-único. *`BatchCompleted` Sigue el
cometer, como  hace para *`complete`, y *`jobs_completed` cuenta los trabajos esta llamada cerró.

## Las correcciones abren en las #sello que es ya allí

Un *`completed` el lote no tiene ninguna salida, así que la respuesta a "este marco es mal" es un **lote
de corrección** - un lote nuevo sobre las mismas ventajas, llevando *`parent_batch_id` atrás al
 corrige. Qué aquellos inicios *de lote con* es el tema de esta sección, y  está resuelto
póliza  (auditoría *G5): la corrección abre en las #sello la ronda más temprana dejó.

Nada está copiado para hacer aquello pasa. Un *`Annotation` cuelga de su *`asset_id` y nada
más, así que las #sello son ya en la ventaja:

```python
parent = batches.create_correction(finished.id, "fix the three bad frames", [frame])
batches.approve(parent.id)
(job,) = batches.jobs(parent.id)

annotations.for_asset(job.id, frame)  # the earlier round's boxes, drawn and editable
```

Cada cual de aquellas #sello todavía graba la ronda que lo escribió (*`Annotation.job_id`) y el
*schema versión  estuvo juzgado en contra, y siendo visto por un trabajo más tardío reescribe tampoco. Una #sello
la corrección *edita* es *re-estampado con el trabajo de corregir y la versión
clavada propia de la corrección; uno  deja sólo mantiene ambos.

**Unos inicios de ventaja sembrados *`annotated`, no *`unannotated`.** Una ventaja que muestra tres cajas
mientras una galería lo filtra debajo "*Unannotated" es una mentira, y *`annotated` es también el estatal
la máquina de progreso puede mover *fuera de* cuándo alguien elimina la última caja. La regla lee la
ventaja, nunca el apellido - un lote normal corta a mano encima ya-*labeled las ventajas está
sembrada exactamente la misma manera, porque una regla que pedido "es esto una corrección?" Sería incorrecto
sobre *whichever caso no había sido escrito para.

Una ventaja lee de manera diferente, y la regla todavía lee la ventaja: una ventaja cuya cada #sello es
un modelo  es — cualquier cosa un lote más temprano hecho de ellos — abre *`pre_labeled`, porque un segundo lote
no tiene que ser la cosa que turnos *unreviewed predicciones *promotable. *Provenance Es la cuestión
entera aquí; el progreso de qué una ronda más temprana dicho sobre el marco no es leer en absoluto. Un marco
confirmado en un lote por tanto abre *`pre_labeled` en un más tardío uno corta encima lo, y está
confirmado otra vez allí. Un editar mantiene una #sello  *provenance — una caja una persona movió es todavía la caja de un
modelo — así que una ventaja cuyas #sello son todo modelo -hechos, ajustados o no, abre *`pre_labeled`
en un lote más tardío. Un reemplazando corrido allí todavía lo deja sólo una vez cualquiera otro lote lo confirmó,
abierto o completado, promovido o no: ve [*pre-*labeling](#pre-labeling) para la regla y su una
excepción.

La consecuencia sincera: *`annotated` es en *`SETTLED_PROGRESS`, así que **una corrección cuya cada
ventaja sembró *`annotated` puede ser completado sin edita en absoluto**. Aquello es la lectura pretendida  -
una corrección es optar-en por ventaja, y la alternativa está haciendo alguien *re-declarar obra
nadie discutido.

### Corrigiendo un *analytics selección

Un [selección *token](analytics.md#evidence-revisions-and-selection-tokens) nombra ventajas de un *dataset o una emisión, los cuales pueden
provenir varios lotes. *`CorrectionService` Lo envía a corrección como **uno recluta por lote
original**: el lote cuyo ascenso último puesto la ventaja en el *dataset, el
*`promoted_by_batch_id` espectáculos. Cada borrador lleva que lote en *`parent_batch_id` y es una corrección
normal de allí encima.

```python
corrections = CorrectionService(workspace)
plan = corrections.plan(token, "fix small signs")  # writes nothing
if plan.can_create:
    created = corrections.create(token, "fix small signs")
```

| Plan | de superficie | Crea |
| --- | --- | --- |
| RESTO | *`GET /analytics/selections/{token}/correction-plan?name=N` | *`POST /analytics/selections/{token}/corrections` con *`name`, 201 |
| CLI | *`analytics correct TOKEN --name N --dry-run` | *`analytics correct TOKEN --name N` |
| *MCP | *`get_selection_correction_plan` | *`create_selection_corrections` |

El plan lleva *`can_create`, *`asset_count` (la selección entera), *`batches` (*`parent_batch_id`,
*`parent_name`, el final *`name` y *`asset_count` de cada) y *`left_out` (*`reason` y
*`asset_count`). Cada ventaja seleccionada es en un lote o debajo una razón, el primero aquello aplica:

| *`reason` | La ventaja |
| --- | --- |
| *`not_in_dataset` | es ya no en el *dataset, el cual una selección sobre una emisión puede aguantar |
| *`no_original_batch` | no ha grabado ascenso por un lote |
| *`in_open_batch` | es ya en un lote del proyecto que no es *`completed`; correcto lo allí |

- Una ventaja vista en varias ocurrencias de marco cuenta una vez.
- Un lote resultante toma el nombre como dado. Muchos cogen *` - ` y el nombre de su padre anexó,
  cortado al límitede255 caracteres y numerado dónde dos todavía sería igual.
- Creando juzga todo de este otra vez bajo la tienda es escribe cerradura y escribe cada lote o ninguno, así que
  dos *overlapping envía puede no ambos toman una ventaja.  Contesta el creado *`batches` y *`left_out`.
- Cuándo cada ventaja queda fuera, *`can_create` es falso y creando está rechazado con 409
  *`NOTHING_TO_CORRECT`. Enviando la misma selección dos veces acaba allí.
- Un *stale o alterado *token está rechazado como  es [en todas partes *else](analytics.md#evidence-revisions-and-selection-tokens). Ninguna
  emisión está escrita.

En el navegador esto es *selección Correcta * en el [*Analytics *view](analytics.md#the-browser-view).

El récord de decisión es
[Una selección está corregida por original *batch](architecture/decisions/a-selection-is-corrected-per-original-batch.md).

### Qué los proyectos de tronco: uno puesto por ventaja, nunca uno por redondo

Afiliación de **movimientos del ascenso** y nada más, y la sustitución *semantics caída fuera de
aquel más que ser implementado arriba de él:

| Qué pasa en una corrección | Lo que los proyectos de tronco después |
| --- | --- |
| Una caja está editada | la caja editada , y no también el original |
| Una caja está eliminada | nada  - *deletion es expresable |
| Una caja está añadida | la adición , junto a qué estuvo mantenido |
| Una ventaja queda sólo | exactamente lo que la ronda de padre dejó |
| Una ventaja es *`skipped` | exactamente lo que la ronda de padre a la izquierda - *skipping es *ninguna declaración*, no *eliminar* |

Dos completó lotes encima una ventaja por tanto no acumula dos rondas;  había sólo
nunca uno puesto para ellos para escribir a. Qué los controles de tronco es quienquiera  escribió último, en *whichever
orden los lotes están promovidos - comportamiento definido más que una raza.

**Aquella proyección es viva**, y  es la parte  que sorpresas: un editar dentro de un lote abierto
logra el tronco cuándo  está salvado, no cuando el lote está promovido. La afiliación es qué
puertas de ascenso , y una ventaja ya en el tronco necesita ninguna segunda admisión para sus #sello
para mover. *Snapshotting En cambio significaría el tronco que nombra anotaciones así como ventajas,
el cual es la segunda fuente  de verdad *`DatasetMember` existe para rechazar - ver
[*datasets.*md](datasets.md).

Una **Emisión** es no afectada cualquier manera. Su manifestar es un congelado *blob y su *hash es el
contrato, así que corrigiendo el tronco después no puede lograr atrás a uno aquello era ya
que incluye publicado a través de *`verify`, el cual *re-lee y *re-*hashes más que confiar en la
fila. Aquello es el *immutability la jerarquía que hace su trabajo: las emisiones son contenido -inmutables,
*`completed` los lotes son *workflow-inmutables, el tronco es vivo.

Quieto abierto, intencionadamente: una ventaja que sienta en varios *lotes* normales tiene uno progresa por
el trabajo y nada les reconcilia (*F14). Esta póliza rige qué ascenso escribe, no qué dos
coordenada de lotes.

## Qué un lote dice que deja

Cada *`BatchOut` lleva *`allowed_actions`, derivado en *`kernel/domain/capabilities.py` de la misma
 mesa y nombrado pone este servicio aplica con - nunca una segunda copia de ellos:

| Estatal | Declara | De |
| --- | --- | --- |
| *`draft` | *`approve`, *`edit_membership`, *`delete` | *`BATCH_TRANSITIONS`, *`EDITABLE_STATES`, *`DELETABLE_STATES` |
| *`approved` | *`start`, *`repin`, *`delete` | *`BATCH_TRANSITIONS`, *`REPINNABLE_STATES`, *`DELETABLE_STATES` |
| *`in_annotation` | *`complete` (una vez cada ventaja está resuelta), *`repin`, *`pre_label`, *`delete` | tan encima, plus *`PRE_LABELABLE_STATES` y *`SETTLED_PROGRESS` sobre la cuenta del lote |
| *`completed` | *`promote`, *`create_correction` | *`PROMOTABLE_STATES`, *`CORRECTABLE_STATES` |

Leyendo un [*pre-#sello *plan](#pre-labeling) no es una acción y cambia nada, así que ninguna fila lo
declara;  está contestado en cada estado de *`PLANNABLE_STATES` - *`draft`, *`approved` y *`in_annotation`.

Seis de los nueve cambian no estatales en absoluto y así que parece en ninguna fila de *`BATCH_TRANSITIONS` - cuál
es por qué aquellos conjuntos está nombrado más que escrito *inline. El ascenso es el más claro:  mueve
ventajas al tronco y deja el lote exactamente dónde  era. *`pre_label` Está declarado del
 lote  estatal solo - si el local *runtime es instalado y
si el clavado *schema tiene una clase una detección puede aterrizar encima no es hechos sobre el lote, y
escondiendo el control en cualquier tierra dejaría sus negativas en ninguna parte para ser asomados. Un *`JobOut`
declara *`pre_label` en el mismo precedente, de la transparencia propia del trabajo y el lote es -  es
el *declaration un control que lanchas una carrera lee, desde la carrera es sobre un trabajo.

***`delete` Está declarado último, y  es el  acción que fines el lote más que emotivo él
a lo largo de.**  Estuvo retirado en #331, cuándo la regla y *`BatchService.delete` era real pero nada
fuera del *SDK les logró: *`allowed_actions` es una promesa un cliente está titulado para mantener, así que
declarando una acción nada puede actuar obliga cada cliente de conformar para ofrecer un control que
no puede obrar. #376 lo trajo atrás con *`DELETE /batches/{id}`, el *`delete_batch` *MCP herramienta y
los dos controles de desbordamiento, todos en uno cambian - cuál es lo que  la retirada pidió. La puerta
es *`DELETABLE_STATES` él, *referenced de *`BATCH_GATES` más que reafirmado, así que el
*declaration y la negativa nunca puede discrepar.

*`completed` Es por tanto el declara aquello declara ningún *`delete`, y #ninguno impulsos de bandera él - ver
*`BatchService.delete` abajo.

*`complete` Está declarado sólo mientras cada ventaja en la cuenta de progreso del lote es en
*`SETTLED_PROGRESS` - la afección cada trabajo  propio *`complete` aplica - así que cada *endpoint aquello
publica el lote lo declara la misma manera. *`complete` Él todavía puede ser rechazado:
la conclusión está *derivada* de los trabajos, y *`BatchNotComplete` las respuestas hasta cada trabajo ha sido
movidas a *`completed`, el cual la cuenta no dice. *`finish` Es el movimiento un declarado *`complete`
siempre admite, corto de una raza:  cierra los trabajos también.

## *Pre-Marcaje

Un trabajo de un lote que es *`in_annotation` puede pedir un texto-modelo puntual para etiquetar su ***untouched**
ventajas - *`unannotated`, y llevando ninguna anotación en absoluto. El trabajo es la unidad  una carrera es encima: los marcos de un
lote son *partitioned a trabajos, así que el conjunto de marcos una carrera logra es una cuestión sólo unas
respuestas de trabajo, y *`JobAction.PRE_LABEL` está declarado en un trabajo abierto de un *`in_annotation` lote.
El **Modelo** selecciona lista las conexiones de quién declaró las ofertas contestan el *schema como palabras, como
la lista de clase propia del modelo, o sin puntual, en una forma el lote está clavado *schema controles - un
modelo que es sólo pedido por un clic no es uno de ellos; la estancia de resto en la lista, inutilizado, cada cual con por qué - no poner arriba,
rechazado por esta máquina  *runtime, o qué  contesta en cambio - y un corrido todavía lee el plan del
 servidor antes de que  lanza.

Una ventaja ya *`pre_labeled` - a no ser que la carrera
está pedida para reemplazar, abajo - *`annotated`, *`skipped`, *`review_pending` o *`accepted` está pasado encima,
y así que es un *`unannotated` un que todavía lleva las cajas de una persona de una ronda más temprana que era
*skipped y entonces restaurado - progresar sólo no prueba *untouched, desde aquella secuencia elimina
nada. Cualquier manera, un corrido nunca escribe encima lo que una persona hizo en este trabajo, y él *supersedes las #sello propias de una
carrera más temprana sólo dónde  está pedido a - el segundo-párrafo corrido abajo.

**Una ventaja alguien empieza obrar mientras una carrera todavía está yendo está pasado encima también, no fatal.** El
lote es *`in_annotation`, de modo que es el caso normal más que una raza: la carrera *skips lo y
mantiene ir, y el resultado  *`assets_skipped` dice cuántos.

**El lote está clavado *schema es el puntual.** El modelo está pedido cada clase  el *schema declara
que la respuesta del modelo puede ser escrita tan - una clase que admite una forma los productos de modelo - la misma
clase nombra un *annotator utilizaría. Un texto-respuestas de detector apuntado con el texto descodificado de abarca
sobre aquel puntual más que una elección de la lista, así que una respuesta que nombra un de las clases,
caso emparejado-*insensitively, está escrito bajo el *schema  ortografía propia, y una respuesta que nombra ninguno
de ellos - un giró que cruzó la frontera entre dos frases, más a menudo - es *discarded más que
 adivinado a cualquier medio; el resultado es *`regions_discarded` dice cuántos. Un *mapped región
cuya geometría tiene ningún *overlap con una ventaja medida es *discarded por separado, y
*`regions_out_of_bounds` dice cuántos; *unmeasured las ventajas quedan elegibles. Un *schema sin tal
clase está rechazada arriba frente; ve
[inferencia.*md](inference.md#what-a-connection-can-be-asked-for).

**Una clase queda fuera del puntual para cualquier de tres razones, y todos están publicados.** No admite
ninguna forma los productos de modelo (*`no_producible_geometry`);  declara un atributo requerido, el cual
un *bare la predicción no lleva ningún valor para (*`required_attribute`); o, para un *classifier, otro nombre
de clase lee como la misma palabra puntual (*`name_collision`, con *`conflicts_with` nombrando el resto).
Ninguno es visible en los contadores unos informes de carrera - un *schema de quién *`vehicle` requiere un *`color` completa una carrera, etiqueta ningún vehículo, y
las cuentas dicen nada aproximadamente por qué - así que *`GET /batches/{id}/pre-label` respuestas tanto mitades antes de unos
inicios de carrera: *`asked_classes` es el puntual, y *`excluded_classes` nombra el resto con cada razón
que controles contra cada. Cada clase el *schema el plan leído declara parece en exactamente uno de las dos
listas.  Toma la conexión (*`?connection_id=`), porque el puntual es una hacienda del *schema
**y** el modelo — un *schema de clases de polígono es *askable de un *segmenter y rechazados para un
detector — y respuestas *`produces`, las formas la carrera escribirá; el diálogo *re-lo lee cuándo los
cambios de modelo. Un lote de quién *schema tiene ningún *askable la clase en absoluto está rechazada con el mismo
*`SCHEMA_HAS_NO_DETECTABLE_CLASS` las respuestas lanzadoras, más que informados como un vacíos puntuales.
El plan es una hacienda  del lote es *schema (su alfiler, o para un borrador la versión activa) y el modelo, así que  es igual para cada trabajo del
lote y el lote de estancias de la ruta-*scoped. En una terminal *`visionset batch pre-label` escribe las mismas
dos líneas a *stderr una vez, antes de primer pase de delantero del primer trabajo. El *MCP herramienta
*`get_pre_label_plan` contesta las mismas dos mitades, y allí sólo el plan también viajes *en* el
resultado: *`pre_label_job` lo regresa debajo *`plan`, y *`pre_label_batch` regresa uno *`items` entrada
por trabajo cada cual llevando su propio, así que un agente que pidió nada  esperó nunca necesita una segunda
llamada.

**Un plan puede ser leído antes del lote está aprobado; una carrera no puede empezar hasta que  es en anotación.**
El plan es un leído - no escribe ninguna anotación, *queues ningún trabajo, clava ningún *schema, cambia ningún estado
de lote y carga ningún modelo - tan  está contestado para un *`draft`, *`approved` o *`in_annotation` lote
(*`PLANNABLE_STATES`), y rechazado para un *`completed` uno con 409 *`BATCH_NOT_IN_ANNOTATION`. Un
*`approved` o *`in_annotation` el lote está planeado contra su alfiler. Un *`draft` tiene ningún alfiler todavía, así que su
plan utiliza el proyecto  **activo** *schema versión (*`schema_version` nombres él) y dice
*`schema_pinned: false`; un borrador cuyo proyecto tiene ningún *schema es 404 *`SCHEMA_NOT_FOUND`. El plan de
un borrador es provisional: la aprobación clava cualquier versión es activa entonces, las ventajas del borrador pueden todavía
cambio, y el plan no es *cached - publicar un *schema la versión y el plan próximo lo lee. Control
qué clases un modelo sería pedido, entonces aprobar. Un plan no es predicciones: ninguna salida de modelo
es *previewed en un borrador, y *pre-el marcaje todavía necesita el lote aprobado y empezado - un borrador o
lote aprobado  lanzador está rechazado con 409 *`BATCH_NOT_IN_ANNOTATION`, y nada unas respuestas de modelo
está almacenada contra un borrador. El lote y su *schema está comprobado antes de la conexión, así que una
negativa sobre el lote nunca esperas en una descarga de modelo. Planeando todavía pide la conexión qué
 sirve, el cual lo necesita puesto arriba - los pesos de una conexión local descargaron, o 409
*`INFERENCE_CONNECTION_NOT_SET_UP` - pero carga nada; una carrera carga los pesos en el lugareño *runtime.
Un plan no prueba una carrera tendrá éxito. La ruta de RESTO, *`visionset inference plan` y
*`get_pre_label_plan` es una implementación y contestar el mismo plan.

**Qué una carrera escribe es cada forma las palabras de respuestas del modelo en, a no ser que la petición dice qué.** Un
modelo declara sus ofertas (*`ConnectionOut.offers`), y una carrera lee las formas de las ofertas pidieron
con palabras (*`text_detect`) - para cada modelo esta complexión sirve, la misma lista *`ConnectionOut.produces`
espectáculos; un modelo que declara tanto una caja y un polígono contesta uno de cada para cada región  encuentra, y la carrera escribe una anotación por
*emitted región sin emparejamiento entre ellos, así que tal carrera escribe ambas formas para cada detección.
*`geometries` - El campo de petición en ambas lanchas, el *`?geometries=` consulta en el plan, el *MCP
parámetro, y un *repeatable *`--geometry` en un terminal - angosta que a las formas nombraron: una región
en cualquier otra forma es *discarded y contado en *`regions_discarded`, y una clase está pedida sólo
cuándo  admite uno del nombró formas, así que un polígono-la clase única deja el puntual los polígonos
de momento hacen. Omitido, cada superficie *behaves tan  hizo antes del campo existió. La selección es
por corrido más que por clase,  está comprobado bien después de la conexión en cada superficie, y
 está continuado el *queued fila, así que una carrera alegó más tarde ejecuta qué estuvo pedido. Un *`keypoints` región cuya
cuenta de punto no es su clase es *keypoint *spec es es *discarded y contó la misma manera, en una carrera
y en un conjunto de propuesta, nunca acolchado, truncado o *reordered al esqueleto. Nombrando una forma el
modelo no produce está rechazado antes de que cualquier cosa corre - 422 *`GEOMETRY_NOT_PRODUCED`, con las
formas  contesta en - y una lista vacía es un error de validación ; tampoco acaece un corrido aquello
escribe nada y éxito de informes. El plan informa el conjunto eficaz: *`produces` es la
selección cuándo allí es uno, y *`excluded_classes` mueve cada clase sólo el izquierdo-fuera de las formas
podrían aguantar debajo *`no_producible_geometry`. En el navegador un modelo que escribe varias formas coge una
*ticked *checkbox por forma en ambos *pre-diálogos de #sello, el plan *re-leído en cada *tick; una escritura
de modelo una forma coge ningún control , y la fila de selector dice lo que cada conexión escribe antes de que
 está escogido.

**Qué tierras introduce en *`pre_labeled`, nunca *`annotated`.** Nadie lo juzgó, así que  llega en su
estado editable propio más que alegar para ser alguien es obra  - ver
[anotaciones.*md](annotations.md#provenance-is-the-models-own-rule-not-the-services). No es
*`review_pending` tampoco: aquel estado es una persona   sumisión, esperando en un *reviewer quiénes no lo
pueden editar mientras tanto, y un detector es *unreviewed las suposiciones necesitan corregir lejos más a menudo que
una persona está acabada obra  necesita una segunda opinión. Una ventaja es una transacción : sus #sello y su
movimiento a *`pre_labeled` cometer junto, así que un corrido que las parones a mitad de camino tampoco ha tocado no una ventaja
o plenamente lo introdujo.

**Rehusando un *pre-la #sello está eliminándolo.**  hay ningún rehusar verbo: eliminando las #sello del modelo
toma el marco atrás a *`unannotated`, y nada del modelo es logra una emisión de él. Tal
 marco no es un revisado negativo hasta unas marcas de persona él *`annotated`, y una #sello dibujada a mano
después es *`human` *provenance.

**Una segunda carrera extiende el primero, y puede ser pedido para  rehacerlo.** Una carrera sencilla es una continuación
y nada más: desde entonces sin la bandera sólo escribe a *`unannotated`, corriéndolo otra vez
después de una carrera parcial, una interrupción, o una persona que maneja algunas ventajas mientras tanto cuesta
nada en qué ya aterrizó. *`replace_model_labels` - El campo de petición, el *MCP parámetro,
y *`--replace-model-labels` en un terminal - ensancha aquello logra a cada marco todavía
*`pre_labeled`: las #sello más tempranas del modelo allí están eliminadas y el nuevo unos aterrizan en la misma
transacción, uno enmarca a la vez, así que ningún marco es nunca brevemente *bare. Un marco cualquiera editó,
confirmado o *skipped en este trabajo está pasado sobre cualquier la bandera dice, y así que es un marco ya
en el *dataset o *`annotated`, *`review_pending` o *`accepted` en **cualquier otro lote** - completado o
quieto abierto, promovido o no: sus #sello estuvieron confirmadas allí, el cual un corrido en otro lote no
tiene que eliminar - ni las observaciones de pista encima les - así que las hojas de carrera él *untouched y cuentas él en
*`assets_protected` más que *`assets_considered`. *`review_pending` Cuentas porque sólo
*`annotated` lo logra; un marco *`skipped` en otro lugar nunca fue confirmado, así que su estancia de #sello del modelo
*replaceable.

Qué cuentas es una **persona  ** confirmación. Un lote cortado sobre un marco que ya lleva la #sello de una
persona abre él *`annotated` con nadie habiendo mirado (ve
[*corrections](#corrections-open-on-the-labels-that-are-already-there)); aquello sembró cuentas estatales
sólo una vez su lote completa, porque completando el lote es alguien  estando detrás lo, como en
#1211. Mientras aquel lote es abrir el estado sembrado protege nada; una persona que mueve el marco
allí (un editar, un confirmar, un paso de reseña) , y tan hace un
[*bulk *confirmation](jobs.md#confirming-a-jobs-pre-labeled-frames-in-bulk) de un trabajo es *pre-*labeled
marcos: alguien escogió estar detrás de aquellas #sello, ocultos o no. La diferencia está leída del récord del
trabajo de cuándo alguien último movido el marco (*`touched_at`), el cual sembrando nunca escribe. Un marco confirmado en un
lote abierto antes de aquel récord existido (antes de que 0.0.1*b3) por tanto lee tan sembrado hasta su lote
completa.

Un modelo es **primero** escribir, a un *bare marco, está rechazado también cuándo promoviendo otro lote llevaría
 la #sello del modelo al *dataset tan juzgado. Una carrera pasa el marco encima sin pedir el
modelo y cuentas él en *`assets_protected` cuándo otros controles de lote él *`annotated`,
*`review_pending` o *`accepted` y que el lote es cualquier **quieto abierto**, por la confirmación de
una persona, o **completado** mientras el marco no **es en el *dataset todavía**; allí unas cuentas estatales
sembradas también. Este trabajo  propio más temprano escribe excusa nada aquí.

Dos casos son aceptó límites, no protegidos:

- **Un marco ya en el *dataset.** Completó los lotes ya no lorechazan, tan una vez sus #sello están
  eliminadas una carrera  lo puede etiquetar otra vez, y aquellas #sello son en el *dataset apenas  están escritos.
  Publicando una emisión está rechazada mientras este lote es abierto, a no ser que  consientes; completando los
  impulsos de lote que, incluso si el marco era *skipped más que revisado
  ([qué una emisión *sees](datasets.md#what-a-release-sees-of-the-trunk)). Reseña tales marcos antes de
  completar el lote.
- **Un marco otro lote abierto sólo sembró *`annotated`.** Nadie allí lo ha confirmado, así que una carrera
  lo puede etiquetar una vez  es *emptied, y que el lote entonces puede promover la #sello.

Las razones son en
[el *decision](architecture/decisions/a-model-label-never-enters-a-frame-another-batch-judged.md).

Un marco puede sentar en varios lotes abiertos inmediatamente - *`create` y *`add_assets` no rechaza que,
y esto se queda tan: tajante *overlapping los lotes es normales, y rechazándolo pulsaría la misma
cuestión a afiliación en cambio. Qué el *overlap tener que no  está dejado un lote elimina las #sello
la persona de otro lote sólo confirmado, y entonces dejado que el lote promueve etiqueta nadie juzgado
(#1212). Las cuentas de confirmación del momento  está hecho, no de la conclusión de su lote,
porque el *deletion pasa mientras ambos lotes son abiertos; nada más sobre los dos lotes'
el progreso está reconciliado. Cada lote' el trabajo mantiene su progreso propio para el marco: marcaje o *skipping
él en uno deja él *`unannotated` en el otro, y completando el primero no completa o
resolver el segundo.

Una excepción mantiene un corrido capaz de rehacer su obra propia: el modelo etiqueta la carrera más temprana propia de este trabajo
escribió estancia *replaceable en tal marco (un marco una corrección *emptied y este trabajo *pre-*labeled
otra vez) - pero sólo cuándo este trabajo les escribió **después de que** la confirmación de cada otro lote del
marco. Un lote abre junto a este uno puede confirmar exactamente las #sello este trabajo escribió, así que "este trabajo
propio" sólo no es bastante. El orden proviene cuándo cada trabajo último movido el marco: este trabajo
récord es su último escribir allí, y cada #sello de modelo en las citas de marco de aquel escribir o
más tarde, desde una carrera escribe sólo a un *bare marco o reemplaza cada #sello de modelo encima lo. Un marco este
trabajo nunca escribió, o un lazo, las estancias protegieron. Una confirmación sin récord - un sembrado estatal su
lote completado resolvió, o uno más viejo que el récord - no es el juicio de una persona de cualquier cosa
este trabajo escribió, así que no está en la manera de las #sello más tardías propias de este trabajo. Un
*`pre_labeled` marco la segunda carrera encuentra nada en regresos a *`unannotated`. Ambos el resultado
y *`pre_label_run` lleva *`annotations_replaced`, la cuenta de modelo más temprano etiqueta la carrera
*superseded, y *`assets_protected`. El trabajo es *`progress.pre_labeled`, el cual el *Pre-diálogo de #sello
y el *MCP punto de descripciones de la herramienta en, las cuentas protegieron marcos también:  es un superior atado encima lo que
una carrera de reemplazar logra, y la carrera resuelta es *`assets_protected` dice cuántos  pasó encima.

*`visionset.inference.pre_label` Es el implementación un *SDK visita, el *API y *MCP
todo corrido - ver [de fondo-trabajos.*md](background-jobs.md) Para el *`annotation.pre_label` el trabajo escribe
esto es *queued tan encima HTTP, y [*mcp.*md](mcp.md) Para el síncrono *`pre_label_batch` herramienta.

Encima HTTP, el servidor *queues *`annotation.pre_label` porque  tiene un expedidor. En una terminal,
y de un *MCP herramienta, las mismas carreras de operación *inline porque  hay ningún trabajador para alegar un *queued
trabajo. Hojas de interrupción sólo las ventajas enteras introdujeron: los #sello y estado de progreso de una ventaja cometen
juntos, y una carrera más tardía considera ventajas únicas todavía *untouched - plus, donde  está pedido para
reemplazar, aquellos todavía *`pre_labeled`.

**Acotado, *cancellable y *resumable carreras.** Un atropellado un trabajo puede ser angostado a una ventana de
sus ventajas en el trabajo está almacenada orden de afiliación: *`asset_range` *`{start, count}` encima
*`POST /jobs/{id}/pre-label` y *MCP es *`pre_label_job`, *`--range-start` y *`--range-count` encima
*`visionset job pre-label`. Una ventana cubre 1 a 1000 #puesto (*`MAX_PRE_LABEL_RANGE`) y fines en
la última ventaja del trabajo; uno empezando pasado lo, o más ancho, está rechazado *`INVALID_PRE_LABEL_RANGE` (422)
antes de que cualquier cosa está escrita. Dentro de la ventana la regla de entrada es sin cambios. Las #puesto pertenecen a
un trabajo, así que el lote y lanchas de proyecto toman ninguna gama y residuos un. La gama es parte  de
qué una carrera está pedida, así que un vivo atropellado otra gama es un conflicto .

Anulando parones un corridos entre marcos: el marco en vuelo comete o los corros atrás enteros, nada
está escrito después de la parón está observada, y la fila resuelve *`cancelled`, el cual libera el trabajo  un
vivo-#hueco corrida inmediatamente. *Resuming No es una operación separada: pidiendo otra vez sobre el mismo trabajo corre
una fila nueva que recoge sólo qué es todavía *untouched, así que un marco nunca es introducido dos veces. Antes de
su primer delantero pasa cada carrera graba qué  está hecho en contra en su fila propia es *`result`, como
*`fingerprint`: el clavado *schema versión, la conexión, su modelo y revisión, la carrera-ancho
y por-pisos de clase, el resolvió tareas, formas y clase puntuales, la póliza de #sello, si
 reemplaza, la gama, y un digerir de las ventajas en la ventana con su contenido *hashes. Un
fallo lo mantiene encima la fila y tan hace un accidente. La primera #sello comprometida el cambio graba que
hecho en la fila en la misma transacción; una carrera sabida para tener escrito nada no aguanta carreras
más tardías a sus entradas. Más viejo interrumpió filas sin aquella evidencia todavía aguanta sus entradas. Un
éxitodetrabajo entero resuelve interrupciones más tempranas, y un *windowed el éxito resuelve interrupciones
más tempranas sólo con el mismo *fingerprint. Una carreradetrabajo entero irresoluta queda la remisión;
*otherwise la ventana irresoluta más nueva es. Una carrera cuyo *fingerprint difiere de aquella carrera es está
rechazado *`PRE_LABEL_INPUTS_STALE` (409) nombrando qué cambiado, en lanzador y otra vez cuándo un *re-*queued
inicios de fila, antes de que cualquier cosa está escrita, así que una carrera interrumpida nunca es *resumed con entradas mixtas.
Pide como aquella carrera estuvo pedida para  acabarlo, o pedir con *`replace_model_labels`, el cual *supersedes su
*unreviewed #sello y es exime. Nada una persona juzgó está tocado cualquier manera.

**Uno vive corrido por trabajo, y la selección entera comprobó primero.** Todo tres superficies pasan por
*`visionset.inference.prelabel_run`. Una lancha sobre un trabajo, un lote o un proyecto resuelve la
conexión, las ofertas, cada lote, trabajo y clavó *schema, y cualquier carrera viva pidió de manera diferente
*antes de* un proveedor está construido o una fila escrita, así que una negativa encima un trabajo rechaza el lanzador y
cambia nada. Unos controles de trabajo como máximo uno *`queued` o *`running` carrera, aplicado por un índice único
(migración 35) más que por un leído, así que  aguanta a través del servidor, el CLI y *MCP encima uno
*workspace. Una petición que pide la misma cosa (conexión misma, piso, por-pisos de clase, tarea, puntual, formas,
póliza de #sello y *`replace_model_labels`) **une** la carrera viva; uno pidiendo cualquier cosa más está rechazada
*`PRE_LABEL_RUN_CONFLICT` (409) y la carrera queda sólo: espera para él, o
[anula *it](#pre-labeling), entonces pedir otra vez. El resto todavía contesta *`202` con uno rema por trabajo
y *`joined` por elemento. Un *inline la superficie informa cada trabajo en un seguidor-fuera informe: *`completed`,
*`joined`, *`failed`, *`cancelled` o *`skipped`. Un trabajo que falla es una línea en el informe, no una
excepción que escondrijos el otros; los trabajos antes de que  mantiene qué  introdujeron, así que una lancha sobre
varios trabajos nunca es atómicos. Ve
[de fondo-trabajos.*md](architecture/backend/jobs.md#one-live-pre-label-run-per-job).

**Una carrera informa qué  escribió, por clase.** El resultado  *`statistics` listas, por clase de #sello, las
anotaciones la carrera cometida, cuántos de cada geometría, y la confianza del modelo en ellos:
cuántos llevado un (*`known`) y cuántos  no (*`unknown`), entonces *`minimum`, *`maximum` y
*`mean` encima los que hicieron. Anotaciones únicas esta carrera escribió cuenta: una región *discarded, del
cuadro o rechazado, un marco pasó encima, protegido o movido por alguien *mid-corrido, una #sello
de existir, y una #sello un reemplazando corrido *superseded no es, así que las cuentas de clase añaden hasta
*`annotations_written`. La confianza es el modelo   marcador propio, no una probabilidad calibrada; un modelo
puede informar ninguno, en qué caso el *bounds y malo es *`null` más que un hecho-arriba valor, y
nunca es derivado de *keypoint visibilidad. Un corrido aquello escribió nada tiene vacío *`classes`. Una carrera
grabada antes de las estadísticas existieron tiene no *`statistics` en absoluto, el cual es "inutilizable", no cero.
Una lancha sobre varias sumas de trabajos les por proyecto, con medios *weighted por anotación más que
*averaged por trabajo, y cuenta los trabajos que tiene ninguno como *`statistics_unavailable`. La estadística es
parte  del informe lanzador y el resultado de carrera grabado; *`pre_label_run` en *`JobOut` y *`BatchOut`
no les lleva.

**El trabajo recuerda su carrera propia.** *`JobService.latest_pre_label_run` Lee el *queue para el
*`annotation.pre_label` fila para asomar para este trabajo - vivo o resuelto - y lo proyecta tan
*`PreLabelRun`, en *`ConnectionJob`  razonamiento: una carrera *outlives la petición que lo lanzó, así que un
*reload, un segundo tabulador o una carrera empezada en una terminal sólo puede ser asomada por el trabajo él diciendo
tan. Contado en ventajas, la unidad este *handler obras en, y llevando el resultado
*`prelabel.py`  *`run` regresos una vez el trabajo ha resuelto - *`stopped_early`, *`assets_labeled`,
*`annotations_replaced`, *`assets_protected`, *`regions_discarded`, *`regions_out_of_bounds` - así que un cliente puede decir un
anuló corrido de un *untouched trabajo. Derivado, nunca almacenado, y publicado en *`JobOut` como
*`pre_label_run`, *`null` donde ninguno nunca corrió; la fila nombra ambos *ids, *`annotation_job_id` para el
trabajo  es encima y *`job_id` para el *queue fila para encuestar. *`BatchOut.pre_label_run` Está escogido
la misma manera a través de los trabajos del lote, leídos del mismo *queue en uno pasa de largo
*`BatchService.pre_label_runs`, y  es lo que  un listado de lote asoma un *`pre-labeling…` marca de.

La carrera asomada es el más reciente un, con una excepción: cuándo aquella carrera tenida éxito sin
procesar un marco, porque nada quedó para etiquetar, el más nuevo corrido aquello procesó al menos
uno enmarca está asomado en cambio, cualquier estado  acabó en. Las #sello entonces mantienen el resumen del
corrido aquello les escribió. Si ningún corrido nunca procesó un marco, el vacío uno está asomado. La fila de un corrido
aquello estuvo pasado encima sigue en el *queue, así que encuestando él por su propio *id respuestas tan antes.

**Anulando una carrera.** Un *pre-carrera de marcaje es el  operación de modelo con algo para anular,
y cada superficie logra el mismo *queue fila. *`JobService.cancel_pre_label(job_id)` Encuentra cada
vivo *`annotation.pre_label` fila del trabajo y llama el *queue  *`request_cancel` en cada: el RESTO anula
la fila directamente con *`POST /background-jobs/{pre_label_run.job_id}/cancel`, el CLI con
*`visionset job cancel-pre-label JOB`, *MCP con *`cancel_pre_label`. Cada cual logra un corrido cualquier superficie
empezó, si el expedidor lo alegó o un terminal o un agente está corriéndolo *inline. Lo que sigue
 es el de fondo-trabajo máquina estatal, no un nuevo un:

| La carrera está | Anulando él |
| --- | --- |
| *`queued` | lo resuelve *`cancelled` inmediatamente; ninguna ventaja está tocada |
| *`running` | conjuntos *`cancel_requested`; las parones de carrera en una frontera de ventaja y resuelve *`cancelled`. La bandera está leída como máximo dos veces un segundo, así que un modelo rápido puede introducir unos cuantos más marcos primero, y un corridos ya en su última ventaja resuelve *`succeeded` |
| resuelto, o  hay ninguno | cambia nada y contesta el trabajo como  es; un trabajo desconocido es *`JOB_NOT_FOUND` |

Un anuló corrido nunca deja un marco parcial. Las #sello de cada ventaja y su movimiento a *`pre_labeled`
cometer en una transacción, así que el marco en tierras de vuelo o los corros atrás enteros. Los marcos introdujeron
más tempranos mantener su *`pre_labeled` #sello, y nada una persona juzgó está tocado. Anulando
deshace nada: saca o corregir aquellos etiqueta tan habituales, o corridos otra vez a *resume. Un *inline la carrera
también para cuándo su visita propia anula: un *MCP el cliente que anula el *`pre_label_*` petición, el cual
también empieza no trabajo más lejano de un lote o proyectar corrido. *Ctrl-C en la terminal interrumpe la
orden en cambio: el marco en corros de vuelo atrás y la fila resuelve *`failed`. Dos otras
operaciones toman la respuesta de un modelo y tener nada para anular. Una propuesta
(*`POST .../proposals`, *`inference propose`, *`propose_annotations`) escribe nada. Una aceptación
(*`.../proposals/accept`, *`inference accept`, *`accept_proposals`) es una transacción que totalidad
de tierras o en absoluto.

**Más allá un trabajo, el trabajo es todavía la unidad.** *`POST /batches/{id}/pre-label` Seguidores un lanzadores fuera
sobre los trabajos del lote que es todavía abierto, y *`POST /projects/{id}/batches/pre-label` seguidores fuera
sobre los lotes del proyecto que es *`in_annotation` - cada uno de ellos, o exactamente el
*`batch_ids`  nombra - y dentro cada cual sobre los trabajos abiertos de aquel lote. Ambos *queue, o unir, por trabajo
el mismo *`annotation.pre_label` fila *`POST /jobs/{job_id}/pre-label` *queues, y ambas respuesta
*`PreLabelFanOutOut`: un elemento por trabajo abierto, nombrando *`batch_id`, *`batch_name`, *`annotation_job_id`,
el *queue fila bajo *`job`, y *`joined` donde una carrera era ya en vuelo para aquel trabajo. Un
trabajo acabado está pasado encima, así que un lote cuyo cada trabajo es completo contribuye ningún elemento. Cada fila
está encuestada, anulado y recordado por trabajo, y *`JobOut.pre_label_run` lo lee después
exactamente como si aquel trabajo había sido lanzado sólo. no hay ningún lote-nivel o proyecto-total de nivel,
porque tampoco es uno corrido. Una lancha de lote está rechazada en el lote (409 *`BATCH_NOT_IN_ANNOTATION`
para uno aquello no es abrir); la lancha de proyecto está rechazada totalidad , arriba frente, y ninguna negativa crea
una fila: un lote nombrado fuera del proyecto (404), un lote nombrado que no es abrir o un proyecto sin
 lote abierto (409 *`BATCH_NOT_IN_ANNOTATION`; un vacío *`batch_ids` nombra nada y está rechazado
la misma manera), o cualquier lote seleccionado cuyo alfiler no aguanta ninguna clase una forma los productos de modelo pueden ser
escritos como (409 *`SCHEMA_HAS_NO_DETECTABLE_CLASS`, nombrando el lote, así que  puede quedar fuera por
nombre). Ventajas que sienta en ningún lote no es logrado: las #sello de un modelo están escritas a través de un trabajo
abierto, así que la respuesta allí es para cortar un lote primero. *`visionset batch pre-label` Y *`visionset
project pre-label`, y el *MCP herramientas *`pre_label_batch` y *`pre_label_project`, corridos la misma
selección *inline, un trabajo después de que otro.

### Escogiendo la tarea y la clase puntual

Un modelo puede contestar más de uno cuestiona. Una carrera, su plan y una propuesta toman un opcional
*`task` - un de las tareas las ofertas de modelo, como *`detect`, *`segment` o *`classify` - y un
opcionales *`prompt` nombrando cómo el *schema está pedido: *`text_detect` envía los nombres de clase como palabras,
*`class_list` les nombra de lista de clase cerrada propia del modelo, y *`unprompted` pide nada,
para un modelo que respuestas sobre la imagen entera. Omitido, una carrera pide exactamente como siempre tiene. El
plan informa qué estuvo escogido como *`prompt` y *`tasks`, y *`class_geometries` listas cada clase
pedida con las formas  será escrito en; la carrera utiliza que plan mismo. Una tarea o apuntar el
modelo no ofrece está rechazado - *`UNSUPPORTED_TASK`, *`UNSUPPORTED_PROMPT` - antes de que un modelo está
cargado, y nada es *queued. Un *`class_list` modelo cuyas clases propias emparejan ninguno del *schema es
está rechazado más tarde, con *`UNSUPPORTED_PROMPT` en la primera imagen de la carrera una vez el modelo ha cargado:
la carrera falla y escribe nada. *`point_suggest` No puede ser pedido sobre un *schema;  contesta un clic
a la vez.

Una carrera o una propuesta que sólo clasifica también toma *`label_policy`: *`multi_label`, el *default,
escribe cada clase cuyos marcadores de etiqueta al menos el piso; *`single_label` escribe como máximo una etiqueta por
imagen, la clase quepuntúasuperior. *`single_label` Para un corrido que también encuentra las regiones está rechazada con
*`UNSUPPORTED_TASK` antes de un modelo está cargado. Cuándo *`minimum_confidence` queda fuera, un corrido que
sólo clasifica aplica *`0.001` más que *`0.35`: un cero-marcador de etiqueta disparada es una imagen cruda -semejanza
de texto, no una probabilidad, y las respuestas derechas sientan lejos bajo el piso de un detector (ve
[inferencia.*md](inference.md#what-a-connection-can-be-asked-for)). La fila de carrera graba el piso
aplicó. Un modelo que regresos más de la póliza o el piso deja está aguantado a ambos.

### Pisos de confianza por clase

Un piso es un corte  en un marcador de modelo y nada más. El marcador es *uncalibrated: no es una
probabilidad, ninguna calibración es disponible, y un piso de 0.6 no significa "60% derecho probable". Un
piso nunca acepta cualquier cosa tampoco: cualquier cosa aclara  está escrito *`pre_labeled` y esperas para una
persona, como cada *pre-etiqueta hace.

Una carrera toma un piso para cada clase (*`minimum_confidence`) y puede dar nombró clases un piso
de su propio (*`class_minimum_confidence`: nombre de clase a un número en [0, 1]), el cual reemplaza la
carrera-ancho uno para aquella clase sólo. Una clase el mapa omite mantiene la carrera-piso ancho, así que una petición
sin el mapa *behaves exactamente como  hizo. Un marcador igual a su piso está mantenido, para el por-piso
de clase en cuanto a la carrera-ancho un. Los nombres son *schema nombres de clase, emparejó exactamente, cualquier cosa el
modelo les llama: los mapas de carrera la respuesta del modelo a una clase primero y cortes él por el piso de
aquella clase. Un piso nunca logra una clase la carrera no escribiría: un nombre el clavado *schema la versión no
declara está rechazado *`LABEL_CLASS_NOT_IN_SCHEMA`, y una clase declarada las hojas de plan fuera
(ve el plan es excluyó clases) o un valor que no es un número finito en [0, 1] está rechazado
*`INVALID_CONFIDENCE_FLOOR`, ambos antes de cualesquier cargas de modelo. Una lancha sobre varios lotes comprueba cada
lote está clavado *schema, así que un lote que carece de una clase nombrada rechaza la lancha entera. Bajando una
clase bajo la carrera-obras de piso ancho porque el modelo está pedido en el piso más bajo en juego; los
cortes encima  está hecho después.

Un *pre-*labeled la anotación graba el piso  aclaró en *`inference.minimum_confidence`: el piso de su
clase si uno estuvo puesto, la carrera-piso ancho *otherwise. *`null` Significa no grabado: una #sello
escrita antes del campo existió, o por algo otro que un *pre-etiquetar corrido o una propuesta
aceptada. Sin un mapa una carrera
escribe las mismas #sello tan antes; su *provenance ahora también graba la carrera-piso ancho. Dos carreras que difieren
sólo en por-pisos de clase son peticiones diferentes : uno es rechazó *`PRE_LABEL_RUN_CONFLICT` mientras
el otro es vivo, y dos idéntico unos unen. La fila de carrera  *payload lleva el mapa.

*`visionset batch pre-label`, *`project pre-label` y *`job pre-label` tomar
*`--class-minimum-confidence CLASS=FLOOR`, repitió; *`pre_label_batch`, *`pre_label_project` y
*`pre_label_job` tomar *`class_minimum_confidence` como un objeto. Los #ente de RESTO de *`POST /batches/{id}/pre-label`,
*`POST /jobs/{id}/pre-label` y *`POST /projects/{id}/batches/pre-label` tomar el mismo objeto, comprobado y
rechazado tan encima y unido o rechazó *`PRE_LABEL_RUN_CONFLICT` (409) como cualquier otro campo.

Cómo un fuera-de-valor de gama está rechazado depende en la puerta. Encima DESCANSAR un por-piso de clase exterior
[0, 1] es 422 *`INVALID_CONFIDENCE_FLOOR` del corrido él, mientras que un fuera-de-variar corrido-ancho
*`minimum_confidence` es 422 *`VALIDATION_ERROR` de validación de petición. Los #CLI residuos un por-piso de clase exterior [0, 1] como
*`INVALID_CONFIDENCE_FLOOR`. *MCP Rehusa un por-piso de clase exterior [0, 1]
en su riña *schema, antes de la llamada, así que ningún *`INVALID_CONFIDENCE_FLOOR` *envelope está regresado.
Una clase declarada la carrera no escribe es *`INVALID_CONFIDENCE_FLOOR` en cada puerta.

**Las propuestas toman los mismos pisos.** Un [*proposal](#proposing-before-writing) petición (*`POST
/jobs/{job_id}/assets/{asset_id}/proposals`, *`inference propose --class-minimum-confidence
CLASS=FLOOR`, *`propose_annotations`) toma *`class_minimum_confidence` con el mismo significado,
frontera, controles y negativas, para un modelo y para una tubería. En una tubería los pisos cortados las cajas del
detector, reemplazando el piso del detector *wherever lo estuvo puesto (la petición
*`minimum_confidence` o el parámetro de la fase de detector); un *segmenter  el piso nunca es por clase.
La propuesta  *`origin` graba qué  estuvo cortado en: *`class_minimum_confidence`, y
*`minimum_confidence` para un modelo (*`null` para una tubería, cuyos récords de fase del detector él). Ambos
son parte  de cada propuesta  *id, así que un origen envió atrás con otro piso es
*`PROPOSAL_MISMATCH`; un origen hecho antes de los pisos estuvieron grabados lleva tampoco y es todavía
aceptado, sus #sello que graban ningún piso. Aclarando un piso acepta nada: una propuesta está almacenada
sólo por una aceptación explícita, y la #sello entonces graba el piso de su clase, más la carrera-ancho
un, en *`inference.minimum_confidence`. Una petición sin los pisos todavía pide y mantiene qué él
, pero el origen de un modelo solo ahora lleva su carrera-piso ancho, así que su propuesta *ids diferir de
aquella una versión más temprana derivó; una tubería es es sin cambios.

### Proponiendo antes de escribir

Una carrera escribe lo que el modelo encuentra. Una propuesta  no: *`POST
/jobs/{job_id}/assets/{asset_id}/proposals` (*`inference propose`, *`propose_annotations`) pide el
modelo aproximadamente una ventaja de un trabajo bajo el mismo plan y regresa qué  escribiría - la clase,
la #sello propia del modelo, la confianza y la geometría en los píxeles nativos de la ventaja - almacenando
nada y moviendo ningún progreso. Una etiquetadeimagen entera la ventaja ya lleva, quienquiera lo escribió, no
es propuesto otra vez, porque aceptándolo sería *`DUPLICATE_CLASSIFICATION_TAG`; debajo
*`single_label` una ventaja ya llevando cualquier etiqueta coge ninguna propuesta , así que la etiqueta de una persona nunca es
cumplido por un compitiendo un. Ambos están contados en *`regions_already_tagged`. Una carrera aplica la misma
regla a un marco *tagged desde entonces  empezó, y a una segunda etiqueta de una clase en una contesta;  cuenta
qué  cae en *`regions_discarded`. Un marco una carrera de reemplazar encuentra *tagged desde entonces  empezó es
*skipped, manteniendo las #sello del modelo  habría reemplazado.

Una propuesta que reafirma una #sello almacenada, como cuando el mismo modelo está pedido otra vez, es todavía regresado
y su *id está listado en el conjunto  *`already_labeled`.  Reafirma un cuándo la clase y el tipo
de forma son igual y el dos *overlap por al menos 0.95 (*IoU: de cajas, o de los píxeles dos
polígonos o enmascara ligero); un *rotated caja, *polyline, pose u otra forma sin tal medida tiene que
ser igual. La barra es alto de modo que los objetos distintos llenaron juntos es todavía ofrecido como nuevo.
Nada está rechazado: la aceptación almacena qué  está enviado. Qué hojas el listados unos fuera es el
*default en cada superficie: el navegador es *Aceptar todo asomado* y *`inference accept` sin *`--only`
*skip les y decir cuántos, *Detecta e inicios* de esbozo con ellos dejaron fuera, y un agente está dicho a. Seleccionando un a mano, o nombrando él con
*`--only`, lo almacena.

Un *`text_detect` la propuesta puede pedir una clase bajo palabras de vuestro propios: *`phrases` (*`--phrase
PHRASE=CLASS`) mapas cada frase a una clase del clavado *schema, una clase con ninguna está pedida
bajo su nombre propio, y cada propuesta  *`label` es la frase  estuvo encontrado debajo. Ve
[*phrases](visual-prompts.md#phrases-mapped-onto-classes).

Una propuesta también puede pedir dos modelos en turno: las cajas de un detector perfilaron por un *segmenter, un polígono
por detección, con ambas fases grabaron. Ve
[perfilando lo que un detector *finds](inference.md#outlining-what-a-detector-finds).

Aceptando tiendas una selección en una escribe, o ninguno de él: *`.../proposals/accept` (*`inference
accept`, *`accept_proposals`) toma el conjunto de propuesta  *`origin` y las propuestas escogidas atrás
sin cambios. Con *`intent: unreviewed`, el *default,  introducen un *untouched ventaja en
*`pre_labeled`, exactamente como corrido ; *`reviewed` dice una persona mirada y les acepta, y la
ventaja aterriza *`annotated`. Cualquier manera  llevan *`provenance: model`, el modelo  *`model_ref` y
su *`confidence`, y una #sello almacenada nunca es reemplazó. Cada cual también graba cómo  estuvo hecho, como
*`inference`: el modelo de la conexión y revisión exacta, la tarea cuya oferta produjo su forma,
la clase puntual y la #motor - ver [*annotations](annotations.md#provenance-is-the-models-own-rule-not-the-services).
Un *pre-etiquetar corrido escribe el mismo récord. El puntual  los contenidos no son almacenados.

Una propuesta no es mantuvo *anywhere entre las dos llamadas, así que la aceptación lo comprueba en cambio. Su *id está
derivado de qué  estuvo hecho en contra y qué  dice, y acaece la anotación  *id: una
propuesta editada está rechazada con *`PROPOSAL_MISMATCH`, uno hecho contra píxeles, un *schema alfiler, una
revisión de modelo o una #motor aquello desde entonces ha cambiado con *`PROPOSAL_STALE`, y aceptando la misma propuesta
dos veces lo almacena una vez y cuentas él en *`already_accepted`. Para mantener una versión cambiada, escribirlo como
una anotación normal. Dos regiones idénticas comparten un *id y está propuesto una vez.

Tres bordes siguen de aquellas reglas:

- *Idempotency Controles sólo mientras la #sello está almacenada. Aceptando otra vez después de una persona eliminó la
  #sello lo escribe atrás.
- *`unreviewed` Necesidades un *untouched ventaja que [ningún otro lote *protects](#pre-labeling). Después de que propuesta Un estuvo aceptado, aceptando *`[A, B]` como
  *`unreviewed` es *`ASSET_NOT_WRITABLE` - la ventaja es ya *`pre_labeled` - y nada está
  escrito; acepta *B como *`reviewed`, o escribirlo como una anotación.
- Aceptando Un tan *`reviewed` después de que  estuvo aceptado como *`unreviewed` escribe nada
  (*`already_accepted: 1`) y la ventaja se queda *`pre_labeled`. Confirmando el marco es lo que  movimientos
  él.

*`reviewed` Es la decisión de una persona. Un guión o un agente lo pasa sólo cuándo aquella persona
explícitamente aceptó estas propuestas;  escribe nada una anotación normal escribe podría no.

## Qué aprobación y la conclusión anuncian

*`approve` Y *`complete` cada cual publica un [ámbito *event](events.md) - *`BatchApproved`, llevando
el alfiler y el trabajo *ids, y *`BatchCompleted`, el cual es el anuncio  que este lote es ahora
*promotable. *`finish` Publica el mismo *`BatchCompleted`. Ambos fuego *después de* la transacción comete, así que un suscriptor nunca ve una partición
que estuvo rodado atrás y un suscriptor que cria no puede rodar uno atrás. *`start` Anuncia
nada: ninguna obra está congelada o acabado por él.

## Eliminando un lote

*Guarded Por un parámetro, como cada operación destructiva en el *kernel:

```python
batches.delete(batch_id)  # ConfirmationRequired
batches.delete(batch_id, confirm=True)  # gone
```

El *cascade es la base de datos es: cada tono extranjero al lote *subtree es
*`ON DELETE CASCADE`, así que una declaración toma los grupos de tarea, los trabajos, su por-progreso
de ventaja y las filas de afiliación.

**Las anotaciones no son tocadas.**  Cuelgan de ventajas, no de lotes, así que eliminando la unidad
de obrar nunca elimina la obra. Tampoco las ventajas ni cualquier *blob está tocado tampoco - ver
[proyectos.*md](projects.md) Para por qué *blobs nunca es eliminó.

**Un *`completed` el lote no puede ser eliminado, y #ninguno impulsos de bandera él.**

```python
batches.delete(finished_batch_id, confirm=True)  # BatchImmutable
```

*`DELETABLE_STATES` Es todo más. *`BATCH_TRANSITIONS` Ya dice un lote completado no tiene ninguna
salida; un eliminar que *emptied uno en todo caso sería una salida a través de la puerta posterior, y  tomaría
el récord con él - cuál las ventajas eran *labeled, contra qué clavados *schema versión, y cuál
era intencionadamente *skipped. Ascenso, las emisiones y cualquier corrección más tardía son todo leído contra
aquel.

Las carreras de control estatales **antes de** la confirmación un, así que la negativa nunca nombra *`confirm=True`
como remediar aquello no obraría.

El estado está comprobado otra vez dónde el eliminar está escrito, bajo el escribir cerradura: un lote completado
después del eliminar leído  cria *`BatchImmutable` más que desaparecer, y un *`complete` aquello
encuentra su lote eliminó cria *`BatchNotFound` y anuncia nada.

*`ConfirmationRequired` Y *`BatchImmutable` es dos errores a propósito, y el segundo no es una
subclase del primero: una visita que coge " necesitas una bandera" y *retrying con la bandera
*otherwise bucle, el cual es la forma  *`SchemaChangeWouldOrphan` ya discute para.

## En una terminal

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

Cada cual es una llamada de servicio , y el listado lleva las cuentas de progreso porque el nombre
y el estado de un lote no dicen si cualquiera ha empezado encima lo. Su mesa asoma *`PRE_LABELED` junto a
*`ANNOTATED` y *`SETTLED`: un lote un modelo ha *labeled lee 0 en ambos de aquellos hasta que alguien
juzga las #sello, tan sin él un corrido aquello obró parecido uno aquello  nada. Para mantener las #sello del
modelo sin reseña, *`visionset job confirm-pre-labeled` resuelve un trabajo  *`pre_labeled`
las ventajas en una llaman (ve
[trabajos.*md](jobs.md#confirming-a-jobs-pre-labeled-frames-in-bulk)). *`--start` Y *`--promote` es la orden
próxima hecha en la misma carrera - *`approve` entonces *`start`, *`complete` o *`finish` entonces *`promote` - y
*`ingest --start` es *`approve` (un trabajo) entonces *`start` en el lote  llenó. Ninguna transición está
añadida para ellos: *`start` necesidades sólo *`approved` y *`promote` sólo *`completed`, así que la segunda llamada
es legal siempre que el primer tenido éxito, y cada cual comete en su propio. Un rechazado segundo paso
deja el estado del primer paso en el sitio y la salida lo nombra. El *MCP las herramientas llevan el mismo
par como *`start` y *`promote` parámetros, informó atrás tan *`started` y *`promoted`.

***`--jobs-of N` Es *`BySize`; sin bandera el lote acaece un trabajo .** no hay ninguna bandera para
*`BySegments`, y aquello es una decisión  más que una omisión: su contrato propio es que la visita
ha ya decidió la ruptura, y la visita única que nunca aguanta una partición exacta es un programa  -
cuál tiene el *SDK y el *API. Es también el partición que puede ser *mal*, con cuatro negativas
distintas, y poniéndolo detrás una concha está citando de *tuples de *UUIDs es una manera de cumplir todo de ellos.
Si  es nunca quiso  llega tan *`--segments FILE.json`.

*`--jobs-of` Lleva *`min=1` en la capa de Clic, porque *`BySize.size` es *`gt=0` y un *pydantic el error
no es un *`VisionSetError` - lo imprimiría un *traceback más que una frase.

***`create`, *`add-assets`, *`remove-assets`, *`repin`, *`show` y *`delete` es cada cual uno *`BatchService`
llamada**, así que un CLI-el usuario único puede reunir, *re-alfiler y *discard un lote sin un *ingest o un
lote de corrección. *`delete` Pide a no ser que *`--yes`, y un *`completed` el lote está rechazado antes de cualquier
cuestión está pedida, porque #ninguno impulsos de confirmación *`BATCH_IMMUTABLE`. Tampoco la afiliación edita elimina
una ventaja.

*`promote` Es aquí más que bajo un *dataset grupo porque *`DatasetService.promote` toma un *lote*
*id y deriva el *dataset de él - la misma riña sus marcas de ruta.

## Encima HTTP

El [*API](api.md) es este servicio con el *curation la mitad dejó fuera.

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

*`progress` Repite por estatal y angosta *`total` con él; *`sort=confidence` pone el marco cuya
#sello de modelo más débil puntúa más baja primero, *unscored último, lazos en orden de afiliación. Cada elemento
lleva *`annotation_count`, *`min_confidence`, *`model_count` (etiqueta un modelo escribió, puntuable o no),
*`unscored_model_count` (aquellos de ellos sin marcador, el cual *`min_confidence` no puede asomar, desde entonces
 lee sólo #sello puntuables), *`classes` y *`model_classes` (las clases distintas en la ventaja, y entre las #sello del modelo, ordenados), y junto a *`allowed_actions` el *`withheld_actions` un
*writable marco residuos quietos ([*jobs](jobs.md#what-a-job-and-an-asset-say-they-allow)), y
*`observed`: cada anotación de la ventaja una pista observa, de cualquier fuente, con la clase que
la pista lo mantiene a ([*annotations](annotations.md#a-track-observes-annotations-an-annotation-knows-nothing-of-tracks)).

**Un lote nace de un *ingest en el caso normal**, y aquello no ha cambiado: un *ingest la carrera
pone qué  reunió a un lote (*`batch_name` para un nuevo un, *`batch_id` para unir un borrador
de existir - ver [*ingest.*md](ingest.md)). Qué un cliente de galería necesitado y el *API no tuvo comisariaba
un a mano, así que la creación aterrizada con #312 y la afiliación que edita con #281, y **eliminando un
lote aterrizado con #376** - el último del tres, y el aquello tuvo que esperar para alguien para
 pedirlo.

*`DELETE /batches/{id}` Toma el mismo *`?confirm=true` puerta cada otra ruta destructiva toma,
y contesta 409 *`BATCH_IMMUTABLE` para un *`completed` lote si o no la bandera es allí. Las
carreras de control estatales primero, intencionadamente: una negativa que nombra *`confirm=true` como el remedio  sería
nombrar una bandera  que no obra.

### Editando afiliación

Ambas rutas son *`draft` sólo, el cual es lo que  *`edit_membership` en un lote  *`allowed_actions`
declara - leer el *declaration,  no *re-derivarlo. Pasado *`draft`  contestan 409
*`BATCH_NOT_EDITABLE`, y #ninguno impulsos de bandera él: el lote es ya cortado a trabajos contra un clavados
*schema, así que una ventaja añadida pertenecería a ningún trabajo y un sacado uno dejaría un trabajo que describe
obra que ya no existe. De entonces en el camino para excluir una ventaja es para  marcarlo *`skipped`.

El *ids entrar un **ente** para añadir y en **parámetros de consulta repetida** para sacar - la forma
*`DELETE /jobs/{id}/annotations` escogió, porque un ente de petición encima ELIMINA es legal en *OpenAPI 3.1
y desnudado por bastante *proxies para ser una cosa mala para requerir. Ambos residuos una lista vacía: un editar
nombrando ninguna ventaja sería una 200  aquello  nada, el cual una visita lee tan éxito.

La respuesta es el lote  **y** *`changed` - el *ids esta llamada de hecho escribió:

```json
{ "batch": { "asset_count": 47, "…": "…" }, "changed": ["…", "…"] }
```

Ambas direcciones son idempotentes, y *`changed` es lo que marcas que *legible más que disipados:
añadiendo una ventaja el lote ya controles, o sacando un él  no, es un *`200` con
*`"changed": []`. Informando sólo el estado final dejaría "sacado 3" y "3 era ya
ido" *indistinguishable.

**Sacando la afiliación no está eliminando una ventaja.** Las estancias de ventaja en su proyecto, mantiene sus
anotaciones y su *blob, y estancias en cada otro lote que lo lleva. Eliminando una ventaja de un
proyecto no es una operación este *API ha en absoluto.

El *lifecycle *es* en el cable, porque nada río abajo es *reachable sin él - una
anotación sólo puede ser escrita a un lote que es *`in_annotation`. Cada movimiento mantiene la
negativa este servicio ya marcas: un no-reclutar aprobar y un *unapproved el inicio es 409
*`INVALID_TRANSITION`, un lote vacío es 409 *`EMPTY_BATCH`, un proyecto sin *schema al alfiler es
404 *`SCHEMA_NOT_FOUND`, y un lote con un trabajo inacabado es 409 *`BATCH_NOT_COMPLETE` en
*`complete`. *`finish` Respuestas 409 *`BATCH_NOT_COMPLETE` para un *unsettled ventaja y 409
*`INVALID_TRANSITION` fuera de *`in_annotation`.

El **listado de ventaja era el *API  primer *paged colección**, y un lote de cincuenta mil marcos es por qué; el listado propio del
 tronco es el otro un. *`limit` Y *`offset` atado la *respuesta*, nunca el leído: *`total` es la medida del lote entero, así que unas
páginas de cliente hasta que  ha visto *`total` elementos más que hasta que los movimientos totales. Cada elemento
lleva el trabajo que lo aguanta y donde  tiene a, ambos *null mientras el lote es un borrador  -
porque un borrador no tiene ningún trabajo. Aquel par es una proyección  sobre *`assets` y *`jobs`, no una consulta
nueva; la partición es exacta, así que cada ventaja parece debajo exactamente un trabajo.


## En el navegador

La mesa de Lotes de la Visión general lista los lotes de un proyecto, y la #panel de un lote junto a  ofrece las
acciones la fila de *`BATCH_TRANSITIONS` un lote es encima deja - nunca un *revert, porque
 hay ninguno. Un lote asoma no *schema alfiler hasta que aprobación, desde aquel es cuándo el alfiler
pasa. El diálogo
de aprobación ofrece *`single` y *`by_size`; *`by_segments` es el *SDK es y el *API es. Ve
[*ui.*md](ui.md#batches-and-a-machine-that-only-goes-forwards).
