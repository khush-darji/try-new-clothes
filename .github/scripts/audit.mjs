#!/usr/bin/env node
// Dependency audit gate. Usage: node .github/scripts/audit.mjs npm|pip
// Fails on high/critical advisories that are not listed (with a reason) in .github/audit-allowlist.json.
import { execFileSync, spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";

const kind = process.argv[2];
const allow = JSON.parse(readFileSync(new URL("../audit-allowlist.json", import.meta.url), "utf8"));
const entries = allow[kind] ?? [];
for (const e of entries) {
  if (!e.id || !e.reason) throw new Error(`allowlist entry needs id and reason: ${JSON.stringify(e)}`);
}
const allowed = new Set(entries.map((e) => e.id));

function run(cmd, args, opts = {}) {
  // audit tools exit non-zero when they find something; we want the JSON either way
  const r = spawnSync(cmd, args, { encoding: "utf8", maxBuffer: 64 * 1024 * 1024, ...opts });
  if (r.error) throw r.error;
  return r.stdout;
}

let findings = [];
if (kind === "npm") {
  const report = JSON.parse(run("npm", ["audit", "--omit=dev", "--json"]));
  for (const [name, v] of Object.entries(report.vulnerabilities ?? {})) {
    if (!["high", "critical"].includes(v.severity)) continue;
    const advisories = v.via.filter((x) => typeof x === "object");
    if (advisories.length === 0) continue; // transitive: reported through the advisory's own package
    for (const a of advisories) {
      const id = (a.url ?? "").split("/").pop() || String(a.source);
      if (!["high", "critical"].includes(a.severity)) continue;
      if (!allowed.has(id)) findings.push(`${name}: ${a.title} (${id}, ${a.severity})`);
    }
  }
} else if (kind === "pip") {
  const report = JSON.parse(run("pip-audit", ["--format", "json", "--progress-spinner", "off"]));
  for (const dep of report.dependencies ?? []) {
    for (const v of dep.vulns ?? []) {
      const ids = [v.id, ...(v.aliases ?? [])];
      // pip-audit does not expose severity for every source, so every unlisted vulnerability fails the gate
      if (!ids.some((i) => allowed.has(i))) findings.push(`${dep.name} ${dep.version}: ${v.id}`);
    }
  }
} else {
  throw new Error("usage: audit.mjs npm|pip");
}

if (findings.length) {
  console.error(`${kind} audit: ${findings.length} unaccepted finding(s)\n` + [...new Set(findings)].map((f) => ` - ${f}`).join("\n"));
  console.error("Fix them, or accept one in .github/audit-allowlist.json with a reason.");
  process.exit(1);
}
console.log(`${kind} audit: clean (${allowed.size} accepted)`);
