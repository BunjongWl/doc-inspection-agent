export type ProfileRule = {
  rule_name: string;
  [key: string]: unknown;
};

export type ProfileDefinition = {
  profile_id: string;
  name: string;
  department: string;
  mode: string;
  input_types: string[];
  fields: string[];
  lookup_api: string[];
  rules: ProfileRule[];
  action_label: string;
  warning_conditions: string[];
};

export type BackendHealth = {
  status: string;
};

export type ConnectionState = "checking" | "online" | "offline";

const requestTimeoutMs = 6000;

function guardRequest(signal?: AbortSignal) {
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), requestTimeoutMs);
  const abort = () => controller.abort();
  if (signal?.aborted) {
    controller.abort();
  } else {
    signal?.addEventListener("abort", abort);
  }
  return {
    signal: controller.signal,
    release: () => {
      window.clearTimeout(timer);
      signal?.removeEventListener("abort", abort);
    },
  };
}

async function requestJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  const guard = guardRequest(signal);
  try {
    const response = await fetch(path, {
      signal: guard.signal,
      cache: "no-store",
      headers: { Accept: "application/json" },
    });
    if (!response.ok) {
      throw new Error(`Request to ${path} failed with status ${response.status}`);
    }
    return (await response.json()) as T;
  } finally {
    guard.release();
  }
}

export function fetchProfiles(signal?: AbortSignal) {
  return requestJson<ProfileDefinition[]>("/api/profiles", signal);
}

export function fetchBackendHealth(signal?: AbortSignal) {
  return requestJson<BackendHealth>("/backend-health", signal);
}

export function formatRuleName(value: string) {
  const words = value.replaceAll("_", " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}

export function describeValue(value: unknown) {
  if (Array.isArray(value)) {
    return value.length === 0 ? "none" : value.join(", ");
  }
  if (value === null || value === undefined) {
    return "not set";
  }
  if (typeof value === "object") {
    return JSON.stringify(value);
  }
  return String(value);
}
