# Unos controles de banco de ejemplo de clase remisiones, nunca copias

Estado: **aceptado** ([#1748*](https://github.com/Robomous/VisionSet/issues/1748)). El *kernel la mitad
está vigente: el ámbito, el puerto, el *`class_example_bank_entry` mesa (migración 40) y
*`ExampleBankService`. Sin descanso, CLI o *MCP la superficie lo lleva todavía.

Los ejemplos mejores de una persona de una clase vale mantener a través de sesiones: las pocas cajas que espectáculo
lo que un *`sign` es, y las pocas regiones que decir qué no es. El banco les mantiene sin nunca
acaeciendo una segunda copia de las #sello.

## La regla

- **El tono es *`(project, schema_version, class)`.** Un *schema el cambio empieza un banco vacío; nada
  está llevado encima, porque una clase significa lo que su versión dice.
- **Una entrada es una remisión .** Unos nombres positivos su anotación, ocurrencia y la revisión de
  la anotación, el contenido de la ventaja *hash y, cuándo uno está almacenado, el tono de su región *embedding con
  el modelo *id, revisión y *preprocessing *hash. Un negativo es la declaración explícita de una persona,
  *keyed por ocurrencia y su revisión como [*`ExampleService`](../../annotations.md#positive-and-negative-examples)
  lo define, y nunca es inferido de un marco sin una #sello. Estancia de vectores en
  [el *embedding *store](dataset-embeddings-are-server-side-vectors-keyed-by-content.md).
- **La obra confirmada única es elegible.** El *embedding la regla de confirmación del servicio aplica: una persona
  confirmó la ventaja y nadie escribieron a él desde entonces, y ningún trabajo lo aguanta *`pre_labeled`.  Hereda
  que el punto ciego de la regla: las anotaciones llevan ningún *timestamps, así que una #sello añadida o editado sin un
  movimiento de progreso no es visible a él. El *dataset-*lifecycle-destreza de seguridad lista cruz narrada-vacíos
  de lote que no es resuelto.
- **Un positivo es uno por anotación.** Nombrando una anotación ya amontonada, a través de otra
  ocurrencia de su ventaja, es un *skipped duplicado, y el primer nombrado gana. Una anotación seguida
  está amontonada sólo en la ocurrencia su pista observa él en (*`ANNOTATION_NOT_AT_OCCURRENCE`
  *otherwise), así que la ocurrencia de la entrada y su grabado *embedding el tono no puede discrepar.
- **Los límites son constantes .** *`MAX_BANK_POSITIVES` Y *`MAX_BANK_NEGATIVES` es 50 cada cual. Un añadir aquello
  pasaría uno está rechazado totalidad  con *`CLASS_EXAMPLE_BANK_FULL`.  hay no desahucio automático.
- **La revisión es un puro *hash.**  Cubre el alcance y el tono de cada entrada, revisión, ventaja *hash
  y *embedding tono, en la fuente de orden *id, #puesto, ocurrencia *id, entonces anotación *id o
  revisión negativa. Aquel orden es total, así que orden de inserción nunca espectáculos, y ningún reloj o el
  número aleatorio lo alimenta. Añadiendo una entrada aguantada otra vez es un no-*op; añadiendo o sacando un lo adelanta.
- **La contradicción es #1733 es, con sus límites.** Un negativo está rechazado, y más tarde informó
  *`contradicted`, sólo cuándo una #sello de la clase ha exactamente geometría igual, o cuándo el marco
  entero está declarado y la ventaja lleva cualquier #sello de la clase. Una caja movida por un cabello o completamente
Dentro de un *labeled el objeto está aceptado. El control también ignora la #sello  *schema versión, el cual es
  conservador: una #sello de la clase bajo otra versión todavía contradice un entero-enmarcar
  negativo. Esto es un límite sabido , no cambiado aquí.
- **El banco nunca sigue las #sello.** Editando o eliminando una anotación, o retirando su
  marco, cambia ninguna entrada. *`check` Informes cada entrada que está editado, eliminado, retirado o
  contradicho, y también cuándo la ventaja de un marco o su contenido *hash es ya no el amontonado
  (informado *`edited`; una ventaja desaparecida es *`deleted`). Un cambio de una #sello  *provenance sólo no
  cambia su revisión, así que no es *stale. *`snapshot`, El cual regresa un valor congelado, cria *`EXAMPLE_BANK_STALE` más que
   mano fuera de un *stale banco. Sólo *`remove` toma una entrada fuera, y un *refresh es un sacar entonces un
  añadir.
- **Un leído-modificar-escribir es atómico.** Un añadir o sacar toma la tienda es escribe cerradura primero y
  valida elegibilidad, duplicados e interior de límites él, así que dos añade en una #hueco puede no ambos
  tienen éxito.

## Almacenamiento

Uno somete, *`class_example_bank_entry`, *cascading del proyecto sólo. La ocurrencia, ventaja y
columnas de anotación tienen no tono extranjero, tan lo que un *stale nombres de entrada pueden desaparecer sin la
entrada que va con él ([*persistence](../../persistence.md)).  Aguanta no *blob.

## Qué  gobierna fuera

Una entrada que copias la geometría de una #sello como fuente de verdad, un vector mantenido en el banco, una
póliza de desahucio que gotas la elección de una persona silenciosamente, un *snapshot que tranquilamente sirve *stale
evidencia, y un banco que sobrevive un *schema cambio como si la clase no había movido.
