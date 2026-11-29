import { createApiClient } from "@tnc/shared";

export const api = createApiClient(process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000");
