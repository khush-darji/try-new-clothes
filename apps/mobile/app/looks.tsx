import type { SavedLook } from "@tnc/shared";
import { Link, useFocusEffect } from "expo-router";
import { useCallback, useState } from "react";
import { FlatList, Image, Pressable, StyleSheet, Text, TextInput, View } from "react-native";
import { RequireAuth } from "@/components/RequireAuth";
import { useApi } from "@/lib/api";

function Looks() {
  const api = useApi();
  const [search, setSearch] = useState("");
  const [looks, setLooks] = useState<SavedLook[]>([]);
  const [error, setError] = useState<string | null>(null);

  // Refresh when coming back from a look (renamed, deleted, re-rendered).
  useFocusEffect(
    useCallback(() => {
      api.listLooks({ q: search.trim() || undefined }).then(setLooks).catch((e: unknown) => setError(String(e)));
    }, [api, search]),
  );

  return (
    <FlatList
      contentContainerStyle={{ padding: 16, gap: 12 }}
      ListHeaderComponent={
        <TextInput
          style={styles.search}
          value={search}
          onChangeText={setSearch}
          placeholder="Search looks"
          accessibilityLabel="Search looks"
          testID="looks-search"
          maxLength={60}
          autoCapitalize="none"
          autoCorrect={false}
          returnKeyType="search"
        />
      }
      data={looks}
      keyExtractor={(l) => l.id}
      ListEmptyComponent={<Text style={styles.muted}>{error ?? (search.trim() ? "No saved looks match." : "No saved looks yet.")}</Text>}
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
  search: { borderWidth: 1, borderColor: "#e7e2da", borderRadius: 8, padding: 8, fontSize: 16 },
  card: { flexDirection: "row", gap: 12, borderWidth: 1, borderColor: "#e7e2da", borderRadius: 10, padding: 12 },
  thumb: { width: 72, height: 72, borderRadius: 8 },
  placeholder: { backgroundColor: "#efe9e1" },
  title: { fontWeight: "600", fontSize: 16 },
  muted: { color: "#6d675f" },
});
