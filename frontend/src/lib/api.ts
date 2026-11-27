import type { PngPayload } from "@/lib/png";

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

export type InspectionMode = "IMAGE_TO_RECORD" | "IMAGE_VS_IMAGE" | "IMAGE_VS_API";

export type OverallStatus = "READY_TO_APPROVE" | "NEEDS_REVIEW";

export type CheckStatus = "PASS" | "FAIL" | "WARNING";

export type ChecklistItem = {
  rule_name: string;
  doc_1_value: unknown;
  reference_value: unknown;
  status: CheckStatus;
  reason: string;
};

export type InspectionResult = {
  inspection_id: string;
  profile_id: string;
  mode: InspectionMode;
  overall_status: OverallStatus;
  extracted_data: Record<string, unknown>;
  checklist: ChecklistItem[];
  processing_node: string;
  latency_sec: number;
  field_evidence: Record<string, unknown>;
  processing_source?: string;
  reference_source?: string;
  reference_status?: string;
};

const requestTimeoutMs = 6000;
const uploadTimeoutMs = 20000;

function guardRequest(signal?: AbortSignal, timeoutMs = requestTimeoutMs) {
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), timeoutMs);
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

async function describeFailure(response: Response): Promise<string> {
  let body: { detail?: unknown } | null = null;
  try {
    body = (await response.json()) as { detail?: unknown };
  } catch {
    body = null;
  }
  if (body && typeof body.detail === "string" && body.detail.trim().length > 0) {
    return body.detail;
  }
  if (body && Array.isArray(body.detail)) {
    const messages = body.detail.map((item) => {
      if (item && typeof item === "object" && "msg" in item) {
        return String((item as { msg: unknown }).msg);
      }
      return String(item);
    });
    if (messages.length > 0) {
      return messages.join("; ");
    }
  }
  return `The mock backend answered ${response.status}. Check the service and try again.`;
}

async function requestInspection<T>(
  path: string,
  body: BodyInit,
  contentType: string,
  signal?: AbortSignal,
): Promise<T> {
  const guard = guardRequest(signal, uploadTimeoutMs);
  try {
    let response: Response;
    try {
      response = await fetch(path, {
        method: "POST",
        body,
        signal: guard.signal,
        cache: "no-store",
        headers: { "Content-Type": contentType, Accept: "application/json" },
      });
    } catch (error) {
      if (error instanceof Error && error.name === "AbortError") {
        throw new Error("The inspection timed out before the backend answered. Try again.");
      }
      throw new Error(
        "The mock backend could not be reached. Check that the FastAPI service runs on port 8000, then try again.",
      );
    }
    if (!response.ok) {
      throw new Error(await describeFailure(response));
    }
    return (await response.json()) as T;
  } finally {
    guard.release();
  }
}

export function inspectImageToRecord(image: PngPayload, signal?: AbortSignal) {
  return requestInspection<InspectionResult>(
    "/api/inspections/image-to-record",
    new Blob([image.bytes], { type: "image/png" }),
    "image/png",
    signal,
  );
}

export function inspectImageVsImage(
  input: { invoice: PngPayload; purchaseOrder: PngPayload; fixtureId: string },
  signal?: AbortSignal,
) {
  return requestInspection<InspectionResult>(
    "/api/inspections/image-vs-image",
    JSON.stringify({
      invoice_image_base64: input.invoice.base64,
      purchase_order_image_base64: input.purchaseOrder.base64,
      fixture_id: input.fixtureId,
    }),
    "application/json",
    signal,
  );
}

export function inspectImageVsApi(
  input: { image: PngPayload; contractNo: string; fixtureId: string },
  signal?: AbortSignal,
) {
  return requestInspection<InspectionResult>(
    "/api/inspections/image-vs-api",
    JSON.stringify({
      image_base64: input.image.base64,
      contract_no: input.contractNo.trim() || null,
      fixture_id: input.fixtureId,
    }),
    "application/json",
    signal,
  );
}

export type ReviewStatus = "NEEDS_REVIEW" | "READY_TO_APPROVE" | "CONFIRMED";

export type AuditEvent = {
  event_id: number;
  event_type: string;
  actor: string;
  occurred_at: string;
  details: Record<string, unknown>;
};

export type ReviewPayload = {
  inspection_id: string;
  profile_id: string;
  status: ReviewStatus;
  original_result: InspectionResult;
  human_values: Record<string, unknown>;
  audit_events: AuditEvent[];
  checklist?: ChecklistItem[];
};

export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function requestReview<T>(
  path: string,
  init: { method: string; body?: string },
  signal?: AbortSignal,
): Promise<T> {
  const guard = guardRequest(signal);
  try {
    let response: Response;
    try {
      response = await fetch(path, {
        method: init.method,
        body: init.body,
        signal: guard.signal,
        cache: "no-store",
        headers: {
          Accept: "application/json",
          ...(init.body ? { "Content-Type": "application/json" } : {}),
        },
      });
    } catch (error) {
      if (error instanceof Error && error.name === "AbortError") {
        throw new ApiError("The review request timed out. Check the mock backend and try again.", 0);
      }
      throw new ApiError(
        "The mock backend could not be reached. Check that the FastAPI service runs on port 8000, then try again.",
        0,
      );
    }
    if (!response.ok) {
      throw new ApiError(await describeFailure(response), response.status);
    }
    return (await response.json()) as T;
  } finally {
    guard.release();
  }
}

export function getReview(inspectionId: string, signal?: AbortSignal) {
  return requestReview<ReviewPayload>(
    `/api/inspections/${encodeURIComponent(inspectionId)}`,
    { method: "GET" },
    signal,
  );
}

export function editInspectionField(
  inspectionId: string,
  input: { field: string; value: unknown; actor: string; reason: string },
  signal?: AbortSignal,
) {
  return requestReview<ReviewPayload>(
    `/api/inspections/${encodeURIComponent(inspectionId)}/fields`,
    { method: "PATCH", body: JSON.stringify(input) },
    signal,
  );
}

export function recheckInspection(inspectionId: string, actor: string, signal?: AbortSignal) {
  return requestReview<ReviewPayload>(
    `/api/inspections/${encodeURIComponent(inspectionId)}/recheck`,
    { method: "POST", body: JSON.stringify({ actor }) },
    signal,
  );
}

export function confirmInspection(
  inspectionId: string,
  input: { actor: string; reason: string },
  signal?: AbortSignal,
) {
  return requestReview<ReviewPayload>(
    `/api/inspections/${encodeURIComponent(inspectionId)}/confirm`,
    { method: "POST", body: JSON.stringify({ action: "confirm", actor: input.actor, reason: input.reason }) },
    signal,
  );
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
