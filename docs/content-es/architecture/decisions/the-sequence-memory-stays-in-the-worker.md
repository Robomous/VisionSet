# Las estancias de memoria de la secuencia en el trabajador

Estado: **aceptado** ([#1744*](https://github.com/Robomous/VisionSet/issues/1744)). Implementado en
*`@visionset/browser-inference`; ningún *VisionSet la superficie lo ofrece todavía.

Un SAM 2.1 sesión de secuencia complexiones arriba de una memoria de cada objeto  sigue: un mapa de característica (1 *MiB) y un
puntero (1 *KiB) para cada marco todavía puede mirar atrás en. Aquellas vidas estatales en el trabajador de inferencia, nunca
es enviado a la página o aceptado de él, y pertenece al sesión que es abierto.

## Por qué  se queda

 Es el razonamiento  de [la imagen *embedding](the-image-embedding-stays-in-the-worker.md), con más para
perder. Hasta siete mapas de característica por objetar alimentar cada paso, y la página puede hacer nada con ellos.
Qué las necesidades de página es una máscara , así que una máscara es todas aquellas cruces .

*ONNX *Runtime Manos estos tensores atrás al trabajador como variedades normales, tan hoy el estado es en el
trabajador  propio *heap incluso cuándo el *graphs carrera en *WebGPU. Manteniéndolo encima el aparato sería un cambio
dentro del trabajador y no a esta decisión.

## Una sesión, no una mesa de ellos

Abriendo una sesión libera el anterior un, como preparando una imagen hace sin un *embedding presupuesto.
Varias sesiones  cada cual aguanta su memoria propia, para un *workflow nada aquí tiene, y compartiría
un serial *queue en todo caso. Un anfitrión que verdaderamente necesita dos puede empezar dos *runtimes.

Qué unos controles de sesión es acotados cualquier cosa la #periodo del clip: cualquier cosa ningún paso restante puede seleccionar está
liberado apenas aquello está sabido. El *backward el pase atiende a marcos el pase de delantero siguió, así que
aquellos próximo al marco sembrado está mantenido hasta el objeto ha girado ronda.

## La página conduce uno da un paso a la vez

Cada marco es una operación  con uno responde. La regla que
[una respuesta cuyo *id no es pendiente es *dropped](the-inference-worker-is-persistent.md) entonces cubre una
secuencia sin una clase nueva de mensaje, el progreso es el los responde, y una anulación nunca
esperas para un clip entero.

Aquella regla protege encaminamiento sólo. Una respuesta puede ser entregada correctamente a un corrido aquello estuvo reemplazado un momento
 más temprano, así que cada carrera es también acabada explícitamente, y comprueba que antes de que  entrega cualquier cosa encima.

## Qué esto prohíbe

- Regresando la memoria de una sesión a la página, o aceptando un de él;
- continuando una sesión después de un paso que fallado o estuvo anulado *partway, en vez de empezar encima;
- contestando para semillas nuevas con memoria el viejo unos produjeron;
- lucrativo un resultado de un corrido aquello ha sido *superseded, cerrado o anuló;
- manteniendo memoria que no el paso restante puede utilizar.

## Qué tendría que cambiar a *revisit lo

Un midió *workflow que cambios entre secuencias abiertas a menudo bastante para empezar encima para importar, con
un presupuesto para qué cada cual uno retiene.
