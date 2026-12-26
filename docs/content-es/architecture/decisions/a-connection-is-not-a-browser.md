# Una conexión no es un navegador

Estado: **aceptado** ([#870*](https://github.com/Robomous/VisionSet/issues/870)). Implementado y en vigor.

Un [*`InferenceConnection`](../backend/inference.md) describe un modelo **el *VisionSet máquina
de servidor puede correr**. *`ConnectionType.LOCAL` Significa local a aquella máquina, y nunca significa local
a un navegador. Un modelo que las carreras en alguien es navegador no es representado como fila de conexión, no
es dado un *`setup_state`, y no es escrito al *workspace en absoluto.

## Qué el tipo posee

*`local` No es una #sello.  Es el punto de entrada  a un ente de servidor-estado de lado:

- donde Los pesos #se mantienen disco, y el *cache aquello les mantiene;
- la descarga que les pone allí, y la integridad comprueba aquello dice que llegaron intacto;
- *`setup_state`, el cual es cómo cada superficie pide si la conexión puede ser utilizada todavía;
- aparato y precisión;
- resolución de proveedor, y el grupo que mantiene un proveedor cargado vivo entre peticiones;
- el servidor-imagen de lado-*embedding *cache que marcas un segundo clic en la misma ventaja barata.

Todo de él es ***workspace-*scoped y persistió**. Uno rema, una respuesta, compartido por todo el mundo quién
abre que *workspace.

## Por qué un navegador no puede ser descrito que manera

Si un modelo puede correr en un navegador es un hecho  aproximadamente un perfil de navegador encima una máquina.
 Depende encima lo que aquel navegador ha almacenado, qué ejecución *backends  expone, y cuánta
memoria  puede ahorrar. Dos personas en el mismo *workspace discrepa. Una persona en un portátil y la misma
 persona en un *desktop discrepa. El mismo navegador, en una ventana privada, discrepa con
él.

 hay por tanto ningún valor sincero para *`setup_state` para tomar. Cualquier cosa una fila dijo,  sería
derecho para como máximo un lector, y cada otro lector sería dicho que un modelo está a punto cuándo
no es - o que  falta cuándo  está sentando en su propio *cache. El fallo no es
cosmético: *`setup_state` es lo que el editor consulta antes ofreciendo la herramienta, así que una respuesta
incorrecta tampoco esconde una capacidad laborable u ofrece un control que no puede ser *honored.

## Qué esto prohíbe

- Añadiendo un *`browser` miembro a *`ConnectionType`;
- un *nullable *`connection_id` en una sugerencia, de modo que "ninguna conexión" puede significar "el navegador";
- una fila de conexión sintética que está en para "este aparato";
- cualesquiera escriben al servidor que graba lo que un navegador tiene o puede hacer;
- leyendo *`setup_state` como una respuesta aproximadamente cualquier cosa otro que el servidor.

Registro en una #sello que su modelo corrió en un navegador es un hecho  sobre aquella #sello, y dice nada
aproximadamente lo que cualquier navegador tiene o puede hacer.

## Qué controles en cambio

La capacidad está declarada por el anfitrión en *runtime, no por una fila - ver
[inferencia de navegador es anfitriona-*injected](browser-inference-is-host-injected.md). Las dos clases de
contestar cumplir en una forma, el cual es [pidiendo no es *sending](asking-is-not-sending.md).
