# Cross-tajante

Estas reglas aplican a través de *VisionSet  Pitón *SDK y sus clientes.

## La dos máquina-aplicó fronteras

Los controles abajo aplican el *kernel y *annotator fronteras. Mantener ambas
fronteras intactas cuándo cambiando el código.

### *Kernel Pureza

*`visionset.kernel` Nunca importa *`visionset.server`, *`visionset.cli`,
*`visionset.mcp`, *`visionset.formats`, *`visionset.wire`, *`visionset.jobs`,
*`visionset.inference`, *`visionset.preprocessing`, o *`visionset.tracking`.
El mismo contrato de importación prohíbe *`fastapi`, *`typer`, *`mcp`, *`uvicorn`, y *`mlflow`.

- **Contrato** - *`[[tool.importlinter.contracts]]` en
  [*`pyproject.toml`](../../../pyproject.toml), corrido por *`uv run lint-imports`.
- **Segundo control** -
  [*`tests/architecture/test_kernel_purity.py`](../../../tests/architecture/test_kernel_purity.py)
  importaciones el *kernel en un intérprete fresco e inspecciona *`sys.modules` para
  los módulos cargados durante inicialización.
- **Por qué  está dibujado allí** - [*backend/*kernel.*md](backend/kernel.md).

### El *headless *annotator

*`frontend/annotator/src/core/` Nunca las importaciones Reaccionan y nunca logra el *DOM.

- **Tres puertas**, todo corrido por *`pnpm --filter @visionset/annotator lint`: *ESLint
  *`no-restricted-imports` y *`no-restricted-globals` *scoped a *`src/core/`, más
  *`tsconfig.core.json` - un *`noEmit` el pase que compila el motor embarcado sin *DOM
  *`lib` y no ambiental *`@types`, y el único uno del tres aquello puede ver un *DOM
  tipo en una *firma*.
- **Segundo control** -
  [*`tests/scripts/annotator_boundary.test.mjs`](../../../tests/scripts/annotator_boundary.test.mjs)
  prueba cada fuegos de puerta por romperlo.
- **Por qué  está dibujado allí** - [*frontend/*annotator.*md](frontend/annotator.md).

## La frontera anfitriona

Dos reglas corridas a través de cada sitio un envase reutilizable cumple cualquier cosa *embeds él - el
*standalone aplicación, u otro anfitrión enteramente.

> *VisionSet *OSS Tiene que proporcionar un adaptador local completo para cada núcleo *VisionSet
> capacidad y no tiene que requerir un *Robomous servicio, cuenta de nube, *hosted proveedor
> de identidad, o servicio de almacenamiento dirigido.

Importación de vídeo es el caso más claro  de él. La descodificación pasa en el navegador
([*`frontend/media`](frontend/media.md)), el cual necesita nada corriendo *anywhere: ningún externo
*transcoding servicio, ninguna cuenta para aguantar. Un servidor-lado *ingest es un segundo, puerta opcional: el
sistema  propio *FFmpeg, corrido como *subprocess por un adaptador detrás del *`VideoDecoder` puerto, nunca
*bundled y nunca instalado por *VisionSet ([el
*decision](decisions/a-server-decoder-is-an-optional-system-program.md)). Sin él la importación
de navegador es todavía completa. *`tests/scripts/no_server_video_decode.test.mjs` Controles el lado negativo
de este - ningún código, imagen, *workflow o la dependencia puede nombrar un descodificador fuera de aquel un módulo
de adaptador, o un servidor-biblioteca de descodificación del lado - porque un descodificador *reintroduced "sólo para un caso" es un
descodificador el *OSS la distribución ahora depende encima. Su *runtime *counterpart,
*`tests/architecture/test_no_server_video_decoder.py`, cubre lo que un nombre puede no: en un intérprete
fresco  importa la distribución entera y afirma no el módulo descodificador es programa cargado y
no descodificador  está empezado, aun así el nombre estuvo reunido.

El modelo local *runtime es el caso opuesto: un *default dependencia del distribución
*wherever un soportado *stack existe, nunca un extra.  Está mantenido sincero por una decisión de compatibilidad
hizo una vez en *`visionset.inference`, no en el *kernel y no por superficie: una petición está evaluada
y rechazado con un error escrito antes de cualquier descarga, carga o *enqueue
([el *decision](decisions/local-inference-ships-by-default-and-is-assessed-before-it-runs.md),
[el *flow](backend/inference.md#the-runtime-compatibility-gate)).

> Reutilizable *VisionSet los envases declaran puertos; el *standalone aplicación y otros
> adaptadores de suministro de los anfitriones.

*`@visionset/ui-core` Declara un requerido *`VisionSetDataClient` y opcional
*runtimes para importación de vídeo e inferencia de navegador. El *standalone la aplicación suministra
el cliente de dato del HTTP, conecta el vídeo *materializer a un fregadero de marco, y
adapta el motor de inferencia del navegador a sugerencias interactivas. Ve
[*UI *core](frontend/ui-core.md) para los tres puertos y
[*Media](frontend/media.md) para el separados descodificadores *entrypoint.

## La validación tiene un dueño

Un control que decide si un *dataset puede ser publicado o exportado está escrito una vez, donde la
acción está aplicada. El [calidad *report](../quality.md) lee aquellos veredictos y añade ninguna regla de
su propio:  llama la función publica usos para *unreviewed obra y para *schema vulneraciones, *`verify`
para medios de comunicación, *`check_export` para pérdida de exportación y *`split_report` para el corte. Qué sólo los controles
de informe es *labeled informe-único, así que un lector puede decir una negativa de consejo.

```mermaid
flowchart LR
    Publish["ReleaseService.publish"]
    Verify["verify"]
    Check["check_export"]
    Split["split_report"]
    Quality["QualityService"]
    Surfaces["REST, CLI, MCP"]

    Publish -->|guards| Quality
    Verify --> Quality
    Check --> Quality
    Split --> Quality
    Quality --> Surfaces
```

El informe está leído-único y nunca residuos; una superficie sólo lo presenta.

## El contrato de capacidades

El *kernel contesta *qué puede ser pedido de este recurso, ahora mismo*, y cada
superficie publica que respuesta como *`allowed_actions`. Un cliente *renders lo que el cable
declara y computa nada.

```mermaid
flowchart LR
    Tables["domain tables\nBATCH_TRANSITIONS · BATCH_GATES\nASSET_PROGRESS_TRANSITIONS"]
    Cap["kernel/domain/capabilities.py\nbatch_actions · job_actions · asset_actions"]
    Wire["allowed_actions on the wire"]
    Client["a control, or none"]
    Service["the service gate"]

    Tables --> Cap
    Tables --> Service
    Cap --> Wire
    Wire --> Client
    Client -->|the call| Service
```

Ambas flechas a *`Service` leídos las *mesas* mismas, el cual es el punto entero : un
*declaration y una negativa no puede discrepar, porque tampoco es un segundo codificando de
la regla.

Dos consecuencias siguen, y ambos son queaguantancarga:

- **Un cliente puede no espejo una mesa estatal.** Una mano-escrito *`canSkip` reproduce
  una dimensión y cae otro, y la dimensión caída es invisible hasta un
  usuario lo cumple.
- **Una acción declarada obliga cada cliente para ofrecerlo.** Así que unas tierras de nombre en el
  cable sólo en el mismo cambio como la ruta, la herramienta y el control que lo
  honra. [*`tests/architecture/test_capability_reachability.py`](../../../tests/architecture/test_capability_reachability.py)
  Resuelve cada lote declarado, trabajo y acción de ventaja contra el publicados *OpenAPI
  documento, y contra las #CLI órdenes y *MCP herramientas las ofertas de mesa de cobertura de superficie.

La potestad es
[*`kernel/domain/capabilities.py`](../../../src/visionset/kernel/domain/capabilities.py).
El *`ui-capabilities` la destreza declara lo que un cliente tiene que hacer con él — el *antipatterns este
contrato existe para sacar, y cómo una negativa tiene que superficie.

## El lote *lifecycle, en una mirada

Tres máquinas estatales, y ellos  no *cascade - cada cual está derivado por separado.

```mermaid
stateDiagram-v2
    direction LR
    [*] --> draft
    draft --> approved: approve — freezes membership, pins the schema, creates jobs
    approved --> in_annotation: start
    in_annotation --> completed: complete — derived, once every job is settled
    completed --> [*]
```

Un interior de ventaja uno tiene su propio seis estados:

```mermaid
stateDiagram-v2
    direction LR
    unannotated --> pre_labeled: a model wrote, nobody judged
    unannotated --> annotated
    unannotated --> skipped
    pre_labeled --> annotated
    pre_labeled --> unannotated
    pre_labeled --> skipped
    annotated --> review_pending: submit_for_review
    annotated --> skipped
    annotated --> unannotated
    annotated --> pre_labeled: an acceptance undone
    skipped --> unannotated
    review_pending --> accepted: accept
    review_pending --> annotated: return_to_annotator
    accepted --> [*]
```

*`pre_labeled` Es donde un *unattended el modelo escribe tierras, y  es intencionadamente *writable pero
**no *promotable**: #sello ninguna persona ha juzgado no tiene que lograr el tronco cuándo el lote
completa. [*`annotations.md`](../annotations.md) Tiene la mesa de borde y qué puerta escribe cada cual.

Y un trabajo corre *`pending → in_progress → completed`.

El valor de trampa que sabe antes de tocar muy de él: **un trabajo que completa no completa
 su lote.** *`BatchService` Deriva que por separado, así que el estado
normal de un trabajo acabado es *dentro de un lote abierto* - cuál es por qué escribe es *gated
en el trabajo así como en el lote, y por qué *`asset_actions` lee todo tres
dimensiones.

no hay ninguna ruta atrás de *`completed`, en cualquier nivel. Corrigiendo la obra acabada es
un lote nuevo , no un reabierto uno.

Una corrección logra una emisión sólo a través del tronco, y una emisión más vieja nunca movimientos:

```mermaid
sequenceDiagram
    participant P as Person
    participant B as Correction batch
    participant T as Trunk
    participant R as ReleaseService

    P->>R: publish v1
    R-->>P: manifest frozen
    P->>B: create_correction, approve, start
    P->>B: edit or delete a label
    B->>T: label changes at once (live projection)
    P->>R: publish v2
    R-->>P: refused while the batch holds saved work (RELEASE_HAS_UNREVIEWED_WORK)
    P->>B: complete
    P->>R: publish v2
    R-->>P: new manifest; v1 manifest unchanged
    P->>R: publish v1 again
    R-->>P: refused (RELEASE_TAG_TAKEN)
```

[*`batches.md`](../batches.md#what-the-trunk-projects-one-set-per-asset-never-one-per-round) Estados la proyección y [*`releases.md`](../releases.md) lo que unas congelaciones de emisión.

El modelo está **resuelto**, y no *re-peleado en una tarea de implementación.
[*`docs/content/batches.md`](../batches.md) Y [*`docs/content/jobs.md`](../jobs.md) es las
páginas conductistas; [*`annotations.md`](../annotations.md) portadas lo que un escribe puede hacer al progreso de una
ventaja, y [*`datasets.md`](../datasets.md) lo que hojas un lote completado. El
*`dataset-lifecycle-safety` la destreza lleva la lista corta de invariantes un agente tiene que control
en importar mientras tocando muy de él.
