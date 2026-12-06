import { Link } from "expo-router";
import { StyleSheet, Text, View } from "react-native";
import { AccountBar } from "@/components/AccountBar";

export default function Home() {
  return (
    <View style={styles.container}>
      <AccountBar />
      <Text style={styles.title}>See it on you before you buy it.</Text>
      <Text style={styles.muted}>Your face and body size stay exactly as they are.</Text>
      <Link href="/try-on" style={styles.button}>Start a try-on</Link>
      <Link href="/wardrobe" style={styles.link}>My wardrobe</Link>
      <Link href="/photos" style={styles.link}>My photos</Link>
      <Link href="/looks" style={styles.link}>Saved looks</Link>
      <Link href="/profile" style={styles.link}>My body profile</Link>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, padding: 24, gap: 16, justifyContent: "center" },
  title: { fontSize: 28, fontWeight: "700" },
  muted: { color: "#6d675f" },
  button: { backgroundColor: "#b4532a", color: "#fff", padding: 14, borderRadius: 10, textAlign: "center", fontWeight: "600" },
  link: { textAlign: "center", padding: 8 },
});
