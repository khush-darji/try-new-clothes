import { ClerkProvider } from "@clerk/clerk-expo";
import { tokenCache } from "@clerk/clerk-expo/token-cache";
import { Stack } from "expo-router";
import { StatusBar } from "expo-status-bar";
import { CLERK_PUBLISHABLE_KEY, clerkEnabled } from "@/lib/auth";

function AppStack() {
  return (
    <>
      <StatusBar style="auto" />
      <Stack>
        <Stack.Screen name="index" options={{ title: "Try New Clothes" }} />
        <Stack.Screen name="try-on" options={{ title: "Try on" }} />
        <Stack.Screen name="looks" options={{ title: "Saved looks" }} />
        <Stack.Screen name="look/[id]" options={{ title: "Look" }} />
        <Stack.Screen name="photos" options={{ title: "My photos" }} />
        <Stack.Screen name="wardrobe" options={{ title: "My wardrobe" }} />
        <Stack.Screen name="profile" options={{ title: "My body profile" }} />
        <Stack.Screen name="sign-in" options={{ title: "Sign in" }} />
        <Stack.Screen name="sso-callback" options={{ headerShown: false }} />
      </Stack>
    </>
  );
}

export default function RootLayout() {
  if (!clerkEnabled) return <AppStack />;
  // tokenCache keeps the session in expo-secure-store (Keychain / Keystore), so sign-in persists.
  return (
    <ClerkProvider publishableKey={CLERK_PUBLISHABLE_KEY} tokenCache={tokenCache}>
      <AppStack />
    </ClerkProvider>
  );
}
