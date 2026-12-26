# Inferencia de navegador es anfitriona-inyectó

Estado: **aceptado** ([#870*](https://github.com/Robomous/VisionSet/issues/870)). Implementado y en vigor.

[*`@visionset/ui-core`](../frontend/ui-core.md) Declara un puerto estrecho para correr un modelo en
el navegador y lleva él a través de un Reaccionar proveedor. Nunca selecciona una implementación, nunca
importa uno, y obra sin cambios cuándo ningún suministro anfitrión un.

Esto es el tercer *seam de la misma clase, e intencionadamente la misma forma como el otro dos:
*`data/port.ts` para el cliente de dato, *`media/port.ts` para importación de vídeo del navegador, y
*`inference/browserPort.ts` para correr una sugerencia en este aparato.

## La ausencia es normal

*`useBrowserInferenceRuntime()` Respuestas *`null` cuándo ningún anfitrión suministró un *runtime, y nunca
echa. Aquello sigue la regla ya corriendo la navegación *callbacks y los medios de comunicación *runtime:
**un anfitrión que puede no honor un control pasa nada y coge ningún control, más que un muerto
un.** Una complexión sin navegador *runtime *renders ningún objetivo local, la misma manera una pantalla sin
*`onOpenProject` *renders ningún enlace.

*`useApiClient()` Echa encima ausencia porque cada pantalla en el envase asume un cliente de dato
existe -  hay no ruta legítima sin uno. Un navegador *runtime tiene no tal visita
incondicional.  Falta siempre que el anfitrión no lo ofrece, el cual es un esperado estatal y no un
bug de composición, tan  hay uno *nullable gancho y ningún segunda variante de afirmar junto a él.

## Por qué las estancias portuarias angostan

Los nombres portuarios dos cosas: qué objetivos pueden contestar ahora mismo, y cómo para pedir uno de ellos.
No nombra ninguna ejecución *backend, ningún formato de modelo, ninguna fuente de artefacto y ningún mecanismo de adquisición.

Aquellos pertenecen a cualquier envase lo implementa. Un portuario aquello les mencionó pondría el vocabulario de una
implementación al reutilizable *UI  tipo público, el cual es cómo un *seam las parones que son
un *seam: la implementación próxima tiene que tampoco adoptar el las suposiciones de primer un o romper el
contrato.

Es también un *contrato* de ejecución más que un catalogar. "Qué objetivos pueden contestar ahora mismo"
y "qué podría este navegador obtiene" es cuestiones diferentes, pedidos sobre cosas diferentes, y
una lista aquello tuvo que contestar ambos harían cada elemento lleva un *readiness estatal - cuál es el
medio-estado listo las primeras reglas de párrafo fuera.

## Creciéndolo más tarde es deliberado

La interfaz está publicada. **Añadiendo un miembro requerido a él es un cambio de ruptura**: un anfitrión
aquello implementa hoy  dos miembros ya no satisface el tipo más ancho, y su complexión falla.
Nada aquí promete *otherwise, y un colaborador quién lee "estrecho" como "libre de ensanchar" tiene
leído lo mal.

Estrecho está escogido porque un contrato pequeño es barato de ser incorrecto aproximadamente, no porque el crecimiento es
libre. Cuándo  tiene que crecer, la compatibilidad está preservada a propósito - un miembro opcional, una
interfaz de compañero un anfitrión también puede implementar, un explícitamente *versioned interfaz junto a este
un, otro puerto estrecho cuándo la capacidad nueva es una cuestión diferente  más que un más grande
un, o una revisión anunciada del público *API cuándo ninguno de aquellos es sincero. Un puerto no puede ser
angostado en absoluto una vez publicado, el cual es el otro medio de la misma razón para empezar pequeña.

## Qué esto prohíbe

- *`@visionset/ui-core` Importando un modelo *runtime, una ejecución *backend, o cualquier adaptador
  concreto;
- resolviendo o descubriendo una implementación dentro de *`@visionset/ui-core`;
- un *default la implementación embarcada detrás de una bandera, el cual es igual *coupling con un cambio encima
  lo;
- tratando un desaparecido *runtime como un estado de error, un aviso, o cualquier cosa un usuario ve;
- ejecución-*backend o artefacto-vocabulario de fuente que parece en los tipos del puerto;
- añadiendo un miembro requerido a la interfaz publicada y llamándolo *backward-compatible.

## Dónde  vive

```text
frontend/ui-core/src/inference/browserPort.ts                     the port
frontend/ui-core/src/inference/VisionSetBrowserInferenceProvider.tsx   provider + nullable hook
```

Un anfitrión que inferencia de navegador de las ofertas compone el *runtime en la frontera anfitriona. Un anfitrión aquello no
ofrece  suministra nada, y aquello es el caso normal . *`frontend/app/src/data/OssSession.tsx`
Es donde el anfitrión propio de este repositorio compone su inyectó capacidades - el cliente de dato y los
medios de comunicación *runtime - y así que es donde un navegador *runtime sería compuesto por un anfitrión aquello tuvo uno.
