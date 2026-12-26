# Una vista salvada graba su evidencia y nunca *recomputes

Estado: **aceptado** ([#1783*](https://github.com/Robomous/VisionSet/issues/1783)). En vigor en
*`kernel/domain/curation_view.py`, *`CurationViewService` y el
[*curation *views](../../curation.md) encima RESTO, el CLI y *MCP.

Un ***curation la vista** es un proyecto  está nombrado cuestión sobre *curation evidencia: uno de las
computaciones el *kernel ya tiene, su alcance, y #cada @knob  toma.  Mantiene revisiones
inmutables, y una revisión que controles un resultado graba lo que aquel resultado estuvo computado de.

## La regla

- **Una vista envuelve, nunca *reimplements.** Cada llamadas amables una computación de existir (*analytics
  selecciones, el *analytics reseña *queue, el preestreno de subconjunto, duplicados cercanos, escape de ruptura)
  y valida sus parámetros con el modelo de consulta propia de aquella computación. Una vista puede pedir
  nada la computación rechazaría, y añade no puntuar de su propio allende la reseña *queue es
  declaró pesos.
- **El almacenado *spec está normalizado.** Cada *default está escrito a él antes de que  está almacenado, así que un
  *spec salvado hoy significa la misma cosa bajo una complexión con otro *defaults, e igual *specs tiene
  bytes canónicos iguales.
- **Una revisión es inmutable.** Revisando, corriendo y congelando cada añadir una revisión; ninguno edita uno.
  *`query` Las revisiones son *rerunnable; *`frozen` unos mantienen un resultado ordenado, y corriendo una vista cuya
  revisión más nueva está congelada está rechazado más que silenciosamente reemplazándolo.
- **La evidencia está grabada, entonces comparado, nunca *refreshed encima leído.** Una revisión computada almacena
  la revisión de evidencia del alcance, la identidad del algoritmo y, para un amable aquello lee vectores, la
  identidad de los vectores  leyó, cada leído antes de que y después de la computación; una carrera cuya
  evidencia movida en entre está rechazado más que almacenó. La lectura compara cada cual con su valor actual e informa
  *`fresh`, *`stale` o *`missing`. Nada *recomputes hasta que alguien pide una carrera o una congelación.
- **Estado de reseña es la vista   propio.** Un elemento  *`pending`, *`reviewed` o *`skipped` se mantiene a base de la
  vista y escribe a través de a nada: no una #sello, el progreso de una ventaja, un trabajo, un *dataset o una
  emisión.
- **Una vista es proyecto -*scoped.** La vista de otro proyecto lee como no encontrado, un *spec nombrando otro
  proyecto  *dataset o la emisión está rechazada, y eliminando una vista elimina sólo la vista.

## Por qué no *recompute encima leído

Una vista que *refreshed él siempre que  estuvo abierto asomaría una lista diferente a la persona
quién lo salvó y la persona quién lo lee mañana, con nada diciéndolo movió. Revisando una lista
que *reorders debajo  pierde obra. Informando *staleness mantiene el resultado el *reviewer sierra y
dice por qué  puede ya no control; la persona decide cuándo para  correrlo otra vez.

## Por qué no escribir decisiones de reseña a través de

Un *curation #sello de nombres de la lista y ventajas, así que marcando un elemento revisó podría *plausibly confirmar una
#sello, *skip un marco o ajustar un trabajo. Cada uno de aquellos tiene su propio *lifecycle, puerta y estela
de auditoría, y una segunda ruta a ellos de una lista salvada  *bypass todo tres. Una vista graba que
una persona miraba; obrando en qué  vieron estancias con las operaciones que propios lo.

## Por qué el *spec está almacenado y no sólo el resultado

Una lista congelada sólo no puede decir si  es actual, y una consulta almacenada sólo no puede decir qué
alguien revisó. Manteniendo el normalizó *spec junto al resultado, con la evidencia digiere, es
qué deja la misma fila contesta ambos:  reestrena al mismo resultado mientras los controles de evidencia, y
 asoma qué parte movida cuándo él  no.
