"use client";

import { useState } from "react";

import { AppShell } from "@/components/AppShell";
import { CsvExportPanel } from "@/components/CsvExportPanel";
import { SubMenuBar, type SubMenuTab } from "@/components/SubMenuBar";
import { useLanguage } from "@/lib/i18n";

type ExportTab = "csv" | "json";

export default function ExportsPage() {
  const { t } = useLanguage();
  const [tab, setTab] = useState<ExportTab>("csv");

  const tabs: SubMenuTab[] = [
    { id: "csv", label: "CSV Table" },
    { id: "json", label: "JSON API Feed" },
  ];

  return (
    <AppShell active="exports">
      <div className="section-stack">
        <header className="page-heading">
          <p className="eyebrow">{t("Export workspace")}</p>
          <h1 className="page-title">{t("CSV and JSON API exports")}</h1>
          <p className="page-lead">
            {t(
              "Download the confirmed records as a CSV table or pull them as a JSON API feed. Only records a person confirmed appear here.",
            )}
          </p>
        </header>

        <SubMenuBar
          idPrefix="exports"
          ariaLabel={t("Export views")}
          tabs={tabs}
          active={tab}
          onChange={(id) => setTab(id as ExportTab)}
        />

        <div
          role="tabpanel"
          id={`exports-${tab}-panel`}
          aria-labelledby={`exports-${tab}-tab`}
          className="section-stack"
        >
          <CsvExportPanel mode={tab} />
        </div>
      </div>
    </AppShell>
  );
}
