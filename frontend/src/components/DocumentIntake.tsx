"use client";

import { useEffect, useRef, useState, type CSSProperties, type FormEvent } from "react";

import { InfoTooltip } from "@/components/InfoTooltip";
import {
  inspectImageToRecord,
  inspectImageVsApi,
  inspectImageVsImage,
  type InspectionMode,
  type InspectionResult,
  type ProfileDefinition,
} from "@/lib/api";
import {
  createDemoPdf,
  createDemoPng,
  describeByteLength,
  DocumentFileError,
  readDocumentBlob,
  readDocumentFile,
  toDataUrl,
  type DocumentPayload,
} from "@/lib/png";
import { useLanguage } from "@/lib/i18n";
import { tokens } from "@/styles/tokens";

type Slot = "single" | "billing_note" | "invoice" | "purchase_order";

type CameraState = "idle" | "starting" | "live";

type DocumentIntakeProps = {
  profile: ProfileDefinition | null;
  onInspection: (result: InspectionResult) => void;
};

type FixtureOption = {
  value: string;
  label: string;
};

const fixtureOptions: Record<InspectionMode, FixtureOption[]> = {
  IMAGE_TO_RECORD: [],
  IMAGE_VS_IMAGE: [
    { value: "synthetic_set_1", label: "3-doc billing set 1 (clean tax invoice and signed PO)" },
    { value: "synthetic_set_2", label: "3-doc billing set 2 (non-tax invoice, discount lines)" },
    { value: "synthetic_set_3", label: "3-doc billing set 3 (unsigned PO and missing tax header)" },
    { value: "freight_note_mismatch", label: "3-doc billing: +450 freight charge in note vs PO" },
    { value: "backdated_invoice", label: "3-doc billing: invoice dated before PO approval" },
    { value: "matching", label: "Matching invoice and purchase order" },
    { value: "mismatch", label: "Quantity and total mismatch" },
    { value: "ambiguous", label: "Ambiguous item rows" },
    { value: "unreadable", label: "Unreadable scan" },
    { value: "multi_extra", label: "Extra item row on the invoice" },
    { value: "duplicate", label: "Duplicate item code" },
  ],
  IMAGE_VS_API: [
    { value: "matching", label: "Return form matches the contract" },
    { value: "quantity_mismatch", label: "Returned quantity differs" },
    { value: "missing_contract", label: "Contract number missing on the form" },
  ],
};

const styles = {
  body: {
    display: "flex",
    flexDirection: "column" as const,
    gap: tokens.space.x4,
    marginTop: tokens.space.x4,
    minWidth: 0,
  },
  fieldGrid: {
    display: "grid",
    gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))",
    gap: tokens.space.x4,
    alignItems: "start",
    minWidth: 0,
  },
  field: {
    display: "flex",
    flexDirection: "column" as const,
    gap: tokens.space.x2,
    minWidth: 0,
  },
  label: {
    fontSize: tokens.type.caption.size,
    fontWeight: tokens.type.caption.weight,
    lineHeight: tokens.type.caption.lineHeight,
    color: tokens.color.ink,
  },
  help: {
    margin: 0,
    fontSize: tokens.type.caption.size,
    fontWeight: tokens.type.caption.weight,
    lineHeight: tokens.type.caption.lineHeight,
    color: tokens.color.inkSecondary,
  },
  input: {
    width: "100%",
    maxWidth: "420px",
    minHeight: tokens.control.height,
    padding: `${tokens.space.x2} ${tokens.space.x3}`,
    border: `1px solid ${tokens.color.border}`,
    borderRadius: tokens.radius.control,
    background: tokens.color.surface,
    color: tokens.color.ink,
    fontSize: tokens.type.body.size,
    fontWeight: tokens.type.body.weight,
    lineHeight: tokens.type.body.lineHeight,
    fontFamily: "inherit",
  },
  fieldError: {
    display: "flex",
    alignItems: "flex-start",
    gap: tokens.space.x1,
    margin: 0,
    fontSize: tokens.type.caption.size,
    fontWeight: tokens.type.caption.weight,
    lineHeight: tokens.type.caption.lineHeight,
    color: tokens.color.status.danger.foreground,
  },
  fieldErrorIcon: {
    flex: "none",
    display: "inline-flex",
    width: tokens.size.iconSmall,
    height: tokens.size.iconSmall,
    marginTop: tokens.space.x1,
  },
  preview: {
    display: "flex",
    flexDirection: "column" as const,
    gap: tokens.space.x1,
    padding: tokens.space.x2,
    border: `1px solid ${tokens.color.border}`,
    borderRadius: tokens.radius.control,
    background: tokens.color.strip,
    minWidth: 0,
  },
  previewImage: {
    display: "block",
    width: "100%",
    maxHeight: "160px",
    objectFit: "contain" as const,
    borderRadius: tokens.radius.control,
    background: tokens.color.surface,
  },
  previewStrip: {
    display: "flex",
    alignItems: "center",
    gap: tokens.space.x2,
    padding: tokens.space.x2,
    border: `1px solid ${tokens.color.border}`,
    borderRadius: tokens.radius.control,
    background: tokens.color.surface,
    minWidth: 0,
  },
  previewStripIcon: {
    flex: "none",
    display: "inline-flex",
    width: tokens.size.iconMedium,
    height: tokens.size.iconMedium,
    color: tokens.color.inkSecondary,
  },
  previewStripName: {
    margin: 0,
    minWidth: 0,
    flex: "1 1 auto",
    overflowWrap: "anywhere" as const,
    fontSize: tokens.type.caption.size,
    fontWeight: tokens.type.caption.weight,
    lineHeight: tokens.type.caption.lineHeight,
    color: tokens.color.ink,
  },
  previewMeta: {
    margin: 0,
    overflowWrap: "anywhere" as const,
    fontSize: tokens.type.caption.size,
    fontWeight: tokens.type.caption.weight,
    lineHeight: tokens.type.caption.lineHeight,
    color: tokens.color.inkSecondary,
  },
  previewEmpty: {
    display: "flex",
    minHeight: tokens.control.height,
    alignItems: "center",
    padding: `${tokens.space.x2} ${tokens.space.x3}`,
    border: `1px dashed ${tokens.color.border}`,
    borderRadius: tokens.radius.control,
    fontSize: tokens.type.caption.size,
    fontWeight: tokens.type.caption.weight,
    lineHeight: tokens.type.caption.lineHeight,
    color: tokens.color.inkSecondary,
  },
  cameraBox: {
    display: "flex",
    alignItems: "center",
    justifyContent: "center",
    padding: tokens.space.x2,
    border: `1px solid ${tokens.color.border}`,
    borderRadius: tokens.radius.control,
    background: tokens.color.strip,
    minHeight: "120px",
  },
  video: {
    display: "block",
    width: "100%",
    maxHeight: "200px",
    borderRadius: tokens.radius.control,
    background: tokens.color.ink,
  },
  cameraPlaceholder: {
    margin: 0,
    padding: tokens.space.x3,
    textAlign: "center" as const,
    fontSize: tokens.type.caption.size,
    fontWeight: tokens.type.caption.weight,
    lineHeight: tokens.type.caption.lineHeight,
    color: tokens.color.inkSecondary,
  },
  cameraNotice: {
    display: "flex",
    alignItems: "flex-start",
    gap: tokens.space.x1,
    margin: 0,
    fontSize: tokens.type.caption.size,
    fontWeight: tokens.type.caption.weight,
    lineHeight: tokens.type.caption.lineHeight,
    color: tokens.color.status.warning.foreground,
  },
  labelRow: {
    display: "flex",
    flexWrap: "wrap" as const,
    alignItems: "center",
    gap: tokens.space.x2,
  },
  submitRow: {
    display: "flex",
    flexWrap: "wrap" as const,
    alignItems: "center",
    gap: tokens.space.x3,
    paddingTop: tokens.space.x2,
    borderTop: `1px solid ${tokens.color.border}`,
  },
  busyText: {
    margin: 0,
    fontSize: tokens.type.caption.size,
    fontWeight: tokens.type.caption.weight,
    lineHeight: tokens.type.caption.lineHeight,
    color: tokens.color.inkSecondary,
  },
  formError: {
    display: "flex",
    alignItems: "flex-start",
    gap: tokens.space.x2,
    padding: tokens.space.x3,
    borderRadius: tokens.radius.control,
    background: tokens.color.status.danger.background,
    color: tokens.color.status.danger.foreground,
  },
  formErrorIcon: {
    flex: "none",
    display: "inline-flex",
    width: tokens.size.iconMedium,
    height: tokens.size.iconMedium,
    marginTop: tokens.space.x1,
  },
  formErrorTitle: {
    margin: 0,
    fontSize: tokens.type.body.size,
    fontWeight: tokens.type.sectionTitle.weight,
    lineHeight: tokens.type.sectionTitle.lineHeight,
  },
  formErrorText: {
    margin: `${tokens.space.x1} 0 0`,
    overflowWrap: "anywhere" as const,
    fontSize: tokens.type.caption.size,
    fontWeight: tokens.type.caption.weight,
    lineHeight: tokens.type.caption.lineHeight,
  },
  poGroup: {
    display: "flex",
    flexDirection: "column" as const,
    gap: tokens.space.x2,
    margin: 0,
    padding: 0,
    border: 0,
    minWidth: 0,
  },
  poOptions: {
    display: "flex",
    flexWrap: "wrap" as const,
    gap: tokens.space.x2,
    minWidth: 0,
  },
  poOption: {
    display: "flex",
    alignItems: "center",
    gap: tokens.space.x2,
    minHeight: tokens.control.compactHeight,
    padding: `${tokens.space.x1} ${tokens.space.x3}`,
    border: `1px solid ${tokens.color.border}`,
    borderRadius: tokens.radius.control,
    background: tokens.color.surface,
    cursor: "pointer",
    fontSize: tokens.type.caption.size,
    fontWeight: tokens.type.caption.weight,
    lineHeight: tokens.type.caption.lineHeight,
    color: tokens.color.ink,
  },
  poOptionSelected: {
    border: `1px solid ${tokens.color.ink}`,
    boxShadow: `inset 0 0 0 1px ${tokens.color.ink}`,
  },
  poRadio: {
    flex: "none",
    width: tokens.size.iconSmall,
    height: tokens.size.iconSmall,
    margin: 0,
    accentColor: tokens.color.ink,
  },
} satisfies Record<string, CSSProperties>;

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
    >
      <path d="M12 3 2.5 20h19L12 3Z" />
      <path d="M12 9v5" />
      <path d="M12 17h.01" />
    </svg>
  );
}

function FieldError({ id, message }: { id: string; message?: string }) {
  if (!message) {
    return null;
  }
  return (
    <p id={id} role="alert" style={styles.fieldError}>
      <span style={styles.fieldErrorIcon} aria-hidden="true">
        <AlertIcon />
      </span>
      <span>{message}</span>
    </p>
  );
}

function DocumentIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9Z" />
      <path d="M14 3v6h6" />
      <path d="M8 13h8" />
      <path d="M8 17h5" />
    </svg>
  );
}

function ImagePreview({ payload }: { payload: DocumentPayload | null }) {
  const { t } = useLanguage();
  if (!payload) {
    return <div style={styles.previewEmpty}>{t("No document chosen yet.")}</div>;
  }
  if (payload.kind === "pdf") {
    return (
      <div style={styles.preview}>
        <div style={styles.previewStrip}>
          <span style={styles.previewStripIcon} aria-hidden="true">
            <DocumentIcon />
          </span>
          <span
            className="badge badge--neutral"
            style={{ flex: "none", border: `1px solid ${tokens.color.border}` }}
          >
            PDF
          </span>
          <p style={styles.previewStripName} title={payload.name}>
            {payload.name}
          </p>
        </div>
        <p style={styles.previewMeta}>
          {describeByteLength(payload.bytes.length)} · {t("PDF document")}
        </p>
      </div>
    );
  }
  return (
    <div style={styles.preview}>
      <img
        src={toDataUrl(payload)}
        alt={t("Preview of {name}", { name: payload.name })}
        style={styles.previewImage}
      />
      <p style={styles.previewMeta}>
        {payload.name} · {describeByteLength(payload.bytes.length)}
      </p>
    </div>
  );
}

type ImageFieldProps = {
  id: Slot;
  label: string;
  help: string;
  payload: DocumentPayload | null;
  error?: string;
  busy: boolean;
  onFile: (file: File) => void;
  onDemo: () => void;
};

function ImageField({ id, label, help, payload, error, busy, onFile, onDemo }: ImageFieldProps) {
  const { t } = useLanguage();
  const errorId = `${id}-error`;
  return (
    <div style={styles.field}>
      <div className="heading-with-info">
        <label htmlFor={id} style={styles.label}>
          {label}
        </label>
        <InfoTooltip label={label}>{help}</InfoTooltip>
      </div>
      <input
        id={id}
        className="sr-only"
        type="file"
        accept="image/png,application/pdf,.png,.pdf"
        disabled={busy}
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? errorId : undefined}
        onChange={(event) => {
          const file = event.target.files?.[0];
          event.target.value = "";
          if (file) {
            onFile(file);
          }
        }}
      />
      <div className="action-row">
        <label htmlFor={id} className="button-secondary button-small">
          {t("Choose PDF or PNG")}
        </label>
        <button
          type="button"
          className="button-secondary button-small"
          onClick={onDemo}
          disabled={busy}
        >
          {t("Use MOCK / DEMO sample")}
        </button>
      </div>
      <FieldError id={errorId} message={error} />
      <ImagePreview payload={payload} />
    </div>
  );
}

export function DocumentIntake({ profile, onInspection }: DocumentIntakeProps) {
  const { locale, t } = useLanguage();
  const mode = (profile?.mode ?? "IMAGE_TO_RECORD") as InspectionMode;
  const [single, setSingle] = useState<DocumentPayload | null>(null);
  const [billingNote, setBillingNote] = useState<DocumentPayload | null>(null);
  const [invoice, setInvoice] = useState<DocumentPayload | null>(null);
  const [purchaseOrder, setPurchaseOrder] = useState<DocumentPayload | null>(null);
  const [poSource, setPoSource] = useState<"upload" | "etl">("upload");
  const [purchaseOrderNumber, setPurchaseOrderNumber] = useState("");
  const [contractNo, setContractNo] = useState("");
  const [fixtureId, setFixtureId] = useState(fixtureOptions[mode][0]?.value ?? "matching");
  const [nextCapture, setNextCapture] = useState<"billing_note" | "invoice" | "purchase_order">("billing_note");
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [cameraState, setCameraState] = useState<CameraState>("idle");
  const [cameraError, setCameraError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const requestRef = useRef<AbortController | null>(null);

  const stopStream = () => {
    const stream = streamRef.current;
    streamRef.current = null;
    if (stream) {
      stream.getTracks().forEach((track) => track.stop());
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }
  };

  useEffect(() => {
    const nextMode = (profile?.mode ?? "IMAGE_TO_RECORD") as InspectionMode;
    setSingle(null);
    setBillingNote(null);
    setInvoice(null);
    setPurchaseOrder(null);
    setPoSource("upload");
    setPurchaseOrderNumber("");
    setContractNo("");
    setFixtureId(fixtureOptions[nextMode][0]?.value ?? "matching");
    setNextCapture("billing_note");
    setFieldErrors({});
    setFormError(null);
    setCameraError(null);
    setCameraState("idle");
    stopStream();
  }, [profile?.profile_id, profile?.mode]);

  useEffect(() => {
    const video = videoRef.current;
    if (!video) {
      return;
    }
    if (cameraState === "live" && streamRef.current) {
      video.srcObject = streamRef.current;
      void video.play().catch(() => undefined);
      return;
    }
    video.srcObject = null;
  }, [cameraState]);

  useEffect(() => {
    return () => {
      requestRef.current?.abort();
      stopStream();
    };
  }, []);

  if (!profile) {
    return null;
  }

  const showsPair = mode === "IMAGE_VS_IMAGE";
  const showsContract = mode === "IMAGE_VS_API";
  const showsFixture = fixtureOptions[mode].length > 0;
  const showsPoLookup = showsPair && (profile.lookup_api?.length ?? 0) > 0;
  const usesPoLookup = showsPoLookup && poSource === "etl";

  const selectPoSource = (next: "upload" | "etl") => {
    setPoSource(next);
    setFieldErrors((current) => {
      const copy = { ...current };
      delete copy.purchase_order;
      delete copy.purchase_order_number;
      return copy;
    });
    setFormError(null);
  };

  const applyPayload = (slot: Slot, payload: DocumentPayload) => {
    if (slot === "single") {
      setSingle(payload);
    }
    if (slot === "billing_note") {
      setBillingNote(payload);
    }
    if (slot === "invoice") {
      setInvoice(payload);
    }
    if (slot === "purchase_order") {
      setPurchaseOrder(payload);
    }
    setFieldErrors((current) => {
      const next = { ...current };
      delete next[slot];
      return next;
    });
    setFormError(null);
  };

  const handleFile = async (slot: Slot, file: File) => {
    try {
      const payload = await readDocumentFile(file);
      applyPayload(slot, payload);
    } catch (error) {
      const message =
        error instanceof DocumentFileError
          ? error.message
          : t("{name} could not be read. Choose a PDF or PNG document and try again.", {
              name: file.name,
            });
      setFieldErrors((current) => ({ ...current, [slot]: message }));
    }
  };

  const handleDemo = async (slot: Slot) => {
    try {
      const payload = await createDemoPng(`${mode} ${slot} sample`);
      applyPayload(slot, payload);
      if (slot === "single" && showsContract && contractNo.trim().length === 0) {
        setContractNo("DEMO-CONTRACT-001");
      }
    } catch {
      setFormError(
        t("The demo sample image could not be built in this browser. Choose a PDF or PNG file instead."),
      );
    }
  };

  const loadDemoPdfSet = async () => {
    try {
      const [bill, invoiceDocument, purchaseOrderDocument] = await Promise.all([
        createDemoPdf(`${mode} billing note sample`),
        createDemoPdf(`${mode} invoice sample`),
        createDemoPdf(`${mode} purchase order sample`),
      ]);
      setBillingNote(bill);
      setInvoice(invoiceDocument);
      setPurchaseOrder(purchaseOrderDocument);
      setFieldErrors({});
      setFormError(null);
    } catch {
      setFormError(
        t("The demo PDF set could not be built in this browser. Choose a PDF or PNG file instead."),
      );
    }
  };

  const startCamera = async () => {
    setCameraError(null);
    if (!navigator.mediaDevices?.getUserMedia) {
      setCameraError(
        t("This browser or device offers no camera. PNG upload still works without it."),
      );
      return;
    }
    setCameraState("starting");
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
      streamRef.current = stream;
      setCameraState("live");
    } catch {
      streamRef.current = null;
      setCameraState("idle");
      setCameraError(
        t("The camera was denied or is unavailable. Choose a PNG file instead; the rest of the form still works."),
      );
    }
  };

  const stopCamera = () => {
    stopStream();
    setCameraState("idle");
  };

  const capture = async () => {
    const video = videoRef.current;
    if (!video || video.videoWidth === 0) {
      setCameraError(t("The camera has no picture yet. Wait a moment, then capture again."));
      return;
    }
    const canvas = document.createElement("canvas");
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    const context = canvas.getContext("2d");
    if (!context) {
      setCameraError(
        t("The camera picture could not be drawn in this browser. Choose a PNG file instead."),
      );
      return;
    }
    context.drawImage(video, 0, 0, canvas.width, canvas.height);
    const blob = await new Promise<Blob | null>((resolve) => {
      canvas.toBlob(resolve, "image/png");
    });
    if (!blob) {
      setCameraError(
        t("The camera picture could not be encoded as PNG. Capture again or choose a file."),
      );
      return;
    }
    try {
      const payload = await readDocumentBlob(blob, `camera-capture-${mode.toLowerCase()}.png`);
      if (showsPair) {
        applyPayload(nextCapture, payload);
        setNextCapture(
          nextCapture === "billing_note"
            ? "invoice"
            : nextCapture === "invoice"
              ? usesPoLookup
                ? "billing_note"
                : "purchase_order"
              : "billing_note",
        );
      } else {
        applyPayload("single", payload);
      }
      setCameraError(null);
    } catch {
      setCameraError(t("The camera picture was not a usable PNG. Capture again or choose a file."));
    }
  };

  const validate = (): Record<string, string> => {
    const errors: Record<string, string> = {};
    if (showsPair) {
      if (!invoice) {
        errors.invoice = t("Add the invoice document before running the comparison.");
      }
      if (!usesPoLookup && !purchaseOrder) {
        errors.purchase_order = t("Add the purchase order document before running the comparison.");
      }
    } else if (!single) {
      errors.single = t("Add one PDF or PNG document before running the inspection.");
    }
    if (showsContract && contractNo.trim().length === 0) {
      errors.contract_no = t("Enter the contract number this return form belongs to.");
    }
    return errors;
  };

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setFormError(null);
    const errors = validate();
    setFieldErrors(errors);
    const firstError = Object.keys(errors)[0];
    if (firstError) {
      document.getElementById(firstError)?.focus();
      return;
    }
    const controller = new AbortController();
    requestRef.current = controller;
    setBusy(true);
    try {
      let result: InspectionResult;
      if (mode === "IMAGE_VS_IMAGE" && invoice && (usesPoLookup || purchaseOrder)) {
        result = await inspectImageVsImage(
          {
            invoice,
            purchaseOrder: usesPoLookup ? null : purchaseOrder,
            purchaseOrderNumber: usesPoLookup ? purchaseOrderNumber : undefined,
            billingNote,
            fixtureId,
          },
          locale,
          controller.signal,
        );
      } else if (mode === "IMAGE_VS_API" && single) {
        result = await inspectImageVsApi({ image: single, contractNo, fixtureId }, locale, controller.signal);
      } else if (single) {
        result = await inspectImageToRecord(single, locale, controller.signal);
      } else {
        throw new Error(t("Add a PDF or PNG document before running the inspection."));
      }
      stopCamera();
      onInspection(result);
    } catch (error) {
      const message =
        error instanceof Error && error.message.trim().length > 0
          ? error.message
          : t("The inspection did not run. Check the mock backend and try again.");
      setFormError(message);
    } finally {
      requestRef.current = null;
      setBusy(false);
    }
  };

  const captureLabel = showsPair
    ? nextCapture === "billing_note"
      ? t(
          usesPoLookup
            ? "Capture billing note image (step 1 of 2)"
            : "Capture billing note image (step 1 of 3)",
        )
      : nextCapture === "invoice"
        ? t(
            usesPoLookup
              ? "Capture invoice image (step 2 of 2)"
              : "Capture invoice image (step 2 of 3)",
          )
        : t("Capture purchase order image (step 3 of 3)")
    : t("Capture document image");

  return (
    <form style={styles.body} onSubmit={submit} noValidate>
      {showsPair ? (
        <div style={styles.labelRow}>
          <div className="heading-with-info">
            <p style={styles.label}>{t("Billing documents")}</p>
            <InfoTooltip label={t("Billing documents")}>
              {t(
                "Compare three billing documents: Bill is optional for a two-document comparison. Invoice and purchase order are required unless the purchase order comes from the Mock PO ETL lookup. Each slot accepts a PDF or a PNG.",
              )}
            </InfoTooltip>
          </div>
          <button
            type="button"
            className="button-secondary button-small"
            onClick={() => void loadDemoPdfSet()}
            disabled={busy}
          >
            {t("Load 3-doc demo PDF set")}
          </button>
        </div>
      ) : null}
      {showsPoLookup ? (
        <fieldset style={styles.poGroup} data-po-source>
          <legend style={styles.label} className="heading-with-info">
            {t("Purchase order source")}
            <InfoTooltip label={t("Purchase order source")}>
              {t("Choose where the purchase order comes from. A Mock PO ETL lookup needs no PO file.")}
            </InfoTooltip>
          </legend>
          <div style={styles.poOptions}>
            <label style={{ ...styles.poOption, ...(poSource === "upload" ? styles.poOptionSelected : {}) }}>
              <input
                type="radio"
                name="po-source"
                value="upload"
                checked={poSource === "upload"}
                disabled={busy}
                onChange={() => selectPoSource("upload")}
                style={styles.poRadio}
              />
              <span>{t("Upload PO document")}</span>
            </label>
            <label style={{ ...styles.poOption, ...(poSource === "etl" ? styles.poOptionSelected : {}) }}>
              <input
                type="radio"
                name="po-source"
                value="etl"
                checked={poSource === "etl"}
                disabled={busy}
                onChange={() => selectPoSource("etl")}
                style={styles.poRadio}
              />
              <span>{t("Look up PO from Mock ETL")}</span>
            </label>
          </div>
        </fieldset>
      ) : null}
      <div style={styles.fieldGrid}>
        {showsPair ? (
          <>
            <ImageField
              id="billing_note"
              label={t("Billing note — Bill (optional)")}
              help={t("Step 1 of 3: the supplier billing note. Leave it empty for a two-document comparison.")}
              payload={billingNote}
              error={fieldErrors.billing_note}
              busy={busy}
              onFile={(file) => void handleFile("billing_note", file)}
              onDemo={() => void handleDemo("billing_note")}
            />
            <ImageField
              id="invoice"
              label={t("Tax invoice — Inv")}
              help={t("Step 2 of 3: the tax invoice whose header, totals and items are checked.")}
              payload={invoice}
              error={fieldErrors.invoice}
              busy={busy}
              onFile={(file) => void handleFile("invoice", file)}
              onDemo={() => void handleDemo("invoice")}
            />
            {usesPoLookup ? (
              <div style={styles.field}>
                <div className="heading-with-info">
                  <label htmlFor="purchase_order_number" style={styles.label}>
                    {t("Purchase order number")}
                  </label>
                  <InfoTooltip label={t("Purchase order number")}>
                    {t("Optional. Leave it blank to use the PO number read from the invoice.")}
                  </InfoTooltip>
                </div>
                <input
                  id="purchase_order_number"
                  type="text"
                  value={purchaseOrderNumber}
                  autoComplete="off"
                  spellCheck={false}
                  placeholder="SYN-PO-4500101"
                  disabled={busy}
                  style={styles.input}
                  onChange={(event) => setPurchaseOrderNumber(event.target.value)}
                />
                <p style={styles.help}>
                  <span className="badge badge--neutral">{t("Mock PO ETL")}</span>
                </p>
              </div>
            ) : (
              <ImageField
                id="purchase_order"
                label={t("Purchase order — PO")}
                help={t("Step 3 of 3: the purchase order the invoice and billing note are checked against.")}
                payload={purchaseOrder}
                error={fieldErrors.purchase_order}
                busy={busy}
                onFile={(file) => void handleFile("purchase_order", file)}
                onDemo={() => void handleDemo("purchase_order")}
              />
            )}
          </>
        ) : (
          <ImageField
            id="single"
            label={t(showsContract ? "Return form document" : "Document")}
            help={t(
              showsContract
                ? "The scanned return form, as a PDF or PNG, compared against the contract reference."
                : "One PDF or PNG file read by the mock OCR service.",
            )}
            payload={single}
            error={fieldErrors.single}
            busy={busy}
            onFile={(file) => void handleFile("single", file)}
            onDemo={() => void handleDemo("single")}
          />
        )}

        <div style={styles.field}>
          <div className="heading-with-info">
            <h3 style={styles.label}>{t("Camera capture")}</h3>
            <InfoTooltip label={t("Camera capture")}>
              {t(
                showsPair
                  ? usesPoLookup
                    ? "Two shots in order: billing note, then invoice. A missing camera never blocks the file upload."
                    : "Three shots in order: billing note, invoice, then purchase order. A missing camera never blocks the file upload."
                  : "One shot from this device's camera. A missing camera never blocks the file upload.",
              )}
            </InfoTooltip>
          </div>
          <div style={styles.cameraBox}>
            <video
              ref={videoRef}
              playsInline
              muted
              aria-label={t("Live camera preview")}
              style={{ ...styles.video, display: cameraState === "live" ? "block" : "none" }}
            />
            {cameraState !== "live" ? (
              <p style={styles.cameraPlaceholder}>
                {cameraState === "starting" ? t("Waiting for the camera…") : t("The camera is off.")}
              </p>
            ) : null}
          </div>
          <div className="action-row">
            {cameraState === "live" ? (
              <>
                <button type="button" className="button-secondary button-small" onClick={() => void capture()}>
                  {captureLabel}
                </button>
                <button type="button" className="button-secondary button-small" onClick={stopCamera}>
                  {t("Stop camera")}
                </button>
              </>
            ) : (
              <button
                type="button"
                className="button-secondary button-small"
                onClick={() => void startCamera()}
                disabled={cameraState === "starting" || busy}
              >
                {t("Start camera")}
              </button>
            )}
          </div>
          {cameraError ? (
            <p style={styles.cameraNotice} role="status">
              <span style={{ flex: "none", display: "inline-flex", width: tokens.size.iconSmall, height: tokens.size.iconSmall, marginTop: tokens.space.x1 }} aria-hidden="true">
                <AlertIcon />
              </span>
              <span>{cameraError}</span>
            </p>
          ) : null}
        </div>
      </div>

      {showsContract ? (
        <div style={styles.field}>
          <div className="heading-with-info">
            <label htmlFor="contract_no" style={styles.label}>
              {t("Contract number")}
            </label>
            <InfoTooltip label={t("Contract number")}>
              {t("The mock reference lookup compares the return form against the contract with this number.")}
            </InfoTooltip>
          </div>
          <input
            id="contract_no"
            type="text"
            value={contractNo}
            autoComplete="off"
            spellCheck={false}
            placeholder="DEMO-CONTRACT-001"
            disabled={busy}
            style={styles.input}
            aria-invalid={fieldErrors.contract_no ? true : undefined}
            aria-describedby={fieldErrors.contract_no ? "contract_no-error" : undefined}
            onChange={(event) => {
              setContractNo(event.target.value);
              setFieldErrors((current) => {
                const next = { ...current };
                delete next.contract_no;
                return next;
              });
            }}
          />
          <FieldError id="contract_no-error" message={fieldErrors.contract_no} />
        </div>
      ) : null}

      {showsFixture ? (
        <div style={styles.field}>
          <div style={styles.labelRow}>
            <div className="heading-with-info">
              <label htmlFor="fixture_id" style={styles.label}>
                {t("Sample scenario")}
              </label>
              <InfoTooltip label={t("Sample scenario")}>
                {t("Chooses which synthetic fixture the mock services return. No real system is read.")}
              </InfoTooltip>
            </div>
            <span className="badge badge--neutral">{t("MOCK / DEMO")}</span>
          </div>
          <select
            id="fixture_id"
            value={fixtureId}
            disabled={busy}
            style={styles.input}
            onChange={(event) => setFixtureId(event.target.value)}
          >
            {fixtureOptions[mode].map((option) => (
              <option value={option.value} key={option.value}>
                {t(option.label)}
              </option>
            ))}
          </select>
        </div>
      ) : null}

      <div style={styles.submitRow}>
        <button type="submit" className="button-primary" disabled={busy}>
          {busy ? t("Running inspection…") : t("Run inspection")}
        </button>
        <p style={styles.busyText} role="status" aria-live="polite">
          {busy
            ? t("Sending the document to the mock backend and waiting for the result…")
            : t("The result is staged for a person to review; nothing is confirmed here.")}
        </p>
      </div>

      {formError ? (
        <div style={styles.formError} role="alert">
          <span style={styles.formErrorIcon} aria-hidden="true">
            <AlertIcon />
          </span>
          <div>
            <p style={styles.formErrorTitle}>{t("The inspection did not run")}</p>
            <p style={styles.formErrorText}>{formError}</p>
          </div>
        </div>
      ) : null}
    </form>
  );
}
