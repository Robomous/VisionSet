# Autentificación

Cada *VisionSet el servidor sirve uno *workspace. Un válido *API *token acceso de becas al entero *workspace.
Para clientes de HTTP, crear un nombró *token con el CLI y enviar él en el encabezamiento de portador:

```http
Authorization: Bearer <workspace-token>
```

La aplicación de navegador también puede utilizar una galleta de sesión emitida por el servidor. El CLI y el local *stdio
*MCP el servidor llama el *SDK directamente y utilizar la visita  *filesystem acceso.

## El *token

*VisionSet Genera un aleatorio 256-mordió secreto. El *workspace tiendas su *SHA-256 digiere junto al
 *token  nombre, tiempo de creación, y opcional *revocation tiempo. El secreto está regresado sólo cuándo
 lo creas. Si  está perdido, crear una sustitución.

*Token Los nombres son únicos dentro de un *workspace, ignorando caso. *Revocation Mantiene la fila de existir y
su nombre, así que utiliza un nombre nuevo cuándo emitiendo una sustitución.

## Emitiendo y revocando

Uso el *`token` órdenes del *workspace directorio o pasar *`--workspace` a la orden:

```bash
visionset token create --name ci
visionset token list
visionset token revoke ci
```

*Revocation Aplica en la petición próxima. Si  revocas un *token otra vez, los #CLI informes el originales
*revocation tiempo. Uso *`--yes` para confirmar *revocation en un guión.

### En una terminal

Por *default, *`token create` huellas sólo el secreto en *stdout.  Escribe el mensaje de creación y
recordatorio de almacenamiento a *stderr. Con *`--json`, la respuesta incluye un *`secret` campo. *Token Los listados
asoman el nombre y *timestamps en cualquier modo de salida.

Unas salidas de operación rechazadas con estado 1 y escribe un mensaje a *stderr. Con *`--json`, *stdout
también incluye el error estructurado. Orden-salida de errores de uso de línea con estado 2. Ve
[CLI salida y *errors](cli.md).

## La sesión de navegador

Abierto la aplicación en *localhost después de empezar *`visionset server`. El navegador llama *`GET /session`.
Cuándo la petición es elegible, el *endpoint regresos *`{"issued": true}` y pone el
*`visionset_session` galleta. El secreto de sesión está almacenado en *`<workspace>/.ui-session` con
modo *`0600` y persiste a través del servidor retoma. Eliminando que la lima invalida galletas
excepcionales. Un navegador elegible puede pedir una sesión nueva.

Encima protegido pide el servidor comprueba el portador *token primero. Si ningún portador *token valida,
también comprueba cualquier galleta de sesión suministrada con la petición.

### Quién está emitido uno

Pone *`VISIONSET_UI_SESSION` para controlar sesión *issuance:

| Valor | petición Elegible |
| --- | --- |
| *`auto` (*default) | El *peer es un *loopback la alocución y la petición dirige el servidor como *`localhost`, un *loopback IP, o un *`*.localhost` *hostname. |
| *`always` | Cualquier *peer o *hostname. Uso esto sólo detrás de una puerta de frente que restringe acceso a clientes  confías en con el entero *workspace. |
| *`never` | Ninguna petición recibe una sesión. Signo en con un *API *token. |

Un *unrecognized caídas de encuadre atrás a *`auto`. Este encuadre controla *issuance. Para invalidar
anteriormente emitió galletas, elimina *`<workspace>/.ui-session`. Con *`auto`, un cliente que conecta sobre el *LAN
necesidades un *token incluso si el servidor escucha encima todas las  interfaces. Empezando *`visionset server` en un
no-*loopback la alocución imprime un aviso: el servidor habla HTTP sencillo, y *TLS o un inverso *proxy
es el operador es para proporcionar. Ver el [amenaza *model](security.md). El desarrollo Compone el despliegue
utiliza *`always` detrás de su *proxy y clientes de confianzas que puede lograr su puerta de frente.

### Por qué una galleta, y por qué no es más débil que qué  reemplazó

El navegador envía la galleta de sesión automáticamente en peticiones al *workspace origen.
*`HttpOnly` Mantiene él fuera de guiones de página, y *`SameSite=Strict` lo mantiene fuera cruz-peticiones de sitio.
El servidor pone *`Secure` para peticiones de HTTPS.

*`SameSite` Compara sitios, no puertos, así que una página en otro *localhost el puerto es mismo-sitio. Una petición
autenticó **sólo por la galleta** es por tanto rechazada con *`403` cuándo su método no es
*`GET`, *`HEAD` o *`OPTIONS` y el navegador lo informa tan cruz-origen: *`Sec-Fetch-Site` decide cuándo
presente, *otherwise *`Origin` el mosto empareja el origen propio de la petición (esquema del primer
*`X-Forwarded-Proto` el valor cuándo presente, anfitrión y puerto de *`Host`, el cual el Componer *proxy los delanteros sin cambios). Una petición que lleva tampoco encabezamiento,
como un guión, no es afectado, y un portador *token nunca es @subject a este control.
El *packaged aplicación, *Vite desarrollo *proxy, y Componer *proxy cada cual sirve la aplicación y su *API
a través de un origen. *`GET /session` Es una aplicación *bootstrap ruta fuera del *OpenAPI contrato.

### Cuándo la forma todavía parece

La aplicación asoma su *token forma cuándo el servidor no puede emitir una sesión. Esto incluye *LAN
conexiones en *`auto` modo y todas las  conexiones en *`never` modo. La forma es la primera entrada : un
navegador que aguanta no *credential lo ve, y un navegador firmado en por el servidor nunca hace.
Una vez firmado en, **Acceso > de Encuadres** dice qué *credential los usos de navegador y las ofertas
**Utilizan un diferentes *token**, el cual comprueba el *token con el servidor antes de utilizarlo. Cuándo
firmado en con un *API *token lo también ofrece **Signo fuera**, el cual olvida el *token y regresos
a la forma. Una sesión de navegador No tiene ningún signo-fuera, porque la galleta es *`HttpOnly`; *reloading
signos un navegador atrás en donde el servidor emite uno.

## Qué una negativa parece

Cuando tampoco *credential valida, protegido *endpoints regreso la misma respuesta para desaparecido,
*malformed, desconocido, y revocó *credentials:

```http
HTTP/1.1 401 Unauthorized
WWW-Authenticate: Bearer

{"code": "UNAUTHORIZED", "message": "Invalid or missing bearer token", "detail": null}
```

Un *workspace el fallo está informado por separado. Por ejemplo, la contienda puede regresar
*`503 WORKSPACE_BUSY` y una tienda ilegible puede regresar *`500 WORKSPACE_CORRUPT`. Ve
[error de RESTO *handling](api.md#the-error-body).

## Qué *workspace el servidor sirve

*`visionset server` Aplica el CLI  *workspace reglas de selección, incluyendo *`--workspace`, antes de
empezar el servidor. Cuándo la aplicación está corrida directamente por serie de importación, el servidor utiliza
*`VISIONSET_WORKSPACE` si puesto o busca el más cercano *workspace en o por encima de su directorio laborable.
Leído el [*workspace resolución *rules](workspaces.md#which-workspace-when-nobody-said).

Un servidor señalado en un nulo *workspace todavía puede contestar *`GET /health`. Una petición protegida
regresa *`500 NOT_A_WORKSPACE` con un *`incident_id` si su directorio configurado no es un
*workspace. La ruta es disponible en el registro de servidor.

## Para colaboradores

Uso *`protected_router()` para rutas que requiere un *workspace *credential.  Registra la
dependencia de autentificación y documenta la 401 respuesta junta.
*`tests/server/test_openapi_contract.py` Controles la especificación generada para ambos público y
protegió operaciones.

*`/health`, *`/session`, *`/docs`, *`/redoc`, y *`/openapi.json` es público. La concha de aplicación puede
cargar antes de que autentificación. Sus peticiones para *workspace uso de dato protegió *API rutas. *API-*token
La administración es una lugareña  CLI operación.
