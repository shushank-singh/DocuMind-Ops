import { execFileSync } from "node:child_process";
import { appendFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

const channel = "preview";

function run(program, args, capture = false) {
  return execFileSync(program, args, {
    stdio: capture ? ["ignore", "pipe", "inherit"] : "inherit",
    encoding: "utf8",
    maxBuffer: 32 * 1024 * 1024,
  });
}

export function release(exec, sha) {
  const { runtimeVersion } = JSON.parse(
    exec(
      "npx",
      [
        "--no-install",
        "expo-updates",
        "runtimeversion:resolve",
        "--platform",
        "android",
      ],
      true,
    ),
  );
  if (typeof runtimeVersion !== "string" || !runtimeVersion.trim())
    throw new Error("Missing Android runtime fingerprint");
  const builds = JSON.parse(
    exec(
      "eas",
      [
        "build:list",
        "--platform",
        "android",
        "--build-profile",
        channel,
        "--channel",
        channel,
        "--status",
        "finished",
        "--runtime-version",
        runtimeVersion,
        "--limit",
        "1",
        "--json",
        "--non-interactive",
      ],
      true,
    ),
  );
  if (!Array.isArray(builds)) throw new Error("Unexpected EAS build list");
  const common = [
    "--platform",
    "android",
    "--non-interactive",
    "--message",
    "DocuMind " + sha.slice(0, 12),
  ];
  if (!builds.length) {
    exec("eas", ["build", "--profile", channel, "--wait", ...common]);
    return "New Android APK built. Install it from the Expo build link to receive updates for this runtime.";
  }
  exec("eas", [
    "update",
    "--channel",
    channel,
    "--environment",
    channel,
    ...common,
  ]);
  return "Published an Android update to compatible preview installations.";
}

if (
  process.argv[1] &&
  import.meta.url === pathToFileURL(process.argv[1]).href
) {
  if (!process.env.EXPO_TOKEN)
    throw new Error(
      "Add EXPO_TOKEN in GitHub Settings > Secrets and variables > Actions, then rerun this workflow.",
    );
  const summary = release(run, process.env.GITHUB_SHA);
  console.log(summary);
  if (process.env.GITHUB_STEP_SUMMARY)
    appendFileSync(process.env.GITHUB_STEP_SUMMARY, summary + "\n");
}
