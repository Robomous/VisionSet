# *kernel

[*`src/visionset/kernel/`](../../../../src/visionset/kernel/) Es la parte de *VisionSet
aquello define proyectos, lotes, y emisiones y corre su *workflows. Reglas
de ámbito de coordenada de servicios y depender en puertos para operaciones como almacenamiento,
tramitación de imagen, y exportación.

## Puertos y adaptadores

```mermaid
flowchart LR
    subgraph Inside["visionset.kernel"]
        Services["services\nthe only door in"]
        Domain["domain\nmodels · state tables · capabilities"]
        Ports["ports\nprotocols"]
        Services --> Domain
        Services --> Ports
    end

    Adapters["adapters\nSqliteMetadataStore · FilesystemBlobStore\nPillowImageProcessor · StdlibPointCloudProcessor"]
    Callers["callers\nserver · cli · mcp · your program"]

    Callers --> Services
    Ports -.implemented by.-> Adapters
```

*`ports` Declara protocolos y nada más - un *`MetadataStore`, un *`BlobStore`, un
*`ImageProcessor`, un *`PointCloudProcessor`, un *`EventBus`, un *`JobQueue`, un
*`AuthProvider`, un *`ProgressReporter`, un *`Exporter`, un *`Importer` (con su opcional
*`OpensPictures`), un
*`ModelProvider`, un *`PreprocessingDriver`.  hay no *`VideoProcessor` puerto: el *kernel nunca ve los bytes de un vídeo, sólo las ventajas de imagen un
*materializer ya producidos - el navegador es ([*`frontend/media`](../frontend/media.md)) o, detrás del
*`VideoDecoder` puerto, el sistema opcional *FFmpeg carrera por el
[*`video`](README.md#the-packages) envase
([*decision](../decisions/a-server-decoder-is-an-optional-system-program.md)). *`adapters` Controles
las implementaciones estos barcos de distribución para el almacenamiento, *queue, caso, progreso, *auth, imagen y
punto-puertos de nube - *`StdlibPointCloudProcessor` lee *PCD y escáners de CHAPA con la biblioteca estándar
y dibuja su *thumbnail con Almohada; un *`Exporter` o un
*`PreprocessingDriver` está implementado fuera del *kernel, en *`visionset.formats` y
*`visionset.preprocessing`, y entregado en como un caso.
Un servicio nombra un puerto, nunca un adaptador, el cual es qué deja una prueba conduce un
servicio contra un objeto literal.

## Los cuatro directorios

| Regla | de | Controles del directorio |
| --- | --- | --- |
| [*`domain/`](../../../../src/visionset/kernel/domain/) | *pydantic modelos, las mesas de transición, la capacidad somete | valores Puros. Importa nada del resto del *kernel. |
| [*`ports/`](../../../../src/visionset/kernel/ports/) | *`Protocol` *declarations | Tipos de ámbito de nombre de firmas y tiposdebiblioteca estándar. Nada más. |
| [*`services/`](../../../../src/visionset/kernel/services/) | *workspace Operaciones y casos de uso | los servicios utilizan un abiertos *`WorkspaceService` para lograr sus puertos. |
| [*`adapters/`](../../../../src/visionset/kernel/adapters/) | *SQLite, el *filesystem, Almohada, el lectordeescáner de biblioteca estándar | los adaptadores implementan el almacenamiento y procesando protocolos. El [dialecto *boundary](../../persistence.md#dialect-boundary) admite *SQLite sólo. |

## El contrato de pureza

El *kernel no puede importar *`visionset.server`, *`visionset.cli`, *`visionset.mcp`,
*`visionset.formats`, *`visionset.wire`, *`visionset.jobs`, *`visionset.inference`,
*`visionset.preprocessing`, o *`visionset.tracking`. El mismo contrato prohíbe
*`fastapi`, *`typer`, *`mcp`, *`uvicorn`, y *`mlflow`.

La mitad obvia es que un ámbito no tiene que depender en un mecanismo de entrega. La
menos mitad obvia es por qué *`formats`, *`wire`, *`jobs`, *`inference` y *`preprocessing`
es en la lista cuándo ninguno de ellos es un marco de web: cada cual es un sitio  donde una
*decisión sobre el mundo exterior* está hecha - cuál *plugin existe, qué coge
publicado, lo que carreras en un trabajador, el cual el modelo está cargado, el cual el motor mueve los
píxeles - y un *kernel que podría lograr uno podría lograr la cosa detrás lo.
*`ReleaseService.export` Toma un *`Exporter` **caso**, y su *`drivers=` toma
*`PreprocessingDriver` casos, para exactamente esta razón: resolviendo un nombre a un
*plugin es descubrimiento en *runtime, y el *kernel es la parte que tener que no  cualquiera.

El contrato estático y *runtime portada de prueba rutas de importación diferente.

- [*`pyproject.toml`](../../../../pyproject.toml) - El *`Kernel purity` importación-*linter
  contrato, corrido por *`uv run lint-imports`.
- [*`tests/architecture/test_kernel_purity.py`](../../../../tests/architecture/test_kernel_purity.py)
  Importaciones el *kernel en un intérprete fresco e inspecciona *`sys.modules` para
  los módulos prohibidos cargados durante inicialización.

El *kernel es también el envase *`mypy` controles en modo estricto. Las banderas estrictas son
por-configuración de módulo, tan *`uv run mypy src/visionset` - qué #CI carreras - les aplica aquí
y el normal unos en todas partes más; *`uv run mypy src/visionset/kernel` es el *kernel-subconjunto
único para iterar, y ve nada fuera del *kernel.

## Dónde el comportamiento está escrito abajo

Esta página es aproximadamente arreglo. Qué los servicios de hecho hacen tiene sus páginas propias:
[*workspaces](../../workspaces.md), [*projects](../../projects.md),
[*schemas](../../schemas.md), [*sources](../../sources.md), [*ingest](../../ingest.md),
[*batches](../../batches.md), [*jobs](../../jobs.md),
[*annotations](../../annotations.md), [*datasets](../../datasets.md),
[*releases](../../releases.md), [*preprocessing](../../preprocessing.md),
[*events](../../events.md),
[*persistence](../../persistence.md) y [*media](../../media.md).

Rutas, órdenes, y las herramientas validan superficie-entrada concreta, compone llamadas
de servicio, y formato el resultado. El *kernel posee reglas empresariales y cria errores
de ámbito. Envases de entrega traducen aquellos errores a estados de HTTP, #CLI códigos
de salida, o *MCP resultados de error.
