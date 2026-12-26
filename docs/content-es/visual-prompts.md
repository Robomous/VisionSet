# Visual apunta y frases

Dos maneras de decir un modelo qué para buscar allende el nombre de una clase: espectáculo  revisó ejemplos de
la clase, o pedir la clase bajo palabras de vuestro propios. Ambas respuesta con propuestas, y tampoco
escribe cualquier cosa hasta una persona acepta qué  propuso. La decisión es
[unos espectáculos puntuales visuales revisaron *examples](architecture/decisions/a-visual-prompt-shows-reviewed-examples.md).

## Pidiendo con revisó ejemplos

*`propose_from_examples` (*SDK Sólo; sin descanso, CLI o *MCP la superficie lo lleva todavía) pide una conexión
aproximadamente una ventaja de un trabajo abierto, apuntado por las entradas positivas de cada clase nombrada es
[ejemplo *bank](annotations.md#class-example-banks) en el lote está clavado *schema versión:

```python
from visionset.inference import propose_from_examples

proposed = propose_from_examples(
    workspace,
    job_id=job_id,
    asset_id=asset_id,
    connection_id=connection_id,
    label_classes=("car",),
    minimum_confidence=0.3,
)
```

Cada positivo acaece uno *exemplar: la imagen  estuvo dibujado encima, su *bounding caja, y la
remisión a la anotación confirmada  provino. *Exemplars Está tomado en orden de banco, como máximo 16
en todo, cada clase que toma un incluso acción. La respuesta lleva:

| El campo | Significa |
| --- | --- |
| *`proposals` | Regiones bajo una clase pedida, en una forma la clase admite. *`confidence` Es el marcador propio del modelo, no calibrado |
| *`origin` | Qué  estuvieron hechos en contra; *`prompt` es *`visual_prompt`. Lo pasa para aceptar |
| *`exemplars` | Las entradas de banco el modelo estuvo asomado |
| *`bank_revisions` | la revisión de banco de Cada clase, como leído |
| *`entries_held_out` | *Positives en la ventaja él, nunca asomado |
| *`entries_without_region` | *Positives sin píxeles para asomar, como una etiqueta o una 3D forma |
| *`entries_unused` | *Positives pasado la acción de su clase del 16 *exemplars |
| *`already_labeled` | *Ids de las propuestas que [reafirma una #sello ya en el *asset](batches.md#proposing-before-writing) |
| *`regions_discarded`, *`regions_out_of_bounds` | las respuestas cayeron: un *unasked #sello o forma, o de la imagen |

Aceptar una selección con *`ProposalService.accept`, exactamente como cualquier propuesta: una región aceptada es
una #sello de modelo normal  que récords *`visual_prompt` como su clase puntual.

### Qué modelos toman un visuales puntuales

Una conexión toma un cuándo su modelo declara el *`visual_prompt` capacidad. Ningún modelo estos
barcos de distribución lo declara todavía: sólo el estand-en (*`visionset/stub-segmenter` en revisión
*`visual-prompt`) , contestando cada *exemplar con su caja propia así que la ruta puede ser ejercitada. Una
familia de modelo está admitida una vez un punto de asistencia de él ha sido corrido contra las imágenes reales y sus respuestas
comprobaron; la imagen del BÚHO-la detección guiada no ha cumplido que barra, así que el BÚHO toma *`text_detect` sólo.

Una #motor que sirve un visual-el modelo puntual recibe un *`RegionPrompt`: *`exemplars`, cada cual con
*`label`, *`reference`, *`content`, *`media_type` y *`box` tan *`(x, y, width, height)` en los píxeles de
aquella imagen.  Contesta regiones bajo un *exemplar  *`label`.

### Cuándo  rechaza

Cada negativa abajo viene antes de un modelo está cargado.

| Código | Cuando |
| --- | --- |
| *`UNSUPPORTED_PROMPT` | el modelo de La conexión no declara *`visual_prompt`; ninguna clase o más de 16 está nombrado; o el banco de una clase nombrada aguanta no positivo con una región en otra imagen |
| *`LABEL_CLASS_NOT_IN_SCHEMA` | Una clase nombrada no es en el clavado *schema versión |
| *`GEOMETRY_NOT_PRODUCED` | Una clase nombrada no admite ninguna forma las respuestas de modelo en |
| *`EXAMPLE_BANK_STALE` | Una entrada de banco estuvo editada, eliminado, retirado o contradijo desde entonces  estuvo amontonado |
| *`ASSET_NOT_IN_JOB`, *`BATCH_NOT_IN_ANNOTATION`, *`JOB_FINISHED` | La ventaja o el trabajo no pueden tomar #sello de modelo |

## Frases *mapped a clases

Un *`text_detect` la propuesta pide cada clase bajo su nombre propio a no ser que  lo das una frase:

```bash
visionset inference propose JOB ASSET words --phrase automobile=car --phrase "pickup truck=car"
```

*`phrases` En *`POST /jobs/{job_id}/assets/{asset_id}/proposals` y en *`propose_annotations` tomar
el mismo mapeo como *`{"automobile": "car"}`. Varias frases pueden pedir una clase; una clase con
ninguna está pedida bajo su nombre propio. Cada propuesta  *`label` es la frase  estuvo encontrado debajo, y
su *`label_class` la clase los nombres de frase.

El mapeo está comprobado contra el clavó *schema antes de unas cargas de modelo:

| Código | Cuando |
| --- | --- |
| *`LABEL_CLASS_NOT_IN_SCHEMA` | Una frase nombra una clase el clavado *schema no declara |
| *`GEOMETRY_NOT_PRODUCED` | Una frase nombra una clase la carrera no pide, porque  admite ninguno de las formas del modelo |
| *`UNSUPPORTED_PROMPT` | Una frase es espacio ; dos frases, o una frase y el nombre de una clase, leído igual y nombrar clases diferentes; la carrera no es pedida con *`text_detect`; o las frases están dadas con *`segmenter`, *`pose` o una tubería |

Las frases son comparó desnudado y caso-*insensitively, como las respuestas están emparejadas. Un *pre-etiquetar corrido pide
cada clase bajo su nombre propio; las frases son para propuestas sólo.

### El origen graba las frases

La propuesta  *`origin` lleva *`phrases`: cada frase el modelo estuvo pedido, desnudado, a la
clase  pide, con cada clase dada ninguna frase bajo su nombre propio. *`--phrase automobile=car`
Sobre las clases *`car` y *`person` récords *`{"automobile": "car", "person": "person"}`. Una petición
sin frases graba *`null`, y su propuesta *ids es los siempre tuvo.

Las frases son parte  de cada propuesta  *id: el mismo mapeo, en cualquier orden o deletreado con
espacios circundantes diferentes, da el mismo *ids, y otro mapeo da otro *ids. Aceptando
encima RESTO, el CLI o *MCP envía el origen atrás con su *`phrases`; un origen cuyo *`phrases` estuvo
cambiado, caído o *emptied es *`PROPOSAL_MISMATCH`, como es uno grabando frases bajo un puntuales
otro que *`text_detect` o con fases de tubería. Una #sello aceptada graba la clase puntual, no
las frases, como [cualquier modelo *label](annotations.md#provenance-is-the-models-own-rule-not-the-services)
hace; su *id es la propuesta es, derivado de ellos.
