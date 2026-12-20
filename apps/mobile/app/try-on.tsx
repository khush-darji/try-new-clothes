import { Link, useLocalSearchParams } from "expo-router";
import { useRef, useState } from "react";
import { ActivityIndicator, Button, Image, Linking, ScrollView, StyleSheet, Switch, Text, TextInput, View } from "react-native";
import * as ImagePicker from "expo-image-picker";
import { canPreviewHairstyle, canTrySuggestion, groupSuggestions } from "@tnc/shared";
import type { Garment, HairstylePreview, Pose, OutfitSuggestions, SavedLook, SuggestionItem, SuggestMode, TryOnResult } from "@tnc/shared";
import { PosePicker } from "@/components/PosePicker";
import { RequireAuth } from "@/components/RequireAuth";
import { useApi } from "@/lib/api";

function TryOn() {
  const api = useApi();
  const [personUri, setPersonUri] = useState<string | null>(null);
  // Deep link: trynewclothes://try-on?url=<product link> pre-fills the product link (TNC-16).
  const params = useLocalSearchParams<{ url?: string }>();
  const [productUrl, setProductUrl] = useState(typeof params.url === "string" ? params.url : "");
  // TNC-22: up to 2 extra pieces; the API layers them bottom -> top -> outerwear.
  const [extraUrls, setExtraUrls] = useState<string[]>([]);
  const [garments, setGarments] = useState<Garment[]>([]);
  const [pose, setPose] = useState<Pose>("original");
  const [lightMakeup, setLightMakeup] = useState(false);
  const [result, setResult] = useState<TryOnResult | null>(null);
  const [lookName, setLookName] = useState("");
  const [saved, setSaved] = useState<SavedLook | null>(null);
  const [askConsent, setAskConsent] = useState(false);
  const [suggestions, setSuggestions] = useState<OutfitSuggestions | null>(null);
  // TNC-33: shop new items, wardrobe pieces first, or only what I own.
  const [suggestMode, setSuggestMode] = useState<SuggestMode>("shop");
  // TNC-29: product filters for suggestions.
  const [currency, setCurrency] = useState("USD");
  const [budgetMax, setBudgetMax] = useState("");
  const filters = () => ({ currency, ...(budgetMax && Number(budgetMax) >= 0 ? { budgetMax: Number(budgetMax) } : {}) });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  // TNC-23: retry, jump to suggestions, and compare with the (local-only) photo.
  const scrollRef = useRef<ScrollView>(null);
  const [suggestionsY, setSuggestionsY] = useState(0);
  const [showBefore, setShowBefore] = useState(false);

  // TNC-32: hairstyle preview on my photo, with an original/new toggle (hair only, face unchanged).
  const [hair, setHair] = useState<HairstylePreview | null>(null);
  const [hairOriginal, setHairOriginal] = useState(false);
  const [hairBusy, setHairBusy] = useState(false);
  const [hairError, setHairError] = useState<string | null>(null);

  async function previewHairstyle(item: SuggestionItem) {
    if (!(await api.me()).photoConsentAt) {
      setAskConsent(true);
      return;
    }
    setHairBusy(true);
    setHairError(null);
    try {
      setHair(await api.hairstylePreview({ personPhotoId: "default", hairstyle: item.title }));
      setHairOriginal(false);
    } catch (e) {
      setHairError(e instanceof Error ? e.message : String(e));
    } finally {
      setHairBusy(false);
    }
  }

  async function pickPhoto() {
    const res = await ImagePicker.launchImageLibraryAsync({ mediaTypes: ["images"], quality: 0.9 });
    if (!res.canceled && res.assets[0]) setPersonUri(res.assets[0].uri);
  }

  async function applyFilters() {
    if (!garments[0]) return;
    setError(null);
    try {
      setSuggestions(await api.suggest(garments[0].id, suggestMode, filters()));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }

  async function changeSuggestMode(mode: SuggestMode) {
    if (!garments[0]) return;
    setSuggestMode(mode);
    setError(null);
    try {
      setSuggestions(await api.suggest(garments[0].id, mode, filters()));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }

  // TNC-31: render a suggested piece together with the pieces already on.
  async function trySuggestion(item: SuggestionItem) {
    setBusy(true);
    setError(null);
    setSaved(null);
    try {
      const res = await api.trySuggestion({ garmentIds: garments.map((g) => g.id), suggestion: item, pose, makeup: lightMakeup ? "light" : "none" });
      setGarments([...garments, res.garment]);
      setResult(res.result);
      setNotice(`Added “${res.garment.title ?? item.title}” to your outfit (${garments.length + 1} pieces).`);
      scrollRef.current?.scrollTo({ y: 0, animated: true });
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  async function run() {
    if (!(await api.me()).photoConsentAt) {
      setAskConsent(true); // TNC-14: explain photo processing before the first try-on
      return;
    }
    setBusy(true);
    setError(null);
    setNotice(null);
    setSaved(null);
    try {
      // TODO(TNC-12): upload personUri to /photos and use the returned id.
      const urls = [productUrl, ...extraUrls].map((u) => u.trim()).filter(Boolean);
      const ingested: Garment[] = [];
      for (const url of urls) ingested.push(await api.ingestGarment({ kind: "link", productUrl: url }));
      const garment = ingested[0]!;
      setGarments(ingested);
      setLookName(garment.title ? `Look with ${garment.title}` : "My new look");
      setResult(await api.tryOn({ personPhotoId: "default", garmentIds: ingested.map((g) => g.id), pose, makeup: lightMakeup ? "light" : "none" }));
      setSuggestions(await api.suggest(garment.id, "shop", filters()));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  async function agreeAndRun() {
    await api.givePhotoConsent();
    setAskConsent(false);
    await run();
  }

  async function saveLook() {
    if (!garments.length || !result) return;
    setBusy(true);
    setError(null);
    try {
      setSaved(
        await api.saveLook({
          name: lookName.trim() || "My new look",
          garmentIds: result.request.garmentIds,
          tryOnResultIds: [result.id],
          suggestions: suggestions?.items ?? [],
        }),
      );
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <ScrollView ref={scrollRef} contentContainerStyle={styles.container}>
      <Button title={personUri ? "Change my photo" : "Pick my photo"} onPress={pickPhoto} />
      {personUri && <Image source={{ uri: personUri }} style={styles.preview} />}
      <TextInput
        style={styles.input}
        placeholder="Paste a product link"
        value={productUrl}
        onChangeText={setProductUrl}
        autoCapitalize="none"
        autoCorrect={false}
        keyboardType="url"
        testID="product-link"
      />
      <PosePicker value={pose} onChange={setPose} />
      <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", gap: 8 }}>
        <Text style={{ flex: 1 }}>Light makeup (colour only; your face is never changed)</Text>
        <Switch value={lightMakeup} onValueChange={setLightMakeup} testID="makeup-toggle" accessibilityLabel="Light makeup" />
      </View>
      {extraUrls.map((u, i) => (
        <View key={i} style={{ gap: 6 }}>
          <TextInput
            style={styles.input}
            placeholder={`Extra piece ${i + 1} link`}
            value={u}
            onChangeText={(v) => setExtraUrls(extraUrls.map((x, j) => (j === i ? v : x)))}
            autoCapitalize="none"
            autoCorrect={false}
            keyboardType="url"
            testID={`extra-link-${i}`}
          />
          <Button title={`Remove extra piece ${i + 1}`} color="#6d675f" onPress={() => setExtraUrls(extraUrls.filter((_, j) => j !== i))} />
        </View>
      ))}
      {extraUrls.length < 2 && <Button title="Add another piece" onPress={() => setExtraUrls([...extraUrls, ""])} testID="add-piece" />}
      <Button title="Try it on" onPress={run} disabled={busy || !productUrl} />
      {askConsent && (
        <View style={styles.card} accessibilityRole="alert">
          <Text style={styles.heading}>Before your first try-on</Text>
          <Text>
            Your photo and the garment image are processed by Google Cloud Vertex AI (try-on image) and Anthropic
            Claude (matching suggestions from the garment). Your face stays as it is and your size never changes.
          </Text>
          <Button title="I agree" onPress={agreeAndRun} testID="consent-agree" />
          <Button title="Not now" color="#6d675f" onPress={() => setAskConsent(false)} />
        </View>
      )}
      {busy && <ActivityIndicator />}
      {error && <Text style={styles.error}>{error}</Text>}
      {result && (
        <Image
          source={{ uri: showBefore && personUri ? personUri : result.imageUrl }}
          style={styles.preview}
          accessibilityLabel={showBefore && personUri ? "Your original photo" : "You wearing the selected garment"}
        />
      )}
      {notice && <Text accessibilityRole="text" testID="outfit-notice">{notice}</Text>}
      {result && personUri && (
        <Button title={showBefore ? "Show after" : "Show before"} onPress={() => setShowBefore(!showBefore)} testID="toggle-before" />
      )}
      {result && (
        <View style={{ gap: 8 }}>
          <Button title="Try again" onPress={run} disabled={busy} testID="try-again" />
          {suggestions && (
            <Button title="See matching pieces" onPress={() => scrollRef.current?.scrollTo({ y: suggestionsY, animated: true })} />
          )}
        </View>
      )}
      {result &&
        (saved ? (
          <View style={styles.card}>
            <Text accessibilityRole="text">Saved “{saved.name}”</Text>
            <Link href="/looks" style={styles.link}>
              View saved looks
            </Link>
          </View>
        ) : (
          <View style={styles.card}>
            <Text style={styles.muted}>Name this look</Text>
            <TextInput
              style={styles.input}
              value={lookName}
              onChangeText={setLookName}
              accessibilityLabel="Look name"
              testID="look-name"
            />
            <Button title="Save look" onPress={saveLook} disabled={busy} />
          </View>
        ))}
      {suggestions && (
        <Text style={styles.heading} onLayout={(e) => setSuggestionsY(e.nativeEvent.layout.y)}>
          Goes well with
        </Text>
      )}
      {suggestions && (
        <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
          {(
            [
              ["shop", "Shop new items"],
              ["mixed", "Wardrobe first"],
              ["wardrobe", "Only my wardrobe"],
            ] as const
          ).map(([mode, label]) => (
            <Button
              key={mode}
              title={suggestMode === mode ? `✓ ${label}` : label}
              onPress={() => changeSuggestMode(mode)}
              testID={`suggest-mode-${mode}`}
            />
          ))}
        </View>
      )}
      {suggestions && (
        <View style={{ gap: 6 }}>
          <Text style={styles.muted}>Currency: {["USD", "GBP", "EUR", "INR"].map((c) => (c === currency ? `[${c}]` : c)).join(" ")}</Text>
          <View style={{ flexDirection: "row", gap: 8, flexWrap: "wrap" }}>
            {["USD", "GBP", "EUR", "INR"].map((c) => (
              <Button key={c} title={c} onPress={() => setCurrency(c)} testID={`currency-${c}`} />
            ))}
          </View>
          <TextInput
            value={budgetMax}
            onChangeText={setBudgetMax}
            placeholder="Max price (no limit)"
            keyboardType="decimal-pad"
            style={styles.input}
            testID="budget-max"
          />
          <Button title="Apply filters" onPress={applyFilters} testID="apply-filters" />
        </View>
      )}
      {suggestions && suggestMode === "wardrobe" && suggestions.items.every((i) => !i.ownedGarmentId) && (
        <Text style={styles.muted}>Nothing in your wardrobe matches this piece yet. Add more clothes or switch to “Shop new items”.</Text>
      )}
      {suggestions &&
        groupSuggestions(suggestions.items).map((section) => (
          <View key={section.id} style={{ gap: 8 }}>
            <Text style={styles.subheading} testID={`suggestions-${section.id}`}>
              {section.title}
            </Text>
            {section.items.map((item) => (
              <View key={item.kind + item.title} style={styles.card}>
                {item.referenceImageUrl ? (
                  <Image source={{ uri: item.referenceImageUrl }} style={styles.refImage} accessibilityLabel={`${item.title} reference`} />
                ) : null}
                {item.ownedGarmentId ? <Text style={[styles.cardTitle, { color: "#2f6b3a" }]}>You own this</Text> : null}
                <Text style={styles.muted}>{item.kind} · {item.season}</Text>
                <Text style={styles.cardTitle}>{item.title}</Text>
                {item.colors.length > 0 && <Text style={styles.muted}>Colours: {item.colors.join(", ")}</Text>}
                <Text style={styles.muted}>{item.reason}</Text>
                {item.products.map((p) => (
                  <Text key={p.url} style={styles.link} testID="product" onPress={() => Linking.openURL(p.url)}>
                    {p.price !== null ? `${p.title} — ${new Intl.NumberFormat(undefined, { style: "currency", currency: p.currency }).format(p.price)}` : p.title}
                  </Text>
                ))}
                {item.links.map((l) => (
                  <Text key={l.url} style={styles.link} onPress={() => Linking.openURL(l.url)}>
                    {l.label}
                  </Text>
                ))}
                {canPreviewHairstyle(item) && (
                  <View style={{ gap: 8 }}>
                    <Button
                      title={hairBusy ? "Previewing…" : "Preview on my photo"}
                      onPress={() => previewHairstyle(item)}
                      disabled={hairBusy}
                      testID="preview-hairstyle"
                    />
                    {hairError ? <Text style={styles.error} testID="hairstyle-error">{hairError}</Text> : null}
                    {hair && hair.hairstyle === item.title ? (
                      <View style={{ gap: 8 }} testID="hairstyle-preview">
                        <View style={{ flexDirection: "row", gap: 8 }}>
                          <Button title="Original" onPress={() => setHairOriginal(true)} testID="hairstyle-show-original" />
                          <Button title="New hairstyle" onPress={() => setHairOriginal(false)} testID="hairstyle-show-new" />
                        </View>
                        <Image
                          source={{ uri: hairOriginal ? hair.originalImageUrl : hair.imageUrl }}
                          style={styles.preview}
                          accessibilityLabel={hairOriginal ? "Your original photo" : `You with ${item.title}`}
                        />
                        <Text style={styles.muted}>Only your hair changed. Your face is kept as it is.</Text>
                      </View>
                    ) : null}
                  </View>
                )}
                {canTrySuggestion(item) && (
                  <Button
                    title="Try this with my outfit"
                    onPress={() => trySuggestion(item)}
                    disabled={busy || !result || garments.length >= 3}
                    testID={`try-suggestion-${item.kind}`}
                  />
                )}
              </View>
            ))}
          </View>
        ))}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: { padding: 16, gap: 12 },
  input: { borderWidth: 1, borderColor: "#e7e2da", borderRadius: 8, padding: 12 },
  preview: { width: "100%", aspectRatio: 3 / 4, borderRadius: 10 },
  error: { color: "#b4532a" },
  card: { borderWidth: 1, borderColor: "#e7e2da", borderRadius: 10, padding: 12, gap: 4 },
  cardTitle: { fontWeight: "600", fontSize: 16 },
  muted: { color: "#6d675f" },
  subheading: { fontSize: 16, fontWeight: "700", marginTop: 8 },
  refImage: { width: "100%", aspectRatio: 1, borderRadius: 8 },
  heading: { fontSize: 18, fontWeight: "700", marginTop: 8 },
  link: { color: "#b4532a", fontWeight: "600", paddingVertical: 8 },
});

export default function TryOnScreen() {
  return (
    <RequireAuth>
      <TryOn />
    </RequireAuth>
  );
}
