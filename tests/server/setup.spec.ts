// setup.mjs before it reaches the kit: its plan writes nothing, and what it refuses.
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { cpSync, existsSync, mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { after, it } from "node:test";

const dir = mkdtempSync(join(tmpdir(), "setup-"));
after(() => rmSync(dir, { recursive: true, force: true }));
for (const f of ["setup.mjs", "kit.json"]) cpSync(join(import.meta.dirname, "..", "..", f), join(dir, f));
const setup = (...args: string[]) => spawnSync(process.execPath, [join(dir, "setup.mjs"), ...args], { encoding: "utf8" });

it("setup.mjs plans without writing anything", () => {
  const r = setup("--kit", "https://example.test/kit.git");
  assert.equal(r.status, 0);
  assert.match(r.stdout, /--apply does it/);
  assert.equal(existsSync(join(dir, "data")), false);
});

it("setup.mjs refuses no kit, an unknown word, an option in the address's place and a password in it", () => {
  for (const args of [[], ["--fast", "--kit", "x"], ["--kit", "--apply"], ["--kit", `https://${["me", "secret"].join(":")}@example.test/kit.git`, "--apply"]]) {
    const r = setup(...args);
    assert.equal(r.status, 2);
    assert.doesNotMatch(r.stderr, /secret/);
  }
  assert.equal(existsSync(join(dir, "data")), false);
});

it("setup.mjs says when the kit cannot be taken", () => {
  const r = setup("--kit", join(dir, "nowhere"), "--apply");
  assert.equal(r.status, 1);
  assert.match(r.stderr, /could not be taken/);
});
