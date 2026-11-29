import { useAuth } from "@clerk/clerk-expo";
import { Redirect } from "expo-router";
import type { ReactNode } from "react";
import { ActivityIndicator } from "react-native";
import { clerkEnabled } from "@/lib/auth";

function ClerkGate({ children }: { children: ReactNode }) {
  const { isLoaded, isSignedIn } = useAuth();
  if (!isLoaded) return <ActivityIndicator style={{ marginTop: 48 }} />;
  if (!isSignedIn) return <Redirect href="/sign-in" />;
  return <>{children}</>;
}

/** Renders children only for signed-in users (no-op when auth is disabled). */
export function RequireAuth({ children }: { children: ReactNode }) {
  return clerkEnabled ? <ClerkGate>{children}</ClerkGate> : <>{children}</>;
}
