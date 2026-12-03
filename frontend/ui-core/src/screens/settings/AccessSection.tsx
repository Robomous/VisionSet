/**
 * Settings → Access: which credential this browser is using, and the two things
 * a person can do about it — connect with a different token, or (on a token)
 * sign out.
 *
 * The credential is the host's: `ui-core` neither holds it nor knows how it is
 * checked. The host says which one is in use (`credential`) and hands over
 * `adoptToken`, which verifies a pasted token *before* adopting it and answers
 * `null` once it is the credential in use, or the sentence to show when it is
 * not. Nothing here reads, stores or logs the secret: it lives in the field
 * while it is typed, goes to `adoptToken`, and is dropped from state the moment
 * it is answered. It is never shown back.
 *
 * A browser session has no "Sign out" here: it is a cookie the server set on the
 * page it served, and a page cannot delete a cookie it cannot read. The host
 * leaves `onSignOut` out for it, and the row simply is not offered.
 */

import { Button, FieldDescription, FieldError, Input, Label } from "@robomous/ui-core";
import { Key, LockKeyhole, LogOut } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent, type JSX } from "react";

import { Code, FieldRow, ROW_PRESS } from "./SettingsSheet";

/** What the host offers Settings about the credential this browser uses. */
export interface SettingsAccess {
  /** Which credential is in use: the server's browser session, or a pasted token. */
  readonly credential: "session" | "token";
  /**
   * Verify a pasted token and, only if the server accepts it, make it the credential in use.
   * Answers `null` when it was adopted, or the sentence to show when it was not. Never rejects.
   */
  readonly adoptToken: (token: string) => Promise<string | null>;
  /** Forget the token. Absent where signing out is not something this credential can do. */
  readonly onSignOut?: () => void;
}

const FIELD_ID = "settings-access-token";

export function Access({ access }: { readonly access: SettingsAccess }): JSX.Element {
  const isToken = access.credential === "token";
  return (
    <>
      <FieldRow
        icon={LockKeyhole}
        label="Credential"
        testId="settings-access-credential"
        hint={isToken ? "Pasted in this tab. Its secret is never shown." : "Signed in by this server."}
        action={
          access.onSignOut === undefined ? undefined : (
            <Button variant="outline" size="sm" className={ROW_PRESS} data-testid="settings-access-sign-out" onClick={access.onSignOut}>
              <LogOut aria-hidden="true" strokeWidth={1.5} />
              Sign out
            </Button>
          )
        }
      >
        <span data-testid="settings-access-kind">{isToken ? "Token" : "Browser session"}</span>
      </FieldRow>
      <DifferentToken adoptToken={access.adoptToken} />
    </>
  );
}

function DifferentToken({ adoptToken }: { readonly adoptToken: SettingsAccess["adoptToken"] }): JSX.Element {
  const [open, setOpen] = useState(false);
  const [value, setValue] = useState("");
  const [failure, setFailure] = useState<string | null>(null);
  const [checking, setChecking] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);

  // Opening the form puts the cursor in it; closing it returns to the button that opened it.
  const wasOpen = useRef(false);
  useEffect(() => {
    if (open) input.current?.focus();
    else if (wasOpen.current) trigger.current?.focus();
    wasOpen.current = open;
  }, [open]);

  function close(): void {
    setOpen(false);
    setValue("");
    setFailure(null);
  }

  async function submit(event: FormEvent): Promise<void> {
    event.preventDefault();
    const candidate = value.trim();
    if (candidate === "" || checking) return;
    setChecking(true);
    setFailure(null);
    const refusal = await adoptToken(candidate);
    setChecking(false);
    if (refusal === null) {
      // Adopted: the secret leaves this component's state at once.
      close();
    } else {
      setFailure(refusal);
    }
  }

  return (
    <>
      <FieldRow
        icon={Key}
        label="Token"
        testId="settings-access-different"
        action={
          <Button
            ref={trigger}
            variant="outline"
            size="sm"
            className={ROW_PRESS}
            data-testid="settings-access-different-button"
            aria-expanded={open}
            aria-controls="settings-access-form"
            onClick={() => (open ? input.current?.focus() : setOpen(true))}
          >
            Use a different token
          </Button>
        }
      >
        <span className="text-muted-foreground">Connect this browser to a workspace with an API token.</span>
      </FieldRow>
      {open && (
        <form
          id="settings-access-form"
          data-testid="settings-access-form"
          className="flex max-w-md flex-col gap-3 border-b border-border/60 py-3 last:border-b-0"
          onSubmit={(event) => void submit(event)}
          onKeyDown={(event) => {
            if (event.key === "Escape" && !checking) close();
          }}
        >
          <div className="flex flex-col gap-1.5">
            <Label htmlFor={FIELD_ID}>API token</Label>
            <Input
              ref={input}
              id={FIELD_ID}
              data-testid="settings-access-token-input"
              type="password"
              autoComplete="off"
              spellCheck={false}
              value={value}
              onChange={(event) => setValue(event.target.value)}
              placeholder="paste the secret printed by visionset token create"
            />
            <FieldDescription>
              Mint one with <Code className="text-xs">visionset token create --name &lt;name&gt;</Code>. It is shown exactly once. Kept for this
              browser tab only.
            </FieldDescription>
            {failure !== null && <FieldError data-testid="settings-access-token-error">{failure}</FieldError>}
          </div>
          <div className="flex items-center gap-2">
            <Button type="submit" size="sm" data-testid="settings-access-token-submit" disabled={checking || value.trim() === ""}>
              {checking ? "Checking…" : "Connect"}
            </Button>
            <Button type="button" variant="ghost" size="sm" data-testid="settings-access-token-cancel" disabled={checking} onClick={close}>
              Cancel
            </Button>
          </div>
        </form>
      )}
    </>
  );
}
