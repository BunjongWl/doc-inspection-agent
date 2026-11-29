"use client";

import { useEffect, useState, type CSSProperties, type FormEvent } from "react";

import { SubMenuBar, type SubMenuTab } from "@/components/SubMenuBar";
import { InfoTooltip } from "@/components/InfoTooltip";
import { ProfileAiAssistantTab, createProfileAiAssistantSession, type ProfileAiAssistantSession } from "@/components/ProfileAiAssistantTab";
import { StatusBadge, type StatusKind } from "@/components/StatusBadge";
import {
  ApiError,
  describeValue,
  getProfile,
  updateProfile,
  type ProfileDefinition,
  type ProfileRule,
} from "@/lib/api";
import { localizeDefaultText, localizeMode, localizeRuleName, useLanguage, type Translate } from "@/lib/i18n";
import { tokens } from "@/styles/tokens";

type ProfileEditorFormProps = {
  profiles: ProfileDefinition[];
  initialProfileId?: string;
};

type LoadState = "loading" | "ready" | "error";
type SaveState = "idle" | "saving" | "saved";
type ListKey = "input_types" | "fields" | "warning_conditions" | "lookup_api" | "ai_policies";
type PendingSwitch = { id: string; name: string };
type StudioTabId = "general" | "rules" | "integrations" | "ai" | "schema";
type AliasRow = { canonical: string; aliases: string };

const studioTabOrder: StudioTabId[] = ["general", "rules", "integrations", "ai", "schema"];

const policyExamples = [
  "The purchase order number on the invoice must match the purchase order.",
  "Flag the record when the vendor name differs across the bill, invoice, and purchase order.",
  "Mark the record for review when a signature is missing on any document.",
];

const statusKey: StatusKind[] = [
  "PASS",
  "FAIL",
  "WARNING",
  "NEEDS_REVIEW",
  "READY_TO_APPROVE",
  "CONFIRMED",
  "MOCK",
  "LIVE",
];

function tabOfErrorKey(key: string): StudioTabId {
  if (key === "rules" || key.startsWith("rule.") || key === "ai_policies" || key === "item_aliases") {
    return "rules";
  }
  if (key === "warning_conditions" || key === "lookup_api") {
    return "integrations";
  }
  return "general";
}

const stackStyle: CSSProperties = {
  display: "flex",
  flexDirection: "column",
  gap: tokens.space.x6,
  minWidth: 0,
};

const formStackStyle: CSSProperties = {
  display: "flex",
  flexDirection: "column",
  gap: tokens.space.x6,
  minWidth: 0,
};

const groupStackStyle: CSSProperties = {
  display: "flex",
  flexDirection: "column",
  gap: tokens.space.x3,
  minWidth: 0,
};

const metadataGridStyle: CSSProperties = {
  display: "grid",
  gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))",
  gap: tokens.space.x4,
};

const fieldStackStyle: CSSProperties = {
  display: "flex",
  flexDirection: "column",
  gap: tokens.space.x1,
  minWidth: 0,
};

const labelStyle: CSSProperties = {
  display: "block",
  margin: 0,
  fontSize: tokens.type.caption.size,
  fontWeight: 600,
  lineHeight: tokens.type.caption.lineHeight,
  color: tokens.color.ink,
};

const groupTitleStyle: CSSProperties = {
  margin: 0,
  fontSize: tokens.type.body.size,
  fontWeight: 600,
  lineHeight: tokens.type.sectionTitle.lineHeight,
  color: tokens.color.ink,
};

const helpStyle: CSSProperties = {
  margin: 0,
  fontSize: tokens.type.caption.size,
  fontWeight: tokens.type.caption.weight,
  lineHeight: tokens.type.caption.lineHeight,
  color: tokens.color.inkSecondary,
};

const rowStyle: CSSProperties = {
  display: "flex",
  flexWrap: "wrap",
  alignItems: "flex-end",
  gap: tokens.space.x2,
  minWidth: 0,
};

const growStyle: CSSProperties = {
  flex: "1 1 220px",
  minWidth: 0,
};

const inputBaseStyle: CSSProperties = {
  width: "100%",
  minHeight: tokens.control.height,
  padding: `${tokens.space.x2} ${tokens.space.x3}`,
  border: `1px solid ${tokens.color.border}`,
  borderRadius: tokens.radius.control,
  background: tokens.color.surface,
  color: tokens.color.ink,
  fontFamily: "inherit",
  fontSize: tokens.type.body.size,
  fontWeight: tokens.type.body.weight,
  lineHeight: tokens.type.body.lineHeight,
};

const errorTextStyle: CSSProperties = {
  display: "flex",
  alignItems: "flex-start",
  gap: tokens.space.x1,
  margin: 0,
  fontSize: tokens.type.caption.size,
  fontWeight: tokens.type.caption.weight,
  lineHeight: tokens.type.caption.lineHeight,
  color: tokens.color.status.danger.foreground,
};

const errorIconStyle: CSSProperties = {
  width: tokens.size.iconSmall,
  height: tokens.size.iconSmall,
  flex: "none",
  marginTop: "2px",
};

const bannerStyle: CSSProperties = {
  display: "flex",
  alignItems: "flex-start",
  gap: tokens.space.x2,
  padding: tokens.space.x3,
  borderRadius: tokens.radius.control,
  background: tokens.color.status.danger.background,
  color: tokens.color.status.danger.foreground,
};

const bannerTextStyle: CSSProperties = {
  margin: 0,
  fontSize: tokens.type.body.size,
  fontWeight: tokens.type.body.weight,
  lineHeight: tokens.type.body.lineHeight,
};

const bannerIconStyle: CSSProperties = {
  width: tokens.size.iconMedium,
  height: tokens.size.iconMedium,
  flex: "none",
  marginTop: "2px",
};

const switcherStyle: CSSProperties = {
  display: "flex",
  flexDirection: "column",
  gap: tokens.space.x2,
  minWidth: 0,
};

const switcherRowStyle: CSSProperties = {
  display: "flex",
  flexWrap: "wrap",
  gap: tokens.space.x2,
  margin: 0,
  padding: 0,
  border: 0,
  minWidth: 0,
};

const switcherMetaStyle: CSSProperties = {
  display: "flex",
  flexWrap: "wrap",
  alignItems: "center",
  gap: tokens.space.x2,
  minWidth: 0,
};

const twoColumnGridStyle: CSSProperties = {
  display: "grid",
  gridTemplateColumns: "repeat(auto-fit, minmax(min(480px, 100%), 1fr))",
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

const confirmStyle: CSSProperties = {
  display: "flex",
  flexDirection: "column",
  gap: tokens.space.x3,
  marginTop: tokens.space.x4,
  padding: tokens.space.x3,
  border: `1px solid ${tokens.color.border}`,
  borderRadius: tokens.radius.control,
  background: tokens.color.surface,
};

const ruleStyle: CSSProperties = {
  display: "flex",
  flexDirection: "column",
  gap: tokens.space.x3,
  paddingTop: tokens.space.x3,
  borderTop: `1px solid ${tokens.color.border}`,
};

const rulesHeaderStyle: CSSProperties = {
  display: "flex",
  flexWrap: "wrap",
  alignItems: "flex-start",
  justifyContent: "space-between",
  gap: tokens.space.x2,
  minWidth: 0,
};

const ruleHeadStyle: CSSProperties = {
  display: "flex",
  flexWrap: "wrap",
  alignItems: "center",
  justifyContent: "space-between",
  gap: tokens.space.x2,
  minWidth: 0,
};

const enabledLabelStyle: CSSProperties = {
  display: "inline-flex",
  alignItems: "center",
  gap: tokens.space.x2,
  minWidth: 0,
  fontSize: tokens.type.caption.size,
  fontWeight: 600,
  lineHeight: tokens.type.caption.lineHeight,
  color: tokens.color.ink,
  cursor: "pointer",
};

const checkboxStyle: CSSProperties = {
  flex: "none",
  width: tokens.size.iconMedium,
  height: tokens.size.iconMedium,
  margin: 0,
  accentColor: tokens.color.ink,
};

const preStyle: CSSProperties = {
  maxHeight: "360px",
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
};

const rulesScrollStyle: CSSProperties = {
  display: "flex",
  flexDirection: "column",
  gap: tokens.space.x3,
  maxHeight: "320px",
  overflowY: "auto",
  padding: tokens.space.x3,
  border: `1px solid ${tokens.color.border}`,
  borderRadius: tokens.radius.control,
  background: tokens.color.surface,
  minWidth: 0,
};

const aliasListStyle: CSSProperties = {
  display: "flex",
  flexDirection: "column",
  gap: tokens.space.x3,
  maxHeight: "260px",
  overflowY: "auto",
  minWidth: 0,
};

const saveBarStyle: CSSProperties = {
  display: "flex",
  flexWrap: "wrap",
  alignItems: "center",
  gap: tokens.space.x2,
  paddingTop: tokens.space.x4,
  borderTop: `1px solid ${tokens.color.border}`,
};

const panelStackStyle: CSSProperties = {
  display: "flex",
  flexDirection: "column",
  gap: tokens.space.x4,
  minWidth: 0,
};

const summaryGridStyle: CSSProperties = {
  display: "grid",
  gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))",
  gap: tokens.space.x3,
};

const summaryItemStyle: CSSProperties = {
  display: "flex",
  flexDirection: "column",
  gap: tokens.space.x1,
  paddingTop: tokens.space.x2,
  borderTop: `1px solid ${tokens.color.border}`,
  minWidth: 0,
};

const summaryNameStyle: CSSProperties = {
  margin: 0,
  overflowWrap: "anywhere",
  fontSize: tokens.type.body.size,
  fontWeight: 600,
  lineHeight: tokens.type.sectionTitle.lineHeight,
  color: tokens.color.ink,
};

function inputStyle(invalid: boolean): CSSProperties {
  return {
    ...inputBaseStyle,
    borderColor: invalid ? tokens.color.status.danger.foreground : tokens.color.border,
  };
}

function selectionCardStyle(selected: boolean): CSSProperties {
  return {
    display: "inline-flex",
    flex: "1 1 220px",
    alignItems: "center",
    gap: tokens.space.x2,
    padding: `${tokens.space.x2} ${tokens.space.x3}`,
    border: `1px solid ${selected ? tokens.color.ink : tokens.color.border}`,
    boxShadow: selected ? `inset 0 0 0 1px ${tokens.color.ink}` : "none",
    borderRadius: tokens.radius.pill,
    background: tokens.color.surface,
    cursor: "pointer",
    minWidth: 0,
  };
}

function pillNameStyle(selected: boolean): CSSProperties {
  return {
    minWidth: 0,
    overflowWrap: "anywhere",
    fontSize: tokens.type.caption.size,
    fontWeight: selected ? 600 : 500,
    lineHeight: tokens.type.caption.lineHeight,
    color: tokens.color.ink,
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

function AlertIcon({ style }: { style: CSSProperties }) {
  return (
    <svg
      style={style}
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

function requiredFieldsOf(rule: ProfileRule): string[] | null {
  const value = rule.required_fields;
  if (!Array.isArray(value)) {
    return null;
  }
  return value.map((item) => String(item));
}

function cloneProfile(profile: ProfileDefinition): ProfileDefinition {
  return {
    ...profile,
    input_types: [...profile.input_types],
    fields: [...profile.fields],
    lookup_api: [...profile.lookup_api],
    warning_conditions: [...profile.warning_conditions],
    ai_policies: [...(profile.ai_policies ?? [])],
    item_aliases: Object.fromEntries(
      Object.entries(profile.item_aliases ?? {}).map(([canonical, aliases]) => [
        canonical,
        [...aliases],
      ]),
    ),
    rules: profile.rules.map((rule) => {
      const required = requiredFieldsOf(rule);
      const base = required ? { ...rule, required_fields: [...required] } : { ...rule };
      return { ...base, enabled: rule.enabled !== false };
    }),
  };
}

function aliasRowsFrom(aliases: Record<string, string[]>): AliasRow[] {
  return Object.entries(aliases).map(([canonical, values]) => ({
    canonical,
    aliases: values.join(", "),
  }));
}

function aliasesFromRows(rows: AliasRow[]): Record<string, string[]> {
  const aliases: Record<string, string[]> = {};
  rows.forEach((row) => {
    const canonical = row.canonical.trim();
    if (!canonical) {
      return;
    }
    aliases[canonical] = row.aliases
      .split(",")
      .map((value) => value.trim())
      .filter((value) => value.length > 0);
  });
  return aliases;
}

function normalizeAliases(
  aliases: Record<string, string[]> | undefined,
): Record<string, string[]> {
  return aliasesFromRows(aliasRowsFrom(aliases ?? {}));
}

function normalizeProfile(draft: ProfileDefinition): ProfileDefinition {
  return {
    ...draft,
    name: draft.name.trim(),
    department: draft.department.trim(),
    action_label: draft.action_label.trim(),
    input_types: draft.input_types.map((value) => value.trim()),
    fields: draft.fields.map((value) => value.trim()),
    warning_conditions: draft.warning_conditions.map((value) => value.trim()),
    lookup_api: draft.lookup_api.map((value) => value.trim()),
    ai_policies: (draft.ai_policies ?? []).map((value) => value.trim()),
    item_aliases: normalizeAliases(draft.item_aliases),
    export_endpoint: draft.export_endpoint?.trim() ? draft.export_endpoint.trim() : null,
    rules: draft.rules.map((rule) => {
      const required = requiredFieldsOf(rule);
      const next = {
        ...rule,
        rule_name: rule.rule_name.trim(),
        enabled: rule.enabled !== false,
      };
      return required ? { ...next, required_fields: required.map((value) => value.trim()) } : next;
    }),
  };
}

function duplicateValue(values: string[]): string | null {
  const seen = new Set<string>();
  for (const value of values) {
    if (seen.has(value)) {
      return value;
    }
    seen.add(value);
  }
  return null;
}

function validateAliasRows(rows: AliasRow[], t: Translate): Record<string, string> {
  const errors: Record<string, string> = {};
  if (rows.some((row) => !row.canonical.trim())) {
    errors.item_aliases = t(
      "Every alias row needs a canonical item name. Type a name or remove the blank row.",
    );
    return errors;
  }
  const repeated = duplicateValue(rows.map((row) => row.canonical.trim()).filter(Boolean));
  if (repeated) {
    errors.item_aliases = t("Duplicate canonical item: {value}. Each item is listed once.", {
      value: repeated,
    });
  }
  return errors;
}

function validateProfile(draft: ProfileDefinition, t: Translate): Record<string, string> {
  const errors: Record<string, string> = {};

  if (!draft.name) {
    errors.name = t("Enter a profile name. It is the title a reviewer sees.");
  }
  if (!draft.department) {
    errors.department = t("Enter the department this profile serves.");
  }
  if (!draft.action_label) {
    errors.action_label = t("Enter the action label a reviewer clicks, such as Review material request.");
  }

  if (draft.input_types.length === 0) {
    errors.input_types = t(
      "Keep at least one input type. The intake page needs to know what a document provides.",
    );
  } else if (draft.input_types.some((value) => !value)) {
    errors.input_types = t("Every input type needs a name. Type a name or remove the blank row.");
  } else {
    const repeated = duplicateValue(draft.input_types);
    if (repeated) {
      errors.input_types = t("Duplicate input type: {value}. Each input type is listed once.", {
        value: repeated,
      });
    }
  }

  if (draft.fields.length === 0) {
    errors.fields = t("Keep at least one field. A profile with no fields cannot inspect a document.");
  } else if (draft.fields.some((value) => !value)) {
    errors.fields = t("Every field needs a name. Type a name or remove the blank row.");
  } else {
    const repeated = duplicateValue(draft.fields);
    if (repeated) {
      errors.fields = t(
        "Duplicate field name: {value}. Each field is checked once, so rename or remove the repeat.",
        { value: repeated },
      );
    }
  }

  if (draft.warning_conditions.some((value) => !value)) {
    errors.warning_conditions = t(
      "Every warning condition needs a name. Type a name or remove the blank row.",
    );
  }

  if (draft.lookup_api.some((value) => !value)) {
    errors.lookup_api = t("Every lookup endpoint needs a value. Type an endpoint or remove the blank row.");
  } else {
    const repeated = duplicateValue(draft.lookup_api);
    if (repeated) {
      errors.lookup_api = t("Duplicate lookup endpoint: {value}. Each endpoint is listed once.", {
        value: repeated,
      });
    }
  }

  const aiPolicies = draft.ai_policies ?? [];
  if (aiPolicies.some((value) => !value)) {
    errors.ai_policies = t("Every AI policy needs a sentence. Write one or remove the blank row.");
  } else {
    const repeated = duplicateValue(aiPolicies);
    if (repeated) {
      errors.ai_policies = t("Duplicate AI policy: {value}. Each policy is listed once.", {
        value: repeated,
      });
    }
  }

  draft.rules.forEach((rule, index) => {
    if (!rule.rule_name) {
      errors[`rule.${index}.rule_name`] = t("Enter a rule name. The checklist uses it as the label.");
    }
    const required = requiredFieldsOf(rule);
    if (!required) {
      return;
    }
    if (required.some((value) => !value)) {
      errors[`rule.${index}.required_fields`] = t(
        "Every required field needs a name. Type a name or remove the blank row.",
      );
      return;
    }
    const repeated = duplicateValue(required);
    if (repeated) {
      errors[`rule.${index}.required_fields`] = t(
        "Duplicate required field: {value}. Each field is required once.",
        { value: repeated },
      );
    }
  });

  if (draft.rules.length > 0 && draft.rules.every((rule) => rule.enabled === false)) {
    errors.rules = t("Keep at least one rule enabled. The inspection needs an active check to run.");
  }

  return errors;
}

function ListEditor({
  idPrefix,
  addLabel,
  label,
  help,
  values,
  error,
  disabled,
  showLabel = true,
  twoColumn = false,
  onChange,
  onAdd,
  onRemove,
}: {
  idPrefix: string;
  addLabel: string;
  label: string;
  help: string;
  values: string[];
  error?: string;
  disabled: boolean;
  showLabel?: boolean;
  twoColumn?: boolean;
  onChange: (index: number, value: string) => void;
  onAdd: () => void;
  onRemove: (index: number) => void;
}) {
  const { t } = useLanguage();
  return (
    <div style={fieldStackStyle}>
      {showLabel ? (
        <div className="heading-with-info">
          <p style={labelStyle}>{label}</p>
          <InfoTooltip label={label}>{help}</InfoTooltip>
        </div>
      ) : null}
      <div style={twoColumn ? twoColumnGridStyle : groupStackStyle}>
        {values.map((value, index) => (
          <div key={index} style={rowStyle}>
            <div style={growStyle}>
              <input
                id={`${idPrefix}-${index}`}
                type="text"
                value={value}
                onChange={(event) => onChange(index, event.target.value)}
                aria-label={`${label} ${index + 1}`}
                aria-invalid={error ? true : undefined}
                aria-describedby={error ? `${idPrefix}-error` : undefined}
                disabled={disabled}
                style={{
                  ...inputStyle(Boolean(error)),
                  ...(twoColumn
                    ? {
                        minHeight: tokens.control.compactHeight,
                        padding: `${tokens.space.x1} ${tokens.space.x3}`,
                      }
                    : null),
                }}
              />
            </div>
            <button
              type="button"
              className="button-secondary button-small"
              onClick={() => onRemove(index)}
              aria-label={t("Remove {label} {number}", { label, number: index + 1 })}
              disabled={disabled}
            >
              {t("Remove")}
            </button>
          </div>
        ))}
      </div>
      <div className="action-row">
        <button
          type="button"
          className="button-secondary button-small"
          onClick={onAdd}
          disabled={disabled}
        >
          {addLabel}
        </button>
        {!showLabel ? <InfoTooltip label={label}>{help}</InfoTooltip> : null}
      </div>
      {error ? (
        <p id={`${idPrefix}-error`} style={errorTextStyle} role="alert">
          <AlertIcon style={errorIconStyle} />
          {error}
        </p>
      ) : null}
    </div>
  );
}

export function ProfileEditorForm({ profiles, initialProfileId }: ProfileEditorFormProps) {
  const { locale, t } = useLanguage();
  const [selectedId, setSelectedId] = useState(initialProfileId ?? profiles[0]?.profile_id ?? "");
  const [draft, setDraft] = useState<ProfileDefinition | null>(null);
  const [saved, setSaved] = useState<ProfileDefinition | null>(null);
  const [loadState, setLoadState] = useState<LoadState>("loading");
  const [saveState, setSaveState] = useState<SaveState>("idle");
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [serverError, setServerError] = useState("");
  const [loadAttempt, setLoadAttempt] = useState(0);
  const [pendingSwitch, setPendingSwitch] = useState<PendingSwitch | null>(null);
  const [activeTab, setActiveTab] = useState<StudioTabId>("general");
  const [aliasRows, setAliasRows] = useState<AliasRow[]>([]);
  const [assistantSession, setAssistantSession] = useState<ProfileAiAssistantSession>(
    createProfileAiAssistantSession,
  );

  useEffect(() => {
    if (!selectedId) {
      return;
    }
    const controller = new AbortController();
    let mounted = true;
    setLoadState("loading");
    setServerError("");
    setFieldErrors({});
    setSaveState("idle");
    setAssistantSession(createProfileAiAssistantSession());
    getProfile(selectedId, controller.signal)
      .then((profile) => {
        if (mounted) {
          setDraft(cloneProfile(profile));
          setSaved(cloneProfile(profile));
          setLoadState("ready");
        }
      })
      .catch((error) => {
        if (mounted) {
          setLoadState("error");
          setServerError(
            error instanceof ApiError
              ? error.message
              : t("This profile could not be loaded. Check the mock backend and retry."),
          );
        }
      });
    return () => {
      mounted = false;
      controller.abort();
    };
  }, [selectedId, loadAttempt]);

  useEffect(() => {
    const incoming = draft?.item_aliases ?? {};
    if (JSON.stringify(aliasesFromRows(aliasRows)) !== JSON.stringify(incoming)) {
      setAliasRows(aliasRowsFrom(incoming));
    }
  }, [draft?.item_aliases]);

  const currentProfile = profiles.find((profile) => profile.profile_id === selectedId) ?? null;
  const dirty = Boolean(draft && saved && JSON.stringify(draft) !== JSON.stringify(saved));
  const busy = loadState !== "ready" || saveState === "saving";

  const updateDraft = (patch: Partial<ProfileDefinition>) => {
    setDraft((current) => (current ? { ...current, ...patch } : current));
    setSaveState("idle");
    setServerError("");
    setFieldErrors({});
  };

  const updateAssistantSession = (
    update:
      | Partial<ProfileAiAssistantSession>
      | ((current: ProfileAiAssistantSession) => ProfileAiAssistantSession),
  ) => {
    setAssistantSession((current) =>
      typeof update === "function" ? update(current) : { ...current, ...update },
    );
  };

  const updateList = (listKey: ListKey, index: number, value: string) => {
    if (!draft) {
      return;
    }
    const values = draft[listKey] ?? [];
    const next = values.map((item, itemIndex) => (itemIndex === index ? value : item));
    updateDraft({ [listKey]: next } as Partial<ProfileDefinition>);
  };

  const addToList = (listKey: ListKey) => {
    if (!draft) {
      return;
    }
    updateDraft({ [listKey]: [...(draft[listKey] ?? []), ""] } as Partial<ProfileDefinition>);
  };

  const removeFromList = (listKey: ListKey, index: number) => {
    if (!draft) {
      return;
    }
    updateDraft({
      [listKey]: (draft[listKey] ?? []).filter((_item, itemIndex) => itemIndex !== index),
    } as Partial<ProfileDefinition>);
  };

  const addPolicyExample = (example: string) => {
    if (!draft) {
      return;
    }
    const current = draft.ai_policies ?? [];
    if (current.includes(example)) {
      return;
    }
    updateDraft({ ai_policies: [...current, example] });
  };

  const updateAliasRows = (next: AliasRow[]) => {
    setAliasRows(next);
    updateDraft({ item_aliases: aliasesFromRows(next) });
  };

  const updateAliasRow = (index: number, patch: Partial<AliasRow>) => {
    updateAliasRows(
      aliasRows.map((row, rowIndex) => (rowIndex === index ? { ...row, ...patch } : row)),
    );
  };

  const addAliasRow = () => {
    updateAliasRows([...aliasRows, { canonical: "", aliases: "" }]);
  };

  const removeAliasRow = (index: number) => {
    updateAliasRows(aliasRows.filter((_row, rowIndex) => rowIndex !== index));
  };

  const updateRuleName = (ruleIndex: number, value: string) => {
    if (!draft) {
      return;
    }
    updateDraft({
      rules: draft.rules.map((rule, index) =>
        index === ruleIndex ? { ...rule, rule_name: value } : rule,
      ),
    });
  };

  const updateRuleEnabled = (ruleIndex: number, enabled: boolean) => {
    if (!draft) {
      return;
    }
    updateDraft({
      rules: draft.rules.map((rule, index) =>
        index === ruleIndex ? { ...rule, enabled } : rule,
      ),
    });
  };

  const updateRequiredField = (ruleIndex: number, fieldIndex: number, value: string) => {
    if (!draft) {
      return;
    }
    updateDraft({
      rules: draft.rules.map((rule, index) => {
        if (index !== ruleIndex) {
          return rule;
        }
        const required = requiredFieldsOf(rule) ?? [];
        return {
          ...rule,
          required_fields: required.map((item, itemIndex) => (itemIndex === fieldIndex ? value : item)),
        };
      }),
    });
  };

  const addRequiredField = (ruleIndex: number) => {
    if (!draft) {
      return;
    }
    updateDraft({
      rules: draft.rules.map((rule, index) => {
        if (index !== ruleIndex) {
          return rule;
        }
        return { ...rule, required_fields: [...(requiredFieldsOf(rule) ?? []), ""] };
      }),
    });
  };

  const removeRequiredField = (ruleIndex: number, fieldIndex: number) => {
    if (!draft) {
      return;
    }
    updateDraft({
      rules: draft.rules.map((rule, index) => {
        if (index !== ruleIndex) {
          return rule;
        }
        const required = requiredFieldsOf(rule) ?? [];
        return {
          ...rule,
          required_fields: required.filter((_item, itemIndex) => itemIndex !== fieldIndex),
        };
      }),
    });
  };

  const addRule = () => {
    if (!draft) {
      return;
    }
    updateDraft({ rules: [...draft.rules, { rule_name: "", enabled: true }] });
  };

  const removeRule = (ruleIndex: number) => {
    if (!draft) {
      return;
    }
    updateDraft({ rules: draft.rules.filter((_rule, index) => index !== ruleIndex) });
  };

  const requestSwitch = (profileId: string) => {
    if (profileId === selectedId) {
      return;
    }
    if (dirty) {
      const target = profiles.find((profile) => profile.profile_id === profileId);
      setPendingSwitch({ id: profileId, name: target?.name ?? profileId });
      return;
    }
    setPendingSwitch(null);
    setSelectedId(profileId);
  };

  const confirmSwitch = () => {
    if (!pendingSwitch) {
      return;
    }
    setSelectedId(pendingSwitch.id);
    setPendingSwitch(null);
  };

  const revert = () => {
    if (!saved) {
      return;
    }
    setDraft(cloneProfile(saved));
    setFieldErrors({});
    setServerError("");
    setSaveState("idle");
    setAssistantSession(createProfileAiAssistantSession());
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!draft) {
      return;
    }
    const normalized = normalizeProfile(draft);
    const errors = validateProfile(normalized, t);
    Object.assign(errors, validateAliasRows(aliasRows, t));
    setFieldErrors(errors);
    setServerError("");
    if (Object.keys(errors).length > 0) {
      setSaveState("idle");
      const firstKey = Object.keys(errors)[0];
      const targetTab = tabOfErrorKey(firstKey);
      if (targetTab !== activeTab) {
        setActiveTab(targetTab);
      }
      window.setTimeout(() => {
        window.requestAnimationFrame(() => {
          const panel = document.querySelector<HTMLElement>("[data-profile-panel]");
          const firstInvalid = panel?.querySelector<HTMLElement>("[aria-invalid='true']");
          firstInvalid?.focus();
        });
      }, 0);
      return;
    }
    setSaveState("saving");
    try {
      const updated = await updateProfile(normalized.profile_id, normalized);
      setDraft(cloneProfile(updated));
      setSaved(cloneProfile(updated));
      setSaveState("saved");
    } catch (error) {
      setSaveState("idle");
      setServerError(
        error instanceof ApiError
          ? error.message
          : t("This profile could not be saved. Check the mock backend and try again."),
      );
    }
  };

  if (!currentProfile) {
    return (
      <section className="card" aria-labelledby="profile-editor-title">
        <div className="card-body">
          <h2 className="section-title" id="profile-editor-title">
            {t("Profile editor")}
          </h2>
          <p className="section-note">
            {t("No sample profiles were loaded, so there is nothing to edit yet.")}
          </p>
        </div>
      </section>
    );
  }

  const ruleSettings = (rule: ProfileRule) =>
    Object.entries(rule)
      .filter(([key]) => key !== "rule_name" && key !== "required_fields" && key !== "enabled")
      .map(([key, value]) => `${localizeRuleName(key, locale)}: ${describeValue(value)}`)
      .join(" · ");

  const enabledRuleCount = draft ? draft.rules.filter((rule) => rule.enabled !== false).length : 0;

  const errorKeys = Object.keys(fieldErrors);
  const errorCounts: Record<StudioTabId, number> = {
    general: 0,
    rules: 0,
    integrations: 0,
    ai: 0,
    schema: 0,
  };
  errorKeys.forEach((key) => {
    errorCounts[tabOfErrorKey(key)] += 1;
  });
  const tabLabels: Record<StudioTabId, string> = {
    general: t("General & Fields"),
    rules: t("Rules & Focus"),
    integrations: t("Warnings & API"),
    ai: t("AI Rule Assistant"),
    schema: t("Schema & Status Guide"),
  };
  const studioTabs: SubMenuTab[] = studioTabOrder.map((id) => ({
    id,
    label: tabLabels[id],
    detail: errorCounts[id] > 0 ? t("{count} to fix", { count: errorCounts[id] }) : undefined,
  }));
  const activeErrorCount = errorCounts[activeTab];
  const otherErrorTab = studioTabOrder.find((tab) => tab !== activeTab && errorCounts[tab] > 0) ?? null;

  return (
    <div style={stackStyle} data-profile-state={loadState} data-save-state={saveState}>
      <section className="card" aria-labelledby="profile-editor-title">
        <div className="card-body card-body--compact">
          <div style={switcherStyle} data-profile-switcher>
            <fieldset style={{ margin: 0, padding: 0, border: 0, minWidth: 0, width: "100%" }} disabled={saveState === "saving"}>
              <legend className="sr-only">{t("Inspection profile")}</legend>
              <div style={switcherRowStyle}>
                {profiles.map((profile) => {
                  const selected = profile.profile_id === selectedId;
                  return (
                    <label key={profile.profile_id} style={selectionCardStyle(selected)}>
                      <input
                        type="radio"
                        name="profile-editor-choice"
                        value={profile.profile_id}
                        checked={selected}
                        onChange={() => requestSwitch(profile.profile_id)}
                        style={radioStyle}
                      />
                      <span style={pillNameStyle(selected)}>{localizeDefaultText(profile.name, locale)}</span>
                      <span className="meta-chip" style={{ whiteSpace: "nowrap" }}>
                        {localizeMode(profile.mode, locale)}
                      </span>
                    </label>
                  );
                })}
              </div>
            </fieldset>
            <div style={switcherMetaStyle}>
              <InfoTooltip label={t("Profile switcher")}>
                {t(
                  "Pick one of the three sample profiles to edit. This profile belongs to {department}. Its saved version loads before any change is made, and switching with unsaved edits asks first.",
                  { department: localizeDefaultText(currentProfile.department, locale) },
                )}
              </InfoTooltip>
              <span className="meta-chip identifier">{selectedId}</span>
              <span className="meta-chip">{localizeMode(currentProfile.mode, locale)}</span>
              <InfoTooltip label={t("Mode and ID")}>
                {t("Mode and ID stay locked")}
              </InfoTooltip>
              <span style={{ marginLeft: "auto" }}>
                {saveState === "saved" ? (
                  <span className="badge badge--success" role="status">
                    <CheckIcon />
                    {t("Profile saved")}
                  </span>
                ) : dirty ? (
                  <span className="meta-chip">{t("Unsaved changes")}</span>
                ) : (
                  <span className="meta-chip">{t("No changes yet")}</span>
                )}
              </span>
            </div>
          </div>

          {pendingSwitch ? (
            <div style={confirmStyle} role="group" aria-labelledby="switch-confirm-title">
              <div style={fieldStackStyle}>
                <p id="switch-confirm-title" style={groupTitleStyle}>
                  {t("Discard unsaved changes?")}
                </p>
                <p style={helpStyle}>
                  {t(
                    "Your edits to {current} are not saved. Switching to {target} reloads its saved version and discards them.",
                    {
                      current: localizeDefaultText(currentProfile.name, locale),
                      target: localizeDefaultText(pendingSwitch.name, locale),
                    },
                  )}
                </p>
              </div>
              <div className="action-row">
                <button
                  type="button"
                  className="button-secondary button-small"
                  onClick={() => setPendingSwitch(null)}
                >
                  {t("Keep editing")}
                </button>
                <button type="button" className="button-secondary button-small" onClick={confirmSwitch}>
                  {t("Discard and switch")}
                </button>
              </div>
            </div>
          ) : null}

          <div className="section-heading" style={{ marginTop: tokens.space.x4 }}>
            <div className="heading-with-info">
              <h2 className="section-title" id="profile-editor-title">
                {t("Edit profile")}
              </h2>
              <InfoTooltip label={t("Saving a profile")}>
                {t("Saving checks the profile with the mock backend before it replaces the stored file.")}
              </InfoTooltip>
            </div>
          </div>

          {loadState === "loading" ? (
            <div style={{ marginTop: tokens.space.x4 }}>
              <span className="sr-only" role="status">
                {t("Loading the profile")}
              </span>
              <div className="skeleton-stack" aria-hidden="true">
                <div className="skeleton skeleton-title" />
                <div className="skeleton skeleton-line" />
                <div className="skeleton skeleton-line skeleton-line--short" />
                <div className="skeleton skeleton-line" />
              </div>
            </div>
          ) : null}

          {loadState === "error" ? (
            <div className="state-panel" role="alert">
              <span className="state-icon state-icon--danger" aria-hidden="true">
                <AlertIcon style={{ width: tokens.size.iconMedium, height: tokens.size.iconMedium }} />
              </span>
              <h3 className="state-title">{t("This profile could not be loaded")}</h3>
              <p className="state-text">{serverError}</p>
              <div className="state-actions">
                <button
                  type="button"
                  className="button-secondary"
                  onClick={() => setLoadAttempt((value) => value + 1)}
                >
                  {t("Retry")}
                </button>
              </div>
            </div>
          ) : null}

          {loadState === "ready" && draft ? (
            <form
              onSubmit={handleSubmit}
              style={{ ...formStackStyle, marginTop: tokens.space.x4 }}
              noValidate
              data-profile-id={draft.profile_id}
              data-profile-state={loadState}
              data-save-state={saveState}
            >
              <SubMenuBar
                idPrefix="profiles-studio"
                ariaLabel={t("Profile studio sections")}
                tabs={studioTabs}
                active={activeTab}
                onChange={(id) => setActiveTab(id as StudioTabId)}
              />

              {errorKeys.length > 0 ? (
                <div style={bannerStyle} role="alert">
                  <AlertIcon style={bannerIconStyle} />
                  <p style={bannerTextStyle}>
                    {activeErrorCount > 0
                      ? errorKeys.length === 1
                        ? t(
                            "One field needs attention before this profile can be saved. Fix the highlighted field below.",
                          )
                        : t(
                            "{count} fields need attention before this profile can be saved. Fix the highlighted fields below.",
                            { count: errorKeys.length },
                          )
                      : t(
                          "{count} fields need attention on another section. Open {tab} to fix them.",
                          {
                            count: errorKeys.length,
                            tab: tabLabels[otherErrorTab ?? "general"],
                          },
                        )}
                  </p>
                </div>
              ) : null}

              {serverError && loadState === "ready" ? (
                <div style={bannerStyle} role="alert">
                  <AlertIcon style={bannerIconStyle} />
                  <p style={bannerTextStyle}>{serverError}</p>
                </div>
              ) : null}

              {activeTab === "general" ? (
                <div
                  id="profiles-studio-general-panel"
                  role="tabpanel"
                  aria-labelledby="profiles-studio-general-tab"
                  data-profile-panel
                  style={panelStackStyle}
                >
              <div style={metadataGridStyle}>
                <div style={fieldStackStyle}>
                  <label style={labelStyle} htmlFor="profile-name">
                    {t("Profile name")}
                  </label>
                  <input
                    id="profile-name"
                    type="text"
                    value={draft.name}
                    onChange={(event) => updateDraft({ name: event.target.value })}
                    aria-invalid={fieldErrors.name ? true : undefined}
                    aria-describedby={fieldErrors.name ? "profile-name-error" : undefined}
                    disabled={saveState === "saving"}
                    style={inputStyle(Boolean(fieldErrors.name))}
                  />
                  {fieldErrors.name ? (
                    <p id="profile-name-error" style={errorTextStyle} role="alert">
                      <AlertIcon style={errorIconStyle} />
                      {fieldErrors.name}
                    </p>
                  ) : null}
                </div>

                <div style={fieldStackStyle}>
                  <label style={labelStyle} htmlFor="profile-department">
                    {t("Department")}
                  </label>
                  <input
                    id="profile-department"
                    type="text"
                    value={draft.department}
                    onChange={(event) => updateDraft({ department: event.target.value })}
                    aria-invalid={fieldErrors.department ? true : undefined}
                    aria-describedby={fieldErrors.department ? "profile-department-error" : undefined}
                    disabled={saveState === "saving"}
                    style={inputStyle(Boolean(fieldErrors.department))}
                  />
                  {fieldErrors.department ? (
                    <p id="profile-department-error" style={errorTextStyle} role="alert">
                      <AlertIcon style={errorIconStyle} />
                      {fieldErrors.department}
                    </p>
                  ) : null}
                </div>

                <div style={fieldStackStyle}>
                  <label style={labelStyle} htmlFor="profile-action-label">
                    {t("Action label")}
                  </label>
                  <input
                    id="profile-action-label"
                    type="text"
                    value={draft.action_label}
                    onChange={(event) => updateDraft({ action_label: event.target.value })}
                    aria-invalid={fieldErrors.action_label ? true : undefined}
                    aria-describedby={fieldErrors.action_label ? "profile-action-label-error" : undefined}
                    disabled={saveState === "saving"}
                    style={inputStyle(Boolean(fieldErrors.action_label))}
                  />
                  {fieldErrors.action_label ? (
                    <p id="profile-action-label-error" style={errorTextStyle} role="alert">
                      <AlertIcon style={errorIconStyle} />
                      {fieldErrors.action_label}
                    </p>
                  ) : null}
                </div>
              </div>

              <div className="card-section" style={groupStackStyle}>
                <div className="heading-with-info">
                  <h3 style={groupTitleStyle}>{t("Input types")}</h3>
                  <InfoTooltip label={t("Input types")}>
                    {t("What each document provides to this inspection, in the form name:type.")}
                  </InfoTooltip>
                </div>
                <ListEditor
                  idPrefix="profile-input-type"
                  addLabel={t("Add input type")}
                  label={t("Input types")}
                  help={t("At least one input type is required.")}
                  values={draft.input_types}
                  error={fieldErrors.input_types}
                  disabled={saveState === "saving"}
                  showLabel={false}
                  twoColumn
                  onChange={(index, value) => updateList("input_types", index, value)}
                  onAdd={() => addToList("input_types")}
                  onRemove={(index) => removeFromList("input_types", index)}
                />
              </div>

              <div className="card-section" style={groupStackStyle}>
                <div className="heading-with-info">
                  <h3 style={groupTitleStyle}>{t("Fields")}</h3>
                  <InfoTooltip label={t("Fields")}>
                    {t("The values this profile extracts or compares. Each name appears once.")}
                  </InfoTooltip>
                </div>
                <ListEditor
                  idPrefix="profile-field"
                  addLabel={t("Add field")}
                  label={t("Fields")}
                  help={t("At least one field is required, and no two fields may share a name.")}
                  values={draft.fields}
                  error={fieldErrors.fields}
                  disabled={saveState === "saving"}
                  showLabel={false}
                  twoColumn
                  onChange={(index, value) => updateList("fields", index, value)}
                  onAdd={() => addToList("fields")}
                  onRemove={(index) => removeFromList("fields", index)}
                />
              </div>
                </div>
              ) : null}

              {activeTab === "rules" ? (
                <div
                  id="profiles-studio-rules-panel"
                  role="tabpanel"
                  aria-labelledby="profiles-studio-rules-tab"
                  data-profile-panel
                  style={panelStackStyle}
                >
              <div className="card-section" style={groupStackStyle}>
                <div style={rulesHeaderStyle}>
                  <div className="heading-with-info">
                    <h3 style={groupTitleStyle}>{t("Rules")}</h3>
                    <InfoTooltip label={t("Rules")}>
                      {t(
                        "Each rule is one check in the reviewer checklist. Required-field lists name the fields a document must contain. Scroll inside this list to reach all {count} rules.",
                        { count: draft.rules.length },
                      )}
                    </InfoTooltip>
                  </div>
                  <div className="chip-row">
                    {draft.rules.length > 3 ? (
                      <span className="meta-chip">{t("Scroll to read all")}</span>
                    ) : null}
                    <span className="meta-chip">
                      {t("{enabled} of {total} checks enabled", {
                        enabled: enabledRuleCount,
                        total: draft.rules.length,
                      })}
                    </span>
                  </div>
                </div>
                {fieldErrors.rules ? (
                  <p id="profile-rules-error" style={errorTextStyle} role="alert">
                    <AlertIcon style={errorIconStyle} />
                    {fieldErrors.rules}
                  </p>
                ) : null}
                {draft.rules.length === 0 ? (
                  <p className="caption">
                    {t("No rules yet. Add one if this profile needs a check.")}
                  </p>
                ) : null}
                <div style={rulesScrollStyle} data-rules-scroll>
                  {draft.rules.map((rule, ruleIndex) => {
                    const required = requiredFieldsOf(rule);
                    const settings = ruleSettings(rule);
                    const enabled = rule.enabled !== false;
                    return (
                      <div key={ruleIndex} style={ruleStyle}>
                        <div style={ruleHeadStyle}>
                          <label style={enabledLabelStyle} htmlFor={`profile-rule-${ruleIndex}-enabled`}>
                            <input
                              id={`profile-rule-${ruleIndex}-enabled`}
                              type="checkbox"
                              checked={enabled}
                              onChange={(event) => updateRuleEnabled(ruleIndex, event.target.checked)}
                              aria-label={t("Focus check enabled: {name}", {
                                name: rule.rule_name
                                  ? localizeRuleName(rule.rule_name, locale)
                                  : t("Rule {number} name", { number: ruleIndex + 1 }),
                              })}
                              aria-invalid={fieldErrors.rules ? true : undefined}
                              aria-describedby={fieldErrors.rules ? "profile-rules-error" : undefined}
                              disabled={saveState === "saving"}
                              style={checkboxStyle}
                            />
                            <span>{t("Focus check enabled")}</span>
                          </label>
                          <span className="badge badge--neutral">
                            {t(enabled ? "Enabled" : "Skipped")}
                          </span>
                        </div>
                        <div style={rowStyle}>
                          <div style={{ ...fieldStackStyle, ...growStyle }}>
                            <label style={labelStyle} htmlFor={`profile-rule-${ruleIndex}-name`}>
                              {t("Rule {number} name", { number: ruleIndex + 1 })}
                            </label>
                            <input
                              id={`profile-rule-${ruleIndex}-name`}
                              type="text"
                              value={rule.rule_name}
                              onChange={(event) => updateRuleName(ruleIndex, event.target.value)}
                              aria-invalid={fieldErrors[`rule.${ruleIndex}.rule_name`] ? true : undefined}
                              aria-describedby={
                                fieldErrors[`rule.${ruleIndex}.rule_name`]
                                  ? `profile-rule-${ruleIndex}-name-error`
                                  : undefined
                              }
                              disabled={saveState === "saving"}
                              style={inputStyle(Boolean(fieldErrors[`rule.${ruleIndex}.rule_name`]))}
                            />
                            {fieldErrors[`rule.${ruleIndex}.rule_name`] ? (
                              <p
                                id={`profile-rule-${ruleIndex}-name-error`}
                                style={errorTextStyle}
                                role="alert"
                              >
                                <AlertIcon style={errorIconStyle} />
                                {fieldErrors[`rule.${ruleIndex}.rule_name`]}
                              </p>
                            ) : null}
                          </div>
                          <button
                            type="button"
                            className="button-secondary button-small"
                            onClick={() => removeRule(ruleIndex)}
                            aria-label={t("Remove rule {number}", { number: ruleIndex + 1 })}
                            disabled={saveState === "saving"}
                          >
                            {t("Remove rule")}
                          </button>
                        </div>

                        {required ? (
                          <ListEditor
                            idPrefix={`profile-rule-${ruleIndex}-required`}
                            addLabel={t("Add required field")}
                            label={t("Required fields")}
                            help={t("A document missing any of these fields is checked as incomplete.")}
                            values={required}
                            error={fieldErrors[`rule.${ruleIndex}.required_fields`]}
                            disabled={saveState === "saving"}
                            onChange={(fieldIndex, value) =>
                              updateRequiredField(ruleIndex, fieldIndex, value)
                            }
                            onAdd={() => addRequiredField(ruleIndex)}
                            onRemove={(fieldIndex) => removeRequiredField(ruleIndex, fieldIndex)}
                          />
                        ) : null}

                        {settings ? (
                          <p className="caption">
                            {t("Read-only rule settings: {settings}", { settings })}
                          </p>
                        ) : null}
                      </div>
                    );
                  })}
                </div>
                <div className="action-row">
                  <button
                    type="button"
                    className="button-secondary button-small"
                    onClick={addRule}
                    disabled={saveState === "saving"}
                  >
                    {t("Add rule")}
                  </button>
                </div>
              </div>

              <div className="card-section" style={groupStackStyle}>
                <div style={rulesHeaderStyle}>
                  <div className="heading-with-info">
                    <h3 style={groupTitleStyle}>{t("AI natural-language policies")}</h3>
                    <InfoTooltip label={t("AI natural-language policies")}>
                      {t(
                        "Plain-language instructions the AI evaluates alongside the deterministic rules. Each policy is one sentence, in Thai or English.",
                      )}
                    </InfoTooltip>
                  </div>
                  <span className="meta-chip">
                    {t(
                      (draft.ai_policies ?? []).length === 1
                        ? "{count} AI policy"
                        : "{count} AI policies",
                      { count: (draft.ai_policies ?? []).length },
                    )}
                  </span>
                </div>
                <ListEditor
                  idPrefix="profile-ai-policy"
                  addLabel={t("Add AI policy")}
                  label={t("AI natural-language policies")}
                  help={t(
                    "0 or more policies. A blank or repeated policy is stopped before the profile is saved.",
                  )}
                  values={draft.ai_policies ?? []}
                  error={fieldErrors.ai_policies}
                  disabled={saveState === "saving"}
                  showLabel={false}
                  onChange={(index, value) => updateList("ai_policies", index, value)}
                  onAdd={() => addToList("ai_policies")}
                  onRemove={(index) => removeFromList("ai_policies", index)}
                />
                <div style={groupStackStyle}>
                  <div className="action-row">
                    {policyExamples.map((example) => (
                      <button
                        key={example}
                        type="button"
                        className="button-secondary button-small"
                        onClick={() => addPolicyExample(example)}
                        disabled={saveState === "saving"}
                      >
                        {t(example)}
                      </button>
                    ))}
                    <InfoTooltip label={t("Example policies")}>
                      {t("Quick insert an example policy, then edit it.")}
                    </InfoTooltip>
                  </div>
                </div>
              </div>

              <div className="card-section" style={groupStackStyle}>
                <div style={rulesHeaderStyle}>
                  <div className="heading-with-info">
                    <h3 style={groupTitleStyle}>{t("Item aliases")}</h3>
                    <InfoTooltip label={t("Item aliases")}>
                      {t(
                        "Canonical item names and the other names reviewers use for them. AI suggestions and manual aliases are saved with the profile.",
                      )}
                    </InfoTooltip>
                  </div>
                  <span className="meta-chip">
                    {t(aliasRows.length === 1 ? "{count} alias row" : "{count} alias rows", {
                      count: aliasRows.length,
                    })}
                  </span>
                </div>
                {fieldErrors.item_aliases ? (
                  <p id="profile-alias-error" style={errorTextStyle} role="alert">
                    <AlertIcon style={errorIconStyle} />
                    {fieldErrors.item_aliases}
                  </p>
                ) : null}
                <div style={aliasListStyle} data-alias-list>
                  {aliasRows.length === 0 ? (
                    <p className="caption">
                      {t("No item aliases yet. Add one when reviewers use a different name for an item.")}
                    </p>
                  ) : null}
                  {aliasRows.map((row, index) => (
                    <div key={index} style={rowStyle}>
                      <div style={{ ...fieldStackStyle, ...growStyle }}>
                        <label style={labelStyle} htmlFor={`profile-alias-${index}-canonical`}>
                          {t("Canonical item")}
                        </label>
                        <input
                          id={`profile-alias-${index}-canonical`}
                          type="text"
                          value={row.canonical}
                          onChange={(event) =>
                            updateAliasRow(index, { canonical: event.target.value })
                          }
                          aria-invalid={fieldErrors.item_aliases ? true : undefined}
                          aria-describedby={fieldErrors.item_aliases ? "profile-alias-error" : undefined}
                          disabled={saveState === "saving"}
                          style={inputStyle(Boolean(fieldErrors.item_aliases))}
                        />
                      </div>
                      <div style={{ ...fieldStackStyle, ...growStyle }}>
                        <label style={labelStyle} htmlFor={`profile-alias-${index}-values`}>
                          {t("Aliases (comma separated)")}
                        </label>
                        <input
                          id={`profile-alias-${index}-values`}
                          type="text"
                          value={row.aliases}
                          onChange={(event) => updateAliasRow(index, { aliases: event.target.value })}
                          disabled={saveState === "saving"}
                          style={inputStyle(false)}
                        />
                      </div>
                      <button
                        type="button"
                        className="button-secondary button-small"
                        onClick={() => removeAliasRow(index)}
                        aria-label={t("Remove alias {number}", { number: index + 1 })}
                        disabled={saveState === "saving"}
                      >
                        {t("Remove")}
                      </button>
                    </div>
                  ))}
                </div>
                <div className="action-row">
                  <button
                    type="button"
                    className="button-secondary button-small"
                    onClick={addAliasRow}
                    disabled={saveState === "saving"}
                  >
                    {t("Add alias")}
                  </button>
                </div>
              </div>
                </div>
              ) : null}

              {activeTab === "ai" ? (
                <div
                  id="profiles-studio-ai-panel"
                  role="tabpanel"
                  aria-labelledby="profiles-studio-ai-tab"
                  data-profile-panel
                  style={panelStackStyle}
                >
                  <ProfileAiAssistantTab
                    profile={draft}
                    disabled={saveState === "saving"}
                    onApply={updateDraft}
                    session={assistantSession}
                    onSessionChange={updateAssistantSession}
                  />
                </div>
              ) : null}

              {activeTab === "integrations" ? (
                <div
                  id="profiles-studio-integrations-panel"
                  role="tabpanel"
                  aria-labelledby="profiles-studio-integrations-tab"
                  data-profile-panel
                  style={panelStackStyle}
                >
              <div className="card-section" style={groupStackStyle}>
                <div className="heading-with-info">
                  <h3 style={groupTitleStyle}>{t("Warning conditions")}</h3>
                  <InfoTooltip label={t("Warning conditions")}>
                    {t("Situations the reviewer should see as a warning rather than a clean result.")}
                  </InfoTooltip>
                </div>
                <ListEditor
                  idPrefix="profile-warning"
                  addLabel={t("Add warning condition")}
                  label={t("Warning conditions")}
                  help={t("Each condition is one warning name, such as signature_unclear.")}
                  values={draft.warning_conditions}
                  error={fieldErrors.warning_conditions}
                  disabled={saveState === "saving"}
                  showLabel={false}
                  onChange={(index, value) => updateList("warning_conditions", index, value)}
                  onAdd={() => addToList("warning_conditions")}
                  onRemove={(index) => removeFromList("warning_conditions", index)}
                />
              </div>

              <div className="card-section" style={groupStackStyle}>
                <div className="heading-with-info">
                  <h3 style={groupTitleStyle}>{t("Integration endpoints")}</h3>
                  <InfoTooltip label={t("Integration endpoints")}>
                    {t(
                      "Optional service paths this workflow can call, shared with the downstream system that pulls confirmed records.",
                    )}
                  </InfoTooltip>
                </div>
                <ListEditor
                  idPrefix="profile-lookup-api"
                  addLabel={t("Add lookup endpoint")}
                  label={t("Lookup API endpoints")}
                  help={t(
                    "0 or more templates, such as /api/mock-etl/purchase-orders/{purchase_order_number}.",
                  )}
                  values={draft.lookup_api}
                  error={fieldErrors.lookup_api}
                  disabled={saveState === "saving"}
                  onChange={(index, value) => updateList("lookup_api", index, value)}
                  onAdd={() => addToList("lookup_api")}
                  onRemove={(index) => removeFromList("lookup_api", index)}
                />
                <div style={fieldStackStyle}>
                  <div className="heading-with-info">
                    <label style={labelStyle} htmlFor="profile-export-endpoint">
                      {t("Confirmed export endpoint")}
                    </label>
                    <InfoTooltip label={t("Confirmed export endpoint")}>
                      {t(
                        "Optional. The downstream system pulls confirmed records from GET /api/exports/confirmed.json; leave this blank when the workflow stands alone.",
                      )}
                    </InfoTooltip>
                  </div>
                  <input
                    id="profile-export-endpoint"
                    type="text"
                    value={draft.export_endpoint ?? ""}
                    onChange={(event) => updateDraft({ export_endpoint: event.target.value })}
                    disabled={saveState === "saving"}
                    style={inputStyle(false)}
                  />
                </div>
              </div>
                </div>
              ) : null}

              {activeTab === "schema" ? (
                <div
                  id="profiles-studio-schema-panel"
                  role="tabpanel"
                  aria-labelledby="profiles-studio-schema-tab"
                  data-profile-panel
                  style={panelStackStyle}
                >
              <div style={groupStackStyle}>
                <div className="heading-with-info">
                  <h3 style={groupTitleStyle}>{t("Read-only schema preview")}</h3>
                  <InfoTooltip label={t("Read-only schema preview")}>
                    {t("The profile exactly as the mock backend stores it. This preview is read-only.")}
                  </InfoTooltip>
                  <span className="meta-chip">{t("Scroll to read all")}</span>
                </div>
                <pre style={preStyle} data-schema-preview>
                  {JSON.stringify(draft, null, 2)}
                </pre>
              </div>

              <div className="card-section" style={groupStackStyle}>
                <div className="heading-with-info">
                  <h3 style={groupTitleStyle}>{t("Available profiles")}</h3>
                  <InfoTooltip label={t("Available profiles")}>
                    {t("{count} sample profiles loaded from the mock backend", { count: profiles.length })}
                  </InfoTooltip>
                </div>
                <div style={summaryGridStyle}>
                  {profiles.map((profile) => (
                    <div key={profile.profile_id} style={summaryItemStyle}>
                      <p style={summaryNameStyle}>{localizeDefaultText(profile.name, locale)}</p>
                      <p style={helpStyle}>{localizeDefaultText(profile.department, locale)}</p>
                      <p style={helpStyle}>
                        {localizeMode(profile.mode, locale)} · {t("{count} fields", { count: profile.fields.length })} ·{" "}
                        {t("{count} warnings", { count: profile.warning_conditions.length })}
                      </p>
                    </div>
                  ))}
                </div>
              </div>

              <div className="card-section" style={groupStackStyle}>
                <div className="heading-with-info">
                  <h3 style={groupTitleStyle}>{t("Status key")}</h3>
                  <InfoTooltip label={t("Status key")}>
                    {t(
                      "Every inspection status pairs a hue with an icon and a word. Source chips stay neutral so they cannot be mistaken for a result.",
                    )}
                  </InfoTooltip>
                </div>
                <div className="status-key">
                  {statusKey.map((status) => (
                    <StatusBadge status={status} key={status} />
                  ))}
                </div>
              </div>
                </div>
              ) : null}

              <div className="action-row" style={saveBarStyle} data-save-bar>
                <button type="submit" className="button-primary" disabled={saveState === "saving"}>
                  {saveState === "saving" ? t("Saving profile") : t("Save profile")}
                </button>
                <button
                  type="button"
                  className="button-secondary"
                  onClick={revert}
                  disabled={saveState === "saving" || !dirty}
                >
                  {t("Revert to saved")}
                </button>
                <InfoTooltip label={t("Save and revert")}>
                  {saveState === "saved"
                    ? t("The stored profile now matches this form.")
                    : dirty
                      ? t("Unsaved changes stay here until you save or revert.")
                      : t("This form matches the stored profile.")}
                </InfoTooltip>
              </div>
            </form>
          ) : null}
        </div>
      </section>
    </div>
  );
}
