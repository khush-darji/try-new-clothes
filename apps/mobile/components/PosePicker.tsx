import { Pressable, StyleSheet, Text, View } from "react-native";
import { POSE_BODY_NOTE, POSE_OPTIONS, type Pose } from "@tnc/shared";

/** Pose picker (TNC-27): glyph cards, "Keep my pose" first, body-size note underneath. */
export function PosePicker({ value, onChange }: { value: Pose; onChange: (p: Pose) => void }) {
  return (
    <View style={{ gap: 8 }}>
      <View style={styles.row}>
        {POSE_OPTIONS.map((o) => (
          <Pressable key={o.value} onPress={() => onChange(o.value)} testID={`try-pose-${o.value}`}
            accessibilityRole="radio" accessibilityState={{ selected: value === o.value }}
            style={[styles.card, value === o.value && styles.active]}>
            <Text style={{ fontSize: 24 }}>{o.glyph}</Text>
            <Text style={{ fontSize: 12, color: value === o.value ? "#fff" : "#111" }}>{o.label}</Text>
          </Pressable>
        ))}
      </View>
      <Text style={{ fontSize: 12, color: "#6b6b6b" }}>{POSE_BODY_NOTE}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  card: { borderWidth: 1, borderColor: "#e7e2da", borderRadius: 12, padding: 8, alignItems: "center", width: 104, gap: 2 },
  active: { backgroundColor: "#111", borderColor: "#111" },
});
