"use client";

import { useAuth } from "@clerk/nextjs";
import { createApiClient, type ApiClient } from "@tnc/shared";
import { useMemo } from "react";
import { clerkEnabled } from "./auth";
import { safeImageUrl } from "./safe-image-url";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

/** Image URL safe to put in <img src> (blob: or API origin), else undefined. */
export function safeImg(value: string | null | undefined): string | undefined {
  return safeImageUrl(value, API_URL) ?? undefined;
}

function useClerkApi(): ApiClient {
  const { getToken } = useAuth();
  return useMemo(() => createApiClient(API_URL, { getToken: () => getToken() }), [getToken]);
}

const devApi = createApiClient(API_URL);
function useDevApi(): ApiClient {
  return devApi;
}

/** API client for client components; sends the Clerk session token when sign-in is enabled. */
export const useApi: () => ApiClient = clerkEnabled ? useClerkApi : useDevApi;
