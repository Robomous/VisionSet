# Un *workspace la copia de seguridad es un directorio verificado

Estado: **aceptado** (#1319). Un *workspace la copia de seguridad es un directorio sencillo  de quién manifestar nombres cada
lima con su medida y *SHA-256, y *`WorkspaceService.open` toma un antes de que  emigra un más viejo
*workspace. El comportamiento está documentado en
[*workspaces](../../workspaces.md#backup-verify-and-restore) y
[*persistence](../../persistence.md#the-backup-before-a-migration), y los procedimientos en
[Recuperando un *workspace](../../recovery.md).

Esto *supersedes la nota más temprana en [*workspaces](../../workspaces.md#open---the-decision-table)
aquella copia de seguridad-antes de que-emigrar pertenecido con el CLI. Cada superficie abre un *workspace a través de la misma
llamada, así que una copia de seguridad tomada sólo por uno emerge dejaría el navegador, RESTO y *MCP *upgrading
sin uno.

## La regla

- **Una copia de seguridad es un directorio , no un archivo.**  Aguanta *`visionset.db`, *`blobs/`, *`exports/` y
  *`backup-manifest.json`, en las mismas rutas relativas el *workspace usos. Nada en él necesita
  *VisionSet para leer: *`sha256sum` lo comprueba, *`cp` lo restaura.
- **La base de datos es un *snapshot, nunca una copia de lima.**  Está tomado con *SQLite  copia de seguridad on-line *API
  en un leído-conexión única, así que  es compatible e incluye el escribir-adelante registro de un *workspace
  aquello es abierto en otro proceso, y  está escrito sin *`-wal` o *`-shm`.
- **El manifestar es el cometer punto.**  Nombra *`manifest_version`, el *VisionSet versión, el
  *workspace  *`format_version`, *`created_at` y cada lima;  está escrito último, y el
  directorio está rebautizado a colocar después de que lo. Un directorio sin un manifestar nunca fue una copia de seguridad
  acabada.
- **Una copia de seguridad nunca es abierta como *workspace.** *`open` Y *`init` rechazar un directorio que aguanta un
  manifestar, y el arriba buscar un *workspace parones en uno, porque abriendo cambiaría su
  base de datos y romper el manifestar.
- **Nada es *skipped silenciosamente.** Un enlace simbólico bajo *`blobs/` o *`exports/` rechaza la copia de seguridad,
  y tan hace un *blob aquello no empareja su nombre.
- **Único *workspace el contenido es en él.** *`uploads/`, *`models/`, *`.ui-session`, *`backups/` y el
  *temporaries unas hojas de escritor asesinadas no son. *`models/` Es el obsoleto *pre-pesos de emisión *cache;
  los pesos actuales nunca son en un *workspace en absoluto
  ([los pesos pertenecen al usuario, no el *workspace](weights-belong-to-the-user-not-the-workspace.md)),
  así que una copia de seguridad aguanta las conexiones' clavó remisiones y ningún peso.
- **Una copia de seguridad y un restaurar escribir sólo a un directorio fresco.** Tampoco fusiona a, ni
  *overwrites, cualquier cosa; una copia de seguridad nunca es escrita dentro del *workspace  copia.
- **Un restaurar está verificado antes de que  escribe.** Cualquier *mismatch lo rechaza, y una copia de seguridad de un más tardío
  *VisionSet está rechazado. Un más viejo uno está restaurado como  es y emigra en su próximo abierto.
- ***`open` Espaldas arriba antes de que  emigra, y no emigra sin la copia de seguridad.** La copia de seguridad va
  a *`backups/pre-migration-v<old>-to-v<new>-<UTC time>-<suffix>/` con *blobs y publicado
  exporta duro-enlazado, y nunca es
  eliminado automáticamente. La migración está ensayada en una copia fuera del *workspace primero, así que un
  *workspace esta complexión puede no *upgrade está rechazado antes de una copia de seguridad está escrita, y un *retried
La negativa nunca llena *`backups/`.

## Qué esto prohíbe

- Un formato de copia de seguridad que único *VisionSet puede leer, como un vertedero de base de datos o un archivo hecho de encargo;
- copiando *`visionset.db` como archivar mientras el *workspace puede ser abierto;
- restaurando sobre un existiendo *workspace, o "reparando" un en sitio de una copia de seguridad;
- una migración que carreras después de su *pre-copia de seguridad de migración falló;
- *pruning *`backups/` en un horario, o tratándolo tan *workspace contenido en una copia de seguridad más tardía;
- una ruta de RESTO que toma una copia de seguridad o restaurar ruta, el cual entregaría cada *token titular un
  arbitrario-el directorio leído o escribir.

## Por qué

 hay no *downgrade ruta, así que un en-migración de sitio es un-manera: la manera única atrás es una copia de la
lima de antes de que lo. Una copia que puede ser comprobado sin la herramienta que escribió  es uno  un usuario puede
confiar en cuándo aquella herramienta es la cosa  que rompió. Los enlaces duros mantienen el *pre-copia de seguridad de migración barata,
porque *blobs y publicó las exportaciones nunca son reescritas en sitio y es la mayoría de un *workspace; también significan aquellas vidas de copia de seguridad y muere
con el disco, el cual es lo que  *`visionset workspace backup` a otro disco es para.
