# *Workspaces

Un *workspace es un directorio que contiene *VisionSet  *metadata y medios de comunicación. El CLI, aplicación de navegador,
y *API operar en el *workspace te abierto. *SDK Las visitas utilizan *`WorkspaceService` para  abrirlo y
conectar a su base de datos y *blob tienda.

```
<root>/
  visionset.db      the metadata store — its presence is what makes a directory a workspace
  visionset.db-wal  SQLite's write-ahead log — present only while the workspace is open
  visionset.db-shm  its shared-memory index — likewise
  blobs/            FilesystemBlobStore root, sharded <hh>/<hh>/<hash>
  uploads/          written only by the REST server — see below
  exports/          likewise
  backups/          the backups `open` takes before a migration - never deleted
```

Nada el *kernel escribe es fuera de las primeras cuatro entradas y *`backups/`, el cual *`open` llena
antes de que  emigra un *workspace (ve [Copia de seguridad, verifica y *restore](#backup-verify-and-restore)).
El otros dos pertenecen a alguien más: *`uploads/` y *`exports/` pertenece al [RESTO *API](api.md), para la misma
razón subyacente: HTTP tiene bytes donde el *kernel tiene rutas.

Pesos de modelo no son en un *workspace en absoluto.  Viven en el estándares *Hugging Cara *cache del
usuario que corre *VisionSet, compartido por cada *workspace en la máquina, y un *workspace récords sólo
qué modelo y revisión clavada cada usos de conexión - ver
[*fetching *weights](inference.md#fetching-weights) y la decisión
[los pesos pertenecen al usuario, no el *workspace](architecture/decisions/weights-belong-to-the-user-not-the-workspace.md).
Un *workspace de un más temprano *pre-complexión de emisión todavía puede aguantar un *`models/` directorio; nada lo
lee más, y [sacando *it](inference.md#populating-the-cache-and-the-old-per-workspace-cache)
es vuestro paso explícito.

*`uploads/` Es donde *multipart carga está escenificado, nombrado por un digerir del conjunto de parte, de modo que
*`SourceService` - cuál registra una fuente por *ruta* - tiene una ruta para ser dada. Una parte más grande que
4 *GiB, o una petición encima 16 *GiB, está rechazado como *`UPLOAD_TOO_LARGE` (HTTP 413) y deja nada
bajo *`uploads/`. Un declarado *`Content-Length` encima 16 *GiB está rechazado antes del ente está leído; un
*chunked ente, el cual declara ninguno, está contado como  llega y rechazó una vez  pasa 16 *GiB, así que
la fuente-cargar rutas nunca *spool más de aquel para uno pide. Una parte sobre su tapón está rechazada mientras  está escenificado, y
la copia parcial está sacada.

*`exports/<release_id>/<format>/` Es donde un formato *plugin escribe, y *`<format>.zip` junto a
 es el archivo  *`GET /background-jobs/{job_id}/artifact` corrientes atrás. El *kernel no escoge
la ubicación: *`ReleaseService.export` escribe a cualquier directorio  está entregado, y esto uno
está escogido por la exportación **handler* (*`visionset/jobs/export.py`) - desde entonces #328 unas carreras de exportación en un
trabajador más que en la petición, y el *handler es la visita aquello tiene que girar el resultado
a algo una petición más tardía puede servir. Nunca escribe en aquellas rutas: la salida está construida en
*`exports/<release_id>/.tmp-<format>-<token>/` y una cremallera junto a él. El directorio es *swapped en
primero, el viejo uno mantuvo aparte hasta el nuevo uno es en sitio, y la cremallera está rebautizada a colocar
último como el cometer punto. La cremallera - lo que la descarga sirve y los nombres de resultado del trabajo - es
por tanto siempre un archivo entero, y una carrera fallada deja la cremallera anterior y directorio.
Las exportaciones concurrentes de una liberan y uso de formato diferente *temp nombres y necesitar ninguna cerradura; el último
rebautizar gana, y cuándo  difieren en objetivo o receta el directorio y la cremallera pueden provenir
carreras diferentes, cada totalidad. Un proceso matado entre el directorio  dos rebautiza deja ningún
directorio en la ruta final, el viejo uno sobreviviendo tan *`.tmp-<format>-<token>.old`; cualesquiera matan
deja *`.tmp-` entradas que nada lista o sirve; un servidor saca aquellos un día después de su
último cambio cuándo  empieza, restaurando un directorio de exportación retirado en cambio cuándo  es la copia única  (ve [persistencia.*md](persistence.md#temporary-files-a-killed-process-leaves-behind)).
Reemplazando el directorio es seguro precisamente porque la ruta está construida fuera del *workspace raíz,
una emisión *id y un nombre de formato.

El *kernel tampoco escribe ni lee tampoco, *`open` sencillamente les tolera la manera  tolera
cualquier cosa más junto a la base de datos y *`blobs/`, y el CLI y *MCP las superficies crean tampoco -
ya aguantan rutas reales. Como *blobs, escenificado carga y acabó las exportaciones nunca son
eliminó: un *workspace crece con qué estuvo ofrecido a él y con qué estuvo pedido de él, no sólo
con qué  mantuvo.

**Aquello "nunca" es una decisión, no un *unwritten *TODO.** Acabó escenificado carga, acabó exportaciones y
*blobs tiene no *TTL, ningún tapón de medida y no *sweeper, y ninguno está planeado para el *OSS producto. Sólo las
sobras de un proceso asesinado están barridas, una vez 24 horas viejas: el *`.staging-` y *`.parts-` directorios
de un cargar, el *`.tmp-` sobras de una exportación y el *`.put-` *temporaries de un *blob escribe. El disco pertenece al
usuario, y un local-primera herramienta que eliminó su escenificado carga o su formación exportada puesta en
un horario nunca escogieron  sería tomar una acción no pueden deshacer. Qué que los costes es
sinceros - un *workspace sólo crece - y el remedio es *`rm`, el cual es seguro para *`uploads/` y
*`exports/` porque ambos son reproducibles, y no *es* seguro para *`blobs/`, el cual es el dato .

Las carreras de tienda en ***WAL modo**, el cual es por qué los dos sidecares es
parte del formato: *`close()` puntos de asistencia les a *`visionset.db` y les saca, así que un
*workspace en el resto es todavía sólo la base de datos y el *blobs - pero un *workspace aquello es *abierto*,
o uno cuyo proceso fue asesinado, es todo cuatro entradas.

**Copiando un *workspace aquello es abierto pierde dato comprometido** si  tomas sólo *`visionset.db`.
Todo escrito desde las últimas vidas de punto de asistencia en *`visionset.db-wal` hasta entonces. Uso
*`visionset workspace backup`, el cual toma un compatible *snapshot de un abierto *workspace; o cerrar
el *workspace primero, o copiar todo tres limas juntas.

Cuatro de los seis puertos no tienen ninguna línea en aquel diseño, y aquello es el punto : el [caso
*bus](events.md) es en-proceso, el [medios de comunicación *processor](media.md) es un descodificador, y el
[*auth *provider](auth.md) y el [trabajo *queue](background-jobs.md) ambos leído una mesa dentro de la
base de datos encima, así que ninguno de ellos deja cualquier cosa detrás.  Están compuestos aquí en todo caso, porque un
*workspace es lo que los servicios están entregados y cada puerto tiene que llegar con él. Uno de cada por abierto
*workspace, construido por *`event_bus_factory`, *`image_processor_factory`,
*`auth_provider_factory` y *`job_queue_factory` — nunca un módulo-nivelar *singleton, el cual dos
*workspaces abierto inmediatamente no tiene que compartir.

Allí utilizado para ser un quinto puerto aquí, *`VideoProcessor`, reculado por *`FfmpegVideoProcessor`.  Está
ido sin la sustitución compuesta en su sitio: el *kernel descodifica ningún vídeo él, un
*`VIDEO` la fuente es un recibo  para marcos un cliente ya materializado, y *`VideoImportService`
logra sólo *`image_processor` - el mismo portuario una imagen-directorio *ingest usos. Un servidor-clip de lado
está descodificado a través de un puerto diferente, *`VideoDecoder`, el cual unas manos de superficie a *`VideoIngestService`
más que el *workspace componiéndolo; ve
[medios de comunicación.*md](media.md).

*`auth_provider_factory` Es el aquello toma riñas: *`(metadata_store, workspace_id)`, porque
 es el primer puerto  derivado de otro más que de la ruta. Ningún *kernel usos de servicio él -
 existe para las superficies encima - y  está compuesto aquí en todo caso, porque la alternativa es un
módulo de entrega  nombrando un *kernel adaptador.

Un puerto nuevo está anexado **último** a *`WorkspaceService.__init__`, nunca insertó: *`init` y *`open`
atar aquellas riñas *positionally, así que un parámetro añadido en el medio silenciosamente *re-ata cada un
después de que lo.

*`WorkspaceService` Es el sitio único en el *kernel que nombres *`SqliteMetadataStore`,
*`FilesystemBlobStore`, *`InProcessEventBus`, *`PillowImageProcessor`,
*`StoredTokenAuthProvider`, *`SqliteJobQueue` o *`SqliteDatabaseArchive` (el leídos-vista única de
la lima de base de datos que *`BackupService` y el *pre-uso de copia de seguridad de la migración).
Todo encima lo — superficie
más tardía, el CLI, *MCP — coge un servicio abierto y logra los puertos a través de él, así que intercambio
un adaptador es un cambio  a dos funciones y a en ninguna parte más.

## Creando y abriendo

```python
from visionset.kernel.services import ProjectService, WorkspaceService

with WorkspaceService.init("./road-signs") as workspace:  # name defaults to "road-signs"
    ProjectService(workspace).create("Speed limits")

with WorkspaceService.open("./road-signs") as workspace:
    print(ProjectService(workspace).list())
```

*`WorkspaceService` Controles el *workspace-reglas de nivel pero crea nada dentro lo: los proyectos
provienen [*`ProjectService`](projects.md), de modo que un proyecto nunca puede existir sin el
*dataset  está supuesto para ser creado con.

*`init` Y *`open` es *classmethods más que obrar hecho en *`__init__` para una razón
concreta: **ambos *default adaptadores *`mkdir` en su constructor**, así que "este directorio tiene que ser
vacío" y "esto ya tiene que ser un *workspace" sólo puede ser decidido *antes de* un objeto de tienda
existe. *`__init__` Estancias la inyección *seam - entregarlo los puertos y él toca no *filesystem.
La palabra clave-único *`metadata_store_factory` / *`blob_store_factory` las riñas llevan el
*defaults, porque el *default depende en la ruta y así que no puede ser un constructor normal
*default.

Las rutas están normalizadas una vez, con *`expanduser().resolve()`. *`workspace.root` Es por tanto
siempre absoluto, y un *workspace logrado a través de un *symlink no es equivocado para un sitio
diferente.

### *`init` - Controles en orden, primer partido gana

| Resultado | de afección |
| --- | --- |
| la ruta existe y no es un directorio | *`WorkspaceNotEmpty` |
| *`visionset.db` presente | *`WorkspaceAlreadyExists` |
| el directorio no es vacío | *`WorkspaceNotEmpty`, nombrando hasta tres entradas  funda |
| ruta perdiendo | creado, con padres |
| otro *VisionSet controles el directorio, como un segundo *`init` de él | *`WorkspaceBusy`, y nada está escrito; el directorio está cerrado exclusivamente de ahí hasta *`init` regresos o ha deshecho su obra |
| todo base de datos | clara → *`initialize()` → *`blobs/` → uno *`workspace` fila |
| la base de datos tiene mesas cuándo *`initialize()` lo clasifica, o les obtuvo antes de que  tomó el escribir cerradura | *`WorkspaceAlreadyExists`, y nada está sacado: la lima es la otra creadora  es |

El ya-un-*workspace carreras de control *antes de* el *emptiness control a propósito: un *workspace
el directorio es también no-vacío, y "abrirlo en cambio" es el mensaje útil.

*Emptiness Es estricto — un perdido *`.DS_Store` es bastante para rechazar. Aquello empareja el contrato
literalmente y mantiene *`init` de nunca escribiendo a, dice, un *git raíz de repositorio. Una regla
más amistosa todavía puede ganar su mantener en la terminal, donde alguien está estando en un directorio
más que pasar una ruta; *`visionset init` resuelto la cuestión vecina la otra
manera, y [En un *terminal](#at-a-terminal) abajo tiene él — sin ruta  significa *aquí*, nunca
el *resolver  respuesta, porque el *resolver paseos arriba y *`init` tener que no.

*`initialize()` Crea el *schema en una transacción bajo *`BEGIN IMMEDIATE`, una vez que
la transacción ha visto la lima mesa quieta-menos. Si *`initialize()` falla,  saca la
base de datos sólo si  hizo la lima él y, bajo la cerradura exclusiva de la lima, lo encuentra mesa
quieta-menos o aguantando el *schema lo sólo cometido: otro *init esperando al escribir la cerradura
puede haber dado la lima su propio *schema una vez esto uno rodó atrás. Si cualquier cosa falla después de
*`initialize()` regresos, *`init` saca qué  creó y nada más: el directorio entero
si *`init` lo hizo, *otherwise sólo la base de datos y *`blobs/`. Un directorio *`init` hecho e izquierdo
vacío está sacado cualquier manera. "Falla sin incidentes" significa un directorio que ya aguantó algo nunca
es tocado, y tampoco es una base de datos alguien más dio un *schema.

Un nuevo *workspace lleva ambos marcadores - el *baseline revisión en *`alembic_version` y la
jefa  *`format_version` - y el mismo *schema un *upgraded uno acaba con.

### *`open` - La mesa de decisión

| Resultado | de afección |
| --- | --- |
| no existe / no es un directorio | *`NotAWorkspace` (el mensaje distingue el dos) |
| ningún *`visionset.db` - directorio vacío, directorio no relacionado, o *`visionset.db` se es un directorio | *`NotAWorkspace` |
| controles *`backup-manifest.json` -  es una copia de seguridad  | *`NotAWorkspace` - "restaurarlo primero"; abriendo lo cambiaría y romper su manifestar |
| *`blobs` existe pero no es un directorio | *`WorkspaceCorrupt` |
| la base de datos no es legible como *SQLite | *`WorkspaceCorrupt` |
| *`format_version` es *`UNINITIALIZED` | *`WorkspaceCorrupt` - "lleva no *VisionSet *schema" |
| los marcadores rechazan él - ver [el *states](architecture/decisions/a-workspace-database-has-one-revision-and-one-format.md#the-states) | *`WorkspaceCorrupt` (varias filas de marcador, o *`workspace` filas ≠ 1 - "esperó exactamente un"), *`WorkspaceFormatTooNew` (un formato o la revisión más nueva que esta complexión), o *`WorkspaceSchemaMismatch` (marcadores que discrepa); nada está escrito, y ninguna copia de seguridad está tomada |
| en la jefa, sus mesas difieren de la jefa  | *`WorkspaceSchemaMismatch`, antes del modo de revista está puesto, así que la lima no es escrita |
| en la jefa, su *`workspace` la fila aguanta un valor que no puede ser leído | *`WorkspaceCorrupt`, nombrando la base de datos y la causa; la lima no es escrita |
| en la jefa | abrió; el sólo escribir es el modo de revista, y ninguna cerradura allende *SQLite  propio está tomado |
| detrás de la jefa | ensayada en una copia, entonces la exclusión de escritor, una copia de seguridad a *`backups/`, y el *upgrade en una transacción; abierto |
| el ensayo rechaza | lo que el *upgrade habría criado, antes de cualquier copia de seguridad está escrita: *`WorkspaceSchemaMismatch` (el *schema no es el los nombres de sello, incluyendo un 0.0.1*b1 o 0.0.1*b2 lima cuyas mesas difieren de qué aquellas complexiones escribieron), *`WorkspaceCorrupt` (tal lima falla su control rápido o un tono extranjero, o el *upgraded copia  *`workspace` la fila aguanta un valor que no puede ser leído), *`WorkspaceBusy` (la copia esperada fuera del ocupado *timeout), o *`WorkspaceDiskFull` / *`WorkspaceNotWritable` nombrando el directorio provisional |
| otro *VisionSet controles el *workspace directorio, otra conexión tiene la base de datos abierta, o los marcadores cambiaron desde entonces  estuvieron clasificados | *`WorkspaceBusy`, antes de la copia de seguridad y antes de que cualesquiera escriben: un *upgrade carreras sólo mientras nada más tiene el *workspace abierto |
| Aquella copia de seguridad falla | su error propio, diciendo la copia de seguridad antes de la migración falló, y nada está emigrado: *`WorkspaceDiskFull`, *`WorkspaceNotWritable`, *`WorkspaceBusy`, *`WorkspaceCorrupt` (una base de datos ilegible, o un enlace simbólico bajo *`blobs/` o *`exports/`), *`BackupVerificationFailed` (el *snapshot falla su control rápido) o *`BackupDestinationRefused` |
| *`blobs/` perdiendo | recreó; no un error |

Un *`WorkspaceSchemaMismatch` criado aquí también nombra *`visionset workspace check`, el cual informa cada
diferencia y si el *workspace puede ser
[recuperado a un nuevo *directory](recovery.md#a-workspace-whose-schema-drifted).

Dos *orderings en aquella mesa es queaguantacarga:

- **El *`UNINITIALIZED` el control precede *`initialize()`.** *SQLite Trata una limadecero #periodo como
   base de datos vacía válida, tan sin este control *`open` afortunadamente crearía un *VisionSet
  *schema dentro de cualquier lima no relacionada que pasa para ser nombrado *`visionset.db`. *`open` Crea,
  emigra, y reparaciones - pero nunca inicializa **.
- ***`open` Crea nada cuando  rechaza.** Cada control que decide "es esto un *workspace"
  las carreras antes de un adaptador existe, porque construyendo un  *`mkdir`.

Un desaparecido *`blobs/` está reparado más que rehusó: archivos de cremallera y *git ambas gota directorios
vacíos, así que su ausencia dice nada sobre el *workspace  salud.

**Más viejo *workspaces está emigrado, no rechazado** — aquello es lo que  la lista de legado congelada y la
cadena de revisión son para. Un *workspace detrás de la jefa es primero ensayada y reculó arriba, entonces corre
cualquier cosa es pasos de legado pendiente , el puente que sellos el *baseline revisión, y las
revisiones encima él - en sitio y en el camino en. Ve
[persistencia.*md](persistence.md#migrations-and-format_version) Para la lista él y para las
reglas una entrada nueva tiene que satisfacer. Un en-colocar *upgrade hojas un *workspace la complexión más vieja puede ya no
 abierta, tan *`open` mantiene la generación vieja en
*`backups/pre-migration-v<old>-to-v<new>-<UTC time>-<suffix>/` y residuos para emigrar cuándo  puede no. La
copia de seguridad está tomada en *`open` más que por uno emerge, porque el navegador, RESTO, el CLI y *MCP
todos abren *workspaces la misma manera - ver
[Un *workspace la copia de seguridad es un verificado *directory](architecture/decisions/a-workspace-backup-is-a-verified-directory.md).
Un fresco *`init` y un *workspace aquello es ya actual tomar ninguna copia de seguridad.

### Qué *`open` escribe, y en qué orden

Cada escribir *`open` marcas a un más viejos *workspace viene después de cada control que lo podría rechazar, y
el *upgrade él es una transacción. El orden es el
[Un *workspace la base de datos tiene una revisión y uno *format](architecture/decisions/a-workspace-database-has-one-revision-and-one-format.md#the-order-of-a-write)
fija:

```mermaid
sequenceDiagram
    participant C as caller (any surface)
    participant O as WorkspaceService.open
    participant T as temporary copy, outside the workspace
    participant B as backups/
    participant D as visionset.db

    C->>O: open(path)
    O->>O: layout checks, creating nothing
    O->>D: classify both markers from one read-only snapshot
    alt refused (too new, inconsistent, not one workspace row)
        O-->>C: the refusal, file unchanged
    else at the head
        O->>D: compare the schema with the head's, still read-only
        O->>D: PRAGMA journal_mode = WAL, the only write
    else behind the head
        O->>T: copy the database and its WAL under a read lock
        T->>T: run the upgrade on the copy, then delete it
        Note over O,T: a refusal here is raised and nothing in the workspace was written
        O->>D: writer exclusion: lock the directory, require no other connection, re-read the markers
        Note over O,D: anything else holding the workspace is WorkspaceBusy, and nothing was written
        O->>B: build a hidden staging directory: database snapshot, linked blobs and exports, manifest last
        B->>B: rename it to pre-migration-v(old)-to-v(new)-(time)-(suffix)
        Note over O,B: if the backup fails it is raised and the workspace stays at its old generation
        O->>D: PRAGMA journal_mode = WAL, the first write to the file
        O->>D: BEGIN IMMEDIATE in exclusive locking mode, re-read the markers
        O->>D: legacy steps, bridge, revisions, schema compared with the head's, COMMIT
        O->>O: release the writer exclusion
    end
    O->>D: read the one workspace row
    O-->>C: an open WorkspaceService
```

Un fallo dentro del *upgrade la transacción rueda la generación entera atrás, ambos marcadores con
él, y el *pre-copia de seguridad de migración es todavía allí; el próximo abierto repite el ensayo y toma
otra copia de seguridad antes de probar otra vez. Qué para hacer con cada negativa es en
[Recuperando un *workspace](recovery.md#when-open-refuses).

Cómo la exclusión de escritor dice que algo más tiene el *workspace abierto, y donde lo puede no,
es en [*Concurrency, *plainly](#concurrency-plainly).

### *`root` Es autoritario, *`root_dir` es aconsejable

*`workspace.root` Es la ruta  abriste. *`Workspace.root_dir` Récords donde el *workspace
*último* era, y *`open` intencionadamente no lo reescribe cuándo un directorio ha movido: escritura
en abierto  rompería abrir un *workspace en un leído-monte único - un compartió *dataset sobre *NFS, un
leído-único ata monte en un envase - y haría *`open` no-idempotente para ningún beneficio
invariable. Leído *`root`; trata *`root_dir` como posiblemente-*stale pista.

## Qué *workspace, cuándo nadie dijo

*`init` Y *`open` está entregado una ruta. Decidiendo *qué* ruta es una cuestión separada , y  tiene uno
contesta para cada superficie: *`resolve_workspace_root(explicit=None)`, junto a *`DB_FILENAME` en
*`kernel/services/workspace_service.py`.  Vive allí porque  es el mismo hecho  leído del
otro fin - la lima de base de datos es lo que  marcas un directorio como *workspace, y esto es qué va
buscar la marca. No puede vivir en cualquier visita: importación-*linter prohíbe *`visionset.server`
importador *`visionset.cli`, así que la regla la dos acción tiene que sentar por encima de ambos.

Precedencia, primer partido gana:

| | Paseos | de fuente arriba? |
| --- | --- | --- |
| 1 | *`explicit` - el CLI  *`--workspace` / *`-w` | ningún |
| 2 | *`VISIONSET_WORKSPACE`, cuándo puesto a algo no-vacío | ningún |
| 3 | el directorio más cercano en o por encima del directorio laborable que aguanta un *`visionset.db` | **sí** |
| 4 | el directorio laborable | - |

Un servidor empezado por serie de importación tiene no *argv, así que  logra sólo 2, 3 y 4. Cuándo
*`visionset server` lo empezó,  logra sólo 2: aquella orden resuelve a través de todo cuatro ramas,
abre el resultado,
y entonces *declara* él en *`VISIONSET_WORKSPACE` - una decisión, hizo una vez, en la superficie una persona está
estando en.  Tiene que viajar aquella manera más que como una riña, porque *`create_app()` toma ningún
parámetro y *`--reload` carreras la aplicación en un proceso separado.

**El *MCP el servidor es la misma historia  con una razón diferente.** *`visionset mcp` Resuelve a través de todo
cuatro ramas y declara la respuesta, así que el niño  desova logra sólo 2; el niño no toma ninguna
riña porque *stdin y *stdout es el transporte y  hay en ninguna parte más para poner uno. Un *MCP
cliente que huevas *`visionset` directamente pone *`VISIONSET_WORKSPACE` en la entrada de servidor  propio *`env`
 - ver [*mcp.*md](mcp.md).

**Cuánto tiempo un *workspace las estancias abren difiere por superficie, intencionadamente.** El servidor de HTTP construye uno
maneja en *`create_app()` y mantiene él para la vida del proceso, porque  es uno  lectormucho tiempovivido
de muchas peticiones. El CLI y el *MCP el servidor abierto y cerrar por orden y por *llamada de herramienta*:
 hay entonces ningún módulo-nivelar estatal de desgarrar abajo entre pruebas, y - desde *SQLite tiene un escritor - un
*stdio servidor que aguantó la lima entre llamadas mantendría *`visionset server` y un segundo agente fuera de
 un *workspace nadie está utilizando. *`close()` Puntos de asistencia el *WAL, tan tampoco deja un *`visionset.db-wal`
detrás.

**Caso único 3 paseos, y que la asimetría es la regla entera .** Una bandera y una variable de entorno son
alguien *declarando* qué *workspace. Si el directorio declarado aguanta ninguno, andando a su padre y
tranquilamente *minting un *credential a cualquier *workspace las vidas allí arriba es la cosa peor esta
función podría hacer. *Git Sorteos la línea en el mismo sitio - paseos de descubrimiento arriba, *`--git-dir` y
*`GIT_DIR`  no - y para la misma razón.

**Hallazgo nada no es un error aquí.** Esto nombra un directorio; *`open` posee "es esto un
*workspace?" Y ya cria *`NotAWorkspace` nombrando la ruta  estuvo dado. Una negativa aquí sería
 dos errores para uno condicionan, y haría la función no-total para el servidor, el cual llama
él dentro de un mango perezosamente abierto que espera exactamente un modo de fallo.

**Nada está normalizado.** *`_resolved` Es el coloca una ruta acaece canónica y  corre dentro de
*`init`/*`open`; expandiendo *`~` dos veces es cómo dos ortografías de uno *workspace el inicio que parece dos
*workspaces.

Un vacío *`VISIONSET_WORKSPACE` va al traste a caso 3 más que resolver a *`Path("")`, porque
una concha no puede decir *`VISIONSET_WORKSPACE=` de un *unset variable.

## En una terminal

```bash
visionset init ./datasets/robots          # or `visionset init` for the working directory
```

Tres valor de decisiones que declara, porque  son el opuestos de cada otra orden es:

- **Un posicional *`PATH`, no *`--workspace`.** Cada otra orden toma un *workspace aquello existe;
  esto un nombres dónde para hacer uno. La bandera leería como "opera encima esto", el cual no es qué está
  siendo dijo.
- **No utiliza *`resolve_workspace_root`.** Andando arriba para encontrar un sitio para *crear*
  algo es precisamente el modo de fallo el *resolver  la precedencia discute en contra - y aquí
   sería irreversible, desde la respuesta es un nuevo *workspace en alguien más  directorio más que
   una orden que tocó el incorrecto un. No lee *`$VISIONSET_WORKSPACE` tampoco.
- ** Cierra el *workspace lo sólo hizo.** *`WorkspaceService.init` Entrega uno recula *abierto*; una orden
  que regresado sin cerrar  hebra *`visionset.db-wal` junto a él para el lector próximo para
  recuperar.

La raíz va a *stdout sólo, tan *`WS=$(visionset init ./robots)` es exactamente la ruta - resuelto,
el cual es la respuesta útil  cuándo  escribiste *`.`. *`WorkspaceNotEmpty` Y *`WorkspaceAlreadyExists` tanto
llegar tan uno sentencia en salida 1, y tampoco gana una pista: sus mensajes propios ya nombran el
remedio.

## *`format_version` Las vidas en una colocan

La base de datos es la potestad única . *`_visionset_meta.format_version` Dice qué generación del
*schema unos controles de lima, y *`alembic_version` dice qué revisión; ambos vivo dentro de la lima
 describen y está escrito en el transacción que cambios el *schema.  Hay ninguna lima de
marcador del sidecar, porque una segunda copia de un hecho es una segunda cosa para mantener en *sync a mano, y una
migración interrumpida entre el dos dejaría *`open` adivinando cuál para creer. Una lima de quién
dos marcadores discrepan está rechazado, no adivinado en (ve
[el *states](architecture/decisions/a-workspace-database-has-one-revision-and-one-format.md#the-states)).

Si un marcador es nunca querido para ergonomías - decir, para un *`visionset` orden que paseos arriba
directorios de padre la manera *`git`  - el constreñimiento a #coto es que  tiene que ser
**contenido -libre** (existencia sólo, ningún interior de versión) y **tolerado cuándo ausente**, o el
problema de drift viene directamente atrás.

## Nombres de proyecto

Unique por *workspace, ignorando caso y circundante *whitespace. Aplicado dos veces, y ambas
mitades son necesarias:

- **El índice único** *`uq_project_workspace_name` en *`project (workspace_id, name COLLATE
  NOCASE)` es la *garantía*.  Aguanta a través de procesos, a través de bugs de servicio, y a través de
  cualquier ruta de código futura que olvida para pedir.
- ***`WorkspaceService.require_project_name`** Es el *mensaje de error*.  Corre dentro de la unidad de la
  visita de obra, antes del insertar.

El *pre-el control no es redundancia. Una vulneración de constreñimiento acaba la transacción  pasó en
 - *SQLAlchemy los residuos más allá obran encima él - así que un servicio no puede insertar primero y traducir el
fallo a un error de ámbito amistoso después. Cualquier visita que necesidades *`ProjectNameTaken`
*y* un atómicos *multi-remar escribir (creando un proyecto junto con su *dataset, por ejemplo)
tiene que comprobar primero. Aquello es por qué *`require_project_name` toma la visita  *`uow` en vez de
inaugural su propio.

Normalización, y donde cada capa aplica:

| Regla | Donde |
| --- | --- |
| *NFC normalización, exterior *whitespace servicio | desnudado, en el camino en - esto es el caso de |
| forma almacenado -comparación insensible (*Unicode *`casefold`) | caso |
| de servicio-comparación insensible (*ASCII, *`COLLATE NOCASE`) | el nombre |
| de espacio del índice rehusado (*`InvalidName`) | el servicio |
| más largo que 255 caracteres, o aguantando un carácter de control, tabulador o pausa de línea, rehusados (*`InvalidName`) | servicio, encima escribir sólo |

*NFC Asuntos *concretely: *macOS *filesystems la mano fuera descompuso series, tan *`café` escritos en
Visor y *`café` escrito en una terminal es secuencias de byte diferente  que no tiene que acaecer dos
proyectos. Interno *whitespace queda sólo - *`road signs` y *`road  signs` es distinto,
porque colapsando las carreras de espacios reescribirían la entrada del usuario para ninguna invariante.

La #periodo y control-control de reglas del carácter para cada nombre el *kernel tiendas - proyecto,
lote, fuente, *token, conexión de inferencia, *assignee - y aplicar cuándo un nombre está escrito, nunca
cuándo un almacenado uno está leído o miraba arriba, así que un nombre almacenado antes de la regla existió cargas quietas
y todavía resuelve. 255 es el techo común en un *filename y el límite propio del cable en un
nombre; un carácter de control o pausa de línea partirían una fila de cada listando que lo imprime.

Las dos reglas de comparación difieren en lograr (*Unicode *vs *ASCII), y que la ruptura es deliberada:
el índice coge los usuarios de colisión de hecho marca en la capa de almacenamiento, mientras el servicio
tiene la serie normalizada llena a mano y puede ser más estricto. El servicio nunca es *más suelto*
que el índice, así que nada resbala a través de.

*`require_project_name(uow, name, exclude=project_id)` Deja un rebautizar mantener su nombre propio.

## *Concurrency, *plainly

Uno *SQLite lima en ***WAL modo**, un **5 *s *`busy_timeout`** en cada conexión, un motor por
abierto *`WorkspaceService`, y una cruz-cerradura de proceso sólo mientras un *workspace está siendo *upgraded.

***Guaranteed, bajo cualquier número de procesos:** un *workspace nunca puede contener dos *`project`
filas cuyos nombres son iguales bajo *ASCII el caso que pliega. Aquellos controles porque la garantía es un
índice  evaluado dentro de *SQLite es escribe transacción, no el servicio  *`SELECT`. Cada escribir
es una transacción, así que ningún medio-la operación acabada puede ser observada.

**Lectores nunca bloque, y nunca es bloqueó.** Aquello es lo que  *WAL compra, y es por qué la tienda
lo utiliza: un de fondo *ingest aguantando un escribir la transacción no para la
petición *handlers lectura junto a él. Un lector ve el último estado comprometido, no la obra del
 escritor en progreso.

**Los escritores son *serialized, y espera hasta *`busy_timeout` para su turno.** *SQLite Permisos un
escritor a la vez a toda costa de modo de revista. Un escribir aquello espera el *timeout fuera cria
*`WorkspaceBusy` - un error de ámbito, traducido en el adaptador como cada otro (ve
[persistencia.*md](persistence.md#connection-posture)), y transitorio: el remedio es a *retry.
 Es intencionadamente *no* *`WorkspaceCorrupt`, el cual es
donde el adaptador archiva los fallos *retrying no puede fijar.

**Todavía no *guaranteed:** qué error el perdedor de una raza de nombre ve. Dos procesos pueden ambos
pasan el *pre-control; entonces cualquiera el segundo insertar golpes el índice y cria
*`ConstraintViolated` - una visita *re-cria que como *`ProjectNameTaken`, así que usuario-el
comportamiento visible se queda correcto - o uno de ellos esperas fuera del *timeout y coge *`WorkspaceBusy`. Ambos
son respuestas sinceras , y ambos son ahora errores de ámbito.

Abriendo la misma ruta dos veces cede dos motores independientes sin compartidos *cache y no
en-cerradura de proceso: ***VisionSet es solo-escritor por convención, no por aplicación.** Un mucho tiempo
escribir la transacción es por tanto todavía una cosa para evitar más que una cosa la tienda defiende
en contra - cuál es por qué, por ejemplo, *`IngestService` lee, *hashes y sondas cada lima
*fuera de* la transacción que lo graba, cometiendo entre elementos más que a través de ellos.
*`busy_timeout` Acorta la ventana; no hace aguantando una transacción a través de un descodificar
aceptable.

Dos endurecimientos quedan *untaken, y uno de ellos está declinado más que meramente pendiente.
*`BEGIN IMMEDIATE` Para escribir las transacciones harían cada contendidos escribe espera en vez de
nunca fallando rápido - pero *`unit_of_work()` sirve lee y escribe igualmente, sin leído-variante
única, así que una transacción inmediata tomaría el escribir cerradura para *cada* leído y *serialize
exactamente el *concurrency *WAL estuvo adoptado para.  se queda fuera a no ser que la unidad de obra crece un
leído-forma única. Una lima de cerradura aconsejable, el cual giraría "solo-escritor por convención" a
aplicación, es todavía abierto.

**Un *upgrade es la excepción:  corre sólo.** Abriendo un *workspace detrás de la jefa está rechazada
*`WorkspaceBusy`, antes de la copia de seguridad y antes de cualquier escribir, mientras cualquier cosa más lo tiene abierta. Tres
cosas dicen tan:

- El *workspace el directorio está cerrado exclusivamente, sin esperar, para el entero *upgrade, así que un
  segundo *VisionSet *upgrading el mismo *workspace, o uno aguantando un interior de reserva de la exportación él,
  está rechazado. La cerradura No crea ninguna lima y está liberado por el sistema operativo cuándo los fines
  de proceso, aun así  acaba;
- *SQLite él está pedido si cualquiera otra conexión tiene la base de datos abierta: cada conexión a
  un *WAL la base de datos mantiene una cerradura compartida en la lima para mientras  es abierto, *idle o no y
  *whichever la complexión lo abrió, así que una conexión que no puede tomar una cerradura exclusiva dentro del ocupado
  *timeout tiene empresa. Un abierto *`WorkspaceService` mantiene uno *idle conexión para su vida entera por esta razón
   ;
- el *upgrade carreras de transacción en exclusivos cerrando modo, así que una conexión al *WAL la base de datos
  abierta mientras la copia de seguridad era tomada, y aquello lo ha leído desde entonces, está rechazado también; uno aquello
  ha no leerlo todavía aguanta ninguna cerradura y no es visto. Los marcadores están leídos otra vez bajo la cerradura.

Los límites son *SQLite es y la #programa es. Una base de datos todavía en *rollback-modo de revista no mantiene ninguna
cerradura mientras *idle, así que un holding de complexión más viejo un abierto entre las declaraciones no es vistas - cada
*VisionSet la complexión cambia un *workspace a *WAL cuándo  lo abre. En las ventanas allí es ninguna cerradura
de directorio, y en un sistema de lima de la red la cerradura no puede ser concedida; ambos son *logged y el *upgrade
confía en *SQLite está cerrando sólo, el cual un sistema de lima de la red no hace fiable tampoco. Un
*workspace pertenece en un disco local.

### Un servidor por *workspace

El modelo soportado es **un proceso de servidor  por *workspace**.  Está documentado, no aplicado, y
aquello es una limitación  de esta emisión:  hay ninguna lima de cerradura, arrendamiento o *heartbeat, y añadiendo un es
una decisión arquitectónica aquello no ha sido tomado, no un descuido - así que la consecuencia de
ignorar  está declarado aquí. Cuándo unos inicios de servidor, el expedidor de trabajo resuelve
cada trabajo de fondo todavía marcado *`running` como fallado ("izquierdo corriendo por un proceso anterior"),
porque en el modelo soportado tal fila sólo puede pertenecer a un proceso que está ido. Un segundo
servidor empezado en el mismo *workspace no puede decir un trabajo vivo del primer de un muerto un, así que
** falla el primer servidor está corriendo trabajos** mientras aquellos trabajadores llevan encima; su más tardío escribe
entonces cumplir las filas ya resolvieron. Dos servidores encima uno *workspace es por tanto *unsupported, no meramente
lento.

Si  empezaste un segundo un: lo para, entonces *re-correr cualquier cosa los trabajos del primer servidor hacían
(una exportación o *ingest que informes *`failed` después del retomar es *re-corrido, no reparado). El CLI
y *MCP las superficies abren el *workspace directamente junto a un servidor de correr y es bien para corto
lee y escribe - el 5 *s ocupado *timeout absorbe la contienda - pero no corren el
expedidor, así que nunca resuelven los trabajos de otro proceso.

## Cuándo un escribir falla

Un disco lleno es *`WORKSPACE_DISK_FULL` y un rechazado escribe es *`WORKSPACE_NOT_WRITABLE`; tampoco es
corrupción, y los pasos de recuperación son en
[persistencia.*md](persistence.md#when-a-write-fails-disk-full-and-permissions). Cada procedimiento
de recuperación - copia de seguridad, restaura, rodando un *upgrade atrás, obra interrumpida y las sobras  deja -
está recogido en [Recuperando un *workspace](recovery.md).

## Copia de seguridad, verifica y restaurar

Una copia de seguridad es un directorio , y nada pero limas:

```
<backup>/
  visionset.db           a consistent snapshot, without -wal or -shm
  blobs/                 every blob, at the same sharded paths
  exports/               the exports tree
  backup-manifest.json   written last: manifest_version, the VisionSet version, the
                         workspace's format_version, created_at (UTC), and every file's
                         relative path, size and SHA-256
```

| | #Cli | *MCP |
| --- | --- | --- |
| Posterior arriba del *workspace | *`visionset workspace backup DEST` | *`backup_workspace` |
| Control una copia de seguridad, o un *workspace | *`visionset workspace verify [PATH]` | *`verify_workspace` |
| Restaurar a un directorio fresco | *`visionset workspace restore BACKUP DEST` | *`restore_workspace` |
| Decir si esta complexión abre un *workspace | *`visionset workspace check [PATH]` | - |
| Recuperar un fue a la deriva *workspace a un directorio fresco | *`visionset workspace recover SOURCE DEST` | - |

*SDK Las visitas utilizan *`WorkspaceService.backups()`, un *`BackupService` compuestos con el *default adaptador de base de datos.  hay sin descanso ruta: una copia de seguridad lee y escribe directorios
en la máquina que controles el *workspace, el cual es una operacióndenivel anfitrión  (ve
[superficies.*md](surfaces.md#intended-limits)).

**Copia de seguridad.** Seguro mientras un servidor está corriendo: la base de datos está copiada con *SQLite  copia de seguridad on-line
*API en una conexión que toma *SQLite  cerraduras, así que el *snapshot es compatible e incluye lo que
el escribir-adelante controles de registro, y la copia tiene que pasar *`PRAGMA quick_check` antes del manifestar está
escrito (*`BACKUP_VERIFICATION_FAILED` *otherwise). Aquella conexión puede crear *`-wal`/*`-shm`
junto a un cerró *workspace para la #periodo de la copia y les saca cuándo  cierra. El
*workspace no es abierto y no emigrado, así que un *workspace esta complexión emigraría puede ser reculado
arriba como  es. Cada *blob copiado está comprobado contra el digerir  está nombrado para, y un averiado uno
rechaza la copia de seguridad, nombrándolo. A la izquierda fuera, porque ninguno de él es *workspace contenido: *`uploads/`
(escenificando, reproducible del cargar), un *pre-liberar *`models/` directorio (pesos obsoletos;
los pesos actuales son en el usuario  *Hugging Cara *cache y nunca es en una copia de seguridad),
*`.ui-session`, *`backups/`, y el *temporaries unas hojas de escritor asesinadas (*`blobs/.put-*` y el
trabajo de exportación  *`exports/<release>/.tmp-*`). El la excepción es un directorio de exportación retirado ,
*`.tmp-<format>-<token>.old`, cuándo ningún *`<format>/` sienta junto a él: un matar entre una exportación  dos
rebautiza dejado lo como la copia única, así que  está reculado arriba, y el inicio de un servidor-arriba la porra lo rebautiza atrás
en el restaurado *workspace. Una exportación archiva un trabajo de exportación reemplaza mientras las carreras de copia de seguridad queda fuera.
Un enlace simbólico, o algo aquello no puede ser leído, *anywhere bajo *`blobs/` o *`exports/` residuos
la copia de seguridad con *`WORKSPACE_CORRUPT` más que ser silenciosamente *skipped - reemplazar el enlace con las
limas  señala en, o hacer el directorio legible. Un directorio ilegible en *`blobs/` aquello no
es uno de su dos-dígito *shards, como un volumen  *`lost+found`, aguanta no *blob y está ignorado. Un directorio de copia de seguridad
no es un *workspace y no puede ser reculado arriba como uno. El destino no
tiene que existir o tiene que ser un directorio vacío, y no tiene que ser dentro del *workspace. La copia de seguridad está
construida en un escondido *sibling del destino, *`.<name>.tmp-<32 hex>`, y rebautizado a colocar
último, así que una copia de seguridad interrumpida nunca deja algo aquello mira completo. Una copia de seguridad que falla
saca que *sibling; uno cuyo proceso es asesinado lo deja, y nada lo barre (ve
[Recuperando un *workspace](recovery.md#leftovers-nothing-removes)). Un disco lleno o un rechazado escribe en el
El destino es *`WORKSPACE_DISK_FULL` o *`WORKSPACE_NOT_WRITABLE`, nombrando el destino; cualquiera
otra negativa del destino es *`BACKUP_DESTINATION_REFUSED`.

**Verifica.** Dado una copia de seguridad, cada lima es *re-*hashed contra el manifestar. Dado un *workspace,
cada *blob es *re-*hashed contra el digerir  está nombrado para, cada *blob los nombres de base de datos está
buscado, y la base de datos corre *`PRAGMA integrity_check` - en un leído-conexión única, así que el
*workspace es tampoco emigrado ni escrito, y un cerrado *workspace obtiene no *`-wal` o *`-shm`. Un
cerrado *workspace está leído sin tomar una cerradura, así que un servidor que los inicios que escriben durante el control
lo puede hacer el informe avería aquello no es allí; corrido lo otra vez para decir. Una copia de seguridad es manifestar nombres sólo
*`visionset.db`, un *blob en su *sharded ruta, o una lima bajo *`exports/`, cada cual una vez - cualquier cosa más
hace el manifestar ilegible - y cada *blob la base de datos de la copia de seguridad refiere a tiene que ser en él.
La respuesta es un informe  - *`missing`, *`mismatched`, *`unexpected`, *`database` y un derivado *`ok` -
nunca una negativa; *`visionset workspace verify` salidas 1 cuando *`ok` es falso. Entrada única que
no puede ser leído en absoluto residuos: una ruta que es tampoco (*`NOT_A_WORKSPACE`), o un manifestar aquello no
es uno (*`BACKUP_VERIFICATION_FAILED`).

**Restaura.** La copia de seguridad está verificada primero, y cualquier hallazgo rechaza el restaurar con
*`BACKUP_VERIFICATION_FAILED` antes de que cualquier cosa está escrita. Una copia de seguridad tomada por un más tardío *VisionSet es
*`WORKSPACE_FORMAT_TOO_NEW`. El destino no tiene que existir o tiene que ser vacío
(*`RESTORE_DESTINATION_REFUSED`): un restaurar nunca *overwrites un *workspace, incluyendo el la
copia de seguridad provino - restaurar junto a él, entonces intercambio los directorios tú. Cada lima es
*re-*hashed como  está copiado, y el resultado está construido en la misma clase de escondido *sibling y rebautizado
a colocar último. Una copia de seguridad más vieja está
restaurada como  es, y emigra el primer tiempo  está abierto, después de su propio *pre-copia de seguridad de migración.

***`backups/` Nunca es *pruned.** Como *blobs y exportaciones, nada elimina un *pre-copia de seguridad de migración:
si una generación vieja es todavía necesitada es la llamada del usuario. En aquellas copias de seguridad, *blobs y
publicó las exportaciones son enlaces duros  al *workspace  limas propias donde el sistema de lima deja (una
copia donde él  no), así que  costaron el disco poco allende la base de datos *snapshot - y
 comparten que el destino del disco. Enlazando una exportación es segura porque un trabajo de exportación reemplaza una exportación
publicada por rebautizar un nuevo uno a sitio, nunca por reescribir sus limas. Una orden corrida de dentro de una
copia de seguridad encuentra la copia de seguridad, no un *workspace, y está rechazado. Un *pre-copia de seguridad de migración protege contra una migración;
*`visionset workspace backup` a otro disco protege en contra perdiendo el disco.

**Control y recuperar.** *`check` Copias la base de datos al directorio provisional del sistema y ensaya
el abierto allí; *`recover` carreras el mismo código en un *snapshot en el destino está escondido *sibling, entonces
copia *blobs y las exportaciones como copia de seguridad hace y rebautiza él a sitio. El resultado es un *workspace
sin manifestar. Tampoco escribe el *workspace  lee. Qué recuperación puede reparar es en
[recuperación.*md](recovery.md#a-workspace-whose-schema-drifted).

## Servicios qué más tardíos están compuestos

*`WorkspaceService` Es el mango cada otro servicio depende encima. *`ProjectService` Es el
primer de ellos, y la forma  toma es la forma el resto toma:

```python
class ProjectService:
    def __init__(self, workspace: WorkspaceService) -> None:
        self._workspace = workspace

    def create(self, name: str, description: str | None = None) -> Project:
        with self._workspace.unit_of_work() as uow:  # one transaction per operation
            resolved = self._workspace.require_project_name(uow, name)
            project = uow.projects.add(
                Project(
                    workspace_id=self._workspace.workspace_id,
                    name=resolved,
                    description=description,
                )
            )
            uow.datasets.add(Dataset(project_id=project.id, name=resolved))
            return project
```

Cuatro hábitos que mantiene la frontera sincera:

- Tomar un *`WorkspaceService`, no una tienda y una ruta. Una dependencia, y  lleva el
  *workspace-reglas de nivel con él.
- Un *`unit_of_work()` por operación, y hacer el interior de operación entero él.
- Lograr los puertos a través del mango - *`workspace.metadata_store`, *`workspace.blob_store`,
  *`workspace.event_bus`, *`workspace.image_processor`,
  *`workspace.auth_provider`, *`workspace.job_queue`. Ningún servicio otro que *`workspace_service`
  tendría que nombrar *`SqliteMetadataStore`, *`FilesystemBlobStore`, *`InProcessEventBus`,
  *`PillowImageProcessor`, *`StoredTokenAuthProvider` o *`SqliteJobQueue`
  — si un segundo un , el punto de composición ha parado siendo solo.
- Publicar [*events](events.md) *después de* el *`unit_of_work()` bloque, nunca interior él. Un
  anuncio es aproximadamente obra que comprometido, y un suscriptor que cria tiene que tener nada
  dejó para rodar atrás.
