// Heights are in native layout points. The controller reports a negative translation.
export function chatLayout(
  windowHeight: number,
  top: number,
  bottom: number,
  translation: number,
) {
  "worklet";
  const inset = Math.max(bottom, -translation);
  const available = Math.max(0, windowHeight - top - inset);
  // Keep the composer usable in landscape. Collapse secondary chrome first.
  const header = Math.min(60, Math.max(0, available - 136));
  const details = Math.min(48, Math.max(0, available - 196));
  const inputLimit = Math.min(
    144,
    Math.max(48, (available - header - details - 20) * 0.42),
  );
  return { inset, header, details, inputLimit };
}
