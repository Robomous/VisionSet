/**
 * The question asked before images first leave through an `http` connection.
 *
 * `through` sends at once where nothing has to be asked, and otherwise holds the ask while
 * the dialog names each connection and its host. The held ask is sent once, on agreement,
 * and is dropped if what it was about (`subject`, or the connection itself) has moved.
 */
import { useRef, useState, type JSX } from "react";

import { Button, Dialog, DialogContent, DialogDescription, DialogFooter, DialogTitle } from "@robomous/ui-core";

import {
  clearanceOf,
  endpointHost,
  rememberConsent,
  type ClearedConnectionId,
  type SendingConnection,
} from "../data/remoteSend";
import { focusQuietly } from "../patterns/iconFocus";

/** What the ask would send, for the dialog's words. */
export type RemotePayload = "image" | "frames";

/** One cleared id per connection given, in the same order. */
type Cleared<C extends readonly SendingConnection[]> = { readonly [K in keyof C]: ClearedConnectionId };

interface Held {
  readonly connections: readonly SendingConnection[];
  readonly asked: readonly SendingConnection[];
  readonly payload: RemotePayload;
  readonly subject: readonly unknown[];
  readonly send: (cleared: readonly ClearedConnectionId[]) => void;
}

export interface RemoteConsent {
  readonly through: <const C extends readonly SendingConnection[]>(
    connections: C,
    payload: RemotePayload,
    send: (cleared: Cleared<C>) => void,
  ) => void;
  /** Render it where the hook is used. */
  readonly dialog: JSX.Element;
}

function sameEndpoint(asked: SendingConnection, now: readonly SendingConnection[] | undefined): boolean {
  const live = now?.find((one) => one.id === asked.id);
  return live !== undefined && live.connection_type === asked.connection_type && live.endpoint_url === asked.endpoint_url;
}

function allCleared(connections: readonly SendingConnection[]): readonly ClearedConnectionId[] | null {
  const cleared = connections.map(clearanceOf);
  return cleared.every((one) => one !== null) ? cleared : null;
}

export function useRemoteConsent({
  connections: live,
  subject,
  onReturnFocus,
}: {
  /** The connections as they are now, so an endpoint edited meanwhile is noticed. */
  readonly connections: readonly SendingConnection[] | undefined;
  /** What an ask is about; same length every render. An ask held under another subject is dropped. */
  readonly subject: readonly unknown[];
  /** Where the focus goes when nothing held it before the question. */
  readonly onReturnFocus?: () => void;
}): RemoteConsent {
  const [held, setHeld] = useState<Held | null>(null);
  const answered = useRef<Held | null>(null);
  const current =
    held !== null &&
    held.subject.every((one, at) => Object.is(one, subject[at])) &&
    held.connections.every((one) => sameEndpoint(one, live))
      ? held
      : null;
  if (held !== null && current === null) setHeld(null);

  function through<const C extends readonly SendingConnection[]>(
    connections: C,
    payload: RemotePayload,
    send: (cleared: Cleared<C>) => void,
  ): void {
    const run = send as (cleared: readonly ClearedConnectionId[]) => void;
    const cleared = allCleared(connections);
    if (cleared !== null) {
      run(cleared);
      return;
    }
    const asked = connections.filter((one) => clearanceOf(one) === null);
    setHeld({ connections, asked, payload, subject, send: run });
  }

  function agree(): void {
    if (current === null || answered.current === current) return;
    answered.current = current;
    current.asked.forEach(rememberConsent);
    setHeld(null);
    const cleared = allCleared(current.connections);
    if (cleared !== null) current.send(cleared);
  }

  return {
    through,
    dialog: (
      <ConsentDialog
        held={current}
        onAgree={agree}
        onDecline={() => setHeld(null)}
        {...(onReturnFocus === undefined ? {} : { onReturnFocus })}
      />
    ),
  };
}

const TITLE: Readonly<Record<RemotePayload, string>> = {
  image: "Send this image to a remote model?",
  frames: "Send these frames to a remote model?",
};

const SENT: Readonly<Record<RemotePayload, string>> = {
  image: "The VisionSet server will send this image and your prompt to:",
  frames: "The VisionSet server will send every frame in the range and your prompt to:",
};

function ConsentDialog({
  held,
  onAgree,
  onDecline,
  onReturnFocus,
}: {
  readonly held: Held | null;
  readonly onAgree: () => void;
  readonly onDecline: () => void;
  readonly onReturnFocus?: () => void;
}): JSX.Element {
  const opener = useRef<HTMLElement | null>(null);
  // The question last shown keeps its words while the dialog leaves.
  const [last, setLast] = useState(held);
  if (held !== null && held !== last) setLast(held);
  const shown = held ?? last;
  return (
    <Dialog open={held !== null} onOpenChange={(next) => !next && onDecline()}>
      {shown !== null && (
        <DialogContent
          role="alertdialog"
          showCloseButton={false}
          data-testid="remote-consent"
          // A portal's events still reach its React ancestors, and Escape there closes the panel or drops a session.
          onKeyDown={(event) => event.stopPropagation()}
          onOpenAutoFocus={() => {
            const from = document.activeElement;
            opener.current = from instanceof HTMLElement && from !== document.body ? from : null;
          }}
          onCloseAutoFocus={(event) => {
            const back = opener.current;
            opener.current = null;
            event.preventDefault();
            if (back !== null && back.isConnected) focusQuietly(back);
            else onReturnFocus?.();
          }}
        >
          <DialogTitle>{TITLE[shown.payload]}</DialogTitle>
          <DialogDescription asChild>
            <div className="flex flex-col gap-2">
              <p>{SENT[shown.payload]}</p>
              <ul className="flex flex-col gap-1">
                {shown.asked.map((one) => (
                  <li key={one.id} className="break-words text-foreground" data-testid={`remote-consent-${one.id}`}>
                    <span className="font-medium">{one.name}</span>, at{" "}
                    {endpointHost(one.endpoint_url) ?? "an address that cannot be read"}
                  </li>
                ))}
              </ul>
              <p>This browser remembers a yes, and asks again if the address changes.</p>
            </div>
          </DialogDescription>
          <DialogFooter>
            <Button variant="outline" data-testid="remote-consent-decline" onClick={onDecline}>
              Don’t send
            </Button>
            <Button data-testid="remote-consent-agree" onClick={onAgree}>
              Send
            </Button>
          </DialogFooter>
        </DialogContent>
      )}
    </Dialog>
  );
}
