# Un cercano-el grupo duplicado es un anclado *clique

Estado: **aceptado** ([#1774*](https://github.com/Robomous/VisionSet/issues/1774), parte de
[#1724*](https://github.com/Robomous/VisionSet/issues/1724)). En vigor en
*`near_duplicates.py`, *`QualityService.assess_near_duplicates` y el
[cercano-duplicado *report](../../quality.md#near-duplicates) encima RESTO, el CLI y *MCP.

Dos imágenes, o dos regiones, es **duplicados cercanos** cuándo el *cosine de su corriente almacenó
vectores debajo un modelo es al menos un umbral. Un **grupo** es un conjunto  de los temas en qué
*cada* par es un duplicado cercano. Un par que aclara el umbral pero no sienta interior un
grupo está informado en su propio, como **puente**. La semejanza nunca es tratada como *transitive.

## La regla

- **Exacto primero, por digerir.** Los bytes idénticos son los miembros  compartiendo un contenido *hash, la
  agrupación *`DUPLICATE_CONTENT` ya informes.  Comparten uno *embedding tono, así que  son un
  vector  y nunca un par cercano de cada otro; un par cercano nombra el miembro más bajo *id aguantando
  aquellos bytes.
- **Candidatos acotados, marcadores exactos.** Cada vector recupera su *`candidates` más cercano (1 a 50,
  *default 10) de [el vector exacto *index](a-vector-index-is-an-exact-scan-over-stored-embeddings.md).
  Cada par unos controles de grupo está puntuado por la aritmética propia del índice, incluyendo pares *retrieval no
  regresó, así que un grupo nunca restos en un marcador nadie computó. *`saturated` Vectores de cuentas cuyo
  *`candidates` recuperó vecinos todo aclaró el umbral mientras los vectores del alcance quedaron
  *unretrieved: allí, *retrieval puede haber parado corto.
- **Ancló *cliques.** Recuperó pares al menos el umbral está tomado más fuerte primero. Un par
  de dos temas en ningún grupo todavía siembra uno; el grupo entonces toma, de sus miembros' recuperó
  vecinos, el @subject cuyo marcador más débil a cada miembro es más alto, mientras aquel marcador
  más débil aclara el umbral, y parones cuándo ninguno hace. Un tema une uno agrupa como máximo.
  Caída de lazos por el orden @subject del índice (ventaja, anotación, ocurrencia, tono), tan igual el
  estado almacenado da igual agrupa cualquier cosa los vectores de orden estuvieron almacenados en.
- **Las cadenas son visibles, no fusionados.** Un par recuperado al menos el umbral de quién dos temas
  no son en uno agrupa es un puente, y cada grupo unos tactos de puente es *`chained`. Un~*B en 0.99,
  *B~C en 0.97 y Un~C en 0.93, en umbral 0.95, es el grupo {Un, *B}, el puente *B~C y C en
  ningún grupo: nunca {Un, *B, C}.
- **Cada grupo lleva su evidencia.** Sus miembros, cada par con su marcador, el más débil
  (*`min_score`) y más fuerte (*`max_score`) de ellos, y *`chained`. El informe lleva el
  modelo, la regla de región, el umbral, *`candidates` y la identidad de índice.
- **Un hallazgo, nunca una acción.** Nada está eliminado, fusionado, *re-partido o *relabeled; una persona
  lee la evidencia y decide.

## Por qué no conectó componentes

Un componente conectado del "cercano" *graph es lo que *analytics'
[*`split_leakage`](../../analytics.md#a-result) cuentas, y  es bien para una cuenta. Como lista
de duplicados  dice algo falso: en una cacerola de vídeo lenta cada marco es cercano el próximo, así que un
componente puede aguantar el primer y el último marco de una secuencia que acción nada. Informando él
como grupo  invitaría eliminar cada miembro pero uno. Un anclado *clique dice sólo qué estuvo
medido, y el puente dice donde la cadena continúa.

## Por qué no máximo *cliques

Cada máximo *clique es la respuesta completa, pero  puede haber *exponentially muchos y un tema
pueden sentar en varios, así que la misma imagen sería listada otra vez y otra vez. La regla anclada da
cada tema un grupo, *deterministically, en polinomio de tiempo en el recuperó pares.  Es codicioso:
 puede partir un puesto una persona llamaría un grupo (cuándo el par más fuerte no es en el más grande
*clique) y dejar un @subject fuera con un puente, el cual es el fallo visible , más que poner
dos lejano-aparte somete junto.

## Por qué ningún *perceptual *hash

Un *perceptual *hash (*pHash, *dHash) necesitaría un descodificador de imagen y aritmética de píxel en el *kernel.
Almohada y *numpy es *barred de *`visionset.kernel.domain`, y *numpy no es una dependencia de base,
así que un *hash viviría en un servicio, descodificar cada *blob en cada informe y añadir una segunda idea de
"cercano" junto al almacenado *embeddings. El guión de evaluación mide un píxel-correlación *baseline
(un centrado 16 por 16 *thumbnail) **fuera de** el *kernel en cambio, como punto de remisión.

## Límites

- **Como máximo 1,000 vectores** están comparados en uno informa; más es *`EMBEDDING_INVALID`, decidido del
   almacenó los descriptors antes de cualquier vector está leído, y sólo los vectores del alcance son *indexed.
  Cada vector es una consulta  del alcance entero, así que cada par está puntuado de ambos fines y el coste
  es cuadráticos: encima una máquina (*Intel Núcleo *i7-12700*K, Pitón 3.13, solo-roscado) un informe en
  el tapón, 1,000 vectores de imagen de 768 valores, tomó aproximadamente 22 *s.
- **Un umbral no es una calibración.** El *default 0.95 partidos *analytics' *`split_leakage`; el
  [*evaluation](../../quality.md#evaluating-near-duplicates) en las imágenes sintéticas asoma qué lejos los
  movimientos de valor derechos con la clase de duplicado cercano y con el modelo, y no fue medido en
  dato real.
- **Las regiones sobre una emisión están rechazadas**, en cuanto a búsqueda de semejanza; los grupos exactos son para imágenes
  sólo.

## Qué  gobierna fuera

Un grupo en qué algún par es bajo el umbral; un veredicto duplicado que elimina, fusiona o
mueve cualquier cosa; un marcador en un grupo que no fue computado; un *perceptual *hash o descodificador de imagen en
el *kernel.
