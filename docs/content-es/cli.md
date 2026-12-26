# La línea de comandos

Ejecuta `visionset` en una terminal para administrar un workspace local. La CLI llama al SDK en el
mismo proceso, así que funciona sin un servidor de API en ejecución.

`ingest` lee un directorio de imágenes fijas o, con `--point-clouds`, escaneos de nubes de puntos.
Si recibe un archivo de video, extrae fotogramas con el FFmpeg 6.1 o posterior del sistema (consulta
[Ingesta de video en el servidor](ingest.md#server-side-video-ingest)). Para crear etiquetas, usa el
navegador, REST, MCP, `visionset annotation` o un modelo mediante `pre-label`. El comando `job mark`
registra el progreso de un activo.
Consulta [Interfaces](surfaces.md) para ver la comparación completa.

Todos los comandos de abajo aceptan `[--json]` y `[--workspace]` salvo que la tabla diga otra cosa,
y ambas opciones se omiten en este listado para que sea legible.

**Identificadores.** Un proyecto se indica por nombre o ID. Los lotes, las tareas y los activos se
indican por UUID, que imprimen los comandos que los crean o los listan. `--jobs-of N` en
`batch approve` significa N activos por tarea.

**El archivo de esquema** que reciben `schema apply` y `schema draft set` es el mismo documento JSON
que REST acepta como versión del esquema, y el más pequeño es:

```json
{ "classes": [{ "name": "sign", "geometries": ["bbox"] }] }
```

```
visionset --version
visionset init [PATH] [--name NAME]                      # neither --json nor --workspace

visionset project create NAME [--description TEXT]
visionset project list                                   # --json: each project carries its digest
visionset project show PROJECT                          # --json: the project, as REST returns it
visionset project dataset PROJECT                       # the project's one dataset
visionset project stats PROJECT                         # everything ingested, not the trunk
visionset project progress PROJECT                      # assets per annotation state, all batches
visionset project update PROJECT [--name NAME] [--description TEXT]   # at least one; "" clears the description
visionset project delete PROJECT [--yes]                 # states the cascade, then asks
visionset schema apply (FILE | --class NAME[:GEOMETRY[,GEOMETRY]]...) --project P [--description TEXT] [--provenance curated|annotation] [--allow-destructive]
visionset schema list --project P
visionset schema show --project P [--version N]          # the active version when omitted
visionset schema compare FROM TO --project P
visionset schema preview FILE --project P                # what applying FILE would do, writing nothing
visionset schema blocking-assets FILE --project P [--limit N] [--offset N]
visionset schema draft show --project P [--kind curated|annotation]
visionset schema draft set FILE --project P [--kind K] [--note TEXT] [--revision N] [--based-on V | --clear-based-on]
visionset schema draft clear --project P [--kind K]
visionset schema draft publish --project P --revision N [--kind K] [--allow-destructive]

visionset ingest DIRECTORY --project P [--batch-name NAME | --batch-id ID] [--source-name NAME] [--group-label NAME] [--point-clouds FRAME] [--start]
visionset import FORMAT PATH --project P [--consent-lossy KIND]... [--dry-run]
visionset calibration show|clear --project P --source SOURCE_ID|--asset ASSET_ID
visionset calibration set FILE --project P --source SOURCE_ID|--asset ASSET_ID
visionset depth show|clear --project P --asset ASSET_ID
visionset depth set FILE --project P --asset ASSET_ID [--convention z|ray] [--scale M --invalid-value N] [--source TEXT]
visionset depth estimate CONNECTION --project P --asset ASSET_ID
visionset depth export OUTPUT --project P --asset ASSET_ID
visionset embed run --project P --batch BATCH_ID|--asset ASSET_ID... [--regions] [--assets] [--model MODEL] [--device DEVICE] [--context-margin F] [--min-side N] [--no-square] [--mask-outside]
visionset embed list --project P --batch BATCH_ID|--asset ASSET_ID... [--model MODEL] [--context-margin F] [--min-side N] [--no-square] [--mask-outside]
visionset embed search --project P --asset ID|--annotation ID|--text TEXT [--regions] [--occurrence ID] [--release TAG] [--class C]... [--geometry G]... [--split S]... [--include-self] [--limit N] [--cursor C] [--context-margin F] [--min-side N] [--no-square] [--mask-outside] [--json]   # read-only
visionset embed near-duplicates --project P [--regions] [--release TAG] [--threshold F] [--candidates N] [--limit N] [--context-margin F] [--min-side N] [--no-square] [--mask-outside] [--json]   # read-only
visionset batch list --project P
visionset batch create --project P --name NAME [--asset ASSET_ID]...
visionset batch show BATCH_ID
visionset batch assets BATCH_ID [--job JOB_ID] [--progress STATE]... [--sort membership|confidence] [--limit N] [--offset N]
visionset batch add-assets|remove-assets BATCH_ID --asset ASSET_ID...
visionset batch repin BATCH_ID [--allow-destructive]
visionset batch delete BATCH_ID [--yes]
visionset batch approve BATCH_ID [--jobs-of N] [--start]
visionset batch pre-label BATCH_ID CONNECTION [--minimum-confidence FLOAT] [--class-minimum-confidence CLASS=FLOOR]... [--replace-model-labels] [--geometry SHAPE]... [--task TASK] [--prompt KIND] [--label-policy POLICY]
visionset project pre-label PROJECT CONNECTION [--batch BATCH_ID]... [--minimum-confidence FLOAT] [--class-minimum-confidence CLASS=FLOOR]... [--geometry SHAPE]... [--task TASK] [--prompt KIND] [--label-policy POLICY]
visionset batch start|promote BATCH_ID
visionset batch complete|finish BATCH_ID [--promote]

visionset job list --batch BATCH_ID
visionset job show JOB_ID
visionset job assign JOB_ID --assignee NAME | --clear
visionset job next JOB_ID [-n COUNT]
visionset job progress|start|complete JOB_ID
visionset job mark JOB_ID ASSET_ID --progress STATE
visionset job confirm-pre-labeled JOB_ID [--min-confidence FLOAT]
visionset job pre-label JOB_ID CONNECTION [--minimum-confidence FLOAT] [--class-minimum-confidence CLASS=FLOOR]... [--replace-model-labels] [--geometry SHAPE]... [--task TASK] [--prompt KIND] [--label-policy POLICY] [--range-start N --range-count M]
visionset job cancel-pre-label JOB_ID
visionset job abandon-pre-label JOB_ID --run RUN_ID --owner OWNER [--yes]

visionset annotation list JOB_ID ASSET_ID
visionset annotation add|update JOB_ID FILE|-            # add accepts [] as a no-op
visionset annotation delete JOB_ID ANNOTATION_ID...
visionset track occurrences|list --source SOURCE_ID
visionset track occurrences --asset ASSET_ID
visionset track show TRACK_ID
visionset track proposals JOB_ID [--run RUN_ID]          # reads a recorded run; writes nothing
visionset track status TRACK_ID --batch BATCH_ID
visionset track create --source SOURCE_ID --class C [--external-id X]
visionset track start --job JOB_ID --occurrence OCCURRENCE_ID --annotation ANNOTATION_ID
visionset track observe TRACK_ID --job JOB_ID --occurrence OCCURRENCE_ID --annotation ANNOTATION_ID
visionset track unobserve TRACK_ID --job JOB_ID --occurrence OCCURRENCE_ID [--occurrence OCCURRENCE_ID ...]
visionset track set-class TRACK_ID --job JOB_ID --class C
visionset track merge TRACK_ID ABSORBED_ID --job JOB_ID
visionset track split TRACK_ID --job JOB_ID --occurrence OCCURRENCE_ID
visionset track delete TRACK_ID --job JOB_ID [--with-annotations]
visionset sequence propose JOB_ID --connection NAME_OR_ID --source SOURCE_ID --start N --end N --seed OCCURRENCE_ID:ANNOTATION_ID... --direction forward|backward|bidirectional [--runtime DRIVER]
visionset sequence refresh JOB_ID FILE|- --seed OCCURRENCE_ID:ANNOTATION_ID...   # after a keyframe correction; writes nothing
visionset sequence show|cancel JOB_ID RUN_ID              # show writes nothing; cancel stops a run anywhere
visionset sequence review JOB_ID FILE|- [--only PROPOSAL_ID]... [--rejected PROPOSAL_ID]...   # writes nothing
visionset sequence accept JOB_ID FILE|- [--only PROPOSAL_ID]...   # all or none

visionset release publish --tag T --project P [--split TRAIN,VAL,TEST [--seed N] [--group-by group_label|sequence [--block-size N]]] [--allow-unreviewed]
visionset release split-preview --project P --split TRAIN,VAL,TEST [--seed N] [--group-by group_label|sequence [--block-size N]] [--allow-unreviewed] [--json]
visionset release split-report TAG --project P [--json]
visionset release split-leakage TAG --project P [--threshold F] [--candidates N] [--limit N] [--evidence KIND ...] [--json]   # read-only
visionset release quality TAG --project P [--format F | --target T] [--json]   # always exit 0 when produced
visionset dataset quality --project P [--json]
visionset dataset embeddings --project P [--mask-outside] [--json]   # read-only coverage and stale vectors
visionset dataset image-signals --project P [--min-short-edge N] [--min-sharpness X] [--json]   # info only, always exit 0 when produced
visionset dataset outliers --project P [--kind asset|region] [--method lof|knn] [--k N] [--json]   # info only, always exit 0 when produced
visionset dataset representativeness --project P [--kind asset|region] [--group-by none|label_class] [--k N] [--clusters N] [--json]   # info only, always exit 0 when produced
visionset dataset projection --project P [--kind asset|region] [--method pca] [--limit N] [--k N] [--seed N] [--min-per-class N] [--json]   # a read-only picture, always exit 0 when produced
visionset dataset subset --project P --budget N [--kind asset|region] [--method kcenter|facility] [--seed N] [--min-per-class N] [--max-per-class N] [--json]   # a preview, always exit 0 when produced
visionset dataset suspect-annotations --project P [--predictions FILE] [--json]   # suspicions only, always exit 0 when produced
visionset dataset missing-annotations --project P [--predictions FILE] [--json]   # suggestions only, always exit 0 when produced
visionset dataset review-queue --project P [--evidence FILE] [--size N] [--seed N] [--reopen KEY]... [--reopen-all] [--vectors] [--json]   # a ranking only, always exit 0 when produced
visionset analytics metrics --project P [--release TAG] [--json]
visionset analytics query --project P [--release TAG] --metric M [--class C]... [--geometry G]... [--split S]... [--group-by D] [--bins N] [--limit N] [--cursor C] [--json]   # read-only; unavailable exits 0
visionset analytics compare --project P --metric M [--baseline-release TAG | --baseline-selection TOKEN] [--proposed-release TAG | --proposed-selection TOKEN] [--class C]... [--geometry G]... [--split S]... [--group-by D] [--bins N] [--json]   # read-only
visionset analytics occurrences TOKEN [--limit N] [--offset N] [--json]
visionset analytics correct TOKEN --name N [--dry-run] [--json]   # a correction draft per original batch; --dry-run writes nothing
visionset curation view create NAME --project P --kind K [--release TAG] [--spec FILE] [--frozen] [--json]
visionset curation view list --project P [--json]
visionset curation view show NAME --project P [--revision N] [--status S] [--limit N] [--offset N] [--json]   # never recomputes
visionset curation view revise NAME --project P --kind K [--release TAG] [--spec FILE] [--frozen] [--json]
visionset curation view run|freeze NAME --project P [--json]
visionset curation view status NAME KEY pending|reviewed|skipped --project P [--revision N] [--json]   # the view only
visionset curation view delete NAME --project P [--yes] [--json]
visionset dataset show --project P
visionset dataset stats --project P                      # the trunk, not the project
visionset dataset assets --project P [--limit N] [--offset N] [--name Q] [--label-class C]... [--release TAG]
visionset dataset annotations ASSET_ID --project P       # promoted labels, not a batch's drafts
visionset dataset remove-asset ASSET_ID --project P      # membership only, no prompt
visionset dataset changes --project P [--limit N] [--offset N]
visionset release list --project P
visionset release show TAG --project P
visionset release manifest TAG --project P [--output PATH]   # the frozen bytes, unparsed
visionset release assignment TAG --project P             # asset ids per fold
visionset release verify TAG --project P
visionset export --project P --release TAG --target T|--format F --out DIR [--allow-lossy] [--allow-non-empty] [--recipe NAME] [--include-class NAME ... | --exclude-class NAME ...]
visionset export --project P --release TAG --target T|--format F --check   # writes nothing; exit 1 = it loses something
visionset export --project P --release TAG --target T --exclude-class NAME --check --json   # a class selection: only some classes
visionset recipe create NAME --project P --spec FILE | --resize letterbox:640x640 --augment hflip --variants 2 --target T
visionset recipe create NAME --project P --preset detection [--variants 4] [--balance uniform|class_target:CLASS=N,...] [--max-variants N]
visionset recipe list|show NAME|update NAME|delete NAME --project P
visionset recipe operations                              # no --workspace: the registered augmentations
visionset recipe presets                                 # no --workspace: the ready-made recipes
visionset format list                                    # no --workspace: it opens nothing
visionset geometry list                                  # no --workspace: the shapes this build can store
visionset background-job list [--state STATE]            # read-only: queued machine work
visionset background-job show JOB_ID
visionset background-job artifact JOB_ID [--out PATH]    # a succeeded export's archive; never overwrites
visionset format matrix                                  # every format, each direction, and what backs it
visionset target list                                    # the models a release can be exported for

visionset backfill-thumbnails --project P
visionset token create --name NAME
visionset token list
visionset token revoke NAME [--yes]
visionset inference create NAME --type local|http --model ID --revision REV
                               [--device cpu|mps|cuda|cuda:N] [--precision fp16|fp32]
                               [--endpoint URL] [--provider DRIVER_ID] [--credential-env NAME]
                               [--origin huggingface|custom|robomous]
visionset inference list                                 # SETUP names a cache that is not available
visionset inference show|update|delete NAME_OR_ID          # update: the model only while not set up
visionset inference size MODEL_ID --revision REV         # no --workspace; says what is already cached
visionset inference providers [--probe-devices]          # no --workspace: it opens none; the flag lists devices; CACHE is read offline
visionset inference download NAME_OR_ID [--repair]          # --repair: re-fetch damaged files only
visionset inference check-integrity NAME_OR_ID
visionset inference test-endpoint NAME_OR_ID             # http only: what it answers
visionset inference plan BATCH_ID CONNECTION [--geometry SHAPE]... [--task TASK] [--prompt KIND]
visionset inference propose JOB_ID ASSET_ID CONNECTION [--geometry SHAPE]... [--class-geometry CLASS=SHAPES]... [--minimum-confidence FLOAT] [--class-minimum-confidence CLASS=FLOOR]... [--task TASK] [--prompt KIND] [--label-policy POLICY] [--segmenter NAME_OR_ID | --pose NAME_OR_ID | --pipeline FILE|-]
visionset inference pipeline validate FILE|- [--prompt KIND]   # runs no model; prints the pipeline id
visionset inference accept FILE|- [--only PROPOSAL_ID]... [--reviewed]
visionset settings                                       # no --workspace: version, tracking, executor
visionset server [--host] [--port 1-65535] [--reload]    # no --json; exit 1 if it cannot bind
visionset mcp                                            # stdio; no --json
```

## El ciclo, como script

```bash
WS=$(visionset init ./datasets/robots)
export VISIONSET_WORKSPACE="$WS"          # say it once; no command needs -w after this

visionset project create road-signs
visionset schema apply schema.json --project road-signs   # or: --class car --class truck:bbox
BATCH=$(visionset ingest ./incoming --project road-signs)

visionset batch approve "$BATCH" --jobs-of 100 --start
# …label in the app, or with `visionset annotation add` (`job mark` records progress only)…
visionset batch finish "$BATCH" --promote   # closes the jobs and the batch together

visionset release publish --tag v1.0 --project road-signs --split 0.7,0.15,0.15
visionset release verify v1.0 --project road-signs && \
  visionset export --project road-signs --release v1.0 --format coco --out ./out
```

[`examples/cli_end_to_end.sh`](../../examples/cli_end_to_end.sh) es ese recorrido con sus
aserciones todavía incluidas, y se ejecuta en CI con cada cambio.

## Tres códigos de salida, y ningún otro

| | Significado |
| --- | --- |
| **0** | el comando hizo lo que dijo |
| **1** | un rechazo de dominio o cualquier otra falla (una oración en stderr, sin traceback) **o la respuesta es no** |
| **2** | un error de uso, lanzado y formateado por el propio Click |

Hay un solo código distinto de cero para toda la familia `VisionSetError`, en lugar de una tabla que
asigne a cada error el suyo. Esa es la diferencia deliberada con [la interfaz REST](api.md), donde
un cliente decide según un `code` legible por máquina porque es un programa; un shell distingue
entre cero y distinto de cero, y una persona lee la oración. Un programa que necesite el código
pasa `--json`, y el rechazo llega por stdout con él.

Donde el mensaje propio del kernel nombra una API de Python (`NotAWorkspace` termina en "use
`WorkspaceService.init` to create one"), la CLI agrega una segunda línea que nombra algo que
realmente se puede hacer en la terminal. No reescribe la oración del kernel: torcer un mensaje de
dominio hacia una interfaz es lo que deja a las demás con la redacción equivocada.

```
$ visionset server
Error: /tmp is not a VisionSet workspace (no visionset.db); use WorkspaceService.init to create one
Point at one with --workspace, or set VISIONSET_WORKSPACE.
$ echo $?
1
```

Ninguna falla imprime un traceback; uno nombra las rutas de la propia instalación y le dice a una
persona menos que una oración. Todo lo que queda fuera de `VisionSetError` (un directorio ilegible,
un destino que no se puede crear, un bug) se captura una sola vez, en el comando raíz, y sale con 1
como un rechazo. Su oración nunca repite el texto de la excepción: un rechazo del sistema de
archivos dice por qué y nombra solo el último componente de la ruta
(`Error: Permission denied: out`), y cualquier otra cosa nombra solo el tipo de excepción. Con
`--json` es el mismo documento que un rechazo, con `code` igual a `INTERNAL_ERROR` y `detail`
`null`. Define `VISIONSET_DEBUG=1` para que el traceback se imprima en stderr antes de esa oración,
para un reporte de bug; stdout y el código de salida no cambian.
`Ctrl-C` no se captura. Cuando una llamada al kernel rechazaría con algo fuera de esa familia por un
motivo que la línea de comandos puede nombrar (un `--split` cuyas fracciones no suman lo debido, un
archivo de esquema que no es JSON), la CLI lo detecta **antes** de la llamada y lanza el error de
uso propio de Click, de modo que termina en 2 con el motivo real.

**El código 1 también significa "la respuesta es no".** `visionset release verify` se ejecuta,
encuentra daños y sale con 1 con una oración que los nombra; nada se rechazó y nada falló en el
comando. Eso es lo que `grep` y `diff` ya quieren decir con una salida distinta de cero, y es la
única manera de que un script decida según el resultado sin interpretar la salida:

```bash
visionset release verify v1.0 --project road-signs && ./train.sh
```

Un UUID mal formado es un **2**, no un 1: lo rechaza el propio tipo de Click, y la solicitud no
podría haber nombrado nada. Es la misma decisión que toma
[la interfaz REST](api.md#the-two-shapes-of-422) cuando responde 422 en lugar de 404. Un *nombre*
que no coincide con nada es un 1, porque podría haber coincidido.

## Stdout son datos; stderr es todo lo que lee una persona

```bash
TOKEN=$(visionset token create --name ci)     # exactly the secret, nothing else
WS=$(visionset init ./datasets/robots)        # exactly the resolved workspace root
BATCH=$(visionset ingest ./incoming -p road)  # exactly the batch id
visionset token list | tail -n +2             # the rows without the header
```

Un comando cuyo resultado es una sola cosa pone esa cosa en stdout y todo lo demás en stderr:
`init` la raíz del workspace, `project create` el ID nuevo, `ingest` el ID del lote, `schema apply`
el número de versión nuevo. La advertencia de "se muestra una vez", el reporte de ingesta por
archivo y cada línea "created ..." van a stderr, así que sobreviven a la redirección que más los
necesita.

Todo listado imprime un encabezado incluso sin filas, así que `tail -n +2` es estable, y **la
primera columna de los listados del flujo (`project`, `batch`, `job`, `release`, ...) es el ID**,
así que `awk '{print $1}'` también lo es. Los listados de cosas que no tienen ID (`recipe list`,
`format list`, `target list`, `inference providers` (un nombre), `token list` (un nombre) y
`schema list` (la versión)) empiezan con lo que una persona escribe para referirse a la fila:

```bash
visionset job list --batch "$BATCH" | tail -n +2 | awk '{print $1}'
```

Esa regla importa porque un nombre puede contener espacios internos (`normalize_name` recorta los de
los extremos y conserva a propósito los del medio), así que una columna inicial de nombre se
rompería en cuanto alguien escribiera `road signs east`. Usa `--json` cuando haya que interpretar un
listado que empieza por el nombre; para eso existen `token list --json` y `token create --json` (que
agrega el `secret`).

Cada listado nombra sus columnas una por una en lugar de volcar un modelo, por el motivo que
estableció `token list`: un campo agregado a un modelo de dominio no puede filtrarse a una salida
que nadie volvió a leer.

Columnas simples, nunca `rich.table`: el dibujo de cajas rellena hasta `$COLUMNS` y ajusta líneas,
lo que hace que la salida dependa del ancho y no se pueda probar ni procesar con `cut`.

## `--json`, y lo que promete

Las columnas son para una persona. `--json` es para un programa, y está disponible en todos los
comandos que imprimen algo:

```bash
visionset release list --project road-signs --json | jq '.items[] | .tag'
visionset batch list --project road-signs --json | jq '.items[] | select(.progress.unannotated > 0)'
```

El contrato:

- **Un documento JSON por invocación**, en stdout, con sangría y un salto de línea final. No es
  JSON-lines: un listado es un solo valor, así que una lectura parcial nunca se confunde con una
  completa.
- **Un listado es `{"items": [...], "total": n}`**, nunca un arreglo suelto, y uno vacío es
  `{"items": [], "total": 0}` en lugar de un error. Es el mismo sobre, con el mismo argumento a su
  favor, que [el de la API REST](api.md#conventions).
- **Un solo recurso o reporte es el objeto sin envoltura.**
- **Un rechazo es `{"error": {"code": ..., "message": ..., "detail": ...}}`** en stdout, también con
  salida 1 y la oración en stderr. `code` y `detail` son exactamente lo que
  [la API REST](api.md#the-full-table) responde ante el mismo rechazo (`detail.blockers` en
  `SCHEMA_CHANGE_WOULD_ORPHAN`, por ejemplo), y `detail` es `null` cuando no hay ninguno, así que
  un script decide según el código en lugar de interpretar stderr. Un comando que falla después de
  haber impreso ya parte de su salida la deja en su lugar, con el documento de error a
  continuación, así que un script debe revisar el código de salida antes de interpretar stdout.
- `--json` cambia lo que stdout *es*. No silencia stderr: una advertencia sigue siendo una
  advertencia.

**Las formas coinciden deliberadamente, clave por clave, con las de la API REST**, así que un script
pasa de `curl | jq` a `visionset --json | jq` sin volver a aprender nombres de campos. Esa
coincidencia no es una convención que alguien recuerde: `tests/cli/test_json_contract.py`
comprueba, para cada una de las treinta y seis formas que empareja, que la proyección de la CLI
tiene exactamente los campos del modelo de la API pública *y* que ese modelo la valida, lo que
detecta una marca de tiempo en formato incorrecto que una comparación de claves pasaría por alto.

Dos formas no tienen contraparte en REST, porque ninguna ruta las publica, y la CLI las define
primero: el reporte de `export` (`release_id`, `format`, `directory`, `file_count`, `total_bytes`) y
el de `backfill-thumbnails` (`project_id`, `examined`, `filled`, `missing`, `unreadable`).

Tres campos deliberadamente **nunca** se publican, en ninguna de las dos interfaces: el `uri` de un
activo y el `path` de una fuente, que son rutas absolutas en esta máquina, y el `asset_ids` de un
lote, que con cincuenta mil fotogramas no debe viajar en cada lectura de su nombre. Una fuente
publica `name` (el último componente de su ruta) en su lugar.

## `--workspace` va después del subcomando

`--workspace` / `-w` se declara en **cada comando**, no en el callback raíz, y eso es un hecho de
Click más que una preferencia. El analizador de un grupo se detiene en el primer token que no es una
opción, así que una opción en el callback tendría que ir *antes* del subcomando:
`visionset --workspace X token create --name ci` funcionaría y
`visionset token create --name ci --workspace X` fallaría con "No such option". Nadie escribe la
primera forma.

`--json` es por comando por la misma razón, igual que todas las demás opciones de aquí. Trece
comandos prescinden de `--workspace`, cada uno porque no lo necesita:

- `visionset format list`, `visionset format matrix`, `visionset target list`,
  `visionset geometry list`, `visionset recipe operations` y `visionset recipe presets` leen lo que
  está instalado, que es un hecho del proceso.
- `visionset inference providers` lee también los drivers instalados (y con `--probe-devices`, los
  dispositivos que tiene esta máquina, sin cargar un modelo, descargar nada ni abrir un workspace).
- `visionset inference size` le pregunta al hub de publicación por un modelo que ninguna fila tiene
  que nombrar todavía.
- `visionset settings` muestra la configuración del proceso.
- `visionset recipe replay` lee un reporte de exportación.
- `visionset workspace restore` y `visionset workspace recover` reciben como argumentos los
  directorios que leen y escriben.
- `visionset init` recibe un `PATH` posicional.

`visionset init` recibe una ruta porque nombra
dónde *crear* un workspace y no cuál usar, y por eso nunca recorre directorios, nunca lee
`$VISIONSET_WORKSPACE` y nunca cambia el directorio que nombraste por su padre.

El workspace en el que actúa un comando, cuando falta la opción, se decide con
[una regla compartida por todas las interfaces](workspaces.md#which-workspace-when-nobody-said): la
opción, luego `VISIONSET_WORKSPACE`, luego el workspace más cercano en el directorio de trabajo o
por encima de él, luego el directorio de trabajo. **Solo ese tercer caso sube por el árbol.** Una
opción y una variable de entorno son alguien *declarando* qué workspace es, y cambiar un directorio
declarado por su padre es la forma en que una credencial acaba creada en el equivocado.

## `visionset init`

Crea un workspace, que todos los demás comandos necesitan y ninguno de ellos crea.

```
$ visionset init ./datasets/robots
Created workspace 'robots' at /home/you/datasets/robots.
/home/you/datasets/robots
Next: visionset token create --name <name>, then visionset server.
```

La raíz es lo único que hay en stdout, así que `WS=$(visionset init ./robots)` es exactamente la
ruta, y es la ruta *resuelta*, que es la respuesta útil cuando escribiste `.`.

| | |
| --- | --- |
| `PATH` | Dónde crearlo. Por defecto, el directorio de trabajo. Sirve que no exista o que esté vacío; cualquier otra cosa se rechaza, así que un error de tecleo no puede convertir un directorio personal en un workspace. |
| `--name` | El nombre del workspace. Por defecto, el del propio directorio. |

Crear uno donde ya hay un workspace también se rechaza: el remedio es usarlo, no crear un segundo.
Ambos rechazos son una oración con salida 1.

Deliberadamente **no** se incorporó en `visionset server`, que tendría que crear un workspace cuando
el directorio pareciera vacío: eso rompe "`init` crea, `open` nunca lo hace" y significa que una
ruta mal escrita se convierte sin aviso en un workspace nuevo y vacío en lugar de un error. Consulta
[workspaces.md](workspaces.md#at-a-terminal).

## `visionset server`

Inicia el servidor sobre el workspace resuelto, sirviendo la API REST en la raíz y el bundle
compilado de la UI en `/app`; `/` redirige a la app.

```
$ visionset server
VisionSet 0.3.1
  workspace   /home/you/datasets/robots
  UI and API  http://127.0.0.1:8000/
  browser     signed in automatically
  API clients visionset token create --name <name>
Press Ctrl+C to stop.
```

| Opción | Por defecto | |
| --- | --- | --- |
| `--host` | `127.0.0.1` | Loopback, no `0.0.0.0`. VisionSet es local-first y los tokens se crean a mano, así que un valor por defecto que expusiera a la red local un workspace recién creado (y por lo tanto sin tokens) sería una decisión que nadie tomó. Ampliarlo sigue siendo seguro: la sesión de un navegador se inicia automáticamente solo cuando está *en esta máquina*, así que un cliente de la LAN igual necesita un token. Consulta [auth.md](auth.md#the-browser-session). |
| `--port` | `8000` | Coincide con `docker/compose.yaml`. |
| `--reload` | desactivada | Desarrollo. Reinicia cuando cambia el paquete `visionset` instalado, **no** el directorio de trabajo, que es el valor por defecto de uvicorn y que aquí contiene `node_modules/`, `.venv/` y a menudo el propio workspace. |
| `--workspace` | ver arriba | |

**El workspace se resuelve una sola vez, aquí, y luego se declara.** `create_app()` no recibe
parámetros y `--reload` ejecuta la aplicación en un proceso worker aparte, así que la respuesta
llega al servidor como `VISIONSET_WORKSPACE`. Eso significa que este comando aplica la precedencia
completa de cuatro ramas, incluido el recorrido hacia arriba, y que el resolutor del propio servidor
se detiene entonces en la rama 2 y no puede discrepar.

**El workspace se abre y se cierra antes de que arranque uvicorn.** No es una comprobación, sino una
apertura real: ejecuta la migración, así que un workspace atrasado respecto del formato actual se
actualiza en una terminal que puede imprimir una oración y salir con 1, y no dentro de la primera
solicitud HTTP como un 500 con un ID de incidente. Eso también es lo que hace cierto que "un
workspace ausente produce un error claro, no un stack trace".

**El puerto se comprueba antes de que arranque uvicorn.** Un puerto ocupado, o una dirección que
esta máquina no puede enlazar, produce una oración y salida 1
(`Error: port 8000 on 127.0.0.1 is already in use; pass --port.`), impresa antes del banner. Dejarle
a uvicorn el enlace fallido terminaba el proceso con SIGSEGV (salida 139) en CPython 3.14.4, fueran
cuales fueran los extras instalados. La comprobación libera el puerto antes de que uvicorn lo
enlace, así que un proceso que tome el puerto en ese intervalo todavía llega al error propio de
uvicorn.

**Ctrl+C es limpio.** uvicorn es dueño de la señal, y el lifespan de la aplicación detiene el worker
de ingesta antes de cerrar el workspace: una ejecución aún en curso retiene el almacén, así que el
orden importa.

No se abre ningún navegador. Sería lo equivocado en un equipo sin pantalla o por SSH, que es donde
suele ejecutarse una herramienta de datasets.

### El bundle, y cuando no hay ninguno

La app compilada se distribuye dentro del wheel como datos del paquete (`src/visionset/_static/`),
así que `pip install visionset` no necesita una segunda descarga. Un checkout del código fuente, o
`pip install git+...`, no tiene app: el bundle es un artefacto de compilación, generado con
`bash scripts/build_dist.sh` (o con `pnpm -r build && pnpm bundle:static` en un checkout que
ejecutas en el lugar). Sin él, el servidor igual arranca y registra una línea que dice que la app no
está incluida; `/` y `/app/` responden una página 404 que dice lo mismo y apunta a `/docs`, y la API
y `/health` funcionan con normalidad. Consulta
[api.md](api.md#where-the-ui-lives).

¿Por qué `/app` en lugar de `/`? La API ya es dueña de la raíz, así que una app servida desde `/`
nunca podría reclamar `/projects/abc` como una de sus propias rutas de cliente. Consulta
[api.md](api.md#where-the-ui-lives).

## Los comandos del flujo

Un comando, una llamada al SDK, con la justificación en la página del tema y no aquí.

### `visionset project`

`create NAME [--description TEXT]` → `ProjectService.create`, que escribe el proyecto y su único
dataset en una sola transacción. `list` → `ProjectService.list`.
`update PROJECT [--name NAME] [--description TEXT]` → `ProjectService.update`: un nombre nuevo
renombra con él el dataset y conserva el ID; un nombre que tenga otro proyecto (sin distinguir
mayúsculas) o uno en blanco se rechaza sin cambiar nada, y una descripción vacía la borra. Se
requiere al menos una de las dos (salida 2).
`delete PROJECT [--yes]` → `ProjectService.delete`: imprime lo que se elimina (versiones del
esquema, fuentes, activos, anotaciones, lotes, tareas, recetas de preprocesamiento, borradores del
esquema, importaciones de video, tracks y apariciones en fotogramas, el dataset con su membresía y
su registro de cambios, y todas las releases, incluidas las publicadas; los bytes de imagen
almacenados se comparten por hash de contenido y se conservan) y pregunta salvo que se pase `--yes`.
Una pregunta rechazada, o una que nadie puede responder porque stdin no es una terminal, se rechaza
con `CONFIRMATION_REQUIRED` con salida 1 y no elimina nada. `--json` imprime
`{"deleted": project}`.

`show PROJECT` → `ProjectService.get` y `preview`, el proyecto que devuelve `GET /projects/{id}`.
`dataset PROJECT` imprime el único dataset del proyecto, el ID en el que `/projects/{id}/dataset`
de REST convierte un proyecto. `stats PROJECT` → `ProjectService.stats`: todo lo importado, sea cual
sea su lote y se haya promovido o no, así que discrepa por diseño de `dataset stats`, que cuenta el
trunk curado. `progress PROJECT` → `JobService.project_progress`: los activos en cada estado de
anotación a través de todos los lotes, con todos los estados presentes y ceros para un proyecto sin
lotes. Los cuatro reciben el nombre o el ID de forma posicional e imprimen, con `--json`, el
documento que publica REST.

Todo lo que viene después recibe `--project` / `-p`, que acepta **un nombre o un ID**. Un nombre
coincide sin distinguir mayúsculas, igual que compara el índice único. Consulta
[projects.md](projects.md#at-a-terminal).

### `visionset schema`

`apply FILE --project P [--allow-destructive]` → `SchemaService.create_version`. El archivo es JSON
y es **el mismo documento** que recibe `POST /projects/{id}/schema/versions`, con una tolerancia: un
archivo que todavía escribe la forma de una clase con el antiguo singular `"geometry": "bbox"` se
lee como `"geometries": ["bbox"]`, mientras que REST rechaza la clave antigua nombrándola.
`list --project P` → `SchemaService.list_versions`; la última es la activa.
`show --project P [--version N]` → `SchemaService.get_active`, o `get` con `--version`: una versión
completa. `compare FROM TO --project P` → `SchemaService.compare`, el diff clasificado que devuelve
`/compare` de REST; el orden importa, y una versión contra sí misma es un diff vacío y no
destructivo. `preview FILE --project P` → `SchemaService.preview`: lee el mismo archivo que recibe
`apply` y dice si aplicarlo sería destructivo y si se rechazaría por dejar anotaciones huérfanas,
sin escribir nada. `blocking-assets FILE --project P [--limit N] [--offset N]` →
`SchemaService.blocking_assets`: lee el mismo documento JSON como una *propuesta* y lista los
fotogramas cuyas anotaciones dejaría huérfanas, el remedio detrás del rechazo de `apply` que no
admite anulación. `--json` imprime la página de REST, `{items, total}`, con `total` igual a todos
los fotogramas que bloquean; el orden es estable, así que `--offset` pagina con seguridad.

Las versiones son 1..N y ninguna cambia, así que `apply` siempre *agrega* una. Un cambio que elimina
o restringe algo se rechaza hasta que se pasa `--allow-destructive`; uno que dejaría huérfanas
anotaciones existentes no admite anulación alguna. Consulta
[schemas.md](schemas.md#at-a-terminal). `--description TEXT` es el mensaje de commit de la versión,
se guarda una vez y nunca se puede editar, y `--provenance` acepta las mismas dos palabras que
aceptan REST y MCP, con `curated` por defecto; no controla nada.

`draft show|set|clear|publish --project P [--kind curated|annotation]` acceden a la versión del
esquema que un proyecto todavía está escribiendo: compartida, y sellada con una revisión en lugar de
tener dueño, porque el workspace no tiene identidades a las que asignársela. `--kind` es `curated`
por defecto; `annotation` es el borrador en el que acumula el diálogo para agregar una clase del
editor de anotaciones. `show` imprime el borrador y, cuando no hay ninguno, se rechaza con
`SCHEMA_DRAFT_NOT_FOUND` (salida 1), el código que REST responde con un 404 y que devuelve
`get_schema_draft`, porque "no se ha empezado nada" es una respuesta tipificada en todas las
interfaces, no un éxito con cuerpo vacío; `set FILE [--note TEXT] [--revision N]` lo escribe entero
a partir de la misma forma JSON que lee `apply`, salvo que aquí una clase puede estar incompleta: un
nombre en blanco o la falta de geometría se conservan, y es al publicar donde eso se rechaza;
`clear` lo descarta, y limpiar uno que no existe no es un error: `--json` imprime
`{"cleared": true|false}` para decir qué ocurrió, como hace `clear_schema_draft`, y un rechazo (un
proyecto desconocido) lleva su código.

`set --based-on V` registra la versión del esquema a partir de la cual se sembró el borrador, que es
lo que permite a quien lo lee ver que el borrador está atrasado respecto de la versión activa. A
diferencia de las clases y la nota, si se omite `--based-on` se **conserva** el valor guardado, así
que una reescritura que no lo mencione no puede borrar esa señal; `--clear-based-on` registra que el
borrador no se sembró a partir de ninguna. `set_schema_draft` de REST y de MCP trata igual un
`based_on` omitido.

**`publish` requiere `--revision`**, igual que REST y MCP: la publicación se nombra, no se supone.
Una revisión que el borrador ya dejó atrás se rechaza y no se publica nada: alguien escribió el
borrador después de que lo leíste, así que vuelve a leerlo con `show` y decide si todavía quieres
publicar lo que hay. `set` sin `--revision` **crea**, y se *rechaza* contra un borrador que ya
existe: no se puede confiar en que un cliente que nunca leyó una revisión sobrescriba texto que no
ha visto, y el borrador no tiene un dueño a quien preguntar.

`SchemaDraftService.publish` llama a `create_version` exactamente como lo hace `apply`, así que todo
rechazo que puede dar `apply` también puede darlo `draft publish`, con la misma
`--allow-destructive` y el mismo rechazo por huérfanas sin anulación. Hay un rechazo propio: una
clase del borrador que nunca se terminó (un nombre en blanco, sin geometría, un selector sin
opciones) se rechaza ahí, identificada por su posición. Consulta
[schemas.md](schemas.md#drafts).

### `visionset ingest`

`DIRECTORY --project P [--batch-name NAME]` es **el único comando que consiste en dos llamadas al
SDK**: `SourceService.register_images` y luego `IngestService.ingest`. El registro es idempotente,
así que volver a ejecutar la misma línea registra una sola vez; el direccionamiento por contenido
implica además que no crea ningún activo que ya haya creado antes, que es el remedio para una
ejecución interrumpida. El ID del lote va a stdout. Una ejecución que no encuentra nada nuevo **no
crea ningún lote** salvo que `--batch-name` lo pida, y una ejecución que no leyó nada nunca crea
uno: stdout queda entonces vacío, stderr lo dice, `--json` lleva `"batch_id": null`, y `--start` no
tiene nada que iniciar y también lo dice.

`--batch-id ID` agrega la ejecución a un lote en borrador existente del proyecto, que es como una
segunda fuente se suma al lote de la primera; excluye `--batch-name` (pasar ambas es un error de
uso, salida 2; el kernel también lo rechaza, y REST responde 422 `VALIDATION_ERROR`), y un lote de
otro proyecto, uno desconocido o uno que ya pasó de `draft` se rechaza antes de leer nada.
`--source-name NAME` le da ese nombre a la fuente en lugar del de su carpeta o archivo.

`--group-label NAME` declara la ejecución como un solo grupo de captura: cada activo que crea lleva
la etiqueta, así que una release particionada con `--group-by group_label` los mantiene en una sola
partición. Un activo que el proyecto ya tenía conserva la etiqueta con la que llegó, incluso si no
tenía ninguna; stderr cuenta esos casos, y `--json` lleva `group_label` y `kept_other_label`. Una
etiqueta en blanco sale con 1 con `INVALID_NAME`. Consulta
[sources.md](sources.md#declaring-a-capture-group).

`--point-clouds FRAME` lee en cambio el directorio como escaneos PCD y PLY, mediante
`SourceService.register_point_clouds`, con cada escaneo como un activo de nube de puntos; `FRAME` es
la convención de ejes en la que están escritos, `lidar_flu`, `camera_rdf` o `lidar_rfu` (consulta
[sources.md](sources.md#point-cloud-directories-and-their-frame)).

Cada entrada del directorio que no se convirtió en un activo se reporta en stderr, y en `failures`
con `--json`, con un `kind`: `unsupported` (no es una imagen, incluido un video; su motivo indica
importar el clip por separado), `corrupt` (una imagen cuyos bytes no se decodifican), `unreadable`
(el sistema operativo no quiso abrirla) o `skipped` (un subdirectorio, un enlace roto u otra entrada
que no es un archivo regular). La ejecución continúa después de cada una.
`deduplicated` cuenta tanto la repetición de un archivo ya leído en la misma ejecución como el
contenido que el proyecto ya tenía.

Un directorio se comporta como se describe arriba. Un **archivo de video regular** se decodifica en
cambio con el FFmpeg 6.1 o posterior del sistema, mediante la misma sesión de importación de video
que usa el navegador:

```bash
visionset ingest ./drive.mp4 -p road-signs --fps 2 --start-seconds 10 --end-seconds 70 --scale 50
```

`--fps` (fotogramas por segundo, 1.0 por defecto), `--start-seconds`, `--end-seconds` (la ventana;
el final es por defecto el final del clip), `--range START:END` (repetible, en segundos,
semiabierto, con cualquier extremo abierto; junto a `--fps`), `--range START:END@N` o `--count N`
(cantidades exactas de muestras; sin `--fps`) y `--scale` (porcentaje, 1-100, 100 por defecto) se
aplican solo a un clip, junto a `--batch-name`, `--group-label`, `--start` y `--json`. `--start` es
la opción que aprueba e inicia el lote, y por eso la ventana se escribe completa. `--range` excluye
la ventana, `--count` excluye `--range` y `--fps`, y `@N` va en todos los rangos o en ninguno; las
reglas están en [Varios rangos, o cantidades exactas](ingest.md#several-ranges-or-exact-counts).
Stderr lleva la cantidad de fotogramas, el lote y la compilación del decodificador; stdout lleva
solo el ID del lote. `--json` imprime `import_id`, `source_id`, `batch_id`, `frame_count`,
`materializer`, `cancelled` y `overlap`. Cuando el clip comparte fotogramas con una fuente de
secuencia anterior, stderr además nombra las fuentes y remite a `release split-preview`; consulta
[Fotogramas compartidos con fuentes anteriores](ingest.md#shared-frames-with-earlier-sources).
Ctrl-C se detiene en el siguiente fotograma, aborta la importación y sale con 1 con
`Cancelled: ...`; un segundo Ctrl-C interrumpe de inmediato. Una URL o una notación de protocolo
(`http:`, `pipe:`, `concat:`, `file:`), o un FIFO o dispositivo, es un error de uso (salida 2). Sin
FFmpeg la ingesta se rechaza con `VIDEO_DECODER_UNAVAILABLE` y el mensaje dice cómo instalarlo. Un
video dentro de un directorio sigue sin decodificarse. Consulta
[Ingesta de video en el servidor](ingest.md#server-side-video-ingest).

La ejecución es **síncrona**, y no existe `--resume`: consultar el estado requiere un segundo
proceso, que es para lo que sirven `visionset server` y `GET /ingest-jobs/{id}`. Ctrl-C durante la
ingesta de una carpeta registra la tarea de ingesta como `failed` y sale con 1, y un Ctrl-C
adicional se retiene hasta que eso quede escrito, así que una ejecución interrumpida nunca queda en
`running`; vuelve a ejecutar la línea, o reanuda la fila por REST.

`--json` para una carpeta imprime un solo documento, el mismo que responde la herramienta `ingest`
de MCP (`visionset.wire.ingest_outcome`): `source`, `ingest_job_id`, `state`, `batch_id`,
`batch_name`, `processed`, `total`, `created`, `deduplicated`, `group_label`, `kept_other_label`,
`failed` y `failures`. Reemplaza la clave anterior `job_id` por `ingest_job_id` y agrega `state`,
`batch_name`, `processed` y `total` de la fila de la ejecución. `--fps` debe ser positivo,
`--start-seconds` cero o más, `--end-seconds` positivo y `--scale` 1-100, los límites que aplican
REST y MCP; un valor fuera de ellos es un error de uso (salida 2).

### `visionset import`

`FORMAT PATH --project P [--consent-lossy KIND]... [--dry-run]`: entra un dataset externo con
etiquetas y sale un lote **aprobado**: las imágenes (o los escaneos) se importan por contenido, las
clases del dataset pasan a ser la versión 1 del esquema cuando el proyecto no tiene ninguna, y cada
etiqueta se escribe con procedencia `import`. No se completa ni se promueve nada. `FORMAT` es el
nombre de un importador (`ultralytics`, `yolov5-yaml`, `darknet`, `yolo-obb`, `dota`, `icdar2015`,
`coco`, `coco-panoptic`, `segmentation-png`, `depth-tiff`, `kitti-depth`, `voc`, `labelme`,
`createml`, `open-images`, `tfrecord`, `classification`, `classification-dir`, `openlane-2d`,
`kitti`, `mot`, `cvat-images`, `cvat-video`, `nuscenes`); uno desconocido se rechaza y se listan los
formatos importables. Consulta [import.md](import.md).

Una confirmación de la importación que descartaría algo se rechaza con `IMPORT_NOT_CONSENTED` salvo
que cada tipo de pérdida se nombre con un `--consent-lossy` (`class`, `geometry`, `label`, `image`,
`scan` o `attribute`); con `--json`, el `detail.losses` del rechazo es el reporte. `--dry-run`
recibe los mismos argumentos, no escribe nada, imprime el reporte en columnas
(`KIND SUBJECT COUNT REASON`, o el plan con `--json`) y sale con **1** cuando el mismo comando sin
esa opción se rechazaría, siguiendo el precedente de `export --check`.
El ID del lote va a stdout; una nueva ejecución que no encuentra nada nuevo no crea ningún lote ni
imprime ninguno.

### `visionset calibration`

`show`, `set FILE` y `clear`, cada uno con `--project P` y exactamente una de `--source` y
`--asset`: la cámara detrás de una fuente, o la anulación propia de un activo (consulta
[sources.md](sources.md#camera-calibration)). `FILE` es la calibración como JSON, con la forma que
`show --json` imprime bajo `calibration` para una fuente y bajo `override` para un activo; uno que
no se puede interpretar es un error de uso (salida 2). `set` reemplaza por completo, y volver a
definir la misma calibración no cambia nada. Una calibración medida con un tamaño distinto del de un
activo al que se aplicaría (incluida la de la fuente, cuando `clear --asset` volvería a ella) se
rechaza con `CALIBRATION_RESOLUTION_MISMATCH`, y limpiar una a la que todavía remiten etiquetas 3D,
o reemplazarla por una diferente, con `CALIBRATION_IN_USE`: para un activo, la que está en vigor,
así que una primera anulación distinta de la calibración que hereda de la fuente también se rechaza,
igual que `clear --asset` hacia una diferente.

### `visionset depth`

El único mapa de profundidad que lleva un activo de imagen: profundidad z en metros sobre la propia
cuadrícula de píxeles del activo, donde los píxeles no finitos significan que no hay medición
(consulta
[la decisión](architecture/decisions/a-depth-map-is-a-per-asset-raster-not-an-annotation.md)).
`set FILE` lee bytes VSDEPTH1 (lo que escribe `export`), una imagen de punto flotante de 32 bits,
como un TIFF flotante en metros, o una imagen entera de 16 bits, como un PNG de conteos, que
necesita `--scale` (metros por conteo) y `--invalid-value` (el conteo que significa que no hay
medición); cualquiera de las dos opciones sobre metros se rechaza. `--convention ray` indica que los
valores son distancias a lo largo del rayo de cada píxel; se convierten a profundidad z con la
calibración del activo, la propia o la de su fuente, y sin una se rechaza con
`CALIBRATION_MISSING`. Cada conversión se imprime, y con `--json` se lista bajo `losses`. Una
distancia cero o negativa es `DEPTH_MAP_INVALID`, un mapa de otro tamaño que el activo
`DEPTH_RESOLUTION_MISMATCH`, un escaneo `DEPTH_NOT_APPLICABLE`. `set` reemplaza cualquier mapa que
llevara el activo y lo registra como `imported`, o como `measured` con `--measured`; `show` imprime
el origen. `estimate CONNECTION` registra el mapa del modelo como `estimated`, y sobre un mapa
medido o importado se rechaza con `DEPTH_WOULD_REPLACE_SUPPLIED` salvo que se pase
`--replace-supplied`. `clear` elimina un mapa, y no es un error limpiar cuando no hay ninguno.
`export OUTPUT` nunca sobrescribe un archivo. Una release publicada conserva en cualquier caso el
mapa que congeló; `release publish --exclude-estimated-depth` deja fuera de la release todos los
mapas estimados.

### `visionset embed`

Los vectores SigLIP 2 de los activos y las regiones confirmadas de un proyecto, guardados junto al
activo (consulta
[la decisión](architecture/decisions/dataset-embeddings-are-server-side-vectors-keyed-by-content.md)).
`run` recibe `--batch ID` o uno o más `--asset ID`, no ambos. Calcula embeddings de las regiones 2D
de los activos confirmados entre ellos (`--regions`, el valor por defecto) y, con `--assets`,
también de cada imagen completa. Solo la confirmación de una persona hace elegible una región; una
región sin píxeles que recortar se reporta como `excluded` con `no_pixels`, y un activo que nadie
confirmó no aporta ninguna región. Un vector ya guardado bajo el mismo contenido, modelo y regla de
región es `reused`; la salida son los conteos y, con `--json`, la identidad del modelo y un
resultado por sujeto. `--context-margin`, `--min-side`, `--no-square` y `--mask-outside` definen la
regla de región, que forma parte de la clave de cada región.
`--device` es `cpu` por defecto; `--model` solo acepta el modelo curado
`google/siglip2-base-patch16-224`. Los pesos se leen únicamente de la caché local de Hugging Face:
primero debe existir una conexión de inferencia SigLIP, y
`visionset inference download CONNECTION` obtiene el checkpoint. Sin los archivos en caché el
comando se rechaza por no estar configurado y no se guarda nada.
`list` imprime cada vector que lleva un activo como `current` o `stale` según el modelo y la regla
de región indicados, con las mismas opciones que `run`; un vector desactualizado sigue guardado. Los
comandos no imprimen valores de vectores.
`search` → `VectorIndexService.search`: las imágenes del dataset más cercanas a un activo
(`--asset`), o las regiones más cercanas a la región de una anotación (`--annotation`), según el
vector actual guardado del sujeto con el modelo curado; para un activo o una anotación no
ejecuta ningún modelo ni lee pesos, y no cambia nada. `--release TAG` busca en las imágenes de una
release (solo búsquedas de activos), `--class`, `--geometry` y `--split` reducen los candidatos
antes de ordenarlos, e `--include-self` conserva el sujeto. Imprime la puntuación coseno, el activo,
la anotación y la aparición de cada resultado, y un cursor siguiente mientras haya más (consulta
[búsqueda por similitud](quality.md#similarity-search)). `--text "two red cars"` busca en cambio por
una descripción en inglés: la torre de texto curada de SigLIP 2 la codifica una vez, en el
espacio de los vectores de imagen guardados, y nunca se guarda; `--regions` ordena vectores de
región en lugar de imágenes completas. Un texto en blanco o demasiado largo, o uno con un carácter
de control o invisible, sale con 1 con `TEXT_QUERY_INVALID`; si los pesos no están en la caché, sale
con 1 con `INFERENCE_CONNECTION_NOT_SET_UP` (consulta
[búsqueda por texto](quality.md#text-search)).
`near-duplicates` → `QualityService.assess_near_duplicates`: las imágenes del trunk que comparten un
mismo digest de contenido, y los grupos de imágenes (o, con `--regions`, de regiones) cuyos vectores
actuales guardados con el modelo curado tienen al menos `--threshold` de coseno par a par, con
los pares entre grupos como puentes. `--release TAG` compara las imágenes de una release. No ejecuta
ningún modelo y no elimina ni mueve nada (consulta
[casi duplicados](quality.md#near-duplicates)).

### `visionset source` y `visionset asset`

De solo lectura, y con el proyecto como primer argumento: `source list PROJECT`, `source show PROJECT
SOURCE`, `asset list PROJECT`, `asset show PROJECT ASSET`, `asset batches PROJECT ASSET` y `asset releases PROJECT ASSET`. Un
proyecto es un nombre o un ID; una fuente o un activo es un UUID, y uno que pertenezca a otro
proyecto es `SOURCE_NOT_FOUND` o `ASSET_NOT_FOUND`, nunca una respuesta vacía. El `kind` de una
fuente dice su modalidad. `asset list` admite `--source ID`, `--limit` y `--offset`, en el orden de
REST (ingesta más reciente primero, estable dentro de una ejecución); `--json` es la página o el
documento que devuelven las rutas REST, y `asset batches` y `asset releases` responden una página
vacía para un activo que no está en ningún lote ni release.

`asset content`, `asset thumbnail` y `asset points` escriben bytes y **requieren `--output PATH`**.
Transmiten los bytes guardados en bloques, reemplazan el archivo de forma atómica y nunca cambian
una coordenada: `content` es el activo tal como se importó, `thumbnail` el JPEG en caché (uno
faltante es `THUMBNAIL_NOT_CACHED`; `backfill-thumbnails` lo genera) y `points` el búfer VSPC que
devuelve `GET .../points`, reducido a `--max-points`. `--output -` escribe en stdout para una
tubería y se rechaza en una terminal o junto a `--json`. Con `--json` el resultado es
`{path, bytes, media_type, ...}`.

### `visionset batch`

`list --project P`, `assets BATCH [--job JOB] [--progress STATE]...`, luego el recorrido en un solo
sentido `approve [--jobs-of N]` → `start` → `complete`, y después `promote`. Cada uno corresponde al
método de `BatchService` del mismo nombre, salvo `promote`, que es `DatasetService.promote`: recibe
un ID de *lote* y deriva el dataset, por eso está aquí.

**Dos pasos del recorrido incluyen el siguiente como opción.** `approve --start` aprueba y luego
inicia; `complete --promote` completa y luego promueve; `ingest --start` importa, aprueba como una
sola tarea e inicia. Cada uno son los dos comandos que nombra, ejecutados uno tras otro, sin nada
nuevo en el kernel: `start` solo requiere `approved`, y `promote` solo `completed`, así que el
segundo paso es legal exactamente cuando el primero tuvo éxito. El primer paso se confirma antes
de intentar el segundo, y un rechazo en el segundo imprime la línea del primer paso, luego el
rechazo tal como lo imprimiría el comando de un solo paso y después una línea que nombra qué paso
rechazó y el estado en que realmente está el lote (`The approve step refused; batch … is draft.`),
así que no hay que adivinar nada a partir del código de salida. El rechazo más común es
`ingest --start` en un proyecto sin esquema, que deja el borrador que creó la ingesta. La salida
de texto imprime ambos resultados; `--json` imprime el documento del lote en que terminó el
recorrido, salvo `complete --promote --json`, que imprime `{"batch": …, "promoted": …}`: el lote
cerrado junto a la página de activos que entraron al dataset. Stdout sigue siendo solo el ID del
lote en toda forma compuesta, así que `BATCH=$(visionset ingest
./incoming --project P --start)` entrega al siguiente comando un lote abierto.

`pre-label BATCH_ID CONNECTION [--minimum-confidence FLOAT] [--replace-model-labels] [--geometry
SHAPE]... [--label-policy POLICY]` se bloquea y llama a `visionset.inference.pre_label` en línea
porque una terminal no tiene dispatcher, una vez por cada tarea abierta del lote: una ejecución
abarca los activos de una tarea, así que el comando de lote es un bucle, con cada tarea anunciada
por ID en stderr y reportada en su propia línea, y el total `annotations_written` en stdout. Un
lote cuyas tareas están todas terminadas lo dice y escribe `0`. Antes del primer forward pass de la
primera tarea, nombra las clases que está por pedir, la forma o las formas en que quedará lo que
encuentre y cada clase del esquema fijado que deja fuera con el motivo: una clase que el prompt
omite no etiqueta nada, y después solo queda el silencio por explicar. `--label-policy`
(`multi_label`, el predeterminado, o `single_label`) y el mínimo que aplica una ejecución que solo
clasifica cuando se omite `--minimum-confidence` están en [lotes](batches.md#pre-labeling).
`--class-minimum-confidence CLASS=FLOOR` (repetible, en los tres comandos `pre-label` y en
`inference propose`) da a una clase del esquema su propio mínimo; un mínimo es un corte sobre una
puntuación sin calibrar, no una probabilidad, y no acepta nada
([por clase](batches.md#confidence-floors-by-class)). `--replace-model-labels` amplía la ejecución
a fotogramas que una ejecución anterior etiquetó y nadie ha tocado desde entonces, sustituyendo
esas etiquetas (salvo en un activo que otro lote, abierto o completado, tenga en `annotated`,
`review_pending` o `accepted`, o uno que ya esté en el dataset, cuyas etiquetas confirmadas nunca
se reemplazan), y el resumen entonces dice `, replaced K earlier model label(s)`. Cualquier
ejecución agrega `, passed over P frame(s) confirmed in another batch` cuando omitió alguno.
`--geometry SHAPE`, repetida para varias, escribe solo esas formas de las que produce el modelo (un
modelo que responde una caja y un polígono por cada región escribe ambos salvo que se indique lo
contrario), y una forma que el modelo no produce se rechaza antes de ejecutar nada; si se omite, la
ejecución escribe todas las formas que produce el modelo. `--task` ejecuta una de las tareas que
ofrece el modelo (`detect`, `segment`, `classify`, ...) y `--prompt` dice cómo se pregunta el
esquema: `text_detect` envía los nombres de clase como palabras, `class_list` los toma de la lista
cerrada de clases del modelo y `unprompted` no pregunta nada. Si se omiten, la ejecución pregunta
como siempre lo ha hecho. Una tarea o un prompt que el modelo no ofrece se rechaza antes de cargar
un modelo, e `inference plan` con las mismas opciones imprime el plan que usará la ejecución.
`inference plan` también responde para un lote en borrador o aprobado, así que un lote se puede
verificar antes de aprobarlo; el plan de un borrador es provisional, usa la versión activa del
esquema y lo dice en stderr (`schema_pinned: false` con `--json`): consulta
[batches.md](batches.md#pre-labeling). El progreso y el resumen se escriben en stderr; la salida
normal en stdout contiene `annotations_written`.

**`--json` en cualquiera de los tres comandos de preetiquetado imprime un solo documento de
reporte**, y lo imprime aunque no se haya ejecutado nada:
`{"items": [...], "counts": {...}, "annotations_written": N, "stopped": bool}`. Cada elemento lleva
`batch_id`, `batch_name`, `job_id`, `status` (`completed`, `joined`, `failed`, `cancelled` o
`skipped`), `joined`, `run_id`, `error` (`code` y `message`, o `null`) y `outcome` (los contadores,
incluidos `regions_discarded` para las etiquetas de modelo que no se pueden asignar y las regiones
en una forma excluida, y `regions_out_of_bounds` para las regiones asignadas sin superposición con
un activo de medidas conocidas; `null` para una tarea que nunca se ejecutó). Cada resultado lleva
además `statistics` (por clase: `annotations`, `geometries` y un resumen de `confidence` con
`known`, `unknown`, `minimum`, `maximum`, `mean`; `null` para una ejecución registrada antes de que
existieran las estadísticas), y el reporte agrega una lista `statistics` por proyecto, una entrada
por `project_id` con las clases sumadas sobre sus tareas, y `statistics_unavailable`, las tareas
que no registraron ninguna. Sin `--json`, se escriben en stderr una tabla por clase y una línea de
confianza después del resumen. La confianza es la puntuación propia del modelo, sin calibrar, y
ausente en algunos modelos. El progreso es una sola línea que se actualiza en una terminal y, en
caso contrario, líneas de hitos espaciadas, siempre en stderr y nunca en stdout. `counts` cuenta
los estados, y un lanzamiento sin ninguna tarea abierta es `items: []` con todos los conteos en
`0`. Una tarea que **falla** es una línea en el reporte, no una excepción: el reporte se imprime de
todos modos, las tareas posteriores dicen `skipped`, las anteriores conservan lo que ingresaron, y
el comando termina con `1` y el mensaje del error en stderr. Sin `--json`, las mismas líneas van a
stderr y el total a stdout, salvo después de un error, cuando stdout queda vacío.

El comando pregunta de la misma manera en que se preguntó una ejecución viva de la tarea, o se
rechaza: a una tarea que ya tiene una ejecución viva (desde el navegador, la API, un agente u otra
terminal) el comando **se une** cuando la solicitud es equivalente, la espera y reporta el elemento
como `joined`, y en caso contrario se rechaza con `PRE_LABEL_RUN_CONFLICT`, antes de ejecutar nada
([la regla](architecture/backend/jobs.md#one-live-pre-label-run-per-job)).
Una ejecución en línea también es una fila, cuyo `worker` nombra a este proceso.

`project pre-label PROJECT CONNECTION [--batch BATCH_ID]... [--minimum-confidence FLOAT]
[--geometry SHAPE]...` es la misma ejecución sobre todos los lotes del proyecto abiertos para
anotación (o exactamente los ID de `--batch` que se indiquen), uno tras otro y, dentro de cada uno,
una tarea abierta tras otra; cada lote se anuncia y se reporta por nombre en stderr, con el total
`annotations_written` en stdout, y `--geometry` se aplica a todos. La selección se rechaza completa
antes del primer forward pass: un lote fuera del proyecto, un lote nombrado que no esté abierto, un
proyecto sin ningún lote abierto, una versión fijada sin ninguna clase que admita alguna de las
formas que la ejecución escribe (el mensaje nombra el lote), o una ejecución viva de cualquier
tarea seleccionada preguntada de otra manera. `--json` imprime el reporte descrito en
`batch pre-label`.

`list` muestra, junto al conteo de activos de cada lote, cuántos activos están `PRE_LABELED`
(etiquetas de un modelo que nadie ha juzgado), `ANNOTATED` y `SETTLED`, así que una ejecución de
preetiquetado que funcionó se ve antes de que alguien abra el lote. `assets` es
`BatchService.asset_page`: una fila por activo con su ID, progreso, tarea, número de anotaciones y
si una confirmación masiva fijó su progreso (`BULK_CONFIRMED`), y luego una línea en stderr que
cuenta los activos listados por progreso; `--json` son los mismos elementos que
`GET /batches/{id}/assets`. `--progress`, repetida para varios, conserva solo esos estados y `--job`
solo los activos de esa tarea, que es como un script encuentra los ID que necesita `job mark`
después de un preetiquetado: `job next` no ofrece activos `pre_labeled`, `skipped` ni
`review_pending`. Un borrador no tiene tareas, así que ahí ninguno de los dos filtros encuentra
nada.

`--jobs-of N` es la división `BySize`; sin la opción, el lote se vuelve una sola tarea. Consulta
[batches.md](batches.md#at-a-terminal).

`create` inicia un borrador con activos elegidos de un proyecto (`--asset`, repetida; ninguna da un
borrador vacío), y `add-assets` / `remove-assets` editan la membresía de un borrador: todo o nada,
un ID que no sea un activo del proyecto del lote rechaza la llamada completa con `ASSET_NOT_FOUND`,
y un lote que ya pasó de `draft` es `BATCH_NOT_EDITABLE`. Quitar saca el activo solo de ese lote;
permanece en el proyecto, en todos los demás lotes y en el almacén de blobs. `show` es el lote con
su versión fijada, sus conteos de progreso y sus tareas (`--json` es el documento del lote más
`jobs`, como `get_batch` de MCP). `repin` mueve la versión fijada de un lote abierto a la versión
activa del esquema: una versión que restringe se rechaza como `DESTRUCTIVE_SCHEMA_CHANGE` hasta
usar `--allow-destructive`, y una que dejaría huérfanas las anotaciones de este lote es
`SCHEMA_CHANGE_WOULD_ORPHAN`, que ninguna opción levanta. `delete` elimina el lote, sus tareas y el
progreso de ellas, y nada más: los activos, las anotaciones y los demás lotes permanecen. Primero
pregunta; `--yes` omite la pregunta para scripts, y sin una terminal donde preguntar no elimina
nada. Un lote `completed` es `BATCH_IMMUTABLE` con o sin `--yes`. El `--json` de `delete` es
`{"deleted": <the batch as it was>}`. `assets --sort`, `--limit` y `--offset` son los de
`GET /batches/{id}/assets`: el orden guardado de forma predeterminada, `confidence` la puntuación
de modelo más baja primero, y un desplazamiento más allá del final es una página vacía con el
`total` completo.

### `visionset job`

`list --batch B`, `show JOB`, `assign JOB`, `next JOB [-n N]`, `progress JOB`, `start JOB`, `mark JOB ASSET --progress STATE`,
`confirm-pre-labeled JOB [--min-confidence FLOAT]`, `complete JOB`. Cada uno es una llamada a
`JobService`. `mark --help` enumera los movimientos legales desde cada estado, leídos de la tabla
del kernel.

`show` es la tarea con el estado y la versión fijada del esquema del lote y sus conteos de progreso
(`--json` es `get_job` de MCP). `assign JOB --assignee NAME` registra quién la trabaja y
`assign JOB --clear` quita el nombre; es `JobService.assign`, legal en cualquier estado, y se
requiere exactamente una de las dos opciones.

`confirm-pre-labeled` conserva las etiquetas de un modelo en todos los activos `pre_labeled` de la
tarea en una sola transacción, y **omite la revisión humana**: nadie mira los activos. Cada uno
pasa a `annotated`, nunca a `accepted`; sus etiquetas conservan `provenance=model`, y
`batch assets` lo muestra como `BULK_CONFIRMED` hasta su siguiente movimiento. `--min-confidence`
deja en `pre_labeled` cualquier activo con una puntuación de modelo inferior a ese valor o con una
etiqueta de modelo sin puntuación. Consulta
[jobs.md](jobs.md#confirming-a-jobs-pre-labeled-frames-in-bulk).

`pre-label JOB_ID CONNECTION [--minimum-confidence FLOAT] [--replace-model-labels] [--geometry
SHAPE]...` es la ejecución de `batch pre-label` sobre la única tarea nombrada, con las mismas
opciones y la misma ejecución en línea, y es lo que ese comando repite en bucle. Una tarea
`completed` se rechaza en vez de pasarse por alto: nombrar una tarea es decidir ejecutarla. Con
`--json` imprime el mismo reporte, con un elemento.

`cancel-pre-label JOB` detiene la ejecución de preetiquetado en curso sobre la tarea, sin importar
qué interfaz la inició (otra terminal, un agente, el navegador o la API), mediante
`JobService.cancel_pre_label`. Una ejecución en cola se cancela de inmediato y una en ejecución se
detiene en un límite entre activos en aproximadamente medio segundo, así que el fotograma en
proceso se completa o se revierte por entero. Una tarea sin ejecución viva se deja como está, y una
tarea desconocida es `JOB_NOT_FOUND`. `--json` imprime la tarea, con la forma que imprime
`complete --json`, con `pre_label_run` mostrando la ejecución. Ctrl-C sobre un `pre-label` en curso
interrumpe el comando en cambio: el fotograma en proceso se revierte y la ejecución queda en
`failed`. Consulta [batches.md](batches.md#pre-labeling) para saber qué puede cancelar cada
interfaz.

`abandon-pre-label JOB --run RUN_ID --owner OWNER` deja en `failed` una ejecución de preetiquetado
en curso cuando nadie puede demostrar que su proceso esté vivo: `pre_label_run.owner_liveness` en
`job list --json` dice `unknown` (otra máquina, o una comprobación que la plataforma rechazó) o
`gone`. `--run` y `--owner` son el `job_id` y el `owner` de esa ejecución, exactamente como se
leyeron. Una ejecución que ya se resolvió, una ejecución más nueva u otro dueño se rechazan con
`PRE_LABEL_RUN_STALE`, y un dueño que de forma comprobable se está ejecutando aquí con
`PRE_LABEL_RUN_OWNER_ALIVE`; usa `cancel-pre-label` para ese caso. Imprime la ejecución y su dueño
y primero pregunta. `--yes` omite la pregunta, y responder que no, o una sesión que no pueda responder,
rechaza con `CONFIRMATION_REQUIRED`. No mata nada: los fotogramas que la ejecución ingresó siguen
en `pre_labeled`, la fila queda en `failed` con `PRE_LABEL_RUN_ABANDONED`, y el siguiente
`pre-label` retoma lo que sigue sin etiquetar. Si la ejecución anterior continúa, su siguiente
escritura se rechaza y se detiene. Se admite para un solo workspace en una sola máquina; consulta
[recovery.md](recovery.md#interrupted-work).

**`--progress annotated` registra que alguien etiquetó un activo y no escribe ninguna etiqueta.**
Las etiquetas provienen de `pre-label`, `inference accept` o `visionset annotation`, más abajo. Una
release publicada a partir de un lote manejado solo con estos comandos reporta
`annotation_count: 0`, y su manifiesto lo declara. Consulta [jobs.md](jobs.md#at-a-terminal).

### `visionset annotation`

`list JOB_ID ASSET_ID` imprime las anotaciones de un activo de una tarea; léelo primero, porque
`update` y `delete` identifican las anotaciones por ID. `add JOB_ID FILE` y `update JOB_ID FILE`
leen un arreglo JSON de anotaciones en UTF-8 desde un archivo, o desde stdin cuando `FILE` es `-`
(una terminal se rechaza); `NaN` e `Infinity` se rechazan; los elementos son los que admiten
`add_annotations` y `update_annotations` de MCP (`asset_id`, `label_class`, `geometry`,
`attributes`, `provenance`, `model_ref`, `confidence` y, en una etiqueta de modelo nueva, un
`suggested_by` opcional que nombra la conexión que la sugirió, o `suggested_in_browser` para un
modelo ejecutado en el navegador del cliente; consulta
[annotations.md](annotations.md#provenance-is-the-models-own-rule-not-the-services); un elemento de
actualización se identifica por `id` y reemplaza la anotación completa, salvo que `provenance` debe
ser igual a la guardada y `model_ref` y `confidence` se conservan de ella: omitidos o enviados
iguales, nunca cambiados, y su registro de inferencia también se conserva).
`delete JOB_ID ANNOTATION_ID...` elimina los ID nombrados.

Estos comandos llaman al mismo `AnnotationService` que REST y MCP, así que las reglas son las del servicio:
cada etiqueta se juzga contra la versión del esquema que fijó el lote de la tarea (la versión
fijada vuelve como `schema_version` en cada anotación), una etiqueta sobre un activo que fue
omitido, enviado a revisión o aceptado se rechaza como `ASSET_NOT_WRITABLE`, una tarea completada
como `JOB_FINISHED`, y un lote que no esté en `in_annotation` rechaza toda escritura. Esos son los
tres controles de escritura: estado del lote, progreso del activo y estado de la tarea.

`add` es para las etiquetas propias y deliberadas de una persona o un agente. La salida de un
modelo sin supervisión corresponde a `pre-label`, o a `inference propose` y luego
`inference accept`, que registran su propia procedencia y estado de revisión. Sin `--only`,
`inference accept` deja fuera las propuestas que el documento lista en `already_labeled`, dice
cuántas en stderr y no guarda nada (salida 0) cuando son todas; `--only` guarda una de todos modos.
Consulta [proponer antes de escribir](batches.md#proposing-before-writing).
La geometría está en los píxeles propios del activo, nunca normalizada (metros, o el marco de la
fuente, para las formas 3D). Cada comando es una transacción, todo o nada. Un payload mal formado
es un error de uso (salida 2) que nombra el elemento, por ejemplo
`1.geometry.bbox.width: Input should be greater than 0`; un rechazo es salida 1, con el código y el
detalle con `--json`. `--json` imprime `{items, total}`, o `{deleted}` para `delete`.

Dos diferencias con MCP, ambas a propósito: una escritura no inicia una tarea `pending` (el control
de escritura la acepta, y la CLI mantiene `job start` explícito), así que no hay `job_started`; y
`delete` no pide confirmación, igual que el kernel, REST y MCP: quitar una etiqueta es el ciclo de
edición, y un lote que ya no esté en `in_annotation` lo rechaza. `delete` elimina solo los ID que
recibe; no existe una forma de «todas las anotaciones de un activo». La política para toda
operación destructiva está en [surfaces.md](surfaces.md#destructive-operations).

### `visionset track`

Un track sigue un objeto a través de las apariciones de fotograma de una fuente de video, de
secuencia de imágenes o de secuencia de nubes de puntos (consulta
[annotations.md](annotations.md#a-track-observes-annotations-an-annotation-knows-nothing-of-tracks)).
`occurrences` y `list` leen las apariciones y los tracks de una fuente, `occurrences --asset` las
apariciones de un activo en todas las fuentes en que aparece (bytes idénticos importados en dos
secuencias son un solo activo en ambas), `show` un track con sus observaciones en orden de
posición, y `status --batch B` cuenta sus observaciones según el progreso que tienen sus activos en
ese lote: `OUTSIDE` son las que el lote no contiene, y `SETTLED` es afirmativo solo cuando el track
tiene una observación, el lote las contiene todas y cada una está resuelta. `create` imprime el ID
del nuevo track; su clase debe ser una que declare la versión activa del esquema.

Todos los demás comandos nombran con `--job` la tarea que actúa, y pasan los mismos controles que
una escritura de anotación contra cada observación que tocan: una tarea que contenga solo algunos
de los activos de un track no puede reestructurarlo. `observe` adjunta una anotación ya dibujada en
el activo de la aparición, lo cual requiere un canvas o un modelo, y rechaza un activo
`pre_labeled` con `ASSET_NOT_JUDGED` hasta que una persona lo edite o confirme; `start` crea un
track de la clase de la anotación en la fuente de la aparición y observa la anotación en una sola
escritura, juzgando la clase contra la versión fijada del lote, así que un rechazo no deja ningún
track; `unobserve` desvincula una o varias (todas o ninguna) y conserva las anotaciones;
`set-class` reescribe el track y cada anotación que observa en una sola transacción; `merge`
absorbe el segundo track en el primero; `split` mueve la aparición de corte y todas las
posteriores a un track nuevo e imprime `{kept, created}` con `--json`. `delete` conserva las
anotaciones salvo que se indique `--with-annotations`, y `--json` imprime
`{track_id, annotations_deleted}`; no hay opción de confirmación, como no la hay para eliminar una
anotación.

### `visionset sequence`

Propagación desde fotogramas clave: un objeto llevado desde etiquetas que una persona confirmó (sus
fotogramas clave) a lo largo de un rango de un video o una secuencia de imágenes, por un modelo que
abre una sesión de secuencia (consulta
[surfaces.md](surfaces.md#sequence-auto-labeling-on-the-cli-and-mcp)). Los comandos llaman a
`visionset.inference.SequenceLabeling`, el contrato que llaman REST y MCP, y sus documentos
`--json` son las respuestas REST.

`propose` nombra la tarea que actúa, la conexión, la fuente, el rango y cada semilla como
`--seed OCCURRENCE_ID:ANNOTATION_ID`; `--direction` es obligatoria y no tiene valor predeterminado.
Se ejecuta en línea, registra su ejecución con el ID impreso en stderr (`id` con `--json`), reporta
en stderr los fotogramas terminados y no escribe nada en el dataset. Una solicitud rechazada antes
de ejecutarse termina con 1 y su código y no registra ninguna ejecución. `show` lee una ejecución
iniciada por cualquier interfaz; `cancel` detiene una, en cola o en ejecución en otro proceso,
mediante la cancelación propia de la cola. Ctrl-C durante `propose` cancela su propia ejecución; un
segundo Ctrl-C la interrumpe, deja la ejecución en `failed` y descarta sus propuestas. Una conexión
que no puede ejecutarse aquí se rechaza antes de registrar ninguna ejecución. Una ejecución
cancelada conserva las propuestas de los fotogramas respondidos, y `propose` entonces imprime la
ejecución y termina con 1.

`review` y `accept` reciben un documento `--json` de `propose` o `show`, o `-` para stdin, con las
propuestas que contiene sin cambios. `review` responde el estado `pending`, `accepted`, `rejected`
o `stale` de cada propuesta y no escribe nada; los ID de `--rejected` son tuyos y nunca se guardan.
`accept` guarda las propuestas del documento, o las de `--only`, como etiquetas revisadas, todas o
ninguna; una ya guardada cuenta en `already_accepted`. `propose` no ejecuta ninguno de los dos. Una
propuesta editada o un documento de otra tarea termina con 1 y `PROPOSAL_MISMATCH`, uno cuya
semilla, versión fijada, conexión o fotograma cambió desde entonces con `PROPOSAL_STALE`, y un ID
de `--only` que no está en el documento termina con 2.

### `visionset dataset`

El dataset es 1:1 con su proyecto, así que cada comando recibe `--project` donde REST recibe un ID
de dataset. `quality` se describe con `release quality` más abajo.
`remove-asset ASSET_ID --project P` → `DatasetService.remove_asset`: solo la membresía, así que el
activo, sus anotaciones, sus bytes guardados y toda release que ya lo contenga no se tocan, y no
hay pregunta porque nada se destruye. Termina con 0 tanto si el activo era miembro como si no, y
dice cuál fue el caso; `--json` imprime `{dataset_id, asset_id, removed}`. Volver a promover el
lote devuelve el activo. `changes --project
P [--limit N] [--offset N]` → `DatasetService.changes`, el log de solo anexado, de lo más antiguo a
lo más reciente, 100 entradas por página de forma predeterminada y como máximo 1000; `--json`
imprime las mismas entradas que `GET /datasets/{id}/changes`, con `total` contando el log completo.
Consulta [datasets.md](datasets.md#which-surface-reaches-curation). `show --project P` imprime el
dataset y `stats --project P` cuenta lo que contiene el trunk, por clase, como
`GET /datasets/{id}/stats`.
`assets --project P [--limit N] [--offset N] [--name Q] [--label-class C]... [--release TAG]` →
`DatasetService.asset_page`: el trunk en orden de promoción, así que una página leída dos veces es
la misma página, con el resumen de etiquetas, la promoción y los tags de release de cada miembro;
`total` cuenta el conjunto filtrado y un desplazamiento más allá del final es una página vacía.
`annotations ASSET_ID --project P` → `DatasetService.annotations_for`: las etiquetas
**promovidas**, nunca los borradores de un lote (esos son `annotation list`); un activo que el
dataset no contiene es `ASSET_NOT_IN_DATASET`.
`embeddings --project P [--context-margin F] [--min-side N] [--no-square] [--mask-outside]` →
`QualityService.assess_embeddings`: qué miembros tienen vectores vigentes, obsoletos o ninguno con
el modelo curado y la regla de región nombrados, y por qué está obsoleto cada vector listado; no
lee pesos y no cambia nada (consulta [quality.md](quality.md#embedding-evidence)).
`image-signals --project P [--min-short-edge N] [--max-aspect-ratio X] [--min-sharpness X]
[--min-brightness X] [--max-brightness X] [--max-clipped-fraction X] [--min-contrast X]` →
`QualityService.assess_image_signals`: señales de desenfoque, exposición y resolución para cada
imagen del trunk, cada una `info` y nunca un defecto (consulta
[quality.md](quality.md#image-signals)). Un umbral omitido toma su valor predeterminado; uno fuera
de rango termina con 1 y `INVALID_IMAGE_SIGNAL_THRESHOLDS`.
`outliers --project P [--kind asset|region] [--method lof|knn] [--k N] [--max-lof X]
[--max-knn-distance X] [--context-margin F] [--min-side N] [--no-square] [--mask-outside]` →
`QualityService.assess_embedding_outliers`: los vectores guardados de un tipo que se diferencian de
sus vecinos con el modelo curado, cada marca `info` y nunca un defecto; los vectores obsoletos se
cuentan y nunca se juzgan, y con muy pocos o demasiados vectores no se marca nada y el estado lo
dice (consulta [quality.md](quality.md#embedding-outliers)). No ejecuta ningún modelo. Un parámetro
omitido toma su valor predeterminado; uno fuera de rango termina con 1 y
`INVALID_OUTLIER_PARAMETERS`.
`representativeness --project P [--kind asset|region] [--group-by none|label_class] [--k N] [--clusters N]
[--min-group-size N] [--coverage-radius X] [--seed N] [--context-margin F] [--min-side N]
[--no-square] [--mask-outside]` → `QualityService.assess_embedding_representativeness`: cuán únicos
(distancia media a los k vectores más cercanos) y cuán representativos (cercanía al medoide de un
clúster k-means con semilla) son los vectores guardados de un tipo, por grupo, con el tamaño, la
proporción y el medoide de cada clúster y la proporción de vectores cubiertos. Toda puntuación es
`info` y nunca un defecto; los vectores obsoletos se cuentan y nunca se puntúan, los miembros sin
vector se cuentan como faltantes, y un grupo demasiado pequeño, o de más de 500 vectores, no se
puntúa y el estado lo dice (consulta
[quality.md](quality.md#embedding-uniqueness-and-representativeness)). No ejecuta ningún modelo. Un
parámetro omitido toma su valor predeterminado; uno fuera de rango, o `--group-by label_class` con
`--kind asset`, termina con 1 y `INVALID_REPRESENTATIVENESS_PARAMETERS`.
`projection --project P [--kind asset|region] [--method pca] [--limit N] [--k N] [--seed N]
[--min-per-class N] [--context-margin F] [--min-side N] [--no-square] [--mask-outside]` →
`QualityService.project_embeddings`: una proyección PCA bidimensional de los vectores guardados de
un tipo, cada punto con su activo, anotación, aparición y clase, para que una selección se pueda
relacionar de vuelta con los activos (`--kind asset`, donde anotación y aparición son null) o con
las apariciones de región. Más de `--limit` (como máximo 500) vectores se muestrean según `--seed`,
conservando `--min-per-class` (predeterminado 1) de cada clase de región. El reporte lleva la
muestra, la semilla, el método, las versiones del entorno de ejecución, un `digest` que identifica
una proyección obsoleta y la confiabilidad (trustworthiness) en `--k` junto con la varianza
explicada. La distancia 2D no es similitud, y nada cambia; no se ejecuta ningún modelo (consulta
[quality.md](quality.md#embedding-projection)). Un `--method` desconocido, o un parámetro fuera de
rango, termina con 1 y `INVALID_PROJECTION_PARAMETERS`.
`subset --project P --budget N [--kind asset|region] [--method kcenter|facility] [--seed N]
[--min-per-class N] [--max-per-class N] [--context-margin F] [--min-side N] [--no-square]
[--mask-outside]` → `QualityService.preview_embedding_subset`: `budget` vectores guardados diversos
de un tipo, elegidos por el punto más lejano con semilla (`kcenter`, el predeterminado) o por
ubicación de instalaciones voraz, cada elección con su posición, clase, distancia a la elección
anterior más cercana y motivo, y la selección comparada con una muestra aleatoria con semilla y una
estratificada por clase del mismo tamaño. Para vectores de región, `--min-per-class`
(predeterminado 1) protege las clases raras y `--max-per-class` pone un tope por clase. Es una
vista previa: nada se selecciona, mueve, elimina ni reasigna. Los vectores obsoletos se cuentan y
nunca se eligen, y si hay más de 500 vectores no se lee ninguno (consulta
[quality.md](quality.md#embedding-subsets)). No ejecuta ningún modelo. Una restricción que los
vectores no pueden cumplir, o una restricción de clase con `--kind asset`, termina con 1 y
`INVALID_SUBSET_PARAMETERS`.
`suspect-annotations --project P [--predictions FILE] [--min-confidence X] [--match-iou X]
[--geometry-iou X] [--duplicate-iou X]` → `QualityService.assess_suspect_annotations`: las
etiquetas revisadas del trunk ordenadas según la evidencia de que pueden estar mal, cada una una
sospecha y nunca un error confirmado (consulta [quality.md](quality.md#suspect-annotations)).
`FILE` es un documento JSON `{"predictions": [...]}` con predicciones que un modelo ya hizo; sin
él solo se evalúan los duplicados. Un umbral fuera de rango termina con 1 y
`INVALID_SUSPICION_THRESHOLDS`; una predicción que no nombre ningún activo del dataset ni una
aparición de fotograma de uno termina con 1 y `ASSET_NOT_IN_DATASET`.
`missing-annotations --project P [--predictions FILE] [--min-confidence X] [--class-confidence CLASS=X]...
[--match-iou X] [--duplicate-iou X] [--region-cover X] [--min-area X]` →
`QualityService.assess_missing_annotations`: objetos que encontró un modelo y que ninguna etiqueta
del trunk cubre, cada uno una sugerencia y nunca escrito (consulta
[quality.md](quality.md#missing-annotations)). `FILE` es un documento JSON
`{"predictions": [...], "negatives": [...], "ignored": [...]}`; sin él no se sugiere nada. Un
umbral fuera de rango termina con 1 y `INVALID_MISSING_THRESHOLDS`; un `--class-confidence` que no
sea `CLASS=VALUE` es un error de uso; una predicción o región que no nombre ningún activo del
dataset ni una aparición de fotograma de uno termina con 1 y `ASSET_NOT_IN_DATASET`.
`review-queue --project P [--evidence FILE] [--size N] [--seed N] [--uncertainty entropy|margin]
[--uncertainty-weight X] [--diversity-weight X] [--coverage-weight X] [--max-per-class N]
[--max-per-sequence N] [--reopen KEY]... [--reopen-all] [--vectors]` →
`QualityService.rank_review_queue`: los candidatos de `FILE` ordenados por incertidumbre,
diversidad y cobertura para que una persona los revise, nunca escritos (consulta
[quality.md](quality.md#review-queues)). `FILE` es
`{"candidates": [...], "suspect": REPORT, "missing": REPORT, "reviewed": [...], "reopen": [...]}`;
sin él no se pone nada en la cola. Un parámetro fuera de rango termina con 1 y
`INVALID_REVIEW_QUEUE_PARAMETERS`; un `FILE` ilegible o no válido, o una clave de `--reopen` que no
fue revisada, es un error de uso; un candidato que no nombre ningún activo del dataset ni una
aparición de fotograma de uno termina con 1 y `ASSET_NOT_IN_DATASET`.

### `visionset release` y `visionset export`

`release publish --tag T --project P [--split TRAIN,VAL,TEST] [--seed N] [--group-by group_label|sequence] [--block-size N] [--allow-unreviewed]` → `ReleaseService.publish`. Sale con 1 con `RELEASE_HAS_UNREVIEWED_WORK` cuando un lote abierto tiene trabajo guardado sobre un activo del dataset; termina y promueve el lote, o agrega `--allow-unreviewed` para capturarlo en un snapshot tal como está (consulta [datasets.md](datasets.md#what-a-release-sees-of-the-trunk)). Sale con 1 con `RELEASE_HAS_DELETED_LABELS`, sea cual sea la opción, cuando un miembro que tenía etiquetas al empezar un lote abierto ahora no tiene ninguna (consulta [datasets.md](datasets.md#a-member-emptied-under-open-work)). `--seed`, `--group-by` y `--block-size` necesitan `--split`; sin ella, cualquiera de las tres es salida 2. `--group-by group_label` mantiene en una sola partición todos los activos que comparten la etiqueta de grupo de una importación (una escena de nuScenes), y las fracciones pasan a contar grupos (consulta [releases.md](releases.md#keeping-a-group-in-one-fold)). `--group-by sequence` necesita `--block-size N` (sin ella, `VALIDATION_ERROR`, salida 1) y mantiene en una sola partición cada bloque de N posiciones consecutivas de un clip importado desde el navegador o de una secuencia importada, así que los fotogramas vecinos se encuentran entre particiones solo en los límites de bloque; sale con 1 con `SEQUENCE_SPLIT_REFUSED` cuando ningún activo está en una secuencia o los bloques dejan vacía una partición solicitada (consulta [releases.md](releases.md#keeping-a-sequences-neighbours-together)). Un dataset cuyos activos no llevan anotaciones se publica igual, y
el comando lo dice en stderr (`Warning: this release has no annotations`): una advertencia, no un rechazo.
Cuando `--allow-unreviewed` levantó el control, stderr además dice cuántos activos abarcó el consentimiento,
y `--json` lleva la misma cantidad como `unreviewed_asset_count`.
`release show TAG --project P` imprime una release. `release manifest TAG --project P [--output PATH]` transmite el manifiesto congelado sin interpretarlo, de modo que los bytes producen el hash `manifest_hash`: a stdout, o con `--output` a un archivo que se niega a sobrescribir, escrito entero o no escrito. `release assignment TAG --project P` → `ReleaseService.assignment`, los ID de activos de cada partición; una release sin receta es `NO_SPLIT_RECIPE`.
`release list --project P`, y `release verify TAG --project P`, cuyo **código de salida es la respuesta**; `release quality TAG --project P [--format F | --target T]` y `dataset quality --project P` → `QualityService` (consulta [quality.md](quality.md)): texto, o `--json` para el documento determinista de la API pública; ambos salen con 0 siempre que se haya producido el reporte, encuentre lo que encuentre, y salen con 1 solo cuando falla el propio comando (una release, un formato o un destino desconocidos; pasar `--format` y `--target` juntos es un error de uso, salida 2); `release split-report TAG --project P` → `ReleaseService.split_report`, los activos, las unidades, los grupos (una columna `GROUPS`, solo para una receta agrupada) y las anotaciones por clase de cada partición, la proporción solicitada y la real, y las advertencias (consulta [releases.md](releases.md#what-the-cut-came-to)). `release publish --split` imprime esas advertencias en stderr como `Warning: … [code]` solo en el modo sin JSON (con `--json`, llama a `split-report`) e igual publica. Si se rechaza calcularlas (por ejemplo, `WORKSPACE_CORRUPT`), la release de todos modos
queda confirmada y reportada, stderr nombra el código y el estado de salida es 1, porque una comprobación que
no se ejecutó no es un corte limpio; ninguna otra falla se silencia. Una release sin receta hace que
`split-report` salga con 1 con `NO_SPLIT_RECIPE`.
`release split-leakage TAG --project P` → `QualityService.assess_split_leakage`: pares de activos de la release en dos particiones distintas que pueden ser una misma muestra, cada uno con todos los tipos de evidencia que tiene (bytes idénticos, una misma secuencia, clip o etiqueta de grupo, o vectores de imagen actuales guardados del modelo curado con al menos `--threshold` de coseno) y el par de particiones, las posiciones, la etiqueta de grupo y la similitud que la respaldan. Dos activos de una misma partición nunca se listan. Los hallazgos se ordenan por tipo de evidencia, sin páginas, así que `--evidence near_duplicate` (repetible para varios tipos) lista casi duplicados que muchos hallazgos de secuencia empujarían más allá de `--limit`. Las posiciones de clip provienen del manifiesto con una receta por secuencia y del workspace en los demás casos, según indica `shared_sequence_status`. No lee pesos y no reasigna, elimina ni mueve nada; una release publicada sin receta sale con 1 con `NO_SPLIT_RECIPE` (consulta [fuga entre particiones](quality.md#split-leakage)).
`release split-preview --project P --split TRAIN,VAL,TEST` recibe las opciones de receta de `release publish` y ningún tag, construye el snapshot que una publicación congelaría mediante las mismas comprobaciones e imprime lo que `split-report` mostraría para él, encabezado por una línea que dice que no se guardó nada. No se escribe ninguna release, blob, tarea en segundo plano, evento ni entrada del registro de cambios, así que sirve para probar semillas, fracciones y tamaños de bloque antes de una sola publicación; `--json` entrega el documento `SplitPreview`. Todo lo que `release publish` rechaza sobre el dataset, aquí se rechaza con el mismo código y salida 1 (`--allow-unreviewed` consiente igual que allí); no se comprueba que el tag esté sin usar. El resultado es provisional, porque un cambio en el dataset antes de publicar puede cambiarlo (consulta [releases.md](releases.md#previewing-a-split)).

`export --project P --release TAG --target T|--format F --out DIR [--allow-lossy]` resuelve el
destino o el formato mediante el registro de plugins y le entrega la instancia a
`ReleaseService.export`: el kernel tiene prohibido buscar un plugin por sí mismo. `--target` nombra
el modelo que la release entrenará y se resuelve en el formato que escribe para él; `--format`
nombra un formato y no apunta a ningún entrenador. Exactamente una de las dos: ambas o ninguna es un
error de uso con salida 2. Los dos vocabularios no son alias: `--format yolo26` se rechaza con
`EXPORT_FORMAT_NOT_FOUND`, cuyo mensaje agrega
`'yolo26' is an export target, not a format. Use --target yolo26. It resolves to format 'ultralytics'.`,
y `--target ultralytics` se rechaza con `EXPORT_TARGET_NOT_FOUND`, diciendo que es un formato
instalado y que uses `--format ultralytics`. La corrección se lee de lo instalado, aparece solo
cuando el nombre ya falló como el tipo propio de la opción (un `--format` real nunca se redirige),
cambia el mensaje y no el código, y es la misma para `recipe assess` y `release quality`. No se
escribe nada después de ninguno de los dos rechazos. `format list` dice qué formatos están
instalados, cada uno con su dirección (`export`, `import` o `both`; `nuscenes` es `import`) y si es
con pérdida, y `target list` qué modelos se pueden entrenar con su salida, cada uno con el formato
en el que se resuelve; ambos aceptan `--json`, cuya forma es la de la API pública
(`format list --json` lista solo los exportadores). `format matrix`
lista cada exportador e importador instalado una vez por dirección, con las geometrías que
transporta, si es con pérdida y su estado de verificación (las pruebas registradas para él y su
tipo; consulta
[formats.md](architecture/backend/formats.md#verification-matrix)); también acepta `--json`, y un
formato de terceros muestra `no_recorded_evidence`. `--format yolo`, el nombre anterior de
`ultralytics`, se rechaza, y el rechazo nombra `ultralytics`.

`--out` se resuelve contra el directorio de trabajo y debe estar fuera del workspace; un directorio
que ya contiene archivos se rechaza salvo con `--allow-non-empty`, uno en el que otra exportación
está escribiendo se rechaza, y una release cuyos blobs de imagen ya no coinciden con sus hashes se
rechaza antes de escribir nada. Consulta
[releases.md](releases.md#the-destination-is-the-callers) para ver las reglas completas.

Un tag de release **distingue mayúsculas y minúsculas** donde el nombre de un proyecto no: un tag es
un identificador, no una etiqueta que alguien lee. `--allow-lossy` es una tercera palabra de control
junto a `--yes` y `--allow-destructive`, nunca fusionada con ninguna de ellas. Consulta
[releases.md](releases.md#at-a-terminal).

`--include-class NAME` y `--exclude-class NAME`, cada una repetible y nunca ambas, escriben solo
algunas de las clases de la release, resueltas contra sus clases congeladas. El formato recibe las
clases conservadas en su orden congelado y las numera según sus propias reglas (los dialectos YOLO
de forma contigua desde 0, COCO desde 1); el vocabulario escrito es el que manda. Cada activo se
entrega al formato, y uno que se queda sin etiquetas se escribe como negativo cuando el formato
escribe negativos. Una clase que se deja fuera a pedido no es una pérdida y no necesita
`--allow-lossy`; un nombre que la release no declara, ambas opciones juntas, una selección que no
deja ninguna clase, una que elimina todas las etiquetas y un objetivo de balance de la receta sobre
una clase eliminada se rechazan con `INVALID_CLASS_SELECTION`, salida 1, antes de que exista un
directorio de salida. `--check` imprime la `class_selection` que aplicaría; `--check --json` la
lleva como `class_selection` de nivel superior, y el `--json` de una exportación como
`compatibility.class_selection`. Consulta
[releases.md](releases.md#class-selection).

`--allow-lossy` es para perder anotaciones, geometría o campos relevantes para la tarea (atributos,
tracks, calibración, nombres de puntos clave, visibilidad de vértices). Un formato que omite solo
`confidence`, `provenance` o `groups` exporta sin ellos, y `--check` sale con 0 aunque igual los
nombra.

**`export --check` hace la pregunta sin comprometerse a nada.** Imprime el reporte de compatibilidad
por clase (una fila por clase: nombre, geometría, qué le ocurre, cuántas anotaciones y activos, y
por qué) y no escribe nada. Con ella no se requiere `--out`; `--allow-lossy` se acepta y no hace
nada, porque el consentimiento no tiene a qué aplicarse y rechazar la combinación rompería la única
propiedad por la que se eligió la opción: que ambas invocaciones reciben los mismos argumentos.

Es una opción y no un comando `release compatibility` porque los argumentos que deciden la respuesta
son exactamente los de `export`, y un segundo comando repetiría cada uno de ellos.

**Sale con 1 cuando la respuesta es no**, siguiendo el precedente de `release verify` (la
comprobación se ejecutó y encontró pérdida), con el mismo `EXIT_ANSWER_IS_NO`. El predicado es el
mismo sobre el que decide `ReleaseService.export`, `report.consent_required`, y **no** solo
`compatible`: un formato con pérdida pide consentimiento sobre una release cuyas clases puede
transportar todas cuando las etiquetas tienen atributos, confianza, procedencia u otra faceta que no
escribe (ninguna de las cuales es una clase), y la comprobación las nombra. Un reporte con un
`refusal` (la exportación no escribiría ninguna de las etiquetas de la release, y se rechaza sea
cual sea el consentimiento) también sale con 1, e imprime esa oración. Así que:

```bash
visionset export --check -p road-signs --release v1.0 -f ultralytics && \
  visionset export -p road-signs --release v1.0 -f ultralytics --out ./out
```

significa lo que parece. La tabla va en **stdout** y el resumen en stderr, así que `| cut` recibe
clases y nada más; `--json` imprime `visionset.wire.export_compatibility`, el mismo documento que
publican la ruta REST y la herramienta MCP.

### `visionset curation view`

`curation view create NAME --project P --kind K` guarda una [vista de curaduría](curation.md) sobre
el trunk del dataset, o sobre una release con `--release TAG`. `--spec FILE` contiene el resto de la
especificación (filtros, orden, umbrales, pesos, semilla y parámetros) como JSON; todo lo que omita
toma el valor por defecto del tipo, y la especificación guardada se imprime con todos los valores
por defecto explícitos. Una vista de consulta la calcula `curation view run`; `--frozen` la calcula
de inmediato y conserva sus ID ordenados.
`show` lee una revisión y su evidencia y nunca recalcula; `status` registra en la vista el estado de
revisión de un elemento y no escribe nada más. `delete` pregunta salvo que se pase `--yes`, y con
`--json` se rechaza con `CONFIRMATION_REQUIRED` en lugar de preguntar.

```bash
visionset curation view create low-confidence --project road-signs --kind review_queue --spec queue.json
visionset curation view run low-confidence --project road-signs
visionset curation view show low-confidence --project road-signs --status pending
```

### `visionset recipe`, y `export --recipe`

`recipe create NAME --project P` guarda una [receta de preprocesamiento](preprocessing.md) bajo un
nombre, y `recipe list`, `recipe show NAME`, `recipe update NAME` y `recipe delete NAME` hacen lo
que dicen; las formas de `--json` son las de la API pública, y `recipe show --json` imprime bajo
`spec` exactamente lo que `--spec FILE` vuelve a leer. **Dos maneras de decir qué hace una receta,
nunca las dos**: `--spec FILE` para un script, o la forma con opciones en la línea de comandos:
`--resize letterbox:640x640` (o `stretch`, `fill`,
`center_crop`; `--pad` para el gris),
`--augment hflip,brightness_contrast` (`--amount` para la intensidad), `--variants 2`,
`--target yolo11`. Mezclar el archivo con una opción, o no dar ninguno, un archivo que no es JSON y
un `--resize` que no es `STRATEGY:WxH` son errores de uso con salida 2. Una especificación que la
gramática de recetas rechaza, o una estrategia de redimensionado o una aumentación desconocida, es
el `VALIDATION_ERROR` que REST y MCP responden para ella, con salida 1 y la regla nombrada, porque
lo decidió el dominio y no la línea de comandos. `recipe update` reemplaza la especificación
completa y acepta `--rename`; `recipe delete` no pregunta nada, porque cada exportación que usó la
receta conservó su propia copia.

`--preset NAME` inicia la forma con opciones a partir de una
[receta predefinida](preprocessing.md#presets) de las que lista `recipe presets` (`--json` para el
documento que publican `GET /recipe-presets` y `list_recipe_presets`): sus pasos se mantienen,
`--resize` va delante de ellos y `--variants` reemplaza su cantidad; usar `--augment` junto a ella es
un error de uso. `--balance uniform` o
`--balance class_target:car=500,person=300`
[balancea las clases](preprocessing.md#balancing-classes), con `--variants` como el máximo que
recibe una imagen y `--max-variants N` como el máximo que genera la exportación;
`--max-variants` sin `--balance`, o un objetivo que no es `CLASS=N`, es un error de uso con salida
2; una política desconocida, un preset desconocido o un balance que la receta rechaza es
`VALIDATION_ERROR` con salida 1. `create`, `update` y `assess` aceptan las tres.

`recipe operations` lista cada aumentación que un paso puede nombrar, una vez por versión
registrada, con sus parámetros, semántica, pérdida y tareas; `--json` imprime el documento que
publican `GET /augmentation-operations` y la herramienta `list_augmentation_operations`. El
`version` y los `params` de un paso se escriben con `--spec FILE`, y `recipe show --json` los vuelve
a imprimir en la forma que lee `--spec`.

`recipe preview --project P --asset ID --output FILE` renderiza un activo con una especificación
como lo haría una exportación (`--spec FILE` o la forma con opciones, `--variant N`, `--showcase`,
`--target`) y escribe la imagen, de 512 píxeles como máximo en su lado más largo. No se guarda
nada. `--json` imprime el documento que devuelve `POST /projects/{id}/preprocessing-preview`, con
`image_base64` reemplazado por `path` y `bytes`.

`recipe assess --project P --release TAG` (con `--target` o `--format`, exactamente una, como en
`export`, y la misma `--include-class` o `--exclude-class`, de modo que el borrador se juzga solo
sobre las anotaciones conservadas) juzga un borrador antes de guardarlo: la especificación viene de
`--spec FILE` o de la misma forma con opciones, salvo que aquí `--target` apunta la exportación en
lugar de registrar el destino propio de la especificación.
Imprime el veredicto de cada paso por clase y geometría, luego las imágenes que la exportación
escribiría (imágenes de origen, variantes aumentadas, las imágenes de cada partición y las etiquetas
que un redimensionado con recorte elimina o reduce, contadas como la exportación cuenta las imágenes
que lee el formato), o el rechazo con el que respondería la exportación aun con `--allow-lossy`, y en
ese caso sale con 1. Una receta con balance también imprime las etiquetas de entrenamiento de cada
clase antes y después, su objetivo y las clases sin ninguna etiqueta de entrenamiento que copiar, se
rechace o no, siguiendo el precedente de `export --check`.
No se guarda ni se escribe nada. `--json` imprime `visionset.wire.recipe_assessment`, el documento
que publican la ruta REST y la herramienta `assess_recipe`.

`export --recipe NAME` aplica una: la receta se resuelve a través del proyecto de la release, cada
imagen se redimensiona como dice la receta, y las variantes aumentadas de las imágenes de la
partición de entrenamiento se escriben junto a sus originales. Además, `--check` con una receta
rechaza de antemano lo que la exportación rechazaría (aumentación sobre una release publicada sin
partición, o un paso que no puede mover una geometría que la release contiene), con salida 1 y el
motivo. La salida para personas agrega una línea que indica las cantidades de imágenes de origen y
aumentadas y dice que las variantes son solo para la partición de entrenamiento; `--json` las lleva
como `source_file_count` y `augmented_file_count`, con la receta bajo `preprocessing`.

Las variantes se escriben solo para la partición de entrenamiento, así que las imágenes de
validación y de prueba se mantienen como se publicaron y miden el modelo con datos que nunca vio.
Toma 120 imágenes de origen divididas en 95 de entrenamiento, 15 de validación y 10 de prueba, y
`recipe create hflip-x2 --augment hflip --variants 1`: la exportación agrega una variante por cada
una de las 95 imágenes de entrenamiento, lo que da 190 de entrenamiento, 15 de validación y 10 de
prueba, 215 imágenes en total. Las otras 25 imágenes no reciben variante. Con `--balance`,
`--variants` es el máximo que recibe una imagen de entrenamiento, así que la cantidad de variantes
puede ser menor. Un redimensionado no es una aumentación y se aplica a las imágenes base de todas las
particiones. `recipe assess` imprime esta aritmética como estimación antes de escribir nada, y
`recipe operations` marca un parámetro que una operación nunca lee como "no effect on this
operation": `hflip` lleva el parámetro compartido `amount`, pero lo ignora, y de todos modos se
aplica a cada variante.

`recipe replay PATH` [reproduce](preprocessing.md#determinism-and-its-scope) el reporte de una
exportación: `PATH` es el `visionset-export-report.json` que escribió una exportación, o el
directorio que lo contiene. No abre ningún workspace. Cada plan que registró el reporte se deriva de
nuevo a partir de la receta del propio reporte y se compara, y luego el códec y los drivers que
escribieron la exportación se comparan con los instalados. El resultado es `match`,
`environment_differs` (los mismos sorteos, con otro Pillow o driver, que se listan), `mismatch` (los
planes o el hash de la receta no coinciden, y se listan) o `unrecorded` (un reporte anterior a que
se registraran los planes, o una exportación sin receta). Sale con 1 solo en caso de `mismatch`. Un
reporte de un VisionSet más nuevo se rechaza con `EXPORT_REPORT_VERSION_UNSUPPORTED`, y un archivo
que no es un reporte con `EXPORT_REPORT_UNREADABLE`, ambos con salida 1. `--json` imprime
`visionset.wire.export_replay`, el documento que devuelve la herramienta `replay_export_report`.

### `visionset backfill-thumbnails`

`--project P` → `IngestService.backfill_thumbnails`. Renderiza las vistas previas de los activos que
no tienen ninguna: una vista previa es una caché, no una identidad, así que un activo cuyos bytes no
se pueden renderizar conserva una nula y se reporta aquí, en lugar de haber hecho fallar su ingesta.
Es idempotente. Por REST, la misma pasada es una tarea en segundo plano,
`POST /projects/{id}/thumbnail-backfill-jobs`, cuyo `result` es este reporte. Consulta
[ingest.md](ingest.md#the-backfill).

## `visionset workspace`

Respaldar, verificar, restaurar, comprobar y recuperar un workspace completo. Ninguno de estos
comandos lo abre, así que ninguno lo migra, y `backup`, `verify` y `check` encuentran el workspace
como lo hace todo comando (`--workspace`, luego `$VISIONSET_WORKSPACE`, luego el recorrido hacia
arriba desde el directorio de trabajo).

| Comando | Imprime | Salida |
| --- | --- | --- |
| `workspace backup DEST` | el directorio del respaldo en stdout; con `--json`, el resumen (`path`, `format_version`, `visionset_version`, `created_at`, `files`, `bytes`) | 0, o 1 con `BACKUP_DESTINATION_REFUSED` cuando `DEST` contiene algo o está dentro del workspace |
| `workspace verify [PATH]` | los hallazgos en stderr; con `--json`, el reporte (`subject`, `ok`, `format_version`, `files_checked`, `missing`, `mismatched`, `unexpected`, `database`) | 0 cuando todo coincide, **1 cuando algo no coincide**: la respuesta es el código de salida, como en `release verify` |
| `workspace restore BACKUP DEST` | el workspace restaurado en stdout; con `--json`, el resumen (`path`, `format_version`, `files`, `bytes`, `migrates_on_open`) | 0, o 1 con `RESTORE_DESTINATION_REFUSED`, `BACKUP_VERIFICATION_FAILED` o `WORKSPACE_FORMAT_TOO_NEW` |
| `workspace check [PATH]` | si esta compilación lo abre, en stderr; con `--json`, el reporte (`path`, `outcome`, `opens`, `format_version`, `latest_format_version`, `differences`, `repairs`, `blockers`, `refusal`) | 0 cuando el `outcome` es `current` o `upgradable`, **1 cuando es `recoverable` o `refused`** |
| `workspace recover SOURCE DEST` | el workspace recuperado en stdout; con `--json`, el resumen (`path`, `source_format_version`, `format_version`, `repairs`, `files`, `bytes`) | 0, o 1 con `WORKSPACE_SCHEMA_MISMATCH` cuando no puede reparar una diferencia, o cuando un esquema desviado viene con otra falla, como un ID de workspace mal formado, `WORKSPACE_RECOVERY_NOT_NEEDED` cuando `SOURCE` se abre tal como está, `RESTORE_DESTINATION_REFUSED`, o el rechazo que den sus marcadores o un blob ausente o dañado |

`backup` es seguro junto a un servidor en ejecución. `verify` recibe un respaldo o un workspace, y
por defecto toma el workspace. `restore` escribe solo en un directorio que no existe o está vacío,
así que nunca puede sobrescribir un workspace: restaura al lado y luego intercambia. `check` nunca
escribe en el workspace, y `recover` nunca escribe en su origen: repara un esquema desviado en un
directorio nuevo, dentro de los límites de
[recovery.md](recovery.md#a-workspace-whose-schema-drifted). Qué se respalda y qué se deja fuera, y
el respaldo que `open` hace por su cuenta antes de una migración, están en
[workspaces.md](workspaces.md#backup-verify-and-restore).

```bash
visionset workspace backup /mnt/backups/road-signs-$(date +%F)
visionset workspace verify /mnt/backups/road-signs-2026-11-29 && echo intact
visionset workspace restore /mnt/backups/road-signs-2026-11-29 ./road-signs-restored
```

## `visionset token`

Emitir, listar y revocar tokens de API por workspace. Se explica por completo (incluido por qué solo
se guarda un digest, y por qué revocar no libera el nombre) en [auth.md](auth.md#at-a-terminal).

## `visionset inference`

Configurar dónde se le puede pedir a un modelo que prediga, y obtener los pesos que nombra una
conexión local. **`download` es el único comando de este producto que descarga un modelo, y descarga
uno solo porque se lo pediste**: nada más aquí accede a una red, y crear una conexión escribe una
fila. Es bloqueante, porque en una terminal no hay un worker a quien pasarle el trabajo, y necesita
el runtime de inferencia que `visionset` instala por defecto; en una máquina que no puede ejecutarlo
recibes el rechazo tipificado del runtime antes de que se descargue nada.
`providers` además imprime el perfil del runtime de esta máquina en stderr y una columna RUNTIME por
modelo curado (`ok` o el código de rechazo que obtendría una ejecución local); `--json` lleva
lo mismo bajo `runtime`.

Dos comandos a su lado leen en lugar de descargar. `size` dice cuánto costaría una descarga antes de
que alguien la acepte, a partir del listado de archivos del propio hub, y es el único comando de este
grupo que no abre ningún workspace: pregunta por un modelo publicado y no por una fila configurada.
`check-integrity` vuelve a leer por completo los pesos de una conexión `ready` y compara cada digest
con el publicado que se registró al descargar, que es la pregunta que `download` no puede responder:
un archivo que ya está en la caché se devuelve sin leerlo, así que una copia truncada o corrupta pasa
la comprobación de completitud para siempre.
No elimina nada de la caché compartida; los archivos dañados solo los reemplaza
`download --repair` ([Reparar archivos dañados](inference.md#repairing-damaged-files)).
Su `--json` es `{connection_id, files_checked, bytes_read}`, el mismo documento que responde la
herramienta MCP y que la tarea en segundo plano de REST registra como su `result`.
`delete --json` imprime `{"deleted": <the connection as it was>}`, igual que
`delete_inference_connection`, y no pregunta: sin `--yes` se rechaza con `CONFIRMATION_REQUIRED` y no
elimina nada, y una conexión desconocida lleva `INFERENCE_CONNECTION_NOT_FOUND`.

`test-endpoint` le pregunta al endpoint de una conexión `http` qué responde (una solicitud a la URL
que nombra la conexión) y registra en la fila lo que declaró el endpoint. Imprime la familia
registrada: el nombre de la capacidad, o, para un endpoint que declaró ofertas, su notación canónica,
como `detect/text_detect:bbox;segment/text_detect:polygon`; `--json` imprime la conexión, con las
ofertas bajo `offers`. Una conexión local se rechaza: no hay endpoint al que preguntar.

`plan BATCH_ID CONNECTION` imprime el plan con el que se ejecuta un `batch pre-label` con los mismos
`--geometry`, `--task` y `--prompt`, y no ejecuta ningún modelo.
`propose JOB_ID ASSET_ID CONNECTION [--class-geometry CLASS=SHAPE[,SHAPE]]...` le pregunta al modelo
por un activo e imprime lo que escribiría (clase, la etiqueta propia del modelo, confianza y forma,
geometría en los píxeles nativos del activo), y **no escribe nada**. Su documento de `--json` es lo
que `accept FILE` (o `-` para stdin) vuelve a leer: todas las propuestas que contiene, o solo los ID
de `--only`, guardadas en una sola escritura o ninguna. Sin `--reviewed`, sobre un activo sin tocar
quedan como `pre_labeled`, como las escribe una ejecución de preetiquetado; `--reviewed` dice que una
persona las miró, y el activo queda `annotated`. Una etiqueta guardada nunca se reemplaza. Una
propuesta editada se rechaza con `PROPOSAL_MISMATCH`, una hecha contra píxeles, una versión fijada
del esquema o una revisión del modelo que han cambiado desde entonces con `PROPOSAL_STALE`, y aceptar
el mismo documento dos veces lo guarda una vez, mientras las etiquetas sigan guardadas; consulta
[proponer antes de escribir](batches.md#proposing-before-writing) para ver los casos límite.
`--reviewed` es para la persona que miró, nunca para un script que actúa por su cuenta.

Se explica por completo, incluidos los dos tipos, dónde quedan los pesos y por qué eliminar una
conexión nunca toca la procedencia de una anotación, en
[inference.md](inference-model-reference.md#at-a-terminal).

### Detección de dispositivos

`visionset inference providers` nunca importa torch, así que los dispositivos aparecen como
`not probed`. Con `--probe-devices` (con o sin `--json`) importa torch y enumera los dispositivos,
sin cargar ningún modelo, descargar nada ni abrir ningún workspace. Imprime una lista
`Detected devices` como
`cuda  (index 0; also cuda:0; NVIDIA GeForce RTX 4070; GPU-<uuid>; 11.6 GiB)`; los ID son
`cpu`, `cuda` (lo mismo que `cuda:0`), `cuda:N` y `mps`. Cuando `CUDA_VISIBLE_DEVICES` está
definida, los índices son lógicos; identifica las GPU físicas por UUID con `nvidia-smi -L`.

```bash
visionset inference providers --probe-devices
visionset inference create gpu-sam --type local --model ID --revision REV --device cuda:1 --precision fp16
```

En JSON, el sondeo es el campo aditivo `runtime.device_probe`: `status`, `cuda_visible_devices` y
`devices` (`id`, `kind`, `index`, `name`, `memory_bytes`, `uuid`). `status` es
`not_probed` (el valor por defecto, y siempre para REST y MCP, que nunca sondean por su cuenta),
`probed`, `no_accelerator` (solo `cpu`), `runtime_not_installed`, `unsupported_platform` o
`probe_failed` (torch no se pudo importar o el driver falló; `runtime.devices` es entonces null).

Un dispositivo detectado no significa que un modelo esté listo: la admisión, los límites de
dispositivo y precisión por modelo y la regla de no recurrir silenciosamente a la CPU no cambian, y
una CPU visible nunca habilita un modelo cuya política necesita un acelerador.

## `visionset settings`

Con qué está configurado este proceso: la versión de VisionSet, el estado del seguimiento con MLflow
y los valores del ejecutor de tareas en segundo plano junto a sus valores por defecto. Es de solo
lectura, no abre ningún workspace, y `--json` imprime el mismo documento que `GET /settings` y la
herramienta MCP `get_workspace_settings`. Reporta el entorno en el que se ejecuta el comando: el
seguimiento es el que usarían las ejecuciones propias de este comando, y los valores del ejecutor son
aquellos con los que arrancaría `visionset server` desde el mismo entorno. No se imprime ningún
secreto; consulta [seguimiento de experimentos](tracking.md#reading-the-status).

## `visionset mcp`

Inicia el servidor MCP sobre stdio, sirviendo este workspace a un agente. Hay herramientas que
cubren el ciclo completo; [mcp.md](mcp.md) tiene la lista, cómo configurar un cliente y qué forma
tiene el rechazo de una herramienta.

```
visionset mcp [--workspace PATH]
```

Normalmente lo lanza un cliente y no una persona. Igual que `server`, resuelve el workspace con la
precedencia completa y luego **declara** la respuesta en `VISIONSET_WORKSPACE`, así que el servidor
que inicia no puede discrepar, y primero abre el workspace para que `NotAWorkspace` sea una oración
con salida 1 en lugar de un rechazo dentro de la primera llamada a una herramienta del agente.

El destino se nombra como módulo para un subproceso en lugar de importarse, por la misma razón por
la que `server` nombra la app de uvicorn mediante una cadena de importación: import-linter prohíbe
que `visionset.cli` importe `visionset.mcp`.
El subproceso hereda stdin y stdout, porque esos dos flujos *son* el transporte, y por eso también
este es el único comando que no imprime **nada en absoluto** en stdout: una línea suelta corrompería
el flujo JSON-RPC antes del primer mensaje.

El subproceso se ejecuta con `-P`, así que el directorio de trabajo no está en su ruta de
importación. Un cliente inicia el servidor en un proyecto, que no es una entrada de confianza, y de
otro modo un directorio `mcp/` o `visionset/` que hubiera allí se importaría en lugar del paquete
instalado. Las entradas vacías y relativas de `PYTHONPATH`, que también se refieren al directorio de
trabajo, se quitan del entorno del proceso hijo.

## Diferencias entre interfaces

Usa la comparación de abajo para saber qué interfaz ofrece una operación.

### No está en la CLI

| Capacidad | Disponible por |
| --- | --- |
| Contornos sugeridos por un modelo | REST |
| Tareas de ingesta, importaciones de video, cancelación de tareas en segundo plano y el resumen de inicio | REST |

`background-job` solo lee: lista, muestra (`--json` es `visionset.wire.background_job`, los campos que responde `GET /background-jobs/{id}`) y descarga el archivo comprimido de una tarea en segundo plano exitosa mediante la misma comprobación de ruta que `GET /background-jobs/{id}/artifact` (`visionset.jobs.artifacts`), y no cancela nada (`job cancel-pre-label` detiene una ejecución de preetiquetado, `sequence cancel` una ejecución de propuesta sobre una secuencia). `track proposals` lee una ejecución registrada por REST, MCP o la CLI; `track propose` registra su ejecución en línea como `propose_tracks` de MCP e imprime el ID de la ejecución (la clave `run_id` con `--json`). La CLI no expone el resto. `job mark` mueve el progreso y no escribe etiquetas; las etiquetas las
escriben `annotation` y `pre-label`.

### No está en REST ni en MCP

`init` y `token` (`create`, `list`, `revoke`) son solo comandos de la CLI. REST y MCP suponen un
workspace y, en el caso de REST, un token emitido desde la CLI. `workspace backup`, `verify` y
`restore` están en la CLI y en MCP y no en REST: leen y escriben directorios en la máquina que
contiene el workspace.

Las operaciones locales de la máquina son solo de la CLI y MCP **por diseño**, porque REST no tiene
un sistema de archivos al que apuntar: `ingest` e `import` (un directorio en esta máquina) y
`export` (un directorio de destino) no tienen ninguna ruta REST que reciba una ruta de archivos;
`import` todavía no tiene equivalente en REST. REST hace el mismo trabajo mediante fuentes cargadas y
tareas de ingesta, y mediante una tarea de exportación de release cuyo archivo comprimido se
descarga. `backfill-thumbnails` recibe solo un proyecto, así que REST también lo tiene, como la tarea
en segundo plano `POST /projects/{id}/thumbnail-backfill-jobs`.

### Acciones declaradas sin comando

Los documentos de `--json` llevan `allowed_actions`, que el kernel declara para todas las
interfaces:

- `batch list --json` puede listar `repin`, `create_correction`, `edit_membership` y `delete`; cada
  una es un comando (`batch repin`, `batch correct`, `batch add-assets` / `remove-assets`,
  `batch delete`).
- Los documentos de `job` listan `start`, `pre_label` y `complete`; las tres son comandos.

MCP quita `start` de las `allowed_actions` de una tarea pendiente, porque no tiene una herramienta
`start_job`: la primera escritura inicia la tarea; consulta
[mcp.md](mcp.md#actions-with-no-matching-tool).

### Nombres y formas

`project create --json` imprime solo el proyecto, como hace REST; la herramienta MCP
`create_project` devuelve `{project, dataset}`. `job next --count` (`-n`) es el `count` de MCP y el
`n` de REST, todos con 10 por defecto. Los nombres de los parámetros son propios de cada interfaz;
consulta [mcp.md](mcp.md#per-surface-names-and-shapes).

## Para quienes contribuyen

Cuatro módulos privados y un paquete compartido contienen todo lo que necesita un comando:

| | |
| --- | --- |
| `cli/_errors.py` | los códigos de salida y `domain_errors()` |
| `cli/_workspace.py` | `WorkspaceOption` y `opened_workspace()` |
| `cli/_output.py` | `JsonOption`, el formateador de columnas, `document()`, `note()` |
| `cli/_resolve.py` | `ProjectOption`; la resolución por nombre o ID es `ProjectService.resolve` del kernel |
| `visionset/wire/` | una proyección escrita a mano por recurso, **compartida con la interfaz MCP**, que publica las mismas formas (consulta `docs/content/mcp.md`) |

Un comando nuevo es un módulo junto a ellos y una línea de registro en `cli/main.py`: los grupos con
`add_typer`, los comandos sueltos con `app.command("name")(fn)`, que es donde se registran en lugar
de en su sitio de definición, porque un decorador allí importaría `main` y `main` los importa a ellos.
La firma termina en `json_out: JsonOption = False, workspace: WorkspaceOption = None`, con
`workspace` **al final**. Envuelve cada llamada al kernel en `opened_workspace()`: compone la
apertura, el cierre y el rechazo, y cierra en un `finally` para que no quede ningún
`visionset.db-wal`.

**Un comando corresponde exactamente a una llamada a un servicio, y lo dice en su docstring cuando
no es así.** `ingest` es el único que no, y su módulo explica por qué.

**Nunca hagas `model_dump()` de un modelo de dominio hacia `--json`.** Escribe la proyección en
`visionset/wire/` y agrega el par a `tests/cli/test_json_contract.py`, que comprueba la paridad clave
por clave con el modelo de la API pública de REST. Esa prueba puede importar tanto `visionset.wire`
como `visionset.server` porque `tests/` está fuera del paquete que gobierna el contrato de
independencia; los paquetes en sí no deben hacerlo. Una proyección agregada allí la publican la CLI
**y** MCP, y por eso es un paquete propio en lugar de un módulo privado bajo `cli/`.

**Un límite que el dominio impone con un `Field` de pydantic debe replicarse en la opción de Typer**,
o el rechazo llega como un traceback: un `ValidationError` de pydantic y un `ValueError` a secas no
son `VisionSetError`, y `domain_errors()` deliberadamente no captura ninguno de los dos. `--jobs-of`
lleva `min=1`, y `--split` se interpreta como un `SplitRecipe` dentro de un `try`.

Los comandos se prueban con `typer.testing.CliRunner` contra el `visionset.cli.main:app` real, con
`result.stdout` y `result.stderr` comprobados por separado. No hay ningún `conftest.py` en ninguna
parte de este repositorio; cada módulo declara sus propios fixtures, incluido uno autouse que limpia
`VISIONSET_WORKSPACE` para que un desarrollador que la tenga exportada obtenga los resultados de CI.
**Usa `monkeypatch.setenv(VAR, "")` si algún comando que ejercita el módulo puede escribir en
`os.environ`, y `delenv(VAR, raising=False)` en caso contrario**: `delenv` no registra cómo deshacer
cuando la variable ya estaba ausente, así que una escrita se filtra a todos los módulos posteriores.
Hoy solo `server` la escribe.

**El nombre base de un módulo de pruebas debe ser único en toda la suite.** Sin ningún `__init__.py`
en ninguna parte, pytest importa un módulo de pruebas bajo su nombre base a secas, así que
`tests/cli/test_batches.py` junto a `tests/server/test_batches.py` es un error de recolección y no
dos módulos; por eso los de la CLI son `test_<noun>_commands.py`. Los helpers privados están
exentos: `tests/cli/_flow.py` y `tests/server/_flow.py` coexisten porque se importan por su ruta
completa con puntos, que los paquetes de espacio de nombres de PEP 420 resuelven.

`tests/cli/_flow.py` recorre la CLI hasta un peldaño dado *invocando la CLI*, así que la propia
escalera queda probada en el camino. CI ejecuta el flujo completo mediante la CLI instalada en
`examples/cli_end_to_end.sh`.
