# *VisionSet Documentación

*VisionSet Ayudas  creas, comisaría, y ordenador de versión-visión *datasets en un local *workspace.
Trae en imágenes, marcos de vídeo, punto-escáners de nube, o un existiendo *labeled *dataset. Organiza
obra de anotación a lotes, promueve revisado etiqueta al *dataset, y publicar una emisión
inmutable que te puede exportar para entrenar.

[Instala *VisionSet](install.md) y seguir el [primero *dataset *tutorial](tutorial.md) para probar el
*workflow. El [*examples](examples.md) espectáculo cómo para correr él a través de la Pitón *SDK, RESTO *API, CLI,
y *MCP. Estas páginas describen el repositorio  *`main` rama. Ver el
[instalación *guide](install.md#install) para la diferencia entre el envase publicado y una complexión
de fuente.

## *VisionSet En una mirada

Estos *screenshots espectáculo un local *workspace con *labeled marcos de tráfico y punto-escáners de nube.

| | |
| --- | --- |
| ![La lista de proyecto: proyectos de imagen y un punto-proyecto de nube, cada cual con su *progress](../public/screenshots/projects.png) | ![La visión general de un proyecto: los marcos de un clip como un lote, plenamente *labeled, con la mezcla de clase y una imagen *grid](../public/screenshots/project-overview.png) |
| **Proyectos.** Explora proyectos y ver cuentas de ventaja, progreso de anotación, y la emisión más tardía. | **Visión general.** Ver los lotes de un proyecto, ventajas, y distribución de clase. |
| ![El *annotator en un marco de vídeo: cajas para coches, un camión, una motocicleta y un peatón, con la #panel de objetos junto a *them](../public/screenshots/annotator-image.png) | ![El *annotator en un punto-escáner de nube: puntos *colored por cota, en el *lidar_marco de gripe, con el 3D editando *tools](../public/screenshots/annotator-point-cloud.png) |
| **anotación de Imagen.** #Sello de sorteo en imágenes y marcos de vídeo en el [*annotator](ui/annotator.md). | **Punto-anotación de nube.** Sorteo *cuboids y 3D *polylines en el escáner está declarado [coordenada *frame](media.md). |

## Obra con un *dataset

|  Quiero… | Leído |
| --- | --- |
| Traer en crudo o *labeled dato | [*Sources](sources.md), [*ingest](ingest.md), [*labeled *dataset *import](import.md), y [*media](media.md) |
| Conjunto arriba de un *workspace y proyecto | [*Workspaces](workspaces.md), [*projects](projects.md), y [*schemas](schemas.md) |
| Atrás arriba, restaura o *upgrade un *workspace, o recuperar un | [Recuperando un *workspace](recovery.md) |
| Asigna obra de anotación y #sello de reseña | [*Batches](batches.md), [anotación *jobs](jobs.md), [*annotations](annotations.md), y [modelo-asistido *labeling](inference.md) |
| Publicar y dato de formación de la exportación | [*Datasets](datasets.md), [emisiones y exportar *targets](releases.md), el [calidad *report](quality.md), [*analytics](analytics.md), [*curation *views](curation.md), [*preprocessing](preprocessing.md), y [*MLflow *tracking](tracking.md) |
| Ver los índices de aceptación de la emisión para tareas, superficies y #programa | [Apoyo *matrix](support-matrix.md) |
| Saber qué no es apoyado, y qué es sólo obra futura posible | [Limitaciones y posibles futuros *work](limitations.md) |
| Cariz arriba de un plazo | [*Glossary](glossary.md) |

## Escoger una interfaz

El [superficie *comparison](surfaces.md) espectáculos qué operaciones son disponibles en cada interfaz.

| Guías | de interfaz y remisión |
| --- | --- |
| Navegador | [Navegador *client](ui.md), [*navigation](ui/navigation.md), y [*annotator](ui/annotator.md) |
| Pitón *SDK | [*Examples](examples.md) y [*kernel *architecture](architecture/backend/kernel.md) |
| RESTO *API | [*API *conventions](api.md), [*authentication](auth.md), [*security](security.md), y [error *codes](error-codes.md) |
| CLI | [CLI *guide](cli.md) |
| *MCP | [Servidor *setup](mcp.md), [*walkthrough](mcp-walkthrough.md), [vídeo-a-*YOLO puntual *examples](prompt-examples.md), y [herramienta generada *reference](mcp-tools.md) |

## Contribuye a *VisionSet

Inicio con el repositorio [*README](../../README.md) y [contribuyendo *guide](../../CONTRIBUTING.md).
Para informar un bug o un *workflow vacío, o para abrir una petición de atracción, seguir el
[informando *policy](reporting.md); informe una vulnerabilidad a través del
[seguridad *policy](../../SECURITY.md) en cambio.
El [arquitectura *overview](architecture/README.md) explica las fronteras de envase y enlaces al
 [arquitectura *decisions](architecture/decisions/README.md). Para *runtime comportamiento, ve
[*persistence](persistence.md), [*events](events.md), y [de fondo *jobs](background-jobs.md).

Para cambios de interfaz, ver el [diseño visual *contract](../../DESIGN.md), el [*UI producto
*principles](ui/product-principles.md), y el [navegación *rules](ui/navigation.md). El
[emisión *runbook](releasing.md) las portadas que publican la Pitón y *npm envases.
