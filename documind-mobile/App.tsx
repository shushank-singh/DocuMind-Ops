import { useRef, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  FlatList,
  Image,
  Keyboard,
  KeyboardAvoidingView,
  Modal,
  Platform,
  Pressable,
  ScrollView,
  Text,
  TextInput,
  View,
  useColorScheme,
} from "react-native";
import { SafeAreaProvider, SafeAreaView } from "react-native-safe-area-context";
import { StatusBar } from "expo-status-bar";
import * as Picker from "expo-document-picker";
import Storage from "expo-sqlite/kv-store";
import Feather from "@expo/vector-icons/Feather";
import { ask, modes, type Chat } from "./chat";

const logo = require("./assets/mark.png");
const row = { flexDirection: "row", alignItems: "center", gap: 10 } as const;
const suggestions = [
  [
    "book-open",
    "Explain a concept",
    "Explain how machine learning works with an everyday example.",
    "learning",
  ],
  [
    "code",
    "Help me code",
    "Show me how to build a simple REST API in Python.",
    "coding",
  ],
  [
    "image",
    "Create an image",
    "Create an image of a floating library above the clouds at sunset.",
    "image",
  ],
] as const;

export default function App() {
  return (
    <SafeAreaProvider>
      <Workspace />
    </SafeAreaProvider>
  );
}

function Workspace() {
  const system = useColorScheme();
  const [theme, setTheme] = useState(() => Storage.getItemSync("theme"));
  const dark = (theme || system) === "dark";
  const bg = dark ? "#151523" : "#F7F7FC",
    panel = dark ? "#222235" : "#FFFFFF",
    ink = dark ? "#F5F4FF" : "#1B1931",
    muted = dark ? "#B3B2CB" : "#63617B",
    accent = dark ? "#B7AAFF" : "#5142D7",
    border = dark ? "#36364B" : "#E4E3EE";
  const [chats, setChats] = useState<Chat[]>(() =>
    JSON.parse(Storage.getItemSync("history") || "[]"),
  );
  const [id, setId] = useState<number>();
  const chat = chats.find((c) => c.id === id);
  const [draft, setDraft] = useState("");
  const [file, setFile] = useState<Picker.DocumentPickerAsset>();
  const [mode, setMode] = useState("auto");
  const [sheet, setSheet] = useState<"History" | "Response mode">();
  const [busy, setBusy] = useState(false);
  const list = useRef<FlatList>(null);
  const input = useRef<React.ComponentRef<typeof TextInput>>(null);
  const card = {
    backgroundColor: panel,
    borderRadius: 20,
    borderWidth: 1,
    borderColor: border,
    padding: 16,
  };
  const label = { color: ink, fontSize: 16, fontWeight: "600" } as const;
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
  async function send() {
    const question = draft.trim();
    if (!question || busy) return;
    Keyboard.dismiss();
    setBusy(true);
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
      setDraft("");
    } catch (error) {
      Alert.alert(
        "Message failed",
        error instanceof Error ? error.message : "Please try again.",
      );
    } finally {
      setBusy(false);
    }
  }
  function icon(
    name: React.ComponentProps<typeof Feather>["name"],
    title: string,
    action: () => void,
    filled = false,
  ) {
    return (
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={title}
        disabled={busy || (filled && !draft.trim())}
        onPress={action}
        style={({ pressed }) => ({
          width: 44,
          height: 44,
          borderRadius: 22,
          alignItems: "center",
          justifyContent: "center",
          backgroundColor: filled ? "#5142D7" : "transparent",
          opacity:
            pressed || busy || (filled && !draft.trim()) ? 0.45 : 1,
        })}
      >
        <Feather name={name} size={21} color={filled ? "white" : ink} />
      </Pressable>
    );
  }
  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: bg }}>
      <StatusBar style={dark ? "light" : "dark"} />
      <KeyboardAvoidingView
        style={{ flex: 1, width: "100%", maxWidth: 780, alignSelf: "center" }}
        behavior={Platform.OS === "ios" ? "padding" : undefined}
      >
        <View
          style={[
            row,
            { padding: 10, borderBottomWidth: 1, borderColor: border },
          ]}
        >
          {icon("menu", "Chat history", () => setSheet("History"))}
          <Text style={[label, { flex: 1, fontSize: 19 }]} numberOfLines={1}>
            {chat?.title || "DocuMind"}
          </Text>
          {icon(dark ? "sun" : "moon", "Switch theme", () => {
            const value = dark ? "light" : "dark";
            setTheme(value);
            Storage.setItemSync("theme", value);
          })}
          {icon("edit", "New chat", () => open())}
        </View>
        <FlatList
          ref={list}
          keyboardShouldPersistTaps="handled"
          data={chat?.turns || []}
          keyExtractor={(_, i) => String(i)}
          contentContainerStyle={{ padding: 20, flexGrow: 1 }}
          onContentSizeChange={() => {
            if (chat || busy) list.current?.scrollToEnd({ animated: false });
          }}
          ListEmptyComponent={
            busy ? undefined : (
              <View style={{ gap: 12, paddingTop: 28 }}>
                <Image
                  source={logo}
                  style={{ width: 64, height: 64, borderRadius: 19 }}
                />
                <Text
                  style={{
                    color: ink,
                    fontSize: 32,
                    fontWeight: "700",
                    letterSpacing: -1,
                  }}
                >
                  What’s on your mind?
                </Text>
                <Text
                  style={{
                    color: muted,
                    fontSize: 16,
                    lineHeight: 23,
                    marginBottom: 12,
                  }}
                >
                  Ask a question or attach a document to explore it together.
                </Text>
                {suggestions.map(([glyph, title, prompt, style]) => (
                  <Pressable
                    key={title}
                    onPress={() => {
                      setDraft(prompt);
                      setMode(style);
                      if (style === "image") setFile(undefined);
                      input.current?.focus();
                    }}
                    style={[card, row]}
                  >
                    <Feather name={glyph} color={accent} size={20} />
                    <Text style={[label, { flex: 1 }]}>{title}</Text>
                    <Feather name="arrow-up-right" color={muted} size={18} />
                  </Pressable>
                ))}
              </View>
            )
          }
          renderItem={({ item }) => (
            <View style={{ gap: 12, marginBottom: 26 }}>
              <View
                style={{
                  alignSelf: "flex-end",
                  backgroundColor: "#5142D7",
                  borderRadius: 20,
                  padding: 14,
                  maxWidth: "88%",
                }}
              >
                {item.file && (
                  <Text style={{ color: "#DFDCFF" }}>{item.file}</Text>
                )}
                <Text
                  selectable
                  style={{ fontSize: 16, color: "white", lineHeight: 23 }}
                >
                  {item.question}
                </Text>
              </View>
              <View style={row}>
                <Image
                  source={logo}
                  style={{ height: 26, width: 26, borderRadius: 8 }}
                />
                <Text style={label}>DocuMind</Text>
              </View>
              <Text
                selectable
                style={{ fontSize: 16, lineHeight: 25, color: ink }}
              >
                {item.answer}
              </Text>
              {item.image && (
                <Image
                  source={{ uri: item.image }}
                  resizeMode="contain"
                  style={{ width: "100%", aspectRatio: 1, borderRadius: 18 }}
                />
              )}
            </View>
          )}
          ListFooterComponent={
            busy ? (
              <View style={[row, { paddingVertical: 16 }]}>
                <ActivityIndicator color={accent} />
                <Text style={{ color: muted }}>Working on your request…</Text>
              </View>
            ) : undefined
          }
        />
        <View style={[card, { margin: 12, padding: 10 }]}>
          {!!chat?.documents.length && mode !== "image" && (
            <Text numberOfLines={1} style={{ color: accent }}>
              Using {chat.documents.join(", ")}
            </Text>
          )}
          {file && (
            <View style={row}>
              <Text numberOfLines={1} style={{ flex: 1, color: accent }}>
                {file.name}
              </Text>
              {icon("x", "Remove attachment", () => setFile(undefined))}
            </View>
          )}
          <TextInput
            ref={input}
            multiline
            editable={!busy}
            value={draft}
            onChangeText={setDraft}
            accessibilityLabel="Message"
            placeholder="Message DocuMind…"
            placeholderTextColor={muted}
            style={{
              padding: 10,
              fontSize: 17,
              color: ink,
              maxHeight: 130,
              minHeight: 48,
            }}
          />
          <View style={row}>
            {icon("paperclip", "Attach document", attach)}
            <Pressable
              disabled={busy}
              style={[
                row,
                { padding: 10, backgroundColor: bg, borderRadius: 22 },
              ]}
              onPress={() => setSheet("Response mode")}
            >
              <Text
                style={{
                  color: accent,
                  textTransform: "capitalize",
                  fontWeight: "600",
                }}
              >
                {mode}
              </Text>
              <Feather name="chevron-down" color={accent} />
            </Pressable>
            <View style={{ flex: 1 }} />
            {icon("arrow-up", "Send message", send, true)}
          </View>
        </View>
      </KeyboardAvoidingView>
      <Modal
        visible={!!sheet}
        transparent
        animationType="slide"
        onRequestClose={() => setSheet(undefined)}
      >
        <View
          style={{
            flex: 1,
            justifyContent: "flex-end",
            backgroundColor: "#08081B66",
          }}
        >
          <Pressable
            accessibilityLabel="Dismiss"
            style={{ flex: 1 }}
            onPress={() => setSheet(undefined)}
          />
          <View style={[card, { maxHeight: "80%", paddingBottom: 40 }]}>
            <View style={row}>
              <Text style={[label, { flex: 1, fontSize: 22 }]}>{sheet}</Text>
              {icon("x", "Close", () => setSheet(undefined))}
            </View>
            <ScrollView>
              {sheet === "History" ? (
                <>
                  <Text style={{ color: muted, marginVertical: 15 }}>
                    {chats.length
                      ? "Saved on this device"
                      : "No chats on this device yet."}
                  </Text>
                  {chats.map((c) => (
                    <View key={c.id} style={row}>
                      <Pressable
                        style={{ flex: 1, paddingVertical: 14 }}
                        onPress={() => open(c.id)}
                      >
                        <Text numberOfLines={1} style={label}>
                          {c.title}
                        </Text>
                      </Pressable>
                      {icon("trash-2", "Remove from device", () =>
                        Alert.alert(
                          "Remove local history?",
                          "The server copy will remain.",
                          [
                            { text: "Cancel" },
                            {
                              text: "Remove",
                              style: "destructive",
                              onPress: () => {
                                save(chats.filter((x) => x.id !== c.id));
                                if (c.id === id) open();
                              },
                            },
                          ],
                        ),
                      )}
                    </View>
                  ))}
                </>
              ) : (
                modes
                  .filter((m) => !file || m !== "image")
                  .map((m) => (
                    <Pressable
                      key={m}
                      style={[row, { paddingVertical: 15 }]}
                      onPress={() => {
                        setMode(m);
                        setSheet(undefined);
                      }}
                    >
                      <Text
                        style={[
                          label,
                          { flex: 1, textTransform: "capitalize" },
                        ]}
                      >
                        {m}
                      </Text>
                      {m === mode && (
                        <Feather name="check" color={accent} size={20} />
                      )}
                    </Pressable>
                  ))
              )}
            </ScrollView>
          </View>
        </View>
      </Modal>
    </SafeAreaView>
  );
}
