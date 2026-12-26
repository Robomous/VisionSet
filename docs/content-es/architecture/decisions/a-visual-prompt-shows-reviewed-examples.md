# Unos espectáculos puntuales visuales revisaron ejemplos

Estado: **aceptado** ([#1755*](https://github.com/Robomous/VisionSet/issues/1755)). El *SDK la mitad está vigente
 : *`propose_from_examples`. Sin descanso, CLI o *MCP la superficie lo lleva todavía.

Una persona es revisó los ejemplos de una clase pueden pedir un modelo directamente: "encuentra más de estos". Aquello es una
cuestión diferente  de palabras, de un clic y de las clases un modelo estuvo entrenado encima, así que  es
una clase puntual  y una capacidad de su propio.

## La regla

- **El puntual es revisó regiones, por remisión.** Un *`RegionPrompt` lleva un *`RegionExemplar`
  por región de ejemplo: la clase  asoma, los bytes de imagen  estuvo dibujado encima, su caja, y el
  *`PositiveExampleRef` nombrando la anotación confirmada en su ocurrencia. El *exemplars provenir
  el banco de ejemplo de la clase ([remisiones, nunca *copies](a-class-example-bank-holds-references-never-copies.md)),
  *snapshotted así que la evidencia de cada entrada estands quietos. Nada un modelo dibujó y nadie confirmó
  es nunca un puntual.
- **Aguantó fuera.** Una ventaja nunca es apuntada con sus ejemplos propios. Una clase dejó sin el ejemplo en
  otra imagen está rechazado, no pedido con nada.
- **Una capacidad de su propio, admitido por #motor.** *`visual_prompt` Es un *`ModelCapability`. Una
  #motor declara él para un familiar sólo cuándo aquella familia lo contesta; nada infiere él de la arquitectura de un
  modelo.
- **Comprobado antes de cualquier modelo está pedido.** *`PROMPT_CAPABILITIES` En *`kernel/domain/prediction.py`
  dice cuál declaró las capacidades contestan cada clase puntual, y *`offers_answering` rechaza un amable
  la conexión no declara con *`UNSUPPORTED_PROMPT`, antes del trabajo, el banco o un corredor
  está leído. Un *schema-apuntó corrido o la propuesta que nombra *`visual_prompt` está rechazado la misma manera.
- **Propuestas, nunca escribe.** La respuesta es *`Proposal` valores bajo un origen cuyo *`prompt` es
  *`visual_prompt`. Aceptando es el existiendo *`ProposalService.accept`, así que una región aceptada es una
  #sello de modelo normal  con su *provenance, y no el estado nuevo existe.
- **Acotado.** Como máximo *`MAXIMUM_REGION_EXEMPLARS` (16) *exemplars por llamada, compartió equitativamente a través de
  las clases pidieron; el resto está contado.

## Ningún modelo embarcado está admitido todavía

Sólo el estand propio de la complexión-en (*`visionset/stub-segmenter` en revisión *`visual-prompt`) declara
*`visual_prompt`. La imagen del búho-carreras de detección guiada en el comisarió puntos de asistencia, pero en un control
contra imágenes reales él  no *reliably encontrar el *exemplar  objeto, así que el BÚHO declara
*`text_detect` sólo. Una familia está admitida para *`visual_prompt` una vez uno de sus puntos de asistencia ha sido
corrido contra las imágenes reales y sus respuestas comprobaron.

## Qué  gobierna fuera

Un puntual construido de *unreviewed #sello, una ventaja apuntada con sus ejemplos propios, un visuales puntuales
enviados a un modelo que nunca lo declaró, una capacidad inferida de una arquitectura, y un
visual-respuesta puntual que escribe al *dataset sin la aceptación de una persona.
