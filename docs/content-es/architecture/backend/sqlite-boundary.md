# *SQLite Frontera

*SQLite Es el motor de base de datos único *VisionSet apoyos en 0.3.1. Esta página inventaría lo que la
capa de persistencia toma de *SQLite, de modo que un motor más tardío tiene una lista para contestar en vez de un
*codebase para leer. No añade ningún motor, ninguna #motor y ninguna opción de conexión; la selección y
reglas de admisión son el [dialecto *boundary](../../persistence.md#dialect-boundary).

## Dónde la frontera es

Cada SQL construye, importación de #motor y *SQLite nombre de error es interior
[*`kernel/adapters/`](../../../../src/visionset/kernel/adapters/). Nada fuera de aquel envase
importa *`sqlite3`, *SQLAlchemy o *Alembic, o deletrea un *SQLite función, *pragma o catalogar mesa; una
prueba en *`tests/architecture/` escáners para ambos. Aquello no es igual tan refrán nada *SQLite-*shaped
vidas en otro lugar: ve [Fuera de los adaptadores *package](#outside-the-adapters-package).

Las revisiones congeladas y la cadena de migración del legado bajo aquel envase mantiene su *SQLite
ortografía por diseño y nunca es editó.

## Qué es *SQLite-concreto, dentro de los adaptadores

Las filas de índice nombran *`_tables.py`, el cual declara el *metadata. El DDL unas carreras de lima frescas hoy
proviene la cadena de legado congelada (*`_legacy_tables.py`), el cual lleva los mismos índices; las
pruebas abajo corridas en contra lo que una lima fresca coge.

| Construir | Donde | Qué él  |
| --- | --- | --- |
| índice único Filtrado en un *JSON la expresión | declarada en *`_tables.py` (*`ANNOTATION_TAG_UNIQUE`); una lima fresca coge él  de *`_legacy_tables.py` | Una etiqueta de clasificación por ventaja y clase; otras geometrías están excluidas por el predicado. |
| Índice único filtrado en un *JSON expresión | *`_tables.py` (*`PRE_LABEL_LIVE_UNIQUE`); una lima fresca coge él  de *`_legacy_tables.py` | Uno vivo *pre-el marcaje corrido por trabajo de anotación; el perdedor de una raza coge un rechazado inserta. |
| Unique índice sobre *`coalesce(json_extract(...))` plazos | *`_tables.py` (*`SOURCE_ORIGIN_UNIQUE`); una lima fresca coge él  de *`_legacy_tables.py` | Un origen es una fuente ; el *coalesce marcas un desaparecidos claves *collide. |
| *`COLLATE NOCASE` Índices únicos | *`_tables.py` (proyecto, *token y nombres de conexión); *`_legacy_tables.py` | *ASCII caso-unicidad insensible; los servicios manejan el resto de *Unicode. |
| *`json_extract` Y *`json_each` en consultas | *`sqlite_metadata_store.py` (guardias huérfanos), *`migrations.py` | Qué anotaciones un *schema estrechamiento  huérfano; tonos de atributo pasan por *`json_each` porque un *JSON la ruta no puede citar un *`"`. |
| *`rowid` Ordenando | *`sqlite_metadata_store.py` (lazo de reclamación del trabajo-pausa, fuente y listados de ocurrencia), *`migrations.py` (el *pre-*baseline conversión y la migración de trabajo) | orden de Inserción para listas y un lazo-pausa para igual *timestamps. |
| *`INSERT ... ON CONFLICT` A través del *SQLite dialecto | *`_mappers.py`, *`sqlite_metadata_store.py` | Idempotente inserta y un *upsert, con un objetivo de conflicto. |
| Error-mensaje *parsing | *`sqlite_job_queue.py`, *`sqlite_metadata_store.py` | El *pre-perdedor de raza de la #sello está reconocido por el nombre de índice dentro del *SQLite texto de error; ocupado, lleno y leído-caída única atrás a *wording (*`is locked`, *`disk is full`, *`readonly database`) cuándo una #motor lleva ningún código de resultado. |
| *`sqlite_job_queue.py` | El módulo | El trabajo *queue confía en el vivo-el índice corrido que rechaza un segundo insertar, el cual  reconoce por el nombre de índice. |
| *Pre-*baseline Conversión | *`migrations.py` | Carreras en las limas escritas por 0.0.1*b1 y *b2: *`PRAGMA quick_check`, *`foreign_key_check`, *`table_info`, *`json_extract`, *`rowid` y *`CREATE TEMP TABLE`. Vivo, no histórico. |
| *`PRAGMA foreign_keys` Y *`busy_timeout` | *`sqlite_metadata_store.py` | Por-postura de conexión; los tonos extranjeros son fuera en *SQLite hasta que pidió. |
| *`PRAGMA journal_mode = WAL` | *`sqlite_metadata_store.py` (*`initialize`) | Puso una vez, fuera de la transacción de migración, después del demasiado-control nuevo. |
| Sencillo *`BEGIN` | *`sqlite_metadata_store.py` (el *upgrade, *`read_snapshot`, *`_copy_to`) | Un *workaround para *pysqlite abriendo una transacción sólo antes de que DML, así que DDL  *otherwise *autocommit. |
| Escribe cerradura por un no-*op *`UPDATE`, *snapshot por *`BEGIN` | *`sqlite_metadata_store.py` (*`hold_writes`, *`read_snapshot`) | Toma el escribir cerradura ahora más que en el primer real escribe. |
| Copia de seguridad on-line *API | *`sqlite_database_archive.py`, *`sqlite_metadata_store.py` | Una copia compatible que incluye el escribir-adelante registro, para copias de seguridad y el *upgrade ensayo. |
| *`PRAGMA integrity_check` Y *`quick_check` | *`sqlite_database_archive.py` | verificación de Copia de seguridad (lleno) y el *snapshot el control antes de una copia de seguridad está mantenido (rápido). |
| *`mode=ro`, *`immutable=1`, *`query_only` | *`sqlite_database_archive.py` | Inspeccionando una base de datos sin escribir sidecares. |
| *`sqlite_master` | *`sqlite_database_archive.py`, *`revision_runner.py`, *`sqlite_metadata_store.py` | Cataloga lee. |
| *Authorizer Negando *`journal_mode`, *`foreign_keys`, *`locking_mode`, *`ATTACH` y control de transacción | *`revision_runner.py` | Mantiene una revisión de cambiar la postura el corredor confía encima. |
| El resultado nombra *`SQLITE_BUSY*`, *`SQLITE_LOCKED`, *`SQLITE_FULL`, *`SQLITE_READONLY*` | *`sqlite_metadata_store.py`, *`sqlite_database_archive.py` | Traducción a *`WorkspaceBusy`, *`WorkspaceDiskFull` y *`WorkspaceNotWritable`. |
| *`flock` En el *workspace directorio | *`directory_reservation.py` | No una base de datos construye: un *filesystem cerradura *guarding la lima *lifecycle. |
| Identidad de proceso del dueño de un trabajo de correr | *`process_owner.py` | No una base de datos construye;  lee *`/proc` o el *OS. |

Observación, no cambiado aquí: el leído-partidos de traducción única por nombre exacto en la tienda
(*`SQLITE_READONLY`, *`_CANTLOCK`, *`_DIRECTORY`) pero por prefijo en el archivo, tan
*`SQLITE_READONLY_DBMOVED` está informado como no *writable por una copia de seguridad y tan corrupción por la tienda.

Observación, no cambiado aquí: el SQL predicado huérfano y *`OrphanGuard.matches` acordado en cada
*reachable forma de guardia, pero un guardia con ambos *`unset=True` y un *`option` no tendría: SQL
lo lee tan *`NOT EXISTS(key = attribute AND value = option)`, *`matches` ignora la opción. Ningún
código construye que guardia, y *`OrphanGuard` ahora rechaza ser construido con ambos.

## Fuera del envase de adaptadores

Estos *SQLite los hechos están sabidos para vivir fuera del envase.  Quedan para un trozo más tardío y
no fue movido aquí; *`tests/architecture/test_sqlite_stays_in_adapters.py` alfileres este conjunto exacto, así que
un nuevo uno falla la prueba.

- **Nombres de lima del sidecar.** *`DB_SIDECAR_FILENAMES` En *`kernel/domain/layout.py` nombres el *`-wal`
  y *`-shm` limas, y *`kernel/services/workspace_service.py` les elimina.
- **La respuesta de integridad.** *`DATABASE_OK` En *`kernel/domain/backup.py` es *`"ok"`, qué
  *`PRAGMA integrity_check` respuestas.  Está utilizado en *`kernel/domain/backup.py` y
  *`kernel/services/backup_service.py`, y *`cli/workspaces.py` compara contra un literal *`"ok"`.
- **El reportero de progreso concreto.** *`SqliteProgressReporter` Está importado por *`jobs/_worker.py`,
  *`jobs/prelabel.py` (cuál también ramas en *`isinstance` para leer su *`fence`),
  *`inference/prelabel_run.py` y *`inference/tracking_run.py`.

## Qué un segundo motor tiene que respuesta

Ninguno de este está decidido. Cada celda es la cuestión abierta , no un plan. Sólo *SQLite se mantiene.

| Necesidad | *PostgreSQL | MySQL | *MariaDB |
| --- | --- | --- | --- |
| *JSON extracción | *`->>` y *`json_each` existir en *`json` así como *`jsonb`; *`jsonb` es preferible. Comparación de números y *booleans en contra el texto difiere de *SQLite  *`json_each`. | *`JSON_EXTRACT` Y *`JSON_TABLE`; las series vuelven citadas a no ser que *unquoted. | *`JSON_EXTRACT` Y *`JSON_TABLE`; *JSON es un alias para texto, con sus reglas de comparación propias. |
| Índices únicos parciales | *`CREATE UNIQUE INDEX ... WHERE` existe. | Ninguno; una parte clave funcional como *`CASE WHEN ... THEN col END` (8.0.13 y más tarde, *NULLs distinto) o una columna generada. | Ninguno; ninguna parte clave funcional, así que una columna generada. |
| Expresión los índices únicos | Apoyados, en *`json` también. | Partes claves funcionales. | No apoyado. |
| Caso-nombres insensibles | *`citext` o un *`lower()` índice; *`NOCASE` es *ASCII-único, así que el plegable difiere. | *Default *`utf8mb4_0900_ai_ci` Es acento- así como caso-insensible, así que el plegable difiere. | Colación-dependiente y *Unicode-consciente, así que el plegable difiere. |
| Escribe cerradura y *snapshot lee | El no-*op *`UPDATE` en *`hold_writes` los puertos sin cambios. *Snapshot Lee mapa a *`REPEATABLE READ`. | El no-*op *`UPDATE` puertos; *snapshot lee necesidad *`REPEATABLE READ`, el *InnoDB *default. | Mismo como MySQL. |
| Sencillo *`BEGIN` *workaround | No necesitado: la #motor  no *defer. | No necesitado. | No necesitado. |
| Transaccional DDL | Sí. | No, así que el motor está rechazado. | No, así que el motor está rechazado. |
| Los tonos extranjeros | Siempre aplicaron. | Siempre aplicado en *InnoDB. | Siempre aplicado en *InnoDB. |
| Revista y *WAL | El servidor lo posee; no por-archiva poner. | El servidor lo posee. | El servidor lo posee. |
| Copia de seguridad on-line y el *upgrade ensayo | *`pg_dump` o una base de datos de plantilla; una copia no es una lima. | *`mysqldump` O un clon; una copia no es una lima. | *`mariadb-dump` O una copia de seguridad física; una copia no es una lima. |
| La integridad comprueba | *`amcheck` y *checksums; ninguna respuesta sola igual a *`integrity_check`. | *`CHECK TABLE`. | *`CHECK TABLE`. |
| Ordenando por inserción | Ningún *`rowid`; una secuencia explícita o *timestamp. | Ningún *`rowid`; un coche-*increment tono. | Ningún *`rowid`; un coche-*increment tono. |
| *Upserts | *`ON CONFLICT` Con un objetivo de conflicto. | Ningún *`ON CONFLICT` y ningún objetivo de conflicto: *`ON DUPLICATE KEY UPDATE` o *`INSERT IGNORE`. | Mismo como MySQL. |
| Error-mensaje *parsing | *Parse nada: *SQLSTATE y el nombre de constreñimiento en la excepción. | Números de error; el nombre clave es en el mensaje. | Números de error; el nombre clave es en el mensaje. |
| *Authorizer | Ninguno; restringir una revisión por privilegios de función en cambio. | Ninguno; privilegios. | Ninguno; privilegios. |
| Leído-modos abiertos únicos | Un leídos-función o transacción únicas. | Un leído-usuario o transacción únicos. | Mismo como MySQL. |
| Traducción de error | *SQLSTATE. | Números de error y *SQLSTATE. | Números de error y *SQLSTATE. |
| *UUIDs, *timestamps, *booleans | tipos Nativos; el mapeo de texto cambiaría. | Texto o tipos nativos; el mapeo cambiaría. | Texto o tipos nativos; el mapeo cambiaría. |

## Qué el alfiler de pruebas

[*`tests/kernel/test_sqlite_specific_behavior.py`](../../../../tests/kernel/test_sqlite_specific_behavior.py)
Carreras en reales *SQLite limas.  Comprueba que cada cual filtrado o expresión el índice único rechaza un
duplicado y admite lo que su predicado excluye, que el predicado huérfano contesta presente,
perdiendo, *null, *nested y no-valores de atributo de la serie y está de acuerdo con *`OrphanGuard.matches`, que
el control de integridad lleno encuentra lo que el rápido uno  no y aquello averiado y truncó las limas
están detectadas, y que un *snapshot tomados sobre *uncheckpointed escribir-adelante-contenido de registro *equals su
fuente en *schema y filas.
