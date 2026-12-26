# Cable

[*`src/visionset/wire/`](../../../../src/visionset/wire/) Es una mano-escrito *JSON
proyección por recurso. Los #CLI usos estas proyecciones para *`--json` salida,
*MCP les utiliza para resultados de herramienta, y el *thumbnail *backfill *handler utiliza uno
para su resultado persistido.

## Dos ortografías, no tres

```mermaid
flowchart LR
    Domain["kernel domain models"]
    Wire["visionset.wire\nplain dicts"]
    Models["server/models.py\npydantic"]
    Cli["cli --json"]
    Mcp["mcp tool results"]
    Rest["REST responses"]
    Spec["openapi.json"]

    Domain --> Wire
    Domain --> Models
    Wire --> Cli
    Wire --> Mcp
    Models --> Rest
    Models --> Spec
    Wire <-.->|same keys\ntests/cli/test_json_contract.py| Models
```

El servidor mantiene su propio *pydantic modelos porque *`openapi.json` está generado de
ellos y un *dict puede no  que. Tan  hay dos ortografías de cada forma - y
**dos, nunca tres**: este envase existe porque el CLI y *MCP ambos necesitaron las mismas
 proyecciones de recurso, y una segunda mano-la copia escrita es qué "promovido, no
copiado" existe para impedir.

[*`tests/cli/test_json_contract.py`](../../../../tests/cli/test_json_contract.py)
Controles el dos a cada cual otro.  Importa ambos y afirma cada par tiene los mismos tonos *y* que la
ronda de proyección-viajes a través del modelo de cable. Una prueba puede importar qué tampoco
el envase puede.

Aquella prueba comprueba las formas. Un separado *suite,
[*`tests/surfaces/test_cross_surface_parity.py`](../../../../tests/surfaces/test_cross_surface_parity.py),
comprueba el comportamiento:  corre el mismo verbo en el mismo mundo a través del *SDK, RESTO, el CLI y
*MCP y compara el dato leído y el código una negativa lleva.

Qué operaciones unas ofertas de superficie está comprobada por separado, y de las superficies reales más que
de los escenarios. [*`tests/surfaces/test_surface_coverage.py`](../../../../tests/surfaces/test_surface_coverage.py)
Lee cada operación de RESTO del generado *OpenAPI documento, cada CLI orden del *Typer
árbol, cada *MCP herramienta del registro (*default y destructivo-único) y cada público *SDK método
de servicio, y les aguanta en contra uno rema por operación en *`tests/surfaces/_coverage.py` y el *SDK
mesa obligatoria en *`tests/surfaces/_sdk_coverage.py`. Ve [*surfaces](../../surfaces.md#how-the-gaps-are-enforced).

## Un campo logra una visita porque alguien lo escribió aquí

Nada llama *`model_dump()` en un modelo de ámbito. Aquello publicaría cualquier cosa el
ámbito pasa para aguantar hoy y silenciosamente *republish cualquier cosa  aguanta mañana.
Tres campos hacen el caso, y cada cual es intencionadamente ausente de qué barcos:

- *`Asset.uri` Y *`Source.locator` es rutas absolutas en la máquina que corre el
  servidor. Una lectura de visita uno aprende el diseño de alguien es disco.
- *`Batch.asset_ids` Es la llamada de corro entero de un lote, el cual para cincuenta mil marcos
  no tienen que viajar en cada leídos de su nombre.

La hoja que codifica es explícito por todas partes: *UUIDs como series, *enums como *`.value`, rutas
como series, *timestamps en *pydantic  formato así que el clave-y-prueba de contrato del formato compara gusta con
gustar.

La mayoría de proyecciones leídos *kernel valores de ámbito. Formato proyecciones matriciales evidencia
leída de *`visionset.formats`. Proyecciones de inferencia leen planes y resolver
capacidades y geometrías de salida a través de *`visionset.inference`, el cual posee el
registro de proveedor instalado.

## Dónde  sienta

El *`Kernel purity` el contrato prohíbe *`visionset.kernel` importador
*`visionset.wire`. No es un mecanismo de entrega, pero  es la misma dirección :
 está escrito en plazos de modelos de ámbito, así que un *kernel que lo podría importar cerraría
 un bucle y hacer una decisión de publicación *reachable del sitio que decide
qué existe.

El contratodeimportación de biblioteca compartida mantiene *`wire` bajo los envases de entrega.
La prueba de contrato puede importar ambos *`wire` y *`server/models.py` para comparar sus
formas públicas.

## Narrado

[*`docs/content/cli.md`](../../cli.md) Documentos lo que *`--json` promesas.
[*`docs/content/api.md`](../../api.md) Documentos la ortografía de RESTO de las mismas formas.
