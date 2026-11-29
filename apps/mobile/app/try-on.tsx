import { useState } from "react";
import { ActivityIndicator, Button, Image, ScrollView, StyleSheet, Text, TextInput, View } from "react-native";
import * as ImagePicker from "expo-image-picker";
import type { OutfitSuggestions, TryOnResult } from "@tnc/shared";
import { RequireAuth } from "@/components/RequireAuth";
import { useApi } from "@/lib/api";

function TryOn() {
  const api = useApi();
  const [personUri, setPersonUri] = useState<string | null>(null);
  const [productUrl, setProductUrl] = useState("");
  const [result, setResult] = useState<TryOnResult | null>(null);
  const [suggestions, setSuggestions] = useState<OutfitSuggestions | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function pickPhoto() {
    const res = await ImagePicker.launchImageLibraryAsync({ mediaTypes: ["images"], quality: 0.9 });
    if (!res.canceled && res.assets[0]) setPersonUri(res.assets[0].uri);
  }

  async function run() {
    setBusy(true);
    setError(null);
    try {
      // TODO(TNC): upload personUri to /photos and use the returned id.
      const garment = await api.ingestGarment({ kind: "link", productUrl });
      setResult(await api.tryOn({ personPhotoId: "demo-person", garmentIds: [garment.id], pose: "original", makeup: "none" }));
      setSuggestions(await api.suggest(garment.id));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <ScrollView contentContainerStyle={styles.container}>
      <Button title={personUri ? "Change my photo" : "Pick my photo"} onPress={pickPhoto} />
      {personUri && <Image source={{ uri: personUri }} style={styles.preview} />}
      <TextInput style={styles.input} placeholder="Paste a product link" value={productUrl} onChangeText={setProductUrl} autoCapitalize="none" />
      <Button title="Try it on" onPress={run} disabled={busy || !productUrl} />
      {busy && <ActivityIndicator />}
      {error && <Text style={styles.error}>{error}</Text>}
      {result && <Image source={{ uri: result.imageUrl }} style={styles.preview} />}
      {suggestions?.items.map((item) => (
        <View key={item.kind + item.title} style={styles.card}>
          <Text style={styles.muted}>{item.kind} · {item.season}</Text>
          <Text style={styles.cardTitle}>{item.title}</Text>
          <Text style={styles.muted}>{item.reason}</Text>
        </View>
      ))}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: { padding: 16, gap: 12 },
  input: { borderWidth: 1, borderColor: "#e7e2da", borderRadius: 8, padding: 12 },
  preview: { width: "100%", aspectRatio: 3 / 4, borderRadius: 10 },
  error: { color: "#b4532a" },
  card: { borderWidth: 1, borderColor: "#e7e2da", borderRadius: 10, padding: 12, gap: 4 },
  cardTitle: { fontWeight: "600", fontSize: 16 },
  muted: { color: "#6d675f" },
});

export default function TryOnScreen() {
  return (
    <RequireAuth>
      <TryOn />
    </RequireAuth>
  );
}
