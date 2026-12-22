"use client";

import { useEffect, useRef, useState } from "react";
import { enterVr, vrSupported } from "@/lib/vr";

type ModelViewerEl = HTMLElement & { canActivateAR?: boolean };

/**
 * TNC-40 / TNC-37: 3D preview of a GLB with "View in AR" and "Enter VR".
 * <model-viewer> shows the model, and its AR modes open AR Quick Look (iOS, USDZ), Scene Viewer
 * (Android, GLB) or WebXR AR. "Enter VR" starts an immersive-VR scene on headsets (lib/vr.ts).
 *
 * The element is created imperatively: it is a custom element registered at runtime, and this
 * keeps it out of React's JSX typing (two @types/react copies live in this monorepo).
 */
export function ModelViewer3D({ src, iosSrc, alt, testId }: { src: string; iosSrc?: string | null; alt: string; testId: string }) {
  const host = useRef<HTMLDivElement | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [arReady, setArReady] = useState(false);
  const [vr, setVr] = useState(false);
  const [vrMessage, setVrMessage] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    // Client-only: the custom element touches `window` on import.
    import("@google/model-viewer").then(() => alive && setLoaded(true)).catch(() => undefined);
    void vrSupported().then((ok) => alive && setVr(ok));
    return () => {
      alive = false;
    };
  }, []);

  useEffect(() => {
    const el = host.current;
    if (!el || !loaded || !src) return;
    const mv = document.createElement("model-viewer") as ModelViewerEl;
    const attrs: Record<string, string> = {
      src,
      alt,
      "camera-controls": "",
      "touch-action": "pan-y",
      ar: "",
      "ar-modes": "webxr scene-viewer quick-look",
      "ar-scale": "fixed",
      "data-testid": testId,
    };
    if (iosSrc) attrs["ios-src"] = iosSrc;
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
    return () => mv.remove();
  }, [loaded, src, iosSrc, alt, testId]);

  const startVr = async () => {
    setVrMessage("Starting VR…");
    try {
      await enterVr(src);
      setVrMessage("VR is running on your headset.");
    } catch (e) {
      setVrMessage(`Couldn't start VR: ${e instanceof Error ? e.message : String(e)}`);
    }
  };

  if (!src) return null;
  return (
    <div>
      <div ref={host} />
      <p className="muted" role="status">
        {!loaded ? "Loading 3D viewer…" : arReady ? "AR is available on this device." : "AR is not available on this device. Open this page on a phone to place it in your room."}
      </p>
      {vr && (
        <button className="btn" type="button" onClick={() => void startVr()}>
          Enter VR
        </button>
      )}
      {vrMessage && <p role="status" data-testid={`${testId}-vr-status`}>{vrMessage}</p>}
    </div>
  );
}
