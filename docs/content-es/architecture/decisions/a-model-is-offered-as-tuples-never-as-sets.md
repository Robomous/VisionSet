# Un modelo está ofrecido como *tuples, nunca tan conjuntos

Un punto de asistencia contesta una *lista de cuestiones*, y cada cuestión es una  indivisible *tuple. Si una
petición es compatible está decidido por uno *kernel relación sobre aquellos *tuples, y cada lista una
persona o un agente ve es una proyección de él.

## El problema esto resuelve

*`ServedFamily(capability, produces)` Declara uno clase puntual y uno puesto de formas. Aquello es
correcto mientras unas respuestas familiares una cuestión.  Para ser corrige el día un punto de asistencia contesta
dos con salidas disjuntas - cajas para una lista de clase cerrada, máscaras para un punto - porque la manera
única de decir tan con dos campos independientes es *`capability ∈ {a, b}` y *`produces ⊇ {bbox, mask}`,
el cual también *permite* "el punto puntual, cajas" y "lista de clase, máscaras". Un consumidor que filtra en los
dos conjuntos entonces ofrece un modelo para una tarea  puede no , y la negativa llega un clic tarde.

La misma forma de equivocación es ya grabado una vez, en
[dónde unas carreras de modelo no es donde  vino *from](where-a-model-runs-is-not-where-it-came-from.md):
dos campos, una cuestión, una inferencia nadie declaró.

## La regla

**La unidad de *declaration es el *`ServedCapability` *tuple. Los conjuntos nunca cruzan *tuple fronteras.**

```text
ServedCapability = (task, prompt, produces, modality)
```

| Significado | de | Vocabulario axial |
| --- | --- | --- |
| *`task` | *`Task` (existiendo, abierto) | Qué la respuesta es para: *`detect`, *`segment`, *`classify`, *`pose`, *`obb`, *`semantic`. *`depth` Está declarado sólo como *raster oferta sin forma, y ofreció sólo para un punto de asistencia admitió tan métrico ([#1714*](a-depth-map-is-a-per-asset-raster-not-an-annotation.md#inference-admission-decided-in-1714)). |
| *`prompt` | *`ModelCapability` (Existiendo, abierto) ensanchó por las clases puntuales el contrato de petición obtiene | Lo que la petición lleva: *`point_suggest` (puntos), *`text_detect` (frases), y tan tierra de consumidores, una lista de clase cerrada o nada. |
| *`produces` | *`GeometryType` | Las formas este *tuple respuestas en. Pertenece al *tuple, nunca a la familia. |
| *`modality` | *`image` Hoy | clase de Entrada. *`sequence` Y calibró las entradas son nombró vacíos (abajo), no declaró valores. |

Una familia lleva *`offers: tuple[ServedCapability, ...]`. Dos *tuples de uno familiar puede compartir un
puntual y diferir en *`produces`, o compartir *`produces` y diferir en puntual; nada más es nunca
combinó. Validez de uno *tuple es un *kernel mesa - un *`detect` *tuple productos *`bbox` sólo,
*`segment` productos *`polygon`/*`mask`, *`obb` productos *`obb`, *`pose` productos *`keypoints`,
*`classify` productos *`classification_tag` - así que un *tuple que nombres una tarea y una geometría que no pertenece
 junto no puede ser construido.

### Dos capas más lejanas, nunca fusionados al *tuple

1. **Estrechamiento de punto de asistencia - *deferred.** Una familia declara lo que una *arquitectura* puede contestar. Un
   exacto *`(model_id, revision)` puede contestar menos cuestiones - una jefa de detección afinada sin
   su descodificador de máscara - y un punto de asistencia angostaría por nombrar un subconjunto de su familia  *tuples,
   nunca añadiendo un. Nada angosta hoy, porque ningún servidor-fuente de lado existe: el sólo
   manifestar que las listas verificaron *tuples es el navegador es, y el navegador deriva sus ofertas de
   él directamente. El estrechamiento está añadido cuándo un servidor-el lado manifiesta existe para ser su fuente; hasta entonces
    cada conexión está ofrecida su familia   *tuples. Abierto, no resuelto aquí: 27 por-revisión
   *backend manifiesta (*`src/visionset/inference/checkpoint_manifests/*.json`) ahora llevar *`offers`,
   *`runtimes` y *`constraints` que la ruta de compatibilidad  no leída, y el *`sam` y
   *`sam2.1` manifiesta verifica sólo *`(segment, point_suggest)` mientras sus familias declaran más.
   Si angostando tener que ahora leído les es un *maintainer decisión.
2. **Todo más es un veredicto separado compuesto junto a la relación, no interior él:**

| Estancias | de | Dueño de la cuestión donde |
| --- | --- | --- |
| Es esto *tuple una cuestión válida para este punto de asistencia? | *`compatibility` (*kernel) | *`kernel/domain/compatibility.py` |
| Mayo este punto de asistencia es carrera / ofrecida  (licencia, *provenance)? | *`admission` (*kernel) | *`kernel/domain/admission.py` |
| Hace esta máquina tiene el *runtime y aparato? | *`RuntimeDecision` (Existe) | *`inference/runtime.py`, *untouched |
| Es los pesos aquí e intactos? | *`WeightsAvailability` (Existe) | *`inference/availability.py`, *untouched |

La relación es *`compatible_offers(family, question)` sobre las ofertas de una familia. *Runtime, los pesos
y la admisión están contestados por los dueños encima, y cada superficie les compone junto al emparejando
*tuples; ninguno del cuatro está derivado de otro. Un informe solo *bundling todo cuatro estuvo propuesto
aquí más temprano y está retirado: nada lo consumió, y  está presentado el primer tiempo  un consumidor
necesita las cuatro respuestas como uno valora.

## La relación, dibujado

```mermaid
flowchart LR
    F["Provider family<br/>offers: (task, prompt, produces, modality)*"] --> R["compatible_offers(family, question)"]
    R --> P["Plan / run (kernel refuses first)"]
    R --> L["Task-filtered lists: Models page, batch, annotator"]
    R --> X["SDK, REST, CLI, MCP, plugin skills"]
    A["Admission"] -.->|read beside| X
    RT["RuntimeDecision"] -.->|read beside| X
    W["WeightsAvailability"] -.->|read beside| X
```

## Qué el código declara hoy

Auditoría de *`main` en el tiempo de escribir. Cada fila es una  *declaration; ninguno es un *tuple todavía.

| Familia | de proveedor (*`model_type`) | Apunta (*`ModelCapability`) | *`produces` | Notas |
| --- | --- | --- | --- | --- |
| *`sam` | *`sam`, *`sam2`, *`sam2_video`, *`sam3_video` | *`point_suggest` | capacidad de | formas de la segmentación inferida del nombre familiar |
| *`grounding-dino` | *`grounding-dino`, *`mm-grounding-dino` | *`text_detect` | *`bbox` | *`mm-grounding-dino` resuelve, nada comisarió |
| *`http` | *`point_suggest`, *`text_detect` | negociado por *endpoint | capacidad | sola negociada por *endpoint hoy |
| *`stub` | *`visionset_stub` | *`point_suggest` | *`polygon`, *`bbox` | el *declaration que mezclas dos tareas, y el caso el navegador de |
| particiones del adaptador | *EfficientSAM-*Ti | *`point_suggest` | máscara | una entrada, admisión pendiente (licencia de pesos, entrenando el dato y la redistribución desconocidos); declarado en el mismo vocabulario |

Cada fila de existir adapta a exactamente uno puntual y una partición de tarea de su *`produces`; ninguno obtiene
o pierde una cuestión. Una consecuencia vale leer dos veces: *`sam`, la colilla y ambos *`http`
familiasdecapacidad sola contestan un punto con *`{polygon, bbox}`, así que cada cual lleva un punto-apuntado
*`detect` oferta - la caja alrededor del *clicked máscara - junto a su *`segment` oferta, y parece en un
*`detect` lista de tarea para un punto puntual.

## Identidad

Un punto de asistencia mantiene **una identidad**: *`(model_id, model_revision)`, el par una conexión y un
manifestar ya llevar. Un *multi-punto de asistencia de tarea es *una* conexión  y *una* descarga, y
parece en cada tarea lista su *tuples partido. Una tarea-concreto cataloga es
*`{c for c in checkpoints if compatible_offers(c.family, CompatibilityQuestion(task=task))}`, computado, nunca
almacenado, así que un modelo no puede ser listado en una tarea nunca fue declarado para.

## Legado *declarations y la versión de contrato

*`ServedFamily(capability=..., produces=...)` Las estancias válidas indefinidamente y está adaptado, no
emigrado: la construcción lo normaliza a *`offers`, *partitioning *`produces` por la mesa de tarea, tan
*`{polygon, mask}` acaece uno *`segment` *tuple y un mixto *`{bbox, polygon}` acaece uno *`detect`
y uno *`segment` *tuple bajo el mismo puntual. *Partitioning Es *lossless para cada forma algunas respuestas
de tarea en - cada forma el legado *declaration dejado está dejado, ninguno está añadido. *`polyline`,
*`cuboid_3d` y *`polyline_3d` tener ninguna tarea, y un legado *declaration nombrando un está rechazado más que
 *partitioned; descubrimiento *skips un *plugin cuyo *declaration está rechazado, con la razón.

 Hay **ningún golpe de versión de contrato de proveedor y no atributo requerido nuevo.** El cambio es
aditivo a *`Provider.families`, la entrada-grupo de punto es sin cambios, y el existiendo *`visionset`
alfiler de requisito queda el mecanismo de compatibilidad para *plugins. Una constante de versión sin
consumidora es especulación; uno está presentado el primer tiempo  unas necesidades de proveedor para ser rechazados para
ser demasiado viejos, con aquella negativa como su consumidor.

Un *plugin construido para negociación de HTTP que respuestas con el legado solo-capacidad *payload mantiene
obrar: la respuesta de negociación es *parsed al mismo *`offers` por el mismo adaptador. Un *payload
nombrando una tarea desconocida, puntual, o un emparejamiento/de geometría de la tarea fuera de la mesa **falla cerrado** -
la familia no es ofrecida, con una razón escrita, y nada está adivinado.

Un *endpoint aquello declara varias ofertas está grabada la manera  una capacidad sola siempre era - en
la conexión  *`model_family`, como lo que el *endpoint que utiliza declarado una ortografía canónica de
sus ofertas que el *`http` la #motor lee atrás. Ninguna columna está añadida y ninguna fila emigra; las ofertas son
todavía derivadas de aquel *declaration en cada leídos y nunca almacenados como segundo hecho. Los clientes
leen *`offers` ahora y emparejar una cuestión en contra uno ofrece a la vez. El *`http` la #motor todavía
comparte uno apunta a través de un *endpoint  ofertas, hasta un cliente maneja un *endpoint aquello contesta
muchos apunta correctamente; el *`capabilities` y *`produces` las listas publicaron junto a las ofertas
son uniones , exactos para uno puntual y un emparejamiento falso a través de dos, así que ningún cliente les lee para
decidir cualquier cosa. Las familias propias de una #motor no son limitado de este modo.

## Admisión y artefactos

*`admission` Y el manifestar es *kernel valores; el artefacto manifiesta está leído a través del existiendo
*Hugging Cara *cache y el navegador *`admissionCatalog`.  Hay ningún segundo registro y ningún segundo
*cache.

- *`AdmissionState`: *`admitted`, *`pending`, *`denied`, *`unreviewed`. Sólo *`admitted` puede parecer en
  una **ofrenda comisariada**. *`unreviewed` Es lo que una conexión de existir o un escrito-en modelo *id
  tiene:  mantiene correr (las conexiones nunca son destruidas o silenciosamente inutilizados) y es *flagged,
  el cual es la diferencia  entre *comisariar* un modelo y **permitting* uno.
- Los veredictos están grabados por punto de asistencia, por revisión, nunca por familiar, con evidencia separada para
  licencia de implementación, licencia de peso, base-plazos de modelo, formación-plazos de datos, *runtime
  licencias de dependencia, redistribución, *provenance e integridad. Desconocido es *`pending`; nunca es
  leído como admitió.
- Un manifestar alfileres un llenos cometer *SHA, lista cada lima con su digerir, y lista el *tuples y
  *runtimes lo ha sido *verificado* para. Una vez un servidor-el lado manifiesta existe, un *tuple no lista
   no es ofrecido para aquel punto de asistencia (el *deferred estrechamiento encima). Un *`.onnx` el artefacto además lleva *graph
  descripciones/de salida de la entrada, *opset, *dtype, proveedores de ejecución y conversión *provenance.
- Un *stale, *mismatched o restringido manifiesta no puede ser comisariado; esto está comprobado por una prueba sobre
  cada entrada, así que una entrada nueva no puede aterrizar sin un veredicto.
- *Enmendó 2026-12-03.* Un servidor comisariado-punto de asistencia de lado es manifiesta es lo que su plan de descarga,
  medida, off-line *readiness, control de integridad y cargar leído, y una entrada admitida tiene que tener uno.
  El *runtime-eje de dependencia cubre las bibliotecas que ejecuta un punto de asistencia; *permissive licencias
  (apache-2.0, *MIT, *MIT-*CMU, *BSD variantes, *CC0-1.0 y equivalentes) necesita no por-decisión
  de dependencia, y *NVIDIA  *CUDA las ruedas están admitidas debajo una excepción de categoría que becas ninguna
  redistribución. Detalles: [modelo *admission](../backend/model-admission.md).
- *Enmendó 2026-12-03.* La admisión está juzgada en la licencia de los pesos como su editor
  les libera en el repositorio oficial. Un *permissive licencia los estados de editor allí para los
  pesos resuelve tercer-fiesta *pre-entrenando y formación-los datos denomina aquello dice nada aproximadamente entrenó
  modelos (*ImageNet, *Objects365, *Flickr30k, *SA-1*B y el gustar): aquellos elementos son *permitted, cada
  nota nombra el apellido como no-bloqueador *caveat, y la página de admisión lista cada un. El dato
  denomina aquello habla de entrenó modelos bloque quieto. En esta regla SAM 2.1, *SlimSAM y ambos
  *Grounding DINO puntos de asistencia está admitido.

## Orquestación y superficies

- Un **plan describe ejecución exactamente.** *`PreLabelPlan` Y un plandepropuesta de ventaja sola nuevo está
  construido del mismo resuelto ofrece los usos de carrera, así que el plan no puede prometer lo que los residuos
  de carrera. Un *unsupported tarea, puntual o la geometría falla **antes de un modelo es cargado y antes de
  cualquier escribir**, y *runtime y negativas de aparato están criadas antes de cualquier complexión. La admisión no es una
  negativa para una conexión que ya existe.
- Una **propuesta no es una anotación.** Las predicciones son valores efímeros  hasta una persona o un agente
  acepta seleccionados unos; la aceptación es una  atómico escribir en el *schema versión el lote está clavado
  a, *`provenance=model`, con remisión de modelo, confianza y el puntual grabó. Una #sello
  revisada nunca es reemplazó; aquellas estancias de regla donde  es
  (*`dataset-lifecycle-safety`), y la ruta nueva introduce el mismo *`enter_unreviewed` puerta.
- El existiendo *`point_suggest` y *`text_detect` *endpoints y el *pre-flujos de #sello mantienen su
  petición y formas de respuesta. Tarea nueva-los campos conscientes son opcionales y *default al comportamiento
  que ya existe.
- *SDK, RESTO, CLI y *MCP llamada los mismos servicios de aplicación y la misma relación. Estado de HTTP,
  código de salida y herramienta-forma de resultado es el único legítimo por-diferencias de superficie. Inferencia
  de navegador logra la relación a través del anfitrión-puerto inyectado;  declara *tuples para su
  admitió modelos en el mismo vocabulario y está proyectado por la misma función.

### Enmendado (#1491): qué embarcado, y donde  difiere

- **Una resolución, no uno informa.** Plan y correr ambas llamada *`resolve_offers` sobre el familiar
  *`ProviderPool.served` resuelve - nunca construido - y *`plan_for` deriva el plan de él. La
  ruta de plan, el trabajo *handler, *`propose` y cada CLI y *MCP la lancha logra que par, así que un plan
  y el corrido con la misma selección pide bajo la misma clase puntual, tareas y por-formas de clase.
  *Runtime Y negativas de aparato están criadas allí también, antes de cualquier complexión: *`ProviderPool.served`
  resuelve la conexión a través de la #motor  propio *`require()` y *`admit()`. Qué una carrera no
  consulta es el veredicto de admisión, por diseño: la admisión decide que qué puede ser comisariado
  y ofrecido, y no es una negativa para una conexión una persona ya ha puesto arriba. Tarea, puntual,
  geometría, trabajo, ventaja, *schema y por-selección de clase es todo  rechazado antes de un corredor está construido.
- **Dos clases más puntuales.** *`class_list` (Nombres de lista de clase cerrada propia del modelo) y
  *`unprompted` (nada pidió; las respuestas de modelo sobre la imagen entera) une *`text_detect` como las
  clases un *schema puede ser girado a. *`point_suggest` Estancias un un-el clic puntual y está rechazado para
  un *schema-apuntó corrido.
- **Unos récords de #sello cómo  estuvo hecho** (*superseding el primer corte, el cual almacenó sólo
  *`provenance=model`, *`model_ref` y *`confidence`). Un *pre-etiquetar corrido y una propuesta aceptada también
  escribe un récord de inferencia: el modelo de la conexión *id y revisión exacta, la tarea, la clase
  puntual y la #motor (*`runtime`) - nunca el puntual  contenidos. La tarea es el  cuya oferta
  produce la forma de la región; una forma dos ofreció las tareas tanto el producto está atribuido a tampoco
  (*`null`), nunca adivinados, y así que es una #motor la conexión nunca grabó. Una propuesta lleva su
  tarea y su origen el *runtime, ambos dentro de su *id, así que la aceptación escribe exactamente qué estuvo
  propuesto. #Sello un cliente escribe a través de la anotación *endpoints, y cada #sello más vieja que
  migración 33, leído *`inference: null`. Un editar mantiene el récord almacenado, como  mantiene *`model_ref`.
  *Enmendado (#1552):* un cliente puede nombrar la conexión que sugirió una #sello (*`suggested_by`:
  conexión, clase puntual, tarea opcional); el récord es entonces resuelto de la conexión almacenada
  dentro del escribir, comprobado contra sus ofertas y su modelo actual como el origen de la propuesta es,
  y nunca tomado del cliente. Una #sello que nombra ninguno todavía lee *`inference: null`.
- **Almacenó una vez, no por #sello.** El récord es una fila  de *`inference_provenance` cuyo *id es un
  *UUIDv5 de su contenido, y *`annotation.inference_id` lo nombra; un corrido aquello escribe diez mil
  #sello la misma manera escribe uno rema. Las alternativas eran peores: columnas en *`annotation` copia
  las mismas cuatro series a cada #sello; una remisión a la conexión o al trabajo rompe
  *provenance el día una conexión es *re-apuntado o eliminado, el cual es por qué *`model_ref` era
  *denormalised en primer lugar. El récord no es un campo de una emisión manifiesta, así que ningún manifestar
  *hash, y ninguna verificación de emisión, cambios.
- **Una propuesta es *stateless.** Nada sobre una propuesta está almacenado entre *`propose` y
  *`accept`. Su *id es un *UUIDv5 de su origen (trabajo, ventaja, contenido *hash, clavado *schema versión,
  conexión, modelo *id y revisión, *`model_ref`, clase puntual, tarea, *runtime) y su clase,
  confianza, tarea y geometría, y que *id acaece la anotación  *id. Aceptación *recomputes lo, así que una propuesta
  editada está rechazada (*`PROPOSAL_MISMATCH`); compara el origen con los píxeles de la ventaja, el alfiler del
  lote y el modelo de la conexión como  son ahora, así que una propuesta hecha contra cualquier de
  ellos antes de que  cambió está rechazado (*`PROPOSAL_STALE`); y *skips un *id ya almacenado, así que
  aceptando dos veces escribe una vez. Aquello aguanta sólo mientras la #sello está almacenada: aceptando otra vez
  después de una persona eliminó  lo escribe otra vez. Dos regiones idénticas son una  *id, así que  están
  propuestos una vez. Una mesa de propuesta almacenada compraría autoría - prueba el servidor
  hizo él - y nada más: cualquier cliente ya puede escribir un modelo-*provenance #sello a través de
  *`add`, así que el digerir es integridad y frescura, no potestad.
- **La aceptación nunca reemplaza.** *`unreviewed` Introduce a través de *`enter_unreviewed` y aterriza
  *`pre_labeled` en *untouched ventajas sólo; *`reviewed` es la aceptación explícita de una persona a través de
  *`add` y aterriza *`annotated`. Tampoco ruta *supersedes una #sello almacenada, y la selección entera
  está escrita en una unidad de obra o en absoluto.

```mermaid
sequenceDiagram
    participant C as client (REST, CLI, MCP)
    participant P as propose
    participant M as model runner
    participant A as ProposalService.accept
    participant S as store

    C->>P: job, asset, connection, task?, prompt?, geometries?
    P->>P: resolve_offers (refuse before any runner is built)
    P->>M: one image, the plan's prompt
    M-->>P: regions
    P-->>C: origin + proposals (ids derived), nothing stored
    Note over C: a person or agent selects some
    C->>A: origin + selected proposals + intent
    A->>A: ids recomputed (else PROPOSAL_MISMATCH)
    A->>S: pixels, pin, model compared (else PROPOSAL_STALE)
    A->>S: one unit of work: add (reviewed) or enter_unreviewed, ids already stored skipped
```

```mermaid
flowchart LR
    Q[task, prompt, geometries] --> R[resolve_offers over the served family]
    R --> F[plan_for over the pinned schema]
    F --> PL[plan route, MCP get_pre_label_plan, inference plan]
    F --> RUN[pre_label run, job handler]
    F --> PR[propose]
```

## Los vacíos nombraron, no llenados

- **Secuencias y pistas.** *`modality` Es *`image`. Un modelo de seguir es una oferta  sobre una
  secuencia, cuyo puntual es una pista, no puntos o palabras; ningún consumidor existe, así que ninguno está declarado.
- **Calibró 3#D entradas** (calibración de + nube del punto) así mismo. Actual 3D comportamiento está
  preservado *untouched y el *`modality` el eje es donde lo adosaría.
- **Profundidad y reconocimiento de texto** son puertas de diseño  para inferencia. *`Task.DEPTH` Está ofrecido sólo para un punto de asistencia
  comisariado admitió tan métrico, y uno es, *TIPSv2 *B/14 *DPT
  ([#1714*](a-depth-map-is-a-per-asset-raster-not-an-annotation.md#inference-admission-decided-in-1714)).
  Reconocimiento de texto es una tarea definida  y clase puntual sin punto de asistencia admitido, así que  tiene ninguna
  oferta de inferencia.

## Qué esto prohíbe

- Un proveedor, conexión o catalogar el campo que aguanta un conjunto de tareas luego a un conjunto de geometrías o
  apunta, de qué un par está *inferido*;
- una superficie que decide compatibilidad él: el cliente de web, el CLI y el *MCP proyecto de servidor
  *`compatible_offers` sobre las ofertas de la familia, ellos  no par conjuntos independientes;
- una vez un servidor-el lado manifiesta angosta un punto de asistencia, un modelo listado bajo una tarea porque la familia
  lo apoya cuándo el punto de asistencia es manifiesta  no;
- una ofrenda comisariada sin un *`admitted` veredicto, o un veredicto inferido (la
  licencia de código de un repositorio no es sus pesos' licencia);
- un segundo registro de modelo, un segundo *cache, o un código de error nuevo sin sitio de criar;
- leyendo *runtime disponibilidad, disponibilidad de peso o admisión como parte de "es este modelo
  compatible", o el inverso -  tienen cuatro dueños y cuatro razones.

## Qué para leer en cambio

La relación es *`kernel/domain/compatibility.py`; la admisión es *`kernel/domain/admission.py`;
*runtime es [barcos de inferencia local por *default](local-inference-ships-by-default-and-is-assessed-before-it-runs.md);
los pesos son [los pesos pertenecen al *user](weights-belong-to-the-user-not-the-workspace.md); y
donde unas carreras de modelo del navegador es [inferencia de navegador es anfitriona-*injected](browser-inference-is-host-injected.md).
