import { useEffect, useState } from "react";
import { FlatList, StyleSheet, Text, View } from "react-native";
import type { SavedLook } from "@tnc/shared";
import { RequireAuth } from "@/components/RequireAuth";
import { useApi } from "@/lib/api";

function Looks() {
  const api = useApi();
  const [looks, setLooks] = useState<SavedLook[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.listLooks().then(setLooks).catch((e: unknown) => setError(String(e)));
  }, [api]);

  return (
    <FlatList
      contentContainerStyle={{ padding: 16, gap: 12 }}
      data={looks}
      keyExtractor={(l) => l.id}
      ListEmptyComponent={<Text style={styles.muted}>{error ?? "No saved looks yet."}</Text>}
      renderItem={({ item }) => (
        <View style={styles.card}>
          <Text style={styles.title}>{item.name}</Text>
          <Text style={styles.muted}>AR/VR export: {item.export?.status ?? "not started"}</Text>
        </View>
      )}
    />
  );
}

const styles = StyleSheet.create({
  card: { borderWidth: 1, borderColor: "#e7e2da", borderRadius: 10, padding: 12 },
  title: { fontWeight: "600", fontSize: 16 },
  muted: { color: "#6d675f" },
});

export default function LooksScreen() {
  return (
    <RequireAuth>
      <Looks />
    </RequireAuth>
  );
}
