# Superficies

Uso el navegador para obrar *visually, RESTO para conectar una aplicación separada, el CLI a guión un
local *workspace, o *MCP para conectar un agente local. Cada superficie utiliza el mismo *SDK y aplica
el mismo *workspace reglas.

Los marcos de extractos del navegador de vídeo y les carga a través del vídeo de RESTO-sesión de importación.
Un cliente de RESTO puede conducir aquella sesión con su propio descodificó marcos. Cada superficie puede también *ingest un
clip con el sistema *FFmpeg: el CLI y *MCP *`ingest` tomar una ruta de lima del vídeo, y el RESTO toma un
cargar en *`POST /projects/{project_id}/video-ingests`. Sin *FFmpeg 6.1 o más nuevo aquellos están
rechazados, y la importación de navegador obras quietas. Directorio *ingest lee punto o imágenes quietos-escáners
de nube. Un servidor *ingest también puede tomar varias gamas o cuentas de muestra exacta; el navegador  *timeline
gamas de ofertas en una valoran y no cuentas exactas. Ve [*Ingest](ingest.md#server-side-video-ingest).

## Qué cada superficie puede hacer

| RESTO | de | Navegador del paso | CLI | *MCP |
| --- | --- | --- | --- | --- |
| Crear un *workspace | - | - | *`init` | *`init_workspace`, sólo el *workspace este servidor resolvió, sin la ruta |
| Crea un proyecto | sí | sí | *`project create` | *`create_project` |
| Rebautizar un proyecto o editar su descripción | sí | *`PATCH /projects/{id}` | *`project update … --name`, *`--description` | *`update_project` con *`name`, *`description` |
| Leído *workspace encuadres | sí, leídos-únicos: los encuadres asoma integraciones y el ejecutor de trabajo | *`GET /settings` | *`settings` | *`get_workspace_settings` |
| Definir un *schema | sí | sí | *`schema apply`, *`schema draft ...` | *`create_schema_version`, *`*_schema_draft` |
| Leído un proyecto, su *dataset identidad, *stats y progreso | sí | *`GET /projects/{id}`, *`/stats`, *`/progress`, *`GET /projects/{id}/dataset` | *`project show`, *`project dataset`, *`project stats`, *`project progress` | *`get_project` (proyecto, *dataset y progresar junto) |
| Lee *schema versiones y comparar o preestreno un cambio | sí | *`GET .../schema`, *`/versions`, *`/versions/{n}`, *`/compare`, *`POST .../preview` | *`schema show [--version N]`, *`schema list`, *`schema compare`, *`schema preview` | *`get_schema`, *`compare_schema_versions`, *`preview_schema_change` |
| Leído las fuentes y las ventajas de un proyecto | sí | *`GET .../sources`, *`GET .../assets`, *`GET .../assets/{asset_id}` y su *`/batches` | *`source list`, *`source show`, *`asset list`, *`asset show`, *`asset batches` | *`list_sources`, *`list_project_assets` |
| Añade las imágenes quietas | cargan | *multipart carga, entonces un *ingest trabajo | *`ingest DIR` (un directorio en esta máquina) | *`ingest` (mismo) |
| Añade punto-escáners de nube | cargan, con un marco escogido en la pantalla | *multipart cargar con un *`frame`, entonces un *ingest trabajo | *`ingest DIR --point-clouds FRAME` | *`ingest` con *`frame` |
| Importación un *labeled *dataset | - | - | *`import FORMAT DIR` (un directorio en esta máquina) | *`inspect_import`, *`import_dataset` (mismo) |
| Importa un clip de vídeo | sí | el vídeo-sesión de importación *endpoints, el cual los paseos de navegador, y *`POST /projects/{id}/video-ingests` para un cargar | *`ingest FILE` (necesita el descodificador de vídeo del sistema) | *`ingest` con una ruta de vídeo (mismo) |
| Complexión y aprobar lotes | sí | sí | *`batch create`, *`batch add-assets`, *`batch remove-assets`, *`batch approve` | *`create_batch`, *`add_batch_assets`, *`remove_batch_assets`, *`approve_batch` |
| Leído un lote o un trabajo; movimiento un lote  *schema alfiler | sí | sí | *`batch show`, *`job show`, *`batch repin` | *`get_batch`, *`get_job`, *`repin_batch` |
| Obra un trabajo: lee ventajas, progreso de conjunto, nombre un *assignee | sí | sí | *`job next`, *`job mark`, *`job assign` | *`next_pending_assets`, *`set_asset_progress` |
| Confirmar un trabajo  *pre-*labeled ventajas al por mayor, ocultos | no: **Confirma etiqueta** uno enmarca a la vez | *`POST /jobs/{id}/confirm-pre-labeled` | *`job confirm-pre-labeled` | *`confirm_pre_labeled` |
| Crear y editar anotaciones | sí | sí | *`annotation add`, *`annotation update`, *`annotation delete`, *`annotation list` (un *JSON *payload de una lima o *stdin) | *`add_annotations`, *`update_annotations`, *`delete_annotations` |
| Ver la imagen | sí | sí | *`asset content`, *`asset thumbnail` (una lima escrita con *`--output`) | *`get_asset_image` |
| Vista un escáner | una 3D vista | *`GET .../points` (adelgazado señala) | *`asset points` (el mismo *buffer, escrito con *`--output`) | *`get_asset_image` (el superior-abajo *thumbnail único) |
| Pistas a través de ocurrencias de marco en una secuencia | El *annotator  #panel de Pistas | *`.../occurrences`, *`.../tracks`, escribe bajo *`/jobs/{id}/tracks` | *`track ...` | *`list_frame_occurrences`, *`list_asset_occurrences`, *`get_track`, *`*_track`, *`*_tracks`, *`get_track_status` |
| calibración de Cámara de una fuente o una ventaja | - | *`GET/PUT/DELETE .../calibration` | *`calibration show/set/clear` | *`get_calibration`, *`set_calibration`, *`clear_calibration` |
| mapa de Profundidad de una vista de | ventaja de la imagen y sacar: el *annotator  capa de profundidad y la página de Imágenes; ningún adosar o estimar | *`GET/PUT/DELETE .../depth`, *`POST .../depth/estimate`, *`GET .../depth/data` | *`depth show/set/estimate/clear/export` | *`get_depth`, *`set_depth`, *`estimate_depth`, *`clear_depth` (ninguna muestra) |
| *Dataset *embeddings de ventajas y confirmó regiones | ninguno | *`POST .../embeddings/assets`, *`POST .../embeddings/regions`, *`GET .../assets/{asset_id}/embeddings` | *`embed run`, *`embed list` | *`embed_assets`, *`embed_confirmed_regions`, *`list_asset_embeddings` (descriptors sólo, nunca los valores) |
| *Pre-#sello con un modelo | sí | sí | *`batch pre-label`, *`job pre-label` | *`pre_label_batch`, *`pre_label_job` |
| Dar una clase su piso de confianza propio en un *pre-etiquetar corrido o una propuesta | ningún | *`class_minimum_confidence` en el *pre-#sello y petición de propuesta #ente | *`--class-minimum-confidence CLASS=FLOOR` | *`class_minimum_confidence` |
| Anular un *pre-carrera de marcaje, *wherever lo estuvo empezado | ningún | *`POST /background-jobs/{id}/cancel`, con el *id de *`pre_label_run.job_id` | *`job cancel-pre-label` | *`cancel_pre_label`, o anular la petición |
| Escoge la tarea y clase puntual una carrera pide con, y leer su plan primero | ningún | *`task`, *`prompt` en el *pre-rutas de #sello y *`GET /batches/{id}/pre-label` | *`--task`, *`--prompt`; *`inference plan` | *`task`, *`prompt`; *`get_pre_label_plan` |
| Proponer #sello para una ventaja sin escribir, entonces aceptar algunos | sí, de un modelo, un detector con un *segmenter (detecta y esbozo) o un detector con un modelo de pose | *`POST /jobs/{id}/assets/{asset_id}/proposals` (*`segmenter_connection_id` o *`pose_connection_id` para una tubería, o un escrito-fuera de *`pipeline`), *`.../proposals/accept` | *`inference propose`, *`inference accept` | *`propose_annotations`, *`accept_proposals` |
| Pedir un texto-propuesta apuntada para una clase bajo vuestras frases propias | ningún | *`phrases` en la ruta de propuesta | *`inference propose --phrase` | *`phrases` en *`propose_annotations` |
| Control una especificación de tubería sin correr un modelo | ningún | *`POST /inference/pipelines/validate` | *`inference pipeline validate` | *`validate_pipeline` |
| Propagar uno objeta de confirmó *keyframes a través de una secuencia, entonces reseña y aceptar | El *annotator es *Propagar de *keyframes* #panel, bajo la secuencia *timeline | *`POST /jobs/{id}/sequence-proposals`, *`GET .../sequence-proposals/{run_id}`, *`.../review`, *`.../accept` ([*contract](#sequence-auto-labeling-over-rest)) | *`sequence propose`, *`sequence show`, *`sequence review`, *`sequence accept` ([CLI y *MCP](#sequence-auto-labeling-on-the-cli-and-mcp)) | *`propose_sequence`, *`get_sequence_run`, *`review_sequence_proposals`, *`accept_sequence_proposals` |
| *Recompute una secuencia corrida después de un *keyframe corrección | sí, la #panel  **Repropagate afectado enmarca* | *`POST /jobs/{id}/sequence-proposals/refresh` ([*contract](#sequence-auto-labeling-over-rest)) | *`sequence refresh` | *`refresh_sequence_proposals` |
| Anular una secuencia propone corrida, *wherever lo estuvo empezado | un corrido la #panel empezó | *`POST /background-jobs/{run_id}/cancel` | *`sequence cancel` | anular el *`propose_sequence` la petición |
| Sugiere una forma de un clic | sí | *`POST /inference/suggest` | **no** | **ningún** |
| Detectar cada caso de una clase | sí | *`POST /inference/detect` | **no** | **ninguna** |
| Descarga los pesos de un modelo | sí | *`POST /inference/connections/{id}/download` | *`inference download` | *`download_connection_weights` |
| Configura conexiones de modelo | sí | sí | *`inference ...` | *`*_inference_connection`, *`download_connection_weights` |
| Completar un lote y promover | sí | sí | *`batch complete --promote`, *`batch finish --promote` | *`complete_batch`, *`finish_batch`, *`promote_batch` |
| Publicar y verificar una emisión | sí | sí | *`release publish`, *`release verify` | *`publish_release`, *`verify_release` |
| Leído el *dataset, su *stats, los miembros y un miembro es promovió anotaciones | sí | *`GET /datasets/{id}`, *`/stats`, *`/assets`, *`/assets/{asset_id}/annotations` | *`dataset show`, *`dataset stats`, *`dataset assets`, *`dataset annotations` | *`dataset_stats` |
| Leído una emisión, su congelado manifiesta y su tarea de pliegue | sí | *`GET /releases/{id}`, *`/manifest`, *`/assignment` | *`release show`, *`release manifest [--output PATH]`, *`release assignment` | **ningún** |
| Sacar una ventaja del *dataset | sí | *`DELETE /datasets/{id}/assets/{asset_id}` | *`dataset remove-asset` | **ningún** |
| Leído el *dataset  registro de cambio | la *#panel* de Cambios | *`GET /datasets/{id}/changes` | *`dataset changes` | *`list_dataset_changes` |
| informe de Calidad de un *dataset o una emisión | sí, el *Dataset la* #panel de Calidad de *la sección (borrador, emisión) | *`GET /datasets/{id}/quality`, *`GET /releases/{id}/quality` | *`dataset quality`, *`release quality` | *`get_quality_report` |
| *Embedding evidencia de un *dataset | **ningún** | *`GET /datasets/{id}/embeddings` | *`dataset embeddings` | *`get_embedding_evidence` |
| búsqueda de Semejanza por un *embedded ventaja o región | **ningún** | *`POST /projects/{id}/embeddings/search` | *`embed search` | *`search_similar` |
| búsqueda de texto Semántico sobre *embedded imágenes o regiones | **Ningún** | *`POST /projects/{id}/embeddings/search` con *`text` | *`embed search --text` | *`search_similar` con *`text` |
| Exacto y cercano-la evidencia duplicada encima almacenó vectores | **ningún** | *`POST /projects/{id}/embeddings/near-duplicates` | *`embed near-duplicates` | *`find_near_duplicates` |
| Imagen-señales de calidad de un *dataset | **ningún** | *`GET /datasets/{id}/image-signals` | *`dataset image-signals` | *`get_image_signals` |
| *Embedding *outliers de un *dataset | **ningún** | *`GET /datasets/{id}/outliers` | *`dataset outliers` | *`get_embedding_outliers` |
| *Embedding unicidad y representatividad de un *dataset | **ningún** | *`GET /datasets/{id}/representativeness` | *`dataset representativeness` | *`get_embedding_representativeness` |
| Proyecto un *dataset  *embeddings a un plano | sí, el **Embedding mapa* del **Analytics* vista | *`GET /datasets/{id}/projection` | *`dataset projection` | *`get_embedding_projection` |
| Preestreno un subconjunto diverso de un *dataset  *embeddings | **no** | *`GET /datasets/{id}/subset` | *`dataset subset` | *`get_embedding_subset` |
| *Analytics de un *dataset o una emisión, y las ocurrencias detrás de una cuenta (el catálogo de una emisión: CLI y *MCP único) | sí, el *Dataset sección  **Analytics* vista | *`GET /datasets/{id}/analytics/metrics`, *`POST /datasets/{id}/analytics/query`, *`POST /releases/{id}/analytics/query`, *`GET /analytics/selections/{token}/occurrences` | *`analytics metrics`, *`analytics query`, *`analytics occurrences` | *`list_analytics_metrics`, *`query_analytics`, *`list_selection_occurrences` |
| Enviar un *analytics selección a corrección, y preestreno él ([*contract](batches.md#correcting-an-analytics-selection)) | sí, *selección Correcta* en el **Analytics* vista; no del *embedding mapa | *`GET /analytics/selections/{token}/correction-plan`, *`POST /analytics/selections/{token}/corrections` | *`analytics correct` | *`get_selection_correction_plan`, *`create_selection_corrections` |
| Comparar el *analytics de dos selecciones, troncos o emisiones | sí, *Compara* en el **Analytics* vista; una selección es una barra  mantenido de la versión abierta | *`POST /analytics/compare` | *`analytics compare` | *`compare_analytics` |
| Salvado *curation vistas: crea, lista, espectáculo, revisa, corrido, congelación, estado de reseña y eliminar ([*contract](curation.md)) | sí, *Salva vista* y *Salvó vistas* en el **Analytics* vista; no revisar, y  crea *`analytics_selection` vistas sólo | *`/projects/{id}/curation-views` y su *`{name}`, *`run`, *`freeze`, *`item-status` | *`curation view create/list/show/revise/run/freeze/status/delete` | *`create_curation_view`, *`list_curation_views`, *`get_curation_view`, *`revise_curation_view`, *`run_curation_view`, *`freeze_curation_view`, *`set_curation_item_status`, *`delete_curation_view` |
| anotaciones de Sospechoso de un *dataset | **ningún** | *`POST /datasets/{id}/suspect-annotations` | *`dataset suspect-annotations` | *`get_suspect_annotations` |
| anotaciones desaparecidas Sugeridas de un *dataset | **ningún** | **no** | *`dataset missing-annotations` | *`get_missing_annotations` |
| Una reseña *queue *ranked de suministró candidatos | **ningún** | *`POST /datasets/{id}/review-queue` | *`dataset review-queue` | *`get_review_queue` |
| Preestreno una ruptura antes de publicar | **ningún** | **no** | *`release split-preview` | *`preview_split` |
| Pares de las ventajas de una emisión a través de pliegues que puede ser una muestra | **ningún** | **no** | *`release split-leakage` | *`find_split_leakage` |
| Ver lo que la ruptura de una emisión corta | sí, las acción y cuenta de ventaja de cada pliegue en la historia de emisión | *`GET /releases/{id}/split-report` | *`release split-report` | *`get_split_report` |
| Exportación | sí | sí | *`export` | *`export_release`, *`check_export` |
| Exportación sólo algunos de las clases de una emisión | **ningún** | *`include_class` / *`exclude_class` en *`POST /releases/{id}/export`, *`GET /releases/{id}/export-compatibility` y *`POST /releases/{id}/recipe-assessment` | *`export --include-class` / *`--exclude-class`, *`recipe assess` | *`include_classes` / *`exclude_classes` en *`export_release`, *`check_export`, *`assess_recipe` |
| *Preprocessing recetas | sí | sí | *`recipe ...` | *`*_preprocessing_recipe` |
| *Render una ventaja a través de una receta *spec | sí, el editor de receta | *`POST /projects/{id}/preprocessing-preview` | *`recipe preview` | **ningún** |
| Evaluar una receta de borrador contra una emisión | ningún | *`POST /releases/{id}/recipe-assessment` | *`recipe assess` | *`assess_recipe` |
| Lista el registrado *augmentation operaciones | ningún | *`GET /augmentation-operations` | *`recipe operations` | *`list_augmentation_operations` |
| Lista la receta *presets | sí | *`GET /recipe-presets` | *`recipe presets` | *`list_recipe_presets` |
| Crear o revocar *API *tokens | - | - | *`token ...` | - |
| Posterior arriba, verifica y restaurar un *workspace | - | - | *`workspace backup`, *`workspace verify`, *`workspace restore` | *`backup_workspace`, *`verify_workspace`, *`restore_workspace` |
| Control si un *workspace abre, y recuperar un ido a la deriva uno a un directorio nuevo | - | - | *`workspace check`, *`workspace recover` | - |
| Empezar el servidor | - | - | *`server` | - |

La pantalla de exportación del navegador no ofrece una selección de clase todavía; el RESTO *API hace.

"Sí" en la columna de navegador significa  hay una pantalla para él; la columna de RESTO lista qué rutas
de RESTO existen, y  carece de *dataset importación, *workspace copia de seguridad, restaura, control y recuperación,
*workspace creación, *tokens y *`replay_export_report`, cada cual un límite deliberado abajo. Una pizca significa
el paso no existe en aquella superficie. El CLI y *MCP las columnas nombran la orden o herramienta. [*cli.*md](cli.md) Y
[*mcp-herramientas.*md](mcp-tools.md) Es los listados completos.

### Coche de secuencia-marcaje encima RESTO

Las cinco rutas son una clienta delgada  de *`visionset.inference.SequenceLabeling`
([anotaciones.*md](annotations.md#one-contract-for-every-operation)): Cada regla, negativa y
frontera de transacción es el *SDK es, y las rutas añaden transporte y mapeo de estado sólo.

- **Proponer.** *`POST /jobs/{id}/sequence-proposals` Toma *`connection_id`, *`source_id`, *`start`,
  *`end`, *`seeds` (cada cual un *`occurrence_id` y *`annotation_id` de una #sello confirmada de una objeta)
  y *`direction` (*`forward`, *`backward` o *`bidirectional`; requerido, ningún *default), con un
  opcional *`runtime` el récord de mosto de la conexión. La petición está validada y planeado antes de que
  cualquier cosa es *queued, así que un *malformed o fuera-de-petición de gama está rechazada con su código
  (*`INVALID_SEQUENCE_REQUEST`, *`INVALID_SEQUENCE_RANGE`, *`PROPOSAL_STALE` para otro *`runtime`)
  y ninguna fila existe. Un válido uno contesta 202 con un *`annotation.sequence_proposal` trabajo
  de fondo; nada está escrito al *dataset.
- **Progreso y anulación.** *`GET /jobs/{id}/sequence-proposals/{run_id}` Respuestas la carrera
  *`state`, *`done` y *`total` marcos, y, una vez lo completados o estuvo anulado, su *`outcome`,
  *`proposals` y *`unanswered` cuenta. *`POST /background-jobs/{run_id}/cancel` Parones él entre
  respuestas: las propuestas de los marcos estancia contestada ya legible, *reviewable y
  aceptable; nada está confirmado. Una carrera anulada antes de que  empieza propone nada.
  Después de un accidente de servidor, una carrera dejó correr está resuelto *`failed` y *queued otra vez bajo un nuevo
  *id, como seguir la carrera es, así que encuestando el viejo *`run_id` lee *`failed`; la fila nueva está listada
  bajo *`GET /background-jobs`, o lanzador otra vez.
- **Capacidad.** Si un modelo abre una sesión de secuencia está sabida sólo una vez su corredora está
  construido, así que un modelo que respuestas una imagen a la vez falla el corrido con
  *`error_code: SEQUENCE_SESSION_UNSUPPORTED` más que rechazar la petición.
- **Reseña y aceptar.** *`.../review` Y *`.../accept` tomar la carrera  *`origin` y el seleccionado
  *`proposals` atrás sin cambios. La reseña contesta cada propuesta  *`pending`, *`accepted`, *`rejected`
  o *`stale` estado y escribe nada; *`rejected` *ids es la visita es y nunca almacenó.
  Acepta almacena todo o ninguno y contesta el mismo *`written` / *`already_accepted` forma como
  aceptacióndeventaja sola; repitiendo  escribe nada y cuenta el repite. Una semilla editada
  desde las marcas de carrera aceptan 409 *`PROPOSAL_STALE`, y una semilla eliminada desde marcas él 404
  *`ANNOTATION_NOT_FOUND`; cualquier manera cada propuesta no todavía aceptado lee *`stale` en reseña, y
  un aceptado uno se queda *`accepted`. Un *`stale` la propuesta lista las causas encontradas en *`reasons` (un abiertos
Vocabulario), y una semilla restauró exactamente a lo que la carrera leída hace sus propuestas *`pending`
  otra vez.
- ***Refresh Después de una corrección.** *`POST /jobs/{id}/sequence-proposals/refresh` Toma la carrera
  *`origin` y *`proposals` sin cambios y *`seeds`, cada *keyframe del objeto como  es ahora (una #sello
  aceptada de la carrera y editó desde entonces está añadido incluso cuándo *`seeds` hojas él fuera).  Está
  validado y planeado antes de que cualquier cosa es *queued, con el proponer las negativas de la ruta más
  *`PROPOSAL_MISMATCH` y *`PROPOSAL_STALE` (la versión clavada o el modelo de la conexión movido),
  y contesta 202 con un *`annotation.sequence_refresh` trabajo. Sólo las ocurrencias cuyo *ranked
  las semillas cambiaron está reestrenado, un *keyframe la corrección no tocó *bounds les, y cuándo ninguno está
  afectado #ninguno carreras de modelo . La carrera lee atrás en *`GET .../sequence-proposals/{run_id}` con sus
  propuestas y *`refresh`: *`affected` ocurrencias, *`carried` (*`old_id` y *`new_id` de cada
  propuesta mantuvo sin cambios) y *`superseded` viejo *ids.  Escribe nada, una corrección hecha mientras
   corre falla él con *`PROPOSAL_STALE`, y uno hecho después de que  hace sus propuestas *`stale`.

El mismo *workflow de un cliente de Pitón: *`client` es un cliente de HTTP con *`get` y *`post`, como un
*`httpx.Client` (instalado por separado) de quién *`base_url` es el servidor y cuyos encabezamientos llevan
*`Authorization: Bearer <token>`. El *ids es aquellos del [*SDK *example](annotations.md#example-propose-review-and-accept-on-the-sdk).
*`tests/docs/test_executable_examples.py` Carreras este bloque contra un clip sintético con un
estand-en modelo.

*<!-- runnable-example: sequence-rest -->
```python
import time

launched = client.post(
    f"/jobs/{job_id}/sequence-proposals",
    json={
        "connection_id": connection_id,
        "source_id": source_id,
        "start": start,
        "end": end,
        "seeds": [{"occurrence_id": seed_occurrence_id, "annotation_id": seed_annotation_id}],
        "direction": "forward",
    },
)
launched.raise_for_status()  # a refusal before anything queues carries its code
run_url = f"/jobs/{job_id}/sequence-proposals/{launched.json()['id']}"
run = client.get(run_url).json()
for _ in range(600):  # give up after about ten minutes rather than wait forever
    if run["state"] not in ("queued", "running"):
        break
    time.sleep(1)
    run = client.get(run_url).json()
else:
    raise TimeoutError(f"the run is still {run['state']}")

selection = {"origin": run["proposals"]["origin"], "proposals": run["proposals"]["proposals"]}
review = client.post(f"/jobs/{job_id}/sequence-proposals/review", json=selection).json()
statuses = [proposal["status"] for proposal in review["proposals"]]  # writes nothing
accepted = client.post(f"/jobs/{job_id}/sequence-proposals/accept", json=selection)
# 409 PROPOSAL_STALE (something moved since the run) or 404 ANNOTATION_NOT_FOUND (a seed was
# deleted) writes nothing, and every proposal not yet accepted then reviews as stale: propose again
accepted.raise_for_status()
```

### Coche de secuencia-marcaje en el CLI y *MCP

El CLI  *`sequence` órdenes y el cinco *MCP las herramientas son clientas delgadas  del mismo
*`SequenceLabeling` contrato, y contestar el tono de documentos del RESTO para clave: una carrera es lo que
*`GET .../sequence-proposals/{run_id}` respuestas, una reseña y una aceptación lo que su respuesta
de rutas. Las diferencias son transporte  sólo.

- **Proponer carreras *inline.** *`sequence propose` Y *`propose_sequence` tomar una conexión por nombre o
  *id, la fuente, *`start`, *`end`, las semillas (*`--seed OCCURRENCE_ID:ANNOTATION_ID`, repetidos, en
  el CLI) y un requerido *`direction`, y bloque hasta los fines de carrera, informando los marcos hechos en
  *stderr o tan *MCP progreso. La carrera está grabada como el mismo *`annotation.sequence_proposal`
  RESTO de trabajo de fondo *queues, escrito *`running` por el proceso de llamar, así que su *id lee atrás
  con *`sequence show` o *`get_sequence_run`, y encima RESTO. Una petición rechazada antes de correr,
  incluyendo un en una conexión no puesta hasta corrido aquí, graba ninguna carrera.
- **La anulación mantiene el contestó marcos.** *`sequence cancel` Pide cualquier corrido para parar, *queued
  encima RESTO o corriendo *inline en otro proceso, a través del *queue  propio anula. En el CLI,
  *Ctrl-C durante *`sequence propose` hace igual para su carrera propia; en *MCP, anulando el
  *`propose_sequence` la petición hace. La carrera acaba *`cancelled` con el contestado enmarca' las propuestas
  legibles, *reviewable y aceptables, y nada escrito. Un anulado *`sequence propose`
  huellas que carrera y sale 1.
- **Reseña y aceptar tomar el corrido atrás.** *`sequence review FILE` Y *`sequence accept FILE`
  leído un *`sequence propose` o *`sequence show` *`--json` documento; *`--only ID` angosta la
  selección, y *`review --rejected ID` marcas los rechazos de la visita. El *MCP las herramientas toman la
  carrera  *`proposals.origin` y *`proposals.proposals` sin cambios. Acepta nunca es implicado por
  proponer y almacena todo o ninguno.
- ***Refresh Carreras *inline también.** *`sequence refresh FILE --seed …` Y
  *`refresh_sequence_proposals` tomar el corrido atrás tan reseña , con cada *keyframe del
  objeto ahora, y grabar un *`annotation.sequence_refresh` la carrera leída y anulado como un proponer
  corrido.  Contestan el RESTO documento corrido, *`refresh` incluido, y escribir nada.

El mismo *workflow de una terminal, con *`VISIONSET_WORKSPACE` nombrando el *workspace. *`video` Es una
conexión cuyo modelo abre una sesión de secuencia, y las variables son el *ids del
[*SDK *example](annotations.md#example-propose-review-and-accept-on-the-sdk).
*`tests/docs/test_executable_examples.py` Carreras este bloque, y el *MCP uno abajo, contra un
clip sintético con un estand-en modelo.

*<!-- runnable-example: sequence-cli -->
```bash
visionset sequence propose "$JOB_ID" --connection video --source "$SOURCE_ID" \
  --start "$START" --end "$END" --seed "$OCCURRENCE_ID:$ANNOTATION_ID" \
  --direction forward --json > run.json
visionset sequence review "$JOB_ID" run.json  # writes nothing
visionset sequence accept "$JOB_ID" run.json --json > accepted.json  # all or none
```

*`sequence show JOB_ID RUN_ID` Lee el corrido otra vez por el *`id` en *`run.json`, y
*`sequence cancel JOB_ID RUN_ID` parones él de otra terminal. Una negativa sale 1, y con
*`--json` huellas *`{"error": {"code", ...}}`; *`PROPOSAL_STALE` de *`accept` el medio propone otra vez.

De un *MCP cliente: *`session` es una sesión de cliente conectada del *`mcp` Pitón *SDK, por ejemplo
uno hablando a *`visionset mcp` sobre *stdio, y los otros nombres son el mismo *ids.

*<!-- runnable-example: sequence-mcp -->
```python
arguments = {
    "job_id": job_id,
    "connection": "video",
    "source_id": source_id,
    "start": start,
    "end": end,
    "seeds": [{"occurrence_id": seed_occurrence_id, "annotation_id": seed_annotation_id}],
    "direction": "forward",
}
run = (await session.call_tool("propose_sequence", arguments)).structured_content
selection = {
    "job_id": job_id,
    "origin": run["proposals"]["origin"],
    "proposals": run["proposals"]["proposals"],
}
review = (await session.call_tool("review_sequence_proposals", selection)).structured_content
statuses = [proposal["status"] for proposal in review["proposals"]]  # writes nothing
accepted = (await session.call_tool("accept_sequence_proposals", selection)).structured_content
assert "error" not in accepted  # a refusal is {"error": {"code", ...}}, never isError
```

## Apoyo *tiers

Cada secuencia y *curation la capacidad abajo es en uno de tres *tiers en cada superficie. Estos son las
definiciones únicas ; notas de emisión y el [emisión *runbook](releasing.md#acceptance-checklist) uso
las palabras con exactamente estos significados.

- **Soportado**: embarcado en *`main`, cubierto por pruebas, y parte del contrato público en
  [atrás *compatibility](compatibility.md#what-is-public).
- **Experimental**: embarcado en *`main` y cubierto por pruebas, pero su contrato puede cambiar en cualquier
  emisión, porque  es fuera del público *SDK superficie (los servicios en *`visionset.kernel.services`
  *`__all__`, ve [qué es *public](compatibility.md#what-is-public)) o depende en un modelo cuyo
  comportamiento es ser quieto  evaluó.
- **Inutilizable**: no encima *`main` para aquella superficie. La celda nombra el asunto abierto que lo entregará
  , dice que ningún asunto lo sigue todavía, o enlaza el [pretendido *limit](#intended-limits) detrás lo.

Una **celda** pendiente es inutilizable: su asunto de entregar es en progreso y no encima *`main` todavía. El
[apoyo *matrix](support-matrix.md#categories) notas tareas de marcaje entero para una emisión; estos
*tiers decir qué superficie lleva una capacidad. Una CLI celda nombra sus órdenes como el
[mesa *above](#what-each-surface-can-do) , el cual es cómo una prueba compara el dos
([cómo los vacíos son *enforced](#how-the-gaps-are-enforced)).

| Navegador | de capacidad | *SDK | RESTO | CLI | *MCP | Notas |
| --- | --- | --- | --- | --- | --- | --- |
| Propagar uno objeta de confirmó *keyframes a través de una secuencia, entonces reseña y aceptar | apoyado: el *annotator es *Propagar de *keyframes* #panel, sobre las rutas de RESTO | experimentales: *`SequenceLabeling` es en *`visionset.inference`, fuera de *`visionset.kernel.services.__all__` | soportado ([*contract](#sequence-auto-labeling-over-rest)) | apoyado: *`sequence propose`, *`sequence show`, *`sequence review`, *`sequence accept`, *`sequence cancel` ([*contract](#sequence-auto-labeling-on-the-cli-and-mcp)) | apoyado ([*contract](#sequence-auto-labeling-on-the-cli-and-mcp)) | Nada está escrito antes de *`accept`, el cual es todo  o ninguno; una vez una semilla está editada o eliminó cada propuesta no todavía aceptado lee *`stale`, y aceptar es 409 *`PROPOSAL_STALE` o, para una semilla eliminada, 404 *`ANNOTATION_NOT_FOUND` |
| *Recompute una propagación después de un *keyframe la corrección | apoyada: el editor  **Repropagate afectó marcos*, sobre la ruta de RESTO | experimental: *`SequenceLabeling.refresh`, en *`visionset.inference` como el resto de *`SequenceLabeling` | soportado ([*contract](#sequence-auto-labeling-over-rest)) | apoyado: *`sequence refresh` ([*contract](#sequence-auto-labeling-on-the-cli-and-mcp)) | apoyado ([*contract](#sequence-auto-labeling-on-the-cli-and-mcp)) | Reestrena sólo el afectó marcos y escribe nada; nunca empezado para la persona; una corrección después de que  hace sus propuestas *`stale` |
| SAM 2.1 llevando *keyframes a través de propuestas de secuencia | experimentales | experimentales | experimentales | experimentales: *`sequence propose`, *`sequence refresh` | experimental | Los cuatro puntos de asistencia [admitidos para *propagation](architecture/backend/model-admission.md#sam-21-mask-propagation); otros modelos fallan el corridos con *`SEQUENCE_SESSION_UNSUPPORTED`, excepto el [construidos-en estand-*in](inference.md#the-built-in-stand-in-and-what-it-is-for) en revisión *`sequence`, el cual sigue nada |
| SAM 2.1 propagación de máscara como seguir modo (*`mask_propagation`) | inutilizable, ningún asunto de seguir todavía | inutilizable, ningún asunto de seguir todavía | inutilizable, ningún asunto de seguir todavía | inutilizable, ningún asunto de seguir todavía | inutilizable, ningún asunto de seguir todavía | Rechazado con *`TRACKING_MODE_UNSUPPORTED` en cada superficie; el navegador lo asoma *withheld |
| Pistas, propuestas de pista por asociación de detección, y su aceptación | soportada | soportado: *`TrackService` edita pistas y lee y acepta propuestas; empezando un corrido de la pitón es *`visionset.inference.propose_tracks`, experimental | soportado | soportado: *`track ...` | apoyado | El *overlap regla  *`iou_threshold`, *`max_gap` y *`minimum_track_length` en cada superficie |
| *Gated asociación (moción, aspecto, ambigüedad) y oclusión *`gaps` | inutilizable, ningún asunto de seguir todavía | experimental: *`AssociationParameters.gating`, un *kernel modelo de ámbito corrido a través de *`visionset.inference`, tampoco en el público *SDK la superficie | inutilizable, ningún asunto de seguir todavía | inutilizable, ningún asunto de seguir todavía | inutilizable, ningún asunto de seguir aún así | Ninguno del seis *gating los campos está llevado por RESTO, el CLI o *MCP; el CLI  *`track accept-proposals` lee *`gaps` sólo de una mano-lima de propuestas escritas, porque *`track propose` nunca *emits les. Ve [*gated *association](annotations.md#gated-association-motion-appearance-and-ambiguity) |
| *Re-identificación después de un vacío largo; descubrimientodeobjeto nuevo y perdido sigue | inutilizable, ningún asunto de seguir todavía | experimental: *`reidentify` y *`discover` es *kernel funciones de ámbito, no separar del público *SDK la superficie | inutilizable, ningún asunto de seguir todavía | inutilizable, ningún asunto de seguir todavía | inutilizable, ningún asunto de seguir todavía | Entregado como *kernel código sólo; ve [*re-*identifying](annotations.md#re-identifying-an-object-that-reappears) |
| Siguiendo identidad *metrics (cambios de identidad, *IDF1, *HOTA) | inutilizables, ningún asunto de seguir todavía | experimental: *`score_tracking` es un *kernel función de ámbito, no separar del público *SDK la superficie | inutilizable, ningún asunto de seguir todavía | inutilizable, ningún asunto de seguir todavía | inutilizable, ningún asunto de seguir todavía | Ve [evaluando siguiendo *identity](annotations.md#evaluating-tracking-identity) |
| *Dataset *embeddings de ventajas y confirmó regiones, y sus descriptors | inutilizables, ningún asunto de seguir todavía | apoyado | soportado | soportado: *`embed run`, *`embed list` | Descriptors | soportados sólo en *MCP, nunca los valores |
| *Embedding evidencia de un *dataset: actual, *stale y los vectores desaparecidos | inutilizables, ningún asunto de seguir todavía | apoyado | soportado | soportado: *`dataset embeddings` | soportado | Leído-único; nada es *recomputed o eliminó. Ve [*embedding *evidence](quality.md#embedding-evidence) |
| Un índice de vector exacto encima almacenó *embeddings: complexión, reconstruye y la consulta | inutilizable, ningún asunto de seguir todavía | apoyado: *`VectorIndexService` | inutilizable, ningún asunto de seguir todavía | inutilizable, ningún asunto de seguir todavía | inutilizable, ningún asunto de seguir todavía | Aguantado en memoria y nunca escrito a disco ([*decision](architecture/decisions/a-vector-index-is-an-exact-scan-over-stored-embeddings.md)). Las otras superficies logran uno a través de búsqueda de semejanza, el cual construye él por búsqueda |
| de Semejanza de la llamada por la imagen o la región | inutilizables, ningún asunto de seguir todavía | apoyado | soportado | soportado: *`embed search` | soportado | Exacto *cosine sobre actual almacenó vectores, y #ninguno carreras de modelo. Ve [semejanza *search](quality.md#similarity-search) |
| búsqueda de texto Semántico | inutilizable, ningún asunto de seguir todavía | apoyado | soportado | soportado: *`embed search --text` | soportado | inglés sólo, con el par de/texto de imagen admitido (*SigLIP 2); las consultas multilingües son *unverified. Ve [texto *search](quality.md#text-search) |
| *Embedding las proyecciones | apoyadas: el *Analytics vista  *embedding mapa, con el *default los parámetros | apoyados | soportados | soportados: *`dataset projection` | soportado | Sembró *PCA a dos dimensiones encima como máximo 500 *sampled vectores; un cuadro, nunca una semejanza. Ve [*embedding *projection](quality.md#embedding-projection) |
| informe de Calidad de un *dataset, una emisión o un objetivo de exportación | apoyado: borrador e informes de emisión, como el resumen | soportado | soportado | soportado: *`dataset quality`, *`release quality` | apoyado | el resumen del navegador es un [pretendido *limit](#intended-limits) |
| Imagen-señales de calidad (empaña, exposición, resolución) | inutilizable, ningún asunto de seguir todavía | apoyado | soportado | soportado: *`dataset image-signals` | apoyado | Por imagen; el *Analytics cubos de vista les (*`image_quality_distribution`). Ve [imagen *signals](quality.md#image-signals) |
| *Embedding *outliers | inutilizable, ningún asunto de seguir todavía | apoyado | soportado | soportado: *`dataset outliers` | apoyado | Por vector; el *Analytics cubos de vista los marcadores (*`embedding_score_distribution`). Hasta 500 almacenó vectores por llamada; cada bandera es una señal . Ve [*embedding *outliers](quality.md#embedding-outliers) |
| Anotaciones de sospechoso de suministró predicciones y las #sello duplicadas | inutilizables, ningún asunto de seguir todavía | apoyado | soportado | soportado: *`dataset suspect-annotations` | soportado | Ver [sospechoso *annotations](quality.md#suspect-annotations) |
| *Embedding-sospecha basada de *incorrect las anotaciones | inutilizables, ningún asunto de seguir todavía | inutilizable, ningún asunto de seguir todavía | inutilizable, ningún asunto de seguir todavía | inutilizable, ningún asunto de seguir todavía | inutilizable, ningún asunto de seguir todavía | *Embeddings está almacenado, pero ningún sospechoso-hallazgo de anotación les lee. Ve [qué es *weighed](quality.md#suspect-annotations) |
| informe de Ruptura de una emisión | apoyada: las acción y cuenta de ventaja de cada pliegue en la historia de emisión | soportada | soportado | soportado: *`release split-report` | soportado |  |
| *Analytics de composición y geometría: *`class_counts`, *`class_distribution`, *`split_breakdown`, *`image_dimensions`, *`object_count_histogram`, *`spatial_distribution` | soportado: el *Dataset sección  *Analytics la vista | soportada | soportado | soportado: *`analytics metrics`, *`analytics query` | apoyado | Dentro del [*analytics *bounds](#analytics-bounds) |
| *Analytics de *curation calidad: *`quality_issue_counts`, *`split_leakage`, *`diversity`, *`image_quality_distribution`, *`embedding_score_distribution` | soportado: el *Analytics vista, marcadores como histogramas y pares de ruptura como matriciales | soportados | soportados | soportados: *`analytics query` | apoyado | Dentro del [*analytics *bounds](#analytics-bounds). Un hallazgo es para una persona para revisar: nada está eliminado, fusionado o movido a otro pliegue |
| *Analytics de reseña: *`label_verification`, *`confidence_distribution`, *`review_queue`, *`review_status_breakdown`, *`reviewed_negatives` | soportado: el *Analytics la vista | soportada | soportado | soportado: *`analytics query` | apoyado | De almacenó #sello y progreso de trabajo sólo. Una confianza informada no es una probabilidad calibrada, y el *queue nunca acepta o edita una #sello |
| Las ocurrencias detrás de un *analytics cuenta (selección *tokens) | apoyado: el *Analytics la galería de la vista | soportado | soportado | soportado: *`analytics occurrences` | soportado | Rechazado como *stale una vez los movimientos de evidencia del alcance; consulta otra vez |
| Enviando una selección a la corrección | apoyada: el *Analytics vista, no del *embedding el mapa | apoyado: *`CorrectionService` | soportado | soportado: *`analytics correct` | soportado | Un borrador de corrección por lote original; qué no puede ser corregido está contado por razón. Ve [corrigiendo un *analytics *selection](batches.md#correcting-an-analytics-selection) |
| *Analytics que predicciones de necesidad: *`disagreement`, *`class_confusion`, *`precision_recall` | inutilizable, ningún asunto de seguir todavía | inutilizable, ningún asunto de seguir todavía | inutilizable, ningún asunto de seguir todavía | inutilizable, ningún asunto de seguir todavía | inutilizable, ningún asunto de seguir todavía | *Catalogued, y siempre contestó *`unavailable`: ninguna predicción está almacenada para un *dataset o una emisión |
| que Compara dos selecciones, o dos emisiones | apoyadas: *Compara* en el *Analytics la vista | soportada | soportado | soportado: *`analytics compare` | apoyado | Una selección *token o una etiqueta de emisión es el *baseline; ve [*analytics](analytics.md) |
| Comparar predicciones con confirmó las anotaciones | inutilizables, ningún asunto de seguir todavía | experimental: *`PredictionComparisonService` no es en *`visionset.kernel.services.__all__` | inutilizable, ningún asunto de seguir todavía | inutilizable, ningún asunto de seguir todavía | inutilizable, ningún asunto de seguir todavía | Ve [comparando *predictions](quality.md#comparing-predictions-with-confirmed-annotations) |
| Cercano-la detección duplicada | inutilizable, ningún asunto de seguir todavía | apoyado | soportado | soportado: *`embed near-duplicates` | bytes | Idénticos soportados, y grupos de almacenó vectores sobre un umbral  escoges, como máximo 1,000 vectores. El *Analytics la vista asoma el separado *`diversity` métrico en cambio. Ve [cercano-duplicado *limits](quality.md#near-duplicate-limits) |
| Unicidad e informe de representatividad | inutilizables, ningún asunto de seguir todavía | apoyado | soportado | soportado: *`dataset representativeness` | apoyado | Por vector; el *Analytics cubos de vista los marcadores (*`embedding_score_distribution`), el cual *`diversity` no computa. Ve [el *report](quality.md#embedding-uniqueness-and-representativeness) |
| los subconjuntos representativos Diversos | inutilizables, ningún asunto de seguir todavía | apoyado | soportado | soportado: *`dataset subset` | apoyado | Un preestreno:  recomienda y nunca aplica. Ve [*embedding *subsets](quality.md#embedding-subsets) |
| Semejanza-secuencia y ruptura basadas el escape | inutilizable: un [pretendido *limit](#intended-limits) | soportado | inutilizable: un [pretendido *limit](#intended-limits) | soportado: *`release split-leakage` | apoyado | Sobre una emisión con una receta de ruptura. Cada hallazgo es para una persona para revisar: nada está reasignado. Ve [partido *leakage](quality.md#split-leakage) |
| sugerenciasdeanotación Desaparecida de suministró las predicciones | inutilizables: un [pretendido *limit](#intended-limits) | soportado | inutilizable: un [pretendido *limit](#intended-limits) | soportado: *`dataset missing-annotations` | Sugerencias | soportadas sólo; nada está escrito. Ve [desaparecido *annotations](quality.md#missing-annotations) |
| descubrimientodeobjeto Desaparecido dentro de una ventaja, lote, selección o liberar | inutilizable ([#1900*](https://github.com/Robomous/VisionSet/issues/1900)) | soportado | inutilizable ([#1901*](https://github.com/Robomous/VisionSet/issues/1901), [#1902*](https://github.com/Robomous/VisionSet/issues/1902)) | inutilizable ([#1901*](https://github.com/Robomous/VisionSet/issues/1901), [#1902*](https://github.com/Robomous/VisionSet/issues/1902)) | inutilizable ([#1901*](https://github.com/Robomous/VisionSet/issues/1901), [#1902*](https://github.com/Robomous/VisionSet/issues/1902)) | Leído-único y *stateless; un lote abierto es *`editable`, obra resuelta o congelada *`diagnostic`. Ve [descubrimiento dentro de un *scope](quality.md#discovery-within-a-scope) |
| reseña queaprendeActiva *queues de suministró los candidatos | inutilizables, ningún asunto de seguir todavía | apoyado | soportado | soportado: *`dataset review-queue` | apoyado | Un *ranking sólo; nada es *labeled o escrito, y #ninguno carreras de modelo. Ve [reseña *queues](quality.md#review-queues). El *analytics *`review_queue` es un separado *ranking de almacenó Fusible |
| de #sello y *deduplicate predicciones de candidato | inutilizables, ningún asunto de seguir todavía | experimental: *`fuse_candidates` es un *kernel función de ámbito, no en *`visionset.kernel.services.__all__` | inutilizable, ningún asunto de seguir todavía | inutilizable, ningún asunto de seguir todavía | inutilizable, ningún asunto de seguir todavía | Boxea candidatos sólo; cada otra forma está mantenida. Nunca saca existir #sello |
| Texto-apuntó propuestas bajo vuestras frases propias | inutilizables, ningún asunto de seguir todavía | experimental: *`visionset.inference.propose`, fuera de *`visionset.kernel.services.__all__` | soportado | soportado: *`inference propose --phrase` | apoyado | En una conexión que ofrece *`text_detect`. Ve [frases *mapped a *classes](visual-prompts.md#phrases-mapped-onto-classes) |
| las propuestas apuntaron por una clase es revisó ejemplos (*`visual_prompt`) | inutilizables, ningún asunto de seguir todavía | experimental: *`visionset.inference.propose_from_examples`, fuera de *`visionset.kernel.services.__all__` | inutilizable, ningún asunto de seguir todavía | inutilizable, ningún asunto de seguir todavía | inutilizable, ningún asunto de seguir aún así | Ningún modelo embarcado declara *`visual_prompt` todavía. Ve [pidiendo con revisado *examples](visual-prompts.md#asking-with-reviewed-examples) |
| sugerencias de Punto de un modelo que corre en este navegador | experimental: *Navegador* en la elección del editor de donde un modelo corre | inutilizable, ningún asunto de seguir todavía | inutilizable, ningún asunto de seguir todavía | inutilizable, ningún asunto de seguir todavía | inutilizable, ningún asunto de seguir todavía | Nunca reemplazado por el servidor sin pedir. Su un modelo es [pendiente *admission](inference.md#browser-models-and-their-status). Ve [escogiendo donde un modelo *runs](architecture/frontend/ui-core.md#choosing-where-a-model-runs) |
| Siguiendo o propagación con un modelo que corre en este navegador | inutilizable, ningún asunto de seguir todavía: *el navegador* está asomado discapacitado | inutilizable, ningún asunto de seguir todavía | inutilizable, ningún asunto de seguir todavía | inutilizable, ningún asunto de seguir todavía | inutilizable, ningún asunto de seguir aún así | Ningún modelo de seguir para el navegador está publicado, tan las secuencias corridas en las sesiones |
| de secuencia de Navegador de servidor con anulación y recurso limita | experimentales: *`createSam21SequenceRuntime` del privado *`@visionset/browser-inference` el envase | inutilizable, ningún asunto de seguir todavía | inutilizable, ningún asunto de seguir todavía | inutilizable, ningún asunto de seguir todavía | inutilizable, ningún asunto de seguir aún así | La aplicación no lo utiliza, y no *graphs barco. Ve [secuencia *sessions](architecture/frontend/browser-inference.md#sequence-sessions) y [su *limits](architecture/frontend/browser-inference.md#limits) |
| Navegador *multi-enmarcar *embedding *cache | experimental: una opción del privado *`@visionset/browser-inference` el envase | inutilizable, ningún asunto de seguir todavía | inutilizable, ningún asunto de seguir todavía | inutilizable, ningún asunto de seguir todavía | inutilizable, ningún asunto de seguir aún así | Navegador-obra única. La aplicación pone ningún presupuesto de byte, así que  mantiene uno *embedding a la vez ([el *cache](architecture/frontend/browser-inference.md#a-bounded-embedding-cache)) |
| Salvó *curation las vistas | apoyadas, sin revisar y creando *`analytics_selection` las vistas sólo | apoyadas | soportados | soportados: *`curation view create/list/show/revise/run/freeze/status/delete` | soportado | Asomando una vista informa *stale evidencia y *recomputes nada. Ve [*curation *views](curation.md) |

### *Analytics *bounds

El soportado *analytics control de filas dentro de estos *bounds en cada superficie. El contrato lleno es en
[*analytics](analytics.md).

- **Cada llamada lee el alcance entero.** Una consulta, y cada página de una selección, lee cada
  miembro del *dataset  tronco (una anotación leída por miembro) o la emisión es manifiesta.
  *`limit` Y *`offset` atado la respuesta, no el leído, y nada es *cached entre llamadas.
- **Las imágenes descodificaron: como máximo 1,000.** *`quality_issue_counts` Y *`image_quality_distribution`
  descodificar imágenes, así que  contestan sólo en *`compute` modo. Encima 1,000 imágenes después de los filtros, una consulta contesta *`unavailable` sin
  descodificación cualquier cosa, y una #martillo-abajo es 422 *`ANALYTICS_TOKEN_INVALID`. Estrecho él con clase,
  geometría o filtros de ruptura.
- **Los vectores compararon: como máximo 500.** *`diversity`, *`embedding_score_distribution`, y
  *`split_leakage` con un *`embedding_model`, comparar cada par de almacenado vectoresdeventaja entera en Pitón pura, así que el tiempo crece con la
  plaza de su número: aproximadamente 3 segundos para 500 vectores de 768 dimensiones en un portátil, por página
  de consulta y por #martillo-abajo página. Encima 500 la consulta es *`unavailable`. Ningún vector está computado por una
  consulta, y vectores de región no son comparados.
- **Un cero no es una factura limpia.** Exacto-*hash *`split_leakage` sobre una emisión cortada por una receta de ruptura
  siempre lee cero, porque la receta mantiene los bytes idénticos en uno pliegan, y
  *`DUPLICATE_CONTENT` sobre un *dataset  el tronco es siempre cero, porque un proyecto aguanta una ventaja
  por contentar *hash. Tampoco dice que #ninguno dos imágenes miran igualmente.
- **Emisiones  no reseña récord.** *`label_verification`, *`review_queue`,
  *`review_status_breakdown` y *`reviewed_negatives` respuesta *`unavailable` sobre una emisión.
- **Límites de consulta.** *`bins` 2 a 64, *`limit` 1 a 200 cubos, como máximo 16 clases en un filtro, y
  una selección *token de como máximo 8,192 caracteres. Un *token es tampoco secreto ni una autorización.

### Protocolos de evaluación

El contrato y la evidencia detrás de cada *tier:

- **El contrato de secuencia** es *`SequenceLabeling`
  ([un contrato para cada *operation](annotations.md#one-contract-for-every-operation)); RESTO, el
  CLI y *MCP añade transporte sólo ([sobre *REST](#sequence-auto-labeling-over-rest),
  [en el CLI y *MCP](#sequence-auto-labeling-on-the-cli-and-mcp)).
- **El *workflow las pruebas** corridas en CI  Pitón *suite, sobre un clip sintético con un estand-en modelo:
  *`tests/examples/test_sequence_workflow.py` (*SDK y RESTO) y
  *`tests/examples/test_sequence_workflow_cli_mcp.py` el paseo propone, reseña, acepta y un repetido
  acepta, *stale rechazo después de un alfiler movido o una semilla eliminada, y un anuló corrido de quién contestó
  los marcos están aceptados, comprobando el enteros *workspace después de cada paso.
  *`tests/surfaces/families/sequences.py` Carreras cada operación y sus negativas en el *SDK, RESTO,
  el CLI y *MCP (anula no en *MCP) y compara las respuestas.
  *`frontend/ui-core/src/annotator/propagationWire.test.tsx` Paseos los ganchos de propagación del editor
  contra el RESTO intercambia aquel récord de escenarios, *`tests/fixtures/wire_sequences.json`: las
  peticiones el producto de riñas del escenario, cada respuesta aceptó, y cada negativa bajo el mismo
   código.
  *`tests/examples/test_curation_reports_read_only.py` Llamadas la calidad, imagen-señal,
  sospechoso-anotación e informes de ruptura y el *analytics encima todo cuatro superficies y comprueba que
  ninguna fila de base de datos o la lima almacenada cambiaron. *`tests/docs/test_executable_examples.py` Carreras los
  ejemplos en esta página, en [*curation](curation.md#examples) y en
  [*annotations](annotations.md#example-propose-review-and-accept-on-the-sdk).
- **Exactitud de modelo** no es alegada por aquellas pruebas.  Está medido por guiones, no superficies:
  [coche de secuencia-marcaje *benchmarks](performance.md#benchmarking-sequence-auto-labeling),
  [corrección humana *effort](performance.md#measuring-human-correction-effort) y
  [siguiendo *identity](annotations.md#evaluating-tracking-identity).

## Pretendió límites

El [apoyo *matrix](support-matrix.md#surfaces) nombres las asimetrías una emisión está juzgada encima.
[Atrás *compatibility](compatibility.md) dice lo que cada promesas de superficie a través de emisiones.

Uso las rutas siguientes cuándo una operación es disponible a través de una superficie diferente. Otros límites son en [*limitations](limitations.md).

| Vacío | Por qué  es un límite  | Qué para hacer en cambio |
| --- | --- | --- |
| **Un servidor-vídeo de lado *ingest necesidades *FFmpeg 6.1 o más nuevos en la máquina que carreras *VisionSet.** Sin él el CLI, *MCP y el RESTO rechaza un clip con *`VIDEO_DECODER_UNAVAILABLE`. | *VisionSet Nunca fardos o instala un descodificador; *FFmpeg es un programa de sistema opcional ([*decision](architecture/decisions/a-server-decoder-is-an-optional-system-program.md)). Los marcos son idénticos sólo para la misma complexión descodificadora y opciones, así que el *provenance lo graba como el *`materializer`. | Instala *FFmpeg, o importar el clip en el navegador, el cual descodifica localmente y necesita ninguno. Los marcos extrajeron en otro lugar y *ingested como *stills llevar ningún vídeo *provenance. |
| **#Ninguno medios de comunicación cargan sobre *MCP.** *`ingest` Toma una ruta en la máquina las carreras de servidor encima: un directorio, leído en su nivel superior sólo, o una lima de vídeo. | Un *stdio llamada de herramienta lleva *JSON, no una lima; los medios de comunicación es un *bulk traslado que RESTO (*`multipart` carga, entonces un *ingest trabajo) ya hace. | Puesto los medios de comunicación en la máquina del servidor, o cargar encima RESTO o el navegador. |
| **Ningún *dataset importación encima RESTO o en el navegador.** *`import` Y *`import_dataset` leído un directorio en la máquina *VisionSet carreras encima. | El resto No tiene ninguna ruta que toma un servidor-ruta de lado, porque  entregaría cada *token titular un arbitrario-el directorio leído, y  hay ningún cargar variante todavía. | Corrido *`visionset import` o el *MCP herramientas en aquella máquina. Ve [importación.*md](import.md). |
| **El informe de calidad del navegador es un resumen.** El *Dataset la sección asoma el *`draft` y *`release` informes' cuentas y hallazgos, pero no *`target` informe y ninguna evidencia *ids. | Una ventaja No tiene ninguna alocución de su propio en la aplicación para enlazar a, y el formato de qué un modelo pierde es ya la #panel de Exportación  *preflight. | Leído la evidencia o un *`target` informe encima RESTO, el CLI o *MCP. Ve [calidad.*md](quality.md). |
| ***MCP No saca una ventaja de un *dataset.**  hay no *`remove_dataset_asset` herramienta, con o sin *`--allow-destructive`. | Qué un *dataset tendría que contener es el juicio de una persona, no un paso en producir un, así que editando la afiliación del tronco no es un agente *workflow. Nada está destruido por un traslado, el cual es por qué él es un límite más que un *gated herramienta. Un agente puede todavía leído el registro de cambio con *`list_dataset_changes`. | *`visionset dataset remove-asset`, el navegador o *`DELETE /datasets/{id}/assets/{asset_id}`. Para fijar #sello más que caer un marco, abre un lote de corrección (RESTO, el navegador, *`visionset batch correct` o *MCP *`create_correction_batch`). Ve [*datasets](datasets.md#which-surface-reaches-curation). |
| ***API *tokens Es CLI-único, y *workspace la creación es la CLI  es o *MCP  *`init_workspace` sólo.** |  Obran en las limas propias de la máquina y *credentials, así que el RESTO y el navegador tienen ninguna ruta. *MCP  *`init_workspace` toma ninguna ruta:  inicializa sólo el *workspace el servidor resuelto en *startup, y rechaza un directorio que aguanta cualquier cosa. | *`visionset init`, *`visionset token ...`, o *`init_workspace`. |
| **Ninguna sugerenciadeanotación desaparecida encima RESTO o en el navegador.** | El informe está leído sólo y tiene ningún consumidor de navegador, así que una ruta crecería el publicado *API para nada. | *`visionset dataset missing-annotations`, *`get_missing_annotations` o *`QualityService.assess_missing_annotations`. Ve [calidad.*md](quality.md#missing-annotations). |
| **Ninguna ruptura-informe de escape encima RESTO o en el navegador.** | El informe está leído sólo y tiene ningún consumidor de navegador, así que una ruta crecería el publicado *API para nada. | *`visionset release split-leakage`, *`find_split_leakage` o *`QualityService.assess_split_leakage`. Ve [calidad.*md](quality.md#split-leakage). |
| **Ningún preestreno de ruptura encima RESTO o en el navegador.** | Un preestreno está leído sólo y tiene ningún consumidor de navegador, así que una ruta crecería el publicado *API para nada; el navegador lee un corte sólo después de un publicar. | *`visionset release split-preview` O *`preview_split`. Ve [emisiones.*md](releases.md#previewing-a-split). |
| **Ningún *workspace copia de seguridad, verifica o restaurar encima RESTO o en el navegador.** | Una copia de seguridad es una operacióndenivel anfitrión :  lee el *workspace directorio y escribe otro directorio en la misma máquina, y una ruta que tomó una ruta de destino entregaría cada *token titular un arbitrario-el directorio escribe. | *`visionset workspace backup` O el *MCP herramientas en aquella máquina. Ve [*workspaces.*md](workspaces.md#backup-verify-and-restore). |
| **Ningún *workspace control o recuperación encima RESTO o *MCP, o en el navegador.** | Ambos leído y escribir directorios de la máquina que controles el *workspace, y qué copia para mantener es una persona   decisión. | *`visionset workspace check` Y *`visionset workspace recover` en aquella máquina. Ve [recuperación.*md](recovery.md#a-workspace-whose-schema-drifted). |
| **El CLI anula sólo *pre-el marcaje y la secuencia proponen carreras, y *MCP únicos *pre-carreras de marcaje.** Otros trabajos de fondo el RESTO *API *queues (una exportación, una descarga de peso, un control de integridad, un cargar *ingest) está anulado con *`POST /background-jobs/{id}/cancel` sólo. | Un *pre-carrera de marcaje escribe #sello a un trabajo abierto, y cualquier superficie puede ser el  aquello lo empezó, así que cada superficie puede parar él por el trabajo *id  aguanta ([lotes.*md](batches.md#pre-labeling)). Una secuencia propone corrida está parado por su carrera *id: CLI *`sequence cancel` logra uno corriendo *anywhere, y un *MCP *`propose_sequence` la llamada para su propio cuándo la petición está anulada. Las otras filas son obra  un navegador o un cliente de RESTO lanzado y sigue; el CLI y *MCP corrido aquellas operaciones *inline y bloque encima les en vez de *queuing una fila (un *inline exportación y un siguiendo corrido todavía dejar su fila resuelta propia, así que uso de receta y *`track proposals` verles). | Anula encima RESTO; el navegador ofrece ningún anular para estos. |
| **Un control de integridad es un trabajo de fondo  encima RESTO y una llamada bloqueadora en el CLI y *MCP.** *`POST /inference/connections/{id}/check-integrity` Respuestas *`202` con un trabajo; *`inference check-integrity --json` y *`check_connection_integrity` respuesta cuándo el leído está hecho. | El CLI y *MCP tener ningún trabajador para entregar el trabajo a. El documento es igual cualquier manera: *`{connection_id, files_checked, bytes_read}` es el trabajo de RESTO  *`result` y las otras dos superficies' respuesta, y un averiado *snapshot es el mismo *`WEIGHTS_DAMAGED` negativa. | Urna *`GET /background-jobs/{id}` encima RESTO, o leer *`integrity_check` en la conexión. |
| ***MCP No ofrece** un trabajo *assignee (*`job assign` en el CLI), sacando una ventaja de un *dataset, la emisión manifiesta y la tarea lee, punto-sugerencias de clic, detección de clase, de fondo-el trabajo que sigue y un anular para cualquier cosa pero un *pre-carrera de marcaje, o abandonando un *pre-carrera de marcaje cuyo dueño no puede ser asomado vivo. | Cada cual es tampoco una persona  juicio, un leído demasiado grande de entregar un agente, u obrar un navegador sigue. [*mcp.*md](mcp.md#what-is-not-here-and-why) Da el razonamiento por herramienta. | La ruta de RESTO nombró allí; un abandonar es también *`visionset job abandon-pre-label`. |
| **Las #CLI ofertas ningún punto-sugerencia de clic y ninguna detección de clase.** | Ambos son el editor de anotación   preestreno (*`POST /inference/suggest`, *`POST /inference/detect`); *`inference propose` y *`inference accept` (y *`pre-label`) es la manera de pedir de la terminal un modelo para #sello sin un clic o un nombre de clase. | Uso el navegador o RESTO, o proponer y aceptar. Ve [*inference](inference.md#suggesting-a-shape-from-a-click). |
| **El navegador no adosa un mapa de profundidad.**  Asoma el mapa de una imagen como capa en el *annotator y sus cifras en la página de Imágenes, y lo saca, pero ninguna pantalla toma una lima de profundidad. | Un mapa de profundidad está medido, por un sensor o una tubería, y llega como lima junto a los cuadros  mide; nunca es dibujado, así que el editor tiene ninguna herramienta de profundidad ([*decision](architecture/decisions/a-depth-map-is-a-per-asset-raster-not-an-annotation.md)). | *`visionset depth set`, *MCP *`set_depth`, *`PUT /projects/{id}/assets/{asset_id}/depth`, una estimación de una conexión ofreció *`depth` (*`depth estimate`, *`estimate_depth`, *`POST .../depth/estimate`; su fuente es *`<model_id>@<revision>` y su origen *`estimated`, una estimación de modelo y no verdad de tierra), o una importación de *`depth-tiff` o *`kitti-depth`. |
| ***MCP Listados de ventaja llevan ningún originales *filename.** | Una ventaja está identificada por su *id y contentar *hash; el nombre  llegó debajo no es separar de su identidad. | Identificar una ventaja por *`asset_id`. |

### Proyecto y *dataset *curation

Cada *curation la operación estuvo decidida por superficie; ninguno de ellos queda como un *untracked vacío.

| Operación | CLI | *MCP |
| --- | --- | --- |
| Rebautizar un proyecto | ofreció: *`project update PROJECT --name NAME`; el *dataset está rebautizado con él y el *id nunca los cambios | ofrecieron: *`update_project` con *`name`, listado por *default porque un rebautizar destruye nada y rebautizando atrás deshace  |
|  Elimina un proyecto | ofreció: *`project delete PROJECT` estados el *cascade y pide, a no ser que *`--yes`; un *unanswered o residuos puntuales declinados con *`CONFIRMATION_REQUIRED` | ofreció: *`delete_project` con *`confirm: true`, listó sólo con *`--allow-destructive` |
| Sacar una ventaja del *dataset | ofreció: *`dataset remove-asset ASSET_ID --project P`, sin puntual, como el RESTO tiene no *`confirm` | un límite declarado, encima |
| Leído el *dataset  registro de cambio | ofreció: *`dataset changes --project P`, *paged con *`--limit` y *`--offset` | ofreció: *`list_dataset_changes`, *paged con *`limit` y *`offset` |

## Cómo los vacíos están aplicados

Los límites encima están comprobados, no sólo escritos. *`tests/surfaces/_coverage.py` Controles una fila por
operación, y *`tests/surfaces/test_surface_coverage.py` compara las filas con el generados
*OpenAPI documento, el CLI árbol de orden, el *MCP registro de herramienta y el público *SDK inventario
de servicio (el detrás de *`tests/fixtures/public_surface/sdk.json`). Para el *SDK, RESTO, el CLI
y *MCP, una fila dice uno de cuatro cosas:

| *Stance | Significado |
| --- | --- |
| *`Offered` | La superficie lo tiene, bajo la orden, herramienta o *SDK el miembro nombró; el nombre tiene que existir. |
| *`Intended` | Intencionadamente ausente.  Nombra un límite cuya frase todavía tiene que parecer en *`docs/content`. |
| *`Tracked` | Ausente por ahora, poseído por un asunto abierto. No una exención permanente. |
| *`NotApplicable` | Transporte-concreto;  lleva una razón. |

El *SDK está leído miembro por miembro más que por ruta, porque un método puede servir varias
operaciones y un servicio tiene métodos ningún adaptador tiene que espejo. *`tests/surfaces/_sdk_coverage.py`
Ata cada método de servicio público a exactamente uno de tres cosas: las filas de operación
 implementa (así que una fila es *`Offered` en el *SDK cuándo un miembro implementa él), una clase nombrada de *helper
(*`guard`, *`transaction`, *`lookup`, *`orchestration` o *`infrastructure`) aquello no es una operación,
o un *SDK-operación única con una razón (*`ReleaseService.member_asset_ids`, *`DatasetService.member_asset_ids`:
*bare *id listas que cada páginas de adaptador en cambio). Haciendas, generó modelos y clases de valor
no son operaciones. Una fila nada en el *SDK implementa estados por qué en su propios *`sdk` *stance;
operaciones como *pre-marcaje, propuestas, el catálogo de formato y los trabajos de fondo están
implementados en *`visionset.inference`, *`visionset.formats` y *`visionset.jobs`, fuera del
inventario de servicio regido, y decir tan.

*MCP Las herramientas están leídas en dos perfiles. *`visionset.mcp.main` Registros el destructivos *tier (eliminando
un lote, proyecto, conexión o receta) sólo cuándo el servidor está empezado para  dejarlo; el puesto aquello
es destructivo-único está declarado en *`_sdk_coverage.MCP_DESTRUCTIVE` y comparado con el
registro, así que una herramienta que es ausente por *default es *accounted para y una herramienta que silenciosamente acaece
*default, o destructivo-único, falla.

Una operación ofreció encima dos o más las superficies es *`Verified` (verbos de escenario nombrado en
*`test_cross_surface_parity.py` corridos lo encima cada superficie de ofrenda, el *SDK incluido) o *`Pending`,
poseído por un asunto. La ofrenda no es paridad: un *`Pending` la operación no es comparada, y más
las operaciones son *`Pending`. Un nuevo público *SDK método, ruta de RESTO, orden o herramienta sin fila o
atando, una fila u obligatorio cuyo objetivo desapareció, un límite cuya frase dejó el *docs, y un
*`Verified` operación que #ninguno carreras de escenario encima uno de sus superficies cada fallar una prueba, y
*`tests/surfaces/test_surface_coverage_enforcement.py` prueba cada cual uno hace. Un cambio que cierra un
vacío edita su fila en el mismo cambio.

Coche de secuencia-el marcaje está aguantado a una regla más estricta. Cada cual de sus operaciones corre un escenario en
cada superficie que lo ofrece, el *SDK  *`SequenceLabeling` incluido, o la fila nombra un límite o
una razón; un *`Pending` la paridad o un vacío seguido no es bastante. Un nuevo *`sequence` orden, herramienta
de secuencia, *`/sequence-proposals` ruta o público *`SequenceLabeling` el método falla hasta que  une una
fila de secuencia o está declarado *SDK-único con una razón. El editor de navegador es una quinta columna  para estas
filas, *`_coverage.EDITOR_SEQUENCE`: cada cual nombra el gancho que envía la ruta de RESTO de la fila, el cual la
prueba de editor *replays contra cambios la aplicación grabada (*`tests/fixtures/wire_sequences.json`,
corriente aguantada por *`tests/server/test_wire_fixtures.py`), o nombra un límite o una razón. El editor
no puede ofrecer un RESTO de operación  no, y un gancho en los dos módulos la puerta lee
(*`_coverage.EDITOR_SOURCES`) aquello envía una ruta de secuencia #ninguno nombres de fila falla.

El apoyo *tiers está comprobado también. *`tests/surfaces/test_support_tiers.py` Une las dos mesas de
esta página en las órdenes su CLI nombre de celdas y falla cuándo  discrepan sobre una superficie, cuándo
un *tier contradice las filas de cobertura, cuándo una secuencia o *curation la orden falta de cualquier
mesa, y cuándo un *`unavailable` la celda no da ningún asunto o límite. Qué órdenes tienen que parecer está
derivado de las familias de escenario y el *SDK encuadernaciones, no de una segunda lista. No pide
*GitHub si un asunto citado es todavía abierto.

## Operaciones destructivas

Cada superficie sigue una póliza, y el *kernel lo decide. Destruyendo un *lifecycle entidad, un
proyecto o un lote, toma *`confirm=True` y residuos sin él (*`CONFIRMATION_REQUIRED`); cada
superficie pide en su modismo propio y pasa la respuesta abajo. Sacando configuración que #ninguno puntos
de obra almacenados en toma no *kernel confirmación. *MCP Añade una puerta de su propio para un agente: cada
herramienta que saca una entidad entera queda fuera del listado a no ser que una persona empezó el servidor
con *`--allow-destructive`.

| Operación | Qué  destruye | RESTO | CLI | *MCP |
| --- | --- | --- | --- | --- |
| Eliminar un proyecto | el proyecto, su *schemas y borradores, fuentes, ventajas, anotaciones, lotes, trabajos, *preprocessing recetas, salvados *curation vistas, importaciones de vídeo, pistas y ocurrencias de marco, su *dataset y cada emisión, publicó unos incluidos (bytes de imagen almacenada están compartidos por contentar *hash y está mantenido) | *`?confirm=true` | *`project delete` estados el *cascade y pide a no ser que *`--yes` | *`delete_project` con *`confirm: true`, listó sólo con *`--allow-destructive` |
| Eliminar un lote | el lote, sus trabajos y su progreso; sus anotaciones no son eliminadas, pero ningún trabajo les logra más; un *`completed` el lote está rechazado cualquier *`confirm` dice | *`?confirm=true` | *`batch delete`, pide a no ser que *`--yes` | *`delete_batch` con *`confirm: true`, listó sólo con *`--allow-destructive` |
| Eliminar una conexión de inferencia | su configuración; las anotaciones mantienen su modelo *provenance | ninguna puerta | *`inference delete` pide a no ser que *`--yes` | *`delete_inference_connection`, listó sólo con *`--allow-destructive` |
| Eliminar un *preprocessing receta | la receta; cada exportación mantuvo su copia propia | ninguna puerta | *`recipe delete`, ningún puntual | *`delete_preprocessing_recipe`, listó sólo con *`--allow-destructive` |
| Eliminar un salvado *curation vista | la vista, sus revisiones y sus estados de reseña; nada una vista no | nombra ninguna puerta | *`curation view delete`, pide a no ser que *`--yes` | *`delete_curation_view`, listó sólo con *`--allow-destructive` |
| Eliminar anotaciones | el listó anotaciones, todo o ninguno | *`DELETE /jobs/{id}/annotations?id=...` | *`annotation delete JOB ID...` | *`delete_annotations` |
| Eliminar una pista | la pista; sus anotaciones sólo cuándo la llamada les pide | *`?with_annotations=` | *`track delete --with-annotations` | *`delete_track` con *`with_annotations` |
| Reescribir un modelo  *unreviewed #sello | el *`pre_labeled` #sello un nuevos corridos *supersedes | *`replace_model_labels` | *`--replace-model-labels` | *`replace_model_labels` |
| Eliminar una emisión publicada | ninguna superficie elimina uno en su propio; una emisión va sólo con su proyecto | - | - | - |

**La dos configuración elimina diferir por emerger a propósito.** Una conexión o una receta es
configuración, no obrar: nada almacenó puntos en él (las anotaciones mantienen su modelo *provenance y
cada exportación mantuvo su copia propia de la receta), así que el *kernel pide no *`confirm`. Qué cada
superficie añade es el consentimiento que #acceso su visita. El resto toma ninguno: un portador-*token la petición es la
titular   ley explícita propia, y el navegador pone su diálogo de confirmación propio delante de la ruta
(añadiendo un *`confirm` el parámetro rompería el cliente que ya pide). *MCP Es la visita
cuya riña no es el consentimiento de una persona, así que estas herramientas son ausentes del listado sin
*`--allow-destructive` y residuos sin *`confirm: true`. El CLI pide antes sacando una
conexión, cuyo *endpoint y *credentials no puede ser reconstruido de cualquier cosa almacenó, y no pide
antes de sacar una receta, el cual *`recipe show --json` y *`recipe create` reconstruir del imprimido
*spec. Una decisión para cambiar cualquiera de estos es una decisión sobre este párrafo, no sobre una orden
sola.

**Eliminando las anotaciones es el *annotator es edita bucle, no la destrucción de un *lifecycle entidad**,
y es la excepción escrita al *`confirm` regla (*`ConfirmationRequired` en
*`kernel/errors.py`). El mismo contrato se agarra RESTO, el CLI y *MCP, con nada añadido por cualquiera
 de ellos:

- **Explícito *ids sólo.** Cada anotación para sacar está nombrada por *id. Ninguna superficie elimina "cada
  anotación en una ventaja", "en un trabajo" o "en un lote". El más ancho *deletion es la lista una visita
  escribió fuera, o las anotaciones propias de una pista cuándo la llamada dice *`with_annotations`.
- **Todo o ninguno.** Uno desconocido *id, o una ventaja fuera del trabajo, rechaza la llamada entera y
  nada está sacado.
- **El escribir las puertas protegen obra revisada y liberada.** El lote tiene que ser *`in_annotation`
  (*`BATCH_NOT_IN_ANNOTATION`) y el trabajo no completado (*`JOB_FINISHED`). La ventaja todavía tiene que ser
  *`unannotated`, *`annotated` o *`pre_labeled` (*`ASSET_NOT_WRITABLE`), así que un *`accepted`,
  *`skipped` o *`review_pending` residuos de ventaja. Un lote completado nunca es escrito otra vez, y una
  emisión publicada es un congelado *snapshot que ninguna anotación *deletion logra.
- **Nada deshace un *deletion.** *Re-Añadiendo una #sello crea una anotación nueva con un nuevo *id.

Un agente es el  visita para quien un parámetro no es el consentimiento de una persona. *MCP Por tanto deja
el *`confirm`-*gated herramientas fuera de su listado a no ser que una persona empieza el servidor con
*`--allow-destructive` ([*mcp.*md](mcp.md#destructive-tools-are-not-offered-unless-you-ask)).
*`delete_annotations` Y *`delete_track` la estancia listada porque  son el editar bucle, así que el
consentimiento para ellos es la persona  instrucción, no una bandera. Un agente tendría que eliminar #sello únicas
 escribió en la misma tarea o etiqueta la persona lo pidió para sacar, y tendría que pedir primero, nombrando la
cuenta y las ventajas, antes de sacar etiqueta cualquiera más escribió.

## Un agente  *quickstart

Elegir la superficie vuestro cliente habla. Ambos corrido el mismo ciclo.

**#Cli** (imágenes quietas, el progreso único):

```bash
visionset init ./ws && export VISIONSET_WORKSPACE=$PWD/ws
visionset project create road-signs
echo '{"classes":[{"name":"sign","geometries":["bbox"]}]}' > schema.json
visionset schema apply schema.json --project road-signs
BATCH=$(visionset ingest ./incoming --project road-signs)
visionset batch approve "$BATCH" --jobs-of 100 --start
# label in the app, or pre-label with a model: visionset batch pre-label "$BATCH" CONNECTION
visionset batch complete "$BATCH" --promote
visionset release publish --tag v1.0 --project road-signs --split 0.7,0.15,0.15
visionset export --project road-signs --release v1.0 --target yolo11 --check
# exits 1 when consent is needed; only if the reported losses are acceptable:
visionset export --project road-signs --release v1.0 --target yolo11 --allow-lossy --out ./out
```

***MCP** (El mismo ciclo con herramientas de anotación): inicio el servidor con
*`visionset mcp`, entonces llamar *`create_project`, *`create_schema_version`, *`ingest`, *`approve_batch`,
entonces bucle *`next_pending_assets`, *`get_asset_image`, *`add_annotations`, entonces *`finish_batch`,
*`promote_batch`, *`publish_release`, *`export_release`. [*mcp-*walkthrough.*md](mcp-walkthrough.md)
Carreras  acaba para acabar.

## Identificadores

Un proyecto está dirigido por su **nombre o su *id**. Lotes, los trabajos y las ventajas están dirigidos por ***UUID**
sólo; las órdenes que crea o listarles huella el *ids.

## Cuándo algo está rechazado

Resto, *MCP, y CLI *JSON negativas de ámbito de informe de salida con un código estable. Ver el
[código de error *reference](error-codes.md) para significados y opciones de recuperación.
