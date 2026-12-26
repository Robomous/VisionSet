# @*visionset/Aplicación

[*`frontend/app/`](../../../../frontend/app/) Es la concha: rutas, diseño,
composición - y el coloca en el *workspace aquello sabe el dato del producto
llega encima HTTP de un servidor en un *URL. Es intencionadamente el envase más delgado
que podría poseer que, nunca el más grueso.

## Qué vidas aquí y en ninguna parte más

*`src/data/ossClient.ts` Es *`@visionset/ui-core`  *`VisionSetDataClient` puerto,
implementado con *`openapi-fetch` y un portador *token - el módulo único en el
repositorio que construye uno. *`src/data/OssSession.tsx` Es el *credential y
sesión máquina estatal encima lo: el cuatro-sonda estatal (*`checking`, *`session`,
*`token`, *`none`) aquello pide *`GET /session` una vez por monte, y el alcance
de/dato de autorización opaco que manos de máquina estatal a *`VisionSetDataProvider`.
*`src/shell/TokenGate.tsx` Es
la forma que parece cuándo el servidor no firmará el navegador en en su propio. Él y
Acceso > de Encuadres ("Uso un diferente *token") verifica un *pasted *token a través de un gancho,
*`src/shell/useTokenCheck.ts`; *`src/shell/useSettingsAccess.ts` traduce la sesión al
 *`access` portuario *`SettingsScreen` toma. El raíl tiene no *credential control.

El marco de banco de trabajo es la aplicación  es también: el raíl (*`src/shell/Rail.tsx` — el *workspace
destinos; las secciones de un proyecto son los tabuladores de su barra, dibujados por *`ui-core`), sus dos anchos (*`--spacing-rail` y
*`--spacing-rail-expanded` en *`src/styles.css`) y su colapsó/preferencia expandida
(*`src/shell/railState.ts`, leído una vez en un perezoso *initializer y escrito en *toggle); los tabuladoresdeproyecto abierto, cuya lista persiste a través de
*`src/shell/openProjects.ts` y cuyo estatal los controles de concha en *`ProjectTabs.tsx`
*`OpenProjectsProvider`; y la barra de estado, *`src/shell/StatusBar.tsx`, el cual sólo
lee *`ui-core`  consultas públicas y aguanta *`ui-core`  *`PageStatusOutlet`, la #hueco una
pantalla  *`PageStatus` escribe sus hechos propios a - así que una pantalla habla en la barra sin
saber la concha existe, y un anfitrión sin el *outlet sencillamente asoma ninguno de ellos. Un anfitrión montando *VisionSet  las pantallas trae su navegación
global propia, así que nada necesidades reutilizables para leer el *standalone concha  *chrome.

Ninguno de este es lógica de ámbito. *`@visionset/ui-core` Declara sólo la forma un anfitrión
tiene que satisfacer - *`VisionSetDataClient` y *`VisionSetDataProviderProps` - y nunca
cómo un *credential está obtenido o una sesión *probed; este envase es que la
una implementación de la forma en este repositorio.

La raíz de composición suministra un segundo *runtime la misma manera: *`VisionSetMediaRuntime`
(*`ui-core`  *`media/port.ts`) necesita un *materializer y un *`FrameSink`, y este envase
es el sitio único  tanto está alambrado junto. El *materializer es
*`MediabunnyVideoMaterializer` de *`@visionset/media/mediabunny`, utilizado *unmodified - un
anfitrión no coge su descodificador propio,  coge el  envase reutilizable. El *`FrameSink`
es este repositorio  propio: *`src/data/` construye uno reculado por el existiendo
*`VisionSetDataClient`, *posting materializó marcos como *multipart *chunks sobre el mismo
transporte *`ossClient.ts` ya habla, a *`VideoImportService`  sesión *endpoints.
Los anfitriones pueden reutilización el mismo *materializer y proporcionar un fregadero de marco que salida
de tiendas en su destino propio. Ve [*UI *core](ui-core.md) para el puerto.

El navegador-sistema de adquisición del modelo está compuesto aquí para la misma razón. El registro
público e inmutable manifiesta es dato de descubrimiento, **no una ancla de confianza**. La aplicación valida
su *schema y les cruza con una complexión-la admisión poseída cataloga aquello clava el modelo ID,
revisión, *graph contrato, fuente y autorizar *metadata, funciones de artefacto, cuentas de byte y *SHA-256
digiere. Entradas de registro la complexión no puede ejecutar no es ofrecido. Registro *metadata no puede
nombrar código, importaciones dinámicas, *preprocessing funciones, o rutas fuera de la base de
modelo pública configurada.

Una acción de Descarga explícita *fetches admitió artefactos. Cada descarga completa está comprobada para
su medida clavada y digerir antes de cualquier byte está escrito al *versioned *Cache Almacenamiento *namespace;
*unverified o los modelos parciales nunca son instalados. Tonos de almacenamiento incluyen la revisión de modelo y
el artefacto digieren, tan los espejos de contenido inmutable idéntico comparten una identidad sin confundir
revisiones diferentes. La activación lee la totalidad admitió puesta atrás y repite ambos controles. Una
entrada desaparecida o corrupta está sacada y deja el modelo inutilizable; la activación nunca gira
que fallo a una descarga de red.

El catalogar y el puerto de ejecución intencionadamente contesta cuestiones diferentes. Cataloga los estados
describen sabidos, descargando, instalados, activando, a punto, y falló modelos. *`listTargets()`
Continúa listar modelos únicos que puede contestar ahora. *Startup Inspecciona almacenamiento pero crea no *ONNX
*Runtime trabajador o sesión. Un *cached el modelo activa perezosamente cuándo el armado Sugiere la superficie necesita
el objetivo seleccionado; *runtime sesiones e imagen *embeddings queda memoria-único. El traslado primero
invalida y coloca que *runtime, entonces elimina sólo los
artefactos de modelo de la revisión admitida.

*Cache El almacenamiento es un navegador -capa de persistencia dirigida, no una garantía de permanencia. Si una descarga
verificada no puede ser escrita, la aplicación puede correr él para aquella sesión mientras declarando que no fue salvado
. Un admitido *cached el modelo puede ser verificado y activado cuándo registro y rutas de artefacto
son inutilizables, mientras inferencia de Servidor queda independiente del catalogar y fuente de
modelo público. Ningún trabajador de servicio, Pitón-navegador de lado *cache, o actualización de revisión automática participa
en este flujo.

## Qué una ruta hace

```mermaid
flowchart LR
    Url["a URL"] --> Route["routes.tsx\npicks a screen, reads params"]
    Route --> Screen["a ui-core screen"]
    Screen -->|onOpenBatch, onBack…| Route
    Route --> Nav["navigate() / setQuery()"]
    Nav --> Url
```

Una ruta está dejada para decidir *qué* pantalla *renders y *lo que sus parámetros son*,
y nada más: ningún *fetching, ninguna lógica de ámbito, ninguna interpretación de error. La
pantalla informa qué pasado a través de un *callback y la ruta deletrea el *URL.

Mantiene comportamiento de pantalla reutilizable en *`ui-core`. Otros anfitriones entonces pueden proporcionar su
encaminamiento propio y componer las mismas pantallas.

## Tres regiones, y la frontera entre ellos es el *credential

| Rutas | de región | Dentro del *token puerta? |
| --- | --- | --- |
| El producto | *`/`, *`/projects`, *`/projects/:projectId`, *`/models`, ... | Sí |
| el *annotator escaparate | *`/demo` | **no** |
| el sistema de diseño | *`/styleguide` | **no** |

La última dos necesidad ningún servidor y no *credential - el cuadro del escaparate es un
*`data:` *URI y el *styleguide es puro *CSS - tan poniéndoles detrás la puerta pediría
 un *token para mirar en una página que no puede utilizar uno. Es también qué deja el
navegador *suite carrera sin *backend en absoluto.

## Navegación estructural, nunca historia

Cada *sub-la vista nombra su padre en uno somete, *`PARENT` en
[*`routes.tsx`](../../../../frontend/app/src/routes.tsx). Un posterior *affordance alambrado a
*`navigate(-1)` significa una cosa diferente según cómo la página estuvo lograda -
 deja la aplicación en un tabulador fresco, y después de andar adelante a través de varios marcos
 anda atrás a través de ellos uno a la vez.

[*`frontend/app/e2e/navigation.spec.ts`](../../../../frontend/app/e2e/navigation.spec.ts)
Lo aguanta, y el método es la aserción : cada escenario *navigates **por *URL** y
signos en allí, así que la historia es vacía y sólo un padre estructural lo puede satisfacer.

## Qué carreras en un navegador

| *Suite | *Config | Qué  es para |
| --- | --- | --- |
| *`e2e/` | *`playwright.config.ts` | la aplicación y el *annotator contra un *stubbed *API |
| *`cycle/` | *`playwright.cycle.config.ts` | el ciclo entero contra un **servidor real y un real *kernel** |
| *`bench/` | *`playwright.bench.config.ts` | tiempo de marco, corrido a mano, nunca en un *default puerta |

El primeros dos son lo que  *`bash scripts/check.sh browser` carreras.  Existen porque
*jsdom informes cada elemento como 0×0, así que cualquier cosa aproximadamente diseño, un *`ResizeObserver`,
o un movimiento de foco real es una reclamación  sólo un navegador puede comprobar - una prueba de componente en
*jsdom afirmaría el valor roto como si  era el diseño .

Cada *worktree deriva su propio tres puertos de su ruta absoluta
([*`e2e-ports.ts`](../../../../frontend/app/e2e-ports.ts)), así que dos *checkouts puede correr
sus puertas al mismo tiempo.

## Narrado

[*`docs/content/ui.md`](../../ui.md) Portadas el comportamiento del cliente.
[*`docs/content/ui/navigation.md`](../../ui/navigation.md) Es el canónico *sitemap, y
 tiene que ser actualizado en el mismo cambio como cualquier ruta que movimientos.
