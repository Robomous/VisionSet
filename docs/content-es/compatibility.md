# Atrás compatibilidad

Qué un usuario del *SDK, el RESTO *API, el CLI o *MCP puede confiar encima a través de emisiones, lo que cuentas como
 romper cambio, y lo que un cambio debe antes de que  fusiona. El *snapshots abajo hacer la póliza
una prueba más que una promesa: un *unannounced el cambio a una superficie pública falla CI.

## Qué es público

| Público | de superficie significa | Clavado por |
| --- | --- | --- |
| ***SDK** | Las clases de servicio exportaron de *`visionset.kernel.services` (*`__all__`), sus métodos públicos y haciendas, las excepciones en *`visionset.kernel.errors`, y *`visionset.kernel.error_codes`. | *`tests/fixtures/public_surface/sdk.json` |
| **Resto *API** | Las operaciones, parámetros, #ente de petición y #ente de respuesta en [*`openapi.json`](../../openapi.json). | *`openapi.json` Y *`tests/server/test_openapi_contract.py` ([*api.*md](api.md)) |
| **#Cli** | Cada ruta de orden, riña, opción, su tipo, *default, elecciones y bandera-*ness, tan *`visionset --help` les lista. Códigos de salida, y el documento cada *`--json` huellas de orden y su negativa, *nested los campos incluidos. | *`tests/fixtures/public_surface/cli.json` Y *`cli_json.json` |
| ***MCP** | nombres de Herramienta y su entrada *schemas, el *default leído/escribir/destruir anotación, y el resultado estructurado entero cada herramienta declara: *nested campos, sus tipos, *nullability y *requiredness, elementos de lista, y la alternativa de negativa. | *`tests/fixtures/public_surface/mcp.json` Y *`mcp_outputs.json` |
| **códigos de Error** | El *`code` en cada negativa, en cada superficie. | [Error-códigos.*md](error-codes.md), El cual está generado |

Cualquier cosa más no **es** pública y puede cambiar en cualquier emisión sin aviso: *underscore-prefijó
nombres, el resto de *`visionset.kernel` (modelos de ámbito, puertos, adaptadores), *`visionset.server`,
*`visionset.cli`, *`visionset.mcp` y los otros envases como importaciones de Pitón, el *wording de un
mensaje de error o una descripción de herramienta, la aplicación de navegador  *markup y rutas, y cualquier cosa no en el
*snapshots encima. Código que importaciones un módulo interno es en su propio.

Un punto de entrada documentado nuevo no es público hasta un *snapshot lo lista; regenerando el *snapshots
es lo que marcas él tan.

## Qué está rompiendo

| Ruptura | No rompiendo |
| --- | --- |
| Sacando o rebautizando un servicio, método, orden, opción, herramienta, parámetro, ruta o código de error. | Añadiendo un método de servicio, orden, opción, herramienta o ruta. |
| Haciendo un parámetro opcional requirió, o añadiendo un requerido uno. | Añadiendo un parámetro opcional con un *default aquello mantiene hoy  comportamiento. |
| Angostando un tipo de parámetro o un conjunto de valor aceptado, o cambiando un *default así que una llamada sin él *behaves de manera diferente. | Ensanchando un tipo de parámetro o un conjunto de valor aceptado. |
| Cambiando o sacando un campo de una respuesta o un *`--json` forma, o cambiando su tipo. | Añadiendo un campo de respuesta: los clientes ignoran tonos desconocidos ([*api.*md](api.md)). Un vocabulario marcado *`x-visionset-open` puede obtener miembros. |
| Cambiando el *`code` una negativa dada lleva, o el código de salida unos fines de orden con. | Añadiendo un código de error. |
| Rechazando algo aquello utilizó para tener éxito. | Haciendo algo aquello utilizó para ser rechazado tiene éxito. |

Rama en un error *`code`, nunca en su frase ([error-códigos.*md](error-codes.md)). La frase
es prosa  y puede ser *reworded.

## Versiones

El repositorio-arraigar *`VERSION` es la fuente sola de verdad, en PEP 440 forma, y el *npm
los envases llevan el equivalentes *semver (ve Contributing.md).

- **Antes de que 1.0.0** (hoy  *`0.x` emisiones), un cambio de ruptura puede aterrizar en cualquier emisión.
  Todavía tiene que ser anunciado: un [emisión-notar *fragment](../../CONTRIBUTING.md#release-notes), un regeneró *snapshot en el mismo cambio,
  y, donde un alias es barato, el *deprecation ventana abajo.
- **De 1.0.0**, unos barcos de cambio de la ruptura sólo en una versión importante, después de un *deprecation ventana
  en una emisión más temprana. Un menor añade, un parche fija.

## *Deprecation

Un nombre rebautizado o retirado mantiene obrar para **uno libera** después de la emisión que lo rebautiza,
y dice tan: las #CLI huellas un *deprecation línea en *stderr nombrando el nombre actual. El
*`yolo` nombre de formato, ahora *`ultralytics`, es el ejemplo obrado ([*cli.*md](cli.md), [emisiones.*md](releases.md)).
Resto y *MCP las respuestas llevan ningún *deprecation texto, porque una respuesta no tiene ningún campo para uno; su
alias está documentado en la página que posee la ruta ([*api.*md](api.md)) Y en un *`deprecated`
emisión-fragmento de nota. La emisión siguiente saca el alias, anunciado en un *`removed` fragmento.

## Códigos de error

Un código, una vez publicado, nombra una negativa para bueno. El conjunto crece; un código no es rebautizado, *reused
para algo más o silenciosamente cayó. Un traslado sigue el *deprecation ventana encima.
*`error-codes.md` Está generado del *kernel  mesas propias, así que un código no puede ser añadido sin la
remisión que lo asoma.

## Persistencia

Un *workspace escrito por uno libera abre en cada más tardío un: las migraciones corridas adelante, en abiertos,
después de una copia de seguridad de la lima.  hay **no *downgrade**: un *workspace una complexión más nueva ha
emigrado está rechazado por un más viejo uno con *`WorkspaceFormatTooNew`
([qué aquello mira *like](recovery.md#opening-a-migrated-workspace-with-an-older-visionset)). La manera
atrás es el *pre-copia de seguridad de migración ([rodando un *upgrade *back](recovery.md#rolling-an-upgrade-back)).
*SQLite Es la base de datos soportada única en 0.3.1
([*SQLite *boundary](architecture/backend/sqlite-boundary.md)). Ve
[persistencia.*md](persistence.md#migrations-and-format_version).

## Cómo el *snapshots aplicar esto

*`scripts/export_public_surface.py` Escribe *`tests/fixtures/public_surface/{sdk,cli,mcp}.json`
del código él: nombres, clases de parámetro, anotaciones, *defaults, elecciones y entrada *schemas,
nunca prosa. *`tests/surfaces/test_public_surface_snapshots.py` Regenera cada cual en proceso y
lo compara, así que una superficie ida a la deriva falla con la orden para correr.

En *`cli.json` un parámetro lista *`secondary_opts`, *`required`, *`multiple`, *`nargs`, *`envvar`,
*`is_flag` y *`hidden` sólo cuándo el valor no es su *default (*`[]`, *`false`, *`1`, *`null`), así que un
tono ausente significa el *default.

Dos más las limas clavan lo que la respuesta de superficies:

- *`mcp_outputs.json` Controles la salida de cada herramienta *schema como el servidor lo publica, con y
  sin las herramientas destructivas registraron. Una forma varias acción de herramientas está escrita una vez bajo
  *`$defs` y *referenced por nombre.
- *`cli_json.json` Controles el contrato de cada orden que ofertas *`--json`, y la negativa
  documenta cada uno de ellos huellas.  Está derivado del tipo el documento de cada orden
  ya tiene (un *`visionset.wire` forma, el emparejando *MCP resultado, o un documento sólo las #CLI
  huellas, declarados en *`visionset.cli._shapes`), nombrados por orden en el guión  *`CLI_JSON`.
  Una orden cuya salida no es un documento de su propio está listado con una razón en cambio: la
  emisión manifiesta es *streamed tan almacenado, así que  es *`transport`. El *pre-la #sello manda'
  el informe está listado como *`undeclared` hasta que  tiene un tipo. Añadiendo *`--json` a una orden que
  *`CLI_JSON` no nombra falla generación.

Ambas descripciones de gota, títulos y ejemplos, y listas de clase cuyo orden no lleva ningún significado,
como *`required`, *`enum` y las alternativas de *`anyOf`. *Rewording Una descripción de herramienta o un
*docstring por tanto cambia tampoco lima. Una hacienda cuyo *nombre* es *`description` o *`title` es
un campo y estancias. Porque cada prueba compara contra la lima comprometida más que contra un
*schema generado ahora, una implementación y su tipo declarado que el cambio junto todavía fallar.

Un cambio a una superficie pública por tanto:

1. Regenera con *`uv run python scripts/export_public_surface.py` y cometer el *diff. El
   *diff es lo que un *reviewer lee, y sacado o cambió las líneas son la ruptura  unos. En
   *`mcp_outputs.json` y *`cli_json.json`, una hacienda nueva en un resultado es aditiva. Estos están
   rompiendo: una hacienda sacada o rebautizada, un cambiado *`type`, un nombre añadió a *`required` en una
   entrada o sacado de él en un resultado, un *`null` la alternativa añadió a un campo de resultado, y un
   *`enum` aquello pierde un miembro. Una forma compartida rebautizada bajo *`$defs`, con el mismo ente, no es
   un cambio al cable.
2. Añadir un [emisión-notar *fragment](../../CONTRIBUTING.md#release-notes) en *`changelog.d/` bajo
   *`added`, *`changed`, *`deprecated` o *`removed`.
3. Si  está rompiendo, seguir la versión y *deprecation reglas en esta página, y decir en el
   fragmento lo que una visita tiene que hacer en cambio.

Regenerando para hacer un pase de prueba rojo, sin el otro dos, es el fallo esta póliza existe
para impedir. El resto es *gated la misma manera por *`openapi.json`; no entrega-editarlo ([*api.*md](api.md)).

## Asimetrías sabidas

Las superficies intencionadamente no ofrecen las mismas operaciones. [Superficies.*md](surfaces.md) Les
lista, y *`tests/surfaces` les clava por nombre. Un vacío allí es un límite declarado, no una promesa
de compatibilidad: encierro uno es una adición .
