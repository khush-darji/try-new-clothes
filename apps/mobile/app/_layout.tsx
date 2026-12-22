import { ClerkProvider } from "@clerk/expo";
import { tokenCache } from "@clerk/expo/token-cache";
import { Stack } from "expo-router";
import { LogBox } from "react-native";
import { StatusBar } from "expo-status-bar";
import { CLERK_PUBLISHABLE_KEY, clerkEnabled } from "@/lib/auth";
import { initSentry } from "@/lib/observability";

initSentry(); // TNC-42: no-op unless EXPO_PUBLIC_SENTRY_DSN is set

// In e2e runs (Metro started with EXPO_PUBLIC_E2E=1) hide the dev-build warning toast: it sits over the
// bottom of the screen and swallowed Maestro's taps (e.g. "View saved looks"). Fatal errors still show.
if (process.env.EXPO_PUBLIC_E2E === "1") LogBox.ignoreAllLogs(true);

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
