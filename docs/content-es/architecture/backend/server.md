# Servidor

[*`src/visionset/server/`](../../../../src/visionset/server/) Es *FastAPI sobre el
*kernel. Un *handler resuelve un *workspace, llama uno o dos servicios, y formas la
respuesta.  Decide ninguna regla de ámbito, y no interpreta ningún error.

## Una petición

```mermaid
sequenceDiagram
    participant C as Client
    participant R as route
    participant D as dependencies
    participant S as kernel service
    participant E as error handler

    C->>R: HTTP request
    R->>D: WorkspaceDep
    D-->>R: open WorkspaceService
    R->>S: one call
    alt the domain accepts
        S-->>R: domain value
        R-->>C: 200, a wire model
    else the domain refuses
        S-->>E: VisionSetError
        E-->>C: 4xx, ErrorBody{code, message, …}
    end
```

La ruta de negativa es el punto . Una ruta nunca coge un error de ámbito y nunca
traduce uno:  cria, y el *handlers *`create_app()` turno instalado cada
*`VisionSetError` a un *`ErrorBody` con un estable *`code`. El mapeo de estado es
una mesa , *`ERROR_RULES` en
[*`errors.py`](../../../../src/visionset/server/errors.py), y el código y
*`detail` provenido el *kernel es
[*`error_codes.py`](../../../../src/visionset/kernel/error_codes.py), así que un código
no puede ser inventado en un sitio de llamada y el CLI y *MCP publicar el mismo un.

## Qué es en el envase

| Controles | de módulo |
| --- | --- |
| [*`main.py`](../../../../src/visionset/server/main.py) | *`create_app()`, el monte de fardo estático, el BALNEARIO profundo-enlazar *fallback |
| [*`routes/`](../../../../src/visionset/server/routes/) | un módulo por recurso - proyectos, *schemas, fuentes, *ingest, importaciones de vídeo, vídeo *ingests, lotes, trabajos, anotaciones, ventajas, *datasets, emisiones, formatos y objetivos de exportación, *preprocessing recetas, trabajos de fondo, inferencia, pistas, geometrías, el resumen de casa compuesto, el listado de proveedor, el leído-encuadres de proceso único - más *`_prelabel.py`, el compartidos *pre-etiquetar lógica lanzadora, el cual lleva no *router |
| [*`models.py`](../../../../src/visionset/server/models.py) | el *pydantic petición y modelos de respuesta *`openapi.json` está generado de, excepto la inferencia unos |
| [*`inference_models.py`](../../../../src/visionset/server/inference_models.py) | los modelos de cable de la inferencia: proveedores, conexiones, sugerencias, detecciones y el *runtime perfil. Partido fuera de *`models.py` así que el contrato de inferencia crece en su propio; el *pre-modelos de cable de la #sello se deben a movimiento aquí cuándo #1490 a #1492 tierra, y *`models.py` puede acaecer un envase más tarde |
| [*`page.py`](../../../../src/visionset/server/page.py) | el *`Page` *envelope cada respuestas de colección con, compartidos por ambos cable-módulos de modelo |
| [*`errors.py`](../../../../src/visionset/server/errors.py) | *`ERROR_RULES` - el estado de cada error de ámbito, con su código del *kernel |
| [*`dependencies.py`](../../../../src/visionset/server/dependencies.py) | qué *workspace una petición sirve, y el portador-*token puerta |
| [*`session.py`](../../../../src/visionset/server/session.py) | la galleta los asuntos de servidor a la página  sirvió |
| [*`uploads.py`](../../../../src/visionset/server/uploads.py) | escenificando *multipart bytes bajo un digerir del conjunto de parte, así que una ruta existe para *`SourceService` para registrar, y rechazando una parte pasada *`MAX_PART_BYTES` o un pasado de ente *`MAX_REQUEST_BYTES` con un 413 |

## *`openapi.json` Es un artefacto comprometido

[*`openapi.json`](../../../../openapi.json) En la raíz de repositorio está generada de
estos modelos y **comprometidos**.  Es el contrato  dos cosas están construidas de: el
*TypeScript cliente en *`frontend/ui-core/src/generated/`, y cualquier tercer-programa
de fiesta. Regenera él con

```
uv run python scripts/export_openapi.py
```

Y cometer el *diff. Una CI puerta de drift falla cuándo la lima y la aplicación
discrepan, el cual es lo que  marcas un cable cambia un *reviewable caso más que
algo un cliente descubre.

*Handlers Es *`def` más que *`async def` por todas partes: cada *kernel la llamada
debajo es un bloqueador *SQLite llamada, y un *coroutine lo correría encima el bucle
de caso.

## Narrado

[*`docs/content/api.md`](../../api.md) Es el RESTO se emerge - las convenciones, el
ente de error, qué decide 404 / 409 / 422, y qué códigos valen *retrying.
[*`docs/content/auth.md`](../../auth.md) Portadas *tokens y el idéntico 401.
