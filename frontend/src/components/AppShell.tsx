"use client";

import Link from "next/link";
import { useEffect, useState, type ReactNode } from "react";

import { StatusBadge, type StatusKind } from "@/components/StatusBadge";
import { fetchBackendHealth, fetchRuntimeInfo, type ConnectionState, type RuntimeInfo } from "@/lib/api";

type AppShellProps = {
  active: "inspection" | "profiles";
  children: ReactNode;
};

const connectionLabels: Record<ConnectionState, string> = {
  checking: "Checking",
  online: "Online",
  offline: "Offline",
};

const topologyLabels: Record<string, string> = {
  single_model: "Single model",
  split_ocr_llm: "Split OCR + LLM",
  ocr_only: "OCR only",
  llm_only: "LLM only",
  unconfigured: "Unconfigured",
};

function ConnectionIcon({ state }: { state: ConnectionState }) {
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

  if (state === "online") {
    return (
      <svg {...common}>
        <path d="M4 12.5 9 17.5 20 6.5" />
      </svg>
    );
  }

  if (state === "offline") {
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
      <circle cx="12" cy="12" r="8" />
      <path d="M12 8v4l2.5 2.5" />
    </svg>
  );
}

export function AppShell({ active, children }: AppShellProps) {
  const [connection, setConnection] = useState<ConnectionState>("checking");
  const [runtime, setRuntime] = useState<RuntimeInfo | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    let mounted = true;
    fetchBackendHealth(controller.signal)
      .then(() => {
        if (mounted) {
          setConnection("online");
        }
      })
      .catch(() => {
        if (mounted) {
          setConnection("offline");
        }
      });
    return () => {
      mounted = false;
      controller.abort();
    };
  }, [attempt]);

  useEffect(() => {
    const controller = new AbortController();
    let mounted = true;
    fetchRuntimeInfo(controller.signal)
      .then((info) => {
        if (mounted) {
          setRuntime(info);
        }
      })
      .catch(() => {
        if (mounted) {
          setRuntime(null);
        }
      });
    return () => {
      mounted = false;
      controller.abort();
    };
  }, [attempt]);

  useEffect(() => {
    const poll = window.setInterval(() => setAttempt((value) => value + 1), 30000);
    return () => window.clearInterval(poll);
  }, []);

  const retry = () => {
    setConnection("checking");
    setAttempt((value) => value + 1);
  };

  const runtimeStatus: StatusKind = runtime?.provider_mode === "live" ? "LIVE" : "MOCK";

  return (
    <div className="shell">
      <a className="skip-link" href="#main">
        Skip to content
      </a>
      <header className="site-header">
        <div className="container header-inner">
          <Link href="/" className="brand" aria-label="Doc Inspection home">
            <span className="brand-mark" aria-hidden="true">
              DI
            </span>
            <span className="brand-copy">
              <span className="brand-name">Doc Inspection</span>
              <span className="brand-note">Sample workspace</span>
            </span>
          </Link>
          <nav className="site-nav" aria-label="Primary">
            <Link
              href="/"
              className="nav-link"
              aria-current={active === "inspection" ? "page" : undefined}
            >
              Document inspection
            </Link>
            <Link
              href="/profiles"
              className="nav-link"
              aria-current={active === "profiles" ? "page" : undefined}
            >
              Profile Studio
            </Link>
          </nav>
          <div className="header-tools">
            <StatusBadge status={runtimeStatus} />
            {runtime?.provider_mode === "live" && runtime.topology ? (
              <span className="meta-chip" data-topology-chip title="AI runtime topology">
                {topologyLabels[runtime.topology] ?? "Unconfigured"}
              </span>
            ) : null}
            <span
              className={`connection connection--${connection}`}
              role="status"
              aria-live="polite"
              title={`Backend health: ${connection}`}
            >
              <ConnectionIcon state={connection} />
              <span>
                <span className="sr-only">Backend </span>
                {connectionLabels[connection]}
              </span>
            </span>
            {connection === "offline" ? (
              <button type="button" className="button-secondary button-small" onClick={retry}>
                Retry
              </button>
            ) : null}
          </div>
        </div>
      </header>
      <main id="main" className="shell-main">
        <div className="container">{children}</div>
      </main>
      <footer className="footer">
        <div className="container footer-inner">
          <p className="footer-text">Sample data and mock services only. No real documents or credentials.</p>
          <p className="footer-text">Public demo build</p>
        </div>
      </footer>
    </div>
  );
}
