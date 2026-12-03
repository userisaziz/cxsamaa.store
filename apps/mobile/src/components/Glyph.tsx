import { View } from "react-native";

export type GlyphName = "record" | "stop" | "pause" | "list" | "mic" | "person";

/** Small icons drawn from plain shapes, so the app needs no icon font. */
export function Glyph({ name, color, size = 20 }: { name: GlyphName; color: string; size?: number }) {
  const box = { width: size, height: size, alignItems: "center", justifyContent: "center" } as const;
  switch (name) {
    case "record":
      return <View style={[box]}><View style={{ width: size * 0.7, height: size * 0.7, borderRadius: size, backgroundColor: color }} /></View>;
    case "stop":
      return <View style={[box]}><View style={{ width: size * 0.6, height: size * 0.6, borderRadius: 3, backgroundColor: color }} /></View>;
    case "pause":
      return (
        <View style={[box, { flexDirection: "row", gap: size * 0.18 }]}>
          <View style={{ width: size * 0.2, height: size * 0.7, borderRadius: 2, backgroundColor: color }} />
          <View style={{ width: size * 0.2, height: size * 0.7, borderRadius: 2, backgroundColor: color }} />
        </View>
      );
    case "list":
      return (
        <View style={[box, { gap: size * 0.16 }]}>
          {[0, 1, 2].map((i) => <View key={i} style={{ width: size * 0.7, height: 2, borderRadius: 1, backgroundColor: color }} />)}
        </View>
      );
    case "mic":
      return (
        <View style={[box, { gap: 2 }]}>
          <View style={{ width: size * 0.36, height: size * 0.56, borderRadius: size, backgroundColor: color }} />
          <View style={{ width: size * 0.6, height: size * 0.2, borderBottomLeftRadius: size, borderBottomRightRadius: size, borderWidth: 2, borderTopWidth: 0, borderColor: color }} />
        </View>
      );
    case "person":
      return (
        <View style={[box, { gap: 2 }]}>
          <View style={{ width: size * 0.34, height: size * 0.34, borderRadius: size, backgroundColor: color }} />
          <View style={{ width: size * 0.7, height: size * 0.34, borderTopLeftRadius: size, borderTopRightRadius: size, backgroundColor: color }} />
        </View>
      );
  }
}
