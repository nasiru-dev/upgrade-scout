import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import plugin from "./index.js";

describe("upgrade-scout plugin", () => {
  it("exports a tool plugin whose manifest declares the five workflow tools", () => {
    expect(plugin).toBeTruthy();
    const manifest = JSON.parse(readFileSync(new URL("../openclaw.plugin.json", import.meta.url), "utf8"));
    expect(manifest.contracts.tools).toEqual([
      "upgrade_scout_prepare", "upgrade_scout_analyze", "upgrade_scout_defer", "upgrade_scout_apply_safe", "upgrade_scout_ledger",
    ]);
  });
});
