import { memo, useMemo, useRef, useState } from "react";
import {
  ActivityIndicator,
  FlatList,
  Image,
  ScrollView,
  Text,
  View,
  Pressable,
} from "react-native";
import Feather from "@expo/vector-icons/Feather";
import type { Turn } from "./chat";
import { type Colors, Icon, mark, styles as s } from "./ui";

const starters = [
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

function Welcome({
  colors: c,
  choose,
  hasFile,
}: {
  colors: Colors;
  choose: (text: string, mode: string) => void;
  hasFile: boolean;
}) {
  return (
    <ScrollView
      keyboardShouldPersistTaps="handled"
      contentContainerStyle={{
        flexGrow: 1,
        justifyContent: "center",
        paddingHorizontal: 24,
        paddingVertical: 18,
      }}
    >
      <View style={{ width: "100%", maxWidth: 440, alignSelf: "center" }}>
        <Image
          source={mark}
          style={{ width: 54, height: 54, borderRadius: 17, marginBottom: 20 }}
        />
        <Text
          style={{
            fontSize: 31,
            fontWeight: "700",
            letterSpacing: -1.1,
            color: c.text,
          }}
        >
          What’s on your mind?
        </Text>
        <Text
          style={[s.body, { color: c.muted, marginTop: 8, marginBottom: 24 }]}
        >
          {hasFile
            ? "Ask a question about your document."
            : "Start with a question or attach a document."}
        </Text>
        {starters
          .filter((x) => !hasFile || x[3] !== "image")
          .map(([icon, title, prompt, mode], i) => (
            <Pressable
              key={mode}
              accessibilityRole="button"
              onPress={() => choose(prompt, mode)}
              style={({ pressed }) => [
                s.row,
                {
                  gap: 14,
                  minHeight: 60,
                  borderRadius: 18,
                  backgroundColor: pressed ? c.surface : undefined,
                },
              ]}
            >
              <View
                style={[
                  s.center,
                  {
                    width: 38,
                    height: 38,
                    backgroundColor: c.surface,
                    borderRadius: 14,
                  },
                ]}
              >
                <Feather
                  name={icon}
                  size={18}
                  color={i === 1 ? c.mint : c.accent}
                />
              </View>
              <Text
                style={[s.body, s.fill, { color: c.text, fontWeight: "500" }]}
              >
                {title}
              </Text>
              <Feather name="arrow-up-left" size={17} color={c.muted} />
            </Pressable>
          ))}
      </View>
    </ScrollView>
  );
}

type Row = Pending & Partial<Pick<Turn, "answer" | "image">>;
const Message = memo(function Message({
  item,
  colors: c,
}: {
  item: Row;
  colors: Colors;
}) {
  return (
    <View style={{ gap: 14, marginVertical: 14 }}>
      <View
        style={{
          alignSelf: "flex-end",
          backgroundColor: c.bubble,
          borderRadius: 22,
          borderBottomRightRadius: 7,
          paddingVertical: 11,
          paddingHorizontal: 16,
          maxWidth: "88%",
        }}
      >
        {!!item.file && (
          <Text
            numberOfLines={1}
            style={[s.small, { color: c.accent, marginBottom: 5 }]}
          >
            {item.file}
          </Text>
        )}
        <Text selectable style={[s.body, { color: c.text }]}>
          {item.question}
        </Text>
      </View>
      <View style={[s.row, { gap: 9 }]}>
        <Image
          source={mark}
          style={{ height: 24, width: 24, borderRadius: 8 }}
        />
        <Text style={{ fontSize: 14, fontWeight: "600", color: c.text }}>
          DocuMind
        </Text>
        {item.answer === undefined && (
          <ActivityIndicator
            color={c.accent}
            accessibilityLabel="Preparing reply"
          />
        )}
      </View>
      {item.answer !== undefined && (
        <Text selectable style={[s.body, { color: c.text }]}>
          {item.answer}
        </Text>
      )}
      {!!item.image && (
        <Image
          source={{ uri: item.image }}
          resizeMode="contain"
          accessibilityLabel="Generated image"
          style={{ width: "100%", aspectRatio: 1, borderRadius: 18 }}
        />
      )}
    </View>
  );
});

const anchor = { minIndexForVisible: 0, autoscrollToTopThreshold: 80 };
export type Pending = Pick<Turn, "question" | "file">;
export const Conversation = memo(function Conversation({
  turns,
  pending,
  colors,
  choose,
  hasFile,
}: {
  turns?: Turn[];
  pending?: Pending;
  colors: Colors;
  choose: (text: string, mode: string) => void;
  hasFile: boolean;
}) {
  const list = useRef<FlatList<Row>>(null);
  const [away, setAway] = useState(false);
  // Offset zero is the latest turn. Native anchoring keeps older rows stable during resize.
  const data = useMemo<Row[]>(
    () =>
      pending
        ? [pending, ...(turns || []).slice().reverse()]
        : (turns || []).slice().reverse(),
    [turns, pending],
  );
  if (!data.length)
    return <Welcome colors={colors} choose={choose} hasFile={hasFile} />;
  return (
    <View style={s.fill}>
      <FlatList
        ref={list}
        inverted
        data={data}
        maintainVisibleContentPosition={anchor}
        contentContainerStyle={{
          flexGrow: 1,
          justifyContent: "flex-end",
          paddingHorizontal: 20,
          paddingVertical: 6,
        }}
        keyExtractor={(_, i) => String(data.length - i)}
        renderItem={({ item }) => <Message item={item} colors={colors} />}
        keyboardShouldPersistTaps="handled"
        keyboardDismissMode="on-drag"
        onScroll={({ nativeEvent: e }) => {
          const next = e.contentOffset.y > 80;
          if (next !== away) setAway(next);
        }}
        scrollEventThrottle={64}
      />
      {away && (
        <View style={{ position: "absolute", bottom: 8, alignSelf: "center" }}>
          <Icon
            name="arrow-down"
            label="Jump to latest message"
            color={colors.text}
            background={colors.raised}
            action={() =>
              list.current?.scrollToOffset({ offset: 0, animated: true })
            }
          />
        </View>
      )}
    </View>
  );
});
