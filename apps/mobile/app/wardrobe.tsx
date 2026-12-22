import type { Garment, GarmentCategory, GarmentSeason, GarmentSort, GarmentUpdate, WardrobeSummary } from "@tnc/shared";
import { useCallback, useEffect, useState } from "react";
import * as ImagePicker from "expo-image-picker";
import { ActivityIndicator, FlatList, Image, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from "react-native";
import { RequireAuth } from "@/components/RequireAuth";
import { useApi } from "@/lib/api";

const CATEGORIES: GarmentCategory[] = ["top", "bottom", "dress", "outerwear", "shoes", "accessory"];
const SORTS: { value: GarmentSort; label: string }[] = [
  { value: "newest", label: "newest" },
  { value: "oldest", label: "oldest" },
  { value: "name", label: "name A–Z" },
  { value: "brand", label: "brand A–Z" },
];
const SEASONS: GarmentSeason[] = ["summer", "winter", "all"];

function Chip({ label, active, onPress, testID }: { label: string; active: boolean; onPress: () => void; testID?: string }) {
  return (
    <Pressable onPress={onPress} testID={testID} accessibilityRole="button" accessibilityState={{ selected: active }}
      style={[styles.chip, active && styles.chipActive]}>
      <Text style={active ? styles.chipTextActive : undefined}>{label}</Text>
    </Pressable>
  );
}

function GarmentRow({ garment, onChanged }: { garment: Garment; onChanged: () => void }) {
  const api = useApi();
  const [editing, setEditing] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [title, setTitle] = useState(garment.title ?? "");
  const [brand, setBrand] = useState(garment.brand ?? "");
  const [removeError, setRemoveError] = useState<string | null>(null);
  const remove = async () => {
    try {
      await api.deleteGarment(garment.id);
      onChanged();
    } catch (e) {
      setRemoveError(e instanceof Error ? e.message : String(e));
    }
  };
  const toggleFavourite = async () => {
    try {
      await api.updateGarment(garment.id, { favourite: !garment.favourite });
      onChanged();
    } catch (e) {
      setRemoveError(e instanceof Error ? e.message : String(e));
    }
  };
  const saveNames = async () => {
    try {
      const change: GarmentUpdate = {};
      if (title.trim()) change.title = title.trim();
      if (brand.trim()) change.brand = brand.trim();
      await api.updateGarment(garment.id, change);
      onChanged();
    } catch (e) {
      setRemoveError(e instanceof Error ? e.message : String(e));
    }
  };
  const update = async (change: { category?: GarmentCategory; season?: GarmentSeason }) => {
    await api.updateGarment(garment.id, change);
    onChanged();
  };
  return (
    <View style={styles.card}>
      <View style={{ flexDirection: "row", gap: 12 }}>
        <Image source={{ uri: garment.imageUrl }} style={styles.thumb} />
        <View style={{ flex: 1, gap: 4 }}>
          <Text style={styles.title}>{garment.title ?? "Untitled garment"}</Text>
          <Text style={styles.muted}>
            {garment.category} · {garment.season === "all" ? "all seasons" : garment.season}
          </Text>
          <Text style={styles.muted}>{garment.colors.join(", ") || "no colours detected"}</Text>
          <Pressable onPress={() => void toggleFavourite()} accessibilityRole="button" testID="favourite-garment"
            accessibilityState={{ selected: garment.favourite }}>
            <Text style={styles.link}>{garment.favourite ? "★ Favourite" : "☆ Favourite"}</Text>
          </Pressable>
          <Pressable onPress={() => setEditing(!editing)} accessibilityRole="button">
            <Text style={styles.link}>{editing ? "Done" : "Correct details"}</Text>
          </Pressable>
          {!confirming ? (
            <Pressable onPress={() => setConfirming(true)} accessibilityRole="button" testID="remove-garment">
              <Text style={styles.link}>Remove</Text>
            </Pressable>
          ) : (
            <View style={styles.chips}>
              <Chip label="Yes, remove" active={false} onPress={() => void remove()} testID="confirm-remove-garment" />
              <Chip label="Keep" active={false} onPress={() => setConfirming(false)} testID="keep-garment" />
            </View>
          )}
          {removeError && <Text accessibilityRole="alert" style={{ color: "#b4532a" }}>{removeError}</Text>}
        </View>
      </View>
      {editing && (
        <View style={{ gap: 6, marginTop: 8 }}>
          <Text style={styles.muted}>Name</Text>
          <TextInput value={title} onChangeText={setTitle} maxLength={200} testID="edit-name" style={styles.input}
            returnKeyType="done" onSubmitEditing={() => void saveNames()} />
          <Text style={styles.muted}>Brand</Text>
          <TextInput value={brand} onChangeText={setBrand} maxLength={120} testID="edit-brand" style={styles.input}
            returnKeyType="done" onSubmitEditing={() => void saveNames()} />
          <Pressable onPress={() => void saveNames()} accessibilityRole="button" testID="save-names">
            <Text style={styles.link}>Save name and brand</Text>
          </Pressable>
          <Text style={styles.muted}>Category</Text>
          <View style={styles.chips}>
            {CATEGORIES.map((c) => (
              <Chip key={c} label={c} active={garment.category === c} onPress={() => update({ category: c })}
                testID={`set-category-${c}`} />
            ))}
          </View>
          <Text style={styles.muted}>Season</Text>
          <View style={styles.chips}>
            {SEASONS.map((s) => (
              <Chip key={s} label={s === "all" ? "all seasons" : s} active={garment.season === s}
                onPress={() => update({ season: s })} testID={`set-season-${s}`} />
            ))}
          </View>
        </View>
      )}
    </View>
  );
}

const MIME_BY_EXT: Record<string, string> = { jpg: "image/jpeg", jpeg: "image/jpeg", png: "image/png", webp: "image/webp" };

/** TNC-15: add a garment from the camera or the photo library. */
function AddGarmentPhoto({ onAdded }: { onAdded: () => void }) {
  const api = useApi();
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function upload(asset: ImagePicker.ImagePickerAsset) {
    setBusy(true);
    try {
      const ext = asset.uri.split("?")[0].split(".").pop()?.toLowerCase() ?? "";
      const type = asset.mimeType ?? MIME_BY_EXT[ext] ?? "image/jpeg";
      const blob = await (await fetch(asset.uri)).blob();
      const up = await api.uploadImage(blob, type);
      const garment = await api.ingestGarment({ kind: "upload", uploadId: up.id });
      setMessage(`Added to your wardrobe as ${garment.category}.`);
      onAdded();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  async function pick(source: "camera" | "library") {
    setError(null);
    setMessage(null);
    const options: ImagePicker.ImagePickerOptions = { mediaTypes: ["images"], quality: 0.9 };
    if (source === "camera") {
      const perm = await ImagePicker.requestCameraPermissionsAsync();
      if (!perm.granted) return setError("Allow camera access in Settings to take a photo, or choose one from your gallery.");
    }
    const res = source === "camera" ? await ImagePicker.launchCameraAsync(options) : await ImagePicker.launchImageLibraryAsync(options);
    if (!res.canceled && res.assets[0]) await upload(res.assets[0]);
  }

  return (
    <View style={{ gap: 8, marginBottom: 12 }}>
      <Text style={styles.title}>Add a garment photo</Text>
      <Text style={styles.muted}>A flat-lay, a hanger shot, or a photo of someone wearing it.</Text>
      <View style={styles.chips}>
        <Chip label="Take a photo" active={false} onPress={() => void pick("camera")} testID="add-garment-camera" />
        <Chip label="Choose from gallery" active={false} onPress={() => void pick("library")} testID="add-garment-gallery" />
      </View>
      {busy && <ActivityIndicator />}
      {message && <Text accessibilityRole="text" testID="add-garment-ok">{message}</Text>}
      {error && <Text accessibilityRole="alert" style={{ color: "#b4532a" }}>{error}</Text>}
    </View>
  );
}

function Wardrobe() {
  const api = useApi();
  const [category, setCategory] = useState<GarmentCategory | null>(null);
  const [search, setSearch] = useState("");
  const [favouritesOnly, setFavouritesOnly] = useState(false);
  const [sort, setSort] = useState<GarmentSort>("newest");
  const [garments, setGarments] = useState<Garment[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [summary, setSummary] = useState<WardrobeSummary | null>(null);
  const load = useCallback(() => {
    api.wardrobeSummary().then(setSummary).catch(() => setSummary(null));
    api.listGarments({ category: category ?? undefined, q: search.trim() || undefined, favourite: favouritesOnly || undefined, sort }).then(setGarments).catch((e: unknown) => setError(String(e)));
  }, [api, category, search, favouritesOnly, sort]);
  useEffect(load, [load]);
  const filtered = category !== null || search.trim() !== "" || favouritesOnly;

  return (
    <FlatList
      contentContainerStyle={{ padding: 16, gap: 12 }}
      data={garments}
      keyExtractor={(g) => g.id}
      ListHeaderComponent={
        <View>
          {summary && (
            <Text testID="wardrobe-summary" style={styles.muted}>
              {summary.total} {summary.total === 1 ? "piece" : "pieces"} · {summary.favourites} {summary.favourites === 1 ? "favourite" : "favourites"}
              {summary.total > 0 && ` (${CATEGORIES.filter((c) => summary.byCategory[c]).map((c) => `${summary.byCategory[c]} ${c}`).join(", ")})`}
            </Text>
          )}
          <AddGarmentPhoto onAdded={load} />
          <TextInput
            style={styles.search}
            value={search}
            onChangeText={setSearch}
            placeholder="Search wardrobe"
            accessibilityLabel="Search wardrobe"
            testID="wardrobe-search"
            maxLength={60}
            autoCapitalize="none"
            autoCorrect={false}
            returnKeyType="search"
          />
          <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.chips}>
            <Chip label="all" active={category === null} onPress={() => setCategory(null)} testID="filter-all" />
            <Chip label="favourites" active={favouritesOnly} onPress={() => setFavouritesOnly(!favouritesOnly)} testID="filter-favourites" />
            {CATEGORIES.map((c) => (
              <Chip key={c} label={summary?.byCategory[c] ? `${c} (${summary.byCategory[c]})` : c} active={category === c}
                onPress={() => setCategory(c)} testID={`filter-${c}`} />
            ))}
          </ScrollView>
          {filtered && summary && (
            <Text testID="wardrobe-result-count" style={styles.muted}>
              Showing {garments.length} of {summary.total} {summary.total === 1 ? "piece" : "pieces"}
            </Text>
          )}
          {filtered && (
            <Pressable onPress={() => { setCategory(null); setSearch(""); setFavouritesOnly(false); }} testID="wardrobe-clear-filters"
              accessibilityRole="button" accessibilityLabel="Clear filters" style={[styles.chip, { alignSelf: "flex-start" }]}>
              <Text>Clear filters</Text>
            </Pressable>
          )}
          <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.chips} accessibilityLabel="Sort wardrobe">
            {SORTS.map((o) => (
              <Chip key={o.value} label={o.label} active={sort === o.value} onPress={() => setSort(o.value)} testID={`sort-${o.value}`} />
            ))}
          </ScrollView>
        </View>
      }
      ListEmptyComponent={<Text style={styles.muted}>{error ?? (search.trim() || category !== null || favouritesOnly ? "No garments match your search." : "No garments yet. Add a photo above, or a product link on Try on.")}</Text>}
      renderItem={({ item }) => <GarmentRow garment={item} onChanged={load} />}
    />
  );
}

export default function WardrobeScreen() {
  return (
    <RequireAuth>
      <Wardrobe />
    </RequireAuth>
  );
}

const styles = StyleSheet.create({
  card: { borderWidth: 1, borderColor: "#e7e2da", borderRadius: 10, padding: 12 },
  thumb: { width: 72, height: 72, borderRadius: 8, backgroundColor: "#efe9e1" },
  title: { fontWeight: "600", fontSize: 16 },
  muted: { color: "#6d675f" },
  link: { color: "#b4532a", fontWeight: "600", paddingVertical: 4 },
  input: { borderWidth: 1, borderColor: "#e7e2da", borderRadius: 8, padding: 8, fontSize: 16 },
  search: { borderWidth: 1, borderColor: "#e7e2da", borderRadius: 8, padding: 10, marginBottom: 10, fontSize: 16 },
  chips: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  chip: { borderWidth: 1, borderColor: "#e7e2da", borderRadius: 999, paddingHorizontal: 12, paddingVertical: 6 },
  chipActive: { backgroundColor: "#b4532a", borderColor: "#b4532a" },
  chipTextActive: { color: "#fff", fontWeight: "600" },
});
