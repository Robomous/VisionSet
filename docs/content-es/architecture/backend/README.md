# El *backend

La distribución de Pitón en [*`src/visionset/`](../../../../src/visionset/) contiene
el *dataset *SDK, compartió adaptadores, y tres envases de entrega. El *kernel
define el ámbito y casos de uso. El servidor, CLI, y *MCP el servidor compone aquellos
servicios con los adaptadores cada necesidades de superficie.

## El *stack

```mermaid
flowchart TB
    subgraph Surfaces["Delivery surfaces — REST, CLI, and MCP"]
        Server["server\nREST"]
        Cli["cli\nterminal"]
        Mcp["mcp\nagents"]
    end

    subgraph Composition["Shared libraries and adapters"]
        Wire["wire\nJSON shapes"]
        Jobs["jobs\nbackground handlers"]
        Inference["inference\nmodel adapters"]
        Formats["formats\nimporter and exporter plugins"]
        Preprocessing["preprocessing\npixel drivers"]
        Tracking["tracking\nexperiment tracking"]
        Video["video\nFFmpeg decoder"]
    end

    Kernel["kernel\ndomain · ports · services · adapters"]

    Cli --> Wire
    Mcp --> Wire
    Server --> Jobs
    Cli --> Jobs
    Mcp --> Jobs
    Server --> Formats
    Cli --> Formats
    Mcp --> Formats
    Jobs --> Formats
    Jobs --> Inference
    Server --> Inference
    Cli --> Inference
    Mcp --> Inference
    Server --> Preprocessing
    Cli --> Preprocessing
    Mcp --> Preprocessing
    Jobs --> Preprocessing
    Server --> Video
    Cli --> Video
    Mcp --> Video
    Server --> Tracking
    Jobs --> Tracking
    Jobs --> Wire
    Wire --> Inference
    Wire --> Formats
    Server --> Kernel
    Cli --> Kernel
    Mcp --> Kernel
    Wire --> Kernel
    Jobs --> Kernel
    Inference --> Kernel
    Formats --> Kernel
    Preprocessing --> Kernel
    Tracking --> Kernel
    Video --> Kernel
```

Las flechas asoman dependencias de envase actual. Los contratos de importación abajo
mantienen el *kernel independientes de los envases circundantes y mantener la tres
entrega emerge independiente de cada otro.

## Los envases

| Envase | Qué  es | Página  |
| --- | --- | --- |
| [*`kernel`](../../../../src/visionset/kernel/) | El ámbito, los puertos, los servicios, y el *default adaptadores. Todo más es un cliente de él. | [*kernel.*md](kernel.md) |
| [*`server`](../../../../src/visionset/server/) | *FastAPI Rutas, *Pydantic petición y modelos de respuesta, y mapeo de error del HTTP. | [Servidor.*md](server.md) |
| [*`cli`](../../../../src/visionset/cli/) | *Typer. El ciclo entero de una concha. | [*cli.*md](cli.md) |
| [*`mcp`](../../../../src/visionset/mcp/) | El *MCP superficie de herramienta, para agentes. | [*mcp.*md](mcp.md) |
| [*`formats`](../../../../src/visionset/formats/) | Exportador y *importer *plugins, descubierto por punto de entrada. | [Formatos.*md](formats.md) |
| [*`preprocessing`](../../../../src/visionset/preprocessing/) | *Pre-Procesando #motor - la Almohada *resize y *augmentation motores detrás del *`PreprocessingDriver` portuarios - descubiertos sobre el *`visionset.preprocessing` entrada-el punto agrupa los exportadores de manera son. | [*preprocessing-#Motor.*md](preprocessing-drivers.md) |
| [*`wire`](../../../../src/visionset/wire/) | El *JSON formas el CLI y *MCP publica. | [Cable.*md](wire.md) |
| [*`jobs`](../../../../src/visionset/jobs/) | *Handlers Para obrar aquel *outlives una petición. | [Trabajos.*md](jobs.md) |
| [*`inference`](../../../../src/visionset/inference/) | Descubrimiento de proveedor del modelo, el peso que maneja, e inferencia local y *pre-marcaje. | [Inferencia.*md](inference.md) |
| [*`tracking`](../../../../src/visionset/tracking/) | Opcional *MLflow el experimento que sigue: un neutro *`Tracker`, un no-*op *default, y un *MLflow el cliente importó sólo cuándo siguiendo está habilitado. | [Siguiendo.*md](../../tracking.md) |
| [*`video`](../../../../src/visionset/video/) | Servidor-descodificadores de vídeo del lado detrás del *`VideoDecoder` puerto: el opcional, sistema-instalado *FFmpeg, corrido como *subprocess sólo cuándo un vídeo *ingest lo pide. | [*decision](../decisions/a-server-decoder-is-an-optional-system-program.md) |

## Qué las reglas son, y donde  viven

Ocho importación-*linter contratos en [*`pyproject.toml`](../../../../pyproject.toml) control
el *graph encima.  Están corridos por *`uv run lint-imports`, qué
[*`scripts/check.sh`](../../../../scripts/check.sh) invoca.

| Contraer | Qué  prohíbe |
| --- | --- |
| *Kernel pureza | *`visionset.kernel` importador *`server`, *`cli`, *`mcp`, *`formats`, *`wire`, *`jobs`, *`inference`, *`preprocessing`, *`tracking`, *`video`, o *`fastapi` / *`typer` / *`mcp` / *`uvicorn` / *`mlflow` |
| clientes de Entrega son *siblings | *`server`, *`cli` y *`mcp` importadores cada cual otro |
| Trabajo *handlers es bajo las superficies | *`visionset.jobs` importando cualquier envase de entrega o marco de web (*`fastapi` / *`typer` / *`mcp` / *`uvicorn`) |
| adaptadores de Inferencia son bajo las superficies | *`visionset.inference` importando cualquier envase de entrega, marco de web (*`fastapi` / *`typer` / *`mcp` / *`uvicorn`), o *`visionset.jobs` |
| Siguiendo es bajo las superficies | *`visionset.tracking` importando cualquier envase de entrega, *`jobs`, *`inference`, *`formats`, *`preprocessing`, *`wire`, *`kernel.services`, *`kernel.adapters`, o *`fastapi` / *`starlette` / *`typer` / *`click` / *`mcp` / *`uvicorn` |
| Compartió las bibliotecas son bajo las superficies | *`wire`, *`formats`, *`preprocessing` y *`video` importadores *`server`, *`cli`, *`mcp`, o *`fastapi` / *`starlette` / *`typer` / *`click` / *`mcp` / *`uvicorn` |
| Compartió las bibliotecas nunca tocan la #motor de base de datos | *`wire`, *`formats`, *`preprocessing`, *`tracking` y *`video` importador *`sqlalchemy` directamente |
| Formato *plugins nunca lograr un *workspace | *`formats` importador *`visionset.kernel.services` o *`visionset.kernel.adapters` directamente - un *importer lee un directorio y regresa un valor |

El [*kernel pureza *test](../../../../tests/architecture/test_kernel_purity.py)
también importa el *kernel en un intérprete fresco y comprueba *`sys.modules` para
módulos prohibidos. Estas portadas importa provocadas mientras el *kernel cargas,
incluyendo aquellos logrados indirectamente.

Ve [cruz-tajante *rules](../cross-cutting.md) para el compartió fronteras y
[el *kernel](kernel.md) para qué pertenece dentro del *SDK.
