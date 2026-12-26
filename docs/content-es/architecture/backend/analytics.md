# Analítica

`AnalyticsService`, en [`src/visionset/kernel/services/`](../../../../src/visionset/kernel/services/),
responde una métrica sobre un alcance. Esta página muestra cómo se arma una respuesta, quién es dueño
de cada parte y qué la identifica. El significado de cada métrica está en
[analítica de datasets](../../analytics.md), y las reglas que valen para todas están en
[la decisión](../decisions/an-analytics-result-names-its-evidence-and-a-read-never-writes.md).

## Flujo de datos

```mermaid
flowchart LR
    subgraph Asked["Operaciones que pide una persona"]
        Embed["EmbeddingService"]
        Publish["ReleaseService.publish"]
        Save["CurationViewService\nrun · freeze"]
        Export["ReleaseService.export"]
    end

    subgraph Stored["Workspace"]
        Trunk[("miembros del dataset\ny etiquetas")]
        Vectors[("vectores de embedding")]
        Manifests[("manifiestos de release")]
        Views[("revisiones de vistas guardadas")]
        Pixels[("archivos de imagen")]
    end

    subgraph Read["Lecturas - no se guarda nada"]
        Evidence["ScopeEvidence\nmiembros + revisión"]
        Service["AnalyticsService"]
        Signals["QualityService\nseñales de imagen"]
    end

    Surfaces["REST · CLI · MCP · tu programa"]
    Report["visionset-export-report.json"]

    Embed --> Vectors
    Publish --> Manifests
    Save --> Views
    Trunk --> Publish
    Manifests --> Export
    Export --> Report

    Trunk --> Evidence
    Manifests --> Evidence
    Evidence --> Service
    Vectors --> Service
    Pixels --> Signals
    Signals --> Service
    Service --> Surfaces
    Service --> Save
```

Las lecturas y las escrituras solo se cruzan en el workspace. Ninguna métrica se ejecuta como un
[trabajo en segundo plano](jobs.md), y nada de lo que calcula una consulta se conserva para la
siguiente.

Los servicios llegan al workspace a través de puertos, así que el mismo cálculo funciona sobre
cualquier adaptador:

| Puerto | Adaptador | Qué lee la analítica a través de él |
| --- | --- | --- |
| `MetadataStore` | `SqliteMetadataStore` | miembros, etiquetas, estado de revisión, apariciones, descriptores de vectores |
| `BlobStore` | `FilesystemBlobStore` | manifiestos de release, vectores almacenados, archivos de imagen |
| `ImageSignalMeter` | `PillowImageSignalMeter` | nitidez, brillo, contraste y recorte de una imagen |

Nada avisa que una respuesta quedó desactualizada. La revisión se vuelve a calcular en la siguiente
llamada y se compara:

```mermaid
sequenceDiagram
    participant C as quien llama
    participant A as AnalyticsService
    participant S as ScopeEvidence
    C->>A: consulta
    A->>S: lee el alcance
    S-->>A: miembros, revisión R1
    A-->>C: respuesta, token ligado a R1
    Note over S: alguien edita una etiqueta
    C->>A: resuelve el token
    A->>S: vuelve a leer el alcance
    S-->>A: miembros, revisión R2
    A-->>C: ANALYTICS_SELECTION_STALE
```

## Quién calcula, conserva e invalida cada cosa

| Evidencia o resultado | Lo calcula | Se conserva en | Qué lo deja desactualizado | Lo leen |
| --- | --- | --- | --- | --- |
| Miembros y etiquetas de un alcance, con su revisión | `ScopeEvidence`, en cada llamada | ningún lado | cualquier cambio en lo que entra en su digest | la analítica y las vistas guardadas |
| Respuesta de una métrica | `AnalyticsService`, en cada llamada | ningún lado | sus tokens y cursores se rechazan en cuanto cambian el alcance, los vectores o los parámetros que incorporan | todas las superficies |
| Señales de imagen | `QualityService`, en cada llamada | ningún lado | cambian las imágenes medidas o sus valores | la analítica y la calidad |
| Vectores de embedding | `EmbeddingService`, cuando se le pide | una fila y un archivo direccionado por contenido | cambia el contenido o la revisión del modelo; el vector anterior se conserva y se considera obsoleto | la analítica, la calidad y las vistas guardadas |
| Revisión de una vista guardada | `CurationViewService`, cuando se le pide | SQLite, como registro | nunca se reemplaza; una lectura informa `fresh`, `stale` o `missing` | las vistas de curación |
| Manifiesto de release | `ReleaseService.publish` | un archivo direccionado por contenido, como registro | nada | la analítica y las exportaciones |
| Vista previa de la partición | `ReleaseService.preview_split`, en cada llamada | ningún lado | es provisional y no lleva revisión; no guarda nada, pero retiene el bloqueo de escritura del workspace mientras lee | la CLI, MCP y el SDK |
| Informe de exportación | `ReleaseService.export` | el directorio de exportación | nada; describe archivos ya escritos | quien tenga la exportación |

## Qué identifica una respuesta

| Parte | Dónde está | Qué cubre |
| --- | --- | --- |
| Población | `scope.kind`, `scope.id` | qué dataset o release |
| Revisión | `scope.evidence_revision` | los miembros, el contenido, los tamaños, las etiquetas, el estado de revisión y las apariciones de un dataset, como un SHA-256; el id propio de una release |
| Vectores | `+` y un digest después de la revisión | qué vectores almacenados estaban vigentes, para una métrica que los compara |
| Parámetros | `provenance.params_hash` | filtros, agrupación, intervalos, y los umbrales y la versión de las métricas de calidad y de vectores |
| Algoritmo | `provenance.algorithm`, `provenance.version` | qué regla produjo el número |
| Restricción | `within`, solo dentro de los tokens | la selección a la que se restringió un lado de una comparación; los campos de la respuesta no la muestran |

### Lo que la identidad no cubre

Quien reutilice una respuesta o añada una métrica tiene que tener esto en cuenta:

- **La revisión de un dataset no cubre la lista de clases del proyecto.** El digest abarca las
  etiquetas que existen, así que añadir una clase que nadie usó no la cambia. Una métrica que informe
  las clases ausentes tiene que sumar la versión del esquema que leyó.
- **Algunas métricas no incorporan la versión de su algoritmo ni sus umbrales.** Son `class_counts`,
  las métricas de composición, las de revisión y la regla de hash exacto de `split_leakage`. Su
  respuesta declara la versión, pero una selección emitida antes de un cambio en una de esas reglas
  se resolvería con la nueva. `review_queue` no incorpora ni informa los umbrales con los que juzga.
- **Los píxeles se incorporan en un solo lugar.** Una selección de `image_quality_distribution` lleva
  un digest de lo que midió. Sus cursores no, y tampoco los tokens y cursores de
  `quality_issue_counts`, así que un archivo de imagen que desaparece cambia lo que esos resuelven.
- **Las apariciones de una release pueden aumentar.** Sus miembros y etiquetas están congelados, pero
  las apariciones en fotogramas que enumera una selección se leen del workspace, así que importar un
  clip puede añadir algunas sin mover la revisión. Las vistas guardadas añaden un digest de ellas.
- **El `manifest_hash` de una release no es su revisión para la analítica.** El hash nombra los bytes
  almacenados y prueba que están intactos. Dos releases con el mismo contenido lo comparten y aun así
  tienen ids distintos.

## Cobertura y estados faltantes

| Situación | Qué dice la respuesta |
| --- | --- |
| Se midió y no hay ninguno | `available`, sin ningún grupo o con un valor cero, y `coverage` completa |
| Algunos elementos no se pudieron medir | `available`, con el resto en `coverage.missing` o `coverage.stale` |
| Elementos a los que la métrica no se aplica, o muy pocos vectores para puntuar | `available`; `coverage.measured` los deja fuera y `reason` explica por qué, salvo que `quality_issue_counts` muestra los activos que no son imágenes solo como la diferencia entre `total` y `measured` |
| La pregunta no se puede responder aquí | `unavailable`, con un `reason` |
| La evidencia cambió desde que se emitió un token o un cursor | se rechaza como `ANALYTICS_SELECTION_STALE` |

`status` también declara `stale`, y hoy nada lo devuelve, porque una respuesta siempre se calcula a
partir de la evidencia que nombra. `AnalyticsCoverage` es la medida compartida de completitud. El
`CurationCoverage` de una vista guardada además cuenta las búsquedas saturadas, que solo existen en
sus comparaciones de vectores.

## Respuestas de ejemplo

Provienen de un dataset pequeño de cuatro imágenes y cinco etiquetas. Los tokens están abreviados
como `…`, y el informe de exportación está resumido: conserva una sola entrada de una lista y omite
algunas claves.

### Un dataset vivo

La revisión es un digest, así que cambia con la siguiente edición.

```json
{
  "schema_version": 1,
  "scope": {
    "kind": "dataset",
    "id": "6dc4159c-8528-411e-b122-38e2684fca91",
    "evidence_revision": "412682a6a7e5a2403049ab1d4a7cf746b4dee370f7535dfb02d6cbdfc47f871d",
    "computed_at": "2026-12-26T10:48:09.624970Z"
  },
  "metric": "class_counts",
  "status": "available",
  "reason": null,
  "unit": "annotations",
  "group_by": "class",
  "denominator": { "name": "annotations", "value": 5 },
  "denominators": [],
  "coverage": { "total": 4, "measured": 4, "missing": 0, "stale": 0 },
  "provenance": {
    "algorithm": "class_counts",
    "version": 1,
    "params_hash": "d2cfbade114e7b75289720481adc2988b4c2db50a14715e156703caa5252253d",
    "thresholds": null,
    "embedding_model": null
  },
  "buckets": [
    {
      "key": "lane",
      "value": 1,
      "assets": 1,
      "per_asset": null,
      "selection": { "token": "…", "assets": 1 },
      "facet": null
    }
  ],
  "histogram": null,
  "next_cursor": "…",
  "selection": { "token": "…", "assets": 3 }
}
```

### Una release inmutable

La misma pregunta sobre una release de ese dataset. La revisión es el id de la release.
`params_hash` es igual, porque la pregunta es la misma.

```json
{
  "schema_version": 1,
  "scope": {
    "kind": "release",
    "id": "55517741-43db-47da-8dfd-c9a1d5ff010e",
    "evidence_revision": "55517741-43db-47da-8dfd-c9a1d5ff010e",
    "computed_at": "2026-12-26T10:48:09.664252Z"
  },
  "metric": "class_counts",
  "status": "available",
  "reason": null,
  "unit": "annotations",
  "group_by": "class",
  "denominator": { "name": "annotations", "value": 5 },
  "denominators": [],
  "coverage": { "total": 4, "measured": 4, "missing": 0, "stale": 0 },
  "provenance": {
    "algorithm": "class_counts",
    "version": 1,
    "params_hash": "d2cfbade114e7b75289720481adc2988b4c2db50a14715e156703caa5252253d",
    "thresholds": null,
    "embedding_model": null
  },
  "buckets": [
    {
      "key": "lane",
      "value": 1,
      "assets": 1,
      "per_asset": null,
      "selection": { "token": "…", "assets": 1 },
      "facet": null
    }
  ],
  "histogram": null,
  "next_cursor": "…",
  "selection": { "token": "…", "assets": 3 }
}
```

### Una exportación efectiva

Lo que lee un entrenador es una release después de que un formato, un destino, una selección de
clases y una receta la redujeron o modificaron. Esa población no es un alcance de la analítica, y
ninguna métrica se ejecuta sobre ella. Lo que la describe es el informe que la exportación escribe
junto a sus archivos. `excluded_annotations` cuenta las etiquetas que descartan el formato, el
destino o un recorte. Las que quita una selección de clases se cuentan solo en `class_selection`, y
las reducidas, en `degraded_annotations`. Sin una receta, `preprocessing` es nulo, así que el informe
dice qué se descartó pero no qué archivos se escribieron.

```json
{
  "report_version": 3,
  "release_id": "5e32814d-7e88-4022-bb27-ac70df556914",
  "format": "coco",
  "target": null,
  "compatible": false,
  "format_is_lossy": false,
  "consent_required": true,
  "excluded_annotations": 1,
  "excluded_assets": 1,
  "classes": [
    {
      "label_class": "tag",
      "geometry": "classification_tag",
      "status": "dropped",
      "reason": "coco cannot place a classification_tag and drops it",
      "annotations": 1,
      "assets": 1
    }
  ],
  "preprocessing": {
    "recipe_name": "small",
    "recipe_hash": "7724aa79667d772d8f23fdd43348e47f512bb8edc7c683ca4e11ee239b1f016f",
    "spec": {
      "target": null,
      "steps": [
        { "kind": "resize", "strategy": "stretch", "width": 32, "height": 32, "pad_value": 114 }
      ],
      "variants_per_asset": 0
    },
    "pillow_version": "13.0.0",
    "drivers": [
      {
        "step_kind": "resize",
        "name": "visionset.preprocessing.pillow.PillowResizeDriver",
        "version": "0.3.1"
      }
    ],
    "mapping": [
      {
        "file": "images/train/0a5258e2fd32139bacb0f22c8b2a07da14e3483cb40a4b85a03800ac941db7ba.png",
        "source_content_hash": "0a5258e2fd32139bacb0f22c8b2a07da14e3483cb40a4b85a03800ac941db7ba",
        "exported_sha256": "8e1b9f36f8e2e5bea8af8deaea406fa7d30f667f6eaf2feabe1dee2b5b971e2e",
        "variant": 0
      }
    ]
  }
}
```

El informe no tiene un digest único de la exportación ni registra la versión del exportador. Dos
exportaciones son la misma población cuando coinciden la release, el formato, el destino, la
selección de clases y el `recipe_hash`, y la misma build de VisionSet, el mismo plugin exportador y
los mismos drivers escribieron ambas.

## Quién es dueño de la forma

`visionset.kernel.domain` define la consulta, el resultado y los tokens. Los modelos del servidor y
[`wire`](wire.md) son sus dos grafías, mantenidas iguales entre sí mediante pruebas, y `openapi.json`
y los tipos del navegador se generan a partir de los del servidor. Una métrica nueva añade una
entrada al catálogo y un cálculo sobre `ScopeEvidence`; no añade otro lector del dataset ni un
segundo tipo de resultado.

El `schema_version` de una respuesta cubre su propia forma. Es independiente del `schema_version` de
anotación de una release, del `report_version` de una exportación y del formato del workspace.
