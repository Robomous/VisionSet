# El *MCP inicios de servidor sin un *workspace

Estado: **aceptado** ([#1457*](https://github.com/Robomous/VisionSet/issues/1457)). Enmienda el
[*MCP *guide](../../mcp.md)  regla más temprana que *workspace la creación nunca es ofrecida a un agente.

## La regla

***`visionset mcp` Inicios cuándo el sitio  resuelve aguanta no *workspace todavía, y una herramienta,
*`init_workspace`, crea el *workspace allí.** Tres consecuencias aguantan juntas:

- **Un servidor que las salidas es un fallo  el cliente recuerda.** Claude Código informa un servidor que
  salidas como fallados, asoma ninguno de su *stderr, y *caches el fallo para quince minutos, así que
  "no un *workspace, corridos *`visionset init`" nunca logró el agente y un *`visionset init` la carrera
  después cambió nada. El servidor por tanto nunca sale por esta razón. Cada otra herramienta
  contesta *`NOT_A_WORKSPACE`, cuya pista nombra *`init_workspace`, y una llamada hecha después del
  *workspace existe obras sin retomar, porque el servidor abre el *workspace por llamada.
- **El *pre-vuelo estancias abiertas para todo aquello no es "nada allí".** Un *workspace aquello
  existe es todavía abierto (y emigrado) antes de los inicios de servidor, y una ruta que es una lima, una
  copia de seguridad, una base de datos corrupta o un *workspace de una versión más tardía fines quietos en una terminal con
  una sentencia en salida 1. *`WorkspaceService.is_absent` Es el *kernel  una prueba para "nada
  allí": una ruta desaparecida, o un directorio con tampoco una base de datos ni una copia de seguridad manifiestan.
- ***`init_workspace` Toma ninguna ruta.** El servidor tiene no *workspace parámetro por diseño, y un
  agente tiene ninguna manera de saber una ruta.  Crea el *workspace el servidor resuelto
  (*`VISIONSET_WORKSPACE`, *`--workspace`, o el directorio de proyecto), a través del mismo
  *`WorkspaceService.init` que *`visionset init` llamadas, así que el *kernel  las negativas son sin cambios:
  cualquier cosa pero un directorio desaparecido o vacío es *`WORKSPACE_NOT_EMPTY`, y un *workspace aquello
  existe es *`WORKSPACE_ALREADY_EXISTS`. Un directorio de proyecto que limas de controles es por tanto
  rechazadas, y la persona señala *`VISIONSET_WORKSPACE` en un directorio nuevo en cambio.

## Por qué la creación está dejada ahora

La regla más temprana *withheld creación porque *tokens es un privilegio-*escalation primitivo y
*`init` estuvo asumido para ser uno de la misma clase. No es: creando un vacío *workspace en un directorio
vacío la persona empezó el servidor en becas ningún acceso a cualquier cosa aquello existe, escribe
nada fuera de aquel directorio, y está deshecho por eliminarlo. *Tokens La estancia nunca ofreció.

## No escogido

- **Un lanzador que sólo imprime el mensaje del CLI.** El cliente lo cae, así que esto fija nada
  un usuario ve. El lanzador es sin cambios y todavía pasa el servidor  *stderr a través de.
- **Un *`path` riña.**  Pondría una ubicación un agente adivinado a un escribir, y el servidor
  tendría que recordar él entre llamadas, el cual por-llama abrir existe para evitar.
- **Una herramienta de estado separada.** *`NOT_A_WORKSPACE` Ya dice qué falta y qué para llamar.
