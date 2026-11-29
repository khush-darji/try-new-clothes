#!/usr/bin/env node
// Minimal Jira Cloud client for CI. Node 20+ (global fetch/FormData/Blob).
//
// Env: JIRA_BASE_URL, JIRA_USER_EMAIL, JIRA_API_TOKEN, plus PR_TITLE / PR_BRANCH for key detection.
//
//   node jira.mjs keys                          -> prints issue keys found in PR title/branch (one per line)
//   node jira.mjs transition <KEY> <Status>     -> moves the issue to the status with that name (no-op if already there)
//   node jira.mjs comment <KEY> <file.txt>      -> adds a comment (Jira wiki markup) from a file
//   node jira.mjs attach <KEY> <file>...        -> uploads attachments
import { readFileSync } from "node:fs";
import { basename } from "node:path";

const PROJECT_KEY = process.env.JIRA_PROJECT_KEY ?? "TNC";
const base = (process.env.JIRA_BASE_URL ?? "").replace(/\/$/, "");
const auth = "Basic " + Buffer.from(`${process.env.JIRA_USER_EMAIL}:${process.env.JIRA_API_TOKEN}`).toString("base64");

async function jira(path, init = {}) {
  const res = await fetch(`${base}${path}`, {
    ...init,
    headers: { Authorization: auth, Accept: "application/json", ...(init.headers ?? {}) },
  });
  if (!res.ok) throw new Error(`${init.method ?? "GET"} ${path} -> ${res.status} ${await res.text()}`);
  return res.status === 204 ? null : res.json();
}

function keys() {
  const text = `${process.env.PR_TITLE ?? ""} ${process.env.PR_BRANCH ?? ""}`;
  return [...new Set(text.match(new RegExp(`\\b${PROJECT_KEY}-\\d+\\b`, "gi")) ?? [])].map((k) => k.toUpperCase());
}

async function transition(key, statusName) {
  const issue = await jira(`/rest/api/3/issue/${key}?fields=status`);
  if (issue.fields.status.name.toLowerCase() === statusName.toLowerCase()) {
    console.log(`${key} already in ${statusName}`);
    return;
  }
  const { transitions } = await jira(`/rest/api/3/issue/${key}/transitions`);
  const t = transitions.find((x) => x.to.name.toLowerCase() === statusName.toLowerCase());
  if (!t) throw new Error(`${key}: no transition to "${statusName}" (have: ${transitions.map((x) => x.to.name).join(", ")})`);
  await jira(`/rest/api/3/issue/${key}/transitions`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ transition: { id: t.id } }),
  });
  console.log(`${key} -> ${statusName}`);
}

async function comment(key, file) {
  await jira(`/rest/api/2/issue/${key}/comment`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ body: readFileSync(file, "utf8") }),
  });
  console.log(`${key}: comment added`);
}

async function attach(key, files) {
  for (const f of files) {
    const form = new FormData();
    form.append("file", new Blob([readFileSync(f)]), basename(f));
    await jira(`/rest/api/3/issue/${key}/attachments`, {
      method: "POST",
      headers: { "X-Atlassian-Token": "no-check" },
      body: form,
    });
    console.log(`${key}: attached ${basename(f)}`);
  }
}

const [cmd, ...args] = process.argv.slice(2);
if (cmd === "keys") {
  console.log(keys().join("\n"));
} else {
  if (!base || !process.env.JIRA_API_TOKEN) throw new Error("JIRA_BASE_URL / JIRA_API_TOKEN not set");
  if (cmd === "transition") await transition(args[0], args.slice(1).join(" "));
  else if (cmd === "comment") await comment(args[0], args[1]);
  else if (cmd === "attach") await attach(args[0], args.slice(1));
  else throw new Error(`unknown command: ${cmd}`);
}
