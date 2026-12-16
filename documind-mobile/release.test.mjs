import { test } from "node:test";
import assert from "node:assert/strict";
import { release } from "./release.mjs";
import { readFileSync } from "node:fs";

function simulate(result, runtimeVersion = "native-a") {
  const actions = [];
  const exec = (program, args, capture) => {
    if (program === "npx") return JSON.stringify({ runtimeVersion });
    assert.equal(program, "eas");
    if (capture) {
      assert.equal(args[0], "build:list");
      assert.equal(args[args.indexOf("--runtime-version") + 1], runtimeVersion);
      assert.equal(args[args.indexOf("--channel") + 1], "preview");
      return JSON.stringify(result);
    }
    actions.push(args);
  };
  release(exec, "abcdef0123456789");
  assert.equal(actions.length, 1);
  assert.ok(actions[0].includes("--non-interactive"));
  return actions[0];
}
test("compatible Android runtime publishes to preview only", () => {
  const args = simulate([{ runtimeVersion: "native-a" }]);
  assert.equal(args[0], "update");
  assert.equal(args[args.indexOf("--environment") + 1], "preview");
  assert.equal(args[args.indexOf("--channel") + 1], "preview");
});
test("first release or native change builds one preview APK", () => {
  const args = simulate([]);
  assert.equal(args[0], "build");
  assert.equal(args[args.indexOf("--profile") + 1], "preview");
  assert.ok(args.includes("--wait"));
});
test("missing runtime or malformed lookup stops the release", () => {
  assert.throws(() => simulate([], ""), /fingerprint/);
  assert.throws(() => simulate({ error: "offline" }), /build list/);
});
test("app checks the linked project on launch and isolates production", () => {
  const read = (name) =>
    JSON.parse(readFileSync(new URL(name, import.meta.url), "utf8"));
  const { expo } = read("app.json");
  const { build } = read("eas.json");
  assert.equal(
    expo.updates.url,
    "https://u.expo.dev/" + expo.extra.eas.projectId,
  );
  assert.equal(expo.runtimeVersion.policy, "fingerprint");
  assert.equal(expo.updates.checkAutomatically, "ON_LOAD");
  assert.equal(build.preview.channel, "preview");
  assert.equal(build.preview.android.buildType, "apk");
  assert.notEqual(build.production.channel, build.preview.channel);
});
