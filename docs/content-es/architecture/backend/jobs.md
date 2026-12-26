# Trabajos

[*`src/visionset/jobs/`](../../../../src/visionset/jobs/) Controles el *handlers para obra
como *ingest, exportación, descarga de peso, controles de integridad, *pre-marcaje, y
*thumbnail *backfill. El RESTO *API *queues que obra para un trabajador. Algunos #CLI órdenes
y *MCP las herramientas corren la misma obra *inline.

## Lanzador y urna

```mermaid
sequenceDiagram
    participant C as Client
    participant R as REST API
    participant Q as JobQueue (SQLite)
    participant W as worker process
    participant H as handler

    C->>R: POST …/export
    R->>R: refuse what a request can refuse
    R->>Q: enqueue
    R-->>C: 202 + Location
    Q->>W: spawn
    W->>H: run
    H->>Q: progress, then a result
    loop until settled
        C->>R: GET /background-jobs/{id}
        R->>Q: read job
        Q-->>R: state and progress
        R-->>C: state, processed / total
    end
```

El consentimiento de controles de ruta de exportación antes de *enqueueing, así que la visita recibe un
409 de la petición lanzadora. Los controles de trabajador consienten otra vez cuándo  corre la
exportación.

** hay no ruta lanzadora genérica.** Nada crea un trabajo por nombrar un tipo y un
*payload: una exportación está lanzada de *`POST /releases/{id}/export`, un *ingest de
*`POST /sources/{id}/ingest-jobs`. Un genérico *endpoint sería una superficiedecódigo
remoto con un *token delante de él, y el *payloads es contratos internos que
acaecería público el día uno embarcó.

## Uno vivo *pre-etiquetar corrido por trabajo

```mermaid
sequenceDiagram
    participant S as a surface (REST, CLI, MCP)
    participant R as prelabel_run
    participant Q as JobQueue (SQLite)
    participant X as uq_job_live_pre_label

    S->>R: prepare_*_launch: preflight the whole selection
    R-->>S: any refusal, before a provider or a row
    S->>R: enqueue_or_join (REST) or run_launch (inline)
    R->>Q: add_live(row for job J)
    Q->>X: insert
    alt J has no live run
        X-->>Q: accepted
        Q-->>R: the new row
    else J already has a live run
        X-->>Q: refused
        Q-->>R: None
        R->>Q: read the live row
        alt asked the same way
            R-->>S: joined: the live row (REST), or wait then report joined (inline)
        else asked differently
            R-->>S: PRE_LABEL_RUN_CONFLICT
        end
    end
```

El índice es el *arbiter, no un leer seguido por un insertar, así que  aguanta a través del servidor, el
CLI y *MCP encima uno *workspace lima. Quién aguanta una fila viva, y cómo un *stale uno está recuperado, es la
sección próxima.

## Propiedad corrida, recuperación y la valla

Un *`running` *pre-fila de #sello nombra su dueño en *`worker` como
*`<kind>:<host>:<pid>:<start>:<machine>`: *`inline` para un CLI o *MCP carrera, escrito *`running` del
 inicio, y *`dispatcher` para la reclamación de un servidor. *`start` Es el tiempo de inicio del proceso (reloj
*ticks de *`/proc` encima Linux, el tiempo de creación en Ventanas), así que un *reused *pid no es equivocado para
el dueño. *`machine` Es un *pid espacio, no un *hostname: encima Linux la bota *id con el *pid
*namespace. La fila *id es la identidad de la carrera. Una carrera de sustitución es siempre una fila nueva, y la
máquina estatal nunca mueve una fila resuelta atrás a *`running`.

Qué puede ser probado sobre el dueño tiene tres respuestas, leídos por
[*`process_owner.liveness`](../../../../src/visionset/kernel/adapters/process_owner.py) y
publicados como *`pre_label_run.owner_liveness` mientras las carreras de fila:

| *Liveness | Cuándo | Qué resuelve la fila |
| --- | --- | --- |
| *`alive` | el *pid carreras en esta máquina y su tiempo de inicio grabado empareja | nada; *`cancel_pre_label` parones él en su marco próximo |
| *`gone` | el *pid no está corriendo en esta máquina, o un proceso diferente lo aguanta ahora | la lancha próxima sobre el trabajo, o el inicio de un servidor-arriba porra, resuelve él *`failed` |
| *`unknown` | otra máquina, un trabajador deletreó otra manera, una sonda la #programa rechazó, o una etiqueta sin tiempo de inicio (ningún *`/proc`, como en *macOS), de quién corriendo *pid puede haber sido *reused | un explícito abandonar una persona pide; un *`dispatcher` fila, también el inicio de un servidor-arriba porra |

*`unknown` Nunca es leído como muerto por una lancha, y un *inline lectura de fila nunca es barrió. Un
*`dispatcher` la fila está barrida a no ser que su dueño es *provably *`alive`: un servidor posee un *workspace
expedidor, así que una reclamación que nombra otra bota o el envase es que la encarnación anterior del servidor.
El *bare *`dispatcher` y *`NULL` trabajadores las complexiones más viejas escribieron es todavía resuelto por el inicio-arriba
porra, como siempre eran. La porra resuelve cada huérfano con el mismo *guarded escribe, así que una fila
alguien abandonado entretanto mantiene qué  escribieron, y una sustitución el vivo-residuos de índice corrido
está caído más que rodar la porra atrás.

```mermaid
stateDiagram-v2
    direction LR
    [*] --> queued: enqueue (REST)
    [*] --> running: add_live (inline)
    queued --> running: claim, worker = dispatcher:host:pid:start:machine
    queued --> cancelled: cancel
    running --> succeeded: finish, guarded on worker
    running --> cancelled: finish after a cancel, guarded on worker
    running --> failed: owner gone, settled by the next launch or start-up sweep
    running --> failed: abandon (run id, owner, confirm), owner not provably alive
    failed --> [*]
    succeeded --> [*]
    cancelled --> [*]
```

**Recuperación explícita.** *`JobService.abandon_pre_label_run(job_id, run_id=, owner=, confirm=)`
Es el implementación. El resto lo expone tan *`POST /jobs/{job_id}/pre-label/abandon`; el CLI
como *`visionset job abandon-pre-label`.  Es *scoped a lo que la visita leyó: el corrido *id y la
serie de dueño.  Rechaza *`PRE_LABEL_RUN_STALE` cuándo cualquier ya no empareja el trabajo está corriendo
carrera, incluyendo un *queued carrera (anula resuelve aquello) y un resuelto uno.  Rechaza
*`PRE_LABEL_RUN_OWNER_ALIVE` cuándo el dueño es *provably corriendo aquí, y *`CONFIRMATION_REQUIRED`
sin *`confirm`. *Otherwise Uno *guarded *`UPDATE … WHERE id AND state = 'running' AND worker =
:owner` resuelve la fila *`failed` con *`error_code` *`PRE_LABEL_RUN_ABANDONED`. De dos concurrente
abandona exactamente una tierras, y el otro está rechazado *stale. Nada es asesinado o *re-*queued, y
cada marco la carrera introdujo estancias *`pre_labeled`. La lancha próxima es una fila nueva  sobre qué es todavía
*unlabeled. *MCP No Lo ofrece: un agente-la bandera suministrada no es el consentimiento de una persona, así que los tres
códigos' *MCP las pistas dicen el agente para pedir el operador.

```mermaid
sequenceDiagram
    participant O as operator
    participant S as JobService
    participant Q as job row (SQLite)
    participant P as run (still alive elsewhere)
    participant A as annotations

    O->>S: abandon(run id, owner, confirm)
    S->>Q: UPDATE … WHERE state = running AND worker = owner
    Q-->>S: 1 row: failed, PRE_LABEL_RUN_ABANDONED
    P->>A: enter_unreviewed(fence = row id + worker)
    A->>Q: first statement: UPDATE … WHERE state = running AND worker = worker
    Q-->>A: 0 rows
    A-->>P: PRE_LABEL_RUN_SUPERSEDED, nothing written
    P->>Q: finish(guarded on worker): refused, the failed row stands
    Note over P: its report says failed, never completed,<br/>and a handed-back row is never re-queued
```

**La valla.** Cada marco es escribe abre su transacción con aquel *guarded no-*op *`UPDATE` en la fila propia de la
carrera, antes de cualquier leído, así que  toma *SQLite es escribe cerradura en un fresco *snapshot. Una fila
resuelta bajo su corrido por tanto rechaza el marco próximo de la carrera con *`PRE_LABEL_RUN_SUPERSEDED`, y
las parones de carrera allí. Un *skipped marco (*`ASSET_NOT_WRITABLE`) nunca lo traga. Una fila resuelta
también rechaza el recibo de la carrera (*`finish` es *guarded en el trabajador) y su progreso escribe, así que un
*superseded carrera nunca *overwrites la fila terminal o *re-*queues él.

**La frontera soportada.** Uno *workspace encima una máquina y uno *pid espacio. La valla está
aplicada por el compartido *SQLite lima, así que  aguanta para cada proceso que escribe que lima, pero nada
aquí es una cerradura distribuida: ninguna garantía está hecha para un *workspace compartido a través de máquinas, y un
trabajador que corre una complexión más vieja que la valla escribe sin él. Un expedidor parado y empezó
otra vez interior un servidor vivo el proceso no barre las filas que el proceso alegó antes, desde entonces
todavía leen *`alive`; sólo un servidor nuevo procesa hace. Windows *liveness pasa por
*`OpenProcess` y *`GetProcessTimes`. Único *mocked las sondas loverifican; no ha corrido en Ventanas
reales.

## *Pre-Anulación de #sello y retomar

```mermaid
sequenceDiagram
    participant C as Client
    participant Q as JobQueue (SQLite)
    participant W as worker process
    participant P as pre_label loop
    participant A as annotations (one frame per transaction)

    W->>P: run row 1
    loop each unannotated frame
        P->>P: should_stop?
        P->>A: enter_unreviewed (frame becomes pre_labeled)
    end
    C->>Q: request_cancel(row 1)
    P->>Q: should_stop reads cancel
    P-->>W: stopped between frames
    W->>Q: row 1 cancelled
    Note over A: frames written so far stay,<br/>the rest are untouched
    Note over W,Q: or the process dies: row 1 stays running
    Q->>Q: sweep_orphans at next start: row 1's owner gone, so failed,<br/>idempotent so row 2 queued
    W->>P: run row 2
    P->>A: only frames still unannotated with no labels
    P-->>W: succeeded; reviewed frames never touched
```

Anula está leído entre marcos, nunca dentro de un pase de delantero, así que un marco es tampoco escrito entero
o en absoluto. Un retomar es una fila nueva, no el viejo uno *resumed.

## Dónde  sienta

*`visionset.jobs` No puede importar *`visionset.server`, *`visionset.cli`,
*`visionset.mcp`, *`fastapi`, *`typer` o *`uvicorn` - el *`Job handlers are below the
surfaces` contrato.

La razón es más aguda que *layering. Un *handler carreras en un trabajador el expedidor
empezado con *`spawn`, así que el niño importa cualquier cosa el *handler nombres. Si  nombró
*`visionset.server`, el niño  *re-ejecutar aquel módulo  *`app = create_app()`
y construir una **segunda aplicación** - con su propio *workspace mango y su expedidor
propio - dentro de un trabajador.

El *kernel, en turno, no puede importar *`visionset.jobs`: un *handler resuelve un formato
*plugin, tan *`jobs` importaciones *`formats`, y un *kernel que podría lograr un *handler podría
lograr un *plugin a través de él. Es también qué mantiene *`SqliteJobQueue` incapaz de resolver
un tipo de trabajo, el cual es por qué *`UnknownJobType` está criado fuera del *kernel.

*`visionset.jobs` Importaciones *`visionset.tracking` para grabar cada intento de ejecución como
corrido, y nunca el revés: siguiendo sabe nada sobre trabajos, y lo que las cruces a
una trabajadora es los encuadres de seguir, no un cliente. Ve
[experimento *tracking](../../tracking.md#background-jobs).

## Narrado

[*`docs/content/background-jobs.md`](../../background-jobs.md) Es el ejecutor él: el
*`JobQueue` puerto, el *SQLite *queue, el expedidor, y el *handler contrato.  Es
una cosa diferente  de [*`docs/content/jobs.md`](../../jobs.md), el cual es *obra* de
anotación humana . [*`docs/content/performance.md`](../../performance.md) Medidas lo que el *ingest y exportar
*handlers coste, y qué recuperando de unos costes de trabajador asesinados.
