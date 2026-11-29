"use client";

import { useEffect, useMemo, useState, type CSSProperties } from "react";

import { InfoTooltip } from "@/components/InfoTooltip";
import { SubMenuBar, type SubMenuTab } from "@/components/SubMenuBar";
import type { StatusKind } from "@/components/StatusBadge";
import {
  askInspectionCopilot,
  draftInspectionMemo,
  type AgentStep,
  type AuditEvent,
  type ContextualAnomaly,
  type InspectionResult,
} from "@/lib/api";
import { localizeBackendText, localizeRiskLabel, localizeToolName, useLanguage, type Translate } from "@/lib/i18n";
import { tokens } from "@/styles/tokens";

type AgentInsightsPanelProps = {
  inspectionId: string;
  inspection: InspectionResult;
  actor: string;
  auditEvents: AuditEvent[];
  initialTab?: InsightsTab;
  onAuditEvents: (events: AuditEvent[]) => void;
};

type InsightsTab = "trace" | "memo" | "copilot";

type MemoTone = "polite_vendor" | "internal_escalation";

const quickPrompts = [
  "Summarize mismatches and root cause",
  "Was this invoice submitted before?",
  "What must the vendor fix before approval?",
];

const stepTypeLabels: Record<AgentStep["step_type"], string> = {
  classify: "Classify",
  plan: "Plan",
  tool_call: "Tool call",
  anomaly_scan: "Anomaly scan",
  policy_check: "Policy check",
  synthesize: "Synthesize",
};

const riskStatus: Record<"LOW" | "MEDIUM" | "HIGH", StatusKind> = {
  LOW: "PASS",
  MEDIUM: "WARNING",
  HIGH: "FAIL",
};

function stepTypeLabel(step: AgentStep, t: Translate) {
  const known = stepTypeLabels[step.step_type];
  return known ? t(known) : step.step_type;
}

function RiskIcon({ level }: { level: "LOW" | "MEDIUM" | "HIGH" }) {
  const common = {
    className: "badge-icon",
    viewBox: "0 0 24 24",
    fill: "none",
    stroke: "currentColor",
    strokeWidth: 2,
    strokeLinecap: "round" as const,
    strokeLinejoin: "round" as const,
    "aria-hidden": true,
  };
  if (level === "HIGH") {
    return (
      <svg {...common}>
        <path d="m6 6 12 12" />
        <path d="m18 6-12 12" />
      </svg>
    );
  }
  if (level === "MEDIUM") {
    return (
      <svg {...common}>
        <path d="M12 3 2.5 20h19L12 3Z" />
        <path d="M12 9v5" />
        <path d="M12 17h.01" />
      </svg>
    );
  }
  return (
    <svg {...common}>
      <path d="M4 12.5 9 17.5 20 6.5" />
    </svg>
  );
}

function summarizeText(value: unknown) {
  if (typeof value === "string") {
    return value;
  }
  if (value === null || value === undefined) {
    return "";
  }
  if (typeof value === "object") {
    return JSON.stringify(value);
  }
  return String(value);
}

const styles = {
  panel: {
    marginTop: tokens.space.x2,
    paddingTop: tokens.space.x4,
    borderTop: `1px solid ${tokens.color.border}`,
    minWidth: 0,
  },
  headRow: {
    display: "flex",
    flexWrap: "wrap" as const,
    alignItems: "flex-start",
    justifyContent: "space-between",
    gap: tokens.space.x2,
    marginBottom: tokens.space.x2,
  },
  headingGroup: {
    minWidth: 0,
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
  body: {
    display: "flex",
    flexDirection: "column" as const,
    gap: tokens.space.x3,
    marginTop: tokens.space.x3,
    minWidth: 0,
  },
  block: {
    display: "flex",
    flexDirection: "column" as const,
    gap: tokens.space.x2,
    minWidth: 0,
  },
  blockTitle: {
    margin: 0,
    fontSize: tokens.type.body.size,
    fontWeight: 600,
    lineHeight: tokens.type.sectionTitle.lineHeight,
    color: tokens.color.ink,
  },
  blockHead: {
    display: "flex",
    flexWrap: "wrap" as const,
    alignItems: "center",
    gap: tokens.space.x2,
    minWidth: 0,
  },
  text: {
    margin: 0,
    overflowWrap: "anywhere" as const,
    fontSize: tokens.type.body.size,
    fontWeight: tokens.type.body.weight,
    lineHeight: tokens.type.body.lineHeight,
    color: tokens.color.inkSecondary,
  },
  strongText: {
    margin: 0,
    overflowWrap: "anywhere" as const,
    fontSize: tokens.type.body.size,
    fontWeight: 600,
    lineHeight: tokens.type.body.lineHeight,
    color: tokens.color.ink,
  },
  muted: {
    margin: 0,
    fontSize: tokens.type.caption.size,
    fontWeight: tokens.type.caption.weight,
    lineHeight: tokens.type.caption.lineHeight,
    color: tokens.color.inkSecondary,
  },
  scrollFrame: {
    maxHeight: "260px",
    overflowY: "auto" as const,
    paddingRight: tokens.space.x1,
    minWidth: 0,
  },
  anomalyFrame: {
    maxHeight: "124px",
    overflowY: "auto" as const,
    paddingRight: tokens.space.x1,
    minWidth: 0,
  },
  summaryGrid: {
    display: "grid",
    gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))",
    gap: tokens.space.x3,
    minWidth: 0,
  },
  traceList: {
    display: "flex",
    flexDirection: "column" as const,
    gap: tokens.space.x3,
    margin: 0,
    padding: 0,
    listStyle: "none",
  },
  traceItem: {
    display: "flex",
    flexDirection: "column" as const,
    gap: tokens.space.x1,
    paddingBottom: tokens.space.x3,
    borderBottom: `1px solid ${tokens.color.border}`,
    minWidth: 0,
  },
  traceHead: {
    display: "flex",
    flexWrap: "wrap" as const,
    alignItems: "center",
    gap: tokens.space.x2,
    minWidth: 0,
  },
  index: {
    fontSize: tokens.type.caption.size,
    fontWeight: 600,
    lineHeight: tokens.type.caption.lineHeight,
    color: tokens.color.ink,
  },
  anomalyRow: {
    display: "flex",
    flexDirection: "column" as const,
    gap: tokens.space.x1,
    padding: tokens.space.x3,
    border: `1px solid ${tokens.color.border}`,
    borderRadius: tokens.radius.control,
    background: tokens.color.surface,
    minWidth: 0,
  },
  anomalyHead: {
    display: "flex",
    flexWrap: "wrap" as const,
    alignItems: "center",
    gap: tokens.space.x2,
    minWidth: 0,
  },
  anomalyTitle: {
    margin: 0,
    overflowWrap: "anywhere" as const,
    fontSize: tokens.type.body.size,
    fontWeight: 600,
    lineHeight: tokens.type.caption.lineHeight,
    color: tokens.color.ink,
  },
  anomalyList: {
    display: "flex",
    flexDirection: "column" as const,
    gap: tokens.space.x2,
    margin: 0,
    minWidth: 0,
  },
  fieldset: {
    margin: 0,
    padding: 0,
    border: 0,
    minWidth: 0,
  },
  legend: {
    padding: 0,
    marginBottom: tokens.space.x1,
    fontSize: tokens.type.caption.size,
    fontWeight: 600,
    lineHeight: tokens.type.caption.lineHeight,
    color: tokens.color.ink,
  },
  toneRow: {
    display: "flex",
    flexWrap: "wrap" as const,
    gap: tokens.space.x3,
  },
  toneOption: {
    display: "inline-flex",
    alignItems: "center",
    gap: tokens.space.x2,
    minWidth: 0,
    fontSize: tokens.type.body.size,
    fontWeight: tokens.type.body.weight,
    lineHeight: tokens.type.body.lineHeight,
    color: tokens.color.ink,
  },
  radio: {
    flex: "none",
    width: tokens.size.iconMedium,
    height: tokens.size.iconMedium,
    margin: 0,
    accentColor: tokens.color.ink,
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
  memoBox: {
    width: "100%",
    height: "180px",
    maxHeight: "240px",
    padding: tokens.space.x3,
    border: `1px solid ${tokens.color.border}`,
    borderRadius: tokens.radius.control,
    background: tokens.color.surface,
    color: tokens.color.inkSecondary,
    fontSize: tokens.type.body.size,
    fontWeight: tokens.type.body.weight,
    lineHeight: tokens.type.body.lineHeight,
    fontFamily: "inherit",
    resize: "vertical" as const,
  },
  actionRow: {
    display: "flex",
    flexWrap: "wrap" as const,
    alignItems: "center",
    gap: tokens.space.x2,
    minWidth: 0,
  },
  statusLine: {
    margin: 0,
    fontSize: tokens.type.caption.size,
    fontWeight: tokens.type.caption.weight,
    lineHeight: tokens.type.caption.lineHeight,
    color: tokens.color.inkSecondary,
  },
  errorText: {
    margin: 0,
    overflowWrap: "anywhere" as const,
    fontSize: tokens.type.caption.size,
    fontWeight: tokens.type.caption.weight,
    lineHeight: tokens.type.caption.lineHeight,
    color: tokens.color.status.danger.foreground,
  },
  chatList: {
    display: "flex",
    flexDirection: "column" as const,
    gap: tokens.space.x3,
    margin: 0,
    padding: 0,
    listStyle: "none",
  },
  chatItem: {
    display: "flex",
    flexDirection: "column" as const,
    gap: tokens.space.x1,
    paddingBottom: tokens.space.x3,
    borderBottom: `1px solid ${tokens.color.border}`,
    minWidth: 0,
  },
  chipRow: {
    display: "flex",
    flexWrap: "wrap" as const,
    gap: tokens.space.x1,
    minWidth: 0,
  },
  form: {
    display: "flex",
    flexDirection: "column" as const,
    gap: tokens.space.x2,
    minWidth: 0,
  },
  label: {
    fontSize: tokens.type.caption.size,
    fontWeight: 600,
    lineHeight: tokens.type.caption.lineHeight,
    color: tokens.color.ink,
  },
  riskBlock: {
    display: "flex",
    flexDirection: "column" as const,
    gap: tokens.space.x1,
    padding: tokens.space.x2,
    border: `1px solid ${tokens.color.border}`,
    borderRadius: tokens.radius.control,
    background: tokens.color.surface,
    minWidth: 0,
  },
  briefList: {
    display: "flex",
    flexDirection: "column" as const,
    gap: tokens.space.x1,
    margin: 0,
    paddingLeft: tokens.space.x4,
    minWidth: 0,
  },
  briefItem: {
    margin: 0,
    overflowWrap: "anywhere" as const,
    fontSize: tokens.type.caption.size,
    fontWeight: tokens.type.body.weight,
    lineHeight: 1.35,
    color: tokens.color.ink,
  },
  remediation: {
    margin: 0,
    overflowWrap: "anywhere" as const,
    fontSize: tokens.type.caption.size,
    fontWeight: tokens.type.caption.weight,
    lineHeight: tokens.type.caption.lineHeight,
    color: tokens.color.ink,
  },
} satisfies Record<string, CSSProperties>;

function anomalyCountLabel(count: number, t: Translate) {
  return count === 1 ? t("{count} anomaly", { count }) : t("{count} anomalies", { count });
}

function stepCountLabel(count: number, t: Translate) {
  return count === 1 ? t("{count} step", { count }) : t("{count} steps", { count });
}

export function AgentInsightsPanel({
  inspectionId,
  inspection,
  actor,
  auditEvents,
  initialTab = "trace",
  onAuditEvents,
}: AgentInsightsPanelProps) {
  const { locale, t } = useLanguage();
  const [active, setActive] = useState<InsightsTab>(initialTab);
  const [tone, setTone] = useState<MemoTone>("polite_vendor");
  const [memo, setMemo] = useState(inspection.draft_vendor_memo ?? "");
  const [memoSubject, setMemoSubject] = useState("");
  const [memoAction, setMemoAction] = useState("");
  const [memoBusy, setMemoBusy] = useState(false);
  const [memoError, setMemoError] = useState<string | null>(null);
  const [memoNotice, setMemoNotice] = useState<string | null>(null);
  const [question, setQuestion] = useState("");
  const [asking, setAsking] = useState(false);
  const [pendingQuestion, setPendingQuestion] = useState<string | null>(null);
  const [copilotError, setCopilotError] = useState<string | null>(null);

  useEffect(() => {
    setMemo(inspection.draft_vendor_memo ?? "");
    setMemoSubject("");
    setMemoAction("");
    setMemoError(null);
    setMemoNotice(null);
    setQuestion("");
    setCopilotError(null);
    setPendingQuestion(null);
  }, [inspectionId, inspection.draft_vendor_memo]);

  const steps = [...(inspection.agent_steps ?? [])].sort(
    (first, second) => first.step_index - second.step_index,
  );
  const anomalies = inspection.anomalies ?? [];
  const riskLevel = inspection.risk_level ?? null;
  const briefLines = inspection.executive_brief_lines ?? [];

  const copilotTurns = useMemo(
    () =>
      auditEvents
        .filter((event) => event.event_type === "agent_copilot")
        .map((event) => ({
          id: event.event_id,
          question: summarizeText(event.details.question),
          answer: summarizeText(event.details.answer),
          tools: Array.isArray(event.details.tools_used)
            ? event.details.tools_used.map((item) => summarizeText(item))
            : [],
        })),
    [auditEvents],
  );

  const tabs: SubMenuTab[] = [
    {
      id: "trace",
      label: "Overview & Trace",
      count: anomalies.length > 0 ? anomalies.length : undefined,
    },
    { id: "memo", label: "Draft Vendor Memo" },
    { id: "copilot", label: "Ask Agent Copilot" },
  ];

  const generateMemo = async () => {
    if (memoBusy) {
      return;
    }
    setMemoError(null);
    setMemoNotice(null);
    setMemoBusy(true);
    try {
      const result = await draftInspectionMemo(inspectionId, {
        actor,
        tone,
        locale,
      });
      setMemo(result.body);
      setMemoSubject(result.subject);
      setMemoAction(result.recommended_action);
      onAuditEvents(result.audit_events);
    } catch (error: unknown) {
      setMemoError(
        error instanceof Error && error.message.trim().length > 0
          ? error.message
          : t("The vendor memo could not be drafted. Check the mock backend and try again."),
      );
    } finally {
      setMemoBusy(false);
    }
  };

  const copyEmail = async () => {
    setMemoNotice(null);
    setMemoError(null);
    try {
      const subject = memoSubject.trim();
      await navigator.clipboard.writeText(
        subject ? `${t("Subject: {value}", { value: subject })}\n\n${memo}` : memo,
      );
      setMemoNotice(t("Email copied."));
    } catch {
      setMemoError(t("The email could not be copied. Select the subject and body and copy them."));
    }
  };

  const ask = async (text: string) => {
    if (asking) {
      return;
    }
    const message = text.trim();
    if (message.length === 0) {
      setCopilotError(t("Type a question before asking the Agent."));
      return;
    }
    setCopilotError(null);
    setAsking(true);
    setPendingQuestion(message);
    try {
      const result = await askInspectionCopilot(inspectionId, {
        actor,
        message,
        locale,
      });
      onAuditEvents(result.audit_events);
      setQuestion("");
    } catch (error: unknown) {
      setCopilotError(
        error instanceof Error && error.message.trim().length > 0
          ? error.message
          : t("The Agent's answer could not be loaded. Check the mock backend and try again."),
      );
    } finally {
      setAsking(false);
      setPendingQuestion(null);
    }
  };

  return (
    <section style={styles.panel} aria-labelledby="agent-insights-title" data-agent-insights>
      <div style={styles.headRow}>
        <div style={styles.headingGroup}>
          <div className="heading-with-info">
            <h3 style={styles.subheading} id="agent-insights-title">
              {t("AI Agent insights")}
            </h3>
            <InfoTooltip label={t("AI Agent insights")}>
              {t(
                "The Agent's summary, reasoning trace, anomalies, vendor memo and grounded answers. Nothing here confirms or exports a record.",
              )}
            </InfoTooltip>
          </div>
        </div>
      </div>

      <SubMenuBar
        idPrefix="agent-insights"
        ariaLabel={t("Agent insight views")}
        tabs={tabs}
        active={active}
        onChange={(id) => setActive(id as InsightsTab)}
      />

      {active === "trace" ? (
        <div
          role="tabpanel"
          id="agent-insights-trace-panel"
          aria-labelledby="agent-insights-trace-tab"
          style={styles.body}
        >
          {riskLevel || briefLines.length > 0 || inspection.executive_summary ? (
            <div style={styles.riskBlock} data-agent-risk>
              <div style={styles.blockHead}>
                <h4 style={styles.blockTitle}>{t("Risk level")}</h4>
                {riskLevel ? (
                  <span
                    className={`badge badge--${riskStatus[riskLevel] === "FAIL" ? "danger" : riskStatus[riskLevel] === "WARNING" ? "warning" : "success"}`}
                    data-agent-risk-level
                  >
                    <RiskIcon level={riskLevel} />
                    {localizeRiskLabel(riskLevel, locale)}
                  </span>
                ) : null}
              </div>
              {briefLines.length > 0 ? (
                <ol style={styles.briefList} data-agent-brief>
                  {briefLines.map((line, index) => (
                    <li style={styles.briefItem} key={`${index}-${line}`}>
                      {localizeBackendText(line, locale)}
                    </li>
                  ))}
                </ol>
              ) : inspection.executive_summary ? (
                <p style={styles.text}>{localizeBackendText(inspection.executive_summary, locale)}</p>
              ) : null}
            </div>
          ) : null}

          {briefLines.length > 0 ? null : (
            <div style={styles.summaryGrid}>
              <div style={styles.block}>
                <h4 style={styles.blockTitle}>{t("Executive summary")}</h4>
                <p style={styles.text}>
                  {inspection.executive_summary && inspection.executive_summary.trim().length > 0
                    ? localizeBackendText(inspection.executive_summary, locale)
                    : t("No executive summary was recorded for this run.")}
                </p>
              </div>

              <div style={styles.block}>
                <h4 style={styles.blockTitle}>{t("Recommended action")}</h4>
                <p style={styles.strongText}>
                  {inspection.recommended_action && inspection.recommended_action.trim().length > 0
                    ? localizeBackendText(inspection.recommended_action, locale)
                    : t("No recommended action was recorded for this run.")}
                </p>
              </div>
            </div>
          )}

          <div style={styles.block}>
            <div style={styles.blockHead}>
              <h4 style={styles.blockTitle}>{t("Contextual anomalies")}</h4>
              {anomalies.length > 0 ? (
                <span className="badge badge--neutral">{anomalyCountLabel(anomalies.length, t)}</span>
              ) : null}
            </div>
            {anomalies.length > 0 ? (
              <div
                style={styles.anomalyFrame}
                role="region"
                aria-label={t("Contextual anomalies")}
                tabIndex={0}
                data-agent-anomalies
              >
                <ul style={styles.anomalyList}>
                  {anomalies.map((anomaly: ContextualAnomaly, index) => (
                    <li style={styles.anomalyRow} key={`${anomaly.code}-${index}`}>
                      <div style={styles.anomalyHead}>
                        <span
                          className={
                            anomaly.severity === "WARNING" ? "badge badge--warning" : "badge badge--neutral"
                          }
                        >
                          {t(anomaly.severity === "WARNING" ? "WARNING" : "INFO")}
                        </span>
                        <p style={styles.anomalyTitle}>{localizeBackendText(anomaly.title, locale)}</p>
                      </div>
                      <p style={styles.text}>{localizeBackendText(anomaly.detail, locale)}</p>
                      {anomaly.evidence ? (
                        <p style={styles.muted}>{localizeBackendText(anomaly.evidence, locale)}</p>
                      ) : null}
                      {anomaly.remediation ? (
                        <p style={styles.remediation} data-agent-remediation>
                          {t("Remediation: {value}", {
                            value: localizeBackendText(anomaly.remediation, locale),
                          })}
                        </p>
                      ) : null}
                    </li>
                  ))}
                </ul>
              </div>
            ) : (
              <p style={styles.text}>{t("No contextual anomalies detected.")}</p>
            )}
          </div>

          <div style={styles.block}>
            <div style={styles.blockHead}>
              <h4 style={styles.blockTitle}>{t("Agent reasoning & tool trace")}</h4>
              {steps.length > 0 ? (
                <span className="badge badge--neutral">{stepCountLabel(steps.length, t)}</span>
              ) : null}
            </div>
            {steps.length > 0 ? (
              <div style={styles.scrollFrame} role="region" aria-label={t("Agent reasoning and tool trace")} tabIndex={0} data-agent-trace-frame>
                <ol style={styles.traceList} data-agent-steps>
                  {steps.map((step, index) => (
                    <li style={styles.traceItem} key={`${index}-${step.step_index}-${step.step_type}`}>
                      <div style={styles.traceHead}>
                        <span style={styles.index}>
                          {t("Step {index}", { index: step.step_index })}
                        </span>
                        <span className="badge badge--neutral">{stepTypeLabel(step, t)}</span>
                        {step.tool_name ? (
                          <span className="badge badge--neutral">
                            {localizeToolName(step.tool_name, locale)}
                          </span>
                        ) : null}
                      </div>
                      <p style={styles.text}>{localizeBackendText(step.summary, locale)}</p>
                      {step.input_summary ? (
                        <p style={styles.muted}>
                          {t("Input: {value}", { value: localizeBackendText(step.input_summary, locale) })}
                        </p>
                      ) : null}
                      {step.output_summary ? (
                        <p style={styles.muted}>
                          {t("Output: {value}", { value: localizeBackendText(step.output_summary, locale) })}
                        </p>
                      ) : null}
                    </li>
                  ))}
                </ol>
              </div>
            ) : (
              <p style={styles.text}>
                {t(
                  "No agent trace was recorded for this older run. Draft Vendor Memo and Ask Agent Copilot still work on demand.",
                )}
              </p>
            )}
          </div>
        </div>
      ) : null}

      {active === "memo" ? (
        <div
          role="tabpanel"
          id="agent-insights-memo-panel"
          aria-labelledby="agent-insights-memo-tab"
          style={styles.body}
        >
          <fieldset style={styles.fieldset}>
            <legend style={styles.legend}>{t("Memo tone")}</legend>
            <div style={styles.toneRow}>
              <label style={styles.toneOption}>
                <input
                  type="radio"
                  name="agent-memo-tone"
                  value="polite_vendor"
                  checked={tone === "polite_vendor"}
                  disabled={memoBusy}
                  style={styles.radio}
                  onChange={() => setTone("polite_vendor")}
                />
                <span>{t("Polite vendor request")}</span>
              </label>
              <label style={styles.toneOption}>
                <input
                  type="radio"
                  name="agent-memo-tone"
                  value="internal_escalation"
                  checked={tone === "internal_escalation"}
                  disabled={memoBusy}
                  style={styles.radio}
                  onChange={() => setTone("internal_escalation")}
                />
                <span>{t("Internal escalation")}</span>
              </label>
            </div>
          </fieldset>

          <div style={styles.actionRow}>
            <button
              type="button"
              className="button-primary"
              disabled={memoBusy}
              onClick={() => void generateMemo()}
              data-agent-memo-generate
            >
              {memoBusy ? t("Generating the memo…") : t("Generate memo with AI")}
            </button>
            <button
              type="button"
              className="button-secondary"
              disabled={memoBusy || memo.trim().length === 0}
              onClick={() => void copyEmail()}
              data-agent-memo-copy
            >
              {t("Copy email")}
            </button>
          </div>

          {memoSubject ? (
            <p style={styles.strongText} data-agent-memo-subject>
              {t("Subject: {value}", { value: memoSubject })}
            </p>
          ) : null}
          <label htmlFor="agent-memo-body" style={styles.label}>
            {t("Vendor memo draft")}
          </label>
          <textarea
            id="agent-memo-body"
            readOnly
            value={localizeBackendText(memo, locale)}
            placeholder={t("Draft a vendor memo to see it here.")}
            style={styles.memoBox}
            data-agent-memo-body
          />
          {memoAction ? (
            <p style={styles.muted}>
              {t("Recommended action: {value}", {
                value: localizeBackendText(memoAction, locale),
              })}
            </p>
          ) : null}
          {memoNotice ? (
            <p style={styles.statusLine} role="status" aria-live="polite">
              {memoNotice}
            </p>
          ) : null}
          {memoError ? (
            <div style={styles.actionRow} role="alert">
              <p style={styles.errorText}>{memoError}</p>
              <button
                type="button"
                className="button-secondary button-small"
                disabled={memoBusy}
                onClick={() => void generateMemo()}
              >
                {t("Retry")}
              </button>
            </div>
          ) : null}
        </div>
      ) : null}

      {active === "copilot" ? (
        <div
          role="tabpanel"
          id="agent-insights-copilot-panel"
          aria-labelledby="agent-insights-copilot-tab"
          style={styles.body}
        >
          <div style={styles.chipRow}>
            {quickPrompts.map((prompt) => (
              <button
                key={prompt}
                type="button"
                className="button-secondary button-small"
                disabled={asking}
                onClick={() => void ask(t(prompt))}
              >
                {t(prompt)}
              </button>
            ))}
          </div>

          <div style={styles.scrollFrame} role="region" aria-label={t("Copilot question history")} tabIndex={0} data-agent-chat-frame>
            {copilotTurns.length > 0 || pendingQuestion ? (
              <ul style={styles.chatList} data-agent-copilot-history>
                {copilotTurns.map((turn) => (
                  <li style={styles.chatItem} key={turn.id}>
                    <p style={styles.strongText}>{localizeBackendText(turn.question, locale)}</p>
                    <p style={styles.text}>{localizeBackendText(turn.answer, locale)}</p>
                    {turn.tools.length > 0 ? (
                      <div style={styles.chipRow}>
                        <span style={styles.muted}>{t("Tools used:")}</span>
                        {turn.tools.map((tool) => (
                          <span className="badge badge--neutral" key={tool}>
                            {localizeToolName(tool, locale)}
                          </span>
                        ))}
                      </div>
                    ) : null}
                  </li>
                ))}
                {pendingQuestion ? (
                  <li style={styles.chatItem}>
                    <p style={styles.strongText}>{pendingQuestion}</p>
                    <p style={styles.muted} role="status" aria-live="polite">
                      {t("Reading the record…")}
                    </p>
                  </li>
                ) : null}
              </ul>
            ) : (
              <div style={styles.block}>
                <p style={styles.text}>
                  {t(
                    "No questions yet. Ask the Agent about this record, or start with one of the prompts above.",
                  )}
                </p>
              </div>
            )}
          </div>

          <form
            style={styles.form}
            onSubmit={(event) => {
              event.preventDefault();
              void ask(question);
            }}
          >
            <label htmlFor="agent-copilot-question" style={styles.label}>
              {t("Question for the Agent")}
            </label>
            <input
              id="agent-copilot-question"
              type="text"
              value={question}
              autoComplete="off"
              spellCheck={false}
              placeholder={t("Ask about this record in plain language.")}
              disabled={asking}
              style={styles.input}
              aria-invalid={copilotError ? true : undefined}
              aria-describedby={copilotError ? "agent-copilot-error" : undefined}
              onChange={(event) => {
                setQuestion(event.target.value);
                setCopilotError(null);
              }}
            />
            <div style={styles.actionRow}>
              <button
                type="submit"
                className="button-secondary"
                disabled={asking}
                data-agent-copilot-ask
              >
                {asking ? t("Asking the Agent…") : t("Ask Agent")}
              </button>
              <p style={styles.muted} role="status" aria-live="polite">
                {asking
                  ? t("Reading the record…")
                  : t("Answers stay grounded in this record and its audit trail.")}
              </p>
            </div>
            {copilotError ? (
              <p style={styles.errorText} id="agent-copilot-error" role="alert">
                {copilotError}
              </p>
            ) : null}
          </form>
        </div>
      ) : null}
    </section>
  );
}
