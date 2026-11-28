"use client";

import { useEffect, useState, type CSSProperties } from "react";

import { AgentInsightsPanel } from "@/components/AgentInsightsPanel";
import { AuditHistoryDrawer } from "@/components/AuditHistoryDrawer";
import { StatusBadge, type StatusKind } from "@/components/StatusBadge";
import {
  ApiError,
  confirmInspection,
  describeValue,
  editInspectionField,
  getReview,
  recheckInspection,
  type AuditEvent,
  type ChecklistItem,
  type InspectionResult,
  type ProfileDefinition,
  type ReviewPayload,
  type ReviewStatus,
} from "@/lib/api";
import {
  localizeBackendText,
  localizeDefaultText,
  localizeFieldPath,
  localizeMode,
  localizeRiskLabel,
  localizeRuleName,
  useLanguage,
  type Translate,
} from "@/lib/i18n";
import { tokens } from "@/styles/tokens";

type InspectionReviewPanelProps = {
  inspection: InspectionResult;
  profile: ProfileDefinition | null;
  onStatusChange?: (status: ReviewStatus) => void;
  onChecklistChange?: (checklist: ChecklistItem[]) => void;
};

type LoadState = "loading" | "ready" | "error";

type BusyAction = "edit" | "recheck" | "confirm" | null;

const styles = {
  body: {
    display: "flex",
    flexDirection: "column" as const,
    gap: tokens.space.x4,
    minWidth: 0,
  },
  summaryGrid: {
    display: "grid",
    gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))",
    gap: tokens.space.x3,
    margin: `${tokens.space.x3} 0 0`,
  },
  summaryLabel: {
    margin: `0 0 ${tokens.space.x1}`,
    fontSize: tokens.type.caption.size,
    fontWeight: 600,
    lineHeight: tokens.type.caption.lineHeight,
    color: tokens.color.ink,
  },
  summaryValue: {
    display: "flex",
    flexWrap: "wrap" as const,
    alignItems: "center",
    gap: tokens.space.x1,
    margin: 0,
    overflowWrap: "anywhere" as const,
    fontSize: tokens.type.body.size,
    fontWeight: tokens.type.body.weight,
    lineHeight: tokens.type.body.lineHeight,
    color: tokens.color.inkSecondary,
  },
  section: {
    marginTop: tokens.space.x2,
    paddingTop: tokens.space.x4,
    borderTop: `1px solid ${tokens.color.border}`,
  },
  subheading: {
    margin: `0 0 ${tokens.space.x1}`,
    fontSize: tokens.type.sectionTitle.size,
    fontWeight: tokens.type.sectionTitle.weight,
    lineHeight: tokens.type.sectionTitle.lineHeight,
    color: tokens.color.ink,
  },
  note: {
    margin: 0,
    fontSize: tokens.type.caption.size,
    fontWeight: tokens.type.caption.weight,
    lineHeight: tokens.type.caption.lineHeight,
    color: tokens.color.inkSecondary,
  },
  fieldList: {
    display: "flex",
    flexDirection: "column" as const,
    gap: tokens.space.x2,
    maxHeight: "360px",
    marginTop: tokens.space.x3,
    paddingRight: tokens.space.x1,
    overflowY: "auto" as const,
  },
  fieldRow: {
    display: "grid",
    gridTemplateColumns: "repeat(auto-fit, minmax(170px, 1fr))",
    gap: tokens.space.x3,
    minWidth: 0,
    padding: tokens.space.x3,
    border: `1px solid ${tokens.color.border}`,
    borderRadius: tokens.radius.control,
  },
  fieldCell: {
    minWidth: 0,
  },
  fieldAction: {
    display: "flex",
    alignItems: "flex-end",
    justifyContent: "flex-end",
    minWidth: 0,
  },
  fieldLabel: {
    margin: `0 0 ${tokens.space.x1}`,
    fontSize: tokens.type.caption.size,
    fontWeight: 600,
    lineHeight: tokens.type.caption.lineHeight,
    color: tokens.color.ink,
  },
  fieldValue: {
    margin: 0,
    overflowWrap: "anywhere" as const,
    fontSize: tokens.type.body.size,
    fontWeight: tokens.type.body.weight,
    lineHeight: tokens.type.body.lineHeight,
    color: tokens.color.inkSecondary,
  },
  fieldValueStrong: {
    margin: 0,
    display: "flex",
    flexWrap: "wrap" as const,
    alignItems: "center",
    gap: tokens.space.x1,
    overflowWrap: "anywhere" as const,
    fontSize: tokens.type.body.size,
    fontWeight: 600,
    lineHeight: tokens.type.body.lineHeight,
    color: tokens.color.ink,
  },
  evidence: {
    margin: `${tokens.space.x1} 0 0`,
    overflowWrap: "anywhere" as const,
    fontSize: tokens.type.caption.size,
    fontWeight: tokens.type.caption.weight,
    lineHeight: tokens.type.caption.lineHeight,
    color: tokens.color.inkSecondary,
  },
  editForm: {
    marginTop: tokens.space.x4,
    padding: tokens.space.x3,
    border: `1px solid ${tokens.color.border}`,
    borderRadius: tokens.radius.control,
    background: tokens.color.surface,
  },
  editGrid: {
    display: "grid",
    gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))",
    gap: tokens.space.x3,
    marginTop: tokens.space.x2,
    alignItems: "start",
  },
  field: {
    display: "flex",
    flexDirection: "column" as const,
    gap: tokens.space.x1,
    minWidth: 0,
  },
  label: {
    fontSize: tokens.type.caption.size,
    fontWeight: 600,
    lineHeight: tokens.type.caption.lineHeight,
    color: tokens.color.ink,
  },
  help: {
    margin: 0,
    fontSize: tokens.type.caption.size,
    fontWeight: tokens.type.caption.weight,
    lineHeight: tokens.type.caption.lineHeight,
    color: tokens.color.inkSecondary,
  },
  input: {
    width: "100%",
    minHeight: tokens.control.height,
    padding: `${tokens.space.x2} ${tokens.space.x3}`,
    border: `1px solid ${tokens.color.border}`,
    borderRadius: tokens.radius.control,
    background: tokens.color.surface,
    color: tokens.color.ink,
    fontSize: tokens.type.body.size,
    fontWeight: tokens.type.body.weight,
    lineHeight: tokens.type.body.lineHeight,
    fontFamily: "inherit",
  },
  actorRow: {
    display: "grid",
    gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))",
    gap: tokens.space.x3,
    alignItems: "start",
  },
  error: {
    display: "flex",
    alignItems: "flex-start",
    gap: tokens.space.x1,
    margin: `${tokens.space.x1} 0 0`,
    fontSize: tokens.type.caption.size,
    fontWeight: tokens.type.caption.weight,
    lineHeight: tokens.type.caption.lineHeight,
    color: tokens.color.status.danger.foreground,
  },
  errorIcon: {
    flex: "none",
    display: "inline-flex",
    width: tokens.size.iconSmall,
    height: tokens.size.iconSmall,
    marginTop: tokens.space.x1,
  },
  tableFrame: {
    maxHeight: "420px",
    marginTop: tokens.space.x3,
    overflow: "auto" as const,
    border: `1px solid ${tokens.color.border}`,
    borderRadius: tokens.radius.control,
    background: tokens.color.surface,
  },
  table: {
    width: "100%",
    minWidth: "700px",
    borderCollapse: "collapse" as const,
    fontSize: tokens.type.body.size,
    lineHeight: tokens.type.body.lineHeight,
  },
  tableHead: {
    position: "sticky" as const,
    top: 0,
    zIndex: 1,
    padding: tokens.space.x2,
    borderBottom: `1px solid ${tokens.color.border}`,
    background: tokens.color.strip,
    color: tokens.color.ink,
    fontSize: tokens.type.caption.size,
    fontWeight: 600,
    lineHeight: tokens.type.caption.lineHeight,
    textAlign: "left" as const,
    verticalAlign: "top" as const,
  },
  tableCell: {
    padding: tokens.space.x2,
    borderBottom: `1px solid ${tokens.color.border}`,
    color: tokens.color.inkSecondary,
    verticalAlign: "top" as const,
    overflowWrap: "anywhere" as const,
  },
  tableCellStrong: {
    padding: tokens.space.x2,
    borderBottom: `1px solid ${tokens.color.border}`,
    color: tokens.color.ink,
    fontWeight: 600,
    verticalAlign: "top" as const,
    overflowWrap: "anywhere" as const,
  },
  decision: {
    marginTop: tokens.space.x2,
    paddingTop: tokens.space.x4,
    borderTop: `1px solid ${tokens.color.border}`,
  },
  decisionGrid: {
    display: "grid",
    gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))",
    gap: tokens.space.x3,
    marginTop: tokens.space.x2,
    alignItems: "start",
  },
  actionRow: {
    display: "flex",
    flexWrap: "wrap" as const,
    alignItems: "center",
    gap: tokens.space.x2,
    marginTop: tokens.space.x3,
  },
  busyText: {
    margin: 0,
    fontSize: tokens.type.caption.size,
    fontWeight: tokens.type.caption.weight,
    lineHeight: tokens.type.caption.lineHeight,
    color: tokens.color.inkSecondary,
  },
  notice: {
    display: "flex",
    alignItems: "flex-start",
    gap: tokens.space.x2,
    marginTop: tokens.space.x3,
    padding: tokens.space.x3,
    borderRadius: tokens.radius.control,
    background: tokens.color.strip,
    color: tokens.color.inkSecondary,
    fontSize: tokens.type.caption.size,
    fontWeight: tokens.type.caption.weight,
    lineHeight: tokens.type.caption.lineHeight,
  },
  conflict: {
    display: "flex",
    alignItems: "flex-start",
    gap: tokens.space.x2,
    marginTop: tokens.space.x3,
    padding: tokens.space.x3,
    borderRadius: tokens.radius.control,
    background: tokens.color.status.danger.background,
    color: tokens.color.status.danger.foreground,
  },
  conflictIcon: {
    flex: "none",
    display: "inline-flex",
    width: tokens.size.iconMedium,
    height: tokens.size.iconMedium,
    marginTop: tokens.space.x1,
  },
  conflictTitle: {
    margin: 0,
    fontSize: tokens.type.body.size,
    fontWeight: 600,
    lineHeight: tokens.type.sectionTitle.lineHeight,
  },
  conflictText: {
    margin: `${tokens.space.x1} 0 0`,
    overflowWrap: "anywhere" as const,
    fontSize: tokens.type.caption.size,
    fontWeight: tokens.type.caption.weight,
    lineHeight: tokens.type.caption.lineHeight,
  },
  stateActions: {
    marginTop: tokens.space.x1,
  },
} satisfies Record<string, CSSProperties>;

function AlertIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M12 3 2.5 20h19L12 3Z" />
      <path d="M12 9v5" />
      <path d="M12 17h.01" />
    </svg>
  );
}

function PencilIcon() {
  return (
    <svg
      className="badge-icon"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M4 20h4L18 10l-4-4L4 16v4Z" />
      <path d="m14 6 4 4" />
    </svg>
  );
}

function CheckIcon() {  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M4 12.5 9 17.5 20 6.5" />
    </svg>
  );
}

function FieldError({ id, message }: { id: string; message?: string | null }) {
  if (!message) {
    return null;
  }
  return (
    <p id={id} role="alert" style={styles.error}>
      <span style={styles.errorIcon} aria-hidden="true">
        <AlertIcon />
      </span>
      <span>{message}</span>
    </p>
  );
}

function displayText(value: unknown, t: Translate) {
  if (value === null || value === undefined) {
    return t("none");
  }
  if (typeof value === "string" && value.trim().length === 0) {
    return t("none");
  }
  if (Array.isArray(value) && value.length === 0) {
    return t("none");
  }
  return describeValue(value);
}

const signatureFieldPattern = /(\.signed|\.approver_signed|signature_present)$/;
const booleanFieldPattern = /(\.signed|\.approver_signed|\.is_tax_invoice|signature_present)$/;

function isBooleanEditorField(field: string, value: unknown) {
  return typeof value === "boolean" || booleanFieldPattern.test(field);
}

function booleanFieldLabel(field: string, value: boolean, t: Translate) {
  if (field.endsWith(".is_tax_invoice")) {
    return value ? t("Tax invoice") : t("Not a tax invoice");
  }
  return value ? t("Signed") : t("No signature");
}

function fieldDisplayText(field: string, value: unknown, t: Translate) {
  if (typeof value === "boolean" && signatureFieldPattern.test(field)) {
    return `${value ? "true" : "false"} (${booleanFieldLabel(field, value, t)})`;
  }
  return displayText(value, t);
}

function valueForInput(value: unknown) {
  if (value === null || value === undefined) {
    return "";
  }
  if (typeof value === "string") {
    return value;
  }
  if (typeof value === "number" || typeof value === "boolean") {
    return String(value);
  }
  return JSON.stringify(value);
}

function parseValueInput(text: string): unknown {
  const trimmed = text.trim();
  if (trimmed.length === 0) {
    return "";
  }
  if (trimmed === "true") {
    return true;
  }
  if (trimmed === "false") {
    return false;
  }
  if (trimmed === "null") {
    return null;
  }
  if (/^-?\d+(\.\d+)?$/.test(trimmed)) {
    return Number(trimmed);
  }
  if (trimmed.startsWith("[") || trimmed.startsWith("{")) {
    try {
      return JSON.parse(trimmed) as unknown;
    } catch {
      return text;
    }
  }
  return text;
}

function sameValue(first: unknown, second: unknown) {
  return JSON.stringify(first) === JSON.stringify(second);
}

function flattenFieldPaths(value: unknown, prefix = ""): string[] {
  if (!value || typeof value !== "object" || Array.isArray(value)) {
    return prefix ? [prefix] : [];
  }
  const paths: string[] = [];
  for (const [key, child] of Object.entries(value as Record<string, unknown>)) {
    const path = prefix ? `${prefix}.${key}` : key;
    if (child && typeof child === "object" && !Array.isArray(child)) {
      paths.push(...flattenFieldPaths(child, path));
    } else {
      paths.push(path);
    }
  }
  return paths;
}

function readPath(source: Record<string, unknown>, path: string): unknown {
  let current: unknown = source;
  for (const part of path.split(".")) {
    if (!current || typeof current !== "object") {
      return undefined;
    }
    current = (current as Record<string, unknown>)[part];
  }
  return current;
}

function runtimeStatusFor(processingNode: string): StatusKind {
  return processingNode.toLowerCase().includes("mock") ? "MOCK" : "LIVE";
}

function RiskCrossIcon() {
  return (
    <svg
      className="badge-icon"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="m6 6 12 12" />
      <path d="m18 6-12 12" />
    </svg>
  );
}

function RiskBadge({ level }: { level: "LOW" | "MEDIUM" | "HIGH" }) {
  const { locale } = useLanguage();
  const tone = level === "HIGH" ? "danger" : level === "MEDIUM" ? "warning" : "success";
  return (
    <span className={`badge badge--${tone}`} data-risk-badge>
      {level === "HIGH" ? <RiskCrossIcon /> : level === "MEDIUM" ? <AlertIcon /> : <CheckIcon />}
      {localizeRiskLabel(level, locale)}
    </span>
  );
}

function evidenceFor(result: InspectionResult, field: string) {
  const root = field.split(".")[0];
  const evidence = result.field_evidence?.[field] ?? result.field_evidence?.[root];
  if (!evidence || typeof evidence !== "object") {
    return null;
  }
  const record = evidence as Record<string, unknown>;
  const confidence = typeof record.confidence === "number" ? record.confidence : undefined;
  const source = typeof record.source === "string" ? record.source : undefined;
  if (confidence === undefined && source === undefined) {
    return null;
  }
  return { confidence, source };
}

function latencyText(result: InspectionResult, t: Translate) {
  if (typeof result.latency_sec !== "number" || Number.isNaN(result.latency_sec)) {
    return t("none");
  }
  return `${result.latency_sec.toFixed(2)} s`;
}

function errorMessage(error: unknown, t: Translate) {
  if (error instanceof Error && error.message.trim().length > 0) {
    return error.message;
  }
  return t("The review request did not complete. Check the mock backend and try again.");
}

export function InspectionReviewPanel({
  inspection,
  profile,
  onStatusChange,
  onChecklistChange,
}: InspectionReviewPanelProps) {
  const { locale, t } = useLanguage();
  const [review, setReview] = useState<ReviewPayload | null>(null);
  const [checklist, setChecklist] = useState<ChecklistItem[]>([]);
  const [loadState, setLoadState] = useState<LoadState>("loading");
  const [loadError, setLoadError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);

  const [actor, setActor] = useState("");
  const [actorError, setActorError] = useState<string | null>(null);
  const [editField, setEditField] = useState("");
  const [editValue, setEditValue] = useState("");
  const [editReason, setEditReason] = useState("");
  const [editError, setEditError] = useState<string | null>(null);
  const [editServerError, setEditServerError] = useState<string | null>(null);
  const [checklistFresh, setChecklistFresh] = useState(true);
  const [confirmReason, setConfirmReason] = useState("");
  const [confirmError, setConfirmError] = useState<string | null>(null);
  const [conflict, setConflict] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState<BusyAction>(null);

  useEffect(() => {
    const controller = new AbortController();
    let mounted = true;
    setLoadState("loading");
    setLoadError(null);
    setReview(null);
    setChecklist([]);
    setEditField("");
    setEditValue("");
    setEditReason("");
    setEditError(null);
    setEditServerError(null);
    setChecklistFresh(true);
    setConfirmReason("");
    setConfirmError(null);
    setConflict(null);
    setNotice(null);
    getReview(inspection.inspection_id, controller.signal)
      .then((payload) => {
        if (!mounted) {
          return;
        }
        setReview(payload);
        const nextChecklist = payload.checklist ?? payload.original_result.checklist;
        setChecklist(nextChecklist);
        onChecklistChange?.(nextChecklist);
        setEditField(flattenFieldPaths(payload.original_result.extracted_data)[0] ?? "");
        setLoadState("ready");
        onStatusChange?.(payload.status);
      })
      .catch((error: unknown) => {
        if (!mounted) {
          return;
        }
        setLoadError(errorMessage(error, t));
        setLoadState("error");
      });
    return () => {
      mounted = false;
      controller.abort();
    };
  }, [inspection.inspection_id, attempt]);

  useEffect(() => {
    if (!review) {
      return;
    }
    setEditValue(valueForInput(review.human_values[editField]));
    setEditReason("");
    setEditError(null);
    setEditServerError(null);
  }, [editField, review]);

  const applyReview = (payload: ReviewPayload, fresh = true) => {
    setReview(payload);
    const nextChecklist = payload.checklist ?? checklist;
    setChecklist(nextChecklist);
    onChecklistChange?.(nextChecklist);
    setChecklistFresh(fresh);
    onStatusChange?.(payload.status);
  };

  const requireActor = () => {
    if (actor.trim().length > 0) {
      setActorError(null);
      return true;
    }
    setActorError(t("Enter the reviewer name before saving an edit, rechecking or confirming."));
    return false;
  };

  const saveEdit = async () => {
    if (!review || busy !== null) {
      return;
    }
    setEditError(null);
    setEditServerError(null);
    setConflict(null);
    setNotice(null);
    const actorOk = requireActor();
    const reasonMissing = editReason.trim().length === 0;
    if (reasonMissing) {
      setEditError(t("Enter a reason for this field edit before saving."));
    }
    if (!actorOk || reasonMissing) {
      if (!actorOk) {
        document.getElementById("review-actor")?.focus();
      } else {
        document.getElementById("review-edit-reason")?.focus();
      }
      return;
    }
    setBusy("edit");
    try {
      const payload = await editInspectionField(inspection.inspection_id, {
        field: editField,
        value: parseValueInput(editValue),
        actor: actor.trim(),
        reason: editReason.trim(),
      });
      applyReview(payload, false);
      setNotice(
        t("Saved the edit to {field}. Run recheck to recalculate the checklist.", {
          field: localizeFieldPath(editField, locale),
        }),
      );
    } catch (error: unknown) {
      setEditServerError(errorMessage(error, t));
    } finally {
      setBusy(null);
    }
  };

  const recheck = async () => {
    if (!review || busy !== null) {
      return;
    }
    setConflict(null);
    setNotice(null);
    setEditServerError(null);
    setConfirmError(null);
    if (!requireActor()) {
      document.getElementById("review-actor")?.focus();
      return;
    }
    setBusy("recheck");
    try {
      const payload = await recheckInspection(inspection.inspection_id, actor.trim(), locale);
      applyReview(payload);
      setNotice(t("Checklist recalculated from the current human values."));
    } catch (error: unknown) {
      setEditServerError(errorMessage(error, t));
    } finally {
      setBusy(null);
    }
  };

  const confirm = async () => {
    if (!review || busy !== null) {
      return;
    }
    setConflict(null);
    setNotice(null);
    setConfirmError(null);
    setEditServerError(null);
    const actorOk = requireActor();
    const reasonMissing = confirmReason.trim().length === 0;
    if (reasonMissing) {
      setConfirmError(t("Enter a reason for confirmation before pressing the action."));
    }
    if (!actorOk || reasonMissing) {
      if (!actorOk) {
        document.getElementById("review-actor")?.focus();
      } else {
        document.getElementById("review-confirm-reason")?.focus();
      }
      return;
    }
    setBusy("confirm");
    try {
      const payload = await confirmInspection(inspection.inspection_id, {
        actor: actor.trim(),
        reason: confirmReason.trim(),
      });
      applyReview(payload);
      setConfirmReason("");
      setNotice(
        t("The record is confirmed by a person and is ready for the confirmed-only export."),
      );
    } catch (error: unknown) {
      if (error instanceof ApiError && error.status === 409) {
        setConflict(error.message);
      } else {
        setConfirmError(errorMessage(error, t));
      }
    } finally {
      setBusy(null);
    }
  };

  const retry = () => setAttempt((value) => value + 1);

  if (loadState === "loading") {
    return (
      <section className="card" aria-labelledby="review-title" aria-busy="true">
        <div className="card-body">
          <div className="section-heading">
            <div>
              <h2 className="section-title" id="review-title">
                {t("Inspection review")}
              </h2>
              <p className="section-note">{t("Loading the staged record and its audit trail…")}</p>
            </div>
          </div>
          <p className="section-note" role="status">
            {t("Reading the review state from the mock backend.")}
          </p>
        </div>
      </section>
    );
  }

  if (loadState === "error" || !review) {
    return (
      <section className="card" aria-labelledby="review-title">
        <div className="card-body">
          <div className="section-heading">
            <div>
              <h2 className="section-title" id="review-title">
                {t("Inspection review")}
              </h2>
              <p className="section-note">{t("The staged record could not be opened.")}</p>
            </div>
          </div>
          <div className="state-panel" role="alert">
            <span className="state-icon state-icon--danger" aria-hidden="true">
              <AlertIcon />
            </span>
            <h3 className="state-title">{t("Review could not be loaded")}</h3>
            <p className="state-text">{loadError ?? t("The mock backend did not answer.")}</p>
            <div style={styles.stateActions}>
              <button type="button" className="button-secondary" onClick={retry}>
                {t("Retry")}
              </button>
            </div>
          </div>
        </div>
      </section>
    );
  }

  const original = review.original_result;
  const extractedFields = flattenFieldPaths(original.extracted_data);
  const passing = checklist.filter((item) => item.status === "PASS").length;
  const actionLabel = profile?.action_label?.trim()
    ? localizeDefaultText(profile.action_label.trim(), locale)
    : t("Confirm record");
  const editedCount = extractedFields.filter(
    (field) =>
      !sameValue(readPath(original.extracted_data, field), readPath(review.human_values, field)),
  ).length;
  const selectedFieldValue = review.human_values[editField];
  const selectedBooleanField = isBooleanEditorField(editField, selectedFieldValue);

  return (
    <section className="card" aria-labelledby="review-title" aria-busy={busy !== null}>
      <div className="card-body">
        <div className="section-heading">
          <div style={{ minWidth: 0 }}>
            <h2 className="section-title" id="review-title">
              {t("Inspection review")}
            </h2>
            <p className="section-note">
              {t(
                "A person decides here. The AI result stays visible, and nothing is confirmed until the profile action is pressed.",
              )}
            </p>
          </div>
          <StatusBadge status={review.status} />
        </div>

        <dl style={styles.summaryGrid}>
          <div>
            <dt style={styles.summaryLabel}>{t("Inspection ID")}</dt>
            <dd style={styles.summaryValue}>
              <span className="identifier">{review.inspection_id}</span>
            </dd>
          </div>
          <div>
            <dt style={styles.summaryLabel}>{t("Profile")}</dt>
            <dd style={styles.summaryValue}>
              <span className="identifier">
                {localizeDefaultText(profile?.name?.trim() ?? "", locale) || review.profile_id}
              </span>
            </dd>
          </div>
          <div>
            <dt style={styles.summaryLabel}>{t("Mode")}</dt>
            <dd style={styles.summaryValue}>{localizeMode(original.mode, locale)}</dd>
          </div>
          <div>
            <dt style={styles.summaryLabel}>{t("AI result")}</dt>
            <dd style={styles.summaryValue}>
              <StatusBadge status={original.overall_status} />
            </dd>
          </div>
          <div>
            <dt style={styles.summaryLabel}>{t("Risk level")}</dt>
            <dd style={styles.summaryValue}>
              {original.risk_level ? (
                <RiskBadge level={original.risk_level} />
              ) : (
                t("not set")
              )}
            </dd>
          </div>
          <div>
            <dt style={styles.summaryLabel}>{t("Processing node")}</dt>
            <dd style={styles.summaryValue}>
              <StatusBadge status={runtimeStatusFor(original.processing_node)} />
              <span className="identifier">{localizeBackendText(original.processing_node, locale)}</span>
            </dd>
          </div>
          <div>
            <dt style={styles.summaryLabel}>{t("Latency")}</dt>
            <dd style={styles.summaryValue}>{latencyText(original, t)}</dd>
          </div>
          <div>
            <dt style={styles.summaryLabel}>{t("Checks passing")}</dt>
            <dd style={styles.summaryValue}>
              {t("{passing} of {total}", { passing, total: checklist.length })}
            </dd>
          </div>
          <div>
            <dt style={styles.summaryLabel}>{t("Human edits")}</dt>
            <dd style={styles.summaryValue}>
              {t("{edited} of {total} fields", {
                edited: editedCount,
                total: extractedFields.length,
              })}
            </dd>
          </div>
        </dl>

        <div style={styles.section}>
          <h3 style={styles.subheading}>{t("Reviewer")}</h3>
          <p style={styles.note}>
            {t("Every edit, recheck and confirmation is written to the audit trail with this name.")}
          </p>
          <div style={styles.actorRow}>
            <div style={styles.field}>
              <label htmlFor="review-actor" style={styles.label}>
                {t("Reviewer name")}
              </label>
              <input
                id="review-actor"
                type="text"
                value={actor}
                autoComplete="off"
                spellCheck={false}
                placeholder={t("Sample Reviewer")}
                disabled={busy !== null}
                style={styles.input}
                aria-invalid={actorError ? true : undefined}
                aria-describedby={actorError ? "review-actor-error" : undefined}
                onChange={(event) => {
                  setActor(event.target.value);
                  setActorError(null);
                }}
              />
              <FieldError id="review-actor-error" message={actorError} />
            </div>
          </div>
        </div>

        <AgentInsightsPanel
          inspectionId={review.inspection_id}
          inspection={original}
          actor={actor.trim() || t("Sample Reviewer")}
          auditEvents={review.audit_events}
          onAuditEvents={(events: AuditEvent[]) =>
            setReview((current) => (current ? { ...current, audit_events: events } : current))
          }
        />

        <div style={styles.section}>
          <h3 style={styles.subheading}>{t("Extracted fields")}</h3>
          <p style={styles.note}>
            {t(
              "Original AI values stay visible after a human edit. Evidence appears when the mock OCR reported it.",
            )}
          </p>
          <div style={styles.fieldList}>
            {extractedFields.map((field) => {
              const originalValue = readPath(original.extracted_data, field);
              const humanValue = readPath(review.human_values, field);
              const edited = !sameValue(originalValue, humanValue);
              const evidence = evidenceFor(original, field);
              return (
                <div style={styles.fieldRow} key={field} data-field={field}>
                  <div style={styles.fieldCell}>
                    <p style={styles.fieldLabel}>{t("Field")}</p>
                    <p style={styles.fieldValueStrong}>{localizeFieldPath(field, locale)}</p>
                  </div>
                  <div style={styles.fieldCell}>
                    <p style={styles.fieldLabel}>{t("Original AI value")}</p>
                    <p style={styles.fieldValue}>{fieldDisplayText(field, originalValue, t)}</p>
                  </div>
                  <div style={styles.fieldCell}>
                    <p style={styles.fieldLabel}>{t("Current value")}</p>
                    <p style={styles.fieldValueStrong}>
                      <span>{fieldDisplayText(field, humanValue, t)}</span>
                      {edited ? (
                        <span className="badge badge--info">
                          <PencilIcon />
                          {t("Edited")}
                        </span>
                      ) : null}
                    </p>
                    {evidence ? (
                      <p style={styles.evidence}>
                        {evidence.confidence !== undefined
                          ? t("Confidence {percent}%", {
                              percent: Math.round(evidence.confidence * 100),
                            })
                          : t("Confidence not reported")}
                        {evidence.source ? ` · ${evidence.source}` : ""}
                      </p>
                    ) : null}
                  </div>
                  <div style={styles.fieldAction}>
                    <button
                      type="button"
                      className="button-secondary button-small"
                      aria-label={t("Select field {field}", { field: localizeFieldPath(field, locale) })}
                      aria-pressed={editField === field}
                      disabled={busy !== null}
                      onClick={() => setEditField(field)}
                    >
                      {t("Select")}
                    </button>
                  </div>
                </div>
              );
            })}
          </div>

          <div style={styles.editForm}>
            <h3 style={styles.subheading}>{t("Edit one field")}</h3>
            <p style={styles.note}>
              {t("The API records the original value, the new value, the reviewer and the reason.")}
            </p>
            <div style={styles.editGrid}>
              <div style={styles.field}>
                <label htmlFor="review-edit-field" style={styles.label}>
                  {t("Field")}
                </label>
                <select
                  id="review-edit-field"
                  value={editField}
                  disabled={busy !== null}
                  style={styles.input}
                  onChange={(event) => setEditField(event.target.value)}
                >
                  {extractedFields.map((field) => (
                    <option value={field} key={field}>
                      {localizeFieldPath(field, locale)}
                    </option>
                  ))}
                </select>
              </div>
              <div style={styles.field}>
                <label htmlFor="review-edit-value" style={styles.label}>
                  {t("New value")}
                </label>
                {selectedBooleanField ? (
                  <>
                    <select
                      id="review-edit-value"
                      value={editValue === "true" ? "true" : "false"}
                      disabled={busy !== null}
                      style={styles.input}
                      aria-describedby="review-edit-value-help"
                      onChange={(event) => setEditValue(event.target.value)}
                    >
                      <option value="true">
                        {t("true ({label})", { label: booleanFieldLabel(editField, true, t) })}
                      </option>
                      <option value="false">
                        {t("false ({label})", { label: booleanFieldLabel(editField, false, t) })}
                      </option>
                    </select>
                    <p id="review-edit-value-help" style={styles.help}>
                      {t("Choose true or false. The saved value stays a JSON boolean.")}
                    </p>
                  </>
                ) : (
                  <>
                    <input
                      id="review-edit-value"
                      type="text"
                      value={editValue}
                      autoComplete="off"
                      spellCheck={false}
                      disabled={busy !== null}
                      style={styles.input}
                      aria-describedby="review-edit-value-help"
                      onChange={(event) => setEditValue(event.target.value)}
                    />
                    <p id="review-edit-value-help" style={styles.help}>
                      {t("Text, a number, true or false, or a JSON list. Empty means the value is missing.")}
                    </p>
                  </>
                )}
              </div>
              <div style={styles.field}>
                <label htmlFor="review-edit-reason" style={styles.label}>
                  {t("Reason for edit")}
                </label>
                <input
                  id="review-edit-reason"
                  type="text"
                  value={editReason}
                  autoComplete="off"
                  spellCheck={false}
                  placeholder={t("Read the quantity from page 1")}
                  disabled={busy !== null}
                  style={styles.input}
                  aria-invalid={editError ? true : undefined}
                  aria-describedby={editError ? "review-edit-error" : undefined}
                  onChange={(event) => {
                    setEditReason(event.target.value);
                    setEditError(null);
                  }}
                />
                <FieldError id="review-edit-error" message={editError} />
              </div>
            </div>
            <FieldError id="review-edit-server-error" message={editServerError} />
            <div style={styles.actionRow}>
              <button
                type="button"
                className="button-secondary"
                disabled={busy !== null || extractedFields.length === 0}
                onClick={() => void saveEdit()}
              >
                {t("Save field edit")}
              </button>
              <p style={styles.busyText} role="status" aria-live="polite">
                {busy === "edit"
                  ? t("Saving the field edit…")
                  : t("An edit is saved before the checklist is recalculated.")}
              </p>
            </div>
          </div>
        </div>

        <div style={styles.section}>
          <h3 style={styles.subheading}>{t("Checklist")}</h3>
          <p style={styles.note}>
            {checklistFresh
              ? t(
                  "{passing} of {total} checks pass. The table scrolls inside its own frame and keeps its header in view.",
                  { passing, total: checklist.length },
                )
              : t(
                  "{passing} of {total} checks pass. These statuses were not recalculated after the saved edit; run recheck to refresh them.",
                  { passing, total: checklist.length },
                )}
          </p>
          {checklist.length > 0 ? (
            <div
              style={styles.tableFrame}
              role="region"
              aria-label={t("Checklist checks")}
              tabIndex={0}
            >
              <table style={styles.table}>
                <thead>
                  <tr>
                    <th scope="col" style={{ ...styles.tableHead, width: "20%" }}>
                      {t("Rule")}
                    </th>
                    <th scope="col" style={{ ...styles.tableHead, width: "20%" }}>
                      {t("Document value")}
                    </th>
                    <th scope="col" style={{ ...styles.tableHead, width: "18%" }}>
                      {t("Reference value")}
                    </th>
                    <th scope="col" style={{ ...styles.tableHead, width: "14%" }}>
                      {t("Status")}
                    </th>
                    <th scope="col" style={{ ...styles.tableHead, width: "28%" }}>
                      {t("Reason")}
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {checklist.map((item, index) => (
                    <tr key={`${item.rule_name}-${index}`}>
                      <td style={styles.tableCellStrong}>{localizeRuleName(item.rule_name, locale)}</td>
                      <td style={styles.tableCell}>{displayText(item.doc_1_value, t)}</td>
                      <td style={styles.tableCell}>{displayText(item.reference_value, t)}</td>
                      <td style={styles.tableCell}>
                        <StatusBadge status={item.status} />
                      </td>
                      <td style={styles.tableCell}>{localizeBackendText(item.reason, locale)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p style={styles.note}>{t("No checklist items were returned for this record.")}</p>
          )}
        </div>

        <div style={styles.decision} id="review-decision">
          <h3 style={styles.subheading}>{t("Decision")}</h3>
          <p style={styles.note}>
            {t(
              "Recheck recalculates every rule from the current values. Confirmation needs every required value and every check to pass.",
            )}
          </p>
          <div style={styles.decisionGrid}>
            <div style={styles.field}>
              <label htmlFor="review-confirm-reason" style={styles.label}>
                {t("Reason for confirmation")}
              </label>
              <input
                id="review-confirm-reason"
                type="text"
                value={confirmReason}
                autoComplete="off"
                spellCheck={false}
                placeholder={t("Checked every value against the document")}
                disabled={busy !== null}
                style={styles.input}
                aria-invalid={confirmError ? true : undefined}
                aria-describedby={confirmError ? "review-confirm-error" : undefined}
                onChange={(event) => {
                  setConfirmReason(event.target.value);
                  setConfirmError(null);
                }}
              />
              <FieldError id="review-confirm-error" message={confirmError} />
            </div>
          </div>
          {conflict ? (
            <div style={styles.conflict} role="alert">
              <span style={styles.conflictIcon} aria-hidden="true">
                <AlertIcon />
              </span>
              <div>
                <p style={styles.conflictTitle}>{t("Confirmation blocked")}</p>
                <p style={styles.conflictText}>{conflict}</p>
              </div>
            </div>
          ) : null}
          {notice ? (
            <div style={styles.notice} role="status">
              <span style={{ flex: "none", display: "inline-flex", width: tokens.size.iconMedium, height: tokens.size.iconMedium, marginTop: tokens.space.x1 }} aria-hidden="true">
                <CheckIcon />
              </span>
              <span>{notice}</span>
            </div>
          ) : null}
          <div style={styles.actionRow}>
            <button type="button" className="button-secondary" disabled={busy !== null} onClick={() => void recheck()}>
              {busy === "recheck" ? t("Rechecking…") : t("Recheck checklist")}
            </button>
            <button type="button" className="button-primary" disabled={busy !== null} onClick={() => void confirm()}>
              {busy === "confirm" ? t("Confirming…") : actionLabel}
            </button>
            <p style={styles.busyText} role="status" aria-live="polite">
              {busy === "confirm"
                ? t("Sending the explicit confirmation to the backend…")
                : t("Confirmation is never automatic.")}
            </p>
          </div>
        </div>

        <AuditHistoryDrawer events={review.audit_events} />
      </div>
    </section>
  );
}
