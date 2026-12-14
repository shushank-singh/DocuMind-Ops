import type { DocumentPickerAsset } from "expo-document-picker";

const origin = (
  process.env.EXPO_PUBLIC_API_URL || "https://documind-ops.onrender.com"
).replace(/\/+$/, "");
export const modes = [
  "auto",
  "learning",
  "coding",
  "math",
  "creative",
  "research",
  "interview",
  "general",
  "image",
];
export type Turn = {
  question: string;
  file?: string;
  answer: string;
  image?: string;
};
export type Chat = {
  id: number;
  title: string;
  turns: Turn[];
  documents: string[];
};

export async function ask(
  chat: Chat | undefined,
  question: string,
  mode: string,
  file?: DocumentPickerAsset,
): Promise<Chat> {
  const form = new FormData();
  form.append("content", question);
  form.append("response_mode", mode === "image" ? "auto" : mode);
  form.append(
    "mode",
    mode === "image"
      ? "image"
      : file || chat?.documents.length
        ? "rag"
        : "chat",
  );
  if (file)
    form.append("file", {
      uri: file.uri,
      type: file.mimeType || "application/octet-stream",
      name: file.name,
    } as any);
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 150000);
  try {
    const res = await fetch(origin + "/chats/" + (chat?.id ?? 0) + "/send", {
      method: "POST",
      body: form,
      headers: { Accept: "application/json" },
      credentials: "include",
      signal: controller.signal,
    });
    const data = await res.json().catch(() => null);
    if (!res.ok)
      throw new Error(
        typeof data?.detail === "string"
          ? data.detail
          : data?.error || "Request failed (" + res.status + ").",
      );
    if (!Number.isInteger(data?.chat_id) || typeof data.reply !== "string")
      throw new Error("Unexpected server response. Check the DocuMind URL.");
    const turn = {
      question,
      file: file?.name,
      answer: data.reply,
      image: data.image?.url?.startsWith("/images/")
        ? origin + data.image.url
        : undefined,
    };
    // A new server ID indicates that the previous session is no longer available.
    const previous = chat?.id === data.chat_id ? (chat?.turns ?? []) : [];
    return {
      id: data.chat_id,
      title: data.title || question.slice(0, 40),
      documents: data.documents || [],
      turns: [...previous, turn],
    };
  } catch (error) {
    if (controller.signal.aborted)
      throw new Error(
        "DocuMind took too long. Check your connection and try again.",
      );
    throw error;
  } finally {
    clearTimeout(timer);
  }
}
