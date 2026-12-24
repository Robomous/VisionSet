/** Copy one value in full; the icon becomes a check for a moment, and a screen reader hears it. */

import { Check, Copy } from "lucide-react";
import { useEffect, useRef, useState, type JSX } from "react";

import { Button, Tooltip, TooltipContent, TooltipTrigger, cn } from "@robomous/ui-core";

export function CopyButton({
  text,
  label,
  copiedWords,
  testId,
}: {
  readonly text: string;
  /** The accessible name and the tooltip: *Copy hash*. */
  readonly label: string;
  /** What a screen reader hears once it is done: *Hash copied*. */
  readonly copiedWords: string;
  readonly testId: string;
}): JSX.Element {
  const [copied, setCopied] = useState(false);
  const timer = useRef<number | undefined>(undefined);
  useEffect(() => () => window.clearTimeout(timer.current), []);
  function copy(): void {
    navigator.clipboard.writeText(text).then(
      () => {
        setCopied(true);
        window.clearTimeout(timer.current);
        timer.current = window.setTimeout(() => setCopied(false), 1600);
      },
      () => undefined,
    );
  }
  return (
    <>
      <Tooltip>
        <TooltipTrigger asChild>
          <Button
            type="button"
            variant="ghost"
            size="icon-sm"
            aria-label={label}
            data-testid={testId}
            onClick={copy}
            className="-my-1 shrink-0 text-muted-foreground hover:text-foreground active:scale-[0.97]"
          >
            {/* Both icons stay mounted and cross-fade, so the swap has an exit too. */}
            <span className="relative grid size-3.5 place-items-center" aria-hidden="true">
              <Copy
                className={cn("col-start-1 row-start-1 size-3.5 transition-[opacity,scale] duration-150 ease-out motion-reduce:transition-opacity", copied ? "opacity-0 motion-safe:scale-75" : "opacity-100")}
                strokeWidth={1.75}
              />
              <Check
                className={cn("col-start-1 row-start-1 size-3.5 text-success transition-[opacity,scale] duration-150 ease-out motion-reduce:transition-opacity", copied ? "opacity-100" : "opacity-0 motion-safe:scale-75")}
                strokeWidth={2}
              />
            </span>
          </Button>
        </TooltipTrigger>
        <TooltipContent side="top">{copied ? "Copied" : label}</TooltipContent>
      </Tooltip>
      <span role="status" className="sr-only">
        {copied ? copiedWords : ""}
      </span>
    </>
  );
}
