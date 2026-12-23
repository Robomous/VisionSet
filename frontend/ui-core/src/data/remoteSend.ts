/**
 * Whether an ask may leave through a connection yet.
 *
 * An `http` connection makes the server send images to its endpoint, so a person agrees to
 * that once per connection in this browser. Every hook that sends an image takes a
 * `ClearedConnectionId`, and only `clearanceOf` makes one: a caller that did not ask does
 * not compile. `useRemoteConsent` is how to ask.
 */
import type { Connection } from "./inferenceQueries";
import { readPref, writePref } from "./prefs";

declare const CLEARED: unique symbol;

/** A connection id that images may be sent through: it runs on the server, or a person agreed to its endpoint. */
export type ClearedConnectionId = string & { readonly [CLEARED]: true };

export type SendingConnection = Pick<Connection, "id" | "name" | "connection_type" | "endpoint_url">;

function consentKey(connectionId: string): string {
  return `inference.remote-consent.${connectionId}`;
}

/** The endpoint agreed to is what is stored, so a changed endpoint is a new question. */
function endpointOf(connection: SendingConnection): string {
  return connection.endpoint_url ?? "";
}

/** The id to send through, or `null` while its endpoint has not been agreed to. */
export function clearanceOf(connection: SendingConnection): ClearedConnectionId | null {
  const agreed =
    connection.connection_type === "local" || readPref(consentKey(connection.id)) === endpointOf(connection);
  return agreed ? (connection.id as ClearedConnectionId) : null;
}

export function rememberConsent(connection: SendingConnection): void {
  writePref(consentKey(connection.id), endpointOf(connection));
}

/** An endpoint's host and nothing else of it: a path, a query or a credential is never shown. */
export function endpointHost(url: string | null): string | null {
  if (url === null) return null;
  try {
    return new URL(url).host || null;
  } catch {
    return null;
  }
}
