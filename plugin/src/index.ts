import { execFile } from "node:child_process";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { Type } from "typebox";
import { defineToolPlugin } from "openclaw/plugin-sdk/tool-plugin";

// The deterministic core (python package `scout`) lives next to this plugin: ../scout
const DEFAULT_ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..", "..");

type Cfg = { scoutRoot?: string; python?: string };

function runScout(cfg: Cfg, args: string[], signal?: AbortSignal): Promise<unknown> {
  const root = cfg.scoutRoot ?? DEFAULT_ROOT;
  return new Promise((ok, fail) => {
    execFile(cfg.python ?? "python3", ["-m", "scout", ...args], { cwd: root, signal, maxBuffer: 8 << 20, timeout: 600_000, env: { ...process.env, PYTHONPATH: root } },
      (err, stdout) => {
        let parsed: unknown;
        try { parsed = JSON.parse(stdout); } catch { return fail(new Error(`scout (root ${root}) failed: ${err?.message ?? "non-JSON output"}`)); }
        const e = (parsed as { error?: string }).error;
        return e ? fail(new Error(e)) : ok(parsed);
      });
  });
}

const repo = Type.String({ description: "Absolute path of the target Python repository (contains requirements.txt or pyproject.toml)." });

const Symbol = Type.Object({
  symbol: Type.String({ description: "Dotted public name exactly as the changelog names it, e.g. urllib3.util.retry.Retry or packaging.version.LegacyVersion." }),
  param: Type.Optional(Type.String({ description: "Only when a parameter/option of that callable was removed or renamed: the old parameter name, e.g. method_whitelist." })),
  change: Type.Union([Type.Literal("removed"), Type.Literal("renamed"), Type.Literal("signature"), Type.Literal("deprecated")]),
  version: Type.Optional(Type.String({ description: "Release that made the change." })),
});

export default defineToolPlugin({
  id: "upgrade-scout",
  name: "Upgrade Scout",
  description: "Breaking-change radar for Python dependencies: changelog slicing, AST call-site proof, a persistent upgrade ledger, and test-gated safe upgrades.",
  configSchema: Type.Object({
    scoutRoot: Type.Optional(Type.String({ description: "Directory containing the scout Python package." })),
    python: Type.Optional(Type.String({ description: "Python interpreter used to run scout (stdlib only)." })),
  }),
  tools: (tool) => [
    tool({
      name: "upgrade_scout_prepare",
      label: "Upgrade Scout: prepare scan",
      description: "Step 1 of a scan. Reads pinned dependencies, finds the latest release of each, and returns only the risk lines (removals, deprecations, renames) of each changelog between the installed and target versions. Packages with status needs-extraction include a 'diff' you must turn into symbols for upgrade_scout_analyze. Other statuses need nothing from you.",
      parameters: Type.Object({ repo, offline: Type.Optional(Type.Boolean({ description: "Use the bundled PyPI/changelog snapshots instead of the network (reproducible demo)." })) }),
      workspaceAccess: "execute",
      async execute({ repo, offline }, config, context) {
        return runScout(config, ["prepare", "--repo", repo, ...(offline ? ["--offline"] : [])], context.signal);
      },
    }),
    tool({
      name: "upgrade_scout_analyze",
      label: "Upgrade Scout: prove impact",
      description: "Steps 3-4 of a scan. Give it, for EVERY package that prepare marked needs-extraction, the code symbols its diff says were removed, renamed, changed signature, or deprecated (an empty list when the diff only drops Python versions, fixes bugs, or changes behaviour without naming a public symbol). It finds exact file:line call sites with Python's AST plus ripgrep, decides safe / breaks-code, saves everything to the ledger, and returns a verdict table.",
      parameters: Type.Object({
        repo,
        symbols: Type.Record(Type.String(), Type.Array(Symbol), { description: "Map of package name to extracted symbols, e.g. {\"urllib3\": [{\"symbol\": \"urllib3.util.retry.Retry\", \"param\": \"method_whitelist\", \"change\": \"removed\", \"version\": \"2.0.0\"}], \"idna\": []}" }),
      }),
      workspaceAccess: "execute",
      async execute({ repo, symbols }, config, context) {
        return runScout(config, ["analyze", "--repo", repo, "--symbols-json", JSON.stringify(symbols)], context.signal);
      },
    }),
    tool({
      name: "upgrade_scout_defer",
      label: "Upgrade Scout: defer",
      description: "Mark a package deferred in the ledger with the user's reason. Later scans remember it until a newer target version appears.",
      parameters: Type.Object({ repo, package: Type.String(), reason: Type.String() }),
      workspaceAccess: "execute",
      async execute({ repo, package: pkg, reason }, config, context) {
        return runScout(config, ["defer", "--repo", repo, pkg, "--reason", reason], context.signal);
      },
    }),
    tool({
      name: "upgrade_scout_apply_safe",
      label: "Upgrade Scout: apply safe",
      description: "Bump every package whose ledger verdict is safe, install into the repo's .venv, and run its pytest suite. Marks them upgraded on success; restores the manifest and environment if tests fail.",
      parameters: Type.Object({ repo }),
      workspaceAccess: "execute",
      async execute({ repo }, config, context) {
        return runScout(config, ["apply-safe", "--repo", repo], context.signal);
      },
    }),
    tool({
      name: "upgrade_scout_ledger",
      label: "Upgrade Scout: ledger",
      description: "Show the persistent upgrade ledger (verdicts, call sites, defer reasons) and its event history.",
      parameters: Type.Object({ repo }),
      workspaceAccess: "execute",
      async execute({ repo }, config, context) {
        return runScout(config, ["ledger", "--repo", repo], context.signal);
      },
    }),
  ],
});
