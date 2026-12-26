# El *frontend

El [*frontend *workspace](../../../../frontend/) contiene cinco *pnpm envases.
La aplicación compone el reutilizable *UI, anotación, medios de comunicación, y envases de inferencia.

## Los cinco envases

```mermaid
flowchart TB
    App["@visionset/app\nroutes · shell · transport adapter · composition"]
    UiCore["@visionset/ui-core\nscreens · design system · generated contract · data port"]
    Annotator["@visionset/annotator\nheadless engine + React adapter"]
    Media["@visionset/media\nsampling policy · materializer contract"]
    Mediabunny["@visionset/media/mediabunny\nMediabunny + WebCodecs adapter"]
    Inference["@visionset/browser-inference\npersistent worker · ONNX Runtime Web"]

    App --> UiCore
    App --> Annotator
    App --> Media
    App --> Mediabunny
    App --> Inference
    UiCore --> Annotator
    UiCore --> Media

    React["react (peer)"]
    Radix["Radix · TanStack Query"]
    Router["react-router · openapi-fetch"]

    Annotator -.-> React
    UiCore -.-> Radix
    App -.-> Router
    Mediabunny -.-> Media
```

Las flechas sólidas asoman *workspace dependencias y el adaptador de medios de comunicación *subpath.
Las flechas salpicadas asoman relaciones de biblioteca externa.

| El envase | Depende encima | Nunca |
| --- | --- | --- |
| [*`annotator`](annotator.md) | nada en *runtime; la raíz *entrypoint es *headless, y el opcional *`react` *peer está tocado sólo por el *`./react` *subpath | HTTP, un sistema de diseño, un *router |
| [*`media`](media.md) | nada en *runtime (núcleo); su propio *`./mediabunny` *subpath depende en *`mediabunny` y el navegador | Reacciona, HTTP, encaminamiento, un anfitrión — y el núcleo *entrypoint nunca toca *`window`, *`Worker` o *`VideoDecoder` en alcance de módulo |
| [*`ui-core`](ui-core.md) | *`@visionset/annotator` (raíz y *`./react`), *`@visionset/media` **raíz *entrypoint sólo**, *Radix, *TanStack Consulta; *`openapi-fetch` es una dependencia para consumidor-*resolvable remisiones de tipo en *emitted *declarations, nunca un *runtime/el valor importa | un *router, HTTP, *`@visionset/media/mediabunny`, o cuáles transportan un *`FrameSink` usos |
| [*`app`](app.md) | *`ui-core`, *`annotator` y su Reaccionar adaptador, *`media` y su *Mediabunny adaptador, *`browser-inference`, *`react-router`, y *`openapi-fetch` | lógica de ámbito |
| [*`browser-inference`](browser-inference.md) | *`onnxruntime-web` | pantallas de aplicación, adquisición de modelo, o el *`ui-core` puerto |

El *annotator  *headless el motor tiene cero *runtime dependencias. El núcleo de medios de comunicación
define el *materializer contrato, y la aplicación carga el *Mediabunny descodificador
a través de su propio *subpath. La aplicación también adapta la inferencia de navegador *runtime al
 puerto de sugerencia en *`ui-core`. Las pantallas reutilizables reciben navegación a través de
*callbacks y dato, medios de comunicación, e inferencia a través de anfitrión-suministró puertos.

## Qué el *workspace carreras

```
pnpm -r build     # tsc, and vite for the app
pnpm -r test      # vitest
pnpm -r lint      # eslint, plus the annotator's two typecheck passes
```

El *default pruebas de envase utilizan *Vitest. Separado *Playwright *suites portada la
aplicación contra un *stubbed *API, la aplicación contra un real *VisionSet servidor, descodificación
de vídeo del navegador, e inferencia de navegador. Los medios de comunicación y envases de inferencia cada
exponer un *`test:browser` guión. El
[control local *runner](../../../../scripts/check.sh) y
[CI *workflow](../../../../.github/workflows/ci.yml) también corrido el navegador *suites.

El fardo los productos de aplicación está copiado a *`src/visionset/_static/` y servidos por
*`visionset server` bajo *`/app`, el cual es por qué uno *`pip install` es el producto
entero.

## Dónde para ir luego

- [*annotator.*md](annotator.md) - El *headless motor y la frontera que lo
  mantiene *headless.
- [Medios de comunicación.*md](media.md) - Importación de vídeo del navegador: la póliza de muestreo, la
  ruptura/de adaptador del núcleo, y el trabajador  posterior-presión.
- [*ui-Núcleo.*md](ui-core.md) - Pantallas, el sistema de diseño, y el contrato generado.
- [*App](app.md) Encaminamiento de portadas, sesiones, y adaptadores anfitriones.
- [Navegador *inference](browser-inference.md) ejecución de modelo de las portadas y trabajador *lifecycle.
- [*Temporal *ONNX *graphs En el *browser](temporal-onnx-browser-evaluation.md) récords la evaluación de quesiguevídeo *graphs.
- [Visual *baselines](visual-baselines.md) portadas *screenshot comparación y *baseline actualizaciones.

[*`DESIGN.md`](../../../../DESIGN.md) Es el contrato visual y la lima para leer
antes de construir cualquier pantalla; el producto  propio *UI las reglas son
[*`docs/content/ui/product-principles.md`](../../ui/product-principles.md),
[*`docs/content/ui/navigation.md`](../../ui/navigation.md) y
[*`docs/content/ui/annotator.md`](../../ui/annotator.md). [*`docs/content/ui.md`](../../ui.md) Portadas
cómo las charlas de cliente del navegador al *API. [*`docs/content/annotations.md`](../../annotations.md)
Portadas el *annotator  comportamiento propio.
