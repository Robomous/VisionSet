import { createServer } from "node:http";
import { createReadStream } from "node:fs";
import { mkdir, stat, writeFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));

const TYPES = {
  ".html": "text/html",
  ".mjs": "text/javascript",
  ".js": "text/javascript",
  ".wasm": "application/wasm",
  ".json": "application/json",
  ".onnx": "application/octet-stream",
  ".bin": "application/octet-stream",
};

const PAGES = { "/": path.join(here, "page.html"), "/page.mjs": path.join(here, "page.mjs") };

const within = (root, relative) => {
  const target = path.resolve(root, `.${path.posix.normalize(`/${relative}`)}`);
  return target.startsWith(root + path.sep) ? target : null;
};

export const startServer = ({ mounts, dumpDir, manifest, pages = PAGES, config, onReport }) =>
  new Promise((resolve) => {
    const roots = {
      ort: path.resolve(mounts.ort),
      graphs: path.resolve(mounts.graphs),
      ref: mounts.ref ? path.resolve(mounts.ref) : null,
    };
    const server = createServer(async (req, res) => {
      res.setHeader("Cross-Origin-Opener-Policy", "same-origin");
      res.setHeader("Cross-Origin-Embedder-Policy", "require-corp");
      const url = new URL(req.url ?? "/", "http://localhost");
      const send = (status, body) => {
        res.statusCode = status;
        res.end(body);
      };
      try {
        if (req.method === "POST" && url.pathname.startsWith("/dump/") && dumpDir) {
          const target = within(path.resolve(dumpDir), url.pathname.slice("/dump/".length));
          if (!target) return send(400, "bad path");
          const chunks = [];
          for await (const chunk of req) chunks.push(chunk);
          await mkdir(path.dirname(target), { recursive: true });
          await writeFile(target, Buffer.concat(chunks));
          return send(204);
        }
        if (req.method === "POST" && url.pathname === "/report" && onReport) {
          const chunks = [];
          for await (const chunk of req) chunks.push(chunk);
          onReport(JSON.parse(Buffer.concat(chunks).toString("utf8")));
          return send(204);
        }
        if (req.method !== "GET") return send(405, "method not allowed");
        if (url.pathname === "/manifest.json") {
          res.setHeader("Content-Type", TYPES[".json"]);
          return send(200, JSON.stringify(manifest));
        }
        if (url.pathname === "/config.json" && config) {
          res.setHeader("Content-Type", TYPES[".json"]);
          return send(200, JSON.stringify(config));
        }
        let file = null;
        if (Object.hasOwn(pages, url.pathname)) file = pages[url.pathname];
        else {
          for (const name of ["ort", "graphs", "ref"]) {
            const prefix = `/${name}/`;
            if (url.pathname.startsWith(prefix) && roots[name]) {
              file = within(roots[name], decodeURIComponent(url.pathname.slice(prefix.length)));
              break;
            }
          }
        }
        if (!file) return send(404, "not found");
        const info = await stat(file).catch(() => null);
        if (!info?.isFile()) return send(404, "not found");
        res.setHeader("Content-Type", TYPES[path.extname(file)] ?? "application/octet-stream");
        res.setHeader("Content-Length", info.size);
        res.statusCode = 200;
        createReadStream(file).pipe(res);
      } catch (error) {
        send(500, String(error));
      }
    });
    server.listen(0, "127.0.0.1", () => resolve(server));
  });
