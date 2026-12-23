export const METRIC_TRIGGER = "analytics-metric";

/** The measure's own select: always there, whatever the answer is. */
export function metricTrigger(): HTMLElement | null {
  return document.getElementById(METRIC_TRIGGER);
}
