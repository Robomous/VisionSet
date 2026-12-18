/**
 * The React adapter's surface.
 *
 * `AnnotatorCanvas` and the two hooks are what a host needs. The layers and the
 * shapes are exported too, because the benchmark and the showcase both compose
 * the stage themselves, and a renderer whose pieces are private is one nobody can
 * measure.
 */

export {
  AnnotatorCanvas,
  type AnnotatorCanvasProps,
  type MaskBrushSettings,
  type MaskCanvasLayer,
  type PoseCanvasLayer,
  type PoseSelection,
  type MenuPoint,
  type AnnotatorView,
} from "./AnnotatorCanvas";
export type { DecodedAssetImage, RgbPixels } from "./decodedAssetImage";
export {
  useAnnotatorSnapshot,
  useAnnotatorStore,
  usePendingIndicator,
  type PendingIndicatorState,
} from "./hooks";
export {
  ESCALATE_MS,
  MIN_VISIBLE_MS,
  pendingIndicator,
  type PendingIndicator,
  type PendingPhase,
} from "./pending";
export { AnnotationLayer, type AnnotationLayerProps } from "./AnnotationLayer";
export { Overlay3DLayer, type Overlay3DLayerProps } from "./Overlay3DLayer";
export { DepthLayer, type DepthLayerInput, type DepthLayerProps } from "./DepthLayer";
export { KEYPOINT_PX, KeypointLayer, type KeypointLayerProps } from "./KeypointLayer";
export { PoseLayer, type PoseLayerProps } from "./PoseLayer";
export { TransientLayer, type TransientLayerProps } from "./TransientLayer";
export { MaskBrushCursor, MaskLayer, SELECTED_MASK_BOOST, type MaskLayerHandle, type MaskLayerProps } from "./MaskLayer";
export { ShapeTags, type ShapeTagsProps } from "./ShapeTags";
export {
  SUGGESTION_TAG_PX,
  TAG_PX,
  TAG_RISE_PX,
  chipAt,
  chipRect,
  placedTags,
  shapeTagRects,
  tagPlan,
  type PlacedTag,
  type ShapeTagInput,
  type TagFacts,
  type TagPlan,
} from "./tagFacts";
export {
  DOT_X_PX,
  LEADER_PX,
  layoutTags,
  layoutZoom,
  leaderRect,
  tagRect,
  type ScreenRect,
  type TagPlacement,
  type TagRequest,
  type TagSide,
} from "./tagLayout";
export {
  AnnotationShape,
  BboxShape,
  FILL_OPACITY,
  GRIP_STROKE_PX,
  Grips,
  HANDLE_PX,
  HOT_FILL_OPACITY,
  HOT_STROKE_PX,
  LABEL_PX,
  OCCLUDED_DASH_PX,
  ObbShape,
  PolygonShape,
  PolylineShape,
  SELECTED_FILL_OPACITY,
  SELECTED_HALO_PX,
  SELECTED_STROKE_PX,
  STROKE_PX,
  VERTEX_PX,
  Vertices,
  occludedDash,
} from "./Shapes";
export {
  DARK_INK,
  FOCUSED_SUGGESTION_FILL_OPACITY,
  SUGGESTION_DASH_PX,
  SUGGESTION_FILL_OPACITY,
  UNCHOSEN_SUGGESTION_DASH_PX,
  UNCHOSEN_SUGGESTION_MARK,
  UNCHOSEN_SUGGESTION_OPACITY,
  WEAK_SUGGESTION_DASH_PX,
  WEAK_SUGGESTION_OPACITY,
  WHITE_INK,
  classColor,
  confidenceLabel,
  confidencePercent,
  confidenceTier,
  dashAt,
  inkOn,
  objectNumbers,
  type ConfidenceTier,
  editedId,
  paintAnnotation,
  paintDocument,
  paintHighlightedVertex,
  paintPreviews,
  paintSuggestions,
  pendingPolygon,
  polylineRuns,
  rubberBand,
  screenPx,
  type PaintedAnnotation,
  type PaintedSuggestion,
  type PaintedVertex,
  type PreviewShape,
  type PendingPolygon,
  type PolylineRun,
} from "./paint";
export {
  digitFromCode,
  isComposing,
  isTextEntry,
  type CompositionProbe,
  type TextEntryProbe,
} from "./keyboard";
export {
  PointCloudCanvas,
  type PointCloudCanvasProps,
  type PointCloudLabel,
  type PointCloudStatus,
  type PointCloudView,
  type ScanPointerEvent,
  type ScanPressModifiers,
  type ScanView,
} from "./PointCloudCanvas";
export { cssColorToRgb, resolveCssColor } from "./pointCloudGl";
export { useScanEditor, type ScanEditor, type ScanEditorOptions } from "./useScanEditor";
export { ScanTags, type ScanTagLabel, type ScanTagsHandle, type ScanTagsProps } from "./ScanTags";
export { scanGripRects, scanTagRequest, scanTagRequests, type ScanTagView } from "./scanTagFacts";
