# @*visionset/*ui-Núcleo

[*`frontend/ui-core/`](../../../../frontend/ui-core/) Es donde el producto  *UI
de hecho vidas: el sistema de diseño, las pantallas de ámbito, y el contrato generado
 leen dato en contra. Todo exceptúa encaminamiento y el transporte él.

## El interior de capas él

```mermaid
flowchart TB
    Screens["screens/ + annotator/\nthe domain surfaces"]
    Patterns["patterns/\nasync states, back link, class fields, data display,\nproject/ — the Overview's project components"]
    Primitives["@robomous/ui-core\nthe design system: Button, Dialog, Select, Table, Tabs, Badge…"]
    Data["data/\nport, VisionSetDataProvider, check, refusals"]
    Generated["generated/\napi.ts + checks.ts — from openapi.json"]
    Tokens["styles.css + tokens.ts\nthe @theme block"]

    Screens --> Patterns
    Screens --> Primitives
    Screens --> Data
    Data --> Generated
    Primitives --> Tokens
    Patterns --> Primitives
```

## La navegación llega como *callback

Este envase importa **no *router**. Una pantalla que cogió *`useNavigate`
sólo obra dentro de un *`react-router` árbol, el cual es una dependencia  la empresa
futura *UI tiene ninguna razón para compartir. Así que cada destino es un *prop -
*`onOpenProject`, *`onOpenGallery`, *`onBack` - y [el *app](app.md) gira cada cual a
un *URL. (*`onOpenGallery` Es el *annotator  nombre para "asomarme este lote":  es la flecha
posterior  es y *Corregir el destino* de este lote, el cual los puntos de aplicación en la #panel del lote
en la Visión general. El nombre es más viejo que la página una vez significó.)

La misma regla corre la otra manera y vale declarar porque  decide cuestiones
pequeñas muchísimas: un anfitrión que no puede honrar un control **pasa no *callback y coge
ningún control**, más que un muerto un.

## Un segundo anfitrión-inyectó *runtime, para importación de vídeo del navegador

*`data/port.ts` No es el sólo *seam un anfitrión satisface. *`media/port.ts` Declara
*`VisionSetMediaRuntime` - un *`VideoMaterializer` aquello descodifica una lima a marcos y un
*`createFrameSink` aquello dice donde aquellos marcos van - y *`VisionSetMediaProvider` /
*`useMediaRuntime()` llevarlo la misma manera *`VisionSetDataProvider` / *`useApiClient()`
llevar el cliente de dato. El envase depende en *`@visionset/media`  **raíz
*entrypoint sólo**:  sabe la forma de un *materializer y un fregadero, nunca qué
concreto *materializer descodifica una lima o cuál transportan un *`FrameSink` escribe a.
Nunca importa *`@visionset/media/mediabunny`, el *Mediabunny-adaptador de navegador reculado -
que elección, como el transporte detrás de *`VisionSetDataClient`, pertenece a *whichever
el envase compone la aplicación (ve [aplicación.*md](app.md)).

A diferencia del cliente de dato, este *runtime es opcional, y la razón es la misma regla
ya declarado encima: **un anfitrión que no puede honrar un control pasa no *callback y
coge ningún control.** Importación de vídeo del navegador es una capacidad  algunos anfitriones no ofrecerán en absoluto
 - una complexión que corre a algún lugar *`VideoDecoder` no existe, o un anfitrión con su propio
carga ruta enteramente - tan *`useMediaRuntime()` ausencia de respuestas como sencillo, *renderable
*`null` más que echar. Aquello es intencionadamente diferente de *`useApiClient()`,
el cual echa en un cliente desaparecido porque cada pantalla en este envase asume un cliente
de dato existe; ninguna pantalla aquí tiene una suposición incondicional equivalente aproximadamente importación
de vídeo, tan  hay exactamente un gancho, *nullable, y ningún segundo
*`useOptionalMediaRuntime` junto a él.

*`tests/scripts/ui_core_boundary.test.mjs` Controles el nunca-importar medio de esta la misma
manera  aguanta el *`fetch` frontera abajo: ahora también rechaza un *`@visionset/media/mediabunny`
importación, valor o tipo, *anywhere en este envase está embarcado fuente .

## Un tercer anfitrión-inyectó *runtime, para sugerir en este aparato

*`inference/browserPort.ts` Declara *`VisionSetBrowserInferenceRuntime`. Su
proveedor inyecta el anfitrión *runtime y *`useBrowserInferenceRuntime()` regresos
*`null` cuándo un anfitrión lo omite. El *standalone la aplicación adapta
*`@visionset/browser-inference` en *`data/browserInference/BrowserInferenceRuntime.ts`
y suministros él de *`OssSession.tsx`.

El puerto es pequeño, y  es un *contrato* de ejecución  más que un catalogar: el dos
requirió miembros - *`listTargets` y *`executorFor` - es sólo aproximadamente pidiendo un modelo que puede
ya respuesta. Aquellos añadieron desde entonces es opcional, el cual es qué dejado les llegar sin
romper un anfitrión implementando la interfaz más vieja: *`modelCatalog?`, lo que este anfitrión puede *fetch,
inicio o sacar; *`listAcquisitions?()`, el cual nombra modelos este
aparato podría correr una vez sus bytes son *fetched; *`setActiveAsset?()`, el cual dice el *runtime
qué ventaja es encima pantalla así que un ejecutor  *staleness los controles tienen algo para comprobar en contra; y
*`unavailableReason?()`, por qué este navegador puede correr nada, en palabras una persona lee. Aquello
es exactamente cómo
[inferencia de navegador es anfitriona-*injected](../decisions/browser-inference-is-host-injected.md) dice
la interfaz está crecida - la forma publicada significa un miembro **requerido** nuevo rompería cada
anfitrión implementando el más viejo un, así que el crecimiento es aditivo y opcional.

> Un *`InferenceConnection` es un modelo el *VisionSet el servidor tiene. Una inferencia de navegador *runtime es
> algo este navegador puede hacer. No son dos ortografías de una idea, y tampoco es
> derivable del otro.

## La ventaja mostrada es la fuente de píxel del navegador

*`AssetImage` *fetches Una ventaja una vez a través del *credentialed cliente de dato, retiene que exacto *Blob
sólo mientras la ventaja está montada, y posee el objeto *URL  da el existiendo *annotator imagen.
El *URL está revocado y una petición inacabada está abortada cuándo la ventaja está reemplazado o *unmounted.
no hay ningún Javascript *Blob *cache: *revisiting una ventaja confía en HTTP inmutable del servidor *cache.

*`AnnotatorCanvas` Fuegos *`onImageReady` cuándo la imagen visible acaba cargar.
El *callback suministros un arrendamiento para aquella imagen. La aplicación lo pasa al *runtime
a través de *`setActiveAsset()` y el ejecutor llama *`readRgb(width, height)` cuándo
unos píxeles de necesidades de la sugerencia en el marco de coordenada del descriptor de ventaja. Aquella
llamada lee la imagen visible a través de una tela. Mostrando la imagen sólo
requiere ninguna tela leyó. Reemplazando la fuente o *unmounting la tela invalida
el arrendamiento.

*`e2e/assetPixels.spec.ts` Confirma en Cromo que uno pide suministra la
imagen visible y que el arrendamiento regresa su descodificó *RGB en el marco de coordenada del
 descriptor.

Tela de navegador y la almohada pueden descodificar la misma fuente de manera diferente. Observó
las diferencias incluyen redondear de parcialmente píxeles transparentes, automáticos *EXIF
rotación en el navegador, y conversión de color para *AdobeRGB #ICC perfiles.
Tela de uso de sugerencias de navegador *RGB, mientras sugerencias de servidor utilizan el servidor es
descodifica. Estas diferencias pueden afectar la máscara para la misma ventaja y clic.

## Pidiendo una sugerencia no está enviando un

*`inference/suggestionExecutor.ts` Define la petición y resultar compartido por servidor
y sugerencias de navegador. Un *`SuggestionRequest` identifica la ventaja, puntos
puntuales en *placement orden, clases de geometría aceptada, y valores de ajustamiento.
El ejecutor ata la petición a una conexión de servidor u objetivo de navegador.

*`useServerSuggestionExecutor()` Regresos una función de una conexión aclarada *id a un
ejecutor que postes a *`/inference/suggest`. Cuándo ninguna conexión es utilizable, la #panel
*renders el bloqueador de *`usableConnection()`. Para un objetivo de navegador activo, los suministros anfitriones un ejecutor
a través de *`executorFor()`.  Lee la imagen mostrada a través del arrendamientodeventaja
activa y adapta la salida de modelo local al mismo tipo de resultado.

Cada respuestas de ejecutor en una forma, *`SuggestionOut`, el cual es qué mantiene la sesión
de sugerencia - el acumuló puntos, el serial, y la regla que una primera respuesta lenta poder no
*overwrite un segundo un rápido - escrito una vez. El editor consume que promesa con un
dos-riña *`then(success, failure)` más que un encadenado *`.catch`, de modo que sólo el rechazo propio del
ejecutor está leído como negativa y un fallo mientras *leyendo* una respuesta exitosa
nunca es vestida arriba como el modelo que declina para contestar.

## Escogiendo donde unas carreras de modelo

*`annotator/suggestTargets.ts` Resuelve la elección entre *Backend y Navegador, recordado por
proyecto en este navegador.

- **No silencioso *fallback.** Un modelo de navegador recordado que no puede ser pedido aquí nunca es reemplazado
  por el servidor. La barra dice tan, un clic envía nada, y las estancias de elección almacenadas hasta la
  persona elige otra vez.
- **Discapacitado, con la razón.** Estancias de navegador en la lista pero no puede ser escogido cuándo el anfitrión da
  un *`unavailableReason`, cuándo  tiene ningún modelo para ofrecer, o cuándo su lista no puede ser leída.
- **Un anfitrión sin *runtime** espectáculos ninguna elección en absoluto, tan antes.
- **Siguiendo y la propagación** corrida en el servidor sólo. Con un *runtime alambrado, ambos Navegador de
  espectáculo de las formas inutilizado, porque ningún modelo de seguir para el navegador es disponible todavía.

Una sugerencia de navegador aceptada está salvada con *`suggested_in_browser`, así que la #sello
[récords que lo corrió *there](../decisions/where-a-model-runs-is-not-where-it-came-from.md). La
reclamación está fijada cuándo el modelo está pedido, así que cambiando el objetivo antes de aceptar no lo puede cambiar.

## Acordando antes de las imágenes dejan

Un *`http` la conexión hace el *VisionSet el servidor envía imágenes a otro *endpoint.
*`useRemoteConsent()` Pide una persona antes del editor primero  que a través de una conexión, nombrando
la conexión y el *endpoint  anfitrión.

Cada gancho de editor que envía una imagen toma un *`ClearedConnectionId`, y único *`clearanceOf()` marcas un, así que
una visita que *skips la cuestión no compila. Un *`local` la conexión es siempre aclaró. Para cualquier
otro, la respuesta está mantenida en este navegador con el *endpoint lo estuvo dado para, así que un cambiado *endpoint
pide otra vez. Un pedir aguantado mientras la cuestión es abierta está enviado una vez, o caído si la imagen, la
sesión, el objetivo o el *endpoint ha cambiado.

Estos guardias el editor sólo. El servidor no lo aplica, y *pre-marcaje un lote, el CLI, *MCP
y el RESTO no pide.

Los constreñimientos detrás todo de este está grabado debajo
[*Decisions](../decisions/README.md): [una conexión no es un
*browser](../decisions/a-connection-is-not-a-browser.md), [inferencia de navegador es
anfitriona-*injected](../decisions/browser-inference-is-host-injected.md), [pidiendo no es
*sending](../decisions/asking-is-not-sending.md), y [dónde unas carreras de modelo no es donde  vino
*from](../decisions/where-a-model-runs-is-not-where-it-came-from.md).

## Nada en este envase llama *`fetch`

*`data/port.ts` Declara *`VisionSetDataClient`, el dato contrae un anfitrión satisface -
una ruta, un *init objeto, una respuesta *shaped como *`{ok, data}` o *`{ok: false, error,
failure}`. no hay ninguna base *URL en él, ningún encabezamiento, ningún *credential. *`openapi-fetch`
Parece allí en **#puesto de tipo sólo**, describiendo las formas de petición el
contrato generado declara; el envase nunca construye uno, y
*`tests/scripts/ui_core_boundary.test.mjs` controles que línea por escanear la fuente
embarcada para una importación de valor.

*`data/VisionSetDataProvider.tsx` Es lo que las pantallas de hecho sientan interior: una consulta
*cache, *VisionSet  *cache póliza, y uno contesta a un rechazado *credential -
*`useApiClient()` es cómo una pantalla lee el cliente el anfitrión entregado en. La regla utilizó
para ser "ningún módulo bajo *`ApiProvider` llamadas *`fetch`"; es ahora más estricto y
máquina-comprobado más que una convención de reseña: nada en el envase embarcado
llama *`fetch` en absoluto, porque  hay nada en él que podría.

Una negativa informada a través del puerto entra dos partes, mantuvo intencionadamente
separado. *`ErrorBody.code` Es canónico para cada negativa de ámbito - *VisionSet  propio
*kernel dice *`SCHEMA_DRAFT_NOT_FOUND` o *`DESTRUCTIVE_SCHEMA_CHANGE` y unas ramas
de pantalla en aquella serie bajo cualquier anfitrión. *`DataFailure` Normaliza sólo dos cosas un
código de ámbito no puede expresar, porque el vocabulario para un **credential* la negativa
pertenece a *whichever el anfitrión autentica: *`"unauthorized"` y *`"unreachable"`.
Nada más une que unión.

No autorizado está informado al anfitrión **como máximo una vez por alcance de/dato de autorización activo
activación**. Regresando a un alcance después de que otro era inicios activos  una ventana nueva; las
respuestas tardías de su activación previa quedan ignoradas.
Los suministros anfitriones que alcance opaco explícitamente; él tonos el *cache, el descendiente
remonta el vuelo, y negativa *latch junto, así que un adaptador estable sin incidentes puede cruzar un
principal, inquilino, *workspace, o *credential transición sin exponer dato
previo. El proveedor observa resultados de negativa normalizada de cada llamada portuaria,
incluyendo peticiones binarias e imperativas directas, mientras *cache las suscripciones quedan
un *backstop para los errores criaron directamente por *TanStack obra. Un *token revocado mientras un
*annotator tiene un trabajo abre por tanto provoca uno respuesta anfitriona más que cada
vista que corre para borrar el *token.

## El contrato generado, y el control junto a él

*`src/generated/` Está escrito del comprometido [*`openapi.json`](../../../../openapi.json)
y nunca es mano-editó.  Escribe una respuesta del contrato y verifica
**nada** en *runtime, tan *`unwrap` toma un control *generado* también:

```mermaid
flowchart LR
    Spec["openapi.json"] -->|openapi-typescript| Api["generated/api.ts\ntypes"]
    Spec -->|generator| Checks["generated/checks.ts\nruntime shape checks"]
    Call["a screen's query"] --> Unwrap["unwrap(result, checkX)"]
    Api --> Unwrap
    Checks --> Unwrap
    Unwrap -->|typed value| Call
    Unwrap -->|ApiError| Boundary["error boundary / refusal prose"]
```

Sin el control, un bien-formado *JSON el documento del tipo incorrecto logra una pantalla
intacta y uno *`undefined` en un *formatter toma la página abajo. El control está
requerido más que opcional porque una puerta opcional es una  cada sitio de llamada nuevo
puede olvidar - y los que olvidaron sería los que rompieron. Aquello el
*control* derecho es *paired con cada llamada está aguantada por
*`tests/scripts/checks_wiring.test.mjs`, porque un predicado de tipo es *assignable
siempre que su tipo afirmado es y *`tsc` no puede ver el *mismatch.

## El sistema de diseño es una dependencia

El *primitives, la fundación *tokens y el *shadcn *preset vivo en
[*Robomous/*ui-*core](https://github.com/Robomous/ui-core), consumido como *`@robomous/ui-core`, el cual
este envase *re-totalidad de exportaciones. [*`DESIGN.md`](../../../../DESIGN.md) Dice lo que estancias aquí: las
tres funciones de prórroga *`stage`, *`origin-custom` y *`progress` en *`styles.css`, *mirrored por
*`tokens.ts`, y los patrones de interacción *VisionSet  acción de pantallas.  hay no
*`tailwind.config.js` en este repositorio y  no tiene que haber un - el *tokens adquiriría una
segunda casa.

Tres puertas aguantan esto: *`tokens.test.ts` afirma *`styles.css` y *`tokens.ts` acuerda, *declaration
para *declaration; *`tests/scripts/design_tokens.test.mjs` escáners cada seguidos *frontend lima para un
color crudo en una serie de clase, rechaza un segundo *`tailwind.config.js` y limita *`brand` a sus
sitios de identidad; y *`tests/scripts/docs_links.test.mjs` mantiene *`DESIGN.md`  cruz propia-las remisiones
sinceras.

## Bibliotecas

El primitivo y utilidad *stack es una decisión de arquitectura grabó aquí, no una
regladediseño visual. Las elecciones actuales:

| Elección | de preocupación |
| --- | --- |
| *UI *primitives | *Radix (con *`cva` y *`cn`, en el *shadcn moda de composición), suministrado por *`@robomous/ui-core`; *VisionSet posee no fuente primitiva de sus Iconos |
| propios | *`lucide-react`, y nada más: el *primitives, las pantallas y la anotación *workspace todo sorteo de él, y ningún envase declara una segunda biblioteca de icono |
| *Styling | *Tailwind *v4, *CSS-primer *`@theme`, en el *shadcn *preset llevado por *`@robomous/ui-core` - no *`tailwind.config.js`, nunca |
| Tuesta | *sonner, *themed por *`@robomous/ui-core` |
| el componente prueba | *vitest + *jsdom + @testaje-la biblioteca/reacciona |
| el servidor estatal | *TanStack Consulta *v5 |

No añade una biblioteca para una preocupación cubierta sin una razón documentada.

## Narrado

[*`DESIGN.md`](../../../../DESIGN.md) Es el contrato este envase implementa.
[*`docs/content/ui.md`](../../ui.md) Portadas la concha de dato. El
*`ui-capabilities` la destreza rige cualquier estatal-*gated control, y
[*`docs/content/ui/navigation.md`](../../ui/navigation.md) es el canónico *sitemap.
