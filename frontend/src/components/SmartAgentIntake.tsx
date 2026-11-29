"use client";

import { useEffect, useRef, useState, type CSSProperties, type DragEvent, type FormEvent } from "react";

import { agentTriage, type AgentTriageResult } from "@/lib/api";
import {
  createDemoPdf,
  describeByteLength,
  DocumentFileError,
  readDocumentFile,
  type DocumentPayload,
} from "@/lib/png";
import { InfoTooltip } from "@/components/InfoTooltip";
import { useLanguage } from "@/lib/i18n";
import { tokens } from "@/styles/tokens";

type StagedDocument = {
  id: string;
  payload: DocumentPayload;
};

type SmartAgentIntakeProps = {
  onInspection: (result: AgentTriageResult) => void;
};

const maximumDocuments = 5;

type BundleOption = {
  value: string;
  label: string;
  files: string[];
};

const bundleOptions: BundleOption[] = [
  {
    value: "auto_billing_2doc_po_lookup",
    label: "2 unlabelled billing files with an automatic PO lookup",
    files: ["unlabelled bill sample", "unlabelled invoice sample"],
  },
  {
    value: "auto_billing_3doc",
    label: "3 unlabelled billing files",
    files: ["unlabelled bill sample", "unlabelled invoice sample", "unlabelled purchase order sample"],
  },
  {
    value: "auto_equipment_return",
    label: "1 unlabelled equipment return form",
    files: ["unlabelled equipment return sample"],
  },
  {
    value: "auto_material_request",
    label: "1 unlabelled material request form",
    files: ["unlabelled material request sample"],
  },
];

const styles = {
  body: {
    display: "flex",
    flexDirection: "column" as const,
    gap: tokens.space.x4,
    marginTop: tokens.space.x4,
    minWidth: 0,
  },
  headingRow: {
    display: "flex",
    flexWrap: "wrap" as const,
    alignItems: "center",
    gap: tokens.space.x2,
    minWidth: 0,
  },
  heading: {
    margin: 0,
    fontSize: tokens.type.body.size,
    fontWeight: 600,
    lineHeight: tokens.type.sectionTitle.lineHeight,
    color: tokens.color.ink,
  },
  fieldGrid: {
    display: "grid",
    gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))",
    gap: tokens.space.x4,
    minWidth: 0,
  },
  dropZone: {
    display: "flex",
    flexDirection: "column" as const,
    alignItems: "center",
    gap: tokens.space.x2,
    padding: tokens.space.x3,
    border: `1px dashed ${tokens.color.border}`,
    borderRadius: tokens.radius.card,
    background: tokens.color.surface,
    textAlign: "center" as const,
    minWidth: 0,
  },
  dropZoneActive: {
    border: `1px dashed ${tokens.color.ink}`,
    boxShadow: `inset 0 0 0 1px ${tokens.color.ink}`,
  },
  dropIcon: {
    display: "inline-flex",
    width: "24px",
    height: "24px",
    color: tokens.color.inkSecondary,
  },
  dropTitle: {
    margin: 0,
    fontSize: tokens.type.body.size,
    fontWeight: tokens.type.sectionTitle.weight,
    lineHeight: tokens.type.sectionTitle.lineHeight,
    color: tokens.color.ink,
  },
  help: {
    margin: 0,
    fontSize: tokens.type.caption.size,
    fontWeight: tokens.type.caption.weight,
    lineHeight: tokens.type.caption.lineHeight,
    color: tokens.color.inkSecondary,
    overflowWrap: "anywhere" as const,
  },
  field: {
    display: "flex",
    flexDirection: "column" as const,
    gap: tokens.space.x2,
    minWidth: 0,
  },
  label: {
    fontSize: tokens.type.caption.size,
    fontWeight: tokens.type.caption.weight,
    lineHeight: tokens.type.caption.lineHeight,
    color: tokens.color.ink,
  },
  input: {
    width: "100%",
    maxWidth: "420px",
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
    resize: "vertical" as const,
  },
  list: {
    listStyle: "none",
    margin: 0,
    padding: 0,
    display: "flex",
    flexDirection: "column" as const,
    gap: tokens.space.x2,
    minWidth: 0,
  },
  row: {
    display: "flex",
    flexWrap: "wrap" as const,
    alignItems: "center",
    gap: tokens.space.x2,
    padding: `${tokens.space.x2} ${tokens.space.x3}`,
    border: `1px solid ${tokens.color.border}`,
    borderRadius: tokens.radius.control,
    background: tokens.color.surface,
    minWidth: 0,
  },
  rowName: {
    margin: 0,
    flex: "1 1 220px",
    minWidth: 0,
    overflowWrap: "anywhere" as const,
    fontSize: tokens.type.caption.size,
    fontWeight: tokens.type.caption.weight,
    lineHeight: tokens.type.caption.lineHeight,
    color: tokens.color.ink,
  },
  rowMeta: {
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
    margin: 0,
    padding: tokens.space.x3,
    borderRadius: tokens.radius.control,
    background: tokens.color.status.warning.background,
    color: tokens.color.status.warning.foreground,
    fontSize: tokens.type.caption.size,
    fontWeight: tokens.type.caption.weight,
    lineHeight: tokens.type.caption.lineHeight,
  },
  formError: {
    display: "flex",
    alignItems: "flex-start",
    gap: tokens.space.x2,
    padding: tokens.space.x3,
    borderRadius: tokens.radius.control,
    background: tokens.color.status.danger.background,
    color: tokens.color.status.danger.foreground,
  },
  formErrorTitle: {
    margin: 0,
    fontSize: tokens.type.body.size,
    fontWeight: tokens.type.sectionTitle.weight,
    lineHeight: tokens.type.sectionTitle.lineHeight,
  },
  formErrorText: {
    margin: `${tokens.space.x1} 0 0`,
    overflowWrap: "anywhere" as const,
    fontSize: tokens.type.caption.size,
    fontWeight: tokens.type.caption.weight,
    lineHeight: tokens.type.caption.lineHeight,
  },
  statusIcon: {
    flex: "none",
    display: "inline-flex",
    width: tokens.size.iconMedium,
    height: tokens.size.iconMedium,
    marginTop: tokens.space.x1,
  },
  submitRow: {
    display: "flex",
    flexWrap: "wrap" as const,
    alignItems: "center",
    gap: tokens.space.x3,
    paddingTop: tokens.space.x2,
    borderTop: `1px solid ${tokens.color.border}`,
  },
  busyText: {
    margin: 0,
    fontSize: tokens.type.caption.size,
    fontWeight: tokens.type.caption.weight,
    lineHeight: tokens.type.caption.lineHeight,
    color: tokens.color.inkSecondary,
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

function DropIcon() {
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
      <path d="M12 16V4" />
      <path d="m7 9 5-5 5 5" />
      <path d="M4 16v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3" />
    </svg>
  );
}

function DocumentIcon() {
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
      <path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9Z" />
      <path d="M14 3v6h6" />
      <path d="M8 13h8" />
      <path d="M8 17h5" />
    </svg>
  );
}

export function SmartAgentIntake({ onInspection }: SmartAgentIntakeProps) {
  const { locale, t } = useLanguage();
  const [staged, setStaged] = useState<StagedDocument[]>([]);
  const [fixtureId, setFixtureId] = useState(bundleOptions[0]?.value ?? "");
  const [hint, setHint] = useState("");
  const [notice, setNotice] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [dragActive, setDragActive] = useState(false);
  const [busy, setBusy] = useState(false);
  const requestRef = useRef<AbortController | null>(null);
  const sequenceRef = useRef(0);

  useEffect(() => {
    return () => {
      requestRef.current?.abort();
    };
  }, []);

  const nextId = () => {
    sequenceRef.current += 1;
    return `staged-${sequenceRef.current}`;
  };

  const addFiles = async (files: File[]) => {
    if (files.length === 0) {
      return;
    }
    setFormError(null);
    setNotice(null);
    const room = maximumDocuments - staged.length;
    if (room <= 0) {
      setNotice(
        t("Only {total} documents can be staged. Remove one before adding another.", {
          total: maximumDocuments,
        }),
      );
      return;
    }
    const accepted = files.slice(0, room);
    const skipped = files.length - accepted.length;
    const next: StagedDocument[] = [];
    const rejected: string[] = [];
    for (const file of accepted) {
      try {
        const payload = await readDocumentFile(file);
        next.push({ id: nextId(), payload });
      } catch (error) {
        rejected.push(
          error instanceof DocumentFileError
            ? error.message
            : t("{name} could not be read. Choose a PDF or PNG document and try again.", {
                name: file.name,
              }),
        );
      }
    }
    if (next.length > 0) {
      setStaged((current) => [...current, ...next]);
    }
    const messages = [...rejected];
    if (skipped > 0) {
      messages.push(
        t("{count} files were skipped because only {total} documents can be staged.", {
          count: skipped,
          total: maximumDocuments,
        }),
      );
    }
    if (messages.length > 0) {
      setNotice(messages.join(" "));
    }
  };

  const handleDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setDragActive(false);
    if (busy) {
      return;
    }
    void addFiles(Array.from(event.dataTransfer.files));
  };

  const removeStaged = (id: string) => {
    setStaged((current) => current.filter((item) => item.id !== id));
    setNotice(null);
    setFormError(null);
  };

  const loadBundle = async () => {
    const bundle = bundleOptions.find((option) => option.value === fixtureId) ?? bundleOptions[0];
    setFormError(null);
    setNotice(null);
    try {
      const payloads = await Promise.all(bundle.files.map((label) => createDemoPdf(label)));
      setStaged(payloads.map((payload) => ({ id: nextId(), payload })));
    } catch {
      setFormError(
        t("The sample bundle could not be built in this browser. Choose PDF or PNG files instead."),
      );
    }
  };

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setFormError(null);
    setNotice(null);
    if (staged.length === 0) {
      setFormError(t("Add 1 to 5 documents before running the AI agent triage."));
      return;
    }
    if (staged.length > maximumDocuments) {
      setFormError(
        t("Only {total} documents can be sent at once. Remove documents until {total} or fewer remain.", {
          total: maximumDocuments,
        }),
      );
      return;
    }
    const controller = new AbortController();
    requestRef.current = controller;
    setBusy(true);
    try {
      const result = await agentTriage(
        {
          documents: staged.map((item) => ({
            filename: item.payload.name,
            content_type: item.payload.mimeType,
            data_base64: item.payload.base64,
          })),
          hintText: hint,
          fixtureId,
        },
        locale,
        controller.signal,
      );
      setStaged([]);
      setHint("");
      onInspection(result);
    } catch (error) {
      const message =
        error instanceof Error && error.message.trim().length > 0
          ? error.message
          : t("The AI agent triage did not run. Check the mock backend and try again.");
      setFormError(message);
    } finally {
      requestRef.current = null;
      setBusy(false);
    }
  };

  return (
    <form style={styles.body} onSubmit={submit} noValidate>
      <div style={styles.headingRow}>
        <h3 style={styles.heading}>{t("Smart agent triage")}</h3>
        <InfoTooltip label={t("Smart agent triage")}>
          {t(
            "Drop 1 to 5 unlabelled PDF or PNG files. The Agent reads each file, detects its role, chooses the profile, and looks up a missing purchase order automatically. Each file is classified before anything is staged for review.",
          )}
        </InfoTooltip>
      </div>

      <div
        style={{ ...styles.dropZone, ...(dragActive ? styles.dropZoneActive : {}) }}
        data-agent-dropzone
        onDragOver={(event) => {
          event.preventDefault();
          if (!busy) {
            setDragActive(true);
          }
        }}
        onDragLeave={() => setDragActive(false)}
        onDrop={handleDrop}
      >
        <span style={styles.dropIcon} aria-hidden="true">
          <DropIcon />
        </span>
        <p style={styles.dropTitle}>{t("Drop unlabelled documents here")}</p>
        <div className="action-row" style={{ justifyContent: "center" }}>
          <label htmlFor="agent-documents" className="button-secondary button-small">
            {t("Choose documents")}
          </label>
          <span className="meta-chip">
            {t("{count} of {total} staged", { count: staged.length, total: maximumDocuments })}
          </span>
        </div>
        <input
          id="agent-documents"
          className="sr-only"
          type="file"
          multiple
          accept="image/png,application/pdf,.png,.pdf"
          disabled={busy}
          onChange={(event) => {
            const files = event.target.files ? Array.from(event.target.files) : [];
            event.target.value = "";
            void addFiles(files);
          }}
        />
      </div>

      {staged.length > 0 ? (
        <ul style={styles.list} data-staged-documents aria-label={t("Staged documents")}>
          {staged.map((item, index) => (
            <li key={item.id} style={styles.row} data-staged-document>
              <span
                style={{ ...styles.statusIcon, width: tokens.size.iconMedium, height: tokens.size.iconMedium, marginTop: 0 }}
                aria-hidden="true"
              >
                <DocumentIcon />
              </span>
              <p style={styles.rowName} title={item.payload.name}>
                {item.payload.name}
              </p>
              <span className="badge badge--neutral">
                {item.payload.kind === "pdf" ? "PDF" : "PNG"}
              </span>
              <p style={styles.rowMeta}>
                {t("Document {number} of {total}", {
                  number: index + 1,
                  total: staged.length,
                })}{" "}
                · {describeByteLength(item.payload.bytes.length)}
              </p>
              <button
                type="button"
                className="button-secondary button-small"
                onClick={() => removeStaged(item.id)}
                aria-label={t("Remove {name}", { name: item.payload.name })}
                disabled={busy}
              >
                {t("Remove")}
              </button>
            </li>
          ))}
        </ul>
      ) : (
        <p style={styles.help}>{t("No documents staged yet.")}</p>
      )}

      <div style={styles.fieldGrid}>
        <div style={styles.field}>
          <div className="chip-row" style={{ alignItems: "center" }}>
            <label htmlFor="agent-bundle" style={styles.label}>
              {t("Sample bundle")}
            </label>
            <InfoTooltip label={t("Sample bundle")}>
              {t("Choose which unlabelled sample bundle the mock services return. No real system is read.")}
            </InfoTooltip>
            <span className="badge badge--neutral">{t("MOCK / DEMO")}</span>
          </div>
          <select
            id="agent-bundle"
            value={fixtureId}
            disabled={busy}
            style={styles.input}
            onChange={(event) => setFixtureId(event.target.value)}
          >
            {bundleOptions.map((option) => (
              <option value={option.value} key={option.value}>
                {t(option.label)}
              </option>
            ))}
          </select>
          <div className="action-row">
            <button
              type="button"
              className="button-secondary button-small"
              onClick={() => void loadBundle()}
              disabled={busy}
            >
              {t("Load unlabelled sample bundle")}
            </button>
          </div>
        </div>

        <div style={styles.field}>
          <div className="chip-row" style={{ alignItems: "center" }}>
            <label htmlFor="agent-hint" style={styles.label}>
              {t("Agent instruction / hint")}
            </label>
            <InfoTooltip label={t("Agent instruction / hint")}>
              {t("Optional. Tell the Agent what these documents are, in plain language.")}
            </InfoTooltip>
          </div>
          <textarea
            id="agent-hint"
            rows={1}
            maxLength={400}
            value={hint}
            disabled={busy}
            style={styles.input}
            placeholder={t("Example: a supplier bill and an invoice; the purchase order is missing.")}
            onChange={(event) => setHint(event.target.value)}
          />
        </div>
      </div>

      {notice ? (
        <p style={styles.notice} role="status" data-agent-notice>
          <span style={styles.statusIcon} aria-hidden="true">
            <AlertIcon />
          </span>
          <span>{notice}</span>
        </p>
      ) : null}

      <div style={styles.submitRow}>
        <button type="submit" className="button-primary" disabled={busy}>
          {busy ? t("Running AI agent triage…") : t("Run AI Agent Triage")}
        </button>
        <InfoTooltip label={t("Run AI Agent Triage")}>
          {t("The Agent stages the inspection for a person to review; nothing is confirmed here.")}
        </InfoTooltip>
        <p style={styles.busyText} role="status" aria-live="polite">
          {busy ? t("Detecting document roles, choosing a profile, and staging the inspection…") : null}
        </p>
      </div>

      {formError ? (
        <div style={styles.formError} role="alert" data-agent-error>
          <span style={styles.statusIcon} aria-hidden="true">
            <AlertIcon />
          </span>
          <div>
            <p style={styles.formErrorTitle}>{t("The AI agent triage did not run")}</p>
            <p style={styles.formErrorText}>{formError}</p>
          </div>
        </div>
      ) : null}
    </form>
  );
}
