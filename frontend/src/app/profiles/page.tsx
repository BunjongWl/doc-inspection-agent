"use client";

import { useEffect, useState } from "react";

import { AppShell } from "@/components/AppShell";
import {
  describeValue,
  fetchProfiles,
  formatRuleName,
  type ProfileDefinition,
} from "@/lib/api";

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

function ProfileDetail({ profile }: { profile: ProfileDefinition }) {
  return (
    <article className="card">
      <div className="card-body">
        <div className="card-head">
          <div className="min-w-0">
            <h3 className="card-title">{profile.name}</h3>
            <p className="card-subtitle">{profile.department}</p>
          </div>
          <span className="meta-chip">{profile.mode}</span>
        </div>

        <dl className="detail-grid">
          <div>
            <dt className="detail-label">Action</dt>
            <dd className="detail-value">{profile.action_label}</dd>
          </div>
          <div>
            <dt className="detail-label">Inputs</dt>
            <dd className="chip-row">
              {profile.input_types.map((inputType) => (
                <span className="meta-chip meta-chip--plain identifier" key={inputType}>
                  {inputType}
                </span>
              ))}
            </dd>
          </div>
        </dl>

        <div className="card-section">
          <h4 className="detail-label">Fields</h4>
          <div className="chip-row">
            {profile.fields.map((field) => (
              <span className="meta-chip meta-chip--plain" key={field}>
                {field}
              </span>
            ))}
          </div>
        </div>

        <div className="card-section">
          <h4 className="detail-label">Rules</h4>
          <ul className="list">
            {profile.rules.map((rule) => {
              const details = Object.entries(rule)
                .filter(([key]) => key !== "rule_name")
                .map(([key, value]) => `${formatRuleName(key)}: ${describeValue(value)}`)
                .join(" · ");
              return (
                <li className="list-item" key={rule.rule_name}>
                  <span className="list-marker" aria-hidden="true" />
                  <div className="min-w-0">
                    <p className="detail-value">{formatRuleName(rule.rule_name)}</p>
                    {details ? <p className="caption">{details}</p> : null}
                  </div>
                </li>
              );
            })}
          </ul>
        </div>

        <div className="card-section">
          <h4 className="detail-label">Reference lookup</h4>
          {profile.lookup_api.length > 0 ? (
            <ul className="list">
              {profile.lookup_api.map((entry) => (
                <li className="list-item" key={entry}>
                  <span className="list-marker" aria-hidden="true" />
                  <span className="identifier">{entry}</span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="detail-value">None — uses the uploaded document only.</p>
          )}
        </div>

        <div className="card-section">
          <h4 className="detail-label">Warnings watched</h4>
          {profile.warning_conditions.length > 0 ? (
            <div className="chip-row">
              {profile.warning_conditions.map((condition) => (
                <span className="meta-chip meta-chip--plain" key={condition}>
                  {condition}
                </span>
              ))}
            </div>
          ) : (
            <p className="detail-value">None.</p>
          )}
        </div>
      </div>
    </article>
  );
}

export default function ProfilesPage() {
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
          <p className="eyebrow">Profile Studio</p>
          <h1 className="page-title">Inspection profiles</h1>
          <p className="page-lead">
            Each profile defines one inspection mode, the fields a document must fill, and the rules
            a reviewer checks. Profiles are read-only in this build.
          </p>
        </header>

        <section className="section-block" aria-labelledby="profile-list-title" aria-busy={state === "loading"}>
          <div className="section-heading">
            <div>
              <h2 className="section-title" id="profile-list-title">
                Sample profiles
              </h2>
              <p className="section-note">
                {state === "ready"
                  ? `${profiles.length} ${profiles.length === 1 ? "profile" : "profiles"} from the mock backend`
                  : state === "error"
                    ? "Mock backend unavailable"
                    : "Checking the mock backend"}
              </p>
            </div>
            <span className="meta-chip">Read-only preview</span>
          </div>

          {state === "loading" ? (
            <>
              <span className="sr-only" role="status">
                Loading profiles
              </span>
              <ProfileSkeletons />
            </>
          ) : null}

          {state === "error" ? (
            <div className="state-panel" role="alert">
              <span className="state-icon state-icon--danger" aria-hidden="true">
                <AlertIcon />
              </span>
              <h3 className="state-title">Profiles could not be loaded</h3>
              <p className="state-text">
                The mock backend did not answer. Check that the FastAPI service is running on port
                8000, then retry. The page keeps working without data until the connection returns.
              </p>
              <div className="state-actions">
                <button type="button" className="button-secondary" onClick={retry}>
                  Retry
                </button>
              </div>
            </div>
          ) : null}

          {state === "ready" && profiles.length === 0 ? (
            <div className="state-panel">
              <span className="state-icon" aria-hidden="true">
                <StackIcon />
              </span>
              <h3 className="state-title">No profiles available</h3>
              <p className="state-text">
                Add a sample profile to the backend profile folder, then retry.
              </p>
              <div className="state-actions">
                <button type="button" className="button-secondary" onClick={retry}>
                  Retry
                </button>
              </div>
            </div>
          ) : null}

          {state === "ready" && profiles.length > 0 ? (
            <div className="card-grid card-grid--detail">
              {profiles.map((profile) => (
                <ProfileDetail profile={profile} key={profile.profile_id} />
              ))}
            </div>
          ) : null}
        </section>
      </div>
    </AppShell>
  );
}
