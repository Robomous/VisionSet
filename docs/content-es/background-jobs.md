# Trabajos de fondo

El servidor *queues operaciones quecorrenmucho tiempo en el *workspace base de datos y les corre en
procesos de trabajador. Uso *`/background-jobs` para listar carreras, progreso de control, anula obra, o
descargar un artefacto de exportación. [Anotación *jobs](jobs.md) describir el *workflow para marcaje
un trozo de un lote.

## La forma

```
FastAPI process                              worker process (spawn)
 ├─ routes ── enqueue ──> job table           ├─ imports the handler by name
 │                          ▲   │             ├─ opens the workspace (once)
 └─ dispatcher thread ──────┘   │             └─ runs it, reporting progress
      claim ──> submit ─────────┼───────────────────────> execute
      settle <── future ────────┘
```

Una reclamaciones de hilo, una carreras de grupo. Alegando es un *SQLite la declaración medida en
microsegundos; corriendo es un descodificar pase encima cinco mil limas o un exportador
que anda un manifestar. *`server/runner.py` Utilizado para hacer el segundo en un hilo, el cual
es por qué esto existe: *CPU-obra atada en el *API el proceso compite con pide
manejar para uno GIL.

## Qué es *queued hoy

| Tipo | *Handler | Lanzado por |
| --- | --- | --- |
| *`ingest.resume` | *`visionset/jobs/ingest.py` | *`POST /sources/{id}/ingest-jobs`, *`POST /ingest-jobs/{id}/resume` |
| *`export.release` | *`visionset/jobs/export.py` | *`POST /releases/{id}/export`; CLI *`export` y *MCP *`export_release` escribir la misma fila *inline |
| *`video.ingest` | *`visionset/jobs/video_ingest.py` | *`POST /projects/{id}/video-ingests` |
| *`inference.download_weights` | *`visionset/jobs/weights.py` | *`POST /inference/connections/{id}/download` |
| *`inference.check_integrity` | *`visionset/jobs/integrity.py` | *`POST /inference/connections/{id}/check-integrity` |
| *`assets.backfill_thumbnails` | *`visionset/jobs/thumbnails.py` | *`POST /projects/{id}/thumbnail-backfill-jobs` |
| *`annotation.pre_label` | *`visionset/jobs/prelabel.py` | *`POST /jobs/{id}/pre-label`, *`POST /batches/{id}/pre-label`, *`POST /projects/{id}/batches/pre-label` (una fila por trabajo) |
| *`annotation.track_proposal` | *`visionset/jobs/track_proposal.py` | *`POST /jobs/{id}/track-proposals`; *MCP *`propose_tracks` escribe la misma fila *inline |
| *`annotation.sequence_proposal` | *`visionset/jobs/sequence_proposal.py` | *`POST /jobs/{id}/sequence-proposals`; CLI *`sequence propose` y *MCP *`propose_sequence` escribir la misma fila *inline; una carrera anulada mantiene el contestado enmarca' propuestas |
| *`annotation.sequence_refresh` | *`visionset/jobs/sequence_refresh.py` | *`POST /jobs/{id}/sequence-proposals/refresh`; CLI *`sequence refresh` y *MCP *`refresh_sequence_proposals` escribir la misma fila *inline;  reestrena sólo los marcos un *keyframe la corrección afecta y escribe nada al *dataset |

Varias operaciones pueden informar progreso para minutos. Una descarga de peso puede ser
*gigabytes, un control de integridad lee cada byte de ellos, y *pre-el marcaje es uno
envía pase por *untouched ventaja - o, donde su *payload lleva
*`replace_model_labels`, por *pre-*labeled uno también - tan todo tres informe para
minutos más que segundos. *`processed` Y *`total` está contado en **ventajas** para
*pre-marcaje, donde la otra dos cuenta bytes y limas. Ninguno de los #CLI
equivalentes *queues: *`visionset inference download`, *`visionset inference
check-integrity`, *`visionset job pre-label`, *`visionset batch pre-label`, y
*`visionset project pre-label` corrido su compartió #ente *inline porque una terminal no
tiene ningún trabajador. El *MCP *pre-herramientas de #sello corren *inline también. Un *inline *pre-etiquetar corrido es todavía
una fila:  está escrito *`running` y su *`worker` nombres su proceso como
*`inline:<machine>:<pid>:<start ticks>`, así que  media en el-vivo-regla corrida abajo
y un accidente deja una fila que dice de quién  era. *MCP *`propose_tracks` Y CLI *`track propose` récord su siguiendo corrido la misma
 manera, tan *`get_track_proposals`, *`track proposals` y *`GET /jobs/{id}/track-proposals/{run_id}` leído sus
propuestas después de la llamada; una fila cuyo proceso acabado sin resolver  está informado tan nunca
yendo para proponer cualquier cosa.
#Cli *`sequence propose` y *MCP *`propose_sequence` récord su secuencia propone corrida la misma
manera, después de cada negativa hecha antes de la carrera; *`sequence show`, *`get_sequence_run` y
*`GET /jobs/{id}/sequence-proposals/{run_id}` leído lo, y un anular petición en la fila, de
*`sequence cancel` o *`POST /background-jobs/{id}/cancel`, parones él en su marco próximo.
#Cli *`sequence refresh` y *MCP *`refresh_sequence_proposals` récord un *refresh corrido la misma manera,
e igual lee y anula lograrlo.

### *Inline Exportaciones

#Cli *`export` y *MCP *`export_release` récord cada cual exporta tan uno *`export.release` fila, así que un
[receta  *`used_by`](preprocessing.md#which-exports-ran-a-recipe) les cuenta tan  cuenta un
*queued un. La fila está escrita *`running`, nombrando el proceso en *`worker` y no idempotente,
cuándo la exportación primero lee una lima; cada negativa hecha antes de aquel (una emisión desconocida, formato,
objetivo o receta, un destino que está rechazado o no vacío, consentimiento, el presupuesto, una imagen
ilegible) deja ninguna fila.  Resuelve *`succeeded` con el resultado de la exportación, *`failed` con el código del
error, o *`cancelled` por un interrumpir, y un proceso que muere lo deja *`running` para
las mismas porras que resuelve cualquier muerto *inline fila. Un *inline la fila tiene no *`archive` en su resultado,
porque nada era *zipped al *workspace: *`background-job download` y la respuesta de
ruta del artefacto que lo produjo no artefacto descargable. Un *queued la exportación está grabada por su *handler
sólo, así que una ejecución es una  rema.

**Un *pre-fila de marcaje es *keyed por el trabajo de anotación  es encima**, *`annotation_job_id`
en su *payload junto al *`batch_id` que ventajas al clavados *schema. Un lote es
*partitioned a los trabajos y una carrera logra las ventajas de un trabajo, así que las lanchas de lote son
una seguidora -fuera: *`POST /batches/{id}/pre-label` *queues una fila por trabajo abierto del lote,
*`POST /projects/{id}/batches/pre-label` uno por trabajo abierto de cada lote seleccionado,
y cada fila está encuestada y anulado en su propio.

**Uno vivo *pre-etiquetar corrido por trabajo de anotación, quienquiera lo lanzó.** Migración 35 añade un índice
único parcial, *`uq_job_live_pre_label`, sobre el trabajo en el *payload de cada *`queued` o *`running`
*`annotation.pre_label` fila, así que el lo insertar es la prueba y la lancha de RESTO, el CLI y *MCP
puede no ambos lo ganan, incluso de los procesos separados que comparten un *workspace lima. El perdedor lee la
carrera viva: pedido la misma manera (conexión misma, piso resuelto, tarea, puntual, geometrías, póliza
de #sello y *`replace_model_labels`),  ** lo** une; pedido cualquiera otra manera  está rechazado
*`PRE_LABEL_RUN_CONFLICT` (409) nombrando qué difiere, y nada está escrito. La negativa viene
antes de cualquier fila de un seguidor-fuera, así que un conflicto encima un trabajo rechaza la lancha entera. El alcance es uno
*workspace encima una máquina; nada aquí alega más.

Uniendo difiere por visita:

- **El resto** contesta la fila viva, *`joined: true` en el elemento, todavía *`202`, y el navegador lo encuesta.
- **#Cli y *MCP** (*inline) espera para la fila viva para resolver, honrando su propio interrumpir sin
  anular la carrera de la otra visita, e informar el trabajo *`joined`. Una fila viva todavía *`queued` está
  alegado y corrido por el *inline visita, los cuales pueden tener ningún expedidor para esperar para.

```mermaid
flowchart TD
    Ask["a pre-label launch: REST, CLI or MCP"] --> Pre["shared preflight over the whole selection<br/>connection, offers, batches, jobs, pinned schemas,<br/>live runs asked differently"]
    Pre -->|"any refusal"| Refused["nothing written, no provider built"]
    Pre --> Per["per job: insert under uq_job_live_pre_label"]
    Per -->|"inserted"| Mine["a new row"]
    Per -->|"index refused it"| Live["read the live run"]
    Live -->|"asked the same way"| Join["join it"]
    Live -->|"asked differently"| Conflict["PRE_LABEL_RUN_CONFLICT 409"]
    Mine --> Who{"caller?"}
    Join --> Who
    Who -->|"REST"| Queue["202 + the row; the dispatcher runs it"]
    Who -->|"CLI, MCP"| Inline["run inline as worker inline:host:pid:ticks,<br/>or wait for the live row to settle"]
```

La descarga de peso, el control de integridad y el *thumbnail *backfill (uno pase vivo por proyecto)
también **unir un corrido en vez de empezar un segundo un**, pero por la ruta  propio leído del *queue
más que por un índice: nada #grupo el leídos y el *enqueue, así que estos *coalesce la
repetición normal más que garantizar unicidad. Cada otro lanzador por encima de *queues un
trabajo fresco cada vez  está pedido. *`docs/content/inference.md` Y *`docs/content/batches.md` decir
lo que aquel compra y qué intencionadamente no rechaza.

Verificación de emisión, publicación, y ascenso de lote completa dentro de la petición.

## Las decisiones, y por qué

***`spawn`, clavó.** *`fork` Está descalificado más que desanimado: el *metadata
la tienda mantiene un vivo *pooled *SQLite conexión, y un niño bifurcado que hereda un
mango abierto puede corromper la lima. Clavando el contexto también hace Linux *behave
como *macOS y Ventanas - y gustar Pitón 3.14, donde *`spawn` acaece el *default
 - tan #CI ejercicios lo que unas carreras de portátil.

**Un trabajador por *default.** *SQLite Tiene un escritor solo y una carrera escribe progreso
como  va. *`VISIONSET_JOB_WORKERS` Toma un número más grande y la contienda
degrada a *`WorkspaceBusy`, el cual es un 503  con *`Retry-After` y comportamiento
definido - pero el embarcado *default es uno, y aquello es una hacienda  de la tienda
más que una suposición conservadora.

**Base de datos misma.** El *queue es una mesa en *`visionset.db`. Una segunda lima significaría
 una segunda familia de *WAL sidecares para enumerar, una segunda cosa para copiar cuándo
alguien recula un *workspace arriba, y un segundo sitio para *`format_version` para ser
incorrecto. Qué  compraría es alivio de contienda entre la urna del expedidor
y la obra - y la urna es un *leído*, el cual *WAL ya hace libre del
escritor.

**La reclamación es una  *guarded *`UPDATE`.** *`UPDATE job SET state='running' ... WHERE
id = ? AND state='queued'`, y *`rowcount` es la respuesta. La misma forma
*`UnitOfWork.set_asset_progress` usos, para la misma razón: un leer seguido por un
escribir tiene una ventana unas segundas #acceso de expedidor a, y el síntoma es un trabajo  corrido
dos veces con uno rema para  informarlo.  Hay ninguna columna de versión, porque el
contendido *datum *es* el estado.

**Ningún arrendamiento, ningún *heartbeat.** Un *`running` la fila observada en *startup - antes de que este
proceso ha empezado cualquier cosa - pertenece a un proceso que está ido, tan
*`sweep_orphans()` es exacto más que heurístico. Aquello está autorizado enteramente por
cómo *VisionSet está desplegado: un proceso de servidor posee cada trabajador. Un *queue compartido
por varios servidores necesita ambos, y les necesita en *su* adaptador. Nada aplica
el despliegue: un segundo servidor empezado en el mismo *workspace porras el primer un
vivo *`running` filas como falló. Ve
[*workspaces.*md](workspaces.md#one-server-per-workspace) Para qué para hacer.

**Un *retry es una fila nueva.** *`BACKGROUND_JOB_TRANSITIONS` Tiene no *`failed → queued`
borde, el cual es el  diferencia deliberada de *`INGEST_TRANSITIONS`. Un *ingest
trabajo *resumes en su fila propia porque una carrera es la misma unidad  de obra continuar;
aquí *`attempt` encima uno rema tendría que significar dos cosas diferentes, y una lista de
trabajos escondería una historia detrás de una línea sola. Así que la porra huérfana *re-*enqueues
un trabajo idempotente como fresco un, y una lista asoma el accidente *y* la recuperación.

***`ingest.resume` No es idempotente, y no es *re-*queued.** Una carrera dejó en *`running` no
es *resumable (*`running → running` es ausente de *`INGEST_TRANSITIONS`, así que la evidencia
de accidente nunca es *overwritten), y un *re-*queued el trabajo sólo fallaría en aquella negativa. Después de un
accidente allí es uno falló *`job` la fila que lleva la razón de la porra y el *ingest carrera todavía en
*`running`; el remedio es a *ingest la fuente otra vez.

**El *`job` la mesa tiene no *`project_id`, y no tono extranjero en absoluto.** Resuelto, no
excepcional -  es la cosa  sobre este *schema más probablemente para leer como un
descuido, así que: no añade uno.

Un trabajo es **workspace-*scoped la ejecución que aploma*. Qué un trabajo es **sobre** vidas en
su *`payload`, *keyed por *id, y los tipos diferentes son sobre cosas diferentes: una
exportación es sobre una emisión, un *ingest sobre un *ingest trabajo, el próximo uno aproximadamente
algo más otra vez. Un *`project_id` sería *null para algunos tipos e incorrectos para
otros, y una columna que es a veces sin sentido es uno cada lector aprende a
recelo.

El *keyless la mitad es queaguantacarga. Debajo *`PRAGMA foreign_keys = ON` un tono significa un
*cascade, y un *cascade aquí eliminaría el récord de obrar que ya
*pasó*: "esta exportación corrió y aquí es donde  puso el archivo" se queda cierto
después de la emisión está ida, y una fila de trabajo *outliving su tema es el comportamiento
más que una filtración. También deja esto el somete una migración más tardía puede ensanchar
libremente - una columna que lleva un tono extranjero no puede llegar por *`ALTER TABLE` en
*SQLite, así que una mesa sin los tonos nunca necesita el reconstruir que *`_tables.py`
documentos para todo más.

Qué  cuesta, declaró:  hay no *`GET /projects/{id}/background-jobs` y
 no puede haber uno sin leer *payloads. Nadie ha pedido. Si alguien , la
forma sincera es un *nullable, *unindexed, **ningún-clave** *`scope` la columna escrita por
quienquiera *enqueues - no un tono extranjero.

**La anulación es cooperativa.** Un *queued el trabajo está anulado francamente; un corriendo
un es sólo *dicho*, y su *handler decide donde parando es seguro. Nada es
asesinado *mid-declaración, porque un *handler hasta la mitad a través de escribir las filas dejarían
un *workspace ningún lector podría interpretar. Un *handler que nunca pide sencillamente no puede ser
anulado una vez  empieza, el cual es una cosa sincera  para trabajo a escaso para ser.

**Un *pre-parones de carrera de la #sello entre marcos.** *`annotation.pre_label` Controles para un anular antes de que
 empieza y antes de cada marco; un marco es una transacción , así que un anular (fila *`cancelled`) o un fallo
dentro de un pase de delantero (fila *`failed`, el error en la fila) deja marcos enteros sólo: los estancia
escrita ya *`pre_labeled` con sus #sello, y la estancia de resto *`unannotated` con ninguno. Un marco
nadie puede escribir más, porque una persona empezó obrar encima lo, es *skipped y contado, no fatal.

**Una carrera de seguir parones entre ocurrencias y escribe nada.** *`annotation.track_proposal`
Controles para un anular antes de que  empieza y antes de cada ocurrencia. Su salida única es la fila
resultado, el propuso pistas, así que un anulados, fallados o chocó corrido deja cada marco como  era, y
la porra huérfana lo puede correr otra vez. Sus pistas están almacenadas sólo cuándo una persona les acepta
([siguiendo a través de un *sequence](inference.md#tracking-through-a-sequence)).

**Retomando un *pre-etiquetar corrido es una fila nueva sobre los mismos marcos.** El *handler es idempotente, así que la
porra huérfana después de un accidente resuelve la fila muerta *`failed` y *queues un fresco un; lanzando otra vez
después de un anular o el fallo hace igual. La carrera nueva selecciona sólo enmarca aquello es todavía
*`unannotated` y llevar ninguna #sello, así que  acaba el lote sin duplicar o reemplazando lo que la
carrera más temprana escribió. Con *`replace_model_labels` lo también rehace *`pre_labeled` marcos, pero nunca uno una
persona confirmó, en este lote u otro (*`tests/jobs/test_prelabel_interruptions.py`). La carrera
está probada contra un grupo de proveedor de la falsificación; un proceso real asesinado está simulado por una fila alegada y un
bucle abandonado, no por matar un trabajador. Ver el
[*sequence](architecture/backend/jobs.md#pre-label-cancellation-and-restart).

**Dos atropella los mismos marcos etiquetan cada marco una vez.** Dos *carreras* vivas de un trabajo ya no puede
existir (ve encima), pero carreras de trabajos diferentes, o una carrera y un más tardío uno sobre marcos la primera izquierda,
todavía cumplir los mismos marcos. Cada marco está escrito por uno *guarded transacción, así que el primero lo
escribe y el segundo lo encuentra ya no *`unannotated`, lo cuenta *skipped, y movimientos encima: cada marco
acaba *`pre_labeled` con exactamente uno puesto de #sello. Un corrido aquello muere en un error de modelo, como
*`INFERENCE_OUT_OF_MEMORY`, deja los marcos antes de que lo escritos y el resto *untouched, y una carrera
más tardía les acaba (*`tests/inference/test_prelabel_resource_and_concurrency.py`). Probado con un proveedor
de falsificación; un fallo en medio de un marco  propio escribe no es ejercitado, porque la falsificación falla
antes de que lo.

**El progreso es *throttled.** Como máximo uno escribe por *`VISIONSET_JOB_PROGRESS_MIN_INTERVAL_S`
(medio un segundo por *default). *`IngestService._record_progress` Escribe después de cada
elemento y discute, correctamente para su caso propio, que ninguna cadencia trajes constantes tanto
cinco limas y cincuenta mil - pero que la riña aguantada mientras exactamente un hilo
nunca escribió. Los números finales nunca dependen en el *throttle:  salen el
resultado, precisamente porque el último elemento es escribe es el más probablemente para ser
tragado.

## Después de un accidente

Nada está reparado en sitio. Un trabajo que corría cuándo su proceso murió está resuelto *`failed`,
y la recuperación es un trabajo nuevo : *queued automáticamente para un idempotente *handler, lanzó otra vez por una
persona *otherwise.

```mermaid
flowchart TD
    Start["visionset server starts"] --> Open["WorkspaceService.open<br/>an older workspace is rehearsed, backed up, then migrated"]
    Open --> Temps["sweep stale temporaries<br/>blobs/.put-* and exports/*/.tmp-* untouched for 24 h<br/>a lone .tmp-*.old export directory is renamed back"]
    Temps --> Orphans["sweep_orphans, before the first claim<br/>one transaction over every row still running<br/>whose owner is provably gone, or that names none"]
    Orphans --> Failed["row settled failed<br/>the server stopped while this job was running"]
    Failed --> Idem{"idempotent?"}
    Idem -->|"export, weights, integrity,<br/>thumbnails, pre-label"| Requeue["a new queued row,<br/>same type and payload"]
    Idem -->|"ingest.resume"| Stuck["no new row; the ingest run stays running<br/>remedy: ingest the source again"]
    Requeue --> Claim["the dispatcher claims and runs it"]
    Claim --> Export["an export builds under .tmp-, swaps its directory in<br/>and renames the zip into place last"]

    Live["a worker dies while the server runs"] --> Broken["its job fails on its own row<br/>BackgroundJobFailed, no new row"]
    Broken --> Pool["the runner replaces the broken pool,<br/>so later claims run without a restart"]
```

- **Un *stale *pre-fila de #sello.** Un corrido asesinado *mid-el vuelo deja su fila *`running`, su *`worker`
  nombrando el proceso: *`inline:…` para un CLI o *MCP carrera, *`dispatcher:…` para la reclamación de un servidor, como
  *`<kind>:<host>:<pid>:<start>:<machine>`. Quienquiera lo cumple luego, un *inline lancha del mismo trabajo
  o el inicio de un servidor-arriba porra, lo resuelve *`failed` ("el proceso que corre este *pre-etiquetar correr acabado
  sin resolver él") cuándo aquel proceso es *provably ido. La porra también resuelve un
  *`dispatcher:…` fila cuyo dueño es *`unknown`: un servidor posee un *workspace  expedidor, así que una
  reclamación que nombra otra bota o el envase es que la encarnación anterior del servidor. Sólo una
  fila de expedidor cuyo dueño es *provably vivo aquí queda sólo, y un *inline la fila queda
  sólo a no ser que ido. Una fila sin etiqueta de dueño, complexiones tan más tempranas escribieron, es todavía barrió. *`pre_label_run.owner_liveness` Publica
  el veredicto. Una fila que lee *`unknown` (otro anfitrión o *pid *namespace, o una sonda la #programa
  rechazó, o una etiqueta grabada sin tiempo de inicio) en un *inline la carrera está resuelta sólo por un explícito
  abandona: *`visionset job abandon-pre-label` o
  *`POST /jobs/{job_id}/pre-label/abandon`, *scoped al corrido *id y dueño, confirmado por una persona,
  y rechazado mientras el dueño es *provably vivo aquí. Una fila abandonada lee *`failed` con
  *`PRE_LABEL_RUN_ABANDONED`, y el corrido lo pertenecido a, tener que todavía #estar yendo, escribe nada
  más: cada marco es escribe primero comprueba su fila es todavía *`running` debajo lo. Límites: uno
  *workspace encima una máquina, con el vallar el compartido *SQLite lima y ninguna garantía
  distribuida; un corrido de una complexión más vieja que la valla no es vallada; dónde la #programa da ningún
  tiempo de inicio (ningún *`/proc`, como en *macOS), un corriendo *pid lee *`unknown`, nunca vivo o ido, desde entonces
   puede haber sido *reused; un expedidor interior retomado un servidor vivo el proceso no barre
  las filas que el proceso alegado antes de que; y la sonda de Ventanas
  (*`OpenProcess`) está verificado sólo con *mocks, no en Ventanas reales.
- **Un *re-*queued *pre-fila de #sello *resumes, o está rechazado.** La sustitución idempotente recoge sólo
  los marcos todavía *untouched.  Está aguantado al *fingerprint la carrera muerta grabada en su fila
  antes de su primer pase de delantero (*schema versión, revisión de modelo, pisos, gama y el contenido
  de las ventajas en él): cambió las entradas fallan la fila nueva *`PRE_LABEL_INPUTS_STALE` antes de que  escribe
Cualquier cosa, y los marcos la carrera muerta estancia introducida como  son. Ve
  [lotes.*md](batches.md#pre-labeling).
- **Un servidor retoma** es la ruta superior. Los registros de porra huérfanos qué lo resueltos y publica no
  *`BackgroundJobFailed`; la fila fallada es el récord .
- **Un trabajador asesinado bajo un servidor vivo** falla su trabajo a través del error propio del grupo y
  lo anuncia, pero no es *re-*queued, incluso para un idempotente *handler: sólo el inicio-arriba barrer
  *re-*queues. Un *`ProcessPoolExecutor` no puede ser utilizado después de que uno de sus trabajadores murió, así que cualquiera otro
  trabajo que corre en  falla la misma manera, y el expedidor entonces reemplaza el grupo: trabajos todavía
  *queued o lanzó después corrido en el fresco uno sin un retomar. Un trabajo alegado mientras el
  grupo viejo bajaba coge uno entrega al grupo fresco antes de que  falla con "el grupo
  de trabajador no aceptaría el trabajo".
- **Una carrera de seguir** (con *`VISIONSET_MLFLOW_ENABLED=true`) puede leer *`RUNNING` en el servidor
  de seguir después de cualquier accidente, a no ser que un trabajador superviviente o la porra del servidor lo cierra.
  La fila de trabajo se queda autoritaria; [las carreras dejaron *open](tracking.md#runs-left-open) dice cuáles están
  cerrados de en otro lugar y cuáles no son.
- **Un *ingest dejado en *`running`** es el corrido nada *resumes - ver encima, y
  [*ingest.*md](ingest.md#what-a-run-that-fails-partway-leaves) Para qué cada hojas de interrupción.
  Un *ingest aquello *fallado* (su fila lee *`failed`, por ejemplo después de un disco lleno) es *resumable en
  su fila propia: *`POST /ingest-jobs/{id}/resume`, o ***Resume** en el navegador.

**Un fallo lleva un código cuándo el *kernel clasificado lo.** Un *handler  la excepción resuelve el trabajo
*`failed` con su mensaje, y *`error_code` es el código las superficies contestarían para aquella
excepción - *`WORKSPACE_DISK_FULL` cuándo el disco llenó, *`WORKSPACE_NOT_WRITABLE` cuándo un escribir estuvo
rechazado, y tan encima. Tampoco deja el *workspace averió: espacio libre o restaurar escribir acceso,
entonces lanzar el trabajo otra vez. Un accidente No tiene ningún código, porque ninguna excepción logró el expedidor.
[Recuperando un *workspace](recovery.md#interrupted-work) recoge los remedios por operación.

## *Handlers

```python
def run(
    workspace_root: Path, payload: dict[str, JsonValue], reporter: ProgressReporter
) -> dict[str, JsonValue]: ...
```

Tres riñas, y cada cual es qué   es debido a la frontera de proceso:

- **Una ruta, no un *`WorkspaceService`.** Medido contra un real *workspace, el
  servicio, la tienda, el *SQLAlchemy motor, el *auth proveedor y cada *kernel
  el servicio falla a pepinillo - cada cual *transitively controles un motor cuyo *`connect` es una
  clausura. *`visionset.jobs.context.workspace_for(root)` Es el tacha aquello gira
  la ruta atrás a un mango, y él *caches uno **por trabajador**, porque
  *`WorkspaceService.open` carreras el *pragmas, el control de migración *y* un lleno
  *schema reflejo.
- **Sencillo *JSON dato, no modelos de ámbito.** El *payload ha cruzado una columna
  de base de datos por el tiempo un *handler lo ve.
- **Un reportero, no un *queue.** Un *handler puede decir qué lejos  tiene y pedir
  si para parar, y no tiene que ser capaz de resolver él.

El valor de regreso es el trabajo   *`result`: pequeño, *JSON-*shaped, y leído por quienquiera
encuesta. Cualquier cosa grande pertenece en el *blob tienda con su *hash en allí.

*Handlers Está registrado por **serie de importación**, nunca por objeto de función, y
resuelto en el trabajador. Un objeto de función tendría que pepinillo por remisión a
un intérprete que importó nada, y el modo de fallo es un *`AttributeError`
dentro de un grupo sin trabajo *id en el *traceback.

### Añadiendo un

1. Escribe *`run` en un módulo nuevo bajo *`visionset/jobs/`.
2. *`register(HandlerRef(type=…, func=f"{__name__}:run", idempotent=…))` En alcance
   de módulo, y un *`payload_for(...)` junto a él tan uno coloca nombra el *payload  los tonos
   y el mismo sitio les lee.
3. Importación el módulo de *`visionset/jobs/__init__.py` - **el registro está
   poblado por importación**, así que un tipo está sabido porque algo lo nombró.
4. Lanzador él de la ruta que posee el recurso.  hay no ruta lanzadora
   genérica, intencionadamente.

*`idempotent` Es el entero *retry póliza, y  es uno  booleano porque la decisión
única es si la porra huérfana puede correr la obra otra vez. Cada *handler pero
*`ingest.resume` es, y cada cual tuvo que discutir él en su módulo propio. La exportación *handler  restos
de reclamación en publicación atómica:  construye a un *`.tmp-` *sibling, intercambios el directorio en y
rebautiza la cremallera a colocar último, así que un *re-corrido después de un accidente reemplaza una cremallera completa con una cremallera completa.

## Por qué *`visionset.jobs` no es en el *kernel

La exportación *handler resuelve un *`Exporter` a través de *`visionset.formats.registry` (y
el *pre-procesando #motor unas necesidades de receta a través de *`visionset.preprocessing.registry`),
e importación-*linter prohíbe *`visionset.kernel` de importador él - la misma #muro
que marcas *`ReleaseService.export` tomar un caso más que un nombre de formato. Tan
*handlers sienta un envase fuera, junto a *`visionset.formats` y *`visionset.wire`.

Un segundo contrato les mantiene fuera de los envases de entrega, y que uno es
queaguantacarga bajo *`spawn`: un trabajador que importa *`visionset.server`
*re-ejecutar su módulo-nivelar *`app = create_app()` y construir una segunda aplicación
dentro de un trabajador.

El *kernel todavía posee el vocabulario - *`JobQueue` y *`ProgressReporter` es
puertos, *`BackgroundJob` es un modelo de ámbito, *`SqliteJobQueue` es un *kernel adaptador.
Qué vidas en *`visionset.jobs` es *lo que la obra es* y *donde  corre*.

## Encuadres

El repositorio  primer *`pydantic-settings` objeto, *`jobs/settings.py`. El
ejecutor toma estos como riñas de constructor sencillo, así que nada en el *kernel
lee una variable de entorno.  Viven bajo las superficies más que en el
servidor tan *`GET /settings`, *`visionset settings` y el *`get_workspace_settings`
*MCP la herramienta puede informar cada valor junto a su *default.

| Variable | *Default | Qué  es |
| --- | --- | --- |
| *`VISIONSET_JOB_WORKERS` | *`1` | procesos de Trabajador. Ve "un trabajador por *default". |
| *`VISIONSET_JOB_POLL_INTERVAL_S` | *`0.5` | Cuánto tiempo los sueños de expedidor con nada para alegar. Un *enqueue lo despierta inmediatamente, así que esto sólo rige el caso nadie está mirando. |
| *`VISIONSET_JOB_PROGRESS_MIN_INTERVAL_S` | *`0.5` | Qué a menudo un trabajo de correr puede tocar su fila. |

Dos más las variables ataron una exportación de receta: *`VISIONSET_EXPORT_MAX_FILES` (*default 100,000) y
*`VISIONSET_EXPORT_MAX_BYTES` (*default 64 *GiB), descrito en
[la exportación *budget](preprocessing.md#the-export-budget).  Están leídos por la ruta  *pre-vuelo y por
el trabajador que carreras *`export.release`, así que una exportación sobre el presupuesto está rechazada con un 409 antes de un trabajo
es *queued, y un trabajo que lo cumple en todo caso falla con *`EXPORT_BUDGET_EXCEEDED` teniendo escrito nada.
No son separar de *`GET /settings`.

Unos controles de trabajo de la exportación para anulación antes de que  empieza y otra vez antes de cada imagen su formato
lee, e informa cuántos  ha leído de cuánto el formato estuvo entregado. El *`Exporter` el puerto tiene
ningún canal de progreso; el *kernel  lector de contenido, el cual cada formato lee imágenes a través de, es el
punto de asistencia, así que un *plugin cambia nada. La cuenta es de imágenes distintas, y el totales un superiores atados porque un formato puede dejar uno
fuera; el informe de encierro cuenta cada lima escrita. Un anular es también honrado después de la última imagen
y después de que *zipping, antes de que cualquier cosa es *swapped en. Unos regresos de exportación anulados sin un resultado y
deja ningún directorio o archivo:  era sólo nunca escribiendo bajo *`.tmp-`. El progreso escribe es *throttled
como cualquier trabajo es, y la anulación está notada en la imagen próxima, así que una imagen muy grande sola
llegadas primero.

Con *`VISIONSET_MLFLOW_ENABLED=true`, cada intento de ejecución también abre un corrido en un
*MLflow siguiendo servidor. El expedidor entrega un trabajador los encuadres de seguir y un
intento *id, nunca un cliente, y la carrera está entregada de un hilo junto al trabajo
así que no puede retrasar o fallarlo. Qué una carrera lleva, y cómo una carrera dejó abierta por un
trabajador muerto está cerrado, es en [experimento *tracking](tracking.md#background-jobs).

## Casos

*`BackgroundJobSucceeded` Y *`BackgroundJobFailed` está publicado por el
**expedidor**, en el *API proceso, cuándo un futuro resuelve. Aquel *placement es el
punto: un *handler carreras en otro proceso donde el autobús es un objeto diferente  sin
 suscriptores, así que un caso  publicó lograría nadie. Una anulación
anuncia nada -  es algo  una persona sólo hizo a través de un *API que ya
les contestó.

## Límites, declaró

- **Medido, no *budgeted.** Nada *bounds el tiempo de un trabajo, memoria o disco. Qué *ingest, exportación y
  recuperación después de un trabajador asesinado de hecho costado en 5,000 imágenes es en
  [actuación.*md](performance.md#crash-recovery), con cómo anulación y progresar *behave
  por operación.
- **Ninguna prioridad.** El *queue es más viejo-primer. Nadie ha pedido, y añadiendo una
  columna ahora significaría cada visita futura que escoge un número para ninguna razón.
- **No planificado o *recurring trabajos.** Un trabajo existe porque una petición hizo uno.
- **No anulación dura.** Ve encima.
- **Un servidor por *workspace, documentado y no aplicado.** Ningún arrendamiento o la cerradura para un segundo
  servidor, cuyo inicio-arriba la porra falla el primero uno está corriendo trabajos. Ve
  [*workspaces.*md](workspaces.md#one-server-per-workspace).
- **Un trabajador asesinado falla cada trabajo en su grupo.** El corredor reemplaza el grupo, trabajos tan más tardíos corridos. Ve [Después de un *crash](#after-a-crash).
- **Los casos son proceso -locales.** El *API el expedidor publica su éxito propio y casos de fallo.
- **Ninguna póliza de retención del artefacto.** Qué unas hojas de trabajo en *`<workspace>/exports/`
  estancias allí hasta que alguien elimina él - no *TTL, ningún tapón de medida, ningún *sweeper de publicó
  exportaciones (el inicio-arriba la porra saca sólo una carrera asesinada  *`.tmp-` entradas), y no
  *`DELETE` ruta. Deliberado: el disco es el usuario  es, y  es la postura  *blobs
  y escenificado carga ya tener. *`docs/content/releases.md` Y *`docs/content/workspaces.md`
  discutirlo; un despliegue que quiere una póliza posee uno, sobre limas sencillas.
- **No *`project_id` en el *`job` mesa**, y no tono extranjero en absoluto. Ver "Las
  decisiones, y por qué" encima - *scoping vidas en el *payload, y un tono
  *cascade fuera el récord de obrar que ya pasó.
- ***`ingest_job` Y *`job` convive.** Un *ingest tiene dos filas para uno corrido: el
  *`ingest_job` es el récord de ámbito y el contrato de cable, el *`job` es ejecución
  aplomando. Colapsándoles es una migración con su cable propio-discusión de contrato.
  El progreso para cada tipo de trabajo presentó de ahí encima se mantiene a base de el *`job` fila.
