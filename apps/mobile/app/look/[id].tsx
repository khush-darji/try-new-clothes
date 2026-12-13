import { POSE_BODY_NOTE, POSE_OPTIONS, type ExportVersion, type LookDetail, type Pose, type ShareState } from "@tnc/shared";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { Alert, Button, Image, Linking, Pressable, ScrollView, Share, StyleSheet, Text, TextInput, View } from "react-native";
import { RequireAuth } from "@/components/RequireAuth";
import { useApi } from "@/lib/api";
import { arLaunchUrl } from "@/lib/ar";

// Public web origin used to build the private link (TNC-36).
const WEB_URL = process.env.EXPO_PUBLIC_WEB_URL ?? "http://localhost:3000";

function Look() {
  const api = useApi();
  const router = useRouter();
  const { id } = useLocalSearchParams<{ id: string }>();
  const [detail, setDetail] = useState<LookDetail | null>(null);
  const [name, setName] = useState("");
  const [note, setNote] = useState("");
  const [pose, setPose] = useState<Pose>("original");
  const [status, setStatus] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [share, setShare] = useState<ShareState | null>(null);
  const [exp, setExp] = useState<ExportVersion | null>(null);

  const show = (d: LookDetail) => {
    setDetail(d);
    setName(d.look.name);
    setNote(d.look.note ?? "");
  };
  useEffect(() => {
    api.getLook(id).then(show).catch((e: unknown) => setStatus(String(e)));
    api.getShare(id).then(setShare).catch(() => undefined);
    api.listExports(id).then((l) => setExp(l.find((e) => e.status === "ready") ?? null)).catch(() => undefined);
  }, [api, id]);

  // TNC-40: export (if needed), then open the model in AR Quick Look / Scene Viewer.
  async function viewInAr() {
    setBusy(true);
    try {
      let v = exp;
      if (!v) {
        v = await api.startExport(id);
        for (let i = 0; i < 60 && v.status === "pending"; i++) {
          await new Promise((r) => setTimeout(r, 1000));
          v = await api.getExport(id, v.version);
        }
        if (v.status !== "ready") throw new Error(v.error ?? "The 3D export failed. Try again.");
        setExp(v);
      }
      const url = v.glbUrl ? arLaunchUrl(v.glbUrl, v.usdzUrl) : null;
      if (!url) throw new Error("AR is not available for this look on this device.");
      await Linking.openURL(url);
    } catch (e) {
      setStatus(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  const shareUrl = share?.path ? `${WEB_URL}${share.path}` : null;
  async function toggleShare(on: boolean) {
    setBusy(true);
    try {
      setShare(on ? await api.enableShare(id) : await api.revokeShare(id));
      setStatus(on ? "Link created" : "Link turned off");
    } catch (e) {
      setStatus(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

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

  // TNC-74: copy this look (private, no exports) and open the copy.
  async function duplicate() {
    setBusy(true);
    try {
      const copy = await api.duplicateLook(id);
      router.replace(`/look/${copy.id}`);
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
      <Text style={styles.muted}>Every render is kept, so you can compare poses.</Text>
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
        {POSE_OPTIONS.map((o) => (
          <Pressable key={o.value} onPress={() => setPose(o.value)} testID={`pose-${o.value}`}
            accessibilityRole="radio" accessibilityState={{ selected: pose === o.value }}
            style={[styles.poseCard, pose === o.value && styles.chipActive]}>
            <Text style={{ fontSize: 28 }}>{o.glyph}</Text>
            <Text style={pose === o.value ? styles.chipTextActive : { fontSize: 12 }}>{o.label}</Text>
          </Pressable>
        ))}
      </View>
      <Text style={styles.muted}>{POSE_BODY_NOTE}</Text>
      <Button title="Re-render" disabled={busy} onPress={() => act(() => api.rerenderLook(id, pose), "New render added")} />

      <Button title={detail.look.favourite ? "★ Favourite" : "☆ Favourite"} disabled={busy} testID="favourite-look"
        accessibilityLabel={detail.look.favourite ? "Unfavourite look" : "Favourite look"}
        onPress={() => act(() => api.updateLook(id, { favourite: !detail.look.favourite }), detail.look.favourite ? "Removed from favourites" : "Added to favourites")} />

      <Text style={styles.section}>My note</Text>
      <Text style={styles.muted}>Only you can see this. It is never on the shared link.</Text>
      <TextInput style={styles.input} value={note} onChangeText={setNote} multiline maxLength={500} testID="look-note" accessibilityLabel="Look note" />
      <Button title="Save note" disabled={busy} testID="save-look-note" onPress={() => act(() => api.updateLook(id, { note }), "Note saved")} />

      <Text style={styles.section}>3D and AR</Text>
      <Text style={styles.muted}>See this look as a 3D model of you, placed in your room. Links are private and expire.</Text>
      <Button title="View in AR" disabled={busy} onPress={viewInAr} testID="view-in-ar" />

      <Text style={styles.section}>Share</Text>
      {!share?.enabled ? (
        <>
          <Text style={styles.muted}>Sharing is off. Only you can see this look.</Text>
          <Button title="Create private link" disabled={busy} onPress={() => toggleShare(true)} />
        </>
      ) : (
        <>
          <Text style={styles.muted}>Anyone with this link sees the render and item links, nothing else.</Text>
          <Text selectable testID="share-link">{shareUrl}</Text>
          <Button title="Send link" onPress={() => Share.share({ message: shareUrl ?? "", url: shareUrl ?? undefined })} />
          <Button title="Turn off link" color="#6d675f" disabled={busy} onPress={() => toggleShare(false)} />
        </>
      )}

      <View style={{ marginTop: 16 }}>
        <Button title="Duplicate look" disabled={busy} onPress={duplicate} testID="duplicate-look" />
      </View>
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
  poseCard: { borderWidth: 1, borderColor: "#e7e2da", borderRadius: 12, padding: 8, alignItems: "center", width: 104, gap: 2 },
  chipActive: { backgroundColor: "#b4532a", borderColor: "#b4532a" },
  chipTextActive: { color: "#fff", fontWeight: "600" },
});
