# La API REST

Utilice REST para trabajar con un servidor VisionSet en ejecución desde otro proceso. el
[La especificación OpenAPI ](../../openapi.json) enumera las operaciones y su solicitud y respuesta
esquemas. Esta página cubre las convenciones compartidas entre operaciones.

[El ejemplo HTTP](../../examples/http_end_to_end.py) inicia un servidor en un puerto libre y utiliza
Biblioteca estándar de Python para cargar, sondear la ingesta, anotar, promover, publicar, verificar y
exportar. CI verifica la especificación comprometida con la salida de
`uv run python scripts/export_openapi.py`.

## Autenticación

Para una operación protegida, envíe el token emitido por `visionset token create`:

```http
Authorization: Bearer <workspace-token>
```

`GET /health` es público. El documento OpenAPI y sus visores interactivos también son públicos.
La aplicación proporcionada por VisionSet puede autenticarse a través de una sesión de navegador. Cuando ninguna credencial
valida, una operación protegida devuelve **401** con un desafío `WWW-Authenticate: Bearer`.
Consulte [Authentication](auth.md) para conocer la elegibilidad de la sesión y la selección del espacio de trabajo.

## Convenciones

Decidido una vez, por los puntos finales del proyecto y del esquema, y ​​heredado por todos los puntos finales posteriores a ellos.

**Rutas.** Sustantivos de colección plural y un subrecurso anidado debajo de quien lo posee:

```
POST   /projects
GET    /projects
GET    /projects/{project_id}
PATCH  /projects/{project_id}
DELETE /projects/{project_id}
GET    /projects/{project_id}/stats                       everything ingested
GET    /projects/{project_id}/progress                    assets by annotation state, every batch
GET    /projects/{project_id}/assets                      paged, every asset, newest first; ?source_id=
GET    /projects/{project_id}/schema                      the version in force
POST   /projects/{project_id}/schema/versions
GET    /projects/{project_id}/schema/versions
GET    /projects/{project_id}/schema/versions/{version}
GET    /projects/{project_id}/schema/compare             ?from=&to=
POST   /projects/{project_id}/schema/preview             would this publish?
POST   /projects/{project_id}/schema/blocking-assets     paged, what is in the way
GET    /projects/{project_id}/schema/drafts/{kind}        curated or annotation
PUT    /projects/{project_id}/schema/drafts/{kind}        409 STALE_WRITE
DELETE /projects/{project_id}/schema/drafts/{kind}
POST   /projects/{project_id}/schema/drafts/{kind}/publish
GET    /geometries                                        what a class may declare: the implemented set
POST   /projects/{project_id}/sources/images              multipart
POST   /projects/{project_id}/sources/point-clouds        multipart + frame; 409 CALIBRATION_IN_USE
GET    /projects/{project_id}/sources
GET    /sources/{source_id}
GET    /sources/{source_id}/occurrences                   frame occurrences, in position order
GET    /sources/{source_id}/tracks
POST   /sources/{source_id}/tracks                        empty, of a declared class; sequence sources only
GET    /tracks/{track_id}
GET    /tracks/{track_id}/status                          ?batch_id=, required
GET    /sources/{source_id}/calibration                   null when none is stated
PUT    /sources/{source_id}/calibration                   replaces whole; 409 CALIBRATION_IN_USE
DELETE /sources/{source_id}/calibration                   204; 409 CALIBRATION_IN_USE
POST   /sources/{source_id}/ingest-jobs                   launch
GET    /sources/{source_id}/ingest-jobs
GET    /ingest-jobs/{job_id}                              poll
POST   /ingest-jobs/{job_id}/resume
POST   /projects/{project_id}/video-imports               declare a clip, open a session
GET    /video-imports/{import_id}                         poll
POST   /video-imports/{import_id}/frames                  multipart, bounded chunk
POST   /video-imports/{import_id}/commit                  every expected frame staged
POST   /projects/{project_id}/video-ingests               upload a clip; 202, background job video.ingest
DELETE /video-imports/{import_id}                         throw the session away, 204
GET    /projects/{project_id}/assets/{asset_id}
GET    /projects/{project_id}/assets/{asset_id}/content   bytes
GET    /projects/{project_id}/assets/{asset_id}/thumbnail bytes
GET    /projects/{project_id}/assets/{asset_id}/points    a scan thinned for a viewer, bytes
GET    /projects/{project_id}/assets/{asset_id}/calibration  its override, and the one in effect
PUT    /projects/{project_id}/assets/{asset_id}/calibration  the override, replaced whole; 409 CALIBRATION_IN_USE
DELETE /projects/{project_id}/assets/{asset_id}/calibration  204; falls back to the source's, if it fits; 409 CALIBRATION_IN_USE
GET    /projects/{project_id}/assets/{asset_id}/depth        its depth map's descriptor; 404 DEPTH_NOT_FOUND; ask when has_depth
PUT    /projects/{project_id}/assets/{asset_id}/depth        multipart file + convention, scale, invalid_value, source, measured; replaces; origin imported or measured
POST   /projects/{project_id}/assets/{asset_id}/depth/estimate  {connection_id, replace_supplied}; origin estimated; source <model_id>@<revision>; UNSUPPORTED_TASK, DEPTH_WOULD_REPLACE_SUPPLIED
GET    /projects/{project_id}/assets/{asset_id}/depth/data   VSDEPTH1 bytes
DELETE /projects/{project_id}/assets/{asset_id}/depth        204, none too
POST   /projects/{project_id}/embeddings/assets      {asset_ids}; embeds each whole image with SigLIP 2, reusing a stored vector; at most 10000 images; EMBEDDING_INVALID, CORRUPT_MEDIA, INFERENCE_CONNECTION_NOT_SET_UP when the weights are not cached; a failure part way can leave earlier groups stored
POST   /projects/{project_id}/embeddings/regions     {batch_id | asset_ids (not empty), context_margin, min_side, square, mask_outside}; the 2D regions of confirmed images, at most 10000 per request; a region with no pixels is excluded with reason no_pixels
GET    /projects/{project_id}/assets/{asset_id}/embeddings  descriptors, each current or stale for the rule in the query; no values
POST   /projects/{project_id}/thumbnail-backfill-jobs     launch; renders missing previews
GET    /projects/{project_id}/assets/{asset_id}/batches    which batches carry it
GET    /projects/{project_id}/assets/{asset_id}/occurrences frame occurrences in every source it sits in
GET    /projects/{project_id}/batches
POST   /projects/{project_id}/batches                     curate one by hand
GET    /batches/{batch_id}
DELETE /batches/{batch_id}                                ?confirm=true
POST   /batches/{batch_id}/approve                        with a partition spec
POST   /batches/{batch_id}/start
GET    /batches/{batch_id}/pre-label?connection_id=&geometries=   the classes a run would ask for, and the shapes it writes
POST   /batches/{batch_id}/pre-label                      launch over every open job of the batch; one row per open job; class_minimum_confidence gives named classes a floor of their own
POST   /projects/{project_id}/batches/pre-label           launch over every open batch, or the named ones; one row per open job; class_minimum_confidence as above
POST   /batches/{batch_id}/repin                          ?allow_destructive=
POST   /batches/{batch_id}/complete                       once every job is completed
POST   /batches/{batch_id}/finish                         every open job, then the batch, in one transaction
POST   /batches/{batch_id}/corrections                    a new batch over a completed one
GET    /batches/{batch_id}/jobs
GET    /batches/{batch_id}/assets                         paged; ?progress=&sort=&job=
POST   /batches/{batch_id}/assets                         draft only
DELETE /batches/{batch_id}/assets?id=&id=                 draft only
GET    /jobs/{job_id}
GET    /jobs/{job_id}/progress
PUT    /jobs/{job_id}/assignee                            informational assignee
POST   /jobs/{job_id}/start
POST   /jobs/{job_id}/complete
POST   /jobs/{job_id}/pre-label                           launch over one job; replace_model_labels redoes an earlier pass, geometries narrows the shapes, class_minimum_confidence gives named classes their own floor (422 INVALID_CONFIDENCE_FLOOR, LABEL_CLASS_NOT_IN_SCHEMA), asset_range {start, count} bounds it to a window of the job's assets (422 INVALID_PRE_LABEL_RANGE). A job holds one live run: an equivalent request answers it (joined), another is 409 PRE_LABEL_RUN_CONFLICT; resuming a run that stopped part-way under other inputs is 409 PRE_LABEL_INPUTS_STALE
POST   /jobs/{job_id}/pre-label/abandon                   ?confirm=true; body {run_id, owner}: settle a running run nobody can show is alive, failed; 409 PRE_LABEL_RUN_STALE / PRE_LABEL_RUN_OWNER_ALIVE
GET    /jobs/{job_id}/next                                the next n waiting assets (default 10)
PUT    /jobs/{job_id}/assets/{asset_id}/progress
POST   /jobs/{job_id}/confirm-pre-labeled                 every pre_labeled frame to annotated, unseen; min_confidence narrows
GET    /jobs/{job_id}/assets/{asset_id}/annotations
POST   /jobs/{job_id}/annotations                         bulk, all-or-nothing
PATCH  /jobs/{job_id}/annotations                         bulk, all-or-nothing
DELETE /jobs/{job_id}/annotations                         ?id=&id=
POST   /jobs/{job_id}/tracks                              start a track observing an annotation; one write
POST   /jobs/{job_id}/tracks/{track_id}/observations      an annotation already drawn
DELETE /jobs/{job_id}/tracks/{track_id}/observations/{occurrence_id}  204; the annotation stays
POST   /jobs/{job_id}/tracks/{track_id}/unobserve         body.occurrence_ids, all-or-nothing; the track; annotations stay
PUT    /jobs/{job_id}/tracks/{track_id}/class             the track and every annotation it observes
POST   /jobs/{job_id}/tracks/{track_id}/merge             absorbs body.track_id
POST   /jobs/{job_id}/tracks/{track_id}/split             { kept, created }
DELETE /jobs/{job_id}/tracks/{track_id}                   204; ?with_annotations=, no confirmation gate
POST   /jobs/{job_id}/sequence-proposals                  202; propagate one object from keyframes; direction required
GET    /jobs/{job_id}/sequence-proposals/{run_id}         state, done/total, and the proposals once completed or cancelled
POST   /jobs/{job_id}/sequence-proposals/review           each proposal's status; writes nothing
POST   /jobs/{job_id}/sequence-proposals/accept           all or none; a repeat counts already_accepted
GET    /projects/{project_id}/dataset                     the one trunk
GET    /datasets/{dataset_id}
GET    /datasets/{dataset_id}/stats
GET    /datasets/{dataset_id}/assets                      paged; q, label_class, release_id narrow it
GET    /datasets/{dataset_id}/assets/{asset_id}/annotations  the trunk's view of one member
DELETE /datasets/{dataset_id}/assets/{asset_id}           curation, not deletion
GET    /datasets/{dataset_id}/changes
GET    /datasets/{dataset_id}/quality                     the quality report for what a publish would freeze
GET    /datasets/{dataset_id}/image-signals               blur, exposure and resolution signals; thresholds as query parameters
GET    /datasets/{dataset_id}/outliers                    stored vectors unlike their neighbours; parameters as query parameters
GET    /datasets/{dataset_id}/representativeness          uniqueness and representativeness of stored vectors; parameters as query parameters
GET    /datasets/{dataset_id}/projection                  stored vectors projected to a plane (method pca); parameters as query parameters
GET    /datasets/{dataset_id}/subset                      a preview of a diverse subset of stored vectors under a budget; changes nothing
POST   /datasets/{dataset_id}/suspect-annotations         reviewed labels evidence says may be wrong; a read, predictions in the body
POST   /datasets/{dataset_id}/review-queue                supplied review candidates ranked; a read, candidates in the body
POST   /batches/{batch_id}/promote                        the one gate into the trunk
POST   /datasets/{dataset_id}/releases                    exclude_estimated_depth leaves estimated depth maps out
GET    /datasets/{dataset_id}/releases
GET    /releases/{release_id}
GET    /releases/{release_id}/manifest                    bytes
GET    /releases/{release_id}/verify
GET    /releases/{release_id}/assignment
GET    /releases/{release_id}/split-report                what the recipe cut: per fold, classes, warnings
GET    /releases/{release_id}/quality                     ?target=|format=, at most one; the quality report
GET    /releases/{release_id}/export-compatibility        ?target=|format=, exactly one; &recipe=&include_class=|exclude_class=
POST   /releases/{release_id}/recipe-assessment           ?target=|format=, exactly one; &include_class=|exclude_class=; a draft spec as the body, read-only
POST   /releases/{release_id}/export                      ?target=|format=&allow_lossy=&recipe=&include_class=|exclude_class=, launch
GET    /formats
GET    /formats/matrix                                    every installed importer and exporter, with its verification evidence
GET    /export-targets                                    the models a release can be exported for
GET    /projects/{project_id}/preprocessing-recipes       the project's pre-processing recipes
POST   /projects/{project_id}/preprocessing-recipes
GET    /projects/{project_id}/preprocessing-recipes/{name}
PUT    /projects/{project_id}/preprocessing-recipes/{name}   whole-value; a rename is `name` in the body
DELETE /projects/{project_id}/preprocessing-recipes/{name}   no confirmation gate
POST   /projects/{project_id}/preprocessing-preview       one asset through a spec, seeded or `showcase`; never cached
GET    /augmentation-operations                           every registered augmentation (op, version), with its parameters
GET    /recipe-presets                                    ready-made recipe specs, with the tasks and label kinds each serves
GET    /projects/{project_id}/curation-views              the project's saved curation views
POST   /projects/{project_id}/curation-views              `mode=frozen` computes now
GET    /projects/{project_id}/curation-views/{name}       ?revision=&status=&limit=&offset=; never recomputes
PUT    /projects/{project_id}/curation-views/{name}       a new revision with a new spec
POST   /projects/{project_id}/curation-views/{name}/run   computes again as a new revision
POST   /projects/{project_id}/curation-views/{name}/freeze
POST   /projects/{project_id}/curation-views/{name}/item-status   bookkeeping on the view only
DELETE /projects/{project_id}/curation-views/{name}       the view and its revisions, nothing it names

GET    /inference/connections
POST   /inference/connections
GET    /inference/connections/{connection_id}
PATCH  /inference/connections/{connection_id}
DELETE /inference/connections/{connection_id}             no confirmation gate
POST   /inference/connections/{connection_id}/test-endpoint  test an HTTP connection and record its response
POST   /inference/connections/{connection_id}/download    launch   ?repair=true re-fetches damaged files
POST   /inference/connections/{connection_id}/check-integrity   launch
GET    /inference/download-size                           ?model_id=&model_revision=
GET    /inference/providers                               which models the installation can run, this machine's runtime profile (`runtime.device_probe` is `not_probed`; this route never probes), whether each can run here, and what the shared cache holds of each curated revision (`weights_cache`, `bytes_needed`; read offline)
POST   /inference/suggest                                 a shape under some points
POST   /inference/detect                                  every instance of one class, nothing written
POST   /inference/pipelines/validate                      check a pipeline specification; runs no model

GET    /background-jobs                                   every launched job
GET    /background-jobs/{job_id}                          poll
GET    /background-jobs/{job_id}/artifact                 bytes
POST   /background-jobs/{job_id}/cancel

GET    /home                                              workspace dashboard data
GET    /settings                                          version, tracking status, and executor settings
GET    /health                                            public liveness and version
```

Dos familias se encuentran fuera del árbol del proyecto y ambas tienen el mismo espacio de trabajo.
motivo: una [conexión de inferencia ](inference.md) no lleva ninguna identificación de proyecto; cada proyecto utiliza
los mismos, y un [trabajo en segundo plano](background-jobs.md) se trata de cualquier carga útil
nombres, que para diferentes tipos de trabajo es un recurso diferente. `/health` está fuera de él
porque responde antes de que se haya resuelto cualquier espacio de trabajo.

El conjunto de datos de un proyecto se alcanza en una ruta **singular**, porque la relación es 1:1 y hay
no hay colección para enumerar. `POST /batches/{id}/promote` se encuentra debajo del lote en lugar del conjunto de datos
porque `DatasetService.promote` toma una identificación de lote y deriva todo lo demás de ella: un
`dataset_id` al frente sería un segmento que ningún servicio verifica nunca y un parámetro de ruta que nadie
valida es una mentira en la que eventualmente un cliente confiará.

El esquema activo es el **padre** de la colección, no un miembro de ella, porque "en vigor" es un
propiedad del esquema en lugar de un número de versión que un cliente pueda adivinar.

**Hay tres listados de activos y muestran cosas diferentes.**
`GET /projects/{id}/assets` son todos los activos que posee el proyecto;
`GET /batches/{id}/assets` es una unidad de trabajo, en orden de membresía;
`GET /datasets/{id}/assets` es el baúl seleccionado. Una página de proyecto lee la primera, una galería.
el segundo, un lanzamiento el tercero.

**La lista de proyectos es la más reciente primero y `?source_id=` la acota.** El orden es el más
ingesta reciente primero; dentro de una ingesta es la fuente, luego el archivo, luego el índice del marco, luego la identificación, por lo que
Los fotogramas del clip vuelven en orden y dos llamadas nunca están en desacuerdo. `source_id` mantiene sólo lo que
fuente producida, en el mismo orden, y `total` luego cuenta esa fuente, por lo que un cliente que filtra
por páginas de origen y cuenta exactamente como lo haría con todo el proyecto (`limit=1` es un recuento). una fuente
que no es de este proyecto, o no existe, es 404 `SOURCE_NOT_FOUND`, nunca una página vacía.

**Los marcos de un trabajo son el listado por lotes reducido, no un listado propio.** `?job=` mantiene
los activos que lleva el trabajo, componiendo con `progress` y `sort`, y `total` es el tamaño de
lo que coincidía; un trabajo que el lote no tiene es 404 `JOB_NOT_FOUND`, resuelto después del lote
y un borrador - que no tiene puestos de trabajo - no coincide con nada más que rechazarlo. un
`/jobs/{id}/assets` por sí solo sería una cuarta ventana a los activos que un lote ya indexa
trabajo, y dos direcciones para una página son dos lugares donde la paginación, la clasificación y el filtrado pueden desviarse.

El listado de proyectos está **ordenado por llegada, el más nuevo primero**, cuál `Asset.ingested_at` es lo que
posible: hasta que ese campo existió, no se registró nada cuando llegó un activo, y el listado
era determinista pero arbitraria. Una ejecución de ingesta completa comparte una marca de tiempo, por lo que *dentro* de una ejecución,
El orden se reduce al que significa algo: agrupado por fuente y luego por índice de fotograma.
dentro de un clip, luego por ruta, luego por id, por lo que los fotogramas de un clip vuelven a estar en orden y los de un directorio.
imágenes fijas en el orden del nombre del archivo, y dos llamadas nunca pueden estar en desacuerdo.

**Un activo sin llegada registrada se clasifica en último lugar.** Es decir, todos los activos ingeridos antes.
`Asset.ingested_at` existía y no se puede reponer; la información no existe en ninguna parte y `Source.registered_at` no está
el proxy que parece, porque el registro es idempotente en la clave de origen de una fuente y es
nunca reescrito - y una fuente `VIDEO` ni siquiera es eso, ya que cada importación declara una nueva
Localizador opaco, por lo que no hay dos clips que puedan compartir una fila para marcar la fecha. Clasificarlos al final es la única lectura que se degrada silenciosamente: tratar
el valor faltante a medida que la época inventa una fecha, y tratarlo como *ahora* fijaría el valor más antiguo
filas del producto al principio de una lista "reciente" para siempre. Un espacio de trabajo que no ha ingerido nada
ya que la actualización se ve exactamente como antes.

**`ingested_at` está en cada carga útil de activos y nulo todavía significa *desconocido*.** Hasta el n.° 283,
El campo decidió el orden de la lista de proyectos y no llegó a ningún cliente; lo único que
cruzó el límite fue el agregado a nivel de proyecto, `ProjectStats.last_ingest_at`. es ahora
en `AssetOut` y, por tanto, en `BatchAssetOut`, que lo hereda. Un cliente derivando una edad.
de él se obtienen tres estados en lugar de dos: un momento, y *desconocido*, que no es ni un
momento ni cero. El encabezado de la vista por lotes es la primera persona que llama.

**`has_depth` también está en cada carga útil del activo**, lea la misma consulta que el activo (un `EXISTS`
sobre la tabla de profundidad, nunca una consulta por activo). Un cliente solicita solo el descriptor de profundidad de una imagen
cuando es cierto, por lo que una página de imágenes sin mapas de profundidad no cuesta viajes de ida y vuelta de `DEPTH_NOT_FOUND`.

**Hay dos criterios de valoración estadísticos y no coinciden a propósito.**
`GET /projects/{id}/stats` cuenta todos los activos incorporados al proyecto, sea cual sea el lote.
aterrizó en; `GET /datasets/{id}/stats` cuenta el tronco seleccionado, al que un activo llega solo por
siendo promovido de un lote completo. Un proyecto a mitad de anotación tiene activos en la primera y
ninguno en el segundo, y ambos números son verdaderos: responden "¿qué depara este proyecto?" y
"¿En qué entrenaría?", que son preguntas diferentes. Ninguna es derivable de la otra, por lo que
un cliente que muestra la página de un proyecto lee la primera y un cliente que da forma a un lanzamiento lee la segunda.

Las estadísticas del conjunto de datos también cuentan lo que una división necesita saber: `sequenced_asset_count`, los miembros
compartir un videoclip o una secuencia importada con otro miembro, que una división aleatoria puede poner en un
pliegue diferente de un vecino, y `group_labelled_asset_count`, los miembros que llevan un
`group_label`. Consulte [divisiones por secuencia](releases.md#keeping-a-sequences-neighbours-apart).

Tres reglas más pequeñas que llevan las estadísticas del proyecto: `class_count` es lo que ** versión de esquema activo
declara**, por lo que un proyecto que ha creado una ontología y no ha etiquetado nada todavía informa su
clases, mientras que `classes` enumera solo las que alguien ha usado; `annotated_pct` es **`0` para
un proyecto sin activos**, nunca `null` y nunca un error; y `last_ingest_at` es el más nuevo
`Asset.ingested_at` en el proyecto, **`null` cuando se desconoce**. Nulo significa *desconocido*, no
*nunca*: un proyecto cuyos activos son anteriores al campo se lee nulo, al igual que uno vacío, y el
dos no se distinguen deliberadamente porque nadie que llama puede actuar de manera diferente sobre ellos. un conteo
tiene un elemento de identidad honesto y una fecha no, por lo que este no está predeterminado como
forma en que es `annotated_pct`.

Una **colección** cuelga de quien la posee; un **recurso** direccionable individualmente no lo hace.
Una fuente pertenece a un proyecto, por lo que el listado y la creación se realizan bajo él, pero una fuente tiene un
id propio, y anidar `/projects/{p}/sources/{s}/ingest-jobs/{j}` colocaría cuatro segmentos
frente a un trabajo que uno ya identifica. Una versión de esquema no tiene tal identificación, razón por la cual
permanece anidado hasta el fondo.

**Los ID son UUID**, forma canónica con guiones, en la ruta. Una excepción deliberada: un **esquema
la versión es un número entero 1..N**, porque ese es el identificador que utiliza el dominio en sí: una anotación
registra `schema_version` y un lote fija uno en el momento de la aprobación. Un UUID mal formado nunca llega a un
servicio, por lo que es un **422 `VALIDATION_ERROR`** y no un 404: la solicitud no podría haber nombrado
cualquier cosa.

**Las colecciones responden con un sobre**, nunca con una matriz simple:

```json
{ "items": [ { "id": "…", "name": "road-signs", "description": null } ], "total": 1 }
```

Una matriz no puede hacer crecer un campo sin dañar a todos los clientes que lo analizaron. `total` significa
*coincide con la consulta* en lugar de *en esta página*, que es exactamente lo que permite que la paginación llegue a una
ruta sin mover la forma todo lo demás ya habló. Una colección vacía es
`{"items": [], "total": 0}` y 200, nunca 404.

**La paginación compensada es principalmente para los listados de activos** - `GET /projects/{id}/assets`,
`GET /batches/{id}/assets`, `GET /datasets/{id}/assets` y
`POST /projects/{id}/schema/blocking-assets`. Lo que tienen en común es que su tamaño es un
propiedad de cuántos fotogramas alguien ingirió en lugar de cuántas cosas alguien hizo: una
La ingesta puede llenar un lote con cincuenta mil, el tronco acumula cada lote de un proyecto.
completado, y el último de ellos es un *subconjunto* del primero: los fotogramas en forma de uno
estrechamiento, que no está limitado más que por el proyecto. Limita la *respuesta*, no
la lectura. Para estos listados, `limit` y `offset` cortan un resultado que el kernel ya ha funcionado.
vale la pena hacerlo, porque no se debe enviar un lote de cincuenta mil fotogramas a una galería de una sola vez.
cuerpo, pero no es una consulta barata y no se anuncia como tal. porque
`total` es el tamaño de toda la colección, un cliente pagina hasta que ve los elementos `total`; un
El desplazamiento más allá del final es una página vacía y 200. Cuando la lectura en sí comienza a costar, la solución es
un método de ventana en el puerto de persistencia y nada de este contrato se mueve.

Otros dos listados toman `limit` y `offset`, con un valor predeterminado de 50 y un máximo: los elementos de un
vista de curación (`GET /projects/{id}/curation-views/{name}`, como máximo 500) y las ocurrencias detrás
una selección de análisis (`GET /analytics/selections/{token}/occurrences`, como máximo 200). Analítica
consultas y página de búsqueda de similitudes mediante el cursor ([analytics](analytics.md#a-query),
[búsqueda de similitud ](quality.md#pages-and-cursors)). En otros lugares, `limit` no tiene un tamaño de página: cerca
duplica, cubre los hallazgos enumerados y, en la proyección de incrustación, los vectores muestreados. Otro
Las colecciones se responden en su totalidad y reciben localización cuando la persona que llama lo necesita.

**Las puertas son parámetros de consulta; los cuerpos llevan contenido.** Destruir datos o abandonar un proceso en ejecución
La ejecución de preetiquetado necesita `?confirm=true` y la reducción de un esquema necesita `?allow_destructive=true`. Tampoco lo es un campo corporal, por lo que recuperarse de
el 409 está reenviando la solicitud *idéntica* con un parámetro adicional. La ruta no
verifique previamente cualquiera de los dos: la bandera va al SDK y el rechazo del SDK es lo que lleva
`CONFIRMATION_REQUIRED` o `DESTRUCTIVE_SCHEMA_CHANGE`.

**Un recurso con estado declara lo que permite.** `BatchOut`, `JobOut` y `BatchAssetOut` cada uno
llevar `allowed_actions`: una lista de nombres, cerrada y publicada en la especificación como `BatchAction`,
`JobAction` y `AssetAction`.

```
GET /batches/{id}   →  { "state": "in_annotation",
                         "allowed_actions": ["complete", "repin", "delete"], … }
```

**Una capacidad que nada puede realizar se retira, no se declara.** La regla anterior es válida en ambos sentidos:
Si un cliente debe representar lo que declara el cable, el cable solo puede declarar lo que alguna superficie puede
realmente lo hago. `BatchAction.DELETE` se retiró exactamente por esa razón en el n.° 331: la regla y
el método de servicio era real, la ruta no, y regresó al n.° 376 junto con
`DELETE /batches/{id}`, su herramienta MCP y sus controles, que es la condición para el retiro
conjunto. `tests/architecture/test_capability_reachability.py` es lo que ahora lo mide: cada miembro
de `BatchAction`, `JobAction` y `AssetAction` se resuelve contra las operaciones publicadas y
las superficies CLI y MCP, calculadas a partir de enumeraciones en lugar de una lista que alguien mantiene.

**Qué *es* un recurso es una segunda declaración y no la misma pregunta.** `ConnectionOut`
lleva `capabilities` al lado de su `allowed_actions`: una acción es algo que puedes hacer **a** el
conexión y se decide por su estado, una capacidad es lo que su modelo **responde** y se decide
por las pesas. Ofrecer una herramienta necesita ambas cosas: una conexión `ready` dice que sus archivos están aquí,
no es que sean el tipo correcto de modelo, y cualquiera de las listas puede estar vacía sin que la otra lo esté.

```
GET /inference/connections/{id}  →  { "setup_state": "ready",
                                      "allowed_actions": ["download_weights", …],
                                      "capabilities": ["point_suggest"],
                                      "produces": ["bbox", "polygon"], … }
```

La fila de una conexión local también lleva `weights_cache`: cuál es el caché compartido de Hugging Face en el
El servidor conserva su instantánea fijada en este momento (`available`, `unverified`, `incomplete`, `missing`).
o `damaged`), leído en cada solicitud y nunca almacenado. Es un hecho que un cliente etiquete, no un
capacidad: `allowed_actions` no se modifica y una conexión `ready` cuyo caché no
`available` se configura nuevamente a través de `download_weights` (con `repair=true` donde es `damaged`).
Ver [inferencia](inference.md#is-it-usable-now-the-shared-cache-status).

`produces` es la tercera declaración en la misma fila: las formas en las que responde el modelo, ordenadas
por valor, vacíe exactamente cuando `capabilities` lo esté. `origin` se sienta a su lado y no es un
declaración sino un hecho sobre los pesos: `huggingface`, `custom` o `robomous`, una declaración cerrada
Vocabulario como el del tipo: establecido en la creación y derivado del tipo cuando lo hace la solicitud.
no decir.

Un `capabilities` vacío no es una negativa a actuar: el servidor juzga cada solicitud por sí solo
de cualquier manera. Sólo dice que nada puede depender todavía de esta conexión para una herramienta en particular.
porque sus pesos nunca llegaron, porque su configuración declaró un tipo de modelo sin controlador instalado
sirve, o porque es una conexión `http` que nadie ha preguntado todavía; consulte [Preguntar a un punto final
lo que responde ](inference.md#asking-an-endpoint-what-it-answers).

**Un lote dice lo que contiene.** `BatchOut.modalities` enumera las modalidades de los activos en el
lote, ordenado: `["image"]`, `["point_cloud"]`, o ambos cuando un lote mezcla imágenes y escaneos, y
vacío sólo para un lote vacío. Es un agregado para un listado completo, por lo que un cliente nombra un
activos del lote ("12 escaneos") del lote mismo en lugar de leer sus activos o adivinar
de las fuentes del proyecto. Las herramientas por lotes MCP y `visionset batch … --json` llevan lo mismo
campo.

```
GET /batches/{id}   →  { "asset_count": 12, "modalities": ["point_cloud"], … }
```

**Un cliente los renderiza; nunca los calcula. ** Volviendo a derivar las reglas de `state` y
`progress` es lo que solía hacer el navegador, y su copia se desvió al eliminar el estado por lotes
dimensión, razón por la cual se ofreció omitir un fotograma en un lote en el que el núcleo rechazó cada escritura
en. Si falta una acción que necesitas, la solución está en la proyección, nunca una segunda copia de la
regla.

Las declaraciones provienen de `kernel/domain/capabilities.py`, que lee la misma transición.
tablas y conjuntos con nombres con los que se aplican los servicios;
`tests/kernel/test_capabilities.py` conduce ambas mitades sobre un espacio de trabajo real para cada accesible
estado, por lo que los dos no pueden separarse.

Vale la pena leer precisamente dos de ellos:

- **`complete` en un lote se declara solo mientras todos los activos están en `SETTLED_PROGRESS`**, lea
  del mismo recuento que publica `progress`: la condición que `complete` de un trabajo aplica al suyo propio
  activos. Todavía puede responder 409 `BATCH_NOT_COMPLETE`: un lote se cierra solo una vez cada uno de sus trabajos
  se ha movido a `completed`, lo cual no dice el recuento. Léelo como *cada trabajo ahora puede ser
  cerrado, y luego el lote* - que es lo que hace `POST /batches/{id}/finish` en uno
  transacción, respondiendo `{ "batch": …, "jobs_completed": n }`. Un acabado rechazado no mueve ningún trabajo.
- **`annotate` en un activo por lotes es el derecho a escribir etiquetas**, no un movimiento de progreso: es
  declarado exactamente cuándo se aceptará VSPACEHOLDER9END. Un anotador decidiendo
  Si se abre en modo de edición debería leer esto en lugar de inferirlo.

Una lista vacía es normal y significa lo que dice. Cada activo de un lote `completed` declara
nada, porque no se puede escribir nada en un lote que se ha cerrado.

**Una pista se lee por sí sola y se escribe a través de un trabajo.** Listado, lectura, creación y
contar una pista que cuelga de su fuente y su identificación; todas las demás escrituras se encuentran debajo
`/jobs/{job_id}/tracks`, porque el trabajo es el actor cuyo alcance de escritura se verifica - contra
cada observación que toca la operación, no sólo la que añade. Un trabajo que no lleva
esos activos responden 409 `ASSET_NOT_IN_JOB`, no el 404 que obtiene un segmento de ruta de activos: no hay ningún activo
nombrados en el camino, y el remedio es actuar a través del trabajo que los ocupa. `GET
/tracks/{id}/status?batch_id=` se deriva de cada lectura; su `settled` es verdadero sólo cuando el
La pista tiene una observación, el lote contiene cada una (`outside` es 0) y cada una se encuentra en un lugar establecido.
activo.

**Estados.** 201 con el recurso creado en el cuerpo; 200 por una lectura o una actualización; 204 con un
cuerpo vacío para una eliminación. Y **202 cuando el trabajo aún no se ha realizado** - ver más abajo.
La única eliminación que responde 200 es `DELETE /batches/{batch_id}/assets`, que devuelve el valor del lote.
membresía. `tests/server/test_rest_contract_claims.py` compara esta convención con cada operación en la especificación.

**Se inicia una operación larga y luego se sondea.** La ingesta es la primera y la forma que establece
es el que utiliza cada operación larga posterior:

```
POST /sources/{id}/ingest-jobs   →  202 Accepted
                                    Location: /ingest-jobs/{job_id}
                                    { "id": …, "state": "pending", "processed": 0, … }

GET  /ingest-jobs/{job_id}       →  200 { "state": "running",   "processed": 12, … }
GET  /ingest-jobs/{job_id}       →  200 { "state": "completed", "batch_id": …,   … }
```

`batch_id` de una ejecución completa es nulo cuando no creó ningún lote: no se leyó nada nuevo y el lanzamiento
no se nombró ningún lote o no se leyó nada en absoluto. Consulte [ingest.md](ingest.md).

La exportación sigue la misma forma, sobre la superficie genérica agregada #328:

```
POST /releases/{id}/export?format=ultralytics   →  202 Accepted
                                            Location: /background-jobs/{job_id}

GET  /background-jobs/{job_id}           →  200 { "state": "running",   "processed": 12, … }
GET  /background-jobs/{job_id}/artifact  →  200 application/zip
```

`GET /releases/{id}/export-compatibility` responde `compatible` (lo que *esta versión* perdería) y
`consent_required` (si la exportación anterior se rechaza sin `allow_lossy=true`). Se diferencian por un
formato con pérdida sobre un lanzamiento que lleva completo cuyas etiquetas contienen una faceta que no escribe, nombrada en
`uncarried`: `compatible: true`, `consent_required: true`. La excepción son los metadatos sin entrenamiento.
La representación dice: `confidence`, `provenance` y `groups` se informan en `uncarried` pero solicita
nada, por lo que una exportación YOLO de una versión que contiene solo esas tiene `consent_required: false`. atributos,
las pistas, la calibración, los nombres de los puntos clave y la visibilidad de los vértices permanecen sujetos al consentimiento. Lea `consent_required` para decidir si desea preguntar. El campo es aditivo en el cable, al igual que
`format_notes`: oraciones sobre lo que escribe cada exportación del formato en lugar de algo que no
Retenciones de liberación, como la calibración del marcador de posición de `kitti`, que no solicita consentimiento.

`include_class` y `exclude_class` son parámetros de consulta repetibles, nunca ambos, en esta ruta.
en `POST /releases/{id}/export` y en `POST /releases/{id}/recipe-assessment`; ellos escriben solo
algunas de las clases de la versión (consulte [releases.md](releases.md#class-selection)). Una clase excluida por
La solicitud no es una pérdida: está ausente en `excluded_annotations`, no establece `consent_required` y
no necesita `allow_lossy` y el informe lo incluye como `class_selection`. Un nombre que el lanzamiento está congelado
las clases no declaran, ambos parámetros juntos, una selección que no deja clase o elimina
cada etiqueta o objetivo de equilibrio de receta en una clase eliminada es `422 INVALID_CLASS_SELECTION`, y en
la exportación se produce antes de que se cree un empleo.

`format=yolo`, el nombre anterior de `ultralytics`, todavía se acepta en esta ruta y en
`export-compatibility` para una versión: se resuelve en el mismo complemento, el trabajo
`result.format` y `format` del informe de compatibilidad leen `ultralytics` y no están en desuso
El texto aparece en cualquier parte de la respuesta. Sólo la CLI advierte, en stderr. El MCP `export_release`
La herramienta se comporta como lo hace esta ruta. Aborde la exportación mediante `target` donde pueda; el alias es un
período de gracia, no un segundo nombre.

Las dos superficies están separadas porque describen cosas diferentes. Un trabajo de ingesta sabe lo que
es *acerca de* (una fuente, un lote) y los publica como campos por los que un cliente puede navegar. un fondo
El trabajo trata sobre lo que dice su carga útil, por lo que publica `type` y `result` en su lugar. lo que ellos
compartir es la forma de progreso, deliberadamente: `processed`, `total`, `failures` y `error` significan el
Lo mismo en ambos, por lo que una barra de progreso escrita en uno deja al otro sin cambios. un
El trabajo en segundo plano que falló debido a un error declarado también lleva `error_code`: el código es el mismo
respuestas de rechazo en cuándo sucede con una solicitud y `null` donde el error fue cualquier cosa
más; bifurque en él exactamente como lo haría en `code` del cuerpo de un error, nunca en la oración.

**No existe `POST /background-jobs`.** Lo que significa trabajo pertenece al recurso del que se trata, por lo que
Cada lanzamiento se realiza en ese recurso. Una ruta genérica que tome un tipo y una carga útil sería una
superficie de código remoto con un token delante, y cada forma de carga útil se haría pública el
día en que se envió.

**202, no 201**: la fila existe, el trabajo no. La fila es lo que hace que valga la pena entregar la identificación.
atrás: se escribe y confirma antes de enviar la respuesta, por lo que la primera encuesta siempre encuentra
algo. Es también por eso que cualquier cosa que la solicitud pueda rechazar se rechaza *sincrónicamente*: un
La fuente desconocida es un 404 aquí en lugar de un 202 que apunta a un trabajo que nadie escribió y reanuda un
La ejecución de `completed` es un 409 aquí en lugar de una operación no operativa en segundo plano que el cliente no pudo distinguir.
una rehacer. Todo lo que sale mal *después* del lanzamiento se informa en el trabajo: `error` para el
una causa fatal, `failures` para el informe por elemento, porque para entonces no queda ninguna solicitud
para responder.

**Las cargas son de varias partes y la única forma de solicitud que no es JSON.** Registrar una fuente de imagen
significa enviar los bytes: una parte `files` por imagen. Un clip nunca es uno de ellos: una carga fuente
no graba vídeo. Un clip que el servidor debería decodificar va a `POST /projects/{project_id}/video-ingests`
como una parte `file` junto a `fps`, `start_seconds`, `end_seconds`, `ranges` (una lista JSON de
`{start_seconds, end_seconds, count?}`), `sample_count`, `scale`, `batch_name` y `group_label`, y responde 202 con un trabajo en segundo plano `video.ingest` (consulte
[ingesta.md](ingest.md#server-side-video-ingest)); una parte de más de 4 GiB o un cuerpo de más de 16 GiB es 413
`UPLOAD_TOO_LARGE`. `POST /video-imports/{id}/frames` toma los fotogramas JPEG
un navegador ya cortó el clip, una parte `files` cada una al lado de un campo de formulario `descriptors`
nombrando, en el mismo orden, el ordinal de la cuadrícula y las marcas de tiempo de cada parte. Esa ruta toma como máximo
32 partes por solicitud, y el analizador multiparte rechaza la 33: un 422 `VALIDATION_ERROR`
respondido antes de que la parte esté escrita en cualquier lugar, no después de que cada parte haya sido puesta en cola y contada.
La carga de una fuente tiene un límite de 16 GiB por solicitud y 4 GiB por parte, y por encima de cualquiera de ellos es 413.
`UPLOAD_TOO_LARGE` sin nada preparado. El límite de solicitud se mantiene independientemente de que el organismo declare o no una
`Content-Length`: un cuerpo fragmentado se cuenta cuando llega y se rechaza una vez que pasa el límite, por lo que
esas dos rutas nunca acumulan más que eso. El tope es por pedido y se verifica antes del
token de portador, por lo que limita una solicitud en lugar de varias simultáneas. Una negativa que viene
cierra temprano la conexión con el resto del cuerpo sin leer, por lo que algunos clientes, el navegador
`fetch` entre ellos, puede informar una conexión restablecida en lugar del 413. Las tramas se enrutan arriba
no tiene límite de bytes propio. Las piezas se colocan en cola en el disco más allá de 1 MiB y se transmiten desde
allí, para que la memoria no crezca con el archivo; debajo de las tapas, los techos son tu reverso
proxy (`client_max_body_size` en nginx) y disco libre. Los bytes cargados son
organizado bajo `<workspace>/uploads/<digest>/` y, al igual que los blobs, **nunca se eliminan**: un espacio de trabajo
crece con lo que se le ofrece, no sólo con lo que conserva. Volver a cargar archivos idénticos
bajo nombres idénticos es gratuito: va a la misma ruta y devuelve la misma fuente.

**Los bytes se transmiten y sus URL son inmutables.** Cuatro respuestas no son JSON: un activo
contenido y su miniatura, el manifiesto de una versión y el archivo de una exportación. No hay nada almacenado
completo: el almacén de blobs devuelve un identificador abierto y la respuesta lo recorre, por lo que servir un
Un fotograma de cincuenta megapíxeles no cuesta más memoria que mostrar una miniatura.

Los cuatro reciben el nombre de algo relacionado con el contenido, por lo que los cuatro llevan
`Cache-Control: public, max-age=31536000, immutable` y `ETag` que contiene el hash. eso no es
optimismo: la identidad *es* contenido en VisionSet, por lo que los bytes detrás de una de estas URL no pueden
cambiar. Un cliente que almacenó uno en caché nunca necesita revalidarlo.

Una vista previa es la excepción. La miniatura de un escaneo se dibuja desde arriba en el marco de su origen.
declara, y registrar la fuente nuevamente con otro marco (permitido mientras ninguno de sus escaneos
contiene una etiqueta 3D) lo suelta para que un relleno lo dibuje en el nuevo marco, en la misma URL. entonces un
La miniatura del escaneo se envía `Cache-Control: private, no-cache` con el hash de miniatura como `ETag`,
y una solicitud cuyo `If-None-Match` nombra `ETag` se responde `304` sin cuerpo. un escaneo
`points` se envían de la misma manera, con un `ETag` nombrando el hash del contenido, el presupuesto y la compilación,
y se responde `304` antes de leer el escaneo.

Las dos rutas de activos toman un **ID de activo**, no un hash de contenido, y el problema que los solicitó.
dijo hachís. Un hash nombra bytes y no dice nada sobre lo que son, por lo que una ruta codificada en uno
solo pudo responder `application/octet-stream`, que una galería no puede colocar en `<img>`.
Resolver un hash en su activo solucionaría eso y necesita consultar el puerto de persistencia
deliberadamente no tiene: toda su superficie es un filtro `parent_id`, por lo que *no hay lenguaje de consulta
gotea en el puerto*. Ampliarlo para una ruta de descarga sería mover la cola al perro, por lo que el
hash se envía como `ETag`, que es donde estaba haciendo el trabajo real de todos modos.

`Content-Type` en la ruta del contenido es lo que la ingesta realmente probó. Un activo escrito
antes de que la canalización registrara un formato se sirve como `application/octet-stream`, porque inventar
Sería peor que admitirlo. Una miniatura siempre es `image/jpeg`. Un activo sin
la vista previa almacenada en caché es `404 THUMBNAIL_NOT_CACHED` en lugar de un éxito vacío: una vista previa es un caché
y leer uno nunca genera uno, por lo que el remedio es un relleno y el código lo dice:
`POST /projects/{id}/thumbnail-backfill-jobs` pone en cola uno como trabajo en segundo plano (202, `Location` nombra el
trabajo), y se une al pase ya activo para ese proyecto en lugar de comenzar un segundo.

**Los cuerpos de solicitud prohíben campos desconocidos.** Una clave mal escrita es 422 `VALIDATION_ERROR`, nunca una
ignoré uno en silencio: un error tipográfico que parecía funcionar es peor que un rechazo.

`PATCH /projects/{id}` actualiza `name`, `description` o ambos en una sola operación.
Los campos omitidos o nulos mantienen sus valores actuales. Una descripción vacía lo aclara. Ver
[Projects](projects.md) para ver cómo un cambio de nombre también actualiza el nombre del conjunto de datos.

**Las formas de respuesta son modelos de alambre, no modelos de dominio.** Viven en `server/models.py` (las de inferencia en `server/inference_models.py`) y son
escrito campo por campo, por lo que un campo llega a un cliente porque alguien lo publicó y nunca
porque alguien lo agregó a una entidad.

`GET /settings` informa la versión de VisionSet del proceso del servidor, el estado de seguimiento de MLflow y
configuración del ejecutor del trabajo. Requiere autenticación y devuelve diagnósticos de solo lectura. Ver
[Leyendo el estado de seguimiento ](tracking.md#reading-the-status).

`GET /home` compone la página principal del espacio de trabajo: los totales de cada proyecto, el lote
para continuar, lo que está esperando y un feed derivado de marcas de tiempo que ya existen. se necesita
no tiene parámetros de ruta, no tiene verbo excepto `GET` y lleva **no `allowed_actions`**: no hay nada
aquí para actuar, solo filas que apuntan a recursos que declaran sus propias capacidades. existe
porque la página a la que responde plantea cuatro preguntas que abarcan cada proyecto, y responderlas
como recursos separados sería una solicitud por proyecto por pregunta.

**`resume` declara su propio tipo, y ese es el campo que se debe leer primero.** `annotate` significa
`next_asset_id` es un marco que nadie ha etiquetado, `review` significa que está esperando un revisor y
`open` significa que el lote se liquida en su totalidad y `next_asset_id` es nulo, por lo que la persona que llama abre el
lote en lugar del editor. Los tres están en orden de prioridad y el orden se resuelve aquí:
es un juicio sobre lo que alguien debería hacer a continuación, más que un hecho, el resto de la respuesta
reformula, y un cliente que lo resolviera nuevamente desde los otros campos se quedaría con un segundo
copia de una regla que puede desviarse. Contraste el estado de primera ejecución, que deliberadamente *no* es un campo
porque `totals.projects` ya lo responde.

Los lotes se clasifican según la última vez que alguien los trabajó: la única marca de tiempo de fecha de trabajo en el
formato de almacenamiento. Los que nadie ha trabajado desde que se convirtieron en el último rango registrable, ordenados entre
ellos mismos por qué tan avanzados están, que es cada lote en un espacio de trabajo creado antes de la
El sello existió: se añadió sin relleno, porque un momento que nunca fue registrado no puede ser
reconstruido. Un espacio de trabajo así se comporta como antes y converge tan pronto como alguien lo utiliza.

Un campo más es honesto acerca de un límite que el formato de almacenamiento aún impone, y un cliente debería
presentarlo como se describe en lugar de como podría desearse. Una entrada de actividad `ingest` es la más nueva
llegada de activos a un proyecto en lugar de finalizar una ejecución, porque un trabajo de ingesta no registra tiempos.

## Dónde vive la interfaz de usuario

La aplicación compilada se monta en **`/app`** ​​y `/` redirige a ella. Se inicia `visionset server`
ambas mitades con una sola orden; consulte [cli.md](cli.md#visionset-server).

**La API es propietaria de la raíz y es por eso que la aplicación no.** `/projects/{project_id}` es un envío
ruta, por lo que una aplicación servida desde `/` nunca podría reclamar `/projects/abc` como uno de los suyos *propios*
rutas del cliente: la ruta API coincide primero y responde 404 `PROJECT_NOT_FOUND`. eso no es
algo que un hito posterior puede mejorar; es la consecuencia de una API sin prefijo. El prefijo cuesta
una línea `base` en `frontend/app/vite.config.ts` hoy y una migración de URL pública si se deja más tarde.

**Tampoco está en `openapi.json`, deliberadamente.** Un montaje estático no es una operación y `/` es
declarado `include_in_schema=False`. La especificación es el contrato *REST*; donde un navegador encuentra HTML es
No forma parte de él, y mantenerlo fuera también es lo que mantiene quietos a la puerta de deriva y al cliente generado.
a través de un cambio en la forma en que se sirve la interfaz de usuario.

**Nada sobre el montaje cambia las respuestas de la API.** Un comodín a nivel raíz lo habría hecho.
coincide con cada ruta, por lo que supera la coincidencia *parcial* que produce un 405, y oculta cualquier ruta
registrado después de crear la aplicación. `POST /health` sigue siendo 405 `METHOD_NOT_ALLOWED` y un
La ruta desconocida debajo del prefijo sigue siendo un 404 en el cuerpo del error a continuación.

**El respaldo de vínculo profundo, desde el n.º 58.** Una ruta de cliente como `/app/projects/abc` se resuelve mediante el
enrutador en el navegador, pero una *recarga* en él es una solicitud real de una ruta sin respaldo de archivos, por lo que sin
un respaldo, actualizando cualquier página pero el índice es 404, al igual que todos los marcadores. El índice es ahora
sirvió para un 404 bajo tres condiciones, y cada una mantiene algo vivo:

| condición | lo que protege |
| --- | --- |
| la ruta está en `/app/` | un `/projects/nope` desconocido sigue siendo el 404 de la API: el mismo argumento que colocó el paquete en `/app` |
| el método es `GET` | un `POST` a una ruta de cliente no es una carga de página |
| `Accept` contiene `text/html` | httpx y todos los demás clientes API envían `*/*`, por lo que **el JSON 404 siguiente no se modifica** |

Esa prueba de subcadena es la razón por la que no fue necesario cambiar ninguna otra prueba en `tests/server` cuando llegó el respaldo:
un cliente API nunca pretende ser un navegador. La respuesta es **200**, no 404 con un cuerpo: una página.
que se reproduzca correctamente no debe pretender que falta.

Se instala reemplazando el controlador `HTTPException` y pasando al normal, no
como middleware: `@app.middleware("http")` envuelve la aplicación en `BaseHTTPMiddleware`, que almacena en búfer
un `StreamingResponse` y cuatro rutas de flujo. Y está codificado en `HTTPException` de **Starlette**,
no es la subclase de FastAPI: el enrutador genera la clase Starlette para una ruta desconocida y `StaticFiles`
lo genera por un archivo faltante, por lo que al teclear la subclase hace que el código muerto de reserva exactamente para el
dos cosas que producen el 404 para el que existe.

Una instalación sin el paquete - una verificación del código fuente que nadie incorporó, o `pip install git+...` -
lo dice en lugar de responder un 404 anónimo. El servidor registra una advertencia al inicio y `/`,
`/app/` y cada ruta debajo de él responde **404** con el motivo y la solución (instale la versión
rueda, o crear uno con `bash scripts/build_dist.sh`): una página HTML corta para un navegador, la habitual
Cuerpo de error `NOT_FOUND` con esa oración como `message` para cualquier otro cliente. La API y `/docs`
no se ven afectados.

## El cuerpo del error

Cada error (un rechazo de dominio, una ruta faltante, una carga útil mal formada, un error no controlado)
llega como una forma, declarada en la especificación como `ErrorBody`:

```json
{
  "code": "BATCH_NOT_IN_ANNOTATION",
  "message": "batch 3f2a… is approved, not in_annotation",
  "detail": null
}
```

| Campo | |
| --- | --- |
| `code` | Estable y legible por máquina. **Esto es en lo que se ramifica un cliente.** |
| `message` | Una sentencia para un humano. La redacción no forma parte del contrato y puede cambiar. |
| `detail` | Estructura extra o ausente. Su forma depende de `code`: no es uniforme. |

### Rama en `code`, no en el estado

Los estados son toscos por diseño y dos errores compartiendo uno es normal. El caso que hace esto
concreto: `DESTRUCTIVE_SCHEMA_CHANGE` y `SCHEMA_CHANGE_WOULD_ORPHAN` son **ambos 409**. el
El primero se puede volver a intentar: vuelva a enviarlo con `allow_destructive=true` y tendrá éxito. El segundo no tiene
anular en absoluto, porque las anotaciones ya dependen de lo que eliminaría el cambio. un cliente
que vio 409 y volvió a intentarlo con la bandera se repetiría para siempre contra el segundo. el núcleo
su propia jerarquía de errores está construida para evitar exactamente ese bucle; a través de HTTP, `code` es el único
cosa que lleva esa distinción.

## ¿Qué decide el estado?

Tres reglas, no una por error.

**404: la persona que llama nombró algo que no está allí.** Un proyecto, lote, trabajo, activo, fuente,
conjunto de datos, anotación o publicación que nunca se creó, se eliminó o pertenece a otro
espacio de trabajo. Las referencias entre ámbitos se leen como *faltantes*, nunca como *prohibidas*: un activo en otro
El proyecto es 404, no 403. `NO_SPLIT_RECIPE` también está aquí: una versión publicada sin un
La receta no tiene un subrecurso dividido y nunca lo tendrá, porque una versión es inmutable.

Un estado cubre más de una situación, que es el motivo principal para bifurcarse en `code`:
`GET /projects/{id}/schema` responde 404 `PROJECT_NOT_FOUND` cuando el proyecto es desconocido y 404
`SCHEMA_NOT_FOUND` cuando el proyecto es real y simplemente aún no tiene esquema. Sólo el código separa
"no nombraste nada" de "no hay nada que nombrar".

**409 - la solicitud está bien formada; el estado del recurso lo rechaza.** El remedio es cambiar
ese estado y vuelva a enviar la solicitud idéntica: terminar los trabajos pendientes, aprobar el lote,
promover algo en el conjunto de datos, pase `confirm=true`. Las colisiones de nombres y etiquetas están aquí, al igual que
`UNSERIALIZABLE_MANIFEST` y `RELEASE_CONTENT_WOULD_VIOLATE_SCHEMA`: el cuerpo de la solicitud está bien
y el defecto está en el contenido almacenado, así que concilie las anotaciones y publíquelo nuevamente.

**422 - la carga útil en sí es incorrecta.** Un nombre en blanco, `name` de una fuente cargada, una importación de video
cadenas o `batch_name` o `group_label` de una ejecución de ingesta de más de 255 caracteres, un esquema que declara dos clases con una
name, una anotación que nombra una clase que la versión fijada del lote no tiene. Fallos de los medios
también están aquí: `UNSUPPORTED_MEDIA` y `CORRUPT_MEDIA` describen bytes que no pueden convertirse en un
activo: un archivo en el disco al que señaló el operador o un cuadro de importación de vídeo que publicó un cliente. ellos son
deliberadamente *no* 415 - 415 se trata del propio `Content-Type` de la solicitud, y estos se generan
después de que el servidor haya examinado los bytes.

**413: la carga es mayor de lo que puede contener una solicitud.** Exactamente un error: `UPLOAD_TOO_LARGE`,
de las dos rutas de carga de origen cuando un cuerpo supera los 16 GiB o una parte supera los 4 GiB. los bytes
nunca fueron examinados y la solución es enviar menos archivos o más pequeños por solicitud.

**503: transitorio y la espera ayuda.** Exactamente un error: `WORKSPACE_BUSY`. Vea abajo.

**500 - nada que la persona que llama pueda hacer.** Un espacio de trabajo corrupto o ilegible, un disco lleno o una escritura rechazada (`WORKSPACE_DISK_FULL`, `WORKSPACE_NOT_WRITABLE`: el operador actúa, no la persona que llama), una restricción de almacenamiento no
servicio verificado previamente o un error.

### Las dos formas de 422

Se puede llegar a ambos en la misma ruta y se diferencian en `detail`:

- **`VALIDATION_ERROR`**: la solicitud falló en la validación de Pydantic antes de que se ejecutara cualquier servicio.
  `detail.errors` incluye la propia lista de problemas por campo de Pydantic.
- **Un rechazo de dominio** (`INVALID_NAME`, `INVALID_SCHEMA`, `LABEL_CLASS_NOT_IN_SCHEMA`, ...) - el
  Se analizó la carga útil y una regla del núcleo la rechazó. `detail` suele ser `null`.

La mayoría de las entradas con formato incorrecto llegan como la primera: un `LabelClass` que no se puede construir nunca
llega a un servicio para ser rechazado por uno. La dirección de exportación es una más del primer tipo:
`POST /releases/{id}/export`, `GET /releases/{id}/export-compatibility` y
`POST /releases/{id}/recipe-assessment` toma exactamente uno de `target` y `format`, y ambos o ninguno es un 422 `VALIDATION_ERROR` cuyo único error tiene
`loc: ["query"]`, `msg: "give exactly one of target and format"` y `input` haciendo eco de los dos
valores tal como se envían.

Un rechazo de una **escritura masiva** lleva `detail.index`: la posición en la matriz que envió
el elemento que lo causó:

```json
{ "code": "LABEL_CLASS_NOT_IN_SCHEMA", "message": "class 'ghost' is not in schema version 1, …",
  "detail": { "index": 2 } }
```

Las escrituras masivas son de todo o nada, por lo que *no se almacenó nada* y el código por sí solo no puede decir cuál de
cuarenta anotaciones lo decían en serio. `message` es el motivo; el índice es el identificador. parece
sólo cuando significa algo: un rechazo sobre la llamada en lugar de sobre un tema (un asunto cerrado).
lote, un trabajo desconocido) no tiene índice ni `detail`.

## El contrato 5xx

Un cuerpo 5xx lleva un **`incident_id`** en `detail`, y su `message` es un genérico fijo
frase. El mensaje real y el rastreo van al registro del servidor con la misma identificación, por lo que un operador
greps una cadena, y el cuerpo de una respuesta nunca se convierte en un canal para rutas del sistema de archivos, texto SQL o
un seguimiento de la pila.

Dieciocho errores optan por no participar y exponen su mensaje real, cada uno porque ese mensaje *es* el remedio:

| Código | Por qué se publica el mensaje |
| --- | --- |
| `WORKSPACE_BUSY` | Nombra la disputa; y el punto es que un reintento funciona. |
| `WORKSPACE_FORMAT_TOO_NEW` | Dice cuál de las dos cosas sucedió: lo escribió un VisionSet posterior o uno que numeró sus generaciones de manera diferente, y solo una de ellas tiene una solución. |
| `WORKSPACE_SCHEMA_MISMATCH` | Nombra lo que le falta al esquema: la tabla y la columna que falta en un espacio de trabajo con el sello actual, o la migración que encontró que faltaba una en uno anterior. Para un espacio de trabajo 0.0.1b1 o 0.0.1b2, enumera las tablas y columnas que escribieron esas compilaciones que faltan y las que no se llevarían, o lo que una conversión no pudo llevar intacta. Una actualización rechazada también indica que el archivo no se migró. Opaco, este es un 500 sin causa en una ruta sin conexión a ella, y la respuesta solo está en el registro del servidor. |
| `WORKSPACE_DISK_FULL` | El disco que contiene el espacio de trabajo está lleno y el mensaje es la solución: libere espacio y luego repita. Un 500 en lugar de un 507 o un 503: se tendría que documentar un nuevo estado en cada ruta, y 503 es solo de `WORKSPACE_BUSY`. Nombra lo que se estaba escribiendo y nunca un camino. |
| `WORKSPACE_NOT_WRITABLE` | El sistema operativo rechazó una escritura (un error de permiso o un sistema de archivos de solo lectura). Nombra la parte del área de trabajo que se negó (base de datos, almacén de blobs, exportaciones o cargas) y nunca una ruta. |
| `LOCAL_INFERENCE_UNAVAILABLE` | Lleva el `pip install` que restaura el tiempo de ejecución de inferencia, que es una dependencia predeterminada. |
| `UNSUPPORTED_PLATFORM` | No se publica ningún tiempo de ejecución de inferencia para este sistema operativo, arquitectura o Python, por lo que la instalación no cambia nada. Nombra la plataforma y dónde se ejecuta la inferencia local. |
| `UNSUPPORTED_RUNTIME_VERSION` | La antorcha instalada y los transformadores no son una combinación compatible. Nombra las versiones encontradas y las esperadas. |
| `INFERENCE_DEVICE_UNAVAILABLE` | La conexión solicita un dispositivo que esta máquina no tiene. Nombra el dispositivo y los que tiene; no hay un respaldo silencioso de la CPU. |
| `BROKEN_RUNTIME_DEPENDENCY` | Falta un paquete de tiempo de ejecución junto a los demás, no se puede importar o tiene una versión incompatible. Nombralo y el comando de reinstalación. |
| `INFERENCE_SECURITY_RESTRICTED` | El tiempo de ejecución instalado está por debajo del nivel de seguridad (antorcha anterior a 2.10, antorcha 2.14.x o transformadores anteriores a 5.17), por lo que no se ejecuta ningún modelo (incluido el último tiempo de ejecución de Intel Mac) o la revisión del modelo no publica pesos de tensores de seguridad (`details.reason` es `safetensors_required`; no se descarga nada). Nombra la plataforma y las alternativas: una Apple Silicon Mac, una PC CUDA, una conexión http o el modelo en el navegador. |
| `TRACKING_UNAVAILABLE` | El seguimiento se activó y no se puede ejecutar aquí: nombra la variable a configurar o el extra a instalar. Nunca lleva el URI de seguimiento configurado. |
| `INFERENCE_CONNECTION_NOT_RUNNABLE` | Dice cuál de las dos cosas no se puede ejecutar nada instalado aquí: un controlador registrado que no está instalado o una familia de modelos (declarada por la configuración o por el punto final) que no sirve ningún controlador instalado, y enumera lo que está instalado en su lugar. Un hecho sobre la instalación más que sobre la solicitud, y que cambia cuando se instala un controlador. |
| `INFERENCE_OUT_OF_MEMORY` | Nombra qué memoria se agotó (la del dispositivo o la de la máquina) y las formas de eliminarla, que no son las mismas: un dispositivo lleno se puede responder moviendo la conexión a la CPU, y una máquina llena solo empeora con ello. Ninguna frase genérica puede contener eso. |
| `INFERENCE_ENDPOINT_UNAVAILABLE` | Nombra el punto final al que apunta una conexión `http` y lo que hizo (inalcanzable, tiempo de espera agotado, mal estado o un cuerpo fuera del contrato), que es el remedio completo: mire el punto final, no esta conexión o esta máquina. |
| `PREPROCESSING_DRIVER_NOT_FOUND` | Nombra el tipo de paso de la receta al que no se aplica ningún controlador instalado y enumera los tipos que están instalados. Un hecho sobre la instalación más que sobre la solicitud: la gramática de la receta admite solo los tipos para los que esta distribución envía controladores, por lo que llegar a ella significa que falta un complemento con el que se creó la compilación. |
| `VIDEO_DECODER_UNAVAILABLE` | Una ingesta de vídeo del lado del servidor necesita un descodificador del sistema que no se puede utilizar aquí. Nombra lo que falta, cómo instalarlo y la variable que apunta a una copia fuera de `PATH`. |

Un 5xx **mapeado** mantiene su propio código (`WORKSPACE_CORRUPT`, `CONSTRAINT_VIOLATED`). Una excepción no
la regla cubre - un error - obtiene `INTERNAL_ERROR`. Esa diferencia es cómo se diferencian los dos en un
iniciar sesión sin leer el mensaje.

`LOCAL_INFERENCE_UNAVAILABLE` es 500 en lugar de 503 a propósito: 503 promete que esperar
ayuda, y ningún reintento reinstalará el tiempo de ejecución que nombra. Los rechazos del tiempo de ejecución (`UNSUPPORTED_PLATFORM`, `UNSUPPORTED_RUNTIME_VERSION`, `INFERENCE_DEVICE_UNAVAILABLE`, `BROKEN_RUNTIME_DEPENDENCY`, `INFERENCE_SECURITY_RESTRICTED`) son 500 por la misma razón: describen la máquina y volver a intentarlo no cambia nada.

## Reintentando

| Código | Estado | Cómo volver a intentarlo |
| --- | --- | --- |
| `WORKSPACE_BUSY` | 503 | Esperar. La respuesta lleva `Retry-After`, actualmente **5 segundos** - coincide con el tiempo de espera de ocupación de la tienda, porque un cliente que recibe esto *ya* ha esperado tanto tiempo perdiendo ante otro escritor, y una pista más corta apuntaría a una tormenta de reintentos en la contención que se informa. |
| `SCHEMA_VERSION_CONFLICT` | 409 | Inmediatamente. Dos escritores calcularon la misma versión siguiente y ésta perdió; un reintento vuelve a leer el máximo y aterriza en el siguiente. No `Retry-After`, porque no hay nada que esperar. |
| `STALE_WRITE` | 409 | Inmediatamente, **después de releer**. Alguien movió el objeto entre su lectura y su escritura, por lo que el reintento no es la solicitud idéntica: es la solicitud que habría enviado si hubiera visto el estado de los nombres de los mensajes. De todos modos, no hay deliberadamente ninguna bandera que escriba: esa es la actualización perdida que esta negativa existe para evitar. |
| `DESTRUCTIVE_SCHEMA_CHANGE` | 409 | Con `allow_destructive=true`, si lo que quería decir es reducir el contrato. |
| `CONFIRMATION_REQUIRED` | 409 | Con `confirm=true`, después de preguntar quién está destruyendo los datos o abandonando la ejecución. |
| `LOSSY_EXPORT_NOT_CONSENTED` | 409 | Con `allow_lossy=true`, si lo que desea es una copia incompleta. Una tercera palabra de puerta junto a las dos anteriores, porque protege una tercera cosa: no destruir datos ni limitar un contrato, sino emitir una copia que deja el original intacto. |

Nada más se puede volver a intentar tal como está. Tenga en cuenta que cuatro de estos cinco son 409 y uno de los 409 en
la tabla anterior, `SCHEMA_CHANGE_WOULD_ORPHAN`, no se puede volver a intentar en absoluto, lo cual es todo
argumento para bifurcarse en `code`.

## La tabla completa

| Estado | Códigos |
| --- | --- |
| **401** | `UNAUTHORIZED` — con un desafío `WWW-Authenticate: Bearer` |
| **404** | `PROJECT_NOT_FOUND` · `SCHEMA_NOT_FOUND` · `SCHEMA_DRAFT_NOT_FOUND` · `BATCH_NOT_FOUND` · `JOB_NOT_FOUND` · `INGEST_JOB_NOT_FOUND` · `VIDEO_IMPORT_NOT_FOUND` · `BACKGROUND_JOB_NOT_FOUND` · `ASSET_NOT_FOUND` · `SOURCE_NOT_FOUND` · `DATASET_NOT_FOUND` · `ANNOTATION_NOT_FOUND` · `RELEASE_NOT_FOUND` · `TOKEN_NOT_FOUND` · `INFERENCE_CONNECTION_NOT_FOUND` · `ASSET_NOT_IN_JOB` · `ASSET_NOT_IN_DATASET` · `NO_SPLIT_RECIPE` · `EXPORT_FORMAT_NOT_FOUND` · `EXPORT_TARGET_NOT_FOUND` · `IMPORT_FORMAT_NOT_FOUND` · `THUMBNAIL_NOT_CACHED` · `PREPROCESSING_RECIPE_NOT_FOUND` · `TRACK_NOT_FOUND` · `FRAME_OCCURRENCE_NOT_FOUND` · `OBSERVATION_NOT_FOUND` · `NOT_FOUND` (no existe tal ruta) · `DEPTH_NOT_FOUND` · `EMBEDDING_NOT_FOUND` · `CURATION_VIEW_NOT_FOUND` · `CURATION_ITEM_NOT_FOUND` |
| **405** | `METHOD_NOT_ALLOWED` |
| **409** | `PROJECT_NAME_TAKEN` · `RELEASE_TAG_TAKEN` · `TOKEN_NAME_TAKEN` · `INFERENCE_CONNECTION_NAME_TAKEN` · `PREPROCESSING_RECIPE_NAME_TAKEN` · `WORKSPACE_ALREADY_EXISTS` · `WORKSPACE_NOT_EMPTY` · `SCHEMA_VERSION_CONFLICT` · `INVALID_TRANSITION` · `STALE_WRITE` · `PROPOSAL_STALE` · `TRACK_PROPOSALS_NOT_READY` · `VIDEO_IMPORT_NOT_OPEN` · `VIDEO_IMPORT_INCOMPLETE` · `FRAME_CONTENT_CONFLICT` · `TOO_MANY_OPEN_VIDEO_IMPORTS` · `BATCH_NOT_EDITABLE` · `BATCH_IMMUTABLE` · `BATCH_NOT_IN_ANNOTATION` · `ASSET_NOT_WRITABLE` · `JOB_FINISHED` · `PRE_LABEL_RUN_CONFLICT` · `PRE_LABEL_RUN_FAILED` · `PRE_LABEL_INPUTS_STALE` · `PRE_LABEL_RUN_STALE` · `PRE_LABEL_RUN_OWNER_ALIVE` · `PRE_LABEL_RUN_SUPERSEDED` · `BATCH_NOT_COMPLETE` · `JOB_NOT_COMPLETE` · `EMPTY_BATCH` · `EMPTY_RELEASE` · `SEQUENCE_SPLIT_REFUSED` · `RELEASE_CONTENT_WOULD_VIOLATE_SCHEMA` · `RELEASE_HAS_UNREVIEWED_WORK` · `RELEASE_HAS_DELETED_LABELS` · `CONFIRMATION_REQUIRED` · `DESTRUCTIVE_SCHEMA_CHANGE` · `SCHEMA_CHANGE_WOULD_ORPHAN` · `SCHEMA_HAS_NO_DETECTABLE_CLASS` · `KEYPOINT_SKELETON_MISMATCH` · `UNSERIALIZABLE_MANIFEST` · `LOSSY_EXPORT_NOT_CONSENTED` · `IMPORT_NOT_CONSENTED` · `EXPORT_SOURCE_UNREADABLE` · `EXPORT_BUDGET_EXCEEDED` · `EXPORT_DESTINATION_NOT_EMPTY` · `BACKUP_VERIFICATION_FAILED` · `WORKSPACE_RECOVERY_NOT_NEEDED` · `INFERENCE_CONNECTION_NOT_DOWNLOADABLE` · `INFERENCE_CONNECTION_NOT_CHECKABLE` · `INFERENCE_CONNECTION_NOT_TESTABLE` · `INFERENCE_CONNECTION_MODEL_FIXED` · `WEIGHTS_DAMAGED` · `WEIGHTS_INCOMPLETE` · `WEIGHTS_UNVERIFIABLE` · `INFERENCE_CONNECTION_NOT_SET_UP` · `AUGMENTATION_REQUIRES_SPLIT` · `AUGMENTATION_DONORS_INSUFFICIENT` · `AUGMENTATION_TRACKS_UNSUPPORTED` · `PREPROCESSING_STEP_UNSUPPORTED_GEOMETRY` · `AUGMENTATION_INCOMPATIBLE` · `CALIBRATION_IN_USE` · `CALIBRATION_MISSING` · `CALIBRATION_NOT_APPLICABLE` · `TRACK_EXTERNAL_ID_TAKEN` · `TRACK_CLASS_MISMATCH` · `KEYFRAME_CLASS_MISMATCH` · `NEGATIVE_EXAMPLE_CONTRADICTED` · `CLASS_EXAMPLE_BANK_FULL` · `EXAMPLE_BANK_STALE` · `EXAMPLE_NOT_ELIGIBLE` · `EXAMPLE_MODEL_MISMATCH` · `EXAMPLE_BANK_NOT_EMBEDDED` · `TRACK_GEOMETRY_MISMATCH` · `KEYFRAMES_NOT_INTERPOLABLE` · `OCCURRENCE_ALREADY_OBSERVED` · `ANNOTATION_ALREADY_OBSERVED` · `ASSET_NOT_JUDGED` · `TRACK_SPLIT_EMPTY` · `DEPTH_NOT_APPLICABLE` · `DEPTH_WOULD_REPLACE_SUPPLIED` · `ANALYTICS_SELECTION_STALE` · `DISCOVERY_SCOPE_NOT_READY` · `DISCOVERY_SCOPE_STALE` · `PIPELINE_REVISION_MISMATCH` · `CURATION_VIEW_NAME_TAKEN` · `CURATION_VIEW_FROZEN` · `NOTHING_TO_CORRECT` |
| **413** | `UPLOAD_TOO_LARGE` |
| **422** | `VALIDATION_ERROR` · `EXPORT_DESTINATION_REFUSED` · `BACKUP_DESTINATION_REFUSED` · `RESTORE_DESTINATION_REFUSED` · `EXPORT_REPORT_UNREADABLE` · `EXPORT_REPORT_VERSION_UNSUPPORTED` · `IMPORT_SOURCE_UNREADABLE` · `ASSET_NOT_IN_BATCH` · `FRAME_ORDINAL_OUT_OF_RANGE` · `FRAME_TIMESTAMP_OFF_GRID` · `VIDEO_IMPORT_TOO_LARGE` · `ANNOTATION_NOT_FROM_MODEL` · `INVALID_NAME` · `MODEL_NOT_FOUND` · `INFERENCE_CONNECTION_INVALID` · `INVALID_SCHEMA` · `UNSUPPORTED_GEOMETRY` · `INVALID_ANNOTATION` · `LABEL_CLASS_NOT_IN_SCHEMA` · `DISALLOWED_GEOMETRY` · `KEYPOINT_COUNT_MISMATCH` · `ANNOTATION_GEOMETRY_OUT_OF_BOUNDS` · `DUPLICATE_CLASSIFICATION_TAG` · `MISSING_REQUIRED_ATTRIBUTE` · `UNKNOWN_ATTRIBUTE` · `INVALID_ATTRIBUTE_VALUE` · `INVALID_PARTITION` · `INVALID_CLASS_SELECTION` · `INVALID_IMAGE_SIGNAL_THRESHOLDS` · `INVALID_OUTLIER_PARAMETERS` · `INVALID_REPRESENTATIVENESS_PARAMETERS` · `INVALID_PROJECTION_PARAMETERS` · `INVALID_SUBSET_PARAMETERS` · `INVALID_SUSPICION_THRESHOLDS` · `INVALID_MISSING_THRESHOLDS` · `INVALID_REVIEW_QUEUE_PARAMETERS` · `UNKNOWN_JOB_TYPE` · `MEDIA_ERROR` · `UNSUPPORTED_MEDIA` · `CORRUPT_MEDIA` · `VIDEO_NOT_DECODABLE` · `VIDEO_DECODE_FAILED` · `UNSUPPORTED_PROMPT` · `PROMPT_POINT_OUT_OF_BOUNDS` · `GEOMETRY_NOT_PRODUCED` · `INVALID_CONFIDENCE_FLOOR` · `UNSUPPORTED_TASK` · `PROPOSAL_MISMATCH` · `AUGMENTATION_PREVIEW_UNSUPPORTED` · `TRACKING_MODE_UNSUPPORTED` · `INVALID_SEQUENCE_RANGE` · `INVALID_PRE_LABEL_RANGE` · `SEQUENCE_SESSION_UNSUPPORTED` · `INVALID_SEQUENCE_REQUEST` · `SEQUENCE_LIMIT_EXCEEDED` · `PIPELINE_CONNECTION_REUSED` · `INVALID_PIPELINE` · `PIPELINE_STAGE_UNSUPPORTED` · `CALIBRATION_RESOLUTION_MISMATCH` · `SOURCE_NOT_SEQUENCE` · `TRACK_SOURCE_MISMATCH` · `KEYFRAME_SOURCE_MISMATCH` · `ANNOTATION_NOT_AT_OCCURRENCE` · `TRACK_MERGE_WITH_ITSELF` · `DEPTH_RESOLUTION_MISMATCH` · `DEPTH_MAP_INVALID` · `EMBEDDING_INVALID` · `TEXT_QUERY_INVALID` · `TEXT_ENCODER_UNSUPPORTED` · `SUGGESTION_CANDIDATES_EXCEEDED` · `ANALYTICS_SCOPE_UNSUPPORTED` · `ANALYTICS_TOKEN_INVALID` · `EMPTY_DISCOVERY_SCOPE` · `ANALYTICS_COMPARISON_REFUSED` · `CURATION_VIEW_SPEC_INVALID` |
| **502** | `INFERENCE_ENDPOINT_UNAVAILABLE` |
| **503** | `WORKSPACE_BUSY` |
| **500** | `WORKSPACE_CORRUPT` · `NOT_A_WORKSPACE` · `WORKSPACE_FORMAT_TOO_NEW` · `WORKSPACE_DISK_FULL` · `WORKSPACE_NOT_WRITABLE` · `WORKSPACE_SCHEMA_MISMATCH` · `ENTITY_NOT_FOUND` · `ENTITY_ALREADY_EXISTS` · `CONSTRAINT_VIOLATED` · `LOCAL_INFERENCE_UNAVAILABLE` · `UNSUPPORTED_PLATFORM` · `UNSUPPORTED_RUNTIME_VERSION` · `INFERENCE_DEVICE_UNAVAILABLE` · `BROKEN_RUNTIME_DEPENDENCY` · `INFERENCE_SECURITY_RESTRICTED` · `TRACKING_UNAVAILABLE` · `INFERENCE_CONNECTION_NOT_RUNNABLE` · `INFERENCE_OUT_OF_MEMORY` · `SEGMENTER_ANSWER_MISALIGNED` · `SEQUENCE_ANSWER_MISALIGNED` · `POSE_ANSWER_MISALIGNED` · `EXPORT_TARGET_CONFLICT` · `EXPORT_BUDGET_INVALID` · `INVALID_EXPORT_TARGET` · `PREPROCESSING_DRIVER_NOT_FOUND` · `VIDEO_DECODER_UNAVAILABLE` · `INTERNAL_ERROR` |

Todas las filas excepto `VALIDATION_ERROR`, `NOT_FOUND`, `METHOD_NOT_ALLOWED`, `UNAUTHORIZED` y
`INTERNAL_ERROR` (los cinco que levantan el marco y la guardia de autenticación) provienen de `ERROR_RULES`
en `server/errors.py`, que `tests/server/test_errors.py` mantiene en correspondencia exacta con
`kernel/errors.py`. Un nuevo error del kernel hace fallar esa suite hasta que alguien lo asigna. El código en sí es
del kernel, de `ERROR_CODES` en `kernel/error_codes.py`, por lo que el rechazo de `--json` de la CLI y el
El sobre de error de MCP lleva el mismo código y `detail` por el mismo rechazo.

**Esa misma suite lee esta tabla.** Analiza las filas anteriores y las mantiene en `ERROR_RULES`
en ambas direcciones: un código que se envía sin una fila aquí falla, al igual que una fila que nombra un código
que ya no existe o que se encuentra en un estado incorrecto. La mesa es un espejo y un desenfrenado.
Deriva del espejo: este tenía diecinueve códigos de retraso antes de que alguien se diera cuenta (#524).

`CORRUPT_MEDIA` y `UNSUPPORTED_MEDIA` transportan `detail.reason`. El *nombre* del archivo es deliberadamente
ausente tanto en el detalle como en el mensaje: en la ruta de ingesta es una ruta absoluta dentro de un
directorio al que apunta el operador, no el cliente.

`AUGMENTATION_INCOMPATIBLE` lleva `detail.offenders`: cada entrada de compatibilidad de la receta
resolución que lo rechaza, cada una con `step`, `version`, `label_class`, `geometry`, `modality`,
`verdict`, `reasons` (códigos de motivo), `message` y `annotations`. Los códigos de motivo se enumeran en
[Preprocesamiento](preprocessing.md#which-step-serves-which-label).

### Las dos negativas cada vez más estrechas

Comparten un estatus, y sólo uno de ellos tiene un camino a seguir, por lo que cada uno lleva la mitad procesable de
sí mismo como estructura más que como prosa:

```json
{ "code": "DESTRUCTIVE_SCHEMA_CHANGE",
  "detail": { "classes": ["lane"] } }

{ "code": "SCHEMA_CHANGE_WOULD_ORPHAN",
  "detail": { "blockers": [ { "label_class": "lane", "annotations": 12, "assets": 3 } ] } }
```

`classes` es el radio de explosión que debe nombrar una confirmación. Lleva **no cuenta**, y ese es el
diferencia entre los dos: esta negativa tiene que ver con la intención. Se levanta sólo una vez que las etiquetas
Se habría buscado un cambio huérfano y no se encontró ninguno; de lo contrario, la respuesta es
`SCHEMA_CHANGE_WOULD_ORPHAN`, por lo que un reintento con el indicador nunca se rechaza por segunda vez por algún motivo
eso ya era cierto. Un cliente que quiere los conteos solicita la vista previa a continuación.

`blockers` es la razón por la que ningún indicador ayuda, contado de dos maneras: mil etiquetas sobre mil imágenes y el
Los mismos mil sobre diez son el mismo `annotations` y un problema muy diferente. Cuenta y lo hace
no nombre: qué marcos son es una página, y se solicita por separado a continuación.

Ninguno de los dos está disponible al analizar `message`, y tampoco debería estarlo: la propia descripción del campo de `message`
dice que el texto no forma parte del contrato.

### Preguntar antes de que te rechacen

```
POST /projects/{project_id}/schema/preview
```

El cuerpo es el **mismo documento** que toma `POST .../schema/versions`, por lo que un cliente obtiene una vista previa y
publica sin remodelar nada (`description` y `provenance` se aceptan e ignoran).
ninguno entra en una diferencia). No escribe nada.

```json
{ "diff": { "is_destructive": true, "destructive_classes": ["lane"], "changes": [] },
  "blockers": [ { "label_class": "lane", "annotations": 12, "assets": 3 } ],
  "is_refused": true }
```

`diff.is_destructive` decide si la publicación necesita `allow_destructive=true`. **VSPACEHOLDER2END
decide si algún indicador ayudaría** - y `blockers` es byte por byte la estructura
`SCHEMA_CHANGE_WOULD_ORPHAN` coloca su `detail`, por lo que un renderizador envía la advertencia y el
negativa.

Es **consultivo**. Nada está bloqueado y nada está reservado: alguien puede etiquetar una clase entre
la vista previa y la publicación, en cuyo caso la publicación se niega y esa negativa es la
uno autoritario. Lo que elimina la vista previa es el viaje de ida y vuelta que estaba condenado al fracaso antes de ser enviado,
no la necesidad de soportar el rechazo.

Un POST porque la propuesta es una lista de clases completa, que no pertenece a una cadena de consulta. es
todavía una lectura.

### Alcanzando lo que está en el camino

```
POST /projects/{project_id}/schema/blocking-assets        ?limit=&offset=
```

`blockers` cuenta; esta lista. Mismo cuerpo, mismo recorrido por el proyecto: los guardias se derivan
de la diferencia aquí exactamente como los deriva la vista previa, razón por la cual los dos no pueden llegar a
no estoy de acuerdo con una propuesta. Un cliente que envió sus propios guardias podría enviar un conjunto que la puerta no
coincide, por lo que no llega a.

```json
{ "items": [ { "asset": { "id": "…", "width": 1920, "height": 1080 },
               "label_classes": ["lane"],
               "annotations": 4,
               "batch_ids": ["…"] } ],
  "total": 3 }
```

`annotations` es cuántas de las etiquetas de **ese marco** el cambio dejaría huérfanas, no cuántas
lleva. `batch_ids` es una lista porque un activo puesto en un lote y luego en una corrección del mismo es
en ambos, y ningún hecho almacenado convierte a uno de ellos en la respuesta: es lo que convierte "este marco está en el
camino" hacia algún lugar para ir y arreglarlo.

Un marco bloqueado bajo dos clases es **un elemento**, por lo que `total` no es la suma de los elementos de la vista previa.
`assets` por clase. `total` es cada marco de bloqueo y nunca el tamaño de la página, en la paginación
convención anterior.

---

## Para contribuyentes

### Agregar un punto final

Genere el error de dominio del kernel y deténgalo. Los manejadores registrados por `create_app()` hacen el resto,
y una ruta que detecta un error de dominio para traducirlo por sí misma es cómo se vuelve una segunda forma de error.
en el contrato.

Un nuevo error del kernel necesita dos entradas. Su **código** va en `ERROR_CODES` en
`kernel/error_codes.py`: la tabla REST, la CLI y MCP leen todas, además de `error_detail`, que
construye cualquier `detail` estructurado que lleve el rechazo. Su **estado HTTP** va en `server/errors.py`,
con una entrada por clase de error declarada en `kernel/errors.py`. `tests/kernel/test_error_codes.py`
y `tests/server/test_errors.py` afirman que ambas correspondencias son **exactas**, por lo que aparece un nuevo error del kernel
La suite falla hasta que alguien la mapea deliberadamente, que es el punto.

Los códigos se escriben como literales en lugar de derivarse del nombre de la clase. Un código es público.
contrato vinculado a un identificador de Python, y derivarlo significa un cambio de nombre de refactor puro en silencio
rompe a cada cliente mientras pasa cada prueba. Una prueba afirma que cada literal aún coincide con su clase
nombre hoy; cuando realmente se cambia el nombre de una clase, agréguela al mapa `RENAMED` de esa prueba y deje el
código solo.

### Anulación de un estado para una ruta

Un par de errores difieren legítimamente según la ruta: una identificación de activo en una ruta es un 404, y la misma identificación
en el cuerpo de una solicitud hay un 422. Cógelo y devuelve el renderizador directamente:

```python
try:
    service.record(...)
except AssetNotInJob as exc:
    return error_response(exc, status=422)
```

Esa es toda la trampilla de escape. En su lugar, elevar un `HTTPException` desnudo produciría un cuerpo en
la forma correcta pero con un código derivado del estado nada puede ramificarse.

### Dos cosas que muerden

**No confirme una unidad de trabajo dentro de un desmontaje de `Depends(...)`.** FastAPI proporciona dependencias de rendimiento
su propia pila de salida, y una excepción generada allí después de que la respuesta haya comenzado produce
`RuntimeError: Caught handled exception, but response already started` en lugar de `ErrorBody`
 - que es precisamente cuando se dispara `WorkspaceBusy`. Rinde el *servicio*; el kernel ya se compromete
dentro de su propio `unit_of_work()`.

**422 se declara a nivel de aplicación, y eso soporta carga.** Desplaza el generado por FastAPI
`HTTPValidationError`, manteniendo ese modelo (y la segunda forma de error que implica) fuera de
`openapi.json` por completo. Una prueba afirma que nunca regresa.

**401 *no* está declarado a nivel de aplicación, y eso también soporta carga.** `/health` es público y
no puede 401, por lo que el guardia y su respuesta documentada viajan juntos en el enrutador -
`protected_router()` en `server/dependencies.py`. Construya todos los enrutadores privados con él.
que repetir VSPACEHOLDER3END por ruta; consulte [auth.md](auth.md).

## El contrato generado

Nadie escribe una llamada HTTP VisionSet a mano. Se genera `frontend/ui-core/src/generated/api.ts`
del `openapi.json` comprometido por [`openapi-typescript`](https://openapi-ts.dev), anclado a un
Versión **exacta** en la raíz `package.json`. `@visionset/ui-core` envía esos tipos y un pequeño
puerto de datos creado a partir de ellos, `VisionSetDataClient`: no envía un cliente. El anfitrión construye uno.
y lo entrega:

```ts
import { useMemo } from "react";
import { VisionSetDataProvider } from "@visionset/ui-core";
import { createOssDataClient } from "./data/ossClient";

function VisionSetHost({
  token,
  sessionId,
  signOut,
}: {
  token: string;
  sessionId: string;
  signOut: () => void;
}) {
  const client = useMemo(
    () => createOssDataClient({ baseUrl: "http://127.0.0.1:8000", token }),
    [token],
  );
  // This is an opaque host authority identifier, not the bearer token.
  const scope = useMemo(() => ({ authority: sessionId }), [sessionId]);

  return (
    <VisionSetDataProvider client={client} scope={scope} onUnauthorized={signOut}>
      <App />
    </VisionSetDataProvider>
  );
}
```

Una pantalla nunca construye un cliente; lee el que el host proporcionó con `useApiClient()`. el
La URL, sus parámetros de ruta, la consulta, el cuerpo de la solicitud y ambas formas de respuesta están escritos
el contrato. Una ruta mal escrita o un tipo de parámetro incorrecto no se pueden compilar.

`scope` es la identidad opaca de la autoridad de datos/autorización efectiva. cámbialo cuando quieras
el director, inquilino, organización, espacio de trabajo, autoridad de credenciales o alcance de datos equivalente
cambios; manténgalo estable cuando solo cambie el objeto de implementación del adaptador. No usar crudo
token al portador como este valor. Un ámbito posee aislamiento de caché, remontaje de subárbol y el
ventana no autorizada una vez, por lo que los datos del alcance anterior son inaccesibles antes de que los descendientes se presenten bajo un
nuevo alcance. Al regresar a una identidad anterior después de que otro alcance estuviera activo, se inicia una nueva
activación no autorizada una vez sin admitir respuestas tardías de su activación anterior.

Regenere con `pnpm generate:client` y **confirme el resultado**; nunca lo edite manualmente. la salida
es un artefacto rastreado por la misma razón que lo es la especificación: luego aparece un cambio de contrato en el pull
solicitud como una diferencia de tipo revisable en lugar de aparecer silenciosamente en la próxima instalación de alguien.

### Dos puertas, deliberadamente separadas

| Puerta | Dónde | Respuestas |
| --- | --- | --- |
| La especificación coincide con la aplicación | el trabajo CI `openapi` y `tests/server/test_openapi_contract.py` | ¿Alguien cambió una ruta y se olvidó de exportar? |
| El cliente coincide con las especificaciones | el trabajo CI `frontend` y `tests/scripts/generate_client.test.mjs` | ¿Alguien cambió el contrato y se olvidó de regenerar? |

El trabajo de frontend no instala Python: lee la especificación *confirmada*, que tiene la primera puerta
ya establecido es actual. Cada mitad también se ejecuta dentro del conjunto de pruebas de su propio idioma, por lo que
el fracaso llega donde se cometió el error y no en una rama empujada.

El pin es exacto en lugar de un rango de intercalación porque la salida está comprometida: un pequeño golpe de rutina
de lo contrario, regeneraría bytes diferentes y fallaría en la puerta de deriva por una razón que nadie eligió.

Una consecuencia que vale la pena conocer: `openapi.json` incrusta `info.version` desde la raíz del repositorio `VERSION`,
pero el cliente generado contiene solo `paths`, `components` y `operations`. Se mueve un golpe de versión
la especificación y deja el byte del cliente idéntico. Las dos puertas son realmente independientes.

### Las respuestas se verifican, no se asumen

`openapi-typescript` le da a cada respuesta un tipo estático fuera del contrato y verifica
nada en tiempo de ejecución. Esa brecha es real: un documento JSON bien formado del tipo *incorrecto*
satisface al compilador, llega a una pantalla intacta y baja la página en la primera
formateador que lee un campo que no tiene. Sucedió tres veces mientras el proyecto
La vista estaba siendo reconstruida.

Entonces `pnpm generate:client` emite un segundo artefacto comprometido junto a los tipos:
`frontend/ui-core/src/generated/checks.ts`, una verificación por esquema puede generar una respuesta JSON 2xx
carry, más un alias por operación cuyo nombre es `operationId`, y `unwrap` toma uno:

```ts
import { checks, unwrap } from "@visionset/ui-core";

const stats = unwrap(
  await client.GET("/projects/{project_id}/stats", { params: { path: { project_id: id } } }),
  checks.checkGetProjectStats,
);
```

Un cuerpo que no coincide es un `ApiError` bajo `MALFORMED_RESPONSE`, que lleva la ruta
que no estuvo de acuerdo (`/classes/2/annotations should be an integer`): el mismo tratamiento y
*error* irreconocible que el cuerpo siempre ha tenido. El argumento está en
`frontend/ui-core/src/data/check.ts`; Vale la pena mencionar aquí cuatro partes, porque
cada una es una decisión que alguien intentará "arreglar":

- **Paso de claves desconocidas.** `additionalProperties: false` restringe lo que la API *acepta*,
  no es lo que algún día *enviará*. Un cliente que rechazara un campo agregado convertiría cada
  versión compatible con versiones anteriores en una página rota.
- **Un miembro desconocido de un vocabulario *abierto* pasa.** Once vocabularios llevan
  `x-visionset-open` en la especificación: los cuatro conjuntos `allowed_actions`, `capabilities`,
  `SuggestionOut.parameters`, las razones por las que una clase queda fuera de un mensaje de preetiqueta, el
  tareas que acepta un objetivo de exportación, las razones por las que una evaluación de recetas da un paso, la etiqueta
  tipos que sirve una receta preestablecida, y `reasons` una propuesta de secuencia es `stale` - y
  el cheque generado para uno acepta un miembro este cliente
  nunca compilado, exactamente como acepta un campo agregado. Cada otra enumeración todavía
  se niega, y rechaza toda la respuesta con ella: un valor que el cliente debe *activar* no tiene
  Representación honesta a la que recurrir. La línea entre ellos es la forma del campo. un vocabulario
  puede estar abierto sólo cuando se hace referencia a él únicamente como un elemento de matriz, que es donde un cliente
  filtros en lugar de conmutadores, y sólo donde ninguna solicitud puede alcanzarlo, entonces, ¿qué
*acepta* permanece cerrado de cualquier manera. `tests/server/test_openapi_contract.py` cierra ambas mitades,
  en ambas direcciones, y los tipos generados le dicen al consumidor cuál es el que tiene: un abierto
  El propio tipo de vocabulario admite cualquier cadena, mientras que `KnownMembers` nombra a los miembros de esta compilación.
  compilado en contra.
- **`format` no se aplica.** Un `uuid` se verifica como una cadena y nada más. un renderizador
  está protegido por el tipo; rechazar una variante legal de ISO-8601 sería un nuevo error.
- **Una propiedad con `default` se trata como si estuviera siempre presente.** Un valor predeterminado significa que el servidor
  lo serializa cada vez, razón por la cual `openapi-typescript` lo escribe como no opcional -
  y el cheque tiene que coincidir con el tipo o no se compilaría con él.

El parámetro es obligatorio, por lo que un sitio de llamadas no puede olvidarlo. **No** detiene una llamada.
sitio que pasa la verificación *incorrecta*: un predicado de tipo es asignable siempre que su tipo afirmado
es, por lo que `unwrap(projectResult, checkDatasetOut)` compila y vuelve a limitar silenciosamente. Emparejamiento
`tests/scripts/checks_wiring.test.mjs` aplica cada llamada con su propia operación
en cambio - lo cual no es una salvaguardia teórica, ya que captó dos llamadas mal emparejadas
compilador aceptado el día en que fue escrito.

### Las respuestas binarias se escriben como `unknown`

Cinco operaciones responden con bytes en lugar de JSON: contenido de activos, miniaturas, escaneos
puntos adelgazados, el manifiesto de lanzamiento y el archivo de exportación, y la especificación los declara con un esquema vacío, a la manera de OpenAPI
de decir "bytes, y no hay nada más que decir sobre su forma". El generador funciona con
`emptyObjectsUnknown`, por lo que salen como `unknown`.

Esto es deliberado y no debe "solucionarse" declarando `{"type": "string", "format":
"binary"}` en el lado de Python. Eso haría que el tipo generado `string`, que es una mentira en un
navegador donde el valor es `Blob`. Lea esas respuestas a través de `response.blob()`.

Sin embargo, se declaran todos los tipos de medios que una ruta realmente puede enviar: listas `get_asset_content`
`application/octet-stream` junto a los dos tipos de imágenes, porque un recurso ingerido antes de la
Los formatos investigados en canalización realmente se sirven de esa manera, y una respuesta que el contrato omite es una mentira.
El cliente generado hereda.
