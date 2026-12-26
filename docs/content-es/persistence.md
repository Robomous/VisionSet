# Persistencia

Cada *workspace tiene uno *SQLite lima. *`SqliteMetadataStore` Es el *default
*`MetadataStore` adaptador. Servicios, la superficie de RESTO, y los #CLI comunican a través del
 **puerto**, nunca a través de *SQLAlchemy.

```
kernel/ports/metadata_store.py     Repository[T], UnitOfWork, MetadataStore — no SQL
kernel/adapters/_tables.py         SQLAlchemy tables (private)
kernel/adapters/_mappers.py        row <-> pydantic translation (private)
kernel/adapters/migrations.py      the ordered migration list
kernel/adapters/sqlite_metadata_store.py
```

*`kernel/adapters/__init__.py` Exportaciones sólo *`SqliteMetadataStore`, así que ningún *SQLAlchemy el tipo
parece en un ámbito o firma portuaria. Si te encuentras queriendo un allí, la
capa de mapeo es la cosa para extender .

## El contrato de repositorio

Los repositorios exponen récords de ámbito a través de una interfaz compartida. Cada repositorio con un padre
utiliza un identificador a alcance su listado, como un proyecto  *workspace o la ventaja de
una anotación. Este alcance es independiente de los tonos extranjeros subyacentes. Una observación de pista, por ejemplo
, remisiones su pista, ocurrencia, y anotación.

```python
with store.unit_of_work() as uow:
    project = uow.projects.add(Project(workspace_id=workspace.id, name="road-signs"))
    assets = uow.assets.list(project.id)  # scoped by the one parent FK
```

- *`add` Cria *`EntityAlreadyExists` en un primario-colisión clave; *`update` cria
  *`EntityNotFound`.  Son intencionadamente no uno *upsert - un servicio que inserta un
  duplicado o actualiza algo eliminó tiene un bug y tendría que oír aproximadamente lo.
- *`add_many` Inserta una secuencia con un solo *flush de sus filas, después de leer cuál de su
  *ids está tomado por tandas más que uno a la vez, y regresos él en el orden dado.
   Rechaza exactamente lo que *`add` rechazaría encima cada cual en turno - un *id ya almacenado, o uno
  repetido dentro de la secuencia - pero comprueba cada *id antes de escribir muy de ellos.
- *`delete` Regresos *`False` más que criar cuándo  había nada para sacar.
- *`asset_depths` Es el repositorio que no es esta forma. Su identidad es la ventaja   propio *id,
  porque una ventaja lleva como máximo un mapa de profundidad, así que  ha *`get`, *`put` - cuál reemplaza - y
  *`delete`, y ningún listado.
- *`list(parent_id)` En *`workspaces` - el arraiga entidad - cria *`ValueError`.
- Ordenando es orden de inserción (*SQLite  implícito *`rowid`).
- Cualesquiera escriben puede criar *`ConstraintViolated` - un padre desaparecido, o una unicidad gobierna la
  tienda aplica. **Una vulneración acaba la transacción  pasó en**, así que no puede ser cogido
   y recuperado de dentro de una unidad de obra. Un servicio que necesidades un error amistoso
  tiene que comprobar antes de escribir, no traducir después.

## Unicidad

La *regla* - cuáles nombran, qué cuenta tan igual, el cual error la visita ve - es una preocupación
de servicio. La tienda no sabe aquellos nombres de proyecto están comparados caso -*insensitively, y
nunca cria *`ProjectNameTaken`.

Pero una regla sin *backstop es un deseo, así que la tienda lleva el constreñimiento también:
*`uq_project_workspace_name` en *`project (workspace_id, name COLLATE NOCASE)`, junto a
*`uq_schema_project_version`, *`uq_schema_draft_project_kind`, *`uq_member_dataset_asset`,
*`uq_release_dataset_tag`, *`uq_asset_project_content_hash`, *`uq_source_project_kind_path_fps_ranges_scale`,
*`uq_annotation_asset_classification`, *`uq_token_workspace_name`,
*`uq_inference_connection_name`, *`uq_frame_occurrence_source_position`, *`uq_track_source_external_id`,
*`uq_curation_view_project_name`, *`uq_curation_view_revision_number`, *`uq_curation_view_item_key`
y *`uq_track_observation_occurrence` (más el único *`track_observation.annotation_id`). El invariable entonces sobrevive
un bug de servicio, una ruta de código olvidada, y un segundo proceso.

*`uq_source_project_kind_path_fps_ranges_scale` Es uno del dos de quién plazos no son todas
las  columnas: junto a tres plazos de columna  compara *`coalesce`d expresiones sobre el *`video` *JSON
(*`$.extraction_fps`, *`$.ranges`, *`$.scale_percent`). *SQLite Trata *NULLs en un índice único como
distinto, así que un *nullable la columna dejaría cada directorio de imagen *collide con nada en absoluto — y
un índice no es una consulta, así que ningún servicio obtiene un *JSON ruta de él. Aquello es también por qué tampoco lo ni
*`uq_annotation_asset_classification`, el cual es parcial, puede utilizar *`checkfirst`: *SQLAlchemy no puede
*reflejar* un índice construido de una expresión o un predicado — ven
[El legado congelado *chain](#the-frozen-legacy-chain) para qué una migración hace en cambio.

Las dos capas logran distancias diferentes a propósito. *`COLLATE NOCASE` Pliegues *ASCII sólo;
*`WorkspaceService` compara con *Unicode *`casefold` sobre un *NFC-serie normalizada , desnudada.
El servicio es más estricto, nunca más suelto, así que nada resbala pasado él a un estatal el índice
habría dejado. Ve [*workspaces.*md](workspaces.md) Para la regla llena.

## Unidad de obra

La frontera de transacción es una operación  en un conjunto de Proyecto:

```python
with store.unit_of_work() as uow:
    ...  # everything here commits together
```

La salida limpia comete; cualquier excepción rueda el bloque entero atrás. Una aprobación de lote que
particiones a los trabajos nunca tienen que dejar a medias sus trabajos detrás, el cual es por qué el alcance es
la operación y no la #personaje escribe.

### Un control nunca paseos en una transacción de su propio

Una licitud comprueba aquello lee primero y escribe segundas hojas la ventana entre ellos abiertos, y
*SQLite  *autocommit es qué pone el leído fuera del escribir es transacción. Cada servicio escribe
la ruta toma uno de dos formas, y un nuevos uno está aguantado al mismo nivel más que inventar
un tercio:

- **Pulsar el control al escribir método él** — el *`add_schema_version_unless_annotated`
  forma. El insertar es el primero escribir y por eso la declaración que abre la transacción,
  así que un previo leído sentaría en *autocommit y reabrir la raza.
- **Guardia *optimistically en el contendió *datum** — el *`set_asset_progress` forma. Pase
  *`expected=` y criar *`StaleWrite` cuándo alguien lo movió primero.

## Qué es una columna, qué es una mesa , qué es *JSON

| Almacenamiento | amable | Por qué |
| --- | --- | --- |
| Relaciones que coge mutado elemento por mesa | de Niño del elemento - *`batch_asset`, *`annotation_job_asset` | Afiliación y por-progreso de ventaja está editado uno  rema a la vez y *queried del lado de ventaja. *`batch_asset.position` Orden de #coto. |
| Inmutable *nested valores | *JSON columna - *`annotation_schema.classes`, *`schema_draft.classes`, *`annotation.geometry`, *`annotation.attributes`, *`release.split` | Un *schema mosto de versión *rehydrate byte-idéntico, y nada consultas un solos *`LabelClass` en SQL. Mesas de niño sólo añadirían ordenando columnas. |
| Un valor inmutable demasiado grande para una fila | El ***blob tienda**, con la fila que mantiene su *hash - *`release.manifest_hash`, *`asset.thumbnail_hash`, *`asset_depth.content_hash` | Una emisión manifiesta lista cada ventaja y cada #sello; megabytes de él en una columna tendría que ser leído sólo para listar un *dataset  emisiones. Contenido-dirigido, así que  es verificable y dos emisiones idénticas acción un documento (idéntico incluye la receta de ruptura, el cual el manifestar lleva de versión 13; la fila mantiene una copia como *cache, tan *`release.split` es una columna sobre un hecho el documento también controles). Ve [emisiones.*md](releases.md). Un *thumbnail es la misma decisión de almacenamiento para una razón diferente:  es un **cache*, así que la fila mantiene un puntero que puede ser *NULL y perdiendo los bytes cuesta sólo el tiempo a *render les otra vez. Un mapa de profundidad es un tercio : sus muestras son una imagen  vale de *`float32`, contenido-dirigido mapas tan iguales comparten uno *blob, y nunca eliminado, así que una emisión que congeló uno lo mantiene. |
| *Timestamps | ISO de holding del texto-8601 **con offset** | *SQLite  *`DATETIME` el almacenamiento cae el *timezone. Ámbito *timestamps es *timezone-UTC consciente y un *naive el valor está rehusado en construcción. |

La tienda habilita *`PRAGMA foreign_keys = ON` en cada conexión. La mayoría de tonos extranjeros *cascade
en *deletion. *Ingest Trabajos e importación de vídeo las sesiones utilizan *`ON DELETE SET NULL` para su remisión
de lote de modo que el récord sobrevive lote *deletion.

## Postura de conexión

Tres encuadres, y  están aplicados en dos sitios diferentes para uno razonan:

| Encuadre | Donde | Por qué allí |
| --- | --- | --- |
| *`PRAGMA foreign_keys = ON` | cada conexión | Por conexión, y *SQLite lo olvida encima cercano. Lee nada, escribe nada. |
| *`PRAGMA busy_timeout = 5000` | Cada conexión | Así mismo por conexión. *Configurable: *`SqliteMetadataStore(path, busy_timeout_ms=…)`. |
| *`PRAGMA journal_mode = WAL` | *`initialize()` Único | **Cambiando a *WAL escribe el encabezamiento de lima.** |

Aquella última fila es el interesante un. *WAL Consta en el encabezamiento de base de datos y persiste, así que
sólo nunca necesita poner una vez - pero girándolo encima *crece una lima vacía a una página llena*, y
*`WorkspaceService.open` lee *`format_version` antes de que ha decidido que la lima es un *workspace
en absoluto. Un conectar-cronometrar *pragma por tanto dejaría un 4 *KB marca en la lima de cualquier desconocido meramente
inspeccionado, rompiendo el invariable que ***`open` crea nada cuando  rechaza**. Para la misma
razón *`initialize()` lee el sello de versión y rechaza una lima de un más tardío *VisionSet *antes de que*
 toca el modo de revista: la lectura cambia nada, así que un demasiado-lima nueva todavía en
*rollback-modo de revista está rechazado sin cambios. Un demasiado-lima nueva ya en *WAL el modo puede llevar
sobra *`-wal` contenido, el cual el leído él puntos de asistencia. Poniendo él
en *`initialize()` lo pone exactamente dónde la visita ha ya estableció la lima es la nuestra  para
escribir a, y *re-corriéndolo  hay cómo un *workspace escrito antes de *WAL convierte en su próximo
abierto. También tiene que sentar fuera de la transacción de migración: *SQLite residuos para cambiar interior
de modo de la revista un.

Las consecuencias para visitas son en
[workspaces.md § *Concurrency, *plainly](workspaces.md#concurrency-plainly): lectores nunca
bloque, los escritores son *serialized y espera hasta el *timeout, y una espera que las carreras fuera es
*`WorkspaceBusy`.

### Ningún *SQLAlchemy evasiones de excepción

Cada *`DatabaseError` el motor cria pasa por uno funciona en el adaptador, y el
orden de sus pruebas es el despacho:

| *SQLAlchemy Cria | Acaece | Porque |
| --- | --- | --- |
| *`IntegrityError` | *`ConstraintViolated` | Un constreñimiento rechazó el escribir. Fines la transacción. |
| *`OperationalError` Con un *`SQLITE_BUSY` / *`SQLITE_LOCKED` código de resultado | *`WorkspaceBusy` | Contienda. Transitorio - *retry. |
| *`OperationalError` Con un *`SQLITE_FULL` código de resultado | *`WorkspaceDiskFull` | El disco es lleno. Nada sufre menoscabo; espacio libre, entonces repetir la operación. |
| *`OperationalError` Con un *`SQLITE_READONLY` código de resultado | *`WorkspaceNotWritable` | La lima o sus residuos de directorio escribe. Nada sufre menoscabo; restaura escribe acceso. |
| Cualquiera otro *`DatabaseError`, incluyendo el resto de *`OperationalError` | *`WorkspaceCorrupt` | no Puede abrir la lima, disco I/*O error, no una base de datos. Esperando no lo fijará. |

La contienda está dicha aparte de daño por *SQLite  **código de resultado** (*`sqlite_errorname`), no por
el *wording del mensaje, así que un *reworded *SQLite la emisión puede no silenciosamente *reroute una cerradura a
*`WorkspaceCorrupt`. *`WorkspaceCorrupt` Es el más ancho de estos intencionadamente:  es donde
todo *unusable-para-un-razón-tú-puede no-espera-fuera de tierras. Los dos fallos medioambientales
que tiene un remedio otro que "el cariz en la lima" está partido fuera, porque enviando una persona con
un disco lleno para inspeccionar una base de datos sana es la instrucción incorrecta .

*`CASCADE` Es la regla porque el niño es normalmente *parte de* el padre. *`ingest_job.batch_id`
Es la excepción y declara el otro caso: una carrera es un récord  de obrar hecho, no un niño del
lote  llenó, así que eliminando el lote *nulls el enlace más que borrar la carrera. La misma
riña aplica a *`asset.source_id` - una fuente es un recibo  y una ventaja es dato  - exceptuar que
uno no es un tono extranjero en absoluto: *SQLite olas un claves añadidos por *`ALTER TABLE` *inline en la columna
mientras *`create_all` deletrea uno como constreñimiento de mesa, los dos textos difieren, y *`asset` es el
somete que no podría ser reconstruido para huir que (cuatro *cascading niños, y rema aquello era
legítimamente ya allí).  Está documentado en la columna, y un futuro *`SourceService.delete`
lo tiene que aclarar a mano.

## Migraciones y *`format_version`

Un *workspace la base de datos lleva dos marcadores, escritos en la misma transacción: *`format_version` en
*`_visionset_meta`, el cual cada *VisionSet la complexión lee, y *`alembic_version`, el cual sólo construye aquello
lleva *Alembic leído. Abriendo un *workspace *upgrades lo adelante, en sitio, después de una copia de seguridad verificada; ve
[el *upgrade, inicio a *finish](#the-upgrade-start-to-finish). El *schema tiene dos historias:

- **La cadena de legado**, un numerado *`MIGRATIONS` la lista congelada en formato 40. Todavía está en cartelera un
  *workspace escrito antes del *baseline revisión y nunca es anexado a o editó.
- **El *Alembic revisiones** bajo *`src/visionset/kernel/adapters/revisions/`. El *baseline mapas
  de revisión a formato 41 y complexiones exactamente el *schema los fines de cadena del legado en; cada más tardío *schema o
  cambio de dato es uno  más revisión, y cada mapas a un formato.
  *`508f68ab664a` (Formato 42) añade el [salvado *curation *view](curation.md) mesas
  *`curation_view`, *`curation_view_revision` (el *spec y su evidencia como *JSON) y
  *`curation_view_item`; cada *cascades de su padre, así que las vistas de un proyecto van con él.
  *`5e1b7c0d9a42` (Formato 43) añade el *nullable *`minimum_confidence` columna a *`inference_provenance`.
  *`9c3f5a27e6d1` (Formato 44) añade el *nullable *JSON *`coverage` columna a *`curation_view_revision`.
  *`b7d20c4e81fa` (Formato 45) añade el *nullable *`pre_labeled_revision` columna a
  *`annotation_job_asset`, el digerir un
  [deshecho *acceptance](annotations.md#undoing-an-acceptance-returns-the-frame-to-review) está leído en contra.

*Alembic Es una biblioteca dentro del adaptador de persistencia.  hay no *`alembic.ini` y no *`env.py`,
y no *VisionSet la superficie expone o documenta un *Alembic orden. *SQLite Es el único soportado
*runtime en 0.3.1; ve [Dialecto *boundary](#dialect-boundary) y el
[*SQLite *boundary](architecture/backend/sqlite-boundary.md). El contrato es el récord de decisión
[Un *workspace la base de datos tiene una revisión y uno *format](architecture/decisions/a-workspace-database-has-one-revision-and-one-format.md).

La lista de legado congelada:

```python
MIGRATIONS: list[Migration] = [
    Migration(version=1, name="baseline_schema", upgrade=_create_baseline_schema),
    Migration(version=2, name="batch_lineage", upgrade=_add_batch_lineage),
    Migration(version=3, name="annotation_provenance", upgrade=_add_annotation_provenance),
    Migration(version=4, name="job_queue", upgrade=_add_job_queue),
    Migration(version=5, name="schema_provenance", upgrade=_add_schema_provenance),
    Migration(version=6, name="inference_connections", upgrade=_add_inference_connections),
    Migration(version=7, name="model_family", upgrade=_add_model_family),
    Migration(version=8, name="progress_touched", upgrade=_add_progress_touched),
    Migration(version=9, name="job_assignee", upgrade=_add_job_assignee),
    Migration(version=10, name="schema_drafts", upgrade=_add_schema_drafts),
    Migration(version=11, name="provider_id", upgrade=_add_provider_id),
    Migration(version=12, name="job_error_code", upgrade=_add_job_error_code),
    Migration(version=13, name="credential_env", upgrade=_add_credential_env),
    Migration(version=14, name="project_created_at", upgrade=_add_project_created_at),
    Migration(version=15, name="connection_origin", upgrade=_add_connection_origin),
    Migration(version=16, name="source_clip_ranges", upgrade=_reshape_source_origin_index),
    Migration(version=17, name="preprocessing_recipes", upgrade=_add_preprocessing_recipes),
    Migration(version=18, name="source_scale", upgrade=_add_source_scale),
    Migration(version=19, name="video_imports", upgrade=_add_video_imports),
    Migration(version=20, name="retire_partial_ingest_failures", upgrade=...),
    Migration(version=21, name="calibration", upgrade=_add_calibration),
    Migration(version=22, name="point_clouds", upgrade=_add_point_clouds),
    Migration(version=23, name="group_labels", upgrade=_add_group_labels),
    Migration(version=24, name="frame_occurrences", upgrade=_add_frame_occurrences),
    Migration(version=25, name="tracks", upgrade=_add_tracks),
    Migration(version=26, name="unknown_frame_timing", upgrade=_allow_unknown_frame_timing),
    Migration(version=27, name="ingest_group_labels", upgrade=_add_ingest_group_labels),
    Migration(version=28, name="video_import_group_labels", upgrade=_add_video_import_group_labels),
    Migration(
        version=29, name="release_unreviewed_consent", upgrade=_add_release_unreviewed_consent
    ),
    Migration(version=30, name="job_asset_began_labeled", upgrade=_add_job_asset_began_labeled),
    Migration(version=31, name="job_asset_bulk_confirmed", upgrade=_add_job_asset_bulk_confirmed),
    Migration(version=32, name="non_finite_values", upgrade=_drop_non_finite_values),
    Migration(version=33, name="annotation_inference", upgrade=_add_annotation_inference),
    Migration(version=34, name="inference_components", upgrade=_add_inference_components),
    Migration(version=35, name="live_pre_label_run", upgrade=_add_live_pre_label_index),
    Migration(version=36, name="asset_depth", upgrade=_add_asset_depth),
    Migration(version=37, name="depth_origin", upgrade=_add_depth_origin),
    Migration(version=38, name="annotation_derivation", upgrade=_add_annotation_derivation),
    Migration(version=39, name="asset_embedding", upgrade=_add_asset_embedding),
    Migration(version=40, name="class_example_bank_entry", upgrade=_add_class_example_bank_entry),
]
FORMAT_VERSION: int = MIGRATIONS[-1].version  # 40
```

**Generación 1 es el *baseline, y las treinta y nueve entradas después de que  es migraciones normales .** Una
numeración más temprana cogía este *schema a su forma presente antes de que 0.0.1*b3 y estuvo colapsado a
generación 1: *`_tables.py` **es** generación 1, una base de datos fresca está creada directamente en él, y
las tres reglas abajo están vigente para cada entrada anexada después de que lo. 0.0.1*b1 y 0.0.1*b2 estuvo
liberado en aquella numeración más temprana y estampar su generación 12, el cual no es esta cadena  12.
Inaugural uno lo convierte: una lima estampó 12 aquello ha tampoco *`asset.ingested_at` ni las mesas
esta cadena tuvo por su propio 12 está comprobado para daño, requerido para aguantar exactamente las mesas y
columnas aquellas complexiones escribieron, dados el cuatro *nullable columnas que numerando añadidos en su manera a
generación 1 (*`asset.ingested_at`, *`annotation_schema.description`, *`annotation_schema.created_at`
y *`source.display_name`, ninguno *backfilled), y entonces emigrado de generación 1 como cualquier otra lima, con sus filas, *ids y
*blob los nombres comprobaron otra vez antes del sello está escrito en la misma transacción. Una lima que falla
*SQLite  el control rápido o un tono extranjero es *`WorkspaceCorrupt`; uno cuyas mesas difieren de qué
aquellas complexiones escribieron es *`WorkspaceSchemaMismatch`, su mensaje que lista qué falta y qué
no sería llevado; una conversión que perdió una fila, un *id o un *blob el nombre es
*`WorkspaceSchemaMismatch` también. Cada cual deja la lima exactamente como  era.

**Una migración queañadecolumna también tiene que ser deshecho en *`_at_generation_one`**, el *helper en
*`tests/kernel/test_migrations.py` que complexiones una lima quemiravieja. El fallo es la clase
silenciosa : una columna dejó en el sitio hace su migración propia encuentra la columna ya allí y regreso
temprano, tan *`test_a_fresh_database_and_a_migrated_one_have_the_same_schema` compara una lima
en contra él y pases mientras probando nada. Las migraciones quecreanmesa - 4, 6, 10 y 17 -
es la excepción de estar: cayendo una mesa entera en el *helper ejercitaría *SQLite más que
 este módulo.

**Una migración puede no siempre *backfill qué  añade, y diciendo cuál es cuál  es parte de añadir
un.** Migración 3 podría atribuir una anotación porque la lima ya bastante grabado para
 contestarlo; migración 7 no puede llenar en la familia de modelo de una conexión en absoluto, porque aquellas vidas
de respuesta en un modelo *cache el *kernel está prohibido para lograr. Migración 11 no puede llenar en el proveedor de una
conexión tampoco, y la razón difiere en un valor de manera que mantiene directamente: el familiar
existido y no podría ser leído de ahí, mientras el proveedor no existió para ser que escribe leído
*whichever la #motor pasa para servir que familiar hoy grabaría una decisión nadie hizo, en las filas
crearon antes de la cuestión estuvo pedida. Migraciones 12 y 13 añade columnas ninguna fila de existir podría
tener un valor para - el código de error de un trabajo fallado nunca fue grabado, y ninguna conexión podría haber
nombrado un *credential variable antes de la columna existida - tan *NULL es sencillamente la verdad, y
migración 14 así mismo deja la cita de creación de un proyecto *NULL porque nada encima el disco grabó
uno. Migración 15 es la otra forma: el origen de una conexión *está* implicado por qué la fila
ya aguanta - la ruta local única nunca *fetched del *hub, un *endpoint es alguien es propio -
tan lo *backfills de la clase con la regla propia del ámbito más que dejar *NULL para significar
algo una fila fresca  nunca mala. Dónde el valor es incognoscible aquí, la
columna llega *NULL y algo fuera del *kernel llena él en más tardío - y la columna  propio
*docstring dice cuál, así que un lector  no equivocación una ausencia sincera para un paso olvidado.
Migración 16 añade ninguna columna en absoluto: él *reshapes la fuente-índice de origen para llevar el
plazodegamas canónicas, y *backfills nada — una fila escrita antes de las gamas existieron tiene no
*`$.ranges` tono, el cual el índice nuevo lee tan igual *`''` unas tiendasdeselección de clip entero.
Migración 17 crea el *`preprocessing_recipes` totalidad de mesa y *backfills nada: ninguna receta
existida antes de que lo, y una exportación que aplicó ninguno es lo que  cada exportación más temprana era.
Migración 21 anexa un *nullable *JSON *`calibration` columna a *`source` y a *`asset`, y
*backfills nada: ninguna calibración podría ser declarada antes de que lo. Tampoco la columna es un plazo  de la
fuente-índice de origen - ver [fuentes.*md](sources.md#camera-calibration).
Migración 22 anexa un *nullable *`frame` columna a *`source` y un *nullable *JSON *`point_cloud`
Columna a *`asset`, y *backfills nada: ningún punto-fuente de nube o la ventaja existida antes de que lo, así que
cada fila de existir es un directorio de imagen , un clip o una imagen, para qué *NULL es la verdad.
Migración 23 anexa un *nullable *`group_label` columna a *`asset` y *backfills nada: ninguna
importación escribió un grupo antes de que lo, y la #sello es *provenance escrito al principio llegada, así que una
ventaja importó más temprana mantiene *NULL incluso cuándo los mismos bytes están importados otra vez - ver
[emisiones.*md](releases.md#the-split-recipe).
Migración 24 crea el *`frame_occurrence` mesa y *backfills una ocurrencia por ventaja de quién
origen grabado es una #puesto  en un *`video` fuente, de *`source_id` y *`frame_index`. Aquello es el
primer-origen visto sólo: una #puesto cuyos bytes *deduplicated a una ventaja más temprana nunca fue
grabada, así que un clip importado antes de que  puede aguantar menos ocurrencias que marcos  extrajo, y la
migración no inventa el desaparecido unos. Descompuso animaciones en un directorio de imagen no es una
secuencia y coger ninguno - ver [*ingest.*md](ingest.md#identity-is-content-origin-is-provenance).
Migración 25 crea *`track` y *`track_observation` totalidad y *backfills nada: ninguna pista existida
antes de que lo. Cada tono de una observación *cascades - de su pista, su ocurrencia y su anotación -
tan *`annotation` y *`frame_occurrence` unir *`asset` como mesas una migración más tardía no puede reconstruir
sin contar aquellas filas primero - ver [anotaciones.*md](annotations.md#a-track-observes-annotations-an-annotation-knows-nothing-of-tracks).
Migración 26 deja *`frame_occurrence.timestamp` ser *NULL, cronometrando una fuente nunca grabó. *SQLite
No puede relajar *`NOT NULL` en sitio, así que  copia cada *`frame_occurrence` y *`track_observation` fila
a mesas provisionales, gotas y recrea ambas mesas de *`_tables.py`, y copia las filas atrás,
así que el reconstruir *cascades nada. Sólo declaró las columnas están copiadas, tan antes de cualesquier carreras de paso del legado en
una lima estamparon abajo 26 el puente compara *whichever de las dos mesas
 aguanta, y cualquier gatillo encima les, con el *schema esta migración espera, y rechaza una diferencia con
*`WorkspaceSchemaMismatch`. Un índice declarado que es sólo ausente, el cual un interrumpido *upgrade hojas,
no es rechazado allí: el reconstruir lo crea. Cuándo *`timestamp` es ya *nullable nada está reconstruido,
Y la comparación después de los pasos de legado rechaza el índice ausente. Las migraciones pendientes corridas dentro de un explícitos *`BEGIN`, porque *pysqlite
abre una transacción sólo antes de que DML: sin él un fallo después de las gotas habría dejado la lima
sin sus mesas, y ahora  rueda la generación entera atrás. No reescribe ningún valor: un *`0` un más temprano *CVAT la importación dio un marco no puede ser dicho
de un grabado uno, así que  se queda *`0`.
Migración 27 anexa un *nullable *`group_label` columna a *`ingest_job` y *backfills nada: ninguna
carrera podría declarar un grupo de captura antes de que lo, tan *NULL es la verdad para cada fila de existir.  Es
el grupo  una carrera escribe a las ventajas  crea - ver
[fuentes.*md](sources.md#declaring-a-capture-group).
Migración 28  igual para *`video_import`: una importación de clip puede declarar sus marcos un grupo de captura,
la sesión aguanta la #sello hasta que comete, y *NULL es la verdad para cada sesión más vieja.
Migración 29 anexa un *nullable *`unreviewed_asset_count` a *`release`, el leer *cache de un
manifestar es récord de consentimiento ([emisiones.*md](releases.md#the-manifests-own-format-version)). Él
*backfills nada: ningún manifiesta podría grabar consentimiento antes de que lo, tan *NULL, leído como 0, es la verdad
para cada emisión de existir.
Migración 30 anexa un *nullable *`began_labeled` a *`annotation_job_asset`: si la ventaja
llevó cualquier anotación cuándo el trabajo estuvo cortado encima lo, escrito una vez por el insertar en aprobación y
nunca actualizó. El guardia de emisión compara él con las #sello de la ventaja en publicar
([*datasets.*md](datasets.md#a-member-emptied-under-open-work)). Él *backfills nada: las anotaciones están
eliminadas francamente, así que una fila de existir no puede decir lo que su ventaja empezó con, y *NULL está leído como ninguna
evidencia.
Migración 31 anexa un *nullable *`bulk_confirmed` a *`annotation_job_asset`: 1 cuándo un *bulk
confirmación del trabajo  *pre-*labeled los marcos puestos el progreso de la fila, escrito dentro del mismo *guarded
actualización como el movimiento y aclarado por el movimiento próximo
([trabajos.*md](jobs.md#confirming-a-jobs-pre-labeled-frames-in-bulk)). Él *backfills nada: ningún *bulk
la confirmación existida antes de que lo, tan *NULL, leído como mover encima el enmarca, es la verdad para cada
fila de existir.
Migración 32 añade nada y saca el *NaN y números infinitos el ámbito ahora residuos
([anotaciones.*md](annotations.md#a-number-is-finite-on-every-surface)), porque un almacenado uno
Falla validación en cada leído. Ningún valor finito es el  significó, así que nada está reparado: una
anotación cuya geometría aguanta uno está eliminado, con su observación de pista; un atributonofinito
el valor está caído de su anotación; y un atributonofinito *default en un *schema la versión
o el borrador acaece no *default.
Migración 33 crea *`inference_provenance` totalidad y anexa un *nullable *`inference_id` a
*`annotation`, nombrando la fila que dice cómo un modelo hizo la #sello - modelo *id, revisión, tarea,
#motor y clase puntuales ([anotaciones.*md](annotations.md#provenance-is-the-models-own-rule-not-the-services)).
Una fila  *id es un *UUIDv5 de su contenido, así que escritura uno es un insertar-o-ignorar y cada #sello hizo
la misma manera lo comparte; las filas nunca son eliminó. *`inference_id` No es un tono extranjero, para
*`job_id`  razón. Él *backfills nada: una #sello más vieja grabó *`model_ref` y *`confidence`
y nada más, tan *NULL, leído como no grabado, es la verdad para cada fila de existir, y
*`model_ref` queda exactamente como  era. La emisión manifiesta no lleva el récord, así que  mueve ningún
manifestar *hash y ninguna verificación de emisión.
Migración 34 anexa un *`components` columna a *`inference_provenance`, aguantando el ordenó
fases de un *composite #sello como *JSON ([anotaciones.*md](annotations.md#provenance-is-the-models-own-rule-not-the-services)).
 Es aditivo: una fila de existir mantiene su *id y lee como ninguna fase, una filademodelo solo escrita
después mantiene el *id lo siempre tuvo, y sólo un *composite el récord coge un *id aquello incluye sus
fases.
Migración 35 crea el índice único parcial *`uq_job_live_pre_label` sobre el trabajo de anotación nombrado
en el *payload de cada *`queued` o *`running` *`annotation.pre_label` fila, así que unos controles de trabajo como máximo
uno vivo *pre-etiquetar corrido
([de fondo-trabajos.*md](architecture/backend/jobs.md#one-live-pre-label-run-per-job)).
Una lima puede ya control dos filas vivas para un trabajo, desde un *inline la carrera nunca unió uno; por trabajo
el más viejo *`running` estands de fila (más el más viejos *`queued` un) y cada cual otra fila viva está resuelta
con una razón, un *`queued` uno *`cancelled` y un *`running` uno *`failed`. Nada más está reescrito,
y un segundo pase es un no-*op.
Migración 36 crea *`asset_depth` totalidad y *backfills nada: ninguna generación más temprana almacenó un
mapa de profundidad. Una fila es el descriptor  del un mapa de profundidad de una ventaja de imagen, *keyed por la ventaja y
*cascading De él, y su *`content_hash` nombres las muestras en el *blob tienda, así que un *workspace
verificar y una cuenta de copia de seguridad que *blob como *referenced
([el almacenamiento *layout](architecture/decisions/a-depth-map-is-a-per-asset-raster-not-an-annotation.md#storage-layout-decided-in-1714)).
Migración 37 añade *`asset_depth.origin`, *`NOT NULL`, y *backfills él de *`source`, la evidencia
única una fila de existir tiene: una fuente de la valoración de profundidad de la forma escribió, *`<model_id>@<40 hex
digits>`, es *`estimated`, y cada otra fila *`imported`, desde entonces nada encima el disco dice que un mapa estuvo
medido. Él *backfills sólo cuándo  añade la columna, así que un segundo pase nunca lee un origen
grabado encima. También añade *`release.excluded_estimated_depth_count`, el leer *cache de un manifestar es
*`excluded_estimated_depth`, con nada a *backfill: ningún más temprano publica podría dejar un mapa fuera, tan
*NULL lee como 0
([*origin](architecture/decisions/a-depth-map-is-a-per-asset-raster-not-an-annotation.md#origin-decided-in-1792)).
Migración 38 anexa un *nullable *JSON *`annotation.derivation`: cómo una #sello aceptada de una propuesta
estuvo derivada - su clase, propuesta, ocurrencia, semillas y sus revisiones, algoritmo y
configuración
([anotaciones.*md](annotations.md#an-accepted-proposal-says-what-it-was-derived-from)). Uno récord
por #sello, así que  es almacenó *inline más que compartido como *`inference_id`. Él *backfills nada:
las semillas y configuración una #sello estuvo derivada con nunca fue almacenado, tan *NULL, leído como no
grabado, es la verdad para cada fila de existir, y ninguna emisión manifiesta lo lleva.
Migración 39 crea *`asset_embedding` totalidad y *backfills nada: ninguna generación más temprana almacenó un
*embedding. Una fila es el descriptor  de uno vector almacenado de una ventaja o de una región de él, identificado
por *`(key, asset_id)` y *cascading de la ventaja (dentro uno proyecta el contenido de una ventaja *hash es
único, así que dos ventajas comparten un claves sólo a través de proyectos), con el opcionales *`annotation_id` y
*`occurrence_id` de una región, el modelo  *id, revisión y *preprocessing *hash, la dimensión, y un
*`content_hash` que nombres el vector en el *blob tienda, así que un *workspace verificar y una cuenta de copia de seguridad
que *blob como *referenced. Una fila no graba la extracción de región gobierna su tono estuvo computado
debajo; *staleness está juzgado por *recomputing tonos, así que una caja movida o una regla cambiada deja una fila *stale
Sin cualquier columna que cambia. Las filas son sólo nunca añadió: un vector cuyas parones claves que emparejan es *stale
y se queda listado
([el *decision](architecture/decisions/dataset-embeddings-are-server-side-vectors-keyed-by-content.md)).
Migración 40 crea *`class_example_bank_entry` totalidad y *backfills nada: ninguna generación más temprana
mantuvo un banco. Una fila es una entrada  del banco de *`(project_id, schema_version, label_class)`, identificado
por aquellos, la polaridad, la ocurrencia y un *`entry_key` (un positivo  anotación *id, un negativo
revisión), y *cascading del proyecto sólo. *`occurrence_id`, *`asset_id` y *`annotation_id` tiene
no tono extranjero, así que una #sello eliminada o el marco deja su entrada para ser informada *stale. La fila aguanta la fuente del
ejemplo, #puesto, geometría y revisión, el contenido de ventaja *hash y el *embedding tono e
identidad de modelo de un positivos  región; ningún vector y no *blob, así que un *workspace verifica cuenta no *blob
para él y una copia de seguridad lleva él dentro de la base de datos
([el *decision](architecture/decisions/a-class-example-bank-holds-references-never-copies.md)).

** hay no *downgrade rutas, intencionadamente.** Nada anda una lima atrás, en la cadena
de legado o en las revisiones, y una complexión más vieja rechaza una lima un más nuevo uno emigrado
(*`WORKSPACE_FORMAT_TOO_NEW`, ve [Recuperando un *workspace](recovery.md#opening-a-migrated-workspace-with-an-older-visionset)).
La manera atrás es el *pre-copia de seguridad de migración.

### El *upgrade, inicio para acabar

Cualquier superficie que abre un *workspace - el CLI, el servidor, *MCP, el *SDK - carreras
*`WorkspaceService.open`, y un abiertos es la cosa única que *upgrades un *workspace;  hay no
separado *upgrade orden. Un *workspace es *upgraded cuándo sus marcadores dicen que es detrás de la jefa de
esta complexión: una lima estampada por una emisión antes del *Alembic *baseline (*`format_version` en o bajo la
cadena de legado  último, sin *`alembic_version` mesa) o uno en una revisión más temprana. Un fresco
*`init` crea la jefa directamente, corriendo cada revisión del *baseline en una transacción.
Un *workspace ya en la jefa no es tocada allende el modo de revista, así que un segundo abierto hace ninguna
obra y toma ninguna copia de seguridad.

```mermaid
flowchart TD
    start[open] --> classify["classify both markers<br/>one read-only snapshot"]
    classify -->|"too new, unknown revision,<br/>markers disagree, not one workspace row"| refused["refused: nothing written,<br/>no backup"]
    classify -->|at the head| head["compare the schema with the head's<br/>set WAL, the only write"] --> done
    classify -->|behind the head| rehearse["rehearse the whole upgrade<br/>on a copy outside the workspace"]
    rehearse -->|fails| refused
    rehearse -->|passes| lock["writer exclusion:<br/>nothing else may have it open"]
    lock -->|busy| refused
    lock --> backup["verified backup into backups/"]
    backup -->|fails| refused
    backup --> txn["BEGIN IMMEDIATE, re-read the markers"]
    txn -->|changed since classified| rollback
    txn --> kind{"which file?"}
    kind -->|"legacy: no alembic_version"| legacy["pending legacy steps,<br/>then the bridge stamps the baseline revision"]
    kind -->|"managed: behind"| revs
    legacy --> revs["revisions above the baseline,<br/>both markers written"]
    revs --> check["compare the schema with the head's"]
    check -->|a gap| rollback["roll back: old markers,<br/>backup kept"]
    revs -->|a step fails| rollback
    check -->|matches| commit[COMMIT] --> done[opened at the head]
    rollback --> retry["raised; the next open starts again,<br/>or restore the backup"]
```

Los dos marcadores mueven juntos. Ambos están escritos dentro del *upgrade transacción, así que una lima es en
sus marcadores viejos o en la jefa, nunca entre; el sello está comprobado por el *schema comparación
antes de *`COMMIT`, no confiado en ([el sello es un *claim](#the-stamp-is-a-claim-and-it-is-checked)).
El ensayo y la copia de seguridad venida antes del primero escribir al *workspace, así que cada negativa
encima les lo deja exactamente como  era. Los pasos están dibujados contra las limas  tocan en
[*workspaces.*md](workspaces.md#what-open-writes-and-in-what-order), y qué para hacer sobre cada
negativa es en [Recuperando un *workspace](recovery.md#when-open-refuses).

### La copia de seguridad antes de una migración

Sin un *downgrade ruta, la manera atrás de una migración es una copia  de la lima de antes de que lo.
*`WorkspaceService.open` Toma uno: cuándo la lima es detrás de la jefa - un *upgrade, no una lima fresca
y no una corriente un -  escribe una copia de seguridad a
*`backups/pre-migration-v<old>-to-v<new>-<UTC time>-<suffix>/` **antes de** *`initialize()` carreras, bajo
la exclusión de escritor (*`MetadataStore.writer_exclusion()`), el cual rechaza *`WorkspaceBusy` mientras
cualquier cosa más tiene el *workspace abierto y *re-lee los marcadores  clasificó. Qué aquella lata
de exclusión y no puede ver es debajo
[*Concurrency, *plainly](workspaces.md#concurrency-plainly).

**La migración está ensayada antes de la copia de seguridad.** *`MetadataStore.check_upgrade()` Copias la
base de datos y su escribir-adelante registro, bajo una cerradura leída y la tienda  ocupado *timeout, a un
directorio provisional fuera del *workspace (*`visionset-upgrade-check-*` en el
directorio provisional del sistema), corre *`initialize()` en la copia y lo elimina. Una lima los marcadores ya residuos -
demasiado nuevos, *inconsistent, o sin exactamente uno *`workspace` fila - está rechazado por
*`check_upgrade()` antes de que aquello, de uno leído-único *snapshot. Una vez el *schema está sabido para
ser bien, *`check_upgrade()` también lee que fila - en la lima en la jefa, en el *upgraded copia
*otherwise - y rechaza uno puede no leído con *`WorkspaceCorrupt`. Cualquier cosa la migración real criaría
 - *`WorkspaceSchemaMismatch`, *`WorkspaceCorrupt` para un averiado 0.0.1*b1 o 0.0.1*b2 lima,
*`WorkspaceBusy` - está criado allí, así que un *workspace esta complexión puede no *upgrade está rechazado antes de que
cualquier cosa está escrita a él, y *retrying tal un abierto nunca llena *`backups/`. La sala de necesidades de la copia
en el directorio provisional; sin él el abierto está rechazado con *`WorkspaceDiskFull` nombrando que
directorio, no el *workspace  disco. La secuencia está dibujada en
[*workspaces.*md](workspaces.md#what-open-writes-and-in-what-order).

La copia de seguridad él es un normal un (ve
[*workspaces.*md](workspaces.md#backup-verify-and-restore)): Un *snapshot de *`visionset.db`, *`blobs/`
y *`exports/`, y un manifestar, con *`uploads/`, un *pre-liberar *`models/` directorio, *`.ui-session`, escritor *temporaries y
*`backups/` él dejó fuera. *Blobs Y publicó las exportaciones son duras-enlazados más que copiados dónde
el sistema de lima deja, cayendo atrás a una copia a través de aparatos, porque tampoco es nunca reescrito en
sitio y copiándoles antes de que cada *upgrade haría un *upgrade costado la medida del *dataset. La
base de datos *snapshot es el copia llena. El *`<suffix>` mantiene dos abre en el mismo segundo aparte.

Si la copia de seguridad falla - un disco lleno, un rechazado escribe, una base de datos que falla su control rápido, un
enlace simbólico bajo *`blobs/` o *`exports/` - *`open` cria que error, su mensaje que dice la
copia de seguridad antes de la migración falló, y la migración  no corrida: el *workspace queda en su generación
vieja, *untouched, más que *upgraded sin una manera atrás. Estas copias de seguridad nunca son eliminadas
automáticamente. Para volver, *`visionset workspace restore` la copia de seguridad a un directorio fresco; el
restaurado *workspace controles los marcadores  hubo antes, así que la complexión que escribió  lo abre tan  es
y esto construye *upgrades lo otra vez, después de otra copia de seguridad
([Rodando un *upgrade *back](recovery.md#rolling-an-upgrade-back)).

*`initialize()` Clasifica la lima de ambos marcadores - *`alembic_version` y *`_visionset_meta` -
en uno leído-único *snapshot, y sólo entonces escribe:

| La lima | Qué pasa |
| --- | --- |
| mesa-menos | *WAL; entonces una transacción bajo *`BEGIN IMMEDIATE` aquello requiere la lima mesa quieta-menos (más *`WorkspaceAlreadyExists`), crea cada revisión del *baseline y sellos tanto marcadores |
| en la jefa | el *schema está comparado con la jefa es, leído-único; entonces *WAL - nada más está escrito, *`initialize()` es idempotente |
| detrás de la jefa | *WAL; entonces una transacción bajo *`BEGIN IMMEDIATE` en exclusivo cerrando modo: los marcadores leídos otra vez, los pasos de legado pendientes después de un 0.0.1*b1 o 0.0.1*b2 la lima está convertida, el puente que sellos el *baseline revisión, las revisiones encima lo, el *schema comparados con la jefa es, *`COMMIT` |
| detrás, y un paso de legado encuentra una mesa o la columna declarada que pierde | *`WorkspaceSchemaMismatch` nombrando el paso y qué falta; los corros de transacción atrás y la lima mantiene ambos de sus marcadores de |
| marcadores viejos diferentes de los *`check_upgrade()` clasificados, u otra conexión que aguanta la lima | *`WorkspaceBusy`, nada escrito; marcadores ya en la jefa bajo la cerradura comete nada y abrir |
| un legado *schema aquello difiere del congelado uno después de sus pasos, o, en una lima estampó abajo 26, antes de que les en una migración de mesa 26 reconstruye | *`WorkspaceSchemaMismatch` nombrando la primera diferencia; los corros de transacción atrás. *`visionset workspace check` Les lista todo, y [*`workspace recover`](recovery.md#a-workspace-whose-schema-drifted) puede escribir una copia reparada |
| rechazada por sus marcadores | *`WorkspaceFormatTooNew`, *`WorkspaceSchemaMismatch` o *`WorkspaceCorrupt` antes de cualquier escribir - *upgrades la carrera única envía |
| no una base de datos legible | *`WorkspaceCorrupt` |

*WAL Está puesto fuera de la transacción porque *SQLite residuos para cambiar el interior de modo de la revista un;
la razón para *WAL es debajo [Conexión *posture](#connection-posture). *Alembic  propio *`INFO`
*bookkeeping es *silenced mientras estas transacciones corridas, así que nunca logra la salida de una superficie.

### El sello es una reclamación , y  está comprobado

Cada fila de aquellos restos de mesa encima uno gobierna: **un *schema el cambio llega con una versión para ir
con él.** Nada aplica la regla, así que una columna añadió a *`_tables.py` sin una migración
junto a él deja cada ya-estampado *workspace corto de él mientras el sello todavía lee
actual — cuál significa la segunda fila encima, "nada", también sería lo que una lima que
perdió una columna coge. *`create_all` No lo reparará:  crea perder
*mesas*, deja un existiendo un exactamente como  lo encontró, y de todas formas carreras únicas mientras
algo es pendiente, el cual en una limayaestampada es nada. La lima abre tan
actual y la primera declaración que nombra la columna ausente falla dentro de una petición.

Aquello pasado ([#277*](https://github.com/Robomous/VisionSet/issues/277)): un *workspace
desaparecido *`source.display_name` abierto *cleanly y contestó **500 *`WORKSPACE_CORRUPT`** -
opaco, de tres rutas no relacionadas, con la causa sólo en el registro del servidor.

Tan *`initialize()` compara el reflejó *schema contra *`Base.metadata` y cria
***`WorkspaceSchemaMismatch`** nombrando la primera mesa desaparecida o columna. Tres cosas aproximadamente
 es deliberado:

- **Único *desaparecido* es un *mismatch.** Un holding de lima más de *`_tables` declara estuvo escrito
  por una complexión más tardía; nada aquí selecciona una columna no nombra, así que el extra uno es
  inerte, y el sello de versión es qué está supuesto para coger aquella dirección en todo caso.
- **No es un *`WorkspaceCorrupt`.** Nada sufre menoscabo - esto es una base de datos válida  de una
  generación diferente, y "corrupto" envía el lector para mirar en su disco.
- ** Corre donde una negativa escribe nada.** En la jefa  corre leído-único, antes del
  modo de revista está puesto. En una lima que es creado o *upgraded  corre dentro de la transacción,
  antes de que *`COMMIT`, así que unos corros de vacío reculan ambos marcadores con el *schema cambio en vez de dejar
  una lima estampada en la jefa sin las mesas de la jefa.

 Corre en cada abierto, fresco unos incluidos, el cual es lo que  marcas un desacuerdo entre
reflejo y *`_tables` fallar uno prueba nombrada más que cada *workspace esta complexión crea.

### La cadena de legado congelada

El *`Migration` la lista está congelada en formato 40. Ninguna entrada está anexada y ninguno está editado - un
*workspace ya estampado en una versión nunca lo corre otra vez. Cada *schema cambio después de que aquello es
un *Alembic revisión después del *baseline revisión, el cual mapas a formato 41 y complexiones exactamente el
*schema los fines de cadena congelados en; el récord de decisión
[Un *workspace la base de datos tiene una revisión y uno *format](architecture/decisions/a-workspace-database-has-one-revision-and-one-format.md)
es el contrato. Abriendo un *workspace detrás de la jefa corre cualesquier pasos de legado son pendientes, el
puente que sellos el *baseline revisión, y las revisiones encima lo, en una transacción; un nuevo
*workspace carreras las revisiones sólo. *`FORMAT_VERSION` - L, el último formato de la cadena congelada, no la
jefa es - está derivado de la lista, así que no puede ir a la deriva.

Las migraciones de legado construyen su *schema de *`_legacy_tables`, una copia congelada de qué
*`_tables` declarado en formato 40, nunca de *`_tables` él; una prueba clava el DDL que la copia
compila a, y un contrato de importación mantiene la cadena fuera de *`_tables` y el *mappers.

Cuatro reglas rigieron cada entrada después del *baseline mientras la cadena creció, y ninguno de ellos
aplica al *baseline él.  Están escritos abajo aquí porque  explican el código que
estancias:

** Tiene que ser idempotente.** Migración 1 es *`create_all` del entero congelado *metadata, así que una
base de datos fresca ya aguanta lo que cada migración más tardía añade. Una migración más tardía existe sólo
para ya-estampó bases de datos, y aún así él todavía carreras contra el frescos un que ya
lleva su cambio. Cada cual uno comparte el *schema objeto con *`_legacy_tables` más que
repetir el DDL - *`checkfirst=True` en un *`Table` o un *`Index`, un control de inspector para una
columna (*SQLite tiene no *`ADD COLUMN IF NOT EXISTS`), y *`CreateColumn` / *`CreateIndex` para
compilar el DDL del objeto él.

***SQLAlchemy No puede reflejar un parcial o expresión-índice basado**, tan *`checkfirst` informa
uno ausente y *re-asuntos un *`CREATE` que entonces falla en cada base de datos fresca. Aquellos piden
*SQLite en cambio, vía *`CreateIndex(index, if_not_exists=True)`. Dos índices aquí son en aquella
categoría: *`uq_source_project_kind_path_fps_ranges_scale` (sus plazos de expresión son
*`json_extract`/*`coalesce` expresiones sobre *`video`) y
*`uq_annotation_asset_classification` (parciales, en la geometría de etiqueta).

**Una columna que llega por *`ALTER` está declarado último en su clase de fila**, porque *SQLite lo
anexa. *Anywhere Más, el *`create_all` ruta y la ruta de migración *emit diferente
*`CREATE TABLE` texto y un *workspace  *schema depende encima cuándo  estuvo creado. Un *`NOT NULL`
la columna añadió de este modo también necesita un *`server_default`, porque *SQLite residuos para añadir uno
sin un valor para las filas ya allí - *`annotation_job_asset.position`,
*`annotation.attributes` y *`ingest_job.processed` llevar uno para aquella razón y mantenerlo.

**Una columna que lleva un tono extranjero no puede llegar por *`ALTER` en absoluto.** *SQLite Olas un tono
añadido *inline en la columna; *`create_all` deletrea uno como constreñimiento de mesa; los dos textos
difieren. Tal columna necesita una mesa reconstruye - y bajo *`PRAGMA foreign_keys = ON`, el cual
estos conjuntos de tienda en cada conexión, *`DROP TABLE` carreras un implícitos *`DELETE` que *cascades
a niños **silenciosamente, sin criar**. Así que un reconstruye tiene que contar los niños primero,
y un reconstruir de una mesa poblada tiene que preservar sus filas y todas las filas  dependientes. Migración 26
ilustra cómo para copiar y restaurar ambos una mesa y sus filas dependientes en una transacción. *`asset` Es el ejemplo de estar
del segundo caso: cuatro *`ON DELETE CASCADE` niños y dato nadie puede perder, el cual es
por qué *`asset.source_id` es el remisión en este *schema aquello no es un tono extranjero.

*`format_version` Aquí es la *generación* de base de datos. Validando el encima-disco *workspace diseño
alrededor él - directorios, el *blob-raíz de tienda, qué hace un directorio un *workspace en absoluto -
pertenece a *`WorkspaceService`; ve [*workspaces.*md](workspaces.md).

### Cambiando el *schema después del *baseline

Cada *schema cambio después del *baseline es una lima de revisión en
*`src/visionset/kernel/adapters/revisions/`, una fila en *`FORMATS` junto a él, y un cambio de emparejar
a *`_tables`. *`uv run python scripts/check_revisions.py` Es la puerta; #CI carreras él en el *`python`
trabajo, *`scripts/check.sh python` carreras él localmente, y *`tests/scripts/test_check_revisions.py` pausas
cada regla en una copia real de la cadena.  Lee las limas y nunca edita uno.

|  Falla encima | Qué |
| --- | --- |
| Más de uno encabeza, un fusionar revisión, una segunda raíz, un ciclo | La revisión *graph está leído de cada lima  literal *`revision` y *`down_revision`. La cadena es lineal, así que dos revisiones escritas en paralelo está resuelto por *re-*parenting el fusionó segundo, nunca por un fusionar revisión. |
| Un antepasado desaparecido, un *id declarado dos veces | Un *`down_revision` ninguna lima declara nombra la lima y el *id; un padre eliminado deja su niño *dangling. |
| Un formato somete aquello no es total, en orden de cadena, uno por encima del último formato de la cadena de legado y ascendiendo por uno | *`FORMATS` contra las limas de revisión y *`MIGRATIONS[-1].version`. |
| Un editado, rebautizado o sacó revisión grabada, o una revisión sin manifestar entrada | *`scripts/released_revisions.json` récords el nombre de lima de cada revisión y *SHA-256. Finales de línea y finales *whitespace está normalizado fuera; sangría y cada otra cuenta de carácter. |
| *Schema Drift | La cadena está corrida de una lima vacía y comparado con *`_tables`, en las dos capas abajo. |

**Cada revisión está grabada, y un grabado uno está congelado.** La puerta falla en una lima de revisión
sin entrada en *`scripts/released_revisions.json`, así que la atracción pide aquello añade unos récords
de revisión él en el mismo cambio con *`uv run python scripts/check_revisions.py --record <id>`
(una revisión todavía en la reseña es *re-grabado por eliminar su entrada propia de aquel mismo
*uncommitted cambio; nada ya en *`main` puede ser). *`--record` Sólo anexa: un grabado *id
cuyo texto cambió está rechazado. Editando una revisión fusionada y su *hash junto derrotaría el
control, así que CI también corre *`--against <base commit>`, el cual falla cuándo una entrada la base comete
grabada estuvo sacado o cambiado en la petición de atracción. Una base sin manifestar está aguantado a las
limas de revisión  contiene, *hashed como  son, así que el cambio que presentó el manifiesta no
podría reescribir el *baseline tampoco. El *hash ignora finales de línea y finales *whitespace en cada
línea, el cual incluye final *whitespace dentro de un triple-serie citada.

***Schema El drift está comparado dos veces, porque *SQLite cosas de escondrijos de reflejo.** La primera capa
es *Alembic  propio *autogenerate comparación encima reflejo, con tipo y servidor-*default
comparación encima, y sus diferencias leídas como operaciones (*`remove_table`, *`add_column`). El segundo
compara el *`CREATE` texto *SQLite tiendas para cada objeto, *whitespace colapsado, contra una lima
construida de *`_tables` con *`create_all`; nada en él depende en qué reflejo puede asomar. Los
objetos únicos excluyeron es *Alembic  propio *`alembic_version` mesa y su tono, nombrado en el
guión. Estos son los vacíos de reflejo , cada aguantados por una prueba que complexiones la diferencia, reflejo
de espectáculos silencioso y asoma el texto almacenado que falla:

- Un índice de expresión, el cual reflejo *skips con un aviso;
- el *`WHERE` predicado de un índice parcial;
- un *`CHECK` constreñimiento, el cual *autogenerate nunca compara;
- un *unnamed constreñimiento, el cual tiene ningún nombre para emparejar encima;
- un interior de ortografía del tipo una afinidad, como *`VARCHAR(30)` contra *`VARCHAR`.

Un servidor *default no es un vacío: ambas capas loven. Una comparación que depende encima orden de columna es
deliberado, así que una columna añadida por *`ALTER` está declarado último en su clase de fila en *`_tables`.

**Revisado *autogeneration.**  hay no *`alembic.ini` y no *`env.py`, tan  hay no
*`alembic revision --autogenerate`. Cambio *`_tables`, corrido la puerta, y leer el
*autogenerate diferencias  imprime como borrador de la revisión. Escribir la revisión a mano de
aquel borrador, tan explícito *`op` llamadas o SQL que alfiler el *schema, importador nada de
*`visionset` (una regla *`tests/architecture/test_revision_sources.py` controles), entonces corridos la puerta otra vez
hasta que  es silencioso. Un *reviewer lee la revisión, no el borrador: *SQLite no puede alterar más
cosas en sitio, y un generado reconstruye de una mesa poblada no cuenta los niños
*`ON DELETE CASCADE` eliminaría.

**Una mesa rebautiza es una mesa reconstruye.** *`ALTER TABLE ... RENAME` Marcas *SQLite reescribir el almacenado
*`CREATE` texto con nombres citados, el cual ningún *`_tables` *declaration productos, así que la capadetexto
almacenado se quedaría rojo para bueno. Crear la mesa nueva, copia las filas, gota el viejo un, contando
lo que *`ON DELETE CASCADE` sacaría primero.

**Migraciones de dato** son declaraciones  en la revisión, dentro de la transacción la visita ya
controles: ningún *`commit`, ningún *`PRAGMA`, ningún *`batch_alter_table` sin *`copy_from`. La puerta de drift ve
*schema sólo, así que una migración de dato necesita su prueba propia: una base de datos en la revisión anterior
que aguanta filas, *upgraded, entonces leídos atrás. Cuenta lo que un reconstruye  *cascade fuera antes de que  corre.

**Ramas de revisión concurrente.** Dos atracción pide que cada cual añade una revisión en la jefa actual
es dos jefas una vez el segundo cumple el primero, y la puerta falla con ambos nombrado. El segundo para
fusionar *rebases: puesto su *`down_revision` a la jefa ahora en *`main`, movimiento su *`FORMATS` fila después del
 primero, y correr la puerta. Ningún fusionar la revisión está escrita.

El *`wheel` el trabajo instala la rueda construida y corre *`tests/packaging`, el cual incluye
*`test_installed_revision_chain.py`: la cadena del envase instalado es *upgraded de una lima vacía,
sus limas de revisión están comprobadas contra el manifestar y su *schema contra *`_tables`.

### Verificando liberado *workspaces y recuperación

El *v0.1.0, *v0.2.0 y *v0.3.0 *fixtures está poblado *workspaces: ventajas, anotaciones, una emisión
publicada y su *blobs. Cada cual es *upgraded a la jefa y juzgado por qué queda encima disco, leído con
la biblioteca estándar: ambos marcadores de versión (el *Alembic sello y *`format_version`), cada fila el
*upgrade no fue significado para cambiar, cada *blob  *hash, y el *schema  constreñimientos (DDL, índices
y tonos extranjeros) contra un *workspace *`init` creó.

```sh
# the kernel matrix: upgrade, fresh creation, repeated open, write, restore, interrupted upgrade
uv run pytest tests/kernel/test_workspace_upgrade.py tests/kernel/test_workspace_activation.py -q

# the installed wheel: the same invariants through the packaged interpreter, opt-in
bash scripts/build_dist.sh && VISIONSET_REQUIRE_WHEEL=1 uv run pytest tests/packaging/test_installed_released_workspaces.py -q
```

Para probar una rueda construyó otra manera, lo nombra: *`VISIONSET_WHEEL=/path/to/visionset-<version>-py3-none-any.whl`
en sitio de *`VISIONSET_REQUIRE_WHEEL=1`.

El *kernel la matriz falla un *upgrade en la copia de seguridad, un paso de legado, el *baseline sello, el
*`alembic_version` escribe, el *`format_version` escribir y el *schema control. Después de que cada cual, las
filas originales, *blobs y los marcadores son intactos, una copia de seguridad que restaura existe donde uno era previsto, y
un *retry *upgrades una vez. La prueba de rueda comprueba que un segundo abierto toma no copia de seguridad más lejana y que
la copia de seguridad restaura el liberado *workspace, filas y *blobs iguales, antes de que *upgrading lo otra vez.

Límites sabidos. El *runtime *schema control (*`_refuse_a_gap`) mira sólo para columnas y mesas
desaparecidas, así que una revisión que omite un índice o una regla de unicidad está cogido por la comparación de constreñimiento de
esta matriz y en ninguna parte en *runtime. El *fixtures lleva no *`CHECK` constreñimientos y dejar
muchos somete vacíos (9 en *v0.1.0, 11 en *v0.2.0), así que aquellas mesas están comparadas por *schema sólo.

### Qué las pruebas guardia quieto

*`tests/kernel/test_migrations.py` Mantenido la maquinaria y cayó el por-casos de generación.
Qué restos es lo que  la cadena congelada es todavía juzgada en contra:

- *`_schema()`, El cual normaliza cada *`CREATE` declaración *SQLite ha encima lima. Esto es la
  comparación  que cogió una columna declarada en la #puesto incorrecta, y  es la pieza  que
   *otherwise ser reescrito de memoria debajo presión de tiempo.
- *`test_two_fresh_databases_have_the_same_schema`, la mitad de determinismo, y
  *`test_a_fresh_database_and_a_migrated_one_have_the_same_schema` junto a él, el cual construye una
  generación-una lima con *`_at_generation_one` y lo emigra adelante para comparar.
- *`test_running_every_migration_again_changes_nothing`, El cual cubre el *baseline
  más que empezar en *`MIGRATIONS[1:]`.
- *`test_the_baseline_carries_each_uniqueness_index`, porque un servicio-regla de
  unicidad del nivel sin índice debajo  es un deseo , y nada más afirma los índices existen.
- *`test_the_newest_columns_are_declared_last_on_their_row_class`, El cual clava la cola
  declarada de *`annotation_schema` de modo que la primera migración para anexar una columna allí tiene un
  orden grabado de extender más que un *schema sólo nunca comparado a él.

## Frontera de dialecto

El motor de base de datos está escogido en uno coloca, el módulo privado
[*`kernel/adapters/_dialect.py`](../../src/visionset/kernel/adapters/_dialect.py).
*`SqliteMetadataStore` Complexiones su *URL y pide que módulo para admitirlo **antes de que**  crea el
directorio de padre y antes de que *`create_engine`, el cual importa la #motor. Un motor rechazado
por tanto deja ningún directorio, ninguna lima y ninguna #motor importada detrás. La selección lee el *URL
serie sólo. La negativa es un adaptador -nivelar *`NotImplementedError` que ninguna superficie logra,
porque el sólo *URL las complexiones de tienda es un *SQLite un.

*SQLite Es el único soportado *runtime en 0.3.1. *PostgreSQL Y apoyo de MySQL, sus #motor, y
el dato emotivo entre motores es fuera de alcance; la frontera sólo dice donde un segundo motor
tapón en y qué  tendría que proporcionar:

- **Transaccional DDL.** Una afección dura del
  [revisión y formato *contract](architecture/decisions/a-workspace-database-has-one-revision-and-one-format.md):
  un interrumpido *upgrade corro de mosto atrás. MySQL comete DDL implícitamente y nunca lo puede cumplir, así que
   está rechazado francamente; así que es cualquier récord de dialecto sin transaccional DDL.
- **Un escribir equivalente de cerradura a *`BEGIN IMMEDIATE`**, el cual *`hold_writes` y el marcador *re-el control
  confía encima, y ***snapshot lee** para *`read_snapshot`.
- **Los tonos extranjeros siempre aplicados**, sin por-cambio de conexión para olvidar.
- **Parcial y índices de expresión**, ***JSON funciones de ruta** y un ***upsert vocabulario**.
- **Explícito ordenando tonos** en sitio de *SQLite  *`rowid`.
- **Traducción de error por *SQLSTATE** en vez de *SQLite  nombres de error.
- **Mapeos para *UUIDs, *timestamps y *booleans**, el cual *SQLite tiendas como texto y enteros.
- **Catalogar lee** en sitio de *`sqlite_master` y *`PRAGMA`.
- **Ninguna lima *lifecycle.** Copia de seguridad, el *upgrade ensayo en una copia, *WAL y su sidecar archiva todo
  asume la base de datos es una  archiva; un motor de servidor necesita su respuesta propia a cada cual.

El [*SQLite *boundary](architecture/backend/sqlite-boundary.md) la página inventaría el *SQLite-concreto
construye dentro de los adaptadores, el poca aquella filtración exterior les, y los equivalentes un segundo
motor no ha contestado.

Una opción de conexión - un *URL, *credentials, una alocución de servidor - sería una decisión separada sobre
la superficie pública, no separar de esta frontera. Nota que *`SqliteMetadataStore.engine` es público
y expone el *SQLAlchemy motor; esta frontera no cambia aquello.

## Cuándo un escribir falla: el disco lleno y permisos

Ambos fallos dejan el *workspace *undamaged, y tampoco es *`WORKSPACE_CORRUPT`.

***`WORKSPACE_DISK_FULL`** - El disco que aguanta el *workspace tiene no espacial dejó. El escribir aquello pegó
 estuvo abandonado: una base de datos escribe está rodado atrás, y un medio-escrito *blob, exportación o cargar está
sacado más que publicó. Para recuperar, espacio libre en aquel disco (o mover el *workspace a un
más grande un mientras el servidor está parado), entonces repetir la operación. Un trabajo que corrió a  acaba
*`failed` con este mensaje y código; corrido lo otra vez después. Nada necesita reparar, y
nada tendría que ser eliminado de *`blobs/`, el cual es el dato .

***`WORKSPACE_NOT_WRITABLE`** - El sistema operativo rechazó un escribir: un error de permiso, o un
leído-sistema de lima única. El mensaje nombra la parte del *workspace aquello rechazado (base de datos, *blob
tienda, exportaciones o carga) y nunca una ruta. Marca seguro el usuario que corre *VisionSet posee el
*workspace directorio y todo debajo lo, y que su volumen no es montó leído-único, entonces
repetir la operación.

Dos límites en la clasificación. Un fallo de cuota (*`EDQUOT`) en las superficies de lima de la base de datos de
*SQLite como *`SQLITE_IOERR_WRITE` y tierras quietas como *`WORKSPACE_CORRUPT`; *`ENOSPC` está reconocido encima
toda la lima *seams. Y bajo una exportación dentro del *workspace, un *`OSError` criado por el formato
*plugin él está atribuido al *workspace, desde el *kernel no puede decir el *plugin  acceso
de lima propia de la exportación es.

Ambos están publicados encima DESCANSAR tan *`500` con su mensaje real, porque el mensaje es el
remedio ; el CLI lo imprime como su errordeuna líneas y sale 1, y *MCP regresos él en el error
*envelope bajo el mismo código.

## Limas provisionales unas hojas de proceso asesinadas detrás

Un *blob está escrito a un *temp lima en *`blobs/` y rebautizado a sitio; una exportación está construida bajo
*`exports/<release_id>/.tmp-*`. Un proceso asesinado *mid-escribir hojas aquellos *temporaries detrás.
*`visionset server` Les saca cuándo  empieza: entradas únicas cuyos nombres son exactamente lo que aquellos
escritores crean (*`blobs/.put-*`, el más viejos *`blobs/tmp*`, y *`.tmp-<format>-<token>`,
*`.tmp-<format>-<token>.zip` y *`.tmp-<format>-<token>.old` bajo *`exports/<release_id>/`, y un
cargar es *`uploads/.staging-<32 hex>` y *`uploads/.parts-<32 hex>`), y
sólo cuándo nada dentro ha cambiado para 24 horas (el más tardíos de modificación y tiempo de cambio,
desde entonces rebautizando unos movimientos de directorio sólo el segundo), así que un escritor que es vivo ahora mismo nunca pierde
su lima. Si un matar entre una exportación  dos rebautiza dejado la exportación anterior sólo tan
*`.tmp-<format>-<token>.old` y no *`<format>/` el directorio existe, la porra rebautiza el más nuevo uno
atrás en vez de eliminarlo. Final *blobs, escenificado carga (*`uploads/<digest>/`) y publicó las exportaciones nunca son candidatos, y el CLI
y *MCP las superficies no barren: un leído-la orden única escribe nada.

Dos otros escritores dejan *temporaries que **nada barre**: una copia de seguridad o restaurar complexiones en un
escondidos *`.<name>.tmp-<32 hex>` *sibling de su destino (incluyendo el *pre-copia de seguridad de migración es
bajo *`backups/`), y el *upgrade el ensayo copia la base de datos a *`visionset-upgrade-check-*`
en el directorio provisional del sistema. Cada cual está sacado cuándo su escritor falla normalmente; sólo un proceso
asesinado deja uno. [Recuperando un *workspace](recovery.md#leftovers-nothing-removes) dice cuándo  son seguros de
eliminar a mano.
