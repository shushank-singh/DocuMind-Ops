import { Alert, Modal, FlatList, Pressable, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import Feather from "@expo/vector-icons/Feather";
import { modes, type Chat } from "./chat";
import { type Colors, Icon, styles as s } from "./ui";

export type Sheet = "History" | "Response mode";
export function Options({
  sheet,
  close,
  colors: c,
  chats,
  open,
  remove,
  mode,
  select,
  hasFile,
}: {
  sheet: Sheet;
  close: () => void;
  colors: Colors;
  chats: Chat[];
  open: (id: number) => void;
  remove: (id: number) => void;
  mode: string;
  select: (m: string) => void;
  hasFile: boolean;
}) {
  return (
    <Modal
      transparent
      visible
      animationType="slide"
      onRequestClose={close}
      statusBarTranslucent
      navigationBarTranslucent
    >
      <SafeAreaView
        style={{
          flex: 1,
          backgroundColor: "#05070B88",
          justifyContent: "flex-end",
        }}
        edges={["top", "left", "right"]}
      >
        <Pressable
          accessibilityLabel="Dismiss"
          style={s.fill}
          onPress={close}
        />
        <SafeAreaView
          edges={["bottom"]}
          style={{
            backgroundColor: c.surface,
            maxHeight: "88%",
            borderTopLeftRadius: 28,
            borderTopRightRadius: 28,
            paddingHorizontal: 18,
            paddingTop: 10,
            width: "100%",
            maxWidth: 760,
            alignSelf: "center",
          }}
        >
          <View
            style={{
              height: 4,
              width: 36,
              alignSelf: "center",
              borderRadius: 2,
              backgroundColor: c.raised,
            }}
          />
          <View style={[s.row, { paddingLeft: 8 }]}>
            <Text style={[s.fill, s.heading, { color: c.text }]}>{sheet}</Text>
            <Icon name="x" label="Close" color={c.text} action={close} />
          </View>
          {sheet === "History" ? (
            <FlatList
              data={chats}
              keyExtractor={(item) => String(item.id)}
              ListHeaderComponent={
                <Text style={[s.small, { color: c.muted, margin: 8 }]}>
                  {chats.length
                    ? "Saved on this device"
                    : "No chats on this device yet."}
                </Text>
              }
              renderItem={({ item }) => (
                <View style={[s.row, { paddingLeft: 8 }]}>
                  <Pressable
                    accessibilityRole="button"
                    style={[s.fill, s.row, { gap: 12, minHeight: 56 }]}
                    onPress={() => open(item.id)}
                  >
                    <Feather name="message-circle" size={17} color={c.muted} />
                    <Text
                      style={[s.fill, s.body, { color: c.text }]}
                      numberOfLines={1}
                    >
                      {item.title}
                    </Text>
                  </Pressable>
                  <Icon
                    name="trash-2"
                    label={"Remove " + item.title + " from device"}
                    color={c.muted}
                    action={() =>
                      Alert.alert(
                        "Remove local history?",
                        "The server copy will remain.",
                        [
                          { text: "Cancel" },
                          {
                            text: "Remove",
                            style: "destructive",
                            onPress: () => remove(item.id),
                          },
                        ],
                      )
                    }
                  />
                </View>
              )}
            />
          ) : (
            <FlatList
              data={modes.filter((m) => !hasFile || m !== "image")}
              keyExtractor={(m) => m}
              renderItem={({ item }) => (
                <Pressable
                  accessibilityRole="radio"
                  accessibilityState={{ checked: item === mode }}
                  style={({ pressed }) => [
                    s.row,
                    {
                      minHeight: 52,
                      paddingHorizontal: 14,
                      borderRadius: 16,
                      backgroundColor:
                        pressed || item === mode ? c.raised : undefined,
                    },
                  ]}
                  onPress={() => select(item)}
                >
                  <Text
                    style={[
                      s.body,
                      s.fill,
                      {
                        color: item === mode ? c.accent : c.text,
                        textTransform: "capitalize",
                      },
                    ]}
                  >
                    {item}
                  </Text>
                  {item === mode && (
                    <Feather name="check" color={c.accent} size={21} />
                  )}
                </Pressable>
              )}
            />
          )}
        </SafeAreaView>
      </SafeAreaView>
    </Modal>
  );
}
