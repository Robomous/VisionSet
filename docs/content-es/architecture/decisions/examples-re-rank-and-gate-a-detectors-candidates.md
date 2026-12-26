# Ejemplos *re-fila y puerta los candidatos de un detector

Estado: **aceptado** ([#1749*](https://github.com/Robomous/VisionSet/issues/1749)). El *kernel la mitad
está vigente: *`ExampleSuggestionService`. Sin descanso, CLI o *MCP la superficie lo lleva todavía.

Una persona es revisó los ejemplos de una clase dicen lo que la clase parece. Un detector puede encontrar donde
los objetos podrían ser, pero no si  son el amables este proyecto significa. Los ejemplos resuelven aquello.

## La regla

- **El detector *localizes; el banco decide.** Las geometrías de candidato de suministros de visita para una
  ventaja. El servicio nunca busca regiones él, así que no necesita ningún detector y no capacidad de
  modelo nuevo.
- **Un modelo, una regla de región, o una negativa.** Un candidato es *embedded en la mosca con el modelo
  y *`RegionExtraction` los vectores positivos del banco estuvieron hechos con. Cuándo un positivo está grabado
  modelo *id, revisión o *preprocessing *hash difiere, o su *embedding el tono no es el los productos
  de regla, la llamada cria *`EXAMPLE_MODEL_MISMATCH` antes de que cualquier cosa es *embedded. Entradas de banco nunca
  son *re-*embedded para  hacerles acordar, porque aquello silenciosamente cambiaría lo que el banco dice.
- **El marcador es una semejanza .** *`max_positive_cosine_less_negative_excess`: El más sumo *cosine a un
  positivo, bajado por qué lejos un amontonado negativo con una región es más cercana que cada positivo.
  Es determinista y acotado a *`[0, 1]`, y no es ** una probabilidad y no calibrado**.
   hay no *default umbral; la visita nombra *`min_score`, y lo que caídas abajo  está contado.
- **Valores fuera, nada almacenó.** El resultado es *ranked *`Proposal` valores cuyo *`confidence` es el
  marcador, *ids derivado contra el origen los suministros de visita, más un récord del modelo, revisión
  de banco, cuentas y los ejemplos más cercanos de cada sugerencia. Vectores de candidato nunca son persistió.
  Aceptando es el existiendo *`ProposalService.accept`, así que una sugerencia aceptada es un normal
  *`pre_labeled` #sello y no el estado nuevo existe.
- **Aguantó fuera, y comprobó.** Una ventaja nunca es puntuada contra sus ejemplos propios: entradas en la
  ventaja, o con su contenido *hash, está excluido y contado, y un banco dejó sin positivo está
  rechazado (*`EXAMPLE_BANK_NOT_EMBEDDED`). El banco pasado está verificado contra sus contenidos propios y
  *re-leídos en uno lee *snapshot, y el banco almacenado es el  puntuable. Un vector de otra dimensión
  que el banco es es *`EXAMPLE_MODEL_MISMATCH`. Allende la dimensión el proveedor está confiado en para ser el
  modelo declarado, como *`EmbeddingService` ya lo confía en.
- **Dos balanza, nunca comparó.** Los pisos del origen son cortes en el marcador del detector. Una sugerencia
  nombra su regla propia y *`min_score` en *`Proposal.scoring`, parte de su *id, y aceptando  comprueba
  que piso y no el detector es.
- ***Provenance.** La #sello de una sugerencia aceptada *`confidence` es el marcador de banco. La #sello
  *`derivation` nombres la regla y *`min_score`, y *`inference.minimum_confidence` es que
  *`min_score`; la revisión de banco y estancia de modelo en el récord de sugerencia. Aceptando tanto la propuesta del
  detector y la sugerencia para una geometría lo escribe dos veces (la confianza es en el *id), así que la visita elige uno; los mismos
  controles para una sugerencia hicieron debajo dos valores de *`min_score`.
  Los candidatos están filtrados por forma sólo: *keypoints, el esqueleto y los atributos no son comprobados.
- **Costado.** Amontonó *negatives con una región es *re-*embedded en cada llamada; nada es *cached.
- **Acotado.** Como máximo *`MAXIMUM_SUGGESTION_CANDIDATES` (100) por llamada; más está rechazado.

## Qué  gobierna fuera

Una sugerencia hecha con un modelo el banco no fue construido con, un silencioso *re-*embedding del banco, un
umbral escogido para la visita, un marcador presentado como probabilidad, y una sugerencia que escribe
al *dataset sin la aceptación de una persona.
