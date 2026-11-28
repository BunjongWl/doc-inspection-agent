"use client";

import { useEffect, useState, type CSSProperties } from "react";

import { fetchConfirmedCsv, fetchConfirmedJson, type ConfirmedCsv, type ConfirmedJsonFeed } from "@/lib/api";
import { useLanguage, type Translate } from "@/lib/i18n";
import { tokens } from "@/styles/tokens";

type CsvExportPanelProps = {
  refreshKey?: number;
  mode?: "all" | "csv" | "json";
};

type LoadState = "loading" | "ready" | "error";

const styles = {
  body: {
    display: "flex",
    flexDirection: "column" as const,
    gap: tokens.space.x4,
    minWidth: 0,
  },
  notice: {
    display: "flex",
    alignItems: "flex-start",
    gap: tokens.space.x2,
    padding: tokens.space.x3,
    borderRadius: tokens.radius.control,
    background: tokens.color.strip,
    color: tokens.color.inkSecondary,
  },
  noticeIcon: {
    flex: "none",
    display: "inline-flex",
    width: tokens.size.iconMedium,
    height: tokens.size.iconMedium,
    marginTop: tokens.space.x1,
  },
  noticeTitle: {
    margin: 0,
    fontSize: tokens.type.body.size,
    fontWeight: 600,
    lineHeight: tokens.type.caption.lineHeight,
    color: tokens.color.ink,
  },
  noticeText: {
    margin: `${tokens.space.x1} 0 0`,
    maxWidth: "78ch",
    fontSize: tokens.type.caption.size,
    fontWeight: tokens.type.caption.weight,
    lineHeight: tokens.type.caption.lineHeight,
    color: tokens.color.inkSecondary,
  },
  actionRow: {
    display: "flex",
    flexWrap: "wrap" as const,
    alignItems: "center",
    gap: tokens.space.x2,
    minWidth: 0,
  },
  buttonIcon: {
    flex: "none",
    display: "inline-flex",
    width: tokens.size.iconMedium,
    height: tokens.size.iconMedium,
  },
  caption: {
    margin: 0,
    minWidth: 0,
    flex: "1 1 240px",
    fontSize: tokens.type.caption.size,
    fontWeight: tokens.type.caption.weight,
    lineHeight: tokens.type.caption.lineHeight,
    color: tokens.color.inkSecondary,
  },
  summary: {
    margin: 0,
    fontSize: tokens.type.caption.size,
    fontWeight: tokens.type.caption.weight,
    lineHeight: tokens.type.caption.lineHeight,
    color: tokens.color.inkSecondary,
  },
  tableFrame: {
    maxHeight: "420px",
    marginTop: tokens.space.x2,
    overflow: "auto" as const,
    border: `1px solid ${tokens.color.border}`,
    borderRadius: tokens.radius.control,
    background: tokens.color.surface,
  },
  table: {
    width: "100%",
    minWidth: "760px",
    borderCollapse: "collapse" as const,
    fontSize: tokens.type.body.size,
    lineHeight: tokens.type.body.lineHeight,
  },
  tableHead: {
    position: "sticky" as const,
    top: 0,
    zIndex: 1,
    padding: tokens.space.x2,
    borderBottom: `1px solid ${tokens.color.border}`,
    background: tokens.color.strip,
    color: tokens.color.ink,
    fontSize: tokens.type.caption.size,
    fontWeight: 600,
    lineHeight: tokens.type.caption.lineHeight,
    textAlign: "left" as const,
    verticalAlign: "top" as const,
    whiteSpace: "nowrap" as const,
  },
  tableCell: {
    maxWidth: "260px",
    padding: tokens.space.x2,
    borderBottom: `1px solid ${tokens.color.border}`,
    color: tokens.color.inkSecondary,
    verticalAlign: "top" as const,
    whiteSpace: "nowrap" as const,
    overflow: "hidden",
    textOverflow: "ellipsis",
  },
  tableCellStrong: {
    maxWidth: "200px",
    padding: tokens.space.x2,
    borderBottom: `1px solid ${tokens.color.border}`,
    color: tokens.color.ink,
    fontWeight: 600,
    verticalAlign: "top" as const,
    whiteSpace: "nowrap" as const,
    overflow: "hidden",
    textOverflow: "ellipsis",
  },
  state: {
    display: "flex",
    flexDirection: "column" as const,
    alignItems: "flex-start",
    gap: tokens.space.x2,
    minHeight: "128px",
    paddingTop: tokens.space.x2,
  },
  stateIcon: {
    display: "grid",
    width: tokens.space.x8,
    height: tokens.space.x8,
    flex: "none",
    placeItems: "center",
    borderRadius: tokens.radius.pill,
    background: tokens.color.strip,
    color: tokens.color.inkSecondary,
  },
  stateIconDanger: {
    display: "grid",
    width: tokens.space.x8,
    height: tokens.space.x8,
    flex: "none",
    placeItems: "center",
    borderRadius: tokens.radius.pill,
    background: tokens.color.status.danger.background,
    color: tokens.color.status.danger.foreground,
  },
  stateGlyph: {
    width: tokens.size.iconMedium,
    height: tokens.size.iconMedium,
  },
  stateTitle: {
    margin: 0,
    fontSize: tokens.type.sectionTitle.size,
    fontWeight: tokens.type.sectionTitle.weight,
    lineHeight: tokens.type.sectionTitle.lineHeight,
    color: tokens.color.ink,
  },
  stateText: {
    margin: 0,
    maxWidth: "72ch",
    fontSize: tokens.type.body.size,
    fontWeight: tokens.type.body.weight,
    lineHeight: tokens.type.body.lineHeight,
    color: tokens.color.inkSecondary,
  },
  stateActions: {
    marginTop: tokens.space.x1,
  },
  loadingStack: {
    display: "flex",
    flexDirection: "column" as const,
    gap: tokens.space.x3,
    minHeight: "128px",
    marginTop: tokens.space.x1,
  },
  buttonDisabled: {
    borderColor: tokens.color.border,
    background: tokens.color.strip,
    color: tokens.color.inkSecondary,
    cursor: "not-allowed",
  },
  jsonDetails: {
    marginTop: tokens.space.x3,
    paddingTop: tokens.space.x3,
    borderTop: `1px solid ${tokens.color.border}`,
    minWidth: 0,
  },
  jsonSummary: {
    cursor: "pointer",
    fontSize: tokens.type.body.size,
    fontWeight: 600,
    lineHeight: tokens.type.sectionTitle.lineHeight,
    color: tokens.color.ink,
  },
  jsonFrame: {
    maxHeight: "320px",
    margin: `${tokens.space.x2} 0 0`,
    padding: tokens.space.x3,
    overflow: "auto",
    border: `1px solid ${tokens.color.border}`,
    borderRadius: tokens.radius.control,
    background: tokens.color.surface,
    color: tokens.color.ink,
    fontFamily: "ui-monospace, \"Cascadia Mono\", \"Segoe UI Mono\", monospace",
    fontSize: tokens.type.caption.size,
    lineHeight: tokens.type.caption.lineHeight,
    whiteSpace: "pre-wrap" as const,
    overflowWrap: "anywhere" as const,
  },
} satisfies Record<string, CSSProperties>;

function ShieldCheckIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      style={styles.stateGlyph}
    >
      <path d="M12 3 4.5 6v5.5c0 4.4 3.1 8 7.5 9.5 4.4-1.5 7.5-5.1 7.5-9.5V6L12 3Z" />
      <path d="m8.5 12 2.5 2.5 4.5-4.5" />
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
      style={styles.stateGlyph}
    >
      <path d="M12 3 2.5 20h19L12 3Z" />
      <path d="M12 9v5" />
      <path d="M12 17h.01" />
    </svg>
  );
}

function TableIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      style={styles.stateGlyph}
    >
      <path d="M4 4h16v16H4Z" />
      <path d="M4 9h16" />
      <path d="M9 9v11" />
    </svg>
  );
}

function DownloadIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      style={styles.buttonIcon}
    >
      <path d="M12 3v12" />
      <path d="m7 11 5 5 5-5" />
      <path d="M4 20h16" />
    </svg>
  );
}

function downloadHelp(state: LoadState, refreshing: boolean, rows: number, t: Translate, jsonOnly = false) {
  if (state === "loading") {
    return t("Reading the confirmed records from the mock backend.");
  }
  if (state === "error") {
    return t("No download is offered until the export answers again.");
  }
  if (refreshing) {
    return t("Refreshing the confirmed rows from the mock backend.");
  }
  if (rows === 0) {
    return t("The download unlocks after the first record is confirmed.");
  }
  return jsonOnly
    ? t("Downloads the exact JSON served by the confirmed.json endpoint.")
    : t("Downloads the exact data served by the confirmed CSV and JSON endpoints.");
}

export function CsvExportPanel({ refreshKey = 0, mode = "all" }: CsvExportPanelProps) {
  const { t } = useLanguage();
  const showCsv = mode !== "json";
  const showJson = mode !== "csv";
  const jsonOnly = mode === "json";
  const [data, setData] = useState<ConfirmedCsv | null>(null);
  const [jsonData, setJsonData] = useState<ConfirmedJsonFeed | null>(null);
  const [state, setState] = useState<LoadState>("loading");
  const [error, setError] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    let mounted = true;
    setError(null);
    setRefreshing(data !== null);
    if (data === null) {
      setState("loading");
    }
    Promise.all([fetchConfirmedCsv(controller.signal), fetchConfirmedJson(controller.signal)])
      .then(([csvPayload, jsonPayload]) => {
        if (!mounted) {
          return;
        }
        setData(csvPayload);
        setJsonData(jsonPayload);
        setState("ready");
        setRefreshing(false);
      })
      .catch((reason: unknown) => {
        if (!mounted) {
          return;
        }
        setError(
          reason instanceof Error && reason.message.trim().length > 0
            ? reason.message
            : t("The confirmed export did not answer. Check the mock backend and try again."),
        );
        setState("error");
        setRefreshing(false);
      });
    return () => {
      mounted = false;
      controller.abort();
    };
  }, [attempt, refreshKey]);

  const rows = data?.rows ?? [];
  const columns = data?.header ?? [];
  const isReady = state === "ready" && data !== null;
  const canDownload = isReady && rows.length > 0;
  const canDownloadJson = canDownload && jsonData !== null;

  const download = () => {
    if (!data || !canDownload) {
      return;
    }
    const blob = new Blob([data.raw], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "confirmed.csv";
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  };

  const downloadJson = () => {
    if (!jsonData || !canDownloadJson) {
      return;
    }
    const blob = new Blob([jsonData.raw], { type: "application/json;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "confirmed.json";
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  };

  return (
    <section className="card" aria-labelledby="csv-export-title" aria-busy={state === "loading" || refreshing}>
      <div className="card-body">
        <div style={styles.body}>
          <div className="section-heading">
            <div style={{ minWidth: 0 }}>
              <h2 className="section-title" id="csv-export-title">
                {t(jsonOnly ? "Confirmed-only JSON API feed" : "Confirmed-only CSV export")}
              </h2>
              <p className="section-note">
                {t(
                  jsonOnly
                    ? "Pull the exact JSON the backend serves at GET /api/exports/confirmed.json."
                    : "Preview the file the backend serves, then download that same text.",
                )}
              </p>
            </div>
            <span className="meta-chip">
              {isReady
                ? rows.length === 1
                  ? t("{count} confirmed row", { count: 1 })
                  : t("{count} confirmed rows", { count: rows.length })
                : state === "error"
                  ? t("Export unavailable")
                  : t("Waiting for the export")}
            </span>
          </div>

          <div style={styles.notice}>
            <span style={styles.noticeIcon} aria-hidden="true">
              <ShieldCheckIcon />
            </span>
            <div style={{ minWidth: 0 }}>
              <p style={styles.noticeTitle}>{t(showCsv ? "Human in the loop" : "Pull feed")}</p>
              <p style={styles.noticeText}>
                {t(
                  showCsv
                    ? "Only CONFIRMED records appear in this CSV export. A staged record that still needs review is never written into the file: a person must confirm it in the review step on the inspection workspace first."
                    : "Only CONFIRMED records appear in this API feed. A staged record that still needs review is never served: a person must confirm it in the review step on the inspection workspace first.",
                )}
              </p>
            </div>
          </div>

          <div style={styles.actionRow}>
            {showCsv ? (
              <button
                type="button"
                className="button-primary"
                disabled={!canDownload}
                onClick={download}
                aria-describedby="csv-download-help"
                style={canDownload ? undefined : styles.buttonDisabled}
              >
                <DownloadIcon />
                {t("Download confirmed.csv")}
              </button>
            ) : null}
            {showJson ? (
              <button
                type="button"
                className={showCsv ? "button-secondary" : "button-primary"}
                disabled={!canDownloadJson}
                onClick={downloadJson}
                aria-describedby="csv-download-help"
                style={canDownloadJson ? undefined : styles.buttonDisabled}
              >
                <DownloadIcon />
                {t("Download confirmed.json")}
              </button>
            ) : null}
            {state === "error" ? null : (
              <button
                type="button"
                className="button-secondary"
                disabled={state === "loading"}
                onClick={() => setAttempt((value) => value + 1)}
                style={state === "loading" ? styles.buttonDisabled : undefined}
              >
                {t("Refresh export")}
              </button>
            )}
            <p style={styles.caption} id="csv-download-help" role="status" aria-live="polite">
              {downloadHelp(state, refreshing, rows.length, t, jsonOnly)}
            </p>
          </div>

          {state === "loading" ? (
            <div style={styles.loadingStack} data-csv-state="loading" aria-hidden="true">
              <div className="skeleton skeleton-title" />
              <div className="skeleton skeleton-line" />
              <div className="skeleton skeleton-line skeleton-line--short" />
            </div>
          ) : null}

          {state === "error" ? (
            <div style={styles.state} data-csv-state="error">
              <span style={styles.stateIconDanger} aria-hidden="true">
                <AlertIcon />
              </span>
              <h3 style={styles.stateTitle}>{t("The confirmed export could not be read")}</h3>
              <p style={styles.stateText}>{error ?? t("The mock backend did not answer.")}</p>
              <div style={styles.stateActions}>
                <button type="button" className="button-secondary" onClick={() => setAttempt((value) => value + 1)}>
                  {t("Retry export")}
                </button>
              </div>
            </div>
          ) : null}

          {isReady && rows.length === 0 ? (
            <div style={styles.state} data-csv-state="empty">
              <span style={styles.stateIcon} aria-hidden="true">
                <TableIcon />
              </span>
              <h3 style={styles.stateTitle}>{t("No confirmed records yet")}</h3>
              <p style={styles.stateText}>
                {showCsv ? (
                  <>
                    {columns.length > 0
                      ? t("The file holds only its header row ({columns}). ", {
                          columns: columns.join(", "),
                        })
                      : t("The file holds no rows yet. ")}
                    {t(
                      "Staged inspections stay out of this export until a person confirms one in the review step above.",
                    )}
                  </>
                ) : (
                  <>
                    {t("The feed holds no confirmed records yet. ")}
                    {t(
                      "Staged inspections stay out of this feed until a person confirms one on the inspection workspace.",
                    )}
                  </>
                )}
              </p>
            </div>
          ) : null}

          {isReady && rows.length > 0 ? (
            <div data-csv-state="populated">
              {showCsv ? (
                <>
                  <p style={styles.summary}>
                    {t(
                      "{rows} {rowLabel} · {cols} columns · the preview scrolls inside its own frame and keeps the header in view.",
                      {
                        rows: rows.length,
                        rowLabel: t(rows.length === 1 ? "row" : "rows"),
                        cols: columns.length,
                      },
                    )}
                  </p>
                  <div
                    style={styles.tableFrame}
                    role="region"
                    aria-label={t("Confirmed CSV preview")}
                    tabIndex={0}
                  >
                    <table style={styles.table}>
                      <caption className="sr-only">
                        {t("Confirmed records exactly as they appear in confirmed.csv")}
                      </caption>
                      <thead>
                        <tr>
                          {columns.map((column) => (
                            <th scope="col" style={styles.tableHead} key={column}>
                              {column}
                            </th>
                          ))}
                        </tr>
                      </thead>
                      <tbody>
                        {rows.map((row, rowIndex) => (
                          <tr key={rowIndex}>
                            {columns.map((column, columnIndex) => {
                              const value = row[columnIndex] ?? "";
                              const strong = columnIndex === 0 || column === "confirmation_actor";
                              return (
                                <td
                                  style={strong ? styles.tableCellStrong : styles.tableCell}
                                  data-column={column}
                                  title={value}
                                  key={column}
                                >
                                  {value}
                                </td>
                              );
                            })}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </>
              ) : null}
              {showJson && jsonData ? (
                jsonOnly ? (
                  <div style={styles.jsonDetails}>
                    <p style={styles.summary}>{t("JSON API feed preview")}</p>
                    <pre
                      style={{ ...styles.jsonFrame, maxHeight: "420px" }}
                      data-json-preview="confirmed"
                    >
                      {jsonData.raw}
                    </pre>
                  </div>
                ) : (
                  <details style={styles.jsonDetails}>
                    <summary style={styles.jsonSummary}>
                      {t("Preview confirmed.json API payload")}
                    </summary>
                    <pre style={styles.jsonFrame} data-json-preview="confirmed">{jsonData.raw}</pre>
                  </details>
                )
              ) : null}
            </div>
          ) : null}
        </div>
      </div>
    </section>
  );
}
