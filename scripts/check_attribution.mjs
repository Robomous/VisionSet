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
// first name with a product. Each alternative is a model, a product or a bot account.
const AGENT_NAME =
  /^(?:claude(?:[\s:/(-]+(?:code|opus|sonnet|haiku|fable|ai|instant|\d))|chatgpt|gpt-?\d|o\d-|openai|codex|(?:github\s+)?copilot|gemini|aider|cursor(?:\s*agent)?$|devin(?:-ai|\s+ai)|amazon\s+q\b|windsurf|codeium|tabnine|google-labs-jules|jules\s+\(google)/i;
const AGENT_EMAIL =
  /(?:noreply@anthropic\.com|@openai\.com|cursoragent@cursor\.com|noreply@aider\.chat|\+copilot@users\.noreply\.github\.com|copilot-swe-agent|devin-ai-integration|google-labs-jules|gemini-code-assist|@codeium\.com|@windsurf\.com)/i;
// Any mention of an agent, for keys and phrases that only ever credit a tool.
const AGENT_MENTION =
  /\b(?:claude|anthropic|chatgpt|gpt-?\d[\w.]*|openai|codex|copilot|gemini|aider|cursor|devin|windsurf|codeium|tabnine|jules|ai|llm|large language model|coding agent|ai agent)\b/i;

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
  /^(?:generated|created|written|authored|co-authored|produced|assisted)\s+(?:with|by|using|via|in)\b(.*)$/i;

function isAgentIdentity(value) {
  const email = /<([^>]*)>/.exec(value)?.[1] ?? "";
  const name = value.replace(/<[^>]*>/, "").trim();
  return AGENT_NAME.test(name) || AGENT_EMAIL.test(email) || AGENT_EMAIL.test(value);
}

/** The reason a line is prohibited attribution, or null. */
export function classify(rawLine) {
  const line = rawLine.trim();
  const trailer = /^([A-Za-z][\w-]*):\s*(\S.*)$/.exec(line);
  if (trailer) {
    const [, key, value] = trailer;
    const lowered = key.toLowerCase();
    if (CREDIT_KEYS.has(lowered) && isAgentIdentity(value)) return `${key} trailer names an agent`;
    if (TOOL_CREDIT_KEYS.has(lowered) && (AGENT_MENTION.test(value) || isAgentIdentity(value)))
      return `${key} trailer credits an agent`;
    if (AGENT_KEY.test(key) && !/\s/.test(value.trim())) return `${key} is an agent trailer`;
  }
  // A footer may open with an emoji, a quote marker, list marker or emphasis.
  const stripped = line.replace(/[*_~`]/g, "").replace(/^[^A-Za-z]+/u, "");
  const generated = GENERATED_LINE.exec(stripped);
  if (generated && AGENT_MENTION.test(generated[1])) return "credits an agent with generating it";
  return null;
}

/** Every prohibited line in `text`; fenced code blocks are quoted material and skipped. */
export function findAttribution(text) {
  const findings = [];
  let fenced = false;
  (text ?? "").split(/\r?\n/).forEach((line, index) => {
    if (/^\s*(?:```|~~~)/.test(line)) {
      fenced = !fenced;
      return;
    }
    if (fenced) return;
    const reason = classify(line);
    if (reason) findings.push({ line: index + 1, text: line.trim(), reason });
  });
  return findings;
}

function commits(revisions) {
  const out = execFileSync("git", ["log", "--format=%H%x00%B%x1e", ...revisions], {
    encoding: "utf8",
    maxBuffer: 64 * 1024 * 1024,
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
    for (const { sha, message } of commits(revisions)) {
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
