"use client";

import { useLanguage } from "@/lib/i18n";

export type StatusKind =
  | "PASS"
  | "FAIL"
  | "WARNING"
  | "NEEDS_REVIEW"
  | "READY_TO_APPROVE"
  | "CONFIRMED"
  | "MOCK"
  | "LIVE"
  | "DEMO"
  | "MOCK_OCR"
  | "MOCK_REASONING"
  | "MOCK_REFERENCE";

type Tone = "success" | "info" | "warning" | "danger" | "neutral";

type Presentation = {
  label: string;
  tone: Tone;
  icon: "check" | "ready" | "warning" | "cross" | "tag";
};

const presentations: Record<StatusKind, Presentation> = {
  PASS: { label: "PASS", tone: "success", icon: "check" },
  CONFIRMED: { label: "CONFIRMED", tone: "success", icon: "check" },
  READY_TO_APPROVE: { label: "READY_TO_APPROVE", tone: "info", icon: "ready" },
  WARNING: { label: "WARNING", tone: "warning", icon: "warning" },
  NEEDS_REVIEW: { label: "NEEDS_REVIEW", tone: "warning", icon: "warning" },
  FAIL: { label: "FAIL", tone: "danger", icon: "cross" },
  MOCK: { label: "MOCK / DEMO", tone: "neutral", icon: "tag" },
  LIVE: { label: "LIVE MODE", tone: "neutral", icon: "tag" },
  DEMO: { label: "MOCK / DEMO", tone: "neutral", icon: "tag" },
  MOCK_OCR: { label: "mock-ocr", tone: "neutral", icon: "tag" },
  MOCK_REASONING: { label: "mock-reasoning", tone: "neutral", icon: "tag" },
  MOCK_REFERENCE: { label: "mock_reference", tone: "neutral", icon: "tag" },
};

function StatusIcon({ name }: { name: Presentation["icon"] }) {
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

  if (name === "check") {
    return (
      <svg {...common}>
        <path d="M4 12.5 9 17.5 20 6.5" />
      </svg>
    );
  }

  if (name === "ready") {
    return (
      <svg {...common}>
        <circle cx="12" cy="12" r="9" />
        <path d="m8 12 2.5 2.5L16 9" />
      </svg>
    );
  }

  if (name === "warning") {
    return (
      <svg {...common}>
        <path d="M12 3 2.5 20h19L12 3Z" />
        <path d="M12 9v5" />
        <path d="M12 17h.01" />
      </svg>
    );
  }

  if (name === "cross") {
    return (
      <svg {...common}>
        <path d="m6 6 12 12" />
        <path d="m18 6-12 12" />
      </svg>
    );
  }

  return (
    <svg {...common}>
      <path d="M20.6 13.4 13.4 20.6a2 2 0 0 1-2.8 0L3 13V3h10l7.6 7.6a2 2 0 0 1 0 2.8Z" />
      <path d="M7.5 7.5h.01" />
    </svg>
  );
}

export function StatusBadge({ status }: { status: StatusKind }) {
  const { t } = useLanguage();
  const presentation = presentations[status];
  return (
    <span className={`badge badge--${presentation.tone}`}>
      <StatusIcon name={presentation.icon} />
      {t(presentation.label)}
    </span>
  );
}
