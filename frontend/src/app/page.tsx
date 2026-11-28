"use client";

import Link from "next/link";
import { useEffect, useState, type CSSProperties } from "react";

import { AppShell } from "@/components/AppShell";
import { DocumentIntake } from "@/components/DocumentIntake";
import { InspectionReviewPanel } from "@/components/InspectionReviewPanel";
import { ProfileSelector } from "@/components/ProfileSelector";
import { SmartAgentIntake } from "@/components/SmartAgentIntake";
import { StatusBadge } from "@/components/StatusBadge";
import { SubMenuBar, type SubMenuTab } from "@/components/SubMenuBar";
import {
  fetchProfiles,
  fetchRecentInspections,
  getReview,
  type AgentTriageResult,
  type ChecklistItem,
  type InspectionResult,
  type InspectionSummary,
  type ProfileDefinition,
  type ReviewStatus,
} from "@/lib/api";
import { useLanguage } from "@/lib/i18n";
import { tokens } from "@/styles/tokens";

type LoadState = "loading" | "ready" | "error";

type HomeTab = "intake" | "review" | "history";

type IntakeMode = "agent" | "manual";

const resultGrid: CSSProperties = {
  display: "grid",
  gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))",
  gap: tokens.space.x3,
  margin: `${tokens.space.x4} 0 0`,
};

const recentList: CSSProperties = {
  listStyle: "none",
  margin: `${tokens.space.x3} 0 0`,
  padding: 0,
  maxHeight: "320px",
  overflowY: "auto",
  border: `1px solid ${tokens.color.border}`,
  borderRadius: tokens.radius.control,
  background: tokens.color.surface,
};

const recentRow: CSSProperties = {
  display: "flex",
  flexWrap: "wrap",
  alignItems: "center",
  gap: tokens.space.x3,
  padding: `${tokens.space.x3} ${tokens.space.x3}`,
  borderBottom: `1px solid ${tokens.color.border}`,
};

const recentIdentity: CSSProperties = {
  display: "flex",
  flexDirection: "column",
  gap: tokens.space.x1,
  minWidth: 0,
  flex: "1 1 220px",
};

const recentId: CSSProperties = {
  margin: 0,
  overflowWrap: "anywhere",
  fontSize: tokens.type.body.size,
  fontWeight: tokens.type.sectionTitle.weight,
  lineHeight: tokens.type.sectionTitle.lineHeight,
  color: tokens.color.ink,
};

const recentMeta: CSSProperties = {
  margin: 0,
  overflowWrap: "anywhere",
  fontSize: tokens.type.caption.size,
  fontWeight: tokens.type.caption.weight,
  lineHeight: tokens.type.caption.lineHeight,
  color: tokens.color.inkSecondary,
};

const recentActions: CSSProperties = {
  display: "flex",
  alignItems: "center",
  gap: tokens.space.x2,
  marginLeft: "auto",
};

const intakeModeGroup: CSSProperties = {
  display: "flex",
  flexDirection: "column",
  gap: tokens.space.x2,
  margin: `${tokens.space.x4} 0 0`,
  padding: 0,
  border: 0,
  minWidth: 0,
};

const intakeModeLegend: CSSProperties = {
  padding: 0,
  fontSize: tokens.type.caption.size,
  fontWeight: 600,
  lineHeight: tokens.type.caption.lineHeight,
  color: tokens.color.ink,
};

const intakeModeOptions: CSSProperties = {
  display: "flex",
  flexWrap: "wrap",
  gap: tokens.space.x2,
  minWidth: 0,
};

const intakeModeOption: CSSProperties = {
  display: "flex",
  alignItems: "center",
  gap: tokens.space.x2,
  minHeight: tokens.control.compactHeight,
  padding: `${tokens.space.x1} ${tokens.space.x3}`,
  border: `1px solid ${tokens.color.border}`,
  borderRadius: tokens.radius.control,
  background: tokens.color.surface,
  cursor: "pointer",
  fontSize: tokens.type.caption.size,
  fontWeight: tokens.type.caption.weight,
  lineHeight: tokens.type.caption.lineHeight,
  color: tokens.color.ink,
};

const intakeModeOptionSelected: CSSProperties = {
  border: `1px solid ${tokens.color.ink}`,
  boxShadow: `inset 0 0 0 1px ${tokens.color.ink}`,
};

const intakeModeRadio: CSSProperties = {
  flex: "none",
  width: tokens.size.iconSmall,
  height: tokens.size.iconSmall,
  margin: 0,
  accentColor: tokens.color.ink,
};

function roleLabel(role: string) {
  if (role === "billing_note") {
    return "Billing note";
  }
  if (role === "invoice") {
    return "Invoice";
  }
  if (role === "purchase_order") {
    return "Purchase order";
  }
  if (role === "equipment_return") {
    return "Equipment return";
  }
  if (role === "material_request") {
    return "Material request";
  }
  return role;
}

function IntakeModeSelector({
  mode,
  disabled,
  onChange,
}: {
  mode: IntakeMode;
  disabled: boolean;
  onChange: (next: IntakeMode) => void;
}) {
  const { t } = useLanguage();
  return (
    <fieldset style={intakeModeGroup} disabled={disabled} data-intake-mode>
      <legend style={intakeModeLegend}>{t("Intake mode")}</legend>
      <p className="section-note">
        {t(
          "Let the AI Agent read unlabelled documents, or choose a profile and fill each slot yourself.",
        )}
      </p>
      <div style={intakeModeOptions}>
        <label
          style={{ ...intakeModeOption, ...(mode === "agent" ? intakeModeOptionSelected : {}) }}
        >
          <input
            type="radio"
            name="intake-mode"
            value="agent"
            checked={mode === "agent"}
            onChange={() => onChange("agent")}
            style={intakeModeRadio}
          />
          <span>{t("Smart Agent Dropzone (Auto-detect)")}</span>
        </label>
        <label
          style={{ ...intakeModeOption, ...(mode === "manual" ? intakeModeOptionSelected : {}) }}
        >
          <input
            type="radio"
            name="intake-mode"
            value="manual"
            checked={mode === "manual"}
            onChange={() => onChange("manual")}
            style={intakeModeRadio}
          />
          <span>{t("Manual Profile & Slots")}</span>
        </label>
      </div>
    </fieldset>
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

function ResultCard({ result, reviewStatus }: { result: InspectionResult | null; reviewStatus: ReviewStatus | null }) {
  const { t } = useLanguage();
  if (!result) {
    return (
      <section className="card" aria-labelledby="result-title" data-result-card>
        <div className="card-body">
          <div className="section-heading">
            <div>
              <h2 className="section-title" id="result-title">
                {t("Latest inspection")}
              </h2>
              <p className="section-note">{t("The result of the last run appears here.")}</p>
            </div>
            <span className="meta-chip">{t("No inspection yet")}</span>
          </div>
          <div className="state-panel">
            <span className="state-icon" aria-hidden="true">
              <DocumentIcon />
            </span>
            <h3 className="state-title">{t("Nothing run yet")}</h3>
            <p className="state-text">
              {t(
                "Choose a profile above, add a PDF or PNG from a file or the camera, then run the inspection. Every result stays staged until a person reviews it below.",
              )}
            </p>
          </div>
        </div>
      </section>
    );
  }

  const passing = result.checklist.filter((item) => item.status === "PASS").length;
  const shownStatus = reviewStatus ?? result.overall_status;
  const confirmed = shownStatus === "CONFIRMED";
  return (
    <section className="card" aria-labelledby="result-title" data-result-card>
      <div className="card-body">
        <div className="section-heading">
          <div>
            <h2 className="section-title" id="result-title">
              {t("Latest inspection")}
            </h2>
            <p className="section-note" role="status">
              {result.mode} ·{" "}
              {t("{count} checks from the mock services", { count: result.checklist.length })}
            </p>
          </div>
          <StatusBadge status={shownStatus} />
        </div>
        {result.triage ? (
          <div className="card-section" data-triage-summary>
            <div className="chip-row" style={{ alignItems: "center" }}>
              <span className="badge badge--neutral">{t("Smart triage")}</span>
              <span className="badge badge--neutral">
                {t("Detected profile: {profile}", { profile: result.triage.detected_profile_id })}
              </span>
              {result.triage.auto_lookup_used ? (
                <span className="badge badge--neutral">
                  {t("Missing purchase order fetched from Mock PO ETL")}
                </span>
              ) : null}
            </div>
            <p className="section-note" style={{ marginTop: tokens.space.x2 }}>
              {result.triage.routing_reason}
            </p>
            <ul
              className="chip-row"
              style={{ listStyle: "none", margin: `${tokens.space.x2} 0 0`, padding: 0 }}
            >
              {result.triage.classified_documents.map((document) => (
                <li key={`${document.filename}-${document.detected_role}`}>
                  <span
                    className="badge badge--neutral"
                    style={{ whiteSpace: "normal", overflowWrap: "anywhere" }}
                  >
                    {document.filename} · {t(roleLabel(document.detected_role))}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        ) : null}
        <dl style={resultGrid}>
          <div>
            <dt className="detail-label">{t("Inspection ID")}</dt>
            <dd className="detail-value identifier">{result.inspection_id}</dd>
          </div>
          <div>
            <dt className="detail-label">{t("Checks passing")}</dt>
            <dd className="detail-value">
              {t("{passing} of {total}", { passing, total: result.checklist.length })}
            </dd>
          </div>
          <div>
            <dt className="detail-label">{t("Processing")}</dt>
            <dd className="detail-value identifier">{result.processing_node}</dd>
          </div>
        </dl>
        <div className="card-section">
          <div className="chip-row">
            <span className="meta-chip">
              {t(confirmed ? "Confirmed by a person" : "Staged for review")}
            </span>
            <span className="meta-chip">{t(confirmed ? "Confirmed" : "Not confirmed")}</span>
            <span className="meta-chip">
              {t(confirmed ? "In the confirmed export" : "Not exported")}
            </span>
          </div>
          {confirmed ? (
            <div className="action-row">
              <Link className="button-secondary" href="/exports">
                {t("Open Exports")}
              </Link>
            </div>
          ) : null}
        </div>
      </div>
    </section>
  );
}

function formatTimestamp(value: string, locale: "en" | "th") {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return value;
  }
  return new Intl.DateTimeFormat(locale === "th" ? "th-TH" : "en-GB", {
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  }).format(date);
}

type RecentInspectionsProps = {
  items: InspectionSummary[];
  state: LoadState;
  activeId: string | null;
  openingId: string | null;
  notice: string | null;
  onOpen: (item: InspectionSummary) => void;
  onRetry: () => void;
};

function RecentInspectionsCard({
  items,
  state,
  activeId,
  openingId,
  notice,
  onOpen,
  onRetry,
}: RecentInspectionsProps) {
  const { locale, t } = useLanguage();
  return (
    <section className="card" aria-labelledby="recent-title" data-recent-inspections>
      <div className="card-body">
        <div className="section-heading">
          <div>
            <h2 className="section-title" id="recent-title">
              {t("Recent inspections")}
            </h2>
            <p className="section-note">
              {t("Reopen a staged or confirmed inspection without uploading its documents again.")}
            </p>
          </div>
          {state === "ready" ? (
            <span className="meta-chip">
              {t(
                items.length === 1 ? "{count} recent inspection" : "{count} recent inspections",
                { count: items.length },
              )}
            </span>
          ) : null}
        </div>

        {notice ? (
          <p className="section-note" role="alert" style={{ color: tokens.color.status.danger.foreground }}>
            {notice}
          </p>
        ) : null}

        {state === "loading" ? (
          <p className="section-note" role="status" aria-busy="true">
            {t("Loading recent inspections…")}
          </p>
        ) : null}

        {state === "error" ? (
          <div className="state-panel" role="alert">
            <h3 className="state-title">{t("Recent inspections could not be loaded")}</h3>
            <p className="state-text">
              {t("The mock backend did not answer. Retry to read the recent inspections.")}
            </p>
            <div className="state-actions">
              <button type="button" className="button-secondary" onClick={onRetry}>
                {t("Retry")}
              </button>
            </div>
          </div>
        ) : null}

        {state === "ready" && items.length === 0 ? (
          <div className="state-panel">
            <h3 className="state-title">{t("No inspections staged yet")}</h3>
            <p className="state-text">{t("Run an inspection above and it will appear here.")}</p>
          </div>
        ) : null}

        {state === "ready" && items.length > 0 ? (
          <ul style={recentList} data-recent-list aria-label={t("Recent inspections")}>
            {items.map((item) => {
              const active = item.inspection_id === activeId;
              return (
                <li key={item.inspection_id} style={recentRow} data-recent-item>
                  <div style={recentIdentity}>
                    <p style={recentId}>{item.inspection_id}</p>
                    <p style={recentMeta}>
                      {item.profile_id} ·{" "}
                      {t("{passing} of {total}", {
                        passing: item.checks_passed,
                        total: item.checks_total,
                      })}{" "}
                      ·{" "}
                      {t("Updated {time}", {
                        time: formatTimestamp(item.updated_at, locale),
                      })}
                    </p>
                  </div>
                  <StatusBadge status={item.status} />
                  <div style={recentActions}>
                    {active ? (
                      <span className="meta-chip">{t("Active")}</span>
                    ) : (
                      <button
                        type="button"
                        className="button-secondary button-small"
                        data-recent-open
                        disabled={openingId !== null}
                        onClick={() => onOpen(item)}
                      >
                        {openingId === item.inspection_id ? t("Opening…") : t("Open")}
                      </button>
                    )}
                  </div>
                </li>
              );
            })}
          </ul>
        ) : null}
      </div>
    </section>
  );
}

export default function InspectionPage() {
  const { t } = useLanguage();
  const [tab, setTab] = useState<HomeTab>("intake");
  const [intakeMode, setIntakeMode] = useState<IntakeMode>("agent");
  const [profiles, setProfiles] = useState<ProfileDefinition[]>([]);
  const [state, setState] = useState<LoadState>("loading");
  const [attempt, setAttempt] = useState(0);
  const [selectedProfileId, setSelectedProfileId] = useState("");
  const [result, setResult] = useState<InspectionResult | null>(null);
  const [reviewStatus, setReviewStatus] = useState<ReviewStatus | null>(null);
  const [recent, setRecent] = useState<InspectionSummary[]>([]);
  const [recentState, setRecentState] = useState<LoadState>("loading");
  const [recentAttempt, setRecentAttempt] = useState(0);
  const [openingId, setOpeningId] = useState<string | null>(null);
  const [recentNotice, setRecentNotice] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    let mounted = true;
    setState("loading");
    fetchProfiles(controller.signal)
      .then((data) => {
        if (mounted) {
          setProfiles(data);
          setSelectedProfileId((current) => current || data[0]?.profile_id || "");
          setState("ready");
        }
      })
      .catch(() => {
        if (mounted) {
          setState("error");
        }
      });
    return () => {
      mounted = false;
      controller.abort();
    };
  }, [attempt]);

  const retry = () => setAttempt((value) => value + 1);

  useEffect(() => {
    const controller = new AbortController();
    let mounted = true;
    setRecentState("loading");
    fetchRecentInspections(10, controller.signal)
      .then((payload) => {
        if (mounted) {
          setRecent(payload.inspections);
          setRecentState("ready");
        }
      })
      .catch(() => {
        if (mounted) {
          setRecentState("error");
        }
      });
    return () => {
      mounted = false;
      controller.abort();
    };
  }, [recentAttempt]);

  const refreshRecent = () => setRecentAttempt((value) => value + 1);

  const selectProfile = (profileId: string) => {
    setSelectedProfileId(profileId);
    setResult(null);
    setReviewStatus(null);
  };

  const handleInspection = (next: InspectionResult) => {
    setResult(next);
    setReviewStatus(null);
    setRecentNotice(null);
    refreshRecent();
    setTab("review");
  };

  const handleAgentInspection = (next: AgentTriageResult) => {
    setSelectedProfileId(next.profile_id);
    handleInspection(next);
  };

  const handleReviewStatus = (status: ReviewStatus | null) => {
    setReviewStatus(status);
    refreshRecent();
  };

  const handleChecklistChange = (checklist: ChecklistItem[]) => {
    setResult((current) => (current ? { ...current, checklist } : current));
  };

  const openRecent = async (item: InspectionSummary) => {
    if (openingId !== null) {
      return;
    }
    setOpeningId(item.inspection_id);
    setRecentNotice(null);
    try {
      const review = await getReview(item.inspection_id);
      setSelectedProfileId(review.profile_id);
      setResult({
        ...review.original_result,
        inspection_id: review.inspection_id,
        profile_id: review.profile_id,
        checklist: review.checklist ?? review.original_result.checklist,
      });
      setReviewStatus(review.status);
      refreshRecent();
      setTab("review");
    } catch {
      setRecentNotice(t("The recent inspection could not be reopened"));
    } finally {
      setOpeningId(null);
    }
  };

  const selectedProfile = profiles.find((profile) => profile.profile_id === selectedProfileId) ?? null;
  const passingCount = result ? result.checklist.filter((item) => item.status === "PASS").length : 0;
  const tabs: SubMenuTab[] = [
    { id: "intake", label: "Document intake" },
    {
      id: "review",
      label: "Review & Confirm",
      detail: result ? `${passingCount}/${result.checklist.length}` : undefined,
    },
    {
      id: "history",
      label: "Recent History",
      count: recentState === "ready" ? recent.length : undefined,
    },
  ];

  return (
    <AppShell active="inspection">
      <div className="section-stack">
        <header className="page-heading">
          <p className="eyebrow">{t("Inspection workspace")}</p>
          <h1 className="page-title">{t("Document inspection")}</h1>
          <p className="page-lead">
            {t(
              "Pick a sample profile, add a document as a PDF or PNG file or a camera shot, and send every field to a person for review. This preview uses sample profiles and mock services only.",
            )}
          </p>
        </header>

        <SubMenuBar
          idPrefix="workspace"
          ariaLabel={t("Inspection views")}
          tabs={tabs}
          active={tab}
          onChange={(id) => setTab(id as HomeTab)}
        />

        {tab === "intake" ? (
          <div role="tabpanel" id="workspace-intake-panel" aria-labelledby="workspace-intake-tab">
            <section className="card" aria-labelledby="intake-title">
              <div className="card-body">
                <div className="section-heading">
                  <div>
                    <h2 className="section-title" id="intake-title">
                      {t("Document intake")}
                    </h2>
                    <p className="section-note">
                      {t("Documents are reviewed one at a time; nothing is recorded until a person confirms it.")}
                    </p>
                  </div>
                  <span className="meta-chip">
                    {t(result ? "Inspection staged" : "No document run")}
                  </span>
                </div>

                {state === "ready" && profiles.length > 0 ? (
                  <>
                    <IntakeModeSelector
                      mode={intakeMode}
                      disabled={false}
                      onChange={setIntakeMode}
                    />
                    {intakeMode === "agent" ? (
                      <SmartAgentIntake onInspection={handleAgentInspection} />
                    ) : (
                      <>
                        <ProfileSelector
                          profiles={profiles}
                          selectedId={selectedProfileId}
                          onChange={selectProfile}
                        />
                        <DocumentIntake profile={selectedProfile} onInspection={handleInspection} />
                      </>
                    )}
                  </>
                ) : null}

                {state === "loading" ? (
                  <p className="section-note" role="status">
                    {t("Loading the sample profiles…")}
                  </p>
                ) : null}

                {state === "ready" && profiles.length === 0 ? (
                  <div className="state-panel">
                    <h3 className="state-title">{t("No profiles available")}</h3>
                    <p className="state-text">
                      {t("Add a sample profile to the backend profile folder, then retry.")}
                    </p>
                    <div className="state-actions">
                      <button type="button" className="button-secondary" onClick={retry}>
                        {t("Retry")}
                      </button>
                    </div>
                  </div>
                ) : null}

                {state === "error" ? (
                  <div className="state-panel" role="alert">
                    <h3 className="state-title">{t("Profiles could not be loaded")}</h3>
                    <p className="state-text">
                      {t(
                        "The mock backend did not answer. Check that the FastAPI service is running on port 8098, then retry. Inspection stays available once the connection returns.",
                      )}
                    </p>
                    <div className="state-actions">
                      <button type="button" className="button-secondary" onClick={retry}>
                        {t("Retry")}
                      </button>
                    </div>
                  </div>
                ) : null}
              </div>
            </section>
          </div>
        ) : null}

        {tab === "review" ? (
          <div
            role="tabpanel"
            id="workspace-review-panel"
            aria-labelledby="workspace-review-tab"
            className="section-stack"
          >
            {result ? (
              <>
                <ResultCard result={result} reviewStatus={reviewStatus} />
                <InspectionReviewPanel
                  inspection={result}
                  profile={selectedProfile}
                  onStatusChange={handleReviewStatus}
                  onChecklistChange={handleChecklistChange}
                />
              </>
            ) : (
              <section className="card" aria-labelledby="review-empty-title">
                <div className="card-body">
                  <div className="state-panel">
                    <span className="state-icon" aria-hidden="true">
                      <DocumentIcon />
                    </span>
                    <h2 className="state-title" id="review-empty-title">
                      {t("Nothing run yet")}
                    </h2>
                    <p className="state-text">
                      {t(
                        "Review and confirm a staged inspection, or open Document Intake to stage a new one.",
                      )}
                    </p>
                    <div className="state-actions">
                      <button
                        type="button"
                        className="button-secondary"
                        onClick={() => setTab("intake")}
                      >
                        {t("Open Document Intake")}
                      </button>
                      <button
                        type="button"
                        className="button-secondary"
                        onClick={() => setTab("history")}
                      >
                        {t("Open Recent History")}
                      </button>
                    </div>
                  </div>
                </div>
              </section>
            )}
          </div>
        ) : null}

        {tab === "history" ? (
          <div role="tabpanel" id="workspace-history-panel" aria-labelledby="workspace-history-tab">
            <RecentInspectionsCard
              items={recent}
              state={recentState}
              activeId={result?.inspection_id ?? null}
              openingId={openingId}
              notice={recentNotice}
              onOpen={(item) => void openRecent(item)}
              onRetry={refreshRecent}
            />
          </div>
        ) : null}
      </div>
    </AppShell>
  );
}
