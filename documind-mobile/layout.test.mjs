import { test } from "node:test";
import assert from "node:assert/strict";
import { chatLayout } from "./layout.ts";

test("navigation and keyboard insets overlap and never add together", () => {
  for (const bottom of [0, 16, 48]) {
    const closed = chatLayout(800, 24, bottom, 0);
    assert.equal(closed.inset, bottom);
    const steps = Array.from({ length: 101 }, (_, i) => i * 3);
    for (const ime of [...steps, ...steps.reverse()]) {
      const actual = chatLayout(800, 24, bottom, -ime);
      assert.equal(actual.inset, Math.max(ime, bottom));
    }
    assert.deepEqual(chatLayout(800, 24, bottom, 0), closed);
  }
});
test("composer fits available height with a file, navigation and large keyboard", () => {
  for (const screen of [320, 360, 412, 568, 640, 800, 920, 1280]) {
    for (const top of [0, 24, 44]) {
      for (const bottom of [0, 16, 48]) {
        for (let ime = 0; ime <= screen - top - 96; ime += 2) {
          const { inset, header, details, inputLimit } = chatLayout(
            screen,
            top,
            bottom,
            -ime,
          );
          assert.ok(inputLimit >= 48 && inputLimit <= 144);
          const viewport =
            screen - top - inset - header - details - inputLimit - 24;
          assert.ok(viewport >= 24);
        }
      }
    }
  }
});
test("rotation and closing restore the full header and multiline cap", () => {
  const open = chatLayout(360, 24, 16, -216);
  assert.equal(open.header, 0);
  assert.equal(open.inputLimit, 48);
  assert.deepEqual(chatLayout(800, 24, 16, 0), {
    inset: 16,
    header: 60,
    details: 48,
    inputLimit: 144,
  });
});
