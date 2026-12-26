# Un *augmentation es una versión registrada

Estado: **aceptado** ([#1238*](https://github.com/Robomous/VisionSet/issues/1238), la fundación
del *augmentation épica [#1237*](https://github.com/Robomous/VisionSet/issues/1237)). Implementado
en [*`kernel/domain/preprocessing.py`](../../../../src/visionset/kernel/domain/preprocessing.py)
y [*`kernel/domain/preprocessing_plan.py`](../../../../src/visionset/kernel/domain/preprocessing_plan.py);
la descripción queafrontausuario es [*Pre-*processing](../../preprocessing.md#the-augmentation-registry).

## La regla

**Una receta  *augmentation el paso nombra uno registró *`(op, version)`, y los sorteos de una variante son
uno *sampled plan que cada consumidor lee.** Cuatro consecuencias aguantan juntas:

- **Un registro, extendido en sitio.** *`AUGMENT_OPERATIONS` Es la descripción sola de qué un
  *augmentation es: su escribió parámetros con gamas y *defaults, las modalidades, geometrías y
  tareas de entrenador  sirve, su efecto semántico, su póliza de pérdida, el construido-en #motor que lo
  aplica y si un preestreno lo puede asomar.  Es *keyed por *`AugmentOp` y controles al menos una versión
  de cada *op; su *`geometries` está leído de *`AUGMENT_GEOMETRIES` más que reafirmó. Una
  capacidad el registro no declara es uno la operación no tiene. Una compatibilidad
  *resolver, una superficie o un *preset lee este registro; ninguno mantiene una segunda lista.
- **Una versión registrada es inmutable.** Una receta almacenada nombra la versión  corrió, y su *hash
  y cada variante  dibujó depender en aquella versión que se queda qué  era. Un cambio de comportamiento - un nuevo
  *default, un sorteo nuevo, un dechado diferente - es una versión nueva registrada junto al viejo un, nunca
  un editar a él.
- **Valores de legado son invisibles.** *`version` Y *`params` queda fuera de un paso  *serialized
  forma mientras  aguantan sus valores de legado - versión 1, ningún *params - a través de *`exclude_if`, el
  mecanismo *`ManifestAsset` ya usos para campos que llegó más tarde. Una receta escrita antes del
   registro existió por tanto mantiene sus bytes canónicos, su *`recipe_hash` y cada semilla
  de variante derivada de él. La decisión es valor -basado, nunca construcción-basado, así que un *spec deletreado
  con *`version: 1` y uno sin él *serialize igualmente.
- **Los sorteos están derivados, *positionally, y *sampled una vez por plan.** Un *`VariantPlan` es una función
  de *`(recipe, content hash, k)` y nada más - enmendado para una operación registró tan
  leyendo #sello, cuyo plan también lee uno #sello inmutable *snapshot; ve
  [el *amendment](#amendment-operations-that-read-labels). La geometría transforma y la #motor de píxel
  tanto leído lo, tan tampoco sorteos en su propios. Las tres operaciones de legado leídas las palabras fijas de
  la semilla de variante ellos siempre leídos (palabra de brillo 1, palabra de contraste 2, *`rot90` palabra 3); una
  operación registrada después de que les lee un *`StepStream` derivado de la semilla y su propio
  *`(op, version)` bajo una etiqueta de ámbito, por índice de palabra más que por cursor, tan debajo una semilla
  de variante su sorteo nunca depende en qué otros pasos los controles de receta.

## Qué  gobierna fuera

- Un segundo registro, una mesa de capacidad mantenida por una superficie, o una capacidad inferida de qué
  rama de la aritmética pasa para manejar un caso.
- Cambiando los parámetros de una operación registrada, *defaults, sorteos o *semantics en sitio.
- Un campo añadió a *`AugmentStep` o *`RecipeSpec` que *serializes en su *default. Cada campo que
  llega después de una receta podría haber sido almacenada queda fuera de la forma canónica en su valor
  de legado, o el cambio es una migración  con su decisión propia.
- Un sorteo de *`random`, *`secrets`, *`numpy`, un reloj o cualquiera otra fuente global *anywhere en el
  *kernel ámbito; una prueba escanea sus importaciones. Un sorteo leído de una palabra otro da un paso ya lee; las palabras de una
  operación nueva provienen su corriente propia.
- Una #motor de píxel que dibuja sus parámetros propios cuándo el *kernel lo entregó un sorteo.
- Un *imaging biblioteca en el *kernel. El registro describe operaciones; las #motor lesimplementan.

## Por qué

Cada exportación escrita tan lejos lleva una receta *hash, y cada formación corrida una persona hecha de uno
lleva variantes cuyos píxeles y las #sello estuvieron dibujados de aquel *hash. Un campo que cambió los
bytes canónicos silenciosamente rebautizarían cada receta almacenada; un dechado editado en el sitio haría
un *re-exportación de un producto de emisión publicado dato de formación diferente bajo el mismo nombre. Ambos
fallos son tranquilos: nada rechaza, y el daño está encontrado sólo cuándo un modelo entrenó dos veces en
"la misma" exportación discrepa con él.

La geometría transforma y la #motor de píxel utilizó para llamar las funciones de sorteo por separado y acordar
porque  leyeron las mismas palabras de semilla. Aquellos controles para tres operaciones, cada lectura un o dos
palabras  posee. Él  no escala a operaciones con varios parámetros cada, escritos por personas
diferentes: una palabra compartida  *correlate dos pasos, y un *reused el cursor dejaría el cambio de un paso
*re-rodar el próximo. Uno planea, leído por ambos lados, y una corriente por dar un paso sacar ambos modos
de fallo y dar un preestreno y un por-salida *provenance récord un valor para asomar y *serialize.

## Resuelto aquí, dejado a obra más tardía

El puerto de #motor obtuvo un opcional *`draw` palabra clave. Una #motor cuyo *`apply` no toma es todavía
llamado sin él y tiene que derivar el mismo sorteo con *`sample_step(step, seed)`; aquella
compatibilidad está aguantada por una prueba. Si una receta cabe una exportación está leída del registro
*`modalities`, *`geometries`, *`tasks` y *`loss` por la compatibilidad *resolver
([#1239*](https://github.com/Robomous/VisionSet/issues/1239),
[Cuáles dan un paso sirve qué *label](../../preprocessing.md#which-step-serves-which-label)); *`semantics`
residuos clases únicas ninguna geometría lleva todavía, porque nada en el modelo de dato marca una clase como
orientación-ató. El registro y la resolución están expuestos en el cable
([#1240*](https://github.com/Robomous/VisionSet/issues/1240)): RESTO, *`recipe operations` y
*`list_augmentation_operations` les lista, y el ente de cada superficie y leído-posterior lleva *`version` y
*`params`, así que una receta escrita con una segunda versión o un
parámetro declarado lee atrás como  estuvo escrito.

[#1241*](https://github.com/Robomous/VisionSet/issues/1241) registrado las primeras operaciones
después del legado tres, *`vflip` y *`rotate`, cada dibujo de su propio *`StepStream`. *`rotate`
Es el primer *`lossy` *op, tan *`loss_requires_consent` acaecía un *`conditional` veredicto más que una
negativa: qué unos cortes de turno está contado por copia de variante en el informe de compatibilidad y consentido
a con *`allow_lossy`, como un *cropping *resize  pérdida. Un espacial *op aquello no es una permutacióndepíxel
entero es un mapa afín  de *`kernel/domain/affine.py` en el píxel-marco de borde, aplicado a
las #sello por la geometría transforman y entregó *inverted a la #motor de píxel, así que un más tardío *shear,
traducción o reutilizaciones de escala la misma aritmética más que deletrear su propio.

[#1243*](https://github.com/Robomous/VisionSet/issues/1243),
[#1244*](https://github.com/Robomous/VisionSet/issues/1244) y
[#1245*](https://github.com/Robomous/VisionSet/issues/1245) registró doce *ops que valores de
píxel del cambio y mover ninguna coordenada - color, tono, degradación de cámara, una sombra y *`coarse_dropout` -
cada versión 1 junto al legado *ops, cada dibujo de su corriente propia. Dos efectos semánticos estuvieron
añadidos más que un mecanismo nuevo: *`recolors`, declarado así que una superficie puede advertir, y rechazando nada
para la razón encima, desde ninguna clase está marcada tan definida por su color; y *`occludes`, el cual la
clase de texto y el *gated *panoptic residuos amables. *`coarse_dropout` Es el segundo *`lossy` *op y reutilizaciones el
por-variante *`AugmentLoss` contabilidad más que un segundo un: una #sello está mantenida sin cambios o caída
en la cosecha es mantiene fracción, nunca *reshaped o marcado visible, y una geometría de quién forma mantenida alegaría
 píxeles escondidos - un polígono o una máscara - está rechazado. Un sorteo cuyos píxeles necesitan *randomness, como
*`noise`, lleva un tono, así que la #motor deriva sus muestras del plan sólo.

[#1680*](https://github.com/Robomous/VisionSet/issues/1680) añadió *`vignette`, versión 1 y
*`lossless`, al mismo conjunto: un oscurecimiento radial dibujado como una fuerza de uno *`StepStream`, aplicado
por la #motor de Almohada, moviendo ninguna #sello y llevando #ninguno observaciones de pista.

[#1241*](https://github.com/Robomous/VisionSet/issues/1241) y
[#1242*](https://github.com/Robomous/VisionSet/issues/1242) añadió *`translate`, *`zoom`, *`shear`,
*`random_crop` y *`random_resized_crop`, cada versión 1 y *`lossy`, como los mapas afines el
párrafo encima prometió: *`spatial_map` turnos un sorteo y una medida de tela a un mapa, su tela
de salida y su llenar, la geometría transforma lleva #sello a través de él por las reglas *`rotate`
establecidos - *`rotate`  el turno propio ahora pasa por la misma función - y la #motor *resamples
a través de su *inverse. Una ventana de cosecha está dibujada como fracciones y colocados en los píxeles enteros por uno
funcionan ambos lados leídos, tan *`dropout_rects` sitios un agujero. *`random_resized_crop`  acotado
*redraws palabras fijas leídas de su corriente por intento, así que su *fallback es un valor del plan, no un
*retry bucle en cualquier lado. Ninguna regla de truncamiento nueva vino con ellos: un camino o *keypoint puesto unos cortes
de mapa está caído totalidad , tan *`rotate` gotas *keypoints.

El plan es una función  de *`(recipe, content hash, k)` y no de las #sello, y aquello es lo que  un
objeto-cosecha segura - una ventana escogida tan  mantiene al menos uno objeta - no puede ser: la #motor de píxel
nunca ve una #sello, y dos ventajas que comparten un contenido *hash acción una lima de variante. No fue registrado
; ofreciendo  significa *revisiting esta regla, no obrando alrededor lo. La regla era *revisited:
ve [el *amendment](#amendment-operations-that-read-labels).

[#1246*](https://github.com/Robomous/VisionSet/issues/1246) dejado cada *resize estrategia y cada
afín *op llevar una máscara, *resampled más cercano-vecino a través del mismo mapa a la tela de salida
y juzgado por sus píxeles' llevados centra. *Resize Los pasos No tienen ninguna versión; ninguna exportación era nunca
escrita con un *resized máscara, porque uno estuvo rechazado, así que el cambio giró negativas a
transforma sin cambiar una salida escrita, y el *goldens' *resize-encima-entradas de máscara lograban
.

[#1249*](https://github.com/Robomous/VisionSet/issues/1249) añadió dos cosas arriba del registro
sin un segundo un. Un *preset es un normal *`RecipeSpec` construido de registró pasos, listados por
un catalogar cada superficie lee; una prueba resuelve cada cual uno para cada tarea y clase de #sello  alega,
y una receta salvada no mantiene ningún enlace al *preset lo provino. La clase que equilibra es
*`RecipeSpec.balance`, dejado fuera de la forma canónica mientras  es ausente, así que cada receta más temprana
mantiene sus bytes y *hash.  Decide sólo *cuántas* variantes cada imagen de tren coge, como función
pura del manifestar la exportación entrega su formato, los pliegues y el *spec; el plan de variante
*`k` es todavía una función de *`(recipe, content hash, k)` sólo, así que la regla por encima de los controles sin cambios.
El transformar, el presupuesto de exportación y la evaluación leída uno funciona para aquellas cuentas, y el
informe de exportación, en versión 3, les graba por fuente así que un *replay *bounds cada plan por su propio.

[#1681*](https://github.com/Robomous/VisionSet/issues/1681) añadió *`fog`, versión 1 y *`lossless`,
un uniforme *blend hacia una calima gris fija. Un tercer efecto semántico vino con él más que un mecanismo
nuevo: *`obscures`, el cual el *resolver lee tan *`conditional` sobre una imagen-etiqueta de nivel, porque
una clase que nombra el tiempo o la visibilidad no es marcados en cualquier *schema y una etiqueta es todo un *classifier
aprende de su imagen. Las reutilizaciones de consentimiento el por-variante *`AugmentLoss` contabilidad: cada etiqueta un
*fogged la variante mantiene está grabado tan mantenido, así que el informe lo cuenta y *`allow_lossy` lo cubre tan
 cubre cada otra pérdida.

[#1683*](https://github.com/Robomous/VisionSet/issues/1683) añadió *`perspective`, versión 1 y
*`lossy`, el primer espacial *op cuyo mapa no es afín.  Extiende el plan compartido más que
añadir un segundo un: *`affine.py` obtenido un *projective mapa junto al afín un, *`spatial_map`
regresos tampoco, la geometría transforma y la máscara *resampler leído cualquiera a través de las mismas dos
operaciones - la imagen de un punto y el *inverse - y la #motor de Almohada entrega el *inverse a su
perspectiva transforma en vez de su afín un. Los cuatro offsets de esquina provienen uno
*`StepStream`, cada acotado a un barrio del lado corto, el cual mantiene el movido acorrala un cuadrilátero
convexo cuyo horizonte nunca cruza la tela. Como decidió encima
[#1252*](https://github.com/Robomous/VisionSet/issues/1252), un axial-caja alineada y un *rotated la caja
está rechazada más que *refitted, así que el *op sirve tampoco *`detect` ni *`obb`; una caja de encerrar
bajo *`allow_lossy` necesitaría una decisión de su propio.

[#1682*](https://github.com/Robomous/VisionSet/issues/1682) registrado *`chromatic_aberration` *v1,
el primer *op que píxeles de movimientos sin emotivos una #sello: los canales rojos y azules mueven aparte por una
acción del ancho dibujado de su corriente propia, *capped en 2 píxeles, y #ninguno cambios de coordenada.
 Necesitó no mecanismo nuevo. Su *`geometries` hojas de fila fuera de las 3#D geometrías, así que el transformar está
existiendo la negativa dice una #sello calibrada ya no empareja canales que movió; no es uno del
 píxel-valorar *ops, cuya regla es que cada estancias de píxel. La receta está ordenando las reglas leen uno
puesto de quemantiene#sello *ops, el píxel-valorar *ops y esto un, así que  puede preceder *`object_safe_crop`
y seguir *`mosaic` como  pueden. Aumentó las variantes todavía llevan ninguna observación de pista.

[#2233*](https://github.com/Robomous/VisionSet/issues/2233) registrado *`rotate` *v2, el primera segunda
versión de un *op.  Añade *`fill`, el gris su *bare las esquinas toman, negro por *default como *`translate` es
es. Un parámetro es parte  de qué una versión declara, así que versión 1 no lo obtuvo: todavía rechaza
*`fill`, su negro de estancia de las esquinas, y su *serialized el sorteo tiene no tal campo, así que una receta almacenada, su
*hash y los planes en un informe de exportación son qué  eran. La dos acción un dechado, cada leyendo
la corriente de su versión propia, así que la misma semilla de variante les gira por ángulos diferentes.

## Enmienda: operaciones que lee #sello

Aceptado con [#1242*](https://github.com/Robomous/VisionSet/issues/1242), el cual mantuvo el
objeto-cosecha segura en alcance. Los párrafos encima quedan tan  estuvieron decididos; esto es qué
cambiado.

**Un explícitamente *versioned la operación puede leer un inmutable, canónico *snapshot de las #sello de
la imagen.** El registro lo declara, como *`reads_labels`, así que ninguna superficie lo infiere. Su plan es una
función  de *`(recipe, content hash, snapshot, k)`, y cada otro plan se queda una función de
*`(recipe, content hash, k)`, byte para byte. Las consecuencias aguantan juntas:

- **El *snapshot es un valor leído una vez.** *`ObjectSnapshot` Controles la tela las carreras de paso encima y
  el *bounding caja de cada #sello *lying completamente encima lo, ordenado, leído una vez por la imagen de la emisión está
  congelada manifiesta como la exportación lo angosta; un preestreno dirigió al mismo objetivo angosta él por
  la misma función.
  La receta rechaza un paso que movimientos una #sello antes del paso de lectura, así que el *snapshot nunca
  depende en el sorteo de otro paso. Su digerir es el *sha256 de sus bytes canónicos bajo su etiqueta
  de ámbito propia.
- **El *snapshot es parte de la identidad.** La semilla de variante digiere el *snapshot es digerir junto a
  la receta *hash, el contenido *hash y *`k`, y el tono de la variante es *`<hash>-obj<digest>-aug<k>`.
  Una imagen debajo dos geometrías de #sello es dos variantes  y dos limas; una receta que lee ninguna #sello
  pasa no *snapshot, así que sus semillas, los tonos y los planes son qué   eran.
- **Un plan, llevó.** El plan lleva el *snapshot lo era *sampled de y cada consumidor lee
  que plan: la geometría transforma, la #motor de píxel, el preestreno, la evaluación y el informe
  de exportación. La #motor de píxel es todavía entregó un sorteo y nunca una #sello, y un sorteo que lee las #sello
  no pueden ser *sampled sin su *snapshot.
- **El informe graba el *snapshot.** Una exportación cuya receta lee las #sello escribe versión de informe 4,
  cada plan que lleva su *snapshot la totalidad y cada mapeo reman su digerir, así que un *replay *re-deriva el
  plan del informe sólo; cada otra exportación escribe versión 3 como antes, y versiones 1 a 3
  todavía leídos.

*`object_safe_crop` *v1 Es el primera tal operación. Qué  garantiza, cómo  cae atrás y qué
 rechaza es en
[Escogiendo la ventana del *labels](../../preprocessing.md#choosing-the-window-from-the-labels).

## Enmienda: operaciones que compone otras imágenes

Aceptado con [#1250*](https://github.com/Robomous/VisionSet/issues/1250), el cual embarcó *`mosaic`.
Los párrafos encima quedan tan  estuvieron decididos; esto es qué cambiado.

**Un explícitamente *versioned la operación puede depender en varias fuentes.** El registro lo declara, como
*`reads_donors`, así que ninguna superficie lo infiere. Su plan es una función  de
*`(recipe, content hash, donor snapshot, k)`, y cada otro plan se queda qué  era, byte para byte.

- **Los donantes son un *snapshot escogidos río arriba.** *`MosaicSnapshot` Controles la tela y el contenido
  *hash y medida de tres otras imágenes. Una función pura, *`select_donors`, les escoge del tren de la
  emisión-imágenes de base del pliegue - ordenados por contentar *hash, la base dejó fuera - y la semilla propia de
  la variante, y *`sample_plan` toma el resultado como una entrada; nunca selecciona. Ningún orden de conjunto, el reloj
  o la fuente aleatoria global logra la elección.
- **El grupo es el pliegue de tren , y nada más.** Una validación o imagen de prueba nunca es un donante,
  y un grupo demasiado pequeño, o un pliegue de tren que aguanta marcos de una secuencia, es una negativa escrita antes de cualquier
  escribir.
- **El *snapshot es parte de la identidad.** El tono de la variante es *`<hash>-mos<digest>-aug<k>`,
  el digerir el *sha256 del *snapshot  bytes canónicos bajo su etiqueta de ámbito propia, mientras la semilla
  se queda el de *`(recipe, content hash, k)`: los donantes siguen de él, así que no pueden ser parte
  de él. Una receta que compone nada mantiene sus semillas, tonos y planes.
- **Un plan, llevó.** El plan lleva el *snapshot y el *placements lo dibujó, y cada
  consumidor lo lee; la #motor de píxel está entregada el sorteo  y las imágenes de donante el *snapshot nombres,
  y escoge nada. Una #motor cuyo *`apply` toma ningún donante está rechazado para el *op.
- **El informe graba los donantes.** Una exportación cuya receta compone las imágenes escribe versión de informe
  6, cada plan que lleva su *snapshot y cada mapeo rema su digerir, así que un *replay *re-deriva el
  plan del informe sólo; cada otra exportación escribe la versión él , y las versiones más tempranas
  todavía leídas.
- **Un formato lo declara puede escribir uno.** *`writes_composites` Dice un exportador escribe las cajas de una imagen
  compuesta como objetos sencillos sin identidad de secuencia; un *op aquello compone las imágenes está rechazada
  para un formato sin él.

*`mosaic` *v1 Es el primera tal operación, y el contrato un más tardío *multi-complexiones de operación de la imagen encima es
en [Componiendo cuatro *images](../../preprocessing.md#composing-four-images-what-survives-the-tiles).

## Enmienda: *MixUp, *CutMix y Copia-Paté

Aceptado con [#1251*](https://github.com/Robomous/VisionSet/issues/1251), la puerta de diseño para
*MixUp, *CutMix y Copia de caso-Paté. No registra ninguna operación. Los párrafos encima quedan tan
 estuvieron decididos; esto es qué está decidido para el *multi-operaciones de imagen después de *`mosaic`.

**Cada #sello una variante escribe es una clase en peso lleno, sobre píxeles los espectáculos de variante. Una
operación cuya salida necesitaría cualquier cosa más está rechazada, nunca aproximó.**

- **Ningún peso de #sello.** Un *`Annotation` lleva uno *`label_class`. Su *`confidence` es el marcador de
  un modelo para su #sello propia - el *`confidence` faceta de exportación, el cual *`coco`, *`kitti`, *`mot` y
  *`open-images` escribir - y no un coeficiente de mezclar. no hay ningún campo para un peso otro que
  que faceta, y los escritores de etiqueta (*`classification`, *`classification-dir`, *`ultralytics`
  clasifica, *`cvat-images`, *`cvat-video`) escribe nombres de clase. Una #sello blanda - dos clases en *λ y
  1 - *λ, o un objeto en peso reducido - ha en ninguna parte para aterrizar. Escribiendo él en peso lleno, o
  escribiendo *λ como *`confidence` o un atributo, está gobernado fuera.
- ***Clipped En un borde, nunca cortado abajo dentro del marco.** Una #sello cortada por el borde de la tela
  o de un *`mosaic` el azulejo es *clipped, como las cosechas y *`mosaic` ya clip él. Una #sello cubierta por
  píxeles un paso llena o patés dentro del marco nunca es cortado abajo a lo que restos y nunca
  marcados *occluded: una caja está mantenida entera o caída, tan *`coarse_dropout` decide, y un polígono o
  máscara que todavía nombraría el cubrió los píxeles está rechazado. Nada en el modelo de dato dice
  si un polígono o la máscara estuvo dibujado al visible o el alcance lleno, o si una máscara es un
  caso  o la región de una clase entera (*`split_class_map` escribe uno enmascara por clase).
- **Donantes por el #1250 contrato.** Los donantes son imágenes de base  del pliegue de tren de la misma emisión,
  escogido río arriba por una función pura sobre el grupo ordenado por contentar *hash y la
  semilla propia de la variante, y llevado en el plan como *snapshot. Un tono de contenido aguanta uno *snapshot etiqueta, *`-obj` o
  *`-mos` (*`variant_content_hash`), nunca ambos, así que una elección de donante que lee #sello - un donante
  elegido para su clase - necesidades su decisión propia en el clave y la semilla.

*VisionSet Escribe entrenar limas y corre ningún entrenador. Mezclando que un entrenador aplica por lote, con
pesos  pone a la pérdida, se queda el entrenador es, y una exportación no lo imita. La emisión
está leída y nunca escrito, y cada pérdida está consentida a con *`allow_lossy` antes de que cualquier cosa está
escrita.

| Razón | de | Decisión | de #Sello de operación | *Revisit cuando |
| --- | --- | --- | --- | --- |
| *MixUp | *`classification_tag` | *Deferred | la #sello de La imagen mixta es dos *weighted clases: una #sello blanda ningún escritor puede aguantar | El manifestar lleva un peso de #sello como una faceta de exportación, y un formato declara que  escribe uno, con un lector independiente |
| *MixUp | cajas, polígonos, máscaras, *rotated cajas, *keypoints | *Deferred | Cada objeto de ambas imágenes está dibujado en opacidad parcial. Escribiendo ambos conjuntos en peso lleno presenta un medios-objeto visible globalmente uno y cae el peso silenciosamente, el cual extiende #1250  regla que no la #sello blanda es silenciosamente *mapped a un duro uno | Tan encima, por objetar |
| *CutMix | *`classification_tag` | *Deferred | La #sello es dos clases  *weighted por área: una #sello blanda | En cuanto a *MixUp |
| *CutMix | *`bbox`, tarea *`detect` | **diseño Aprobado**, no implementado | Uno entrena el rectángulo del donante *pasted a la base. El donante boxea cortado en el borde de parche es *clipped, tan *`mosaic` clips en un borde de azulejo, y mantenido por un *`min_visible` regla; cajas de base cubrieron por el parche dentro del marco está mantenido entero o pasado por *`coarse_dropout` es mantiene fracción. Los objetivos son los formatos  declarando *`writes_composites`: *`ultralytics`, *`coco` y *`voc`. *`select_donors` Y *`MosaicSnapshot` control exactamente tres donantes, así que una seleccióndeun donantes y *snapshot, con su etiqueta clave propia, es el código nuevo bajo el mismo contrato | Implementó sólo a través de su asunto de seguimiento propio, bajo el plan de prueba bajo |
| *CutMix | polígonos, enmascara | *Deferred | Un polígono de base o la máscara bajo el parche tendría que ser cortada abajo a su parte visible, el cual la regla encima prohíbe; un polígono es también una red, los cuales no pueden aguantar el agujero un parche deja | Un por-etiquetar visible-o-*amodal marcador y una decisión que deja un paso cortado una #sello marcada a sus píxeles restantes; para polígonos, una geometría con agujeros o separa |
| *CutMix | *rotated cajas, *keypoints, caminos, 3#D #sello | *Deferred | *`mosaic`, el componiendo operación, les rechaza, así que ninguna regla coloca un donante  *rotated caja, *keypoint conjunto, camino o 3D #sello encima parte de una tela | Un *placement regla por geometría |
| Copia de caso-polígonos | de Paté, enmascara | *Deferred | (1) Ningún visible-o-*amodal marcador, así que un polígono de donante dibujado al alcance lleno  paté su *occluder  píxeles como el objeto. (2) Ningún caso-o-marcador de clase, así que una máscara puede ser una clase entera   región. (3) Un caso de base las portadas de paté tendrían que ser cortadas a su parte visible, el cual la regla prohíbe; un polígono no podría aguantar el resultado tampoco. (4) Escogiendo objetos de donante por clase lee #sello, y el tono aguanta uno *snapshot etiqueta | Tanto marcadores en la #sello, la decisión tajante encima, para polígonos una geometría con agujeros o partes, y un claves llevando una #sello *snapshot y un donante *snapshot cosecha |
| de Caso junto y paté, caja-*shaped | *`bbox` | *Deferred | El *pasted el rectángulo llevaría el donante  de fondo y cualquiera otro objeto *overlapping la caja, *unlabeled o en parte *labeled. Escogiendo qué caja de donante a paté lee #sello de donante, el cual necesita ambos *snapshots en uno clave | Un clave llevando ambos *snapshots, y un *overlap la regla para donante boxea aquello cruza el *pasted una |
| Caja-local fotométrico transforma | *`bbox` | **diseño Aprobado**, no implementado | Un *`reads_labels` operación sobre el existiendo *`ObjectSnapshot` que valores de píxel de los cambios dentro de cajas y mueve ninguna #sello, así que  es *`lossless`. Su plan entrega la totalidad de #motor-rectángulos de píxel, como *`dropout_rects` , y nunca una #sello.  Está declarado por qué  cambia, como el entero-imagen *ops es: *`recolors` para color o tono, *`obscures` para una calima, *`preserves` *otherwise | Implementado sólo a través de su asunto de seguimiento propio, bajo el plan de prueba abajo |

Por formato de exportación:

| Veredicto | de formatos |
| --- | --- |
| *`ultralytics`, *`coco`, *`voc` | Los formatos únicos que declaran *`writes_composites`, así que los objetivos únicos de la caja aprobada *CutMix. *`ultralytics` Clasifica coge no *MixUp o *CutMix |
| *`coco`, los polígonos y las máscaras | Mantiene *overlapping máscaras de caso, así que  sería el primer objetivo  de Copia-Paté una vez sus bloqueadores están sacados |
| *`segmentation-png` | Escribe un mapa de clase en qué un píxel dos reclamación de clases toma el más bajo *id, grabado bajo *`visionset.overlaps`. Un *pasted la máscara reescribiría propiedad sin una regla. *Deferred Con Copia-Paté |
| *`coco-panoptic` | Residuos un *overlap. *Deferred Con Copia-Paté |
| *`classification`, *`classification-dir`, *`cvat-images`, *`cvat-video` etiquetas | Ninguna #sello blanda. *MixUp Y *CutMix sería rechazado en cada uno |
| Cada otro formato | Ningún *`writes_composites`. Un *multi-paso de imagen sería rechazado como *`format_unsupported`, tan *`mosaic` es |

**Plan de prueba para una operación aprobada.** Los controles de aceptación de cada asunto de seguimiento al menos estos,
extendiendo el existiendo *goldens y enfocó pruebas:

- **Identidad.** Tonos de contenido determinista y anotación *ids en el *`mosaic` forma. Una receta
  sin la operación mantiene sus semillas, tonos, planes y versión de informe, byte para byte.
- **Cajas y consistencia de píxel.** El rectángulo la geometría transforma los jueces etiqueta en contra es el
   los patés de #motor del píxel o cambios: ambos leído uno *placement del plan, tan
  *`dropout_rects` está leído.
- **Oclusión y pérdida.** *`AugmentLoss` Récords sólo si una copia estuvo caída, así que diciendo una caja
  de donante *clipped en el borde de parche de una caja de base la totalidad mantenida bajo el parche significa extender lo.
  *`allow_lossy` Está requerido siempre que una caja es *clipped, cubierto o caído, y las cuentas consintieron
  a es las cuentas escritas.
- **Tren-apellido de donante único.** Ninguna validación o imagen de prueba es nunca un donante. Un grupo demasiado pequeño y una
  secuencia de holding de pliegue de tren los marcos son escribió negativas antes de cualquier escribir. El informe graba el
  donante *snapshot, y un *replay *re-lo deriva e informa un *`mismatch` *otherwise.

Nada en la mesa está registrado; hasta sus barcos de asunto, un diseño aprobado no es una operación
disponible.
