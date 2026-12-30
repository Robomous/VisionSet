/**
 * DO NOT EDIT — generated from the repo-root openapi.json.
 *
 * Regenerate with `pnpm generate:client` and commit the result. CI fails on drift.
 *
 * One check per schema a 2xx JSON response can carry, plus one alias per operation named
 * after its `operationId`. `unwrap` takes the alias, so a response that is well-formed JSON
 * and the wrong document is reported as MALFORMED_RESPONSE instead of reaching a renderer.
 *
 * Two things are deliberately **not** checked, and both are argued in `../data/check.ts`:
 * `format` (a `uuid` is validated as a string and nothing more), and unknown keys (a server
 * that grows a field must not break an older client).
 */

import {
  arrayOf,
  checkBlob,
  checkNoContent,
  either,
  isBoolean,
  isInteger,
  isJsonValue,
  isNull,
  isNumber,
  isString,
  lit,
  mapOf,
  object,
  oneOf,
  openOneOf,
  tagged,
  tuple,
} from "../data/check";
import type { Check } from "../data/check";
import type { components, operations } from "./api";

type Schemas = components["schemas"];

export const checkAnalyticsDeltaOut: Check<Schemas["AnalyticsDeltaOut"]> =
  /*#__PURE__*/ object({ "baseline": [true, either([isInteger, isNumber, isNull] as const)], "delta": [true, either([isInteger, isNumber, isNull] as const)], "facet": [true, either([isString, isNull] as const)], "key": [true, isString], "proposed": [true, either([isInteger, isNumber, isNull] as const)] } as const);

export const checkAnalyticsIncompatibilityOut: Check<Schemas["AnalyticsIncompatibilityOut"]> =
  /*#__PURE__*/ object({ "baseline": [true, either([isString, isNull] as const)], "field": [true, isString], "proposed": [true, either([isString, isNull] as const)] } as const);

export const checkAnalyticsMetric: Check<Schemas["AnalyticsMetric"]> =
  /*#__PURE__*/ oneOf(["class_counts", "geometry_distribution", "quality_issue_counts", "diversity", "split_leakage", "disagreement", "comparison", "class_distribution", "split_breakdown", "image_dimensions", "object_count_histogram", "spatial_distribution", "review_status_breakdown", "reviewed_negatives", "label_verification", "confidence_distribution", "review_queue", "class_confusion", "precision_recall", "image_quality_distribution", "embedding_score_distribution"] as const);

export const checkSelectionRefOut: Check<Schemas["SelectionRefOut"]> =
  /*#__PURE__*/ object({ "assets": [true, isInteger], "token": [true, isString] } as const);

export const checkAnalyticsOverlapOut: Check<Schemas["AnalyticsOverlapOut"]> =
  /*#__PURE__*/ object({ "only_baseline": [true, checkSelectionRefOut], "only_proposed": [true, checkSelectionRefOut], "shared": [true, checkSelectionRefOut] } as const);

export const checkAnalyticsBucketOut: Check<Schemas["AnalyticsBucketOut"]> =
  /*#__PURE__*/ object({ "assets": [true, isInteger], "facet": [true, either([isString, isNull] as const)], "key": [true, isString], "per_asset": [true, either([isNumber, isNull] as const)], "selection": [true, checkSelectionRefOut], "value": [true, either([isInteger, isNumber] as const)] } as const);

export const checkAnalyticsCoverageOut: Check<Schemas["AnalyticsCoverageOut"]> =
  /*#__PURE__*/ object({ "measured": [true, isInteger], "missing": [true, isInteger], "stale": [true, isInteger], "total": [true, isInteger] } as const);

export const checkAnalyticsDenominatorOut: Check<Schemas["AnalyticsDenominatorOut"]> =
  /*#__PURE__*/ object({ "name": [true, isString], "value": [true, isInteger] } as const);

export const checkAnalyticsGroupBy: Check<Schemas["AnalyticsGroupBy"]> =
  /*#__PURE__*/ oneOf(["class", "geometry_kind", "split", "width", "height", "aspect_ratio", "issue", "split_pair", "similarity", "provenance", "sharpness", "brightness", "contrast", "clipped_fraction", "short_edge", "uniqueness", "representativeness", "outlier_score", "relative_box_area", "mask_area", "geometry_anomaly"] as const);

export const checkAnalyticsHistogramOut: Check<Schemas["AnalyticsHistogramOut"]> =
  /*#__PURE__*/ object({ "counts": [true, arrayOf(isInteger)], "edges": [true, arrayOf(isNumber)] } as const);

export const checkEmbeddingModelOut: Check<Schemas["EmbeddingModelOut"]> =
  /*#__PURE__*/ object({ "model_id": [true, isString], "preprocessing_hash": [true, isString], "revision": [true, isString] } as const);

export const checkAnalyticsProvenanceOut: Check<Schemas["AnalyticsProvenanceOut"]> =
  /*#__PURE__*/ object({ "algorithm": [true, isString], "embedding_model": [true, either([checkEmbeddingModelOut, isNull] as const)], "params_hash": [true, isString], "thresholds": [true, either([mapOf(isNumber), isNull] as const)], "version": [true, isInteger] } as const);

export const checkAnalyticsQuantilesOut: Check<Schemas["AnalyticsQuantilesOut"]> =
  /*#__PURE__*/ object({ "annotations": [true, isInteger], "assets": [true, isInteger], "label_class": [true, either([isString, isNull] as const)], "missing": [true, isInteger], "p25": [true, either([isNumber, isNull] as const)], "p5": [true, either([isNumber, isNull] as const)], "p50": [true, either([isNumber, isNull] as const)], "p75": [true, either([isNumber, isNull] as const)], "p95": [true, either([isNumber, isNull] as const)], "split": [true, either([oneOf(["train", "val", "test"] as const), isNull] as const)] } as const);

export const checkAnalyticsScopeKind: Check<Schemas["AnalyticsScopeKind"]> =
  /*#__PURE__*/ oneOf(["dataset", "release", "view"] as const);

export const checkAnalyticsScopeOut: Check<Schemas["AnalyticsScopeOut"]> =
  /*#__PURE__*/ object({ "computed_at": [true, isString], "evidence_revision": [true, isString], "id": [true, isString], "kind": [true, checkAnalyticsScopeKind] } as const);

export const checkAnalyticsStatus: Check<Schemas["AnalyticsStatus"]> =
  /*#__PURE__*/ oneOf(["available", "unavailable", "stale"] as const);

export const checkAnalyticsResultOut: Check<Schemas["AnalyticsResultOut"]> =
  /*#__PURE__*/ object({ "buckets": [true, arrayOf(checkAnalyticsBucketOut)], "coverage": [true, either([checkAnalyticsCoverageOut, isNull] as const)], "denominator": [true, either([checkAnalyticsDenominatorOut, isNull] as const)], "denominators": [true, arrayOf(checkAnalyticsDenominatorOut)], "group_by": [true, either([checkAnalyticsGroupBy, isNull] as const)], "histogram": [true, either([checkAnalyticsHistogramOut, isNull] as const)], "metric": [true, checkAnalyticsMetric], "next_cursor": [true, either([isString, isNull] as const)], "provenance": [true, either([checkAnalyticsProvenanceOut, isNull] as const)], "quantile_rows": [true, isInteger], "quantiles": [true, arrayOf(checkAnalyticsQuantilesOut)], "reason": [true, either([isString, isNull] as const)], "schema_version": [true, isInteger], "scope": [true, checkAnalyticsScopeOut], "selection": [true, either([checkSelectionRefOut, isNull] as const)], "status": [true, checkAnalyticsStatus], "unit": [true, either([isString, isNull] as const)] } as const);

export const checkAnalyticsComparisonOut: Check<Schemas["AnalyticsComparisonOut"]> =
  /*#__PURE__*/ object({ "baseline": [true, checkAnalyticsResultOut], "compatible": [true, isBoolean], "deltas": [true, arrayOf(checkAnalyticsDeltaOut)], "incompatibilities": [true, arrayOf(checkAnalyticsIncompatibilityOut)], "metric": [true, checkAnalyticsMetric], "overlap": [true, checkAnalyticsOverlapOut], "proposed": [true, checkAnalyticsResultOut], "schema_version": [true, isInteger] } as const);

export const checkAnalyticsMetricInfoOut: Check<Schemas["AnalyticsMetricInfoOut"]> =
  /*#__PURE__*/ object({ "available": [true, isBoolean], "group_by": [true, arrayOf(checkAnalyticsGroupBy)], "name": [true, checkAnalyticsMetric], "reason": [true, either([isString, isNull] as const)], "unit": [true, isString] } as const);

export const checkAnalyticsMetricPage: Check<Schemas["AnalyticsMetricPage"]> =
  /*#__PURE__*/ object({ "items": [true, arrayOf(checkAnalyticsMetricInfoOut)], "total": [true, isInteger] } as const);

export const checkBackgroundJobState: Check<Schemas["BackgroundJobState"]> =
  /*#__PURE__*/ oneOf(["queued", "running", "succeeded", "failed", "cancelled"] as const);

export const checkItemFailureOut: Check<Schemas["ItemFailureOut"]> =
  /*#__PURE__*/ object({ "name": [true, isString], "reason": [true, isString] } as const);

export const checkJsonValue: Check<Schemas["JsonValue"]> =
  /*#__PURE__*/ isJsonValue;

export const checkBackgroundJobOut: Check<Schemas["BackgroundJobOut"]> =
  /*#__PURE__*/ object({ "attempt": [true, isInteger], "cancel_requested": [true, isBoolean], "created_at": [true, isString], "error": [true, either([isString, isNull] as const)], "error_code": [true, either([isString, isNull] as const)], "failures": [true, arrayOf(checkItemFailureOut)], "finished_at": [true, either([isString, isNull] as const)], "id": [true, isString], "processed": [true, isInteger], "result": [true, mapOf(checkJsonValue)], "started_at": [true, either([isString, isNull] as const)], "state": [true, checkBackgroundJobState], "total": [true, either([isInteger, isNull] as const)], "type": [true, isString] } as const);

export const checkAnalyticsRefreshStatusOut: Check<Schemas["AnalyticsRefreshStatusOut"]> =
  /*#__PURE__*/ object({ "answers": [true, isInteger], "computed_at": [true, either([isString, isNull] as const)], "current": [true, isBoolean], "dataset_id": [true, isString], "job": [true, either([checkBackgroundJobOut, isNull] as const)], "kept": [true, isInteger] } as const);

export const checkBboxBody: Check<Schemas["BboxBody"]> =
  /*#__PURE__*/ object({ "height": [true, isNumber], "type": [true, lit("bbox")], "width": [true, isNumber], "x": [true, isNumber], "y": [true, isNumber] } as const);

export const checkClassificationBody: Check<Schemas["ClassificationBody"]> =
  /*#__PURE__*/ object({ "type": [true, lit("classification_tag")] } as const);

export const checkCuboid3DBody: Check<Schemas["Cuboid3DBody"]> =
  /*#__PURE__*/ object({ "center": [true, tuple([isNumber, isNumber, isNumber] as const)], "size": [true, tuple([isNumber, isNumber, isNumber] as const)], "type": [true, lit("cuboid_3d")], "yaw": [true, isNumber] } as const);

export const checkInferenceComponentBody: Check<Schemas["InferenceComponentBody"]> =
  /*#__PURE__*/ object({ "model_id": [true, isString], "model_revision": [true, isString], "parameters": [false, mapOf(either([isBoolean, isInteger, isNumber, isString] as const))], "prompt": [false, either([isString, isNull] as const)], "role": [true, isString], "runtime": [false, either([isString, isNull] as const)], "task": [false, either([isString, isNull] as const)] } as const);

export const checkInferenceProvenanceOut: Check<Schemas["InferenceProvenanceOut"]> =
  /*#__PURE__*/ object({ "components": [false, arrayOf(checkInferenceComponentBody)], "minimum_confidence": [false, either([isNumber, isNull] as const)], "model_id": [true, isString], "model_revision": [true, isString], "prompt": [true, either([isString, isNull] as const)], "runtime": [true, either([isString, isNull] as const)], "task": [true, either([isString, isNull] as const)] } as const);

export const checkVertexVisibility: Check<Schemas["VertexVisibility"]> =
  /*#__PURE__*/ oneOf([0, 1, 2] as const);

export const checkKeypointsBody: Check<Schemas["KeypointsBody"]> =
  /*#__PURE__*/ object({ "points": [true, arrayOf(tuple([isNumber, isNumber] as const))], "type": [true, lit("keypoints")], "visibility": [false, arrayOf(checkVertexVisibility)] } as const);

export const checkMaskBody: Check<Schemas["MaskBody"]> =
  /*#__PURE__*/ object({ "counts": [true, isString], "size": [true, tuple([isInteger, isInteger] as const)], "type": [true, lit("mask")] } as const);

export const checkObbBody: Check<Schemas["ObbBody"]> =
  /*#__PURE__*/ object({ "angle": [true, isNumber], "cx": [true, isNumber], "cy": [true, isNumber], "height": [true, isNumber], "type": [true, lit("obb")], "width": [true, isNumber] } as const);

export const checkPolygonBody: Check<Schemas["PolygonBody"]> =
  /*#__PURE__*/ object({ "points": [true, arrayOf(tuple([isNumber, isNumber] as const))], "type": [true, lit("polygon")] } as const);

export const checkPolyline3DBody: Check<Schemas["Polyline3DBody"]> =
  /*#__PURE__*/ object({ "points": [true, arrayOf(tuple([isNumber, isNumber, isNumber] as const))], "type": [true, lit("polyline_3d")], "visibility": [false, arrayOf(checkVertexVisibility)] } as const);

export const checkPolylineBody: Check<Schemas["PolylineBody"]> =
  /*#__PURE__*/ object({ "points": [true, arrayOf(tuple([isNumber, isNumber] as const))], "type": [true, lit("polyline")], "visibility": [false, arrayOf(checkVertexVisibility)] } as const);

export const checkAnnotationOut: Check<Schemas["AnnotationOut"]> =
  /*#__PURE__*/ object({ "asset_id": [true, isString], "attributes": [true, mapOf(either([isBoolean, isNumber, isString] as const))], "confidence": [true, either([isNumber, isNull] as const)], "geometry": [true, tagged("type", { "bbox": checkBboxBody, "classification_tag": checkClassificationBody, "cuboid_3d": checkCuboid3DBody, "keypoints": checkKeypointsBody, "mask": checkMaskBody, "obb": checkObbBody, "polygon": checkPolygonBody, "polyline": checkPolylineBody, "polyline_3d": checkPolyline3DBody })], "id": [true, isString], "inference": [true, either([checkInferenceProvenanceOut, isNull] as const)], "job_id": [true, either([isString, isNull] as const)], "label_class": [true, isString], "model_ref": [true, either([isString, isNull] as const)], "provenance": [true, oneOf(["human", "model", "import"] as const)], "schema_version": [true, isInteger] } as const);

export const checkAnnotationPage: Check<Schemas["AnnotationPage"]> =
  /*#__PURE__*/ object({ "items": [true, arrayOf(checkAnnotationOut)], "total": [true, isInteger] } as const);

export const checkCameraIntrinsicsOut: Check<Schemas["CameraIntrinsicsOut"]> =
  /*#__PURE__*/ object({ "cx": [true, isNumber], "cy": [true, isNumber], "fx": [true, isNumber], "fy": [true, isNumber], "height": [true, isInteger], "skew": [true, isNumber], "width": [true, isInteger] } as const);

export const checkDistortionOut: Check<Schemas["DistortionOut"]> =
  /*#__PURE__*/ object({ "k1": [true, isNumber], "k2": [true, isNumber], "k3": [true, isNumber], "model": [true, lit("plumb_bob")], "p1": [true, isNumber], "p2": [true, isNumber] } as const);

export const checkSensorExtrinsicsOut: Check<Schemas["SensorExtrinsicsOut"]> =
  /*#__PURE__*/ object({ "rotation": [true, tuple([tuple([isNumber, isNumber, isNumber] as const), tuple([isNumber, isNumber, isNumber] as const), tuple([isNumber, isNumber, isNumber] as const)] as const)], "translation": [true, tuple([isNumber, isNumber, isNumber] as const)] } as const);

export const checkCalibrationOut: Check<Schemas["CalibrationOut"]> =
  /*#__PURE__*/ object({ "distortion": [true, either([checkDistortionOut, isNull] as const)], "extrinsics": [true, checkSensorExtrinsicsOut], "intrinsics": [true, checkCameraIntrinsicsOut] } as const);

export const checkAssetCalibrationOut: Check<Schemas["AssetCalibrationOut"]> =
  /*#__PURE__*/ object({ "asset_id": [true, isString], "effective": [true, either([checkCalibrationOut, isNull] as const)], "override": [true, either([checkCalibrationOut, isNull] as const)] } as const);

export const checkDepthOrigin: Check<Schemas["DepthOrigin"]> =
  /*#__PURE__*/ oneOf(["measured", "imported", "estimated"] as const);

export const checkAssetDepthOut: Check<Schemas["AssetDepthOut"]> =
  /*#__PURE__*/ object({ "asset_id": [true, isString], "content_hash": [true, isString], "created_at": [true, isString], "height": [true, isInteger], "max_depth_m": [true, either([isNumber, isNull] as const)], "min_depth_m": [true, either([isNumber, isNull] as const)], "origin": [true, checkDepthOrigin], "source": [true, either([isString, isNull] as const)], "valid_pixel_count": [true, isInteger], "width": [true, isInteger] } as const);

export const checkImageFormat: Check<Schemas["ImageFormat"]> =
  /*#__PURE__*/ oneOf(["jpeg", "png"] as const);

export const checkPointCloudBoundsOut: Check<Schemas["PointCloudBoundsOut"]> =
  /*#__PURE__*/ object({ "maximum": [true, tuple([isNumber, isNumber, isNumber] as const)], "minimum": [true, tuple([isNumber, isNumber, isNumber] as const)] } as const);

export const checkPointCloudFormat: Check<Schemas["PointCloudFormat"]> =
  /*#__PURE__*/ oneOf(["pcd", "ply"] as const);

export const checkPointCloudMetadataOut: Check<Schemas["PointCloudMetadataOut"]> =
  /*#__PURE__*/ object({ "bounds": [true, checkPointCloudBoundsOut], "fields": [true, arrayOf(isString)], "format": [true, checkPointCloudFormat], "point_count": [true, isInteger] } as const);

export const checkAssetOut: Check<Schemas["AssetOut"]> =
  /*#__PURE__*/ object({ "content_hash": [true, isString], "format": [true, either([checkImageFormat, isNull] as const)], "frame_index": [true, either([isInteger, isNull] as const)], "frame_timestamp": [true, either([isNumber, isNull] as const)], "group_label": [true, either([isString, isNull] as const)], "has_depth": [true, isBoolean], "height": [true, either([isInteger, isNull] as const)], "id": [true, isString], "ingested_at": [true, either([isString, isNull] as const)], "modality": [true, oneOf(["image", "point_cloud"] as const)], "point_cloud": [true, either([checkPointCloudMetadataOut, isNull] as const)], "project_id": [true, isString], "source_id": [true, either([isString, isNull] as const)], "thumbnail_hash": [true, either([isString, isNull] as const)], "width": [true, either([isInteger, isNull] as const)] } as const);

export const checkAssetPage: Check<Schemas["AssetPage"]> =
  /*#__PURE__*/ object({ "items": [true, arrayOf(checkAssetOut)], "total": [true, isInteger] } as const);

export const checkAssetProgress: Check<Schemas["AssetProgress"]> =
  /*#__PURE__*/ oneOf(["unannotated", "pre_labeled", "annotated", "skipped", "review_pending", "accepted"] as const);

export const checkAssetProgressOut: Check<Schemas["AssetProgressOut"]> =
  /*#__PURE__*/ object({ "asset_id": [true, isString], "progress": [true, checkAssetProgress] } as const);

export const checkAugmentFamily: Check<Schemas["AugmentFamily"]> =
  /*#__PURE__*/ oneOf(["spatial", "photometric"] as const);

export const checkAugmentOp: Check<Schemas["AugmentOp"]> =
  /*#__PURE__*/ oneOf(["hflip", "brightness_contrast", "rot90", "vflip", "rotate", "hue_saturation", "gamma", "grayscale", "channel_shift", "autocontrast", "gaussian_blur", "motion_blur", "noise", "jpeg", "downscale", "coarse_dropout", "shadow", "vignette", "translate", "zoom", "shear", "random_crop", "random_resized_crop", "object_safe_crop", "mosaic", "fog", "perspective", "chromatic_aberration"] as const);

export const checkParameterKind: Check<Schemas["ParameterKind"]> =
  /*#__PURE__*/ oneOf(["float", "int", "bool"] as const);

export const checkAugmentParameterOut: Check<Schemas["AugmentParameterOut"]> =
  /*#__PURE__*/ object({ "default": [true, either([isBoolean, isInteger, isNumber] as const)], "description": [true, isString], "exclusive_minimum": [true, isBoolean], "inert": [true, isBoolean], "kind": [true, checkParameterKind], "maximum": [true, either([isInteger, isNumber, isNull] as const)], "minimum": [true, either([isInteger, isNumber, isNull] as const)], "name": [true, isString] } as const);

export const checkDepthRule: Check<Schemas["DepthRule"]> =
  /*#__PURE__*/ oneOf(["unchanged", "resampled", "dropped"] as const);

export const checkGeometryType: Check<Schemas["GeometryType"]> =
  /*#__PURE__*/ oneOf(["bbox", "obb", "polygon", "mask", "polyline", "keypoints", "cuboid_3d", "polyline_3d", "classification_tag"] as const);

export const checkLossPolicy: Check<Schemas["LossPolicy"]> =
  /*#__PURE__*/ oneOf(["lossless", "lossy"] as const);

export const checkSemanticEffect: Check<Schemas["SemanticEffect"]> =
  /*#__PURE__*/ oneOf(["preserves", "mirrors", "reorients", "recolors", "occludes", "obscures"] as const);

export const checkTask: Check<Schemas["Task"]> =
  /*#__PURE__*/ openOneOf(["detect", "segment", "classify", "pose", "obb", "semantic", "depth", "text_recognize"] as const);

export const checkAugmentOperationOut: Check<Schemas["AugmentOperationOut"]> =
  /*#__PURE__*/ object({ "depth": [true, checkDepthRule], "drivers": [true, arrayOf(isString)], "family": [true, checkAugmentFamily], "geometries": [true, arrayOf(checkGeometryType)], "loss": [true, checkLossPolicy], "modalities": [true, arrayOf(oneOf(["image", "point_cloud"] as const))], "op": [true, checkAugmentOp], "parameters": [true, arrayOf(checkAugmentParameterOut)], "preview": [true, isBoolean], "reads_donors": [true, isBoolean], "reads_labels": [true, isBoolean], "semantics": [true, checkSemanticEffect], "tasks": [true, arrayOf(checkTask)], "version": [true, isInteger] } as const);

export const checkAugmentOperationPage: Check<Schemas["AugmentOperationPage"]> =
  /*#__PURE__*/ object({ "items": [true, arrayOf(checkAugmentOperationOut)], "total": [true, isInteger] } as const);

export const checkBackgroundJobPage: Check<Schemas["BackgroundJobPage"]> =
  /*#__PURE__*/ object({ "items": [true, arrayOf(checkBackgroundJobOut)], "total": [true, isInteger] } as const);

export const checkAssetAction: Check<Schemas["AssetAction"]> =
  /*#__PURE__*/ openOneOf(["annotate", "observe", "skip", "restore", "confirm", "submit_for_review", "accept", "return_to_annotator"] as const);

export const checkObservedLabelOut: Check<Schemas["ObservedLabelOut"]> =
  /*#__PURE__*/ object({ "annotation_id": [true, isString], "label_class": [true, isString], "track_id": [true, isString] } as const);

export const checkWithheldActionsOut: Check<Schemas["WithheldActionsOut"]> =
  /*#__PURE__*/ object({ "actions": [true, arrayOf(checkAssetAction)], "code": [true, isString] } as const);

export const checkBatchAssetOut: Check<Schemas["BatchAssetOut"]> =
  /*#__PURE__*/ object({ "allowed_actions": [true, arrayOf(checkAssetAction)], "annotation_count": [true, isInteger], "bulk_confirmed": [true, isBoolean], "classes": [true, arrayOf(isString)], "content_hash": [true, isString], "format": [true, either([checkImageFormat, isNull] as const)], "frame_index": [true, either([isInteger, isNull] as const)], "frame_timestamp": [true, either([isNumber, isNull] as const)], "group_label": [true, either([isString, isNull] as const)], "has_depth": [true, isBoolean], "height": [true, either([isInteger, isNull] as const)], "id": [true, isString], "ingested_at": [true, either([isString, isNull] as const)], "job_id": [true, either([isString, isNull] as const)], "min_confidence": [true, either([isNumber, isNull] as const)], "modality": [true, oneOf(["image", "point_cloud"] as const)], "model_classes": [true, arrayOf(isString)], "model_count": [true, isInteger], "observed": [true, arrayOf(checkObservedLabelOut)], "point_cloud": [true, either([checkPointCloudMetadataOut, isNull] as const)], "progress": [true, either([checkAssetProgress, isNull] as const)], "project_id": [true, isString], "source_id": [true, either([isString, isNull] as const)], "thumbnail_hash": [true, either([isString, isNull] as const)], "unscored_model_count": [true, isInteger], "width": [true, either([isInteger, isNull] as const)], "withheld_actions": [true, arrayOf(checkWithheldActionsOut)] } as const);

export const checkBatchAssetPage: Check<Schemas["BatchAssetPage"]> =
  /*#__PURE__*/ object({ "items": [true, arrayOf(checkBatchAssetOut)], "total": [true, isInteger] } as const);

export const checkBatchDeletionOut: Check<Schemas["BatchDeletionOut"]> =
  /*#__PURE__*/ object({ "annotations_deleted": [true, isInteger], "assets_deleted": [true, isInteger], "assets_kept": [true, isInteger] } as const);

export const checkBatchAction: Check<Schemas["BatchAction"]> =
  /*#__PURE__*/ openOneOf(["approve", "start", "complete", "repin", "promote", "create_correction", "pre_label", "edit_membership", "rename", "delete"] as const);

export const checkBatchState: Check<Schemas["BatchState"]> =
  /*#__PURE__*/ oneOf(["draft", "approved", "in_annotation", "completed"] as const);

export const checkLiveness: Check<Schemas["Liveness"]> =
  /*#__PURE__*/ oneOf(["alive", "gone", "unknown"] as const);

export const checkPreLabelRunOut: Check<Schemas["PreLabelRunOut"]> =
  /*#__PURE__*/ object({ "annotation_job_id": [true, isString], "annotations_replaced": [true, either([isInteger, isNull] as const)], "assets_labeled": [true, either([isInteger, isNull] as const)], "assets_processed": [true, isInteger], "assets_protected": [true, either([isInteger, isNull] as const)], "assets_total": [true, either([isInteger, isNull] as const)], "error": [true, either([isString, isNull] as const)], "error_code": [true, either([isString, isNull] as const)], "job_id": [true, isString], "owner": [true, either([isString, isNull] as const)], "owner_liveness": [true, either([checkLiveness, isNull] as const)], "regions_discarded": [true, either([isInteger, isNull] as const)], "regions_out_of_bounds": [true, either([isInteger, isNull] as const)], "state": [true, checkBackgroundJobState], "stopped_early": [true, either([isBoolean, isNull] as const)] } as const);

export const checkProgressCounts: Check<Schemas["ProgressCounts"]> =
  /*#__PURE__*/ object({ "accepted": [true, isInteger], "annotated": [true, isInteger], "pre_labeled": [true, isInteger], "review_pending": [true, isInteger], "skipped": [true, isInteger], "total": [true, isInteger], "unannotated": [true, isInteger] } as const);

export const checkBatchOut: Check<Schemas["BatchOut"]> =
  /*#__PURE__*/ object({ "allowed_actions": [true, arrayOf(checkBatchAction)], "asset_count": [true, isInteger], "id": [true, isString], "modalities": [true, arrayOf(oneOf(["image", "point_cloud"] as const))], "name": [true, isString], "parent_batch_id": [true, either([isString, isNull] as const)], "pre_label_run": [true, either([checkPreLabelRunOut, isNull] as const)], "progress": [true, checkProgressCounts], "project_id": [true, isString], "promoted_asset_count": [true, isInteger], "schema_version": [true, either([isInteger, isNull] as const)], "state": [true, checkBatchState] } as const);

export const checkBatchFinishedOut: Check<Schemas["BatchFinishedOut"]> =
  /*#__PURE__*/ object({ "batch": [true, checkBatchOut], "jobs_completed": [true, isInteger] } as const);

export const checkBatchMembershipOut: Check<Schemas["BatchMembershipOut"]> =
  /*#__PURE__*/ object({ "batch": [true, checkBatchOut], "changed": [true, arrayOf(isString)] } as const);

export const checkBatchPage: Check<Schemas["BatchPage"]> =
  /*#__PURE__*/ object({ "items": [true, arrayOf(checkBatchOut)], "total": [true, isInteger] } as const);

export const checkBlockingAssetOut: Check<Schemas["BlockingAssetOut"]> =
  /*#__PURE__*/ object({ "annotations": [true, isInteger], "asset": [true, checkAssetOut], "batch_ids": [true, arrayOf(isString)], "label_classes": [true, arrayOf(isString)] } as const);

export const checkBlockingAssetPage: Check<Schemas["BlockingAssetPage"]> =
  /*#__PURE__*/ object({ "items": [true, arrayOf(checkBlockingAssetOut)], "total": [true, isInteger] } as const);

export const checkConnectionAction: Check<Schemas["ConnectionAction"]> =
  /*#__PURE__*/ openOneOf(["download_weights", "check_integrity", "test_endpoint", "update", "update_model", "delete"] as const);

export const checkConnectionSetupState: Check<Schemas["ConnectionSetupState"]> =
  /*#__PURE__*/ oneOf(["not_set_up", "ready"] as const);

export const checkConnectionType: Check<Schemas["ConnectionType"]> =
  /*#__PURE__*/ oneOf(["local", "http"] as const);

export const checkIntegrityCheckOut: Check<Schemas["IntegrityCheckOut"]> =
  /*#__PURE__*/ object({ "error": [true, either([isString, isNull] as const)], "error_code": [true, either([isString, isNull] as const)], "files_read": [true, isInteger], "files_total": [true, either([isInteger, isNull] as const)], "job_id": [true, isString], "state": [true, checkBackgroundJobState] } as const);

export const checkModelCapability: Check<Schemas["ModelCapability"]> =
  /*#__PURE__*/ openOneOf(["point_suggest", "text_detect", "class_list", "unprompted", "box_suggest", "text_recognize", "visual_prompt"] as const);

export const checkModelOrigin: Check<Schemas["ModelOrigin"]> =
  /*#__PURE__*/ oneOf(["huggingface", "custom", "robomous"] as const);

export const checkOfferOut: Check<Schemas["OfferOut"]> =
  /*#__PURE__*/ object({ "modality": [true, isString], "produces": [true, arrayOf(checkGeometryType)], "prompt": [true, isString], "task": [true, isString] } as const);

export const checkPrecision: Check<Schemas["Precision"]> =
  /*#__PURE__*/ oneOf(["fp16", "fp32"] as const);

export const checkWeightDownloadOut: Check<Schemas["WeightDownloadOut"]> =
  /*#__PURE__*/ object({ "bytes_done": [true, isInteger], "bytes_total": [true, either([isInteger, isNull] as const)], "error": [true, either([isString, isNull] as const)], "error_code": [true, either([isString, isNull] as const)], "job_id": [true, isString], "state": [true, checkBackgroundJobState] } as const);

export const checkWeightsAvailability: Check<Schemas["WeightsAvailability"]> =
  /*#__PURE__*/ oneOf(["available", "unverified", "incomplete", "missing", "damaged"] as const);

export const checkWeightsCacheOut: Check<Schemas["WeightsCacheOut"]> =
  /*#__PURE__*/ object({ "bytes_cached": [true, isInteger], "bytes_total": [true, either([isInteger, isNull] as const)], "files_damaged": [true, isInteger], "files_expected": [true, either([isInteger, isNull] as const)], "files_missing": [true, isInteger], "status": [true, checkWeightsAvailability] } as const);

export const checkConnectionOut: Check<Schemas["ConnectionOut"]> =
  /*#__PURE__*/ object({ "allowed_actions": [true, arrayOf(checkConnectionAction)], "capabilities": [true, arrayOf(checkModelCapability)], "connection_type": [true, checkConnectionType], "created_at": [true, isString], "credential_env": [true, either([isString, isNull] as const)], "device": [true, either([isString, isNull] as const)], "download": [true, either([checkWeightDownloadOut, isNull] as const)], "endpoint_url": [true, either([isString, isNull] as const)], "id": [true, isString], "integrity_check": [true, either([checkIntegrityCheckOut, isNull] as const)], "model_id": [true, isString], "model_revision": [true, isString], "name": [true, isString], "offers": [false, arrayOf(checkOfferOut)], "origin": [true, checkModelOrigin], "precision": [true, either([checkPrecision, isNull] as const)], "produces": [true, arrayOf(checkGeometryType)], "provider_id": [true, either([isString, isNull] as const)], "setup_state": [true, checkConnectionSetupState], "updated_at": [true, isString], "weights_cache": [true, either([checkWeightsCacheOut, isNull] as const)] } as const);

export const checkConnectionPage: Check<Schemas["ConnectionPage"]> =
  /*#__PURE__*/ object({ "items": [true, arrayOf(checkConnectionOut)], "total": [true, isInteger] } as const);

export const checkCorrectionLeftOutReason: Check<Schemas["CorrectionLeftOutReason"]> =
  /*#__PURE__*/ oneOf(["not_in_dataset", "no_original_batch", "in_open_batch"] as const);

export const checkCorrectionLeftOutOut: Check<Schemas["CorrectionLeftOutOut"]> =
  /*#__PURE__*/ object({ "asset_count": [true, isInteger], "reason": [true, checkCorrectionLeftOutReason] } as const);

export const checkPlannedCorrectionOut: Check<Schemas["PlannedCorrectionOut"]> =
  /*#__PURE__*/ object({ "asset_count": [true, isInteger], "name": [true, isString], "parent_batch_id": [true, isString], "parent_name": [true, isString] } as const);

export const checkCorrectionPlanOut: Check<Schemas["CorrectionPlanOut"]> =
  /*#__PURE__*/ object({ "asset_count": [true, isInteger], "batches": [true, arrayOf(checkPlannedCorrectionOut)], "can_create": [true, isBoolean], "left_out": [true, arrayOf(checkCorrectionLeftOutOut)] } as const);

export const checkCreatedCorrectionsOut: Check<Schemas["CreatedCorrectionsOut"]> =
  /*#__PURE__*/ object({ "batches": [true, arrayOf(checkBatchOut)], "left_out": [true, arrayOf(checkCorrectionLeftOutOut)] } as const);

export const checkCurationItemStatus: Check<Schemas["CurationItemStatus"]> =
  /*#__PURE__*/ oneOf(["pending", "reviewed", "skipped"] as const);

export const checkCurationItemOut: Check<Schemas["CurationItemOut"]> =
  /*#__PURE__*/ object({ "annotation_id": [true, either([isString, isNull] as const)], "asset_id": [true, isString], "group": [true, either([isString, isNull] as const)], "key": [true, isString], "occurrence_id": [true, either([isString, isNull] as const)], "position": [true, isInteger], "related_asset_id": [true, either([isString, isNull] as const)], "score": [true, either([isNumber, isNull] as const)], "status": [true, checkCurationItemStatus], "status_at": [true, either([isString, isNull] as const)] } as const);

export const checkCurationFreshness: Check<Schemas["CurationFreshness"]> =
  /*#__PURE__*/ oneOf(["fresh", "stale", "missing"] as const);

export const checkCurationEvidenceCheckOut: Check<Schemas["CurationEvidenceCheckOut"]> =
  /*#__PURE__*/ object({ "component": [true, isString], "current": [true, either([isString, isNull] as const)], "status": [true, checkCurationFreshness], "stored": [true, either([isString, isNull] as const)] } as const);

export const checkCurationCoverageOut: Check<Schemas["CurationCoverageOut"]> =
  /*#__PURE__*/ object({ "saturated": [true, isInteger], "unembedded": [true, isInteger], "vectors": [true, isInteger] } as const);

export const checkAnalyticsFiltersBody: Check<Schemas["AnalyticsFiltersBody"]> =
  /*#__PURE__*/ object({ "classes": [true, arrayOf(isString)], "geometry_kinds": [true, arrayOf(checkGeometryType)], "splits": [true, arrayOf(oneOf(["train", "val", "test"] as const))] } as const);

export const checkAnalyticsScopeBody: Check<Schemas["AnalyticsScopeBody"]> =
  /*#__PURE__*/ object({ "id": [true, isString], "kind": [true, checkAnalyticsScopeKind] } as const);

export const checkCurationSort: Check<Schemas["CurationSort"]> =
  /*#__PURE__*/ oneOf(["ranked", "asset"] as const);

export const checkCurationViewKind: Check<Schemas["CurationViewKind"]> =
  /*#__PURE__*/ oneOf(["analytics_selection", "review_queue", "subset_preview", "near_duplicates", "split_leakage"] as const);

export const checkCurationSpecOut: Check<Schemas["CurationSpecOut"]> =
  /*#__PURE__*/ object({ "embedding_model": [true, either([checkEmbeddingModelOut, isNull] as const)], "filters": [true, checkAnalyticsFiltersBody], "kind": [true, checkCurationViewKind], "parameters": [true, object({})], "scope": [true, checkAnalyticsScopeBody], "seed": [true, either([isInteger, isNull] as const)], "sort": [true, checkCurationSort], "thresholds": [true, mapOf(isNumber)], "version": [true, isInteger], "weights": [true, mapOf(isNumber)] } as const);

export const checkCurationViewMode: Check<Schemas["CurationViewMode"]> =
  /*#__PURE__*/ oneOf(["query", "frozen"] as const);

export const checkCurationRevisionOut: Check<Schemas["CurationRevisionOut"]> =
  /*#__PURE__*/ object({ "coverage": [true, either([checkCurationCoverageOut, isNull] as const)], "created_at": [true, isString], "evidence": [true, either([mapOf(isString), isNull] as const)], "id": [true, isString], "items": [true, isInteger], "mode": [true, checkCurationViewMode], "number": [true, isInteger], "result_digest": [true, either([isString, isNull] as const)], "spec": [true, checkCurationSpecOut], "spec_digest": [true, isString], "view_id": [true, isString] } as const);

export const checkCurationViewOut: Check<Schemas["CurationViewOut"]> =
  /*#__PURE__*/ object({ "created_at": [true, isString], "id": [true, isString], "name": [true, isString], "project_id": [true, isString], "revisions": [true, isInteger], "updated_at": [true, isString] } as const);

export const checkCurationViewDetailOut: Check<Schemas["CurationViewDetailOut"]> =
  /*#__PURE__*/ object({ "counts": [true, mapOf(isInteger)], "evidence": [true, arrayOf(checkCurationEvidenceCheckOut)], "freshness": [true, checkCurationFreshness], "items": [true, arrayOf(checkCurationItemOut)], "revision": [true, checkCurationRevisionOut], "total": [true, isInteger], "view": [true, checkCurationViewOut] } as const);

export const checkCurationViewPage: Check<Schemas["CurationViewPage"]> =
  /*#__PURE__*/ object({ "items": [true, arrayOf(checkCurationViewOut)], "total": [true, isInteger] } as const);

export const checkCurationViewStateOut: Check<Schemas["CurationViewStateOut"]> =
  /*#__PURE__*/ object({ "revision": [true, checkCurationRevisionOut], "view": [true, checkCurationViewOut] } as const);

export const checkAssetClassCountOut: Check<Schemas["AssetClassCountOut"]> =
  /*#__PURE__*/ object({ "annotations": [true, isInteger], "label_class": [true, isString] } as const);

export const checkDatasetAssetOut: Check<Schemas["DatasetAssetOut"]> =
  /*#__PURE__*/ object({ "annotation_count": [true, isInteger], "class_counts": [true, arrayOf(checkAssetClassCountOut)], "content_hash": [true, isString], "format": [true, either([checkImageFormat, isNull] as const)], "frame_index": [true, either([isInteger, isNull] as const)], "frame_timestamp": [true, either([isNumber, isNull] as const)], "group_label": [true, either([isString, isNull] as const)], "has_depth": [true, isBoolean], "height": [true, either([isInteger, isNull] as const)], "id": [true, isString], "ingested_at": [true, either([isString, isNull] as const)], "label_classes": [true, arrayOf(isString)], "modality": [true, oneOf(["image", "point_cloud"] as const)], "point_cloud": [true, either([checkPointCloudMetadataOut, isNull] as const)], "project_id": [true, isString], "promoted_at": [true, either([isString, isNull] as const)], "promoted_by_batch_id": [true, either([isString, isNull] as const)], "release_tags": [true, arrayOf(isString)], "source_id": [true, either([isString, isNull] as const)], "thumbnail_hash": [true, either([isString, isNull] as const)], "width": [true, either([isInteger, isNull] as const)] } as const);

export const checkDatasetAssetPage: Check<Schemas["DatasetAssetPage"]> =
  /*#__PURE__*/ object({ "items": [true, arrayOf(checkDatasetAssetOut)], "total": [true, isInteger] } as const);

export const checkDatasetChangeOut: Check<Schemas["DatasetChangeOut"]> =
  /*#__PURE__*/ object({ "actor": [true, either([isString, isNull] as const)], "dataset_id": [true, isString], "id": [true, isString], "occurred_at": [true, isString], "operation": [true, isString], "subject_ids": [true, arrayOf(isString)] } as const);

export const checkDatasetChangePage: Check<Schemas["DatasetChangePage"]> =
  /*#__PURE__*/ object({ "items": [true, arrayOf(checkDatasetChangeOut)], "total": [true, isInteger] } as const);

export const checkDatasetOut: Check<Schemas["DatasetOut"]> =
  /*#__PURE__*/ object({ "description": [true, either([isString, isNull] as const)], "id": [true, isString], "name": [true, isString], "project_id": [true, isString] } as const);

export const checkClassCountOut: Check<Schemas["ClassCountOut"]> =
  /*#__PURE__*/ object({ "annotations": [true, isInteger], "assets": [true, isInteger], "label_class": [true, isString] } as const);

export const checkDatasetStatsOut: Check<Schemas["DatasetStatsOut"]> =
  /*#__PURE__*/ object({ "annotated_asset_count": [true, isInteger], "annotation_count": [true, isInteger], "asset_count": [true, isInteger], "classes": [true, arrayOf(checkClassCountOut)], "dataset_id": [true, isString], "group_labelled_asset_count": [true, isInteger], "sequenced_asset_count": [true, isInteger] } as const);

export const checkDepthLossKind: Check<Schemas["DepthLossKind"]> =
  /*#__PURE__*/ oneOf(["ray_to_z", "integer_counts", "model_resampled"] as const);

export const checkDepthLossOut: Check<Schemas["DepthLossOut"]> =
  /*#__PURE__*/ object({ "kind": [true, checkDepthLossKind], "reason": [true, isString] } as const);

export const checkDepthAttachmentOut: Check<Schemas["DepthAttachmentOut"]> =
  /*#__PURE__*/ object({ "depth": [true, checkAssetDepthOut], "losses": [true, arrayOf(checkDepthLossOut)] } as const);

export const checkBboxGeometry: Check<Schemas["BboxGeometry"]> =
  /*#__PURE__*/ object({ "height": [true, isNumber], "type": [true, lit("bbox")], "width": [true, isNumber], "x": [true, isNumber], "y": [true, isNumber] } as const);

export const checkClassificationGeometry: Check<Schemas["ClassificationGeometry"]> =
  /*#__PURE__*/ object({ "type": [true, lit("classification_tag")] } as const);

export const checkCuboid3DGeometry: Check<Schemas["Cuboid3DGeometry"]> =
  /*#__PURE__*/ object({ "center": [true, tuple([isNumber, isNumber, isNumber] as const)], "size": [true, tuple([isNumber, isNumber, isNumber] as const)], "type": [true, lit("cuboid_3d")], "yaw": [true, isNumber] } as const);

export const checkKeypointsGeometry: Check<Schemas["KeypointsGeometry"]> =
  /*#__PURE__*/ object({ "points": [true, arrayOf(tuple([isNumber, isNumber] as const))], "type": [true, lit("keypoints")], "visibility": [false, arrayOf(checkVertexVisibility)] } as const);

export const checkMaskGeometry: Check<Schemas["MaskGeometry"]> =
  /*#__PURE__*/ object({ "counts": [true, isString], "size": [true, tuple([isInteger, isInteger] as const)], "type": [true, lit("mask")] } as const);

export const checkObbGeometry: Check<Schemas["ObbGeometry"]> =
  /*#__PURE__*/ object({ "angle": [true, isNumber], "cx": [true, isNumber], "cy": [true, isNumber], "height": [true, isNumber], "type": [true, lit("obb")], "width": [true, isNumber] } as const);

export const checkPolygonGeometry: Check<Schemas["PolygonGeometry"]> =
  /*#__PURE__*/ object({ "points": [true, arrayOf(tuple([isNumber, isNumber] as const))], "type": [true, lit("polygon")] } as const);

export const checkPolyline3DGeometry: Check<Schemas["Polyline3DGeometry"]> =
  /*#__PURE__*/ object({ "points": [true, arrayOf(tuple([isNumber, isNumber, isNumber] as const))], "type": [true, lit("polyline_3d")], "visibility": [false, arrayOf(checkVertexVisibility)] } as const);

export const checkPolylineGeometry: Check<Schemas["PolylineGeometry"]> =
  /*#__PURE__*/ object({ "points": [true, arrayOf(tuple([isNumber, isNumber] as const))], "type": [true, lit("polyline")], "visibility": [false, arrayOf(checkVertexVisibility)] } as const);

export const checkDetectedCandidate: Check<Schemas["DetectedCandidate"]> =
  /*#__PURE__*/ object({ "confidence": [true, isNumber], "geometry": [true, tagged("type", { "bbox": checkBboxGeometry, "classification_tag": checkClassificationGeometry, "cuboid_3d": checkCuboid3DGeometry, "keypoints": checkKeypointsGeometry, "mask": checkMaskGeometry, "obb": checkObbGeometry, "polygon": checkPolygonGeometry, "polyline": checkPolylineGeometry, "polyline_3d": checkPolyline3DGeometry })], "id": [true, isString], "label": [true, isString], "label_class": [true, isString] } as const);

export const checkDetectionDiscardsOut: Check<Schemas["DetectionDiscardsOut"]> =
  /*#__PURE__*/ object({ "below_minimum_confidence": [true, isInteger], "incompatible_geometry": [true, isInteger], "out_of_bounds": [true, isInteger], "over_limit": [true, isInteger], "unmapped_label": [true, isInteger] } as const);

export const checkDetectionOut: Check<Schemas["DetectionOut"]> =
  /*#__PURE__*/ object({ "already_labeled": [true, arrayOf(isString)], "candidates": [true, arrayOf(checkDetectedCandidate)], "discarded": [true, checkDetectionDiscardsOut], "limit": [true, isInteger], "model_ref": [true, isString], "phrase": [true, isString] } as const);

export const checkDownloadSizeOut: Check<Schemas["DownloadSizeOut"]> =
  /*#__PURE__*/ object({ "cached_bytes": [true, isInteger], "file_count": [true, isInteger], "model_id": [true, isString], "model_revision": [true, isString], "needed_bytes": [true, isInteger], "total_bytes": [true, isInteger] } as const);

export const checkEmbeddingProvenanceOut: Check<Schemas["EmbeddingProvenanceOut"]> =
  /*#__PURE__*/ object({ "model_id": [true, isString], "preprocessing_hash": [true, isString], "revision": [true, isString], "vectors": [true, isInteger] } as const);

export const checkRegionExtractionOut: Check<Schemas["RegionExtractionOut"]> =
  /*#__PURE__*/ object({ "context_margin": [true, isNumber], "mask_outside": [true, isBoolean], "min_side": [true, isInteger], "square": [true, isBoolean] } as const);

export const checkStaleEmbeddingOut: Check<Schemas["StaleEmbeddingOut"]> =
  /*#__PURE__*/ object({ "annotation_id": [true, either([isString, isNull] as const)], "asset_id": [true, isString], "key": [true, isString], "kind": [true, isString], "occurrence_id": [true, either([isString, isNull] as const)], "reason": [true, isString] } as const);

export const checkEmbeddingEvidenceOut: Check<Schemas["EmbeddingEvidenceOut"]> =
  /*#__PURE__*/ object({ "assets": [true, isInteger], "assets_current": [true, isInteger], "assets_stale_only": [true, isInteger], "assets_without": [true, isInteger], "extraction": [true, checkRegionExtractionOut], "model": [true, checkEmbeddingModelOut], "provenance": [true, arrayOf(checkEmbeddingProvenanceOut)], "regions_current": [true, isInteger], "regions_eligible": [true, isInteger], "stale": [true, arrayOf(checkStaleEmbeddingOut)], "stale_total": [true, isInteger], "subject_id": [true, isString], "truncated": [true, isBoolean], "vectors_stale": [true, isInteger], "vectors_stored": [true, isInteger], "version": [true, isInteger] } as const);

export const checkEmbeddingOut: Check<Schemas["EmbeddingOut"]> =
  /*#__PURE__*/ object({ "annotation_id": [true, either([isString, isNull] as const)], "asset_id": [true, isString], "content_hash": [true, isString], "created_at": [true, isString], "current": [true, isBoolean], "dimension": [true, isInteger], "key": [true, isString], "kind": [true, isString], "model_id": [true, isString], "occurrence_id": [true, either([isString, isNull] as const)], "preprocessing_hash": [true, isString], "revision": [true, isString] } as const);

export const checkEmbeddingListOut: Check<Schemas["EmbeddingListOut"]> =
  /*#__PURE__*/ object({ "items": [true, arrayOf(checkEmbeddingOut)], "model": [true, checkEmbeddingModelOut] } as const);

export const checkEmbeddingOutlierOut: Check<Schemas["EmbeddingOutlierOut"]> =
  /*#__PURE__*/ object({ "annotation_id": [true, either([isString, isNull] as const)], "asset_id": [true, isString], "key": [true, isString], "knn_distance": [true, isNumber], "lof": [true, isNumber], "occurrence_id": [true, either([isString, isNull] as const)], "reason": [true, isString], "score": [true, isNumber], "severity": [true, isString] } as const);

export const checkOutlierParametersOut: Check<Schemas["OutlierParametersOut"]> =
  /*#__PURE__*/ object({ "k": [true, isInteger], "max_knn_distance": [true, isNumber], "max_lof": [true, isNumber], "method": [true, isString] } as const);

export const checkQualityLimitsOut: Check<Schemas["QualityLimitsOut"]> =
  /*#__PURE__*/ object({ "evidence_per_issue": [true, isInteger] } as const);

export const checkEmbeddingOutlierReportOut: Check<Schemas["EmbeddingOutlierReportOut"]> =
  /*#__PURE__*/ object({ "compared": [true, isInteger], "current": [true, isInteger], "digest": [true, isString], "evidence_version": [true, isInteger], "extraction": [true, checkRegionExtractionOut], "flagged": [true, isInteger], "kind": [true, isString], "limits": [true, checkQualityLimitsOut], "model": [true, checkEmbeddingModelOut], "outliers": [true, arrayOf(checkEmbeddingOutlierOut)], "parameters": [true, checkOutlierParametersOut], "reason": [true, either([isString, isNull] as const)], "stale": [true, isInteger], "status": [true, isString], "subject_id": [true, isString], "truncated": [true, isBoolean], "unusable": [true, isInteger], "version": [true, isInteger] } as const);

export const checkProjectionClassOut: Check<Schemas["ProjectionClassOut"]> =
  /*#__PURE__*/ object({ "label": [true, isString], "members": [true, isInteger], "projected": [true, isInteger] } as const);

export const checkProjectionParametersOut: Check<Schemas["ProjectionParametersOut"]> =
  /*#__PURE__*/ object({ "k": [true, isInteger], "limit": [true, isInteger], "method": [true, isString], "min_per_class": [true, either([isInteger, isNull] as const)], "seed": [true, isInteger] } as const);

export const checkProjectionPointOut: Check<Schemas["ProjectionPointOut"]> =
  /*#__PURE__*/ object({ "annotation_id": [true, either([isString, isNull] as const)], "asset_id": [true, isString], "key": [true, isString], "label_class": [true, either([isString, isNull] as const)], "occurrence_id": [true, either([isString, isNull] as const)], "x": [true, isNumber], "y": [true, isNumber] } as const);

export const checkProjectionQualityOut: Check<Schemas["ProjectionQualityOut"]> =
  /*#__PURE__*/ object({ "converged": [true, isBoolean], "explained_variance_ratio": [true, tuple([isNumber, isNumber] as const)], "k": [true, isInteger], "trustworthiness": [true, isNumber] } as const);

export const checkProjectionRuntimeOut: Check<Schemas["ProjectionRuntimeOut"]> =
  /*#__PURE__*/ object({ "algorithm": [true, isString], "python": [true, isString], "visionset": [true, isString] } as const);

export const checkEmbeddingProjectionReportOut: Check<Schemas["EmbeddingProjectionReportOut"]> =
  /*#__PURE__*/ object({ "classes": [true, arrayOf(checkProjectionClassOut)], "compared": [true, isInteger], "current": [true, isInteger], "digest": [true, isString], "evidence_version": [true, isInteger], "extraction": [true, checkRegionExtractionOut], "guaranteed_classes": [true, either([isInteger, isNull] as const)], "kind": [true, isString], "missing": [true, isInteger], "model": [true, checkEmbeddingModelOut], "note": [true, isString], "parameters": [true, checkProjectionParametersOut], "points": [true, arrayOf(checkProjectionPointOut)], "quality": [true, either([checkProjectionQualityOut, isNull] as const)], "read_only": [true, isBoolean], "reason": [true, either([isString, isNull] as const)], "runtime": [true, checkProjectionRuntimeOut], "sampled": [true, isInteger], "stale": [true, isInteger], "status": [true, isString], "subject_id": [true, isString], "unusable": [true, isInteger], "version": [true, isInteger] } as const);

export const checkRepresentativenessSubjectOut: Check<Schemas["RepresentativenessSubjectOut"]> =
  /*#__PURE__*/ object({ "annotation_id": [true, either([isString, isNull] as const)], "asset_id": [true, isString], "cluster": [true, isInteger], "key": [true, isString], "occurrence_id": [true, either([isString, isNull] as const)], "reason": [true, isString], "representativeness": [true, isNumber], "severity": [true, isString], "uniqueness": [true, isNumber] } as const);

export const checkRepresentativenessClusterOut: Check<Schemas["RepresentativenessClusterOut"]> =
  /*#__PURE__*/ object({ "id": [true, isInteger], "mean_distance": [true, isNumber], "medoid": [true, checkRepresentativenessSubjectOut], "share": [true, isNumber], "size": [true, isInteger] } as const);

export const checkRepresentativenessGroupOut: Check<Schemas["RepresentativenessGroupOut"]> =
  /*#__PURE__*/ object({ "clusters": [true, arrayOf(checkRepresentativenessClusterOut)], "compared": [true, isInteger], "coverage": [true, either([isNumber, isNull] as const)], "label": [true, either([isString, isNull] as const)], "least_represented": [true, arrayOf(checkRepresentativenessSubjectOut)], "missing": [true, isInteger], "most_unique": [true, arrayOf(checkRepresentativenessSubjectOut)], "reason": [true, either([isString, isNull] as const)], "status": [true, isString], "truncated": [true, isBoolean] } as const);

export const checkRepresentativenessParametersOut: Check<Schemas["RepresentativenessParametersOut"]> =
  /*#__PURE__*/ object({ "clusters": [true, either([isInteger, isNull] as const)], "coverage_radius": [true, isNumber], "group_by": [true, isString], "k": [true, isInteger], "min_group_size": [true, isInteger], "seed": [true, isInteger] } as const);

export const checkEmbeddingRepresentativenessReportOut: Check<Schemas["EmbeddingRepresentativenessReportOut"]> =
  /*#__PURE__*/ object({ "compared": [true, isInteger], "current": [true, isInteger], "digest": [true, isString], "evidence_version": [true, isInteger], "extraction": [true, checkRegionExtractionOut], "groups": [true, arrayOf(checkRepresentativenessGroupOut)], "groups_total": [true, isInteger], "kind": [true, isString], "limits": [true, checkQualityLimitsOut], "missing": [true, isInteger], "model": [true, checkEmbeddingModelOut], "parameters": [true, checkRepresentativenessParametersOut], "reason": [true, either([isString, isNull] as const)], "stale": [true, isInteger], "status": [true, isString], "subject_id": [true, isString], "truncated": [true, isBoolean], "unusable": [true, isInteger], "version": [true, isInteger] } as const);

export const checkEmbeddingOutcomeOut: Check<Schemas["EmbeddingOutcomeOut"]> =
  /*#__PURE__*/ object({ "annotation_id": [true, either([isString, isNull] as const)], "asset_id": [true, isString], "key": [true, either([isString, isNull] as const)], "kind": [true, isString], "occurrence_id": [true, either([isString, isNull] as const)], "reason": [true, either([isString, isNull] as const)], "status": [true, isString] } as const);

export const checkEmbeddingRunOut: Check<Schemas["EmbeddingRunOut"]> =
  /*#__PURE__*/ object({ "computed": [true, isInteger], "excluded": [true, isInteger], "model": [true, checkEmbeddingModelOut], "outcomes": [true, arrayOf(checkEmbeddingOutcomeOut)], "reused": [true, isInteger] } as const);

export const checkSubsetClassOut: Check<Schemas["SubsetClassOut"]> =
  /*#__PURE__*/ object({ "label": [true, isString], "members": [true, isInteger], "selected": [true, isInteger], "short": [true, isBoolean] } as const);

export const checkSubsetParametersOut: Check<Schemas["SubsetParametersOut"]> =
  /*#__PURE__*/ object({ "budget": [true, isInteger], "max_per_class": [true, either([isInteger, isNull] as const)], "method": [true, isString], "min_per_class": [true, either([isInteger, isNull] as const)], "seed": [true, isInteger] } as const);

export const checkSubsetPickOut: Check<Schemas["SubsetPickOut"]> =
  /*#__PURE__*/ object({ "annotation_id": [true, either([isString, isNull] as const)], "asset_id": [true, isString], "distance": [true, either([isNumber, isNull] as const)], "key": [true, isString], "label_class": [true, either([isString, isNull] as const)], "occurrence_id": [true, either([isString, isNull] as const)], "rank": [true, isInteger], "reason": [true, isString] } as const);

export const checkSubsetQualityOut: Check<Schemas["SubsetQualityOut"]> =
  /*#__PURE__*/ object({ "classes_present": [true, isInteger], "classes_selected": [true, isInteger], "coverage_radius": [true, isNumber], "mean_distance": [true, isNumber], "name": [true, isString], "redundancy": [true, isNumber] } as const);

export const checkEmbeddingSubsetReportOut: Check<Schemas["EmbeddingSubsetReportOut"]> =
  /*#__PURE__*/ object({ "baselines": [true, arrayOf(checkSubsetQualityOut)], "classes": [true, arrayOf(checkSubsetClassOut)], "compared": [true, isInteger], "current": [true, isInteger], "digest": [true, isString], "evidence_version": [true, isInteger], "extraction": [true, checkRegionExtractionOut], "kind": [true, isString], "missing": [true, isInteger], "model": [true, checkEmbeddingModelOut], "note": [true, isString], "parameters": [true, checkSubsetParametersOut], "picks": [true, arrayOf(checkSubsetPickOut)], "preview": [true, isBoolean], "quality": [true, either([checkSubsetQualityOut, isNull] as const)], "reason": [true, either([isString, isNull] as const)], "selected": [true, isInteger], "stale": [true, isInteger], "status": [true, isString], "subject_id": [true, isString], "unusable": [true, isInteger], "version": [true, isInteger] } as const);

export const checkClassExportStatus: Check<Schemas["ClassExportStatus"]> =
  /*#__PURE__*/ oneOf(["supported", "degraded", "dropped"] as const);

export const checkResizeStrategy: Check<Schemas["ResizeStrategy"]> =
  /*#__PURE__*/ oneOf(["stretch", "letterbox", "fill", "center_crop"] as const);

export const checkClassCompatibilityOut: Check<Schemas["ClassCompatibilityOut"]> =
  /*#__PURE__*/ object({ "annotations": [true, isInteger], "assets": [true, isInteger], "augmented_by": [false, either([checkAugmentOp, isNull] as const)], "cropped_by": [false, either([checkResizeStrategy, isNull] as const)], "geometry": [true, checkGeometryType], "label_class": [true, isString], "reason": [false, either([isString, isNull] as const)], "status": [true, checkClassExportStatus] } as const);

export const checkExcludedClassOut: Check<Schemas["ExcludedClassOut"]> =
  /*#__PURE__*/ object({ "annotations": [true, isInteger], "assets": [true, isInteger], "name": [true, isString] } as const);

export const checkClassSelectionOut: Check<Schemas["ClassSelectionOut"]> =
  /*#__PURE__*/ object({ "affected_assets": [true, isInteger], "exclude": [true, arrayOf(isString)], "excluded_classes": [true, arrayOf(checkExcludedClassOut)], "exported_classes": [true, arrayOf(isString)], "include": [true, arrayOf(isString)], "removed_annotations": [true, isInteger], "removed_tracks": [true, isInteger] } as const);

export const checkModalityCompatibilityOut: Check<Schemas["ModalityCompatibilityOut"]> =
  /*#__PURE__*/ object({ "annotations": [true, isInteger], "assets": [true, isInteger], "modality": [true, oneOf(["image", "point_cloud"] as const)], "reason": [true, isString] } as const);

export const checkExportCompatibilityOut: Check<Schemas["ExportCompatibilityOut"]> =
  /*#__PURE__*/ object({ "class_selection": [false, either([checkClassSelectionOut, isNull] as const)], "classes": [true, arrayOf(checkClassCompatibilityOut)], "compatible": [true, isBoolean], "consent_required": [true, isBoolean], "degraded_annotations": [true, isInteger], "degraded_assets": [true, isInteger], "dropped_modalities": [true, arrayOf(checkModalityCompatibilityOut)], "excluded_annotations": [true, isInteger], "excluded_assets": [true, isInteger], "format": [true, isString], "format_is_lossy": [true, isBoolean], "format_notes": [false, arrayOf(isString)], "refusal": [false, either([isString, isNull] as const)], "release_id": [true, isString], "target": [false, either([isString, isNull] as const)], "uncarried": [false, arrayOf(isString)], "untagged_assets": [true, isInteger] } as const);

export const checkPreprocessingHintsOut: Check<Schemas["PreprocessingHintsOut"]> =
  /*#__PURE__*/ object({ "augmentation_common": [true, isBoolean], "recommended_size": [false, either([tuple([isInteger, isInteger] as const), isNull] as const)], "recommended_strategy": [false, either([isString, isNull] as const)], "trainer_resizes": [true, isBoolean] } as const);

export const checkExportTargetOut: Check<Schemas["ExportTargetOut"]> =
  /*#__PURE__*/ object({ "depth": [true, isBoolean], "family": [true, isString], "format": [true, isString], "geometries": [true, arrayOf(isString)], "hints": [true, checkPreprocessingHintsOut], "label": [true, isString], "name": [true, isString], "tasks": [true, arrayOf(checkTask)] } as const);

export const checkExportTargetPage: Check<Schemas["ExportTargetPage"]> =
  /*#__PURE__*/ object({ "items": [true, arrayOf(checkExportTargetOut)], "total": [true, isInteger] } as const);

export const checkFormatEvidenceOut: Check<Schemas["FormatEvidenceOut"]> =
  /*#__PURE__*/ object({ "external": [true, either([isBoolean, isNull] as const)], "gate": [true, isString], "kind": [true, isString], "reader": [true, either([isString, isNull] as const)], "requires": [true, either([isString, isNull] as const)], "test": [true, isString] } as const);

export const checkFormatMatrixRowOut: Check<Schemas["FormatMatrixRowOut"]> =
  /*#__PURE__*/ object({ "aliases": [true, arrayOf(isString)], "availability": [true, isString], "degraded_geometries": [true, arrayOf(isString)], "depth": [false, either([isString, isNull] as const)], "dialects": [true, arrayOf(isString)], "direction": [true, isString], "evidence": [true, arrayOf(checkFormatEvidenceOut)], "format": [true, isString], "geometries": [true, arrayOf(isString)], "lossy": [true, either([isBoolean, isNull] as const)], "modalities": [true, arrayOf(isString)], "notes": [true, either([isString, isNull] as const)], "status": [true, isString], "targets": [true, arrayOf(isString)], "task": [true, either([isString, isNull] as const)], "unsupported_geometries": [true, arrayOf(isString)] } as const);

export const checkFormatMatrixOut: Check<Schemas["FormatMatrixOut"]> =
  /*#__PURE__*/ object({ "descriptor_version": [true, isInteger], "items": [true, arrayOf(checkFormatMatrixRowOut)], "total": [true, isInteger] } as const);

export const checkFormatOut: Check<Schemas["FormatOut"]> =
  /*#__PURE__*/ object({ "degraded_geometries": [true, arrayOf(isString)], "depth": [false, either([isString, isNull] as const)], "geometries": [true, arrayOf(isString)], "lossy": [true, isBoolean], "modalities": [true, arrayOf(isString)], "name": [true, isString], "targets": [true, arrayOf(isString)] } as const);

export const checkFormatPage: Check<Schemas["FormatPage"]> =
  /*#__PURE__*/ object({ "items": [true, arrayOf(checkFormatOut)], "total": [true, isInteger] } as const);

export const checkFrameOccurrenceOut: Check<Schemas["FrameOccurrenceOut"]> =
  /*#__PURE__*/ object({ "asset_id": [true, isString], "id": [true, isString], "position": [true, isInteger], "source_id": [true, isString], "timestamp": [true, either([isNumber, isNull] as const)] } as const);

export const checkFrameOccurrencePage: Check<Schemas["FrameOccurrencePage"]> =
  /*#__PURE__*/ object({ "items": [true, arrayOf(checkFrameOccurrenceOut)], "total": [true, isInteger] } as const);

export const checkGeometryOut: Check<Schemas["GeometryOut"]> =
  /*#__PURE__*/ object({ "name": [true, checkGeometryType] } as const);

export const checkGeometryPage: Check<Schemas["GeometryPage"]> =
  /*#__PURE__*/ object({ "items": [true, arrayOf(checkGeometryOut)], "total": [true, isInteger] } as const);

export const checkActivityKind: Check<Schemas["ActivityKind"]> =
  /*#__PURE__*/ oneOf(["release_published", "batch_promoted", "ingest", "schema_version"] as const);

export const checkActivityEntryOut: Check<Schemas["ActivityEntryOut"]> =
  /*#__PURE__*/ object({ "count": [true, either([isInteger, isNull] as const)], "kind": [true, checkActivityKind], "label": [true, either([isString, isNull] as const)], "occurred_at": [true, isString], "project_id": [true, isString], "project_name": [true, isString], "subject_id": [true, isString] } as const);

export const checkAttentionKind: Check<Schemas["AttentionKind"]> =
  /*#__PURE__*/ oneOf(["review_pending", "pre_labeled", "job_failed", "job_running"] as const);

export const checkAttentionItemOut: Check<Schemas["AttentionItemOut"]> =
  /*#__PURE__*/ object({ "count": [true, either([isInteger, isNull] as const)], "detail": [true, either([isString, isNull] as const)], "kind": [true, checkAttentionKind], "label": [true, isString], "processed": [true, either([isInteger, isNull] as const)], "project_id": [true, either([isString, isNull] as const)], "project_name": [true, either([isString, isNull] as const)], "subject_id": [true, isString], "total": [true, either([isInteger, isNull] as const)] } as const);

export const checkProjectSummaryOut: Check<Schemas["ProjectSummaryOut"]> =
  /*#__PURE__*/ object({ "annotated_fraction": [true, isNumber], "asset_count": [true, isInteger], "name": [true, isString], "project_id": [true, isString] } as const);

export const checkResumeKind: Check<Schemas["ResumeKind"]> =
  /*#__PURE__*/ oneOf(["annotate", "review", "open"] as const);

export const checkResumeTargetOut: Check<Schemas["ResumeTargetOut"]> =
  /*#__PURE__*/ object({ "annotated": [true, isInteger], "batch_id": [true, isString], "batch_name": [true, isString], "job_id": [true, isString], "kind": [true, checkResumeKind], "next_asset_id": [true, either([isString, isNull] as const)], "project_id": [true, isString], "project_name": [true, isString], "review_pending": [true, isInteger], "thumbnail_asset_id": [true, either([isString, isNull] as const)], "thumbnail_hash": [true, either([isString, isNull] as const)], "total": [true, isInteger] } as const);

export const checkWorkspaceTotalsOut: Check<Schemas["WorkspaceTotalsOut"]> =
  /*#__PURE__*/ object({ "annotations": [true, isInteger], "assets": [true, isInteger], "projects": [true, isInteger], "releases": [true, isInteger] } as const);

export const checkHomeOut: Check<Schemas["HomeOut"]> =
  /*#__PURE__*/ object({ "activity": [true, arrayOf(checkActivityEntryOut)], "attention": [true, arrayOf(checkAttentionItemOut)], "projects": [true, arrayOf(checkProjectSummaryOut)], "resume": [true, either([checkResumeTargetOut, isNull] as const)], "totals": [true, checkWorkspaceTotalsOut] } as const);

export const checkImageMeasurementStatusOut: Check<Schemas["ImageMeasurementStatusOut"]> =
  /*#__PURE__*/ object({ "dataset_id": [true, isString], "images": [true, isInteger], "job": [true, either([checkBackgroundJobOut, isNull] as const)], "measured": [true, isInteger], "missing_media": [true, isInteger], "revision": [true, isString], "unmeasured": [true, isInteger], "unsupported_bit_depth": [true, isInteger], "version": [true, isInteger] } as const);

export const checkImageSignalEvidenceOut: Check<Schemas["ImageSignalEvidenceOut"]> =
  /*#__PURE__*/ object({ "asset_id": [true, isString], "measured": [true, either([isNumber, isNull] as const)], "threshold": [true, either([isNumber, isNull] as const)] } as const);

export const checkQualitySeverity: Check<Schemas["QualitySeverity"]> =
  /*#__PURE__*/ oneOf(["blocking", "warning", "info"] as const);

export const checkImageSignalOut: Check<Schemas["ImageSignalOut"]> =
  /*#__PURE__*/ object({ "code": [true, isString], "count": [true, isInteger], "evidence": [true, arrayOf(checkImageSignalEvidenceOut)], "message": [true, isString], "remedy": [true, isString], "severity": [true, checkQualitySeverity], "truncated": [true, isBoolean] } as const);

export const checkImageSignalThresholdsOut: Check<Schemas["ImageSignalThresholdsOut"]> =
  /*#__PURE__*/ object({ "max_aspect_ratio": [true, isNumber], "max_brightness": [true, isNumber], "max_clipped_fraction": [true, isNumber], "min_brightness": [true, isNumber], "min_contrast": [true, isNumber], "min_sharpness": [true, isNumber], "min_short_edge": [true, isInteger] } as const);

export const checkUnmeasuredCountsOut: Check<Schemas["UnmeasuredCountsOut"]> =
  /*#__PURE__*/ object({ "missing_media": [true, isInteger], "undecodable": [true, isInteger], "unsupported_bit_depth": [true, isInteger] } as const);

export const checkImageSignalReportOut: Check<Schemas["ImageSignalReportOut"]> =
  /*#__PURE__*/ object({ "assets": [true, isInteger], "flagged": [true, isInteger], "limits": [true, checkQualityLimitsOut], "measured": [true, isInteger], "signals": [true, arrayOf(checkImageSignalOut)], "skipped": [true, isInteger], "subject_id": [true, isString], "thresholds": [true, checkImageSignalThresholdsOut], "truncated": [true, isBoolean], "unmeasured": [true, checkUnmeasuredCountsOut], "version": [true, isInteger] } as const);

export const checkIngestAttemptKind: Check<Schemas["IngestAttemptKind"]> =
  /*#__PURE__*/ oneOf(["ingest_job", "video_import"] as const);

export const checkIngestFailureCountsOut: Check<Schemas["IngestFailureCountsOut"]> =
  /*#__PURE__*/ object({ "corrupt": [true, isInteger], "unreadable": [true, isInteger], "unsupported": [true, isInteger] } as const);

export const checkIngestEntryCountsOut: Check<Schemas["IngestEntryCountsOut"]> =
  /*#__PURE__*/ object({ "failed": [true, isInteger], "failed_by_kind": [true, checkIngestFailureCountsOut], "offered": [true, either([isInteger, isNull] as const)], "processed": [true, either([isInteger, isNull] as const)], "read": [true, either([isInteger, isNull] as const)], "reason": [true, either([isString, isNull] as const)], "skipped": [true, isInteger] } as const);

export const checkNotRecordedReason: Check<Schemas["NotRecordedReason"]> =
  /*#__PURE__*/ oneOf(["older_run", "not_finished"] as const);

export const checkIngestItemCountsOut: Check<Schemas["IngestItemCountsOut"]> =
  /*#__PURE__*/ object({ "assets_deleted_since": [true, either([isInteger, isNull] as const)], "new": [true, either([isInteger, isNull] as const)], "not_recorded_reason": [true, either([checkNotRecordedReason, isNull] as const)], "recorded": [true, isBoolean], "repeated": [true, either([isInteger, isNull] as const)], "reused": [true, either([isInteger, isNull] as const)], "total": [true, either([isInteger, isNull] as const)], "unique_assets": [true, either([isInteger, isNull] as const)] } as const);

export const checkIngestOccurrenceCountOut: Check<Schemas["IngestOccurrenceCountOut"]> =
  /*#__PURE__*/ object({ "count": [true, either([isInteger, isNull] as const)], "reason": [true, either([isString, isNull] as const)] } as const);

export const checkIngestState: Check<Schemas["IngestState"]> =
  /*#__PURE__*/ oneOf(["pending", "running", "completed", "failed"] as const);

export const checkSourceKind: Check<Schemas["SourceKind"]> =
  /*#__PURE__*/ oneOf(["image_directory", "video", "point_cloud_directory", "image_sequence", "point_cloud_sequence"] as const);

export const checkVideoImportState: Check<Schemas["VideoImportState"]> =
  /*#__PURE__*/ oneOf(["open", "committed", "aborted"] as const);

export const checkIngestAttemptProfileOut: Check<Schemas["IngestAttemptProfileOut"]> =
  /*#__PURE__*/ object({ "attempt_id": [true, isString], "batch_id": [true, either([isString, isNull] as const)], "entries": [true, checkIngestEntryCountsOut], "items": [true, checkIngestItemCountsOut], "kind": [true, checkIngestAttemptKind], "occurrences": [true, checkIngestOccurrenceCountOut], "project_id": [true, isString], "source_id": [true, isString], "source_kind": [true, checkSourceKind], "source_name": [true, isString], "state": [true, either([checkIngestState, checkVideoImportState] as const)] } as const);

export const checkBatchArrivalOut: Check<Schemas["BatchArrivalOut"]> =
  /*#__PURE__*/ object({ "new": [true, isInteger], "reused": [true, isInteger], "unknown": [true, isInteger] } as const);

export const checkBatchAttemptOut: Check<Schemas["BatchAttemptOut"]> =
  /*#__PURE__*/ object({ "id": [true, isString], "kind": [true, checkIngestAttemptKind], "state": [true, either([checkIngestState, checkVideoImportState] as const)] } as const);

export const checkBatchAttemptsOut: Check<Schemas["BatchAttemptsOut"]> =
  /*#__PURE__*/ object({ "items": [true, arrayOf(checkBatchAttemptOut)], "total": [true, isInteger], "truncated": [true, isBoolean] } as const);

export const checkFormatCountOut: Check<Schemas["FormatCountOut"]> =
  /*#__PURE__*/ object({ "count": [true, isInteger], "format": [true, either([checkImageFormat, isNull] as const)] } as const);

export const checkDimensionCountOut: Check<Schemas["DimensionCountOut"]> =
  /*#__PURE__*/ object({ "count": [true, isInteger], "height": [true, isInteger], "width": [true, isInteger] } as const);

export const checkImageDimensionsOut: Check<Schemas["ImageDimensionsOut"]> =
  /*#__PURE__*/ object({ "distinct": [true, isInteger], "max_height": [true, either([isInteger, isNull] as const)], "max_width": [true, either([isInteger, isNull] as const)], "min_height": [true, either([isInteger, isNull] as const)], "min_width": [true, either([isInteger, isNull] as const)], "other": [true, isInteger], "sizes": [true, arrayOf(checkDimensionCountOut)], "unrecorded": [true, isInteger] } as const);

export const checkBatchContentsOut: Check<Schemas["BatchContentsOut"]> =
  /*#__PURE__*/ object({ "assets": [true, isInteger], "dimensions": [true, checkImageDimensionsOut], "formats": [true, arrayOf(checkFormatCountOut)], "images": [true, isInteger], "occurrence_assets": [true, isInteger], "occurrences": [true, isInteger], "point_clouds": [true, isInteger] } as const);

export const checkBatchGapCode: Check<Schemas["BatchGapCode"]> =
  /*#__PURE__*/ oneOf(["no_preview", "no_source", "no_arrival_time", "no_capture_group", "no_frame_timestamp"] as const);

export const checkBatchGapOut: Check<Schemas["BatchGapOut"]> =
  /*#__PURE__*/ object({ "asset_ids": [true, arrayOf(isString)], "code": [true, checkBatchGapCode], "count": [true, isInteger], "truncated": [true, isBoolean] } as const);

export const checkBatchLabelsOut: Check<Schemas["BatchLabelsOut"]> =
  /*#__PURE__*/ object({ "labeled": [true, isInteger], "note": [true, isString], "reviewed_empty": [true, isInteger], "skipped": [true, isInteger], "unreviewed": [true, isInteger] } as const);

export const checkBatchSourceOut: Check<Schemas["BatchSourceOut"]> =
  /*#__PURE__*/ object({ "first_seen": [true, isInteger], "id": [true, isString], "kind": [true, checkSourceKind], "name": [true, isString], "seen": [true, isInteger] } as const);

export const checkBatchSourcesOut: Check<Schemas["BatchSourcesOut"]> =
  /*#__PURE__*/ object({ "items": [true, arrayOf(checkBatchSourceOut)], "total": [true, isInteger], "truncated": [true, isBoolean] } as const);

export const checkBatchSurroundingsOut: Check<Schemas["BatchSurroundingsOut"]> =
  /*#__PURE__*/ object({ "also_in_other_batches": [true, isInteger], "assets": [true, isInteger], "batches": [true, isInteger], "sources": [true, isInteger] } as const);

export const checkEvidenceStatus: Check<Schemas["EvidenceStatus"]> =
  /*#__PURE__*/ oneOf(["available", "partial", "missing", "unavailable", "not_applicable"] as const);

export const checkPixelEvidenceOut: Check<Schemas["PixelEvidenceOut"]> =
  /*#__PURE__*/ object({ "measured": [true, isInteger], "missing_media": [true, isInteger], "revision": [true, isString], "signals": [true, arrayOf(checkImageSignalOut)], "status": [true, checkEvidenceStatus], "thresholds": [true, checkImageSignalThresholdsOut], "total": [true, isInteger], "unmeasured": [true, isInteger], "unsupported_bit_depth": [true, isInteger], "version": [true, isInteger] } as const);

export const checkBatchNearDuplicatesOut: Check<Schemas["BatchNearDuplicatesOut"]> =
  /*#__PURE__*/ object({ "asset_ids": [true, arrayOf(isString)], "size": [true, isInteger] } as const);

export const checkVectorEvidenceOut: Check<Schemas["VectorEvidenceOut"]> =
  /*#__PURE__*/ object({ "current": [true, isInteger], "group_count": [true, either([isInteger, isNull] as const)], "grouped_assets": [true, either([isInteger, isNull] as const)], "groups": [true, arrayOf(checkBatchNearDuplicatesOut)], "min_cosine": [true, isNumber], "missing": [true, isInteger], "model": [true, checkEmbeddingModelOut], "reason": [true, either([isString, isNull] as const)], "revision": [true, isString], "stale": [true, isInteger], "status": [true, checkEvidenceStatus], "total": [true, isInteger], "truncated": [true, isBoolean], "unusable": [true, either([isInteger, isNull] as const)] } as const);

export const checkIngestBatchProfileOut: Check<Schemas["IngestBatchProfileOut"]> =
  /*#__PURE__*/ object({ "arrival": [true, checkBatchArrivalOut], "attempts": [true, checkBatchAttemptsOut], "batch": [true, checkBatchContentsOut], "batch_id": [true, isString], "batch_name": [true, isString], "batch_state": [true, checkBatchState], "diversity": [true, either([checkVectorEvidenceOut, isNull] as const)], "gaps": [true, arrayOf(checkBatchGapOut)], "labels": [true, checkBatchLabelsOut], "pixels": [true, checkPixelEvidenceOut], "project": [true, checkBatchSurroundingsOut], "project_id": [true, isString], "revision": [true, isString], "sources": [true, checkBatchSourcesOut], "version": [true, isInteger] } as const);

export const checkIngestEntryOutcome: Check<Schemas["IngestEntryOutcome"]> =
  /*#__PURE__*/ oneOf(["new", "reused", "repeated", "failed", "skipped"] as const);

export const checkIngestFailureKind: Check<Schemas["IngestFailureKind"]> =
  /*#__PURE__*/ oneOf(["unsupported", "corrupt", "unreadable", "skipped"] as const);

export const checkIngestInputEntryOut: Check<Schemas["IngestInputEntryOut"]> =
  /*#__PURE__*/ object({ "asset_id": [true, either([isString, isNull] as const)], "failure": [true, either([checkIngestFailureKind, isNull] as const)], "name": [true, isString], "outcome": [true, checkIngestEntryOutcome], "position": [true, either([isInteger, isNull] as const)], "reason": [true, either([isString, isNull] as const)] } as const);

export const checkIngestInputPageOut: Check<Schemas["IngestInputPageOut"]> =
  /*#__PURE__*/ object({ "attempt_id": [true, isString], "items": [true, arrayOf(checkIngestInputEntryOut)], "not_recorded_reason": [true, either([checkNotRecordedReason, isNull] as const)], "recorded": [true, isBoolean], "total": [true, isInteger] } as const);

export const checkIngestFailureOut: Check<Schemas["IngestFailureOut"]> =
  /*#__PURE__*/ object({ "kind": [true, checkIngestFailureKind], "name": [true, isString], "reason": [true, isString] } as const);

export const checkIngestJobOut: Check<Schemas["IngestJobOut"]> =
  /*#__PURE__*/ object({ "batch_id": [true, either([isString, isNull] as const)], "batch_name": [true, either([isString, isNull] as const)], "error": [true, either([isString, isNull] as const)], "failures": [true, arrayOf(checkIngestFailureOut)], "group_label": [true, either([isString, isNull] as const)], "id": [true, isString], "processed": [true, isInteger], "source_id": [true, isString], "state": [true, checkIngestState], "total": [true, either([isInteger, isNull] as const)] } as const);

export const checkIngestJobPage: Check<Schemas["IngestJobPage"]> =
  /*#__PURE__*/ object({ "items": [true, arrayOf(checkIngestJobOut)], "total": [true, isInteger] } as const);

export const checkAnnotationJobState: Check<Schemas["AnnotationJobState"]> =
  /*#__PURE__*/ oneOf(["pending", "in_progress", "completed"] as const);

export const checkJobAction: Check<Schemas["JobAction"]> =
  /*#__PURE__*/ openOneOf(["start", "pre_label", "complete"] as const);

export const checkJobOut: Check<Schemas["JobOut"]> =
  /*#__PURE__*/ object({ "allowed_actions": [true, arrayOf(checkJobAction)], "asset_count": [true, isInteger], "assignee": [true, either([isString, isNull] as const)], "batch_id": [true, isString], "id": [true, isString], "pre_label_run": [true, either([checkPreLabelRunOut, isNull] as const)], "state": [true, checkAnnotationJobState] } as const);

export const checkJobPage: Check<Schemas["JobPage"]> =
  /*#__PURE__*/ object({ "items": [true, arrayOf(checkJobOut)], "total": [true, isInteger] } as const);

export const checkExactDuplicateGroupOut: Check<Schemas["ExactDuplicateGroupOut"]> =
  /*#__PURE__*/ object({ "asset_ids": [true, arrayOf(isString)], "content_hash": [true, isString] } as const);

export const checkNearDuplicateSubjectOut: Check<Schemas["NearDuplicateSubjectOut"]> =
  /*#__PURE__*/ object({ "annotation_id": [true, either([isString, isNull] as const)], "asset_id": [true, isString], "key": [true, isString], "occurrence_id": [true, either([isString, isNull] as const)] } as const);

export const checkNearDuplicatePairOut: Check<Schemas["NearDuplicatePairOut"]> =
  /*#__PURE__*/ object({ "left": [true, checkNearDuplicateSubjectOut], "right": [true, checkNearDuplicateSubjectOut], "score": [true, isNumber] } as const);

export const checkNearDuplicateGroupOut: Check<Schemas["NearDuplicateGroupOut"]> =
  /*#__PURE__*/ object({ "chained": [true, isBoolean], "max_score": [true, isNumber], "members": [true, arrayOf(checkNearDuplicateSubjectOut)], "min_score": [true, isNumber], "pairs": [true, arrayOf(checkNearDuplicatePairOut)] } as const);

export const checkSimilarityScopeOut: Check<Schemas["SimilarityScopeOut"]> =
  /*#__PURE__*/ object({ "id": [true, isString], "kind": [true, checkAnalyticsScopeKind] } as const);

export const checkNearDuplicatesOut: Check<Schemas["NearDuplicatesOut"]> =
  /*#__PURE__*/ object({ "bridges": [true, arrayOf(checkNearDuplicatePairOut)], "bridges_total": [true, isInteger], "candidates": [true, isInteger], "evidence_revision": [true, isString], "exact": [true, arrayOf(checkExactDuplicateGroupOut)], "exact_total": [true, isInteger], "extraction": [true, either([checkRegionExtractionOut, isNull] as const)], "groups": [true, arrayOf(checkNearDuplicateGroupOut)], "groups_total": [true, isInteger], "identity": [true, isString], "index_version": [true, isInteger], "metric": [true, isString], "model": [true, checkEmbeddingModelOut], "saturated": [true, isInteger], "scope": [true, checkSimilarityScopeOut], "score": [true, isString], "subject_kind": [true, isString], "threshold": [true, isNumber], "truncated": [true, isBoolean], "unembedded": [true, isInteger], "vectors": [true, isInteger], "version": [true, isInteger] } as const);

export const checkOccurrenceRefOut: Check<Schemas["OccurrenceRefOut"]> =
  /*#__PURE__*/ object({ "asset_id": [true, isString], "occurrence_id": [true, either([isString, isNull] as const)], "position": [true, either([isInteger, isNull] as const)], "source_id": [true, either([isString, isNull] as const)] } as const);

export const checkOccurrenceRefPage: Check<Schemas["OccurrenceRefPage"]> =
  /*#__PURE__*/ object({ "assets": [true, isInteger], "items": [true, arrayOf(checkOccurrenceRefOut)], "total": [true, isInteger] } as const);

export const checkComponentRole: Check<Schemas["ComponentRole"]> =
  /*#__PURE__*/ oneOf(["detector", "segmenter", "pose_estimator"] as const);

export const checkPipelineStageOut: Check<Schemas["PipelineStageOut"]> =
  /*#__PURE__*/ object({ "connection_id": [true, isString], "id": [true, isString], "model_id": [true, isString], "model_revision": [true, isString], "role": [true, checkComponentRole] } as const);

export const checkPipelineValidationOut: Check<Schemas["PipelineValidationOut"]> =
  /*#__PURE__*/ object({ "pipeline_id": [true, isString], "produces": [true, arrayOf(checkGeometryType)], "prompt": [true, isString], "stages": [true, arrayOf(checkPipelineStageOut)] } as const);

export const checkPreLabelConfirmationOut: Check<Schemas["PreLabelConfirmationOut"]> =
  /*#__PURE__*/ object({ "below_threshold": [true, isInteger], "confirmed": [true, arrayOf(isString)], "job_id": [true, isString], "min_confidence": [true, either([isNumber, isNull] as const)], "not_model_labeled": [true, isInteger], "unscored": [true, isInteger] } as const);

export const checkPreLabelFanOutItemOut: Check<Schemas["PreLabelFanOutItemOut"]> =
  /*#__PURE__*/ object({ "annotation_job_id": [true, isString], "batch_id": [true, isString], "batch_name": [true, isString], "job": [true, checkBackgroundJobOut], "joined": [true, isBoolean] } as const);

export const checkPreLabelFanOutOut: Check<Schemas["PreLabelFanOutOut"]> =
  /*#__PURE__*/ object({ "items": [true, arrayOf(checkPreLabelFanOutItemOut)], "total": [true, isInteger] } as const);

export const checkPreLabelClassGeometryOut: Check<Schemas["PreLabelClassGeometryOut"]> =
  /*#__PURE__*/ object({ "geometries": [true, arrayOf(checkGeometryType)], "name": [true, isString] } as const);

export const checkPreLabelExclusionReason: Check<Schemas["PreLabelExclusionReason"]> =
  /*#__PURE__*/ openOneOf(["no_producible_geometry", "required_attribute", "name_collision", "incompatible_skeleton", "not_a_text_class"] as const);

export const checkPreLabelExclusionOut: Check<Schemas["PreLabelExclusionOut"]> =
  /*#__PURE__*/ object({ "conflicts_with": [true, arrayOf(isString)], "name": [true, isString], "reasons": [true, arrayOf(checkPreLabelExclusionReason)] } as const);

export const checkPreLabelPlanOut: Check<Schemas["PreLabelPlanOut"]> =
  /*#__PURE__*/ object({ "asked_classes": [true, arrayOf(isString)], "class_geometries": [true, arrayOf(checkPreLabelClassGeometryOut)], "excluded_classes": [true, arrayOf(checkPreLabelExclusionOut)], "produces": [true, arrayOf(checkGeometryType)], "prompt": [true, isString], "schema_pinned": [true, isBoolean], "schema_version": [true, isInteger], "tasks": [true, arrayOf(isString)] } as const);

export const checkPreviewAnnotationOut: Check<Schemas["PreviewAnnotationOut"]> =
  /*#__PURE__*/ object({ "attributes": [true, mapOf(either([isBoolean, isNumber, isString] as const))], "confidence": [true, either([isNumber, isNull] as const)], "geometry": [true, tagged("type", { "bbox": checkBboxBody, "classification_tag": checkClassificationBody, "cuboid_3d": checkCuboid3DBody, "keypoints": checkKeypointsBody, "mask": checkMaskBody, "obb": checkObbBody, "polygon": checkPolygonBody, "polyline": checkPolylineBody, "polyline_3d": checkPolyline3DBody })], "id": [true, isString], "label_class": [true, isString], "model_ref": [true, either([isString, isNull] as const)], "provenance": [true, oneOf(["human", "model", "import"] as const)], "schema_version": [true, isInteger] } as const);

export const checkPreviewLossOut: Check<Schemas["PreviewLossOut"]> =
  /*#__PURE__*/ object({ "annotation_id": [true, isString], "dropped": [true, isBoolean], "label_class": [true, isString], "step": [true, isString] } as const);

export const checkSampledDrawOut: Check<Schemas["SampledDrawOut"]> =
  /*#__PURE__*/ object({ "op": [true, isString], "values": [true, mapOf(either([isBoolean, isInteger, isNumber, isString] as const))], "version": [true, isInteger] } as const);

export const checkPreprocessingPreviewOut: Check<Schemas["PreprocessingPreviewOut"]> =
  /*#__PURE__*/ object({ "annotations": [true, arrayOf(checkPreviewAnnotationOut)], "asset_id": [true, isString], "content_hash": [true, isString], "downsampled": [true, isBoolean], "draws": [true, arrayOf(checkSampledDrawOut)], "export_height": [true, either([isInteger, isNull] as const)], "export_width": [true, either([isInteger, isNull] as const)], "frame_index": [true, either([isInteger, isNull] as const)], "height": [true, either([isInteger, isNull] as const)], "image_base64": [true, isString], "losses": [true, arrayOf(checkPreviewLossOut)], "media_type": [true, isString], "original_height": [true, either([isInteger, isNull] as const)], "original_width": [true, either([isInteger, isNull] as const)], "recipe_hash": [true, isString], "showcase": [true, isBoolean], "source_name": [true, either([isString, isNull] as const)], "variant": [true, isInteger], "width": [true, either([isInteger, isNull] as const)] } as const);

export const checkAugmentStepBody: Check<Schemas["AugmentStepBody"]> =
  /*#__PURE__*/ object({ "amount": [true, isNumber], "kind": [true, lit("augment")], "op": [true, checkAugmentOp], "params": [true, mapOf(either([isBoolean, isInteger, isNumber] as const))], "version": [true, isInteger] } as const);

export const checkBalancePolicy: Check<Schemas["BalancePolicy"]> =
  /*#__PURE__*/ oneOf(["uniform", "class_target"] as const);

export const checkClassBalanceBody: Check<Schemas["ClassBalanceBody"]> =
  /*#__PURE__*/ object({ "max_variants": [false, either([isInteger, isNull] as const)], "policy": [true, checkBalancePolicy], "targets": [true, mapOf(isInteger)] } as const);

export const checkResizeStepBody: Check<Schemas["ResizeStepBody"]> =
  /*#__PURE__*/ object({ "height": [true, isInteger], "kind": [true, lit("resize")], "pad_value": [true, isInteger], "strategy": [true, checkResizeStrategy], "width": [true, isInteger] } as const);

export const checkRecipeSpecBody: Check<Schemas["RecipeSpecBody"]> =
  /*#__PURE__*/ object({ "balance": [false, either([checkClassBalanceBody, isNull] as const)], "steps": [true, arrayOf(tagged("kind", { "augment": checkAugmentStepBody, "resize": checkResizeStepBody }))], "target": [false, either([isString, isNull] as const)], "variants_per_asset": [true, isInteger] } as const);

export const checkRecipeUsageOut: Check<Schemas["RecipeUsageOut"]> =
  /*#__PURE__*/ object({ "export_count": [true, isInteger], "format": [true, isString], "release_id": [true, isString], "release_tag": [true, isString], "target": [true, either([isString, isNull] as const)] } as const);

export const checkPreprocessingRecipeOut: Check<Schemas["PreprocessingRecipeOut"]> =
  /*#__PURE__*/ object({ "created_at": [true, isString], "id": [true, isString], "name": [true, isString], "project_id": [true, isString], "spec": [true, checkRecipeSpecBody], "updated_at": [true, isString], "used_by": [true, either([checkRecipeUsageOut, isNull] as const)] } as const);

export const checkPreprocessingRecipePage: Check<Schemas["PreprocessingRecipePage"]> =
  /*#__PURE__*/ object({ "items": [true, arrayOf(checkPreprocessingRecipeOut)], "total": [true, isInteger] } as const);

export const checkProjectOut: Check<Schemas["ProjectOut"]> =
  /*#__PURE__*/ object({ "created_at": [true, either([isString, isNull] as const)], "description": [true, either([isString, isNull] as const)], "id": [true, isString], "name": [true, isString], "thumbnail_asset_id": [true, either([isString, isNull] as const)], "thumbnail_hash": [true, either([isString, isNull] as const)] } as const);

export const checkProjectStage: Check<Schemas["ProjectStage"]> =
  /*#__PURE__*/ oneOf(["empty", "in_review", "annotating", "to_promote", "unreleased", "not_started", "up_to_date"] as const);

export const checkReleaseDigestOut: Check<Schemas["ReleaseDigestOut"]> =
  /*#__PURE__*/ object({ "asset_count": [true, isInteger], "published_at": [true, isString], "tag": [true, isString] } as const);

export const checkProjectDigestOut: Check<Schemas["ProjectDigestOut"]> =
  /*#__PURE__*/ object({ "annotated_asset_count": [true, isInteger], "annotated_fraction": [true, isNumber], "asset_count": [true, isInteger], "batch_count": [true, isInteger], "class_count": [true, isInteger], "dataset_asset_count": [true, isInteger], "frames_in_review": [true, isInteger], "frames_left": [true, isInteger], "last_activity_at": [true, either([isString, isNull] as const)], "latest_release": [true, either([checkReleaseDigestOut, isNull] as const)], "stage": [true, checkProjectStage] } as const);

export const checkProjectListItemOut: Check<Schemas["ProjectListItemOut"]> =
  /*#__PURE__*/ object({ "created_at": [true, either([isString, isNull] as const)], "description": [true, either([isString, isNull] as const)], "digest": [true, checkProjectDigestOut], "id": [true, isString], "name": [true, isString], "thumbnail_asset_id": [true, either([isString, isNull] as const)], "thumbnail_hash": [true, either([isString, isNull] as const)] } as const);

export const checkProjectPage: Check<Schemas["ProjectPage"]> =
  /*#__PURE__*/ object({ "items": [true, arrayOf(checkProjectListItemOut)], "total": [true, isInteger] } as const);

export const checkProjectStatsOut: Check<Schemas["ProjectStatsOut"]> =
  /*#__PURE__*/ object({ "annotated_asset_count": [true, isInteger], "annotated_pct": [true, isNumber], "annotation_count": [true, isInteger], "asset_count": [true, isInteger], "class_count": [true, isInteger], "classes": [true, arrayOf(checkClassCountOut)], "last_ingest_at": [false, either([isString, isNull] as const)], "project_id": [true, isString] } as const);

export const checkProposalAcceptanceOut: Check<Schemas["ProposalAcceptanceOut"]> =
  /*#__PURE__*/ object({ "already_accepted": [true, isInteger], "written": [true, arrayOf(checkAnnotationOut)] } as const);

export const checkOriginComponentBody: Check<Schemas["OriginComponentBody"]> =
  /*#__PURE__*/ object({ "component": [true, checkInferenceComponentBody], "connection_id": [true, isString] } as const);

export const checkProposalOriginBody: Check<Schemas["ProposalOriginBody"]> =
  /*#__PURE__*/ object({ "asset_id": [true, isString], "class_minimum_confidence": [false, either([mapOf(isNumber), isNull] as const)], "components": [false, arrayOf(checkOriginComponentBody)], "connection_id": [true, isString], "content_hash": [true, isString], "job_id": [true, isString], "minimum_confidence": [false, either([isNumber, isNull] as const)], "model_id": [true, isString], "model_ref": [true, isString], "model_revision": [true, isString], "phrases": [false, either([mapOf(isString), isNull] as const)], "prompt": [true, isString], "runtime": [true, either([isString, isNull] as const)], "schema_version": [true, isInteger], "task": [true, either([isString, isNull] as const)] } as const);

export const checkProposalOut: Check<Schemas["ProposalOut"]> =
  /*#__PURE__*/ object({ "confidence": [true, isNumber], "geometry": [true, tagged("type", { "bbox": checkBboxBody, "classification_tag": checkClassificationBody, "cuboid_3d": checkCuboid3DBody, "keypoints": checkKeypointsBody, "mask": checkMaskBody, "obb": checkObbBody, "polygon": checkPolygonBody, "polyline": checkPolylineBody, "polyline_3d": checkPolyline3DBody })], "id": [true, isString], "label": [true, either([isString, isNull] as const)], "label_class": [true, isString], "mask_confidence": [false, either([isNumber, isNull] as const)], "task": [true, either([isString, isNull] as const)] } as const);

export const checkProposalSetOut: Check<Schemas["ProposalSetOut"]> =
  /*#__PURE__*/ object({ "already_labeled": [true, arrayOf(isString)], "instances_unsegmented": [true, isInteger], "origin": [true, checkProposalOriginBody], "plan": [true, checkPreLabelPlanOut], "proposals": [true, arrayOf(checkProposalOut)], "regions_already_tagged": [true, isInteger], "regions_discarded": [true, isInteger], "regions_out_of_bounds": [true, isInteger] } as const);

export const checkAdmissionOut: Check<Schemas["AdmissionOut"]> =
  /*#__PURE__*/ object({ "reason": [true, either([isString, isNull] as const)], "state": [true, isString] } as const);

export const checkRuntimeDecisionOut: Check<Schemas["RuntimeDecisionOut"]> =
  /*#__PURE__*/ object({ "code": [true, either([isString, isNull] as const)], "reason": [true, either([isString, isNull] as const)], "supported": [true, isBoolean] } as const);

export const checkCuratedModelOut: Check<Schemas["CuratedModelOut"]> =
  /*#__PURE__*/ object({ "access_note": [true, either([isString, isNull] as const)], "access_url": [true, either([isString, isNull] as const)], "admission": [true, checkAdmissionOut], "bytes_needed": [true, either([isInteger, isNull] as const)], "capability": [true, isString], "family": [true, isString], "hint": [true, isString], "model_id": [true, isString], "model_revision": [true, isString], "provider_id": [true, isString], "runtime": [true, checkRuntimeDecisionOut], "weights_cache": [true, either([checkWeightsCacheOut, isNull] as const)] } as const);

export const checkProviderOut: Check<Schemas["ProviderOut"]> =
  /*#__PURE__*/ object({ "curated": [true, arrayOf(checkCuratedModelOut)], "families": [true, mapOf(isString)], "offers": [false, mapOf(arrayOf(checkOfferOut))], "provider_id": [true, isString], "runtime": [true, mapOf(checkRuntimeDecisionOut)] } as const);

export const checkDeviceOut: Check<Schemas["DeviceOut"]> =
  /*#__PURE__*/ object({ "id": [true, isString], "index": [true, either([isInteger, isNull] as const)], "kind": [true, isString], "memory_bytes": [true, either([isInteger, isNull] as const)], "name": [true, either([isString, isNull] as const)], "uuid": [true, either([isString, isNull] as const)] } as const);

export const checkDeviceProbeOut: Check<Schemas["DeviceProbeOut"]> =
  /*#__PURE__*/ object({ "cuda_visible_devices": [true, either([isString, isNull] as const)], "devices": [true, arrayOf(checkDeviceOut)], "status": [true, isString] } as const);

export const checkRuntimeReasonOut: Check<Schemas["RuntimeReasonOut"]> =
  /*#__PURE__*/ object({ "code": [true, isString], "message": [true, isString] } as const);

export const checkRuntimeProfileOut: Check<Schemas["RuntimeProfileOut"]> =
  /*#__PURE__*/ object({ "architecture": [true, isString], "device_probe": [true, checkDeviceProbeOut], "devices": [true, either([arrayOf(isString), isNull] as const)], "implementation": [true, isString], "platform": [true, isString], "platform_label": [true, isString], "python": [true, isString], "reasons": [true, arrayOf(checkRuntimeReasonOut)], "tier": [true, isString], "versions": [true, mapOf(either([isString, isNull] as const))] } as const);

export const checkProviderPage: Check<Schemas["ProviderPage"]> =
  /*#__PURE__*/ object({ "items": [true, arrayOf(checkProviderOut)], "runtime": [true, checkRuntimeProfileOut], "total": [true, isInteger] } as const);

export const checkQualityCountsOut: Check<Schemas["QualityCountsOut"]> =
  /*#__PURE__*/ object({ "blocking": [true, isInteger], "info": [true, isInteger], "warning": [true, isInteger] } as const);

export const checkQualityScope: Check<Schemas["QualityScope"]> =
  /*#__PURE__*/ oneOf(["draft", "release", "target"] as const);

export const checkQualityIssueOut: Check<Schemas["QualityIssueOut"]> =
  /*#__PURE__*/ object({ "code": [true, isString], "consent": [true, either([isString, isNull] as const)], "count": [true, isInteger], "enforced": [true, isBoolean], "evidence": [true, arrayOf(isString)], "evidence_total": [true, isInteger], "guard": [true, either([isString, isNull] as const)], "message": [true, isString], "remedy": [true, isString], "scope": [true, checkQualityScope], "severity": [true, checkQualitySeverity], "truncated": [true, isBoolean] } as const);

export const checkQualityReportOut: Check<Schemas["QualityReportOut"]> =
  /*#__PURE__*/ object({ "assets": [true, isInteger], "class_counts": [true, arrayOf(checkClassCountOut)], "counts": [true, checkQualityCountsOut], "format": [true, either([isString, isNull] as const)], "issues": [true, arrayOf(checkQualityIssueOut)], "limits": [true, checkQualityLimitsOut], "scope": [true, checkQualityScope], "subject_id": [true, isString], "target": [true, either([isString, isNull] as const)], "truncated": [true, isBoolean], "version": [true, isInteger] } as const);

export const checkBalancedClassOut: Check<Schemas["BalancedClassOut"]> =
  /*#__PURE__*/ object({ "after": [true, isInteger], "before": [true, isInteger], "label_class": [true, isString], "target": [true, either([isInteger, isNull] as const)] } as const);

export const checkBalanceReportOut: Check<Schemas["BalanceReportOut"]> =
  /*#__PURE__*/ object({ "classes": [true, arrayOf(checkBalancedClassOut)], "images": [true, isInteger], "policy": [true, checkBalancePolicy], "variants": [true, isInteger] } as const);

export const checkRecipeCountsOut: Check<Schemas["RecipeCountsOut"]> =
  /*#__PURE__*/ object({ "augment_clipped_labels": [true, isInteger], "augment_dropped_labels": [true, isInteger], "augmented_files": [true, isInteger], "clipped_labels": [true, isInteger], "dropped_labels": [true, isInteger], "estimated_bytes": [true, either([isInteger, isNull] as const)], "source_files": [true, isInteger], "test_images": [true, either([isInteger, isNull] as const)], "train_images": [true, either([isInteger, isNull] as const)], "val_images": [true, either([isInteger, isNull] as const)] } as const);

export const checkRecipeDepthOut: Check<Schemas["RecipeDepthOut"]> =
  /*#__PURE__*/ object({ "dropped_by": [true, arrayOf(isString)], "maps": [true, isInteger], "resampled_by": [true, arrayOf(isString)], "written": [true, isBoolean] } as const);

export const checkRecipeRefusalOut: Check<Schemas["RecipeRefusalOut"]> =
  /*#__PURE__*/ object({ "code": [true, isString], "message": [true, isString] } as const);

export const checkReasonCode: Check<Schemas["ReasonCode"]> =
  /*#__PURE__*/ openOneOf(["modality_unsupported", "geometry_unsupported", "task_unsupported", "semantics_unrepresentable", "driver_unavailable", "loss_requires_consent", "requires_split", "unknown_combination", "format_unsupported"] as const);

export const checkVerdict: Check<Schemas["Verdict"]> =
  /*#__PURE__*/ oneOf(["supported", "conditional", "refused"] as const);

export const checkStepCompatibilityOut: Check<Schemas["StepCompatibilityOut"]> =
  /*#__PURE__*/ object({ "annotations": [true, isInteger], "geometry": [true, either([checkGeometryType, isNull] as const)], "label_class": [true, either([isString, isNull] as const)], "message": [true, isString], "modality": [true, either([oneOf(["image", "point_cloud"] as const), isNull] as const)], "reasons": [true, arrayOf(checkReasonCode)], "step": [true, isString], "verdict": [true, checkVerdict], "version": [true, either([isInteger, isNull] as const)] } as const);

export const checkRecipeAssessmentOut: Check<Schemas["RecipeAssessmentOut"]> =
  /*#__PURE__*/ object({ "balance": [true, either([checkBalanceReportOut, isNull] as const)], "counts": [true, either([checkRecipeCountsOut, isNull] as const)], "depth": [true, either([checkRecipeDepthOut, isNull] as const)], "format": [true, isString], "refusal": [true, either([checkRecipeRefusalOut, isNull] as const)], "release_id": [true, isString], "resolution": [true, arrayOf(checkStepCompatibilityOut)], "target": [true, either([isString, isNull] as const)] } as const);

export const checkLabelKind: Check<Schemas["LabelKind"]> =
  /*#__PURE__*/ openOneOf(["classification", "bbox", "obb", "polygon", "mask", "lane", "keypoints", "image_3d", "scan", "text", "panoptic"] as const);

export const checkRecipePresetOut: Check<Schemas["RecipePresetOut"]> =
  /*#__PURE__*/ object({ "description": [true, isString], "kinds": [true, arrayOf(checkLabelKind)], "name": [true, isString], "spec": [true, checkRecipeSpecBody], "tasks": [true, arrayOf(checkTask)], "title": [true, isString] } as const);

export const checkRecipePresetPage: Check<Schemas["RecipePresetPage"]> =
  /*#__PURE__*/ object({ "items": [true, arrayOf(checkRecipePresetOut)], "total": [true, isInteger] } as const);

export const checkSplitGrouping: Check<Schemas["SplitGrouping"]> =
  /*#__PURE__*/ oneOf(["group_label", "sequence"] as const);

export const checkSplitRecipeBody: Check<Schemas["SplitRecipeBody"]> =
  /*#__PURE__*/ object({ "block_size": [false, either([isInteger, isNull] as const)], "group_by": [false, either([checkSplitGrouping, isNull] as const)], "seed": [true, isInteger], "test": [true, isNumber], "train": [true, isNumber], "val": [true, isNumber] } as const);

export const checkReleaseOut: Check<Schemas["ReleaseOut"]> =
  /*#__PURE__*/ object({ "annotation_count": [true, isInteger], "asset_count": [true, isInteger], "created_at": [true, isString], "dataset_id": [true, isString], "excluded_estimated_depth_count": [true, isInteger], "id": [true, isString], "manifest_hash": [true, isString], "schema_version": [true, isInteger], "split": [true, either([checkSplitRecipeBody, isNull] as const)], "tag": [true, isString], "unreviewed_asset_count": [true, isInteger], "visionset_version": [true, isString] } as const);

export const checkReleasePage: Check<Schemas["ReleasePage"]> =
  /*#__PURE__*/ object({ "items": [true, arrayOf(checkReleaseOut)], "total": [true, isInteger] } as const);

export const checkReleaseVerificationOut: Check<Schemas["ReleaseVerificationOut"]> =
  /*#__PURE__*/ object({ "cache_mismatches": [true, arrayOf(isString)], "checked": [true, isInteger], "corrupt": [true, arrayOf(isString)], "manifest_hash": [true, isString], "manifest_intact": [true, isBoolean], "missing": [true, arrayOf(isString)], "ok": [true, isBoolean], "release_id": [true, isString] } as const);

export const checkReviewComponentsOut: Check<Schemas["ReviewComponentsOut"]> =
  /*#__PURE__*/ object({ "coverage": [true, isNumber], "diversity": [true, isNumber], "uncertainty": [true, isNumber] } as const);

export const checkReviewItemOut: Check<Schemas["ReviewItemOut"]> =
  /*#__PURE__*/ object({ "adds_class": [true, isBoolean], "adds_group": [true, isBoolean], "annotation_id": [true, either([isString, isNull] as const)], "annotation_revision": [true, either([isString, isNull] as const)], "asset_id": [true, isString], "components": [true, checkReviewComponentsOut], "distance": [true, either([isNumber, isNull] as const)], "distance_basis": [true, either([isString, isNull] as const)], "evidence": [true, either([isString, isNull] as const)], "key": [true, isString], "kind": [true, isString], "label_class": [true, isString], "model": [true, either([isString, isNull] as const)], "rank": [true, isInteger], "reason": [true, isString], "reopened": [true, isBoolean], "score": [true, isNumber], "sequence_id": [true, either([isString, isNull] as const)], "tied": [true, isBoolean], "uncertainty": [true, isNumber], "uncertainty_source": [true, isString], "unit_id": [true, isString] } as const);

export const checkReviewWeightsOut: Check<Schemas["ReviewWeightsOut"]> =
  /*#__PURE__*/ object({ "coverage": [true, isNumber], "diversity": [true, isNumber], "uncertainty": [true, isNumber] } as const);

export const checkReviewQueueParametersOut: Check<Schemas["ReviewQueueParametersOut"]> =
  /*#__PURE__*/ object({ "max_per_class": [true, either([isInteger, isNull] as const)], "max_per_sequence": [true, either([isInteger, isNull] as const)], "seed": [true, isInteger], "size": [true, isInteger], "uncertainty": [true, isString], "weights": [true, checkReviewWeightsOut] } as const);

export const checkReviewSourceOut: Check<Schemas["ReviewSourceOut"]> =
  /*#__PURE__*/ object({ "count": [true, isInteger], "listed": [true, isInteger], "name": [true, isString], "subject_id": [true, isString], "truncated": [true, isBoolean], "version": [true, isInteger] } as const);

export const checkReviewQueueOut: Check<Schemas["ReviewQueueOut"]> =
  /*#__PURE__*/ object({ "candidates": [true, isInteger], "eligible": [true, isInteger], "embedding_model": [true, either([checkEmbeddingModelOut, isNull] as const)], "evidence_revision": [true, isString], "gone": [true, isInteger], "held_by_quota": [true, isInteger], "items": [true, arrayOf(checkReviewItemOut)], "note": [true, isString], "parameters": [true, checkReviewQueueParametersOut], "queued": [true, isInteger], "remaining": [true, isInteger], "reopened": [true, isInteger], "reviewed_excluded": [true, isInteger], "sources": [true, arrayOf(checkReviewSourceOut)], "subject_id": [true, isString], "ties": [true, isInteger], "uncertainty_sources": [true, mapOf(isInteger)], "vector_reason": [true, either([isString, isNull] as const)], "vectors": [true, isInteger], "version": [true, isInteger], "workspace_revision": [true, isString] } as const);

export const checkChangeKind: Check<Schemas["ChangeKind"]> =
  /*#__PURE__*/ oneOf(["additive", "destructive"] as const);

export const checkSchemaChangeOut: Check<Schemas["SchemaChangeOut"]> =
  /*#__PURE__*/ object({ "attribute": [true, either([isString, isNull] as const)], "detail": [true, isString], "kind": [true, checkChangeKind], "label_class": [true, isString] } as const);

export const checkSchemaDiffOut: Check<Schemas["SchemaDiffOut"]> =
  /*#__PURE__*/ object({ "changes": [true, arrayOf(checkSchemaChangeOut)], "destructive_classes": [true, arrayOf(isString)], "is_destructive": [true, isBoolean] } as const);

export const checkSchemaChangePreviewOut: Check<Schemas["SchemaChangePreviewOut"]> =
  /*#__PURE__*/ object({ "blockers": [true, arrayOf(checkClassCountOut)], "diff": [true, checkSchemaDiffOut], "is_refused": [true, isBoolean] } as const);

export const checkDraftAttributeBody: Check<Schemas["DraftAttributeBody"]> =
  /*#__PURE__*/ object({ "default": [false, either([isBoolean, isNumber, isString, isNull] as const)], "kind": [false, either([oneOf(["string", "number", "boolean", "select"] as const), isNull] as const)], "name": [true, isString], "options": [false, either([arrayOf(isString), isNull] as const)], "required": [true, isBoolean] } as const);

export const checkDraftKeypointSpecBody: Check<Schemas["DraftKeypointSpecBody"]> =
  /*#__PURE__*/ object({ "names": [true, arrayOf(isString)], "skeleton": [true, arrayOf(tuple([isInteger, isInteger] as const))] } as const);

export const checkDraftTextSpecBody: Check<Schemas["DraftTextSpecBody"]> =
  /*#__PURE__*/ object({ "legibility": [false, either([isString, isNull] as const)], "reading_order": [false, either([isString, isNull] as const)], "transcription": [true, isString] } as const);

export const checkDraftLabelClassBody: Check<Schemas["DraftLabelClassBody"]> =
  /*#__PURE__*/ object({ "attributes": [true, arrayOf(checkDraftAttributeBody)], "color": [false, either([isString, isNull] as const)], "geometries": [true, arrayOf(checkGeometryType)], "keypoints": [false, either([checkDraftKeypointSpecBody, isNull] as const)], "name": [true, isString], "text": [false, either([checkDraftTextSpecBody, isNull] as const)] } as const);

export const checkSchemaProvenance: Check<Schemas["SchemaProvenance"]> =
  /*#__PURE__*/ oneOf(["curated", "annotation"] as const);

export const checkSchemaDraftOut: Check<Schemas["SchemaDraftOut"]> =
  /*#__PURE__*/ object({ "based_on": [true, either([isInteger, isNull] as const)], "classes": [true, arrayOf(checkDraftLabelClassBody)], "kind": [true, checkSchemaProvenance], "note": [true, isString], "project_id": [true, isString], "revision": [true, isInteger], "updated_at": [true, isString] } as const);

export const checkAttributeBody: Check<Schemas["AttributeBody"]> =
  /*#__PURE__*/ object({ "default": [false, either([isBoolean, isNumber, isString, isNull] as const)], "kind": [true, oneOf(["string", "number", "boolean", "select"] as const)], "name": [true, isString], "options": [false, either([arrayOf(isString), isNull] as const)], "required": [true, isBoolean] } as const);

export const checkKeypointSpecBody: Check<Schemas["KeypointSpecBody"]> =
  /*#__PURE__*/ object({ "names": [true, arrayOf(isString)], "skeleton": [true, arrayOf(tuple([isInteger, isInteger] as const))] } as const);

export const checkTextSpecBody: Check<Schemas["TextSpecBody"]> =
  /*#__PURE__*/ object({ "legibility": [false, either([isString, isNull] as const)], "reading_order": [false, either([isString, isNull] as const)], "transcription": [true, isString] } as const);

export const checkLabelClassBody: Check<Schemas["LabelClassBody"]> =
  /*#__PURE__*/ object({ "attributes": [true, arrayOf(checkAttributeBody)], "color": [false, either([isString, isNull] as const)], "geometries": [true, arrayOf(checkGeometryType)], "keypoints": [false, either([checkKeypointSpecBody, isNull] as const)], "name": [true, isString], "text": [false, either([checkTextSpecBody, isNull] as const)] } as const);

export const checkSchemaVersionOut: Check<Schemas["SchemaVersionOut"]> =
  /*#__PURE__*/ object({ "classes": [true, arrayOf(checkLabelClassBody)], "created_at": [false, either([isString, isNull] as const)], "description": [false, either([isString, isNull] as const)], "project_id": [true, isString], "provenance": [false, either([checkSchemaProvenance, isNull] as const)], "version": [true, isInteger] } as const);

export const checkSchemaPublicationOut: Check<Schemas["SchemaPublicationOut"]> =
  /*#__PURE__*/ object({ "advanced_batches": [true, arrayOf(isString)], "published": [true, checkSchemaVersionOut] } as const);

export const checkSchemaVersionPage: Check<Schemas["SchemaVersionPage"]> =
  /*#__PURE__*/ object({ "items": [true, arrayOf(checkSchemaVersionOut)], "total": [true, isInteger] } as const);

export const checkPropagationProposalBody: Check<Schemas["PropagationProposalBody"]> =
  /*#__PURE__*/ object({ "asset_id": [true, isString], "attributes": [false, mapOf(either([isBoolean, isNumber, isString] as const))], "confidence": [true, isNumber], "content_hash": [true, isString], "geometry": [true, tagged("type", { "bbox": checkBboxBody, "classification_tag": checkClassificationBody, "cuboid_3d": checkCuboid3DBody, "keypoints": checkKeypointsBody, "mask": checkMaskBody, "obb": checkObbBody, "polygon": checkPolygonBody, "polyline": checkPolylineBody, "polyline_3d": checkPolyline3DBody })], "id": [true, isString], "occurrence_id": [true, isString], "position": [true, isInteger], "rank": [true, isInteger], "seed_annotation_id": [true, isString], "seed_occurrence_id": [true, isString] } as const);

export const checkProposalStaleReason: Check<Schemas["ProposalStaleReason"]> =
  /*#__PURE__*/ openOneOf(["seed_edited", "seed_deleted", "seed_unjudged", "schema_changed", "model_changed", "range_changed", "frame_changed", "frame_settled", "overtaken", "already_propagated"] as const);

export const checkProposalStatus: Check<Schemas["ProposalStatus"]> =
  /*#__PURE__*/ oneOf(["pending", "accepted", "rejected", "stale"] as const);

export const checkSequenceProposalStateOut: Check<Schemas["SequenceProposalStateOut"]> =
  /*#__PURE__*/ object({ "proposal": [true, checkPropagationProposalBody], "reasons": [true, arrayOf(checkProposalStaleReason)], "status": [true, checkProposalStatus] } as const);

export const checkSequenceReviewOut: Check<Schemas["SequenceReviewOut"]> =
  /*#__PURE__*/ object({ "proposals": [true, arrayOf(checkSequenceProposalStateOut)] } as const);

export const checkKeyframeBody: Check<Schemas["KeyframeBody"]> =
  /*#__PURE__*/ object({ "annotation_id": [true, isString], "asset_id": [true, isString], "geometry_type": [true, checkGeometryType], "label_class": [true, isString], "occurrence_id": [true, isString], "position": [true, isInteger], "revision": [true, isString], "source_id": [true, isString] } as const);

export const checkPropagationDirection: Check<Schemas["PropagationDirection"]> =
  /*#__PURE__*/ oneOf(["forward", "backward", "bidirectional"] as const);

export const checkPropagationOriginBody: Check<Schemas["PropagationOriginBody"]> =
  /*#__PURE__*/ object({ "algorithm": [true, isString], "connection_id": [true, isString], "direction": [true, checkPropagationDirection], "earlier_seeds": [false, arrayOf(isString)], "end": [true, isInteger], "job_id": [true, isString], "known": [true, arrayOf(isString)], "label_class": [true, isString], "model_id": [true, isString], "model_ref": [true, isString], "model_revision": [true, isString], "runtime": [true, either([isString, isNull] as const)], "schema_version": [true, isInteger], "seeds": [true, arrayOf(checkKeyframeBody)], "source_id": [true, isString], "start": [true, isInteger] } as const);

export const checkSkippedOccurrenceOut: Check<Schemas["SkippedOccurrenceOut"]> =
  /*#__PURE__*/ object({ "asset_id": [true, isString], "occurrence_id": [true, isString], "position": [true, isInteger], "progress": [true, either([checkAssetProgress, isNull] as const)] } as const);

export const checkPropagationProposalSetOut: Check<Schemas["PropagationProposalSetOut"]> =
  /*#__PURE__*/ object({ "discarded": [true, isInteger], "frames_run": [true, isInteger], "origin": [true, checkPropagationOriginBody], "proposals": [true, arrayOf(checkPropagationProposalBody)], "skipped": [true, arrayOf(checkSkippedOccurrenceOut)] } as const);

export const checkSequenceOutcome: Check<Schemas["SequenceOutcome"]> =
  /*#__PURE__*/ oneOf(["completed", "cancelled"] as const);

export const checkCarriedProposalOut: Check<Schemas["CarriedProposalOut"]> =
  /*#__PURE__*/ object({ "new_id": [true, isString], "old_id": [true, isString] } as const);

export const checkSequenceRefreshOut: Check<Schemas["SequenceRefreshOut"]> =
  /*#__PURE__*/ object({ "affected": [true, arrayOf(isString)], "carried": [true, arrayOf(checkCarriedProposalOut)], "superseded": [true, arrayOf(isString)] } as const);

export const checkSequenceRunOut: Check<Schemas["SequenceRunOut"]> =
  /*#__PURE__*/ object({ "done": [true, either([isInteger, isNull] as const)], "error_code": [true, either([isString, isNull] as const)], "id": [true, isString], "outcome": [true, either([checkSequenceOutcome, isNull] as const)], "proposals": [true, either([checkPropagationProposalSetOut, isNull] as const)], "refresh": [true, either([checkSequenceRefreshOut, isNull] as const)], "state": [true, checkBackgroundJobState], "total": [true, either([isInteger, isNull] as const)], "unanswered": [true, isInteger] } as const);

export const checkSimilarityHitOut: Check<Schemas["SimilarityHitOut"]> =
  /*#__PURE__*/ object({ "annotation_id": [true, either([isString, isNull] as const)], "asset_id": [true, isString], "key": [true, isString], "occurrence_id": [true, either([isString, isNull] as const)], "score": [true, isNumber] } as const);

export const checkTextQueryOut: Check<Schemas["TextQueryOut"]> =
  /*#__PURE__*/ object({ "language": [true, isString], "limits": [true, isString], "model": [true, checkEmbeddingModelOut], "text": [true, isString] } as const);

export const checkSimilaritySearchOut: Check<Schemas["SimilaritySearchOut"]> =
  /*#__PURE__*/ object({ "considered": [true, isInteger], "evidence_revision": [true, isString], "extraction": [true, either([checkRegionExtractionOut, isNull] as const)], "hits": [true, arrayOf(checkSimilarityHitOut)], "identity": [true, isString], "metric": [true, isString], "model": [true, checkEmbeddingModelOut], "next_cursor": [true, either([isString, isNull] as const)], "scope": [true, checkSimilarityScopeOut], "score": [true, isString], "size": [true, isInteger], "subject_kind": [true, isString], "text": [true, either([checkTextQueryOut, isNull] as const)], "version": [true, isInteger] } as const);

export const checkSourceCalibrationOut: Check<Schemas["SourceCalibrationOut"]> =
  /*#__PURE__*/ object({ "calibration": [true, either([checkCalibrationOut, isNull] as const)], "source_id": [true, isString] } as const);

export const checkScanFrame: Check<Schemas["ScanFrame"]> =
  /*#__PURE__*/ oneOf(["lidar_flu", "camera_rdf", "lidar_rfu"] as const);

export const checkClipRange: Check<Schemas["ClipRange"]> =
  /*#__PURE__*/ object({ "end_seconds": [true, isNumber], "start_seconds": [true, isNumber] } as const);

export const checkVideoProvenanceOut: Check<Schemas["VideoProvenanceOut"]> =
  /*#__PURE__*/ object({ "codec": [true, isString], "duration_seconds": [true, isNumber], "extraction_fps": [true, either([isNumber, isNull] as const)], "fps": [true, either([isNumber, isNull] as const)], "height": [true, isInteger], "materializer": [true, either([isString, isNull] as const)], "policy_version": [true, either([isInteger, isNull] as const)], "ranges": [true, arrayOf(checkClipRange)], "sample_counts": [true, arrayOf(isInteger)], "scale_percent": [true, isInteger], "width": [true, isInteger] } as const);

export const checkSourceOut: Check<Schemas["SourceOut"]> =
  /*#__PURE__*/ object({ "frame": [true, either([checkScanFrame, isNull] as const)], "id": [true, isString], "kind": [true, checkSourceKind], "name": [true, isString], "project_id": [true, isString], "registered_at": [true, isString], "video": [true, either([checkVideoProvenanceOut, isNull] as const)] } as const);

export const checkSourcePage: Check<Schemas["SourcePage"]> =
  /*#__PURE__*/ object({ "items": [true, arrayOf(checkSourceOut)], "total": [true, isInteger] } as const);

export const checkSplitAssignmentOut: Check<Schemas["SplitAssignmentOut"]> =
  /*#__PURE__*/ object({ "test": [true, arrayOf(isString)], "train": [true, arrayOf(isString)], "val": [true, arrayOf(isString)] } as const);

export const checkSplitPreviewMemberOut: Check<Schemas["SplitPreviewMemberOut"]> =
  /*#__PURE__*/ object({ "annotation_id": [false, either([isString, isNull] as const)], "asset_id": [true, isString], "fold": [true, either([oneOf(["train", "val", "test"] as const), isNull] as const)], "label_class": [false, either([isString, isNull] as const)], "occurrence_id": [false, either([isString, isNull] as const)], "position": [false, either([isInteger, isNull] as const)], "source_id": [false, either([isString, isNull] as const)] } as const);

export const checkSplitPreviewMemberPage: Check<Schemas["SplitPreviewMemberPage"]> =
  /*#__PURE__*/ object({ "items": [true, arrayOf(checkSplitPreviewMemberOut)], "total": [true, isInteger], "unit": [true, oneOf(["asset", "occurrence", "annotation"] as const)] } as const);

export const checkSplitClassCellOut: Check<Schemas["SplitClassCellOut"]> =
  /*#__PURE__*/ object({ "annotations": [true, isInteger], "assets": [true, isInteger], "prevalence": [true, either([isNumber, isNull] as const)] } as const);

export const checkSplitClassBalanceOut: Check<Schemas["SplitClassBalanceOut"]> =
  /*#__PURE__*/ object({ "declared": [true, isBoolean], "name": [true, isString], "test": [true, checkSplitClassCellOut], "train": [true, checkSplitClassCellOut], "val": [true, checkSplitClassCellOut] } as const);

export const checkSplitImbalanceOut: Check<Schemas["SplitImbalanceOut"]> =
  /*#__PURE__*/ object({ "absent": [true, arrayOf(isString)], "present_ratio": [true, either([isNumber, isNull] as const)], "ratio": [true, either([isNumber, isNull] as const)], "reason": [true, either([isString, isNull] as const)] } as const);

export const checkSplitFoldPopulationOut: Check<Schemas["SplitFoldPopulationOut"]> =
  /*#__PURE__*/ object({ "annotation_imbalance": [true, checkSplitImbalanceOut], "asset_imbalance": [true, checkSplitImbalanceOut], "assets": [true, isInteger], "eligible": [true, isInteger], "labeled": [true, isInteger], "negatives": [true, isInteger], "reason": [true, either([isString, isNull] as const)], "unreviewed": [true, isInteger] } as const);

export const checkSplitBalanceOut: Check<Schemas["SplitBalanceOut"]> =
  /*#__PURE__*/ object({ "classes": [true, arrayOf(checkSplitClassBalanceOut)], "test": [true, checkSplitFoldPopulationOut], "train": [true, checkSplitFoldPopulationOut], "val": [true, checkSplitFoldPopulationOut] } as const);

export const checkSplitFoldReportOut: Check<Schemas["SplitFoldReportOut"]> =
  /*#__PURE__*/ object({ "actual": [true, isNumber], "annotations": [true, mapOf(isInteger)], "assets": [true, isInteger], "groups": [true, isInteger], "requested": [true, isNumber], "units": [true, isInteger] } as const);

export const checkSplitWarningOut: Check<Schemas["SplitWarningOut"]> =
  /*#__PURE__*/ object({ "code": [true, isString], "message": [true, isString] } as const);

export const checkSplitReportOut: Check<Schemas["SplitReportOut"]> =
  /*#__PURE__*/ object({ "assets": [true, isInteger], "balance": [true, checkSplitBalanceOut], "bridged_labels": [true, isInteger], "merged_by_content": [true, isInteger], "recipe": [true, checkSplitRecipeBody], "test": [true, checkSplitFoldReportOut], "train": [true, checkSplitFoldReportOut], "unlabelled_assets": [true, isInteger], "val": [true, checkSplitFoldReportOut], "warnings": [true, arrayOf(checkSplitWarningOut)] } as const);

export const checkSplitPreviewOut: Check<Schemas["SplitPreviewOut"]> =
  /*#__PURE__*/ object({ "annotation_count": [true, isInteger], "asset_count": [true, isInteger], "dataset_id": [true, isString], "evidence_revision": [true, isString], "project_id": [true, isString], "report": [true, checkSplitReportOut], "schema_version": [true, isInteger], "token": [true, either([isString, isNull] as const)], "token_reason": [true, either([isString, isNull] as const)], "unreviewed_asset_count": [true, isInteger] } as const);

export const checkAppliedParameters: Check<Schemas["AppliedParameters"]> =
  /*#__PURE__*/ object({ "tolerance": [true, isNumber] } as const);

export const checkSuggestParameter: Check<Schemas["SuggestParameter"]> =
  /*#__PURE__*/ openOneOf(["tolerance"] as const);

export const checkSuggestedRegion: Check<Schemas["SuggestedRegion"]> =
  /*#__PURE__*/ object({ "already_labeled": [false, either([isBoolean, isNull] as const)], "contour": [true, arrayOf(tuple([isNumber, isNumber] as const))], "geometry": [true, tagged("type", { "bbox": checkBboxGeometry, "classification_tag": checkClassificationGeometry, "cuboid_3d": checkCuboid3DGeometry, "keypoints": checkKeypointsGeometry, "mask": checkMaskGeometry, "obb": checkObbGeometry, "polygon": checkPolygonGeometry, "polyline": checkPolylineGeometry, "polyline_3d": checkPolyline3DGeometry })] } as const);

export const checkSuggestionOut: Check<Schemas["SuggestionOut"]> =
  /*#__PURE__*/ object({ "applied": [true, checkAppliedParameters], "confidence": [true, isNumber], "model_ref": [true, isString], "parameters": [true, arrayOf(checkSuggestParameter)], "regions": [true, arrayOf(checkSuggestedRegion)] } as const);

export const checkSuspectFindingOut: Check<Schemas["SuspectFindingOut"]> =
  /*#__PURE__*/ object({ "annotation_id": [true, isString], "asset_id": [true, isString], "confidence": [true, either([isNumber, isNull] as const)], "iou": [true, isNumber], "kind": [true, isString], "label_class": [true, isString], "model": [true, either([isString, isNull] as const)], "reason": [true, isString], "related_class": [true, isString], "related_id": [true, isString], "score": [true, isNumber], "unit_id": [true, isString] } as const);

export const checkSuspicionThresholdsOut: Check<Schemas["SuspicionThresholdsOut"]> =
  /*#__PURE__*/ object({ "duplicate_iou": [true, isNumber], "geometry_iou": [true, isNumber], "match_iou": [true, isNumber], "min_confidence": [true, isNumber] } as const);

export const checkSuspectAnnotationReportOut: Check<Schemas["SuspectAnnotationReportOut"]> =
  /*#__PURE__*/ object({ "annotations": [true, isInteger], "class_count": [true, isInteger], "count": [true, isInteger], "duplicate_count": [true, isInteger], "findings": [true, arrayOf(checkSuspectFindingOut)], "flagged": [true, isInteger], "geometry_count": [true, isInteger], "limits": [true, checkQualityLimitsOut], "models": [true, arrayOf(isString)], "predictions": [true, isInteger], "subject_id": [true, isString], "thresholds": [true, checkSuspicionThresholdsOut], "truncated": [true, isBoolean], "unmeasured": [true, isInteger], "unreviewed": [true, isInteger], "version": [true, isInteger] } as const);

export const checkTrackObservationOut: Check<Schemas["TrackObservationOut"]> =
  /*#__PURE__*/ object({ "annotation_id": [true, isString], "asset_id": [true, isString], "occurrence_id": [true, isString], "position": [true, isInteger], "timestamp": [true, either([isNumber, isNull] as const)] } as const);

export const checkTrackOut: Check<Schemas["TrackOut"]> =
  /*#__PURE__*/ object({ "external_id": [true, either([isString, isNull] as const)], "geometry_kind": [false, either([checkGeometryType, isNull] as const)], "id": [true, isString], "label_class": [true, isString], "observations": [true, arrayOf(checkTrackObservationOut)], "source_id": [true, isString] } as const);

export const checkTrackPage: Check<Schemas["TrackPage"]> =
  /*#__PURE__*/ object({ "items": [true, arrayOf(checkTrackOut)], "total": [true, isInteger] } as const);

export const checkTrackProposalAcceptanceOut: Check<Schemas["TrackProposalAcceptanceOut"]> =
  /*#__PURE__*/ object({ "already_accepted": [true, isInteger], "annotations_written": [true, isInteger], "tracks": [true, arrayOf(checkTrackOut)] } as const);

export const checkTrackProposalFrameBody: Check<Schemas["TrackProposalFrameBody"]> =
  /*#__PURE__*/ object({ "annotation_id": [true, isString], "asset_id": [true, isString], "confidence": [true, isNumber], "content_hash": [true, isString], "geometry": [true, checkBboxBody], "label": [false, either([isString, isNull] as const)], "occurrence_id": [true, isString], "position": [true, isInteger] } as const);

export const checkTrackProposalBody: Check<Schemas["TrackProposalBody"]> =
  /*#__PURE__*/ object({ "frames": [true, arrayOf(checkTrackProposalFrameBody)], "id": [true, isString], "label_class": [true, isString] } as const);

export const checkAssociationParametersBody: Check<Schemas["AssociationParametersBody"]> =
  /*#__PURE__*/ object({ "iou_threshold": [true, isNumber], "max_gap": [true, isInteger], "minimum_track_length": [true, isInteger] } as const);

export const checkTrackProposalOriginBody: Check<Schemas["TrackProposalOriginBody"]> =
  /*#__PURE__*/ object({ "algorithm": [true, isString], "connection_id": [true, isString], "end": [true, isInteger], "job_id": [true, isString], "minimum_confidence": [true, isNumber], "mode": [true, isString], "model_id": [true, isString], "model_ref": [true, isString], "model_revision": [true, isString], "parameters": [true, checkAssociationParametersBody], "prompt": [true, isString], "runtime": [true, either([isString, isNull] as const)], "schema_version": [true, isInteger], "source_id": [true, isString], "start": [true, isInteger] } as const);

export const checkTrackProposalSetOut: Check<Schemas["TrackProposalSetOut"]> =
  /*#__PURE__*/ object({ "detections_discarded": [true, isInteger], "detections_out_of_bounds": [true, isInteger], "detections_unlinked": [true, isInteger], "frames_run": [true, isInteger], "origin": [true, checkTrackProposalOriginBody], "stopped_at": [true, either([isInteger, isNull] as const)], "stopped_progress": [true, either([checkAssetProgress, isNull] as const)], "tracks": [true, arrayOf(checkTrackProposalBody)] } as const);

export const checkTrackSplitOut: Check<Schemas["TrackSplitOut"]> =
  /*#__PURE__*/ object({ "created": [true, checkTrackOut], "kept": [true, checkTrackOut] } as const);

export const checkTrackStatusOut: Check<Schemas["TrackStatusOut"]> =
  /*#__PURE__*/ object({ "batch_id": [true, isString], "outside": [true, isInteger], "progress": [true, checkProgressCounts], "settled": [true, isBoolean], "track_id": [true, isString] } as const);

export const checkComparedScopeOut: Check<Schemas["ComparedScopeOut"]> =
  /*#__PURE__*/ object({ "id": [true, isString], "kind": [true, checkAnalyticsScopeKind] } as const);

export const checkVectorComparisonStatusOut: Check<Schemas["VectorComparisonStatusOut"]> =
  /*#__PURE__*/ object({ "compared": [true, isBoolean], "job": [true, either([checkBackgroundJobOut, isNull] as const)], "max_vectors": [true, isInteger], "missing": [true, isInteger], "model": [true, checkEmbeddingModelOut], "revision": [true, isString], "scope": [true, checkComparedScopeOut], "stale": [true, isInteger], "vectors": [true, isInteger] } as const);

export const checkVideoImportOut: Check<Schemas["VideoImportOut"]> =
  /*#__PURE__*/ object({ "batch_id": [true, either([isString, isNull] as const)], "expected_frame_count": [true, isInteger], "id": [true, isString], "project_id": [true, isString], "received_frame_count": [true, isInteger], "source_id": [true, isString], "started_at": [true, isString], "state": [true, checkVideoImportState], "updated_at": [true, isString] } as const);

export const checkExecutorVariableOut: Check<Schemas["ExecutorVariableOut"]> =
  /*#__PURE__*/ object({ "default": [true, either([isInteger, isNumber] as const)], "name": [true, isString], "value": [true, either([isInteger, isNumber, isNull] as const)] } as const);

export const checkExecutorStatusOut: Check<Schemas["ExecutorStatusOut"]> =
  /*#__PURE__*/ object({ "problem": [true, either([isString, isNull] as const)], "variables": [true, arrayOf(checkExecutorVariableOut)] } as const);

export const checkTrackingAuth: Check<Schemas["TrackingAuth"]> =
  /*#__PURE__*/ oneOf(["none", "basic", "token", "client_certificate"] as const);

export const checkTrackingServerOut: Check<Schemas["TrackingServerOut"]> =
  /*#__PURE__*/ object({ "host": [true, either([isString, isNull] as const)], "port": [true, either([isInteger, isNull] as const)], "scheme": [true, isString] } as const);

export const checkTrackingStatusOut: Check<Schemas["TrackingStatusOut"]> =
  /*#__PURE__*/ object({ "auth": [true, either([checkTrackingAuth, isNull] as const)], "ca_bundle_configured": [true, isBoolean], "client_certificate_configured": [true, isBoolean], "client_installed": [true, isBoolean], "enabled": [true, isBoolean], "experiment": [true, either([isString, isNull] as const)], "problem": [true, either([isString, isNull] as const)], "server": [true, either([checkTrackingServerOut, isNull] as const)] } as const);

export const checkWorkspaceSettingsOut: Check<Schemas["WorkspaceSettingsOut"]> =
  /*#__PURE__*/ object({ "executor": [true, checkExecutorStatusOut], "tracking": [true, checkTrackingStatusOut], "version": [true, isString] } as const);

// One alias per operation. `unwrap` takes these, never a schema check directly, so that
// `tests/scripts/checks_wiring.test.mjs` can pair every call with its own operationId.

export const checkAbandonPreLabelRun = checkJobOut;
export const checkAbortVideoImport = checkNoContent;
export const checkAcceptProposals = checkProposalAcceptanceOut;
export const checkAcceptSequenceProposals = checkProposalAcceptanceOut;
export const checkAcceptTrackProposals = checkTrackProposalAcceptanceOut;
export const checkAddAnnotations = checkAnnotationPage;
export const checkAddBatchAssets = checkBatchMembershipOut;
export const checkAppendVideoImportFrames = checkVideoImportOut;
export const checkApproveBatch = checkBatchOut;
export const checkAssessRecipe = checkRecipeAssessmentOut;
export const checkAssignJob = checkJobOut;
export const checkCancelBackgroundJob = checkBackgroundJobOut;
export const checkCheckConnectionIntegrity = checkBackgroundJobOut;
export const checkCheckExport = checkExportCompatibilityOut;
export const checkClearAssetCalibration = checkNoContent;
export const checkClearAssetDepth = checkNoContent;
export const checkClearSourceCalibration = checkNoContent;
export const checkCommitVideoImport = checkBatchOut;
export const checkCompareAnalytics = checkAnalyticsComparisonOut;
export const checkCompareSchemaVersions = checkSchemaDiffOut;
export const checkCompleteBatch = checkBatchOut;
export const checkCompleteJob = checkJobOut;
export const checkConfirmPreLabeled = checkPreLabelConfirmationOut;
export const checkCreateBatch = checkBatchOut;
export const checkCreateCorrectionBatch = checkBatchOut;
export const checkCreateCurationView = checkCurationViewStateOut;
export const checkCreateInferenceConnection = checkConnectionOut;
export const checkCreatePreprocessingRecipe = checkPreprocessingRecipeOut;
export const checkCreateProject = checkProjectOut;
export const checkCreateSchemaVersion = checkSchemaPublicationOut;
export const checkCreateSelectionCorrections = checkCreatedCorrectionsOut;
export const checkCreateTrack = checkTrackOut;
export const checkDatasetAnalyticsRefresh = checkAnalyticsRefreshStatusOut;
export const checkDatasetEmbeddingEvidence = checkEmbeddingEvidenceOut;
export const checkDatasetImageMeasurements = checkImageMeasurementStatusOut;
export const checkDatasetImageSignals = checkImageSignalReportOut;
export const checkDatasetOutliers = checkEmbeddingOutlierReportOut;
export const checkDatasetProjection = checkEmbeddingProjectionReportOut;
export const checkDatasetQuality = checkQualityReportOut;
export const checkDatasetRepresentativeness = checkEmbeddingRepresentativenessReportOut;
export const checkDatasetReviewQueue = checkReviewQueueOut;
export const checkDatasetStats = checkDatasetStatsOut;
export const checkDatasetSubset = checkEmbeddingSubsetReportOut;
export const checkDatasetSuspectAnnotations = checkSuspectAnnotationReportOut;
export const checkDeleteAnnotations = checkNoContent;
export const checkDeleteBatch = checkNoContent;
export const checkDeleteCurationView = checkNoContent;
export const checkDeleteInferenceConnection = checkNoContent;
export const checkDeletePreprocessingRecipe = checkNoContent;
export const checkDeleteProject = checkNoContent;
export const checkDeleteTrack = checkNoContent;
export const checkDetectInstances = checkDetectionOut;
export const checkDiscardSchemaDraft = checkNoContent;
export const checkDownloadConnectionWeights = checkBackgroundJobOut;
export const checkEmbedAssets = checkEmbeddingRunOut;
export const checkEmbedConfirmedRegions = checkEmbeddingRunOut;
export const checkEstimateAssetDepth = checkDepthAttachmentOut;
export const checkExportRelease = checkBackgroundJobOut;
export const checkFindNearDuplicates = checkNearDuplicatesOut;
export const checkFinishBatch = checkBatchFinishedOut;
export const checkFormatMatrix = checkFormatMatrixOut;
export const checkFreezeCurationView = checkCurationViewStateOut;
export const checkGetActiveSchema = checkSchemaVersionOut;
export const checkGetAsset = checkAssetOut;
export const checkGetAssetCalibration = checkAssetCalibrationOut;
export const checkGetAssetContent = checkBlob;
export const checkGetAssetDepth = checkAssetDepthOut;
export const checkGetAssetDepthData = checkBlob;
export const checkGetAssetPoints = checkBlob;
export const checkGetAssetThumbnail = checkBlob;
export const checkGetBackgroundJob = checkBackgroundJobOut;
export const checkGetBackgroundJobArtifact = checkBlob;
export const checkGetBatch = checkBatchOut;
export const checkGetBatchDeletion = checkBatchDeletionOut;
export const checkGetBatchProfile = checkIngestBatchProfileOut;
export const checkGetCurationView = checkCurationViewDetailOut;
export const checkGetDataset = checkDatasetOut;
export const checkGetHome = checkHomeOut;
export const checkGetInferenceConnection = checkConnectionOut;
export const checkGetIngestJob = checkIngestJobOut;
export const checkGetIngestProfile = checkIngestAttemptProfileOut;
export const checkGetJob = checkJobOut;
export const checkGetJobProgress = checkProgressCounts;
export const checkGetPreprocessingRecipe = checkPreprocessingRecipeOut;
export const checkGetProject = checkProjectOut;
export const checkGetProjectDataset = checkDatasetOut;
export const checkGetProjectProgress = checkProgressCounts;
export const checkGetProjectStats = checkProjectStatsOut;
export const checkGetRelease = checkReleaseOut;
export const checkGetReleaseAssignment = checkSplitAssignmentOut;
export const checkGetReleaseManifest = checkBlob;
export const checkGetReleaseQuality = checkQualityReportOut;
export const checkGetReleaseSplitReport = checkSplitReportOut;
export const checkGetSchemaDraft = checkSchemaDraftOut;
export const checkGetSchemaVersion = checkSchemaVersionOut;
export const checkGetSelectionCorrectionPlan = checkCorrectionPlanOut;
export const checkGetSequenceRun = checkSequenceRunOut;
export const checkGetSource = checkSourceOut;
export const checkGetSourceCalibration = checkSourceCalibrationOut;
export const checkGetTrack = checkTrackOut;
export const checkGetTrackProposals = checkTrackProposalSetOut;
export const checkGetTrackStatus = checkTrackStatusOut;
export const checkGetVectorComparison = checkVectorComparisonStatusOut;
export const checkGetVideoImport = checkVideoImportOut;
export const checkGetWorkspaceSettings = checkWorkspaceSettingsOut;
export const checkHealth: Check<operations["health"]["responses"][200]["content"]["application/json"]> =
  /*#__PURE__*/ mapOf(isString);
export const checkInferenceDownloadSize = checkDownloadSizeOut;
export const checkLaunchAnalyticsRefresh = checkBackgroundJobOut;
export const checkLaunchImageMeasurement = checkBackgroundJobOut;
export const checkLaunchThumbnailBackfill = checkBackgroundJobOut;
export const checkLaunchVectorComparison = checkBackgroundJobOut;
export const checkListAnalyticsMetrics = checkAnalyticsMetricPage;
export const checkListAssetAnnotations = checkAnnotationPage;
export const checkListAssetBatches = checkBatchPage;
export const checkListAssetEmbeddings = checkEmbeddingListOut;
export const checkListAssetOccurrences = checkFrameOccurrencePage;
export const checkListAugmentationOperations = checkAugmentOperationPage;
export const checkListBackgroundJobs = checkBackgroundJobPage;
export const checkListBatchAssets = checkBatchAssetPage;
export const checkListBatchJobs = checkJobPage;
export const checkListBatches = checkBatchPage;
export const checkListBlockingAssets = checkBlockingAssetPage;
export const checkListCurationViews = checkCurationViewPage;
export const checkListDatasetAssetAnnotations = checkAnnotationPage;
export const checkListDatasetAssets = checkDatasetAssetPage;
export const checkListDatasetChanges = checkDatasetChangePage;
export const checkListExportTargets = checkExportTargetPage;
export const checkListFormats = checkFormatPage;
export const checkListFrameOccurrences = checkFrameOccurrencePage;
export const checkListGeometries = checkGeometryPage;
export const checkListInferenceConnections = checkConnectionPage;
export const checkListIngestInputs = checkIngestInputPageOut;
export const checkListIngestJobs = checkIngestJobPage;
export const checkListPreprocessingRecipes = checkPreprocessingRecipePage;
export const checkListProjectAssets = checkAssetPage;
export const checkListProjects = checkProjectPage;
export const checkListProviders = checkProviderPage;
export const checkListRecipePresets = checkRecipePresetPage;
export const checkListReleases = checkReleasePage;
export const checkListSchemaVersions = checkSchemaVersionPage;
export const checkListSelectionOccurrences = checkOccurrenceRefPage;
export const checkListSources = checkSourcePage;
export const checkListSplitPreviewMembers = checkSplitPreviewMemberPage;
export const checkListTracks = checkTrackPage;
export const checkMergeTracks = checkTrackOut;
export const checkNextPendingAssets = checkAssetPage;
export const checkObserveTrack = checkTrackOut;
export const checkPreLabelBatch = checkPreLabelFanOutOut;
export const checkPreLabelJob = checkBackgroundJobOut;
export const checkPreLabelPlan = checkPreLabelPlanOut;
export const checkPreLabelProjectBatches = checkPreLabelFanOutOut;
export const checkPreviewPreprocessing = checkPreprocessingPreviewOut;
export const checkPreviewReleaseSplit = checkSplitPreviewOut;
export const checkPreviewSchemaChange = checkSchemaChangePreviewOut;
export const checkPromoteBatch = checkAssetPage;
export const checkProposeAnnotations = checkProposalSetOut;
export const checkProposeSequenceJob = checkBackgroundJobOut;
export const checkProposeTracksJob = checkBackgroundJobOut;
export const checkPublishRelease = checkReleaseOut;
export const checkPublishSchemaDraft = checkSchemaPublicationOut;
export const checkQueryDatasetAnalytics = checkAnalyticsResultOut;
export const checkQueryReleaseAnalytics = checkAnalyticsResultOut;
export const checkRefreshSequenceProposals = checkBackgroundJobOut;
export const checkRegisterImageSource = checkSourceOut;
export const checkRegisterPointCloudSource = checkSourceOut;
export const checkRemoveBatchAssets = checkBatchMembershipOut;
export const checkRemoveDatasetAsset = checkNoContent;
export const checkRenameBatch = checkBatchOut;
export const checkRepinBatch = checkBatchOut;
export const checkResumeIngest = checkIngestJobOut;
export const checkReviewSequenceProposals = checkSequenceReviewOut;
export const checkReviseCurationView = checkCurationViewStateOut;
export const checkRunCurationView = checkCurationViewStateOut;
export const checkSaveSchemaDraft = checkSchemaDraftOut;
export const checkSearchSimilar = checkSimilaritySearchOut;
export const checkSetAssetCalibration = checkAssetCalibrationOut;
export const checkSetAssetDepth = checkDepthAttachmentOut;
export const checkSetAssetProgress = checkAssetProgressOut;
export const checkSetCurationItemStatus = checkCurationItemOut;
export const checkSetSourceCalibration = checkSourceCalibrationOut;
export const checkSetTrackClass = checkTrackOut;
export const checkSplitTrack = checkTrackSplitOut;
export const checkStartBatch = checkBatchOut;
export const checkStartIngest = checkIngestJobOut;
export const checkStartJob = checkJobOut;
export const checkStartTrack = checkTrackOut;
export const checkStartVideoImport = checkVideoImportOut;
export const checkStartVideoIngest = checkBackgroundJobOut;
export const checkSuggestRegion = checkSuggestionOut;
export const checkTestConnectionEndpoint = checkConnectionOut;
export const checkUnobserveTrack = checkNoContent;
export const checkUnobserveTrackMany = checkTrackOut;
export const checkUpdateAnnotations = checkAnnotationPage;
export const checkUpdateInferenceConnection = checkConnectionOut;
export const checkUpdatePreprocessingRecipe = checkPreprocessingRecipeOut;
export const checkUpdateProject = checkProjectOut;
export const checkValidateInferencePipeline = checkPipelineValidationOut;
export const checkVerifyRelease = checkReleaseVerificationOut;
