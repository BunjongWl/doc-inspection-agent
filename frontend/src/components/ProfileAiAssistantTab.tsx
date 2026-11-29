"use client";

import { useRef, useState, type CSSProperties } from "react";

import { InfoTooltip } from "@/components/InfoTooltip";
import {
  describeValue,
  fetchProfileCorrections,
  synthesizeProfileDraft,
  type ProfileCorrections,
  type ProfileDefinition,
  type ProfileSuggestion,
  type ProfileSuggestionKind,
} from "@/lib/api";
import {
  localizeBackendText,
  localizeFieldPath,
  localizeRuleName,
  useLanguage,
  type Locale,
} from "@/lib/i18n";
import { tokens } from "@/styles/tokens";

type ProfileAiAssistantTabProps = {
  profile: ProfileDefinition;
  disabled: boolean;
  onApply: (patch: Partial<ProfileDefinition>) => void;
  session: ProfileAiAssistantSession;
  onSessionChange: (
    update: Partial<ProfileAiAssistantSession> | ((current: ProfileAiAssistantSession) => ProfileAiAssistantSession),
  ) => void;
};

export type ProfileAiAssistantSession = {
  prompt: string;
  promptError: string | null;
  synthesisSummary: string | null;
  changes: Array<{ field: string; before: unknown; after: unknown }>;
  corrections: ProfileCorrections | null;
  appliedIds: string[];
};

export function createProfileAiAssistantSession(): ProfileAiAssistantSession {
  return {
    prompt: "",
    promptError: null,
    synthesisSummary: null,
    changes: [],
    corrections: null,
    appliedIds: [],
  };
}

const samplePrompts = [
  "Travel toll and fuel receipts must be rejected when they are dated on a weekend, and no claim may exceed a 2,000 THB cap.",
  "Strict three-document billing: require signed tax invoices and purchase order totals that match the invoice before approval.",
];

const suggestionKindLabels: Record<ProfileSuggestionKind, string> = {
  item_alias: "Item alias",
  ai_policy: "AI policy",
  warning_condition: "Warning condition",
};

const changeFieldLabels: Record<string, string> = {
  name: "Profile name",
  department: "Department",
  action_label: "Action label",
  input_types: "Input types",
  fields: "Fields",
  lookup_api: "Lookup API endpoints",
  export_endpoint: "Confirmed export endpoint",
  rules: "Rules",
  warning_conditions: "Warning conditions",
  ai_policies: "AI natural-language policies",
  item_aliases: "Item aliases",
};

function changeFieldLabel(field: string, t: (text: string) => string, locale: Locale) {
  const label = changeFieldLabels[field];
  return label ? t(label) : localizeRuleName(field, locale);
}

function displayChangeValue(value: unknown, locale: Locale) {
  return describeValue(value)
    .split(", ")
    .map((part) => localizeBackendText(part, locale))
    .join(", ");
}

const styles = {
  stack: {
    display: "flex",
    flexDirection: "column" as const,
    gap: tokens.space.x4,
    minWidth: 0,
  },
  section: {
    display: "flex",
    flexDirection: "column" as const,
    gap: tokens.space.x3,
    padding: tokens.space.x4,
    border: `1px solid ${tokens.color.border}`,
    borderRadius: tokens.radius.card,
    background: tokens.color.surface,
    minWidth: 0,
  },
  head: {
    display: "flex",
    flexWrap: "wrap" as const,
    alignItems: "flex-start",
    justifyContent: "space-between",
    gap: tokens.space.x2,
    minWidth: 0,
  },
  headGroup: {
    display: "flex",
    flexDirection: "column" as const,
    gap: tokens.space.x1,
    minWidth: 0,
  },
  title: {
    margin: 0,
    fontSize: tokens.type.body.size,
    fontWeight: 600,
    lineHeight: tokens.type.sectionTitle.lineHeight,
    color: tokens.color.ink,
  },
  help: {
    margin: 0,
    fontSize: tokens.type.caption.size,
    fontWeight: tokens.type.caption.weight,
    lineHeight: tokens.type.caption.lineHeight,
    color: tokens.color.inkSecondary,
    overflowWrap: "anywhere" as const,
  },
  field: {
    display: "flex",
    flexDirection: "column" as const,
    gap: tokens.space.x1,
    minWidth: 0,
  },
  label: {
    fontSize: tokens.type.caption.size,
    fontWeight: 600,
    lineHeight: tokens.type.caption.lineHeight,
    color: tokens.color.ink,
  },
  textarea: {
    width: "100%",
    minHeight: "56px",
    maxHeight: "240px",
    padding: tokens.space.x3,
    border: `1px solid ${tokens.color.border}`,
    borderRadius: tokens.radius.control,
    background: tokens.color.surface,
    color: tokens.color.ink,
    fontSize: tokens.type.body.size,
    fontWeight: tokens.type.body.weight,
    lineHeight: tokens.type.body.lineHeight,
    fontFamily: "inherit",
    resize: "vertical" as const,
  },
  error: {
    display: "flex",
    alignItems: "flex-start",
    gap: tokens.space.x1,
    margin: 0,
    overflowWrap: "anywhere" as const,
    fontSize: tokens.type.caption.size,
    fontWeight: tokens.type.caption.weight,
    lineHeight: tokens.type.caption.lineHeight,
    color: tokens.color.status.danger.foreground,
  },
  actionRow: {
    display: "flex",
    flexWrap: "wrap" as const,
    alignItems: "center",
    gap: tokens.space.x2,
    minWidth: 0,
  },
  status: {
    margin: 0,
    overflowWrap: "anywhere" as const,
    fontSize: tokens.type.caption.size,
    fontWeight: tokens.type.caption.weight,
    lineHeight: tokens.type.caption.lineHeight,
    color: tokens.color.inkSecondary,
  },
  result: {
    display: "flex",
    flexDirection: "column" as const,
    gap: tokens.space.x2,
    paddingTop: tokens.space.x3,
    borderTop: `1px solid ${tokens.color.border}`,
    minWidth: 0,
  },
  changeList: {
    display: "flex",
    flexDirection: "column" as const,
    gap: tokens.space.x2,
    maxHeight: "240px",
    margin: 0,
    padding: 0,
    overflowY: "auto" as const,
    listStyle: "none",
    minWidth: 0,
  },
  changeItem: {
    display: "flex",
    flexDirection: "column" as const,
    gap: tokens.space.x1,
    paddingBottom: tokens.space.x2,
    borderBottom: `1px solid ${tokens.color.border}`,
    minWidth: 0,
  },
  changeValue: {
    margin: 0,
    overflowWrap: "anywhere" as const,
    fontSize: tokens.type.caption.size,
    fontWeight: tokens.type.caption.weight,
    lineHeight: tokens.type.caption.lineHeight,
    color: tokens.color.inkSecondary,
  },
  suggestionList: {
    display: "flex",
    flexDirection: "column" as const,
    gap: tokens.space.x2,
    maxHeight: tokens.space.x8,
    margin: 0,
    padding: 0,
    overflowY: "auto" as const,
    listStyle: "none",
    minWidth: 0,
  },
  suggestion: {
    display: "flex",
    flexDirection: "column" as const,
    gap: tokens.space.x1,
    padding: tokens.space.x3,
    border: `1px solid ${tokens.color.border}`,
    borderRadius: tokens.radius.control,
    background: tokens.color.surface,
    minWidth: 0,
  },
  suggestionHead: {
    display: "flex",
    flexWrap: "wrap" as const,
    alignItems: "center",
    justifyContent: "space-between",
    gap: tokens.space.x2,
    minWidth: 0,
  },
  suggestionTitle: {
    margin: 0,
    overflowWrap: "anywhere" as const,
    fontSize: tokens.type.body.size,
    fontWeight: 600,
    lineHeight: tokens.type.caption.lineHeight,
    color: tokens.color.ink,
  },
} satisfies Record<string, CSSProperties>;

function suggestionPatch(
  suggestion: ProfileSuggestion,
  profile: ProfileDefinition,
): Partial<ProfileDefinition> {
  if (suggestion.kind === "item_alias" && suggestion.canonical_item && suggestion.alias_value) {
    const aliases = profile.item_aliases ?? {};
    const existing = aliases[suggestion.canonical_item] ?? [];
    const merged = existing.includes(suggestion.alias_value)
      ? existing
      : [...existing, suggestion.alias_value];
    return { item_aliases: { ...aliases, [suggestion.canonical_item]: merged } };
  }
  if (suggestion.kind === "ai_policy" && suggestion.policy_text) {
    const policies = profile.ai_policies ?? [];
    return {
      ai_policies: policies.includes(suggestion.policy_text)
        ? policies
        : [...policies, suggestion.policy_text],
    };
  }
  if (suggestion.kind === "warning_condition" && suggestion.warning_text) {
    const warnings = profile.warning_conditions ?? [];
    return {
      warning_conditions: warnings.includes(suggestion.warning_text)
        ? warnings
        : [...warnings, suggestion.warning_text],
    };
  }
  return {};
}

export function ProfileAiAssistantTab({
  profile,
  disabled,
  onApply,
  session,
  onSessionChange,
}: ProfileAiAssistantTabProps) {
  const { locale, t } = useLanguage();
  const promptRef = useRef<HTMLTextAreaElement | null>(null);
  const [generating, setGenerating] = useState(false);
  const [generateError, setGenerateError] = useState<string | null>(null);
  const [learning, setLearning] = useState(false);
  const [learnError, setLearnError] = useState<string | null>(null);

  const { prompt, promptError, synthesisSummary, changes, corrections, appliedIds } = session;
  const patch = (update: Partial<ProfileAiAssistantSession>) => onSessionChange(update);

  const busy = disabled || generating || learning;

  const generateDraft = async () => {
    const text = prompt.trim();
    if (text.length === 0) {
      patch({ promptError: t("Enter a profile instruction before generating a draft.") });
      setGenerateError(null);
      promptRef.current?.focus();
      return;
    }
    patch({ promptError: null, synthesisSummary: null, changes: [] });
    setGenerateError(null);
    setGenerating(true);
    try {
      const result = await synthesizeProfileDraft(profile.profile_id, text, locale);
      onApply(result.draft_profile);
      patch({ changes: result.applied_changes, synthesisSummary: result.synthesis_summary });
    } catch (error: unknown) {
      setGenerateError(
        error instanceof Error && error.message.trim().length > 0
          ? error.message
          : t("The draft could not be generated. Check the mock backend and try again."),
      );
    } finally {
      setGenerating(false);
    }
  };

  const analyzeCorrections = async () => {
    setLearnError(null);
    setLearning(true);
    try {
      const result = await fetchProfileCorrections(profile.profile_id, locale);
      patch({ corrections: result, appliedIds: [] });
    } catch (error: unknown) {
      setLearnError(
        error instanceof Error && error.message.trim().length > 0
          ? error.message
          : t("The corrections could not be analyzed. Check the mock backend and try again."),
      );
    } finally {
      setLearning(false);
    }
  };

  const applySuggestion = (suggestion: ProfileSuggestion) => {
    onApply(suggestionPatch(suggestion, profile));
    onSessionChange((current) => ({
      ...current,
      appliedIds: current.appliedIds.includes(suggestion.suggestion_id)
        ? current.appliedIds
        : [...current.appliedIds, suggestion.suggestion_id],
    }));
  };

  const patterns = corrections?.edit_patterns ?? [];
  const suggestions = corrections?.suggestions ?? [];

  return (
    <div style={styles.stack}>
      <section style={styles.section} aria-labelledby="profile-ai-generator-title">
        <div style={styles.head}>
          <div style={styles.headGroup}>
            <div className="heading-with-info">
              <h3 style={styles.title} id="profile-ai-generator-title">
                {t("Prompt-to-Profile Generator")}
              </h3>
              <InfoTooltip label={t("Prompt-to-Profile Generator")}>
                {t(
                  "Describe the rule in plain language. The AI drafts profile policies and warning conditions; you inspect every tab before Save profile is pressed.",
                )}
              </InfoTooltip>
            </div>
          </div>
        </div>
        <div style={styles.field}>
          <label style={styles.label} htmlFor="profile-ai-prompt">
            {t("Profile instruction")}
          </label>
          <textarea
            id="profile-ai-prompt"
            ref={promptRef}
            value={prompt}
            rows={2}
            placeholder={t("Describe the policy this profile should enforce.")}
            disabled={busy}
            style={{
              ...styles.textarea,
              borderColor: promptError
                ? tokens.color.status.danger.foreground
                : tokens.color.border,
            }}
            aria-invalid={promptError ? true : undefined}
            aria-describedby={promptError ? "profile-ai-prompt-error" : undefined}
            onChange={(event) => {
              patch({ prompt: event.target.value, promptError: null });
            }}
          />
          {promptError ? (
            <p id="profile-ai-prompt-error" style={styles.error} role="alert">
              {promptError}
            </p>
          ) : null}
        </div>
        <div style={styles.actionRow}>
          {samplePrompts.map((sample) => (
            <button
              key={sample}
              type="button"
              className="button-secondary button-small"
              disabled={busy}
              onClick={() => {
                patch({ prompt: t(sample), promptError: null });
              }}
            >
              {t(sample)}
            </button>
          ))}
        </div>
        <div style={styles.actionRow}>
          <button
            type="button"
            className="button-secondary"
            disabled={busy}
            onClick={() => void generateDraft()}
            data-profile-ai-generate
          >
            {generating ? t("Generating the draft…") : t("Generate draft with AI")}
          </button>
          {generating ? (
            <p style={styles.status} role="status" aria-live="polite">
              {t("Reading the instruction and drafting the profile…")}
            </p>
          ) : null}
        </div>
        {generateError ? (
          <div style={styles.actionRow} role="alert">
            <p style={styles.error}>{generateError}</p>
            <button
              type="button"
              className="button-secondary button-small"
              disabled={busy}
              onClick={() => void generateDraft()}
            >
              {t("Retry")}
            </button>
          </div>
        ) : null}
        {synthesisSummary ? (
          <div style={styles.result} data-profile-ai-changes>
            <p style={styles.status} role="status" aria-live="polite">
              {localizeBackendText(synthesisSummary, locale)}
            </p>
            <p style={styles.label}>{t("Applied changes")}</p>
            {changes.length > 0 ? (
              <ul style={styles.changeList}>
                {changes.map((change) => (
                  <li style={styles.changeItem} key={change.field}>
                    <p style={styles.suggestionTitle}>{changeFieldLabel(change.field, t, locale)}</p>
                    <p style={styles.changeValue}>
                      {t("Before: {value}", { value: displayChangeValue(change.before, locale) })}
                    </p>
                    <p style={styles.changeValue}>
                      {t("After: {value}", { value: displayChangeValue(change.after, locale) })}
                    </p>
                  </li>
                ))}
              </ul>
            ) : (
              <p style={styles.help}>{t("No fields changed for this instruction.")}</p>
            )}
          </div>
        ) : null}
      </section>

      <section style={styles.section} aria-labelledby="profile-ai-learning-title">
        <div style={styles.head}>
          <div style={styles.headGroup}>
            <div className="heading-with-info">
              <h3 style={styles.title} id="profile-ai-learning-title">
                {t("Learn from Past Corrections")}
              </h3>
              <InfoTooltip label={t("Learn from Past Corrections")}>
                {t(
                  "Reads the field edits reviewers already made and suggests profile updates. A suggestion changes the draft only after you apply it.",
                )}
              </InfoTooltip>
            </div>
          </div>
        </div>
        <div style={styles.actionRow}>
          <button
            type="button"
            className="button-secondary"
            disabled={busy}
            onClick={() => void analyzeCorrections()}
            data-profile-ai-learn
          >
            {learning ? t("Analyzing corrections…") : t("Analyze audit corrections")}
          </button>
          {learning ? (
            <p style={styles.status} role="status" aria-live="polite">
              {t("Reading past field edits…")}
            </p>
          ) : null}
        </div>
        {learnError ? (
          <div style={styles.actionRow} role="alert">
            <p style={styles.error}>{learnError}</p>
            <button
              type="button"
              className="button-secondary button-small"
              disabled={busy}
              onClick={() => void analyzeCorrections()}
            >
              {t("Retry")}
            </button>
          </div>
        ) : null}
        {corrections ? (
          <div style={styles.result} data-profile-ai-learning>
            <p style={styles.status} role="status" aria-live="polite">
              {localizeBackendText(corrections.summary, locale)}
            </p>
            <div style={styles.head}>
              <p style={styles.label}>{t("Field edit patterns")}</p>
              <span className="badge badge--neutral">
                {t(
                  patterns.length === 1 ? "{count} pattern" : "{count} patterns",
                  { count: patterns.length },
                )}
              </span>
            </div>
            {patterns.length > 0 ? (
              <ul style={styles.suggestionList} aria-label={t("Field edit patterns")}>
                {patterns.map((pattern, index) => (
                  <li style={styles.suggestion} key={`${pattern.field}-${index}`}>
                    <div style={styles.suggestionHead}>
                      <p style={styles.suggestionTitle}>{localizeFieldPath(pattern.field, locale)}</p>
                      <span className="badge badge--neutral">
                        {t("{count} edits", { count: pattern.count })}
                      </span>
                    </div>
                    <p style={styles.changeValue}>
                      {t("From {value}", { value: describeValue(pattern.original_value) })}
                    </p>
                    <p style={styles.changeValue}>
                      {t("To {value}", { value: describeValue(pattern.edited_value) })}
                    </p>
                  </li>
                ))}
              </ul>
            ) : (
              <p style={styles.help}>
                {t("No field-edit history yet. Reviewers' future corrections appear here.")}
              </p>
            )}
            <p style={styles.label}>{t("Suggestions")}</p>
            {suggestions.length > 0 ? (
              <ul style={styles.suggestionList} aria-label={t("Suggestions")}>
                {suggestions.map((suggestion) => (
                  <li style={styles.suggestion} key={suggestion.suggestion_id}>
                    <div style={styles.suggestionHead}>
                      <p style={styles.suggestionTitle}>{localizeBackendText(suggestion.title, locale)}</p>
                      <span className="badge badge--neutral">
                        {t(suggestionKindLabels[suggestion.kind])}
                      </span>
                    </div>
                    <p style={styles.changeValue}>{localizeBackendText(suggestion.reason, locale)}</p>
                    <div style={styles.actionRow}>
                      {appliedIds.includes(suggestion.suggestion_id) ? (
                        <span className="badge badge--success">{t("Applied")}</span>
                      ) : (
                        <button
                          type="button"
                          className="button-secondary button-small"
                          disabled={busy}
                          onClick={() => applySuggestion(suggestion)}
                          data-profile-ai-apply={suggestion.suggestion_id}
                        >
                          {t("Apply to draft")}
                        </button>
                      )}
                    </div>
                  </li>
                ))}
              </ul>
            ) : (
              <p style={styles.help}>
                {t("No suggestions yet. More reviewer corrections will produce suggestions.")}
              </p>
            )}
          </div>
        ) : (
          <p style={styles.help}>
            {t(
              "Run the analysis to see recurring corrections and suggested aliases, policies, or warning conditions.",
            )}
          </p>
        )}
      </section>
    </div>
  );
}
