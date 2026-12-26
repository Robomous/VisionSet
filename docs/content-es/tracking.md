# El experimento que sigue

*VisionSet Puede grabar operaciones como carreras en un [*MLflow](https://mlflow.org/) siguiendo servidor.
Siguiendo es opcional y fuera por *default. La entrega al servidor de seguir es más-esfuerzo.

Cuándo habilitado, siguiendo portadas cada ejecución de un [de fondo *job](background-jobs.md) y cada
*pre-#sello, exportación, *ingest, o descarga de modelo corre *inline a través del [CLI o *MCP](#command-line-and-mcp).

## Girándolo encima

```bash
pip install "visionset[mlflow]"
export VISIONSET_MLFLOW_ENABLED=true
export MLFLOW_TRACKING_URI=http://127.0.0.1:5000
```

| Variable | *Default | Significado |
| --- | --- | --- |
| *`VISIONSET_MLFLOW_ENABLED` | *`false` | los turnos que siguen encima. Toma *`true`/*`false` (también *`1`/*`0`, *`yes`/*`no`, *`on`/*`off`); *unset o el espacio es fuera. Cualquier cosa más está rechazada más que leer tan fuera. |
| *`VISIONSET_MLFLOW_EXPERIMENT` | *`visionset` | Las carreras de experimento están grabadas debajo, 1 a 500 caracteres. Creado encima primer uso si el servidor no lo tiene. Comprobado sólo cuándo siguiendo es encima. |
| *`MLFLOW_TRACKING_URI` | Ninguno | Donde las carreras van. Requerido cuándo siguiendo es encima, y leído sólo entonces. |

**Un siguiendo *URI sólo nunca gira seguir encima.** *`MLFLOW_TRACKING_URI` Es a menudo puesto para otras
herramientas en la misma máquina, tan *VisionSet lo lee sólo después de *`VISIONSET_MLFLOW_ENABLED` dice a.
Con seguir fuera, *VisionSet no importa el *MLflow cliente, crea ningún cliente y abre ninguna
conexión.

El *`mlflow` el extra instala *`mlflow-skinny`, el cual lleva el cliente y la tienda de RESTO. El
extra requiere *`mlflow-skinny` 3.18.0 o más nuevo; el lleno *`mlflow` envase en la misma versión u
obras más nuevas en su sitio. *VisionSet  la cerradura y el desarrollo Componen la imagen del servidor es ambos en
3.18.2, y #CI carreras el adaptador contra aquella versión encima Pitón 3.11 y 3.14. Un cliente más nuevo o
el servidor no es corridos en CI. Un servidor de seguir es un *`http://` o *`https://` *URI. El cliente flaco no puede abrir un *`sqlite://` u otra
tienda de base de datos; instalar el lleno *`mlflow` envase si  señalas *VisionSet en uno. Un *`file://` tienda
(un directorio local) está rechazado por *MLflow él a no ser que *`MLFLOW_ALLOW_FILE_STORE=true` está puesto.

Los encuadres están leídos una vez, cuándo unos inicios de proceso: puesto les antes *`visionset server` (o cualquiera otra
orden) inicios, y retomarlo después de cambiar un. Trabajadoresdetrabajo de fondo lesheredan del
servidor.

### Girándolo fuera

*Unset *`VISIONSET_MLFLOW_ENABLED`, o puesto lo a *`false`, y retomar el proceso. Nada más está
necesitado: con seguir fuera, *VisionSet ignora *`MLFLOW_TRACKING_URI` y cada otro *`MLFLOW_*`
variable, nunca importa el cliente, y abre ninguna conexión, así que las variables se pueden quedar puestas para otras
herramientas. *Uninstalling El cliente (*`pip uninstall mlflow-skinny`) es opcional. Qué un servidor ya
aguanta estancias allí: *VisionSet nunca elimina carreras.

### Autentificación y *TLS

Un servidor remoto es un *`https://` *URI. Cuándo cualquiera de *`MLFLOW_TRACKING_TOKEN`,
*`MLFLOW_TRACKING_USERNAME` o *`MLFLOW_TRACKING_PASSWORD` está puesto, un *cleartext *`http://` *URI está
rechazado a no ser que su anfitrión es local: *loopback (ortografías numéricas como *`127.1` incluidos),
*`localhost`, *`*.localhost`, *`host.docker.internal` o un nombrede#sello sola, como el *`mlflow`
el servicio del desarrollo Compone *stack. Un anfitrión numérico nunca es solo-#sello. *VisionSet No puede
decir un nombredeuna #sello en una red de envase de uno en una red hostil. Sin *credential
conjunto, *`http://` a cualquier anfitrión está aceptado. *VisionSet Autentificación de manos y certificados al *MLflow
cliente y pasa sus variables propias a través de *untouched; puesto les en el entorno del proceso
que carreras *VisionSet:

| Uso | variable |
| --- | --- |
| *`MLFLOW_TRACKING_USERNAME`, *`MLFLOW_TRACKING_PASSWORD` | HTTP autentificación básica, tan *MLflow está construido-en aplicación de autentificación espera. Ambos tienen que ser puestos. |
| *`MLFLOW_TRACKING_TOKEN` | Un portador *token (*`Authorization: Bearer …`), como la mayoría de inverso *proxies y *hosted los servidores esperan. Ignorado cuándo un *username y la contraseña es ambos conjunto . |
| *`MLFLOW_TRACKING_SERVER_CERT_PATH` | Un *PEM lima de las potestades de certificado para confiar en, para un servidor cuyo certificado una potestad pública no emitió — una empresa *CA, para caso. Sin él, sólo las potestades públicas *`requests` confianzas por *default (el *`certifi` fardo) es. |
| *`MLFLOW_TRACKING_CLIENT_CERT_PATH` | Un *PEM la lima que aguanta un certificado de cliente y su tono privado, para un servidor que requiere mutuo *TLS. |

```bash
export VISIONSET_MLFLOW_ENABLED=true
export MLFLOW_TRACKING_URI=https://mlflow.example.com
export MLFLOW_TRACKING_SERVER_CERT_PATH=/etc/ssl/certs/company-ca.pem
read -rs MLFLOW_TRACKING_TOKEN && export MLFLOW_TRACKING_TOKEN   # typed, never in shell history
```

Mantener el *token o contraseña en una tienda secreta o una lima de entorno sólo  puedes leer, nunca en una
lima comprometida o un Componer lima. **Nunca verificación de certificado del turno fuera** para hacer una obra
de conexión (*`MLFLOW_TRACKING_INSECURE_TLS`): dar el cliente la potestad que firmó el certificado del
 servidor con *`MLFLOW_TRACKING_SERVER_CERT_PATH` en cambio.

**Un *URI llevando *credentials está rechazado** (*`https://user:password@host`). Puesto les en las
variables encima en cambio, así que no pueden lograr una línea de registro por manera del *URI.

El adaptador está probado contra un real *MLflow servidor detrás de un HTTPS *proxy que los controles básicos, portador
y cliente-autentificación de certificado, con una potestad de certificado generada para cada carrera y
confió en sólo a través de *`MLFLOW_TRACKING_SERVER_CERT_PATH`. Una contraseña incorrecta y un *untrusted
certificado tanto dejar la carrera *unrecorded, como describió debajo [cuándo el servidor es
*down](#when-the-server-is-down).

## Un servidor de seguir para desarrollo

Cualquier *MLflow siguiendo obras de servidor. Dos maneras para correr uno localmente; tampoco está empezado por cualquier cosa en
*VisionSet.

### *Standalone

```bash
pip install mlflow   # the full package: the skinny client has no server
mlflow server --host 127.0.0.1 --port 5000 --backend-store-uri sqlite:///mlflow.db
```

Entonces señalar *VisionSet en *`http://127.0.0.1:5000`, como en [girándolo *on](#turning-it-on). Corrido el
servidor en su entorno virtual propio si  puedes: el envase lleno trae una dependencia grande puesta
que *VisionSet  el entorno no necesita. En *macOS, puerto 5000 es a menudo aguantado por *AirPlay Auricular;
elige otro con *`--port`.

### El Componer perfil

El desarrollo *stack ([CONTRIBUYENDO.*md](../../CONTRIBUTING.md#dev-setup))
Tiene un opcional *`mlflow` perfil. Un sencillo *`docker compose up` no lo empieza, y no otro
servicio depende encima lo.

```bash
# The server alone, for VisionSet running on the host:
docker compose -f docker/compose.yaml --profile mlflow up -d mlflow
export VISIONSET_MLFLOW_ENABLED=true
export MLFLOW_TRACKING_URI=http://127.0.0.1:5050

# Or the server and the stack's api, with tracking turned on there:
docker compose -f docker/compose.yaml -f docker/compose.mlflow.yaml --profile mlflow up --build
```

| | |
| --- | --- |
| Imagen | *`ghcr.io/mlflow/mlflow`, clavado a la versión de cliente *VisionSet cerraduras, y actualizados por *Dependabot bajo el repositorio  tres-el día fresco-abajo; una prueba falla cuándo la imagen y la cerradura discrepan. |
| Portuario | *`127.0.0.1:5050` en el anfitrión — *loopback sólo, y no 5000. Movimiento él con *`VISIONSET_MLFLOW_PORT` en *`docker/.env`. El *UI es en la misma alocución. |
| Almacenamiento | El *`mlflow-data` volumen nombrado: un *SQLite base de datos y un directorio de artefacto, aparte del *VisionSet *workspace.  Sobrevive *`down`; *`docker volume rm visionset_mlflow-data` lo elimina. *`down -v` Lo elimina demasiado, junto con los otros perfiles' volúmenes. |
| Autentificación | Ninguno.  Es para un desarrollador encima una máquina: no publica su puerto allende *loopback. |
| *`docker/compose.mlflow.yaml` | Instala el *`mlflow` extra al *api imagen (de ahí *`--build`, en cada cambio en o fuera), y pone *`VISIONSET_MLFLOW_ENABLED=true`, *`MLFLOW_TRACKING_URI=http://mlflow:5000` y *`VISIONSET_MLFLOW_EXPERIMENT` (*default *`visionset-dev`) para el *api. Sin él el *api carreras *untracked incluso mientras el servidor es arriba. |

## Conectando de donde *VisionSet carreras

El *URI está resuelto por el proceso que carreras *VisionSet, así que  depende encima dónde aquel proceso es:

| *VisionSet Servidor | de carreras corre | *`MLFLOW_TRACKING_URI` |
| --- | --- | --- |
| En el anfitrión | En el anfitrión, o el Componer perfil | *`http://127.0.0.1:<port>` (5050 para el perfil) |
| En el Componer *stack | El Componer perfil | *`http://mlflow:5000` — el nombre de servicio en el Componer red, tan *`docker/compose.mlflow.yaml` lo pone. *`127.0.0.1` Dentro de un envase es el envase  él. |
| En un envase | En el anfitrión | *`http://host.docker.internal:<port>` en *Docker *Desktop; encima Linux añade *`extra_hosts: ["host.docker.internal:host-gateway"]` al servicio. El servidor tiene que escuchar en una alocución el envase puede lograr y listar *`host.docker.internal` en *`--allowed-hosts`. El Componer el perfil es más sencillo. |
| *Anywhere | Otra máquina | *`https://<host>`, con el [autentificación y *TLS](#authentication-and-tls) variables encima. |

Un servidor logrado por un nombre otro que *`localhost` o una alocución privada tiene que dejar aquel nombre: *MLflow
residuos otro *`Host` encabezamientos a no ser que su *`--allowed-hosts` les incluye, y el perfil deja
*`mlflow`. Para *VisionSet en un envase y un servidor remoto, pase el *credentials a aquel envase
de una lima de entorno  mantienes fuera de control de versión.

## Cuándo  es *misconfigured

Una configuración *VisionSet no puede utilizar está rechazado con *`TRACKING_UNAVAILABLE`
([error *codes](error-codes.md)), y el mensaje nombra el remedio:

- *`VISIONSET_MLFLOW_ENABLED` Está puesto a algo aquello es tampoco espacio ni cierto o falso;
- con seguir encima, el nombre de experimento es vacío o más largo que 500 caracteres;
- con seguir encima, *`MLFLOW_TRACKING_URI` no es puesto, lleva *credentials (cualquier *`@` antes de una consulta
  o fragmento, *wherever  cae), lleva una serie de consulta o fragmento (puesto un *token en
  *`MLFLOW_TRACKING_TOKEN`), o nombra una tienda *MLflow no puede abrir;
- con seguir encima, el *MLflow el cliente no es instalado. El mensaje lleva
  *`pip install "visionset[mlflow]"`.

Con seguir fuera, nada pero la bandera está leído, así que nada más puede ser rechazado. El mensaje nunca
repite el *URI.

## Leyendo el estado

La configuración de seguir puede ser leída sin empezar una carrera, en cada superficie, como parte de uno
leído-documento de encuadres únicos: *`GET /settings`, *`visionset settings --json` y el *MCP herramienta
*`get_workspace_settings` publicar el mismo objeto, construyó una vez bajo las superficies. Cada cual describe el
proceso que contesta - el servidor, la orden o el *MCP servidor - y lee el entorno que
el proceso empezado con, así que un cambio toma un retomar. Nada en cualquier superficie lo edita.

| Campo | Qué  dice |
| --- | --- |
| *`enabled` | Si *`VISIONSET_MLFLOW_ENABLED` los turnos que siguen encima. Falso cuándo la bandera no puede ser leída. |
| *`experiment` | Las carreras de experimento están grabadas debajo. *Null Con seguir fuera, o cuándo el nombre está rechazado. |
| *`server` | El servidor de seguir  *`scheme`, *`host` y *`port`. *Null Con seguir fuera, o cuándo el *URI es *unset, *malformed, lleva *credentials, o tiene ningún esquema seguido por *`//`. *`host` Es *null para una tienda local, y *`port` a no ser que el *URI nombres un. |
| *`auth` | *`none`, *`basic`, *`token` o *`client_certificate`: qué autentificación *MLflow enviaría, en su precedencia propia. *`basic` Necesidades tanto un *username y una contraseña, y gana sobre un *token. *Null Con seguir fuera. |
| *`ca_bundle_configured`, *`client_certificate_configured` | Si *`MLFLOW_TRACKING_SERVER_CERT_PATH` y *`MLFLOW_TRACKING_CLIENT_CERT_PATH` está puesto. |
| *`client_installed` | Si el *`mlflow` el extra es *importable aquí. Informado con seguir fuera demasiado. |
| *`problem` | El *`TRACKING_UNAVAILABLE` mensaje una carrera cumpliría ([*above](#when-it-is-misconfigured)), o *null. Una tienda *MLflow él rechaza está encontrado sólo cuándo unos inicios de carrera. |

**Ningún secreto está regresado.** El estado nunca lleva un *username, contraseña, *token, ruta de certificado,
o el *URI  *userinfo, ruta, consulta o fragmento - únicos el esquema, anfitrión y puerto, y *booleans y
una enumeración para el resto. Con seguir fuera, *`MLFLOW_TRACKING_URI` y el otro *`MLFLOW_*`
las variables no son leer en absoluto, la misma regla una carrera sigue. Una prueba afirma que un configurado
*token, contraseña y *URI *credentials parecer en ninguno de las tres salidas.

**En el navegador**, Integraciones > de Encuadres (*`/settings/integrations`) dibuja el mismo objeto como
leído-carta única: si siguiendo es encima, el servidor de seguir como *`scheme://host:port`, el experimento,
el cual modo de autentificación está configurado, si un *CA el fardo y un certificado de cliente están
configurados, si el cliente está instalado, y *`problem` cuándo  hay uno.  Tiene ningún campo para
escribir a, dice que un cambio toma un retomar, y enlaces atrás a esta página. Con seguir fuera
 asoma sólo si el cliente está instalado, porque nada más está leído. Servidor > de encuadres asoma
los valores del ejecutor de trabajo del mismo documento.

## Cuándo el servidor es abajo

Una vez siguiendo ha empezado, la entrega es más-esfuerzo. Un servidor que es abajo, lento o rechazando
las peticiones produce un aviso en el *`visionset.tracking` *logger y nunca falla el ser de obra
siguió. Un corrido que no podría ser empezado es *skipped globalmente: nada más allá está enviado para él.

El aviso nombra la operación y la clase de excepción, más *MLflow  código de error donde  hay
un (*`RESOURCE_DOES_NOT_EXIST`, para caso). Nunca lleva el texto de la excepción, los cuales pueden
contener el *URI o una ruta local.

**Ninguna línea de registro nombra el servidor.** *urllib3, El cual *MLflow envía sus peticiones a través de, nombra el anfitrión
y puerto cuándo  conecta y cuándo él *retries. Mientras siguiendo está habilitado, *VisionSet adosa un filtro
a *urllib3  conexión, grupo y *retry *loggers, y al *handler *MLflow instala en su propio
*`mlflow` *logger, aquello reescribe el siguiendo *URI, su anfitrión, su portuario y su ruta a
*`<tracking server>` en cualquier récord aquello les lleva.  Toca no otro *logger y ninguno de vuestro
*handlers. Un *handler  adosas al *`mlflow` *logger tú es exterior lo; así que es
*`MLFLOW_CONFIGURE_LOGGING=false`, el cual entrega *MLflow  récords a vuestra raíz *logger.

*MLflow  propio *defaults *retry una petición fallada para varios minutos. *VisionSet Los conjuntos más cortos unos antes de que
 importa el cliente, y sólo dónde la variable no es ya puesto, así que vuestro valor siempre gana:

| Variable | *VisionSet  *default | *MLflow  *default |
| --- | --- | --- |
| *`MLFLOW_HTTP_REQUEST_TIMEOUT` | *`5` segundos | *`120` |
| *`MLFLOW_HTTP_REQUEST_MAX_RETRIES` | *`1` | *`7` |
| *`MLFLOW_HTTP_REQUEST_BACKOFF_FACTOR` | *`1` | *`2` |

## Qué está enviado

**En corto:** nombres de carrera, *ids, parámetros, *metrics y etiquetas de las listas en esta página, y la identidad de una
emisión como *dataset entrada, al servidor *`MLFLOW_TRACKING_URI` nombres — con el
*credentials te configurados, como un *`Authorization` encabezamiento a aquel servidor sólo. **Ningún artefacto está
cargado**, nunca: ninguna imagen, anotaciones, limas de #sello, archivos de exportación, pesos de modelo o registros, y
nada está registrado en *MLflow  registro de modelo. Aquello aguanta incluso en un servidor que acepta
artefactos, como el Componer el perfil es.

Una carrera está abierta a través de *`MlflowClient` con una carrera explícita *id. *VisionSet Utiliza no *autologging y no
carrera activa, y nunca llama *`mlflow.set_tracking_uri`, así que no cambia lo que otro *MLflow el código
en el mismo proceso hace.

Cada carrera lleva el nombre, parámetros, *metrics y etiquetas *VisionSet pases a él, y nada *MLflow
añade en su propio allende su encabezamiento de versión del cliente y un tiempo de inicio. Las peticiones son un *lookup del
experimento por nombre (y su creación, el primer tiempo), la creación de la carrera, un lote por llamar que
parámetros de récords, *metrics o etiquetas, uno pide aquello graba la carrera  *dataset entradas cuándo
 tiene cualquier ([emisión *lineage](#release-lineage)), y, para acabar la carrera, un leído de la carrera seguida por
su actualización:
*MLflow  el cliente lee un corrido atrás antes de marcarlo acabó. Cerrando un corrido su trabajador dejó abierto
([las carreras dejaron *open](#runs-left-open)) añade uno busca del experimento para correr las carreras que llevan un
dados *VisionSet *id; los nombres de búsqueda sólo que *id, *`visionset.execution_source`, y el *`RUNNING`
estado. *VisionSet Crea cada cual corrido con
el usuario *`unknown` y no envía el nombredeusuario de sistema operativo, el nombre anfitrión o el directorio
laborable; una prueba afirma el crear-petición corrida y que nada identificando la máquina está enviada.

Qué el siguió las operaciones puestas en aquellos campos está listado debajo
[de fondo *jobs](#background-jobs), y sigue estas reglas: ninguna imagen, anotaciones, pesos de modelo,
archivos de exportación, *credentials o rutas absolutas, y ningún artefacto carga.

**Telemetría e imprenta.** *VisionSet Conjuntos *`MLFLOW_DISABLE_TELEMETRY=true`,
*`MLFLOW_DISABLE_AGENT_HINT=true` y *`MLFLOW_SUPPRESS_PRINTING_URL_TO_STDOUT=true` antes de que  importa
el cliente, así que el *MLflow *SDK envía ninguna telemetría de uso de su propio y no imprime un enlace a cada cual
acabó corrido, con la alocución del servidor en él, a salida estándar. Una telemetría o valor de pista te pusiste
 está mantenido, como con el *timeouts. *`MLFLOW_SUPPRESS_PRINTING_URL_TO_STDOUT` Es siempre puesto a
*`true`, cualquier cosa  pusiste: la salida estándar lleva el *MCP el protocolo del servidor y la línea de orden
*`--json` salida, y un enlace de carrera imprimido corrompería tampoco.

## A través de procesos

Los trabajos de fondo corridos en procesos de trabajador empezaron con *`spawn` ([de fondo *jobs](background-jobs.md)).
Un rastreador nunca es pasado a un. Qué cruces una frontera de proceso es *`TrackingSettings`, el cual aguanta
sólo *`mlflow_enabled` y *`mlflow_experiment`. Un trabajador hereda el entorno y construye su cliente
propio de las mismas variables, así que el siguiendo *URI y *credentials nunca es escrito a un trabajo
*payload o un registro.

## Trabajos de fondo

**Uno corrido por intento de ejecución.** Una carrera está abierta cuándo una trabajadora empieza un trabajo  estuvo entregado, no
cuando el trabajo es *queued, y está cerrado cuándo aquellos fines de intento. Un trabajo *retried después de un fallo es un
trabajo nuevo  ([de fondo *jobs](background-jobs.md)), así que  coge un corrido de su propio; tan hace un trabajo el
servidor *re-*queues después de un accidente. Las carreras pertenecen a uno intenta cada cual y es correlativo por las etiquetas
abajo, nunca por una carrera activa: cada llamada nombra su corrido por *id, trabajadores tan concurrentes no pueden escribir
a cada otro es carreras.

Un trabajo que nunca logra un trabajador no abre ninguna carrera: uno anulado mientras *queued, uno cuyo tipo nada
corre, y uno el grupo no aceptaría.

### Cómo unos fines de carrera

| Job declara | estado Corrido | *`visionset.job_state` |
| --- | --- | --- |
| *`succeeded` | *`FINISHED` | *`succeeded` |
| *`failed` | *`FAILED` | *`failed` |
| *`cancelled` (parado a petición) | *`KILLED` | *`cancelled` |

La base de datos de trabajo es el récord . Una carrera informa lo que el trabajador vio; si el servidor no puede escribir la fila del
trabajo después, la fila y la carrera pueden discrepar, y la fila es bien.

### Qué una carrera lleva

La carrera está nombrada después del tipo de trabajo (*`annotation.pre_label`, para caso), o *`background_job` si
el tipo no es un nombredecaso bajo sencillo. Todo más es de
esta lista, y un valor que falta o no de la forma esperada queda fuera más que llenado
en: no hay ningún cero cuenta estar en para *unknowns.

| Tono | amable | Cuando |
| --- | --- | --- |
| Etiqueta | *`visionset.job_id` | Siempre |
| Etiqueta | *`visionset.job_type` | Cuándo el tipo es un nombredecaso bajo sencillo, el cual cada tipo embarcado es. |
| Etiqueta | *`visionset.execution_id` | Siempre. Un fresco *id para cada intento las manos de expedidor a un trabajador. |
| Etiqueta | *`visionset.attempt` | Siempre. Cuánto tiempo la fila del trabajo ha sido alegada. |
| Etiqueta | *`visionset.execution_source` | Siempre *`background_job`. |
| Etiqueta | *`visionset.version` | El instalado *VisionSet versión. Ninguna complexión comete está grabado: el envase no lleva uno. |
| Etiqueta | *`visionset.batch_id`, *`visionset.connection_id`, *`visionset.annotation_job_id`, *`visionset.release_id`, *`visionset.ingest_job_id` | Cuándo el trabajo les nombra, y sólo tan *ids. |
| Etiqueta | *`visionset.job_state` | Cuándo los fines de intento. |
| Etiqueta | *`visionset.error_class`, *`visionset.error_code` | Cuándo  falla: el nombre de clase de la excepción y su [error *code](error-codes.md) si  tiene uno. Nunca el mensaje. |
| Etiqueta | *`visionset.reconciled` | Cuándo la carrera estuvo acabada por alguien otro que su trabajador; ve abajo. |
| Métrico | *`duration_seconds` | Siempre. Cuánto tiempo el trabajador pasado en el trabajo, en un *monotonic reloj.  Excluye el tiempo pasó *queued y el tiempo pasó hablar al servidor de seguir. |
| Métrico | *`processed_count`, *`failures_count`, *`total_count` | Cuándo los regresos de intento y el trabajo progreso informado. *`total_count` Sólo cuándo el total estuvo sabido. No enviado para un intento fallado, cuya fila de trabajo no mantiene ninguna cuenta tampoco. Unos bytes de informes de descarga de peso en cambio; ve abajo. |

*Pre-El marcaje añade qué  estuvo pedido y qué  hizo:

| Tono | amable | Cuando |
| --- | --- | --- |
| Parámetro | *`minimum_confidence` | Un número de 0 a 1. |
| Parámetro | *`replace_model_labels` | *`True` o *`False`. |
| Parámetro | *`requested_geometries` | Cuándo la lancha angostó las formas, como ordenados, coma-lista separada. Ausente significa cada forma los productos de modelo. |
| Parámetro | *`model_id`, *`model_revision` | Cuándo la carrera tenida éxito y el modelo que contestado está nombrado como *`<id>@<40-character commit>`. Un modelo nombró cualquiera otra manera, incluyendo por una ruta absoluta o una alocución, queda fuera; la prueba es la forma  del *id, así que un relativo *`weights/yolo` tiene la forma de *`<owner>/<name>` y está grabado como  está escrito. El proveedor no es grabado. |
| Métrico | *`annotations_written_count`, *`annotations_replaced_count`, *`assets_protected_count`, *`assets_skipped_count`, *`regions_discarded_count`, *`regions_out_of_bounds_count` | Cuándo los regresos de carrera. |

Estas cuentas son lo que  el trabajo , no qué bien el modelo es: ninguno de ellos es una cifra de exactitud.

"Cuándo la carrera tuvo éxito" abajo significa la fila detrás  estuvo leído, el cual pasa sólo para un intento
que regresado sin ser anuló; ve [leyendo las filas detrás de un *run](#reading-the-rows-behind-a-run).

#### Exportación

Una exportación (*`export.release`) añade qué  estuvo pedido, la emisión  leyó, y qué  escribió. El
archivo nunca es cargado, y tampoco su ruta ni la etiqueta de la emisión o *dataset el nombre está enviado.

| Tono | amable | Cuando |
| --- | --- | --- |
| Etiqueta | *`visionset.release_id` | Siempre, del trabajo. |
| Etiqueta | *`visionset.dataset_id` | Cuándo la carrera tuvo éxito. El *dataset la emisión pertenece a, como un *id. |
| Parámetro | *`export_format`, *`export_target` | El formato es y los nombres propios del objetivo, cuándo  son sencillos nombresdecaso bajo. *`export_target` Sólo cuándo la exportación nombró un objetivo. |
| Parámetro | *`allow_lossy` | *`True` o *`False`. |
| Parámetro | *`recipe_applied` | *`True` cuándo la exportación corrió un *pre-procesando receta. El nombre de la receta no es enviado. |
| Parámetro | *`recipe_hash` | Cuándo los regresos de intento después de correr una receta: el 64-carácter *hash del contenido de la receta. |
| Parámetro | *`release_manifest_hash`, *`release_schema_version` | Cuándo la carrera tuvo éxito: la emisión es manifestar *hash (64 caracteres hexadecimales) y la #sello *schema versión  estuvo publicado debajo. |
| Métrico | *`processed_count`, *`total_count`, *`failures_count` | Cuándo los regresos de intento. Las limas escritas, contados después del formato *plugin regresó. |
| Métrico | *`output_bytes` | Cuándo los regresos de intento. Los bytes de aquellas limas, antes de que *archiving. |
| Métrico | *`source_image_count`, *`augmented_image_count` | Cuándo los regresos de intento. Imágenes el *plugin estuvo entregado de la emisión, y aumentó variantes una receta añadió. |
| *Dataset Entrada | la emisión | Cuándo la carrera tuvo éxito; ve [emisión *lineage](#release-lineage). |

#### *Ingest

Un *ingest (*`ingest.resume`) añade los contadores de su *ingest carrera como el récord propio de aquella carrera les aguanta,
leído una vez cuándo los regresos de trabajo. El nombre de lote, la ubicación de la fuente, nombres de lima y por-errores de lima
no son enviados.

| Tono | amable | Cuando |
| --- | --- | --- |
| Etiqueta | *`visionset.ingest_job_id` | Siempre, del trabajo. |
| Etiqueta | *`visionset.source_id`, *`visionset.batch_id` | Cuándo la carrera tuvo éxito, como *ids. *`visionset.batch_id` Sólo cuándo la carrera logró un lote. |
| Métrico | *`processed_count`, *`total_count`, *`failures_count` | Cuándo la carrera tuvo éxito. Las entradas trataron, entradas en la fuente, y archiva que no podría ser leído. *`total_count` Sólo cuándo  estuvo sabido. |
| Métrico | *`asset_count`, *`created_asset_count` | Cuándo los regresos de intento. Ventajas esta carrera puesta en su lote, y cuántos de ellos eran nuevos al proyecto. |

#### Descarga de peso del modelo

Una descarga de peso (*`inference.download_weights`) graba qué modelo era *fetched, nunca los pesos,
el *cache directorio, el nombre de la conexión o una alocución las limas provinieron. Ningún modelo está
registrado con *MLflow.

| Tono | amable | Cuando |
| --- | --- | --- |
| Etiqueta | *`visionset.connection_id` | Siempre, del trabajo. |
| Parámetro | *`model_id` | Cuándo los regresos de intento y el *id es *`<name>` o *`<owner>/<name>`. Una ruta absoluta, una ruta más profunda o una alocución queda fuera; un relativo *`dir/name` tiene la forma de *`<owner>/<name>` y está grabado. |
| Parámetro | *`model_revision` | Con *`model_id`, cuándo la revisión es una 40 -el carácter comete. |
| Parámetro | *`model_provider` | Cuándo la carrera tenida éxito y la conexión graba qué #motor instalada lo sirve. |
| Parámetro | *`model_family` | Cuándo la carrera tenida éxito y la configuración descargada declaró la clase de modelo. |
| Métrico | *`bytes_done`, *`bytes_total` | Cuándo los regresos de intento y progreso informado. Bytes esta carrera transfirió, y los bytes  tuvo que transferir - la medida de la revisión menos lo que el compartido *Hugging Cara *cache ya aguantado - cuándo la medida podría ser leída; ambos son *`0` para un conjunto-arriba del *cache ya satisfecho. Estos reemplazan *`processed_count`, *`total_count` y *`failures_count` para este tipo de trabajo. |

#### Apellido de emisión

Publicando una emisión no es un trabajo de fondo, así que no abre ninguna carrera. Una emisión parece en las carreras que
lo consume: una exportación tenida éxito lo graba como un *MLflow *dataset entrada, el cual el *MLflow *UI listas bajo
la carrera  *datasets.  Es una identidad , no una copia: nada en la emisión, su manifestar, sus imágenes
o sus #sello está cargada.

| Valor | de campo |
| --- | --- |
| Nombrar | *`visionset-release-<release id>` |
| Digerir | Los primeros 32 caracteres del manifestar *hash. *MLflow No acepta un más largo digiere; el entero *hash es el *`release_manifest_hash` parámetro. |
| Tipo de fuente | *`visionset_release` |
| Fuente | *`{"dataset_id": "<id>", "release_id": "<id>"}` |
| Perfil | *`{"annotation_count": n, "asset_count": n, "manifest_hash": "<hash>", "schema_version": n}` |
| etiqueta de Entrada | *`mlflow.data.context` = *`export` |

#### Leyendo las filas detrás de una carrera

Exportación, *ingest y peso-carreras de descarga leen uno rema cada cual, por el *id sus nombres de trabajo, cuándo los regresos
de trabajo: la emisión, el *ingest carrera, o la conexión. El trabajador lee él de su propio *workspace
después del reloj del trabajo ha parado, así que no es separar de *`duration_seconds`, y nada está escaneado. Una
fila que no puede ser leído queda fuera del corrido con un aviso, y el resultado del trabajo es sin cambios.
Nada está leído para un intento fallado o anulado.

### La entrega nunca aguanta un trabajo

Un trabajador no espera para el servidor de seguir. Inaugural y cerrando una carrera es *queued para un hilo en
el proceso propio del trabajador, el cual les envía en ordenar mientras las carreras de trabajo encima. Un lento, fallando o
*unreachable el servidor por tanto no puede retrasar un trabajo o cambiar su resultado; en peor una carrera falta o
incompleto, con un aviso en el *`visionset.tracking` *logger.

El cosa un trabajador  él es complexión su cliente, una vez, antes de su primer trabajo seguido: aquello
importa *MLflow y envía nada.  Pasa antes de los inicios de reloj del trabajo, así que no es contado en
*`duration_seconds`.

- Si 64 o más las entregas están esperando en uno procesa, un intento nuevo no es seguido en absoluto, más que
   dejar el *queue crecer sin ató.
- Un trabajador que salidas, para caso cuándo las parones de servidor, esperas hasta 10 segundos para su *queued
  entregas y entonces les da arriba.
- Cuándo siguiendo no puede ser puesto arriba en un proceso (el cliente falta, o *`MLFLOW_TRACKING_URI` es
  ausente o rechazado), aquellos registros de proceso la razón una vez y sigue nada. Los trabajos corren tan habituales. Un
  ilegible *`VISIONSET_MLFLOW_ENABLED` es *logged como advertir cuándo el servidor empieza su expedidor
  de trabajo, una vez el *workspace ha abierto, y los trabajos entonces corren *untracked.

### Las carreras dejaron abiertas

Una carrera está cerrada por el trabajador que lo abrió. Cuándo el trabajador no lo puede cerrar, *VisionSet prueba una vez
para cerrar él de en otro lugar, con estado *`FAILED` y un *`visionset.reconciled` la etiqueta que nombra por qué:

| *`visionset.reconciled` | Qué pasado |
| --- | --- |
| *`worker_lost` | El proceso de trabajador muerto durante el trabajo. El expedidor falla el trabajo y entonces busca un corriendo corrido con aquel intento  *`visionset.execution_id`. |
| *`server_restart` | El servidor era asesinado o chocado mientras el trabajo corría (un *graceful esperas de parón para correr trabajos). En el inicio próximo, la porra que falla el trabajo también busca correr carreras con su *`visionset.job_id`. |

Esto es esfuerzo mejor , y una carrera se puede quedar *`RUNNING` en el servidor de seguir para bueno:

- Cuándo el servidor de seguir no puede ser logrado en el momento del *lookup; nada *retries lo más tarde;
- cuándo un trabajador da arriba en *queued entregas en salida, porque su trabajo resolvió normalmente y nada
  busca su corrido después;
- cuándo el fin propio de una carrera no podría ser entregado, para la misma razón.

También puede cerrar un corrido dos veces. Un trabajador que *outlives un servidor asesinado todavía puede cerrar su carrera propia
mientras el servidor próximo lo cierra tan *`server_restart`, y cuándo unas pausas de grupo, sus otros trabajadores pueden ser
cerrar sus carreras  como el expedidor les falla. El corrido entonces acaba con *whichever el estado llegó
último, y puede llevar ambos *`visionset.reconciled` y un *`visionset.job_state` otro que *`failed`.
La fila del trabajo es todavía la respuesta.

Una carrera  cercano es *queued detrás del trabajo, no enviado por él, así que una carrera puede leer *`RUNNING` para mientras
aquel cercano está esperando: hasta el hilo de entrega lo envía, o el proceso de salir *flushes lo (hasta
10 segundos). Un proceso matado antes de que entonces nunca lo envía.

Tratar un *`RUNNING` carrera sin trabajo vivo detrás lo tan abandonado, y leer el estado del trabajo de
*VisionSet, cuya base de datos de trabajo se queda autoritaria. [Recuperando un
*workspace](recovery.md#interrupted-work) listas lo que unas hojas de accidente en el *VisionSet lado.

## Línea de orden y *MCP

El CLI y el *MCP servidor nunca *queue un trabajo para el expedidor:  corren la obra en su proceso propio y espera para
él (una exportación todavía deja su resuelto *`export.release` fila, así que las cuentas de uso de una receta él). Las órdenes y herramientas bajo carreras abiertas también, con los nombres, *allowlists y las reglas describieron debajo
[de fondo *jobs](#background-jobs). La misma operación envía las mismas etiquetas, parámetros, *metrics y
[emisión *lineage](#release-lineage) *wherever lo corrió, exceptúa tan listado aquí.

| La operación | Manda | *MCP las herramientas | Corre |
| --- | --- | --- | --- |
| *Pre-marcaje | *`visionset job pre-label`, *`visionset batch pre-label`, *`visionset project pre-label` | *`pre_label_job`, *`pre_label_batch`, *`pre_label_project` | Uno *`annotation.pre_label` estado en cartelera cada trabajo  etiqueta. |
| Exportación | *`visionset export`, exceptúa con *`--check` | *`export_release` | Uno *`export.release` carrera. |
| *Ingest | *`visionset ingest` | *`ingest` | Uno *`ingest.resume` carrera. |
| Descarga de peso del modelo | *`visionset inference download` | *`download_connection_weights` | Uno *`inference.download_weights` carrera. |

Nada más una orden o una herramienta  abre una carrera: lee, edita, aprobaciones, publicando una emisión,
*`export --check` y *`check_export`, importaciones, controles de integridad y *thumbnail *backfills no es
seguido.

### Cómo estas carreras difieren

- ***`visionset.execution_source` Nombres la superficie**: *`cli` para una orden, *`mcp` para una herramienta,
  en vez de *`background_job`.
- ***Pre-El marcaje** escribe una fila de trabajo de su propio, como siempre tiene, así que su carrera lleva que fila  *id
  como *`visionset.job_id` y su *`visionset.attempt` (*`1`). La carrera abre cuándo la fila está escrita,
  después de cada negativa ha pasado, así que una llamada rechazada no abre ninguna carrera. Un lote o llamada de proyecto etiqueta un
  trabajo después de que otro y abre uno está en cartelera cada cual.
- **Exportación, *ingest y descarga de peso** escribe ninguna fila de trabajo, así que sus carreras llevan tampoco
  *`visionset.job_id` ni *`visionset.attempt`. *`visionset.execution_id` Es nuevo para cada llamada. La carrera
  abre una vez las riñas han sido comprobadas y los nombres resolvieron, así que una llamada rechazada en aquel punto
  no abre ninguna carrera. Una negativa la operación se hace, como el control de consentimiento de una exportación o un
  destino que no es vacío, acaba la carrera *`FAILED` con la clase y el código del error, como cualquiera otro
  fallo durante la obra hace.
- **Un *ingest  *`visionset.ingest_job_id` está enviado cuándo el *ingest regresos**, porque el *ingest corridos
   nombra está creado por la llamada él. Un fallado *ingest  la carrera no lo lleva.
- ***`duration_seconds`** Es el tiempo la obra tomó en el proceso de llamar. Para *pre-marcaje
   empieza cuándo la fila de trabajo está escrita.
- **Una carrera acaba *`FINISHED` o *`FAILED`.** La excepción es un *pre-el marcaje corre parado por un anular
  petición en su fila, el cual acaba *`KILLED` como de fondo uno hace. Una orden interrumpida (*Ctrl-C) acaba su carrera *`FAILED` con *`visionset.error_class` conjunto a
  *`KeyboardInterrupt`.

### Entrega y salida

La entrega es igual en cuanto a un trabajador ([la entrega nunca aguanta un *job](#delivery-never-holds-a-job)):
inaugural y cerrando una carrera es *queued para el hilo de entrega propia del proceso, así que un lento o fallando
siguiendo el servidor nunca retrasa la obra, cambia su resultado, su salida o el código de salida de una orden.

- **Unas esperas de orden para sus entregas antes de que  sale**, para hasta 10 segundos, y entonces salidas con
  la salida y código de salida  habría tenido en todo caso. Un servidor de seguir que nunca contesta por tanto
  retrasa la salida de una orden por como máximo que mucho tiempo. El *MCP el servidor entrega tan  va, y espera los mismos
   10 segundos cuándo  para.
- **Nada está escrito a salida estándar.** La salida estándar es una orden   salida y el *MCP
  el canal de protocolo del servidor; siguiendo los avisos van al *`visionset.tracking` *logger, el cual escribe a
  error estándar a no ser que *logging está configurado *otherwise.
- **Con seguir fuera**, una orden o una herramienta lee la bandera y nada más: ningún cliente está importado,
  ningún hilo está empezado y nada está enviado.
- **Un ilegible *`VISIONSET_MLFLOW_ENABLED`** es *logged una vez por procesar cuándo la primera operación
  seguida inicios, y la obra corre *untracked.

### Qué no es cubierto

- **Una carrera dejó abierta por un proceso que murió las estancias abren.** Ningún expedidor mira una orden o un *MCP
  servidor, y las porras debajo [las carreras dejaron *open](#runs-left-open) cariz sólo para *`background_job`
  carreras. Una orden matada francamente, o un *MCP servidor que muere durante una llamada, deja su carrera
  *`RUNNING`; tan hace una orden cuyas entregas todavía esperaban cuándo sus 10 segundos corrieron fuera.
- **Un proceso 64 o más las entregas detrás** no sigue su operación próxima en absoluto.
- **Exportación, *ingest y descarga de peso tiene ninguna fila de trabajo**, así que un corrido de una orden o una herramienta no pueden
  ser emparejadas a un; *`visionset.execution_id` es su mango único.
