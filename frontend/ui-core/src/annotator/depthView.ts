export interface DepthView {
  readonly shown: boolean;
  /** In `[0, 1]`. */
  readonly opacity: number;
}

export const DEFAULT_DEPTH_VIEW: DepthView = { shown: false, opacity: 0.7 };

/** The mapping the legend names: linear between the descriptor's ends, nothing clipped. */
export const DEPTH_MAPPING_LABEL = "Linear · full range of valid pixels";
