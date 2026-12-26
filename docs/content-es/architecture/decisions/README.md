# Decisiones

La mayoría de esta sección describe la forma del sistema como  está. Estas páginas describen
constreñimientos - reglas que control a través de más de una capa, aquello cuesta algo para mantener, y
que un colaborador razonable podría deshacer por accidente porque el código sólo no explica
por qué  son allí.

Una página pertenece aquí cuándo todo tres es cierto:

-  Ata código que existe. Una decisión aproximadamente obra nadie ha empezado es un plan, y los planes
  no son documentación.
-  Gobierna algo fuera. Si nada está prohibido, no hay ninguna decisión a récord -
   hay una descripción, y las descripciones pertenecen en la página propia de la capa.
- El código no lo puede decir. Una regla una prueba, un contrato de importación o un tipo pueden aplicar está
  aplicado allí en cambio. Este árbol es el residuo : las reglas la prosa única puede aguantar.

Cada página declara la regla, qué  prohíbe, y qué iría incorrecto sin él. Ninguno de ellos
reafirma comportamiento, y donde un tema tiene una página autoritaria en otro lugar  enlazan a él.

## Sugerencias interactivas

Cuatro constreñimientos aguantan la frontera entre un modelo el VisionSet carreras de servidor y un modelo unas
carreras de navegador.  Estuvieron escritos juntos, y  son más fáciles de leer en este orden.

| Página | La regla |
| --- | --- |
| [Una conexión no es un browser](a-connection-is-not-a-browser.md) | `ConnectionType.LOCAL` medio en la máquina de servidor, y nunca en este navegador. |
| [Inferencia de navegador es anfitriona-injected](browser-inference-is-host-injected.md) | El reutilizable UI declara un puerto para correr un modelo aquí; nunca escoge una implementación. |
| [Pidiendo no es sending](asking-is-not-sending.md) | Pidiendo una sugerencia y posting lo a una ruta es preocupaciones separadas , y la respuesta tiene una forma cualquier manera. |
| [Dónde unas carreras de modelo no es donde  vino from](where-a-model-runs-is-not-where-it-came-from.md) | `ModelOrigin` describe provenance. Nunca implica una ubicación de ejecución. |
| [Un composite la label graba cada stage](a-composite-label-records-every-stage.md) | Una label hecha por una tubería lleva el ordenó fases en la inferencia de existir récord; la última fase lo produjo. |
| [Una tubería es una especificación  con un contenido-derivó id](a-pipeline-is-a-specification-with-a-content-derived-id.md) | Una tubería es ordenó escrito escenifica una petición lleva, nunca una entidad almacenada; su id es el SHA-256 de su contenido, cada tubería pasa una puerta antes de cualquier corredora está construida, y las peticionesdedos modelos son taquigrafía  para construidos-en especificaciones. |

## Corriendo un modelo en el navegador

| Página | La regla |
| --- | --- |
| [El trabajador de inferencia es persistent](the-inference-worker-is-persistent.md) | Un trabajador outlives cada operación, así que encaminamiento, la anulación y la disposición acaecidas el runtime  obligaciones propias - y su operación ids no es el serial de sugerencia del editor. |
| [La imagen embedding estancias en el worker](the-image-embedding-stays-in-the-worker.md) | Una imagen codificada nunca cruza la frontera de trabajador, en cualquier dirección, y los controles de trabajador exactamente uno a la vez. |
| [Las estancias de memoria de la secuencia en el worker](the-sequence-memory-stays-in-the-worker.md) | Lo que una sesión de secuencia del navegador recuerda de cada objeto nunca cruza a la página; un runtime controles una sesión, mantiene sólo lo que un paso restante puede utilizar, y un superseded la carrera entrega nada encima. |

## Corriendo un modelo en esta máquina

| Página | La regla |
| --- | --- |
| [barcos de inferencia Local por default y está evaluado antes de que él runs](local-inference-ships-by-default-and-is-assessed-before-it-runs.md) | Una distribución lleva el runtime wherever un soportado stack existe, por marcador allowlist. La compatibilidad está evaluada en `visionset.inference` antes de cualquier descarga, carga o enqueue, un aparato desaparecido está rechazado más que reemplazado, y una linterna bajo el piso de seguridad (2.10, 2.14.x Excluido) o un modelo sin safetensors los pesos está rechazado para buenos. Supersedes El optar-en extra. |

## Ofreciendo un modelo para una tarea

| Página | La regla |
| --- | --- |
| [Un modelo está ofrecido como tuples, nunca tan sets](a-model-is-offered-as-tuples-never-as-sets.md) | Un punto de asistencia declara `(task, prompt, produces, modality)` tuples y nunca conjuntos independientes, así que ninguna cruz-el producto es nunca ofreció. Uno kernel compatibilidad de cosechas de la relación, admisión, runtime y veredictos de peso como cuatro respuestas separadas, y cada lista de tarea, el plan y la superficie es una proyección  de él. El legado solo-capacidad declarations está adaptado, no roto; desconocido tuples fallar cerrado. Enmendado (#1491): plan y acción corrida una resolución de oferta, una propuesta es stateless y comprobó encima aceptación, y un modelo-la label hecha graba su punto de asistencia, revisión, tarea, motor y clase puntuales en una compartieron, contenido-fila dirigida. |

## Regiones de texto

| Página | La regla |
| --- | --- |
| [Una transcripción es un atributo  de un texto region](a-transcription-is-an-attribute-of-a-text-region.md) | Una región de texto es un `bbox`, `obb` o `polygon`, y su transcripción es un por-atributo de serie de la anotación que el schema designa; el texto nunca es una clase de geometría de su propio. Regiones de texto del marcaje se mantiene, y una exportación que no puede llevar una transcripción es disipada para él. |

## Importando un dataset

| Página | La regla |
| --- | --- |
| [Una importación es un labeled batch](an-import-is-a-labeled-batch.md) | las label están escritas antes del lote está aprobado, como `provenance="import"` sin trabajo. no hay ninguna importación-ruta única al tronco, y la fidelidad está computada por dataset y consentimiento-gated. |

## Revisando las label de un modelo

| Página | La regla |
| --- | --- |
| [Un bulk la confirmación está grabada como one](a-bulk-confirmation-is-recorded-as-one.md) | Confirmando muchos pre-labeled marcos paseos ocultos el por-enmarcar `confirm` borde, nunca aterriza `accepted`, mantiene las label' modelo provenance, y marca cada marco `bulk_confirmed` hasta su movimiento próximo. |
| [Un modelo  pre-etiquetar nunca introduce un marco otro lote judged](a-model-label-never-enters-a-frame-another-batch-judged.md) | Un modelo es primero escribir a un marco está rechazado mientras otros controles de lote abiertos  confirmó, o un completado uno hace y el marco no es en el dataset todavía; este trabajo  propio más temprano escribe no se lo disculpa. |

## label tridimensionales

| Página | La regla |
| --- | --- |
| [las label Tridimensionales están calibradas imagen  labels](three-dimensional-labels-are-calibrated-image-labels.md) | Una 3D label pertenece a una ventaja de imagen, en su marco de sensor, con la calibración almacenada por fuente. Nubes de punto son una modalidad separada , no admitidos por añadir una geometría, y sus label están leídas en el marco su fuente declara. |

## Mapas de profundidad

| Página | La regla |
| --- | --- |
| [Un mapa de profundidad es un por-ventaja raster, no un annotation](a-depth-map-is-a-per-asset-raster-not-an-annotation.md) | la profundidad es una  denso métrico raster por ventaja de imagen, en metros a lo largo del eje de delantero del sensor, con píxelesnofinitos como el valor nulo; nunca es una anotación, una clase de geometría o una modalidad.  Está almacenado, asomado, importado, exportado y aumentado más cercano-vecino; un quantising la exportación pide consentimiento, y sólo un punto de asistencia asomado para ser métrico puede estimar uno. |

## Dataset embeddings

| Página | La regla |
| --- | --- |
| [Dataset embeddings es servidor-vectores de lado keyed por content](dataset-embeddings-are-server-side-vectors-keyed-by-content.md) | El servidor puede persistir un vector por ventaja o región, keyed por contentar hash, identidad de región e identidad de modelo, tan sólo cambió los temas son recomputed;  es aditivo, nunca una label, y separar del tensor del trabajador de navegador. |
| [Unos controles de banco de ejemplo de clase remisiones, nunca copies](a-class-example-bank-holds-references-never-copies.md) | Un por-clase, por-schema-banco de versión de como máximo 50 positivo y 50 ejemplos negativos mantuvieron por remisión a confirmó label; stale la evidencia está informada, nunca seguido, y un snapshot lo rechaza. |
| [Ejemplos re-fila y puerta un detector  candidates](examples-re-rank-and-gate-a-detectors-candidates.md) | Un detector localizes y un banco de clase es revisó los ejemplos puntúan cada candidato por embedding semejanza, con los región y modelo propios del banco regla o una negativa; el marcador es un uncalibrated semejanza, la visita nombra el umbral, y nada está escrito. |
| [Unos espectáculos puntuales visuales revisaron examples](a-visual-prompt-shows-reviewed-examples.md) | Una región apunta lleva las regiones positivas de un banco de clase por remisión; `visual_prompt` está declarado por motor y comprobado antes de cualquier modelo está pedido; la salida es propuestas  sólo, y ningún modelo embarcado está admitido hasta que uno está verificado. |
| [Pocos-la adaptación disparada se queda congelada, y la formación no es offered](few-shot-adaptation-stays-frozen-and-opt-in.md) | Un estudio off-line encima escape-el grupo seguro parte encontrado ningún beneficio de un adaptador ligero sobre la clase congelada-comparación de ejemplo; afinando no fue medido y no es ofrecido, y nada entrena o despliega automáticamente. |
| [Un índice de vector es un exacto cosine el escáner encima almacenado embeddings](a-vector-index-is-an-exact-scan-over-stored-embeddings.md) | los vectores más Cercanos están encontrados por puntuar cada vector actual de un modelo y clase @subject con un reproducible `fsum` cosine, liga roto por @subject; el índice está derivado y almacena nada, un reconstruir equals una build fresca, y ninguna ANN está embarcada. |
| [Un cercano-el grupo duplicado es un anclado clique](a-near-duplicate-group-is-an-anchored-clique.md) | los duplicados Exactos son un contenido  digiere; los duplicados cercanos son almacenó vectores al menos un umbral aparte en cosine, recuperado del índice exacto y puntuado otra vez, agrupado de modo que cada par en un grupo aclara el umbral, con las cadenas informaron como puentes, nunca fusionó. |

## Analítica de datasets

| Página | La regla |
| --- | --- |
| [Un resultado analítico nombra su evidencia, y una lectura nunca escribe](an-analytics-result-names-its-evidence-and-a-read-never-writes.md) | Un resultado se identifica por el contenido que leyó, nunca por un contador ni por un reloj; la evidencia que cambió se rechaza, lo que no se pudo medir nunca es un cero, todo lo que se conserva solo para responder antes es desechable, y ninguna consulta, desglose, comparación ni vista previa guarda nada duradero. |

## Salvado curation vistas

| Página | La regla |
| --- | --- |
| [Una vista salvada graba su evidencia y nunca recomputes](a-saved-view-records-its-evidence-and-never-recomputes.md) | Un curation la vista envuelve una computación de existir con un normalizado spec y revisiones inmutables; una revisión computada graba su alcance, algoritmo y evidencia de vector, un leídos informa `fresh`, `stale` o `missing` sin recomputing, y estado de reseña escribe a través de a nada. |

## Corrigiendo una selección

| Página | La regla |
| --- | --- |
| [Una selección está corregida por original batch](a-selection-is-corrected-per-original-batch.md) | Un analytics la selección envió a la corrección acaece un lote de corrección  por lote cuyo ascenso puesto sus ventajas en el dataset. Una ventaja ya no en el dataset, sin un lote original grabado o ya en un lote abierto queda fuera y contado por razón; cada lote está creado o ninguno, y ninguno cambios de release. |

## Siguiendo a través de marcos

| Página | La regla |
| --- | --- |
| [Una pista observa marco occurrences](a-track-observes-frame-occurrences.md) | Una ventaja es bytes , una ocurrencia es una puesto  en una fuente, y una pista es un conjunto  de observaciones encima existiendo anotaciones. |

## Partiendo una release

| Página | La regla |
| --- | --- |
| [Una ruptura de secuencia corta contigua blocks](a-sequence-split-cuts-contiguous-blocks.md) | Bajo `group_by="sequence"`, cada fuente ordenada está cortada a bloques de `block_size` puesto en su verja propia, un bloque nunca straddles un pliegue, y un corte sin la secuencia o un pliegue pedido vacío está rechazado en publicación. |

## Ingesting Vídeo

| Página | La regla |
| --- | --- |
| [Un descodificador de servidor es un sistema opcional  program](a-server-decoder-is-an-optional-system-program.md) | Servidor-vídeo de lado ingest carreras el sistema  FFmpeg como subprocess detrás del `VideoDecoder` puerto, encontrado en `PATH` y nunca bundled;  llena el vídeo del navegador-sesión de importación, graba la identidad del descodificador como provenance, y está empezado sólo cuándo una persona pide. |

## Aumentando una exportación

| Página | La regla |
| --- | --- |
| [Un augmentation es un registró version](an-augmentation-is-a-registered-version.md) | Un paso de receta nombra uno registró `(op, version)`, el cual nunca cambia una vez registró; los campos añadieron más tarde es invisible en sus valores de legado, así que almacenados hashes control; los sorteos de una variante son uno planea ambos la geometría y los píxeles leyeron. Enmendado (#1242): una operación declaró `reads_labels` muestras que plan de una label inmutable snapshot también, de quién digiere une la semilla y el tono de la variante. Enmendado (#1250): una operación declaró `reads_donors` compone otras imágenes de tren, un snapshot escogidos río arriba del tren pliega aquello está llevado en el plan y keyed, nunca parte de la semilla. Enmendado (#1251): cada label una variante escribe es una clase en peso lleno sobre píxeles  asoma, tan MixUp, Copia-Paté y CutMix allende las cajas son deferred; caja CutMix y caja-local fotométrico transforma es aprobó diseños a la espera de sus asuntos propios. |

## Integración de agente

| Página | La regla |
| --- | --- |
| [Un agente plugin envuelve el instalado CLI](an-agent-plugin-wraps-the-installed-cli.md) | Un plugin es un adaptador generado alrededor un bundle que encuentra o provisiones un compatibles `visionset` y corre `visionset mcp`; no añade ninguna lógica, nunca muta un entorno no creó, y alega un cliente sólo con evidencia. |
| [El MCP inicios de servidor sin un workspace](the-mcp-server-starts-without-a-workspace.md) | `visionset mcp` inicios cuándo ningún workspace existe todavía, porque un cliente caches una salida como fallo y esconde su stderr; cada herramienta contesta `NOT_A_WORKSPACE` y `init_workspace` crea un dónde el servidor resolvió, sin riña de ruta. |
| [Un informe está publicado por el person](a-report-is-published-by-the-person.md) | Un agente puede reclutar un asunto, pero sólo la persona  propio `gh` lo publica, sólo con el texto exacto  aprobaron; el servidor y la distribución nunca logran GitHub. |

## Workspaces Encima disco

| Página | La regla |
| --- | --- |
| [Un workspace la copia de seguridad es un verificó directory](a-workspace-backup-is-a-verified-directory.md) | Una copia de seguridad es un directorio sencillo  con un manifestar de cada archivo  SHA-256, escrito sólo a un directorio fresco y verificado antes de un restaurar; `open` toma un antes de que  emigra, y residuos para emigrar sin él. |
| [Un workspace la base de datos tiene una revisión y uno format](a-workspace-database-has-one-revision-and-one-format.md) | Cada Alembic mapas de revisión a exactamente uno `format_version`, por encima de la generación de legado final y ascendiendo por uno por revisión, y ambos movimiento de marcadores en uno kernel-transacción poseída. Una base de datos es clasificada vacío, legado, dirigido, inconsistent o futuro de leído-evidencia única, rechazado antes de cualquier escribir, y rodó atrás sólo por restaurar su copia de seguridad verificada. |
| [Los pesos pertenecen al usuario, no el workspace](weights-belong-to-the-user-not-the-workspace.md) | pesos de Modelo viven en el runtime usuario  estándar Hugging Cara cache, con `visionset-meta/` junto a él; un workspace los récords clavaron remisiones sólo, nunca pesos o enlaces, y un movidos workspace conjuntos sus conexiones arriba otra vez. |
