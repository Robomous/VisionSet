# El *MCP servidor

*VisionSet Usos [Contexto de Modelo *Protocol](https://modelcontextprotocol.io) sobre *stdio. Un agente puede
correr el entero *workflow - crear un proyecto, declarar un *schema, *ingest y **inspeccionar** imágenes,
escribir anotaciones, promueve, publica, verifica, y exportación - sin un navegador, cliente de HTTP, o
código de Pitón.

El *MCP el servidor es el cuarto cliente  del *kernel utilizado por el *API, CLI, y *SDK.  Presenta
#ninguno decisiones de ámbito; las reglas siguieron por las otras superficies aplican sin cambios.

```bash
visionset mcp --workspace ~/datasets/road-signs
```

## Configurando un cliente

El cliente empieza el servidor y comunica sobre *stdin y *stdout. Pase *`--workspace` en
las riñas de servidor o poner *`VISIONSET_WORKSPACE` en el entorno. Por ejemplo:

```json
{
  "mcpServers": {
    "visionset": {
      "command": "visionset",
      "args": ["mcp"],
      "env": { "VISIONSET_WORKSPACE": "/home/you/datasets/road-signs" }
    }
  }
}
```

*`python -m visionset.mcp.main` Es el mismo servidor sin el *pre-control de vuelo, para un cliente que
no puede correr un guión de consola.

### Como un agente *plugin

Claude Código, Códice y *Gemini CLI puede instalar *VisionSet como *plugin en cambio:  empieza *`visionset mcp`
y añade ocho *workflow destrezas. *Gemini Instala de un archivo adosó al *GitHub Emisión. Claude Código y el códice instalan de *`main`, el cual clava
el *`VERSION` en *`main`, así que un instalar entre un golpe de versión y el *PyPI carga puede no *bootstrap.
*Copilot #Cli instala el Claude Código *plugin, pero que sus inicios de servidor es *unverified. El *plugin
reutilizaciones un compatibles *`visionset` ya instalados para ti y *otherwise complexiones un entorno
privado de su propio, sin *GPU extras y sin tocar cualquier entorno del vuestro. El
instalar pasos, las versiones comprobadas y los límites son en
[*`agent-plugins/README.md`](https://github.com/Robomous/VisionSet/blob/main/agent-plugins/README.md#install).
Cursor, *OpenCode y cada otro cliente utiliza la configuración encima.

### Las herramientas destructivas no son ofrecidas a no ser que  pides

*`delete_project`, *`delete_batch`, *`delete_inference_connection`, *`delete_preprocessing_recipe` y *`delete_curation_view` es **ausente del listado** a no ser que el servidor estuvo empezado
con *`--allow-destructive` (o, para la forma de módulo, *`VISIONSET_MCP_ALLOW_DESTRUCTIVE=1`):

```json
{ "command": "visionset", "args": ["mcp", "--allow-destructive"] }
```

*Startup La configuración controla cuáles eliminan herramientas un *MCP el cliente puede llamar. Una vez registrado,
cada herramienta todavía aplica sus reglas de confirmación propias. Un agente puede suministrar un parámetro
de confirmación él, así que habilita estas herramientas sólo para sesiones donde el cliente puede actuar el
correspondiente *deletions.

*`visionset mcp` Huellas qué postura  empezó con, en *stderr junto al *workspace.

*`delete_annotations` Y *`delete_track` es siempre listó: sacando #sello por *id es el
*annotator es edita bucle, *guarded por el trabajo es escribir puertas. La póliza entera, superficie por superficie, es
en [destructivo *operations](surfaces.md#destructive-operations).

*`visionset mcp` Conjuntos *`VISIONSET_MCP_ALLOW_DESTRUCTIVE` para su servidor de la bandera sólo, así que un
*`1` ya en el entorno del cliente no ofrece estas herramientas; las armas variables sólo la
forma de módulo.

**Qué #CI controles contra la rueda instalada.** De un directorio laborable fuera del repositorio,
[*`tests/packaging/test_installed_conformance.py`](../../tests/packaging/test_installed_conformance.py)
inicios *`visionset mcp` como reales *stdio *subprocess, envía *`initialize` y *`tools/list`, y
afirma que cada *stdout la línea es un *JSON-*RPC el marco y la pancarta es en *stderr; aquello los cuatro
eliminan las herramientas son ausentes por *default, presente con *`--allow-destructive`, ausente cuándo sólo la
variable está puesta para *`visionset mcp`, y presente cuándo  está puesto para *`python -m visionset.mcp.main`;
y que un *`mcp/` o *`visionset/` el envase plantado en el directorio laborable no es importado
([#1308*](https://github.com/Robomous/VisionSet/issues/1308)).

*`visionset mcp` Resuelve el *workspace con la precedencia llena documentada en
[*workspaces.*md](workspaces.md) - *`--workspace`, entonces *`$VISIONSET_WORKSPACE`, entonces el más cercano
*workspace en o por encima del directorio laborable - y entonces **declara** la respuesta en el entorno,
así que el servidor  empieza no puede discrepar con él. También abre un *workspace aquello existe antes
empezando cualquier cosa, el cual corre cualquier migración pendiente y gira un corrupto, más nuevo o no-directorio
*workspace a uno sentencia en una terminal en vez de una negativa dentro de primera llamada de herramienta del agente.

**Un sitio sin *workspace todavía no para el servidor.** Un cliente informa un servidor que salidas como
fallados, esconde su *stderr y *caches el fallo, tan *`visionset mcp` inicios en todo caso. Sus herramientas
contestan *`NOT_A_WORKSPACE`, cuya pista nombra *`init_workspace`, y una vez un *workspace existe las obras
de llamada próximas sin retomar ([*decision](architecture/decisions/the-mcp-server-starts-without-a-workspace.md)).

**Un agente está confiado en como el usuario quién empezó el servidor.** Sus herramientas toman rutas en esta máquina y
ley con aquel usuario  *filesystem acceso, así que corrido un *untrusted agente en un *sandbox. El
[amenaza *model](security.md#cli-and-stdio-mcp-operator-trust) listas qué es y no es *gated.

**Ningún *token está implicado.** Un *token autentica un cliente de HTTP; un agente que logra este servidor es
ya dentro del *sandbox el *workspace define, y  hay nada más allá para probar.
 hay no *token-herramientas de administración tampoco, para la razón [*auth.*md](auth.md) Da: *minting un
*credential es un privilegio-*escalation primitivo señalado en el agente  propio *sandbox, y un agente está
"asomado exactamente una vez" es un *transcript.

Para el mismo ciclo como sesión más que una remisión - cada llamada en el orden un agente lo
cumple, y qué doce agente real corre hizo con él - ver
[*mcp-*walkthrough.*md](mcp-walkthrough.md).

## Las herramientas

Las herramientas abajo están agrupadas por *workflow. El [herramienta generada *reference](mcp-tools.md) listas
los nombres de herramienta exactos, parámetros, y las descripciones sirvieron a clientes.

### Proyectos y *schema

| | |
| --- | --- |
| *`create_project` | Marca un proyecto y el vacío *dataset aquello es su tronco . |
| *`list_projects` | Todo en este *workspace. |
| *`get_project` | El proyecto, su *dataset *id, y qué lejos su obra tiene. |
| *`update_project` | Rebautizar el proyecto (su *dataset sigue), cambio la descripción, o ambos. Una descripción vacía lo aclara. Un rebautizar no es *gated:  destruye nada y rebautizando atrás lo deshace. |
| *`get_schema` | Las clases, la versión activa, y cada versión que existe. |
| *`compare_schema_versions` | Qué una versión hizo a otro. Escribe nada. |
| *`preview_schema_change` | Lo que un cambio propuesto haría. Escribe nada. |
| *`list_geometries` | Las clases de geometría esta complexión puede almacenar, por nombre. |
| *`list_blocking_assets` | Los marcos cuyas anotaciones un cambio propuesto  huérfano, *paged. Escribe nada. |
| *`create_schema_version` | Aplicar uno. *`allow_destructive` Para un cambio de estrechamiento. |
| *`get_schema_draft` | La versión un proyecto es escritura quieta , compartido y revisión-estampó; *`SCHEMA_DRAFT_NOT_FOUND` cuándo nadie ha empezado uno. |
| *`set_schema_draft` | Escribir el borrador entero, creándolo cuándo ninguno existe. *`revision` Residuos un *stale escribe. |
| *`publish_schema_draft` | Turno el borrador a la versión próxima, y aclararlo. *`allow_destructive` Para un cambio de estrechamiento. |
| *`clear_schema_draft` | Echar el borrador fuera sin editorial lo. Destruye obra compartida; nada lo recupera. |

### Fuentes y *ingest

| | |
| --- | --- |
| *`ingest` | Un directorio local de *stills en, o de punto-escáners de nube con un *`frame`, un lote fuera - ninguno cuando nada nuevo estuvo leído y no *`batch_name` estuvo dado. *`batch_id` Añade a un borrador de existir lote del proyecto en cambio (y excluye *`batch_name`: dando ambos es *`VALIDATION_ERROR`, como es encima RESTO), *`source_name` nombres la fuente. Síncrono; la respuesta es *`visionset.wire.ingest_outcome`, el documento *`visionset ingest --json` huellas también. *`~` Está expandido. Una ruta de lima del vídeo está descodificada por el descodificador de vídeo del sistema, con opcional *`ranges` y *`sample_count`; ve [*ingest.*md](ingest.md#server-side-video-ingest). |
| *`list_sources` | Las carpetas un proyecto estuvo construido de, y los clips una importación de navegador declarada para él - leído-único, ambas clases. |
| *`backfill_thumbnails` | *Render Preestrenos que falta. |
| *`inspect_import` | Qué importando un *labeled *dataset de un directorio local haría y gota. Escribe nada. |
| *`import_dataset` | Un *labeled *dataset de un directorio local en, uno lote aprobado fuera, #sello como *`import` *provenance. Residuos una pérdida hasta *`consent_lossy` nombres su clase. Síncrono, con progreso. Ve [importación.*md](import.md). |

### Lotes

| | |
| --- | --- |
| *`list_batches` | Obra excepcional, con progreso. |
| *`get_batch` | Un lote: estatal, *schema alfiler, progreso, trabajos. |
| *`create_batch` | Inicio un borrador sobre un conjunto escogido de las ventajas de un proyecto. |
| *`add_batch_assets` | Poner ventajas a un borrador. |
| *`remove_batch_assets` | Tomar ventajas fuera de un borrador. Elimina nada. |
| *`approve_batch` | Lo congela, alfiler el *schema, cortado él a trabajos. *`start: true` Abre él para anotación en la misma llamada, y *`started` en la respuesta dice si aquello pasó. |
| *`start_batch` | Abierto él para anotación. |
| *`get_pre_label_plan` | Qué clases un corridos de una conexión pediría aproximadamente, el cual lo dejaría fuera, y lo que formas  escribe. |
| *`pre_label_batch` | Pedir un modelo para etiquetar cada *untouched ventaja de un lote, uno corrido por trabajo abierto; un resultado por trabajo. Bloques hasta que  está hecho, enviando notificaciones de progreso. |
| *`pre_label_project` | Igual, sobre cada lote abierto de un proyecto o el nombrado unos; un resultado por trabajo abierto. Bloques hasta que hechos, enviando notificaciones de progreso. |
| *`repin_batch` | Movimiento su *schema alfiler a la versión activa actual. |
| *`list_batch_assets` | Qué es en él, *paged, con el trabajo y el progreso de cada ventaja. *`job` Lo angosta a los marcos de un trabajo. |
| *`complete_batch` | Lo cierra, una vez cada trabajo es completo. *`promote: true` Movimientos el acabó ventajas al *dataset en la misma llamada, y *`promoted` en la respuesta les cuenta. |
| *`finish_batch` | Cerrar cada trabajo inacabado y entonces el lote, en uno da un paso, una vez cada ventaja está resuelta. Todo o nada: una negativa deja cada trabajo como  era. *`promote` Tan en *`complete_batch`; *`jobs_completed` cuentas los trabajos  cerró. |
| *`promote_batch` | Movimiento el acabó ventajas al *dataset. |
| *`create_correction_batch` | Inicio un borrador que corrige un completado uno. |

Un lote nace de un *ingest en el caso normal, y las tres herramientas de composición son para
el otro un: eligiendo un subconjunto a mano, el cual es lo que  una persona que comisaría en un cliente de galería hace y lo que un
agente que hace las mismas necesidades de obra. Todo tres es *`draft` sólo, porque aprobación pasada el lote
es ya cortado a los trabajos — ven [lotes.*md](batches.md).

*`approve_batch`, *`complete_batch` y *`finish_batch` cada cual toma el paso próximo del paseo como parámetro, en el
*`job_started` principio abajo: un movimiento un agente pidió está hecho e informado, nunca hecho detrás
lo. *`start: true` En *`approve_batch` es *`start_batch` en la misma llamada, y *`promote: true` en
*`complete_batch` o *`finish_batch` es *`promote_batch` en la misma llamada; *`started` y *`promoted` en las respuestas dicen
qué cada cual , así que un agente que lee sólo la respuesta sabe cuáles declaran el lote es en y cuántas
 ventajas introdujeron el *dataset - *`promoted` es cero cuando nada estuvo pedido para mover y cero
otra vez cuándo el tronco ya aguantó cada ventaja, desde entonces el ascenso es una unión . El primer paso
comete antes del segundo está intentado: una negativa es el segundo paso   propio, y  deja el
lote donde el primer paso puso él - *`approved`, o *`completed` - cuál *`get_batch` confirma. El
 negativa el compuso las formas cumplen en la práctica es aprobación   propio, un proyecto sin *schema,
el cual deja el lote un borrador. *`start_batch` Y *`promote_batch` es sin cambios para una visita que
quiere los pasos aparte.

### Trabajos y anotaciones

| | |
| --- | --- |
| *`get_job` | Estado, cuentas, el lote y *schema  contesta a, y el *pre-etiquetar corrido  asoma ([cuál *one](batches.md#pre-labeling)). |
| *`next_pending_assets` | El bucle primitivo: qué queda para anotar. |
| *`pre_label_job` | Pedir un modelo para etiquetar cada *untouched ventaja del trabajo  aguantas. Bloques hasta que  está hecho, enviando notificaciones de progreso. |
| *`cancel_pre_label` | Parón el *pre-el marcaje corrido en marcha en un trabajo, *whichever la superficie lo empezó; respuestas *`get_job`  forma. Anulando un *`pre_label_*` la petición para su propio corrido la misma manera, entre marcos enteros. |
| *`validate_pipeline` | Control una especificación de tubería contra el *workspace  conexiones, alfileres y ofertas, y regresar su contenido-derivó *id. Carreras ningún modelo. |
| *`propose_annotations` | Pedir un modelo qué lo etiquetaría encima una ventaja de un trabajo. Escribe nada; geometría en los píxeles nativos de la ventaja. |
| *`accept_proposals` | La tienda seleccionó propuestas, todo o ninguno, tan *`pre_labeled` (*default) o, cuándo una persona les acepta, *`annotated`. Nunca reemplaza una #sello almacenada. |
| *`list_project_assets` | Cada ventaja en el proyecto, *paged - incluyendo un sacado de cada lote. *`source_id` Lo angosta a una fuente. |
| *`get_asset` | Una ventaja  *metadata, sin bytes de imagen. |
| *`list_asset_batches` | Cada lote que lleva una ventaja, afiliación más vieja primero. |
| *`get_asset_points` | Un punto-los puntos de escáner de nube, adelgazados a como máximo 20000, en el marco propio del escáner. |
| *`get_asset_image` | **Cariz en los píxeles.** Ve abajo. |
| *`get_calibration` | La calibración de cámara de una fuente, o de una ventaja (su *override y el aquello aplica). Exactamente uno de *`source_id` y *`asset_id`. Ve [fuentes.*md](sources.md#camera-calibration). |
| *`set_calibration` | Estado la calibración de una fuente, o *override él para una ventaja; reemplaza entero. Rechaza uno medido en otra medida, y reemplazando un que 3#D #sello resuelven a con un diferentes un. |
| *`clear_calibration` | Sacar la calibración de una fuente o una ventaja  *override. Rechazado mientras 3#D #sello quedarían sin uno o caería atrás a un diferente un, o cuándo una ventaja caería atrás a una calibración de fuente de otra medida. |
| *`get_depth` | El descriptor del mapa de profundidad de una ventaja de imagen: medida, cuenta de píxel válido, gama en metros y fuente, nunca las muestras. *`DEPTH_NOT_FOUND` Cuándo  lleva ninguno. |
| *`set_depth` | Adosar el mapa de profundidad de una ventaja de imagen de una lima en esta máquina, reemplazando muy  llevó. Un 16-mordió la imagen necesita *`scale` y *`invalid_value`; *`convention="ray"` necesidades una calibración. Cada conversión vuelve en *`losses`. El mapa está grabado *`imported`, o *`measured` con *`measured=true`. |
| *`estimate_depth` | Adosar la profundidad unas estimaciones de modelo para una ventaja de imagen, grabó *`estimated`. La conexión tiene que ser ofrecida *`depth` (una conexión local a un punto de asistencia comisariado admitió tan métrica), más *`UNSUPPORTED_TASK`. La fuente del mapa es *`<model_id>@<revision>`: la estimación del modelo, no una medida. Sobre un mapa medido o importado  está rechazado con *`DEPTH_WOULD_REPLACE_SUPPLIED` a no ser que *`replace_supplied=true`, el cual es la persona   decisión. |
| *`clear_depth` | Sacar el mapa de profundidad de una ventaja de imagen; una emisión que congeló  mantiene su copia. Ninguno no es un error. |
| *`list_asset_annotations` | Qué es ya en una ventaja, con *ids para editar. |
| *`add_annotations` | Escribir #sello. Todo o ninguno. |
| *`update_annotations` | Reemplazar #sello al por mayor, por *id. Todo o ninguno. |
| *`delete_annotations` | Sacar #sello, por *id sólo. Todo o ninguno. Ninguna confirmación; ve [destructivo *operations](surfaces.md#destructive-operations). |
| *`set_asset_progress` | Decir una ventaja es *`skipped`, o moverlo *otherwise. |
| *`confirm_pre_labeled` | Mantener las #sello de un modelo en cada *`pre_labeled` ventaja de un trabajo, oculto: cada cual acaece *`annotated` (nunca *`accepted`) y lee *`bulk_confirmed`. *Skips Reseña humana; sólo cuándo la persona pide. |
| *`complete_job` | Lo cierra, una vez cada ventaja está resuelta. |

####  hay no *`start_job`: el primero escribir lo empieza

Un trabajo mueve *`pending → in_progress → completed`, y sobre esta superficie **nada te pides para hacer
el primer movimiento**. Cada herramienta que #sello o resuelve marcos para una persona - las tres herramientas
de anotación, *`set_asset_progress`, *`confirm_pre_labeled`, las herramientas de aceptación *`accept_proposals`,
*`accept_track_proposals` y *`accept_sequence_proposals`, y *`complete_job` él - inicios un
*`pending` trabajo en el camino en, y cada uno de ellos publica ***`job_started`** en su respuesta, así que el
movimiento es un hecho   estás dicho más que uno aquello pasa detrás te. *`job_started` Es *`false` en cada llamada más tardía.

El inicio es **parte  del escribir**:  pasa dentro del escribir es transacción propia
(*`JobService.starting_on_write`), así que un escribir aquello está **rechazado** - una anotación desconocida *id, una
ventaja cuyo marcaje es encima, un lote cerrado, un *unsettled *`complete_job` - hojas un *`pending` trabajo
*`pending`, y su error *envelope tiene ningún inicio para informar. *`update_annotations` Y
*`delete_annotations` residuos una lista vacía, y *`add_annotations` trata uno como ningún-*op aquello empieza
nada (*`job_started: false`, *`total: 0`), tan hace un *`set_asset_progress` al estatal la ventaja
ya controles. Una confirmación sin enmarcar para confirmar y una aceptación de las propuestas ya
almacenadas empieza un *`pending` trabajo, a pesar de que no escriben ninguna #sello.

Único *`pending` movimientos. Un trabajo que es ya *`in_progress` - incluyendo un otra visita empezada
mientras esto escribe decidía - informes ningún inicio; un *`completed` uno queda
 sólo aquí y entonces **rechazado por el escribir es puerta propia** - *`JobFinished` (409
*`JOB_FINISHED`), desde entonces #439 - así que el coche-empezar tampoco *re-abre obra acabada ni esconde la
negativa detrás de un *`InvalidTransition` de su propio. Un trabajo cuyo lote no es *`in_annotation`
residuos exactamente como siempre hizo: la puerta de lote está comprobada primero, así que un lote cerrado no es
tranquilamente marcado tan el ser obró encima.

***`pre_label_job` Empieza nada**, y el dos seguidor-*outs construido encima él  no tampoco. Las herramientas que
edita pistas, como *`start_track`, *`observe_track` y *`delete_track`, no empieza un trabajo tampoco.
Coche-el inicio graba que alguien está obrando el trabajo, y un modelo  *unattended el pase es
nadie  obrándolo: las #sello aterrizan *`pre_labeled` para una persona para tomar encima, así que un trabajo *pre-*labeled
y no todavía abierto es todavía *`pending`, y la primera anotación escribe lo empieza tan siempre hizo.
*`accept_proposals` Empieza uno: un agente que escoge las propuestas para una ventaja está obrando el trabajo.

*`complete_job` Inicios un trabajo también, el cual no es redundando: un lote de corrección corta encima
ya-*labeled las ventajas abre plenamente resueltas (ve [lotes.*md](batches.md)), así que su trabajo puede ser
acabado sin edita en absoluto y no otro escribe nunca lo habría logrado.

Esto es una **decisión  sobre esta superficie**, no sobre el modelo. *`JOB_TRANSITIONS` Es sin cambios y
ambos *hops todavía pasar por el mismo embudo; el RESTO *API y los #CLI mantienen su inicio explícito,
porque el *annotator la página es lo que  RESTO de paseos y él ha siempre empezó un trabajo cuándo un humano abre
uno, mientras un CLI  *explicitness es su contrato. #109 tiene las medidas: dos de #36  doce
agente real corre *labeled un trabajo entero y entonces hubo *`complete_job` residuos, habiendo tenido ninguna razón para
empezar él - escribiendo era *gated en el *lote* y no en el trabajo, así que nada en el bucle forzó la
llamada hasta el fin. #439 ha desde entonces añadió una puerta de trabajo, pero  cambia ninguno de este: *`pending` es un
*estado* abierto, así que el primero escribir todavía empieza el trabajo  anda a.

### Pistas

Una pista sigue uno objeta a través de las ocurrencias de marco de un vídeo, imagen-secuencia o punto-nube-fuente de secuencia, observando una
anotación ya dibujada en cada (ve
[anotaciones.*md](annotations.md#a-track-observes-annotations-an-annotation-knows-nothing-of-tracks)).

| | |
| --- | --- |
| *`list_frame_occurrences` | Las #puesto de una fuente de secuencia y la ventaja cada cual descodificó a, en orden de #puesto. |
| *`list_asset_occurrences` | Las ocurrencias de una ventaja en cada fuente de secuencia  sienta en, por inscripción de fuente entonces #puesto: qué fuentes' las pistas lo pueden observar. |
| *`list_tracks` | Las pistas de una fuente, cada cual con sus observaciones. Dónde una pista *id proviene. |
| *`get_track` | Una pista por *id, con sus observaciones y clase, sin listar las pistas de la fuente. |
| *`get_track_status` | Las observaciones de una pista contaron por el progreso su control de ventajas en un lote; *`settled` sólo cuándo el lote aguanta cada observación de una pistanovacía y cada cual está resuelto. |
| *`create_track` | Una pista vacía de una clase el activo *schema declara, en un vídeo, imagen-secuencia o punto-nube-fuente de secuencia. |
| *`start_track` | Crear una pista de la clase de una anotación y observar la anotación con él, en uno escribe: una negativa deja no pista vacía. La clase está juzgada contra el lote está clavado versión . |
| *`observe_track` | Adosar una anotación dibujada en la ventaja de una ocurrencia, a través del trabajo que lo lleva. Un *`pre_labeled` la ventaja está rechazada: una persona edita o lo confirma primero. |
| *`unobserve_track` | *Detach Una observación; las estancias de anotación. |
| *`unobserve_tracks` | *Detach Varias observaciones en una transacción, todo o ninguno; la estancia de anotaciones. |
| *`set_track_class` | Rebautizar una pista y cada anotación  observa, en una transacción. |
| *`merge_tracks` | Absorber uno sigue a otro de la misma fuente, clase y tipo de geometría. |
| *`split_track` | Cortado una pista en una ocurrencia; respuestas *`{kept, created}`. |
| *`delete_track` | Eliminar una pista, y sus anotaciones con *`with_annotations`. Ninguna confirmación. |
| *`propose_tracks` | Corrido un detector sobre una gama de una secuencia y enlazar sus cajas a pistas. Escribe nada al *dataset; la carrera está grabada como trabajo, como CLI *`track propose` récords su carrera. |
| *`get_track_proposals` | Leído las propuestas de un acabados siguiendo corridos de un trabajo, para un *`propose_tracks` llamada cuya respuesta estuvo perdida. Escribe nada. |
| *`accept_track_proposals` | La tienda propuso pistas como la aceptación de la persona, todo o ninguno. Sólo en una persona  explícito decir-tan. |
| *`propose_sequence` | Llevar uno objeta de su confirmó *keyframes a través de una gama de una secuencia, en un requerido *`direction`. Escribe nada al *dataset y acepta nada; la carrera está grabada como trabajo, como CLI *`sequence propose` récords su carrera, y anulando la petición mantiene el contestado enmarca' propuestas. |
| *`refresh_sequence_proposals` | *Recompute Un corrido después de una persona corrigió su *keyframes, reestrenando sólo los marcos la corrección afecta y llevando el resto. Escribe nada al *dataset; la carrera está grabada como trabajo, como CLI *`sequence refresh` récords su carrera. |
| *`get_sequence_run` | Leído un proponer o *refresh carrera de un trabajo: su estado, *`done` de *`total` marcos, y sus propuestas una vez lo completados o estuvo anulado; un *refresh carrera también su *`refresh` cambios. Escribe nada. |
| *`review_sequence_proposals` | Leído cada propuesta  *`pending`, *`accepted`, *`rejected` o *`stale` estado, y las causas encontradas para un *`stale` uno en *`reasons`. Escribe nada; *`rejected` es la visita es y nunca almacenó. |
| *`accept_sequence_proposals` | Propuestas de tienda de un corridos como revisó #sello, todo o ninguno. Sólo en una persona  explícito decir-tan. |

Cada escribir pero *`create_track` nombres el trabajo que obra, y el trabajo tiene que llevar cada ventaja observada
los tactos de operación en un *writable progreso - un holding de trabajo algunos de las ventajas de una pista no pueden
reestructurar el resto. Ninguno de ellos empieza un trabajo: una observación necesita una anotación, y la
anotación escribe ya hizo.  hay no *`get_track`; cada escribir respuestas la pista entera.

### *Datasets, emisiones y exportación

| | |
| --- | --- |
| *`dataset_stats` | Saldo de clase en el tronco ahora mismo. |
| *`list_dataset_changes` | El tronco es anexar-registro único, más viejo primero: cada ascenso que añadió ventajas y cada traslado. *Paged Con *`limit` (100 por *default, como máximo 1000) y *`offset`. Escribe nada. |
| *`publish_release` | Congelación él bajo una etiqueta, *immutably. *`split` Toma *`group_by: "group_label"` para mantener cada grupo de importación, como un *nuScenes escena, en uno pliega, o *`group_by: "sequence"` con *`block_size` para mantener cada bloque de un clip o la secuencia importada en una pliega (*`SEQUENCE_SPLIT_REFUSED` cuándo ninguna ventaja sienta en una secuencia o un pliegue serían vacíos). Residuos mientras un lote abierto aguanta *unreviewed obra; *`allow_unreviewed` es el consentimiento del humano. |
| *`list_releases` | Todo publicó, con cuentas y *hashes. |
| *`list_release_assets` | Las ventajas una emisión congeló, *paged, con el pliegue de cada un; *`split` angosta a un pliegue. |
| *`list_asset_releases` | Las emisiones que congeló una ventaja. |
| *`verify_release` | *Re-*hash Cada *blob unos nombres de emisión. |
| *`preview_split` | Lo que una ruptura cortaría si el *dataset estuvo publicado ahora, sin editorial: el *dataset cuentas, el *unreviewed-cuenta de ventaja y el mismo informe como *`get_split_report` bajo *`report`. Almacena nada y es provisional; rechazado para qué *`publish_release` rechazaría, y no comprueba una etiqueta. *`split` Toma la receta, *`allow_unreviewed` consentimientos como *`publish_release` hace. |
| *`get_split_report` | Lo que el corte de receta de la ruptura de una emisión: ventajas, unidades y anotaciones por clase para cada pliegue, la acción pedida y real, y *`warnings` (estable *`code` y *`message`, un conjunto abierto). Ninguna ventaja *ids. Una emisión sin receta está rechazada con *`NO_SPLIT_RECIPE`. |
| *`get_quality_report` | Qué es mal con un *dataset (ningún *`tag`), una emisión (*`tag`) o una emisión para una exporta contexto (*`tag` y *`target` o *`format`): asuntos por *`severity`, cada cual con un estable *`code`, *`remedy`, *`count`, *capped ordenado *`evidence` y *`guard`, el código de error que residuos encima él hoy o *null para un control sólo las marcas de informe.  Lee y nunca fija, y no puede juzgar si una #sello es bien. Ve [*quality](quality.md). |
| *`search_similar` | El *dataset las imágenes más cercanas una ventaja, o las regiones más cercanas la región de una anotación, por su vector almacenado actual bajo el modelo comisariado; *`tag` búsquedas las imágenes de una emisión. Filtros y *`exclude_self` angostar los candidatos antes de *ranking; cada golpe lleva un *cosine *`score` en [-1, 1], más alto es más cercano, y las páginas llevan *`next_cursor`.  Cambia nada, y para una ventaja o tema de región no corre ningún modelo. Con *`text` (y *`kind`)  busca por una descripción inglesa en cambio: una consulta de texto corre el comisariado *SigLIP 2 torre de texto, una vez, y el texto nunca es almacenó; ve [texto *search](quality.md#text-search). |
| *`find_near_duplicates` | Las imágenes que comparten un contenido digiere, y grupos de imágenes o regiones cuya corriente almacenó los vectores bajo el modelo comisariado son al menos *`threshold` en *cosine par por par, con los pares a través de grupos como *`bridges`; *`tag` compara las imágenes de una emisión. No corre ningún modelo y elimina o mueve nada. Ve [cercano *duplicates](quality.md#near-duplicates). |
| *`find_split_leakage` | Pares de las ventajas de una emisión en dos pliegues diferentes que puede ser una muestra: bytes idénticos, una secuencia, clip o #sello de grupo, o vectores de imagen almacenados actuales del modelo comisariado al menos *`threshold` en *cosine, cada hallazgo con toda la evidencia  aguanta. Paresdepliegue mismo nunca son listados, *`near_duplicate_status` dice cuándo los vectores no fueron comparados, y *`shared_sequence_status` donde las #puesto de clip estuvieron leídas. *`evidence` Listas los hallazgos únicos que aguantan las clases  nombra, para lograr duplicados cercanos *ranked abajo muchos hallazgos de secuencia. No corre ningún modelo y reasigna nada; una emisión sin receta está rechazada con *`NO_SPLIT_RECIPE`. Ve [ruptura *leakage](quality.md#split-leakage). |
| *`get_embedding_evidence` | Qué miembros de un proyecto  *dataset lleva actual, *stale o ningún vector bajo el modelo comisariado y una regla de región, *provenance por revisión de modelo, y como máximo 20 *stale vectores cada con un *`reason`. Un *stale el vector es evidencia , no un defecto; no lee ningún peso y cambia nada. Ve [*embedding *evidence](quality.md#embedding-evidence). |
| *`get_embedding_outliers` | Almacenó vectores de un proyecto  *dataset a diferencia de sus vecinos, bajo el modelo comisariado: un Local *Outlier Factor y un malo más cercano-vecino *cosine distancia para cada, como máximo 20 *flagged filas con *`asset_id`, *`annotation_id`, *`occurrence_id` y un *`reason`, y un *`status` aquello dice cuándo demasiado pocos o demasiados vectores estuvieron juzgados. Cada bandera es *`info`, no un defecto confirmado; no corre ningún modelo y cambia nada. Ve [*embedding *outliers](quality.md#embedding-outliers). |
| *`get_embedding_representativeness` | Qué único y qué representativo un proyecto es almacenó los vectores son bajo el modelo comisariado, por grupo (el entero *dataset, o cada clase con *`group_by=label_class` para vectores de región): grupos con medida, acción y *medoid, *`coverage`, como máximo 20 *`most_unique` y *`least_represented` rema cada cual con *`asset_id`, *`annotation_id`, *`occurrence_id`, ambos marcadores y un *`reason`, y *`missing` miembros sin vector. Cada marcador es *`info`, no un defecto, y un grupo demasiado pequeño o más de 500 vectores no es puntuados; no corre ningún modelo y cambia nada. Ve [*embedding unicidad y *representativeness](quality.md#embedding-uniqueness-and-representativeness). |
| *`get_embedding_projection` | Una proyección bidimensional reproducible de un proyecto es almacenó vectores bajo el modelo comisariado: *`points` con *`x`, *`y`, *`asset_id`, *`annotation_id`, *`occurrence_id` y *`label_class` (para *`kind=asset` la anotación y la ocurrencia son *null, así que unos mapas de selección a ventajas), un sembrados *`limit` muestra que mantiene *`min_per_class` de cada clase de región, *`current`, *`sampled`, *`stale`, *`unusable`, *`compared` y *`missing`, un *`digest` con *`parameters` y *`runtime` aquello identifica un *stale proyección, y *`quality` con *trustworthiness y varianza explicada. Distancia en el plano no es semejanza, y el *`note` dice tan;  está leído-único y corre ningún modelo. Un desconocido *`method` o un parámetro malo está rechazado con *`INVALID_PROJECTION_PARAMETERS`. Ve [*embedding *projection](quality.md#embedding-projection). |
| *`get_embedding_subset` | Un preestreno de *`budget` diverso almacenó vectores de un proyecto  *dataset bajo el modelo comisariado, escogido por *`kcenter` o *`facility`, con *`min_per_class` y *`max_per_class` para vectores de región: *`picks` en orden con *`asset_id`, *`annotation_id`, *`occurrence_id`, *`rank`, *`label_class`, *`distance` y un *`reason`, *`classes` con *`short` unos primero, *`quality` y el *`random` y *`stratified` *`baselines`  está medido en contra, y *`missing` miembros sin vector. *Unsatisfiable Los constreñimientos están rechazados con *`INVALID_SUBSET_PARAMETERS` y los números. Sólo recomienda: nada está seleccionado, movido, eliminado o reasignó. Ve [*embedding *subsets](quality.md#embedding-subsets). |
| *`get_image_signals` | Empaña, exposición y resolución de cada imagen en un proyecto  *dataset: por código de señal, *capped *flagged ventaja *ids con el valor medido y el umbral. Cada señal es *`info`, un hecho medido y no un defecto confirmado; los umbrales son riñas opcionales .  Lee y nunca rehusa cualquier cosa. Ve [imagen *signals](quality.md#image-signals). |
| *`get_suspect_annotations` | Revisado *dataset #sello que la evidencia dice puede ser mal, *ranked por marcador: *`class` y *`geometry` las sospechas de las predicciones pasaron en, y *`duplicate` #sellodeclase misma encima una ventaja. Cada hallazgo lleva una razón, el modelo (*null para un duplicado) y un marcador en [0, 1]; cada uno es una sospecha , no un error confirmado. No corre ningún modelo y cambia nada. Ve [sospechoso *annotations](quality.md#suspect-annotations). |
| *`get_missing_annotations` | Objetos un modelo encontrado que ninguna #sello en un proyecto  *dataset portadas, de las predicciones pasaron en: *`missing` en una ventaja una persona juzgó, *`reviewed_negative` en un marco una persona confirmó vacía o dentro de un declarado negativo. Predicciones en ventajas nadie juzgó es sólo contado, y *`ignored` las regiones caen qué  aguantan. Cada sugerencia lleva el modelo, predicción y unidad *ids, la caja, una razón y un marcador en [0, 1]; cada uno es una sugerencia , no una omisión confirmada. No corre ningún modelo y cambia nada. Ve [desaparecido *annotations](quality.md#missing-annotations). |
| *`get_review_queue` | Candidatos de reseña en un proyecto  *dataset *ranked para una persona: *`candidates` pasado en, y los hallazgos y sugerencias de un *`suspect_report` y un *`missing_report`, por por separado normalizó *`uncertainty`, *`diversity` y *`coverage` bajo pesos y una semilla, con *`max_per_class` y *`max_per_sequence` tapones. *`reviewed` Los tonos quedan fuera a no ser que en *`reopen` o *`reopen_all`. Cada elemento lleva su fila, marcador, componentes, fuente de incertidumbre, distancia, *ids y una razón; el *queue récords sus parámetros, *`workspace_revision` y *`evidence_revision`. Cada elemento es un candidato , no un error confirmado. No corre ningún modelo y cambia nada. Ve [reseña *queues](quality.md#review-queues). |
| *`list_analytics_metrics` | El *analytics catálogo para un proyecto  *dataset (o una emisión con *`tag`): cada métrico  unidad, agrupaciones y si esta complexión lo computa. Ve [*analytics](analytics.md). |
| *`query_analytics` | Uno métrico sobre un proyecto  *dataset tronco, o una emisión con *`tag`: unidad, denominador, cobertura, *provenance, la revisión de evidencia y cubos en orden clave, como máximo *`limit` (*default 50, como máximo 200) con *`next_cursor`, cada cual con un *`selection.token`. Un *unserved métrico es *`status=unavailable` con una razón. Lee sólo. |
| *`compare_analytics` | Uno métrico encima dos lados de un proyecto, cada cual su tronco, una emisión (*`*_tag`) o una selección *token (*`*_selection`): ambos resultados llenos, *`compatible` con el *`incompatibilities` que *withhold cada delta, por-clave *`deltas`, y *`overlap` *tokens para el compartido y un-*sided ventajas. Los lados de dos proyectos son *`ANALYTICS_COMPARISON_REFUSED`. Lee sólo. Ve [*analytics](analytics.md#comparing-two-sides). |
| *`list_selection_occurrences` | La ventaja y marco-ocurrencia *ids detrás de una selección *token, *paged con *`limit` y *`offset`. Un *token cuyo alcance cambió es *`ANALYTICS_SELECTION_STALE`: consulta otra vez. |
| *`get_selection_correction_plan` | Qué enviando una selección a corrección crearía: uno recluta por lote original con su nombre final, qué es *`left_out` por razón, y *`can_create`. Lee sólo. Ve [corrigiendo un *analytics *selection](batches.md#correcting-an-analytics-selection). |
| *`create_selection_corrections` | Crear aquellos borradores, todo o ninguno, cada cual con su *`parent_batch_id`. *`NOTHING_TO_CORRECT` Cuándo cada ventaja queda fuera. #Ninguno cambios de emisión. |
| *`create_curation_view` | Salvar un [*curation *view](curation.md) en un proyecto: qué para computar (*`kind`), sobre el *dataset tronco o una emisión (*`tag`), con cada *default escrito al almacenado *spec. *`mode="frozen"` Lo computa ahora y mantiene su ordenado *ids. |
| *`list_curation_views` | Un proyecto está salvado *curation vistas, más viejos primero, cada cual con su cuenta de revisión. |
| *`get_curation_view` | La revisión de una vista, una página de su ordenó elementos, y su evidencia contra el *workspace ahora: *`fresh`, *`stale` o *`missing`. Nunca *recomputes. |
| *`revise_curation_view` | Añadir una revisión con un nuevo *spec; las revisiones más tempranas están mantenidas. |
| *`run_curation_view` | Computar una vista de consulta otra vez como revisión nueva; estados de reseña llevan encima por tono de elemento. Una vista congelada es *`CURATION_VIEW_FROZEN`. |
| *`freeze_curation_view` | Computar una vista  *spec y mantener el resultado ordenado como revisión congelada. |
| *`set_curation_item_status` | Marca un elemento *`pending`, *`reviewed` o *`skipped`. *Bookkeeping En la vista sólo: ninguna #sello, trabajo, *dataset o cambios de emisión. |
| *`list_formats` | Exportadores instalados, los cuales son disipados, qué cada cual puede escribir, y los objetivos  escribe para. |
| *`list_export_targets` | Los modelos una emisión puede ser exportada para, cada cual con el formato  resuelve a y sus pistas. |
| *`format_matrix` | Cada instalado *importer y exportador una vez por dirección, con sus geometrías, *lossiness y las pruebas grabaron para él ([verificación *matrix](architecture/backend/formats.md#verification-matrix)). |
| *`check_export` | Lo que un objetivo o un formato caerían de una emisión, antes de que escritura cualquier cosa. Exactamente uno de *`target` y *`format`; *`recipe` también comprueba que la receta puede correr, y cuenta lo que un *cropping *resize cortes fuera. *`include_classes` O *`exclude_classes` (nunca ambos) juzga la exportación de único algunas clases; una clase dejó fuera por la petición no es una pérdida. *`compatible` Es el veredicto de emisión; *`consent_required` es lo que *`export_release` necesidades *`allow_lossy` para. |
| *`assess_recipe` | Lo que un borrador *pre-procesando la receta haría a una emisión, antes de que  está salvado: el veredicto de cada paso por clase y geometría, entonces las imágenes la exportación escribiría o la negativa  contestaría con dado *`allow_lossy` (y *`include_classes` o *`exclude_classes`, sobre el retuvo anotaciones sólo), y para un equilibrando *spec las #sello de tren de cada clase antes de que y después de que. Nunca residuos para la receta él; el consentimiento es *`check_export`  respuesta. |
| *`export_release` | Escribir una emisión a un directorio local, para un objetivo o en un formato. *`dest` Es absoluto, fuera del *workspace, y vacío a no ser que *`allow_non_empty`; cada imagen es *hash-comprobó primero. *`allow_lossy` Dónde necesitado; *`recipe` aplica un *pre-procesando receta por nombre; *`include_classes` o *`exclude_classes` (nunca ambos) escribe sólo algunos de las clases de la emisión, numerados por las reglas propias del formato, y necesitar ningún *`allow_lossy`. |
| *`replay_export_report` | Si una exportación es aumentó las variantes son reproducibles aquí, de su *`visionset-export-report.json` solos (una ruta absoluta a la lima o su directorio): cada plan grabado derivó otra vez de la receta propia del informe, y el *codec y las #motor compararon con el instalados unos. *`outcome` Es *`match`, *`environment_differs`, *`mismatch` o *`unrecorded`. Abre no *workspace ([*replaying un *report](preprocessing.md#determinism-and-its-scope)). |
| *`list_augmentation_operations` | Cada *augmentation un paso de receta puede nombrar, una vez por registró *`(op, version)`: sus parámetros con amables, *default y gama, y las modalidades, geometrías y tareas  sirve ([el *registry](preprocessing.md#the-augmentation-registry)). |
| *`list_recipe_presets` | Listo-receta hecha *specs para empezar de, con las tareas y clases de #sello cada sirve ([*presets](preprocessing.md#presets)). |
| *`create_preprocessing_recipe` | Tienda un nombrado [*pre-procesando *recipe](preprocessing.md) en un proyecto: un *resize paso, *augmentation pasos, cuántos variantes cada imagen de tren coge, y un opcional *`balance` aquello les planea por imagen hacia cuentas de clase ([*balancing](preprocessing.md#balancing-classes)). |
| *`list_preprocessing_recipes` | Las recetas de un proyecto, cada cual con su entero *spec. *`name` Es lo que *`export_release` toma tan *`recipe`. |
| *`get_preprocessing_recipe` | Una receta por nombre, con su entero *spec. |
| *`update_preprocessing_recipe` | Reemplazar una receta  *spec totalidad, y rebautizar él con *`new_name`. Una exportación que ya corrió mantenido su copia propia del *spec, tan sólo la exportación próxima con aquel nombre está afectada. |

### Conexiones de inferencia

| | |
| --- | --- |
| *`get_inference_connection` | Una conexión por nombre o *id: origen, revisión, *runtime compatibilidad, admisión, capacidades y acciones. |
| *`list_inference_connections` | Cada conexión configurada, con *setup estado y acciones. |
| *`list_providers` | Las #motor de inferencia instaladas y los puntos de asistencia cada ofertas por nombre, para elegir un *`provider_id` y un modelo clavado de, más esta máquina  *runtime perfil y si cada modelo puede correr aquí, con la razón cuándo  puede no, y lo que el compartido *cache ya controles de cada revisión comisariada (*`weights_cache`, *`bytes_needed`), leído off-line. Los aparatos no son *probed aquí: *`runtime.device_probe.status` es *`not_probed`; *`visionset inference providers --probe-devices` les lista. |
| *`model_download_size` | Qué *fetching un modelo costaría, antes de que cualquier cosa *fetches lo. |
| *`create_inference_connection` | Configurar uno. Descarga nada, contacta nada. *`origin` Es opcional y *defaults por amable, tan encima RESTO. |
| *`download_connection_weights` | *Fetch Los pesos de una conexión local; *`repair: true` *re-*fetches averiado archiva sólo. Síncrono, enviando notificaciones de progreso en bytes. |
| *`check_connection_integrity` | *Re-Leer cada byte contra el *hub es digiere. Síncrono; respuestas *`connection_id`, *`files_checked` y *`bytes_read`, el resultado el RESTO récords de trabajo de fondo. |
| *`test_inference_connection` | Pedir una conexión de http  *endpoint qué  contesta, y grabarlo. Síncrono. |
| *`update_inference_connection` | Editar uno. El tipo no puede cambiar, y tampoco puede el modelo una vez la conexión está puesta arriba. Respuestas la conexión como el listado , su más tardío *`download` y *`integrity_check` incluido. |

Las herramientas que marca un *workspace coche-#sello-listo sin un navegador — el *SDK-primera mitad de la
página de Modelos (#421). Las conexiones son *workspace infraestructura, así que nada aquí toma un
proyecto, y el grupo sienta después del ciclo más que en él.  hay no *`get`: un *workspace
controles un *handful de las conexiones y el listado lleva el documento entero.
*`test_inference_connection` Pide una conexión de http  *endpoint qué  contesta y graba qué
volvió — la capacidad el *endpoint declarado acaece la conexión  *`capabilities`, y la
#motor que pedido acaece su *`provider_id`; ve [Pidiendo un *endpoint qué él
*answers](inference.md#asking-an-endpoint-what-it-answers). Una conexión local tiene no *endpoint para
pedir y está rechazado con *`INFERENCE_CONNECTION_NOT_TESTABLE`.

### Encuadres

| | |
| --- | --- |
| *`get_workspace_settings` | La versión, el *MLflow siguiendo estado y los valores del ejecutor de trabajo. Leído-único, ningún secreto. |

El mismo documento como *`GET /settings` y *`visionset settings --json`, describiendo el *MCP el proceso propio del
 servidor. Ve [experimento *tracking](tracking.md#reading-the-status).

### Creando el *workspace

| Herramienta | Qué él  |
| --- | --- |
| *`init_workspace` | Crear el *workspace este servidor está señalado en, cuándo  tiene ninguno. Toma un opcional *`name`, ninguna ruta. Un directorio que aguanta cualquier cosa está rechazada con *`WORKSPACE_NOT_EMPTY`, y un *workspace aquello existe con *`WORKSPACE_ALREADY_EXISTS`. La otra obra de herramientas en la llamada próxima. |

### *Workspace Copias de seguridad

| | |
| --- | --- |
| *`backup_workspace` | Escribir una copia de seguridad verificable de este *workspace a un directorio absoluto exterior lo aquello no existe o es vacío. Seguro mientras unas carreras de servidor en el *workspace. |
| *`verify_workspace` | *Re-*hash Una copia de seguridad contra su manifestar, o comprobar un *workspace  *blobs y base de datos. Leído-único; daño de informes más que rechazar. |
| *`restore_workspace` | Restaurar una copia de seguridad a un directorio fresco. *`WRITES`, no destructivo: nunca escribe a un directorio que aguanta cualquier cosa, así que  puede no *overwrite el vivo *workspace. |

Ninguno del tres abre el *workspace, así que ninguno lo emigra. Cada ruta tiene que ser absoluta, porque
un relativo uno resolvería en contra *wherever el cliente empezó este servidor. El formato, y qué
queda fuera de una copia de seguridad, es en [*workspaces.*md](workspaces.md#backup-verify-and-restore).

### Ofrecido sólo con *`--allow-destructive`

| | |
| --- | --- |
| *`delete_batch` | **Destructivo.** Saca un lote, sus grupos de tarea, sus trabajos y el por-progreso de ventaja encima les. Las **anotaciones sobreviven** - las #sello cuelgan de ventajas, no de lotes - y tan hacer las ventajas ellos. Un *`completed` el lote está rechazado cualquier *`confirm` dice. |
| *`delete_project` | **Destructivo.** Saca el proyecto, su *dataset, sus lotes, sus trabajos y sus anotaciones. Requiere *`confirm: true` también - el parámetro es sin cambios; qué cambiado es que la herramienta no es en el listado a no ser que alguien empezó el servidor para él. |
| *`delete_inference_connection` | **Destructivo.** Saca la configuración de una conexión de modelo y nada más: las anotaciones mantienen su modelo *provenance (la identidad está copiada en escribir tiempo), y *cached los pesos se quedan encima disco. Requiere *`confirm: true`. |
| *`delete_preprocessing_recipe` | **Destructivo.** Saca un *pre-procesando receta y nada más: cada exportación que utilizó  mantuvo su copia propia del *spec. Requiere *`confirm: true`. |
| *`delete_curation_view` | **Destructivo.** Saca un salvado *curation vista, sus revisiones y sus estados de reseña, y nada unos nombres de vista. Requiere *`confirm: true`. |

## *`get_asset_image`, y el marco de coordenada

Esto es la herramienta  que marcas un agente un *annotator más que un operador. Todo más mueve
filas alrededor; sin este uno un modelo puede conducir el entero *workflow y nunca ver qué  está
etiquetando, y *`add_annotations` con *`provenance: "model"` significa nada a no ser que el modelo miraba.

 Regresa la imagen **y cuatro números**, porque no son el mismo marco:

```json
{ "asset_id": "…", "width": 4032, "height": 3024, "format": "jpeg",
  "image_width": 256, "image_height": 192, "resolution": "thumbnail", "scale": 15.75,
  "scale_x": 15.75, "scale_y": 15.75 }
```

- *`width` / *`height` Es la medida propia de la **ventaja**, y aquello es el sistema de coordenada  cada
  usos de anotación. La geometría nunca es normalizada, en cualquier superficie.
- *`image_width` / *`image_height` Es qué era de hecho envió. El *default es el *cached preestreno,
  *capped en 256 en su borde largo, porque los bytes viajan *base64-codificados dentro de un solos
  *JSON-*RPC el mensaje y un original costarían un agente su ventana de contexto.
  Las mismas medidas también vueltas como bloque de texto junto a la imagen, así que un cliente que delanteros
  sólo *`content` al modelo todavía ve *`scale`.
- *`scale_x` / *`scale_y` Es los factores entre ellos, cada computados de la medida codificada en su
  eje propio. **Convertir una coordenada medida en la imagen regresada como *`native_x = x * scale_x` y
  *`native_y = y * scale_y` antes de escribirlo.** Los dos difieren porque el ancho
  y la cota del preestreno están redondeados a píxeles enteros independientemente: un 1000*x333 ventaja *previewed en 256*x85 ha
  *`scale_x` 3.90625 y *`scale_y` 3.91765, y utilizando el *x factor para *y pone el borde inferior en
  332.03 en vez de 333. La misma regla está enviada como frase en el bloque de texto junto a la imagen.
- *`scale` Está mantenido para compatibilidad y *equals *`scale_x`. No es válido para *y.

Aquella última línea es la razón entera  cuatro viaje de números en vez de dos. Un agente que medidas una
caja en un preestrenode256 píxeles y lo entrega *unscaled anotaciones de productos que es individualmente
verosímil y uniformemente incorrecto - incorrecto en una manera nada río abajo puede detectar, porque cada
número es en la gama y cada forma es bien formó.

*`full: true` Regresos los bytes originales en la medida propia de la ventaja, donde ambos factores son 1.

Una ventaja cuyo preestreno nunca ha sido *rendered - o cuyo *cached el preestreno ha ido del *blob
tienda - está rechazado, y la negativa nombra *`backfill_thumbnails`, el cual *renders lo otra vez del
original. Un relativo *`path` dado a *`ingest` está leído contra el directorio laborable del servidor e
informó atrás como un absoluto un. Una ventaja sin formato de imagen grabada tiene no tipo de medios de comunicación sinceros, así que sus
medidas vueltas con una explicación más que píxeles.

Un punto-el preestreno de ventaja de nube es su escáner visto de arriba (ve
[medios de comunicación.*md](media.md#point-cloud-scans)); *`width`, *`height`, *`scale`, *`scale_x` y *`scale_y` es *null, porque un escáner
tiene ningún marco de píxel para escribir en. *`full: true` Está rechazado para uno con *`UNSUPPORTED_MEDIA`.

## Cómo unos residuos de herramienta

 Hay **dos** formas de fallo, y diciéndoles aparte es deliberado.

Un ***malformed petición** - una riña el *schema residuos antes de las carreras de ente de la herramienta - vuelve
como un *MCP el error que lleva el mensaje propio de la biblioteca de validar, el cual nombra el campo de ofender
(*`classes.0.name`, *`annotations.2.geometry`). Esto es el *API  422, y  es un bug  en la llamada.

Una **negativa de ámbito** es una llamada exitosa normal  cuyo *payload es el error *envelope:

```json
{ "error": { "message": "…", "retry_with": "allow_destructive", "hint": null, "index": null,
             "code": "DESTRUCTIVE_SCHEMA_CHANGE", "detail": { "classes": ["car"] } } }
```

- *`message` Es el *kernel  frase propia.  Está escrito para ser leído, y un agente lee.
- *`retry_with` Nombres el parámetro que turnos esta llamada exacta a un exitoso un, o es
  *`null` cuándo nada hace. **Esto es qué a rama encima.** *`DESTRUCTIVE_SCHEMA_CHANGE` Es
  *retryable con *`allow_destructive` y *`SCHEMA_CHANGE_WOULD_ORPHAN` no es; encima HTTP aquellos son
  ambos 409 , y un cliente *branching en el estado  *retry el segundo un para siempre.
- *`hint` Es un paso próximo esta superficie puede sugerir donde el *kernel  la frase nombra un remedio un
  agente no puede lograr.
- *`index` Nombres qué elemento de una lista  enviaste es en falta, para la tres anotación escribe.
   Son todos -o-nada, así que nada aterrizado y  hay no resultado parcial para contar de - la
  #puesto es la cosa única  identificándolo.
- *`code` Y *`detail` es exactamente lo que el RESTO *API respuestas para la misma negativa - el código estable
  y la estructura  lleva (*`detail.blockers` en *`SCHEMA_CHANGE_WOULD_ORPHAN`,
  *`detail.compatibility` en *`LOSSY_EXPORT_NOT_CONSENTED`, …). *`detail` Es *`null` cuándo  hay
  ninguno. Ambos provienen uno *kernel mesa, así que las dos superficies no pueden discrepar.
  Una negativa esta superficie se hace - un *malformed *id, una ruta que no es un directorio, dando ambos
  o tampoco de *`target` y *`format` - lleva *`VALIDATION_ERROR`, los usos de RESTO del código para una
  riña la visita cogía mal, tan *`code` nunca es *`null`.

**Una conexión dice cómo para empezar antes de cualquier llamada.** *`initialize` Regresos *`instructions` - el orden
del *workflow, el error *envelope y la trampa de coordenada, en unas cuantas líneas - y el servidor
anuncia recursos un agente lee encima demanda: *`visionset://workflow`, el paseo-a través de, y cuatro
remisiones que control la prosa larga detrás de las herramientas más grandes así que sus descripciones se quedan debajo 1500
caracteres - *`visionset://pre-labeling` (*`get_pre_label_plan`, *`pre_label_batch`, *`pre_label_job`,
*`pre_label_project`, *`propose_annotations`, *`accept_proposals`), *`visionset://export` (*`check_export`, *`export_release`),
*`visionset://schema-changes` (*`preview_schema_change`, *`compare_schema_versions`) y
*`visionset://annotation-geometry` (*`add_annotations`, *`update_annotations`: las formas, y un
*polyline es por-vértice *`visibility`, el cual una actualización aclara a no ser que  es molestarse). Cada fines
de descripción con un *`Details:` puntero al  confía encima, y una prueba afirma cada *`visionset://` *URI una
descripción menciona está servido.

**Informando un problema.** *`visionset://reporting` Es el [informando *policy](reporting.md), y el
punto de instrucciones en él: cuándo un agente cumple un reproducible *VisionSet defecto o un material
*workflow vacío,  puede ofrecer la persona un asunto voluntario, reclutado y *sanitized, entregado con la
persona  propio *GitHub CLI sólo después de que  aprueban el texto exacto, o entregó encima con el asunto-enlace
de forma. El servidor sólo sirve el texto; no tiene ninguna herramienta que logra *GitHub. Con el agente *plugin,
el *`report` la destreza hace igual a través de un *helper que *redacts el borrador y rechaza texto cambiado,
como [un informe está publicado por el *person](architecture/decisions/a-report-is-published-by-the-person.md)
describe.
*`serverInfo.version` Es la versión instalada y cada herramienta tiene un *`title`. Una negativa que tiene un
paso próximo dice tan en *`hint`: *`JOB_NOT_COMPLETE`, *`BATCH_NOT_COMPLETE`, *`EMPTY_RELEASE`,
*`SCHEMA_NOT_FOUND` y *`MODEL_NOT_FOUND`. Un *kernel frase que nombres una acción de RESTO nombra la herramienta de esta
superficie en cambio: *`INFERENCE_CONNECTION_NOT_SET_UP` dice para llamar
*`download_connection_weights` o *`test_inference_connection` donde el RESTO y el CLI dicen
*`download_weights` o *`test_endpoint`.

**Cada herramienta declara qué  contesta.** Cada *`outputSchema` es la forma de resultado propio de la herramienta
**o** el *envelope encima, como dos *`anyOf` alternativas, así que un cliente que valida
*`structuredContent` acepta una negativa y todavía puede decir él de un resultado: un resultado nunca tiene un
superior-nivelar *`error` tono. Ambas formas están cerradas en el nivel superior (*`additionalProperties: false`; mapasdeforma libre como *`attributes` y *`detail` la estancia abierta), y el servidor
valida cada respuesta en contra les antes de enviarlo. *`get_asset_image` Declara sus
medidas la misma manera; su imagen viaja tan contenido junto a ellos.

**Una riña una herramienta no declara está rechazado, no caído.** Cada herramienta  *`inputSchema` dice
*`additionalProperties: false`, y un *misspelled nombre (*`job` para *`job_id`) falla la llamada con el
*SDK  error de riña propia - *`isError: true`, nombrando el campo, la misma respuesta un desaparecido o
*mistyped la riña coge - más que contestar un filtro la visita creyó estuvo aplicado.

**Cualquier cosa más un ente de herramienta cria llega en el mismo *envelope**, nunca como *bare error de protocolo.
Una anotación el escribir complexión de herramientas de vuestras riñas y que los residuos de ámbito es
*`VALIDATION_ERROR`, con los mensajes propios del modelo (*`provenance='model' requires model_ref`) y
nada escrito o empezó. Cada otro fallo - incluyendo un modelo el servidor se construyó
fallando para validar - es *`INTERNAL_ERROR`: un *filesystem la negativa dice por qué y nombres sólo el último
componente de la ruta (*`Permission denied: out`), y cualquier cosa más dice sólo qué clase de
excepción paró la llamada.
Tampoco repite el texto propio de la excepción, los cuales pueden llevar un secretos o describir el disco de
esta máquina. Un *`INTERNAL_ERROR` lleva *`detail.incident_id`, y los registros de servidor el *traceback a su
*stderr bajo aquel *id.

### Las tres palabras de puerta

Nunca fusionado a uno, porque ellos guardia cosas diferentes:

| | Guardias | encima |
| --- | --- | --- |
| *`confirm` | destruyendo dato | *`delete_project`, *`delete_batch`, *`delete_inference_connection`, *`delete_preprocessing_recipe`, *`delete_curation_view` |
| *`allow_destructive` | angostando un contrato | *`create_schema_version`, *`publish_schema_draft` |
| *`allow_lossy` | *emitting una copia incompleta de algo aquello se queda intacto | *`export_release` |

*`allow_non_empty` En *`export_release` tiene el mismo *retry forma - *`retry_with` nombres él encima
*`EXPORT_DESTINATION_NOT_EMPTY` - y guardias algo más estrecho: escribiendo una segunda exportación a un
directorio que ya aguanta limas.

*`confirm` Es el del tres que un agente aclarará por él - ver
[*above](#destructive-tools-are-not-offered-unless-you-ask) - cuál es por qué la herramienta que toma
no es anunciado por *default. El otro dos guardia *que angosta un contrato* y **emitting una
copia incompleta*, tampoco del cual destruye cualquier cosa: la emisión se queda intacta, el más temprano *schema
la versión se queda legible, y ambas negativas son recuperables por *resubmitting.  se quedan anunciados.

*`delete_annotations` Toma **ninguno** de ellos. Sacando una #sello es el *annotator edita bucle, y el
guardia es que un lote qué es ya no *`in_annotation` residuos cada escribir. Ve
[destructivo *operations](surfaces.md#destructive-operations).

## Declaró límites

***Ingest, exportación, descargas de peso, controles de integridad y *pre-el marcaje es síncrono.** Un
*stdio el servidor tiene no trabajador de fondo: algo tiene que hacer el descodificar, y un agente que conduce un
"*resume" el bucle bloquearía para exactamente mientras haciendo la obra en primer lugar. Un directorio
grande hace *`ingest` una llamada larga, un modelo grande hace *`download_connection_weights` uno, y un
trabajo de *untouched las ventajas hace *`pre_label_job` un — minutos, con nada para encuestar de ahí.
*`pre_label_batch` Carreras que una vez por trabajo abierto de un lote y *`pre_label_project` una vez por trabajo
abierto de cada lote  selecciona, así que la espera es que muchos trabajos' valor de minutos. En un *CPU un modelo local puede tomar sobre un minuto y un medio por imagen — un lotede14 imágenes midió ~22 minutos.

**El progreso de informe de llamadas largo, y llamadas de estancia.** Cuándo la petición del cliente lleva un
*`progressToken`, *`pre_label_batch`, *`pre_label_project` y *`pre_label_job` enviar un
*`notifications/progress` como las ventajas están consideradas - un ascendiendo cuenta a través de cada trabajo de la carrera,
con el total una vez  es exacto - y *`download_connection_weights` envía uno en bytes, con el
total cuándo  puede ser leído - los bytes estos traslados de llamada, así que un conjunto-arriba del compartido *cache ya
satisface informes *`0` de *`0` más que la medida del modelo; como máximo aproximadamente uno un segundo, y siempre el último. Un cliente que
reinicializaciones su petición *timeout encima progreso (el *TypeScript *SDK  *`resetTimeoutOnProgress`, para un)
mantiene esperando a mientras los avances de carrera. Un cliente que envía no *token, o ignora progreso,
coge la misma respuesta y ninguna notificación, y todavía tiene que criar su petición *timeout para la carrera
entera - o *queue el corrido a través del RESTO *API (*`POST` *pre-la #sello contesta *`202`) dónde un trabajo puede ser
encuestado. Una notificación que no puede ser entregado nunca falla la llamada.

Un corte-fuera descargar cambiado nada (la conexión es sólo marcada a punto una vez cada lima es aquí) y el
*retry *resumes el *cache más que empezar encima; un corte-de *pre-llamada de marcaje ha escrito sólo
las ventajas él plenamente introducido, uno comete por ventaja, así que llamándolo otra vez *resumes con cualquier es
todavía *untouched - plus, donde *`replace_model_labels` está puesto, los marcos todavía *`pre_labeled`.
Un *pre-llamada de marcaje anulada por sus parones de cliente en su frontera de ventaja próxima, empieza no trabajo
más lejano, informa *`stopped_early: true` en el elemento  paró, y su carrera lee *`cancelled` en
*`get_job`; *`cancel_pre_label` parones un corridos otra llamada u
otra superficie empezaron la misma manera ([lotes.*md](batches.md#pre-labeling)).

***Pre-El marcaje es uno  vive corrido por trabajo, y el seguidor-*outs regreso un informe.** La selección entera está
comprobada antes de cualesquier carreras de trabajo. Un trabajo que ya tiene una carrera viva pidió la misma manera no es correr dos veces:
las esperas de llamada para aquella carrera e informa el elemento *`joined`, con su *`run_id`; uno pidió de manera diferente
está rechazado *`PRE_LABEL_RUN_CONFLICT` y la carrera queda sólo
([el *rule](architecture/backend/jobs.md#one-live-pre-label-run-per-job)).
*`pre_label_batch` Y *`pre_label_project` respuesta con un informe incluso cuándo un trabajo falla manera de parte:
*`items` cada cual lleva *`status` (*`completed`, *`joined`, *`failed`, *`cancelled`, *`skipped`), *`joined`,
*`run_id` y, para un fallo, *`error` con *`code` y *`message`; *`counts` cuentas los estados,
*`stopped` es cierto cuándo la llamada él estuvo anulado, y *`failed` nombres el primer fallo. Un
fallo para el lanzador y los trabajos más tardíos leen *`skipped`; los trabajos más tempranos mantienen sus #sello, así que el
informe no es atómico, y llamando otra vez *resumes. *`pre_label_job` Tiene un trabajo, así que su fallo es un
error normal . El resto contesta el mismo lanzador *`202` con uno rema por trabajo.

*`pre_label_batch`, *`pre_label_project`, *`pre_label_job` y *`propose_annotations` tomar *`class_minimum_confidence`, una clase-nombre-a-el piso objeta aquello reemplaza *`minimum_confidence` para aquellas clases; un piso es un corte  en un *uncalibrated marcador, no una probabilidad, y acepta nada ([por *class](batches.md#confidence-floors-by-class)).

*`pre_label_job` Informes *unmappable #sello de modelo como *`regions_discarded`, *mapped regiones
sin *overlap con una ventaja medida como *`regions_out_of_bounds`, el modelo etiqueta una carrera
de reemplazar *superseded como *`annotations_replaced`, los marcos  pasó encima (*`pre_labeled` unos, y *bare unos en cualquier carrera) porque
otro lote confirmó sus #sello o ellos son en el *dataset como *`assets_protected`, y el puntuales  corrió debajo tan *`plan` —
*`asked_classes` junto a *`excluded_classes` y *`produces`, y *`statistics.classes`, las anotaciones la carrera
cometida por clase con cuentas de geometría y el modelo  propio, *uncalibrated confianza (*`known`,
*`unknown`, *`minimum`, *`maximum`, *`mean`; ausente para una carrera grabada antes de estadísticas), así que un corridos que *labeled nada dice
qué clases él nunca pedido aproximadamente, y lo que formas  contestaba en, más que dejar
que a una segunda llamada. **El trabajo es la unidad , así que el seguidor-*outs informe por trabajo**: *`pre_label_batch`
respuestas *`items`, una entrada en exactamente que forma por trabajo abierto con su propio *`job_id` y *`plan`,
y *`pre_label_project` igual con *`batch_id` y *`batch_name` junto a ellos; un trabajo acabado está
pasado encima, y *`annotations_written` en el nivel superior es el total  a través de los elementos. Nombrando un
trabajo con *`pre_label_job` es en cambio una decisión para correr aquel trabajo, así que un *`completed` uno está rechazado
más que pasó encima. *`get_pre_label_plan` Toma la misma conexión y contesta la misma
cosa antes de la espera —  se queda lote-*scoped, desde el puntual proviene el alfiler del lote y es
igual para cada trabajo de él. Él también respuestas para un *`draft` o *`approved` lote, así que un agente puede
comprobar un borrador antes de *`approve_batch`; el plan de un borrador ha *`schema_pinned` falso y utiliza el activo
*schema versión, así que  es provisional (ve [lotes.*md](batches.md#pre-labeling)). Todo cuatro herramientas toman un opcionales *`geometries`: omitido, una carrera escribe
cada forma los productos de modelo, el cual es lo que  cada llamada hizo antes del parámetro existió;
nombrado,  escribe sólo aquellos, una región en cualesquier otras cuentas de forma como *discarded, y *`produces` en
el plan es la selección . Una forma el modelo no produce está rechazado antes de que cualquier cosa corre.
Todo cuatro también tomar un opcional *`task` y *`prompt`: *`task` elige uno del modelo es ofreció tareas
y *`prompt` cómo el *schema está pedido - *`text_detect` como palabras, *`class_list` del modelo es
Lista de clase cerrada, *`unprompted` en absoluto. Los nombres de plan tanto tan *`prompt` y *`tasks`, con
*`class_geometries` para las formas cada clase pedida está escrita en, y una tarea o apuntar el modelo
no ofrece está rechazado (*`UNSUPPORTED_TASK`, *`UNSUPPORTED_PROMPT`) antes de cualesquier cargas de modelo.

*`propose_annotations` Es el mismo plan encima una ventaja, y almacena nada:  regresa *`origin`
y *`proposals`, cada cual con la clase, el modelo  propio *`label`, *`confidence` y una geometría en el marco de píxel nativo de la
ventaja. *`accept_proposals` Toma *`origin` y las propuestas escogidas atrás
sin cambios y les escribe en una unidad de obra - *`intent: unreviewed` (el *default) introduce un
*untouched ventaja en *`pre_labeled`, *`reviewed` es la aceptación de una persona y aterriza *`annotated`. Una
#sello almacenada nunca es reemplazada, una propuesta editada, o un *`origin` aquello  no *parse (un desconocido puntual o tarea), es *`PROPOSAL_MISMATCH` - encima RESTO y el CLI también; *`VALIDATION_ERROR` es sólo para una riña cuya forma la herramienta  *schema residuos, como un campo desaparecido o un *malformed *id, antes del ámbito lo ve. Uno hecho contra
píxeles, un alfiler o una revisión de modelo aquello desde entonces ha cambiado es *`PROPOSAL_STALE`, y aceptando dos veces
almacena una vez (*`already_accepted`) mientras la #sello está almacenada. Como el otro escribe  empieza un
trabajo pendiente e informa *`job_started`. Un agente pone *`reviewed` sólo cuándo la persona explícitamente
aceptó las propuestas. Para cambiar una propuesta antes de mantenerlo, escribe él con *`add_annotations`.
*`already_labeled` Listas el *ids de propuestas que reafirma una #sello ya en la ventaja: les deja
fuera a no ser que la persona les quiere, porque un aceptado uno está almacenado como segunda #sello.
Los otros bordes son en [proponiendo antes de *writing](batches.md#proposing-before-writing).

 hay por tanto ningún *ingest encuestando, y no *`resume_ingest`. Si una llamada está cortada fuera manera de parte, llamada
*`ingest` otra vez - la inscripción es idempotente en el directorio, el contenido que dirige significa el
*re-corrido crea ninguna ventaja  creó antes, y un corrido aquello encuentra nada nuevo crea ningún lote
(*`batch_id` es *null) a no ser que *`batch_name` pide uno. Aquello es la misma riña  que dio el CLI ningún
*`--resume`.

*`group_label` Declara la llamada un grupo de captura - un clip, una escena, una sesión - y cada ventaja
 crea lo lleva, así que una emisión partida con *`group_by: "group_label"` les mantiene en uno pliega.
Una ventaja el proyecto ya aguantado mantiene la #sello  llegó con, y *`kept_other_label` cuenta
aquellos. *Ingest Cada grupo en su llamada propia; una #sello no puede ser cambiada después. Ve
[fuentes.*md](sources.md#declaring-a-capture-group).

**Las rutas son locales.** *`ingest`, *`inspect_import`, *`import_dataset` y *`export_release` tomar rutas en la máquina las carreras de servidor encima.
El *API es carga escenificar existe porque HTTP tiene bytes donde el *kernel tiene rutas; unas carreras de agente
junto al *workspace y tiene el *filesystem.

**Uno *workspace por servidor.** Seleccionar el *workspace en *startup. El servidor abre y cierra él
para cada llamada de herramienta, tan tampoco el *workspace raíz ni *API *credentials pertenecer en riñas de herramienta.

**Una unión discriminada  *`type` está requerido.**  Está leído fuera del objeto para elegir la variante
(*`{"type": "bbox", …}`), y la entrada publicada *schema marcas  requirió en cada variante, la
geometría y el *pre-procesando pasos igualmente. Los modelos de ámbito dan la etiqueta un *default, así que el
servidor corrige el *schema  deriva de ellos más que editoriales lo tan opcionales.

**Sólo las geometrías una clase puede utilizar está ofrecido.** Cada entrada *schema aquí lista
*`bbox`, *`obb`, *`polygon`, *`polyline`, *`mask`, *`keypoints`, *`polyline_3d`, *`cuboid_3d` y
*`classification_tag`, y un
valor reservado que está enviado en todo caso está rechazado por el *kernel exactamente tan antes
(*`UNSUPPORTED_GEOMETRY` cuándo una versión está publicada). El RESTO *API mantiene el lleno *enum, porque
los grupos de navegador e inutiliza el reservó miembros más que esconderles.

## Qué no es aquí, y por qué

El listado de herramienta cubre el *dataset *workflow de crear un proyecto a través de exportador una
emisión. Varios *API las operaciones están agrupadas a una herramienta. Otros quedan disponibles a través de
las superficies listaron abajo.

**Plegado a un padre**, porque el padre ya lo lee y una segunda herramienta es un segundo viaje
de ronda : *`get_project_dataset`, *`get_dataset`, *`list_schema_versions`, *`get_source`,
*`list_batch_jobs`, *`get_job_progress`, *`get_release`.

**Plegado a *`ingest`**: *`register_image_source`, *`start_ingest`. Registrando un directorio de
punto-escáners de nube, *`POST /projects/{id}/sources/point-clouds` encima RESTO, es *`ingest` con un
*`frame`. *`register_video_source` Nunca fue una herramienta separada: un clip es *ingested por *`ingest` dado una ruta de vídeo, el cual el servidor descodifica con el descodificador de vídeo de sistema opcional ([*ingest.*md](ingest.md)).

**Caído, ninguna urna para hacer**: *`get_ingest_job`, *`list_ingest_jobs`, *`resume_ingest` - ver el
límite síncrono encima.

**Los puntos están adelgazados a 20000**: *`get_asset_points` es *`GET /projects/{id}/assets/{asset_id}/points`
como *JSON filas más que un binarios *buffer, así que  regresa como máximo 20000 puntos (1000 a 20000, *default
5000), cada *Nth punto finito en orden de lima, con *`total_points`, *`returned_points` y *`stride`
diciendo cuánto quedó fuera. Los puntos son en el marco propio del escáner, sin la calibración aplicó.

**Afiliación de emisión es *paged**: el entero congelado manifiesta (con sus anotaciones, fuentes y *schema)
y el tres *unbounded listas de pliegue no son ofrecidas. *`list_release_assets` Páginas la misma afiliación (100 una página, como máximo 1000), opcionalmente
angostado a un pliegue, y *`list_asset_releases` nombres las emisiones que congeló una ventaja.

**Caído, ninguna visita de agente**: *`list_dataset_assets` (el bucle de anotación itera lotes, no el
tronco), *`remove_dataset_asset` (qué un *dataset tendría que contener es el juicio de una persona, no un paso
en producir un, así que editando la afiliación del tronco no es un agente *workflow; no es ofrecido
bajo *`--allow-destructive` tampoco, porque  destruye nada y así que no es *gated, sólo dejó fuera).
*`get_release_manifest` Y *`get_release_assignment` está reemplazado por el *paged
*`list_release_assets` encima; *`verify_release` las respuestas "es intactas" y *`export_release`
escribe los contenidos a algún lugar utilizables.

**Nunca ofreció**: cualquier cosa para hacer con *tokens. *Workspace La creación está ofrecida sólo tan
*`init_workspace`, el cual no toma ninguna ruta y crea el *workspace este servidor resuelto cuándo  falta
 o vacío; cada otra herramienta asume que *workspace existe.

Cuatro de las herramientas no fueron entre los cincuenta candidatos y está ofrecido todo igual: *`ingest` (una herramienta
que está para tres candidatos), *`preview_schema_change`, *`list_blocking_assets` (el listado detrás del
 preestreno  *`blockers`) y *`backfill_thumbnails` - el último
porque  es el remedio  *`get_asset_image` nombres, y una negativa que nombra un *unreachable el remedio es
peor que ninguna negativa. *`backfill_thumbnails` Es *`POST /projects/{id}/thumbnail-backfill-jobs` encima RESTO, un trabajo de fondo.

### *Reachable Encima RESTO, no aquí

| Descansar | Qué él  |
| --- | --- |
| *`PUT /jobs/{id}/assignee` | Conjuntos el informativos *assignee de un trabajo. |
| *`GET /projects/{id}/assets/{asset_id}/depth/data` | El mapa de profundidad de una ventaja como *VSDEPTH1 bytes. *`get_depth` Regresos su descriptor; el CLI escribe los bytes con *`depth export`. |
| *`GET /projects/{id}/stats` | Proyecto-cuentas anchas, en general y por clase. *`dataset_stats` Cuentas el tronco, el cual no es el mismo conjunto. |
| *`GET /datasets/{id}/assets/{asset_id}/annotations` | Las anotaciones de una ventaja en el *dataset tronco. *`list_asset_annotations` Les lee a través de un trabajo. |
| *`POST /projects/{id}/preprocessing-preview` | *Renders Una ventaja a través de una receta *spec. El CLI *renders él con *`recipe preview`. |
| *`POST /inference/suggest` | Modelo-sugirió *bounds para el *annotator. No ofrecido. |
| *`POST /inference/detect` | Cada caso de una clase, propuesto para el *annotator para escoger de. No ofrecido. |
| *`POST /jobs/{job_id}/start` | Toma un trabajo pendiente; ve [*below](#actions-with-no-matching-tool). |
| *`GET /background-jobs`, *`/background-jobs/{id}`, *`/background-jobs/{id}/artifact`, *`POST /background-jobs/{id}/cancel` | obra quecorreMucho tiempo el navegador sigue. No ofrecido, excepto aquel *`cancel_pre_label` anula un trabajo  *pre-carrera de marcaje y *`get_job` lo lee, y *`get_sequence_run` lee una secuencia propone o *refresh carrera. **Una secuencia propone corrida no es anulado por una herramienta**: anulando el *`propose_sequence` o *`refresh_sequence_proposals` la petición para el corrido lo grabó; uno empezó en otro lugar está anulado con CLI *`sequence cancel` o encima RESTO. |
| *`POST /projects/{id}/video-imports`, *`/video-imports/{id}/frames`, *`/video-imports/{id}/commit`, *`GET` y *`DELETE /video-imports/{id}` | Navegador-importación de vídeo del lado; ver el caído *`register_video_source` encima. |
| *`POST /projects/{id}/video-ingests` | Carga un clip para el servidor para descodificar. No ofrecido: *MCP logra el mismo descodificador a través de *`ingest` con una ruta de vídeo en esta máquina. |
| *`GET /home` | El aterrizaje-resumen de página para el *UI. No ofrecido. |
| *`POST /jobs/{job_id}/pre-label/abandon` | Abandona un corriendo *pre-carrera de marcaje cuyo dueño no puede ser asomado vivo. Operador-único, nunca ofrecido aquí: un agente-la bandera suministrada no es el consentimiento de una persona. Cuándo *`get_job`  *`pre_label_run.owner_liveness` lee *`unknown` o *`gone`, pedir el operador, quién corre *`visionset job abandon-pre-label`. |

### *Reachable Aquí, no encima RESTO

*`get_project`  *`progress`, las ventajas del proyecto contaron por estatales a través de cada lote, es *`GET /projects/{id}/progress` encima RESTO, en la misma forma.

Algunas operaciones son máquina -locales por diseño y ha sin descanso ruta que toma una ruta, porque el RESTO
tiene no *filesystem para señalar en: *`ingest` y *`import_dataset` leído un directorio en esta máquina y *`export_release`
escribe a uno. El resto logra el mismo *kernel obra a través de cargó fuentes
(*`POST /projects/{id}/sources/images` o *`/sources/point-clouds`, entonces un *ingest trabajo) y un trabajo de exportación de la emisión cuyo archivo
está descargado. *`backfill_thumbnails` Toma sólo un proyecto, así que el RESTO tiene él como
trabajo de fondo, *`POST /projects/{id}/thumbnail-backfill-jobs`. *`init` Y *`token` es CLI-único, como declaró encima.
*`backup_workspace`, *`verify_workspace` y *`restore_workspace` haber sin descanso ruta en absoluto: una copia de seguridad
es una operacióndenivel anfitrión  en directorios de esta máquina.
*`replay_export_report` Tiene ninguno tampoco, y tampoco tiene el CLI  *`recipe replay`: ambos leído un
informe de exportación de una ruta en esta máquina. El resto entrega el informe atrás dentro del archivo de la exportación
y tiene ninguna ruta que lee uno.

### Por-nombres de superficie y formas

Las tres superficies comparten su *JSON las formas exceptúan dónde listadas. Nombres de parámetro están escogidos por
superficie y no es rebautizado para emparejar.

| | Resto | *MCP | CLI |
| --- | --- | --- | --- |
| *`create_project` resultado | el proyecto | *`{project, dataset}` | el proyecto |
| cuentadeventaja Pendiente | *`n` | *`count` | *`--count` / *`-n` |
| cuentadeventaja Pendiente cuándo omitida | 10 | 10 | 10 |
| Lote las ventajas filtraron por trabajo | *`job` | *`job_id` | *`batch assets --job` |
| *Pre-conexión de plan de la #sello | *`connection_id` | *`connection` | *`inference plan BATCH_ID CONNECTION` (posicional) |

***`name` Y *`label_class` es una regla, no dos ortografías.** Una clase lleva su nombre propio como
*`name`, como cada otra cosa nombrada; cualquiera otro objeto que *refiere* a una clase por aquel nombre
llama el campo *`label_class` - una anotación, una cuenta de clase, un *schema cambio, una fila
de compatibilidad. Todo tres superficies losiguen, y tampoco está rebautizado: ambos están deletreados la misma manera  en almacenados
*schemas y anotaciones, así que un rebautiza rompería cada cliente y cada documento almacenado inmediatamente.

### Acciones sin herramienta de emparejar

*`allowed_actions` Está declarado por el *kernel, y RESTO, el CLI y el *kernel lo regresa entero. El
*MCP capa *trims qué no tiene ninguna herramienta para, así que un agente nunca es dicho para hacer algo no puede llamar:

- Un trabajo nunca lista *`start`:  hay no *`start_job`, aunque el RESTO ha *`POST /jobs/{job_id}/start`. Unos
  movimientos de trabajo a *`in_progress` en el primero escribir aquello lo toca; *`pre_label` está ofrecido como
  *`pre_label_job`.
- Un lote lista *`delete` sólo cuándo *`delete_batch` está registrado, el cual toma *`--allow-destructive`
  (*`VISIONSET_MCP_ALLOW_DESTRUCTIVE=1`) sólo.

Cada otro *`BatchAction` tiene una herramienta; *`tests/architecture/test_capability_reachability.py` controles
que para RESTO, el CLI y *MCP, y clava *`start` como el acción de trabajo sin herramienta.

## Para colaboradores

Módulos de herramienta viven en *`src/visionset/mcp/`, uno por sustantivo, junto a tres privado unos: *`_errors.py`
(el *envelope y *`guarded`), *`_workspace.py` (*`opened_workspace()`) y *`_resolve.py` (el
proyecto y tipos de parámetro de la conexión, y *`identifier`  *malformed-*id negativa; nombre-o-*id
la resolución es el *kernel  *`resolve`).

Una herramienta nueva es una función sencilla  en el módulo para su plus de sustantivo una fila en *`main.py`  *`TOOLS`
mesa. Vidas de inscripción allí más que en el sitio de definición - un *decorator en *`projects.py`
haría aquella importación de módulo *`main.py`, el cual importa él - y  es también dónde *`guarded`,
*`inspect.cleandoc` y el leído/escribir las anotaciones están aplicadas, así que ninguno del tres puede ser
olvidado.

**Toma modelos de ámbito como parámetros.** *`list[LabelClass]`, *`Geometry`, *`SplitRecipe` y
*`AssetProgress` todos van directamente a firmas: su *docstrings acaecer *`$defs` en la entrada de
la herramienta *schema, el cual es el guiaje mejor  un agente coge, y su propio *validators residuos *malformed
entrada sin cualquier cosa siendo reafirmó. La excepción es un modelo  con un campo el servicio
*overwrites - *`Annotation.schema_version` - donde una entrada requerida cuyo valor es *discarded sería
 una mentira, tan *`wire/inputs.py` define los dos modelos de entrada que lo omite, compartido con el CLI.

**Publica a través de *`visionset.wire`**, nunca *`model_dump()`. Las proyecciones allí están compartidas con
el CLI y *gated clave-para-clave contra los modelos de cable del RESTO por
*`tests/cli/test_json_contract.py`, así que un concepto tiene una forma a través de todo tres superficies.

**Espejo cada ámbito atado en el parámetro.** Un *kernel llamada que cria fuera del
*`VisionSetError` árbol - un *bare *`ValueError` de una tasanopositiva, un *`FileNotFoundError` de una
ruta desaparecida - quieto logra *`guarded`, pero sólo tan *`INTERNAL_ERROR` con una frase genérica,
porque *MCPServer él embarcaría nada pero *`Error executing tool <name>`. Dónde el fallo es
*foreseeable, ató el parámetro (*`ge=1`) o residuos en el ente con *`_errors.refused`, así que el
agente lee la razón real. Un modelo de ámbito unas complexiones de ente de sus riñas va dentro de
*`_errors.from_arguments()`, el cual es lo que  marcas su *`ValidationError` la visita
*`VALIDATION_ERROR`; exterior lo, el mismo error es interno.

Las pruebas son en *`tests/mcp/`, y cada uno conduce el **protocolo real** a través de
*`create_connected_server_and_client_session` más que llamar la función de Pitón. *`_flow.py`
Puentes el *async cliente con *`anyio.run`, así que cada prueba es sencilla síncrono *pytest sin
marcador y no *plugin, y  construye cada cual *rung por llamar herramientas más que por lograr pasado les
al *SDK.

Módulo *basenames tiene que ser único a través del entero *suite -  hay no *`__init__.py` *anywhere, así que
*`tests/mcp/test_batches.py` junto a *`tests/server/test_batches.py` sería un error de colección
más que dos módulos. De ahí *`test_<noun>_tools.py`.
