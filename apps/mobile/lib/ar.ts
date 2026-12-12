import { Platform } from "react-native";

/** TNC-40: where to send the user to see an exported look in AR on this platform. */
export function arLaunchUrl(glbUrl: string, usdzUrl: string | null, os: string = Platform.OS): string | null {
  if (os === "ios") return usdzUrl; // Safari hands a .usdz link to AR Quick Look
  if (os === "android") {
    const fallback = encodeURIComponent(glbUrl);
    // Scene Viewer takes the GLB; if it is missing, Android falls back to opening the file.
    return (
      `intent://arvr.google.com/scene-viewer/1.0?file=${fallback}&mode=ar_preferred` +
      `#Intent;scheme=https;package=com.google.ar.core;action=android.intent.action.VIEW;` +
      `S.browser_fallback_url=${fallback};end;`
    );
  }
  return glbUrl;
}
