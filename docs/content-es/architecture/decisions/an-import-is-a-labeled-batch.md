# Una importación es un *labeled lote

Estado: **aceptado** ([#411*](https://github.com/Robomous/VisionSet/issues/411)). Implementado y en vigor.

Un importado *dataset introduce un proyecto a través del mismo *lifecycle como cualquier otra obra: sus #sello
existen antes del lote está aprobado, y el lote está aprobado, no *bypassed. no hay ninguna
importación-ruta única al tronco.

## La regla

Una importación crea ventajas, un *schema versión, anotaciones y un lote, en aquel orden, y entonces
aprueba el lote. Las anotaciones están escritas con *`provenance="import"` y *`job_id=NULL`,
estampados con el *schema versión la importación publicó. *`BatchService.approve` Ya siembra una
ventaja que lleva #sello como *`annotated`, así que el importó las ventajas llegan en el estatales una persona
 *otherwise ha producido por marcaje les.

Las parones de importación allí. No completa el lote y él no lo promueve. Una persona
revisa las #sello y les promueve a través del flujo normal, porque una #sello de exterior es
tercer-verdad de fiesta y el *`import` *provenance existe de modo que se queda visible.

El *`Importer` el puerto cede un *`ImportedDataset`: las clases, las imágenes  refiere a por pariente
de ruta a la fuente, las #sello *keyed por aquella ruta, y un informe de todo no podría
representar. Nunca cede *`Annotation` filas, porque un *importer no puede saber un *`asset_id`
antes de las ventajas existen.

**Enmendado para [#1168*](https://github.com/Robomous/VisionSet/issues/1168) encima 2026-11-27.** Un
*TensorFlow Detección de Objeto *TFRecord controles sus cuadros dentro de sus récords, no junto a ellos, así que
una ruta de imagen no puede nombrar ninguna lima en absoluto. Un *importer también puede satisfacer el opcional
[*`OpensPictures`](../../../../src/visionset/kernel/ports/importer.py) puerto: *`open(src, path)`
respuestas una corriente del cuadro en una ruta la fuente no aguanta ninguna lima para. *`ImportService` Lo pide
sólo para tal ruta, en inspeccionar y en cometer igualmente, y un *`OSError` de  es el *`image` pérdida
una lima desaparecida es. El *importer todavía toca no *workspace, y nada está escrito a la
fuente. Un *importer sin *`open` *behaves exactamente tan antes.

## La fidelidad está computada por *dataset

Si una importación es disipada depende en la lima a mano, no en el formato: una COCO lima con
regiones de multitud, *multi-polígonos de parte o *keypoints filas (de quién cajas no son mantenidas) pierde algo, uno
con cajas, polígonos y *RLE máscaras  no. Así que el informe de pérdida está computado
del contenido, y una importación que caería una clase, una geometría o una #sello está rechazada
a no ser que la visita pasa consentimiento explícito. Un *`inspect` el paso regresa el mismo informe sin
escritura cualquier cosa. Nada está caído silenciosamente.

Estos espejos *`LossyExportNotConsented`, con una diferencia: un exportador declara *`lossy` una vez
porque su formato de objetivo está fijado, y un *importer puede no, porque su fuente varía.

## Qué esto prohíbe

- Un servicio o ruta que escribe anotaciones a un lote que es ya *`in_annotation` o
  *`completed`, o al tronco, a *skip reseña;
- un *synthesized el trabajo o la ronda que están en para un marcaje pasa nadie corrió;
- un *importer que charlas a la base de datos, el *blob tienda o un servicio -  lee un directorio
  y regresa un valor;
- una gota silenciosa de cualquier cosa el *kernel no puede representar, y un por-formato *`lossy` bandera en un
  *importer;
- coche-ascenso de una importación;
- *re-*sync. Una importación es un-disparó; una segunda carrera de la misma fuente añade nada nuevo porque
  *ingest *deduplicates por contentar *hash.

## Qué iría incorrecto sin él

Un directo-a-el tronco escribe sería la primera ruta de código que afiliación de movimientos sin un lote,
y cada invariante en el lote y trabajo las máquinas estatales necesitarían un "a no ser que cláusula"
importada. Un *synthesized el trabajo pondría una ronda en la historia que nadie corrió. Un por-bandera de formato
diría un usuario una COCO importación es derecho seguro  hasta la lima que no es.

Ve [*Batches](../../batches.md) y [*Datasets](../../datasets.md) para el *lifecycle esto monta encima.
