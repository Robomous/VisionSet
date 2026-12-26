# Una ruptura de secuencia corta bloques contiguos

Estado: **aceptado** ([#1456*](https://github.com/Robomous/VisionSet/issues/1456)). Implementado y
en vigor.

Los marcos dibujados de un clip es cercano-copias de sus vecinos. Un partido aquello les coloca uno por uno
pone vecinos en tren y en validación o prueba, y los números de evaluación salen
optimistas. Una receta de ruptura puede por tanto cortada cada fuente ordenada a bloques contiguos y mantener
cada totalidad de bloque en una pliega.

## La regla

*`SplitRecipe(group_by="sequence", block_size=N)` Cortes cada **secuencia** unos controles de emisión - un
clip importado en el navegador o descodificado en el servidor, y cada cual escáner o imagen importados secuencia - en la
verja de #puesto propia de aquella fuente: #puesto *`p` pertenece para bloquear *`p // N` de su fuente. Cada ventaja dibujada en uno bloquea
es uno parte unidad, y las unidades son *keyed por *`sha256(seed:block:source:index)`, ordenados por aquel claves
y *apportioned por resto más grande, exactamente tan grupo-unidades de #sello son. Una ventaja en ninguna secuencia es
una unidad de su propio. Los bytes idénticos unen cada unidad  aparecen en, como siempre tienen.

- **Un bloque nunca *straddles un pliegue.** Dos #puesto vecinas de una fuente sientan en pliegues
  diferentes sólo dónde uno bloquea fines y el próximos empieza. El informe de ruptura cuenta aquellos pares como
  *`sequence_boundaries`.
- **Los bloques están fijados por #puesto, no por qué los controles de emisión.** Añadiendo o sacando un marco nunca
  mueve la frontera de otro bloque. Qué pliegue unas tierras de bloque en todavía puede cambiar cuándo el número de
  cambios de unidades, exactamente como el grupo es puede, porque las fracciones son *apportioned sobre la cuenta.
- ***`block_size` Está requerido y tiene no *default.** El bloque que mantiene los vecinos aparte depende en
  la tasa de extracción y encima qué rápidamente los cambios de imágenes; un *default sería una suposición aplicó
  silenciosamente a cada clip.
- **Un cortado que no puede ser sincero está rechazado en publicación**, con *`SEQUENCE_SPLIT_REFUSED`: un
  dónde ninguna ventaja sienta en una secuencia, el cual cortaría marco por marco bajo una receta que promete no
  a, y un dónde los bloques dejan un pliegue con una fracción positiva vacía, porque las secuencias
  son demasiado cortas para la medida de bloque. Otras recetas mantienen su regla que un corte  *shortcomings es
  avisos.
- **Las #puesto un corte lee está congelado al manifestar.** Una secuencia importada es ya listada
  en *`sources`; un marco de vídeo lista su *`clip_frames` bajo esta receta, en manifestar versión 15, así que
  los pliegues son *recomputed del documento sólo. Una emisión bajo cualquier otra receta mantiene los
  bytes y la versión  tuvo.

## Qué esto prohíbe

- Colocando los marcos de uno bloquean en dos pliegues, para cualquier semilla, fracción u orden de entrada;
- fronteras de bloque computaron de las #puesto una emisión pasa para aguantar, el cual  dejaría comisariar
  un marco mueve cada bloque más tardío;
- un *default medida de bloque, o uno inferido del clip;
- editorial una secuencia partida que hojas un pliegue pedido vacío, o aquello tiene ninguna secuencia para cortar;
- leyendo ocurrencias vivas, más que el manifestar, para cortar una emisión publicada. La
  ruptura-informe de escape corta nada, así que  les puede leer.

## Qué iría incorrecto sin él

Un por-la ventaja partida de una hojas de clip docenas de los pares vecinos a través de pliegues y validación
aguanta cercanos-copias de entrenar marcos. Una #sello de grupo por clip fija que sólo para muchos clips: un
clip debajo uno etiqueta totalidad de tierras en un pliegue solo, el cual es no partido en absoluto. Los bloques computaron del
 aguantó las #puesto harían los pliegues de cada bloque más tardío dependen en qué marcos estuvieron comisariados
fuera. Un *defaulted medida de bloque, o un pliegue de validación vacío publicado con un aviso, produciría
un partido que escape de carices-seguro y no es.

## Dónde las #puesto provenidas

Las #puesto de marco de un clip provienen una importación de vídeo: uno hecho en el navegador, o uno descodificado en el
servidor por el descodificador de sistema opcional
([Un descodificador de servidor es un sistema opcional  *program](a-server-decoder-is-an-optional-system-program.md)).
Ambos llenan el mismo vídeo-sesión de importación, tan tampoco está seguido por *`--group-by sequence --block-size N`
para una ruptura sincera sobre un clip. Los marcos extrajeron fuera de *VisionSet y *ingested como *stills llevar ninguna
#puesto y no es una secuencia; el remedio allí es uno capta grupo por tramo del clip y
*`--group-by group_label`.

## Límites sabidos

Pares vecinos en fronteras de bloque pliegues de cruz quieta; el informe les cuenta más que
caer marcos para abrir un vacío. La fuente de un clip es un por-proyectar *id, así que un *re-importación a un fresco
*workspace es una secuencia nueva y puede ser cortado de manera diferente.

Ve [*Releases](../../releases.md#keeping-a-sequences-neighbours-apart) para el comportamiento y el
informe.
