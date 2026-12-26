# Dónde unas carreras de modelo no es donde  provino

Estado: **aceptado** ([#870*](https://github.com/Robomous/VisionSet/issues/870)). Implementado y en vigor.

*`ModelOrigin` Dice donde un modelo provino.  Dice nada aproximadamente dónde  ejecuta, y ninguna
superficie lo puede tratar como si  hizo.

## Dos hachas

```text
origin      where the artifact came from
execution   what machine runs it
```

 Son independientes. Un artefacto de cualquier origen en principio podría ser corrido por el *VisionSet
servidor o por un navegador, y el mismo artefacto puede ser ambos  en dos despliegues diferentes.
Colapsándoles produce una regla que es bien para hoy  filas e incorrectos para el próximos un - la
clase peor, porque nada falla hasta que alguien añade un modelo que lo rompe.

## La misma equivocación, ya hecho una vez

Esto no es hipotético aquí. *`usableConnection()` Una vez seleccionó una conexión por pedir sólo
si  estuvo a punto. Un *workspace de quién una conexión lista el texto contestado apunta por tanto
envió cada punto-clic puntual a él, y el servidor rechazó cada cual uno *truthfully: una herramienta ofrecida
dónde  podría nunca obra, una negativa a la vez.

El fijar era para leer la capacidad declarada en vez de inferirlo. Leyendo un origen como una
ubicación de ejecución es la misma inferencia con un campo diferente, y  falla la misma manera.

## Qué esto prohíbe

- Leyendo cualquier *`ModelOrigin` miembro como declaración aproximadamente dónde la ejecución pasa;
- derivando una ubicación de ejecución de un modelo *id, una remisión de modelo, o un nombre;
- un tipo cuyos miembros mezclan las dos hachas, de modo que un campo tiene que contestar ambas cuestiones;
- ofreciendo o *withholding un control basó encima origen cuándo la cuestión real es capacidad  - ver
  el [capacidades *contract](../backend/inference.md).

## Qué para leer en cambio

Pedir la cosa que sabe. Si el servidor puede hacer algo es la conexión  está declarado
capacidad. Si este navegador puede hacer algo es el anfitrión   *runtime, el cual tampoco ofrece un
objetivo o  no - ver
[inferencia de navegador es anfitriona-*injected](browser-inference-is-host-injected.md). Tampoco la respuesta está
adivinada de un identificador.

Una anotación salvada  *`model_ref` es la identidad propia del modelo, y se queda estable *whichever
la máquina lo produjo. Aquello es deliberado: una anotación *outlives el *runtime aquello lo hizo, y
dos máquinas que corren el mismo modelo lo tendría que atribuir *identically. Dónde  corrió es un hecho
separado, aguantado en *`inference.runtime`; allí *`browser` es la reclamación del cliente de escritura, el cual el servidor
no puede verificar.
