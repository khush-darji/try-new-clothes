import { ApiError, type BodyProfile, type Usage } from "@tnc/shared";
import { useEffect, useState } from "react";
import { useRouter } from "expo-router";
import { Alert, Button, ScrollView, StyleSheet, Text, TextInput, View } from "react-native";
import { RequireAuth } from "@/components/RequireAuth";
import { useApi } from "@/lib/api";

type Field = "heightCm" | "chestCm" | "waistCm" | "hipCm";
const FIELDS: Array<{ key: Field; label: string }> = [
  { key: "heightCm", label: "Height (cm)" },
  { key: "chestCm", label: "Chest (cm)" },
  { key: "waistCm", label: "Waist (cm)" },
  { key: "hipCm", label: "Hip (cm)" },
];

const toForm = (p: BodyProfile): Record<Field, string> => ({
  heightCm: p.heightCm?.toString() ?? "",
  chestCm: p.measurements.chestCm?.toString() ?? "",
  waistCm: p.measurements.waistCm?.toString() ?? "",
  hipCm: p.measurements.hipCm?.toString() ?? "",
});
const num = (v: string) => (v.trim() === "" ? null : Number(v.replace(",", ".")));

function Profile() {
  const api = useApi();
  const router = useRouter();

  function confirmDelete() {
    Alert.alert(
      "Delete my account?",
      "Permanently deletes your photos, measurements, garments, try-ons, saved looks and AR/VR exports.",
      [
        { text: "Cancel", style: "cancel" },
        {
          text: "Delete everything",
          style: "destructive",
          onPress: async () => {
            await api.deleteAccount();
            router.replace("/");
          },
        },
      ],
    );
  }
  const [form, setForm] = useState<Record<Field, string>>({ heightCm: "", chestCm: "", waistCm: "", hipCm: "" });
  const [status, setStatus] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [usage, setUsage] = useState<Usage | null>(null);

  useEffect(() => {
    api.usage().then(setUsage).catch(() => setUsage(null));
  }, [api]);

  useEffect(() => {
    api.getBodyProfile().then((p) => setForm(toForm(p))).catch((e: unknown) => setError(String(e)));
  }, [api]);

  async function save() {
    setBusy(true);
    setStatus(null);
    setError(null);
    try {
      const saved = await api.saveBodyProfile({
        heightCm: num(form.heightCm),
        measurements: { chestCm: num(form.chestCm), waistCm: num(form.waistCm), hipCm: num(form.hipCm) },
      });
      setForm(toForm(saved));
      setStatus("Profile saved");
    } catch (e) {
      setError(
        e instanceof ApiError && e.status === 422
          ? "Please check the values: height 50–272 cm, measurements 30–300 cm."
          : String(e),
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <ScrollView contentContainerStyle={styles.container}>
      <Text style={styles.muted}>
        Optional. Try-on and AR use these to keep your size exactly as it is. We never change your body size or comment
        on it.
      </Text>
      {FIELDS.map((f) => (
        <View key={f.key} style={{ gap: 4 }}>
          <Text>{f.label}</Text>
          <TextInput
            style={styles.input}
            keyboardType="decimal-pad"
            value={form[f.key]}
            onChangeText={(v) => setForm({ ...form, [f.key]: v })}
            accessibilityLabel={f.label}
            testID={`profile-${f.key}`}
          />
        </View>
      ))}
      <Button title="Save profile" onPress={save} disabled={busy} />
      {status && <Text style={styles.ok}>{status}</Text>}
      {error && <Text style={styles.error}>{error}</Text>}
      {usage && (
        <View style={{ marginTop: 24, gap: 4 }}>
          <Text style={{ fontWeight: "700" }}>My usage</Text>
          <Text style={styles.muted}>
            Try-ons this hour: {usage.tryOn.usedLastHour} of {usage.tryOn.limitPerHour}
          </Text>
          <Text style={styles.muted}>
            Style suggestions this hour: {usage.suggestions.usedLastHour} of {usage.suggestions.limitPerHour}
          </Text>
        </View>
      )}
      <View style={{ marginTop: 24, gap: 8 }}>
        <Text style={styles.muted}>Permanently delete your account and all your data.</Text>
        <Button title="Delete my account" color="#9b1c1c" onPress={confirmDelete} testID="delete-account" />
      </View>
    </ScrollView>
  );
}

export default function ProfileScreen() {
  return (
    <RequireAuth>
      <Profile />
    </RequireAuth>
  );
}

const styles = StyleSheet.create({
  container: { padding: 16, gap: 12 },
  input: { borderWidth: 1, borderColor: "#e7e2da", borderRadius: 8, padding: 12, fontSize: 16 },
  muted: { color: "#6d675f" },
  ok: { color: "#2e7d32", fontWeight: "600" },
  error: { color: "#b4532a" },
});
