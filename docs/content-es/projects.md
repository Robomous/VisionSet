# Proyectos

Un proyecto agrupa las ventajas, fuentes, anotación *schemas, lotes, y emisiones para uno
*dataset. Creando un proyecto también crea su vacío [*dataset](datasets.md), llamó el tronco.
Publicar un [anotación *schema](schemas.md) antes de abrir un lote para marcaje.

Uso *`ProjectService` para crear, actualización, o eliminar un proyecto.

```python
from visionset.kernel.services import ProjectService, WorkspaceService

with WorkspaceService.open("./road-signs") as workspace:
    projects = ProjectService(workspace)

    project = projects.create("Speed limits", "urban, 30-50 km/h")
    projects.get_dataset(project.id)  # created with it, empty, same name
    projects.rename(project.id, "Speed signs")
    projects.update(project.id, description="urban and rural")  # "" clears it
    projects.list()
    projects.delete(project.id, confirm=True)
```

**Encima HTTP:** *`POST`/*`GET /projects`, *`GET`/*`PATCH`/*`DELETE /projects/{project_id}`, donde
*`PATCH` toma *`name`, *`description` o ambos y *`DELETE` necesidades *`?confirm=true`. El *semantics abajo es igual unos - la
superficie de RESTO es una clienta delgada  de este servicio. Ve [*api.*md](api.md) Para las convenciones y
*`openapi.json` para las formas exactas.

## La imagen que estands para un proyecto

*`preview` Nombres el cuadro de un proyecto para un listado - la primera ventaja de su más temprano-lote
creado que tiene un - y *`previews` resuelve cada proyecto es en uno anda. La elección es
intencionadamente estable: el cuadro no mueve lotes tan más tardíos llegan. Encima HTTP los mismos
viajes de hecho en *`ProjectOut` como *`thumbnail_asset_id` y *`thumbnail_hash`, y el CLI
*`--json` y el *MCP proyecto *payloads llevar los mismos dos campos. Ambos son *null para un proyecto
sin imágenes; un *id junto a un *null *hash nombres una ventaja cuyo preestreno nunca fue *cached, así que un
cliente asoma un *placeholder sin *fetching cualquier cosa.

## Qué cada cual el proyecto listado lleva

*`digests` Computa, en una unidad de obra para el entero *workspace, los números unas necesidades de
mesa de proyecto densas por fila, y *`GET /projects` regresos cada proyecto como *`ProjectListItemOut`: cada
*`ProjectOut` campo más un *`digest` (la estanciaderutas de proyecto solo en *`ProjectOut`). *`visionset
project list --json` Y el *MCP *`list_projects` regreso los mismos elementos a través de *`wire.project_list_item`. El digerir
controles las cuentas *`stats` define (*`asset_count`, *`annotated_asset_count`, *`annotated_fraction`,
*`class_count`), *`batch_count`, la obra que espera en *`in_annotation` lotes (*`frames_left` para
marcaje, *`frames_in_review` para reseña), *`dataset_asset_count`, *`latest_release` (*`tag`,
*`asset_count`, *`published_at`), *`last_activity_at` (el más nuevo de los cuatro momentos la actividad de la página
de casa alimenta citas, *null cuándo ninguno está grabado) y un *`stage`. La fase describe donde
el proyecto es - primer partido gana: *`empty` (ninguna ventaja), *`in_review`, *`annotating`, *`to_promote`
(un lote completado tiene *labeled ventajas el *dataset carencias - lo que *`promote` todavía añadiría),
*`unreleased` (el *dataset es no-vacío y tiene ninguna emisión, o su registro de cambio tiene una entrada después de
la emisión más nueva), *`not_started` (ventajas, nada en el *dataset), *`up_to_date`.  Es una
descripción , no una capacidad: nunca decide qué puede ser hecho, y un cliente tiene que no puerta una
acción encima lo.

## Cuándo un proyecto estuvo hecho

*`Project.created_at` Está estampado en UTC cuándo *`create` carreras.  Es *`None` para un proyecto escrito
antes del *workspace lo grabó: el almacenamiento no mantiene ningún momento para aquellas filas, sólo su orden
de inserción, y nada inventa una cita. *`list` Mantiene regresar proyectos en el orden  estuvieron creados,
más viejos primero, en cada superficie - el *SDK, *`GET /projects`, *`visionset project list` y el *MCP
herramientas. *`ProjectOut` Lleva el sello como *`created_at`, un *timestamp o *null, y el CLI  *`--json`
y el *MCP proyecto *payloads llevar el mismo campo.

La pantalla de Proyectos es el  coloca el orden está girado alrededor.  Asoma una **columna** Creada -
"2*d hace" dentro de una semana, la cita más allá lo, una pizca para un proyecto sin sello - y lista más nuevo
primero por *default; los dedos de encabezamiento de la columna a más viejos primero. El orden está aplicado en el navegador
sobre la lista él ya controles, y los proyectos sin un sello sientan al final en ambas direcciones,
en el orden  estuvieron creados, así que una cita desaparecida nunca coloca una fila entre el datado unos.

## El proyecto-*dataset la relación es 1:1

El *dataset **es** el estado comisariado del proyecto, no una cosa mantenida junto a él. Tres
consecuencias, y todo tres está aplicado más que documentó:

- *`create` Escribe la fila de proyecto y el *dataset fila en **una transacción**. Si el nombre
  está tomado, o cualquier cosa más residuos, ni tierras de fila - no hay ninguna ventana en qué un
  proyecto existe sin su *dataset.
- El *dataset toma el nombre del proyecto, y *`rename` movimientos tanto juntos en una
  transacción. Dejándoles el drift haría "el *dataset es el proyecto está comisariado estatal"
  una reclamación el dato ya no apoyos.
- *`get_dataset` Lee el solo *dataset fila. Hallazgo ninguno, o más de uno, cria
  *`WorkspaceCorrupt` más que elegir un: la invariante está rota encima disco, y adivinando
  lo escondería.

Qué *llena* que *dataset es *`DatasetService`, no esto uno: las ventajas introducen él por ascenso de
un lote completado y dejar él por *curation, cada mutación que anexa a un registro de auditoría. Ve
[*datasets.*md](datasets.md). *`ProjectService` Mantiene sólo las partes que es el proyecto es - la existencia de la
fila y su nombre.

Los nombres siguen el *workspace regla - único por *workspace, ignorando caso y circundante
*whitespace, *NFC-normalizó en el camino en. Ve
[workspaces.md § Proyectar *names](workspaces.md#project-names) para por qué aquella regla está aplicada
en dos sitios. *`rename` Pases *`exclude=project_id`, así que corrigiendo sólo la capitalización
de un nombre no es una colisión con él.

## Editando un proyecto

*`update(project_id, name=..., description=...)` Cambios cualquier campo o ambos en una unidad de obra,
así que un rechazado rebautiza aplica ninguna descripción tampoco. *`None` Hojas un campo sólo. Una descripción que
es el espacio una vez desnudado lo aclara; cualquiera otro está almacenado tan escrito. Un nombre nuevo rebautiza el *dataset
con él, como *`rename` , y el *dataset  la descripción propia nunca es tocó. *`rename` Es
*`update` con un nombre sólo.

Cada superficie logra el mismo método con los mismos campos: *`PATCH /projects/{project_id}` con
*`name`, *`description` o ambos, donde un omitidos o *null el campo queda sólo; *`visionset project
update PROJECT [--name NAME] [--description TEXT]`, el cual necesita al menos uno; y el *MCP herramienta
*`update_project` con opcional *`name` y *`description`. Un rebautizar mantiene el proyecto  *id, así que
cada guión y remisión almacenada que controles el *id mantiene obrar. No es *gated en cualquier superficie:
 destruye nada, y rebautizando atrás lo deshace.

## En una terminal

```bash
visionset project create road-signs --description "Motorway signage"
visionset project list
visionset project update road-signs --description "Motorway and trunk-road signage"
visionset project update road-signs --name motorway-signs
visionset project delete motorway-signs            # states what goes, then asks; --yes skips it
```

*`create` Escribe el proyecto y su *dataset en una transacción, e imprime el nuevo *id en *stdout
sólo. *`list` Ventajas con el *id, tan *`awk '{print $1}'` es estable incluso para un nombre que aguanta interno
*whitespace.

**Cada río abajo la orden toma *`--project` / *`-p`, y  acepta un nombre o un *id.** Un
bien-formado *UUID está tratado como un *id; cualquier cosa más es un nombre, caso emparejado-*insensitively a través de
*`ProjectService.get_by_name`. Aquel método es un *kernel leído más que un escáner escrito en el CLI
porque la comparación no es obvia y no es el único un - una etiqueta de emisión es única por
*dataset y **caso-sensible**, la regla opuesta - así que una superficie *re-derivando tampoco de la prosa finalmente
cogería uno de ellos mal.

Un proyecto cuyo *nombre* es un bien-formado *UUID la serie es *unreachable por nombre. *Harmless: La misma
serie lo logra como un *id.

Un rebautizar es *`update --name`, no una orden de su propio. *`delete` Huellas el *cascade descritos abajo
antes de que  pide, y pasa la respuesta abajo tan *`confirm`: decreciente, o una sesión sin terminal
de contestar de, residuos con *`CONFIRMATION_REQUIRED` y elimina nada, así que un guión tiene que decir
*`--yes`.

## Eliminando un proyecto

*Deletion Es *guarded por un parámetro, no por un puntual:

```python
projects.delete(project_id)  # ConfirmationRequired
projects.delete(project_id, confirm=True)  # gone
```

El *kernel tiene no terminal y ningún usuario. Cada superficie - CLI, RESTO, *MCP - pide en su modismo
propio y pasa la respuesta abajo, y rechazando por *default significa una visita que olvida para
pedir no puede eliminar cualquier cosa por accidente. Un proyecto *id aquello no existe cria
*`ProjectNotFound` cualquier manera: nada destructivo está siendo *guarded cuándo no hay ningún objetivo.

### Qué  destruye

*Metadata, y todo de él. Cada tono extranjero al proyecto *subtree es *`ON DELETE CASCADE`,
así que una declaración sola toma la anotación *schemas y borradores, fuentes, *ingest trabajos, ventajas,
anotaciones, lotes, grupos de tarea, trabajos de anotación, *preprocessing recetas, importaciones de vídeo,
pistas y ocurrencias de marco, el *dataset, sus miembros, su registro de cambio y sus emisiones. no hay ninguna mano-rodó *cascade para mantener en *sync con las mesas.

### Qué nunca destruye

***Blobs.** El contenido está dirigido por su *SHA-256 *hash y compartido - los mismos bytes *ingested
a dos proyectos son uno  *blob - así que ningún proyecto puede saber si  es el último dueño . Una
emisión que nombró un *hash mantiene sus bytes bajo *`<root>/blobs/` incluso después de la fila de emisión
está ida.

Aquello es el seguro *default más que un descuido: *`BlobStore` tiene no *`delete`, y
*reclaiming el espacio correctamente necesita *workspace-ancho *reachability (cuál *hashes es todavía nombrado
por cualquier ventaja o cualquier emisión manifiestan, en cualquier proyecto). No tal pase existe.
Eliminando un proyecto por tanto libera filas, no disco.

## Errores

| Error | Cuando |
| --- | --- |
| *`ProjectNotFound` | Ningún proyecto con aquel *id en este *workspace. Un proyecto que pertenece a un *diferente* *workspace lee tan perdiendo demasiado - este servicio habla para uno *workspace, y cualquier cosa exterior no es su para describir. |
| *`ProjectNameTaken` | Otro proyecto en este *workspace controles el nombre. También lo que el perdedor de una cruz-raza de proceso coge: el índice único rechaza el insertar y el servicio *re-cria él en este vocabulario. |
| *`InvalidName` | El nombre es vacío, el espacio una vez desnudado, más largo que 255 caracteres, o aguanta un carácter de control o pausa de línea. |
| *`ConfirmationRequired` | *`delete` se apellidó sin *`confirm=True`. |
| *`WorkspaceCorrupt` | El proyecto  no haber exactamente uno *dataset. |
