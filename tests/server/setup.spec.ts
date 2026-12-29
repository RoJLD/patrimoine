// setup.mjs before it reaches the kit: its plan writes nothing, and what it refuses.
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { cpSync, existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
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

it("setup.mjs takes the kit from its public repo when no address is given", () => {
  const r = setup();
  assert.equal(r.status, 0);
  assert.match(r.stdout, /from https:\/\/github\.com\/RoJLD\/app-kit,/);
  assert.equal(existsSync(join(dir, "data")), false);
});

it("setup.mjs refuses an unknown word, an option in the address's place and a password in it", () => {
  for (const args of [["--fast", "--kit", "x"], ["--kit", "--apply"], ["--kit", `https://${["me", "secret"].join(":")}@example.test/kit.git`, "--apply"]]) {
    const r = setup(...args);
    assert.equal(r.status, 2);
    assert.doesNotMatch(r.stderr, /secret/);
  }
  assert.equal(existsSync(join(dir, "data")), false);
});

it("setup.mjs has the dependencies installed again: a new kit may keep the lockfile", () => {
  const kit = join(dir, "kit");
  const git = (...args: string[]) => spawnSync("git", ["-c", "user.name=t", "-c", "user.email=t@example.test", ...args], { cwd: kit, encoding: "utf8" });
  mkdirSync(join(kit, "kit", "web", "src", "alone"), { recursive: true });
  writeFileSync(join(kit, "kit", "web", "src", "alone", "setup.ts"),
    `import { existsSync } from "node:fs";
export const runSetup = (root: string) => (existsSync(root + "/node_modules/.hub-lock.sha256") ? 9 : 0);
`);
  git("init", "--quiet");
  git("add", ".");
  git("commit", "--quiet", "-m", "kit");
  const app = join(dir, "app");
  mkdirSync(join(app, "node_modules"), { recursive: true });
  cpSync(join(dir, "setup.mjs"), join(app, "setup.mjs"));
  const said = JSON.parse(readFileSync(join(dir, "kit.json"), "utf8"));
  writeFileSync(join(app, "kit.json"), JSON.stringify({ ...said, kit_commit: git("rev-parse", "HEAD").stdout.trim() }));
  writeFileSync(join(app, "node_modules", ".hub-lock.sha256"), "the former kit's");
  const r = spawnSync(process.execPath, [join(app, "setup.mjs"), "--kit", kit, "--apply"], { encoding: "utf8" });
  assert.equal(r.status, 0, r.stderr);
});

it("setup.mjs says when the kit cannot be taken", () => {
  const r = setup("--kit", join(dir, "nowhere"), "--apply");
  assert.equal(r.status, 1);
  assert.match(r.stderr, /could not be taken/);
});
