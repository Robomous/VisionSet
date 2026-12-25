import type { JSX } from "react";

import { formatCount } from "../../lib/format";

/** A count, or a dash while it is not known: unknown never reads as 0. */
export function Count({ value }: { readonly value: number | undefined }): JSX.Element {
  if (value !== undefined) return <>{formatCount(value)}</>;
  return (
    <>
      <span aria-hidden="true">—</span>
      <span className="sr-only">Unknown number of</span>
    </>
  );
}
