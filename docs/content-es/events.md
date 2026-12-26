# Casos

Suscribe a casos para reaccionar para obrar actuado en el proceso actual. Servicios de ámbito publican
casos después de cometer sus cambios. El en-suscriptores de llamadas de autobús de proceso *synchronously y
mantiene ninguna historia de entrega.

```python
from visionset.kernel.domain import BatchApproved, DomainEvent, ReleasePublished
from visionset.kernel.services import BatchService, WorkspaceService

with WorkspaceService.open("./road-signs") as workspace:
    workspace.event_bus.subscribe(BatchApproved, lambda e: print("approved", e.batch_id))
    workspace.event_bus.subscribe(DomainEvent, audit_log)  # everything

    BatchService(workspace).approve(batch.id)  # prints, after the transaction commits
```

## Las suscripciones son por tipo

*`subscribe(BatchApproved, handler)` Angosta lo que el *handler está entregado; *`subscribe(DomainEvent,
handler)` es el coger-todo, porque los partidos de autobús con *`isinstance` y cada caso deriva
de *`DomainEvent`. Una serie de tema pondría la misma información a algún lugar el tipo *checker
no lo puede leer, y un *handler tendría que *re-comprobar qué  recibió.

La entrega es **orden de inscripción **. Aquello no es una reclamación aproximadamente causalidad o prioridad - es sencillamente
el orden único que es reproducible, dicho fuera de fuerte así que nadie infiere un esquema de él.

## Dos reglas, y  son el contrato entero

### La emisión pasa después del cometer

Cada *emitting servicio de ámbito sigue el mismo patrón: la obra pasa dentro de *`unit_of_work()`, el resultado
está atado a un lugareño, las salidas de bloque - cuál es donde *SQLite de hecho comete - y sólo entonces es
el caso publicó.

```python
with self._workspace.unit_of_work() as uow:
    ...
    approved = uow.batches.update(...)

self._workspace.event_bus.publish(BatchApproved(...))
return approved
```

Dos cosas siguen, y ambos asunto más de ellos mira:

- Un suscriptor nunca puede ver obra que estuvo rodado atrás. Un caso es sólo nunca sobre una
  transacción que tuvo éxito.
- Un suscriptor no puede *causar* un *rollback. Por el tiempo  corre  hay no transacción abierta para
  su excepción para aterrizar en.

*`ReleaseService.publish` Publica después de su *`except ConstraintViolated` cláusula, no meramente después del
 *`with`: unas superficies de raza de etiqueta perdidas en cometer tiempo, así que anunciando cualquier más temprano anunciaría una
emisión que no existe.

### Un suscriptor que cria está contenido, pero no *silenced

*`InProcessEventBus` Carreras cada *handler dentro de *`try/except Exception`. Un *handler aquello cria es
*logged con su *traceback, el *handlers registrado después de que él todavía corrido, y *`publish` regresos
normalmente. *`BaseException` Es intencionadamente no cogido - un *`KeyboardInterrupt` es el operador
que habla, y tragándolo haría *Ctrl-C depende encima si un caso pasó para ser en vuelo.

 Hay ningún rompiente de circuito. Un suscriptor que falló encima un caso está ofrecido el próximo un:
en-la mayoría de-una vez es una hacienda de cada entrega, no un veredicto en el suscriptor.

El registro es el *kernel  único *logger, *`visionset.kernel.adapters.in_process_event_bus`. Nunca es
configurado aquí - una biblioteca que llamadas *`basicConfig` ha tomado una decisión que pertenece al
programa *embedding lo, así que el CLI, el servidor de RESTO y *MCP cada conjunto arriba de *handlers para ellos.

## Como máximo una vez

Ningún *retries, ningún *queue, ninguna persistencia, ningún *outbox. Un caso cuyo suscriptor crió está ido, y así que
es uno el proceso muerto antes de entregar. Aquello es un techo deliberado  más que un descuido:
haciendo la entrega fiable significa hacer lo duradero, el cual significa una mesa, el cual significa una segunda
fuente de verdad sobre qué pasado junto al la transacción ya escribió.

Cualquier cosa necesitando más quiere un autobús duradero, y el *`EventBus` el puerto puede frente uno más tarde sin una
visita sola que cambia. Hasta entonces, **un suscriptor no tiene que ser la cosa única que sabe
algo**. Cualquier cosa carga-aguantando está derivado de la tienda, la conclusión de lote de la manera y
progreso de anotación ya son.

Los accidentes son donde aquella regla es visible. Un trabajo el inicio del servidor-arriba la porra resuelve tan fallada
anuncia nada - la porra publica no *`BackgroundJobFailed` - y un *ingest dejado en
*`running` por un proceso asesinado nunca publica *`IngestCompleted`. El récord de ambos es en la
tienda: el *`job` la fila lee *`failed` con la razón de la porra, y el *`ingest_job` estancias de fila en
*`running`. *`BackgroundJobFailed` Lleva el mensaje y no el clasificado *`error_code`
(*`WORKSPACE_DISK_FULL`, *`WORKSPACE_NOT_WRITABLE`, ...); Un suscriptor que necesidades el código lee la
fila de trabajo. Ve [De fondo *jobs](background-jobs.md#after-a-crash).

## Los casos

Cada caso lleva *`id`, *`name`, y *`occurred_at`. El *timestamp está normalizado a UTC y
requiere un huso horario. Modelos de caso están congelados y *serialize a *JSON. Campos de secuencia como
*`asset_ids` es *tuples. El caso de éxito para un trabajo de fondo también lleva un *JSON mapeo de resultado.

| Caso | *Emitted por | Lleva |
| --- | --- | --- |
| *`BatchApproved` | *`BatchService.approve` | *`batch_id`, *`project_id`, *`schema_version`, *`job_ids`, *`asset_count` |
| *`BatchCompleted` | *`BatchService.complete` o *`BatchService.finish` | *`batch_id`, *`project_id`, *`asset_count` |
| *`AnnotationsWritten` | *`AnnotationService.add` / *`enter_unreviewed` / *`update` / *`delete` | *`job_id`, *`batch_id`, *`operation`, *`asset_ids`, *`annotation_ids` |
| *`ReleasePublished` | *`ReleaseService.publish` | *`release_id`, *`dataset_id`, *`project_id`, *`tag`, *`manifest_hash`, *`schema_version`, *`asset_count`, *`annotation_count` |
| *`IngestCompleted` | *`IngestService` | *`ingest_job_id`, *`project_id`, *`source_id`, *`asset_count` |
| *`BackgroundJobSucceeded` | expedidor de trabajo De fondo | *`job_id`, *`job_type`, *`processed`, *`result` |
| *`BackgroundJobFailed` | expedidor de trabajo De fondo | *`job_id`, *`job_type`, *`error`, *`attempt` |

*`AnnotationsWritten` Es uno por **llamada**, no uno por cajas: todo cuatro escribe es todo-o-nada
sobre un entero *payload, así que uno llama es una cosa que pasó. *`enter_unreviewed` Informes *`add` cuándo  escribe #sello y *`delete` cuándo la sustitución sólo saca #sello. Su *`asset_ids` es
*deduplicated - muchos boxea encima una imagen es una ventaja  tocó.

*`ReleasePublished` Lleva *`manifest_hash` así que un suscriptor puede leer el entero congelado *snapshot
fuera del *blob tienda sin ser lo entregó.  Es también por qué publicando escribe ningún
[*dataset cambio-*log](datasets.md) entrada: las mutaciones de récords del registro del tronco, y publicando
muta nada en él. "Una emisión pasó" es un caso.

*`IngestCompleted.asset_count` Incluye ambas filas de ventaja crearon por la carrera y existiendo las ventajas
emparejaron por contenido.  Cuenta las ventajas regresaron por la carrera, los cuales pueden completar sin
crear un lote.

Si la ingestión de carreras del servidor en un proceso de trabajador, el trabajador tiene su autobús propio. Suscriptores en
el *API el proceso puede observar el resultadodetrabajo de fondo en el autobús de expedidor. Ve
[De fondo *jobs](background-jobs.md#events).

### *`name`, y por qué  es dos tipos

*`name` Es un sencillo *`str` en *`DomainEvent` y un angostado *`Literal` *default en cada subclase. Un
*escritor* por tanto puede no *misspell uno, mientras un *lector* que aguanta un *payload algún más tardío *VisionSet
*emitted todavía puede cargar él como *`DomainEvent` y ver qué  se apellidó.  Es la misma ruptura  como
[*`DatasetChange.operation` *vs *`DatasetOperation`](datasets.md), para la misma razón: un récord
*outlives la complexión que lo escribió.

## Composición

El autobús es el tercer puerto  en el [*workspace](workspaces.md), junto al *metadata tienda y el
*blob tienda, y  está logrado la misma manera  - *`workspace.event_bus`. Así que un servicio todavía toma una
dependencia, y *`WorkspaceService` es todavía el módulo único en el *kernel que nombres un adaptador.

Un autobús por abierto *workspace, construido por *`event_bus_factory` en *`init`/*`open`. Nunca un módulo-nivelar
*singleton: dos *workspaces abierto en uno procesa no tiene que compartir suscriptores, y reabriendo un
*workspace no tiene que heredar el último un es.

```python
workspace = WorkspaceService.open("./road-signs", event_bus_factory=lambda: my_bus)
```

El autobús no es cerrado por *`WorkspaceService.close()` y tiene nada para cerrar -  aguanta una lista de
*callables. Sólo la base de datos mantiene una conexión.

## Qué es intencionadamente no aquí

- **Ninguna persistencia.** Los casos no son filas, no hay ninguna migración, y *`format_version` es
  *untouched por este. Un registro de caso sería una segunda cuenta  de qué pasado junto al la
  transacción escribió.
- **No *async, ningún hilo.** *`publish` Llamadas *handlers en el hilo y los regresos de la visita cuándo
   están hechos. Un suscriptor lento retrasa la llamada que *emitted el caso - cuál es una razón para mantener
  los suscriptores baratos, y una razón un autobús duradero es la respuesta eventual  para cualquier cosa aquello no es.
- **Ninguna garantía de ordenar más allá uno procesa.** Orden de inscripción dentro un autobús es todo  aquello está
  prometido.
- **Ningún caso en cada operación.** Creando un proyecto, rebautizando un, promoviendo al tronco y
  empezando un lote *emit nada. Los cinco encima son los algo fuera del *kernel tiene una
  razón para reaccionar a; el resto puede ser añadido cuándo un suscriptor les quiere, más que por adelantado.
