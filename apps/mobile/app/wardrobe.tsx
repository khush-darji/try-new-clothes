import type { Garment, GarmentCategory, GarmentSeason } from "@tnc/shared";
import { useCallback, useEffect, useState } from "react";
import { FlatList, Image, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { RequireAuth } from "@/components/RequireAuth";
import { useApi } from "@/lib/api";

const CATEGORIES: GarmentCategory[] = ["top", "bottom", "dress", "outerwear", "shoes", "accessory"];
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
          <Pressable onPress={() => setEditing(!editing)} accessibilityRole="button">
            <Text style={styles.link}>{editing ? "Done" : "Correct details"}</Text>
          </Pressable>
        </View>
      </View>
      {editing && (
        <View style={{ gap: 6, marginTop: 8 }}>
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

function Wardrobe() {
  const api = useApi();
  const [category, setCategory] = useState<GarmentCategory | null>(null);
  const [garments, setGarments] = useState<Garment[]>([]);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(() => {
    api.listGarments({ category: category ?? undefined }).then(setGarments).catch((e: unknown) => setError(String(e)));
  }, [api, category]);
  useEffect(load, [load]);

  return (
    <FlatList
      contentContainerStyle={{ padding: 16, gap: 12 }}
      data={garments}
      keyExtractor={(g) => g.id}
      ListHeaderComponent={
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.chips}>
          <Chip label="all" active={category === null} onPress={() => setCategory(null)} testID="filter-all" />
          {CATEGORIES.map((c) => (
            <Chip key={c} label={c} active={category === c} onPress={() => setCategory(c)} testID={`filter-${c}`} />
          ))}
        </ScrollView>
      }
      ListEmptyComponent={<Text style={styles.muted}>{error ?? "No garments yet. Add one from Try on."}</Text>}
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
  chips: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  chip: { borderWidth: 1, borderColor: "#e7e2da", borderRadius: 999, paddingHorizontal: 12, paddingVertical: 6 },
  chipActive: { backgroundColor: "#b4532a", borderColor: "#b4532a" },
  chipTextActive: { color: "#fff", fontWeight: "600" },
});
