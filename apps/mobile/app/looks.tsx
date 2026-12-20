import type { LookSort, LooksSummary, SavedLook } from "@tnc/shared";
import { Link, useFocusEffect } from "expo-router";
import { useCallback, useState } from "react";
import { FlatList, Image, Pressable, StyleSheet, Text, TextInput, View } from "react-native";
import { RequireAuth } from "@/components/RequireAuth";
import { useApi } from "@/lib/api";

const SORTS: { value: LookSort; label: string }[] = [
  { value: "newest", label: "newest" },
  { value: "oldest", label: "oldest" },
  { value: "name", label: "name A–Z" },
];

function Looks() {
  const api = useApi();
  const [search, setSearch] = useState("");
  const [sort, setSort] = useState<LookSort>("newest");
  const [favOnly, setFavOnly] = useState(false);
  const [looks, setLooks] = useState<SavedLook[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [summary, setSummary] = useState<LooksSummary | null>(null);

  // Refresh when coming back from a look (renamed, deleted, re-rendered).
  useFocusEffect(
    useCallback(() => {
      api.looksSummary().then(setSummary).catch(() => setSummary(null));
      api.listLooks({ q: search.trim() || undefined, favourite: favOnly || undefined, sort }).then(setLooks).catch((e: unknown) => setError(String(e)));
    }, [api, search, favOnly, sort]),
  );

  return (
    <FlatList
      keyboardShouldPersistTaps="handled"
      contentContainerStyle={{ padding: 16, gap: 12 }}
      ListHeaderComponent={
        <View style={{ gap: 8 }}>
        {summary && (
          <Text testID="looks-summary" style={{ color: "#666" }}>
            {summary.total} {summary.total === 1 ? "look" : "looks"} · {summary.favourites} {summary.favourites === 1 ? "favourite" : "favourites"}
          </Text>
        )}
        {summary?.byOccasion && Object.keys(summary.byOccasion).length > 0 && (
          <Text testID="looks-summary-occasions" style={{ color: "#666" }}>
            {Object.entries(summary.byOccasion).map(([o, n]) => `${n} ${o}`).join(" · ")}
          </Text>
        )}
        <TextInput
          style={styles.search}
          value={search}
          onChangeText={setSearch}
          placeholder="Search by name or note"
          accessibilityLabel="Search looks"
          testID="looks-search"
          maxLength={60}
          autoCapitalize="none"
          autoCorrect={false}
          returnKeyType="search"
        />
        <View style={styles.chips} accessibilityLabel="Sort looks">
          {SORTS.map((o) => (
            <Pressable key={o.value} onPress={() => setSort(o.value)} testID={`look-sort-${o.value}`} accessibilityRole="button"
              accessibilityState={{ selected: sort === o.value }} style={[styles.chip, sort === o.value && styles.chipActive]}>
              <Text style={sort === o.value ? styles.chipTextActive : undefined}>{o.label}</Text>
            </Pressable>
          ))}
          <Pressable onPress={() => setFavOnly((v) => !v)} testID="looks-favourites-only" accessibilityRole="button"
            accessibilityLabel="Favourites only" accessibilityState={{ selected: favOnly }} style={[styles.chip, favOnly && styles.chipActive]}>
            <Text style={favOnly ? styles.chipTextActive : undefined}>★ Favourites</Text>
          </Pressable>
        </View>
        {(search.trim() !== "" || favOnly) && summary && (
          <Text testID="looks-result-count" style={{ color: "#666" }}>
            Showing {looks.length} of {summary.total} {summary.total === 1 ? "look" : "looks"}
          </Text>
        )}
        {(search.trim() !== "" || favOnly) && (
          <Pressable onPress={() => { setSearch(""); setFavOnly(false); }} testID="looks-clear-filters" accessibilityRole="button"
            accessibilityLabel="Clear filters" style={styles.chip}>
            <Text>Clear filters</Text>
          </Pressable>
        )}
        </View>
      }
      data={looks}
      keyExtractor={(l) => l.id}
      ListEmptyComponent={<Text style={styles.muted}>{error ?? (search.trim() || favOnly ? "No saved looks match." : "No saved looks yet.")}</Text>}
      renderItem={({ item }) => (
        <Link href={{ pathname: "/look/[id]", params: { id: item.id } }} asChild>
          <Pressable style={styles.card} accessibilityRole="button" accessibilityLabel={item.name}>
            {item.thumbnailUrl ? (
              <Image source={{ uri: item.thumbnailUrl }} style={styles.thumb} />
            ) : (
              <View style={[styles.thumb, styles.placeholder]} />
            )}
            <View style={{ flex: 1, gap: 4 }}>
              <Text style={styles.title}>{item.name}</Text>
              {item.favourite && <Text style={styles.muted}>★ Favourite</Text>}
              <Text style={styles.muted}>
                {item.season === "all" ? "all seasons" : item.season}
                {item.occasion ? ` · ${item.occasion}` : ""}
              </Text>
              <Text style={styles.muted}>AR/VR export: {item.export?.status ?? "not started"}</Text>
            </View>
          </Pressable>
        </Link>
      )}
    />
  );
}

export default function LooksScreen() {
  return (
    <RequireAuth>
      <Looks />
    </RequireAuth>
  );
}

const styles = StyleSheet.create({
  chips: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  chip: { borderWidth: 1, borderColor: "#e7e2da", borderRadius: 999, paddingHorizontal: 12, paddingVertical: 6 },
  chipActive: { backgroundColor: "#b4532a", borderColor: "#b4532a" },
  chipTextActive: { color: "#fff" },
  search: { borderWidth: 1, borderColor: "#e7e2da", borderRadius: 8, padding: 8, fontSize: 16 },
  card: { flexDirection: "row", gap: 12, borderWidth: 1, borderColor: "#e7e2da", borderRadius: 10, padding: 12 },
  thumb: { width: 72, height: 72, borderRadius: 8 },
  placeholder: { backgroundColor: "#efe9e1" },
  title: { fontWeight: "600", fontSize: 16 },
  muted: { color: "#6d675f" },
});
