# Recuperando un *workspace

Qué para hacer cuando algo ha ido mal con un *workspace, o antes de que algo puede: atrás él arriba,
lo comprueba, restaurarlo, *upgrade lo y rodar el *upgrade atrás, y recuperar de un disco lleno, un rechazado
escribe, una lima averiada o un proceso que fue asesinado *mid-operación. Cada sección dice lo que *VisionSet
hace en su propio y qué queda a ti. Cómo cada obras de mecanismo es en las páginas enlazaron de él;
esta página es el procedimiento .

*VisionSet Es local-primer: uno *workspace directorio encima una máquina, servido por un proceso de servidor.
Nada aquí ofrece replicación, *failover o disponibilidad alta.

## Antes de que  tocas un averiado *workspace

1. **Parón todo aquello lo tiene abierto** - el servidor, y cualquier CLI o *MCP el proceso señalado en él.
2. **Copia el directorio entero aparte** con *`cp -a`, incluyendo *`visionset.db-wal` y
   *`visionset.db-shm` si  existen. El escribir-adelante el registro aguanta dato comprometido que no es en
   *`visionset.db` todavía, así que copiando la base de datos sólo lo pierde.
3. **Nunca eliminar *`visionset.db-wal`**, y nunca eliminar cualquier cosa bajo *`blobs/`, el cual es el
   dato .

 hay no en-reparación de sitio. Un averiado *workspace está reemplazado por restaurar una copia de seguridad a un directorio
fresco, nunca por escribir sobre un *workspace - ver
[Un *workspace la copia de seguridad es un verificado *directory](architecture/decisions/a-workspace-backup-is-a-verified-directory.md).
Un *workspace aquello es intacto pero cuyo *schema ido a la deriva puede ser
[recuperado a un nuevo *directory](#a-workspace-whose-schema-drifted).

## Atrás arriba

```bash
visionset workspace backup /mnt/backups/road-signs-2026-11-30
```

*MCP: *`backup_workspace`.  hay sin descanso ruta y ningún control de navegador: una copia de seguridad lee y escribe
directorios en la máquina que controles el *workspace.

- Seguro mientras un servidor está corriendo. La base de datos está copiada como uno compatible *snapshot, escribir-adelante
  el registro incluido.
- El destino no tiene que existir o tiene que ser vacío, y tiene que ser fuera del *workspace. Puesto lo encima
  otro disco: aquello es qué protege en contra perdiendo este un.
- La copia de seguridad aguanta *`visionset.db`, *`blobs/`, *`exports/` y *`backup-manifest.json`.  Deja fuera de
  *`uploads/`, un *pre-liberar *`models/` directorio, *`.ui-session`, *`backups/` y *temporaries, ninguno
  del cual es *workspace contenido. No ha escenificado carga y #ninguno pesos de modelo, los cuales viven en el
  usuario  *Hugging Cara *cache y nunca en un *workspace: un restaurado *workspace mantiene cada conexión está
  clavada modelo y revisión , y en una máquina cuyo *cache les carece de  pusiste la conexión arriba
  otra vez ([*fetching *weights](inference.md#fetching-weights)).
- No abre o emigrar el *workspace, así que  obra en un *workspace esta complexión emigraría.

Detalles: [*workspaces.*md](workspaces.md#backup-verify-and-restore).

## Verifica

```bash
visionset workspace verify /mnt/backups/road-signs-2026-11-30   # a backup
visionset workspace verify                                       # the current workspace
```

*MCP: *`verify_workspace`. Una copia de seguridad es *re-*hashed lima por lima contra su manifestar. Un *workspace tiene
cada *blob *re-*hashed contra su nombre, cada *blob los nombres de base de datos buscaron, y la base de datos
corrida a través de *`PRAGMA integrity_check`, en un leído-conexión única - nada está emigrado o escrito.

La respuesta es un informe  - *`missing`, *`mismatched`, *`unexpected`, *`database` y *`ok` - y las #CLI
**salidas 1 cuando cualquier cosa no empareja**, tan *`verify ... && echo intact` obras en un guión. Un
cerrado *workspace está leído sin una cerradura, así que un servidor que los inicios que escriben durante el control lo puede
hacer el informe avería aquello no es allí: corrido lo otra vez antes de obrar en un hallazgo.

## Restaura

```bash
visionset workspace verify /mnt/backups/road-signs-2026-11-30
visionset workspace restore /mnt/backups/road-signs-2026-11-30 ~/datasets/road-signs-restored
```

*MCP: *`restore_workspace`. La copia de seguridad está verificada primero y cualquier hallazgo rechaza el restaurar con
*`BACKUP_VERIFICATION_FAILED`, antes de que cualquier cosa está escrita. El destino no tiene que existir o tiene que ser
vacío (*`RESTORE_DESTINATION_REFUSED`), así que un restaura puede nunca *overwrite un *workspace: restaura junto a
él, parón el servidor, entonces intercambio los dos directorios tú. Una copia de seguridad tomada por un más tardío *VisionSet
es *`WORKSPACE_FORMAT_TOO_NEW`. Una copia de seguridad de un más viejo uno está restaurado como  es y emigra, después de
su propio *pre-copia de seguridad de migración, el primer tiempo  está abierto.

## *Upgrading

Parón el servidor e instalar la versión nueva. El primer tiempo  abre un *workspace escrito por un
más viejo un, él:

1. **Ensaya la migración** en una copia de la base de datos en el directorio provisional del sistema, así que un
   *workspace lo puede no *upgrade está rechazado antes de que cualquier cosa está escrita a él;
2. **Marcas seguro nada más lo tiene abierto** - un servidor, un CLI o *MCP orden, otro programa - y
   residuos con *`WORKSPACE_BUSY` si algo hace;
3. **Espaldas el *workspace arriba** a
   *`<workspace>/backups/pre-migration-v<old>-to-v<new>-<UTC time>-<suffix>/`, con *blobs y
   publicados exporta duro-enlazado dónde el sistema de lima deja;
4. **Emigra él en sitio**, en una transacción.

Si cualquiera de estos falla, el *workspace queda en su generación vieja, sin cambios. Una migración fallada
deja su copia de seguridad detrás, y el próximo abierto toma otro antes de que  prueba otra vez. Un más viejo
*VisionSet [rechaza un emigrado *workspace](#opening-a-migrated-workspace-with-an-older-visionset).
*Pre-Copias de seguridad de migración nunca son eliminadas
automáticamente; elimina uno tú una vez ya no necesitas volver. Porque su *blobs es enlaces
duros,  comparte el *workspace  disco: para una copia en otro lugar, corrido *`visionset workspace backup` después de
instalar la versión nueva y antes de que cualquier cosa abre el *workspace.

Un *workspace lleva dos marcadores, y el *upgrade escribe ambos en su una transacción:
*`format_version` (en *`_visionset_meta`), el cual cada complexión lee, y el *Alembic revisión
(*`alembic_version`), el cual un *workspace escrito antes del *Alembic *baseline no tiene hasta que  es
*upgraded. El *upgrade está dibujado en [persistencia.*md](persistence.md#the-upgrade-start-to-finish).
Sólo *SQLite se mantiene como la base de datos.

*Workspaces Escrito por 0.0.1*b1 a 0.0.1*b6, por 0.1.0, por 0.2.0 y por 0.3.0 está probado a *upgrade, de *fixtures reconstruido de cada etiqueta (*`tests/kernel/test_workspace_upgrade.py`). El sello en el nombre de una copia de seguridad y
manifestar dice qué complexión lo escribió:

| Escrito por | *`format_version` |
| --- | --- |
| 0.0.1*b1, 0.0.1*b2 | 12, de la numeración 0.0.1*b3 reemplazado - convertido cuándo abierto |
| 0.0.1*b3 | 18 |
| 0.0.1*b4 | 20 |
| 0.0.1*b5 | 26 |
| 0.0.1*b6 | 30 |
| 0.1.0 | 31 |
| 0.2.0 | 37 |
| 0.3.0, 0.3.1 | 45 |

### De 0.1.0

Parón el servidor, instalar la versión nueva, y abrir el *workspace una vez. Migraciones 32 a 40
después de que 0.1.0  generación 31 corrido después del ensayo y el *pre-copia de seguridad de migración, entonces el puente
estampa el *baseline revisión y cada revisión encima  corre. Migraciones 38 a 40 está descrito
debajo [De 0.2.0*](#from-020). Migraciones 32 a 37:

- **32** elimina una anotación cuya geometría aguanta un *NaN o número infinito, con su observación
  de pista, y cae un atributonofinito valor o *default. Nada está reparado. Un *workspace
  escrito por 0.1.0 puede aguantar tal valor sólo si uno estuvo almacenado antes del ámbito lo rechazó, y
  la copia de seguridad mantiene los originales.
- **33** añade la mesa que récords qué modelo hizo una #sello, y deja existir #sello
  sin un récord.
- **34** añade el ordenó fases de un *composite #sello; existiendo las filas leídas como ninguna fase.
- **35** deja uno vivo *pre-el marcaje corrido por trabajo de anotación. Una lima que controles dos para un trabajo
  mantiene el más viejo *`running` un (más el más viejo *`queued`) y resuelve el otros con una razón,
  *`cancelled` para un *queued fila y *`failed` para un corriendo un; la copia de seguridad mantiene los originales.
- **36** añade la mesa que aguanta el mapa de profundidad una ventaja de imagen puede llevar. Ninguna generación
  más temprana almacenó un, así que nada es *backfilled.
- **37** récords si cada mapa de profundidad estuvo medido, importado o estimado, y cuántos estimaron
  mapas una emisión dejó fuera. Cada cual existiendo el mapa es *backfilled de su *`source`: uno *shaped
  *`<model_id>@<40 hex digits>` es qué valoración de profundidad escribió y acaece *`estimated`; cada otro
  mapa acaece *`imported`, desde entonces nadie declaró  midió. Una fila de emisión lee la cuenta excluida
  como 0, el cual es cierto de cada emisión publicada antes de que.

La emisión manifiesta no lleva el récord de modelo, tan migraciones 33 y 34 movimiento ningún manifestar *hash. Una emisión que controles un mapa de profundidad está escrito como manifiesta versión 17; las emisiones sin una mantienen su versión y bytes. Para volver,
restaurar el *pre-copia de seguridad de migración e instalar la complexión que lo escribió, tan abajo; *`0.1.0` es
*`python -m pip install "visionset==0.1.0"`.

### De 0.2.0

Parón el servidor, instalar la versión nueva, y abrir el *workspace una vez. Un *workspace escrito por 0.2.0
está estampado formato 37 y tiene no *`alembic_version` mesa. Después del ensayo y el *pre-copia de seguridad
de migración, migraciones 38 a 40 carrera, entonces el puente estampa el *baseline revisión, entonces cada revisión
encima lo:

- **38** añade cómo una #sello aceptada de una propuesta estuvo derivada; existiendo las #sello leídas como no grabados.
- **39** añade la mesa que describe almacenado *embeddings; nada es *backfilled.
- **40** añade la mesa que controles el banco de ejemplo de una clase; nada es *backfilled.

El *baseline la revisión es formato  41 y cambia ninguna mesa. Las revisiones encima lo, a formato 45, el cual 0.3.0 y 0.3.1 acción:

- **42** añade las mesas que control [salvado *curation *views](curation.md); nada es *backfilled.
- **43** añade el piso de confianza una #sello de modelo aclaró; existiendo las #sello leídas como no grabados.
- **44** añade cuánto de su alcance la comparación de vector de una vista salvada leyó; nada es *backfilled.
- **45** añade un récord de las #sello un *pre-*labeled el marco aguantado cuándo las propuestas estuvieron aceptadas encima lo, así que
  deshaciendo la aceptación puede regresar el marco para revisar; nada es *backfilled.

Ambos nombre la copia de seguridad *`pre-migration-v37-to-v45-...`.
Para volver, restaurarlo e instalar 0.2.0 como abajo.

### De 0.3.0

0.3.1 escribe el mismo formato, 45, así que abriendo un 0.3.0 *workspace emigra nada y toma ninguna copia de seguridad.
Parón el servidor, instalar la versión nueva y empezarlo otra vez.

0.3.0 puede abrir el *workspace otra vez, con una excepción. Un [*recipe](preprocessing.md) que versión de usos 2
de *`rotate` es desconocido a 0.3.0, y uno tales parones de receta él de leer cualquier receta de aquel proyecto.
0.3.1 escribe que versión en la Clasificación *preset y siempre que **Tilt* está cambiado encima en el
navegador, cualquier cosa el color de esquina. Antes de volver, eliminar aquellas recetas con 0.3.1.

### Rodando un *upgrade atrás

La manera atrás es el *pre-copia de seguridad de migración. La obra hecha después del *upgrade no es en él.

```bash
# with the new version still installed: it has the restore command, and restoring does not migrate
visionset workspace verify ~/datasets/road-signs/backups/pre-migration-v20-to-v26-20261130T091500Z-1a2b3c4d
visionset workspace restore ~/datasets/road-signs/backups/pre-migration-v20-to-v26-20261130T091500Z-1a2b3c4d \
    ~/datasets/road-signs-v20

# then go back to the build that wrote format_version 20
python -m pip install --pre "visionset==0.0.1b4"
cd ~/datasets/road-signs-v20 && visionset server
```

El restaurado *workspace controles exactamente los marcadores  tuvo antes del *upgrade: el viejo
*`format_version` y, para un *workspace escrito antes del *Alembic *baseline, ningún *`alembic_version`
mesa. La complexión que escribió  lo abre tan  es, y la complexión nueva *upgrades lo otra vez en su próximo
abierto, después de otra copia de seguridad. El nombre de la copia de seguridad y manifestar llevar el viejo *`format_version`; el
manifestar es *`visionset_version` es la complexión que tomó la copia de seguridad, así que escoge la emisión para instalar
de la mesa encima, no de aquel campo.

Mantener el emigró *workspace hasta el restaurado uno está confirmado para obrar. Abriendo el directorio
restaurado con la versión nueva otra vez lo emigra otra vez, después de otra copia de seguridad.

### Abriendo un emigró *workspace con un más viejo *VisionSet

 hay no *downgrade, y una complexión más vieja no prueba uno.  Lee *`format_version`, lo encuentra
más nuevo que  entiende, y residuos con *`WORKSPACE_FORMAT_TOO_NEW` antes de que escritura cualquier cosa:

```text
workspace format_version 45 is newer than this VisionSet understands (max 37); it was written either
by a later VisionSet, which opening it needs, or by one whose generations were numbered differently,
which no build will open
```

La negativa escribe nada y toma ninguna copia de seguridad; una lima dejó en *WAL modo por un *unclean el cierre todavía
puede tener su registro leído y *checkpointed, el cual es *SQLite está haciendo, no un *upgrade. Una complexión nueva
rechaza un *workspace que nombres una revisión no embarca, en un formato  sabe, con
*`WORKSPACE_SCHEMA_MISMATCH`; el mismo código cubre un sello por encima de la gama de legado sin revisión
grabó, y una revisión cuyo formato no es el almacenado un (los dos marcadores discrepan). Cualquier manera el remedio es para abrir él con el *VisionSet aquello
lo escribió o un más tardío un, o para restaurar una copia de seguridad tomada antes de la migración, tan encima.

## Cuándo residuos abiertos

Una negativa en hojas abiertas el *workspace  dato como  era. Las #CLI huellas el mensaje como su
errordeuna líneas y sale 1. Encima RESTO, *`WORKSPACE_BUSY`, *`WORKSPACE_FORMAT_TOO_NEW`,
*`WORKSPACE_SCHEMA_MISMATCH`, *`WORKSPACE_DISK_FULL` y *`WORKSPACE_NOT_WRITABLE` publicar su
mensaje; para el otros el mensaje lleno es en el registro del servidor bajo el *`incident_id` la respuesta
lleva ([*api.*md](api.md#the-5xx-contract)).

| Código | Qué  significa | Qué para hacer |
| --- | --- | --- |
| *`WORKSPACE_FORMAT_TOO_NEW` | Un más tardío *VisionSet lo escribió, o uno aquello numeró sus generaciones de manera diferente. La lima es sin cambios y ninguna copia de seguridad está tomada. | Instalar la versión que lo escribió, o un más tardío un; una complexión más vieja rechaza un emigrado *workspace de este modo ([*details](#opening-a-migrated-workspace-with-an-older-visionset)). Si el mensaje dice que la numeración difiere, ninguna complexión lo abrirá. |
| *`WORKSPACE_SCHEMA_MISMATCH` | El *schema no es el sus nombres de sello: una migración encontrada una mesa o la columna que pierde, en un *workspace abajo formato 26, *`frame_occurrence` o *`track_observation` tiene una definición alterada, o una columna, índice o provocar *VisionSet no declara, un 0.0.1*b1 o 0.0.1*b2 *workspace mesas de controles o columnas aquellas complexiones no escribieron (o carece de unos ellos ), la conversión no lo podría llevar intacta, la revisión almacenada es una  esta complexión no embarca, un sello por encima de la gama de legado tiene ninguna revisión grabó, o la revisión y el sello discrepan. Rechazado durante el ensayo, antes de cualquier copia de seguridad. | Mantiene utilizar la complexión que lo escribió, o crear un nuevo *workspace e importar el dato otra vez. El mensaje nombra la primera diferencia, y *`visionset workspace check` todo de ellos; si  informa el *workspace recuperable, [recupera *it](#a-workspace-whose-schema-drifted) en cambio. |
| *`WORKSPACE_CORRUPT` | La base de datos no es legible, lleva no *VisionSet *schema (ninguna mesa, o mesas pero no *`_visionset_meta`), *`_visionset_meta` no es exactamente uno rema con un entero *`format_version`, más de una revisión está grabada, no aguanta exactamente uno *workspace fila, falla su control rápido o un tono extranjero (un 0.0.1*b1 o 0.0.1*b2 lima), o *`blobs/` o *`exports/` controles un enlace simbólico la copia de seguridad no seguirá. | Ve [Un averiado *workspace](#a-damaged-workspace). Para un enlace simbólico, reemplaza él con las limas  señala en. |
| *`WORKSPACE_BUSY` | Otro proceso aguantó el pasado de base de datos el 5 *s ocupado *timeout mientras  era copiado para el ensayo o la copia de seguridad; o, para un *workspace que necesidades *upgrading, cualquier cosa más lo tuvo abierta, o  cambió mientras  era abrió. Nada estuvo escrito. | Parón el otro proceso - un servidor, un largo CLI orden, otro programa que aguanta la lima - y abrir otra vez. |
| *`WORKSPACE_DISK_FULL`, *`WORKSPACE_NOT_WRITABLE` | el directorio provisional del ensayo, o *`backups/`, tiene ninguna sala o los residuos escribe. El mensaje nombra qué. | Ve [Un lleno *disk](#a-full-disk) y [Un rechazado *write](#a-refused-write). |
| *`BACKUP_DESTINATION_REFUSED` | *`backups/` Es una lima, o el directorio de la copia de seguridad ya existe. | Movimiento la lima nombró *`backups` aparte y abrir otra vez. |
| *`BACKUP_VERIFICATION_FAILED` | El *pre-migración *snapshot falla *SQLite  control rápido, o un *blob no empareja su nombre. Ninguna copia de seguridad estuvo mantenida y nada estuvo emigrado. | Tratar el *workspace como averió: [Un averiado *workspace](#a-damaged-workspace). |
| *`NOT_A_WORKSPACE` | Ningún *`visionset.db`, o el directorio es una copia de seguridad . | Punto en el *workspace, o restaurar la copia de seguridad primero. |

## Un *workspace cuyo *schema fue a la deriva

Una complexión que nunca fue liberado puede dejar un *workspace con una columna o un índice ninguna emisión
declara. Abriendo  está rechazado con *`WORKSPACE_SCHEMA_MISMATCH`, a pesar de que ningún dato sufre menoscabo.

```bash
visionset workspace check ~/datasets/road-signs
visionset workspace recover ~/datasets/road-signs ~/datasets/road-signs-recovered
```

*`check` Nunca escribe el *workspace:  copia la base de datos al directorio provisional del sistema y
prueba el *upgrade allí.  Sale 0 cuándo esta complexión abre el *workspace y 1 cuándo él  no, e
informa un resultado:

| Resultado | Qué  significa | Qué para hacer |
| --- | --- | --- |
| *`current` |  abre tan  es. | Nada. |
| *`upgradable` |  Abre, después de una copia de seguridad y un [*upgrade](#upgrading). Otro procesa aguantar lo todavía puede rechazar que con *`WORKSPACE_BUSY`. | Abierto lo. |
| *`recoverable` | No abre, y cada diferencia es una  *`recover` reparaciones. | Corrido *`recover`. |
| *`refused` | No abre y no puede ser recuperado. El informe da la negativa y, para un ido a la deriva *schema, cada diferencia que recuperación de bloques. | Seguir la fila de la negativa [*above](#when-open-refuses). |

*`recover` Escribe un nuevo *workspace y deja la fuente como  era.  Cae una columna esta complexión no
declara sólo cuándo cada fila aguanta *`NULL` en él, y gotas o reconstruye índices que difiere; entonces
él *upgrades la copia al formato de esta complexión. Cualquier cosa más - un *undeclared columna que controles un
valor, una mesa extra o desaparecida, una columna cambiada, un gatillo, rema que pausa un índice único
reconstruido - residuos la recuperación con *`WORKSPACE_SCHEMA_MISMATCH`, nombrando cada, y publica nada.
Un *workspace aquello abre está rechazado con *`WORKSPACE_RECOVERY_NOT_NEEDED`.

 Copia lo que un [*backup](#back-up) copias. Dos cosas sobre las limas lorechazan:

- *`WORKSPACE_CORRUPT`: Un *blob los nombres de base de datos falta, o *`blobs/` o *`exports/` es un enlace, no
  es un directorio, o aguanta algo aquello no puede ser leído. *`check` Informes igual. Puesto las limas
  atrás, de una copia de seguridad si  hay uno, entonces probar otra vez.
- *`BACKUP_VERIFICATION_FAILED`: Un *blob no empareja su nombre. *`check`  No *hash *blobs, así que
  no informa esto.

*`visionset workspace verify` Listas cada desaparecidos o averió *blob. El destino no tiene que existir o tiene que ser vacío, y tiene que ser fuera de la fuente. Mantener la fuente hasta
el recuperado *workspace está confirmado para obrar.

Tampoco necesidades de orden para escribir la fuente, así que un leído-monte o copia únicos obras. Si el *workspace fue
asesinado mientras abierto, su escribir-adelante registro o *rollback la revista está leída y dejado como  era; *SQLite puede
crear *`visionset.db-shm` junto a la base de datos.

## Un disco lleno

*`WORKSPACE_DISK_FULL`. Nada sufre menoscabo: el escribir aquello pegó  estuvo rodado atrás o su
medio-la lima escrita sacó. Espacio libre en el disco los nombres de mensaje, entonces repetir la operación -
para un trabajo, lancha él otra vez; para un fallado *ingest, *resume lo.  No espacio libre por eliminar de
*`blobs/`. *`uploads/` Y *`exports/` es reproducible y seguro de eliminar.

El *upgrade el ensayo necesita tres tiempo la medida de la base de datos y su escribir-adelante el registro libre en
el directorio provisional del sistema, no en el *workspace  disco. Cuándo aquello es el disco  que es espacio lleno , libre allí o
señalar *`TMPDIR` en un más grande uno para el abierto.

Una cuota (*`EDQUOT`) en la lima de base de datos está informada por *SQLite como disco I/*O error y llega tan
*`WORKSPACE_CORRUPT`. Si un *workspace en una cuota-corrupción de informes de volumen limitada, control la cuota
primero. Detalles: [persistencia.*md](persistence.md#when-a-write-fails-disk-full-and-permissions).

## Un rechazado escribe

*`WORKSPACE_NOT_WRITABLE`: Un error de permiso o un leído-sistema de lima única. El mensaje nombra la
parte que rechazado - base de datos, *blob tienda, exportaciones, carga, una copia de seguridad o restaurar destino, o el
directorio provisional - y nunca una ruta. Marca seguro el usuario que corre *VisionSet posee el *workspace
y todo debajo él (*`chown -R`), y que el volumen no es montó leído-único, entonces repetir
la operación. Nada sufre menoscabo.

## Un averiado *workspace

*`WORKSPACE_CORRUPT` Es el error para un *workspace que no puede ser utilizado para una razón que espera no fijará
: una base de datos ilegible, un disco I/*O error, un *schema aquello no es *VisionSet es.

1. Hacer los tres pasos en [Antes de que  tocas un averiado *workspace](#before-you-touch-a-damaged-workspace).
2. Carrera *`visionset workspace verify` encima lo. Él nunca residuos para daño;  informa qué *blobs falta
    o cambiado y lo que *`integrity_check` dice sobre la base de datos.
3. Verificar vuestra la mayoría de copia de seguridad reciente, entonces restaurar él a un directorio fresco y servir que uno.
   La obra hecha después de la copia de seguridad está perdida; el informe de paso 2 dice qué *blobs difiere.

Un *pre-copia de seguridad de migración bajo *`backups/` es una copia de seguridad como cualquier otro y puede ser restaurado la misma
manera.

## Obra interrumpida

Un proceso asesinado *mid-la operación nunca deja un medio-transacción aplicada, y nunca deja una lima
en parte escrita en una ruta dentro del *workspace que *VisionSet lee o sirve. Qué  puede dejar, y el remedio:

| Interrumpido | Qué queda | Qué para hacer |
| --- | --- | --- |
| Un trabajo de fondo, por un servidor retoma | La fila de trabajo *`failed` con "el servidor parado mientras este trabajo corría". Un trabajo idempotente - exportación, descarga de peso, control de integridad, *thumbnail *backfill, *pre-marcaje - es *queued otra vez como fila nueva automáticamente. | Nada para aquellos. Para un *ingest, ve abajo. |
| Un *pre-etiquetar corrido, por su proceso que es asesinado (un *inline CLI o *MCP carrera, o un servidor que aguanta un *dispatched un) | La fila *`running`, su *`worker` nombrando el proceso muerto como *`<kind>:<host>:<pid>:<start>:<machine>`; los marcos estancia introducida ya *`pre_labeled`. | Nada cuando el proceso es *provably ido en esta máquina: la lancha próxima sobre el trabajo, o el inicio de servidor próximo, lo resuelve *`failed`, y la fila de un dueño vivo queda sólo. Un servidor  *dispatched la carrera que lee *`unknown` está resuelto por el inicio de servidor próximo también. Cuándo un *inline carrera  *`pre_label_run.owner_liveness` lee *`unknown` (la fila nombra otra máquina o procesar *namespace, la #programa rechazó la sonda, o ningún tiempo de inicio estuvo grabado), nada lo resuelve automáticamente: control que el proceso realmente no está corriendo, entonces abandonar él con *`visionset job abandon-pre-label JOB_ID --run RUN_ID --owner OWNER` o *`POST /jobs/{job_id}/pre-label/abandon?confirm=true`, dando el corrido *id y dueño exactamente tan leído. Aquello resuelve la fila *`failed` con *`PRE_LABEL_RUN_ABANDONED`, mata nada, y mantiene cada marco introdujo; la lancha próxima *resumes qué es todavía *unlabeled. Tener que la carrera vieja todavía #estar yendo, su luego escribir está rechazado *`PRE_LABEL_RUN_SUPERSEDED` y  para. Hasta la fila está resuelta, unas esperas lanzadoras equivalentes para él y un diferente uno está rechazado *`PRE_LABEL_RUN_CONFLICT`. Apoyado para uno *workspace encima una máquina; ve [la arquitectura de trabajos *page](architecture/backend/jobs.md#run-ownership-recovery-and-the-fence). |
| Un trabajo de fondo, por su trabajador que es matado mientras el servidor corre | La fila de trabajo *`failed`, y cualquiera otro trabajo que corre en el grupo en aquel momento *`failed` también; ningún automático *retry. El servidor reemplaza el grupo de trabajador, tan los trabajos lanzados o todavía *queued después corridos normalmente. | Lanzador el falló trabajos otra vez. Ningún retomar está necesitado. |
| Una carrera de seguir, cuándo *MLflow siguiendo es en | Un corrido en el servidor de seguir se puede quedar *`RUNNING`: su cercano es *queued detrás del trabajo y está perdido si el proceso es asesinado antes de que  está enviado. *VisionSet Prueba una vez para cerrar un corrido de un trabajador perdido o un servidor retomado como *`FAILED`. | Nada en *VisionSet. La fila de trabajo es autoritaria; tratar un *`RUNNING` carrera sin trabajo vivo como abandonado. Ve [*tracking](tracking.md#runs-left-open). |
| Un *ingest, por un accidente | El *`ingest_job` la fila enganchada en *`running`, el cual nada *resumes; *blobs ya almacenado, posiblemente ventajas en ningún lote. | *Ingest La fuente otra vez - el mismo *`visionset ingest` línea, *`POST /sources/{id}/ingest-jobs`, o el navegador. Nada está creado dos veces. Ve [*ingest.*md](ingest.md#what-a-run-that-fails-partway-leaves). |
| Un *ingest aquello fallado (su fila lee *`failed`) | los contadores y el informe de La carrera donde  paró. | Fijar la causa, entonces *resume lo encima su fila propia: *`POST /ingest-jobs/{id}/resume`, o ***Resume** en el navegador. |
| Un trabajo de exportación | La cremallera anterior y directorio, *untouched; *`.tmp-` entradas junto a ellos. | Nada después de un retomar, el cual *re-*queues lo. *Otherwise Lancha él otra vez. El inicio-arriba la porra limpia el *temporaries. |
| Una exportación a vuestro directorio propio (CLI *`--out`, *MCP *`dest`) | Un directorio en parte escrito. | Lo elimina, o escoger un fresco un, y exportación otra vez. |
| Un cargar | *`uploads/.staging-<hex>` y *`uploads/.parts-<hex>`. Nada está registrado encima les. | Carga otra vez. El inicio de servidor próximo saca las sobras una vez  son 24 horas  viejos. |
| Un servidor-vídeo de lado *ingest | Un vídeo abierto-holding de sesión de la importación escenificó marcos, posiblemente *`uploads/.video-<hex>` (RESTO), y un *`visionset-video-` directorio en el sistema directorio provisional. Ninguna ventaja. | *Ingest El clip otra vez. La sesión está barrida tan abandonada después de un día; el vídeo próximo-*ingest cargar o inicio de servidor saca un clip ningún *queued nombres de trabajo; el directorio provisional es el sistema operativo  es para aclarar. |
| Publicando una emisión, promoviendo un lote | Nada: cada cual es una transacción , rodó atrás. Un publica puede dejar su manifestar *blob sin libera nombrar lo, el cual es *harmless. | Lo repite. |
| Una migración en abierto | Nada: la transacción de migración rodó atrás y el *workspace mantiene su generación vieja. El *pre-copia de seguridad de migración puede ser allí. | Abierto otra vez. Otra copia de seguridad está tomada primero. |
| Un *pre-copia de seguridad de migración | Un escondido escenificando directorio bajo *`backups/`; el *workspace *unmigrated. | Abierto otra vez, y sacar el directorio de escenificar. |
| *`workspace backup`, *`workspace restore` o *`workspace recover` | Un escondido *`.<name>.tmp-<32 hex>` directorio junto al destino; nada en el destino. | Lo saca y correr la orden otra vez. |
| Un vídeo importa | Una sesión en *`open`, aguantando qué había llegado. | Ve [*ingest.*md](ingest.md#a-video-import-that-stops-halfway-leaves-a-session-not-a-partial-batch). |

## Sobras nada saca

Cuándo unos inicios de servidor  saca el *blob, exportación y cargar *temporaries un proceso asesinado dejó,
una vez nada les ha tocado para 24 horas, y  rebautiza un directorio de exportación retirado solitario espalda
([persistencia.*md](persistence.md#temporary-files-a-killed-process-leaves-behind)). Nada saca
las entradas abajo. Cada cual está sacado por su escritor cuándo aquel escritor falla normalmente, tan sólo un proceso
asesinado deja uno, y ninguno de ellos es nunca leído como datos. Les elimina a mano una vez eres seguro el escritor
 no está corriendo.

| Entrada | Donde | Seguro de eliminar cuando |
| --- | --- | --- |
| *`.<name>.tmp-<32 hex>/` | junto a un *`workspace backup`, *`workspace restore` o *`workspace recover` destino | ninguna copia de seguridad, restaura o la recuperación a aquel destino está corriendo |
| *`.pre-migration-v<old>-to-v<new>-<time>-<suffix>.tmp-<32 hex>/` | *`<workspace>/backups/` | nada está abriendo el *workspace |
| *`visionset-upgrade-check-*/` | el directorio provisional del sistema (*`$TMPDIR`, normalmente *`/tmp`) | nada está abriendo un *workspace |
| *`visionset-check-*/` | el directorio provisional del sistema | ningún *`workspace check` está corriendo |

Un directorio de copia de seguridad escondido incluso puede aguantar un manifestar, si el matar vino después de que  estuvo escrito y
antes del rebautizar:  es todavía no una copia de seguridad acabada. Lo elimina y atrás arriba otra vez más que
rebautizar él a sitio.

Nunca eliminar *`visionset.db-wal` o *`visionset.db-shm`:  son parte  de un abiertos *workspace, y los
puntos de asistencia abiertos o cercanos próximos les.

## Límites, declaró

- **Un servidor por *workspace está documentado, no aplicado.** Ninguna lima de cerradura, arrendamiento o *heartbeat
  parones un segundo *`visionset server` en el mismo *workspace, y su inicio-arriba la porra falla el primer
  servidor está corriendo trabajos. Corrido uno; si  empezaste un segundo, lo para y lanzar el los trabajos de primer un
  otra vez. Ve [*workspaces.*md](workspaces.md#one-server-per-workspace).
- **No retención automática.** Nada elimina *pre-copias de seguridad de migración, publicó exportaciones, escenificados
  carga o *blobs.
- **No *downgrade migración.** Volviendo está restaurando una copia de seguridad tomada antes del *upgrade.
- **Ninguna reparación en sitio.** Un averiado *workspace está reemplazado de una copia de seguridad; uno cuyo *schema ido a la deriva
  es [recuperado a un nuevo *directory](#a-workspace-whose-schema-drifted).
