# @visionset/ui-core

[`frontend/ui-core/`](../../../../frontend/ui-core/) es donde vive realmente la interfaz
del producto: el sistema de diseño, las pantallas del dominio y el contrato generado
con el que leen los datos. Todo, excepto el enrutamiento y el transporte en sí.

## Las capas que contiene

```mermaid
flowchart TB
    Screens["screens/ + annotator/\nthe domain surfaces"]
    Patterns["patterns/\nasync states, back link, class fields, data display,\nproject/ — the Overview's project components"]
    Primitives["@robomous/ui-core\nthe design system: Button, Dialog, Select, DataTable, Tabs, Badge…"]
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

## La navegación llega como callback

Este paquete **no importa ningún router**. Una pantalla que recurriera a `useNavigate`
solo funcionaría dentro de un árbol de `react-router`, una dependencia que la futura
interfaz empresarial no tiene motivo para compartir. Por eso cada destino es una prop
(`onOpenProject`, `onOpenGallery`, `onBack`) y [la aplicación](app.md) convierte cada una en
una URL. (`onOpenGallery` es el nombre que usa el anotador para "muéstrame este lote": es el
destino de la flecha de regreso y de *Correct this batch*, que la aplicación dirige al panel
del lote en Overview. El nombre es más antiguo que la página a la que se refería).

La misma regla se aplica en sentido inverso, y vale la pena enunciarla porque resuelve muchas
preguntas pequeñas: un host que no puede atender un control **no pasa ningún callback y no
recibe ningún control**, en lugar de recibir uno que no hace nada.

## Un segundo runtime inyectado por el host, para importar video en el navegador

`data/port.ts` no es el único punto de integración que satisface un host. `media/port.ts` declara
`VisionSetMediaRuntime`, compuesto por un `VideoMaterializer` que decodifica un archivo en
fotogramas y un `createFrameSink` que indica adónde van esos fotogramas.
`VisionSetMediaProvider` / `useMediaRuntime()` lo transportan del mismo modo en que
`VisionSetDataProvider` / `useApiClient()` transportan el cliente de datos. El paquete depende
**únicamente del punto de entrada raíz** de `@visionset/media`: conoce la forma de un
materializador y de un sink, pero nunca qué materializador concreto decodifica un archivo ni en
qué transporte escribe un `FrameSink`. Nunca importa `@visionset/media/mediabunny`, el adaptador
de navegador basado en Mediabunny; esa elección, como la del transporte detrás de
`VisionSetDataClient`, corresponde al paquete que compone la aplicación (consulta [app.md](app.md)).

A diferencia del cliente de datos, este runtime es opcional, por la misma regla enunciada antes:
**un host que no puede atender un control no pasa ningún callback y no recibe ningún control.**
Importar video en el navegador es una capacidad que algunos hosts no ofrecerán en absoluto, ya
sea porque la compilación se ejecuta donde `VideoDecoder` no existe o porque el host tiene su
propia vía de carga. Por eso `useMediaRuntime()` responde a la ausencia con un simple `null`,
que se puede renderizar, en lugar de lanzar un error. Esto difiere a propósito de
`useApiClient()`, que lanza un error si falta el cliente porque todas las pantallas de este
paquete suponen que existe un cliente de datos. Ninguna pantalla hace aquí una suposición
incondicional equivalente sobre la importación de video, así que hay exactamente un hook, que
puede devolver `null`, y ningún segundo `useOptionalMediaRuntime` a su lado.

`tests/scripts/ui_core_boundary.test.mjs` hace cumplir la prohibición de importar del mismo modo
que el límite de `fetch` descrito más abajo: ahora también rechaza cualquier importación de
`@visionset/media/mediabunny`, sea de valor o de tipo, en todo el código fuente que distribuye
este paquete.

## Un tercer runtime inyectado por el host, para sugerir en este dispositivo

`inference/browserPort.ts` declara `VisionSetBrowserInferenceRuntime`. Su provider inyecta el
runtime del host, y `useBrowserInferenceRuntime()` devuelve `null` cuando el host lo omite. La
aplicación independiente adapta `@visionset/browser-inference` en
`data/browserInference/BrowserInferenceRuntime.ts` y lo suministra desde `OssSession.tsx`.

El puerto es pequeño y es un contrato de *ejecución*, no un catálogo: los dos miembros
obligatorios, `listTargets` y `executorFor`, solo se ocupan de consultar un modelo que ya puede
responder. Los que se agregaron después son opcionales, y eso permitió incorporarlos sin romper
un host que implementa la interfaz anterior: `modelCatalog?`, lo que este host puede descargar,
iniciar o eliminar; `listAcquisitions?()`, que nombra los modelos que este dispositivo podría
ejecutar una vez descargados sus bytes; `setActiveAsset?()`, que le indica al runtime qué activo
está en pantalla para que las comprobaciones de vigencia de un ejecutor tengan con qué comparar;
y `unavailableReason?()`, que explica por qué este navegador no puede ejecutar nada, en palabras
que una persona pueda leer. Así es exactamente como
[la inferencia en el navegador la inyecta el host](../decisions/browser-inference-is-host-injected.md)
establece que crece la interfaz: como la forma ya está publicada, un nuevo miembro **obligatorio**
rompería todos los hosts que implementan la anterior, por lo que el crecimiento es aditivo y
opcional.

> Una `InferenceConnection` es un modelo que tiene el servidor de VisionSet. Un runtime de
> inferencia en el navegador es algo que este navegador puede hacer. No son dos formas de
> escribir la misma idea, y ninguna se puede derivar de la otra.

## El activo mostrado es la fuente de píxeles del navegador

`AssetImage` obtiene un activo una sola vez mediante el cliente de datos con credenciales, conserva
ese Blob exacto solo mientras el activo está montado y es responsable de la URL de objeto que
entrega a la imagen existente del anotador. Cuando el activo se reemplaza o se desmonta, la URL se
revoca y se aborta cualquier solicitud sin terminar. No hay una caché de Blobs en JavaScript:
volver a un activo depende de la caché HTTP inmutable del servidor.

`AnnotatorCanvas` invoca `onImageReady` cuando la imagen visible termina de cargarse. El callback
proporciona un lease (acceso temporal) para esa imagen. La aplicación lo pasa al runtime mediante
`setActiveAsset()`, y el ejecutor llama a `readRgb(width, height)` cuando una sugerencia necesita
píxeles en el sistema de coordenadas del descriptor del activo. Esa llamada lee la imagen visible a
través de un canvas. Mostrar la imagen, por sí solo, no requiere leer ningún canvas. Reemplazar la
fuente o desmontar el canvas invalida el lease.

`e2e/assetPixels.spec.ts` confirma en Chromium que una sola solicitud suministra la imagen visible
y que el lease devuelve su RGB decodificado en el sistema de coordenadas del descriptor.

El canvas del navegador y Pillow pueden decodificar la misma fuente de forma distinta. Entre las
diferencias observadas están el redondeo de píxeles parcialmente transparentes, la rotación EXIF
automática en el navegador y la conversión de color de los perfiles ICC AdobeRGB. Las sugerencias
del navegador usan el RGB del canvas, mientras que las del servidor usan la decodificación del
servidor. Estas diferencias pueden afectar la máscara obtenida con el mismo activo y el mismo clic.

## Pedir una sugerencia no es enviarla

`inference/suggestionExecutor.ts` define la solicitud y el resultado que comparten las sugerencias
del servidor y las del navegador. Una `SuggestionRequest` identifica el activo, los puntos del
prompt en el orden en que se colocaron, los tipos de geometría aceptados, los valores de ajuste y la
clase que llevaría una forma aceptada. El servidor usa la clase para marcar una región ya etiquetada;
un ejecutor del navegador la ignora y no marca nada. El ejecutor vincula la solicitud a una conexión del servidor o a un destino del navegador.

`useServerSuggestionExecutor()` devuelve una función que recibe el id de una conexión autorizada y
produce un ejecutor que envía un POST a `/inference/suggest`. Cuando no hay ninguna conexión
utilizable, el panel muestra el impedimento que devuelve `usableConnection()`. Para un destino
activo del navegador, el host suministra un ejecutor mediante `executorFor()`. Ese ejecutor lee la
imagen mostrada a través del lease del activo en pantalla y adapta la salida del modelo local al mismo
tipo de resultado.

Todos los ejecutores responden con una misma forma, `SuggestionOut`. Gracias a ello, la sesión de
sugerencias (los puntos acumulados, el número de serie y la regla de que una primera respuesta
lenta no puede sobrescribir una segunda rápida) se escribe una sola vez. El editor consume esa
promesa con un `then(success, failure)` de dos argumentos en lugar de un `.catch` encadenado, de
modo que solo el rechazo del propio ejecutor se interpreta como una negativa, y un fallo al *leer*
una respuesta correcta nunca se presenta como si el modelo se hubiera negado a responder.

## Elegir dónde se ejecuta un modelo

`annotator/suggestTargets.ts` resuelve la elección entre Backend y Browser, que este navegador
recuerda para cada proyecto.

- **Sin sustitución silenciosa.** Un modelo del navegador recordado que no se puede consultar aquí
  nunca se reemplaza por el servidor. La barra lo indica, un clic no envía nada y la elección
  guardada se mantiene hasta que la persona vuelva a elegir.
- **Deshabilitado, con el motivo.** Browser permanece en la lista, pero no se puede elegir cuando el
  host proporciona un `unavailableReason`, cuando no tiene ningún modelo que ofrecer o cuando no se
  puede leer su lista.
- **Un host sin runtime** no muestra ninguna elección, igual que antes.
- **El seguimiento y la propagación** se ejecutan solo en el servidor. Con un runtime conectado,
  ambos formularios muestran Browser deshabilitado, porque todavía no hay ningún modelo de
  seguimiento disponible para el navegador.

Una sugerencia del navegador que se acepta se guarda con `suggested_in_browser`, de modo que la
etiqueta [registra que se ejecutó ahí](../decisions/where-a-model-runs-is-not-where-it-came-from.md).
Ese dato queda fijado cuando se consulta el modelo, así que cambiar el destino antes de aceptar no
puede modificarlo.

## Dar el consentimiento antes de que salgan las imágenes

Una conexión `http` hace que el servidor de VisionSet envíe imágenes a otro endpoint.
`useRemoteConsent()` le pregunta a la persona antes de que el editor lo haga por primera vez a
través de una conexión, e indica el nombre de la conexión y el host del endpoint.

Todos los hooks del editor que envían una imagen reciben un `ClearedConnectionId`, y solo
`clearanceOf()` crea uno, así que el código que omita la pregunta no compila. Una conexión `local`
siempre está autorizada. Para cualquier otra, la respuesta se guarda en este navegador junto con el
endpoint para el que se dio, de modo que si el endpoint cambia se vuelve a preguntar. Una consulta
retenida mientras la pregunta está abierta se envía una sola vez, o se descarta si cambiaron la
imagen, la sesión, el destino o el endpoint.

Esto protege únicamente el editor. El servidor no lo impone, y el preetiquetado de un lote, la CLI,
MCP y REST no preguntan.

Las restricciones que sustentan todo esto se registran en
[Decisiones](../decisions/README.md): [una conexión no es un
navegador](../decisions/a-connection-is-not-a-browser.md), [la inferencia en el navegador la inyecta
el host](../decisions/browser-inference-is-host-injected.md), [pedir no es
enviar](../decisions/asking-is-not-sending.md) y [dónde se ejecuta un modelo no es de dónde
proviene](../decisions/where-a-model-runs-is-not-where-it-came-from.md).

## Nada en este paquete llama a `fetch`

`data/port.ts` declara `VisionSetDataClient`, el contrato de datos que satisface un host: una ruta,
un objeto init y una respuesta con la forma `{ok, data}` o `{ok: false, error, failure}`. No
contiene ninguna URL base, ningún encabezado ni ninguna credencial. `openapi-fetch` aparece ahí
**solo en posición de tipo**, para describir las formas de solicitud que declara el contrato
generado; el paquete nunca construye uno, y `tests/scripts/ui_core_boundary.test.mjs` lo garantiza
buscando importaciones de valor en el código fuente distribuido.

`data/VisionSetDataProvider.tsx` es lo que realmente envuelve a las pantallas: una caché de
consultas, la política de caché de VisionSet y una única respuesta ante una credencial rechazada.
Con `useApiClient()`, una pantalla lee el cliente que entregó el host. Antes la regla era "ningún
módulo por debajo de `ApiProvider` llama a `fetch`"; ahora es más estricta y la verifica una
máquina, en lugar de ser una convención de revisión: nada en el paquete distribuido llama a
`fetch`, porque no contiene nada que pueda hacerlo.

Un rechazo comunicado a través del puerto consta de dos partes, separadas a propósito.
`ErrorBody.code` es canónico para todos los rechazos del dominio: el propio kernel de VisionSet
dice `SCHEMA_DRAFT_NOT_FOUND` o `DESTRUCTIVE_SCHEMA_CHANGE`, y una pantalla decide según esa cadena
con cualquier host. `DataFailure` normaliza solo dos cosas que un código del dominio no puede
expresar, porque el vocabulario para el rechazo de una *credencial* pertenece al host que
autentica: `"unauthorized"` y `"unreachable"`. Nada más se incorpora a esa unión.

La falta de autorización se comunica al host **como máximo una vez por cada activación del ámbito
de autorización y datos**. Volver a un ámbito después de que otro estuvo activo inicia una nueva
ventana; las respuestas tardías de su activación anterior se siguen ignorando. El host suministra
ese ámbito opaco de forma explícita. El ámbito sirve de clave común para la caché, el remontaje de
los descendientes y el bloqueo que evita repetir el aviso de rechazo, de modo que un adaptador
estable puede atravesar con seguridad un cambio de principal, tenant, workspace o credencial sin
exponer datos anteriores. El provider observa los resultados de rechazo normalizados de todas las
llamadas al puerto, incluidas las solicitudes binarias directas y las imperativas, mientras que las
suscripciones a la caché quedan como respaldo para los errores que genera directamente el trabajo
de TanStack. Por eso, un token revocado mientras un anotador tiene una tarea abierta produce una
sola respuesta del host, en lugar de que todas las vistas compitan por borrar el token.

## El contrato generado y la comprobación que lo acompaña

`src/generated/` se genera a partir del archivo [`openapi.json`](../../../../openapi.json) incluido
en el repositorio y nunca se edita a mano. Asigna tipos a una respuesta según el contrato, pero
**no verifica nada** en tiempo de ejecución, así que `unwrap` también recibe una *comprobación*
generada:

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

Sin la comprobación, un documento JSON bien formado pero del tipo incorrecto llega intacto a una
pantalla, y un solo `undefined` en un formateador hace caer la página. La comprobación es
obligatoria y no opcional porque cualquier nuevo punto de llamada podría olvidar un control
opcional, y los que lo olvidaran serían justamente los que fallarían. De que cada llamada use la
comprobación *correcta* se encarga `tests/scripts/checks_wiring.test.mjs`, porque un predicado de
tipo es asignable siempre que lo sea el tipo que afirma, y `tsc` no puede ver la discrepancia.

## El sistema de diseño es una dependencia

Los componentes primitivos, los tokens base y el preset de shadcn viven en
[Robomous/ui-core](https://github.com/Robomous/ui-core), que se consume como `@robomous/ui-core` y
que este paquete reexporta completo. [`DESIGN.md`](../../../../DESIGN.md) indica lo que permanece
aquí: los tres roles de extensión `stage`, `origin-custom` y `partway` en `styles.css`, reflejados
en `tokens.ts`, y los patrones de interacción que comparten las pantallas de VisionSet. No hay
ningún `tailwind.config.js` en este repositorio, y no debe haberlo: los tokens pasarían a estar
definidos en dos lugares.

Tres controles lo garantizan: `tokens.test.ts` verifica que `styles.css` y `tokens.ts` coincidan,
declaración por declaración; `tests/scripts/design_tokens.test.mjs` busca colores sin token en las
cadenas de clases de todos los archivos de frontend versionados, rechaza un segundo
`tailwind.config.js` y limita `brand` a sus lugares de identidad; y
`tests/scripts/docs_links.test.mjs` mantiene correctas las referencias cruzadas del propio
`DESIGN.md`.

## Bibliotecas

El conjunto de componentes primitivos y utilidades es una decisión de arquitectura que se registra
aquí, no una regla de diseño visual. Las elecciones actuales:

| Aspecto | Elección |
| --- | --- |
| Componentes primitivos de la interfaz | Radix (con `cva` y `cn`, en el estilo de composición de shadcn), suministrado por `@robomous/ui-core`; VisionSet no tiene código fuente propio de componentes primitivos |
| Iconos | `lucide-react`, y nada más: los componentes primitivos, las pantallas y el espacio de anotación lo usan, y ningún paquete declara una segunda biblioteca de iconos |
| Estilos | Tailwind v4, `@theme` definido en CSS, sobre el preset de shadcn que incluye `@robomous/ui-core`; sin `tailwind.config.js`, nunca |
| Notificaciones toast | sonner, con el tema de `@robomous/ui-core` |
| Pruebas de componentes | vitest + jsdom + @testing-library/react |
| Estado del servidor | TanStack Query v5 |

No agregues una biblioteca para un aspecto ya cubierto sin un motivo documentado.

## Contenido relacionado

[`DESIGN.md`](../../../../DESIGN.md) es el contrato que implementa este paquete.
[`docs/content/ui.md`](../../ui.md) describe el shell de datos. La skill `ui-capabilities` rige
cualquier control que dependa del estado, y
[`docs/content/ui/navigation.md`](../../ui/navigation.md) es el mapa canónico del sitio.
