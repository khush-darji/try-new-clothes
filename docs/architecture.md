# Architecture

```
 ┌──────────────┐   ┌──────────────┐
 │ apps/web     │   │ apps/mobile  │   both use @tnc/shared (zod types + API client)
 │ Next.js      │   │ Expo         │
 └──────┬───────┘   └──────┬───────┘
        └────────┬─────────┘
                 ▼  HTTPS / JSON
        ┌──────────────────────┐
        │ apps/api (FastAPI)   │
        │  /garments  ingest   │──► product pages (OG / JSON-LD)
        │  /try-on    render   │──► try-on provider (Vertex AI Virtual Try-On | self-hosted VTON)
        │  /suggestions        │──► Claude (vision + structured output)
        │  /looks              │
        └──────┬───────────────┘
               ▼
   Postgres (users, photos, garments, renders, looks)   Object storage (photos, renders, GLB/USDZ)
```

## Key decisions

| Decision | Choice | Why |
|---|---|---|
| Repo | npm workspaces + Turborepo | One repo for web, mobile, and shared types |
| Web | Next.js App Router | SSR for shareable look pages, good image handling |
| Mobile | Expo + expo-router | One codebase for iOS and Android, camera/picker, path to AR (ViroReact / native modules) |
| API | FastAPI (Python) | The ML ecosystem (segmentation, pose, SMPL-X, face embeddings) is Python |
| Try-on | Provider interface; Vertex AI Virtual Try-On first, self-hosted VTON later | Ship fast, keep the option to own the model |
| Auth | Clerk (email code, Google, Apple); API verifies session JWTs | Hosted, works on Next.js and Expo, no password storage |
| Identity lock | Face composite + ArcFace similarity threshold | Guarantees "my face as it is" |
| Body lock | SMPL-X shape fitted once; only pose params change | Pose changes without size changes |
| Suggestions | Claude with structured JSON output | Reliable typed output, sees the garment image |
| AR/VR | GLB + USDZ export from saved looks | Covers WebXR, Android Scene Viewer, and iOS Quick Look |

## Roadmap (suggested Jira epics)

1. Auth and private photo library (upload, delete, signed URLs)
2. Garment ingestion v1 (link parsing, background removal, categorisation)
3. Try-on v1 on Vertex AI with identity scoring
4. Pose change with body shape lock (SMPL-X)
5. Stylist v1 with wardrobe awareness and real product links
6. Saved looks on Postgres
7. AR/VR export job (GLB/USDZ) and in-app viewers
