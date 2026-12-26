# Arquitectura

La Pitón *SDK posee *VisionSet  *dataset modelo y *workflows. El RESTO *API,
CLI, y *MCP el servidor lo llama directamente. El navegador logra él a través del RESTO
*API y navegador de mangos-obra concreta como descodificación de vídeo local y encima-inferencia
de aparato. Un servidor-vídeo de lado *ingest descodifica con el sistema *FFmpeg cuándo uno está instalado.

Estas responsabilidades de envase de portada de páginas, fronteras de dependencia, y los controles
que les aplica. Ver el [documentación *index](../README.md) para comportamiento de producto.

## El sistema

```mermaid
flowchart TB
    Browser["Browser\n@visionset/app"]
    Agent["Agent\nMCP client"]
    Shell["Shell\nvisionset CLI"]
    Program["Program\nimport visionset"]

    subgraph Distribution["Python distribution — pip install visionset"]
        Server["visionset.server\nFastAPI"]
        Cli["visionset.cli\nTyper"]
        Mcp["visionset.mcp\nMCP tools"]
        Kernel["visionset.kernel\ndomain · ports · services"]
        Adapters["kernel.adapters\nSQLite · filesystem · Pillow"]
    end

    Store[("Workspace\nSQLite metadata and stored files")]

    Browser --> Server
    Agent --> Mcp
    Shell --> Cli
    Program --> Kernel
    Server --> Kernel
    Cli --> Kernel
    Mcp --> Kernel
    Kernel --> Adapters
    Adapters --> Store
```

Las flechas asoman cómo las llamadas logran un *workspace. [Importación-*linter *contracts](../../../pyproject.toml)
aplica *kernel pureza y mantener los envases de entrega independientes. Un
[fresco-procesar *test](../../../tests/architecture/test_kernel_purity.py) controles
qué cargando el *kernel de hecho importaciones.

## Las dos mitades

| Vidas | medias en | Barcos como | Página |
| --- | --- | --- | --- |
| distribución de Pitón | [*`src/visionset/`](../../../src/visionset/) | un *`pip` rueda | [*backend/*](backend/README.md) |
| *Frontend *workspace | [*`frontend/`](../../../frontend/) | *npm envases, y un fardo dentro de la rueda | [*frontend/*](frontend/README.md) |

La rueda incluye el fardo de navegador compilado en *`visionset/_static/`.
*`visionset server` Lo sirve debajo *`/app`.

## Dónde para ir luego

- [*Backend](backend/README.md) Mapas los envases de Pitón y sus contratos de importación.
- [*Frontend](frontend/README.md) Portadas el cinco *workspace envases y sus dependencias.
- [Cross-tajante *rules](cross-cutting.md) portada adaptadores anfitriones, capacidades, y el lote *lifecycle.
- [*Surfaces](../surfaces.md) Listas lo que cada ofertas de superficie de la entrega y el pretendió vacíos entre ellos; [*compatibility](../compatibility.md) portadas cómo las superficies públicas son *snapshotted.
- [*Decisions](decisions/README.md) Constreñimientos de documento que aplica a través de capas.

Ve [el visual *contract](../../../DESIGN.md) para guiaje de diseño y el
[contribución *guide](../../../CONTRIBUTING.md) para controles locales.
