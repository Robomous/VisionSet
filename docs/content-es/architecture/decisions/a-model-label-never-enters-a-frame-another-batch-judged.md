# Un modelo  *pre-etiquetar nunca introduce un marco otro lote juzgó

Estado: **aceptado** ([#1801*](https://github.com/Robomous/VisionSet/issues/1801)). Implementado y en vigor.

Un marco puede sentar en varios lotes abiertos, y el trabajo de cada lote mantiene su progreso propio para él. Un modelo
*pre-la #sello escribe está admitido encima el progreso de un trabajo sólo, así que  podría aterrizar en un marco que la persona de otro
lote ya había juzgado, después de una #sello allí estuvo eliminada de este lote. Completando un
lote no lo promueve, tan igual podría pasar entre el dos: el lote está completado, el
marco es *emptied y *pre-*labeled en otro lugar, y promoviendo el lote lleva la #sello del modelo al
 *dataset como juzgó.

## La regla

Un modelo es primero escribir a un marco está rechazado (*`confirmed_elsewhere`, pedido con
*`first_write_into`) cuándo otro lote aguanta que marco en *`annotated`, *`review_pending` o
*`accepted` y cualquiera:

- Que el lote es **todavía abierto** y una persona está estampada movimiento  puesto el marco allí. Un estatal sembrado en
  aprobación que nadie movió es nadie es confirmación ; o
- que el lote está **completado** y el marco no **es en el proyecto  *dataset**. Unas cuentas estatales
  sembradas aquí, porque completando el lote es alguien  estando detrás lo, como en la ruta
  de reemplazar.

Un marco el otro lote *`skipped` nunca es rechazó: el ascenso lo deja detrás.

- La puerta, *`AnnotationService.enter_unreviewed`, residuos él con *`AssetNotWritable`.
- Un *pre-etiquetar corrido pasa tal *bare marco encima antes de que  pide el modelo, y cuentas él en
  *`assets_protected`. Un marco que ya lleva las #sello nunca fue un objetivo y no es contado.
- Este trabajo  propio más temprano escribe no **se lo** disculpa. La ruta de reemplazar deja un trabajo rehace sus #sello
  propias escritas después de una confirmación; un primero escribir tiene ninguno, y una persona es elimina aquí es un
  estampado escribe aquello dice nada aproximadamente lo que el otro lote juzgó.

## Por qué *dataset la afiliación es la línea

Qué la regla impide es un ascenso que admite una #sello nadie juzgó. El ascenso añade los marcos
el *dataset no aguanta todavía, así que un lote completado puede todavía  que exactamente mientras el marco es
exterior lo. Una vez el marco es en, el lote tiene nada dejó para admitir, y rechazando más allá giraría
 los marcos de cada lote completado a permanentes no-ir tierra, incluyendo un una corrección más tardía
*emptied de modo que  podría ser *labeled otra vez. La afiliación está leída en la misma transacción como el
escribir, y sólo cuándo un lote completado aguanta uno de los marcos.

## Qué  gobierna fuera

- **Rechazando el eliminar en cambio.**  Protegería el juicio de la persona en su fuente, pero
   logra cada superficie que elimina #sello y comportamiento de cambios para personas, no para un modelo.
- **Invalidando el juicio del otro lote.**  Necesitaría un estado de progreso nuevo o un borde
  de invalidación nuevo, y la copia de cada cliente de ellos.
- **Reconciliando los dos trabajos' progreso.** Nada más sobre *overlapping cambios de lotes.

## Aceptó límites

- **Un marco ya en el *dataset.** Un lote completado ya no lo rechaza. El *dataset es una
  proyección viva de las #sello, así que un *pre-#sello en tal marco, una vez *emptied, es en el *dataset
  apenas  está escrito, antes de que cualquiera lo juzga. Editorial está rechazado con
  *`RELEASE_HAS_UNREVIEWED_WORK` mientras el lote que escribió  es abierto, a no ser que la visita pasa
  *`allow_unreviewed`. Completando que impulsos de lote la negativa: un *`pre_labeled` el marco tiene que ser
  resuelto primero, pero moviéndolo a *`skipped` mantiene la #sello, y una emisión más tardía entonces incluye él
  sin consentimiento
  ([qué una emisión ve del *trunk](../../datasets.md#what-a-release-sees-of-the-trunk)).
  Tomando el marco fuera del *dataset y promoviendo el lote completado otra vez lo pone atrás con
  cualesquier #sello él entonces controles.
- **Un marco otro lote abierto sólo sembró *`annotated`.** Un lote cortado sobre un marco que lleva la #sello de una
  persona, entonces un eliminar y un *pre-#sello en otro lote, todavía aterriza la #sello del modelo
  allí, y el primer lote puede completar y promover él sin cualquiera habiendo mirado.

## Qué no decide

Una **persona** que elimina o editando, en un lote, etiqueta otro lote confirmó es todavía no
reconciliado; tampoco es el confirmar-*versus-raza de vista. Ambos están listados en el
*`dataset-lifecycle-safety` guiaje. Esta regla sólo para un modelo de escribir donde una persona
en otro lugar ha ya decidió.
