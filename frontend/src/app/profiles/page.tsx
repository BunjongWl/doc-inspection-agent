"use client";

import { useEffect, useState } from "react";

import { AppShell } from "@/components/AppShell";
import { ProfileEditorForm } from "@/components/ProfileEditorForm";
import { fetchProfiles, type ProfileDefinition } from "@/lib/api";
import { useLanguage } from "@/lib/i18n";

type LoadState = "loading" | "ready" | "error";

function StackIcon() {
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
      <path d="m12 3 9 5-9 5-9-5 9-5Z" />
      <path d="m3 13 9 5 9-5" />
      <path d="m3 18 9 5 9-5" />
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
    <div className="card-grid" aria-hidden="true">
      {[0, 1].map((index) => (
        <div className="card" key={index}>
          <div className="card-body skeleton-stack">
            <div className="skeleton skeleton-title" />
            <div className="skeleton skeleton-line skeleton-line--short" />
            <div className="skeleton skeleton-line" />
            <div className="skeleton skeleton-line" />
            <div className="chip-row">
              <div className="skeleton skeleton-chip" />
              <div className="skeleton skeleton-chip" />
              <div className="skeleton skeleton-chip" />
            </div>
          </div>
        </div>
      ))}
    </div>
  );
}

export default function ProfilesPage() {
  const { t } = useLanguage();
  const [profiles, setProfiles] = useState<ProfileDefinition[]>([]);
  const [state, setState] = useState<LoadState>("loading");
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    let mounted = true;
    setState("loading");
    fetchProfiles(controller.signal)
      .then((data) => {
        if (mounted) {
          setProfiles(data);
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

  return (
    <AppShell active="profiles">
      <div className="section-stack">
        <header className="page-heading">
          <p className="eyebrow">{t("Profile Studio")}</p>
          <h1 className="page-title">{t("Inspection profiles")}</h1>
          <p className="page-lead">
            {t(
              "Edit the three sample profiles across five sections: general and fields, rules and focus, warnings and API, the AI rule assistant, and schema and status. Unsaved edits stay in memory while you move between sections, and every save is checked by the mock backend before it replaces the stored profile.",
            )}
          </p>
        </header>

        <section className="section-block" aria-labelledby="profile-list-title" aria-busy={state === "loading"}>
          <div className="section-heading">
            <div>
              <h2 className="section-title" id="profile-list-title">
                {t("Sample profiles")}
              </h2>
              <p className="section-note">
                {state === "ready"
                  ? t(
                      profiles.length === 1
                        ? "{count} profile from the mock backend"
                        : "{count} profiles from the mock backend",
                      { count: profiles.length },
                    )
                  : state === "error"
                    ? t("Mock backend unavailable")
                    : t("Checking the mock backend")}
              </p>
            </div>
            <span className="meta-chip">
              {t(state === "ready" ? "Editable sample data" : "Read-only preview")}
            </span>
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
                  "The mock backend did not answer. Check that the FastAPI service is running on port 8098, then retry. The page keeps working without data until the connection returns.",
                )}
              </p>
              <div className="state-actions">
                <button type="button" className="button-secondary" onClick={retry}>
                  {t("Retry")}
                </button>
              </div>
            </div>
          ) : null}

          {state === "ready" && profiles.length === 0 ? (
            <div className="state-panel">
              <span className="state-icon" aria-hidden="true">
                <StackIcon />
              </span>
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

          {state === "ready" && profiles.length > 0 ? (
            <ProfileEditorForm profiles={profiles} />
          ) : null}
        </section>
      </div>
    </AppShell>
  );
}
