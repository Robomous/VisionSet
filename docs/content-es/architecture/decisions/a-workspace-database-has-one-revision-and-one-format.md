# Un *workspace la base de datos tiene una revisión y un formato

Estado: **aceptado** ([#1859*](https://github.com/Robomous/VisionSet/issues/1859), bajo la épica
[#1858*](https://github.com/Robomous/VisionSet/issues/1858)). Esta página es el contrato  los asuntos más tardíos de
la épica implementaron.  Estuvo escrito antes del *cutover, tan "hoy" y "(hoy)" abajo marcar
qué aguantado entonces, algunos del cual quieto hace; [*persistence](../../persistence.md#migrations-and-format_version)
y [Recuperando un *workspace](../../recovery.md#upgrading) describir el comportamiento ahora en vigor.

Dos marcadores viven en uno *SQLite lima: *`_visionset_meta.format_version`, el cual cada
*VisionSet la complexión lee, y *`alembic_version.version_num`, el cual sólo construye aquello lleva *Alembic
leído. Esta página fija cómo  narran, de modo que ninguna complexión - más viejo o más nuevo - cambios el *schema o
dato de una lima cuyos marcadores  puede no cuenta para.

## Plazos

- **L, la generación de legado final**: la última entrada de *`MIGRATIONS` fusionado antes del *baseline
  tierras de revisión.  Es 40 (*`class_example_bank_entry`, #1857): #1861 congeló la cadena allí y
  mapas el *baseline a 41. 0.2.0 formato embarcado 37; 38 a 40 primer barco en 0.3.0.
- **Un *pre-*Alembic complexión**: cualquier complexión cuyo formato sabido más alto *`P` es como máximo L. Cada emisión hasta
   0.2.0 y cada complexión de *`main` antes del *cutover es uno.
- **Una complexión dirigida**: una complexión que lleva la cadena de revisión. Su **jefa** es la revisión
  más nueva   embarca, y ***Fh** es el formato los mapas de jefa a.
- **El *baseline revisión**: la primera revisión. En una base de datos vacía  crea exactamente el
  *schema de generación de legado L, de sus operaciones propias.

## Una revisión-a-mapeo de formato

- **Una mesa cifradamente es la potestad.** Una mesa ordenada de *`(revision id, format_version)`
  dentro del adaptador de persistencia, junto a las revisiones. Nada más - una lima de revisión, un
  *docstring, una copia de seguridad manifiesta - estados el formato de una revisión.
- ** Es total  sobre la cadena y un-manera.** Cada revisión en el *packaged la cadena parece en él
  exactamente una vez; el formato está leído de la revisión, nunca la otra manera. Un número de formato
  nunca selecciona qué revisión para correr.
- **La cadena es lineal.** Uno encabeza, ninguna rama y ningún fusionar revisiones: dos revisiones escritas en paralelo
   está resuelto por *re-*parenting el fusionó segundo, la manera dos legado anexado
  las migraciones son hoy.
- **Aumento de formatos por uno por revisión, empezando encima L.** El *baseline mapas de revisión a *`L + 1`
  (41 en el tiempo de escribir); cada mapas de revisión más tardíos al plus de formato de su padre un, así que
  cada revisión es *distinguishable a cada complexión de *`main`. Una complexión de un *unmerged rama que
  anexó su generación de legado propia *`L + 1` tomaría un *baseline lima como propio; aquello es
  lo que  la congelación abajo impide. Formatos 1 a L pertenece a la cadena de legado para siempre, y #ninguno
  mapas de revisión a uno de ellos.
- **L está derivado, nunca escrito abajo.** #1861 alfileres él con una prueba: la #periodo de la cadena de legado
  *equals L, y el *baseline mapas a *`MIGRATIONS[-1].version + 1`, con L leídos de la lista
  más que un literal, así que una migración de legado fusionada después de la congelación falla que prueba.
- **Ambos movimiento de marcadores en la misma transacción.** Cada cometer que avances *`alembic_version`
  también escribe *`format_version = map(revision)`.  hay no estado comprometido en cuál el marcador
  ha movido y el otro tiene no.
- ***`_visionset_meta` Estancias una fila**, *`id = 1`, con un entero *`format_version`, para cada complexión,
  legado y dirigió igualmente.
- **Una revisión es inmutable una vez fusionado a *`main`**, no sólo una vez liberado, para la razón una migración de legado fusionada nunca es
  editada hoy: un *workspace estampado en él  nunca corrido lo otra vez.

Por qué *`L + 1` para el *baseline, a pesar de que  cambia no *schema: el formato es el marcador único  un
*pre-*Alembic la complexión lee, y  rechaza una lima estampada por encima de su propio *`P` con
*`WORKSPACE_FORMAT_TOO_NEW`. Un *baseline estampó L miraría actual a un *pre-*Alembic complexión en L,
el cual abriría y escribir una lima dirigida como si  era legado . El formato es el  valla
tales respetos de complexión.

Qué cada complexión , en ambas direcciones:

| Lima | de Legado de la complexión (formato ≤ L, ningún *`alembic_version`) | Dirigió lima, formato ≤ la | lima Dirigida más alta de la complexión, formato por encima de la complexión  más alto |
| --- | --- | --- | --- |
| *Pre-*Alembic, formato más alto *P ≤ L | en o bajo *P: emigra a lo largo de la cadena de legado, tan hoy, y legado de estancias; por encima de *P: *`WORKSPACE_FORMAT_TOO_NEW` | ninguno: cada formato dirigido supera L ≥ *P | *`WORKSPACE_FORMAT_TOO_NEW`. De 0.0.1*b5 la negativa viene antes de que cualquier cosa está escrita; 0.0.1*b1 a 0.0.1*b4 cambio la lima a *WAL primero, reescribiendo la revista-bytes de encabezamiento del modo y nada más |
| Dirigido, formato de jefa *Fh | *bridged y *upgraded a su jefa ([*cutover](#cutover)) | *upgraded a su jefa, o abierto como  es en la jefa | *`WORKSPACE_FORMAT_TOO_NEW` (regla *d), sin cambios |

Una lima sin *`alembic_version` estampado encima L no es legado: en o abajo *Fh  es
*inconsistent (regla *f), encima *Fh  es futuro  (regla *d).

*`format_version` Estancias la versión única cualesquier espectáculos de superficie: nombres de copia de seguridad
(*`pre-migration-v<old>-to-v<new>-…`), la copia de seguridad manifiesta, el restaurar resumen y el demasiado-negativa
nueva todos mantienen leer lo, y *`latest_format_version` acaece *Fh. La revisión *id es el
adaptador  privado *ledger; esta decisión lo añade a ninguna superficie pública.

## Los estados

**Ausente** - no *`visionset.db` - es donde *`init` inicios, y el estado único  obra encima. Cada
lima de existir, un cero-byte o mesa-menos un incluido, está rechazado por *`init` con
*`WORKSPACE_ALREADY_EXISTS`, y un holding de directorio cualquier cosa más es *`WORKSPACE_NOT_EMPTY`
(ambos hoy). *`open` Residuos una lima ausente con *`NOT_A_WORKSPACE` (hoy).

Una lima de existir está clasificada de la evidencia leída en uno transacción leída, así que la evidencia es un
solo *snapshot. La conexión está leída-escribir con *`PRAGMA query_only = ON`, como la copia de seguridad
*snapshot la conexión es hoy - nunca *`mode=ro`, el cual deja *`-wal` y *`-shm` detrás en un *WAL
base de datos, y nunca *`immutable=1`, el cual *skips el escribir-adelante el contenido del registro. La clasificación
emite ningún DDL, ningún sello y ninguna revista-cambio de modo. Qué *SQLite él  - *replaying o
*checkpointing un existiendo *`-wal` lima, y sacando los sidecares cuándo la última conexión cierra
- no es un *VisionSet escribe.

Antes de la base de datos, el abridor cumple lo que *`WorkspaceService.open` ya controles, en este orden
(todo hoy): ningún directorio, o no un directorio, es *`NOT_A_WORKSPACE`; un directorio que aguanta una copia de seguridad
manifiesta es *`NOT_A_WORKSPACE`, porque abriendo lo cambiaría; ningún *`visionset.db` es
*`NOT_A_WORKSPACE`; *`blobs/` aquello no es un directorio es *`WORKSPACE_CORRUPT`. Entonces:

1. La lectura puede fallar tan hoy: entre otros, una lima *SQLite puede no leído es *`WORKSPACE_CORRUPT`,
   uno aguantó pasado el ocupado *timeout es *`WORKSPACE_BUSY`, y una falta de almacenamiento es
   *`WORKSPACE_NOT_WRITABLE` o *`WORKSPACE_DISK_FULL`.
2. Leído los nombres de mesa, cada fila de *`_visionset_meta`, cada fila de *`alembic_version`, y el
   número de filas en *`workspace`.
3. Decide, primer partido gana:

| # | Evidencia | Negativa | Estatal |
| --- | --- | --- | --- |
| una | ninguna mesa en absoluto | **vacía** | *`open`: *`WORKSPACE_CORRUPT`, abre nunca crea (hoy) |
| *b | *`_visionset_meta` ausente, otro presente de mesas (con o sin *`alembic_version`) | ***inconsistent** | *`WORKSPACE_CORRUPT`, ningún *VisionSet *schema (hoy) |
| *c | *`_visionset_meta` controles otro que exactamente una fila, *`id = 1`, con un entero *`format_version` | ***inconsistent** | *`WORKSPACE_CORRUPT` |
| *c2 | *`workspace` controles otro que exactamente uno rema | ***inconsistent** | *`WORKSPACE_CORRUPT` |
| *d | formato por encima de *Fh, cualquier cosa más la lima aguanta | **futura** | *`WORKSPACE_FORMAT_TOO_NEW` (hoy, contra *`FORMAT_VERSION`) |
| *e | no *`alembic_version`, formato ≤ L | **legado** | ninguno todavía; ve abajo |
| *f | ningún *`alembic_version`, formato encima L | ***inconsistent** | *`WORKSPACE_SCHEMA_MISMATCH` |
| g | *`alembic_version` controles otro que exactamente uno rema | ***inconsistent** | *`WORKSPACE_CORRUPT` |
| *h | su revisión no es en la mesa de esta complexión | ***inconsistent** | *`WORKSPACE_SCHEMA_MISMATCH` |
| *i | sus mapas de revisión a un formato otro que el sello | ***inconsistent** | *`WORKSPACE_SCHEMA_MISMATCH` |
| *j | *otherwise: uno revisión sabida cuyo *mapped el formato es el sello  | **dirigió**, en jefa o detrás | ninguno todavía; ve abajo |

Regla *c es nuevo: hoy cero filas es ya *`WORKSPACE_CORRUPT`, pero varias filas hacen la tienda está
leída criar un *untranslated *SQLAlchemy error, y el archivo lee *whichever la fila viene primero.
Regla *c2 movimientos hoy  control adelante: *`open` residuos una lima sin exactamente uno *`workspace` fila
sólo después del ensayo, la copia de seguridad, la revista-cambio de modo y la migración comprometida.
Regla *d precede las reglas de revisión a propósito: una complexión más tardía puede aguantar una revisión esto uno nunca
ha visto, y el formato sólo dice  es más tarde. Una revisión desconocida en un formato esta complexión
*sabe*  (regla *h) no puede ser una complexión más tardía es -  es una cadena  esta complexión no comparte, como
una revisión que existió sólo en un *unmerged rama.

**El legado** cubre cada lima de la cadena numerada: el 0.0.1*b1 y 0.0.1*b2 las limas estamparon 12 de
la numeración más temprana (reconocido por sus mesas, tan *`is_pre_baseline` hace hoy), y cada
generación de 1 a L, el cual incluye 0.1.0 (31) y 0.2.0 (37).

**El sello es una reclamación , y  está comprobado antes de cualquier escribir.** Una lima el abierto escribirá a -
legado, o dirigido detrás de su jefa - está ensayado en una copia fuera del *workspace primero (hoy
*`check_upgrade`); cualquier cosa el real *upgrade criaría, el ensayo cria, y el estado es
***inconsistent** con aquella negativa. Una lima dirigida en su jefa está comparada, leído-único, con la
jefa  *metadata; una mesa desaparecida o la columna es ***inconsistent**, *`WORKSPACE_SCHEMA_MISMATCH`,
criado antes del modo de revista está tocado. Hoy que carreras de comparación después de la revista-cambio
de modo, así que una lima rechazada en *rollback-modo de revista - una copia de seguridad restaurada es una , porque una copia de seguridad
*snapshot está escrito en aquel modo - tiene su encabezamiento reescrito antes de la negativa.

Ningún código de error nuevo está necesitado: un averiado o ausente *ledger es *`WORKSPACE_CORRUPT`, un *ledger que
nombres un *schema la lima no aguanta es *`WORKSPACE_SCHEMA_MISMATCH`, y la lima de una complexión más tardía es
*`WORKSPACE_FORMAT_TOO_NEW`. Las otras negativas un abiertos cria hoy - *`WORKSPACE_BUSY`,
*`WORKSPACE_DISK_FULL`, *`WORKSPACE_NOT_WRITABLE`, *`BACKUP_DESTINATION_REFUSED` y
*`BACKUP_VERIFICATION_FAILED`, del ensayo y la copia de seguridad - es sin cambios. Un *inconsistent
*workspace nunca es reparado, *restamped o "adoptado" dónde  es: el repara  hay escribe un
nuevo *workspace ([recuperación a un nuevo *directory](#recovery-into-a-new-directory)).

```mermaid
stateDiagram-v2
    direction LR
    Absent --> Managed: init runs every revision
    Legacy --> Managed: open rehearses, backs up, bridges, upgrades
    Managed --> Managed: open upgrades to its head
    Legacy --> Inconsistent: the rehearsal refuses
    Managed --> Inconsistent: the rehearsal or the schema check refuses
    Inconsistent --> Inconsistent: refused, unchanged
    Future --> Future: refused, unchanged
```

## Negativa antes de cualquier escribir

Cada negativa encima pasa en el leído-clasificación única o el ensayo, así que  viene antes del
 *pre-copia de seguridad de migración, antes del modo de revista está puesto, antes de cualquier DDL y antes de cualquier sello. Unas
hojas abiertas rechazadas el *workspace  *schema, dato y marcadores como  eran. Hoy dos negativas
venidas después de un escribir: el en-encabezar *schema control, después de la revista-cambio de modo, y el
*`workspace`-control de fila, después de la migración entera; reglas *c2 y el en-control de jefa encima mueve ambos
más temprano. *Retrying Una negativa nunca llena *`backups/`.

**Un abierto en la jefa escribe una cosa como máximo.** Después de que clasificación y el leído-único *schema
control,  pone el modo de revista a *WAL, el cual reescribe el encabezamiento de una lima todavía en
*rollback-modo de revista, como una copia de seguridad restaurada (hoy). Aquello es el sólo escribir un en-encabezar marcas
abiertas.

## El orden de un escribir

Para un abierto aquello tiene que *upgrade:

1. Clasifica, y rechazar tan encima;
2. Ensaya en una copia fuera del *workspace (hoy);
3. Obtener la exclusión de escritor #1863 define, así que no otro proceso escribe al *workspace de ahí
    al cometer;
4. Tomar el verificado *pre-copia de seguridad de migración - si  falla, nada está emigrado y el
   error propio de la copia de seguridad está criado (hoy);
5. Puesto el modo de revista, fuera de cualquier transacción (hoy);
6. *`BEGIN IMMEDIATE`, tomando el escribir cerradura antes de que lectura cualquier cosa los restos de decisión encima;
7. Leído los marcadores otra vez. Si son ahora esta complexión  jefa, comete nada. Si  difieren en
   cualquier otra manera de qué paso 1 leído, corro atrás y residuos con *`WORKSPACE_BUSY`: qué sería
   *upgraded no es qué estuvo ensayado y reculó arriba.  hay no automático retoma; abriendo otra vez
   inicios de paso 1;
8. Corrido qué es pendiente: los pasos de legado desaparecidos y el puente para una lima de legado, entonces las
   revisiones hasta la jefa, con *`alembic_version` y *`format_version` escrito como
   [*below](#ownership-of-the-transaction);
9. Comparar el *schema con la jefa  *metadata, dentro de la transacción, así que un déficit rueda el
   entero *upgrade espalda (hoy las carreras de control después del cometer);
10. *`COMMIT`.

Para *`init`, en una lima ausente: pasos 5 y 6, entonces paso 7 requiere la lima *`init` él creó
para ser mesa quieta-menos (*otherwise *`WORKSPACE_ALREADY_EXISTS`), entonces da un paso 8 a 10 del
*baseline. **Un rechazado *`init` saca nada.** Hoy un fallado *`init` saca *`visionset.db`,
sus sidecares y *`blobs/`, o el directorio entero  creó; aquello deshace puede correr sólo para un
fallo después de este *`init`  la transacción propia empezó crear el *schema, nunca para una negativa en
paso 7, cuya lima pertenece a quienquiera ganó.

La cadena pendiente entera - pasos de legado, puente y revisiones - es **una transacción**, como la
cadena de legado es hoy: una lima es cualquiera  en sus marcadores viejos o en la jefa, nunca en un
punto intermedio ninguna copia de seguridad estuvo tomada para. Hoy dos abridores que corren encima uno archiva es seguro sólo
como efecto de lado del legado *idempotency regla; las revisiones no son requeridas para ser idempotentes, así que
paso 7 es qué mantiene una revisión de correr dos veces.

## Propiedad de la transacción

- **El *kernel  adaptador de persistencia posee el motor, la conexión y la transacción.**
   Emite *`BEGIN IMMEDIATE`, *`COMMIT` y *`ROLLBACK`; *pysqlite  hábito de inaugural una transacción
  sólo antes de que DML es por qué el *`BEGIN` es explícito (hoy). *Alembic Nunca coge un segundo motor o una
  conexión de su propio.
- ***Alembic Está configurado en la conexión después de *`BEGIN IMMEDIATE`.** *Alembic Decide en
  configuración si la conexión es ya en una transacción, y sólo entonces hace su transacción
  propia que maneja un no-*op. Configurado más temprano, *Alembic  *SQLite dialecto, el cual declara DDL
  no-transaccional, empieza y comete una transacción por revisión. La bandera  lee es
  *SQLAlchemy es, el cual un *autobegun conjuntos de conexión sin *SQLite aguantando una transacción, así que el
  adaptador  propio *`BEGIN IMMEDIATE` es lo que marcas la transacción real.
- ***Alembic  versión *bookkeeping las cuentas como el adaptador es escribe.** *Alembic Crea
  *`alembic_version` y lo actualiza después de que cada revisión él, dentro de aquella transacción. El
  adaptador escribe *`format_version` en la misma transacción - después de que cada revisión o una vez antes del
   cometer, #1860  elección - tan en el cometer ambos marcadores nombran la jefa. Una prueba en qué el
  segundo de dos revisiones pendientes falla tiene que encontrar los cambios de la primera revisión y ambos marcadores
  rodaron atrás, por leer la base de datos, no una bandera.
- **Las revisiones son *packaged recursos del adaptador de persistencia**, resuelto del envase
  instalado.  hay no *`alembic.ini`, ningún *`env.py` un usuario descubre o edita, ningún *Alembic orden
  en cualquier *VisionSet superficie, y ninguna configuración de usuario de cualquier clase. *Authoring El utillaje para
  colaboradores es #1866 es y nunca carreras dentro de un *workspace abiertos.
- ***Alembic Y *SQLAlchemy la estancia privada al adaptador.** Tampoco parece en un puerto, un servicio, una
  superficie o el *SDK, y el adaptador crece no conexión pública, *URL u opción de motor.

**Una revisión puede no:**

- Empezar, comete o corro atrás, o liberar un *savepoint no creó;
- emitir una declaración *SQLite residuos o ignora dentro de una transacción: *`PRAGMA journal_mode`,
  *`PRAGMA foreign_keys`, *`PRAGMA locking_mode`, *`VACUUM`, *`ATTACH` o *`DETACH`;
- importar *`_tables`, el *mappers, el ámbito o cualquiera otro *metadata aquello evoluciona. Una revisión clava
  el *schema  opera encima interior él, así que el cambio próximo a *`_tables` no puede cambiar lo que una
  revisión vieja hace;
- reconstruir una mesa de reflejo. *SQLAlchemy No puede reflejar una expresión o índice parcial -
  *`uq_source_project_kind_path_fps_ranges_scale` y *`uq_annotation_asset_classification` es
  dos - así que un reconstruir de reflejo, *Alembic  modo de lote incluido, les cae silenciosamente. Un
  reconstruir nombres su mesa clavada llena y recrea cada índice de su texto propio;
- gota o reconstruir una mesa sin contar y preservando sus filas dependientes. Cada conexión
  pone *`PRAGMA foreign_keys = ON`, bajo qué *`DROP TABLE` *cascades silenciosamente (hoy  regla,
  [el legado congelado *chain](../../persistence.md#the-frozen-legacy-chain));
- escribir *`_visionset_meta` o *`alembic_version` de su código propio;
- leer cualquier cosa pero la base de datos: ningún *blob, lima, variable de entorno, red o modelo *cache;
- definir un *downgrade.  Hay ninguno para correr.

**Los tonos extranjeros se quedan encima para la cadena entera.** *SQLite Está documentado mesa-reconstruir el procedimiento les
gira fuera y corre *`PRAGMA foreign_key_check` antes del cometer. Aquello está gobernado fuera: el cambio
no puede pasar dentro de una transacción, así que  cubriría cada paso de la cadena, y el legado
congelado da un paso corrido en aquella transacción misma y confiar en *cascades - migración 32 elimina una
anotación y su observación de pista va con él. Un reconstruir copias las filas dependientes aparte y
atrás en cambio, como migración 26 .

*SQLite Carreras *`ALTER TABLE`, *`CREATE` y *`DROP` dentro de una transacción y les rueda atrás con él,
el cual es qué deja la cadena es una transacción . Sus límites son las declaraciones  listó encima y
*`ALTER TABLE`  vocabulario estrecho, el cual es por qué reconstruye existe en absoluto.

## *Rollback Es un restaurar

- **No *downgrade revisiones, y ninguna reparación en sitio.** Unos movimientos de lima adelante o está rechazado, y una
  reparación sólo nunca productos [un nuevos *workspace](#recovery-into-a-new-directory). La
  regla en [*compatibility](../../compatibility.md#persistence) - no *downgrade, y una complexión más vieja
  rechaza una lima emigrada - las estancias ciertas sin cambio.
- **La manera atrás es el *pre-copia de seguridad de migración**, verificado como
  [un *workspace la copia de seguridad es un verificado *directory](a-workspace-backup-is-a-verified-directory.md)
  lo define: un *snapshot a través de *SQLite  copia de seguridad on-line *API que pases su control rápido, cada
  *blob emparejando su nombre, un manifestar escrito último nombrando cada lima  *SHA-256, y un restaurar que
  *re-verifica todo de él antes de escribir a un directorio fresco.
- **Ninguna copia de seguridad, ningún *upgrade.** Una copia de seguridad que falla deja el *workspace *unmigrated (hoy).
- **Un fallado *upgrade deja nada.** Los corros de transacción atrás y la lima mantiene los marcadores
  y dato  tuvo. Qué restos es por diseño: el mantenido *pre-copia de seguridad de migración, y el modo de revista
  si paso 5 cambió un *rollback-lima de revista a *WAL.

## Recuperación a un directorio nuevo

Una enmienda a la decisión original, el cual no dejó ninguna reparación en absoluto. Una lima de legado cuyos marcadores
son sonido  todavía puede ser rechazado porque su *schema ido a la deriva, por ejemplo por una complexión que nunca fue
liberó. *`visionset workspace check` Lo diagnostica, y *`visionset workspace recover` escribe un nuevo
*workspace de él, dentro de estos límites:

- **La fuente es sólo leída.** Obras de recuperación en un compatibles *snapshot en un escondidos *sibling de un
  destino fresco y rebautiza él a colocar último, como restaura hace. Una negativa publica nada
  y saca los directorios de padre  creó. El *snapshot es *SQLite  copia de seguridad on-line bajo una
  cerradura leída *wherever *SQLite puede leer la lima sin escribir a él. Dónde  puede no - un *rollback
  revista a *replay, o un directorio no puede escribir - la base de datos, su registro y su revista están
  copiados como limas y *SQLite resuelve la copia. Aquella copia está aceptada sólo si la identidad, el
  tiempo y los bytes de cada lima son igual después de que lo tan antes; es entonces lo que un accidente en aquel momento
  habría dejado, el cual *SQLite recupera. *Otherwise  Es *retried, entonces rechazó *`WORKSPACE_BUSY`.
- **Único una lima legado clasificado (regla *e) está recuperado.** Una lima futura, y uno sus marcadores hacen
  vacíos o *inconsistent, mantiene su negativa; tan hace un dirigido uno cuyo *schema tiene un vacío. Una lima
  que abre necesita ninguna recuperación y está rechazado uno.
- **Una transacción  todo de él:** los pasos de legado pendientes, la reparación, la comparación con la
  generación congelada-L *schema, el *baseline sello y las revisiones a la jefa. Nada está estampado
  a no ser que aquella comparación no encuentra ninguna diferencia.
- **La reparación puede perder nada.**  Puede caer una generación de columna L no declara cuándo cada
  fila aguanta *`NULL` en él, y gota o reconstruir un índice que no es generación L es. Cada otra
  diferencia rechaza la recuperación y está nombrado: un *undeclared la columna que aguanta cualquier valor, un valor o
  provocar un paso de legado  *discard, una mesa extra o desaparecida, una columna desaparecida o alterada, el
  orden de columna, un tono extranjero, un gatillo, una vista, y rema que unos residuos de índice únicos reconstruidos.
  Migración de legado 26 reconstruye *`frame_occurrence` y *`track_observation`, tan en una lima estampada
  antes de que él aquellos dos está comparado, y reparado o rechazado, antes del legado da un paso corrido.
- **Ninguna lima queda fuera.** Una recuperación es rechazó *`WORKSPACE_CORRUPT` cuándo *`blobs/` o *`exports/` es
  un enlace o no un directorio, aguanta un enlace o algo ilegible, o carece de un *blob los nombres
  de base de datos. El copiado *blobs está comparado con aquellos nombres otra vez antes del resultado está publicado.

Un control ensaya el mismo código en una copia provisional y busca las mismas limas desaparecidas o
ilegibles. Él  no *hash *blobs, así que un averiado uno está encontrado sólo por la recuperación o por un verificar.

## Transiciones

Restaura siempre escribe un directorio fresco, así que nunca cambia el *workspace lo provino; su fila
dice lo que la copia restaurada es. *`P` Es un *pre-*Alembic el formato más alto de la complexión.

| Caso | el | legado | Vacío Ausente | Dirigió, detrás | Dirigido, en encabezar | *Inconsistent | Futuro |
| --- | --- | --- | --- | --- | --- | --- | --- |
| complexión Abierta , dirigida | *`NOT_A_WORKSPACE` | *`WORKSPACE_CORRUPT`; sin cambios | ensaya, atrás arriba, *upgrade (filas abajo) | ensaya, atrás arriba, *upgrade | *schema comprobó leído-único; abre; como máximo el *WAL el cambio está escrito | rechazado con su código; sin cambios | *`WORKSPACE_FORMAT_TOO_NEW`; sin cambios |
| Abierto, *pre-*Alembic complexión | *`NOT_A_WORKSPACE` | *`WORKSPACE_CORRUPT`; sin cambios | hoy  comportamiento: emigra a lo largo de la cadena de legado si su formato ≤ *P, más *`WORKSPACE_FORMAT_TOO_NEW` | *`WORKSPACE_FORMAT_TOO_NEW`; 0.0.1*b1 a 0.0.1*b4 reescribir la revista-encabezamiento de modo primero | el mismo | hoy  controles sólo: *`WORKSPACE_FORMAT_TOO_NEW` si su formato supera *P; *otherwise lo puede emigrar la parte de legado, y la lima se queda *inconsistent | *`WORKSPACE_FORMAT_TOO_NEW`; en cuanto a una lima dirigida |
| *`init` | crea la lima y corre cada revisión del *baseline en una transacción: **dirigido, en jefa**; *`WORKSPACE_NOT_EMPTY` si el directorio aguanta cualquier cosa | *`WORKSPACE_ALREADY_EXISTS`; sin cambios | *`WORKSPACE_ALREADY_EXISTS` | *`WORKSPACE_ALREADY_EXISTS` | *`WORKSPACE_ALREADY_EXISTS` | *`WORKSPACE_ALREADY_EXISTS` | *`WORKSPACE_ALREADY_EXISTS` |
| Restaurar de una copia de seguridad en este estatal | ninguno existe: cada copia de seguridad aguanta una base de datos estampada | ninguno existe: una copia de seguridad rechaza una base de datos sin un sello, *`WORKSPACE_CORRUPT` | restaurado tan legado; *upgrades en su próximo abierto, después de su copia de seguridad propia | restaurada como  es; *upgrades en su luego abrir | restaurado como  es, en *rollback-modo de revista; su primer abierto lo cambia a *WAL | restaurado como  es si su manifestar verifica; su abierto está rechazado | *`WORKSPACE_FORMAT_TOO_NEW` (su manifestar el formato supera *Fh); nada escrito |
| *Upgrade tiene éxito | (dentro de *`init`) **dirigió, en encabezar** | nunca empieza | **dirigido, en jefa**; ambos marcadores en uno cometen; la copia de seguridad mantuvo | **dirigida, en jefa**; la copia de seguridad mantuvo | nada pendiente; ninguna transacción abrió | nunca empieza | nunca empieza |
| *Upgrade falla | rodado atrás; *`init` saca sólo qué  creó | nunca empieza | rodado atrás: legado **quieto** en su sello viejo; la copia de seguridad mantuvo; la causa crió | rodada atrás: todavía **detrás** en sus marcadores viejos; la copia de seguridad mantuvo; la causa crió | nada para fallar | nunca empieza | nunca inicios |
| Accidente *mid-*upgrade | el *uncommitted *schema es *discarded y una mesa-menos lima queda: **vacío** (hoy) | nunca empieza | *SQLite *discards el *uncommitted transacción: legado **quieto**; la copia de seguridad mantuvo; el próximo abierto repite ensayo, copia de seguridad y *upgrade | igual: todavía **detrás** | nada para interrumpir | nunca empieza | nunca empieza |
| Concurrente abierto | dos *`init`s: uno gana; el otro está rechazado *`WORKSPACE_ALREADY_EXISTS` o *`WORKSPACE_NOT_EMPTY` y saca nada | ambos rechazaron | la exclusión de escritor admite uno *upgrade; el otro está rechazado *`WORKSPACE_BUSY`, o, llegando después del cometer, encuentra la jefa y escribe nada | igual | ambos abierto; como máximo uno *WAL cambio | tanto rechazó | ambos rechazaron |

Un *upgrade está rechazado *`WORKSPACE_BUSY`, con nada emigró, mientras otro proceso - un servidor
de correr, un largo CLI orden - tiene el *workspace abierto. La exclusión es #1863 es, y así que es cómo
otro proceso está detectado en *SQLite ([seguimiento *notes](#follow-up-notes-for-the-blocked-issues)).
Un abierto en la jefa no toma ninguna exclusión, tan hoy.

## *Cutover

- **Una lima de legado introduce la cadena a través del puente, y sólo allí.** El puente (#1862)
  valida primero con los controles la cadena de legado ya tiene - el *pre-*baseline conversión y
  su censo, los pasos de legado desaparecidos, entonces una comparación contra la generación congelada-L *schema
  - y entonces escribe *`alembic_version` en el *baseline revisión y *`format_version = L + 1` en la misma
   transacción como todo antes de que lo. No transforma ningún dato y emite ningún DDL de su propio:
  todo lo *vouches para estuvo hecho por los pasos de legado o era ya allí. Migración 26 reconstruye
  *`frame_occurrence` y *`track_observation` de su declaró columnas, tan en una lima estampada
  antes de que él aquellos dos mesas, y cualquier gatillo encima les, es también comparado antes del legado da un paso
  corrido; una diferencia está rechazada *`WORKSPACE_SCHEMA_MISMATCH`, porque la comparación más tardía ya no lo
   podría ver. Un índice declarado que es sólo ausente no es rechazado allí: un interrumpido *upgrade
  hojas que, y el reconstruir crea el índice. Si nada está reconstruido, la comparación más tardía
  todavía lo rechaza.
- **Las congelaciones de cadena del legado en L.** Del cometer aquello añade el *baseline revisión, *`MIGRATIONS`
  toma no entrada nueva, y cada *schema o cambio de dato - incluyendo el pendiente unos en #1770,
  #1758, #1782 y #1783 - llega como revisión. Si uno de ellos fusiona una migración de legado antes de
  aquel cometer, L es su número y el mapeo empieza uno encima lo.
- **Congelado significa congelado en comportamiento.** Migraciones 1 a L y el *pre-*baseline la conversión mantiene
  hacer exactamente qué  hacen: el 0.0.1*b1 a 0.1.0 *upgrades, 0.1.0 a 0.2.0 (migraciones 32 a 37,
  incluyendo 32  *deletions, 35 está resolviendo y 37  *backfill) y el 0.2.0 *workspaces en formato 37
  *behave tan hoy, probado por el liberó *fixtures bajo *`tests/fixtures/workspaces/`. El
  *permitted el cambio está clavando qué  leyeron: hoy migración 1 es *`create_all` del evolucionando
  *`_tables`, y los pasos más tardíos compilan columnas de él, así que #1861 da el legado encadena una copia
  congelada de la generación-L *metadata, y el legado *schema el control compara contra aquella copia.
  Migraciones 2 a L estancia idempotente, para la razón  son hoy: migración 1 crea la generación
  entera-L *schema, el cual ya aguanta lo que cada de ellos añade.
- **Un fresco *schema y un *upgraded uno es el mismo *schema.** El *baseline revisión en un vacío
Lima, la cadena de legado de vacío a L, y cada liberado *fixture *upgraded a L control
  idéntico *schemas - columnas, *defaults, constreñimientos, tonos extranjeros, y expresión y índices
  parciales, el cual *SQLAlchemy no puede reflejar y *SQLite  propio *`CREATE` lata de texto. Los mismos controles en
  cada revisión más tardía: fresco a allí, y *bridged entonces *upgraded a allí.
- ***SQLite Es el sólo *runtime en 0.3.0.** *PostgreSQL Y MySQL es fuera de alcance. Qué #1864 tiene que
   mantener sala para, y nada más: ambos marcadores son mesas normales  que la clasificación lee
  a través del catalogar, y "la cadena entera en una transacción" asume transaccional DDL, el cual
  *PostgreSQL tiene y MySQL  no (su DDL comete implícitamente), así que un motor futuro sin él
  no puede cumplir este contrato como escrito.

## Decisiones

Grabado con esta página ([#1859*](https://github.com/Robomous/VisionSet/issues/1859)). Cambiando un
es una enmienda a esta página, no un detalle de implementación. El tres marcado *decidido *default*
está resuelto para 0.3.0 también; su *wording, y cualquier cosa más #1862 y #1863 implementa, puede ser
*refined allí sin enmendar esta página.

- **El primer formato dirigido es 41**, *`L + 1`, contiguo con los números de legado: la valla una
  complexión más vieja lee necesidades sólo para ser uno encima todo  sabe.
- **0.3.0 abre cada generación de legado directamente**, 0.0.1*b1 y 0.0.1*b2 (sello 12 de la numeración
  más temprana), 0.1.0 y 0.2.0 incluido: un *workspace escrito por uno libera abre en cada más tardío
  un ([*compatibility](../../compatibility.md#persistence)).
- **Un *upgrade es rechazó *`WORKSPACE_BUSY` mientras otro proceso tiene el *workspace abierto**: un
  proceso que aguanta el más viejo *schema en la mente no tiene que ver  cambia debajo lo.
- **Una revisión es inmutable una vez fusionado a *`main`**: complexiones de *`main` escribir *workspaces también, y un
  *workspace estampado en una revisión nunca lo corre otra vez.
- **Un *inconsistent *workspace está rechazado, y nunca reparado en sitio** (decidido *default,
  enmendado): dónde los marcadores discrepan una reparación tendría que adivinar cuál es bien, y la copia de seguridad
  verificada es la manera  atrás. Dónde  son sonido  y sólo un legado *schema ido a la deriva, nada está
  adivinado, y [recuperación a un nuevo *directory](#recovery-into-a-new-directory) está dejado.
- **Mensajes de negativa mantienen hoy  forma** (decidido *default): qué estuvo encontrado, que nada
  cambió, y qué complexión para utilizar; #1862 y #1863 poder *refine el *wording. Un *schema *mismatch cumplido
  mientras abriendo un *workspace también nombra *`visionset workspace check`.
- **Marcadores que cambiados bajo la cerradura rechaza el *upgrade *`WORKSPACE_BUSY`, sin automático
  retomar** (decidido *default): el ensayo y la copia de seguridad describen un estatal que ya no existe,
  y abriendo otra vez rehace ambos.

## Qué esto da el bloqueó asuntos

| Asunto | Las cláusulas  implementa |
| --- | --- |
| #1860 | [Propiedad del *transaction](#ownership-of-the-transaction): *packaged revisiones, *Alembic configurados dentro de la transacción del adaptador, ambos marcadores en él, ninguna configuración, *Alembic privado al adaptador. |
| #1861 | L y la congelación con su prueba, la generación congelada-L *metadata, el *baseline revisión en *`L + 1`, la mesa de mapeo, y el fresco-*equals-*upgraded requisito ([*cutover](#cutover)). |
| #1862 | Reglas un a *j de [el *states](#the-states), el puente, y "nunca *restamp un *inconsistent lima". |
| #1863 | [El orden de un *write](#the-order-of-a-write), la exclusión de escritor, [negativa antes de cualquier *write](#refusal-before-any-write), [*rollback es un *restore](#rollback-is-a-restore), y *`latest_format_version` = *Fh para restaurar es control. |
| #1864 | La sala describió al final de [*cutover](#cutover). |
| #1866 | Una jefa, una cadena lineal, un mapeo total y contiguo, fusionó las revisiones inmutables, y *schema igualdad en cada revisión. |
| #1867 | Cada celda de [*transitions](#transitions) que una rueda instalada puede lograr, comparando ambos marcadores. |

## Notas de seguimiento para el bloqueó asuntos

Notas para los asuntos que implementa este contrato. No son separar de #1859 y prescribir ninguna
implementación allende el contrato encima; cada asunto puede cumplir una cláusula otra manera.

- **#1860**
  - una prueba en qué el segundo de dos revisiones pendientes falla, leyendo la base de datos para encontrar los cambios de la
    primera revisión y ambos marcadores rodaron atrás;
  - un contrato de importación que mantiene *`alembic`, e idealmente *`sqlalchemy`, dentro del adaptador
    de persistencia; hoy sólo el compartió las bibliotecas están mantenidas fuera de *`sqlalchemy`;
  - un control que ninguna revisión importa *`_tables`, el *mappers o el ámbito;
  - la rueda instala *Alembic  propio *`alembic` orden de consola al entorno del usuario.
    No puede lograr un *workspace sin un *`alembic.ini` o *`env.py`, el cual *VisionSet nunca proporciona;
    "ningún *Alembic la orden" significa no *VisionSet la superficie expone o documenta uno;
  - una revisión que intenta acabar o huir la transacción de la visita (*`COMMIT`, *`ROLLBACK`, *`BEGIN`,
    o *`RELEASE` de la visita  *savepoint), o para cambiar *`journal_mode`, *`foreign_keys` o
    *`locking_mode`, está rechazado en tiempo corrido por un *authorizer en la conexión de la visita. Después de un
    negado comete a través de *SQLAlchemy la transacción es nula, y la llamada próxima de la visita tiene que ser
    un *rollback.
- **#1861**
  - una prueba que clava L de la lista de legado, nunca un literal, y el *baseline en
    *`MIGRATIONS[-1].version + 1`;
  - pruebas de mapeo: total sobre el *packaged cadena, una jefa, contiguo de *`L + 1`, y el formato de la
    jefa igual a *`latest_format_version`. Aquella última prueba es *deferred hasta el corredor
    está alambrado a inaugural un *workspace (#1862, #1863): hasta entonces *`latest_format_version` es L;
  - la copia congelada fija el *schema sólo. El dato de la cadena de legado *backfills todavía importar código
    de ámbito vivo, y la tienda  *`_absent` y *`_first_gap` todavía leer *`_tables`; ambos quedan
    al puente y *cutover asuntos.
- **#Pruebas**
  de 1862 clasificaciones para reglas un a *j y *c2: varios *`_visionset_meta` filas (hoy un
    *untranslated error), varios *`alembic_version` filas, cero o varios *`workspace` filas, una
    revisión desconocida en un formato sabido, y una lima sin *`alembic_version` estampado encima L;
  - dado una revisión el *packaged la cadena no sabe, el corredor emerge *Alembic  error propio;
    clasificación (regla *h) es lo que turnos que a *`WORKSPACE_SCHEMA_MISMATCH` antes de cualquier escribir;
  - una prueba que una mesa reconstruye mantiene la expresión y índices parciales;
  - la mesa encima pone *c2 antes de *d, así que la lima de una complexión más tardía cuyo *`workspace` ya no controles
Exactamente uno rema está rechazado como corrupto, no tan demasiado nuevo. #1863 poder *revisit el orden.
- **#1863**
  - **punto abierto:** una manera de detectar, en *SQLite, que otro proceso tiene el *workspace abierto, así que
    un *upgrade puede ser rechazado *`WORKSPACE_BUSY` antes de que  escribe; *WAL los lectores no bloquean un
    escritor, así que el escribir la cerradura sólo no lo dice;
  - la exclusión de escritor obtenida antes de la copia de seguridad, *`BEGIN IMMEDIATE`, y el marcador *re-control;
  - el en-encabezar *schema el control movido antes de la revista-cambio de modo, el *schema control dentro de la
    transacción, y el *`workspace`-control de fila movido a clasificación;
  - *`init` requiriendo una mesa-menos lima bajo la cerradura, y un rechazado *`init` sacando nada;
  - opcionalmente, la revisión *id grabado en la copia de seguridad manifiesta junto al formato;
  - *Alembic registros *`Context impl SQLiteImpl.` en *`INFO`; mantiene él fuera de CLI salida.
  - **Como implementó:** el punto abierto está cumplido con qué *SQLite y el sistema operativo ya
    control, y ninguna lima de cerradura. (1) El *workspace el directorio está cerrado con *`flock(LOCK_EX | LOCK_NB)`
    de la exclusión de escritor hasta *`COMMIT`;  choca con un segundo *upgrader y con las
    exportaciones de reservas de directorio compartidas toman, crea nada, y está liberado por el *kernel
    cuándo el proceso muere. (2) Cada conexión a un *WAL la base de datos mantiene una cerradura compartida en la lima
    mientras  es abierto, *idle o no y *whichever la complexión lo abrió, así que una conexión en exclusivo
    cerrando modo que no puede leer la lima dentro del ocupado *timeout significa otro abridor: aquello es
    *`WORKSPACE_BUSY`. Un abierto *workspace mantiene uno *idle conexión para su *lifetime así que  está visto.
    (3) El *upgrade transacción él corre en exclusivo cerrando modo, así que un *WAL conexión que
    abrió la lima entre el control y *`BEGIN IMMEDIATE` está rechazado también, pero sólo una vez lo ha
    leído la lima: hasta entonces no aguanta ninguna cerradura. (4) Los marcadores son *re-leídos bajo la exclusión
    y bajo el escribir cerradura; el *`workspace`-cuenta de fila no es entre ellos, y un cambio a él
    después de que la clasificación está cogida por el control de fila *`open` marcas una vez el *upgrade regresos.
    (5) *`init` controles el directorio con la misma cerradura hasta que  regresa o ha deshecho su obra, así que
    un segundo *`init` es *`WORKSPACE_BUSY`; *`initialize()` en su crear-el modo único rechaza cualquier lima
Pero una mesa-menos un *`WORKSPACE_ALREADY_EXISTS`, y un fallado uno saca la lima sólo si
     lo hizo y, bajo la cerradura exclusiva de la lima, lo encuentra mesa quieta-menos o aguantando el
    *schema lo cometido, así que dónde la cerradura de directorio es *skipped un creador que ganó el escribir
    cerradura después de un *rollback mantiene su *schema. Modos de fallo: unas emisiones de accidente tanto clases de cerradura, y el rodado-hojas
    de transacción posterior tanto marcadores como  eran; un *rollback-lima de revista no aguanta ninguna cerradura mientras
    *idle, así que un abridor entre declaraciones en una lima no todavía cambiado a *WAL no es visto; en
    Ventanas (ningún *`flock`) y donde un sistema de lima de la red rechaza la cerradura, la cerradura de directorio es
    *skipped con un aviso y sólo *SQLite está cerrando restos, el cual un sistema de lima de la red no
    hace fiable;
  - la revisión *id no es grabado en la copia de seguridad manifiesta: el manifestar prohíbe campos desconocidos,
    así que añadiendo un significa un manifestar versión, y el récord mantiene la revisión *id privado al
    *ledger. El manifestar es *`format_version` es el formato de la jefa.
- **#1864**: el transaccional-DDL capacidad como afección para cualquier motor futuro.
- **#1868**: la página de persistencia, el cual dijo  había no *Alembic, reescrito una vez el *cutover
  aterrizado, y el *`migrations.py` módulo *docstring con él.

## Qué esto prohíbe

- Una revisión que comete, abre su conexión propia o motor, o carreras fuera de la transacción del
   adaptador, y un *Alembic el contexto configurado antes de aquella transacción empezó;
- un sello de formato y un *`alembic_version` que movimiento en diferente comete;
- una revisión *mapped a un formato en o abajo L, dos revisiones que comparten un formato, una rama, o un
  fusionar revisión;
- cualesquiera escriben - copia de seguridad, modo de revista, DDL, sello - antes de que una lima es clasificada y, donde lo será
   *upgraded, ensayó; y un *upgrade de marcadores otro que los ensayados y reculó arriba;
- un rechazado *`init` aquello saca cualquier cosa;
- *restamping, adoptando o reparando un *inconsistent lima en sitio, o "*upgrading" un futuro un;
- una recuperación que escribe a su fuente, publica a un directorio que aguanta cualquier cosa, *discards un
  valor, o estampa una lima que todavía difiere del legado congelado *schema;
- un *downgrade revisión, o cualquier manera recula otro que restaurando una copia de seguridad verificada;
- una migración de legado nueva después del *baseline tierras de revisión, o un cambio a lo que un congelado uno
  hace;
- una revisión que lee *`_tables` o cualquiera otro evolucionando *metadata, reconstruye una mesa de
  reflejo, o carreras con tonos extranjeros fuera;
- *`alembic.ini`, un usuario-visible *`env.py`, un *Alembic orden, o una opción de conexión en cualquier
  superficie pública.

## Por qué

Un *pre-*Alembic la complexión nunca aprenderá lo que *`alembic_version` es, y  es ya en usuarios' manos.
La palanca única encima  es el formato   lee, así que el formato tiene que ascender el momento una lima acaece
dirigida - y entonces tiene que mantener significado algo, el cual es por qué cada revisión lo mueve y ambos
marcadores mueven juntos. Rechazando encima leído-la evidencia única mantiene la promesa de existir que unas hojas
abiertas rechazadas el *workspace como  era, y manteniendo la cadena entera en uno *kernel-la transacción poseída
mantiene el otra promesa de existir, que un fallado o interrumpido *upgrade hojas la lima como
 era. Sin un *downgrade ruta la copia de seguridad verificada es la manera  atrás, así que nada puede correr sin
uno, y nada puede correr en un estatal la copia de seguridad no aguanta.
