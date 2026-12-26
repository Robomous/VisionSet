# *mcp

[*`src/visionset/mcp/`](../../../../src/visionset/mcp/) Es la superficie unos usos de agente.
 Habla *MCP sobre *stdio, y  es el cuarto cliente  del mismo *kernel - cada
herramienta es un mapeo delgado  a uno o dos llamadas de servicio.

## La inscripción es una mesa

```mermaid
flowchart TB
    Main["main.py\nthe registration table"]
    Guard["guarded()\nwraps every body"]
    Doc["inspect.cleandoc\ndescription="]
    Ann["ToolAnnotations\nread / write hints"]
    Tools["projects · schemas · sources · batches\njobs · assets · annotations\ndatasets · releases · formats · preprocessing · inference"]
    Dtools["DESTRUCTIVE_TOOLS\nregistered only on request"]

    Main --> Guard
    Main --> Doc
    Main --> Ann
    Main --> Tools
    Main -.->|--allow-destructive or env| Dtools
```

La inscripción pasa en uno somete en
[*`main.py`](../../../../src/visionset/mcp/main.py) más que como *decorator en cada
sitio de definición. Aquello no es moda: *`@server.tool()` dentro de *`projects.py` haría
 aquella importación de módulo *`main`, el cual lo importa. Haciendo él en uno coloca también da
la tres cruz-decisiones tajantes exactamente uno en casa - el error *wrapper, el
limpiado *docstring aquello acaece la descripción de herramienta , y el leído/escribir
anotaciones - y deja
[*`tests/mcp/test_registration.py`](../../../../tests/mcp/test_registration.py) afirma
que cada herramienta registrada pasó por todo tres.

## La postura destructiva

Herramientas que destruye algo no **es registrado** a no ser que el servidor estuvo empezado
con *`--allow-destructive` o con *`VISIONSET_MCP_ALLOW_DESTRUCTIVE=1` en su entorno. La razón está medida más que teórico: cuándo
la visita es un modelo , un *`confirm=True` el parámetro está documentado en el mismo
listando la visita lee antes escogiendo, así que la descripción que explica la
puerta es también la instrucción para aclararlo. Moviendo la puerta al servidor  propio
*startup lo pone a algún lugar el agente no puede lograr.

*`confirm` Él es *untouched y las estancias corrigen para cada otra superficie.

## El error *envelope

Un agente tanto lee y decide, así que  coge el *kernel  frase propia **y** la
máquina-campos legibles:

```json
{"error": {"message": "…", "retry_with": "allow_destructive", "hint": null, "index": null,
           "code": "DESTRUCTIVE_SCHEMA_CHANGE", "detail": {"classes": ["car"]}}}
```

*`code` Y *`detail` es qué respuestas de RESTO para la misma negativa, leído del
*kernel es [*`error_codes.py`](../../../../src/visionset/kernel/error_codes.py) -
este envase no puede importar *`server/errors.py`, bajo el *`Delivery clients are
siblings` contrato, así que las vidas de mesa abajo todo tres superficies. La cuestión un
agente más a menudo tiene, *poder yo *retry esto, y con qué?*, es todavía contestado
directamente por *`RETRY_WITH` en
[*`_errors.py`](../../../../src/visionset/mcp/_errors.py).

## Generó artefactos

- [*`docs/content/mcp-tools.md`](../../mcp-tools.md) Está escrito de la herramienta que lista el
  servidor de hecho anuncia, por *`scripts/export_mcp_tools.py`. Una mano-la
  remisión escrita sería una segunda copia  de una interfaz un agente lee *verbatim.
- [*`tests/architecture/test_capability_reachability.py`](../../../../tests/architecture/test_capability_reachability.py)
  Resuelve cada acción de lote declarada contra la mesa de encaminamiento real *y* el
  listado de herramienta real, así que una capacidad el cable declara no puede ser *unperformable.
- *`src/visionset/mcp/reporting.md`, servido como *`visionset://reporting`, es el
  [informando *policy](../../reporting.md) proyectado por *`agent-plugins/tools/render_manifests.py`,
  el cual falla encima drift.  Es consejo  sólo: ninguna herramienta aquí logra *GitHub, como
  [un informe está publicado por el *person](../decisions/a-report-is-published-by-the-person.md)
  requiere.

## Narrado

[*`docs/content/mcp.md`](../../mcp.md) Es la superficie él - cada herramienta y qué  es
para, la coordenada-regla de marco, las tres palabras de puerta, y el declaró límites.
[*`docs/content/mcp-walkthrough.md`](../../mcp-walkthrough.md) Es un inicio de sesión para acabar.
