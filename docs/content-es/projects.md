# Proyectos

Un proyecto agrupa los activos, fuentes, esquemas de anotación, lotes y releases de un dataset.
Al crear un proyecto también se crea su [dataset](datasets.md) vacío, llamado trunk.
Publica un [esquema de anotación](schemas.md) antes de abrir un lote para etiquetado.

Usa `ProjectService` para crear, actualizar o eliminar un proyecto.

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

**Por HTTP:** `POST`/`GET /projects`, `GET`/`PATCH`/`DELETE /projects/{project_id}`, donde
`PATCH` recibe `name`, `description` o ambos y `DELETE` requiere `?confirm=true`. La semántica
descrita abajo es la misma: la interfaz REST es un cliente ligero de este servicio. Consulta
[api.md](api.md) para las convenciones y `openapi.json` para las formas exactas.

## La imagen que representa a un proyecto

`preview` indica la imagen de un proyecto para un listado, es decir, el primer activo del
primer lote creado que tenga alguno, y `previews` resuelve las de todos los proyectos en un solo
recorrido. La elección es estable a propósito: la imagen no cambia cuando llegan lotes
posteriores. Por HTTP, el mismo dato viaja en `ProjectOut` como `thumbnail_asset_id` y
`thumbnail_hash`, y el `--json` de la CLI y los payloads de proyecto de MCP llevan los mismos dos
campos. Ambos son null en un proyecto sin imágenes; un ID junto a un hash null nombra un activo
cuya vista previa nunca se guardó en caché, así que el cliente muestra un marcador de posición sin
descargar nada.

## Qué incluye cada proyecto del listado

`digests` calcula, en una sola unidad de trabajo para todo el workspace, los números que una tabla
densa de proyectos necesita por fila, y `GET /projects` devuelve cada proyecto como
`ProjectListItemOut`: todos los campos de `ProjectOut` más un `digest` (las rutas de un solo
proyecto siguen en `ProjectOut`). `visionset
project list --json` y `list_projects` de MCP devuelven los mismos elementos mediante
`wire.project_list_item`. El digest contiene los conteos que define `stats` (`asset_count`,
`annotated_asset_count`, `annotated_fraction`, `class_count`), `batch_count`, el trabajo pendiente
en lotes `in_annotation` (`frames_left` para etiquetado, `frames_in_review` para revisión),
`dataset_asset_count`, `latest_release` (`tag`, `asset_count`, `published_at`),
`last_activity_at` (el más reciente de los cuatro momentos que fecha el feed de actividad de la
página de inicio, null cuando no hay ninguno registrado) y un `stage`. La etapa (stage) describe en
qué punto está el proyecto, y gana la primera coincidencia: `empty` (sin activos), `in_review`,
`annotating`, `to_promote` (un lote completado tiene activos etiquetados que faltan en el dataset,
lo que `promote` todavía agregaría), `unreleased` (el dataset no está vacío y no tiene ninguna
release, o su registro de cambios tiene una entrada posterior a la release más reciente),
`not_started` (hay activos y nada en el dataset), `up_to_date`. Es una descripción, no una
capacidad: nunca decide qué se puede hacer, y un cliente no debe condicionar una acción a ella.

## Cuándo se creó un proyecto

`Project.created_at` se registra en UTC cuando se ejecuta `create`. Es `None` en un proyecto
escrito antes de que el workspace lo registrara: el almacenamiento no conserva ningún momento para
esas filas, solo su orden de inserción, y nada inventa una fecha. `list` sigue devolviendo los
proyectos en el orden en que se crearon, del más antiguo al más reciente, en todas las
interfaces: el SDK, `GET /projects`, `visionset project list` y las herramientas MCP.
`ProjectOut` lleva la marca de tiempo como `created_at`, un timestamp o null, y el `--json` de la
CLI y los payloads de proyecto de MCP llevan el mismo campo.

La pantalla Projects es el único lugar donde se invierte el orden. Muestra una columna
**Created** ("2d ago" dentro de la última semana, la fecha más allá de eso, un guion para un
proyecto sin marca de tiempo) y por defecto lista primero los más recientes; el encabezado de la
columna cambia a los más antiguos primero. El orden se aplica en el navegador sobre la lista que
ya tiene, y los proyectos sin marca de tiempo quedan al final en ambas direcciones, en el orden en
que se crearon, de modo que una fecha faltante nunca coloca una fila entre las fechadas.

## La relación entre proyecto y dataset es 1:1

El dataset **es** el estado curado del proyecto, no algo que se guarda a su lado. Hay tres
consecuencias, y las tres se hacen cumplir, no solo se documentan:

- `create` escribe la fila del proyecto y la fila del dataset en **una sola transacción**. Si el
  nombre ya está en uso, o si cualquier otra cosa rechaza la operación, no queda ninguna de las
  dos filas: no hay ningún intervalo en el que un proyecto exista sin su dataset.
- El dataset toma el nombre del proyecto, y `rename` cambia ambos juntos en una sola
  transacción. Dejar que difieran convertiría "el dataset es el estado curado del proyecto" en
  una afirmación que los datos ya no respaldan.
- `get_dataset` lee la única fila del dataset. Si no encuentra ninguna, o encuentra más de una,
  lanza `WorkspaceCorrupt` en lugar de elegir una: el invariante está roto en disco, y adivinar
  lo ocultaría.

Lo que *llena* ese dataset es `DatasetService`, no este servicio: los activos entran por promoción
desde un lote completado y salen por curaduría, y cada mutación agrega una entrada a un registro
de auditoría. Consulta [datasets.md](datasets.md). `ProjectService` conserva solo lo que
pertenece al proyecto: la existencia de la fila y su nombre.

Los nombres siguen la regla del workspace (únicos por workspace, sin distinguir mayúsculas ni
espacios en los extremos, normalizados a NFC al ingresar). Consulta
[workspaces.md § Nombres de proyectos](workspaces.md#project-names) para saber por qué esa regla
se aplica en dos lugares. `rename` pasa `exclude=project_id`, así que corregir solo las
mayúsculas de un nombre no es una colisión consigo mismo.

## Editar un proyecto

`update(project_id, name=..., description=...)` cambia uno de los dos campos o ambos en una sola
unidad de trabajo, así que un cambio de nombre rechazado tampoco aplica la descripción. `None`
deja un campo sin cambios. Una descripción que queda vacía al quitar los espacios borra la actual;
cualquier otra se guarda tal como se escribió. Un nombre nuevo también renombra el dataset, igual
que `rename`, y la descripción propia del dataset nunca se toca. `rename` es `update` solo con un
nombre.

Todas las interfaces llegan al mismo método con los mismos campos: `PATCH /projects/{project_id}`
con `name`, `description` o ambos, donde un campo omitido o null se deja sin cambios; `visionset
project update PROJECT [--name NAME] [--description TEXT]`, que requiere al menos uno; y la
herramienta MCP `update_project` con `name` y `description` opcionales. Un cambio de nombre
conserva el ID del proyecto, así que todo script y toda referencia guardada que contengan el ID
siguen funcionando. No está condicionado en ninguna interfaz: no destruye nada, y volver al nombre
anterior lo deshace.

## En la terminal

```bash
visionset project create road-signs --description "Motorway signage"
visionset project list
visionset project update road-signs --description "Motorway and trunk-road signage"
visionset project update road-signs --name motorway-signs
visionset project delete motorway-signs            # states what goes, then asks; --yes skips it
```

`create` escribe el proyecto y su dataset en una sola transacción, e imprime en stdout únicamente
el nuevo ID. `list` empieza cada línea con el ID, así que `awk '{print $1}'` es estable incluso
para un nombre con espacios internos.

**Todos los comandos posteriores aceptan `--project` / `-p`, con un nombre o un ID.** Un UUID
bien formado se trata como un ID; cualquier otra cosa es un nombre, comparado sin distinguir
mayúsculas mediante `ProjectService.get_by_name`. Ese método es una lectura del kernel y no un
recorrido escrito en la CLI porque la comparación no es obvia y no es la única: el tag de una
release es único por dataset y **distingue mayúsculas**, la regla opuesta, así que una interfaz
que volviera a deducir cualquiera de las dos a partir de la prosa terminaría equivocándose en una
de ellas.

No se puede llegar por nombre a un proyecto cuyo *nombre* sea una cadena UUID bien formada. Es
inofensivo: la misma cadena llega a él como ID.

Cambiar el nombre es `update --name`, no un comando aparte. `delete` imprime la cascada descrita
más abajo antes de preguntar, y transmite la respuesta como `confirm`: si se declina, o si la
sesión no tiene una terminal desde donde responder, rechaza la operación con
`CONFIRMATION_REQUIRED` y no elimina nada, así que un script debe indicar `--yes`.

## Eliminar un proyecto

La eliminación está protegida por un parámetro, no por un aviso de confirmación:

```python
projects.delete(project_id)  # ConfirmationRequired
projects.delete(project_id, confirm=True)  # gone
```

El kernel no tiene terminal ni usuario. Cada interfaz (CLI, REST, MCP) pregunta a su manera y
transmite la respuesta, y rechazar por defecto significa que quien llama y olvida preguntar no
puede eliminar nada por accidente. Un ID de proyecto que no existe lanza `ProjectNotFound` en
cualquier caso: no se está protegiendo nada destructivo cuando no hay destino.

### Qué destruye

Metadatos, y todos. Cada clave foránea hacia el subárbol del proyecto es `ON DELETE CASCADE`,
así que una sola sentencia elimina los esquemas de anotación y sus borradores, las fuentes, las
tareas de ingesta, los activos, las anotaciones, los lotes, los grupos de tareas, las tareas de
anotación, las recetas de preprocesamiento, las importaciones de video, los tracks y las
apariciones en fotogramas, el dataset, sus miembros, su registro de cambios y sus releases. No hay
una cascada hecha a mano que deba mantenerse sincronizada con las tablas.

### Qué nunca destruye

**Los blobs.** El contenido se direcciona por su hash SHA-256 y se comparte (los mismos bytes
importados en dos proyectos son un solo blob), así que ningún proyecto puede saber si es el último
propietario. Una release que nombraba un hash conserva sus bytes en `<root>/blobs/` incluso
después de que desaparece la fila de la release.

Ese es el valor predeterminado seguro y no un descuido: `BlobStore` no tiene `delete`, y recuperar
espacio correctamente requiere conocer la alcanzabilidad en todo el workspace (qué hashes siguen
nombrados por algún activo o algún manifiesto de release, en cualquier proyecto). No existe esa
pasada. Por lo tanto, eliminar un proyecto libera filas, no disco.

## Errores

| Error | Cuándo |
| --- | --- |
| `ProjectNotFound` | No hay ningún proyecto con ese ID en este workspace. Un proyecto que pertenece a *otro* workspace también se lee como inexistente: este servicio habla en nombre de un solo workspace, y no le corresponde describir nada fuera de él. |
| `ProjectNameTaken` | Otro proyecto de este workspace tiene ese nombre. Es también lo que recibe quien pierde una condición de carrera entre procesos: el índice único rechaza la inserción y el servicio vuelve a lanzar el error con este vocabulario. |
| `InvalidName` | El nombre está vacío, queda en blanco al quitar los espacios, supera los 255 caracteres o contiene un carácter de control o un salto de línea. |
| `ConfirmationRequired` | Se llamó a `delete` sin `confirm=True`. |
| `WorkspaceCorrupt` | El proyecto no tiene exactamente un dataset. |
