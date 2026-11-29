---
name: look-export-ar-vr
description: Use when working on saving looks and exporting them for AR/VR — the SavedLook model, the export job that produces GLB/USDZ assets, the body avatar from SMPL-X, garment meshes, WebXR / AR Quick Look / Scene Viewer viewers, or the looks screens in web and mobile.
---

# Saved looks and AR/VR export

A `SavedLook` stores everything needed to re-render a look later: garment ids, try-on result ids, the suggestions the user kept, and `export { glbUrl, usdzUrl, status }`.

## Export pipeline (planned)

1. **Avatar:** build a mesh from the user's SMPL-X shape (betas) with the same shape lock as try-on (body size is never changed) and a neutral A-pose for rigging.
2. **Head:** project the user's real face texture onto the head. Use their own photo, never a generated face.
3. **Garments:** turn each garment image into a mesh (template mesh per category plus a texture from the normalised garment image) and drape it on the avatar.
4. **Output:** `glb` for web and Android (model-viewer, Scene Viewer, WebXR) and `usdz` for iOS AR Quick Look. Store both and set `status: ready`.
5. Run as an async job. The API returns `pending` immediately, and clients poll or subscribe.

## Rules

- Exports contain biometric-like data (face texture, body shape). They must be private by default, served with signed URLs, and deleted with the user's account.
- Keep the exporter independent from the try-on provider, so a look saved today can be exported again with better tools later.
- Version export assets (`/looks/{id}/export/v{n}.glb`). Never overwrite.
