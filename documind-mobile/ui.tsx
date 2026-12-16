import { Pressable, StyleSheet } from "react-native";
import Feather from "@expo/vector-icons/Feather";

export const darkColors = {
  bg: "#101215",
  surface: "#1D2025",
  raised: "#292D34",
  text: "#F3F4F7",
  muted: "#ACB2BF",
  accent: "#B6ADFF",
  onAccent: "#221B47",
  bubble: "#27263B",
  mint: "#83DACA",
};
export type Colors = typeof darkColors;
export const lightColors: Colors = {
  bg: "#FAFAFC",
  surface: "#EFEFF5",
  raised: "#E2E3ED",
  text: "#191B25",
  muted: "#555C6C",
  accent: "#5142C3",
  onAccent: "#FFFFFF",
  bubble: "#EAE7FF",
  mint: "#146B61",
};
export const mark = require("./assets/mark.png");
export const styles = StyleSheet.create({
  row: { flexDirection: "row", alignItems: "center" },
  center: { alignItems: "center", justifyContent: "center" },
  fill: { flex: 1 },
  column: { flex: 1, width: "100%", maxWidth: 760, alignSelf: "center" },
  heading: { fontSize: 18, fontWeight: "600", letterSpacing: -0.4 },
  body: { fontSize: 16, lineHeight: 25 },
  small: { fontSize: 13, fontWeight: "500" },
  icon: {
    width: 48,
    height: 48,
    alignItems: "center",
    justifyContent: "center",
    borderRadius: 24,
  },
  clip: { overflow: "hidden" },
});
export function Icon({
  name,
  label,
  action,
  color,
  disabled = false,
  background,
}: {
  name: React.ComponentProps<typeof Feather>["name"];
  label: string;
  action: () => void;
  color: string;
  disabled?: boolean;
  background?: string;
}) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      accessibilityState={{ disabled }}
      disabled={disabled}
      onPress={action}
      style={({ pressed }) => [
        styles.icon,
        {
          opacity: disabled ? 0.48 : pressed ? 0.65 : 1,
          backgroundColor: background,
        },
      ]}
    >
      <Feather name={name} size={21} color={color} />
    </Pressable>
  );
}
