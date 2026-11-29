import { useAuth, useClerk, useUser } from "@clerk/clerk-expo";
import { Link } from "expo-router";
import { Pressable, StyleSheet, Text, View } from "react-native";
import { clerkEnabled } from "@/lib/auth";

function ClerkAccountBar() {
  const { isSignedIn } = useAuth();
  const { user } = useUser();
  const { signOut } = useClerk();
  if (!isSignedIn) {
    return (
      <Link href="/sign-in" style={styles.link}>
        Sign in
      </Link>
    );
  }
  return (
    <View style={styles.row}>
      <Text style={styles.muted}>{user?.primaryEmailAddress?.emailAddress ?? "Signed in"}</Text>
      <Pressable onPress={() => signOut()} accessibilityRole="button">
        <Text style={styles.link}>Sign out</Text>
      </Pressable>
    </View>
  );
}

/** Shows the signed-in account with a sign-out button, or a sign-in link. Hidden when auth is off. */
export function AccountBar() {
  return clerkEnabled ? <ClerkAccountBar /> : null;
}

const styles = StyleSheet.create({
  row: { flexDirection: "row", justifyContent: "space-between", alignItems: "center" },
  muted: { color: "#6d675f" },
  link: { color: "#b4532a", fontWeight: "600", padding: 8, textAlign: "center" },
});
