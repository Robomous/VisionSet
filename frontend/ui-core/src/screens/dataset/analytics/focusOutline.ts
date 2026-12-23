/** The one focus mark of what Analytics draws itself: the ring token does not reach 3:1 on either theme's background. */
export const FOCUS_OUTLINE = "outline-foreground not-focus-visible:outline-none focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-dashed";

/** Beside `FOCUS_OUTLINE` on what is selected: it keeps the outline clear of the selection's own ring. */
export const PAST_THE_RING = "focus-visible:outline-offset-5";
