#!/usr/bin/env node
// Fails on explicit agent attribution in commit messages and a pull-request description:
// a credit trailer naming an agent or model, a trailer keyed by an agent, or a line that
// opens with "generated with <agent>". docs/content/reporting.md#authorship is the rule.
//
//   node scripts/check_attribution.mjs -- origin/main..HEAD
//   node scripts/check_attribution.mjs --body-env PR_BODY -- --max-count=3 <sha>
//
// Arguments after `--` are handed to `git log` to choose the commits. It matches explicit
// markers only and cannot tell who wrote a text, so a plain mention of a client is fine.
import { execFileSync } from "node:child_process";
import { pathToFileURL } from "node:url";

// An identity in a co-author or sign-off trailer: precise, because a human may share a
// first name with a product. A model or bot account always counts; a product name counts
// alone or before a product word, so "Gemini Ramirez" passes and "Gemini Code Assist" does not.
const MODELS =
  /^(?:claude(?:[\s:/(-]+(?:code|opus|sonnet|haiku|fable|ai|instant|\d)|\[bot\]$)|chatgpt|gpt-?\d|o\d-|openai\b|devin(?:-ai|\s+ai)|amazon\s+q\b|google-labs-jules|jules\s+\(google)/i;
const PRODUCTS = /^(?:(?:github\s+)?copilot|codex|gemini|aider|cursor|windsurf|codeium|tabnine)(.*)$/i;
const PRODUCT_TAIL =
  /^(?:\s*\[bot\]|-[\w-]*(?:\[bot\])?|\s*\(.*|\s+(?:code|cli|agent|assist|autofix|pro|flash|\d)\b.*)?$/i;
const AGENT_EMAIL =
  /(?:noreply@anthropic\.com|claude\[bot\]|@openai\.com|cursoragent@cursor\.com|noreply@aider\.chat|\+copilot@users\.noreply\.github\.com|copilot-swe-agent|devin-ai-integration|google-labs-jules|gemini-code-assist|@codeium\.com|@windsurf\.com)/i;
// An agent named right after a "generated with" verb, or in a key that only credits a tool.
const AGENT_WORD =
  /\b(?:claude|anthropic|chatgpt|gpt-?\d[\w.]*|openai|codex|copilot|gemini|aider|devin|windsurf|codeium|tabnine|jules|llm|large language model|coding agent|ai agent)\b/i;
// "cursor" and "ai" are ordinary words in lower case; the product and the acronym are not.
const AGENT_PROPER = /\b(?:Cursor|AI)\b/;
const mentionsAgent = (text) => AGENT_WORD.test(text) || AGENT_PROPER.test(text);

const CREDIT_KEYS = new Set([
  "co-authored-by",
  "co-developed-by",
  "signed-off-by",
  "authored-by",
  "written-by",
]);
const TOOL_CREDIT_KEYS = new Set(["assisted-by", "generated-by", "generated-with", "created-by", "made-with"]);
const AGENT_KEY = /^(?:claude|codex|copilot|cursor|gemini|aider|devin|openai|chatgpt|anthropic)[-_][\w-]*$/i;
const GENERATED_LINE =
  /^(?:generated|created|written|authored|co-authored|produced|assisted|made)\s+(?:with|by|using|via|in)\b\s*(.*)$/i;

function isAgentName(name) {
  if (MODELS.test(name)) return true;
  const product = PRODUCTS.exec(name);
  return product !== null && PRODUCT_TAIL.test(product[1]);
}

function isAgentIdentity(value) {
  const email = /<([^>]*)>/.exec(value)?.[1];
  const name = value.replace(/<[^>]*>/, "").trim();
  if (AGENT_EMAIL.test(value)) return true;
  // "Claude <claude@example.com>" is a person; "Claude" with no address is the product.
  if (/^claude$/i.test(name)) return email === undefined;
  return isAgentName(name);
}

/** The reason a line is prohibited attribution, or null. */
export function classify(rawLine) {
  const line = rawLine.trim();
  const trailer = /^([A-Za-z][\w-]*):\s*(\S.*)$/.exec(line);
  if (trailer) {
    const [, key, value] = trailer;
    const lowered = key.toLowerCase();
    if (CREDIT_KEYS.has(lowered) && isAgentIdentity(value)) return `${key} trailer names an agent`;
    if (TOOL_CREDIT_KEYS.has(lowered) && (mentionsAgent(value) || isAgentIdentity(value)))
      return `${key} trailer credits an agent`;
    if (AGENT_KEY.test(key) && !/\s/.test(value.trim())) return `${key} is an agent trailer`;
  }
  // A footer may open with an emoji, a quote marker, list marker or emphasis. Only the two
  // words after the verb are read, so a later mention in an ordinary sentence passes.
  const stripped = line.replace(/[*_~`[\]]/g, "").replace(/^[^A-Za-z]+/u, "");
  const generated = GENERATED_LINE.exec(stripped);
  if (generated) {
    const lead = generated[1].split(/\s+/).slice(0, 2).join(" ");
    if (mentionsAgent(lead)) return "credits an agent with generating it";
  }
  return null;
}

/** Line indexes inside a closed fenced block, which is quoted material; an unclosed fence hides nothing. */
function fencedLines(lines) {
  const fenced = new Set();
  let open = null;
  lines.forEach((line, index) => {
    const marker = /^\s*(`{3,}|~{3,})/.exec(line)?.[1];
    if (open === null) {
      if (marker) open = { marker, start: index };
    } else if (marker && marker[0] === open.marker[0] && marker.length >= open.marker.length) {
      for (let i = open.start; i <= index; i++) fenced.add(i);
      open = null;
    }
  });
  return fenced;
}

/** Every prohibited line in `text`. */
export function findAttribution(text) {
  const lines = (text ?? "").split(/\r?\n/);
  const fenced = fencedLines(lines);
  const findings = [];
  lines.forEach((line, index) => {
    if (fenced.has(index)) return;
    const reason = classify(line);
    if (reason) findings.push({ line: index + 1, text: line.trim(), reason });
  });
  return findings;
}

function commits(revisions) {
  const out = execFileSync("git", ["log", "--format=%H%x00%B%x1e", ...revisions], {
    encoding: "utf8",
    maxBuffer: 64 * 1024 * 1024,
    stdio: ["ignore", "pipe", "pipe"],
  });
  return out
    .split("\x1e")
    .map((record) => record.replace(/^\n/, ""))
    .filter((record) => record.includes("\0"))
    .map((record) => {
      const [sha, message] = record.split("\0");
      return { sha, message };
    });
}

export function main(argv = process.argv.slice(2), env = process.env) {
  const split = argv.indexOf("--");
  const options = split === -1 ? argv : argv.slice(0, split);
  const revisions = split === -1 ? [] : argv.slice(split + 1);
  const sources = [];
  for (let i = 0; i < options.length; i++) {
    if (options[i] === "--body-env" && options[i + 1]) {
      sources.push({ label: "pull-request description", text: env[options[++i]] ?? "" });
    } else {
      console.error(`error: unknown argument ${options[i]}`);
      return 2;
    }
  }
  if (revisions.length) {
    let found;
    try {
      found = commits(revisions);
    } catch (error) {
      // A range git cannot read is never a pass: nothing would have been checked.
      const detail = (error.stderr?.toString() || error.message).trim().split("\n").at(-1);
      console.error(`error: git log ${revisions.join(" ")} failed, so no commit was checked: ${detail}`);
      return 2;
    }
    for (const { sha, message } of found) {
      sources.push({ label: `commit ${sha.slice(0, 12)}`, text: message });
    }
  }
  let failed = 0;
  for (const { label, text } of sources) {
    for (const finding of findAttribution(text)) {
      failed++;
      console.error(`${label}, line ${finding.line}: ${finding.reason}: ${finding.text}`);
    }
  }
  if (failed) {
    console.error(
      "\nCoding agents are not credited as authors or co-authors, and no generated-with line is " +
        "added.\nSee docs/content/reporting.md#authorship. Reword the commit or the description; " +
        "a human co-author or a factual client name is fine.",
    );
    return 1;
  }
  console.log(`no agent attribution in ${sources.length} message(s)`);
  return 0;
}

if (import.meta.url === pathToFileURL(process.argv[1] ?? "").href) process.exitCode = main();
