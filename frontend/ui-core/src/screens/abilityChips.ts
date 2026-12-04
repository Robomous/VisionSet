/** The "What it does" column's room for labels: its 18rem less the cell's 12px insets. */
const ABILITY_ROOM = 264;
const CHIP_GAP = 6;
const MORE_WIDTH = 30;

/**
 * A quiet label's width, over-estimated so a label counted as fitting is never
 * clipped: 10px medium type at no more than 5.4px a character, plus its padding
 * and border.
 */
function chipWidth(label: string): number {
  return Math.ceil(label.length * 5.4) + 18;
}

/** How many labels the column shows before "+N" takes the rest; at least one. */
export function abilitiesShown(labels: readonly string[], room = ABILITY_ROOM): number {
  const widths = labels.map(chipWidth);
  const all = widths.reduce((sum, width) => sum + width, 0) + CHIP_GAP * Math.max(0, widths.length - 1);
  if (all <= room) return labels.length;
  let used = MORE_WIDTH;
  let shown = 0;
  for (const width of widths) {
    if (used + CHIP_GAP + width > room) break;
    used += CHIP_GAP + width;
    shown += 1;
  }
  return Math.max(1, shown);
}
