"use client";

import { useRef, type KeyboardEvent } from "react";

import { useLanguage } from "@/lib/i18n";

export type SubMenuTab = {
  id: string;
  label: string;
  count?: number;
  detail?: string;
  warning?: boolean;
};

type SubMenuBarProps = {
  idPrefix: string;
  ariaLabel: string;
  tabs: SubMenuTab[];
  active: string;
  onChange: (id: string) => void;
};

export function SubMenuBar({ idPrefix, ariaLabel, tabs, active, onChange }: SubMenuBarProps) {
  const { t } = useLanguage();
  const refs = useRef<Array<HTMLButtonElement | null>>([]);

  const focusTab = (index: number) => {
    const tab = tabs[index];
    if (!tab) {
      return;
    }
    onChange(tab.id);
    refs.current[index]?.focus();
  };

  const handleKeyDown = (event: KeyboardEvent<HTMLButtonElement>, index: number) => {
    if (event.key === "ArrowRight") {
      event.preventDefault();
      focusTab((index + 1) % tabs.length);
      return;
    }
    if (event.key === "ArrowLeft") {
      event.preventDefault();
      focusTab((index - 1 + tabs.length) % tabs.length);
      return;
    }
    if (event.key === "Home") {
      event.preventDefault();
      focusTab(0);
      return;
    }
    if (event.key === "End") {
      event.preventDefault();
      focusTab(tabs.length - 1);
    }
  };

  return (
    <div className="sub-nav" data-sub-nav>
      <div className="sub-nav-list" role="tablist" aria-label={ariaLabel}>
        {tabs.map((tab, index) => {
          const selected = tab.id === active;
          return (
            <button
              key={tab.id}
              type="button"
              role="tab"
              id={`${idPrefix}-${tab.id}-tab`}
              aria-controls={`${idPrefix}-${tab.id}-panel`}
              aria-selected={selected}
              tabIndex={selected ? 0 : -1}
              className="sub-nav-tab"
              data-sub-tab={tab.id}
              ref={(node) => {
                refs.current[index] = node;
              }}
              onClick={() => onChange(tab.id)}
              onKeyDown={(event) => handleKeyDown(event, index)}
            >
              <span>{t(tab.label)}</span>
              {tab.detail ? (
                <span className="sub-nav-count">({tab.detail})</span>
              ) : typeof tab.count === "number" ? (
                <span className="sub-nav-count">({tab.count})</span>
              ) : null}
              {tab.warning ? (
                <span className="sub-nav-warning" title={t("Needs review")} aria-hidden="true" />
              ) : null}
            </button>
          );
        })}
      </div>
    </div>
  );
}
