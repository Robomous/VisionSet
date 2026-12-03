/**
 * The front door — which, on your own machine, you never see.
 *
 * There is no account and no password. There are two credentials, and the gate's
 * whole job is to notice which one applies before showing anybody a form.
 *
 * **A browser session.** The server signs in the page it served itself, over an
 * `HttpOnly` cookie. Opening `visionset server` on the machine it runs on
 * reaches the product with nothing typed and nothing copied, because asking
 * somebody to paste a credential to read their own files off their own disk is
 * ceremony with no threat model behind it. This component is what asks — once, on
 * mount, through `ensureAccess` — and until the answer arrives it renders nothing,
 * which is the difference between a gate and a flash of a login form. Asking from
 * here rather than from the provider is also what keeps the two ungated routes
 * from making a request they have no server for.
 *
 * **A token**, minted out of band with `visionset token create --name <name>`,
 * which prints the secret exactly once, and presented as `Authorization: Bearer`
 * like any other client. It is what a third-party program uses, and it is what a
 * browser uses when the server will not sign it in by itself — a LAN client of a
 * `--host 0.0.0.0` server, or a deployment that has turned sessions off. The form
 * below is for that case, and only for it.
 *
 * ## First entry only
 *
 * The form is what a browser holding **no credential** sees, and nothing else
 * leads here. Once a credential is held — a session or a token — managing it is
 * Settings → Access: *Use a different token* and, on a token, *Sign out*, which
 * forgets the token and returns the browser to this form. The rail carries no
 * such control.
 *
 * ## The token is verified before it is adopted
 *
 * Exactly as Settings → Access does it, because both ask `useTokenCheck`: one
 * request with a throwaway client, `signIn` only on a 200, and one sentence for
 * every refusal. The reasons are written there, once.
 */

import { Key } from "lucide-react";
import { useEffect, useState, type FormEvent, type JSX, type ReactNode } from "react";

import { Button, Card, CardContent, CardDescription, CardHeader, CardTitle, Input, Label, FieldDescription, FieldError } from "@robomous/ui-core";
import { useOssSession } from "../data/OssSession";
import { BrandLogo } from "./Brand";
import { useTokenCheck } from "./useTokenCheck";

export interface TokenGateProps {
  /** Rendered once a credential is held. */
  readonly children: ReactNode;
}

/**
 * Show `children` once a credential is held, and the form when none is.
 *
 * A 401 anywhere in the app clears the session (`OssSession`), so this component
 * is also the "your token was revoked while you were working" screen — without
 * knowing anything about that, which is the point of handling the 401 in one
 * place.
 *
 * `checking` renders **nothing**, deliberately. It lasts one request against a
 * server on the same machine, and a spinner that appears and vanishes inside a
 * frame is worse than a frame of nothing — while showing the *form* during it
 * would put a login screen in front of the one user who never has to see one.
 */
export function TokenGate({ children }: TokenGateProps): JSX.Element {
  const { access, ensureAccess } = useOssSession();
  // Asked from here rather than on the provider's mount, so that the two routes
  // deliberately outside this gate issue no request at all — they have no server
  // to authenticate against, and on a page with no API behind it a failed probe
  // is a console error `demo.spec.ts` is right to fail on.
  useEffect(ensureAccess, [ensureAccess]);
  if (access === "checking") return <></>;
  if (access === "none") return <TokenForm />;
  return <>{children}</>;
}

export function TokenForm(): JSX.Element {
  const checkToken = useTokenCheck();
  const [value, setValue] = useState("");
  const [failure, setFailure] = useState<string | null>(null);
  const [checking, setChecking] = useState(false);

  async function submit(event: FormEvent): Promise<void> {
    event.preventDefault();
    const candidate = value.trim();
    if (candidate === "") return;

    setChecking(true);
    setFailure(null);
    setFailure(await checkToken(candidate));
    setChecking(false);
  }

  return (
    <div className="flex min-h-screen flex-col items-center justify-center gap-6 p-6">
      {/* The one screen where the product introduces itself, so the full logo
          rather than the rail's icon. The letters take the text colour. */}
      <BrandLogo testId="gate-logo" className="h-6 w-auto text-foreground" />
      <Card className="w-full max-w-md">
        <CardHeader>
          <CardTitle role="heading" aria-level={2} className="flex items-center gap-2">
            <Key className="size-4 text-primary" aria-hidden="true" />
            Connect to a workspace
          </CardTitle>
          <CardDescription>
            VisionSet has no accounts. This server did not sign this browser in by itself —
            because it is not the machine the server runs on, or because sessions are off — so
            paste an API token for the workspace it is serving.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form className="flex flex-col gap-3" onSubmit={(event) => void submit(event)}>
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="visionset-token">API token</Label>
              <Input
                id="visionset-token"
                data-testid="token-input"
                type="password"
                autoComplete="off"
                spellCheck={false}
                value={value}
                onChange={(event) => setValue(event.target.value)}
                placeholder="paste the secret printed by visionset token create"
              />
              <FieldDescription>
                Mint one with <code className="font-mono">visionset token create --name ui</code>.
                It is shown exactly once. Kept for this browser tab only.
              </FieldDescription>
              {failure !== null && <FieldError data-testid="token-error">{failure}</FieldError>}
            </div>
            <Button
              type="submit"
              variant="default"
              data-testid="token-submit"
              disabled={checking || value.trim() === ""}
            >
              {checking ? "Checking…" : "Connect"}
            </Button>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
