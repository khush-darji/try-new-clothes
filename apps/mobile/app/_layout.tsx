import { Stack } from "expo-router";
import { StatusBar } from "expo-status-bar";

export default function RootLayout() {
  return (
    <>
      <StatusBar style="auto" />
      <Stack>
        <Stack.Screen name="index" options={{ title: "Try New Clothes" }} />
        <Stack.Screen name="try-on" options={{ title: "Try on" }} />
        <Stack.Screen name="looks" options={{ title: "Saved looks" }} />
      </Stack>
    </>
  );
}
