import { Aperture, Blend, Box, CloudFog, Contrast, Crop, ZoomIn, Eclipse, Focus, FlipHorizontal2, FlipVertical2, Grid2x2, Grip, ImageDown, MoveDiagonal, Palette, Proportions, Rainbow, RotateCcw, RotateCw, Scaling, ScanEye, ScanSearch, Shrink, SquareDashed, SunDim, Waves, Wind, type LucideIcon } from "lucide-react";

import type { AugmentOp } from "../../recipeDraft";

export const ICONS: Partial<Record<AugmentOp, LucideIcon>> = {
  hflip: FlipHorizontal2,
  brightness_contrast: Contrast,
  rot90: RotateCw,
  vflip: FlipVertical2,
  rotate: RotateCcw,
  hue_saturation: Palette,
  gamma: SunDim,
  grayscale: Eclipse,
  channel_shift: Blend,
  autocontrast: Aperture,
  gaussian_blur: ScanEye,
  motion_blur: Wind,
  noise: Grip,
  jpeg: ImageDown,
  downscale: Shrink,
  coarse_dropout: SquareDashed,
  shadow: Waves,
  vignette: Focus,
  translate: MoveDiagonal,
  zoom: ZoomIn,
  shear: Proportions,
  random_crop: Crop,
  random_resized_crop: Scaling,
  object_safe_crop: ScanSearch,
  mosaic: Grid2x2,
  fog: CloudFog,
  perspective: Box,
  chromatic_aberration: Rainbow,
};
