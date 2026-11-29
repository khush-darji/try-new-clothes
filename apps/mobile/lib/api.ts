import { useAuth } from "@clerk/clerk-expo";
import { createApiClient, type ApiClient } from "@tnc/shared";
import { useMemo } from "react";
import { clerkEnabled } from "./auth";

const API_URL = process.env.EXPO_PUBLIC_API_URL ?? "http://localhost:8000";

function useClerkApi(): ApiClient {
  const { getToken } = useAuth();
  return useMemo(() => createApiClient(API_URL, { getToken: () => getToken() }), [getToken]);
}

const devApi = createApiClient(API_URL);
function useDevApi(): ApiClient {
  return devApi;
}

/** API client that sends the Clerk session token when sign-in is enabled (build-time constant). */
export const useApi: () => ApiClient = clerkEnabled ? useClerkApi : useDevApi;
