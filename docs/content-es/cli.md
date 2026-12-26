# La línea de orden

Carrera *`visionset` en un terminal de dirigir un local *workspace. Las #CLI llamadas el *SDK en el mismo
proceso, así que  obra sin un corriendo *API servidor.

*`ingest` Lee un directorio de imágenes quietas o, con *`--point-clouds`, punto-escáners de nube. Dado una
lima de vídeo,  extrae marcos con el sistema *FFmpeg 6.1 o más nuevo (ve
[Servidor-vídeo de lado *ingest](ingest.md#server-side-video-ingest)). Para crear #sello, uso el navegador,
RESTO, *MCP, *`visionset annotation`, o un modelo a través de *`pre-label`. El *`job mark` la orden graba
el progreso de una ventaja.
Ve [*Surfaces](surfaces.md) para la comparación llena.

Cada orden abajo toma *`[--json]` y *`[--workspace]` a no ser que la mesa dice *otherwise, y ambos
están omitidos de este listado para mantenerlo legible.

**Identificadores.** Un proyecto está dado por nombre o *id. Lotes, los trabajos y las ventajas están dados por *UUID, el cual
las órdenes que crea o listarles huella. *`--jobs-of N` En *`batch approve` significa *N ventajas por trabajo.

**El *schema la lima** dada a *`schema apply` y *`schema draft set` es el mismo *JSON RESTO de documento
toma como *schema versión, y el más pequeño uno es:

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

## El ciclo, como guión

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

[*`examples/cli_end_to_end.sh`](../../examples/cli_end_to_end.sh) Es que paseo con sus aserciones
todavía en él, y  corre en CI en cada cambio.

## Tres códigos de salida, y ningún otros

| | Significado |
| --- | --- |
| **0** | la orden  qué  dijo |
| **1** | una negativa de ámbito o cualquiera otro fallo - una frase en *stderr, ningún *traceback - **o la respuesta es ninguna** |
| **2 ** | un error de uso, criado y *formatted por Clic él |

Uno no-cero código para el entero *`VisionSetError` familia, más que un mapeo de mesa cada error a
su propio. Aquello es la diferencia deliberada  de [el RESTO *surface](api.md), donde unas ramas de cliente
en una máquina-legible *`code` porque  es un programa ; unas ramas de concha encima cero *versus no-cero, y
una persona lee la frase. Un programa que necesidades el código pasa *`--json`, y la negativa llega
en *stdout llevándolo.

Dónde el *kernel  el mensaje propio nombra una Pitón *API - *`NotAWorkspace` fines en "utilizar
*`WorkspaceService.init` para crear un" - el CLI añade una segunda línea que nombra algo una terminal de hecho
puede hacer. No reescribe el *kernel  frase: doblando un mensaje de ámbito hacia uno emerge
es cómo las otras superficies acaban con el incorrectos *wording.

```
$ visionset server
Error: /tmp is not a VisionSet workspace (no visionset.db); use WorkspaceService.init to create one
Point at one with --workspace, or set VISIONSET_WORKSPACE.
$ echo $?
1
```

Ningún fallo imprime un *traceback; uno nombra el instalar es rutas propias y dice una persona menos de una
frase hace. Cualquier cosa fuera de *`VisionSetError` - un directorio ilegible, un destino que
no puede ser creado, un bug - está cogido una vez, en la orden de raíz, y sale 1 como una negativa. Su
frase nunca repite el texto de la excepción: un *filesystem la negativa dice por qué y nombres sólo el
último componente de la ruta (*`Error: Permission denied: out`), y cualquier cosa más nombra sólo la
clase de excepción. Debajo *`--json`  es el mismo documento  como negativa, con *`code` conjunto a
*`INTERNAL_ERROR` y *`detail` *`null`. Pone *`VISIONSET_DEBUG=1` para tener el *traceback imprimido en
*stderr al frente de aquella frase, para un informe de bug; *stdout y la estancia de código de la salida igual.
*`Ctrl-C` No es cogido. Dónde un *kernel residuos de llamada con algo fuera de aquella familia
para una razón la línea de orden puede nombrar - un *`--split` cuyas fracciones no añaden arriba, un *schema lima
que no es *JSON - el CLI lo coge **antes de que** la llamada y cria el error de uso propio del clic, así que
 aterriza en 2 con la razón real.

**Código 1 también significa "la respuesta es no".** *`visionset release verify` Carreras, encuentra daño, y sale 1
con uno sentencia nombrar lo; nada rechazó, y nada sobre la orden falló. Aquello es lo que
*`grep` y *`diff` ya significar por un no-cero salida, y  es la manera única  unas ramas de guión en el
resultado sin *parsing salida:

```bash
visionset release verify v1.0 --project road-signs && ./train.sh
```

Un *malformed *UUID es un **2**, no un 1 - el tipo propio del clic lo rechaza, y la petición no podría haber
nombrado cualquier cosa. Aquello es la misma llamada  [el RESTO *surface](api.md#the-two-shapes-of-422) marcas cuándo
 contesta 422 más que 404. Un *nombre* que empareja nada es un 1 , porque  podría tener.

## *Stdout Es dato; *stderr es todo una persona lee

```bash
TOKEN=$(visionset token create --name ci)     # exactly the secret, nothing else
WS=$(visionset init ./datasets/robots)        # exactly the resolved workspace root
BATCH=$(visionset ingest ./incoming -p road)  # exactly the batch id
visionset token list | tail -n +2             # the rows without the header
```

Una orden cuyo resultado es una cosa  pone que una cosa en *stdout y todo más en *stderr:
*`init` el *workspace raíz, *`project create` el nuevo *id, *`ingest` el lote *id, *`schema apply` el
número de versión nuevo. El "asomado una vez" advirtiendo, el por-archivar *ingest informe y cada "creado ..." La línea
va a *stderr, así que  sobreviven el *redirection que la mayoría les necesita.

Cada listado imprime un encabezamiento incluso con cero filas, tan *`tail -n +2` es estable, y **la primera columna
de los listados de flujo (*`project`, *`batch`, *`job`, *`release`, ...) Es el *id**, tan *`awk '{print $1}'`
es también. Los listados de cosas que tiene no *id - *`recipe list`, *`format list`, *`target list`,
*`inference providers` (un nombre), *`token list` (un nombre) y *`schema list` (la versión) - ventaja con
qué unos tipos de persona para referir a la fila:

```bash
visionset job list --batch "$BATCH" | tail -n +2 | awk '{print $1}'
```

Aquellos asuntos de regla porque un nombre puede aguantar interno *whitespace - *`normalize_name` #tira el exteriores
e intencionadamente preserva el medio - así que un nombre-primera columna rompería el momento alguien escribió
*`road signs east`. Uso *`--json` dónde un nombre-primer listado tiene que ser *parsed; *`token list --json` y
*`token create --json` (cuál añade el *`secret`) existe para aquel.

Cada listado nombra sus columnas un a la vez más que verter un modelo, para la razón
*`token list` estableció: un campo añadió a un modelo de ámbito no puede filtrar a salida nadie *re-leído.

Columnas sencillas, nunca *`rich.table`: la caja que dibuja tampones a *`$COLUMNS` y envuelve, el cual hace ancho
de salida-dependiente y tampoco verificable ni *`cut`-capaz.

## *`--json`, y qué  promete

Las columnas son para una persona. *`--json` Es para un programa, y  es disponible en cada orden que
imprime cualquier cosa:

```bash
visionset release list --project road-signs --json | jq '.items[] | .tag'
visionset batch list --project road-signs --json | jq '.items[] | select(.progress.unannotated > 0)'
```

El contrato:

- **Un *JSON documento por invocación**, en *stdout, *indented, con un final *newline. No
  *JSON-líneas - un listado es un valor solo , así que un parcial leído nunca es equivocado para una totalidad un.
- **Un listado es *`{"items": [...], "total": n}`**, nunca un *bare variedad, y un vacío uno es
  *`{"items": [], "total": 0}` más que un error. El mismo *envelope, y la misma riña para él,
  como [el RESTO *API *](api.md#conventions).
- **Un recurso solo o el informe es el *bare objeto.**
- **Una negativa es *`{"error": {"code": ..., "message": ..., "detail": ...}}`** en *stdout, todavía con
  salida 1 y la frase en *stderr. *`code` Y *`detail` es exactamente qué
  [el RESTO *API](api.md#the-full-table) respuestas para la misma negativa - *`detail.blockers` en
  *`SCHEMA_CHANGE_WOULD_ORPHAN`, para uno - y *`detail` es *`null` cuándo  hay ninguno, así que unas ramas
  de guión en el código en vez de *parsing *stderr. Una orden que falla después de que ya ha
  imprimido la parte de su salida deja que salida en sitio, con el documento de error después de que lo, así que un
  guión tendría que comprobar el código de salida antes de *parsing *stdout.
- *`--json` Cambios lo que *stdout *es*. Él  no silencio *stderr: un aviso es todavía un aviso.

**Las formas intencionadamente acuerdan, tono para clave, con el RESTO *API es**, así que unos movimientos de guión entre
*`curl | jq` y *`visionset --json | jq` sin *relearning nombres de campo. Aquel acuerdo no es una
convención cualquiera recuerda — *`tests/cli/test_json_contract.py` afirma, para cada de las
treinta y seis formas él pares, que la proyección del CLI ha exactamente los campos del modelo de cable *y*
que el modelo de cable lo valida, el cual coge un *timestamp en el formato incorrecto que una comparación
clave perdería.

Dos formas haber sin descanso *counterpart, porque ninguna ruta les publica, y el CLI les define
primero: *`export`  informe (*`release_id`, *`format`, *`directory`, *`file_count`, *`total_bytes`) y
*`backfill-thumbnails`' (*`project_id`, *`examined`, *`filled`, *`missing`, *`unreadable`).

Tres campos son intencionadamente **nunca** publicados, en cualquier superficie: una ventaja  *`uri` y una
fuente  *`path`, los cuales son rutas absolutas  en esta máquina, y un lote  *`asset_ids`, el cual para
cincuenta mil marcos no tienen que viajar en cada leídos de su nombre. Una fuente publica *`name` - el
último componente de su ruta - en cambio.

## *`--workspace` Viene después del *subcommand

*`--workspace` / *`-w` Está declarado en **cada orden**, no en la raíz *callback, y aquello es un hecho
de Clic  más que una preferencia. Un grupo  *parser parones en el primer no-opción *token, así que una opción en
el *callback tendría que preceder ** el *subcommand - *`visionset --workspace X token create --name
ci` obraría y *`visionset token create --name ci --workspace X` fallaría con "Ninguna tal
opción". Nadie escribe el primer un.

*`--json` Es por orden para la razón idéntica, y así que es cada otra opción aquí. Seis
órdenes hacen sin *`--workspace`, cada cual porque  necesita ninguno: *`visionset format list`,
*`visionset format matrix` y *`visionset target list` distribuciones instaladas leídas, el cual es un
hecho  sobre el proceso, y
*`visionset inference providers` lee las #motor instaladas también (y con *`--probe-devices` los
aparatos esta máquina tiene, sin cargar un modelo, descargando cualquier cosa o abriendo un *workspace); *`visionset inference size` pide
el publicando *hub sobre un modelo que ninguna fila tiene que nombrar todavía; *`visionset init` toma un posicional
*`PATH`,
porque  nombra dónde para *hacer* un *workspace más que cuál para utilizar — y para aquella razón él
nunca paseos, nunca lee *`$VISIONSET_WORKSPACE`, y nunca comercia el directorio  nombraste para su
padre.

Qué *workspace unas tierras de orden en, cuándo la bandera es ausente, es
[uno gobierna compartido por cada *surface](workspaces.md#which-workspace-when-nobody-said): la bandera, entonces
*`VISIONSET_WORKSPACE`, entonces el más cercano *workspace en o por encima del directorio laborable, entonces el
directorio laborable. **Sólo que terceros paseos de caso arriba.** Una bandera y una variable de entorno son
alguien *declarando* qué *workspace, y comerciando un directorio declarado para su padre es cómo un
*credential coge *minted al incorrecto un.

## *`visionset init`

Crea un *workspace, el cual cada otras necesidades de orden y ninguno de ellos marcas.

```
$ visionset init ./datasets/robots
Created workspace 'robots' at /home/you/datasets/robots.
/home/you/datasets/robots
Next: visionset token create --name <name>, then visionset server.
```

La raíz es la cosa única  en *stdout, tan *`WS=$(visionset init ./robots)` es exactamente la ruta - y
 es la *ruta* resuelta , el cual es la respuesta útil  cuándo  escribiste *`.`.

| | |
| --- | --- |
| *`PATH` | Dónde para  crearlo. *Defaults Al directorio laborable. Desaparecido o vacío es ambos bien; cualquier cosa más está rechazada, así que un *typo no puede girar un directorio de casa a un *workspace. |
| *`--name` | El *workspace  nombre. *Defaults Al directorio  propio. |

Creando un dónde un *workspace ya sienta está rechazado demasiado - el remedio es para  utilizarlo, no para hacer un
segundo. Ambas negativas son una  sentencia en salida 1.

Intencionadamente **no** plegado a *`visionset server`, el cual tendría que crear un *workspace cuándo el
directorio miraba vacío: aquello rompe "*`init` crea, *`open` nunca hace" y significa un *mistyped la ruta
silenciosamente acaece un nuevo vacío *workspace en vez de un error. Ve
[*workspaces.*md](workspaces.md#at-a-terminal).

## *`visionset server`

Inicios el servidor contra el resuelto *workspace, sirviendo el RESTO *API en la raíz y el compilado
*UI fardo en *`/app`; *`/` redirige a la aplicación.

```
$ visionset server
VisionSet 0.3.1
  workspace   /home/you/datasets/robots
  UI and API  http://127.0.0.1:8000/
  browser     signed in automatically
  API clients visionset token create --name <name>
Press Ctrl+C to stop.
```

| Bandera | *Default | |
| --- | --- | --- |
| *`--host` | *`127.0.0.1` | *Loopback, no *`0.0.0.0`. *VisionSet Es local-primer y *tokens es *minted a mano, así que un *default que expuesto un recientemente creado - y por tanto *un-*tokened - *workspace a la red local sería una decisión  nadie hizo. Ensanchando  se queda seguro: un navegador está firmado en automáticamente sólo cuándo  es *en esta máquina*, así que un *LAN el cliente todavía necesita un *token. Ve [*auth.*md](auth.md#the-browser-session). |
| *`--port` | *`8000` | Partidos *`docker/compose.yaml`. |
| *`--reload` | Fuera | Desarrollo. Retoma cuándo el instalado *`visionset` cambios de envase - **no** el directorio laborable, el cual es *uvicorn  propio *default y cuál aquí aguanta *`node_modules/`, *`.venv/`, y a menudo el *workspace él. |
| *`--workspace` | Ve encima | |

**El *workspace está resuelto una vez, aquí, y entonces declaró.** *`create_app()` Toma ningún parámetro y
*`--reload` carreras la aplicación en un proceso de trabajador separado, así que la respuesta logra el servidor como
*`VISIONSET_WORKSPACE` - cuál significa esta orden aplica el lleno precedenciadecuatro ramas, incluyendo
el paseo ascendente, y el servidor  propio *resolver entonces parones en rama 2 y no puede discrepar.

**El *workspace está abierto y cerrado antes de *uvicorn inicios.** No un control pero un real abierto:  corre
la migración, así que un *workspace detrás del formato actual está traído adelante en un terminal que puede
imprimir uno sentencia y salida 1, más que dentro de la primera petición de HTTP como 500 con un incidente
*id. Aquello es también lo que las marcas "que pierden *workspace productos un error claro, no un *stack el rastro" cierto.

**El puerto está comprobado antes de *uvicorn inicios.** Un portuario aquello está tomado, o una alocución esta máquina
no puede atar, es una frase y salida 1 - *`Error: port 8000 on 127.0.0.1 is already in use; pass
--port.` - imprimido antes de la pancarta. Dejando el fallado ata a *uvicorn acabado el proceso con
*SIGSEGV (salida 139) en *CPython 3.14.4, cualesquier extras estuvieron instalados. El control libera el puerto
antes de *uvicorn lo ata, así que un proceso que toma el puerto en entre quieto logra *uvicorn  error
propio.

***Ctrl+C es limpio.** *uvicorn Posee la señal, y la aplicación  *lifespan parones el *ingest trabajador
antes de cerrar el *workspace - un corrido todavía en el vuelo aguanta la tienda, así que los asuntos de orden.

Ningún navegador está abierto. Aquello es la cosa incorrecta  en un *headless caja o sobre *SSH, el cual es la mayoría  de donde
un *dataset carreras de herramienta.

### El fardo, y cuándo  hay ninguno

Los barcos de aplicación compilados dentro de la rueda como dato de envase (*`src/visionset/_static/`), tan *`pip install
visionset` necesidades ninguna segunda descarga. Una fuente *checkout, o *`pip install git+...`, tiene ninguna aplicación: el
fardo es un artefacto de complexión , hecho por *`bash scripts/build_dist.sh` (o *`pnpm -r build && pnpm
bundle:static` en un *checkout te corrido en sitio). Sin él el servidor registros e inicios quietos una
línea que dice la aplicación no es *bundled; *`/` y *`/app/` respuesta una 404 página que dice igual y puntos
en *`/docs`, y el *API y *`/health` obra normalmente. Ve
[*api.*md](api.md#where-the-ui-lives).

Por qué *`/app` más que *`/`: el *API ya posee la raíz, así que una aplicación servida de *`/` nunca podría
alegar *`/projects/abc` como uno de sus rutas de cliente propias. Ve
[*api.*md](api.md#where-the-ui-lives).

## Las órdenes de flujo

Uno manda, uno *SDK llamada, con el *rationale en el tema *doc más que aquí.

### *`visionset project`

*`create NAME [--description TEXT]` → *`ProjectService.create`, El cual escribe el proyecto y su un
*dataset en una transacción sola. *`list` → *`ProjectService.list`. *`update PROJECT [--name NAME]
[--description TEXT]` → *`ProjectService.update`: Un nombre nuevo rebautiza el *dataset con él y mantiene
el *id, un nombre otros controles de proyecto (ignorando caso) o un espacio uno está rechazado con nada
cambió, y una descripción vacía lo aclara. Al menos uno del dos está requerido (salida 2).
*`delete PROJECT [--yes]` → *`ProjectService.delete`:  Imprime qué va (*schema versiones,
fuentes, ventajas, anotaciones, lotes, trabajos, *preprocessing recetas, *schema borradores, importaciones de vídeo,
pistas y ocurrencias de marco, el *dataset con su afiliación y registro de cambio, y cada emisión,
publicó unos incluidos; bytes de imagen almacenada están compartidos por contentar *hash y está mantenido) y pide
a no ser que *`--yes`. Un declinado puntual, o uno nadie puede contestar porque *stdin no es una terminal,
residuos con *`CONFIRMATION_REQUIRED` en salida 1 y elimina nada. *`--json` Huellas
*`{"deleted": project}`.

*`show PROJECT` → *`ProjectService.get` Y *`preview`, el proyecto *`GET /projects/{id}` regresos.
*`dataset PROJECT` Huellas el proyecto  un *dataset, el *id RESTO  *`/projects/{id}/dataset` turnos un
proyecto a. *`stats PROJECT` → *`ProjectService.stats`: Todo *ingested, cualquier cosa su lote y
si o no  estuvo promovido, así que  discrepa por diseño con *`dataset stats`, el cual cuenta el
tronco comisariado. *`progress PROJECT` → *`JobService.project_progress`: Las ventajas en cada estado
de anotación a través de cada lote, con cada presente estatal y ceros para un proyecto sin lotes. Todo
cuatro toma el nombre o *id *positionally y huella, bajo *`--json`, el RESTO de documento publica.

Todo río abajo toma *`--project` / *`-p`, el cual acepta **un nombre o un *id**. Un caso de
partidos del nombre-*insensitively, la manera el índice único compara. Ve
[proyectos.*md](projects.md#at-a-terminal).

### *`visionset schema`

*`apply FILE --project P [--allow-destructive]` → *`SchemaService.create_version`. La lima es *JSON
y es **el mismo documento** *`POST /projects/{id}/schema/versions` toma, con una lenidad: una lima
que todavía deletrea la forma de una clase como el viejo singular *`"geometry": "bbox"` está leído como *`"geometries": ["bbox"]`,
donde el RESTO rechaza el tono viejo por nombre. *`list --project P` →
*`SchemaService.list_versions`; El último un es activo. *`show --project P [--version N]` →
*`SchemaService.get_active`, o *`get` con *`--version`: una versión en lleno. *`compare FROM TO
--project P` → *`SchemaService.compare`, el clasificado *diff RESTO  *`/compare` regresos; los asuntos
de orden, y una versión en contra él es un vacío, no-destructivo *diff. *`preview FILE --project P` →
*`SchemaService.preview`: Lee la misma lima *`apply` toma y dice si aplicándolo sería
destructivo y si  sería rechazado para *orphaning anotaciones, escritura nada. *`blocking-assets FILE --project P [--limit N] [--offset N]` →
*`SchemaService.blocking_assets`: Lee el mismo *JSON documento como *propuesta* y lista los marcos
cuyas anotaciones él  huérfano - el remedio detrás de *`apply` es no-*override negativa. *`--json`
Huellas la página de RESTO, *`{items, total}`, con *`total` cada marco bloqueador; el orden es estable, tan
*`--offset` páginas sin incidentes.

Las versiones son 1..*N Y ninguno de ellos cambios, tan *`apply` siempre *añade* uno. Un cambio que saca o
angosta algo está rechazado hasta *`--allow-destructive`; uno aquello  el huérfano que existe las anotaciones
tiene no *override en absoluto. Ve [*schemas.*md](schemas.md#at-a-terminal). *`--description TEXT` Es la
versión es comete mensaje, almacenó una vez y nunca editable, y *`--provenance` toma el mismo dos RESTO
de palabras y *MCP acepta, *defaulting a *`curated`; él puertas nada.

*`draft show|set|clear|publish --project P [--kind curated|annotation]` Lograr el *schema versión un
proyecto es escritura quieta  - compartido, y revisión-estampado más que poseído, porque el *workspace tiene
ninguna identidad para poseer uno. *`--kind` *defaults A *`curated`; *`annotation` es el borrador el *annotator es
añadir-un-diálogo de clase acumula a. *`show` Huellas el borrador y, cuándo  hay ninguno, está rechazado con *`SCHEMA_DRAFT_NOT_FOUND` (salida 1) - las respuestas de RESTO del código con un 404 y *`get_schema_draft` regresos, porque "nada empezó" es una respuesta escrita en cada superficie, no un éxito con un ente vacío; *`set FILE
[--note TEXT] [--revision N]` lo escribe entero del mismo *JSON forma *`apply` lee, exceptúa que una
clase aquí puede ser incompleta - un nombre de espacio o ninguna geometría sobrevive, y publicando es donde aquello está
rechazado; *`clear` lo echa fuera, y aclarando un aquello no es  no hay un error - *`--json` huellas
*`{"cleared": true|false}` para decir cuál pasó, como *`clear_schema_draft` , y una negativa (un proyecto desconocido) lleva su código.

*`set --based-on V` Récords el *schema versión el borrador estuvo sembrado de, el cual es qué deja un lector
ve el borrador es detrás de la versión activa. A diferencia de las clases y la nota, un omitido *`--based-on`
**mantiene** el valor almacenado, así que un reescribir aquello no lo menciona no puede borrar aquella señal;
*`--clear-based-on` récords que el borrador estuvo sembrado de ninguno. Resto y *MCP *`set_schema_draft`
tratar un omitió *`based_on` la misma manera.

***`publish` Requiere *`--revision`**, como RESTO y *MCP hacer: editorial está nombrado, no asumido. Una
revisión el borrador ha movido el pasado está rechazado y nada está publicado - alguien escribió el borrador
después de que  lo leíste, así que leído lo otra vez con *`show` y decidir si todavía quieres publicar qué es
allí. *`set` Sin *`--revision` **crea**, y está *rechazado* contra un borrador que ya existe -
una visita que nunca leído una revisión no puede ser confiada en a *overwrite texto no ha visto, y el
borrador tiene ningún dueño para pedir en cambio.

*`SchemaDraftService.publish` Llamadas *`create_version` exactamente tan *`apply` , así que cada negativa *`apply`
puede dar, *`draft publish` puede dar demasiado, con el mismo *`--allow-destructive` y la misma negativa
huérfana sin *override. Una negativa es su propio: una clase en el borrador que nunca acabado - un nombre
de espacio, ninguna geometría, un seleccionar sin opciones - está rechazado allí, nombrado por su #puesto. Ve
[*schemas.*md](schemas.md#drafts).

### *`visionset ingest`

*`DIRECTORY --project P [--batch-name NAME]` - **El manda aquello es dos *SDK llamadas**:
*`SourceService.register_images` entonces *`IngestService.ingest`. La inscripción es idempotente, tan
*re-corriendo los mismos registros de línea una vez; el contenido que dirige lo significa también crea ninguna ventaja
 creó antes, el cual es el remedio  para una carrera interrumpida. El lote *id va a *stdout. Un corrido
aquello encuentra nada nuevo crea **ningún lote** a no ser que *`--batch-name` pide uno, y un corrido aquello
lee nada nunca crea uno: *stdout es entonces vacío, *stderr dice tan, *`--json` lleva
*`"batch_id": null`, y *`--start` tiene nada para empezar y dice que también.

*`--batch-id ID` Añade el corrido a un borrador de existir lote del proyecto, el cual es cómo una segunda
fuente une el el lote de primer un;  excluye *`--batch-name` (dando ambos es un error de uso, salida
2; el *kernel residuos él también, y el RESTO contesta 422 *`VALIDATION_ERROR`), y un lote de otro proyecto, un
desconocido uno o uno pasado *`draft` está rechazado antes de que cualquier cosa está leída. *`--source-name NAME` Llamadas la
fuente que en vez de su carpeta o nombre de lima.

*`--group-label NAME` Declara la carrera un grupo de captura: cada ventaja  crea lleva la
#sello, así que una emisión partida con *`--group-by group_label` les mantiene en uno pliega. Una ventaja el
proyecto ya aguantado mantiene la #sello  llegó con, ninguno incluido; *stderr cuenta aquellos, y
*`--json` lleva *`group_label` y *`kept_other_label`. Una #sello de espacio sale 1 con
*`INVALID_NAME`. Ve [fuentes.*md](sources.md#declaring-a-capture-group).

*`--point-clouds FRAME` Lee el directorio como *PCD y escáners de CHAPA en cambio, a través de
*`SourceService.register_point_clouds`, cada escáner un punto-ventaja de nube; *`FRAME` es la convención
axial  están escritos en, *`lidar_flu`, *`camera_rdf` o *`lidar_rfu` (ve
[fuentes.*md](sources.md#point-cloud-directories-and-their-frame)).

Cada entrada del directorio que no acaeció una ventaja está informada en *stderr, y en
*`failures` bajo *`--json`, con un *`kind`: *`unsupported` (no una imagen, un vídeo incluido - su
razón dice a *ingest el clip por él), *`corrupt` (una imagen cuyos bytes no descodificarán),
*`unreadable` (el sistema operativo no abriría él) o *`skipped` (un subdirectorio, un enlace
roto u otra entrada que no es una lima regular). La carrera lleva en pasado cada cual uno.
*`deduplicated` Cuentas un repetir de una lima ya leída en el mismo corrido así como contenta el
proyecto aguantado antes de que.

Un directorio *behaves tan encima. Una **lima de vídeo regular** está descodificada con el sistema *FFmpeg 6.1 o
más nuevo en cambio, a través del mismo vídeo-sesión de importación los usos de navegador:

```bash
visionset ingest ./drive.mp4 -p road-signs --fps 2 --start-seconds 10 --end-seconds 70 --scale 50
```

*`--fps` (Marcos por segundo, *default 1.0), *`--start-seconds`, *`--end-seconds` (la ventana; el fin
*defaults al fin del clip), *`--range START:END` (*repeatable, segundos, a medias-abiertos, cualquier fin abierto;
junto a *`--fps`), *`--range START:END@N` o *`--count N` (cuentas de muestra exacta; ningún *`--fps`) y *`--scale` (porcentaje, 1-100, *default 100) aplica a un clip sólo, junto a
*`--batch-name`, *`--group-label`, *`--start` y *`--json`. *`--start` Es la bandera que aprueba y
empieza el lote, el cual es por qué la ventana está deletreado fuera. *`--range` Excluye la ventana, *`--count`
excluye *`--range` y *`--fps`, y *`@N` es en cada gama o ninguno; las reglas son en
[Varias gamas, o exactos *counts](ingest.md#several-ranges-or-exact-counts). *Stderr Lleva la cuenta de marco, el lote
y la complexión descodificadora; *stdout lleva el lote *id sólo. *`--json` Huellas *`import_id`, *`source_id`,
*`batch_id`, *`frame_count`, *`materializer`, *`cancelled` y *`overlap`. Cuándo los marcos de acciones del clip
con una fuente de secuencia más temprana, *stderr también nombra las fuentes y puntos en *`release split-preview`;
ve [Compartido enmarca con más temprano *sources](ingest.md#shared-frames-with-earlier-sources). *Ctrl-#C parones en el marco próximo, aborta
la importación y sale 1 con *`Cancelled: ...`; un segundo *Ctrl-C interrumpe inmediatamente. Un *URL u ortografía
de protocolo (*`http:`, *`pipe:`, *`concat:`, *`file:`) o un *FIFO o el aparato es un error de uso  (salida 2). Sin
*FFmpeg el *ingest está rechazado con *`VIDEO_DECODER_UNAVAILABLE` y el mensaje dice cómo para
instalarlo. Un vídeo dentro de un directorio es todavía no descodificado. Ve
[Servidor-vídeo de lado *ingest](ingest.md#server-side-video-ingest).

La carrera es **síncrona**, y  hay no *`--resume`: encuestando necesidades un segundo proceso, el cual es
lo que  *`visionset server` y *`GET /ingest-jobs/{id}` es para. *Ctrl-C en una carpeta *ingest récords el
trabajo *`failed` y sale 1, y un más lejano *Ctrl-C está aguantado fuera hasta que aquello está escrito, así que una carrera
interrumpida nunca es dejada en *`running`; corrido la línea otra vez, o *resume la fila encima RESTO.

*`--json` Para una carpeta imprime un documento, igual uno el *MCP *`ingest` respuestas de herramienta
(*`visionset.wire.ingest_outcome`): *`source`, *`ingest_job_id`, *`state`, *`batch_id`, *`batch_name`,
*`processed`, *`total`, *`created`, *`deduplicated`, *`group_label`, *`kept_other_label`, *`failed` y
*`failures`.  Reemplaza el más temprano *`job_id` tono con *`ingest_job_id` y añade la fila de carrera
*`state`, *`batch_name`, *`processed` y *`total`. *`--fps` Tiene que ser positivo, *`--start-seconds` cero
o más, *`--end-seconds` positivo y *`--scale` 1-100, el *bounds RESTO y *MCP aplica; un valor
exterior les es un error de uso (salida 2).

### *`visionset import`

*`FORMAT PATH --project P [--consent-lossy KIND]... [--dry-run]` - Un externo *dataset con #sello
en, uno **lote** aprobado fuera: las imágenes (o escáners) es *ingested por contenido, el *dataset  las clases acaecen
*schema versión 1 cuándo el proyecto tiene ninguno, y cada #sello está escrita con *`import` *provenance.
Nada está completado o promovió. *`FORMAT` Es un *importer  nombre (*`ultralytics`, *`yolov5-yaml`,
*`darknet`, *`yolo-obb`, *`dota`, *`icdar2015`, *`coco`, *`coco-panoptic`, *`segmentation-png`, *`depth-tiff`, *`kitti-depth`, *`voc`, *`labelme`, *`createml`, *`open-images`, *`tfrecord`, *`classification`, *`classification-dir`, *`openlane-2d`, *`kitti`, *`mot`, *`cvat-images`, *`cvat-video`, *`nuscenes`); un desconocido uno está rechazado con el
*importable los formatos listaron. Ve [importación.*md](import.md).

Un cometer aquello caería cualquier cosa está rechazada con *`IMPORT_NOT_CONSENTED` a no ser que cada clase de pérdida
está nombrada por un *`--consent-lossy` (*`class`, *`geometry`, *`label`, *`image`, *`scan` o *`attribute`); debajo
*`--json` la negativa  *`detail.losses` es el informe. *`--dry-run` Toma las mismas riñas, escribe
nada, imprime el informe como columnas (*`KIND SUBJECT COUNT REASON`, el plan bajo *`--json`) y
sale **1** cuándo la misma orden sin él sería rechazada, en *`export --check`  precedente.
El lote *id va a *stdout; un *re-correr aquello encuentra nada nuevo crea ningún lote e imprime ninguno.

### *`visionset calibration`

*`show`, *`set FILE` y *`clear`, cada cual con *`--project P` y exactamente uno de *`--source` y
*`--asset` - el cámara detrás de una fuente, o una ventaja  propio *override (ve
[fuentes.*md](sources.md#camera-calibration)). *`FILE` Es la calibración como *JSON, la forma
*`show --json` huellas bajo *`calibration` para una fuente y *`override` para una ventaja; uno aquello
no *parse es un error de uso (salida 2). *`set` Reemplaza entero, y poniendo la calibración idéntica
otra vez cambia nada. Una calibración medida en una medida otro
que una ventaja  aplicaría a - incluyendo la fuente es, cuándo *`clear --asset` caería atrás a
él - está rechazado con *`CALIBRATION_RESOLUTION_MISMATCH`, y aclarando
un que 3#D #sello todavía resuelven a, o reemplazando él con un diferente un, con
*`CALIBRATION_IN_USE` - para una ventaja, el en efecto, así que un primer *override otro que la
calibración de fuente  hereda está rechazado también, como es *`clear --asset` a un diferente un.

### *`visionset depth`

El mapa de profundidad una ventaja de imagen lleva: *z-profundidad en metros en la verja de píxel propio de la ventaja, con
píxelesnofinitos que significan ninguna medida (ve
[el *decision](architecture/decisions/a-depth-map-is-a-per-asset-raster-not-an-annotation.md)).
*`set FILE` Lee *VSDEPTH1 bytes (qué *`export` escribe), un 32-mordió imagen de flotador como un flotador *TIFF
en metros, o un 16-mordió imagen de entero como un *PNG de cuentas, el cual necesita *`--scale` (metros por
cuenta) y *`--invalid-value` (la cuenta que significa ninguna medida); cualquier bandera en metros está rechazada.
*`--convention ray` Dice los valores son distancias  a lo largo del rayo de cada píxel, convertido a *z-profundidad
con la calibración de la ventaja, su propio o su fuente es, y rechazado con *`CALIBRATION_MISSING`
sin uno. Cada conversión está imprimida, y listado bajo *`losses` con *`--json`. El cero o una
distancia negativa es *`DEPTH_MAP_INVALID`, un mapa de otra medida que la ventaja
*`DEPTH_RESOLUTION_MISMATCH`, un escáner *`DEPTH_NOT_APPLICABLE`. *`set` Reemplaza cualquier mapa la ventaja
llevada y lo graba *`imported`, o *`measured` con *`--measured`; *`show` huellas el origen.
*`estimate CONNECTION` Récords el mapa del modelo *`estimated`, y sobre un mapa medido o importado está
rechazado con *`DEPTH_WOULD_REPLACE_SUPPLIED` a no ser que *`--replace-supplied` está pasado. *`clear` Saca
un mapa, y aclarando ninguno no es un error. *`export OUTPUT` Nunca *overwrites una lima. Una emisión
publicada mantiene el mapa  congeló cualquier manera; *`release publish --exclude-estimated-depth` hojas
cada mapa estimado fuera de la emisión.

### *`visionset embed`

El *SigLIP 2 vectores de las ventajas de un proyecto y confirmó regiones, almacenados junto a la ventaja (ve
[el *decision](architecture/decisions/dataset-embeddings-are-server-side-vectors-keyed-by-content.md)).
*`run` Toma *`--batch ID` o uno o más *`--asset ID`, no ambos. Él *embeds las 2#D regiones del
confirmó ventajas entre ellos (*`--regions`, el *default), y con *`--assets` cada cual imagen entera también.
Sólo la confirmación de una persona hace una región elegible; una región sin los píxeles a cosecha es informó
*`excluded` con *`no_pixels`, y una ventaja nadie confirmó contribuye ninguna región. Un vector ya
almacenado bajo el mismo contenido, modelo y regla de región es *`reused`; la salida es las cuentas , y
con *`--json` la identidad de modelo y un resultado por @subject. *`--context-margin`, *`--min-side`,
*`--no-square` y *`--mask-outside` puesto la regla de región, el cual es parte  del tono de cada región.
*`--device` Es *`cpu` por *default; *`--model` acepta sólo el comisariado *`google/siglip2-base-patch16-224`.
Los pesos están leídos del locales *Hugging Cara *cache sólo: un *SigLIP conexión de inferencia tiene que
existir primero, y *`visionset inference download CONNECTION` *fetches el punto de asistencia. Sin el
*cached limas la orden está rechazada como no poner arriba y nada está almacenado.
*`list` Huellas cada vector una ventaja lleva tan *`current` o *`stale` bajo el modelo y regla de región
dada, las mismas banderas como *`run`; un *stale estancias de vector almacenaron. Las órdenes imprimen #ninguno valores de vector.
*`search` → *`VectorIndexService.search`: El *dataset  las imágenes más cercanas una ventaja (*`--asset`), o las
regiones más cercanas la región de una anotación (*`--annotation`), por el vector almacenado actual del tema
bajo el modelo comisariado; para una ventaja o anotación no corre ningún modelo y lee ningún peso, y
 cambia nada. *`--release TAG`
Búsquedas las imágenes de una emisión (la ventaja busca única), *`--class`, *`--geometry` y *`--split` angostar los
candidatos antes de *ranking, y *`--include-self` mantiene el tema.  Imprime cada golpe  *cosine marcador,
ventaja, anotación y ocurrencia, y un cursor próximo mientras  hay más (ve
[semejanza *search](quality.md#similarity-search)). *`--text "two red cars"` Búsquedas por una descripción
inglesa en cambio: el comisariado *SigLIP 2 torre de texto lo codifica una vez, al espacio de los vectores
de imagen almacenados, y nunca es almacenó; *`--regions` vectores de región de las filas en vez de imágenes enteras. Un
Espacio o textoencimalargo, o uno con un control o carácter invisible, sale 1 con
*`TEXT_QUERY_INVALID`; pesos no en el *cache salida 1 con *`INFERENCE_CONNECTION_NOT_SET_UP` (ve
[texto *search](quality.md#text-search)).
*`near-duplicates` → *`QualityService.assess_near_duplicates`: Las imágenes del tronco compartiendo un
contenido digiere, y grupos de imágenes (o, con *`--regions`, regiones) de quién corriente almacenó los vectores
bajo el modelo comisariado son al menos *`--threshold` en *cosine par por par, con los pares a través de
grupos como puentes. *`--release TAG` Compara las imágenes de una emisión. No corre ningún modelo y elimina o
mueve nada (ve [cercano *duplicates](quality.md#near-duplicates)).

### *`visionset source` Y *`visionset asset`

Leído-único, y dirigido con el proyecto primero: *`source list PROJECT`, *`source show PROJECT
SOURCE`, *`asset list PROJECT`, *`asset show PROJECT ASSET`, *`asset batches PROJECT ASSET` y *`asset releases PROJECT ASSET`. Un
proyecto es un nombre  o un *id; una fuente o la ventaja es un *UUID, y uno aquello pertenece a otro proyecto
es *`SOURCE_NOT_FOUND` o *`ASSET_NOT_FOUND`, nunca una respuesta vacía. Una fuente  *`kind` dice su
modalidad. *`asset list` Toma *`--source ID`, *`--limit` y *`--offset`, en el orden de RESTO (más nuevo
*ingest primero, establo dentro de una carrera); *`--json` es la página o documentar el regreso de rutas del RESTO, y
*`asset batches` y *`asset releases` respuesta una página vacía para una ventaja en ningún lote o emisión.

*`asset content`, *`asset thumbnail` y *`asset points` escribir bytes y **requerir *`--output PATH`**.
Ellos corriente el almacenó bytes en *chunks, reemplazar la lima *atomically, y nunca cambiar una
coordenada: *`content` es la ventaja como *ingested, *`thumbnail` el *cached *JPEG (un desaparecido uno es
*`THUMBNAIL_NOT_CACHED`; *`backfill-thumbnails` llena él), y *`points` el *VSPC *buffer
*`GET .../points` regresos, adelgazados a *`--max-points`. *`--output -` Escribe a *stdout para una pipa y
está rechazado en un terminal o junto a *`--json`. Con *`--json` el resultado es *`{path, bytes,
media_type, ...}`.

### *`visionset batch`

*`list --project P`, *`assets BATCH [--job JOB] [--progress STATE]...`, entonces el-paseo de manera
*`approve [--jobs-of N]` → *`start` → *`complete`, entonces *`promote`. Cada mapas al *`BatchService` método del mismo nombre, excepto *`promote`, el cual es
*`DatasetService.promote` -  toma un *lote* *id y deriva el *dataset, el cual es por qué él vive aquí.

**Dos de los pasos del paseo llevan el próximos uno como bandera.** *`approve --start` Aprueba y entonces
inicios; *`complete --promote` completa y entonces promueve; *`ingest --start` *ingests, aprueba como un
trabajo, e inicios. Cada cual es las dos órdenes   nombra, hizo uno tras otro, y nada nuevo
en el *kernel: *`start` requiere sólo *`approved`, y *`promote` sólo *`completed`, así que el segundo
paso es legal exactamente cuándo el primero tuvo éxito. El primer paso comete antes del segundo está
intentado, y una negativa en las segundas huellas la línea del primer paso, entonces la negativa como la
ordendepaso solo lo imprimiría, entonces una línea que nombra qué paso rechazado y el estatal el
lote es de hecho en - *`The approve step refused; batch … is draft.` - tan nada tiene que ser
adivinado del código de salida. La negativa más común es *`ingest --start` a un proyecto sin
*schema, el cual deja el borrador el *ingest hizo. Huellas de salida sencilla tanto resultados; *`--json`
huellas el lote documenta el paseo acabó encima, excepto *`complete --promote --json`, el cual imprime
*`{"batch": …, "promoted": …}` - el lote cerrado junto a la página de ventajas que introdujo el
*dataset. *Stdout Estancias el lote *id sólo en cada forma compuesta, tan *`BATCH=$(visionset ingest
./incoming --project P --start)` manos la orden próxima un lote abierto.

*`pre-label BATCH_ID CONNECTION [--minimum-confidence FLOAT] [--replace-model-labels] [--geometry
SHAPE]... [--label-policy POLICY]` Bloques y llama *`visionset.inference.pre_label` *inline porque una terminal no tiene ningún
expedidor, una vez por trabajo abierto del lote: una carrera es encima un trabajo  ventajas, así que la orden de lote
es un bucle , cada trabajo anunciado por *id en *stderr e informado en su línea propia, con el total
*`annotations_written` en *stdout. Un lote cuyo cada trabajo está acabado dice tan y escribe *`0`.
Antes de primer pase de delantero del primer trabajo  nombra las clases  está a punto de pide, la forma
o formas qué  encuentra aterrizará tan, y cada clase del clavó *schema  está dejando fuera con
la razón - una clase el puntual omite etiqueta nada, y después  hay sólo el silencio para
explicar. *`--label-policy` (*`multi_label`, el *default, o *`single_label`) y el piso un corrido que sólo
clasifica aplica cuándo *`--minimum-confidence` queda fuera es en
[*batches](batches.md#pre-labeling). *`--class-minimum-confidence CLASS=FLOOR` (*repeatable, encima todo
tres *`pre-label` órdenes y *`inference propose`) da uno *schema clase un piso de su propio; un piso es un corte  en un
*uncalibrated marcador, no una probabilidad, y acepta nada
([por *class](batches.md#confidence-floors-by-class)). *`--replace-model-labels` Ensancha el corrido a marcos un anteriores corridos *labeled y nadie ha
tocado desde entonces, *superseding aquellas #sello - exceptuar en una ventaja otro lote, abierto o completado, aguanta
*`annotated`, *`review_pending` o *`accepted`, o uno ya en el *dataset, de quién confirmó las #sello
nunca son reemplazadas - y el resumen entonces lee *`, replaced K earlier model label(s)`. Cualquier carrera añade
*`, passed over P frame(s) confirmed in another batch` cuándo él *skipped cualquiera. *`--geometry SHAPE`, repetido para varios, escribe sólo aquellos de las formas los productos
de modelo - un modelo que contesta una caja y un polígono para cada región escribe ambos a no ser que dichos
*otherwise - y una forma el modelo no produce está rechazado antes de que cualquier cosa corre; omitido, la
carrera escribe cada forma los productos de modelo. *`--task` Corre uno de las tareas las ofertas de modelo
(*`detect`, *`segment`, *`classify`, ...) Y *`--prompt` dice cómo el *schema está pedido: *`text_detect`
envía nombres de clase como palabras, *`class_list` les nombra del modelo está cerrado lista de clase , y
*`unprompted` pide nada. Omitido, la carrera pide tan siempre tiene. Una tarea o apuntar el modelo hace
No ofrecer está rechazado antes de unas cargas de modelo, y *`inference plan` con las mismas opciones imprime
el plan la carrera utilizará. *`inference plan` También respuestas para un borrador o lote aprobado, así que un
lote puede ser comprobado antes de que aprobación; el plan de un borrador es provisional, utiliza el activo *schema
versión y dice tan en *stderr (*`schema_pinned: false` bajo *`--json`) - ver
[lotes.*md](batches.md#pre-labeling). El progreso y el resumen están escritos a *stderr; normal
*stdout contiene *`annotations_written`.

***`--json` En cualquier del tres *pre-órdenes de #sello imprime uno informa documento**, y lo imprime
incluso cuándo nada corrió: *`{"items": [...], "counts": {...}, "annotations_written": N, "stopped": bool}`.
Cada elemento lleva *`batch_id`, *`batch_name`, *`job_id`, *`status` (*`completed`, *`joined`, *`failed`,
*`cancelled` o *`skipped`), *`joined`, *`run_id`, *`error` (*`code` y *`message`, o *`null`) y
*`outcome` (los contadores, incluyendo *`regions_discarded` para *unmappable #sello de modelo y las regiones en una
forma dejaron fuera, y *`regions_out_of_bounds` para *mapped regiones sin *overlap con una ventaja
medida; *`null` para un trabajo nunca corrido). Cada resultado también lleva *`statistics` (por clase: *`annotations`, *`geometries` y un *`confidence`
resumen con *`known`, *`unknown`, *`minimum`, *`maximum`, *`mean`; *`null` para una carrera grabada antes de
las estadísticas existidas), y el informe añade un por-proyectar *`statistics` lista, una entrada por *`project_id`
con las clases *summed sobre sus trabajos, y *`statistics_unavailable`, los trabajos que grabó ninguno.
Sin *`--json` un por-mesa de clase y una línea de confianza están escritas a *stderr después del resumen.
La confianza es el modelo   marcador propio, no calibrado, y ausente para algunos modelos. El progreso es un
solo actualizando línea en un terminal y *throttled el hito tacha *otherwise, siempre en *stderr y
nunca en *stdout. *`counts` Cuentas los estados, y una lancha sin trabajo abierto es
*`items: []` con cada cuenta *`0`. Un trabajo que **falla** es una línea en el informe, no una excepción:
el informe es todavía imprimido, los trabajos más tardíos leen *`skipped`, los trabajos antes de que  mantiene qué
 introdujeron, y la orden entonces sale *`1` con el mensaje del fallo en *stderr. Sin *`--json`
las mismas líneas van a *stderr y el totales a *stdout, exceptúa después de un fallo, cuándo *stdout las estancias vacías.

La orden pide la misma manera una carrera viva del trabajo estuvo pedida o  está rechazado: un trabajo que ya
tiene una carrera viva (del navegador, el *API, un agente u otro terminal) está **unido** cuándo la
petición es equivalente, esperando a él e informando el elemento *`joined`, y rechazado
*`PRE_LABEL_RUN_CONFLICT` *otherwise, antes de que cualquier cosa corre
([el *rule](architecture/backend/jobs.md#one-live-pre-label-run-per-job)).
Un *inline la carrera es una fila  también, su *`worker` nombrando este proceso.

*`project pre-label PROJECT CONNECTION [--batch BATCH_ID]... [--minimum-confidence FLOAT]
[--geometry SHAPE]...` Es igual atropellar cada lote del proyecto que es abierto para
anotación - o exactamente el *`--batch` *ids dado - uno tras otro y, dentro cada cual, uno trabajo
abierto después de que otro; cada lote está anunciado e informado por nombre en *stderr, con el total
*`annotations_written` en *stdout, y *`--geometry` aplica a todo de ellos. La selección está rechazada
totalidad  antes del primer pase de delantero: un lote fuera del proyecto, un lote nombrado que no es abrir,
un proyecto sin lote abierto, o un alfiler sin clase una forma la carrera escribe puede ser escrito como (el
mensaje nombra el lote), o una carrera viva de cualquier trabajo seleccionado pidió de manera diferente. *`--json` Huellas
el informe descrito bajo *`batch pre-label`.

*`list` Espectáculos, junto a la cuenta de ventaja de cada lote, cuántos las ventajas son *`PRE_LABELED` (un modelo es etiqueta
nadie ha juzgado), *`ANNOTATED` y *`SETTLED`, así que un *pre-el marcaje corrido que obrado es visible antes de que
cualquiera abre el lote. *`assets` Es *`BatchService.asset_page`: uno rema por ventaja con su *id,
progreso, trabajo, cuenta de anotación y si un *bulk la confirmación puesta su progreso
(*`BULK_CONFIRMED`), entonces una línea en *stderr contando el listó ventajas por progreso; *`--json` es los mismos
 elementos como *`GET /batches/{id}/assets`. *`--progress`, repetido para varios,
mantiene sólo aquellos estados y *`--job` sólo que las ventajas del trabajo, el cual es cómo un guión encuentra el *ids
*`job mark` necesidades después de un *pre-#sello - *`pre_labeled`, *`skipped` y *`review_pending` las ventajas no son
ofrecidas por *`job next`. Un borrador No tiene ningún trabajo, así que cualquier filtro empareja nada allí.

*`--jobs-of N` Es el *`BySize` partición; sin bandera el lote acaece un trabajo . Ve
[lotes.*md](batches.md#at-a-terminal).

*`create` Inicios un borrador ventajas escogidas encima de un proyecto (*`--asset`, repitió; ninguno da un borrador
vacío), y *`add-assets` / *`remove-assets` editar la afiliación de un borrador: todo o nada, un *id aquello no
es una ventaja del proyecto del lote rechaza la llamada entera con *`ASSET_NOT_FOUND`, y un lote pasado
*`draft` es *`BATCH_NOT_EDITABLE`. Sacando toma la ventaja fuera de aquel lote sólo;  se queda en el
proyecto, en cada otro lote y en el *blob tienda. *`show` Es el lote con su *schema alfiler,
cuentas de progreso y trabajos (*`--json` es el documento de lote más *`jobs`, tan *MCP  *`get_batch`).
*`repin` Movimientos el alfiler de un lote abierto al activo *schema versión: una versión de estrechamiento está rechazada
tan *`DESTRUCTIVE_SCHEMA_CHANGE` hasta *`--allow-destructive`, y uno aquello  huérfano las anotaciones de
este lote es *`SCHEMA_CHANGE_WOULD_ORPHAN`, el cual #ninguno impulsos de bandera.
*`delete` Saca el lote, sus trabajos y su progreso, y nada más: ventajas, anotaciones
y otra estancia de lotes.  Pide primero; *`--yes` *skips la cuestión para guiones, y sin terminales
de pedir encima  elimina nada. Un *`completed` el lote es *`BATCH_IMMUTABLE` con o sin *`--yes`.
*`--json` De *`delete` es *`{"deleted": <the batch as it was>}`. *`assets --sort`, *`--limit` y
*`--offset` es *`GET /batches/{id}/assets` es: orden almacenado por *default, *`confidence` marcador de
modelo más bajo primero, y un pasado de offset el fin es una página vacía  con el lleno *`total`.

### *`visionset job`

*`list --batch B`, *`show JOB`, *`assign JOB`, *`next JOB [-n N]`, *`progress JOB`, *`start JOB`, *`mark JOB ASSET --progress STATE`,
*`confirm-pre-labeled JOB [--min-confidence FLOAT]`, *`complete JOB`. Cada cual es uno  *`JobService` llamada.
*`mark --help` Listas los movimientos legales de cada estado, leído del *kernel  mesa.

*`show` Es el trabajo con el lote  estatal y clavado *schema versión y sus cuentas de progreso
(*`--json` es *MCP  *`get_job`). *`assign JOB --assignee NAME` Graba quién está obrándolo y
*`assign JOB --clear` saca el nombre;  es *`JobService.assign`, legal en cualquier estado, y exactamente uno de
las dos banderas está requerido.

*`confirm-pre-labeled` Mantiene las #sello de un modelo en cada *`pre_labeled` ventaja del trabajo en una
transacción, y ***skips reseña humana**: nadie mira en las ventajas. Cada movimientos a *`annotated`, nunca
*`accepted`; sus #sello mantienen *`provenance=model`, y *`batch assets` lo asoma *`BULK_CONFIRMED` hasta
su movimiento próximo. *`--min-confidence` Hojas *`pre_labeled` cualquier ventaja con un marcador de modelo abajo lo o un
*unscored #sello de modelo. Ve
[trabajos.*md](jobs.md#confirming-a-jobs-pre-labeled-frames-in-bulk).

*`pre-label JOB_ID CONNECTION [--minimum-confidence FLOAT] [--replace-model-labels] [--geometry
SHAPE]...` Es *`batch pre-label` está atropellado el el trabajo nombró, en las mismas opciones y el mismo
*inline ejecución, y  es lo que  aquellos bucles de orden. Un *`completed` el trabajo está rechazado más que
pasó que nombra encima un trabajo es una decisión para correrlo . Con *`--json`  imprime el mismo informe, con
un elemento.

*`cancel-pre-label JOB` Parones el *pre-el marcaje corrido en marcha en el trabajo, *whichever la superficie empezó
él - otro terminal, un agente, el navegador o el *API - a través de *`JobService.cancel_pre_label`. Un
*queued la carrera está anulada francamente y un corriendo una parones en una frontera de ventaja dentro sobre medio un segundo, así que el marco en
tierras de vuelo o los corros atrás enteros. Un trabajo sin carrera viva queda tan  es, y un trabajo desconocido es
*`JOB_NOT_FOUND`. *`--json` Huellas el trabajo, la forma *`complete --json` huellas, con
*`pre_label_run` asomando la carrera. *Ctrl-C en un corriendo *`pre-label` interrumpe la orden en cambio:
el marco en corros de vuelo atrás y la carrera lee *`failed`. Ve
[lotes.*md](batches.md#pre-labeling) Para qué cada superficie puede anular.

*`abandon-pre-label JOB --run RUN_ID --owner OWNER` Resuelve un corriendo *pre-el marcaje corre *`failed`
cuándo nadie puede asomar su proceso es vivo: *`pre_label_run.owner_liveness` en *`job list --json`
lee *`unknown` (otra máquina, o una sonda la #programa rechazada) o *`gone`. *`--run` Y
*`--owner` es que carrera  *`job_id` y *`owner`, exactamente tan leído. Un corrido que resuelto, una carrera
más nueva u otro dueño está rechazado *`PRE_LABEL_RUN_STALE`, y un dueño *provably corriendo aquí
*`PRE_LABEL_RUN_OWNER_ALIVE`; uso *`cancel-pre-label` para aquel un.  Imprime la carrera y su
dueño y pide primero. *`--yes` *skips La cuestión, y decreciente, o una sesión que no puede contestar,
rechaza *`CONFIRMATION_REQUIRED`.  Mata nada: los marcos la carrera estancia introducida
*`pre_labeled`, la fila lee *`failed` con *`PRE_LABEL_RUN_ABANDONED`, y el próximo *`pre-label`
*resumes qué es todavía *unlabeled. Tener que la carrera vieja todavía #estar yendo, su luego escribir está rechazado
y  para. Apoyado para uno *workspace encima una máquina; ve
[recuperación.*md](recovery.md#interrupted-work).

***`--progress annotated` Récords que alguien *labeled una ventaja y escribe ninguna #sello.** Las #sello provienen
 *`pre-label`, *`inference accept` o *`visionset annotation` abajo. Una emisión publicada de un
lote conducido sólo con estas órdenes informa *`annotation_count: 0`, y su manifestar dice tan. Ve
[trabajos.*md](jobs.md#at-a-terminal).

### *`visionset annotation`

*`list JOB_ID ASSET_ID` Huellas las anotaciones encima una ventaja de un trabajo; leído lo primero, porque
*`update` y *`delete` anotaciones de alocución por *id. *`add JOB_ID FILE` Y *`update JOB_ID FILE` leído un
*UTF-8 *JSON variedad de anotaciones de una lima, o de *stdin cuándo *`FILE` es *`-` (una terminal está
rechazada); *`NaN` y *`Infinity` está rechazado; los elementos son los
*MCP  *`add_annotations` y *`update_annotations` tomar (*`asset_id`, *`label_class`, *`geometry`,
*`attributes`, *`provenance`, *`model_ref`, *`confidence`, y en un modelo nuevo etiqueta un opcional
*`suggested_by` nombrando la conexión que lo sugirió, o *`suggested_in_browser` para un modelo corrido
en el navegador del cliente - ver
[anotaciones.*md](annotations.md#provenance-is-the-models-own-rule-not-the-services); Un elemento de actualización
está dirigido por *`id` y reemplaza la totalidad de anotación, excepto aquel *`provenance` el mosto igual el
almacenado uno y *`model_ref` y *`confidence` está mantenido de él - izquierdo fuera, o enviado igual, nunca
cambiado, y su récord de inferencia está mantenido también). *`delete JOB_ID ANNOTATION_ID...` Saca el *ids nombró.

Esta llamada igual *`AnnotationService` tan RESTO y *MCP, así que las reglas son el servicio  es: cada #sello
está juzgada contra el *schema versión el lote del trabajo clavado (la versión clavada vuelve tan
*`schema_version` en cada anotación), una #sello en una ventaja que era *skipped, entregado o aceptado
está rechazado como *`ASSET_NOT_WRITABLE`, un trabajo completado como *`JOB_FINISHED`, y un lote que no es
*`in_annotation` rechaza cada escribir. Aquellos son los tres  escribe puertas: estado de lote, progreso de ventaja
y estado de trabajo.

*`add` Es para una persona es o las #sello deliberadas propias de un agente. *Unattended Salida de modelo pertenece a
*`pre-label`, o a *`inference propose` entonces *`inference accept`, los cuales graban su propios *provenance
y estado de reseña. Sin *`--only`, *`inference accept` hojas fuera de las propuestas las listas de documento
en *`already_labeled`, dice cuántos encima *stderr, y almacena nada (salida 0) cuándo aquello es todo  de ellos;
*`--only` almacena uno en todo caso. Ve
[proponiendo antes de *writing](batches.md#proposing-before-writing).
La geometría es en los píxeles propios de la ventaja, nunca normalizados (metros, o el marco de la fuente, para las 3#D
formas). Cada orden es una transacción , todo o ninguno. Un *malformed *payload es un error de uso (salida
2) nombrando el elemento, por ejemplo *`1.geometry.bbox.width: Input should be greater than 0`; una negativa es salida  1, con el código y detalle
bajo *`--json`. *`--json` Huellas *`{items, total}`, o *`{deleted}` para *`delete`.

Dos diferencias de *MCP, tanto a propósito: un escribe no empieza un *`pending` trabajo (el escribir la puerta
acepta uno, y el CLI mantiene *`job start` explícito), tan  hay no *`job_started`; y *`delete`
pide ninguna confirmación, como el *kernel, RESTO y *MCP  que toma no una #sello fuera es el editar bucle,
y un lote que es ya no *`in_annotation` lo rechaza. *`delete` Saca sólo el *ids  está
dado;  hay no "cada anotación en una forma" de ventaja. La póliza para cada operación destructiva
es en [superficies.*md](surfaces.md#destructive-operations).

### *`visionset track`

Una pista sigue uno objeta a través de las ocurrencias de marco de un vídeo, imagen-secuencia o punto-nube-fuente de secuencia (ve
[anotaciones.*md](annotations.md#a-track-observes-annotations-an-annotation-knows-nothing-of-tracks)). *`occurrences` Y *`list` leído las ocurrencias
y las pistas de una fuente, *`occurrences --asset` las ocurrencias de una ventaja en cada fuente  sienta en (los bytes idénticos
importaron a dos secuencias son una ventaja  en ambos), *`show` uno sigue con sus observaciones en orden de #puesto, y *`status --batch B` cuentas
sus observaciones por el progreso su control de ventajas en aquel lote: *`OUTSIDE` es aquellos el lote
no aguanta, y *`SETTLED` es sí sólo cuándo la pista tiene una observación, el lote aguanta cada
un, y cada cual está resuelto. *`create` Huellas la pista nueva  *id; su clase tiene que ser una  el activo
*schema la versión declara.

Cada otra orden nombra el trabajo que obra con *`--job`, y pasa las puertas una anotación escribe
hace contra cada observación  toca - un trabajo que lleva sólo algunos de las ventajas de una pista no lo
pueden reestructurar. *`observe` Adosa una anotación ya dibujada en la ventaja de la ocurrencia, el cual
necesita una tela o un modelo, y rechaza un *`pre_labeled` ventaja con *`ASSET_NOT_JUDGED` hasta una
persona edita o lo confirma; *`start` crea una pista de la clase de la anotación en la fuente de la
ocurrencia y observa la anotación en una escribe, juzgando la clase contra el
lote está clavada versión, así que una negativa no deja ninguna pista detrás; *`unobserve` *detaches uno o varios (todo o ninguno) y mantiene las anotaciones; *`set-class`
reescribe la pista y cada anotación  observa en una transacción; *`merge` absorbe la
segunda pista al primero; *`split` movimientos la ocurrencia de corte y cada más tardío uno a una pista nueva
e imprime *`{kept, created}` con *`--json`. *`delete` Mantiene las anotaciones a no ser que
*`--with-annotations` está dado, y *`--json` huellas *`{track_id, annotations_deleted}`;  hay
ninguna bandera de confirmación, tan  hay ninguno para eliminar una anotación.

### *`visionset sequence`

*Keyframe Propagación: uno objeta llevado de #sello una persona confirmada (su *keyframes) a través de
una gama de un vídeo o secuencia de imagen, por un modelo que abre una sesión de secuencia (ve
[superficies.*md](surfaces.md#sequence-auto-labeling-on-the-cli-and-mcp)). Las órdenes llaman
*`visionset.inference.SequenceLabeling`, el RESTO de contrato y *MCP llamada, y su *`--json`
los documentos son las respuestas de RESTO .

*`propose` Nombres el trabajo que obra, la conexión, la fuente, la gama y cada semilla como
*`--seed OCCURRENCE_ID:ANNOTATION_ID`; *`--direction` está requerido y tiene no *default.  Corre
*inline, graba su corrido bajo el *id imprimido en *stderr (*`id` bajo *`--json`), los informes enmarca hechos
en *stderr, y escribe nada al *dataset. Una petición rechazada antes de correr salidas 1 con su
código y graba ninguna carrera. *`show` Lee una carrera empezada por cualquier superficie; *`cancel` parones un, *queued o
corriendo en otro proceso, a través del *queue  propio anula. *Ctrl-C durante *`propose` anula su
carrera propia; un segundo *Ctrl-C lo interrumpe, resuelve el corrido *`failed` y cae sus propuestas. Una
conexión que no puede correr aquí está rechazado antes de cualquier carrera está grabada. Una carrera anulada mantiene el contestado enmarca' propuestas, y
*`propose` entonces imprime la carrera y sale 1.

*`review` Y *`accept` tomar un *`propose` o *`show` *`--json` documento, o *`-` para *stdin, y las
propuestas en él sin cambios. *`review` Respuestas cada propuesta  *`pending`, *`accepted`, *`rejected` o
*`stale` estado y escribe nada; *`--rejected` *ids es el vuestro y nunca almacenó. *`accept` Tiendas
las propuestas del documento, o el *`--only` unos, como revisó #sello, todo o ninguno; uno ya
almacenó cuentas en *`already_accepted`. Tampoco está corrido por *`propose`. Una propuesta editada o un documento de
otro trabajo sale 1 con *`PROPOSAL_MISMATCH`, uno cuya semilla, alfiler, la conexión o el marco movieron desde entonces
con *`PROPOSAL_STALE`, y un *`--only` *id no en el documento sale 2.

### *`visionset dataset`

El *dataset es 1:1 con su proyecto, así que cada orden toma *`--project` donde el RESTO toma un *dataset
*id. *`quality` Está descrito con *`release quality` abajo. *`remove-asset ASSET_ID --project P` →
*`DatasetService.remove_asset`: Afiliación sólo, así que la ventaja, sus anotaciones, su almacenó bytes
y cada emisión que ya aguanta  es *untouched, y  hay no puntual porque nada está
destruido.  Sale 0 si o no la ventaja era una miembro  y dice qué; *`--json` huellas
*`{dataset_id, asset_id, removed}`. *Re-Promoviendo el lote pone la ventaja atrás. *`changes --project
P [--limit N] [--offset N]` → *`DatasetService.changes`, el anexar-el registro único más viejo primero, 100
entradas una página por *default y como máximo 1000; *`--json` huellas las mismas entradas
*`GET /datasets/{id}/changes` , con *`total` contando el registro entero. Ve
[*datasets.*md](datasets.md#which-surface-reaches-curation). *`show --project P` Huellas el *dataset
y *`stats --project P` cuentas lo que los controles de tronco, por clase, tan *`GET /datasets/{id}/stats` hace.
*`assets --project P [--limit N] [--offset N] [--name Q] [--label-class C]... [--release TAG]` →
*`DatasetService.asset_page`: El tronco en orden de ascenso, así que una página leída dos veces es la misma página,
cada miembro con su resumen de #sello, ascenso y etiquetas de emisión; *`total` cuentas el conjunto angostado y
un pasado de offset el fin es una página vacía . *`annotations ASSET_ID --project P` →
*`DatasetService.annotations_for`: El **promovió** #sello, nunca los borradores de un lote (aquellos son
*`annotation list`); una ventaja el *dataset no aguanta es *`ASSET_NOT_IN_DATASET`.
*`embeddings --project P [--context-margin F] [--min-side N] [--no-square] [--mask-outside]` →
*`QualityService.assess_embeddings`: Qué miembros llevan actuales, *stale o ningún vector bajo el
modelo comisariado y la regla de región nombraron, y por qué cada vector listado es *stale; lee ningún peso y
cambia nada (ve [calidad.*md](quality.md#embedding-evidence)).
*`image-signals --project P [--min-short-edge N] [--max-aspect-ratio X] [--min-sharpness X]
[--min-brightness X] [--max-brightness X] [--max-clipped-fraction X] [--min-contrast X]` →
*`QualityService.assess_image_signals`: Empaña, exposición y señales de resolución para cada imagen en el
tronco, cada cual uno *`info` y nunca un defecto (ve [calidad.*md](quality.md#image-signals)). Un umbral
omitido toma su *default; uno fuera de gama sale 1 con *`INVALID_IMAGE_SIGNAL_THRESHOLDS`.
*`outliers --project P [--kind asset|region] [--method lof|knn] [--k N] [--max-lof X]
[--max-knn-distance X] [--context-margin F] [--min-side N] [--no-square] [--mask-outside]` →
*`QualityService.assess_embedding_outliers`: El almacenó vectores de uno amable a diferencia de sus vecinos
bajo el modelo comisariado, cada bandera *`info` y nunca un defecto; *stale los vectores están contados y nunca
juzgados, y demasiado pocos o demasiada bandera de vectores nada y decir tan en el estado (ve
[calidad.*md](quality.md#embedding-outliers)). No corre ningún modelo. Un parámetro omitido toma su
*default; uno fuera de gama sale 1 con *`INVALID_OUTLIER_PARAMETERS`.
*`representativeness --project P [--kind asset|region] [--group-by none|label_class] [--k N] [--clusters N]
[--min-group-size N] [--coverage-radius X] [--seed N] [--context-margin F] [--min-side N]
[--no-square] [--mask-outside]` → *`QualityService.assess_embedding_representativeness`: Qué único
(distancia mala al *k vectores más cercanos) y qué representativos (*closeness al *medoid de un sembrados
*k-grupo de medios) el almacenó vectores de uno amable es, por grupo, con la medida de cada grupo, acción y
*medoid y la acción de vectores cubrió. Cada marcador es *`info` y nunca un defecto; *stale los vectores están
contados y nunca puntuados, los miembros sin un vector están contados como desaparecidos, y un grupo demasiado pequeño, o
más de 500 vectores, no es puntuado y dice tan en el estado (ve
[calidad.*md](quality.md#embedding-uniqueness-and-representativeness)). No corre ningún modelo. Un parámetro
omitido toma su *default; uno fuera de gama, o *`--group-by label_class` con *`--kind asset`, sale 1
con *`INVALID_REPRESENTATIVENESS_PARAMETERS`.
*`projection --project P [--kind asset|region] [--method pca] [--limit N] [--k N] [--seed N]
[--min-per-class N] [--context-margin F] [--min-side N] [--no-square] [--mask-outside]` →
*`QualityService.project_embeddings`: Un bidimensional *PCA proyección del almacenó vectores de uno
amable, cada punto con su ventaja, anotación y ocurrencia y clase, así que unos mapas de selección atrás a
ventajas (*`--kind asset`, donde la anotación y la ocurrencia son *null) o a ocurrencias de región. Más de *`--limit` (como máximo 500) los vectores son *sampled por *`--seed`, manteniendo
*`--min-per-class` (*default 1) de cada clase de región. El informe lleva la muestra, semilla, método,
*runtime versiones, un *`digest` aquello identifica un *stale proyección, y *trustworthiness en *`--k` con el
Varianza explicada. 2D distancia no es semejanza, y nada está cambiado; #ninguno carreras de modelo
(ve [calidad.*md](quality.md#embedding-projection)). Un desconocido *`--method`, o un parámetro fuera de
gama, sale 1 con *`INVALID_PROJECTION_PARAMETERS`.
*`subset --project P --budget N [--kind asset|region] [--method kcenter|facility] [--seed N]
[--min-per-class N] [--max-per-class N] [--context-margin F] [--min-side N] [--no-square]
[--mask-outside]` → *`QualityService.preview_embedding_subset`: *`budget` Diverso almacenó vectores de uno
amable, escogido por sembrado más lejano-primer (*`kcenter`, el *default) o ubicación de facilidad codiciosa, cada cual elige
con su fila, clase, distancia al más cercano más temprano elegir y razón, y la selección medida
contra un sembrado aleatorio y una clase-muestra estratificada de la misma medida. Para vectores de región
*`--min-per-class` (*default 1) protege clases raras y *`--max-per-class` tapones un.  Es un preestreno :
nada está seleccionado, movido, eliminado o reasignó. *Stale Los vectores están contados y nunca escogidos, y
más de 500 vectores no son leer (ve [calidad.*md](quality.md#embedding-subsets)). No corre ningún
modelo. Un constreñimiento los vectores no pueden satisfacer, o un constreñimiento de clase con *`--kind asset`, sale 1
con *`INVALID_SUBSET_PARAMETERS`.
*`suspect-annotations --project P [--predictions FILE] [--min-confidence X] [--match-iou X]
[--geometry-iou X] [--duplicate-iou X]` → *`QualityService.assess_suspect_annotations`: El tronco está
revisado etiqueta *ranked por evidencia que  pueden ser mal, cada cual una sospecha y nunca un error
confirmado (ve [calidad.*md](quality.md#suspect-annotations)). *`FILE` Es un *JSON documento
*`{"predictions": [...]}` de predicciones un modelo ya hizo; sin él los duplicados únicos están
pesados. Un umbral fuera de gama sale 1 con *`INVALID_SUSPICION_THRESHOLDS`; una predicción que nombra ningún
*dataset ventaja u ocurrencia de marco de uno sale 1 con *`ASSET_NOT_IN_DATASET`.
*`missing-annotations --project P [--predictions FILE] [--min-confidence X] [--class-confidence CLASS=X]...
[--match-iou X] [--duplicate-iou X] [--region-cover X] [--min-area X]` →
*`QualityService.assess_missing_annotations`: Objetos un modelo encontrado que ninguna #sello en las portadas
de tronco, cada cual una sugerencia y nunca escrito (ve [calidad.*md](quality.md#missing-annotations)).
*`FILE` Es un *JSON documento *`{"predictions": [...], "negatives": [...], "ignored": [...]}`; sin él
Nada está sugerido. Un umbral fuera de gama sale 1 con *`INVALID_MISSING_THRESHOLDS`; un
*`--class-confidence` aquello no es *`CLASS=VALUE` es un error de uso; una predicción o la región que nombra ningún
*dataset ventaja u ocurrencia de marco de uno sale 1 con *`ASSET_NOT_IN_DATASET`.
*`review-queue --project P [--evidence FILE] [--size N] [--seed N] [--uncertainty entropy|margin]
[--uncertainty-weight X] [--diversity-weight X] [--coverage-weight X] [--max-per-class N]
[--max-per-sequence N] [--reopen KEY]... [--reopen-all] [--vectors]` →
*`QualityService.rank_review_queue`: Los candidatos en *`FILE` *ranked por incertidumbre, diversidad y
cobertura para una persona para revisar, nunca escrito (ve [calidad.*md](quality.md#review-queues)). *`FILE`
Es *`{"candidates": [...], "suspect": REPORT, "missing": REPORT, "reviewed": [...], "reopen": [...]}`;
sin él nada es *queued. Un parámetro fuera de gama sale 1 con
*`INVALID_REVIEW_QUEUE_PARAMETERS`; un ilegible o nulo *`FILE`, o un *`--reopen` tono que no fue
revisado, es un error de uso; un candidato que nombra ningún *dataset ventaja u ocurrencia de marco de uno sale 1
con *`ASSET_NOT_IN_DATASET`.

### *`visionset release` Y *`visionset export`

*`release publish --tag T --project P [--split TRAIN,VAL,TEST] [--seed N] [--group-by group_label|sequence] [--block-size N] [--allow-unreviewed]` → *`ReleaseService.publish`. Salida 1 con *`RELEASE_HAS_UNREVIEWED_WORK` cuándo un lote abierto ha salvado obra en un *dataset ventaja; llegada y promover el lote, o añadir *`--allow-unreviewed` a *snapshot lo tan  está (ve [*datasets.*md](datasets.md#what-a-release-sees-of-the-trunk)). Salida 1 con *`RELEASE_HAS_DELETED_LABELS`, cualquier cosa la bandera, cuándo un miembro que tuvo #sello cuándo un lote abierto empezó tiene ninguno ahora (ve [*datasets.*md](datasets.md#a-member-emptied-under-open-work)). *`--seed`, *`--group-by` y *`--block-size` necesidad *`--split`; sólo cualquiera es salida  2. *`--group-by group_label` Mantiene cada ventaja que comparte la #sello de grupo de una importación - un *nuScenes escena - en uno pliega, y las fracciones entonces grupos de cuenta (ve [emisiones.*md](releases.md#keeping-a-group-in-one-fold)). *`--group-by sequence` Necesidades *`--block-size N` (*`VALIDATION_ERROR`, salida 1, sin él) y mantiene cada bloque de *N #puesto consecutivas de un navegador-clip importado o una secuencia importada en una pliega, marcos tan vecinos cumplen a través de pliegues sólo en fronteras de bloque; salida 1 con *`SEQUENCE_SPLIT_REFUSED` cuándo ninguna ventaja sienta en una secuencia o los bloques dejan un pliegue pedido vacío (ve [emisiones.*md](releases.md#keeping-a-sequences-neighbours-apart)). Un *dataset cuyas ventajas no llevan ninguna anotación todavía publica, y
la orden dice tan en *stderr (*`Warning: this release has no annotations`) — un aviso, no una negativa.
Cuándo *`--allow-unreviewed` *lifted el guardia, *stderr también dice cuántas ventajas el consentimiento cubrió,
y *`--json` lleva la misma cuenta como *`unreviewed_asset_count`.
*`release show TAG --project P` Huellas una emisión. *`release manifest TAG --project P [--output PATH]` Corrientes el congelados manifiesta *unparsed, así que los bytes *hash a *`manifest_hash`: a *stdout, o con *`--output` a una lima  rechaza a *overwrite, escrito entero o en absoluto. *`release assignment TAG --project P` → *`ReleaseService.assignment`, la ventaja *ids de cada pliegue; una emisión sin receta es *`NO_SPLIT_RECIPE`.
*`release list --project P`, y *`release verify TAG --project P`, cuyo **código de salida es la respuesta **; *`release quality TAG --project P [--format F | --target T]` y *`dataset quality --project P` → *`QualityService` (ve [calidad.*md](quality.md)): Texto, o *`--json` para el documento de cable determinista; ambas salida 0 siempre que el informe estuvo producido, cualquier cosa lo encontrado, y salida 1 sólo cuándo la orden él falla (una emisión desconocida, formato u objetivo; dando *`--format` y *`--target` junto es un error de uso, salida 2); *`release split-report TAG --project P` → *`ReleaseService.split_report`, las ventajas, unidades, grupos (un *`GROUPS` columna, para una receta agrupada única) y anotaciones por clase de cada pliegue, la acción pedida y real, y los avisos (ve [emisiones.*md](releases.md#what-the-cut-came-to)). *`release publish --split` Huellas aquellos avisos en *stderr como *`Warning: … [code]` en no-*JSON modo sólo (con *`--json`, llamada *`split-report`) y todavía publica. Si computándoles está rechazado (para caso *`WORKSPACE_CORRUPT`), la emisión es
todavía cometida e informado, *stderr nombres el código, y el estado de salida es 1, porque un control que
no corrió no es un corte limpio; cualquiera otro fallo no es tragado. Una emisión sin receta hace
*`split-report` salida 1 con *`NO_SPLIT_RECIPE`.
*`release split-leakage TAG --project P` → *`QualityService.assess_split_leakage`: Pares de las ventajas de la emisión en dos pliegues diferentes que puede ser una muestra, cada cual con cada clase de evidencia  aguanta (bytes idénticos, una secuencia, clip o #sello de grupo, o vectores de imagen almacenados actuales del modelo comisariado al menos *`--threshold` en *cosine) y el par de pliegue, #puesto, #sello de grupo y semejanza detrás lo. Dos ventajas de una pliegan nunca es listó. Fila de hallazgos por amable de evidencia sin páginas, tan *`--evidence near_duplicate` (*repeatable para varias clases) lista duplicados cercanos que muchos hallazgos de secuencia pulsarían pasados *`--limit`. #Puesto de clip provienen el manifestar bajo una receta de secuencia y del *workspace *otherwise, tan *`shared_sequence_status` dice. No lee ningún peso y reasigna, elimina o mueve nada; una emisión publicada sin una receta sale 1 con *`NO_SPLIT_RECIPE` (ve [partido *leakage](quality.md#split-leakage)).
*`release split-preview --project P --split TRAIN,VAL,TEST` Toma las opciones de receta de *`release publish` y ninguna etiqueta, construye el *snapshot un publica congelaría a través de los mismos controles e imprime lo que *`split-report` asomaría para él, al mando de un refrán de línea nada estuvo almacenado. Ninguna emisión, *blob, trabajo, caso o cambio-entrada de registro está escrita, así que  es para probar semillas, fracciones y medidas de bloque antes de que uno publica; *`--json` da el *`SplitPreview` documento. Cualquier *`release publish` residuos sobre el *dataset  rechaza aquí con el mismo código y salida 1 (*`--allow-unreviewed` consentimientos como él  allí); un *unused la etiqueta no es comprobada. El resultado es provisional, porque un cambio al *dataset antes del publica lo puede cambiar (ve [emisiones.*md](releases.md#previewing-a-split)).

*`export --project P --release TAG --target T|--format F --out DIR [--allow-lossy]` Resuelve el
objetivo o el formato a través del *plugin registro y entrega el caso a *`ReleaseService.export` -
el *kernel está prohibido de encontrar un *plugin él. *`--target` Nombres el modelo la emisión entrenará
 y resuelve al formato que escribe para él; *`--format` nombres un formato y dirige ningún
entrenador. Exactamente uno del dos: ambos o tampoco es un error de uso en salida 2. Los dos vocabularios no son alias: *`--format yolo26` está rechazado con *`EXPORT_FORMAT_NOT_FOUND` cuyo mensaje añade *`'yolo26' is an export target, not a format. Use --target yolo26. It resolves to format 'ultralytics'.`, y *`--target ultralytics` está rechazado con *`EXPORT_TARGET_NOT_FOUND` refrán  es un formato instalado  y para utilizar *`--format ultralytics`. La corrección está leída de qué está instalado, parece sólo una vez el nombre ha fallado como la clase propia de la bandera (un real *`--format`, o un *deprecated alias, nunca es redirigido), cambia el mensaje y no el código, y es igual para *`recipe assess` y *`release quality`. Nada está escrito después de cualquier negativa. *`format list` Dice
qué formatos están instalados, cada cual con su dirección (*`export`, *`import` o *`both`; *`nuscenes` es
*`import`) y si  es disipado, y *`target list` qué modelos pueden ser entrenados en su salida, cada cual
con el formato  resuelve a; ambos toman *`--json`, cuya forma es el cable  es (*`format list --json` listas los exportadores sólo). *`format matrix`
Listas cada exportador instalado y *importer una vez por dirección, con las geometrías  lleva,
si  es disipado y su estado de verificación - las pruebas grabaron para él y su clase (ve
[formatos.*md](architecture/backend/formats.md#verification-matrix));  Toma *`--json` también, y un
tercer-formato de fiesta asoma *`no_recorded_evidence`. *`--format yolo`, el
nombre anterior de *`ultralytics`, las obras quietas para una liberan e imprime un *deprecation línea en *stderr.

*`--out` Está resuelto contra el directorio laborable y mentira de mosto fuera del *workspace; un directorio
que ya aguanta las limas está rechazada a no ser que *`--allow-non-empty`, uno otra exportación está escribiendo a
está rechazado, y una emisión cuya imagen *blobs ya no emparejar su *hashes está rechazado antes de que cualquier cosa
está escrita. Ve
[emisiones.*md](releases.md#the-destination-is-the-callers) Para las reglas llenas.

Una etiqueta de emisión es **caso -sensible** donde un nombre de proyecto no es: una etiqueta es un identificador , no una #sello
alguien lee. *`--allow-lossy` Es una tercera palabra de puerta junto a *`--yes` y *`--allow-destructive`, nunca
fusionado con cualquier. Ve [emisiones.*md](releases.md#at-a-terminal).

*`--include-class NAME` Y *`--exclude-class NAME`, cada *repeatable y nunca ambos, escribe sólo algunos de
las clases de la emisión, resueltos contra sus clases congeladas. El formato está entregado el retuvo clases
en su orden congelado y les numera por sus reglas propias (el *YOLO dialectos *contiguously de 0, COCO
de 1); el vocabulario escrito es autoritario. Cada ventaja está entregada al formato, y uno dejó sin
 la #sello está escrita como negativo donde el formato escribe *negatives. Una clase dejó fuera por la petición no es
una pérdida y necesita no *`--allow-lossy`; un nombre la emisión no declara, ambas banderas juntas, una
selección que hojas ninguna clase, uno aquello saca cada #sello y un objetivo de saldo de la receta en una clase
sacada está rechazado con *`INVALID_CLASS_SELECTION`, salida 1, antes de un directorio de salida existe. *`--check`
Huellas el *`class_selection` lo aplicaría; *`--check --json` lo lleva como el superior-nivelar
*`class_selection`, y una exportación  *`--json` como *`compatibility.class_selection`. Ve
[emisiones.*md](releases.md#class-selection).

*`--allow-lossy` Es para perder anotaciones, geometría o tarea-campos pertinentes (atributos, pistas,
calibración, *keypoint nombres, visibilidad de vértice). Un formato que omite sólo *`confidence`,
*`provenance` o *`groups` exportaciones sin él, y *`--check` salidas 0 mientras todavía nombrándoles.

***`export --check` Pide la cuestión sin cometer a él.**  Imprime el por-informe
de compatibilidad de la clase - una fila por clase: nombre, geometría, qué pasa a él, cuántos anotaciones
y ventajas, y por qué - y escribe nada. *`--out` No es requerido debajo lo; *`--allow-lossy` está
aceptado y  nada, porque el consentimiento tiene nada para aplicar a y rechazando la combinación
rompería el hacienda la bandera estuvo escogida para, que ambas invocaciones toman las mismas riñas.

 Es una bandera  más que un *`release compatibility` orden porque las riñas que decide la
respuesta es exactamente *`export` es, y una segunda orden reafirmaría cada uno de ellos.

** Sale 1 cuándo la respuesta es no**, en *`release verify`  precedente - el control corrió, y  funda
que utiliza pérdida el mismo *`EXIT_ANSWER_IS_NO`. El predicado es el  *`ReleaseService.export` él
puertas encima, *`report.consent_required`, y **no** *`compatible` sólo: un formato disipado pide
consentimiento sobre una emisión cuya cada clase  puede llevar cuándo los atributos de control de las #sello, confianza,
*provenance u otra faceta no escribe - ninguno del cual es una clase  - y el control les
nombra. Un informe con un *`refusal` - la exportación escribiría ninguno de
las #sello de la emisión, rechazó cualquier cosa el consentimiento - salidas 1 también, e imprime que frase. Así que:

```bash
visionset export --check -p road-signs --release v1.0 -f ultralytics && \
  visionset export -p road-signs --release v1.0 -f ultralytics --out ./out
```

Significa qué  parece. La mesa es en ***stdout** y el resumen en *stderr, tan *`| cut` coge
clases y nada más; *`--json` huellas *`visionset.wire.export_compatibility`, el mismo documento
la ruta de RESTO y el *MCP la herramienta publica.

### *`visionset curation view`

*`curation view create NAME --project P --kind K` Salva un [*curation *view](curation.md) sobre el
*dataset tronco, o sobre una emisión con *`--release TAG`. *`--spec FILE` Controles el resto del *spec
(filtros, clase, umbrales, pesos, semilla y parámetros) como *JSON; cualquier cosa  deja fuera toma
la clase  *default, y el almacenado *spec está imprimido con cada *default escrito fuera. Una vista de consulta
está computada por *`curation view run`; *`--frozen` lo computa inmediatamente y mantiene su ordenado *ids.
*`show` Lee una revisión y su evidencia y nunca *recomputes; *`status` récords el estado de reseña de
un elemento en la vista y escribe nada más. *`delete` Pide a no ser que *`--yes`, y bajo
*`--json` residuos con *`CONFIRMATION_REQUIRED` más que pedir.

```bash
visionset curation view create low-confidence --project road-signs --kind review_queue --spec queue.json
visionset curation view run low-confidence --project road-signs
visionset curation view show low-confidence --project road-signs --status pending
```

### *`visionset recipe`, y *`export --recipe`

*`recipe create NAME --project P` Tiendas un [*pre-procesando *recipe](preprocessing.md) bajo un nombre,
y *`recipe list`, *`recipe show NAME`, *`recipe update NAME` y *`recipe delete NAME` hacer qué
 dicen; *`--json` las formas son el cable  es, y *`recipe show --json` huellas bajo *`spec` exactamente lo que
*`--spec FILE` lee atrás. **Dos maneras para decir lo que una receta , nunca ambos**: *`--spec FILE` para
un guión, o la forma de bandera en un puntual - *`--resize letterbox:640x640` (o *`stretch`, *`fill`,
*`center_crop`; *`--pad` para el gris),
*`--augment hflip,brightness_contrast` (*`--amount` para cómo lejano), *`--variants 2`, *`--target yolo11`.
Mezclando la lima con una bandera, o dando tampoco, una lima que no es *JSON y un *`--resize` aquello no
es *`STRATEGY:WxH` es errores de uso en salida 2. Un *spec los residuos de gramática de la receta, un desconocidos *resize
estrategia o *augmentation, es el *`VALIDATION_ERROR` RESTO y *MCP respuesta para él, en salida 1 con la
regla nombró, porque el ámbito decidió él más que la línea de orden. *`recipe update` Reemplaza el *spec totalidad y
toma *`--rename`; *`recipe delete` pide nada, porque cada exportación que utilizó la receta mantuvo
su copia propia.

*`--preset NAME` Inicios la forma de bandera de un [listo-hizo *recipe](preprocessing.md#presets) que
*`recipe presets` listas (*`--json` para el documento *`GET /recipe-presets` y *`list_recipe_presets`
publicar): su estand de pasos, *`--resize` entra frente de ellos y *`--variants` reemplaza su cuenta;
*`--augment` junto a  es un error de uso . *`--balance uniform` O
*`--balance class_target:car=500,person=300` [saldos *classes](preprocessing.md#balancing-classes),
con *`--variants` la mayoría de una imagen coge y *`--max-variants N` la mayoría de los sorteos de exportación;
*`--max-variants` sin *`--balance` o un objetivo que no es *`CLASS=N` es un error de uso en salida 2;
una póliza desconocida, un desconocido *preset o un saldo los residuos de receta es *`VALIDATION_ERROR` en salida 1. *`create`, *`update` y *`assess` todo toma el tres.

*`recipe operations` Listas cada *augmentation un paso puede nombrar, una vez por versión registrada, con
sus parámetros, *semantics, pérdida y tareas; *`--json` huellas el documento que
*`GET /augmentation-operations` y el *`list_augmentation_operations` la herramienta publica. Un paso  *`version`
y *`params` está escrito con *`--spec FILE`, y *`recipe show --json` les imprime atrás en la
forma *`--spec` lee.

*`recipe preview --project P --asset ID --output FILE` *renders Una ventaja a través de un *spec como una
exportación  (*`--spec FILE` o la forma de bandera, *`--variant N`, *`--showcase`, *`--target`) y escribe
la imagen, como máximo 512 píxeles en su lado más largo. Nada está salvado. *`--json` Huellas el documento
*`POST /projects/{id}/preprocessing-preview` regresos, con *`image_base64` reemplazados por *`path` y
*`bytes`.

*`recipe assess --project P --release TAG` (Con *`--target` o *`--format`, exactamente uno, en cuanto a
*`export`, y el mismo *`--include-class` o *`--exclude-class`, así que el borrador está juzgado sobre el retuvo
anotaciones sólo) juzga un borrador antes de que  está salvado: el *spec proviene *`--spec FILE` o la misma forma
de bandera, excepto aquel *`--target` aquí dirige la exportación más que grabar el *spec  propio.
 Imprime el veredicto de cada paso por clase y geometría, entonces las imágenes la exportación escribiría -
imágenes de fuente, aumentó variantes, las imágenes de cada pliegue, y las #sello un *cropping *resize cortes fuera
o abajo, contados como la exportación cuenta las imágenes el formato lee - o la negativa la exportación
contestaría con dado *`--allow-lossy`, y sale 1 entonces. Una receta de equilibrar también imprime las #sello de tren de cada
clase antes de que y después de que, su objetivo, y las clases sin #sello de tren para copiar,
rechazado o no, en *`export --check`
precedente. Nada está salvado o escrito. *`--json` Huellas *`visionset.wire.recipe_assessment`, el
documento la ruta de RESTO y el *`assess_recipe` la herramienta publica.

*`export --recipe NAME` Aplica uno: la receta está resuelta a través del proyecto de la emisión, cada
imagen es *resized como  dice, y aumentó variantes del tren-imágenes de pliegue están escritas junto a
sus fuentes. *`--check` Con una receta también rechaza ahora lo que la exportación rechazaría -
*augmentation sobre una emisión publicada sin una ruptura, o un paso que no puede mover una geometría
la emisión lleva - en salida 1 con la razón. La salida humana añade uno tacha nombrar la
fuente y aumentó cuentas y dice las variantes son para el pliegue de tren sólo; *`--json` les lleva tan *`source_file_count` y
*`augmented_file_count`, con la receta bajo *`preprocessing`.

Las variantes están escritas para el pliegue de tren sólo, así que validación e imágenes de prueba se quedan tan publicadas y
medir el modelo en datos nunca vio. Toma 120 imágenes de fuente partieron 95 tren, 15 validación y 10
prueba, y *`recipe create hflip-x2 --augment hflip --variants 1`: la exportación añade una variante para cada
de las 95 imágenes de tren, dando 190 tren, 15 validación y 10 prueba, 215 imágenes en todo. Las otras 25
imágenes No cogen ninguna variante. Con *`--balance`, *`--variants` es la mayoría de una imagen de tren coge, así que el
número de variantes puede ser más bajo. Un *resize no es un *augmentation y aplica a las
imágenes de base de cada pliegue. *`recipe assess` Huellas esta aritmética como una estimación antes de que cualquier cosa está escrita, y
*`recipe operations` marcas un parámetro una operación nunca lee como "ningún efecto en esta operación":
*`hflip` lleva el compartido *`amount` parámetro pero lo ignora, y es todavía aplicado a cada
variante.

*`recipe replay PATH` [*replays](preprocessing.md#determinism-and-its-scope) El informe de una exportación:
*`PATH` es el *`visionset-export-report.json` una exportación escribió, o el directorio que lo aguanta.
 Abre no *workspace. Cada plan el informe grabó está derivado otra vez de la receta propia del informe
y comparado, entonces el *codec y #motor que escribió la exportación está comparada con el instalado
unos. El resultado es *`match`, *`environment_differs` (los mismos sorteos, bajo otra Almohada o
#motor, listado), *`mismatch` (los planes o la receta *hash discrepa, listado) o *`unrecorded` (un
informe de antes de que los planes estuvieron grabados, o una exportación sin una receta).  Sale 1 en
*`mismatch` sólo. Un informe de un más nuevo *VisionSet está rechazado con
*`EXPORT_REPORT_VERSION_UNSUPPORTED` y una lima que no es un informe con
*`EXPORT_REPORT_UNREADABLE`, ambos en salida 1. *`--json` Huellas *`visionset.wire.export_replay`, el
documento el *`replay_export_report` regresos de herramienta.

### *`visionset backfill-thumbnails`

*`--project P` → *`IngestService.backfill_thumbnails`. *Renders Los preestrenos de ventajas que tiene ninguno -
un preestreno es un *cache, no una identidad, así que una ventaja cuyos bytes  no *render mantiene un *null uno y
está informado aquí más que haber fallado su *ingest. Idempotente. Encima DESCANSAR el mismo pase es un
trabajo de fondo , *`POST /projects/{id}/thumbnail-backfill-jobs`, cuyo *`result` es este informe. Ve
[*ingest.*md](ingest.md#the-backfill).

## *`visionset workspace`

Reculando arriba, verificando, restaurando, comprobando y recuperando un entero *workspace. Ninguno de ellos lo
abre, así que ninguno lo emigra, y *`backup`, *`verify` y *`check` encontrar el *workspace la manera cada orden
(*`--workspace`, entonces *`$VISIONSET_WORKSPACE`, entonces el paseo arriba del directorio laborable).

| Salida | de | Huellas de la orden |
| --- | --- | --- |
| *`workspace backup DEST` | el directorio de copia de seguridad en *stdout; *`--json` el resumen (*`path`, *`format_version`, *`visionset_version`, *`created_at`, *`files`, *`bytes`) | 0, o 1 con *`BACKUP_DESTINATION_REFUSED` cuándo *`DEST` aguanta cualquier cosa o es dentro del *workspace |
| *`workspace verify [PATH]` | hallazgos en *stderr; *`--json` el informe (*`subject`, *`ok`, *`format_version`, *`files_checked`, *`missing`, *`mismatched`, *`unexpected`, *`database`) | 0 cuando todo empareja, **1 cuando cualquier cosa  no** - la respuesta es el código de salida , en cuanto a *`release verify` |
| *`workspace restore BACKUP DEST` | el restauró *workspace en *stdout; *`--json` el resumen (*`path`, *`format_version`, *`files`, *`bytes`, *`migrates_on_open`) | 0, o 1 con *`RESTORE_DESTINATION_REFUSED`, *`BACKUP_VERIFICATION_FAILED` o *`WORKSPACE_FORMAT_TOO_NEW` |
| *`workspace check [PATH]` | si esta complexión lo abre, en *stderr; *`--json` el informe (*`path`, *`outcome`, *`opens`, *`format_version`, *`latest_format_version`, *`differences`, *`repairs`, *`blockers`, *`refusal`) | 0 cuándo el *`outcome` es *`current` o *`upgradable`, **1 cuándo  es *`recoverable` o *`refused`** |
| *`workspace recover SOURCE DEST` | el recuperó *workspace en *stdout; *`--json` el resumen (*`path`, *`source_format_version`, *`format_version`, *`repairs`, *`files`, *`bytes`) | 0, o 1 con *`WORKSPACE_SCHEMA_MISMATCH` cuándo no puede reparar una diferencia, o cuándo un ido a la deriva *schema viene con otra falta, como un *malformed *workspace *id, *`WORKSPACE_RECOVERY_NOT_NEEDED` cuándo *`SOURCE` abre tan  es, *`RESTORE_DESTINATION_REFUSED`, o la negativa sus marcadores o un desaparecidos o averiados *blob da |

*`backup` Es seguro junto a un servidor de correr. *`verify` Toma una copia de seguridad o un *workspace, y *defaults al
 *workspace. *`restore` Escribe sólo a un directorio que no existe o es vacío, así que  puede
nunca *overwrite un *workspace: restaura junto a él, entonces intercambio. *`check` Nunca escribe el *workspace, y
*`recover` nunca escribe su fuente:  repara un fue a la deriva *schema en un directorio nuevo, dentro de los límites
en [recuperación.*md](recovery.md#a-workspace-whose-schema-drifted). Qué está reculado arriba y dejó fuera, y
la copia de seguridad *`open` apechuga con su propio antes de una migración, es en
[*workspaces.*md](workspaces.md#backup-verify-and-restore).

```bash
visionset workspace backup /mnt/backups/road-signs-$(date +%F)
visionset workspace verify /mnt/backups/road-signs-2026-11-29 && echo intact
visionset workspace restore /mnt/backups/road-signs-2026-11-29 ./road-signs-restored
```

## *`visionset token`

Emitiendo, listando y revocando por-*workspace *API *tokens. Cubierto en que incluye lleno por qué sólo un
digerir está almacenado, y por qué *revocation no libera el nombre - en [*auth.*md](auth.md#at-a-terminal).

## *`visionset inference`

Configurando donde un modelo puede ser pedido para pronosticar, y *fetching los pesos unos nombres de
conexión locales. ***`download` Es la orden única en este producto que descargas un modelo, y  descarga
uno sólo porque  lo pediste a** - nada más aquí logra una red, y creando una
conexión escribe una fila.  Bloquea, porque no hay ningún trabajador en un terminal de entregar la obra a,
y  necesita la inferencia *runtime que *`visionset` instala por *default; en una máquina que
no puede correr uno  coges el *runtime está escrito negativa antes de que cualquier cosa es *fetched.
*`providers` También imprime esta máquina  *runtime perfil en *stderr y un *RUNTIME columna por modelo
comisariado (*`ok` o el código de negativa una carrera local cogería); *`--json` lleva igual bajo *`runtime`.

Dos órdenes junto a él leído más que *fetch. *`size` Dice lo que una descarga costaría antes de que
cualquiera lo apalabra, del *hub  listado de lima propia, y es el manda en este grupo que
abre no *workspace —  pide sobre un modelo publicado más que una fila configurada.
*`check-integrity` *re-Lee un *`ready` los pesos de la conexión en llenos y compara cada cual digiere
contra el publicado uno grabado en descarga, el cual es la cuestión  *`download` no puede contestar: una lima ya en el
*cache está regresado *unread, así que un truncado o pudrió la copia pasa el *completeness control para siempre.
 Saca nada del compartido *cache; averió las limas están reemplazadas sólo por
*`download --repair` ([Reparando averiados *files](inference.md#repairing-damaged-files)).
Su *`--json` es *`{connection_id, files_checked, bytes_read}`, el mismo documento el *MCP respuestas
de herramienta y el RESTO récords de trabajo de fondo como su *`result`.
*`delete --json` Huellas *`{"deleted": <the connection as it was>}`, como *`delete_inference_connection` , y
no pide: sin *`--yes`  está rechazado con *`CONFIRMATION_REQUIRED` y saca nada, y una conexión
desconocida lleva *`INFERENCE_CONNECTION_NOT_FOUND`.

*`test-endpoint` Pide un *`http` conexión  *endpoint qué  contesta — uno pide al *URL los
nombres de conexión — y graba lo que el *endpoint declarado en la fila.  Imprime la familia
grabada: el nombre de capacidad, o para un *endpoint aquello declaró ofertas su ortografía canónica,
como *`detect/text_detect:bbox;segment/text_detect:polygon`; *`--json` huellas la conexión,
con las ofertas bajo *`offers`. Una conexión local está rechazada:  hay no *endpoint para pedir.

*`plan BATCH_ID CONNECTION` Huellas el plan un *`batch pre-label` con el mismo *`--geometry`,
*`--task` y *`--prompt` carreras debajo, y corre ningún modelo. *`propose JOB_ID ASSET_ID CONNECTION [--class-geometry CLASS=SHAPE[,SHAPE]]...` Pide
el modelo aproximadamente una ventaja e imprime qué  escribiría - clase, la #sello propia del modelo,
confianza y forma, geometría en los píxeles nativos de la ventaja - y **escribe nada**. Su *`--json`
el documento es lo que  *`accept FILE` (o *`-` para *stdin) lee atrás: cada propuesta en él, o sólo el
*`--only` *ids, almacenado en uno escribe o en absoluto. Sin *`--reviewed`  aterrizan en un *untouched
ventaja como *`pre_labeled`, como *pre-etiquetar corrido les escribe; *`--reviewed` dice una persona miraba, y
la ventaja aterriza *`annotated`. Una #sello almacenada nunca es reemplazó. Una propuesta editada está rechazada con
*`PROPOSAL_MISMATCH`, uno hecho contra píxeles, un *schema alfiler o una revisión de modelo aquello desde entonces ha
cambiado con *`PROPOSAL_STALE`, y aceptando el mismo documento dos veces lo almacena una vez - mientras
las #sello son todavía almacenó; ve [proponiendo antes de *writing](batches.md#proposing-before-writing)
para los bordes. *`--reviewed` Es para la persona quién miraba, nunca para un guión que obra en su propio.

Cubierto en lleno, incluyendo las dos clases, donde la tierra de pesos y por qué eliminando una conexión
nunca toca una anotación  *provenance, en [inferencia.*md](inference.md#at-a-terminal).

### Descubrimiento de aparato

*`visionset inference providers` Nunca importa linterna, tan los aparatos leen *`not probed`. Con
*`--probe-devices` (con o sin *`--json`)  importa linterna y enumera aparatos, cargando ningún
modelo, descargando nada y abriendo ningún *workspace.  Imprime un *`Detected devices` lista como
*`cuda  (index 0; also cuda:0; NVIDIA GeForce RTX 4070; GPU-<uuid>; 11.6 GiB)`; el *ids es
*`cpu`, *`cuda` (el mismo tan *`cuda:0`), *`cuda:N` y *`mps`. Cuándo *`CUDA_VISIBLE_DEVICES` está puesto los
índices son lógicos; el partido físico *GPUs por *UUID con *`nvidia-smi -L`.

```bash
visionset inference providers --probe-devices
visionset inference create gpu-sam --type local --model ID --revision REV --device cuda:1 --precision fp16
```

En *JSON la sonda es el aditivo *`runtime.device_probe`: *`status`, *`cuda_visible_devices` y
*`devices` (*`id`, *`kind`, *`index`, *`name`, *`memory_bytes`, *`uuid`). *`status` Es
*`not_probed` (el *default, y siempre para RESTO y *MCP, el cual nunca sonda en su propio),
*`probed`, *`no_accelerator` (único *`cpu`), *`runtime_not_installed`, *`unsupported_platform` o
*`probe_failed` (la linterna falló para importar o la #motor falló; *`runtime.devices` es entonces *null).

Un aparato detectado no es modelo *readiness: admisión, por-aparato de modelo y límites de precisión y
el no-silenciosos-*CPU-*fallback la regla es sin cambios, y un visible *CPU nunca permite un modelo cuya
póliza necesita un acelerador.

## *`visionset settings`

Qué este proceso está configurado con: el *VisionSet versión, el *MLflow siguiendo estado y los valores del ejecutor
de trabajo junto a su *defaults. Leído-único,  abre no *workspace, y *`--json` huellas el mismo
 documento como *`GET /settings` y el *`get_workspace_settings` *MCP herramienta.  Informa el
entorno las carreras de orden en: siguiendo es lo que las carreras propias de esta orden utilizarían, y los
valores de ejecutor son lo que  *`visionset server` empezaría con del mismo entorno. Ningún secreto
está imprimido - ver [experimento *tracking](tracking.md#reading-the-status).

## *`visionset mcp`

Inicios el *MCP servidor en *stdio, sirviendo este *workspace a un agente. Las herramientas que cubren
el ciclo entero; [*mcp.*md](mcp.md) Tiene la lista, cómo para configurar un cliente, y lo que una negativa de herramienta
parece.

```
visionset mcp [--workspace PATH]
```

Normalmente unas huevas de cliente él más que una persona que lo corre. Como *`server`,  resuelve el *workspace
con la precedencia llena y entonces **declara** la respuesta en *`VISIONSET_WORKSPACE`, así que el servidor
 empieza no puede discrepar con él, y  abre el *workspace primero de modo que *`NotAWorkspace` es uno
sentencia en salida 1 más que una negativa dentro de primera llamada de herramienta del agente.

El objetivo está nombrado como módulo para un *subprocess más que importado, para la razón *`server` nombres
*uvicorn  aplicación por serie de importación - importación-*linter prohíbe *`visionset.cli` importador *`visionset.mcp`.
El *subprocess hereda *stdin y *stdout, porque aquellos dos corrientes *son* el transporte , el cual es
también por qué esto es el  manda aquello imprime **nada en absoluto** en *stdout: una línea perdida corrompería
 el *JSON-*RPC corriente antes del primer mensaje.

El *subprocess carreras con *`-P`, así que el directorio laborable no es en su ruta de importación. Un cliente empieza el servidor en un
proyecto, el cual no es entrada confiada en, y un *`mcp/` o *`visionset/` directorio allí  *otherwise ser importado en sitio del
 envase instalado. Vacío y relativo *`PYTHONPATH` entradas, el cual también significa el directorio laborable, está caído
del entorno del niño.

## Diferencias de superficie

Uso la comparación abajo para encontrar qué superficie ofrece una operación.

### No en el CLI

| Capacidad | *Reachable encima |
| --- | --- |
| Modelo-sugerido *bounds | RESTO |
| *Ingest trabajos, importaciones de vídeo, anulacióndetrabajo de fondo, y el RESTO de | resumen de la casa |

*`background-job` Sólo lee:  lista, espectáculos (*`--json` es *`visionset.wire.background_job`, los campos *`GET /background-jobs/{id}` respuestas) y descarga el archivo de un trabajo tenido éxito a través del mismo control de ruta como *`GET /background-jobs/{id}/artifact` (*`visionset.jobs.artifacts`), y anula nada (*`job cancel-pre-label` parones un *pre-carrera de marcaje, *`sequence cancel` una secuencia propone corrida). *`track proposals` Lee una carrera grabada por RESTO, *MCP o el CLI; *`track propose` récords su carrera *inline como *MCP  *`propose_tracks` e imprime el corrido *id (el *`run_id` tono bajo *`--json`). El CLI no expone el resto. *`job mark` Progreso de movimientos y escribe ninguna #sello; las #sello están
escritas por *`annotation` y *`pre-label`.

### No encima RESTO o *MCP

*`init` Y *`token` (*`create`, *`list`, *`revoke`) es #CLI órdenes sólo. Resto y *MCP asumir un
*workspace y, para RESTO, un *token emitido del CLI. *`workspace backup`, *`verify` y *`restore`
es en el CLI y *MCP y no encima RESTO:  leen y escribir directorios en la máquina que controles
el *workspace.

Máquina-las operaciones locales son CLI-y-*MCP-únicos **por diseño**, porque el RESTO tiene no *filesystem para
señalar en: *`ingest` y *`import` (un directorio en esta máquina) y *`export` (un directorio
de destino) ha sin descanso ruta que toma una ruta; *`import` ha sin descanso equivalente todavía. Resto  la misma obra a través de cargó fuentes y *ingest trabajos,
y a través de un trabajo de exportación de la emisión cuyo archivo está descargado. *`backfill-thumbnails` Toma sólo un
proyecto, así que el RESTO lo tiene demasiado, como el trabajo de fondo *`POST /projects/{id}/thumbnail-backfill-jobs`.

### Declaró acciones sin orden

*`--json` Los documentos llevan *`allowed_actions`, el cual el *kernel declara para cada superficie:

- *`batch list --json` Puede listar *`repin`, *`create_correction`, *`edit_membership` y *`delete`; cada cual
  es una orden  (*`batch repin`, *`batch correct`, *`batch add-assets` / *`remove-assets`, *`batch delete`).
- *`job` Los documentos listan *`start`, *`pre_label` y *`complete`; todo tres es órdenes.

*MCP *trims *`start` De un trabajo pendiente  *`allowed_actions`, porque  tiene no *`start_job` herramienta: el
primero escribir inicios el trabajo - ver [*mcp.*md](mcp.md#actions-with-no-matching-tool).

### Nombres y formas

*`project create --json` Huellas el proyecto sólo, como el RESTO hace; el *MCP herramienta *`create_project`
regresos *`{project, dataset}`. *`job next --count` (*`-n`) Es *MCP  *`count` y RESTO  *`n`, todo *defaulting a 10. Nombres de parámetro son
por superficie; ve [*mcp.*md](mcp.md#per-surface-names-and-shapes).

## Para colaboradores

Cuatro módulos privados y uno el envase compartido lleva todo unas necesidades de orden:

| | |
| --- | --- |
| *`cli/_errors.py` | Los códigos de salida y *`domain_errors()` |
| *`cli/_workspace.py` | *`WorkspaceOption` y *`opened_workspace()` |
| *`cli/_output.py` | *`JsonOption`, la columna *formatter, *`document()`, *`note()` |
| *`cli/_resolve.py` | *`ProjectOption`; nombre-o-*id la resolución es el *kernel  *`ProjectService.resolve` |
| *`visionset/wire/` | una mano-proyección escrita por recurso - **compartido con el *MCP superficie**, el cual publica las mismas formas (ve *`docs/content/mcp.md`) |

Una orden nueva es un módulo  junto a ellos y una línea de inscripción en *`cli/main.py` - grupos por
*`add_typer`, *bare órdenes por *`app.command("name")(fn)`, el cual es donde  están registrados más que
 en su sitio de definición porque un *decorator allí importaría *`main` y *`main` les importa.
La firma acaba *`json_out: JsonOption = False, workspace: WorkspaceOption = None`, con
*`workspace` **último**. Envolver cada *kernel llamada en *`opened_workspace()` -  compone el abierto, el
cercano y la negativa, y  cierra en un *`finally` así que ningún *`visionset.db-wal` queda rezagado.

**Unos mapas de orden a exactamente una llamada de servicio, y dice tan en su *docstring cuándo él  no.**
*`ingest` Es el único uno aquello  no, y su módulo explica por qué.

**Nunca *`model_dump()` un modelo de ámbito a *`--json`.** Escribir la proyección en *`visionset/wire/`
y añadir el par a *`tests/cli/test_json_contract.py`, el cual afirma clave-para-paridad clave con el
modelo de cable del RESTO. Aquella prueba puede importar ambos *`visionset.wire` y *`visionset.server` porque *`tests/`
es fuera del envase el contrato de independencia rige - los envases ellos tener que no. Una
proyección añadió allí está publicado por el CLI **y** por *MCP, el cual es por qué él es un envase de su
propio más que un módulo privado bajo *`cli/`.

**Un atado el ámbito aplica con un *pydantic *`Field` tiene que ser *mirrored en el *Typer opción**, o
la negativa llega como *traceback: un *pydantic *`ValidationError` y un *bare *`ValueError` no es
*`VisionSetError`s y *`domain_errors()` intencionadamente no coge tampoco. *`--jobs-of` Lleva
*`min=1`, y *`--split` es *parsed a un *`SplitRecipe` dentro de un *`try`.

Las órdenes están probadas a través de *`typer.testing.CliRunner` contra el reales *`visionset.cli.main:app`, con
*`result.stdout` y *`result.stderr` afirmados por separado.  hay no *`conftest.py` *anywhere en este
repositorio; cada módulo declara su propio *fixtures, incluyendo un *autouse uno aquello aclara
*`VISIONSET_WORKSPACE` así que un desarrollador con él exportado coge CI  resultados. **Uso
*`monkeypatch.setenv(VAR, "")` si cualquier orden los ejercicios de módulo pueden escribir *`os.environ`, y
*`delenv(VAR, raising=False)` *otherwise** - *`delenv` récords ningún deshacer cuándo la variable era ya
ausente, así que un escrito uno filtra a cada módulo más tardío. Sólo *`server` lo escribe hoy.

**Un módulo de prueba  *basename tiene que ser único a través del entero *suite.** Sin *`__init__.py` *anywhere,
*pytest importaciones un módulo de prueba bajo su *bare *basename, así que *`tests/cli/test_batches.py` junto a
*`tests/server/test_batches.py` es un error de colección más que dos módulos - cuál es por qué el CLI
unos son *`test_<noun>_commands.py`. Privado *helpers es exime: *`tests/cli/_flow.py` y
*`tests/server/_flow.py` convivir porque  están importados por su ruta salpicada llena, el cual PEP 420
*namespace los envases resuelven.

*`tests/cli/_flow.py` Paseos el CLI hasta un dado *rung *por invocar el CLI*, así que el *ladder se es
debajo prueba en el camino arriba. #Ci carreras el completos *workflow a través del instalados CLI en
*`examples/cli_end_to_end.sh`.
