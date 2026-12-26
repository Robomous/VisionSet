# Un *bulk la confirmación está grabada como uno

Estado: **aceptado** ([#1455*](https://github.com/Robomous/VisionSet/issues/1455)). Implementado y en vigor.

Manteniendo las #sello de un modelo encima muchos enmarca inmediatamente sin mirar en ellos monta el mismo borde unos
paseos de persona encima un marco, *`pre_labeled → annotated`, y nada más. Nunca es grabado como
reseña, las #sello se quedan el modelo es, y cada marco  mueve está marcado tan movido por él.

## La regla

*`JobService.confirm_pre_labeled` Es el implementación, y RESTO, el CLI y *MCP cada llamada él
una vez por trabajo. Él:

- Movimientos cada *`pre_labeled` marco del trabajo por *`AssetAction.CONFIRM`  borde, a través de la misma
  mesa de transición *`mark` consulta, en una transacción;
- nunca escribe una #sello, tan *`provenance: "model"`, *`model_ref` y *`confidence` sobrevive sin cambios
  al tronco cuándo el lote completa;
- sellos *`annotation_job_asset.bulk_confirmed` en el mismo *guarded escribir como cada movimiento, y cada
  movimiento más tardío en el marco lo aclara. *`BatchAssetOut.bulk_confirmed` Lo publica.

*`min_confidence` Angosta cuál enmarca movimiento; no cambia lo que un marco movido dice. Un marco
sin #sello, o con uno un modelo no escribió, nunca movimientos: confirmándolo grabaría un
juicio de algo el modelo no produjo.

## Qué  gobierna fuera

- **Aterrizando *`accepted`.** *`review_pending → accepted` Es un *reviewer tomando obra entregada. Un *bulk
  llamada que escribió *`accepted` alegaría una reseña nadie actuó, y *`job mark --help` una vez
  ofrecido exactamente que elección sin firmarlo era *unreachable de *`pre_labeled`.
- **Reescribiendo *provenance.** Girando las #sello a *`human` unos, o dándoles un nuevos
  *`model_ref`, borraría el graba aquello dice que un modelo les dibujó.
- **Un estado de progreso nuevo.** *`bulk_confirmed` Es una marca en la fila, no un séptimo *`AssetProgress`.
  Un estado nuevo cambiaría *`SETTLED_PROGRESS`, *`PROMOTABLE_PROGRESS`, cada mesa de transición, la
  matriz de capacidad y la copia de cada cliente de ellos, para decir algo una marca ya dice; y el
  marco  *lifecycle después de un *bulk la confirmación es exactamente un *`annotated` el marco es.
- **Una segunda ortografía del borde.** El navegador es por-enmarcar **Confirmar #sello** y el *bulk la llamada
  es un borde  en uno somete. Un *bulk ruta que licitud decidida para él iría a la deriva de él.

## Qué iría incorrecto sin él

El CLI sólo podría resolver un *pre-*labeled lote un *`job mark` a la vez, así que el *workaround era un
bucle de concha que grabó nada sobre haber sido uno: un marco resuelto por un bucle encima 95 *ids leído
exactamente como un marco una persona abrió, mirado en y confirmó. Dando que *workflow una puerta nombrada
hace su uso grabó, en el marco, para mientras las estancias de marco donde el *bulk la llamada lo puso.
La marca es un-*sided:  dice el *bulk la llamada movió el marco, y su ausencia prueba nada,
desde un por-bucle de marco es todavía posible.

## Qué no decide

Un *bulk confirmación cuentas quietas como la confirmación de la persona para la cruz-regla de lote (#1211,
#1212): alguien escogió estar detrás de aquellas #sello, y un reemplazando *pre-etiquetar corrido en otro
lote les deja sólo. La emisión manifiesta  no todavía grabar qué miembros estuvieron confirmados
al por mayor; la marca se mantiene a base de la fila de trabajo, así que  es visible mientras el lote está listado, no en un
artefacto publicado.
