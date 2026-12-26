# Visual *baselines

Dieciocho imágenes de remisión, píxel comparado para píxel, producido en un envase de Linux
y en ninguna parte más — y continuó la máquina que les produjo, nunca en *git.

 Existen para coger lo que una aserción no puede ver: un *token resolviendo al color
incorrecto, una fuente que fallado para cargar, un icono que paró dibujar, un radio o un vacío
que movió. No reemplazan el conductistas *specs junto a ellos — aquellos navegación propia
quieta, foco, teclado, peticiones y desbordamiento, y un *screenshot es una manera pobre
de pedir cualquiera de aquellas cuestiones.

## Las imágenes

| Superficie | de imagen | Captada |
| --- | --- | --- |
| *`projects-desktop-light.png`, *`projects-desktop-dark.png` | la concha y la lista de proyecto: raíl, encabezamiento de página, mesa, *thumbnails | la ventana |
| *`settings-desktop-light.png`, *`settings-desktop-dark.png` | el grupo inferior del raíl con corriente de Encuadres, la columna de sección de la página y su carta de Aspecto, cuyos preestrenos de tema dibujan ambos temas en cualquier página | la ventana |
| *`settings-integrations-desktop-light.png`, *`settings-integrations-desktop-dark.png` | la sección de Integraciones: la #sello de grupo de la columna de sección, una placa de estado, *monospace hechos, una carta *footer y un enlace-botón | la pantalla de Encuadres |
| *`settings-project-desktop-light.png`, *`settings-project-desktop-dark.png` | los encuadres de un proyecto: la corriente de entrada del grupo de Proyecto, una entrada y un *textarea, un *footer de acciones de forma, y la carta de peligro | la pantalla de Encuadres |
| *`schema-desktop-dark.png` | el proyecto  *Schema sección: entradas, #sello, la clase *ledger | la pantalla de proyecto |
| *`schema-narrow-light.png` | igual en 420*px, donde la fila de acción envuelve | la pantalla de proyecto |
| *`models-desktop-light.png`, *`models-desktop-dark.png` | la mesa de Modelos: placas y texto técnico | la pantalla de Modelos |
| *`menu-open-light.png`, *`menu-open-dark.png` | la carta de fila de un lote, el *inverted superficie flotante | la carta |
| *`annotator-desktop-light.png`, *`annotator-desktop-dark.png` | la página de anotación en una imagen: barra superior, herramientas, fase, #panel | la ventana |
| *`scan-desktop-light.png`, *`scan-desktop-dark.png` | la página de anotación en un escáner: el *WebGL vista, sus puntos en la rampa de cada tema, un *cuboid, la fase | la ventana |

Por qué estas superficies y no la lista de ruta está discutida en la copa de *`e2e/visual.spec.ts`.
Cada imagen oscura excepto el escáner es añade *`.dark` después de las cargas de página; el escáner es pide
 un oscuro *`prefers-color-scheme` antes de que lo, así que el primer marco de la vista es ya oscuro
y la ruta de Sistema embarcada, no un dedo de clase, es qué está fotografiado.

## El entorno canónico

Un *screenshot compara dos *renderings, así que todo el *renderer lee está declarado
más que heredó. El *`visual` proyecto en *`playwright.config.ts` alfileres el
*locale, el *timezone y *`deviceScaleFactor`; el envase clava el navegador.

```
image              mcr.microsoft.com/playwright:v1.65.1-noble
os                 Ubuntu 24.04 LTS
node               v26.13.1 (the image's; it runs the runner and vite, not the renderer)
pnpm               12.10.1 (package.json's packageManager)
playwright         1.65.1
chromium           159.0.8154.6
deviceScaleFactor  1
locale             en-US
timezone           UTC
```

La etiqueta de la imagen es el *lockfile  *`@playwright/test` versión, y movimientos con él: *Playwright
residuos para correr en una imagen construida para otra emisión. Sus barcos de Nodo sin *corepack, así que
las órdenes instalan el *pnpm que *`packageManager` nombres en vez de #habilitante lo.

*Baselines No **es** generado en *macOS o Ventanas. Fuente *rasterisation difiere
entre sistemas operativos, y un *baseline captados encima uno y comparado en otros
informes que diferencia como regresión de producto.

## Dónde las imágenes viven

*`frontend/app/e2e/visual.spec.ts-snapshots/` Es *git-ignoró. La primera carrera en el
envase escribe el dieciocho *baselines allí; cada carrera más tardía compara en contra les.
Una comparación es por tanto una declaración sobre *este *checkout desde su *baselines estuvo
tomado*: les capta encima el fusionar-basar antes de empezar un cambio visual, entonces comparar
después de que lo, y el *diff es el cambio y nada más. El *`visual` el proyecto existe sólo
mientras *`VISIONSET_VISUAL` está puesto, así que CI  *`pnpm e2e` y un *bare *`playwright test` nunca
buscar las imágenes; las órdenes de envase abajo puestas lo.

## Corriendo la comparación

```bash
docker run --rm -e CI=true -e VISIONSET_VISUAL=1 \
  -v "$PWD:/repo" -w /repo \
  mcr.microsoft.com/playwright:v1.65.1-noble \
  bash -lc 'npm install -g pnpm@12.10.1 && pnpm install --frozen-lockfile \
    && pnpm --filter @visionset/annotator --filter @visionset/media --filter @visionset/browser-inference build \
    && pnpm --filter @visionset/ui-core build \
    && cd frontend/app && CI=1 pnpm exec playwright test --project=visual'
```

*`-e CI=true` Es qué deja *pnpm reemplazar un anfitrión-instalado *`node_modules` sin un
terminal de pedir encima, y el monte es *writable porque *Playwright escribe su informe
y *`test-results/` junto al *spec. El envase corre tan raíz, tan qué  escribe allí
(*`node_modules`, cada *`dist/`, el *snapshots) es la raíz es hasta que entregó atrás — para caso con
*`docker run --rm -v "$PWD:/repo" alpine:3 chown -R "$(id -u):$(id -g)" /repo`. Después el
anfitrión  *`node_modules` Linux de controles *binaries: corrido *`CI=true pnpm install --frozen-lockfile` y reconstruir las cuatro bibliotecas
antes de correr *vitest *natively otra vez.

El *`chromium` el proyecto ignora *`visual.spec.ts` y el *`visual` el proyecto es ausente
sin la variable, así que el normal *suite nunca compara las imágenes y esta orden
es la cosa única que hace.

## *Retaking Un *baseline

Sólo cuándo el cambio visual está pretendido. El mismo envase, con
*`--update-snapshots`, reescribe cada *baseline cuya superficie cambiada y deja el
byte de resto-idéntico:

```bash
docker run --rm -e CI=true -e VISIONSET_VISUAL=1 \
  -v "$PWD:/repo" -w /repo \
  mcr.microsoft.com/playwright:v1.65.1-noble \
  bash -lc 'npm install -g pnpm@12.10.1 && pnpm install --frozen-lockfile \
    && pnpm --filter @visionset/annotator --filter @visionset/media --filter @visionset/browser-inference build \
    && pnpm --filter @visionset/ui-core build \
    && cd frontend/app && CI=1 pnpm exec playwright test --project=visual --update-snapshots'
```

Entonces **cariz en las imágenes** y correr la comparación otra vez. Un *retaken *baseline que
nadie abrió es una regresión aquello ha sido escrito abajo como la verdad nueva; la
carrera  propio *`is re-generated` las líneas nombran las limas una reseña está debida encima.

*Snapshots Nunca es actualizado por una carrera de prueba normal.  hay no anfitrión-ruta nativa
para actualizarles.

## Cuándo una comparación falla

*Playwright Escribe *`expected`, *`actual` y *`diff` imágenes más un rastro bajo
*`frontend/app/test-results/`. Leído el *diff antes de coger una tolerancia:
*`maxDiffPixels` es *`0` a propósito, y la primera carrera era ya estable en este
entorno. Un umbral añadido antes del fallo está entendido es un umbral
que escondrijos la regresión próxima.

Las causas habituales, en el valor de orden que comprueba: una fuente que no había acabado
cargando, una animación captó *mid-juego, un *timestamp aquello cayó atrás dentro de la
ventanadeedad relativa, y un cambio de diseño genuino.

## Determinismo, y qué  descansa encima

El *fixtures en *`e2e/_visual.ts` respuesta cada petición la marca de superficies de la remisión,
así que nada logra un vivo *workspace. Los identificadores son *literals. *Timestamps Sentar en
2024, allende *`formatWhen`  un-semana ventana relativa, así que una "celda" Creada imprime una
cita fija en vez de una edad que cambios mientras  lo leíste. Las imágenes son una  *inlined
1×1 *PNG. El escáner es un punto  *buffer construido de pasos de entero, nunca un sorteo aleatorio,
y los sorteos de tela encima demanda, así que está captado una vez su cuenta de sorteo ha parado
emotivo. Su *WebGL2 es el software del Cromo de envase *renderer (*SwiftShader), el cual
CI  punto-nube *spec confía encima demasiado. Las fuentes están aguardadas antes de que captura.

El *suite está esperado para pasar tres carreras sin cambios consecutivas. Si él  no, el
*fixture no es determinista todavía y el *baseline no es el valor que tiene.
