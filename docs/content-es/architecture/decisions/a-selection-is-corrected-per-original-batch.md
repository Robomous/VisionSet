# Una selección está corregida por lote original

Estado: **aceptado** ([#2027*](https://github.com/Robomous/VisionSet/issues/2027)). En vigor en
*`kernel/domain/correction.py`, *`CorrectionService` y el
[corrección de un *selection](../../batches.md#correcting-an-analytics-selection) encima RESTO, el CLI,
*MCP y el navegador.

Un *analytics la selección está hecha sobre un *dataset o una emisión, así que sus ventajas pueden provenir varios
lotes. Un lote de corrección corrige exactamente uno récords y lote completados él en
*`parent_batch_id`.

## La regla

- **Un lote de corrección por lote original.** El lote original de una ventaja es el cuyo
  ascenso último puesto él en el *dataset, el cual el *dataset  récords de registro del cambio y
  *`promoted_by_batch_id` espectáculos. Cada corrección nombra que lote como su padre.
- **Una ventaja que no puede ser corregido queda fuera, y contó.** El primer de estos aquello aplica
  es la razón:  es ya no en el *dataset (*`not_in_dataset`), ningún ascenso está grabado para él
  (*`no_original_batch`), o un lote del proyecto que no es *`completed` ya lo aguanta
  (*`in_open_batch`). Nada está caído sin una razón.
- **Unas ventajas de nombres de la selección.** Uno logrado en varias ocurrencias de marco está corregida una vez.
- **El plan y la creación son uno *derivation.** El plan dice que qué sería creado, bajo
  qué nombres, qué queda fuera y si creando está aceptado. Creando lo deriva otra vez bajo
  la tienda es escribe cerradura y escribe cada lote o ninguno.
- **Ninguna emisión está escrita.** Seleccionando de una emisión corrige el *dataset  #sello actuales.

## Qué  prohíbe

- Un lote de corrección sin un padre, o con un padre que está para varios.
- Un cliente que sale para él cuál seleccionó las ventajas son corregibles.
- Creando un segundo lote abierto sobre las mismas ventajas por enviar una selección dos veces.

## Por qué no un lote para la selección entera

No necesitaría ningún padre o muchos. Con ninguno, el récord de qué estuvo corregido está perdido exactamente
dónde una corrección existe para  mantenerlo. Con varios, cada lector de apellido tendría que manejar un
conjunto, y qué padre una ventaja provino todavía tendría que ser mirado arriba.

## Por qué una ventaja en un lote abierto queda fuera

Las #sello pertenecen a la ventaja, así que dos lotes abiertos encima uno enmarca editar las mismas #sello mientras cada cual
mantiene su progreso propio, y nada reconcilia el dos. El lote abierto es ya el sitio para
corregir aquel marco. La misma regla hace un repetido envía *harmless: el los lotes de primer un son abiertos.

Una corrección normal de un lote, *`BatchService.create_correction`, no aplica esta regla. Una
persona quién nombra un lote y sus marcos ha decidido; una selección está encontrada por una medida.

## Por qué la elegibilidad está juzgada otra vez

Otro cliente puede sacar una ventaja, o abrir un lote encima lo, entre el plan y la creación. El
resultado por tanto repite qué quedó fuera, y puede diferir del plan asomado antes de que lo.
