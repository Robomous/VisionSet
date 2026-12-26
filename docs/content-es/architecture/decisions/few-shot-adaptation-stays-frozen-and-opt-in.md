# Pocos-la adaptación disparada se queda congelada, y la formación no es ofrecida

Estado: **aceptado** ([#1751*](https://github.com/Robomous/VisionSet/issues/1751)). Esta página es el
resultado  de un estudio de viabilidad off-line. Ninguna formación, adaptador o barcos de despliegue; el banco
de ejemplo de la clase y sus sugerencias ([*annotations](../../annotations.md#class-example-banks)) se queda
una comparación congelada.

## La cuestión

Dado unos cuantos revisó ejemplos por clase, es mejor de comparar en contra les tan  son (congelados
*embeddings), a cabidos un adaptador ligero en los mismos vectores, o para afinar el *backbone?

## El protocolo

*`scripts/eval_few_shot_adaptation.py` Está corrido encima demanda y nunca en CI. Cada método ve los mismos
tiros, dibujados de *`--seed`.

- **Métodos.** *`prototype` (*cosine Al vector malo de una clase) y *`knn1` (*cosine-más cercano disparado) está
  congelado. *`adapter` Es un *softmax regresión en el congelado, normalizó vectores con una cuenta de
  paso fija, aprendiendo tasa y *ridge pena, así que  es determinista. *`fine_tune` Nunca es corrido.
- **Escape-rupturas seguras.** Los ejemplos llevan un grupo *id, una secuencia o una fuente. Un grupo es completamente en
  entrenar o en prueba, cada clase mantiene un grupo en cada lado, y los tiros de una clase vienen uno por
  el grupo antes de cualquier grupo da un segundo. El estudio también corre una ruptura aleatoria normal e informa
  cuánto  hincha *`knn1` (*`leaky_gain`).
- **Esfuerzo y recursos.** Las #sello necesitadas (los tiros cronometra clases), segundos aptos, *trainable parámetros
  y memoria de cumbre son en el informe. Memoria y tiempo aptos están medidos, así que no son separar de la
  comparación reproducible.
- **Licencia.** *`--license` Está leído con el *kernel  regla de admisión propia (*`license_verdict`), así que
  una licencia restringida o desconocida está informada como tal, no adivinado.
- **Puerta.** Un método otro que el *baseline es *`go` sólo si, en algunos dispararon cuenta,  bate
  *`prototype` en las mismas rupturas por más de *`--margin` (*default 0.02) con el fin más bajo de un 95%
  intervalo sobre el *paired diferencias encima cero. *`go` Significa un explícito, optar-en acción reculado por su
  evidencia propia, nunca un automático un.

## Qué  encontró

Vectores sintéticos (seis clases, grupos de cercanos-marcos duplicados; semilla 1751, 20 repite):

| Los tiros | Etiqueta | *`prototype` | *`knn1` | *`adapter` | *`adapter` sobre *`prototype` |
| --- | --- | --- | --- | --- | --- |
| 1 | 6 | 0.448 | 0.448 | 0.440 | -0.007 ± 0.012 |
| 3 | 18 | 0.632 | 0.546 | 0.612 | -0.020 ± 0.018 |
| 5 | 30 | 0.707 | 0.584 | 0.680 | -0.028 ± 0.020 |
| 10 | 60 | 0.731 | 0.574 | 0.716 | -0.015 ± 0.017 |

Una ruptura aleatoria normal hinchó *`knn1` exactitud por 0.42 sobre la ruptura de grupo, el cual es por qué sólo las
cuentas de ruptura del grupo. El adaptador nunca batió el prototipo congelado, y  cuesta un apto y
*`(d + 1) x classes` entrenó parámetros.

## La recomendación

- **Congelado *embeddings: va, y ya embarcó.** La comparación de prototipo es al menos tan bien como
  cualquier cosa cupo aquí y necesita nada entrenó. El banco  *re-*ranking es sin cambios.
- **Adaptador ligero: no-ir por ahora.** Ningún beneficio medido sobre el *baseline.  Vale correr otra vez
  en los vectores propios de un equipo con *`--features` (variedades *`vectors`, *`labels`, *`groups`) antes de que cualquiera
  lo ofrece.
- **Afinando: no-ir.** No fue medido:  necesita *backbone pesos y un entrenando *runtime
  *VisionSet no tiene, y  entrenaría los parámetros del modelo entero en contra unas cuantas #sello. Su
  eje de licencia necesitaría un *permitted veredicto antes de cualquier carrera.
- **No formación automática y ningún despliegue**, ahora o como consecuencia de esta página.

## Límites

Los vectores son sintéticos, así que esto valida el protocolo y la puerta, no cualquier modelo. Un real
*embedding el modelo puede separar sus clases de manera diferente; el guión toma vectores reales de modo que la reclamación puede
ser probada sin cambiar el estudio.
