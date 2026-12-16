import { useCallback, useRef, useState } from "react";
import {
  Alert,
  Keyboard,
  Pressable,
  Text,
  TextInput,
  View,
  useColorScheme,
  useWindowDimensions,
} from "react-native";
import {
  SafeAreaProvider,
  SafeAreaView,
  useSafeAreaInsets,
} from "react-native-safe-area-context";
import {
  KeyboardProvider,
  useReanimatedKeyboardAnimation,
} from "react-native-keyboard-controller";
import Animated, {
  useAnimatedStyle,
  useDerivedValue,
} from "react-native-reanimated";
import { StatusBar } from "expo-status-bar";
import * as Picker from "expo-document-picker";
import Storage from "expo-sqlite/kv-store";
import Feather from "@expo/vector-icons/Feather";
import { ask, type Chat } from "./chat";
import { chatLayout } from "./layout";
import { Conversation, type Pending } from "./Conversation";
import { Options, type Sheet } from "./Options";
import { darkColors, lightColors, Icon, styles as s } from "./ui";

const AnimatedInput = Animated.createAnimatedComponent(TextInput);

export default function App() {
  return (
    <SafeAreaProvider>
      <KeyboardProvider>
        <Workspace />
      </KeyboardProvider>
    </SafeAreaProvider>
  );
}

function Workspace() {
  const system = useColorScheme();
  const [theme, setTheme] = useState(() => Storage.getItemSync("theme"));
  const dark = (theme || system) === "dark";
  const c = dark ? darkColors : lightColors;
  const { top, bottom } = useSafeAreaInsets();
  const { height: screen } = useWindowDimensions();
  const { height } = useReanimatedKeyboardAnimation();
  const layout = useDerivedValue(() =>
    chatLayout(screen, top, bottom, height.value),
  );
  const insetStyle = useAnimatedStyle(() => ({
    paddingBottom: layout.value.inset,
  }));
  const headerStyle = useAnimatedStyle(() => ({
    height: layout.value.header,
    opacity: Math.max(0, (layout.value.header - 48) / 12),
  }));
  const detailStyle = useAnimatedStyle(() => ({
    height: layout.value.details,
    opacity: layout.value.details / 48,
  }));
  const inputStyle = useAnimatedStyle(() => ({
    maxHeight: layout.value.inputLimit,
  }));
  const [pending, setPending] = useState<Pending>();
  const busy = !!pending;
  const [sheet, setSheet] = useState<Sheet>();
  const input = useRef<React.ComponentRef<typeof TextInput>>(null);
  const [chats, setChats] = useState<Chat[]>(() =>
    JSON.parse(Storage.getItemSync("history") || "[]"),
  );
  const [id, setId] = useState<number>();
  const chat = chats.find((c) => c.id === id);
  const [draft, setDraft] = useState("");
  const [file, setFile] = useState<Picker.DocumentPickerAsset>();
  const [mode, setMode] = useState("auto");
  const choose = useCallback(
    (question: string, style: string) => {
      setDraft(question);
      setMode(style);
      input.current?.focus();
    },
    [setDraft, setMode],
  );

  function save(next: Chat[]) {
    setChats(next);
    try {
      Storage.setItemSync("history", JSON.stringify(next));
    } catch {
      Alert.alert(
        "Unable to save history",
        "Check free storage on your device.",
      );
    }
  }
  function open(next?: number) {
    setId(next);
    setSheet(undefined);
    setDraft("");
    setFile(undefined);
    setMode("auto");
  }
  async function attach() {
    try {
      const result = await Picker.getDocumentAsync({
        type: ["application/pdf", "text/plain", "text/markdown"],
        copyToCacheDirectory: true,
      });
      if (result.canceled) return;
      const asset = result.assets[0];
      if (
        !/\.(pdf|md|txt)$/i.test(asset.name) ||
        (asset.size || 0) > 10 * 1024 * 1024
      )
        return Alert.alert("Choose a PDF, TXT or MD file up to 10 MB.");
      setFile(asset);
      if (mode === "image") setMode("auto");
    } catch {
      Alert.alert("Could not open this document.");
    }
  }

  function show(sheet: Sheet) {
    Keyboard.dismiss();
    setSheet(sheet);
  }
  async function send() {
    const question = draft.trim();
    if (!question || busy) return;
    setPending({ question, file: file?.name });
    setDraft("");
    try {
      const next = await ask(chat, question, mode, file);
      if (chat && next.id !== chat.id)
        Alert.alert(
          "New server session",
          "Your previous chat is still on this phone. Reattach documents for further questions.",
        );
      save([next, ...chats.filter((c) => c.id !== next.id)]);
      setId(next.id);
      setFile(undefined);
    } catch (error) {
      setDraft((current) => (current ? question + "\n" + current : question));
      Alert.alert(
        "Message failed",
        error instanceof Error ? error.message : "Please try again.",
      );
    } finally {
      setPending(undefined);
    }
  }
  const documents = mode !== "image" ? chat?.documents : undefined;
  const detail = file?.name || documents?.join(", ");
  const canSend = !busy && !!draft.trim();
  return (
    <SafeAreaView
      edges={["top", "left", "right"]}
      style={[s.fill, { backgroundColor: c.bg }]}
    >
      <StatusBar style={dark ? "light" : "dark"} />
      <Animated.View style={[s.column, insetStyle]}>
        <Animated.View
          style={[s.row, s.clip, { paddingHorizontal: 6 }, headerStyle]}
        >
          <Icon
            name="menu"
            label="Chat history"
            color={c.text}
            disabled={busy}
            action={() => show("History")}
          />
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={"Response mode: " + mode}
            disabled={busy}
            style={[
              s.fill,
              { justifyContent: "center", minHeight: 48, paddingHorizontal: 6 },
            ]}
            onPress={() => show("Response mode")}
          >
            <Text
              numberOfLines={1}
              maxFontSizeMultiplier={1.25}
              style={[s.heading, { color: c.text }]}
            >
              {chat?.title || "DocuMind"}
            </Text>
            <View style={[s.row, { gap: 4 }]}>
              <Text
                numberOfLines={1}
                maxFontSizeMultiplier={1.25}
                style={[
                  s.small,
                  {
                    flexShrink: 1,
                    color: c.accent,
                    textTransform: "capitalize",
                  },
                ]}
              >
                {mode}
              </Text>
              <Feather name="chevron-down" size={14} color={c.accent} />
            </View>
          </Pressable>
          <Icon
            name={dark ? "sun" : "moon"}
            label="Switch theme"
            color={c.muted}
            action={() => {
              const value = dark ? "light" : "dark";
              setTheme(value);
              Storage.setItemSync("theme", value);
            }}
          />
          <Icon
            name="edit"
            label="New chat"
            color={c.text}
            disabled={busy}
            action={() => open()}
          />
        </Animated.View>
        <Conversation
          key={chat?.id ?? "new"}
          turns={chat?.turns}
          pending={pending}
          colors={c}
          choose={choose}
          hasFile={!!file}
        />
        <View
          style={{
            marginHorizontal: 12,
            marginVertical: 8,
            borderRadius: 28,
            backgroundColor: c.surface,
            paddingHorizontal: 4,
            paddingVertical: 4,
          }}
        >
          {!!detail && !pending && (
            <Animated.View
              style={[
                s.row,
                s.clip,
                { gap: 10, paddingHorizontal: 14 },
                detailStyle,
              ]}
            >
              <Feather name="file-text" size={16} color={c.mint} />
              <Text
                numberOfLines={1}
                style={[s.fill, s.small, { color: c.muted }]}
              >
                {file ? detail : "Using " + detail}
              </Text>
            </Animated.View>
          )}
          <View style={[s.row, { alignItems: "flex-end" }]}>
            <Icon
              name={file ? "x" : "paperclip"}
              label={file ? "Remove " + file.name : "Attach document"}
              disabled={busy}
              color={file ? c.accent : c.muted}
              action={file ? () => setFile(undefined) : attach}
            />
            <AnimatedInput
              ref={input}
              multiline
              disableFullscreenUI
              textAlignVertical="top"
              value={draft}
              onChangeText={setDraft}
              accessibilityLabel="Message"
              placeholder={busy ? "Write a follow-up…" : "Message DocuMind"}
              placeholderTextColor={c.muted}
              selectionColor={c.accent}
              style={[
                s.fill,
                {
                  fontSize: 16,
                  lineHeight: 24,
                  paddingHorizontal: 4,
                  paddingVertical: 12,
                  minHeight: 48,
                  color: c.text,
                },
                inputStyle,
              ]}
            />
            <Icon
              name="arrow-up"
              label="Send message"
              disabled={!canSend}
              color={canSend ? c.onAccent : c.muted}
              background={canSend ? c.accent : c.raised}
              action={send}
            />
          </View>
        </View>
      </Animated.View>
      {!!sheet && (
        <Options
          sheet={sheet}
          close={() => setSheet(undefined)}
          colors={c}
          chats={chats}
          open={open}
          remove={(key) => {
            save(chats.filter((x) => x.id !== key));
            if (key === id) open();
          }}
          mode={mode}
          select={(m) => {
            setMode(m);
            setSheet(undefined);
          }}
          hasFile={!!file}
        />
      )}
    </SafeAreaView>
  );
}
