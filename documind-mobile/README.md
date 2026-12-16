# DocuMind mobile

Use Node 24 LTS. Run these commands in documind-mobile. Skip npm ci when dependencies are already installed.

```powershell
npm.cmd ci
npm.cmd start
```

On Windows with an older Node installation, use `npx.cmd --yes -p node@24 node node_modules/expo/bin/cli start` after installation. Connect the phone and PC to the same Wi-Fi. Use Expo Go compatible with SDK 58 to scan the QR code (Camera on iOS). If the installed Expo Go cannot run SDK 58, use the Android preview build below.

## Try it

Send a question, then ask a follow-up. Attach a text-based PDF, TXT or MD up to 10 MB with the paperclip and ask for a summary. Follow-ups in that chat use document retrieval. Use the edit icon to start a fresh chat. Pick Image in the mode menu to generate an image.

Requests and attachments go to https://documind-ops.onrender.com by default. To change servers, set EXPO_PUBLIC_API_URL in .env.local to the HTTPS origin and restart Expo. Never put secrets in public variables.

Chat text and attachment names are saved locally in unencrypted SQLite. History is independent of the website. Removing a local chat leaves the server copy intact. Context, documents and generated images rely on the server session cookie and server data remaining available.

## Automatic Android releases

The [DocuMind Android workflow](../.github/workflows/mobile.yml) runs after mobile code changes reach main. Website-only and mobile Markdown-only pushes skip it. The workflow uses Node 24, runs the checks below, then releases to the preview channel. Production and iOS releases are separate.

### One-time setup

1. Sign in to the Expo account that owns this project. Create a dedicated [Expo access token](https://expo.dev/accounts/shushanks005/settings/access-tokens).
2. Save the token as `EXPO_TOKEN` in [GitHub Actions repository secrets](https://github.com/shushank-singh/DocuMind-Ops/settings/secrets/actions/new). Keep it out of chat, source control, and app environment variables. Protect main because this workflow can publish updates.
3. Push the mobile changes and the workflow to main. Check [GitHub Actions](https://github.com/shushank-singh/DocuMind-Ops/actions/workflows/mobile.yml). If a run failed before the secret was added, rerun it.
4. Install the [new Android preview APK](https://expo.dev/accounts/shushanks005/projects/documind-mobile/builds) over the previous app on every phone. Older APKs cannot enable updates by themselves.

### After setup

The release script compares the Android runtime fingerprint against finished preview builds. A compatible build receives an OTA update. On a cold launch the app starts immediately and downloads compatible updates in the background. Fully close and reopen after the download to load the new version.

With no matching build, EAS builds a signed APK using the existing Android credentials. This uses Expo build quota and the GitHub job waits for completion. Share the build link with testers for installation. After a timeout, check Expo before retrying to avoid duplicate builds. If signing credentials are missing, run the manual build below once to configure them. A failed check or lookup stops publication.

To correct a faulty release, revert the offending mobile change on main and push the correction. Devices only receive updates for their own native runtime.

## Manual Android preview APK

The keyboard controller includes native code. Build a fresh APK for these changes. Use the existing Expo project and Android signing key for com.documindops.mobile so the APK can update the existing installation. The build uploads source to Expo. From the mobile directory with Node 24, run

```powershell
npx.cmd eas-cli@latest login
npx.cmd eas-cli@latest whoami
npx.cmd eas-cli@latest build --platform android --profile preview
```

Download the APK from the resulting build page. iOS distribution requires separate Apple signing setup.

## Checks

```powershell
npx.cmd tsc --noEmit
npx.cmd eslint .
node --experimental-strip-types --test chat.test.mjs layout.test.mjs release.test.mjs
npx.cmd expo export --platform android --platform ios
```

The API test mocks network responses. Layout tests exercise the inset math. Neither test runs Android.

### Android release checklist

1. Install over the previous APK. Verify saved history, theme, and the chat session. Tap the title to change response mode.
2. On a small phone and a larger device, repeat in portrait and landscape with gesture navigation and three-button navigation. Test both themes and large text.
3. Open and close the keyboard repeatedly using Back and taps. Rotate with the keyboard open. Check for gaps, overlap, clipped controls and jumps. The header and document label collapse when space is tight.
4. Type one line, paste ten lines, scroll within the input, then delete to one line. Check that the cursor and send button stay visible. Send with the keyboard open, type a follow-up during the reply and verify the draft remains.
5. Scroll back while waiting for a long answer. Check that the older message stays visible and the down arrow returns to the latest message. Test long chats, image loading and scrolling on a slower phone.
6. Attach and remove a PDF, send a TXT or MD file, ask a follow-up, and request an image. Verify a failed request retains text. Verify that removing local history leaves the server copy intact.
