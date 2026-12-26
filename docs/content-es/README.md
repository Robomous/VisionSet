# Documentación de VisionSet

VisionSet te permite crear, depurar y versionar datasets de visión por computadora en un workspace local.
Puedes importar imágenes, fotogramas de video, escaneos de nubes de puntos o un dataset ya etiquetado.
Organiza la anotación en lotes, incorpora al dataset las etiquetas revisadas y publica una release
inmutable que puedas exportar para entrenar modelos.

[Instala VisionSet](install.md) y sigue el [tutorial para crear tu primer dataset](tutorial.md).
Los [ejemplos](examples.md) muestran el mismo flujo con el SDK de Python, la API REST, la CLI y MCP.
Estas páginas describen la rama `main` del repositorio. La [guía de instalación](install.md#install)
explica la diferencia entre instalar el paquete publicado y compilarlo desde el código fuente.

## VisionSet en imágenes

Las capturas muestran un workspace local con fotogramas de tráfico etiquetados y nubes de puntos.

| | |
| --- | --- |
| ![Lista de proyectos de imágenes y de nubes de puntos, con su progreso](../public/screenshots/projects.png) | ![Vista general de un proyecto con un lote de fotogramas etiquetados, su distribución de clases y una cuadrícula de imágenes](../public/screenshots/project-overview.png) |
| Proyectos. Consulta cuántos activos tiene cada proyecto, el progreso de anotación y la release más reciente. | Vista general. Explora los lotes, los activos y la distribución de clases del proyecto. |
| ![Editor con cajas alrededor de autos, un camión, una motocicleta y un peatón, junto al panel de objetos](../public/screenshots/annotator-image.png) | ![Editor con una nube de puntos coloreada por altura en el sistema lidar_flu y herramientas de edición 3D](../public/screenshots/annotator-point-cloud.png) |
| Anotación de imágenes. Dibuja etiquetas sobre imágenes y fotogramas en el [editor de anotaciones](ui/annotator.md). | Anotación de nubes de puntos. Dibuja cuboides y polilíneas 3D en el [sistema de coordenadas](media.md) del escaneo. |

## Trabajar con un dataset

| Quiero… | Consulta |
| --- | --- |
| Importar datos sin etiquetar o ya etiquetados | [Fuentes](sources.md), [ingesta](ingest.md), [importación de datasets etiquetados](import.md) y [archivos multimedia](media.md) |
| Configurar un workspace y un proyecto | [Workspaces](workspaces.md), [proyectos](projects.md) y [esquemas](schemas.md) |
| Crear una copia de seguridad, restaurar o actualizar un workspace | [Recuperar un workspace](recovery.md) |
| Asignar tareas de anotación y revisar etiquetas | [Lotes](batches.md), [tareas de anotación](jobs.md), [anotaciones](annotations.md) y [etiquetado asistido por modelos](inference.md) |
| Publicar y exportar datos de entrenamiento | [Datasets](datasets.md), [releases y formatos de exportación](releases.md), [informe de calidad](quality.md), [análisis](analytics.md), [vistas de curación](curation.md), [preprocesamiento](preprocessing.md) y [seguimiento con MLflow](tracking.md) |
| Consultar qué tareas, interfaces y plataformas se verificaron para una release | [Matriz de compatibilidad](support-matrix.md) |
| Conocer las funciones no compatibles y las posibles mejoras | [Limitaciones y posibles mejoras](limitations.md) |
| Consultar un término | [Glosario](glossary.md) |

## Elegir una interfaz

La [comparación de interfaces](surfaces.md) muestra qué operaciones puedes realizar en cada una.

| Interfaz | Guías y referencias |
| --- | --- |
| Navegador | [Aplicación web](ui.md), [navegación](ui/navigation.md) y [editor de anotaciones](ui/annotator.md) |
| SDK de Python | [Ejemplos](examples.md) y [arquitectura del kernel](architecture/backend/kernel.md) |
| API REST | [Convenciones de la API](api.md), [autenticación](auth.md), [seguridad](security.md) y [códigos de error](error-codes.md) |
| CLI | [Guía de la CLI](cli.md) |
| MCP | [Configuración del servidor](mcp.md), [guía paso a paso](mcp-walkthrough.md), [ejemplos de prompts para pasar de video a YOLO](prompt-examples.md) y [referencia de herramientas](mcp-tools.md) |

## Contribuir a VisionSet

Empieza con el [README](../../README.md) y la [guía de contribución](../../CONTRIBUTING.md).
Para reportar un error o una carencia en un flujo de trabajo, o para abrir un pull request, sigue la
[política de reportes](reporting.md). Para reportar una vulnerabilidad, sigue la
[política de seguridad](../../SECURITY.md).

La [vista general de la arquitectura](architecture/README.md) explica los límites entre paquetes
y enlaza a las [decisiones de arquitectura](architecture/decisions/README.md).
Para entender el comportamiento en ejecución, consulta [persistencia](persistence.md),
[eventos](events.md) y [tareas en segundo plano](background-jobs.md).

Si vas a modificar la interfaz, revisa el [contrato de diseño visual](../../DESIGN.md), los
[principios de producto para la interfaz](ui/product-principles.md) y las
[reglas de navegación](ui/navigation.md). La [guía de publicación](releasing.md) explica cómo publicar
los paquetes de Python y npm.
