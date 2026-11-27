"use client";

import { useEffect, useState, type CSSProperties } from "react";

import { AppShell } from "@/components/AppShell";
import { CsvExportPanel } from "@/components/CsvExportPanel";
import { DocumentIntake } from "@/components/DocumentIntake";
import { InspectionReviewPanel } from "@/components/InspectionReviewPanel";
import { ProfileSelector } from "@/components/ProfileSelector";
import { StatusBadge, type StatusKind } from "@/components/StatusBadge";
import {
  fetchProfiles,
  type InspectionResult,
  type ProfileDefinition,
  type ReviewStatus,
} from "@/lib/api";
import { localizeDefaultText, useLanguage } from "@/lib/i18n";
import { tokens } from "@/styles/tokens";

type LoadState = "loading" | "ready" | "error";

const resultGrid: CSSProperties = {
  display: "grid",
  gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))",
  gap: tokens.space.x3,
  margin: `${tokens.space.x4} 0 0`,
};

const statusKey: StatusKind[] = [
  "PASS",
  "FAIL",
  "WARNING",
  "NEEDS_REVIEW",
  "READY_TO_APPROVE",
  "CONFIRMED",
  "MOCK",
  "LIVE",
];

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

function ProfileSkeletons() {
  return (
    <div className="card-grid card-grid--three" aria-hidden="true">
      {[0, 1, 2].map((index) => (
        <div className="card" key={index}>
          <div className="card-body skeleton-stack">
            <div className="skeleton skeleton-title" />
            <div className="skeleton skeleton-line skeleton-line--short" />
            <div className="skeleton skeleton-line" />
            <div className="skeleton skeleton-line" />
            <div className="chip-row">
              <div className="skeleton skeleton-chip" />
              <div className="skeleton skeleton-chip" />
            </div>
          </div>
        </div>
      ))}
    </div>
  );
}

function ProfileSummary({ profile }: { profile: ProfileDefinition }) {
  const { locale, t } = useLanguage();
  return (
    <article className="card">
      <div className="card-body">
        <div className="card-head">
          <div className="min-w-0">
            <h3 className="card-title">{localizeDefaultText(profile.name, locale)}</h3>
            <p className="card-subtitle">{localizeDefaultText(profile.department, locale)}</p>
          </div>
          <span className="meta-chip">{profile.mode}</span>
        </div>
        <div className="card-section">
          <p className="detail-label">{t("Action")}</p>
          <p className="detail-value">{localizeDefaultText(profile.action_label, locale)}</p>
        </div>
        <div className="card-section">
          <p className="detail-label">{t("Fields")}</p>
          <div className="chip-row">
            {profile.fields.map((field) => (
              <span className="meta-chip meta-chip--plain" key={field}>
                {field}
              </span>
            ))}
          </div>
        </div>
        <div className="card-section">
          <p className="detail-label">{t("Warnings watched")}</p>
          <p className="detail-value">{profile.warning_conditions.length}</p>
        </div>
      </div>
    </article>
  );
}

function ResultCard({ result, reviewStatus }: { result: InspectionResult | null; reviewStatus: ReviewStatus | null }) {
  const { t } = useLanguage();
  if (!result) {
    return (
      <section className="card" aria-labelledby="result-title">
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
    <section className="card" aria-labelledby="result-title">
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
        </div>
      </div>
    </section>
  );
}

export default function InspectionPage() {
  const { t } = useLanguage();
  const [profiles, setProfiles] = useState<ProfileDefinition[]>([]);
  const [state, setState] = useState<LoadState>("loading");
  const [attempt, setAttempt] = useState(0);
  const [selectedProfileId, setSelectedProfileId] = useState("");
  const [result, setResult] = useState<InspectionResult | null>(null);
  const [reviewStatus, setReviewStatus] = useState<ReviewStatus | null>(null);
  const [confirmationCount, setConfirmationCount] = useState(0);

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

  const selectProfile = (profileId: string) => {
    setSelectedProfileId(profileId);
    setResult(null);
    setReviewStatus(null);
  };

  const handleInspection = (next: InspectionResult) => {
    setResult(next);
    setReviewStatus(null);
  };

  const handleReviewStatus = (status: ReviewStatus | null) => {
    setReviewStatus(status);
    if (status === "CONFIRMED") {
      setConfirmationCount((value) => value + 1);
    }
  };

  const selectedProfile = profiles.find((profile) => profile.profile_id === selectedProfileId) ?? null;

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
                <ProfileSelector
                  profiles={profiles}
                  selectedId={selectedProfileId}
                  onChange={selectProfile}
                />
                <DocumentIntake profile={selectedProfile} onInspection={handleInspection} />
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
          </div>
        </section>

        <ResultCard result={result} reviewStatus={reviewStatus} />

        {result ? (
          <InspectionReviewPanel
            inspection={result}
            profile={selectedProfile}
            onStatusChange={handleReviewStatus}
          />
        ) : null}

        <CsvExportPanel refreshKey={confirmationCount} />

        <section className="section-block" aria-labelledby="profiles-title" aria-busy={state === "loading"}>
          <div className="section-heading">
            <div>
              <h2 className="section-title" id="profiles-title">
                {t("Available profiles")}
              </h2>
              <p className="section-note">
                {state === "ready"
                  ? t(
                      profiles.length === 1
                        ? "{count} sample profile loaded from the mock backend"
                        : "{count} sample profiles loaded from the mock backend",
                      { count: profiles.length },
                    )
                  : state === "error"
                    ? t("Mock backend unavailable")
                    : t("Checking the mock backend")}
              </p>
            </div>
            <span className="meta-chip">{t("Read-only preview")}</span>
          </div>

          {state === "loading" ? (
            <>
              <span className="sr-only" role="status">
                {t("Loading profiles")}
              </span>
              <ProfileSkeletons />
            </>
          ) : null}

          {state === "error" ? (
            <div className="state-panel" role="alert">
              <span className="state-icon state-icon--danger" aria-hidden="true">
                <AlertIcon />
              </span>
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

          {state === "ready" && profiles.length > 0 ? (
            <div className="card-grid card-grid--three">
              {profiles.map((profile) => (
                <ProfileSummary profile={profile} key={profile.profile_id} />
              ))}
            </div>
          ) : null}
        </section>

        <section className="card" aria-labelledby="status-key-title">
          <div className="card-body">
            <h2 className="section-title" id="status-key-title">
              {t("Status key")}
            </h2>
            <p className="section-note">
              {t(
                "Every inspection status pairs a hue with an icon and a word. Source chips stay neutral so they cannot be mistaken for a result.",
              )}
            </p>
            <div className="status-key">
              {statusKey.map((status) => (
                <StatusBadge status={status} key={status} />
              ))}
            </div>
          </div>
        </section>
      </div>
    </AppShell>
  );
}
