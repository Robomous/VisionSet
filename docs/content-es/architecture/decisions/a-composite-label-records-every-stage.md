# Un *composite la #sello graba cada fase

Estado: **aceptado** ([#1583*](https://github.com/Robomous/VisionSet/issues/1583)). Implementado y en vigor.

Una #sello hecha por una tubería - la caja de un detector apuntando un *segmenter - nombres cada modelo que
*shaped lo, no sólo el último.

## Decisión

- La inferencia de existir récord, *`InferenceProvenance`, obtiene *`components`: una lista ordenada de
  fases, cada cual con su función, modelo *id y revisión, tarea, clase puntual, #motor y parámetros.
- La última fase es el  aquello produjo la #sello.  Empareja el récord  propio *`model_id` y
  *`model_revision`, así que cada lector que sabe el récorddemodelo solo todavía lee el autor
  derecho.
- Un *composite el récord ha al menos dos fases y cada función parece una vez. Una lista vacía es un
  modelo solo .
- *`parameters` Control sólo *replayable valores como un umbral o un límite. Nombres que sugiere un
  textopuntual, libre o un *credential está rechazado, y valores de serie son cortos *tokens, así que un puntuales
  los contenidos y un secreto no pueden lograr el récord.
- El origen de una propuesta lleva las mismas fases con la conexión que corrió cada cual, y va *stale
  cuándo cualquiera de ellos cambios.

## Qué no cambia

- No *schema el cambio a emisión manifiesta. El récord no es un manifestar campo, así que ninguna emisión *hash
  y #ninguno movimientos de verificación.
- Una filademodelo solo mantiene su *id. Un récord  *id está derivado de su contenido, y un vacío
  *`components` queda fuera de qué es *hashed.
- Migración 34 es aditivo: una columna, ningún *backfill, ningún reescribir. Una #sello más vieja No tiene ninguna fase
  porque ninguno estuvo grabado, no porque  tuvo ninguno.
- Sacando una conexión todavía destruye una configuración, no obrar: cada fase está copiada al
  récord, nunca *referenced.

## Por qué no un segundo récord

Una entidad de tubería separada daría cada lector dos sitios para buscar quién hizo una #sello y
dos *lifecycles para mantener en paso. Las fases son hechos  aproximadamente una #sello, almacenó una vez por valor
distinto como el resto del récord, así que  pertenecen encima lo.
