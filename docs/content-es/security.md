# Seguridad

Esta página es *VisionSet  modelo de amenaza: qué  protege, donde  confía en una visita o una entrada,
lo que cada frontera ya hace aproximadamente lo, y lo que restos.  Describe comportamiento embarcado. La
reseña detrás  era un *self-reseña de la fuente y pruebas por el *maintainers, seguidos en
[#1320*](https://github.com/Robomous/VisionSet/issues/1320). No fue **** una prueba de penetración,
y nada aquí es una certificación. Para informar una vulnerabilidad, sigue
[SEGURIDAD.*md](../../SECURITY.md).

## Qué está protegido

| Ventaja | Donde  vive |
| --- | --- |
| El *workspace: #sello, *schemas, emisiones, *metadata | *`visionset.db` en el *workspace Medios de comunicación |
| de directorio y exporta | *`blobs/`, *`uploads/`, *`exports/` en el *workspace |
| *API *tokens | *SHA-256 digiere en el *workspace tienda; el secreto está asomado una vez |
| El secreto de sesión del navegador | *`<workspace>/.ui-session`, modo *`0600` |
| Conexión *credentials (modelo *endpoints, siguiendo servidor) | el entorno del operador, nunca el *workspace |
| El anfitrión corriendo *VisionSet | su *filesystem y la red logra |

## Fronteras de Trust

```mermaid
flowchart LR
    Browser["Browser\nsession cookie"]
    Client["HTTP client\nbearer token"]
    Operator["CLI · stdio MCP\noperator trust"]
    Launcher["Agent plugin launcher\nprivate runtime"]

    subgraph Host["VisionSet host"]
        Server["visionset.server"]
        Kernel["visionset.kernel"]
        Workspace[("Workspace")]
    end

    Endpoint["HTTP inference endpoint"]
    Hub["Hugging Face downloads"]
    Mlflow["Remote MLflow"]
    Cdn["Browser model CDN"]
    Pip["Package index"]

    Browser -->|"same-origin only"| Server
    Client --> Server
    Operator --> Kernel
    Launcher -->|"pip install, then spawns the CLI"| Pip
    Launcher --> Operator
    Server --> Kernel
    Kernel --> Workspace
    Kernel -.->|"optional, host policy, bearer by env var name"| Endpoint
    Kernel -.->|"optional, pinned commit"| Hub
    Kernel -.->|"optional, off by default"| Mlflow
    Browser -.->|"optional, runtime model fetch"| Cdn
```

Las flechas sólidas son el *default; las flechas salpicadas dejan la máquina sólo cuándo un operador les
configura. [*Architecture](architecture/README.md) Espectáculos el mismo sistema por envase; estos espectáculos
de esquema él por quién está confiado en.

### Navegador y galleta de sesión

El *packaged aplicación y su *API acción un origen. *`GET /session` Asuntos la galleta sólo a un
*loopback *peer dirigiendo el servidor como *`localhost`, un *loopback IP o *`*.localhost`
(*`VISIONSET_UI_SESSION=auto`, el *default).

- **Amenazas.** Una página en otro origen que monta la galleta ambiental; un *LAN el cliente que obtiene un.
- **Controles.** *`HttpOnly`, *`SameSite=Strict`, *`Secure` encima HTTPS, un 256-mordió secreto comparado en
  tiempo constante (*`src/visionset/server/session.py`). *`SameSite` Ignora el puerto, así que una página en
  otro *localhost el puerto es mismo-sitio; *`same_origin_unsafe_ok` por tanto rechaza un *unsafe
  el método autenticado por la galleta cuándo *`Sec-Fetch-Site` es presente y no es *`same-origin` o
  *`none`. Sin aquel encabezamiento, *`Origin` el mosto igual el origen propio de la petición: el esquema es el
  primer valor  de *`X-Forwarded-Proto` cuándo presente, y el anfitrión es *`Host`, así que un *proxy el mosto envía
  el portuario el navegador escrito (el desarrollo *proxy, *`docker/nginx.conf`, ). Una petición con
  tampoco el encabezamiento es un no-cliente de navegador y tiene no galleta ambiental para insultar. Las carreras de control en
  *`require_token` (*`src/visionset/server/dependencies.py`). El servidor envía no *CORS encabezamientos.
- **Residual.** *`VISIONSET_UI_SESSION=always` Manos una sesión a cualquiera quiénes pueden lograr el puerto.

### Portador de resto *token

- **Amenazas.** *Token Robo, adivinando, *replay después de una filtración.
- **Controles.** 256-mordió secretos aleatorios, almacenó sólo tan *SHA-256 digiere; *revocation aplica en la
  petición próxima; un solo *`401` para desaparecido, *malformed, desconocido y revocó *credentials
  (*`src/visionset/server/dependencies.py`).
- **Residual.** Cualquier válido *token becas el **enteros *workspace**; no hay ningún alcance o funciones.

### #Cli y *stdio *MCP (confianza de operador)

El CLI y el *MCP el servidor llama el *SDK directamente con el usuario de invocar  *filesystem acceso.
 hay no *token: quienquiera puede empezar el proceso ya posee el *workspace. Un agente conectado sobre
*MCP es por tanto tan confiado en como el usuario quién lanzó el servidor. Sus herramientas toman servidor-rutas de lado
(*`ingest`, *`import_dataset`, *`export_release`).

- **Amenazas.** Un puntual-el agente inyectado que elimina dato o leyendo rutas locales arbitrarias; un
  *workspace-importación relativa *hijacking el proceso de servidor
  ([#1308*](https://github.com/Robomous/VisionSet/issues/1308), fijado: *`visionset mcp`  niño ya no
   importaciones del directorio laborable, *`src/visionset/cli/mcp.py`). #Ci plantas *`mcp/` y
  *`visionset/` envases en el directorio laborable de la rueda instalada  *`visionset mcp`, con
  y sin un vacío o relativo *`PYTHONPATH`, y comprueba el niño de servidor no les importa
   (*`tests/packaging/test_installed_conformance.py`).
- **Controles.** Las herramientas destructivas son ausentes de la lista de herramienta a no ser que los inicios de servidor con
  *`--allow-destructive` o *`VISIONSET_MCP_ALLOW_DESTRUCTIVE=1`; *token la administración no es
  ofrecida a un agente (*`src/visionset/mcp/_surface.py`).
- **Residual.** Herramientasnodestructivas pueden todavía leídas cualquier ruta la lata de usuario. Corrido un *untrusted
  agente en un *sandbox o un separado *OS cuenta. El fijar portadas el niño de servidor sólo: el padre
  *`visionset` carreras de proceso con el entorno de la visita, así que un relativo *`PYTHONPATH` la entrada todavía
  deja un *`visionset/` envase en la sombra de directorio laborable el instalado uno allí. El niño
  corre *`python -P`, no *`-I` ([#1334*](https://github.com/Robomous/VisionSet/issues/1334), decidido):
  absoluto *`PYTHONPATH` entradas y el sitio de usuario-los envases todavía aplican, porque *`-I` pararía un
  *`pip install --user` instala, el cual el *plugin el lanzador acepta, de empezar su servidor propio,
  y el sitio de usuario no es *writable por un proyecto hostil.

### Agente *plugin lanzador

El fardo bajo *`agent-plugins/` complexiones un entorno virtual privado e instala el clavó
*`visionset` a él con *pip, entonces corre el instalado CLI
([*decision](architecture/decisions/an-agent-plugin-wraps-the-installed-cli.md)).

- **Controles.** La versión está clavada; sólo dejar-listado *`PIP_*` las variables son *honored y un
  *`pip.conf` aquello redirige el instalar el objetivo falla *setup; *`VISIONSET_PLUGIN_NO_BOOTSTRAP`
  residuos para crear un *runtime (*`agent-plugins/README.md`).
- **Decisión ([#1334*](https://github.com/Robomous/VisionSet/issues/1334)).** El instalar usos
  ningún índice forzado y no *`--require-hashes`. El requisito es el alfiler exacto
  *`visionset==<version>` del fardo *metadata. El *bootstrap intencionadamente honra el usuario
  *`PIP_INDEX_URL`, *`PIP_EXTRA_INDEX_URL`, *proxy y *`pip.conf` (espejos corporativos, aire-*gapped
  *`PIP_FIND_LINKS`), el cual obligatoriedad *PyPI rompería. *`--require-hashes` Necesidades cada *transitive
  dependencia *hashed, el cual necesita un *hashed cerradura de la clausura de dependencia entera, y el
  *`visionset` rueda *hash no es sabido cuándo el fardo está construido. *`agent-plugins/tests/test_bootstrap.py` Alfileres el *argv
  póliza: *`-I`, *`--no-user`, *`--no-input`, uno *`visionset==<version>` requisito, y ningún índice,
  encontrar-enlaces, requisitos-lima o *hash la bandera añadida por el *bootstrap él.
- **Residual.** El *`visionset` la versión está clavada, pero sus dependencias resuelven del índice
  sin *hashes (ve la mesa abajo); un *compromised el índice o el espejo pueden servir otros bytes para
  la versión clavada. Esto es una limitación aceptada  para 1.0.0, no una puerta: ningún *hashed cerradura de los
  barcos de clausura. *`uv.lock` Y la dependencia fresca-abajo ya alfiler y datar cada artefacto el
  proyecto resuelve, y el *hashes en *`uv.lock` está utilizado para barrido (*`pip-audit --require-hashes`
  en *`.github/workflows/security-scans.yml`), no para el *plugin instala. Alguien quién quiere un
  *hash-comprobado instala puede correr *`uv export --locked --no-emit-project --no-dev --no-header -o
  requirements.txt` en un *checkout, el cual escribe la clausura con *hashes, e instalar él con
  *`pip install --require-hashes -r requirements.txt`; el *plugin lanzador  no  esto para ellos.

### Inferencia de HTTP *endpoint (opcional)

Una conexión de escribir *`http` imágenes de postes a un operador-nombró *URL. El *credential es el *nombre*
de una variable de entorno, leído en tiempo de petición y nunca almacenado
([inferencia.*md](inference.md#authenticating-to-an-endpoint)).

- **Amenazas.** El portador envió al anfitrión incorrecto o en el claro; una conexión apuntada en una nube
  *metadata servicio (*SSRF); un *endpoint regresando hostil o *malformed respuestas.
- **Controles.** Una póliza anfitriona, comprobado cuándo el *endpoint o el *credential la variable está almacenada y
  otra vez antes de cada petición y cada redirigir *hop
  ([inferencia.*md](inference.md#which-hosts-an-endpoint-may-be)): *unspecified Y enlace-alocuciones
  locales y la nubebiensabida *metadata alocuciones (*`fd00:ec2::254`, *`100.100.100.200`) está
  rechazado en cada numérico deletreando el *resolver acepta; un porcentaje-anfitrión codificado, una zona *id y un
  anfitrión aquello no es una IP literal o un *ASCII el nombre está rechazado francamente; un nombre que resuelve a una
  alocución rechazada está rechazada en tiempo de llamada; y un *credential va sobre sencillo *`http` único a
  *loopback. *`VISIONSET_INFERENCE_ALLOWED_HOSTS` Exime nombró anfitriones, y un *malformed residuos de entrada
  más que deja (*`endpoint_host_problem`, *`src/visionset/kernel/domain/inference.py`).
  *Proxies Del entorno está ignorado, así que el anfitrión juzgado es el anfitrión contactó. Un redirigir
  aquello deja *`http(s)` o llevaría un *`Authorization` encabezamiento a otro origen no es seguido
  (*`src/visionset/inference/http_provider.py`). *`credential_env` Encuadres de proceso de los residuos y
  cada *`VISIONSET_`, *`MLFLOW_` y *`AWS_` nombre. La forma de respuesta está validada y
  *`minimum_confidence` es *re-aplicó localmente.
- **Residual.** Cerrado: logrando un *unspecified, enlace-local o listado *metadata alocución por cualquier
  ortografía, redirige o *proxy, y enviando un *credential en *cleartext de la máquina. No cerrado:
  una visita quiénes pueden crear una conexión todavía logra *loopback, las gamas privadas y cualquier *DNS
  nombre, incluyendo cualquier *`https` anfitrión en el internet, y puede nombrar **cualquier variable de proceso fuera de
  la lista reservada** (*`HF_TOKEN`, una contraseña de base de datos) como el *credential, cuyo valor es entonces
  enviado a aquel anfitrión. *`VISIONSET_INFERENCE_CREDENTIAL_ENVS` Cierra aquello y tendría que ser puesto en un
  servidor compartido. Un *metadata servicio en una alocución no listada no es rechazado. La alocución resuelta
  está comprobada y la petición entonces resuelve otra vez, tan *DNS *rebinding entre el dos está angostado,
  no cerrado (mesa abajo).

### *Hugging Descargas de cara (opcionales)

- **Controles.** Un modelo comisariado nombra una totalidad 40-el carácter comete *hash (*`COMMIT_PATTERN`,
  *`src/visionset/kernel/domain/inference.py`); la revisión de una conexión escrita está pasada al *hub
  como dado. El *hub el cliente comprueba la medida de cada lima como  llega. Una revisión comisariada embarca un
  artefacto manifiesta clavar cada lima  carga por medida y *SHA-256
  (*`src/visionset/inference/checkpoint_manifests/`): la descarga *fetches exactamente aquellas limas, residuos
  antes de *fetching cuándo el *hub  el listado lo contradice, y un control de integridad compara en contra
  lo. Para cualquier otra revisión, una descarga completada entonces
  graba el por-la lima digiere el *hub publica para aquel cometer en *`visionset-meta/` junto al
  *Hugging Cara *Hub *cache (nunca en un *workspace), una vez, y nunca reemplaza un récord de existir (*`src/visionset/inference/digests.py`).
  Un control de integridad *re-lee cada lima contra aquel récord sin la red
  (*`src/visionset/inference/integrity.py`). Un *snapshot sin récord utilizable (descargado antes de
  los récords existieron, clavados a una revisión que no es una totalidad comete *hash, o cuyo récord  no
  *parse o nombra una ruta fuera del repositorio) está comprobado contra el *hub  listado vivo
  en cambio; descargando los pesos otra vez escribe el récord desaparecido.
- **Compartió *cache.** El *cache está compartido con otro *workspaces y aplicaciones, así que un control
  de integridad está leído-único:  graba un veredicto de daño en *`visionset-meta/` y nunca elimina una lima
  (*`src/visionset/inference/snapshot_guard.py`). Mientras el veredicto está no *workspace cargas que
  *snapshot. Reemplazando las limas toma una reparación explícita (*`download --repair`, *`?repair=true`), el cual
  *re-*fetches sólo el averió limas de aquel repositorio y revisión a través de
  *`huggingface_hub`  *`force_download` y les verifica otra vez. *VisionSet Operaciones encima uno
  *snapshot *serialise en una cerradura de lima en *`visionset-meta/`; otras aplicaciones que utilizan el *cache no
  es coordinado con. Eliminando una conexión, proyecto o *workspace nunca saca pesos.
- **Donde Pesos y *tokens no es.** Los pesos nunca son escritos dentro de un *workspace, así que un
  *workspace la copia de seguridad o la copia aguanta las conexiones' clavó remisiones y ningún peso. La rueda, las
  imágenes de desarrollo y artefactos de emisión llevan ningún peso y no *token; *`HF_TOKEN` está leído del
   entorno en tiempo corrido, y el *Docker *stack mantiene el *cache en su volumen propio
([*decision](architecture/decisions/weights-belong-to-the-user-not-the-workspace.md)).
- **Residual.** El récord está tomado del *hub en tiempo de descarga, así que  detecta corrupción,
  truncamiento y un *hub que cambios después, no un *hub aquello sirvió limas malas con emparejar
  digiere cuándo  estuvieron descargados. Un escritor local puede editar el récord, o el veredicto de daño,
  junto con los pesos.

### Remoto *MLflow (opcional)

Siguiendo es fuera por *default; ve [siguiendo.*md](tracking.md) Y
[#1173*](https://github.com/Robomous/VisionSet/issues/1173).

- **Controles.** Un *cleartext *`http://` *URI a un anfitriónnolocal está rechazado **sólo cuándo *MLflow
  *credentials** (*`MLFLOW_TRACKING_TOKEN`, *`_USERNAME` o *`_PASSWORD`) está configurado, así que un
  *credential nunca es envió el claro. Local significa *loopback (incluyendo *`inet_aton`-moda ortografías
  numéricas), *`localhost`, *`*.localhost`, *`host.docker.internal` o un nombrede#sello sola; un anfitrión
  numérico nunca es tratado como solo-#sello (*`_is_local_host`, *`src/visionset/tracking/_mlflow.py`).
  Sin un *credential, llanura *`http://` a un anfitrión remoto está aceptado. Un *URI con
  *embedded *credentials o una serie de consulta está rechazada. Un filtro de registro *redacts la alocución de seguir.
  *MLflow  las variables propias llevan autentificación y certificados.
- **Residual.** Qué es *logged a un servidor de seguir es legible por quienquiera lo corre.

### Modelo de navegador *CDN (opcional)

La aplicación de navegador puede *fetch un encima-las limas de modelo de aparato de un contenido-anfitrión de entrega en *runtime.
Nada está enviado a él pero la petición él.

- **Residual.** Una lima de modelo es código -el dato adyacente ejecutado por la inferencia del navegador *runtime.
  Su integridad depende en el anfitrión y encima HTTPS;  hay no en-control de firma de la aplicación.

## *Untrusted Importaciones y medios de comunicación

*Datasets Y los medios de comunicación llegan de exteriores la frontera de confianza a través de *ingest, importación y cargar.

- **Ninguna extracción de archivo existe.** *VisionSet Nunca desempaqueta una cremallera o alquitrán, tan no hay ninguna
  cremallera-resbalón o archivo-ruta de bomba. Carga las partes están escritas a *`uploads/<digest>/<index>`; el
  cliente  *filename está reducido a un nombre seguro y nunca utilizado como ruta.
- **Contención de ruta.** Lectores de formato resuelven cada *referenced ruta y rechazar uno fuera de la
  fuente (*`contained`, *`src/visionset/formats/_reading.py`; un enlace que las estancias dentro de la fuente
  mantiene laborables). Directorio *ingest *skips, *unread, un enlace simbólico cuyo objetivo es fuera del
  directorio, así que una carpeta de tales enlaces *ingests nada
  (*`src/visionset/kernel/services/ingest_service.py`). El control viene antes del abierto, así que
   asume nadie reescribe la fuente mientras  está leído (ve los límites sabidos).
- **Tapones.**

| Valor | de límite | Donde |
| --- | --- | --- |
| Un documento (COCO, COCO *panoptic, *CVAT, *OpenLane, *nuScenes) | 512 *MiB | *`MAX_DOCUMENT_BYTES` en cada lector |
| Uno Crea ML documento | 256 *MiB | *`MAX_DOCUMENT_BYTES`, *`formats/createml/reader.py` |
| Un Pascal *VOC XML o *LabelMe *JSON lima | 128 *MiB | *`MAX_DOCUMENT_BYTES` en cada lector |
| Una Imágenes Abiertas boxean *CSV, leídos una fila a la vez | 4 *GiB, contado como  está leído; cada caja  aguanta estancias en memoria hasta los regresos de importación, así que este tapón es qué *bounds la memoria del lector | *`MAX_BOXES_BYTES`, *`formats/open_images/reader.py` |
| Cualquiera otra lima de anotación del texto (*YOLO, *KITTI, *DOTA, *MOT, *Darknet, clasificación, mapas de #sello, el descriptor de segmentación, la lima de clase de Imágenes Abierta) | 128 *MiB | *`MAX_TEXT_BYTES`, *`formats/_reading.py` |
| Un *TFRecord récord | 512 *MiB | *`MAX_RECORD`, *`formats/tfrecord/_wire.py` |
| Un *gzip *TFRecord lima, descomprimió | 4 *GiB por archivar | *`MAX_DECOMPRESSED_BYTES`, *`formats/tfrecord/reader.py` |
| Todo *gzip *TFRecord archiva uno *importer descomprime | 16 *GiB total | *`MAX_TOTAL_DECOMPRESSED_BYTES`, *`formats/tfrecord/reader.py` |
| Uno separa cargado a una fuente-cargar ruta | 4 *GiB, *bounds la copia escenificada; encima  es *`413 UPLOAD_TOO_LARGE` y la copia parcial está sacada | *`MAX_PART_BYTES`, *`server/uploads.py` |
| Uno pide a una fuente-cargar ruta (*`POST /projects/{id}/sources/images`, *`/point-clouds`) | 16 *GiB, el ente entero con su *multipart enmarcando; un declarado *`Content-Length` encima  está rechazado con *`413 UPLOAD_TOO_LARGE` antes del ente está leído | *`MAX_REQUEST_BYTES`, *`server/uploads.py` |
| *Chunked ente a una fuente-cargar ruta (ningún *`Content-Length`) | el mismo 16 *GiB: el ente está contado como  llega y rechazado con *`413 UPLOAD_TOO_LARGE` una vez  pasa el tapón, tan *Starlette  provisional *spool nunca aguanta más | *`CappedUploadRoute` y *`_counted`, *`server/uploads.py` |
| Almohada de | dimensiones de la Imagen  *default *`MAX_IMAGE_PIXELS`, 89,478,485 píxeles: un quieto declarando más de dos veces que (178,956,970) está rechazado como *`UnsupportedMedia` antes de que  está descodificado; entre el dos, la almohada sólo advierte | a la izquierda *untouched en *`pillow_image_processor.py` |
| Uno todavía  bytes en un directorio *ingest | ninguno; una lima está leída totalidad  a memoria antes de que  está descodificado | *`_read_all`, *`pillow_image_processor.py` |

Lectoresdelima entera leídos a través de *`read_capped`, el cual para después del tapón más que confiar en
*`stat`, así que un *FIFO o una lima de crecer no lo puede superar. *Starlette *spools Un *multipart ente a una
lima provisional antes de un *handler carreras; en la fuente-cargar rutas el tapón de petición está aplicado
mientras aquel ente está leído, así que él *bounds el *spool así como la copia *VisionSet fases. El tapón es
por petición y aplica antes de que autentificación, porque dependencias de ruta, el control de portador
entre ellos, corridos después del ente está leído: él *bounds qué una petición puede hacer el servidor *spool,
no qué varios concurrente unos pueden. *`POST /video-imports/{id}/frames` No es uno de estas
rutas; ver los límites sabidos abajo.

- ***Parsers.** *JSON Los lectores rechazan númerosnofinitos; el *CVAT el lector rechaza un *`DOCTYPE` o
  entidad *declaration.
- **Residual.** Los tapones ataron un en fila india, no el disco; un cliente autenticado todavía lo puede llenar.
  Cada lector regresa el entero *dataset inmediatamente, así que memoria de cumbre sigue la medida de qué está
  importado, hasta los tapones encima.

## Autentificación, ata alocución y *CORS

- El servidor ata a *loopback por *default y envía no *CORS encabezamientos; la regla de galleta encima cubre
  el cruza-agujero de origen que hojas de ausencia.
- Obligatorio a un no-*loopback la alocución hace *`visionset server` huella un advirtiendo que el servidor
  habla HTTP sencillo y que cualquier *token posee el *workspace (*`src/visionset/cli/server.py`).
- **Frontera de despliegue soportado.** Uno *workspace por servidor. Cualquier válido *token, y cualquier sesión,
  es el entero *workspace. *TLS Terminación, un inverso *proxy y control de acceso de la red es el
  operador  es. *Multi-Inquilino *hosting no es apoyado.

## Operaciones destructivas

- Eliminando un proyecto o un lote necesita *`confirm=true`; sin él el *API respuestas
  *`409 CONFIRMATION_REQUIRED` y cambia nada. Un *`completed` el lote no puede ser eliminado.
- El *MCP la superficie esconde cada herramienta destructiva a no ser que empezado con la bandera encima.
- Otro elimina (una conexión, una receta) es *gated por autentificación y por el lote-reglas estatales
  por diseño.  Destruyen configuración, no #sello o medios de comunicación.

## Secretos y *redaction

| Secreto | Manejando |
| --- | --- |
| *API *token | asomado una vez, almacenado como *SHA-256 digiere |
| secreto de Sesión | *`<workspace>/.ui-session`, modo *`0600`; eliminando  invalida Inferencia |
| de galletas *credential | entorno nombre variable sólo; el valor nunca almacenado o *logged; encuadres de proceso como *`PATH` y cada *`VISIONSET_`, *`MLFLOW_` y *`AWS_` el nombre está rechazado como el nombre, pero cualquiera otro variable los controles de proceso pueden ser nombrados a no ser que *`VISIONSET_INFERENCE_CREDENTIAL_ENVS` angosta los nombres a una lista; nunca enviado sobre sencillo *`http` a un no-*loopback anfitrión a no ser que aquel anfitrión es operador -dejó |
| Seguir alocución y *credentials | *`MLFLOW_*` entorno sólo; un *URI con *userinfo está rechazado; *cleartext *`http://` a un anfitriónnolocal está rechazado mientras un *credential está puesto; filtro de registro *redacts la alocución |
| *Credential y redirige | un *`Authorization` el encabezamiento nunca es llevado a otro origen |

## Telemetría

*VisionSet Envía ninguno. El único *outbound el tráfico es lo que  un operador configura: un modelo *endpoint,
descargas de modelo, un *MLflow servidor, y el modelo del navegador *fetch.

## Descargas de modelo

Los pesos son *fetched en un clavados comete, nunca una rama emotiva, y verificado tan descrito bajo
*Hugging Cara encima.

## Cadena de suministro

- **Fresco-abajo.** Una emisión nueva no es adoptada hasta el ecosistema ha tenido tiempo para mirar en él
  ([CONTRIBUYENDO.*md](../../CONTRIBUTING.md#adding-a-dependency-the-three-day-cool-down)).
- **Contenidos de rueda.** *`tests/packaging/test_wheel.py` Falla si la rueda lleva *`.git/`, *`.env`,
  material clave (*`.pem`, *`.key`, *`.p12`, *`.pfx`), *workspace dato, pruebas o mapas de fuente.
- **Escáners.** *`.github/workflows/security-scans.yml` Carreras en cada petición de atracción, en empujones a *`main`,
  semanalmente, en una emisión publicada y encima demanda:
  - *`pip-audit` sobre el conjunto de Pitón cerrado (las dependencias de la rueda, los cuales incluyen la inferencia *runtime, y cada extra opcional), con
    marcadores de entorno sacaron así que un envase clavó sólo para otra Pitón o la #programa es todavía
    auditado, y un control que cada alfiler estuvo auditado más que *skipped;
  - *`pnpm audit --prod` una vez sobre el entero *pnpm *workspace: el tres publicó envases, la aplicación los
    fardos de rueda, y *`@visionset/browser-inference`;
  - un control de licencia del conjunto de Pitón y de cada de aquellos cinco envases' dependencias de producción
    contra el dejar-lista en *`security/licences.toml` (*`scripts/licence_audit.py`);
  - *`gitleaks` sobre cada cometer en cada *ref el *checkout *fetches, de una emisión binaria clavado por
    versión y *SHA-256, utilizando sólo el *default reglas;
  - *CycloneDX *SBOMs para la rueda está cerrada conjunto de Pitón  y para cada del cinco *npm envases,
    comprobados para ser *CycloneDX con componentes, cargados como *workflow artefacto y adosado a una
    emisión publicada.
- **Excepciones.** Un hallazgo está disculpado sólo por una entrada en *`security/exceptions.toml`, el cual necesita un
  *id en el formato propio del escáner, un alcance, un dueño, una razón y un *expiry no más de un año fuera; una
  licencia *id aquello es un *glob el mosto empareja un envase cerrado. Un *lapsed o la entrada incompleta falla el escáner
  (*`scripts/security_exceptions.py`). Para secretos, el escáner falla si un *`.gitleaksignore` o
  *`.gitleaks.toml` es presente e ignora *`gitleaks:allow` comentarios, así que no otra manera de disculparse un
  existe.
- **No un fusionar bloqueador todavía.** El informe de escáners en cada petición de atracción, pero hasta el repositorio
  *ruleset les lista tan requerido comprueba no paran un fusionar. Haciéndoles requerido es un
  encuadre de repositorio, separado de este *workflow.
- **Narró controles.** *`ci.yml` Carreras *`actions/dependency-review-action` encima atracción-pedir *diffs.
*GitHub  alertas de vulnerabilidad están habilitadas para el repositorio y también acciones de portada *referenced por
  etiqueta. Los escáners aquí son además de ambos.
- **Actualizando las herramientas de escáner.** *`pip-audit`, *`cyclonedx-bom` y *`gitleaks` está clavado en el
  *workflow  *`env:` bloque, y *Dependabot no ve aquellas líneas. Para mover uno, escoger una emisión al menos
   tan viejo como el fresco-abajo (*`bash scripts/cooldown.sh --days`), cambio la versión (y, para
  *gitleaks, el *SHA-256 de aquella emisión  *`gitleaks_<version>_checksums.txt`) y correr las órdenes
  abajo antes de fusionar. El fresco-abajo cortado-fuera para las herramientas' las dependencias propias es
  *`bash scripts/cooldown.sh --cutoff`, así que  sigue el gobierna.

Estos escáners son evidencia reproducible  que, en el día  corrieron, el nombró las herramientas fundan nada
*unexcused en el nombró entradas. No son una certificación externa, una auditoría por una tercera fiesta o
una garantía que no vulnerable, *mislicensed o la cosa filtrada existe. Qué no cubren:

- **Frescura aconsejable.** *`pip-audit` Y *`pnpm audit` leído sus bases de datos aconsejables en tiempo corrido. Una
  vulnerabilidad revelada después de una carrera no es sabida a él; la carrera semanal angosta que vacío y no
  lo cierra.
- **Alcance.** Desarrollo-dependencias únicas, el sitio de documentación, imágenes de envase y las
  versiones de *GitHub Acciones ellos no es escaneado por estos trabajos.
- ***Reachability.** Un aconsejable está informado si o no *VisionSet llama el código afectado.
- **Las licencias son *self-declaró.**  Provienen *PyPI y envase *metadata, no de leer los
  textos de licencia; un envase que declara nada falla a no ser que exceptuado, y uno aquello declara erróneamente
  pases. Compatibilidad de una licencia con *VisionSet  propio no es evaluado. Nueve envases de Pitón que
  declara sólo el genérico *classifier "*BSD la licencia" está disculpada uno por uno, cada cual contra el río arriba
  lima de licencia o *GitHub  licencia *API.
- **Límites de escáner de la historia.** *`gitleaks` Los partidos sabidos *token formas y entropía *heuristics, así que  puede
  perder un secreto en un *unfamiliar formato y banderas algún *harmless series.  Lee este repositorio
  *fetched comete sólo: no tenedores, asuntos, atracción-texto de petición, #CI registros o artefactos.
- ***SBOMs** Lista lo que el *lockfiles resuelve.  Describen el conjunto de dependencia, no la rueda construida es
  o *tarballs' bytes, y llevar el mismo *self-dato de licencia declarada.

## Severidad *triage

| Significado | de nivel |
| --- | --- |
| *S1 | *Exploitable *credential o dato *compromise en el *default configuración |
| *S2 | *Exploitable sólo con un *precondition (un no-*default encuadre, una visita autenticada, una conexión configurada) |
| *S3 | Endurecimiento: ninguna proeza demostrada |

Póliza: ningún sabido *S1 en un candidato de emisión; cada *S2 es fijo o lleva una excepción documentada
con un dueño; *S3 los hallazgos están seguidos.

## Límites sabidos y aceptó riesgos

| Dueño | de | Severidad del límite |
| --- | --- | --- |
| Una visita autenticada puede apuntar una conexión de inferencia en *loopback, una gama privada o cualquier *DNS nombre, incluyendo cualquier *`https` anfitrión en el internet, y nombrar cualquier variable de proceso fuera de la lista reservada como su *credential, de modo que el valor de la variable está enviado allí. *Unspecified, enlace-local y el listado *metadata las alocuciones están rechazadas, y un *credential va sobre sencillo *`http` único a *loopback, a no ser que *`VISIONSET_INFERENCE_ALLOWED_HOSTS` dice *otherwise; *`VISIONSET_INFERENCE_CREDENTIAL_ENVS` cierra la mitad variable. La alocución resuelta está comprobada antes de la petición resuelve otra vez, tan *DNS *rebinding entre el dos está angostado, no cerrado | *S2 | *maintainers, operador, [#1331*](https://github.com/Robomous/VisionSet/issues/1331) |
| *`POST /video-imports/{id}/frames` tiene ningún tapón de byte en su ente, *chunked o declaró: *Starlette *spools la petición entera antes de la medida de cada marco está comprobada, tan sólo un inverso *proxy *bounds lo | *S3 | *maintainers, inverso *proxy, [#1320*](https://github.com/Robomous/VisionSet/issues/1320) |
| El padre *`visionset` carreras de proceso con el entorno de la visita: con un relativo *`PYTHONPATH` la entrada puesta por la visita, un *`visionset/` el envase plantado en las sombras de directorio laborables el instalados uno allí y carreras. El niño de servidor no es afectado (*`python -P`). El *precondition es la visita  propio relativo *`PYTHONPATH`, el cual ya hace cada Pitón empezó allí importar el directorio laborable, así que  está valorado *S3 | *S3 | *maintainers, [#1320*](https://github.com/Robomous/VisionSet/issues/1320) |
| El *plugin lanzador  *`pip install` alfileres *`visionset` sólo: su clausura de dependencia es *unpinned y *unhashed, por decisión ([#1334*](https://github.com/Robomous/VisionSet/issues/1334)); ningún *hashed cerradura de los barcos de clausura para 1.0.0, una limitación aceptada ([agente *plugin *launcher](#agent-plugin-launcher)) | *S3 | *maintainers, [#1320*](https://github.com/Robomous/VisionSet/issues/1320) |
| El modelo grabado digiere está tomado, en tiempo de descarga, del *hub aquello sirve la lima | *S3 | *maintainers, [#1320*](https://github.com/Robomous/VisionSet/issues/1320) |
| La distribución de fuente embarca el árbol de repositorio entero (pruebas, CI *workflows, *docker limas, *lockfiles, *docs, *frontend fuente) porque el *sdist excluye sólo *`/agent-plugins` (*`[tool.hatch.build.targets.sdist]`). Lleva no secreto y no *workspace dato (*`workspace-data/` controles sólo un *`.gitkeep`); los controles de rueda sólo *`visionset/` y su *`dist-info` | *S3 | *maintainers, [#1320*](https://github.com/Robomous/VisionSet/issues/1320) |
| El cuatro *npm envases (*`@visionset/annotator`, *`@visionset/media`, *`@visionset/browser-inference`, *`@visionset/ui-core`) mapas de fuente del barco con *`sourcesContent` y relativos *pnpm *`node_modules` rutas; ninguna casa-ruta de directorio de un desarrollador es en ellos. Aceptado para un proyectodefuente abierta | *S3 | *maintainers, [#1320*](https://github.com/Robomous/VisionSet/issues/1320) |
| Doce excepciones de licencia y seis revisó secreto-escanear falso *positives está llevado en *`security/exceptions.toml`, cada cual con un *expiry: el *NVIDIA *CUDA bibliotecas la inferencia *runtime atracciones en encima Linux es propietario, *`fsspec` declara ninguna licencia y nueve envases declaran sólo el genérico "*BSD Licencia" *classifier; el seis entradasdeescáner secreto son *gitleaks *`generic-api-key` golpes en historia (prueba *fixtures con hecho-arriba de *tokens, un *`TokenRow` entrada de mapeo, y texto de razón citado propio de esta lima), comprobó a mano | *S3 | *maintainers, [#1333*](https://github.com/Robomous/VisionSet/issues/1333) |
| Tiempo-de-comprobar para cronometrar-de-vacíos de uso quedan: un lector de formato resuelve una ruta y lo comprueba en contra la fuente, y el lector o la importación más tarde abre él por nombre, así que un enlace *swapped en entre por un escritor local al directorio de fuente no es cogido. Cerrando  necesita descriptor-basado abre a través de cada lector, el *importer contrato y la copia de medios de comunicación, más un por-control de #programa de qué los nombres de descriptor, así que no es hecho | *S3 | *maintainers, [#1320*](https://github.com/Robomous/VisionSet/issues/1320) |
| Un directorio de fuente que cambios durante una importación o *ingest está leído como  es en cada momento: una lima añadió, sacado o reemplazado *mid-corrido está visto o perdido, y nada toma un *snapshot primero. Cada lima es todavía comprobada contra la fuente cuándo  está logrado | *S3 | *maintainers, [#1320*](https://github.com/Robomous/VisionSet/issues/1320) |
| Escenificado carga bajo *`uploads/<digest>/` nunca es eliminado, por la decisión en [*workspaces.*md](workspaces.md); Sólo el *`.staging-` y *`.parts-` directorios unas hojas de petición asesinadas están sacadas, en el inicio de servidor próximo una vez 24 horas viejas | *S3 | *maintainers, [#1320*](https://github.com/Robomous/VisionSet/issues/1320) |
| las exportaciones a un directorio están aisladas por una cerradura aconsejable (*`flock`) en el directorio, aguantado de su creación hasta los regresos de exportación, con compartió cerraduras en los directorios encima lo tan *nested los destinos chocan también ([emisiones.*md](releases.md#the-destination-is-the-callers), [#1420*](https://github.com/Robomous/VisionSet/issues/1420)): una exportación de competir está rechazada antes de que  escribe, y un fallado o anuló uno saca sólo qué  escribió. Dónde la #programa o sistema de lima no pueden cerrar un directorio (Windows, sistemas de lima de la red como *NFS), los registros de exportación un aviso y corre *unreserved, y una exportación fallada allí todavía puede sacar la salida de otra exportación concurrente en la misma carpeta nueva. Un escritor que no es un *VisionSet la exportación ignora la cerradura. La visita es la misma usuaria local , nunca el *workspace: una exportación dentro del *workspace está rechazado. *`VISIONSET_EXPORT_MAX_FILES` Y *`VISIONSET_EXPORT_MAX_BYTES` exportaciones de receta atada sólo | *S3 | *maintainers, [#1420*](https://github.com/Robomous/VisionSet/issues/1420) |
| El cerrados *`pillow` 13.0.0 tiene un publicado aconsejable, *`GHSA-rr9w-vmjp-9cg9` (*CVE-2026-137940): el entero divide y *modulo en *`ImageMath` puede chocar el proceso. El fijar barcos en Almohada 13.1.0, planificado para 2027-01-02, y *VisionSet nunca llama *`ImageMath`, tan *`security/exceptions.toml` se lo disculpa hasta que 2027-01-09; sacar la entrada una vez 13.1.0 está cerrado | *S3 | *maintainers, [#1993*](https://github.com/Robomous/VisionSet/issues/1993) |
| *`VISIONSET_UI_SESSION=always` y no-*loopback ata confiar en la puerta de frente del operador | *S3 | operador |

## Récord de auditoría de la emisión

Base auditada: *`516e49ce` (*`main` después de que [#1369*](https://github.com/Robomous/VisionSet/pull/1369), el cual
añadió sólo un *benchmark guión, su prueba y *docs, después de la auditoría de artefacto en *`c01635de`, el
cometer de [#1372*](https://github.com/Robomous/VisionSet/pull/1372)). La rueda es no afectada por él.

*Re-Verificado en *`5f646277` (*`main` después de que 32 más allá comete). Qué cambiado en la superficie auditada:
el presupuesto de exportación y su *preflight ([#1248*](https://github.com/Robomous/VisionSet/issues/1248)),
la inferencia *token manejando y el errordepesos off-line ([#1317*](https://github.com/Robomous/VisionSet/issues/1317)),
y el *`pnpm` *override aquello toma *`cross-spawn` 7.1.0 para *`GHSA-ghv9-86vm-4v8m`
([#1404*](https://github.com/Robomous/VisionSet/pull/1404)). El *`wheel-python-versions` CI trabajo ahora también
comprueba el construyó limas contra *`dist/SHA256SUMS` (*`scripts/build_dist.sh`): aquello es la integridad  del
artefacto CI construyó, no una declaración de donde  provino. Nada más en el 32 comete cambiado un
control esta página describe. Dónde una cuenta abajo era *re-tomado en *`5f646277`,  dice tan.

**Alcance.** Qué los trozos [#1332*](https://github.com/Robomous/VisionSet/issues/1332), [#1335*](https://github.com/Robomous/VisionSet/issues/1335), [#1331*](https://github.com/Robomous/VisionSet/issues/1331), [#1333*](https://github.com/Robomous/VisionSet/issues/1333) y [#1334*](https://github.com/Robomous/VisionSet/issues/1334) embarcados, más una auditoría del construyó
artefactos. Los modelos de amenaza detrás les es [#1308*](https://github.com/Robomous/VisionSet/issues/1308)
(el *`visionset mcp` importaciones de niño del directorio laborable), [#1266*](https://github.com/Robomous/VisionSet/issues/1266)
(*plugin *conformance y seguridad CI) y [#1173*](https://github.com/Robomous/VisionSet/issues/1173)
(opcional *MLflow siguiendo).

**Auditoría de artefacto.** Método y resultado:

- La rueda construida de aquel cometer tiene 331 limas en *`5f646277` (330 antes del presupuesto de exportación): *`visionset/` (325) y su *`dist-info` (6); la lima nueva es *`kernel/domain/export_budget.py`.
   Tiene no *`.map` lima, pruebas, *fixtures, *`.env`, material clave, *workspace dato o ruta personal. Dos
  *bundled limas de navegador contienen *`/home/web_user`, el *Emscripten *default casa, no una ruta de desarrollador.
- *`METADATA` Declara *`Apache-2.0`. El *`mlflow` el extra no es requerido por
  *default; el *`local-inference` el extra es un alias vacío , y la inferencia *runtime es un *default
  dependencia en las #programa que publica uno.
- En un entorno virtual limpio con único la rueda instalada, *`python -I` importaciones *`visionset`,
  *`visionset.cli`, *`visionset.server`, *`visionset.mcp`, *`visionset.formats` y
  *`visionset.inference`, y ninguno de *`torch`, *`torchvision`, *`transformers`, *`accelerate`,
  *`huggingface_hub`, *`mlflow`, *`numpy`, *`ultralytics` o *`pycocotools` es en *`sys.modules`.
- El cuatro *npm envases' empaquetados contenta estuvo listado (*`pnpm pack`) y sus mapas de fuente
  leyeron: salida construida, *`package.json`, avisos y licencias, uno *stylesheet; #ninguno pesos de modelo o
  secretos. El seguido *plugin fardo (*`agent-plugins/`) aguanta el lanzador *runtime, manifiesta y destrezas; ningún peso o *credentials.

**Siguiendo envía no dato crudo.** Qué opcional *MLflow siguiendo envía, y que no carga ningún
artefacto, imagen, anotación, peso, archivo de exportación, *credential o ruta absoluta, está declarado una vez, en
[siguiendo.*md](tracking.md#what-is-sent). El límite: ninguna prueba no "afirma ningún artefacto carga" directamente; el
un *allowlist la prueba cubre el *payload aquello está enviado, y nada en el adaptador llama un artefacto-cargar *API.

**Severidad *triage.** Ningún sabido *S1. Cada *S2 tiene una fila de dueño en
[límites Sabidos y aceptó *risks](#known-limits-and-accepted-risks).

***Docs Revisado, ningún cambio necesitó.** *`auth.md`, *`workspaces.md` (aparte del *sweeper *wording),
*`tracking.md`, *`mcp.md`, *`cli.md`, *`install.md`, *`inference.md` y la decisión
[un agente *plugin envuelve el instalado *CLI](architecture/decisions/an-agent-plugin-wraps-the-installed-cli.md)
estuvo leído contra esta página; cada cual cualquiera enlaza aquí para su modelo de amenaza o los estados controla aquello
lo empareja, y ninguno contradice el anfitrión y *credential póliza ([#1331*](https://github.com/Robomous/VisionSet/issues/1331))
o el *bootstrap y niño-decisiones de aislamiento ([#1334*](https://github.com/Robomous/VisionSet/issues/1334)).
La confianza-esquema de frontera estuvo comprobado contra el mismo: su inferencia-*endpoint el borde ahora dice la póliza
anfitriona aplica.

**Límites de esta reseña.**

-  Es un *self-reseña con controles reproducibles (abajo).  había no prueba de penetración externa y
  no hay ninguna certificación.
- El informe de escáners; no son fusionar bloqueadores hasta el *`main` *ruleset les requiere.
- Ninguna herramienta valida *Mermaid sintaxis: *`tests/docs/test_doc_snippets.py` ignora *`mermaid` vallas, y
  sólo la complexión de sitio de la documentación *renders les.

## Reproduciendo los controles

```bash
uv run pytest tests/security -q
uv run pytest tests/formats/test_reading_contained.py tests/kernel/test_ingest_service.py tests/cli/test_server.py tests/tracking/test_tracking_settings.py -q
uv run pytest tests/inference/test_integrity.py tests/formats/test_open_images.py tests/server/test_uploads.py -q
uv run pytest tests/inference/test_http_provider.py tests/kernel/test_inference_connections.py -q
uv run pytest tests/packaging/test_wheel.py -q   # needs a built wheel, see CONTRIBUTING.md
uv run pytest tests/architecture -q
uv run pytest tests/scripts/test_security_exceptions.py tests/scripts/test_licence_audit.py -q
```

Los escáners, de la raíz de repositorio (*uv 0.12.3, el Nodo en *`.nvmrc`, *pnpm de *`packageManager`):

```text
python3 -m scripts.security_exceptions check

uv export --locked --no-emit-project --no-dev --all-extras --no-header -o requirements.txt
uv export --locked --no-emit-project --no-dev --all-extras --no-hashes --no-header -o requirements-nohash.txt
python3 -m scripts.scan_reports unmark requirements.txt audit
for layer in audit/layer-*.txt; do
  uvx --exclude-newer "$(bash scripts/cooldown.sh --cutoff)" pip-audit==2.10.1 \
    --requirement "$layer" --require-hashes --disable-pip -f json -o "${layer%.txt}.json"
done
python3 -m scripts.scan_reports pip-audit-report audit
python3 -m scripts.licence_audit python requirements-nohash.txt

pnpm install --frozen-lockfile
pnpm audit --prod
python3 -m scripts.licence_audit npm

python3 -m scripts.security_exceptions ignore secret > gitleaks.ignore
gitleaks git --redact --config security/gitleaks.toml --ignore-gitleaks-allow \
  --gitleaks-ignore-path gitleaks.ignore .   # gitleaks 8.30.1
```

*`gitleaks` Es la emisión binaria de *`github.com/gitleaks/gitleaks/releases`; el *workflow controles
su *tarball contra el *SHA-256 grabados en *`security-scans.yml`. El *SBOM las órdenes son en el
*workflow  *`sbom` trabajo. Añade *`--ignore-vuln <id>` o *`--ignore <GHSA>` sólo para un *id aquello tiene una entradanoexpirada
 en *`security/exceptions.toml`.

*`tests/security/` Controles la sesión-origen, entrada-límite y *credential-redirigir pruebas. Esto es un
*self-reseña:  asoma estos controla *behave tan descritos, no que no otro defecto existe.
