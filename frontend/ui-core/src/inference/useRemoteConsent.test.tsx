import { render, screen } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { JSX } from "react";

import { clearPrefs } from "../data/prefs";
import { clearanceOf, endpointHost, type ClearedConnectionId, type SendingConnection } from "../data/remoteSend";
import { useRemoteConsent } from "./useRemoteConsent";

const REMOTE: SendingConnection = {
  id: "r1",
  name: "lab gpu",
  connection_type: "http",
  endpoint_url: "https://user:secret@models.example.com:8443/v1/sam?key=abc",
};
const LOCAL: SendingConnection = { id: "l1", name: "local sam", connection_type: "local", endpoint_url: null };

const send = vi.fn<(cleared: readonly ClearedConnectionId[]) => void>();

function Asker({
  through = [REMOTE],
  live = through,
  subject = "a",
}: {
  readonly through?: readonly SendingConnection[];
  readonly live?: readonly SendingConnection[];
  readonly subject?: string;
}): JSX.Element {
  const consent = useRemoteConsent({ connections: live, subject: [subject] });
  return (
    <>
      <button type="button" onClick={() => consent.through(through, "image", send)}>
        ask
      </button>
      {consent.dialog}
    </>
  );
}

const ask = (): Promise<void> => userEvent.click(screen.getByRole("button", { name: "ask" }));
const agree = (): Promise<void> => userEvent.click(screen.getByTestId("remote-consent-agree"));

beforeEach(() => {
  clearPrefs();
  send.mockClear();
});

describe("asking before images leave", () => {
  it("never asks for a local connection", async () => {
    render(<Asker through={[LOCAL]} />);
    await ask();
    expect(send).toHaveBeenCalledExactlyOnceWith(["l1"]);
    expect(screen.queryByTestId("remote-consent")).toBeNull();
  });

  it("names the connection and the host alone, sends once on agreement, and does not ask again", async () => {
    render(<Asker />);
    await ask();
    const dialog = screen.getByRole("alertdialog");
    expect(dialog.textContent).toContain("lab gpu, at models.example.com:8443");
    expect(dialog.textContent).toContain("this image and your prompt");
    expect(dialog.textContent).not.toMatch(/user|secret|v1|key|abc/);
    expect(send).not.toHaveBeenCalled();
    await agree();
    expect(send).toHaveBeenCalledExactlyOnceWith(["r1"]);
    expect(screen.queryByTestId("remote-consent")).toBeNull();
    await ask();
    expect(send).toHaveBeenCalledTimes(2);
  });

  it.each(["decline", "Escape"])("sends nothing on %s, gives the focus back, and asks again next time", async (way) => {
    render(<Asker />);
    await ask();
    if (way === "Escape") await userEvent.keyboard("{Escape}");
    else await userEvent.click(screen.getByTestId("remote-consent-decline"));
    expect(screen.queryByTestId("remote-consent")).toBeNull();
    expect(document.activeElement).toBe(screen.getByRole("button", { name: "ask" }));
    await ask();
    expect(screen.getByTestId("remote-consent")).toBeTruthy();
    expect(send).not.toHaveBeenCalled();
  });

  it("asks again once the endpoint changes", async () => {
    const view = render(<Asker />);
    await ask();
    await agree();
    view.rerender(<Asker through={[{ ...REMOTE, endpoint_url: "https://elsewhere.example.org/" }]} />);
    await ask();
    expect(screen.getByTestId("remote-consent-r1").textContent).toContain("elsewhere.example.org");
    expect(send).toHaveBeenCalledTimes(1);
  });

  it("lists only what still needs an answer, and hands every id back in order", async () => {
    render(<Asker through={[LOCAL, REMOTE, { ...REMOTE, id: "r2", name: "other" }]} />);
    await ask();
    expect(screen.queryByTestId("remote-consent-l1")).toBeNull();
    expect(screen.getByTestId("remote-consent-r2")).toBeTruthy();
    await agree();
    expect(send).toHaveBeenCalledExactlyOnceWith(["l1", "r1", "r2"]);
  });

  it.each([
    ["what it was about moved", { subject: "b" }],
    ["the endpoint was edited", { live: [{ ...REMOTE, endpoint_url: "https://elsewhere.example.org/" }] }],
    ["the connection went", { live: [] }],
  ])("drops the held ask when %s, for good", async (_name, change) => {
    const view = render(<Asker />);
    await ask();
    view.rerender(<Asker {...change} />);
    expect(screen.queryByTestId("remote-consent")).toBeNull();
    view.rerender(<Asker />);
    expect(screen.queryByTestId("remote-consent")).toBeNull();
    expect(send).not.toHaveBeenCalled();
    expect(clearanceOf(REMOTE)).toBeNull();
  });
});

it("reads no host out of an address that is not one", () => {
  expect(endpointHost("user:secret@host/path")).toBeNull();
  expect(endpointHost(null)).toBeNull();
});
