# Trabajos

Un trabajo cubre un subconjunto de las ventajas en un lote aprobado y sigue el progreso de cada ventaja.
*`BatchService.approve` Crea los trabajos. Uso *`JobService` para empezar un trabajo, progreso récord, o
completarlo. Las mismas #sello pueden parecer en una ventaja en trabajos múltiples. Cada trabajo mantiene su progreso
propio para aquella ventaja.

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

## Dos máquinas, ambas mesas

Ambos vivo en *`kernel/domain/task.py`; el servicio les consulta y nunca les reafirma.

```
pending ──start──> in_progress ──complete──> completed
```

El trabajo  propio *lifecycle es un-manera, como su lote. Un trabajo completado afirma que cada ventaja
en él estuvo tratada, y reapertura uno dejaría la conclusión del lote - cuál está derivado
de estos - tranquilamente fuera de cita.

Debajo lo, cada movimientos de ventaja a través de *`ASSET_PROGRESS_TRANSITIONS`:

| De | Puede acaecer | Por qué |
| --- | --- | --- |
| *`unannotated` | *`annotated`, *`skipped`, *`pre_labeled` | Lo era *labeled, marcado revisado con nada para etiquetar (una muestra negativa - ver [anotaciones.*md](annotations.md#a-frame-can-be-reviewed-and-hold-nothing)), decidió en contra, o un modelo escribió *unjudged #sello a él. |
| *`pre_labeled` | *`annotated`, *`unannotated`, *`skipped` | Una persona es edita lo tomó encima; su última #sello estuvo eliminada;  estuvo decidido en contra. |
| *`annotated` | *`unannotated`, *`skipped`, *`review_pending`, *`pre_labeled` | Su última anotación estuvo eliminada;  estuvo decidido en contra después de todo;  estuvo entregado; la aceptación que lo tomó encima de *`pre_labeled` estuvo deshecho. |
| *`skipped` | *`unannotated` | La decisión estuvo revocada mientras el trabajo es abierto. |
| *`review_pending` | *`annotated`, *`accepted` | Un *reviewer lo envió atrás, o lo tomó. |
| *`accepted` | *Nada* | la aceptación acaba la ventaja  *workflow en este trabajo. |

Cualquier cosa fuera de la mesa cria *`InvalidTransition`, nombrando lo que la ventaja *puede* acaecer.

*`mark` Paseos cada borde de aquella mesa pero uno: no puede mover una ventaja **a** *`pre_labeled`.
Aquel estado dice que un modelo escribió etiqueta nadie ha juzgado, y sólo las #sello lo pueden hacer ciertas -
un *unjudged escribir (un *pre-etiquetar corrido), una aceptación deshecha abajo a las #sello  encontró, o un lote cortado sobre una ventaja cuyas #sello son todo
modelo -hechos ([lotes.*md](batches.md)) - Tan *`mark` lee *`MARK_TRANSITIONS` - la misma mesa sin aquel borde
de entrada - y residuos él con *`InvalidTransition` en cada superficie (#953).

### Seis de aquellos bordes están derivados de las anotaciones

El progreso es todavía intencionadamente no las anotaciones - el párrafo en la copa de estos controles
de página. Seis bordes encima son consecuencias quietas de un escribir, no de *`mark`: escribiendo la primera
anotación en un *untouched la ventaja lo mueve *`unannotated → annotated`, y eliminando sus últimos un
movimientos él atrás - el par normal, hecho por *`AnnotationService.add`, *`update` y *`delete`. Un
tercio, hecho por *`AnnotationService.enter_unreviewed`, mueve un *`unannotated` ventaja directamente a
*`pre_labeled` cuándo las #sello de un modelo aterrizan encima él *unattended. Un reemplazando *pre-etiquetar corrido escribe a
un *`pre_labeled` marco y lo deja *`pre_labeled` — quedándose no es un borde — o, hallazgo nada,
lo regresa a *`unannotated` por el mismo borde de eliminar. Dos más es la misma forma un
estatal encima: una persona es primero editar en un *`pre_labeled` el marco lo toma encima, moviéndolo a
*`annotated`, y eliminando su última #sello lo regresa a *`unannotated` - ambos hechos por el mismo
*`add`, *`update` y *`delete`, no una puerta nueva. El sexto,
*`annotated → pre_labeled`, es una aceptación deshecha; un deshacer aquel *empties el marco antes de poner una
#sello atrás monta *`unannotated → pre_labeled` en cambio. Ve
[anotaciones.*md](annotations.md#undoing-an-acceptance-returns-the-frame-to-review). Todo seis comete en la misma transacción como el
escribir aquello les causa, así que ninguna visita tiene que recordar a *`mark` después de que marcaje.

Los otros tres estados son los  ninguna anotación escribe puede justificar por él. *`skipped` Significa
alguien escogió no para etiquetar esto; *`accepted` significa un *reviewer lo tomó; *`review_pending` significa una
persona entregó esto para reseña. Una caja que es dibujado o borrado contradice ninguno de ellos, tan *`mark`
estancias su puerta única. La regla debajo cada escribir-el borde derivado es *`progress_after_annotating`
en *`kernel/domain/task.py`; ve [anotaciones.*md](annotations.md).

### ...Y los otros tres residuos el escribir francamente

```python
WRITABLE_PROGRESS  # {unannotated, annotated, pre_labeled}
```

*`AnnotationService.add`, *`update` y *`delete` todos consultan esto, junto a la puerta de lote. Una ventaja
en cualquier de las otras tres respuestas *`AssetNotWritable` (409 *`ASSET_NOT_WRITABLE`), nombrando el estado
 es en.

Almacenando la #sello y dejando el progreso sólo era la respuesta más vieja, y  era peor que
 miraba. Nada dijo el escritor su obra había ido en ninguna parte - y para *`skipped`  fue más allá
que en ninguna parte: *`PROMOTABLE_PROGRESS` hojas que estatales fuera, así que las #sello estuvieron aceptadas, mantenidos, y
entonces **silenciosamente caídos en ascenso**. La negativa es lo que  marcas que *unreachable.

El remedio es la mesa de transición . *`skipped → unannotated` Es el tomar-él-borde posterior, así que un *skip
revocado mientras el trabajo es marcas abiertas  la ventaja *writable otra vez. *`accepted` Tiene ninguna salida en absoluto, por
diseño, el cual es por qué corrigiendo la obra aceptada significa un lote nuevo más que un movimiento de progreso.

### ...Y tan hace un trabajo aquello ha ya acabó

```python
OPEN_JOB_STATES  # {pending, in_progress}
```

La tercera puerta, y el aquello llegó dura (#439). *`JobService.complete` No **completa**
el lote - *`BatchService` deriva que por separado cuándo pedido - así que el estado normal de un
trabajo acabado es *dentro de un lote que es todavía abierto*. La puerta de lote por tanto tuvo nada para decir
aproximadamente lo, y hasta que esto existió un trabajo completado fue en aceptar #sello y movimientos de progreso: la
palabra "acabó" describir nada, y aterrizaje de obra donde nadie lo buscaría.

*`AnnotationService.add`, *`enter_unreviewed`, *`update` y *`delete` consultarlo, y tan hace
*`JobService.mark`; todo cinco respuesta *`JobFinished` (409 *`JOB_FINISHED`). Lee es *untouched -
*`AnnotationService.for_asset` pases ninguna puerta pero afiliación, porque un espectador obra acabada encima
tiene que ser capaz de asomarlo.

El remedio no es un movimiento. *`JOB_TRANSITIONS` Da *`completed` ninguna manera atrás, por la misma
riñaadelanteúnica un lote completado es inmutable por, así que corrigiendo la obra acabada significa un
lote de corrección.

Tres puertas, tres cuestiones: *`BatchNotInAnnotation` dice nadie abrió este lote, y su
remedio es para  empezarlo. *`JobFinished` Dice este trabajo dentro de un lote abierto es encima, y no tiene ningún
remedio - un lote es *partitioned a trabajos que llegada en tiempo diferente, y el primer para acabar
congelaciones sus marcos propios mientras sus vecinos llevan encima. *`AssetNotWritable` Dice esta ventaja dentro de un
trabajo abierto está hecha siendo *labeled.

### Marcando un estado  es ya en es un no-*op

```python
jobs.mark(job.id, asset.id, AssetProgress.ANNOTATED)
jobs.mark(job.id, asset.id, AssetProgress.ANNOTATED)  # fine, changes nothing
```

Una excepción escribe: marcando *`annotated` un marco que una aceptación resolvió es una persona que está
detrás todas sus #sello, así que [deshaciendo el *acceptance](annotations.md#undoing-an-acceptance-returns-the-frame-to-review)
ya no lo regresa a *`pre_labeled`.

El progreso es un marcador  conducido por qué *annotators , y *re-declarando no es un movimiento. Esto es
intencionadamente a diferencia de *`BatchService.approve`, donde una segunda llamada  *re-partición el lote.

*`mark` Es un método más que cinco *intent-nombró unos porque *`MARK_TRANSITIONS`, derivados de
la mesa, es la totalidad de qué es legal, y una segunda ortografía de él  sólo drift. Más amistoso *wrappers pertenecer en las
superficies - un CLI *`visionset job skip`  mapa a este.

## Dos escritores encima un trabajo, y lo que un éxito significa (#302)

Una persona que anota mientras un *MCP el agente obra el mismo trabajo es el caso normal  aquí, no un
borde un - tan  vale decir exactamente lo que el *kernel promesas aproximadamente lo.

**Un escribir que los regresos ha pasado.** No es "estuvo intentado", y no es "era legal cuándo
 estuvo decidido". Aquello no fue cierto antes de que: *`mark` leído el entero *`AnnotationJob`, cambió una
entrada de *`progress`, y escribió la entidad atrás - y *`Repository.update` reemplaza una fila entera.
Tres *overlapping se move *ventajas* diferentes de un trabajo cada cual leído el mismo mapa, cada cual escribió
atrás su copia propia de él, y el último un ganó. Tres éxitos, una ventaja movió, nada
rechazó *anywhere. *SQLite  el escritor solo no lo impide: *serializing el *escribe* no es
*serializing leído-modificar-escribir, y *pysqlite *defers *`BEGIN` al primero escribir, así que ninguno de aquellos
lee es dentro de una transacción en absoluto.

Dos cosas locierran, y  son mitades diferentes :

- **El progreso está escrito una ventaja  a la vez**, a través de *`UnitOfWork.set_asset_progress` - el
  puerto es uno  escribe aquello no es un repositorio, para la razón *`batches_holding` es un leído
  aquello no es. Dos se move las ventajas diferentes son dos filas  y no puede chocar en absoluto.
- **El escribir es *guarded en el valor el movimiento estuvo decidido en contra**, en la misma declaración que
  lo escribe.  Hay ninguna columna de versión: el contendido *datum *es* el progreso, así que una versión
  sólo sería un segundo nombre para él. Un guardia que falla cria *`StaleWrite`, nombrando tanto el
  estatal la visita leída y el estatal aquello es de hecho allí, así que un *re-leído y un *resubmit es el
  remedio entero.

*`StaleWrite` No es *`InvalidTransition`, y la diferencia vale mantener: aquello uno significa el
movimiento no es en la mesa en absoluto, esto uno significa  era en la mesa de donde la visita leída
y el estado ha movido desde entonces. Un escritor de perder cuyo objetivo es *ya almacenado* no es rechazado -
el no-*op la regla encima no para significando qué  significa porque alguien más cogido allí primero.

Escribiendo las #sello toma el mismo guardia, para la misma razón: *`AnnotationService` progreso de movimientos
a través de *`progress_after_annotating`, y dos *annotators marcaje dos ventajas de un trabajo utilizaron para
poner atrás cada cual otro es progreso. Aquel servicio es todo -o-nada, así que un guardia que falla allí rueda
las #sello atrás con él - cuál es el resultado sincero , desde el movimiento  implicaron estuvo derivado
de un estatal nadie es en.

El trabajo  propio *`state` toma el mismo guardia: *`start` y *`complete` escribir a través de
*`UnitOfWork.set_job_state`, el cual actualiza sólo el *`state` columna y sólo si es todavía lo que
la llamada leyó. Un trabajo que estuvo completado mientras uno de ellos decidía no es reabierto; la llamada
cria *`StaleWrite`.

Un guardia en la fila una llamada escribe no puede ver una fila él sólo leído, así que las dos decisiones que giró
las filas están aguantadas explícitamente. Una vez su pase de controles propio, un escribir a un trabajo - *`mark` y cada #sello
escribe - reescribe el estado del trabajo a él, *guarded, el cual toma el escribir la cerradura en un trabajo
confirmó abierta; un *`complete` que comprometido en entre marcas  cria *`JobFinished`. Un *`mark` aquello
cambia nada regresa antes de que aquello y toma ninguna cerradura, y tan hace un *`add` de ninguna #sello.

**Empezando un trabajo dentro del escribir.** *`JobService.starting_on_write(job_id)` Es una #gerente de contexto
para una superficie que inicios un trabajo en su visita  *behalf (*MCP hace; el RESTO y el CLI mantienen un explícito
*`start`). Interior él, el *guarded escribir por encima de movimientos el trabajo nombrado de *`pending` a *`in_progress`
en vez de a él, a través del mismo *`JOB_TRANSITIONS` borde, y *`complete` marcas tanto *hops en
su una transacción. El inicio por tanto comete o corros atrás con el escribir: un rechazado escribir -
una anotación desconocida *id, una ventaja cuyo marcaje es encima, un lote cerrado, un *unsettled
*`complete` - hojas el trabajo *`pending`. El mango  *`started` turnos *`True` sólo una vez una transacción
que hizo el movimiento ha cometido; un trabajo otra visita empezó primero lee *`False`, y un
*`completed` uno está rechazado por *`JobFinished` como encima. El *seam es *scoped al hilo de llamar o
tarea y fines con su bloque. *`complete` *re-Lee el progreso después de
su propio *guarded escribe, bajo aquella cerradura, y cria *`JobNotComplete` si una ventaja estuvo movida atrás
mientras tanto. Cualquier manera un trabajo completado nunca aguanta un *unsettled ventaja.

Un valor de consecuencia que declara: **ningún escribir de un trabajo toca sus ventajas' progreso.** El estatal escribir
cambios una columna y nunca reconstruye el por-filas de ventaja del mapa  leyó.

## Qué un trabajo y una ventaja dicen  dejan

*`JobOut` Y *`BatchAssetOut` llevar *`allowed_actions`, derivado en
*`kernel/domain/capabilities.py` de las mesas en esta página.

**Cada acción de trabajo necesita el lote abierto.** *`JobService` Carreras *`require_open_batch` antes de que
 consulta *`JOB_TRANSITIONS`, así que un *`pending` trabajo dentro de un *`approved` el lote declara *nada* incluso
aunque la mesa sólo lo llamaría *startable. Aquella dimensión es exactamente lo que un cliente
*re-derivando las reglas de *`JOB_TRANSITIONS` caería. *`complete` Es *refined por
*`SETTLED_PROGRESS` también, el cual cuesta nada: un trabajo lleva su propio por-mapa de ventaja.

*`start` Y *`complete` es el dos aquello mueve el trabajo. ***`pre_label` Es el tercio, y mueve no estatal
 en absoluto**: un trabajo que es *`pending` o *`in_progress`
(*`OPEN_JOB_STATES`) dentro de un *`in_annotation` el lote lo declara, y un *`completed` el trabajo declara
nada cualquier cosa su lote es.  Es el *declaration detrás
[*pre-*labeling](batches.md#pre-labeling) — una carrera es encima un trabajo  ventajas, así que el trabajo es lo que
ofertas él — y él está declarado de aquellos dos estados sólo, en *`BatchAction.PRE_LABEL`
precedente: si
el local *runtime es instalado y si el clavado *schema tiene una clase una detección puede aterrizar encima
no es hechos sobre el trabajo, y escondiendo el control en cualquier tierra dejaría aquellas negativas
en ninguna parte para ser asomados. Un trabajo también aguanta **como máximo uno carrera viva** (*`queued` o *`running`): una
petición equivalente lo une y un diferente uno está rechazado *`PRE_LABEL_RUN_CONFLICT`, así que el
*declaration dice el trabajo *puede* ser pedido, no que nada ya está corriendo
([el *rule](architecture/backend/jobs.md#one-live-pre-label-run-per-job)).

Una carrera resuelta está grabada resultado  también lleva su *`statistics`, las anotaciones  cometió por
clase con la confianza propia del modelo, y un resultado grabado antes de que  existieron lleva ninguno, el cual
lee tan inutilizable más que cero ([qué un corrido *reports](batches.md#pre-labeling)).
*`JobOut.pre_label_run` No Les publica.

Mientras una carrera es *`running`, *`JobOut.pre_label_run` también nombra su ***`owner`**, el proceso que lo
aguanta, y ***`owner_liveness`**, qué podría ser probado sobre aquel proceso aquí: *`alive`, *`gone` o
*`unknown`. Una carrera cuyo dueño está ido está resuelto por la lancha próxima o inicio de servidor, y así que es un
servidor  *dispatched la carrera que lee *`unknown`. Un *inline la carrera que lee *`unknown`, en otra máquina,
detrás de una sonda rechazada o *tagged sin tiempo de inicio, está resuelto sólo por un **explícito
abandonar** *scoped a aquel corrido *id y dueño y confirmado por una persona.  Deja la fila *`failed`
con *`PRE_LABEL_RUN_ABANDONED`, mata nada, mantiene cada marco la carrera introdujo, y vallas la
carrera vieja de modo que  escribe nada más
([propiedad y *recovery](architecture/backend/jobs.md#run-ownership-recovery-and-the-fence)).

**Por ventaja, dentro de un trabajo abierto en un *`in_annotation` lote:**

| El progreso | Declara |
| --- | --- |
| *`unannotated` | *`annotate`, *`observe`, *`skip` |
| *`pre_labeled` | *`annotate`, *`skip`, *`confirm` |
| *`annotated` | *`annotate`, *`observe`, *`skip`, *`submit_for_review` |
| *`skipped` | *`restore` |
| *`review_pending` | *`accept`, *`return_to_annotator` |
| *`accepted` | *nada* |

*Anywhere Más - un borrador, un lote aprobado, un completado un - cada ventaja declara nada,
porque nada puede ser escrito a un lote nadie abierto o uno aquello ha cerrado. **Un trabajo
acabado *empties la columna la misma manera**, dentro de un lote que es todavía abierto: *`asset_actions` lee
*`OPEN_JOB_STATES`, así que la mesa encima es lo que una ventaja dice mientras su trabajo es *`pending` o
*`in_progress`, y *`completed` es *nada*, cualquier cosa la columna de progreso  *otherwise deja.

*`annotate` No es un movimiento de progreso:  es el derecho de añadir, cambio o sacar #sello, el cual es
*`WRITABLE_PROGRESS` y el dos *lifecycle las puertas juntas. El seis otros cada nombre un borde de
*`ASSET_PROGRESS_TRANSITIONS`. Seis bordes legales están derivados más que listados junto a un nombre. El
primeros dos son *`unannotated ↔ annotated`, el par una anotación que parece o desapareciendo marcas en
su propios. Tres más es la misma forma un estatal encima: *`unannotated → pre_labeled` es lo que un
modelo  *unattended escribir marcas en la misma transacción como sus #sello, *`pre_labeled → annotated` es
una persona es edita tomar el marco encima, y *`pre_labeled → unannotated` es aquello edita eliminar la última #sello del
modelo. El sexto, *`annotated → pre_labeled`, es una aceptación deshecha. Cinco de los seis no tienen ningún nombre en absoluto, y nadie clics les:  son la
consecuencia  de *`annotate`, el cual está declarado en ambos *`unannotated` y *`pre_labeled`, y el borde
de entrada a *`pre_labeled` es la consecuencia de un trabajo-nivelar *pre-acción de #sello más que un
por-ventaja un. *`pre_labeled → annotated` Es el borde con dos maneras para  montarlo:
un editar, el cual está derivado como el otro cinco, y *`confirm`, el cual unos clics de persona para mantener las #sello de un
modelo como el marco  propio sin editarles - las #sello existen cualquier manera, el juicio
de récords del marcador. Ofreciendo muy del otro cinco como control  significaría cambiar un marcador mientras
las #sello se quedan puestas.

*`observe` No es un movimiento de progreso tampoco:  es el derecho de añadir uno de las #sello de la ventaja a un
[*track](annotations.md#a-track-observes-annotations-an-annotation-knows-nothing-of-tracks), el cual es
*`annotate` menos el progreso declara *`ASSET_WITHHOLDINGS` nombres para él. Hoy aquello es *`pre_labeled`,
cuya salida de modelo un reemplazando *pre-etiquetar corrido elimina sin pedir. **Un *writable la ventaja dice por qué él
*withholds una acción**: *`BatchAssetOut.withheld_actions` listas cada código de negativa con las acciones él
*withholds, así que un *`pre_labeled` la ventaja lleva
*`[{"code": "ASSET_NOT_JUDGED", "actions": ["observe"]}]` y un observar enviado en todo caso está rechazado con
aquel código, leído de la misma mesa. La lista es vacía *wherever *`annotate` no es declarado: allí
la ventaja está leída-único, y el lote, el trabajo y el progreso ya dicen por qué.

Un ***keyframe** no es una acción:  es un leído de una anotación en una ventaja cuyo progreso en este
trabajo graba que una persona juzgó sus #sello, así que nunca es declarado en una ventaja. *`KEYFRAME_WITHHOLDINGS`
Nombres el progreso declara aquello lo rechaza y la negativa: *`unannotated` y *`pre_labeled` es
*`ASSET_NOT_JUDGED`, *`skipped` es *`ASSET_NOT_WRITABLE`, y *`annotated`, *`review_pending` y
*`accepted` capacita. La regla es sobre el progreso de este trabajo en el tiempo del leído: otro lote
abierto que aguanta la misma ventaja todavía puede cambiar sus #sello después, y un frescos leídos a través de
este trabajo entonces puede regresar una #sello nadie juzgó. Un consumidor detecta que por comparar la
anotación *id y el *`revision` lo almacenado, desde la revisión sólo no cubre una
sustitución con el mismo contenido; la comparación es un leído, así que  angosta la ventana y no
lo saca. Ve
[*Keyframes](annotations.md#keyframes-a-judged-annotation-at-an-occurrence).

*`observe` Es un derecho el lote, el trabajo y la beca de progreso, **no una promesa que la ventaja es una
#puesto  de una secuencia**: un quieto de un directorio de imagen o un punto-escáner de nube lo declara demasiado, y un
observar allí está rechazado para qué la ventaja es, como las reglas de pista dicen.

## Resuelto, no terminal

```python
SETTLED_PROGRESS  # {annotated, skipped, accepted}
```

*`complete` Residuos mientras cualquier ventaja es fuera de aquel conjunto, con *`JobNotComplete` nombrando cuántos
es excepcional y en qué estados.

El conjunto está nombrado para qué  significa - *no bloquea conclusión* - más que "terminal",
el cual sería una mentira : un *`annotated` la ventaja todavía tiene tres movimientos dejaron. Qué no tiene es
obra excepcional. *`unannotated` Bloques porque el marcaje no ha pasado; *`review_pending`
bloques porque la reseña ha no.

La reseña es opcional. Un *`annotated` cuentas de ventaja hacia conclusión de trabajo. Si  entregas él para
reseña,  tiene que mover atrás a *`annotated` o adelante a *`accepted` antes del trabajo puede completar.
En el navegador, el azulejo de la reseña de trabajo para unas ofertas de marco **Entregan para reseña** o **Aceptar** cuándo la
ventaja deja la acción.

**Un *reviewer es "ningún" es *`return_to_annotator`**, el *`review_pending → annotated` borde.  Mantiene
cada #sello y hace el marco *writable otra vez; mientras las esperas de marco en *`review_pending`, cada
#sello escribe está rechazado con *`ASSET_NOT_WRITABLE`. El navegador lo ofrece tan **Regreso a *annotator**
en el azulejo de la reseña de trabajo para un marco que lo declara.

**Un *pre-la #sello tiene ningún rehusar verbo.** *`pre_labeled` Declara *`annotate`, *`skip` y *`confirm` y
nada aquel *discards: rehusando las #sello de un modelo significa eliminar les, y eliminando los últimos un
regresos el marco a *`unannotated`. Un marco en aquel estado no es un revisado negativo; todavía bloquea
 el trabajo hasta una persona lo marca *`annotated` (revisado, nada para etiquetar) o *skips lo.

### Confirmando un trabajo  *pre-*labeled marcos al por mayor

*`JobService.confirm_pre_labeled(job_id, min_confidence=None)` Mantiene las #sello de un modelo en cada
*`pre_labeled` marco de un trabajo, en una transacción. Cada marco monta el *`confirm` borde
(*`pre_labeled → annotated`), el mismo movimiento unas marcas de persona encima uno enmarca; nada aterriza *`accepted`,
el cual es un *reviewer tomando obra entregada, así que **esto no es una reseña y graba ninguno**. Las
#sello no son tocadas y mantener *`provenance: "model"`, su *`model_ref` y su confianza.

**Él *skips reseña humana, y dice así que dónde el marco está listado.** Cada fila  mueve es estampó
*`bulk_confirmed` en el mismo *guarded escribir como el movimiento, y *`BatchAssetOut.bulk_confirmed` lee
cierto hasta el movimiento próximo del marco, el cual lo aclara. La marca dice que esta llamada movió el marco;
su ausencia no prueba que alguien miraba, desde un guión *looping *`job mark` sobre los mismos
marcos graba nada de la clase. La confirmación cuentas quietas como
la confirmación de la persona para la cruz-regla de lote en
[lotes.*md](batches.md#pre-labeling): Alguien escogió estar detrás de aquellas #sello. Por qué el récord
es un por-marca de marco más que un estado de progreso nuevo es en
[Un *bulk la confirmación está grabada como *one](architecture/decisions/a-bulk-confirmation-is-recorded-as-one.md).

*`min_confidence` Confirma marcos únicos cuya cada #sello de modelo marcadores en o encima lo. Un marco
que lleva una #sello de modelo sin marcadora está pasada encima, porque ningún umbral *vouches para él. Un
*`pre_labeled` marco sin etiquetar en absoluto, o con una #sello un modelo no escribió, está pasado sobre
cualquier el umbral: una persona es editar en otro lote abierto puede dejar uno allí, y confirmándolo
 grabaría un revisado negativo, o la #sello de una persona, nadie juzgado en este trabajo. La
respuesta, *`PreLabelConfirmation`, nombra los marcos  confirmó y cuenta los un umbral dejó
*`pre_labeled` (*`below_threshold`, *`unscored`, *`not_model_labeled`). Un trabajo con nada *`pre_labeled` confirma nada y
no es rechazado. Un trabajo completado es *`JobFinished`, un lote no *`in_annotation` es
*`BatchNotInAnnotation`, y un marco que movido bajo la llamada es *`StaleWrite` con nada
confirmó.

## Completando un trabajo no completa su lote

*`BatchService.complete` Deriva que de sus trabajos cuándo pedidos. *Cascading Arriba de ahí pondría
 la máquina del lote en dos sitios, y el dos finalmente discreparía. El fin de la
#fragmento encima es el bucle entero: llegada los trabajos, entonces pedir el lote para cerrar.

Al revés es la llamada del lote, no este servicio es: *`BatchService.finish` cierra cada
trabajo inacabado y entonces el lote en una transacción, una vez cada ventaja está resuelta - empezando un
*`pending` trabajo y completando él a través de *`JOB_TRANSITIONS` como *`start` entonces *`complete` . Un
guión que resuelve ventajas al por mayor y nunca abre unas necesidades de trabajo sólo que uno llama. Ve
[el acabado cierra los trabajos y el lote *together](batches.md#finishing-closes-the-jobs-and-the-batch-together).

## La obra sólo pasa dentro de un lote abierto

Cada escribir aquí requiere el lote para ser del trabajo *`in_annotation`, más *`BatchNotInAnnotation`.
Antes que el lote todavía está siendo comisariado o sólo ha sido sólo aprobado; después de que lo, la obra
está cerrada.

*`AnnotationService` Cria el mismo error para el mismo que escribe razón una anotación a un
trabajo cuyo lote no es abrir es la misma negativa, y un error para él bate dos. No reafirma
 el control tampoco: *`JobService.require_job` y *`JobService.require_open_batch` es
público y tomar una unidad de obra, así que la visita les corre interior su transacción propia y  hay
uno *ladder de trabajo a lote más que dos aquello puede ir a la deriva.

## *`next_pending` Está ordenado, y el orden está almacenado

```python
jobs.next_pending(job.id, 20)  # the next 20 assets waiting to be labeled
```

Único *`unannotated` ventajas: esto contesta el *annotator  cuestión, y *`review_pending` está
esperando en un *reviewer, no en un *labeler.  Regresa menos que pedido cuándo menos quedar, nada
en absoluto una vez el trabajo está hecho, y cria *`ValueError` si pidió cero o menos.

El orden es el lote   orden de ventaja propia, el cual es *ingest orden, y  está **almacenado** -
*`annotation_job_asset.position`, la misma forma *`batch_asset` ya utilizó. Antes de aquella columna
existió el viaje de ronda pasó para obrar, porque la colección de niño entera está reescrita en
cada salvar; aquello era un accidente , no un contrato, y "el establo a través de llamadas" necesita un contrato.
Marcando una ventaja en el medio no remodela qué queda.

## Agregación de progreso está derivada

```python
jobs.job_progress(job.id)
jobs.batch_progress(batch_id)
jobs.project_progress(project_id)
```

Todo tres regreso un *`dict[AssetProgress, int]` con **cada** estado como clave, incluyendo los
nadie es en - una visita *charting el progreso tiene que nunca tiene que guardia un *lookup. Nada está
almacenado; cada llamada *recounts.

El proyecto-paseo de nivel va trabajos → de grupos → de tarea de lotes, porque el puerto de persistencia no tiene ninguna
cruz-consulta de mesa: *`Repository.list` toma un solo *`parent_id`. Aquello es *N + 1 lee,
intencionadamente - ver [persistencia.*md](persistence.md). Cuándo  empieza para costar, el fijar es un
método en el puerto, nunca un *SQLAlchemy importación en un servicio.

## En una terminal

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

Cada cual es uno  *`JobService` llamada, salva *`pre-label`, el cual llama inferencia compartida *inline porque una
terminal tiene ningún expedidor para alegar un *queued carrera - *`visionset batch pre-label`  patrón, uno
nivela abajo, y el manda aquí aquello escribe #sello más que grabar que alguien
más  ([*`visionset annotation`](cli.md#visionset-annotation) les escribe de un *payload). *`next` Y *`mark` es qué marca el *lifecycle *drivable de un guión
en absoluto - un lote no puede ser completado hasta cada ventaja ha resuelto, y nada más resuelve uno.
*`job next` Ofertas sólo *untouched ventajas, así que el *ids de *`pre_labeled`, *`skipped` o
*`review_pending` unos provienen *`batch assets --progress`. *`job confirm-pre-labeled` Resuelve cada
*`pre_labeled` ventaja de un trabajo inmediatamente, oculto, como
[*above](#confirming-a-jobs-pre-labeled-frames-in-bulk):  imprime cuántos  confirmó, y con
*`--json` el *`PreLabelConfirmation` documento.
*`JobService.mark`  propio *docstring invita el segundo por nombre. *`job abandon-pre-label` Resuelve una
carrera de correr cuyo dueño no puede ser asomado vivo. *`--run` Y *`--owner` es *`pre_label_run.job_id`
y *`pre_label_run.owner` de *`job list --json`, exactamente tan leído.  Imprime ambos y pide primero;
*`--yes` *skips la cuestión, y residuos decrecientes *`CONFIRMATION_REQUIRED`.

***`--progress annotated` Récords que alguien *labeled una ventaja y escribe ninguna #sello.** Las #sello provienen
 *`pre-label`, *`inference accept` o *`visionset annotation`. Una emisión publicada de un lote conducido sólo con
*`mark` lleva *`annotation_count: 0`, y su manifestar honestamente dice tan.

*`--progress` Ofertas sólo los estados *`mark` puede aterrizar, leído de *`MARK_TRANSITIONS`, y su ayuda
lista los movimientos legales de cada estado de la misma mesa, tan *`accepted` está asomado *reachable sólo de
*`review_pending`. Un valor incorrecto sale 2 listando cada legal un, y *`job progress`  las columnas están leídas del mismo *enum - un sexto estado no puede ser silenciosamente
perdiendo de la mesa. *`-n` Lleva *`min=1`, porque *`next_pending` residuos una cuentanopositiva
con un *bare *`ValueError`.

Los trabajos y las ventajas están dirigidos por ***id sólo**: tampoco tiene un nombre, y ambos *ids salido la orden
anterior  *stdout.

## Encima HTTP

El [*API](api.md) es este servicio, una ruta por método.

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

*`POST /jobs/{id}/pre-label` Es la lancha [*pre-*labeling](batches.md#pre-labeling) describe,
sobre este un trabajo: 202 con el *`annotation.pre_label` fila para encuestar y un *`Location` el encabezamiento que lo
nombra, o que fila  *id otra vez dónde un estado en cartelera este trabajo es ya *queued o corriendo. Un *`completed`
el trabajo está rechazado con 409 *`JOB_FINISHED` más que pasó encima — nombrando un trabajo es una decisión para
correrlo  — y un trabajo cuyo lote no es *`in_annotation` es 409 *`BATCH_NOT_IN_ANNOTATION`. El lote
y lanchas de proyecto abanican la misma fila fuera sobre trabajos abiertos;  hay no *`GET /jobs/{id}/pre-label`,
porque el plan es una hacienda  del alfiler del lote y el modelo, y
*`GET /batches/{id}/pre-label` respuestas él para cada trabajo del lote igualmente - y para un borrador, el cual
no tiene ningún trabajo todavía, provisionalmente contra el activo *schema.

*`POST /jobs/{id}/pre-label/abandon` Toma *`{"run_id", "owner"}`, la carrera de correr  *`job_id` y
*`owner` como *`JobOut.pre_label_run` les asomó, y contesta el trabajo con aquella carrera resolvió.
 Rechaza 409 *`PRE_LABEL_RUN_STALE` cuándo la carrera nombró es ya no el trabajo está corriendo corrido bajo aquel
dueño, 409 *`PRE_LABEL_RUN_OWNER_ALIVE` cuándo el dueño es *provably corriendo en esta máquina (lo
anula en cambio), y 409 *`CONFIRMATION_REQUIRED` sin *`confirm=true`. Como cada puerta, *`confirm` es
un parámetro de consulta, nunca un campo de ente. *MCP Tiene ninguna herramienta para él.

*`JobOut` Lleva ***`batch_id`**, el cual un *`AnnotationJob`  no: los récords de modelo sólo su
grupo de tarea, y un cliente que aguanta un trabajo *id  *otherwise tener ninguna ruta al *schema versión
su obra está juzgada en contra. *`JobService.batch` Es el leído detrás lo. *`task_group_id` Es
intencionadamente ausente - ninguna ruta logra un grupo de tarea, así que publicando el *id sería superficie
de contrato que nunca podría ser sacado.

También lleva ***`pre_label_run`**, este trabajo  la mayoría de reciente *pre-carrera de marcaje - vivo o resuelto,
*`null` donde ninguno nunca corrió, y pasando sobre un corrido que
[tenido nada a *do](batches.md#pre-labeling) - así que un *reload, un segundo tabulador o una carrera lanzada en una terminal está leída
del trabajo más que de un *id algún componente pasó para mantener. *`PreLabelRunOut` Nombres tanto
*ids: *`annotation_job_id` es el trabajo la carrera es encima, *`job_id` el *queue fila para encuestar.

*`ProgressCounts` Es cinco nombró enteros más un total más que un mapa abierto, así que un cliente
generado coge un tipo real  en vez de un *`Record<string, number>`. Cada estado es un campo , incluyendo
los nadie es en.

*`n` Lleva ***`ge=1` en la firma**, y aquello es queaguantacarga más que ordenado: este servicio
rechaza una cuentanopositiva con un *bare *`ValueError`, el cual es fuera del *`VisionSetError` árbol
y lograría el *API es coger-todo *handler como **500**. El atado lo hace *unreachable, el mismo
 trabajo *`gt=0` hace para una fuente  *`extraction_fps`.

Un conjuntos de ruta progreso más que cinco *intent-nombró unos, porque
*`ASSET_PROGRESS_TRANSITIONS` es la totalidad de qué es legal y una segunda ortografía de él iría a la deriva
. Una ventaja el trabajo no lleva es un **404** aquí, donde el *id es un segmento de ruta; el mismo
 error es un **422 ** cuándo  llega dentro de un ente de anotación.

## Quién está obrando un trabajo

Un trabajo puede llevar un ***assignee** — un nombre sencillo, conjunto o aclarado sobre
*`PUT /jobs/{job_id}/assignee` con *`{"assignee": "Dana Reyes"}` o
*`{"assignee": null}`.  Es coordinación  *metadata, no acceder control:
*VisionSet tiene ningún modelo de identidad, así que nada comprueba que la persona que escribe
las anotaciones es la persona  nombró, y el campo es legal de poner en cualquier trabajo o
el lote declaran — nombrar quién  un trabajo completado es atribución , no una reapertura.
El nombre está normalizado como cada otro nombre (*NFC, exterior *whitespace desnudado,
el espacio rechazado con *`INVALID_NAME`); un *unassigned el trabajo lee *`"assignee": null`,
nunca un tono ausente. *`visionset job assign JOB --assignee NAME` Y *`--clear` hacer igual de una concha.
