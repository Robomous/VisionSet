# Pidiendo no está enviando

Estado: **aceptado** ([#870*](https://github.com/Robomous/VisionSet/issues/870)). Implementado y en vigor.

Pidiendo una sugerencia y *posting uno a una ruta es preocupaciones separadas. El editor posee el
primer y sabe nada sobre el segundo, y cada respuesta llega en una forma a toda costa de
qué producido lo.

## Las dos mitades

Un *`SuggestionRequest` es qué está siendo pidió: de quién ventaja, cada acumulado punto positivo
y negativo en *placement orden, las clases de geometría este pide aceptará, y donde el
estand de ajustamientos. Un *`SuggestionExecutor` respuestas un.

```ts
interface SuggestionExecutor {
  suggest(request: SuggestionRequest, signal?: AbortSignal): Promise<SuggestionOut>;
}
```

La petición No lleva ninguna conexión *id. Aquella omisión es la totalidad  de la riña del tipo: dónde
una respuesta coge *routed es el negocio propio del ejecutor, fijado cuándo el ejecutor está construido, y la
cuestión que es pedido es la misma cuestión cualquier manera.

*`useServerSuggestionExecutor()` Regresos una función que toma una conexión aclarada *id y da
atrás un ejecutor *posting a *`/inference/suggest`. Un aclarado *id es uno aquellas imágenes
[puede ser enviado *through](../frontend/ui-core.md#agreeing-before-images-leave). Sin la
conexión utilizable allí es nada para aclarar, y la #panel asoma el bloqueador informado por
[*`usableConnection()`](../frontend/ui-core.md). Para un objetivo de navegador listo, el
*standalone el anfitrión suministra un ejecutor reculado por su local *runtime. Ambos uso la misma
 sesión de editor.

## Por qué el editor puede no sólo llamar la ruta

El editor posee una sesión de sugerencia: acumuló puntos, un serial estampado en cada pedir, y
la regla que una primera respuesta lenta poder no *overwrite un segundo un rápido. Ninguno de aquel es
transporte, pero antes de este *seam existido ninguno de él podría ser *reused tampoco. El pedir fue
directamente a una llamada cuyo ente requiere una conexión, así que una segunda clase de la respuesta sólo podría
llegar por *fabricating una conexión para satisfacer el tipo - qué
[una conexión no es un *browser](a-connection-is-not-a-browser.md) prohíbe - o por bifurcarse el
sitio de llamada a ramas que cada *re-implementar la disciplina de serial.

La disciplina de serial es la parte  que no tiene que ser duplicado.  Es la cosa única  estando
entre una respuesta lenta y la forma incorrecta que parece sobre el derecho un.

## Uno contesta forma

Cada ejecutor regresa *`SuggestionOut`: una remisión de modelo, una confianza, el propuso regiones
con su *unsimplified contornos, la tolerancia que estuvo aplicado, y qué parámetros tienen cualquier
efecto. El editor lee él a través de uno funciona, el cual cae una región cuya geometría  no
*parse más que perder la respuesta entera, y entrega el resultado al *headless *annotator.

Nada río abajo pide donde la respuesta provino. Aquello es lo que  marcas una segunda clase de
ejecutor un cambio a *lo que el *chooser ofertas* más que una segunda máquina estatal - y es por qué
la forma es una decisión más que una comodidad.

## Qué esto prohíbe

- Una sugerencia máquina estatal que existe una vez por amable de ejecutor;
- una forma de respuesta que varía por quién lo produjo, o una segunda conversión junto al existiendo
  un;
- leyendo hechos de transporte - una conexión, una ruta, un código de estado - dentro de la sesión;
- un ejecutor que informes una negativa como prosa de su propio más que rehusar con una causa el
  lector de negativa compartido puede interpretar;
- pulsando muy de este a [*`@visionset/annotator`](../frontend/annotator.md), el cual es
  *headless y posee ningún transporte en absoluto.
