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

## Android preview APK

Check the application identifier com.documindops.mobile before publishing. From the mobile directory, sign in with your Expo account and link or create your EAS project when prompted. The build uploads project source to Expo and can generate a signing key.

```powershell
npx.cmd eas-cli@latest login
npx.cmd eas-cli@latest build --platform android --profile preview
```

Download the APK from the resulting build page. iOS distribution requires separate Apple signing setup.

## Checks

```powershell
npx.cmd tsc --noEmit
npx.cmd eslint .
node --experimental-strip-types --test chat.test.mjs
npx.cmd expo export --platform android --platform ios
```

The API test mocks network responses. Verify native file uploads, session persistence and image loading on a physical device before release.
