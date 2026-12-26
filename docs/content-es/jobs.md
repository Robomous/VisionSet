# Tareas

Una tarea cubre un subconjunto de los activos de un lote aprobado y sigue el progreso de cada uno.
`BatchService.approve` crea las tareas. Usa `JobService` para iniciar una tarea, registrar progreso
o completarla. Las mismas etiquetas pueden aparecer en un activo en varias tareas. Cada tarea
lleva su propio progreso de ese activo.

```python
from visionset.kernel.domain import AssetProgress
from visionset.kernel.services import BatchService, JobService, WorkspaceService

with WorkspaceService.open("./road-signs") as workspace:
    batches, jobs = BatchService(workspace), JobService(workspace)
    batch = batches.list(project.id)[0]  # approved and started

    for job in batches.jobs(batch.id):
        jobs.start(job.id)
        for asset in jobs.next_pending(job.id, 20):
            jobs.mark(job.id, asset.id, AssetProgress.ANNOTATED)
        jobs.complete(job.id)

    batches.complete(batch.id)  # derived from the jobs above
```

## Dos máquinas, ambas tablas

Ambas están en `kernel/domain/task.py`; el servicio las consulta y nunca las repite.

```
pending ──start──> in_progress ──complete──> completed
```

El ciclo de vida propio de la tarea va en un solo sentido, como el de su lote. Una tarea completada
afirma que se atendió cada activo que contiene, y reabrir una dejaría desactualizada sin aviso la
finalización del lote, que se deriva de ellas.

Debajo de él, cada activo se mueve por `ASSET_PROGRESS_TRANSITIONS`:

| Desde | Puede pasar a | Por qué |
| --- | --- | --- |
| `unannotated` | `annotated`, `skipped`, `pre_labeled` | Se etiquetó, se marcó como revisado sin nada que etiquetar (una muestra negativa, consulta [annotations.md](annotations.md#a-frame-can-be-reviewed-and-hold-nothing)), se descartó, o un modelo escribió en él etiquetas sin juzgar. |
| `pre_labeled` | `annotated`, `unannotated`, `skipped` | La edición de una persona lo tomó; se eliminó su última etiqueta; se descartó. |
| `annotated` | `unannotated`, `skipped`, `review_pending`, `pre_labeled` | Se eliminó su última anotación; finalmente se descartó; se envió a revisión; se deshizo la aceptación que lo tomó desde `pre_labeled`. |
| `skipped` | `unannotated` | La decisión se revirtió con la tarea abierta. |
| `review_pending` | `annotated`, `accepted` | Un revisor lo devolvió o lo aceptó. |
| `accepted` | *nada* | La aceptación termina el flujo de trabajo del activo en esta tarea. |

Todo lo que no esté en la tabla lanza `InvalidTransition` indicando en qué *puede* convertirse el
activo.

`mark` recorre todas las aristas de esa tabla menos una: no puede mover un activo **hacia**
`pre_labeled`. Ese estado dice que un modelo escribió etiquetas que nadie ha juzgado, y solo las
etiquetas pueden volverlo cierto (una escritura sin juzgar, de una ejecución de preetiquetado; una
aceptación deshecha hasta las etiquetas que encontró; o un lote armado sobre un activo cuyas
etiquetas son todas de un modelo, [batches.md](batches.md)), así que `mark` lee `MARK_TRANSITIONS`,
la misma tabla sin esa arista de entrada, y la rechaza con `InvalidTransition` en todas las
interfaces (#953).

### Seis de esas aristas se derivan de las anotaciones

El progreso, deliberadamente, sigue sin ser las anotaciones: el párrafo al inicio de esta página se
mantiene. Aun así, seis de las aristas de arriba son consecuencias de una escritura, no de `mark`:
escribir la primera anotación en un activo sin tocar lo mueve `unannotated → annotated`, y eliminar
la última lo regresa: el par común, hecho por `AnnotationService.add`, `update` y `delete`. Una
tercera, hecha por `AnnotationService.enter_unreviewed`, mueve un activo `unannotated` directo a
`pre_labeled` cuando las etiquetas de un modelo llegan a él sin supervisión. Una ejecución de
preetiquetado de reemplazo escribe sobre un fotograma `pre_labeled` y lo deja en `pre_labeled`
(quedarse no es una arista) o, si no encuentra nada, lo regresa a `unannotated` por la misma arista
de eliminación. Dos más tienen la misma forma un estado más allá: la primera edición de una persona
sobre un fotograma `pre_labeled` lo toma, pasándolo a `annotated`, y eliminar su última etiqueta lo
regresa a `unannotated`; ambas las hacen los mismos `add`, `update` y `delete`, no una puerta
nueva. La sexta, `annotated → pre_labeled`, es una aceptación deshecha; un deshacer que vacía el
fotograma antes de volver a poner una etiqueta recorre en cambio `unannotated → pre_labeled`.
Consulta
[annotations.md](annotations.md#undoing-an-acceptance-returns-the-frame-to-review). Las seis se
confirman en la misma transacción que la escritura que las causa, así que ningún cliente tiene que
acordarse de usar `mark` después de etiquetar.

Los otros tres estados son los que ninguna escritura de anotación puede justificar por sí sola.
`skipped` significa que alguien decidió no etiquetarlo; `accepted` significa que un revisor lo
aceptó; `review_pending` significa que una persona lo envió a revisión. Dibujar o borrar una caja
no contradice ninguno, así que `mark` sigue siendo su única puerta. La regla bajo cada arista
derivada de una escritura es `progress_after_annotating` en `kernel/domain/task.py`; consulta
[annotations.md](annotations.md).

### ...y los otros tres rechazan la escritura sin más

```python
WRITABLE_PROGRESS  # {unannotated, annotated, pre_labeled}
```

`AnnotationService.add`, `update` y `delete` consultan esto, junto al control del lote. Un activo
en cualquiera de los otros tres responde `AssetNotWritable` (409 `ASSET_NOT_WRITABLE`), indicando
el estado en que está.

Guardar la etiqueta y dejar el progreso como estaba era la respuesta anterior, y era peor de lo que
parecía. Nada le decía a quien escribía que su trabajo no había llegado a ninguna parte, y con
`skipped` iba más lejos que ninguna parte: `PROMOTABLE_PROGRESS` deja fuera ese estado, así que las
etiquetas se aceptaban, se conservaban y luego **se descartaban sin aviso en la promoción**. El
rechazo es lo que hace eso inalcanzable.

El remedio es la tabla de transiciones. `skipped → unannotated` es la arista para retractarse, así
que una omisión revertida con la tarea abierta vuelve a hacer escribible el activo. `accepted` no
tiene salida alguna, por diseño, y por eso corregir trabajo aceptado implica un lote nuevo en vez
de un cambio de progreso.

### ...y también una tarea que ya terminó

```python
OPEN_JOB_STATES  # {pending, in_progress}
```

El tercer control, y el que llegó al último (#439). `JobService.complete` **no** completa el lote
(`BatchService` lo deriva por separado cuando se le pide), así que el estado común de una tarea
terminada es estar *dentro de un lote todavía abierto*. Por lo tanto, el control del lote no tenía
nada que decir sobre ella, y hasta que existió este, una tarea completada seguía aceptando
etiquetas y cambios de progreso: la palabra "terminada" no describía nada y el trabajo caía donde
nadie lo buscaría.

`AnnotationService.add`, `enter_unreviewed`, `update` y `delete` lo consultan, y también
`JobService.mark`; los cinco responden `JobFinished` (409 `JOB_FINISHED`). Las lecturas no se ven
afectadas: `AnnotationService.for_asset` no pasa otro control que la membresía, porque un visor
sobre trabajo terminado tiene que poder mostrarlo.

El remedio no es un cambio de estado. `JOB_TRANSITIONS` no le da a `completed` camino de regreso,
por el mismo argumento de solo avanzar que hace inmutable un lote completado, así que corregir
trabajo terminado implica un lote de corrección.

Tres controles, tres preguntas: `BatchNotInAnnotation` dice que nadie abrió este lote, y su remedio
es iniciarlo. `JobFinished` dice que esta tarea dentro de un lote abierto se acabó, y no tiene
remedio: un lote se divide en tareas que terminan en momentos distintos, y la primera en terminar
congela sus propios fotogramas mientras sus vecinas continúan. `AssetNotWritable` dice que este
activo dentro de una tarea abierta ya no se sigue etiquetando.

### Marcar un estado en el que ya está no tiene efecto

```python
jobs.mark(job.id, asset.id, AssetProgress.ANNOTATED)
jobs.mark(job.id, asset.id, AssetProgress.ANNOTATED)  # fine, changes nothing
```

Una excepción sí escribe: marcar como `annotated` un fotograma que una aceptación resolvió es una
persona respaldando todas sus etiquetas, así que
[deshacer la aceptación](annotations.md#undoing-an-acceptance-returns-the-frame-to-review) ya no lo
regresa a `pre_labeled`.

El progreso es un marcador movido por lo que hacen los anotadores, y volver a declararlo no es un
cambio. Esto es deliberadamente distinto de `BatchService.approve`, donde una segunda llamada
volvería a dividir el lote.

`mark` es un solo método en vez de cinco con nombres según la intención porque `MARK_TRANSITIONS`,
derivada de la tabla, es todo lo que es legal, y una segunda forma de escribirlo solo divergiría.
Los envoltorios más amigables van en las interfaces: un `visionset job skip` de la CLI
correspondería a esto.

## Dos escritores en una tarea, y qué significa un éxito (#302)

Una persona anotando mientras un agente MCP trabaja en la misma tarea es aquí el caso común, no uno
extremo, así que vale la pena decir exactamente qué promete el kernel al respecto.

**Una escritura que retorna ya ocurrió.** No es "se intentó", ni "era legal cuando se decidió". Antes
no era así: `mark` leía todo el `AnnotationJob`, cambiaba una entrada de `progress` y volvía a
escribir la entidad, y `Repository.update` reemplaza una fila completa. Tres cambios superpuestos
sobre activos *distintos* de una tarea leían cada uno el mismo mapa, cada uno escribía su propia
copia y ganaba el último. Tres éxitos, un activo movido, ningún rechazo en ninguna parte. El
escritor único de SQLite no lo evita: serializar las *escrituras* no es serializar
leer-modificar-escribir, y pysqlite difiere `BEGIN` hasta la primera escritura, así que ninguna de
esas lecturas está dentro de una transacción.

Dos cosas lo cierran, y son mitades distintas:

- **El progreso se escribe un activo a la vez**, con `UnitOfWork.set_asset_progress`, la única
  escritura del port que no es un repositorio, por la misma razón por la que `batches_holding` es
  una lectura que no lo es. Dos cambios sobre activos distintos son dos filas y no pueden entrar en
  conflicto.
- **La escritura está protegida por el valor contra el que se decidió el cambio**, en la misma
  sentencia que la escribe. No hay columna de versión: el dato en disputa *es* el progreso, así que
  una versión solo sería un segundo nombre para él. Una protección que falla lanza `StaleWrite`,
  indicando el estado que leyó quien llama y el que realmente está, así que el remedio completo es
  releer y reenviar.

`StaleWrite` no es `InvalidTransition`, y vale la pena mantener la diferencia: este último significa
que el cambio no está en la tabla; el primero, que sí estaba desde donde leyó quien llama y el
estado cambió desde entonces. Un escritor perdedor cuyo destino *ya está almacenado* no se rechaza:
la regla anterior del cambio sin efecto no deja de significar lo que significa porque alguien haya
llegado antes.

Escribir etiquetas usa la misma protección, por la misma razón: `AnnotationService` mueve el
progreso mediante `progress_after_annotating`, y dos anotadores etiquetando dos activos de una tarea
solían revertir cada uno el progreso del otro. Ese servicio es de todo o nada, así que una
protección que falla ahí revierte también las etiquetas, que es el resultado honesto, ya que el
cambio que implicaban se derivó de un estado en el que nadie está.

El `state` propio de la tarea usa la misma protección: `start` y `complete` escriben mediante
`UnitOfWork.set_job_state`, que actualiza solo la columna `state` y solo si sigue siendo lo que la
llamada leyó. Una tarea completada mientras una de ellas decidía no se reabre; la llamada lanza
`StaleWrite`.

Una protección sobre la fila que una llamada escribe no puede ver una fila que solo leyó, así que
las dos decisiones que abarcan varias filas se sostienen explícitamente. Una vez que pasan sus
propias comprobaciones, una escritura en una tarea (`mark` y toda escritura de etiquetas)
reescribe el estado de la tarea sobre sí mismo, protegido, lo que toma el bloqueo de escritura sobre
una tarea confirmada como abierta; un `complete` que se haya confirmado entre medio hace que lance
`JobFinished`. Un `mark` que no cambia nada retorna antes y no toma bloqueo, igual que un `add` sin
etiquetas.

**Iniciar una tarea dentro de la escritura.** `JobService.starting_on_write(job_id)` es un
administrador de contexto para una interfaz que inicia una tarea en nombre de quien la llama (MCP lo
hace; REST y la CLI mantienen un `start` explícito). Dentro de él, la escritura protegida anterior
mueve la tarea indicada de `pending` a `in_progress` en vez de sobre sí misma, por la misma arista
de `JOB_TRANSITIONS`, y `complete` hace ambos saltos en su única transacción. Por lo tanto, el
inicio se confirma o se revierte con la escritura: una escritura rechazada (un ID de anotación
desconocido, un activo cuyo etiquetado terminó, un lote cerrado, un `complete` con activos sin
resolver) deja la tarea en `pending`. El `started` del manejador pasa a `True` solo cuando una
transacción que hizo el cambio se confirmó; una tarea que otro cliente inició primero da `False`, y
una `completed` es rechazada con `JobFinished` como arriba. Este mecanismo se limita al hilo o a la
tarea asíncrona que llama y termina con su bloque. `complete` vuelve a leer el progreso después de
su propia escritura protegida, bajo ese bloqueo, y lanza `JobNotComplete` si un activo se regresó
mientras tanto. En cualquier caso, una tarea completada nunca contiene un activo sin resolver.

Una consecuencia que vale la pena declarar: **ninguna escritura de una tarea toca el progreso de
sus activos.** La escritura del estado cambia una columna y nunca reconstruye las filas por activo
a partir del mapa que leyó.

## Lo que una tarea y un activo declaran que permiten

`JobOut` y `BatchAssetOut` llevan `allowed_actions`, derivado en `kernel/domain/capabilities.py`
de las tablas de esta página.

**Toda acción sobre una tarea requiere el lote abierto.** `JobService` ejecuta `require_open_batch`
antes de consultar `JOB_TRANSITIONS`, así que una tarea `pending` dentro de un lote `approved` no
declara *nada*, aunque la tabla sola diría que se puede iniciar. Esa dimensión es exactamente lo que
perdería un cliente que volviera a derivar las reglas desde `JOB_TRANSITIONS`. `complete` además se
refina con `SETTLED_PROGRESS`, sin costo alguno: una tarea lleva su propio mapa por activo.

`start` y `complete` son las dos que mueven la tarea. **`pre_label` es la tercera, y no mueve
ningún estado**: la declara una tarea en `pending` o `in_progress` (`OPEN_JOB_STATES`) dentro de un
lote `in_annotation`, y una tarea `completed` no declara nada, sea cual sea su lote. Es la
declaración detrás del [preetiquetado](batches.md#pre-labeling) (una ejecución es sobre los activos
de una tarea, así que la tarea es quien lo ofrece), y se declara solo a partir de esos dos estados,
con el precedente de `BatchAction.PRE_LABEL`: si el entorno de ejecución local está instalado y si
el esquema fijado tiene una clase en la que pueda caer una detección no son datos de la tarea, y
ocultar el control por cualquiera de esos motivos no dejaría dónde mostrar esos rechazos. Además,
una tarea tiene **como máximo una ejecución activa** (`queued` o `running`): una solicitud
equivalente se une a ella y una distinta se rechaza con `PRE_LABEL_RUN_CONFLICT`, así que la
declaración dice que a la tarea se le *puede* pedir, no que no haya nada en ejecución
([la regla](architecture/backend/jobs.md#one-live-pre-label-run-per-job)).

El resultado registrado de una ejecución resuelta también lleva sus `statistics`, las anotaciones
que guardó por clase con la confianza propia del modelo, y un resultado registrado antes de que
existieran no lleva ninguna, lo que se lee como no disponible en vez de cero
([lo que reporta una ejecución](batches.md#pre-labeling)).
`JobOut.pre_label_run` no las publica.

Mientras una ejecución está en `running`, `JobOut.pre_label_run` también indica su **`owner`**, el
proceso que la tiene, y **`owner_liveness`**, lo que se pudo demostrar aquí sobre ese proceso:
`alive`, `gone` o `unknown`. Una ejecución cuyo propietario ya no existe se resuelve en el siguiente
lanzamiento o inicio del servidor, y también la ejecución despachada de un servidor que se lea
`unknown`. Una ejecución en línea que se lea `unknown`, en otra máquina, detrás de una
comprobación rechazada o marcada sin hora de inicio, solo se resuelve mediante un **abandono
explícito** acotado a ese ID de ejecución y propietario y confirmado por una persona. Deja la fila
en `failed` con `PRE_LABEL_RUN_ABANDONED`, no termina ningún proceso, conserva cada fotograma que la
ejecución ingresó y aísla la ejecución anterior para que no escriba nada más
([propiedad y recuperación](architecture/backend/jobs.md#run-ownership-recovery-and-the-fence)).

**Por activo, dentro de una tarea abierta en un lote `in_annotation`:**

| Progreso | Declara |
| --- | --- |
| `unannotated` | `annotate`, `observe`, `skip` |
| `pre_labeled` | `annotate`, `skip`, `confirm` |
| `annotated` | `annotate`, `observe`, `skip`, `submit_for_review` |
| `skipped` | `restore` |
| `review_pending` | `accept`, `return_to_annotator` |
| `accepted` | *nada* |

En cualquier otro caso (un lote en borrador, uno aprobado, uno completado), ningún activo declara
nada, porque no se puede escribir nada en un lote que nadie abrió o que ya se cerró. **Una tarea
terminada vacía la columna de la misma forma**, dentro de un lote todavía abierto: `asset_actions`
lee `OPEN_JOB_STATES`, así que la tabla de arriba es lo que dice un activo mientras su tarea está
en `pending` o `in_progress`, y `completed` es *nada*, permita lo que permita de otro modo la
columna de progreso.

`annotate` no es un cambio de progreso: es el derecho a añadir, cambiar o quitar etiquetas, que es
`WRITABLE_PROGRESS` y los dos controles de ciclo de vida juntos. Las otras seis nombran cada una
una arista de `ASSET_PROGRESS_TRANSITIONS`. Seis aristas legales se derivan en vez de figurar
junto a un nombre. Las dos primeras son `unannotated ↔ annotated`, el par que una anotación al
aparecer o desaparecer hace por sí sola. Tres más tienen la misma forma un estado más allá:
`unannotated → pre_labeled` es lo que hace la escritura sin supervisión de un modelo en la misma
transacción que sus etiquetas, `pre_labeled → annotated` es la edición de una persona que toma el
fotograma, y `pre_labeled → unannotated` es esa edición al eliminar la última etiqueta del modelo.
La sexta, `annotated → pre_labeled`, es una aceptación deshecha. Cinco de las seis no tienen nombre
alguno y nadie hace clic en ellas: son la consecuencia de `annotate`, que se declara tanto en
`unannotated` como en `pre_labeled`, y la arista de entrada a `pre_labeled` es la consecuencia de
una acción de preetiquetado a nivel de tarea, no por activo. `pre_labeled → annotated` es la única
arista con dos formas de recorrerla: una edición, que se deriva como las otras cinco, y `confirm`,
en la que una persona hace clic para conservar las etiquetas de un modelo como propias del
fotograma sin editarlas: las etiquetas existen de cualquier forma, el marcador registra el juicio.
Ofrecer cualquiera de las otras cinco como control significaría cambiar un marcador mientras las
etiquetas se quedan como están.

`observe` tampoco es un cambio de progreso: es el derecho a añadir una de las etiquetas del activo
a un
[track](annotations.md#a-track-observes-annotations-an-annotation-knows-nothing-of-tracks), que es
`annotate` menos los estados de progreso que `ASSET_WITHHOLDINGS` nombra para él. Hoy es
`pre_labeled`, cuya salida del modelo elimina sin preguntar una ejecución de preetiquetado de
reemplazo. **Un activo escribible dice por qué retiene una acción**:
`BatchAssetOut.withheld_actions` enumera cada código de rechazo con las acciones que retiene, así
que un activo `pre_labeled` lleva `[{"code": "ASSET_NOT_JUDGED", "actions": ["observe"]}]` y un
observe enviado de todos modos se rechaza con ese código, leído de la misma tabla. La lista está
vacía dondequiera que no se declare `annotate`: ahí el activo es de solo lectura, y el lote, la
tarea y el progreso ya dicen por qué.

Un **fotograma clave** no es una acción: es una lectura de una anotación en un activo cuyo progreso
en esta tarea registra que una persona juzgó sus etiquetas, así que nunca se declara en un activo.
`KEYFRAME_WITHHOLDINGS` nombra los estados de progreso que lo rechazan y el rechazo: `unannotated` y
`pre_labeled` son `ASSET_NOT_JUDGED`, `skipped` es `ASSET_NOT_WRITABLE`, y `annotated`,
`review_pending` y `accepted` califican. La regla trata del progreso de esta tarea al momento de la
lectura: otro lote abierto que contenga el mismo activo aún puede cambiar sus etiquetas después, y
una lectura nueva a través de esta tarea puede entonces devolver una etiqueta que nadie juzgó. Un
consumidor lo detecta comparando el ID de la anotación y la `revision` que guardó, ya que la
revisión sola no cubre un reemplazo con el mismo contenido; la comparación es una lectura, así que
estrecha la ventana y no la elimina. Consulta [Fotogramas
clave](annotations.md#keyframes-a-judged-annotation-at-an-occurrence).

`observe` es un derecho que otorgan el lote, la tarea y el progreso, **no una promesa de que el
activo sea una posición de una secuencia**: una imagen fija de un directorio de imágenes o un
escaneo de nube de puntos también lo declara, y un observe ahí se rechaza por lo que es el activo,
como dicen las reglas de los tracks.

## Resuelto, no terminal

```python
SETTLED_PROGRESS  # {annotated, skipped, accepted}
```

`complete` rechaza mientras haya un activo fuera de ese conjunto, con `JobNotComplete` indicando
cuántos están pendientes y en qué estados.

El conjunto se nombra por lo que significa (*no bloquea la finalización*) y no "terminal", que
sería mentira: a un activo `annotated` todavía le quedan tres movimientos. Lo que no tiene es
trabajo pendiente. `unannotated` bloquea porque el etiquetado no se hizo; `review_pending` bloquea
porque la revisión no se hizo.

La revisión es opcional. Un activo `annotated` cuenta para la finalización de la tarea. Si lo
envías a revisión, debe regresar a `annotated` o avanzar a `accepted` antes de que la tarea pueda
completarse. En el navegador, el mosaico de un fotograma en la revisión de la tarea ofrece
**Submit for review** o **Accept** cuando el activo permite la acción.

**El "no" de un revisor es `return_to_annotator`**, la arista `review_pending → annotated`.
Conserva cada etiqueta y vuelve a hacer escribible el fotograma; mientras el fotograma espera en
`review_pending`, toda escritura de etiquetas se rechaza con `ASSET_NOT_WRITABLE`. El navegador la
ofrece como **Return to annotator** en el mosaico de un fotograma que la declare, en la revisión de
la tarea.

**Un preetiquetado no tiene verbo de rechazo.** `pre_labeled` declara `annotate`, `skip` y
`confirm` y nada que descarte: rechazar las etiquetas de un modelo significa eliminarlas, y eliminar
la última regresa el fotograma a `unannotated`. Un fotograma en ese estado no es un negativo
revisado; sigue bloqueando la tarea hasta que una persona lo marque como `annotated` (revisado,
nada que etiquetar) o lo omita.

### Confirmar en bloque los fotogramas preetiquetados de una tarea

`JobService.confirm_pre_labeled(job_id, min_confidence=None)` conserva las etiquetas de un modelo
en cada fotograma `pre_labeled` de una tarea, en una transacción. Cada fotograma recorre la arista
`confirm` (`pre_labeled → annotated`), el mismo cambio que una persona hace en un fotograma; nada
llega a `accepted`, que es un revisor aceptando trabajo enviado, así que **esto no es una revisión
ni registra ninguna**. Las etiquetas no se tocan y conservan `provenance: "model"`, su `model_ref`
y su confianza.

**Omite la revisión humana, y lo dice donde se lista el fotograma.** Cada fila que mueve se sella
con `bulk_confirmed` en la misma escritura protegida que el cambio, y `BatchAssetOut.bulk_confirmed`
es verdadero hasta el siguiente cambio del fotograma, que lo borra. La marca dice que esta llamada
movió el fotograma; su ausencia no prueba que alguien haya mirado, ya que un script que recorra
`job mark` sobre los mismos fotogramas no registra nada de eso. La confirmación igual cuenta como la
confirmación de una persona para la regla entre lotes de [batches.md](batches.md#pre-labeling):
alguien decidió respaldar esas etiquetas. Por qué el registro es una marca por fotograma y no un
nuevo estado de progreso está en [Una confirmación en bloque se registra como
tal](architecture/decisions/a-bulk-confirmation-is-recorded-as-one.md).

`min_confidence` confirma solo los fotogramas cuyas etiquetas de modelo puntúan todas en ese valor
o más. Un fotograma con una etiqueta de modelo sin puntuación se pasa por alto, porque ningún
umbral la avala. Un fotograma `pre_labeled` sin ninguna etiqueta, o con una etiqueta que no escribió
un modelo, se pasa por alto sea cual sea el umbral: la edición de una persona en otro lote abierto
puede dejar uno así, y confirmarlo registraría un negativo revisado, o la etiqueta de una persona,
que nadie juzgó en esta tarea. La respuesta, `PreLabelConfirmation`, nombra los fotogramas que
confirmó y cuenta los que dejó en `pre_labeled` (`below_threshold`, `unscored`,
`not_model_labeled`). Una tarea sin nada en `pre_labeled` no confirma nada y no se rechaza. Una
tarea completada es `JobFinished`, un lote que no está en `in_annotation` es
`BatchNotInAnnotation`, y un fotograma que se movió durante la llamada es `StaleWrite` sin nada
confirmado.

## Completar una tarea no completa su lote

`BatchService.complete` lo deriva de sus tareas cuando se le pide. Propagarlo hacia arriba desde
aquí pondría la máquina del lote en dos lugares, y con el tiempo ambos discreparían. El final del
fragmento de arriba es todo el ciclo: termina las tareas y luego pide al lote que se cierre.

El camino inverso le corresponde al lote, no a este servicio: `BatchService.finish` cierra todas las
tareas sin terminar y luego el lote en una transacción, una vez resueltos todos los activos,
iniciando una tarea `pending` y completándola por `JOB_TRANSITIONS` como lo harían `start` y luego
`complete`. Un script que resuelve activos en bloque y nunca abre una tarea solo necesita esa única
llamada. Consulta [Terminar cierra las tareas y el lote a la
vez](batches.md#finishing-closes-the-jobs-and-the-batch-together).

## El trabajo solo ocurre dentro de un lote abierto

Toda escritura aquí requiere que el lote de la tarea esté en `in_annotation`; de lo contrario,
`BatchNotInAnnotation`. Antes, el lote todavía se está curando o se acaba de aprobar; después, el
trabajo está cerrado.

`AnnotationService` lanza el mismo error por la misma razón: escribir una anotación en una tarea
cuyo lote no está abierto es el mismo rechazo, y un solo error para ambos es mejor que dos. Tampoco
repite la comprobación: `JobService.require_job` y `JobService.require_open_batch` son públicos y
reciben una unidad de trabajo, así que quien llama los ejecuta dentro de su propia transacción y
hay una sola escalera de la tarea al lote en vez de dos que puedan divergir.

## `next_pending` está ordenado, y el orden se almacena

```python
jobs.next_pending(job.id, 20)  # the next 20 assets waiting to be labeled
```

Solo activos `unannotated`: esto responde la pregunta del anotador, y `review_pending` espera a un
revisor, no a alguien que etiquete. Devuelve menos de lo pedido cuando quedan menos, nada una vez
terminada la tarea, y lanza `ValueError` si se le pide cero o menos.

El orden es el propio de los activos del lote, que es el orden de ingesta, y está **almacenado**:
`annotation_job_asset.position`, la misma forma que `batch_asset` ya usaba. Antes de que existiera
esa columna, la ida y vuelta funcionaba por casualidad, porque toda la colección hija se reescribe
en cada guardado; eso era un accidente, no un contrato, y "estable entre llamadas" necesita un
contrato. Marcar un activo del medio no reordena lo que queda.

## La agregación del progreso es derivada

```python
jobs.job_progress(job.id)
jobs.batch_progress(batch_id)
jobs.project_progress(project_id)
```

Las tres devuelven un `dict[AssetProgress, int]` con **todos** los estados como claves, incluidos
aquellos en los que no hay nadie: quien grafique el progreso nunca debería tener que proteger una
búsqueda. No se almacena nada; cada llamada vuelve a contar.

El recorrido a nivel de proyecto va de lotes → grupos de tareas → tareas, porque el port de
persistencia no tiene consultas entre tablas: `Repository.list` recibe un solo `parent_id`. Son
N + 1 lecturas, a propósito; consulta [persistence.md](persistence.md). Cuando empiece a costar, la
solución es un método en el port, nunca un import de SQLAlchemy en un servicio.

## En la terminal

```bash
visionset job list --batch "$BATCH"
visionset batch assets "$BATCH" --job "$JOB" --progress pre_labeled
visionset job start "$JOB"
visionset job next "$JOB" -n 50
visionset job mark "$JOB" "$ASSET" --progress annotated
visionset job confirm-pre-labeled "$JOB" --min-confidence 0.5
visionset job progress "$JOB"
visionset job pre-label "$JOB" "$CONNECTION"
visionset job abandon-pre-label "$JOB" --run "$RUN" --owner "$OWNER"
visionset job complete "$JOB"
```

Cada uno es una llamada a `JobService`, salvo `pre-label`, que llama a la inferencia compartida en
línea porque una terminal no tiene despachador que reclame una ejecución en cola: el patrón de
`visionset batch pre-label`, un nivel más abajo, y el único comando aquí que escribe etiquetas en
vez de registrar que otra persona lo hizo ([`visionset annotation`](cli.md#visionset-annotation) las
escribe desde un payload). `next` y `mark` son lo que permite manejar el ciclo de vida desde un
script: un lote no se puede completar hasta que se resuelva cada activo, y nada más resuelve uno.
`job next` ofrece solo activos sin tocar, así que los ID de los `pre_labeled`, `skipped` o
`review_pending` provienen de `batch assets --progress`. `job confirm-pre-labeled` resuelve de una
vez todos los activos `pre_labeled` de una tarea, sin verlos, como se indica
[arriba](#confirming-a-jobs-pre-labeled-frames-in-bulk): imprime cuántos confirmó y, con `--json`,
el documento `PreLabelConfirmation`. El propio docstring de `JobService.mark` invita al segundo por
su nombre. `job abandon-pre-label` resuelve una ejecución en curso de la que no se puede demostrar
que el propietario siga activo. `--run` y `--owner` son `pre_label_run.job_id` y
`pre_label_run.owner` de `job list --json`, exactamente como se leen. Imprime ambos y pregunta
primero; `--yes` omite la pregunta, y si se declina, se rechaza con `CONFIRMATION_REQUIRED`.

**`--progress annotated` registra que alguien etiquetó un activo y no escribe ninguna etiqueta.**
Las etiquetas provienen de `pre-label`, `inference accept` o `visionset annotation`. Una release
publicada a partir de un lote manejado solo con `mark` lleva `annotation_count: 0`, y su manifiesto
lo dice honestamente.

`--progress` ofrece solo los estados que `mark` puede alcanzar, leídos de `MARK_TRANSITIONS`, y su
ayuda enumera los cambios legales desde cada estado según la misma tabla, así que `accepted` se
muestra alcanzable solo desde `review_pending`. Un valor incorrecto termina con código 2 y enumera
todos los legales, y las columnas de `job progress` se leen del mismo enum: un sexto estado no
puede faltar en la tabla sin que se note. `-n` lleva `min=1`, porque `next_pending` rechaza una
cantidad no positiva con un simple `ValueError`.

Las tareas y los activos se identifican **solo por ID**: ninguno tiene nombre, y ambos ID salen
del stdout del comando anterior.

## Por HTTP

La [API](api.md) es este servicio, una ruta por método.

```
GET  /jobs/{id}                                   → 200 JobOut
GET  /jobs/{id}/progress                          → 200 ProgressCounts
POST /jobs/{id}/start                             → 200 JobOut
POST /jobs/{id}/complete                          → 200 JobOut
GET  /jobs/{id}/next?n=                           → 200 AssetPage (`n` defaults to 10, as `count` and `-n` do)
PUT  /jobs/{id}/assets/{asset_id}/progress        → 200 AssetProgressOut
POST /jobs/{id}/confirm-pre-labeled               → 200 PreLabelConfirmationOut
POST /jobs/{id}/pre-label                         → 202 BackgroundJobOut, Location: the row
POST /jobs/{id}/pre-label/abandon?confirm=true    → 200 JobOut
```

`POST /jobs/{id}/pre-label` es el lanzamiento que describe el
[preetiquetado](batches.md#pre-labeling), sobre esta única tarea: 202 con la fila
`annotation.pre_label` que consultar y un encabezado `Location` que la nombra, o de nuevo el ID de
esa fila cuando ya hay una ejecución de esta tarea en cola o en curso. Una tarea `completed` se
rechaza con 409 `JOB_FINISHED` en vez de pasarse por alto (nombrar una tarea es decidir
ejecutarla), y una tarea cuyo lote no está en `in_annotation` es 409 `BATCH_NOT_IN_ANNOTATION`.
Los lanzamientos de lote y proyecto distribuyen la misma fila entre las tareas abiertas; no existe
`GET /jobs/{id}/pre-label`, porque el plan es propiedad de la versión fijada del lote y del modelo,
y `GET /batches/{id}/pre-label` lo responde por igual para cada tarea del lote y, para un borrador,
que todavía no tiene tareas, de forma provisional contra el esquema activo.

`POST /jobs/{id}/pre-label/abandon` recibe `{"run_id", "owner"}`, el `job_id` y el `owner` de la
ejecución en curso tal como los mostró `JobOut.pre_label_run`, y devuelve la tarea con esa
ejecución resuelta. Rechaza con 409 `PRE_LABEL_RUN_STALE` cuando la ejecución nombrada ya no es la
ejecución en curso de la tarea bajo ese propietario, con 409 `PRE_LABEL_RUN_OWNER_ALIVE` cuando se
puede probar que el propietario se ejecuta en esta máquina (cancélala en su lugar), y con 409
`CONFIRMATION_REQUIRED` sin `confirm=true`. Como en todo control, `confirm` es un parámetro de
consulta, nunca un campo del cuerpo. MCP no tiene herramienta para esto.

`JobOut` lleva **`batch_id`**, que un `AnnotationJob` no tiene: el modelo registra solo su grupo de
tareas, y un cliente con un ID de tarea no tendría otra ruta hacia la versión del esquema contra la
que se evalúa su trabajo. `JobService.batch` es la lectura detrás. `task_group_id` está ausente a
propósito: ninguna ruta llega a un grupo de tareas, así que publicar el ID sería superficie de
contrato que nunca se podría quitar.

También lleva **`pre_label_run`**, la ejecución de preetiquetado más reciente de esta tarea (activa
o resuelta, `null` donde nunca se ejecutó ninguna, y pasando por alto una ejecución que [no tenía
nada que hacer](batches.md#pre-labeling)), de modo que una recarga, una segunda pestaña o una
ejecución lanzada en la terminal se leen desde la tarea y no desde un ID que algún componente haya
conservado. `PreLabelRunOut` nombra ambos ID: `annotation_job_id` es la tarea sobre la que corre la
ejecución, `job_id` es la fila de la cola que consultar.

`ProgressCounts` son cinco enteros con nombre más un total en vez de un mapa abierto, así que un
cliente generado obtiene un tipo real en vez de un `Record<string, number>`. Cada estado es un
campo, incluidos aquellos en los que no hay nadie.

`n` lleva **`ge=1` en la firma**, y eso es esencial, no cosmético: este servicio rechaza una
cantidad no positiva con un simple `ValueError`, que está fuera del árbol de `VisionSetError`
y llegaría al manejador general de la API como un **500**. El límite lo hace inalcanzable, el mismo
trabajo que `gt=0` hace para el `extraction_fps` de una fuente.

Una sola ruta define el progreso en vez de cinco con nombres según la intención, porque
`ASSET_PROGRESS_TRANSITIONS` es todo lo que es legal y una segunda forma de escribirlo divergiría.
Un activo que la tarea no contiene es aquí un **404**, donde el ID es un segmento de la ruta; el
mismo error es un **422** cuando llega dentro del cuerpo de una anotación.

## Quién trabaja en una tarea

Una tarea puede llevar un **responsable**: un nombre simple, que se define o borra con
`PUT /jobs/{job_id}/assignee` con `{"assignee": "Dana Reyes"}` o
`{"assignee": null}`. Es metadato de coordinación, no control de acceso: VisionSet no tiene modelo
de identidad, así que nada comprueba que quien escribe anotaciones sea la persona nombrada, y es
legal definir el campo en cualquier estado de tarea o lote: nombrar quién hizo una tarea completada
es atribución, no una reapertura. El nombre se normaliza como todos los demás (NFC, espacios
exteriores recortados, vacío rechazado con `INVALID_NAME`); una tarea sin asignar muestra
`"assignee": null`, nunca una clave ausente. `visionset job assign JOB --assignee NAME` y `--clear`
hacen lo mismo desde un shell.
