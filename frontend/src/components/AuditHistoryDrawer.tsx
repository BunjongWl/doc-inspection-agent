"use client";

import { useState, type CSSProperties } from "react";

import { InfoTooltip } from "@/components/InfoTooltip";
import { describeValue, formatRuleName, type AuditEvent } from "@/lib/api";
import { localizeFieldPath, useLanguage, type Translate } from "@/lib/i18n";
import { tokens } from "@/styles/tokens";

const styles = {
  drawer: {
    marginTop: tokens.space.x4,
    paddingTop: tokens.space.x4,
    borderTop: `1px solid ${tokens.color.border}`,
  },
  toggle: {
    display: "flex",
    width: "100%",
    flexWrap: "wrap" as const,
    alignItems: "center",
    justifyContent: "space-between",
    gap: tokens.space.x2,
    minHeight: tokens.control.height,
    padding: `${tokens.space.x2} ${tokens.space.x3}`,
    border: `1px solid ${tokens.color.border}`,
    borderRadius: tokens.radius.control,
    background: tokens.color.surface,
    color: tokens.color.ink,
    fontSize: tokens.type.body.size,
    fontWeight: 600,
    lineHeight: tokens.type.caption.lineHeight,
    textAlign: "left" as const,
    cursor: "pointer",
  },
  toggleLabel: {
    display: "inline-flex",
    minWidth: 0,
    alignItems: "center",
    gap: tokens.space.x2,
    overflowWrap: "anywhere" as const,
  },
  toggleMeta: {
    color: tokens.color.inkSecondary,
    fontSize: tokens.type.caption.size,
    fontWeight: tokens.type.caption.weight,
  },
  chevron: {
    flex: "none",
    width: tokens.size.iconMedium,
    height: tokens.size.iconMedium,
    transition: "transform 150ms ease",
  },
  empty: {
    margin: `${tokens.space.x2} 0 0`,
    fontSize: tokens.type.caption.size,
    fontWeight: tokens.type.caption.weight,
    lineHeight: tokens.type.caption.lineHeight,
    color: tokens.color.inkSecondary,
  },
  list: {
    display: "flex",
    flexDirection: "column" as const,
    gap: tokens.space.x3,
    margin: `${tokens.space.x3} 0 0`,
    padding: 0,
    listStyle: "none",
  },
  item: {
    display: "flex",
    alignItems: "flex-start",
    gap: tokens.space.x3,
    minWidth: 0,
  },
  dot: {
    flex: "none",
    width: tokens.space.x2,
    height: tokens.space.x2,
    marginTop: tokens.space.x2,
    borderRadius: tokens.radius.pill,
    background: tokens.color.inkSecondary,
  },
  itemBody: {
    minWidth: 0,
    flex: 1,
  },
  itemHead: {
    display: "flex",
    flexWrap: "wrap" as const,
    alignItems: "baseline",
    gap: tokens.space.x1,
    minWidth: 0,
  },
  itemTitle: {
    margin: 0,
    fontSize: tokens.type.body.size,
    fontWeight: 600,
    lineHeight: tokens.type.caption.lineHeight,
    color: tokens.color.ink,
  },
  itemMeta: {
    margin: 0,
    overflowWrap: "anywhere" as const,
    fontSize: tokens.type.caption.size,
    fontWeight: tokens.type.caption.weight,
    lineHeight: tokens.type.caption.lineHeight,
    color: tokens.color.inkSecondary,
  },
  itemText: {
    margin: `${tokens.space.x1} 0 0`,
    overflowWrap: "anywhere" as const,
    fontSize: tokens.type.body.size,
    fontWeight: tokens.type.body.weight,
    lineHeight: tokens.type.body.lineHeight,
    color: tokens.color.inkSecondary,
  },
} satisfies Record<string, CSSProperties>;

const eventLabels: Record<string, string> = {
  field_edited: "Field edited",
  rechecked: "Checklist rechecked",
  decision: "Decision recorded",
};

function ChevronIcon({ open }: { open: boolean }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      style={{ ...styles.chevron, transform: open ? "rotate(180deg)" : "none" }}
    >
      <path d="m6 9 6 6 6-6" />
    </svg>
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

function detailText(event: AuditEvent, t: Translate, locale: "en" | "th") {
  const details = event.details;
  if (event.event_type === "field_edited") {
    const field = typeof details.field === "string" ? localizeFieldPath(details.field, locale) : t("Field");
    const reason = typeof details.reason === "string" ? details.reason : t("No reason recorded");
    return t("{field}: {from} to {to}. Reason: {reason}", {
      field,
      from: displayText(details.original_value, t),
      to: displayText(details.edited_value, t),
      reason,
    });
  }
  if (event.event_type === "rechecked") {
    const status = typeof details.status === "string" ? details.status : t("unknown status");
    const checks = Array.isArray(details.unresolved_checks) ? details.unresolved_checks.length : 0;
    const fields = Array.isArray(details.unresolved_fields) ? details.unresolved_fields.length : 0;
    return t("Status became {status} with {checks} unresolved checks and {fields} unresolved fields.", {
      status,
      checks,
      fields,
    });
  }
  if (event.event_type === "decision") {
    const decision = typeof details.decision === "string" ? details.decision : t("recorded");
    const reason = typeof details.reason === "string" ? details.reason : t("No reason recorded");
    return t("Record {decision}. Reason: {reason}", { decision, reason });
  }
  return describeValue(details);
}

function eventTime(value: string, locale: "en" | "th") {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return value;
  }
  return date.toLocaleString(locale === "th" ? "th-TH" : "en-GB", {
    year: "numeric",
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function AuditHistoryDrawer({ events }: { events: AuditEvent[] }) {
  const { locale, t } = useLanguage();
  const [open, setOpen] = useState(false);

  return (
    <section style={styles.drawer} aria-labelledby="audit-title">
      <div className="heading-with-info" style={{ marginBottom: tokens.space.x2 }}>
        <h3 className="section-title" id="audit-title">
          {t("Audit trail")}
        </h3>
        <InfoTooltip label={t("Audit trail")}>
          {t("No events yet. Field edits, rechecks and the final decision appear here, newest last.")}
        </InfoTooltip>
      </div>
      <button
        type="button"
        style={styles.toggle}
        aria-expanded={open}
        aria-controls="audit-history"
        onClick={() => setOpen((value) => !value)}
      >
        <span style={styles.toggleLabel}>
          <span>{t("Append-only history")}</span>
          <span style={styles.toggleMeta}>
            {events.length === 1
              ? t("{count} event", { count: 1 })
              : t("{count} events", { count: events.length })}
          </span>
        </span>
        <ChevronIcon open={open} />
      </button>
      {open ? (
        events.length > 0 ? (
          <ol id="audit-history" style={styles.list}>
            {events.map((event) => (
              <li key={event.event_id} style={styles.item}>
                <span style={styles.dot} aria-hidden="true" />
                <div style={styles.itemBody}>
                  <div style={styles.itemHead}>
                    <p style={styles.itemTitle}>
                      {t(eventLabels[event.event_type] ?? formatRuleName(event.event_type))}
                    </p>
                  </div>
                  <p style={styles.itemMeta}>
                    {eventTime(event.occurred_at, locale)} · {event.actor}
                  </p>
                  <p style={styles.itemText}>{detailText(event, t, locale)}</p>
                </div>
              </li>
            ))}
          </ol>
        ) : (
          <p id="audit-history" style={styles.empty}>
            {t("No events yet.")}
          </p>
        )
      ) : null}
    </section>
  );
}
