# *Curation Vistas

Un *curation la vista salva un *curation cuestión así que  puede ser pedido otra vez, o así que su respuesta puede ser
mantenida.  Nombra una computación *VisionSet ya tiene, el alcance  lee, y #cada @knob que
la computación toma.  Pertenece a un proyecto y aguanta inmutable, numeró revisiones.

Una vista sólo lee. Ahorro, corriendo, congelando o recensión uno nunca escribe una #sello, el progreso de
una ventaja, un lote, un trabajo, un *dataset o una emisión. El récord de decisión es
[Una vista salvada graba su evidencia y nunca *recomputes](architecture/decisions/a-saved-view-records-its-evidence-and-never-recomputes.md).
Para cambiar las #sello detrás de un *analytics selección, enviar su *token a corrección
([lotes.*md](batches.md#correcting-an-analytics-selection)); Una vista salvada él no es aceptado allí.

## El *spec

| Significado | de campo |
| --- | --- |
| *`version` | El *spec versión, *`1`. Un almacenado *spec mantiene significar qué  significó. |
| *`kind` | Qué está computado. Ve [el *kinds](#the-kinds). |
| *`scope` | Un *dataset  tronco o una emisión, por *id, del proyecto propio de la vista. El CLI y *MCP lo nombra tan *analytics hacer: *`--release TAG` o *`tag`, más el tronco. |
| *`filters` | *`classes`, *`geometry_kinds` y *`splits`, como un [*analytics *query](analytics.md) les toma. Sólo el *analytics las clases les leyeron. |
| *`sort` | *`ranked` Mantiene el orden propio de la computación; *`asset` órdenes por ventaja, entonces ocurrencia, entonces tono. |
| *`thresholds` | Por nombre. Las clases de vector toman *`similarity`. |
| *`weights` | La reseña *queue  peso por razón. |
| *`seed` | La semilla del preestreno de subconjunto. |
| *`parameters` | Los parámetros propios de la clase. |
| *`embedding_model` | El modelo de quién almacenó los vectores están leídos. Encima RESTO, el CLI y *MCP esto es el *workspace  *`curated` modelo; *`subset_preview` y *`near_duplicates` leído lo si o no  está nombrado. |

Un *spec leído atrás lleva el modelo  leyó como un objeto (*`model_id`, *`revision`,
*`preprocessing_hash`), el cual ninguna superficie acepta tan entrada: para enviar un leer *spec otra vez, da
*`embedding_model` como *`curated` o dejarlo fuera. El CLI  *`--spec` y *MCP  *`spec` también tomar ningún
*`kind` o *`scope`, el cual  nombran tan opciones.

**Un *spec es almacenó normalizado.** Cada *default está escrito a él, cada valor está puesto a través del
modelo de consulta de la computación  alimenta, y cualquier cosa aquella computación rechazaría está rechazado
con *`CURATION_VIEW_SPEC_INVALID` antes de que cualquier cosa está almacenada. Un parámetro desconocido, el umbral
o el peso está rechazado, nunca ignoró. Leyendo una vista atrás da el mismo *spec, byte para byte, y
salvando que *spec otra vez da el mismo *`spec_digest`.

## Las clases

| El | alcance amable | Lee vectores | Qué  aguanta |
| --- | --- | --- | --- |
| *`analytics_selection` | *dataset o emisión | cuándo el métrico hace | Las ocurrencias detrás un cubo de un *analytics métrico, o detrás todo  contó |
| *`review_queue` | *dataset | no | El *analytics reseña *queue, *re-*ranked por peso |
| *`subset_preview` | *dataset | sí | El elige de un [subconjunto diverso *preview](quality.md) |
| *`near_duplicates` | *dataset o emisión | sí | Los miembros de cada exactos y [cercanos-*duplicate](quality.md#near-duplicates) grupo |
| *`split_leakage` | emisión | cuándo su *`evidence` controles *`near_duplicate`, o un modelo es nombró | Pares de las ventajas de una emisión que pliegues de cruz |

El *`review_queue` la clase salva el [*analytics reseña *queue](analytics.md#review-queue). No es
el [reseña *queue de calidad *reports](quality.md#review-queues), el cual candidatos de filas unos suministros
de visita y no es ofrecido como vista salvada.

Los parámetros de cada clase, con su *defaults:

| Pesos | de | Umbrales | de Parámetros amables |
| --- | --- | --- | --- |
| *`analytics_selection` | *`metric` (requeridos), *`group_by`, *`bucket` (un tono de cubo; ninguno para la selección entera), *`bins` 20, *`mode` *`read` | ninguno | ninguno |
| *`review_queue` | ninguno | ninguno | *`duplicate`, *`low_confidence`, *`unreviewed_model`, cada cual 1.0 |
| *`subset_preview` | *`budget` (requerido), *`method` *`kcenter`, *`min_per_class`, *`max_per_class`, *`subject` *`asset`, y la regla de región *`context_margin` 0.1, *`min_side` 32, *`square` cierto, *`mask_outside` falso | ninguno | ninguno |
| *`near_duplicates` | *`subject` *`asset`, *`candidates` 10, *`limit` 50, y la regla de región | *`similarity` 0.95 | ninguno |
| *`split_leakage` | *`candidates` 10, *`limit` 50, *`evidence` (todo de *`exact_identity`, *`shared_sequence`, *`near_duplicate`) | *`similarity` 0.95 | ninguno |

Una reseña-*queue el marcador del elemento es su peso cronometra el *queue  señal propia (2 más el *IoU de un
duplicado, 2 *minus la confianza de una #sellodeconfianza baja, 1 *minus la confianza de un
*unreviewed #sello de modelo), redondeado a cuatro sitios. Un peso es 0 a 100; 0 gotas la razón, y
cayendo todo tres está rechazado. *`near_duplicate` La evidencia compara almacenó vectores, así que un
*`split_leakage` vista que lo pide, como el *default , necesita un *`embedding_model`; sin
uno, conjunto *`evidence` a *`exact_identity`, *`shared_sequence` o ambos. La regla de región aplica a
*`subject` *`region` sólo, así que una vista de ventaja que cambios  está rechazado.

## Revisiones, modos y elementos

- ***`query`** Es un *rerunnable receta. Creando o revisando una tiendas el *spec y ningún resultado.
  *`run` Lo computa y almacena el resultado ordenado como la revisión próxima.
- ***`frozen`** Mantiene un resultado ordenado. Creando o revisando con *`mode=frozen`, o *`freeze`,
  computa inmediatamente. *`run` En una vista cuya revisión más nueva está congelada está rechazado con
  *`CURATION_VIEW_FROZEN`: congelando otra vez es la manera explícita de reemplazarlo.

Una revisión nunca es cambió. *`revise`, *`run` y *`freeze` cada cual añade uno, numerado de 1, y
*`show` lee el más nuevo o el *`revision` nombres. Dos escritores que añaden una revisión inmediatamente deja
uno de ellos rechazados, nunca un *reverted *spec.

Un elemento tiene un *`position`, un estable *`key`, el *`asset_id`, y donde la clase les tiene el
*`occurrence_id`, *`annotation_id`, *`related_asset_id` (la otra ventaja de un par de escape), un
*`group` (una razón de reseña, una clase, *`exact:<hash>`, *`near:<n>` o un par de pliegue) y un *`score`.
Unos controles de revisión como máximo 10,000 elementos; un resultado más grande está rechazado con
*`CURATION_VIEW_SPEC_INVALID`, nunca truncó. Así que es un cercano-duplicado o ruptura-informe de escape
que listas menos grupos o los pares que él encontraron: criar su *`limit` parámetro (como máximo 200) o su
*`similarity` umbral. Una computación que no puede contestar, como un inutilizable *analytics
métrico, un *analytics *`bucket` la respuesta no aguanta, o un preestreno de subconjunto con nada para
escoger de, está rechazado la misma manera y almacena nada. Así que es una vista cuyo resultado
depende encima comparando almacenó vectores cuándo el alcance aguanta no actual uno del modelo, o más de
 una comparación toma. La negativa nombra qué; un *`near_duplicates` la vista sobre el límite
contesta la computación  propio *`EMBEDDING_INVALID`. Un *`split_leakage` vista cuyo *`evidence` controles
*`shared_sequence` es también rechazado cuándo el informe  *`shared_sequence_status` es
*`not_determinable`; deja *`shared_sequence` fuera de *`evidence`.

Una revisión cuyo resultado depende encima comparando los vectores graba su *`coverage`: *`vectors` comparado,
*`unembedded` ventajas o regiones sin vector para comparar, sobre qué el resultado dice nada,
y *`saturated` vectores que llenó su *`candidates`, tan más los pares pueden existir que  lista.
Leído un resultado vacío con él: nada estuvo encontrado entre los vectores compararon, y una vista que
comparó uno de siete ventajas dice poco.  Es *null para una revisión no computada, para un resultado
que no depende en vectores y para uno almacenado antes de que la cobertura estuvo grabada.

## Evidencia y frescura

Cuándo una revisión está computada él  graba qué  estuvo computado de:

| Componente | valor Grabado |
| --- | --- |
| *`scope` | la revisión de evidencia del alcance: un digerir de un *dataset  miembros, sus #sello, estados de reseña y ocurrencias de marco, o una emisión  *id. Una emisión cuyos miembros tienen ocurrencias de marco añade un digerir de ellos, así que un clip más tardío que espectáculos unas marcas de miembro él *`stale` |
| *`algorithm` | Un digerir del algoritmo y su versión, y para una reseña *queue el *queue  umbrales. Un resultado que comparó vectores, otro que un preestreno de subconjunto, almacenado antes de *unanswered las comparaciones estuvieron rechazadas lee *`stale` aquí: corrido lo otra vez |
| *`vectors` | Para un amable aquello lee vectores, la identidad de la corriente almacenó vectores del alcance |

La evidencia está leída antes de que y después de la computación, y una carrera cuya evidencia movida en
entre está rechazado con *`STALE_WRITE` más que almacenó. Qué estas garantías es que el
grabó los valores eran actuales tanto cuándo la computación empezada y cuándo  acabó; un cambio hecho
y plenamente deshecho mientras  corrió es el caso no puede ver.

*`show` Compara cada cual valor grabado con el mismo valor leído ahora, **sin *recomputing la
vista**. Un componente es *`fresh` cuándo  son iguales, *`stale` cuándo  difieren, y *`missing` cuándo
cualquier lado tiene ninguno: una revisión nunca computada, o un alcance que está ido. *`freshness` Es el
peor de ellos. Un *stale la vista congelada todavía asoma el *ids lo mantuvo; un *stale vista de consulta todavía asoma su
último resultado. Tampoco es *refreshed hasta que alguien corre o lo congela.

## Estado de reseña

Cada elemento es *`pending`, *`reviewed` o *`skipped`, con el tiempo  era último conjunto . *`show` Les
cuenta y filtros por uno. El estado es *bookkeeping en la vista sólo: poniendo no cambia ninguna
#sello, ningún progreso de ventaja, ningún trabajo y ninguna emisión. Cuándo una vista está corrida o congelado otra vez, un elemento con
el mismo *`key` toma el estado más recientemente puesto en aquel tono en cualquier revisión de la vista,
*`pending` incluido; un estado nadie pone no es llevado.

## Superficies

| | Resto | CLI | *MCP |
| --- | --- | --- | --- |
| Crear | *`POST /projects/{id}/curation-views` | *`curation view create` | *`create_curation_view` |
| Lista | *`GET /projects/{id}/curation-views` | *`curation view list` | *`list_curation_views` |
| Espectáculo | *`GET .../curation-views/{name}` | *`curation view show` | *`get_curation_view` |
| Revisa | *`PUT .../curation-views/{name}` | *`curation view revise` | *`revise_curation_view` |
| Corrido | *`POST .../{name}/run` | *`curation view run` | *`run_curation_view` |
| Congelación | *`POST .../{name}/freeze` | *`curation view freeze` | *`freeze_curation_view` |
| estado de Reseña | *`POST .../{name}/item-status` | *`curation view status` | *`set_curation_item_status` |
| Elimina | *`DELETE .../curation-views/{name}` | *`curation view delete`, pide a no ser que *`--yes` | *`delete_curation_view`, con *`--allow-destructive` |

El *SDK es *`CurationViewService` (*`create`, *`list`, *`show`, *`revise`, *`run`, *`freeze`,
*`set_item_status`, *`delete`). El CLI  *`--json` y *MCP  los resultados son tono  para claves los #ente
de RESTO.

### Ejemplos

Cada bloque abajo hace la misma cosa: salva una vista de cada cuenta de clase, lo corre, asoma su
frescura y elementos pendientes, y marca el primer un revisó. La vista está nombrada *`every-class`,
y *`project_id` y *`dataset_id` es el *ids de un proyecto cuyo *dataset #sello de controles.
*`tests/docs/test_executable_examples.py` Corre todo cuatro contra un sintético *workspace.

Con el *SDK, *`workspace` es un abierto *`WorkspaceService`.

*<!-- runnable-example: curation-sdk -->
```python
from visionset.kernel.domain import (
    AnalyticsScopeKind,
    AnalyticsScopeRef,
    CurationItemStatus,
    CurationViewKind,
    CurationViewSpec,
)
from visionset.kernel.services import CurationViewService

views = CurationViewService(workspace)
spec = CurationViewSpec(
    kind=CurationViewKind.ANALYTICS_SELECTION,
    scope=AnalyticsScopeRef(kind=AnalyticsScopeKind.DATASET, id=dataset_id),
    parameters={"metric": "class_counts"},
)
views.create(project_id, "every-class", spec)  # stores the spec, computes nothing
views.run(project_id, "every-class")
shown = views.show(project_id, "every-class", status=CurationItemStatus.PENDING)
print(shown.freshness, [item.key for item in shown.items])
views.set_item_status(project_id, "every-class", shown.items[0].key, CurationItemStatus.REVIEWED)
```

Encima RESTO, *`client` es un *`httpx.Client` en el servidor que envía
*`Authorization: Bearer <token>`.

*<!-- runnable-example: curation-rest -->
```python
views = f"/projects/{project_id}/curation-views"
spec = {
    "kind": "analytics_selection",
    "scope": {"kind": "dataset", "id": str(dataset_id)},
    "parameters": {"metric": "class_counts"},
}
client.post(views, json={"name": "every-class", "spec": spec}).raise_for_status()
client.post(f"{views}/every-class/run").raise_for_status()
shown = client.get(f"{views}/every-class", params={"status": "pending"}).json()
print(shown["freshness"], [item["key"] for item in shown["items"]])
marked = client.post(
    f"{views}/every-class/item-status",
    json={"key": shown["items"][0]["key"], "status": "reviewed"},
)
marked.raise_for_status()
```

De una terminal, con *`VISIONSET_WORKSPACE` nombrando el *workspace, *`$PROJECT` el nombre del proyecto
o *id, y una lima *`spec.json` holding *`{"parameters": {"metric": "class_counts"}}`. *`$ITEM_KEY`
Es uno de los tonos listó en *`pending.json`.

*<!-- runnable-example: curation-cli -->
```bash
visionset curation view create every-class --project "$PROJECT" \
  --kind analytics_selection --spec spec.json
visionset curation view run every-class --project "$PROJECT"
visionset curation view show every-class --project "$PROJECT" --status pending --json > pending.json
visionset curation view status every-class "$ITEM_KEY" reviewed --project "$PROJECT"
```

De un *MCP cliente, *`session` es una sesión de cliente conectada del *`mcp` Pitón *SDK.

*<!-- runnable-example: curation-mcp -->
```python
view = {"project": str(project_id), "name": "every-class"}
spec = {"parameters": {"metric": "class_counts"}}
await session.call_tool(
    "create_curation_view", {**view, "kind": "analytics_selection", "spec": spec}
)
await session.call_tool("run_curation_view", view)
pending = {**view, "status": "pending"}
shown = (await session.call_tool("get_curation_view", pending)).structured_content
print(shown["freshness"], [item["key"] for item in shown["items"]])
marked = await session.call_tool(
    "set_curation_item_status",
    {**view, "key": shown["items"][0]["key"], "status": "reviewed"},
)
assert "error" not in marked.structured_content  # a refusal is {"error": {...}}, never isError
```

### En el navegador

El *Dataset la sección es [*Analytics *view](analytics.md#the-browser-view) salva y abre vistas.
Creando una vista de otra clase, revisando un y leyendo una revisión más temprana no es en el
navegador.

- **Salvar la vista** mantiene la medida, agrupación, filtros y barra seleccionada para la versión abierta, como un
  *`analytics_selection` en *`query` modo. Un almacenado *`bucket` es un tono sin su faceta, así que una barra
  cuyo clave otras acciones de barra, o puede compartir porque la respuesta no es leer entero, no es salvado en
  su propio: la persona puede salvar todo contó en cambio. El *embedding el mapa no es una medida y
  no puede ser salvado.
- **Salvó las vistas** lista cada vista del proyecto. Uno abrió allí dice qué  mide, la
  versión  estuvo salvado para, si su evidencia es parte actual  por parte, su cobertura y sus
  elementos. Leyendo  computa nada; *la* carrera *y La Congelación* hacen.
- **Abierto en *Analytics** va a la versión la vista estuvo salvada para y restaura la misma cuestión.
   Es *withheld, con la razón, para una vista *Analytics no puede asomar exactamente: otra clase, varios
  valores de uno filtran, otro *`bins`, *`mode` o uso de modelo, un filtro de ruptura en una emisión sin una
  ruptura, o una versión que está ido. Una barra salvada la respuesta ya no los controles está dicho, y todo
  contó está asomado.
- **Cada elemento** es marcado pendiente, revisado o *skipped en la revisión asomada.

Eliminando una vista lo saca, sus revisiones y sus estados de reseña, y nada unos nombres de vista.
Eliminando el proyecto elimina sus vistas.

## Negativas

| Código | Cuando |
| --- | --- |
| 404 *`PROJECT_NOT_FOUND` | El proyecto no existe |
| 404 *`CURATION_VIEW_NOT_FOUND` | Ninguna vista de aquel nombre en este proyecto, o ninguna revisión de aquel número. La vista de otro proyecto lee la misma manera |
| 404 *`CURATION_ITEM_NOT_FOUND` | Ningún elemento con aquel tono en la revisión |
| 404 *`DATASET_NOT_FOUND`, *`RELEASE_NOT_FOUND` | El alcance no es un *dataset o emisión de este proyecto |
| 409 *`CURATION_VIEW_NAME_TAKEN` | El proyecto ya tiene una vista de aquel nombre |
| 409 *`CURATION_VIEW_FROZEN` | *`run` en una vista cuya revisión más nueva está congelada |
| 409 *`STALE_WRITE` | Otro escritor añadió una revisión después de este un leído la vista, o la evidencia cambiada mientras la vista estuvo computada; leído lo otra vez y *retry |
| 422 *`CURATION_VIEW_SPEC_INVALID` | Un *spec sus residuos amables, un resultado encima 10,000 elementos, o una computación que no puede contestar ahora |
| 422 *`INVALID_NAME` | Un nombre que no es una babosa |

La negativa propia de una computación logra la visita sin cambios, por ejemplo *`INVALID_SUBSET_PARAMETERS`
para un presupuesto por encima de los vectores comparables.

## Evaluando una vista

El protocolo el *kernel las pruebas siguen, en imágenes sintéticas con mano-#sello y vectores colocados:

1. **Viaje de ronda.** Salvar un *spec, leído lo atrás, salvar el leer *spec bajo otro nombre: los
   bytes canónicos y *`spec_digest` es igual.
2. **Cada partidos amables su computación.** Una carrera es ordenó los elementos son los  los regresos
   de computación envueltos para las mismas entradas.
3. **Reproducibilidad.** Corriendo evidencia sin cambios dos veces, y congelándolo, da igual
   *`result_digest`, evidencia igual e igual ordenó tonos.
4. ***Staleness.** Añadiendo o sacando una #sello hace *`scope` *stale; almacenando un vector nuevo hace
   *`vectors` *stale; cambiando la reseña *queue  los umbrales hace *`algorithm` *stale; un revisado
   *spec lee *`missing` hasta que  está corrido. Ninguno de estos *recompute la vista.
5. **Ningún escribir-a través de.** Poniendo las #sello de hojas del estado de cada elemento, progreso de trabajo, lotes, el
   *dataset y cada emisión sin cambios, y una emisión es manifestar los bytes y la verificación intactos.
6. **Aislamiento.** La vista de otro proyecto no es encontrado, y un *spec nombrando otro proyecto
   *dataset o la emisión está rechazada.
