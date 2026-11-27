"use client";

import type { CSSProperties } from "react";

import type { ProfileDefinition } from "@/lib/api";
import { localizeDefaultText, useLanguage } from "@/lib/i18n";
import { tokens } from "@/styles/tokens";

type ProfileSelectorProps = {
  profiles: ProfileDefinition[];
  selectedId: string;
  disabled?: boolean;
  onChange: (profileId: string) => void;
};

const groupStyle: CSSProperties = {
  display: "flex",
  flexDirection: "column",
  gap: tokens.space.x2,
  margin: 0,
  marginTop: tokens.space.x2,
  padding: 0,
  border: 0,
  minWidth: 0,
};

const legendStyle: CSSProperties = {
  padding: 0,
  fontSize: tokens.type.caption.size,
  fontWeight: tokens.type.caption.weight,
  lineHeight: tokens.type.caption.lineHeight,
  color: tokens.color.ink,
};

const hintStyle: CSSProperties = {
  margin: 0,
  fontSize: tokens.type.caption.size,
  fontWeight: tokens.type.caption.weight,
  lineHeight: tokens.type.caption.lineHeight,
  color: tokens.color.inkSecondary,
};

const gridStyle: CSSProperties = {
  display: "grid",
  gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))",
  gap: tokens.space.x3,
  marginTop: tokens.space.x1,
};

const headStyle: CSSProperties = {
  display: "flex",
  alignItems: "center",
  gap: tokens.space.x2,
  minWidth: 0,
};

const radioStyle: CSSProperties = {
  flex: "none",
  width: tokens.size.iconMedium,
  height: tokens.size.iconMedium,
  margin: 0,
  accentColor: tokens.color.ink,
};

const nameStyle: CSSProperties = {
  minWidth: 0,
  overflowWrap: "anywhere",
  fontSize: tokens.type.body.size,
  fontWeight: tokens.type.sectionTitle.weight,
  lineHeight: tokens.type.sectionTitle.lineHeight,
  color: tokens.color.ink,
};

const departmentStyle: CSSProperties = {
  fontSize: tokens.type.caption.size,
  fontWeight: tokens.type.caption.weight,
  lineHeight: tokens.type.caption.lineHeight,
  color: tokens.color.inkSecondary,
};

const metaRowStyle: CSSProperties = {
  display: "flex",
  flexWrap: "wrap",
  alignItems: "center",
  gap: tokens.space.x2,
  marginTop: tokens.space.x1,
};

function cardStyle(selected: boolean): CSSProperties {
  return {
    display: "flex",
    flexDirection: "column",
    gap: tokens.space.x1,
    padding: tokens.space.x3,
    border: `1px solid ${selected ? tokens.color.ink : tokens.color.border}`,
    boxShadow: selected ? `inset 0 0 0 1px ${tokens.color.ink}` : "none",
    borderRadius: tokens.radius.control,
    background: tokens.color.surface,
    cursor: "pointer",
    minWidth: 0,
  };
}

function CheckIcon() {
  return (
    <svg
      className="badge-icon"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M4 12.5 9 17.5 20 6.5" />
    </svg>
  );
}

export function ProfileSelector({ profiles, selectedId, disabled, onChange }: ProfileSelectorProps) {
  const { locale, t } = useLanguage();
  return (
    <fieldset style={groupStyle} disabled={disabled}>
      <legend style={legendStyle}>{t("Inspection profile")}</legend>
      <p style={hintStyle}>
        {t(
          "Choosing a profile switches the inputs below to the documents it compares and the checks it runs. All profiles use sample data only.",
        )}
      </p>
      <div style={gridStyle}>
        {profiles.map((profile) => {
          const selected = profile.profile_id === selectedId;
          return (
            <label key={profile.profile_id} style={cardStyle(selected)}>
              <span style={headStyle}>
                <input
                  type="radio"
                  name="inspection-profile"
                  value={profile.profile_id}
                  checked={selected}
                  onChange={() => onChange(profile.profile_id)}
                  style={radioStyle}
                />
                <span style={nameStyle}>{localizeDefaultText(profile.name, locale)}</span>
              </span>
              <span style={departmentStyle}>{localizeDefaultText(profile.department, locale)}</span>
              <span style={metaRowStyle}>
                <span className="meta-chip">{profile.mode}</span>
                {selected ? (
                  <span className="badge badge--neutral">
                    <CheckIcon />
                    {t("Selected")}
                  </span>
                ) : null}
              </span>
            </label>
          );
        })}
      </div>
    </fieldset>
  );
}
