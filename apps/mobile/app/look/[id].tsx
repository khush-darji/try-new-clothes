import type { LookDetail, Pose } from "@tnc/shared";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { Alert, Button, Image, Linking, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from "react-native";
import { RequireAuth } from "@/components/RequireAuth";
import { useApi } from "@/lib/api";

const POSES: Array<[Pose, string]> = [
  ["standing-front", "front"],
  ["standing-3q", "three-quarter"],
  ["walking", "walking"],
  ["sitting", "sitting"],
];

function Look() {
  const api = useApi();
  const router = useRouter();
  const { id } = useLocalSearchParams<{ id: string }>();
  const [detail, setDetail] = useState<LookDetail | null>(null);
  const [name, setName] = useState("");
  const [pose, setPose] = useState<Pose>("walking");
  const [status, setStatus] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const show = (d: LookDetail) => {
    setDetail(d);
    setName(d.look.name);
  };
  useEffect(() => {
    api.getLook(id).then(show).catch((e: unknown) => setStatus(String(e)));
  }, [api, id]);

  async function act(fn: () => Promise<LookDetail>, done: string) {
    setBusy(true);
    try {
      show(await fn());
      setStatus(done);
    } catch (e) {
      setStatus(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  function confirmDelete() {
    Alert.alert("Delete this look?", "Its renders and AR/VR exports are deleted too.", [
      { text: "Cancel", style: "cancel" },
      { text: "Delete", style: "destructive", onPress: async () => { await api.deleteLook(id); router.back(); } },
    ]);
  }

  if (!detail) return <Text style={[styles.muted, { padding: 16 }]}>{status ?? "Loading…"}</Text>;
  const { look, garments, tryOns } = detail;

  return (
    <ScrollView contentContainerStyle={styles.container}>
      <Text style={styles.heading}>{look.name}</Text>
      <Text style={styles.muted}>
        {look.season === "all" ? "all seasons" : look.season}
        {look.occasion ? ` · ${look.occasion}` : ""} · AR/VR export: {look.export?.status ?? "not started"}
      </Text>

      <ScrollView horizontal contentContainerStyle={{ gap: 8 }}>
        {tryOns.map((r) => (
          <View key={r.id} style={{ gap: 4 }}>
            <Image source={{ uri: r.imageUrl }} style={styles.render} accessibilityLabel={`Render, pose ${r.request.pose}`} />
            <Text style={styles.muted}>{r.request.pose}</Text>
          </View>
        ))}
      </ScrollView>
      <Text testID="render-count" style={styles.muted}>{tryOns.length} {tryOns.length === 1 ? "render" : "renders"}</Text>

      <Text style={styles.section}>Items</Text>
      {garments.map((g) => (
        <View key={g.id} style={styles.row}>
          <Text style={{ flex: 1 }}>{g.title ?? "Untitled garment"} ({g.category})</Text>
          {g.productUrl && (
            <Pressable onPress={() => Linking.openURL(g.productUrl!)} accessibilityRole="link">
              <Text style={styles.link}>View in shop</Text>
            </Pressable>
          )}
        </View>
      ))}

      <Text style={styles.section}>Rename</Text>
      <TextInput style={styles.input} value={name} onChangeText={setName} testID="look-rename" />
      <Button title="Save name" disabled={busy} onPress={() => act(() => api.updateLook(id, { name }), "Saved")} />

      <Text style={styles.section}>Re-render with a new pose</Text>
      <View style={styles.chips}>
        {POSES.map(([value, label]) => (
          <Pressable key={value} onPress={() => setPose(value)} testID={`pose-${value}`}
            style={[styles.chip, pose === value && styles.chipActive]}>
            <Text style={pose === value ? styles.chipTextActive : undefined}>{label}</Text>
          </Pressable>
        ))}
      </View>
      <Button title="Re-render" disabled={busy} onPress={() => act(() => api.rerenderLook(id, pose), "New render added")} />

      <View style={{ marginTop: 16 }}>
        <Button title="Delete look" color="#9b1c1c" onPress={confirmDelete} />
      </View>
      {status && <Text style={styles.muted}>{status}</Text>}
    </ScrollView>
  );
}

export default function LookScreen() {
  return (
    <RequireAuth>
      <Look />
    </RequireAuth>
  );
}

const styles = StyleSheet.create({
  container: { padding: 16, gap: 10 },
  heading: { fontSize: 22, fontWeight: "700" },
  section: { fontSize: 16, fontWeight: "600", marginTop: 8 },
  muted: { color: "#6d675f" },
  render: { width: 140, height: 186, borderRadius: 8, backgroundColor: "#efe9e1" },
  row: { flexDirection: "row", alignItems: "center", gap: 8 },
  link: { color: "#b4532a", fontWeight: "600" },
  input: { borderWidth: 1, borderColor: "#e7e2da", borderRadius: 8, padding: 12 },
  chips: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  chip: { borderWidth: 1, borderColor: "#e7e2da", borderRadius: 999, paddingHorizontal: 12, paddingVertical: 6 },
  chipActive: { backgroundColor: "#b4532a", borderColor: "#b4532a" },
  chipTextActive: { color: "#fff", fontWeight: "600" },
});
