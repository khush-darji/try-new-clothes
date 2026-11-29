---
name: virtual-try-on
description: Use when building or changing the try-on pipeline in apps/api/app/services/tryon.py — rendering a garment onto the user's photo, pose changes, face/identity preservation, body-size locking, makeup limits, or adding a new try-on provider (Vertex AI Virtual Try-On, IDM-VTON, etc.).
---

# Virtual try-on

The product promise: **the user sees themselves** in the clothes. Every change to the pipeline must keep these invariants.

## Non-negotiable invariants

1. **Face identity is preserved.** Never regenerate the face. Composite the original face region back onto the render (face mask from a face parser, feathered edge) and score identity with a face-embedding model (ArcFace/InsightFace cosine similarity on aligned crops). Reject renders below `Settings.identity_threshold` (default 0.85) — the API returns 409.
2. **Makeup: `none` or `light` only.** "Light" means subtle skin evening, lip tint, and brow definition, applied *after* identity compositing, never altering facial geometry. Any other value is a validation error.
3. **Body size and shape never change.** Pose may change; proportions may not. When re-posing, drive the generator with the user's fitted body model (SMPL-X betas stored in `BodyProfile.shapeModelUrl`) and only change pose parameters (thetas). Never let a model "slim", "bulk", or lengthen the body. Add a check: silhouette width ratios at shoulder, waist, and hip vs. the source photo must stay within ±3%.
4. **Pose change is opt-in.** `pose="original"` must return the user's own pose.

## Pipeline

```
person photo ──► segmentation (face, hair, body, clothes)
              └► pose keypoints + SMPL-X fit (cached per user)
garment image ─► background removal + category
                 │
                 ▼
     try-on provider (mock | vertex | self-hosted VTON)
                 │
                 ▼
     re-pose (optional, shape-locked) ─► face composite ─► light makeup (optional)
                 │
                 ▼
     identity score + body-ratio check ─► store render ─► TryOnResult
```

## Adding a provider

- Implement the `TryOnProvider` protocol in `tryon.py` (`async render(person_image_url, garments, req) -> str`).
- Register it in `get_provider()` behind a `TRYON_PROVIDER` value and add config to `Settings` and `.env.example`.
- Providers return the raw render; invariants 1–3 are enforced in the shared post-processing, not inside each provider.
- Add a test using the mock provider that runs the post-processing path.

## Privacy

User photos are sensitive: never log image bytes or URLs with signed tokens, never commit photos (`uploads/`, `storage/` are git-ignored), and delete intermediate renders after the result is stored.
