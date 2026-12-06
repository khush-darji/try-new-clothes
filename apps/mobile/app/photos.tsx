import type { PersonPhoto } from "@tnc/shared";
import * as ImagePicker from "expo-image-picker";
import { useCallback, useEffect, useState } from "react";
import { ActivityIndicator, Image, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { RequireAuth } from "@/components/RequireAuth";
import { useApi } from "@/lib/api";

const MIME_BY_EXT: Record<string, string> = { jpg: "image/jpeg", jpeg: "image/jpeg", png: "image/png", webp: "image/webp" };

function Btn({ label, onPress, testID, disabled }: { label: string; onPress: () => void; testID?: string; disabled?: boolean }) {
  return (
    <Pressable accessibilityRole="button" testID={testID} disabled={disabled} onPress={onPress} style={styles.btn}>
      <Text style={styles.btnText}>{label}</Text>
    </Pressable>
  );
}

/** TNC-12: upload several photos of yourself, pick the default for try-on, delete any. */
function Photos() {
  const api = useApi();
  const [photos, setPhotos] = useState<PersonPhoto[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    api.listPhotos().then(setPhotos).catch((e) => setError(String(e)));
  }, [api]);
  useEffect(load, [load]);

  async function run(action: () => Promise<unknown>) {
    setError(null);
    setBusy(true);
    try {
      await action();
      load();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  async function pick(source: "camera" | "library") {
    setError(null);
    const options: ImagePicker.ImagePickerOptions = { mediaTypes: ["images"], quality: 0.9 };
    if (source === "camera") {
      const perm = await ImagePicker.requestCameraPermissionsAsync();
      if (!perm.granted) return setError("Allow camera access in Settings to take a photo, or choose one from your gallery.");
    }
    const res = source === "camera" ? await ImagePicker.launchCameraAsync(options) : await ImagePicker.launchImageLibraryAsync(options);
    const asset = !res.canceled ? res.assets[0] : undefined;
    if (!asset) return;
    await run(async () => {
      const ext = asset.uri.split("?")[0].split(".").pop()?.toLowerCase() ?? "";
      const blob = await (await fetch(asset.uri)).blob();
      await api.uploadPhoto(blob, asset.mimeType ?? MIME_BY_EXT[ext] ?? "image/jpeg");
    });
  }

  return (
    <ScrollView contentContainerStyle={styles.page}>
      <Text style={styles.muted}>
        Your default photo is the one we dress in try-on. Your face and body stay exactly as they are.
      </Text>
      <Text style={styles.title}>For the best result</Text>
      <Text style={styles.muted}>Full body, head to feet · good, even light · only you in the photo · fitted clothes.</Text>
      <View style={styles.row}>
        <Btn label="Take a photo" onPress={() => void pick("camera")} testID="add-photo-camera" disabled={busy} />
        <Btn label="Choose from gallery" onPress={() => void pick("library")} testID="add-photo-gallery" disabled={busy} />
      </View>
      {busy && <ActivityIndicator />}
      {error && <Text accessibilityRole="alert" style={{ color: "#b4532a" }}>{error}</Text>}
      {photos?.length === 0 && <Text style={styles.muted}>No photos yet. Add one above to start trying clothes on.</Text>}
      {photos?.map((p) => (
        <View key={p.id} style={styles.card} testID={p.isDefault ? "photo-default" : "photo"}>
          <Image source={{ uri: p.imageUrl }} style={styles.img} accessibilityLabel="One of my photos" />
          <Text style={p.isDefault ? styles.title : styles.muted}>{p.isDefault ? "Default for try-on" : "Not the default"}</Text>
          <View style={styles.row}>
            {!p.isDefault && <Btn label="Use for try-on" onPress={() => void run(() => api.makeDefaultPhoto(p.id))} disabled={busy} />}
            <Btn label="Delete" onPress={() => void run(() => api.deletePhoto(p.id))} disabled={busy} />
          </View>
        </View>
      ))}
    </ScrollView>
  );
}

export default function PhotosScreen() {
  return (
    <RequireAuth>
      <Photos />
    </RequireAuth>
  );
}

const styles = StyleSheet.create({
  page: { padding: 16, gap: 10 },
  title: { fontSize: 16, fontWeight: "600" },
  muted: { color: "#6b6b6b" },
  row: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  btn: { borderWidth: 1, borderColor: "#b4532a", borderRadius: 999, paddingVertical: 8, paddingHorizontal: 14 },
  btnText: { color: "#b4532a" },
  card: { borderWidth: 1, borderColor: "#e2ddd6", borderRadius: 12, padding: 10, gap: 8 },
  img: { width: "100%", aspectRatio: 3 / 4, borderRadius: 8, backgroundColor: "#eee" },
});
