import type { DocumentPayload } from "@/lib/png";

export type ProfileRule = {
  rule_name: string;
  enabled?: boolean;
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
  export_endpoint?: string | null;
  rules: ProfileRule[];
  action_label: string;
  warning_conditions: string[];
  ai_policies?: string[];
  item_aliases?: Record<string, string[]>;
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

export type AgentStepType =
  | "classify"
  | "plan"
  | "tool_call"
  | "anomaly_scan"
  | "policy_check"
  | "synthesize";

export type AgentStep = {
  step_index: number;
  step_type: AgentStepType;
  tool_name?: string | null;
  summary: string;
  input_summary?: string | null;
  output_summary?: string | null;
};

export type ContextualAnomaly = {
  code: string;
  severity: "WARNING" | "INFO";
  title: string;
  detail: string;
  evidence?: string | null;
  remediation?: string | null;
};

export type TriageClassifiedDocument = {
  filename: string;
  detected_role: string;
};

export type TriageSummary = {
  detected_profile_id: string;
  classified_documents: TriageClassifiedDocument[];
  auto_lookup_used: boolean;
  routing_reason: string;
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
  agent_steps?: AgentStep[];
  anomalies?: ContextualAnomaly[];
  executive_summary?: string | null;
  recommended_action?: string | null;
  draft_vendor_memo?: string | null;
  risk_level?: "LOW" | "MEDIUM" | "HIGH";
  executive_brief_lines?: string[];
  triage?: TriageSummary | null;
};

export type ProfileSynthesisChange = {
  field: string;
  before: unknown;
  after: unknown;
};

export type ProfileSynthesisResult = {
  profile_id: string;
  draft_profile: ProfileDefinition;
  synthesis_summary: string;
  applied_changes: ProfileSynthesisChange[];
  source: string;
};

export type ProfileEditPattern = {
  field: string;
  original_value: unknown;
  edited_value: unknown;
  count: number;
  inspection_ids: string[];
};

export type ProfileSuggestionKind = "item_alias" | "ai_policy" | "warning_condition";

export type ProfileSuggestion = {
  suggestion_id: string;
  kind: ProfileSuggestionKind;
  title: string;
  reason: string;
  canonical_item?: string;
  alias_value?: string;
  policy_text?: string;
  warning_text?: string;
};

export type ProfileCorrections = {
  profile_id: string;
  total_field_edits: number;
  edit_patterns: ProfileEditPattern[];
  suggestions: ProfileSuggestion[];
  summary: string;
};

export type AgentTriageResult = InspectionResult & {
  triage?: TriageSummary | null;
  agent_steps?: AgentStep[];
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

export type RuntimeInfo = {
  provider_mode: "mock" | "live";
  topology?: string;
  ocr_api_style?: string;
  ocr_configured: boolean;
  llm_configured: boolean;
  ocr_auth_configured?: boolean;
  llm_auth_configured?: boolean;
};

export function fetchRuntimeInfo(signal?: AbortSignal) {
  return requestJson<RuntimeInfo>("/api/runtime", signal);
}

export function fetchProfiles(signal?: AbortSignal) {
  return requestJson<ProfileDefinition[]>("/api/profiles", signal);
}

export function fetchBackendHealth(signal?: AbortSignal) {
  return requestJson<BackendHealth>("/backend-health", signal);
}

async function requestProfile<T>(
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
        throw new ApiError("The profile request timed out. Check the mock backend and try again.", 0);
      }
      throw new ApiError(
        "The mock backend could not be reached. Check that the FastAPI service runs on port 8098, then try again.",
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

export function getProfile(profileId: string, signal?: AbortSignal) {
  return requestProfile<ProfileDefinition>(
    `/api/profiles/${encodeURIComponent(profileId)}`,
    { method: "GET" },
    signal,
  );
}

export function updateProfile(
  profileId: string,
  profile: ProfileDefinition,
  signal?: AbortSignal,
) {
  return requestProfile<ProfileDefinition>(
    `/api/profiles/${encodeURIComponent(profileId)}`,
    { method: "PUT", body: JSON.stringify(profile) },
    signal,
  );
}

export function synthesizeProfileDraft(
  profileId: string,
  prompt: string,
  locale: "th" | "en",
  signal?: AbortSignal,
) {
  return requestProfile<ProfileSynthesisResult>(
    `/api/profiles/${encodeURIComponent(profileId)}/synthesize`,
    { method: "POST", body: JSON.stringify({ prompt, locale }) },
    signal,
  );
}

export function fetchProfileCorrections(
  profileId: string,
  locale: "th" | "en",
  signal?: AbortSignal,
) {
  return requestProfile<ProfileCorrections>(
    `/api/profiles/${encodeURIComponent(profileId)}/learn-corrections?locale=${locale}`,
    { method: "GET" },
    signal,
  );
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
        "The mock backend could not be reached. Check that the FastAPI service runs on port 8098, then try again.",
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

export function inspectImageToRecord(
  image: DocumentPayload,
  locale: "th" | "en" = "th",
  signal?: AbortSignal,
) {
  return requestInspection<InspectionResult>(
    `/api/inspections/image-to-record?locale=${locale}`,
    new Blob([image.bytes], { type: image.mimeType }),
    image.mimeType,
    signal,
  );
}

export function inspectImageVsImage(
  input: {
    invoice: DocumentPayload;
    purchaseOrder?: DocumentPayload | null;
    purchaseOrderNumber?: string;
    billingNote?: DocumentPayload | null;
    fixtureId: string;
  },
  locale: "th" | "en" = "th",
  signal?: AbortSignal,
) {
  const body: Record<string, string> = {
    invoice_image_base64: input.invoice.base64,
    fixture_id: input.fixtureId,
    locale,
  };
  if (input.purchaseOrder) {
    body.purchase_order_image_base64 = input.purchaseOrder.base64;
  }
  const purchaseOrderNumber = input.purchaseOrderNumber?.trim();
  if (purchaseOrderNumber) {
    body.purchase_order_number = purchaseOrderNumber;
  }
  if (input.billingNote) {
    body.billing_note_image_base64 = input.billingNote.base64;
  }
  return requestInspection<InspectionResult>(
    "/api/inspections/image-vs-image",
    JSON.stringify(body),
    "application/json",
    signal,
  );
}

export function inspectImageVsApi(
  input: { image: DocumentPayload; contractNo: string; fixtureId: string },
  locale: "th" | "en" = "th",
  signal?: AbortSignal,
) {
  return requestInspection<InspectionResult>(
    "/api/inspections/image-vs-api",
    JSON.stringify({
      image_base64: input.image.base64,
      contract_no: input.contractNo.trim() || null,
      fixture_id: input.fixtureId,
      locale,
    }),
    "application/json",
    signal,
  );
}

export type TriageDocumentInput = {
  filename: string;
  content_type: string;
  data_base64: string;
};

export function agentTriage(
  input: {
    documents: TriageDocumentInput[];
    hintText?: string;
    fixtureId?: string | null;
  },
  locale: "th" | "en" = "th",
  signal?: AbortSignal,
) {
  const body: Record<string, unknown> = { documents: input.documents, locale };
  const hint = input.hintText?.trim();
  if (hint) {
    body.hint_text = hint;
  }
  if (input.fixtureId) {
    body.fixture_id = input.fixtureId;
  }
  return requestInspection<AgentTriageResult>(
    "/api/agent/triage",
    JSON.stringify(body),
    "application/json",
    signal,
  );
}

export type CopilotAnswer = {
  inspection_id: string;
  answer: string;
  tools_used: string[];
  suggested_followups: string[];
  audit_events: AuditEvent[];
};

export type DraftedMemo = {
  inspection_id: string;
  subject: string;
  body: string;
  recommended_action: string;
  tone: string;
  locale: string;
  audit_events: AuditEvent[];
};

export function askInspectionCopilot(
  inspectionId: string,
  input: { actor: string; message: string; locale: "th" | "en" },
  signal?: AbortSignal,
) {
  return requestReview<CopilotAnswer>(
    `/api/inspections/${encodeURIComponent(inspectionId)}/copilot`,
    { method: "POST", body: JSON.stringify(input) },
    signal,
  );
}

export function draftInspectionMemo(
  inspectionId: string,
  input: { actor: string; tone: "polite_vendor" | "internal_escalation"; locale: "th" | "en" },
  signal?: AbortSignal,
) {
  return requestReview<DraftedMemo>(
    `/api/inspections/${encodeURIComponent(inspectionId)}/draft-memo`,
    { method: "POST", body: JSON.stringify(input) },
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
        "The mock backend could not be reached. Check that the FastAPI service runs on port 8098, then try again.",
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

export type InspectionSummary = {
  inspection_id: string;
  profile_id: string;
  mode: InspectionMode;
  status: ReviewStatus;
  overall_status: OverallStatus | null;
  checks_passed: number;
  checks_total: number;
  audit_count: number;
  created_at: string;
  updated_at: string;
};

export type RecentInspections = {
  count: number;
  inspections: InspectionSummary[];
};

export function fetchRecentInspections(limit = 10, signal?: AbortSignal) {
  return requestJson<RecentInspections>(`/api/inspections?limit=${limit}`, signal);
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

export function recheckInspection(
  inspectionId: string,
  actor: string,
  locale: "th" | "en" = "th",
  signal?: AbortSignal,
) {
  return requestReview<ReviewPayload>(
    `/api/inspections/${encodeURIComponent(inspectionId)}/recheck`,
    { method: "POST", body: JSON.stringify({ actor, locale }) },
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

export type ConfirmedCsv = {
  raw: string;
  header: string[];
  rows: string[][];
};

export function parseCsvTable(raw: string): { header: string[]; rows: string[][] } {
  const records: string[][] = [];
  let record: string[] = [];
  let field = "";
  let quoted = false;
  let index = 0;
  while (index < raw.length) {
    const char = raw[index];
    if (quoted) {
      if (char === '"') {
        if (raw[index + 1] === '"') {
          field += '"';
          index += 2;
          continue;
        }
        quoted = false;
        index += 1;
        continue;
      }
      field += char;
      index += 1;
      continue;
    }
    if (char === '"') {
      quoted = true;
      index += 1;
      continue;
    }
    if (char === ",") {
      record.push(field);
      field = "";
      index += 1;
      continue;
    }
    if (char === "\r" || char === "\n") {
      if (char === "\r" && raw[index + 1] === "\n") {
        index += 1;
      }
      record.push(field);
      records.push(record);
      record = [];
      field = "";
      index += 1;
      continue;
    }
    field += char;
    index += 1;
  }
  if (record.length > 0 || field.length > 0) {
    record.push(field);
    records.push(record);
  }
  const header = records.shift() ?? [];
  return { header, rows: records };
}

const exportTimeoutMs = 15000;

export async function fetchConfirmedCsv(signal?: AbortSignal): Promise<ConfirmedCsv> {
  const guard = guardRequest(signal, exportTimeoutMs);
  try {
    let response: Response;
    try {
      response = await fetch("/api/exports/confirmed.csv", {
        method: "GET",
        signal: guard.signal,
        cache: "no-store",
        headers: { Accept: "text/csv" },
      });
    } catch (error) {
      if (error instanceof Error && error.name === "AbortError") {
        throw new Error("The confirmed export timed out before the mock backend answered. Try again.");
      }
      throw new Error(
        "The confirmed export could not be reached. Check that the FastAPI service runs on port 8098, then try again.",
      );
    }
    if (!response.ok) {
      throw new Error(await describeFailure(response));
    }
    const raw = await response.text();
    const { header, rows } = parseCsvTable(raw);
    return { raw, header, rows };
  } finally {
    guard.release();
  }
}

export type ConfirmedJsonFeed = {
  count: number;
  records: Record<string, unknown>[];
  raw: string;
};

export async function fetchConfirmedJson(signal?: AbortSignal): Promise<ConfirmedJsonFeed> {
  const guard = guardRequest(signal, exportTimeoutMs);
  try {
    let response: Response;
    try {
      response = await fetch("/api/exports/confirmed.json", {
        method: "GET",
        signal: guard.signal,
        cache: "no-store",
        headers: { Accept: "application/json" },
      });
    } catch (error) {
      if (error instanceof Error && error.name === "AbortError") {
        throw new Error("The confirmed JSON feed timed out before the mock backend answered. Try again.");
      }
      throw new Error(
        "The confirmed JSON feed could not be reached. Check that the FastAPI service runs on port 8098, then try again.",
      );
    }
    if (!response.ok) {
      throw new Error(await describeFailure(response));
    }
    const raw = await response.text();
    const payload = JSON.parse(raw) as { count?: unknown; records?: unknown };
    const records = Array.isArray(payload.records)
      ? payload.records.filter(
          (record): record is Record<string, unknown> => Boolean(record) && typeof record === "object",
        )
      : [];
    const count = typeof payload.count === "number" ? payload.count : records.length;
    return { count, records, raw };
  } finally {
    guard.release();
  }
}

export function formatRuleName(value: string) {
  const words = value.replaceAll("_", " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}

export function describeValue(value: unknown) {
  if (Array.isArray(value)) {
    return value.length === 0
      ? "none"
      : value
          .map((item) => (item && typeof item === "object" ? JSON.stringify(item) : String(item)))
          .join(", ");
  }
  if (value === null || value === undefined) {
    return "not set";
  }
  if (typeof value === "object") {
    return JSON.stringify(value);
  }
  return String(value);
}
