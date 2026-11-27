"use client";

import { useState, type CSSProperties } from "react";

import { describeValue, formatRuleName, type AuditEvent } from "@/lib/api";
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

function displayText(value: unknown) {
  if (value === null || value === undefined) {
    return "none";
  }
  if (typeof value === "string" && value.trim().length === 0) {
    return "none";
  }
  if (Array.isArray(value) && value.length === 0) {
    return "none";
  }
  return describeValue(value);
}

function detailText(event: AuditEvent) {
  const details = event.details;
  if (event.event_type === "field_edited") {
    const field = typeof details.field === "string" ? formatRuleName(details.field) : "Field";
    const reason = typeof details.reason === "string" ? details.reason : "No reason recorded";
    return `${field}: ${displayText(details.original_value)} to ${displayText(details.edited_value)}. Reason: ${reason}`;
  }
  if (event.event_type === "rechecked") {
    const status = typeof details.status === "string" ? details.status : "unknown status";
    const checks = Array.isArray(details.unresolved_checks) ? details.unresolved_checks.length : 0;
    const fields = Array.isArray(details.unresolved_fields) ? details.unresolved_fields.length : 0;
    return `Status became ${status} with ${checks} unresolved checks and ${fields} unresolved fields.`;
  }
  if (event.event_type === "decision") {
    const decision = typeof details.decision === "string" ? details.decision : "recorded";
    const reason = typeof details.reason === "string" ? details.reason : "No reason recorded";
    return `Record ${decision}. Reason: ${reason}`;
  }
  return describeValue(details);
}

function eventTime(value: string) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return value;
  }
  return date.toLocaleString("en-GB", {
    year: "numeric",
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function AuditHistoryDrawer({ events }: { events: AuditEvent[] }) {
  const [open, setOpen] = useState(false);

  return (
    <section style={styles.drawer} aria-labelledby="audit-title">
      <h3 className="section-title" id="audit-title" style={{ marginBottom: tokens.space.x2 }}>
        Audit trail
      </h3>
      <button
        type="button"
        style={styles.toggle}
        aria-expanded={open}
        aria-controls="audit-history"
        onClick={() => setOpen((value) => !value)}
      >
        <span style={styles.toggleLabel}>
          <span>Append-only history</span>
          <span style={styles.toggleMeta}>
            {events.length} {events.length === 1 ? "event" : "events"}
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
                    <p style={styles.itemTitle}>{eventLabels[event.event_type] ?? formatRuleName(event.event_type)}</p>
                  </div>
                  <p style={styles.itemMeta}>
                    {eventTime(event.occurred_at)} · {event.actor}
                  </p>
                  <p style={styles.itemText}>{detailText(event)}</p>
                </div>
              </li>
            ))}
          </ol>
        ) : (
          <p id="audit-history" style={styles.empty}>
            No events yet. Field edits, rechecks and the final decision appear here, newest last.
          </p>
        )
      ) : null}
    </section>
  );
}
