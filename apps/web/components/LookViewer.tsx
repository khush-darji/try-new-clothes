"use client";

import type { ExportVersion } from "@tnc/shared";
import { useEffect, useRef, useState } from "react";

type ModelViewerEl = HTMLElement & { canActivateAR?: boolean; activateAR?: () => Promise<void> };

/**
 * TNC-40: 3D preview of an exported look. <model-viewer> shows the GLB, and its AR modes open
 * AR Quick Look (iOS, USDZ), Scene Viewer (Android, GLB) or WebXR. Signed export URLs expire, so
 * the parent passes the newest ready export and nothing is cached here.
 *
 * The element is created imperatively: it is a custom element registered at runtime, and this
 * keeps it out of React's JSX typing (two @types/react copies live in this monorepo).
 */
export function LookViewer({ exp, name }: { exp: ExportVersion; name: string }) {
  const host = useRef<HTMLDivElement | null>(null);
  const viewer = useRef<ModelViewerEl | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [arReady, setArReady] = useState(false);
  const [vrSupported, setVrSupported] = useState(false);

  useEffect(() => {
    let alive = true;
    // Client-only: the custom element touches `window` on import.
    import("@google/model-viewer").then(() => alive && setLoaded(true)).catch(() => undefined);
    const xr = (navigator as Navigator & { xr?: { isSessionSupported(m: string): Promise<boolean> } }).xr;
    xr?.isSessionSupported("immersive-vr").then((ok) => alive && setVrSupported(ok)).catch(() => undefined);
    return () => { alive = false; };
  }, []);

  useEffect(() => {
    const el = host.current;
    if (!el || !loaded || !exp.glbUrl) return;
    const mv = document.createElement("model-viewer") as ModelViewerEl;
    const attrs: Record<string, string> = {
      src: exp.glbUrl,
      alt: `3D model of ${name}`,
      "camera-controls": "",
      "touch-action": "pan-y",
      ar: "",
      "ar-modes": "webxr scene-viewer quick-look",
      "ar-scale": "fixed",
      "data-testid": "look-viewer",
    };
    if (exp.usdzUrl) attrs["ios-src"] = exp.usdzUrl;
    for (const [k, v] of Object.entries(attrs)) mv.setAttribute(k, v);
    Object.assign(mv.style, { display: "block", width: "100%", height: "360px", background: "#efe9e1", borderRadius: "8px", position: "relative" });
    const btn = document.createElement("button");
    btn.slot = "ar-button";
    btn.className = "btn";
    btn.textContent = "View in AR";
    Object.assign(btn.style, { position: "absolute", bottom: "12px", right: "12px" });
    mv.appendChild(btn);
    mv.addEventListener("ar-status", () => setArReady(Boolean(mv.canActivateAR)));
    el.replaceChildren(mv);
    viewer.current = mv;
    return () => { mv.remove(); viewer.current = null; };
  }, [loaded, exp.glbUrl, exp.usdzUrl, name]);

  if (!exp.glbUrl) return null;
  return (
    <div>
      <div ref={host} />
      <p className="muted" role="status">
        {!loaded ? "Loading 3D viewer…" : arReady ? "AR is available on this device." : "AR is not available on this device. Open this page on a phone to place the look in your room."}
      </p>
      {vrSupported && (
        <button className="btn" onClick={() => viewer.current?.activateAR?.()}>Enter VR</button>
      )}
    </div>
  );
}
