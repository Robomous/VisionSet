# *cli

[*`src/visionset/cli/`](../../../../src/visionset/cli/) Es *Typer sobre el *kernel. Su
proyecto de portada de las órdenes y *schema *setup, *ingest, lote y gestión de trabajo,
ascenso, publicando, y exportación. Una orden puede grabar progreso de anotación o
modelo corrido *pre-marcaje. Uso el navegador, RESTO *API, o *MCP para crear o editar #sello
interactivamente.

## La forma de una orden

```mermaid
flowchart LR
    Argv["argv"] --> Cmd["command\nparses, resolves the workspace"]
    Cmd --> Svc["kernel service calls"]
    Svc --> Ok{"accepted?"}
    Ok -->|yes| Out["stdout: the datum\nstderr: the prose"]
    Ok -->|no| Err["_errors.py\nsentence on stderr, exit code\n--json: the refusal on stdout"]
```

Dos reglas hacen la salida *composable, y ambos están aguantados por pruebas:

- ***stdout Es dato, *stderr es prosa.** *`BATCH=$(visionset ingest …)` Obras porque
  el *id es la cosa única en *stdout; todo una persona lee va a *stderr.
- ***`--json` Es el *API  forma.** Las proyecciones provienen
  [*`visionset.wire`](wire.md), no de un segundo conjunto de *dicts escrito aquí, así que unos
  movimientos de visita entre *`curl | jq` y *`visionset --json | jq` sin *relearning
  nombres de campo.

## Códigos de salida

Tres, y uno de ellos lleva dos significados intencionadamente - *`visionset release
verify` y *`visionset export --check` ambos uso *`1` para *el control corrió y la
respuesta es no*, el cual es distinto de *la orden falló*. Ambos significados están
escritos abajo en [*`_errors.py`](../../../../src/visionset/cli/_errors.py).

## Qué  puede depender encima

El *`Delivery clients are siblings` el contrato prohíbe *`visionset.cli` importador
*`visionset.server` o *`visionset.mcp`. Cualquier cosa dos necesidad de superficies está promovida
abajo en cambio - cuál es la razón entera  [*`visionset.wire`](wire.md) es su envase
propio más que un *`cli/_json.py`.

Resolviendo un nombre de formato a un exportador *plugin pasa *aquí*, no en el *kernel:
*`visionset.formats.registry.pick(installed, name)` para un formato y el puerto
*`resolve_target` para un objetivo, nunca un *dict *lookup, porque un *`KeyError` es fuera del
 *`VisionSetError` árbol y contestaría un *typo con un *traceback. El
*pre-procesando #motor una exportación aplica está resuelto la misma manera, a través de
*`visionset.preprocessing.registry`.

## Narrado

[*`docs/content/cli.md`](../../cli.md) Es la remisión de orden: el ciclo entero como
guión, qué *`--json` promesas, por qué *`--workspace` sigue el *subcommand, y lo que
*`visionset init` y *`visionset server` cada cual hace.
