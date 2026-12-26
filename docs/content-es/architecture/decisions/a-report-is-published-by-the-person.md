# Un informe está publicado por la persona

Estado: **aceptado** ([#1459*](https://github.com/Robomous/VisionSet/issues/1459)). Implementado y en vigor.

Un agente puede ofrecer para ayudar informar un *VisionSet defecto, pero estancias editoriales la ley de la persona,
actuado con sus herramientas propias en su máquina propia. Tampoco la distribución de Pitón ni el
*MCP el servidor sabe *GitHub existe.

## La regla

- **Una póliza, proyectó.** [*`docs/content/reporting.md`](../../reporting.md) Es la póliza
  de informar. *`agent-plugins/tools/render_manifests.py` Lo proyecta, los enlaces relativos hicieron absolutos,
  al *plugin como *`reporting/policy.md` y al envase como *`visionset/mcp/reporting.md`,
  y *`--check` falla cuándo cualesquier drifts de copia. No otra copia de las reglas existe; el *`report`
  destreza y el *MCP punto de instrucciones en la póliza más que reafirmarlo.
- **El servidor asesora, nunca leyes.** El *MCP el servidor sirve la póliza como el leído-recurso único
  *`visionset://reporting` y nombres él en su *`initialize` instrucciones. No tiene ninguna herramienta que
  logra *GitHub, corre una concha o lee un *credential, y la distribución toma no *GitHub
  dependencia.
- **El *plugin entrega a través de la persona  propio CLI.** El *`report` la destreza corre
  *`reporting/issue.py`, un estándar-biblioteca *helper en el *plugin, el cual corre la persona está
  existiendo *`gh` con listas de riña y nunca una serie de concha. Nunca instala *`gh`, registros en,
  lee un *token o cambia una cuenta.
- **Único el texto aprobado está publicado.** *`prepare` *redacts El borrador e imprime un digerir del
   destino, título y ente; *`submit` residuos muy otro digerir, así que una aprobación no puede
  llevar encima a texto la persona no vio. También rechaza texto que todavía aguanta material
  privado o abona un agente. Una aprobación crea uno emite.
- **No *GitHub, ninguna publicación.** Sin un autenticado *`gh` o una concha, la persona coge la
  borradora  y el asunto-enlace de forma, y los lo entrega.

```mermaid
sequenceDiagram
    participant Agent
    participant MCP as visionset mcp
    participant Helper as reporting/issue.py
    participant Person
    participant GH as person's gh
    Agent->>MCP: read visionset://reporting
    Agent->>Helper: search (generic words)
    Helper->>GH: gh issue list (read-only)
    Agent->>Helper: prepare (title, draft)
    Helper-->>Agent: redacted draft, approval digest
    Agent->>Person: full title, body, destination
    Person-->>Agent: approves this exact text
    Agent->>Helper: submit (title, draft, digest)
    Helper->>GH: gh issue create
    GH-->>Agent: issue address
```

## Qué  gobierna fuera

- Una herramienta, ruta, CLI orden o tarea de fondo en *`visionset` aquello crea, búsquedas o
  comentarios en asuntos, o un *GitHub biblioteca de cliente entre sus dependencias.
- Telemetría o informes automáticos de cualquier clase.
- Entregando un borrador la persona no ha visto en lleno, o *reusing una aprobación para un borrador
  cambiado, un comentario, un editar, otro asunto o una petición de atracción.
- Instalando, autenticando o configurando *`gh` en la persona  *behalf.
- Un proveedor-copia concreta de la póliza: cada cliente lee lima proyectada igual.

## Por qué

Un informe es público y cercano a irreversible: historia de asunto mantiene cada revisión. Sólo la
persona puede juzgar si un borrador expone su dato, tan sólo  lo pueden publicar. Manteniendo
publicación fuera del servidor también mantiene la frontera de confianza del servidor dónde
[la amenaza *model](../../security.md) lo dibuja:  lee y escribe un *workspace, y nada
más en la red encima cualquiera es *behalf.

El *redaction en el *helper es una red de seguridad, no una garantía.  Reconoce rutas comunes,
alocuciones, enlaces y secretos; el agente lee el borrador otra vez y la persona lo aprueba.
