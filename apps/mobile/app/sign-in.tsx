import { isClerkAPIResponseError, useSSO } from "@clerk/expo";
import { useSignInWithApple } from "@clerk/expo/apple";
import { useSignIn, useSignUp } from "@clerk/expo/legacy";
import * as AuthSession from "expo-auth-session";
import { Redirect, useRouter } from "expo-router";
import * as WebBrowser from "expo-web-browser";
import { useEffect, useState } from "react";
import { ActivityIndicator, Platform, Pressable, StyleSheet, Text, TextInput, View } from "react-native";
import { clerkEnabled } from "@/lib/auth";

WebBrowser.maybeCompleteAuthSession();

type SocialStrategy = "oauth_google" | "oauth_apple";

/** Warm up the in-app browser on Android so the Google/Apple sheet opens quickly. */
function useWarmUpBrowser() {
  useEffect(() => {
    if (Platform.OS !== "android") return;
    void WebBrowser.warmUpAsync();
    return () => void WebBrowser.coolDownAsync();
  }, []);
}

function message(e: unknown): string {
  if (isClerkAPIResponseError(e)) return e.errors[0]?.longMessage ?? e.errors[0]?.message ?? "Sign-in failed";
  return e instanceof Error ? e.message : String(e);
}

function ClerkSignIn() {
  useWarmUpBrowser();
  const router = useRouter();
  const { signIn, setActive, isLoaded } = useSignIn();
  const { signUp, setActive: setActiveSignUp } = useSignUp();
  const { startSSOFlow } = useSSO();
  const { startAppleAuthenticationFlow } = useSignInWithApple();

  const [email, setEmail] = useState("");
  const [code, setCode] = useState("");
  const [stage, setStage] = useState<"email" | "code">("email");
  const [mode, setMode] = useState<"signIn" | "signUp">("signIn");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const done = () => router.replace("/");

  async function sendCode() {
    if (!isLoaded || !signUp) return;
    setBusy(true);
    setError(null);
    try {
      // Existing account: sign in with an email code.
      const attempt = await signIn.create({ identifier: email.trim() });
      const factor = attempt.supportedFirstFactors?.find((f) => f.strategy === "email_code");
      if (!factor || factor.strategy !== "email_code") throw new Error("Email codes are not enabled for this account");
      await signIn.prepareFirstFactor({ strategy: "email_code", emailAddressId: factor.emailAddressId });
      setMode("signIn");
      setStage("code");
    } catch (e) {
      if (isClerkAPIResponseError(e) && e.errors[0]?.code === "form_identifier_not_found") {
        // New user: create the account and verify the email with a code.
        try {
          await signUp.create({ emailAddress: email.trim() });
          await signUp.prepareEmailAddressVerification({ strategy: "email_code" });
          setMode("signUp");
          setStage("code");
        } catch (e2) {
          setError(message(e2));
        }
      } else {
        setError(message(e));
      }
    } finally {
      setBusy(false);
    }
  }

  async function verifyCode() {
    if (!isLoaded || !signUp) return;
    setBusy(true);
    setError(null);
    try {
      if (mode === "signIn") {
        const result = await signIn.attemptFirstFactor({ strategy: "email_code", code: code.trim() });
        if (result.status !== "complete") throw new Error("Additional verification is required");
        await setActive({ session: result.createdSessionId });
      } else {
        const result = await signUp.attemptEmailAddressVerification({ code: code.trim() });
        if (result.status !== "complete") throw new Error("Sign-up needs more information");
        await setActiveSignUp?.({ session: result.createdSessionId });
      }
      done();
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }

  async function social(strategy: SocialStrategy) {
    setBusy(true);
    setError(null);
    try {
      // iOS: native Sign in with Apple sheet (App Store guideline 4.8). Elsewhere: browser OAuth.
      const { createdSessionId, setActive: activate } =
        strategy === "oauth_apple" && Platform.OS === "ios"
          ? await startAppleAuthenticationFlow()
          : await startSSOFlow({
              strategy,
              redirectUrl: AuthSession.makeRedirectUri({ scheme: "trynewclothes", path: "sso-callback" }),
            });
      if (createdSessionId && activate) {
        await activate({ session: createdSessionId });
        done();
      }
    } catch (e) {
      // The user closing the Apple sheet is not an error worth showing.
      if (!(e instanceof Error && /canceled|cancelled/i.test(e.message))) setError(message(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <View style={styles.container}>
      <Text style={styles.title}>Sign in to save your looks</Text>
      <Text style={styles.muted}>Your photos and looks stay private to your account.</Text>

      <Pressable style={styles.social} onPress={() => social("oauth_google")} disabled={busy} accessibilityRole="button">
        <Text style={styles.socialText}>Continue with Google</Text>
      </Pressable>
      <Pressable
        style={[styles.social, styles.apple]}
        onPress={() => social("oauth_apple")}
        disabled={busy}
        accessibilityRole="button"
      >
        <Text style={[styles.socialText, styles.appleText]}>Continue with Apple</Text>
      </Pressable>

      <Text style={[styles.muted, { textAlign: "center" }]}>or use your email</Text>

      {stage === "email" ? (
        <>
          <TextInput
            style={styles.input}
            placeholder="you@example.com"
            autoCapitalize="none"
            autoComplete="email"
            keyboardType="email-address"
            value={email}
            onChangeText={setEmail}
          />
          <Pressable style={styles.primary} onPress={sendCode} disabled={busy || !email} accessibilityRole="button">
            <Text style={styles.primaryText}>Email me a code</Text>
          </Pressable>
        </>
      ) : (
        <>
          <Text style={styles.muted}>Enter the 6-digit code we sent to {email}</Text>
          <TextInput
            style={styles.input}
            placeholder="123456"
            keyboardType="number-pad"
            autoComplete="one-time-code"
            value={code}
            onChangeText={setCode}
          />
          <Pressable style={styles.primary} onPress={verifyCode} disabled={busy || code.length < 6} accessibilityRole="button">
            <Text style={styles.primaryText}>Verify and continue</Text>
          </Pressable>
          <Pressable onPress={() => setStage("email")} accessibilityRole="button">
            <Text style={styles.link}>Use a different email</Text>
          </Pressable>
        </>
      )}

      {busy && <ActivityIndicator />}
      {error && <Text style={styles.error}>{error}</Text>}
    </View>
  );
}

export default function SignInScreen() {
  if (!clerkEnabled) return <Redirect href="/" />;
  return <ClerkSignIn />;
}

const styles = StyleSheet.create({
  container: { flex: 1, padding: 24, gap: 14, justifyContent: "center" },
  title: { fontSize: 24, fontWeight: "700" },
  muted: { color: "#6d675f" },
  input: { borderWidth: 1, borderColor: "#e7e2da", borderRadius: 10, padding: 14, fontSize: 16 },
  primary: { backgroundColor: "#b4532a", padding: 14, borderRadius: 10, alignItems: "center" },
  primaryText: { color: "#fff", fontWeight: "600" },
  social: { borderWidth: 1, borderColor: "#e7e2da", padding: 14, borderRadius: 10, alignItems: "center" },
  socialText: { fontWeight: "600" },
  apple: { backgroundColor: "#000", borderColor: "#000" },
  appleText: { color: "#fff" },
  link: { color: "#b4532a", textAlign: "center", padding: 8 },
  error: { color: "#b4532a" },
});
