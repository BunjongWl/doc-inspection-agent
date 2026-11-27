"use client";

import { useEffect, useRef, useState, type CSSProperties, type FormEvent } from "react";

import {
  inspectImageToRecord,
  inspectImageVsApi,
  inspectImageVsImage,
  type InspectionMode,
  type InspectionResult,
  type ProfileDefinition,
} from "@/lib/api";
import {
  createDemoPng,
  describeByteLength,
  PngFileError,
  readPngBlob,
  readPngFile,
  toDataUrl,
  type PngPayload,
} from "@/lib/png";
import { tokens } from "@/styles/tokens";

type Slot = "single" | "invoice" | "purchase_order";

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

function ImagePreview({ payload }: { payload: PngPayload | null }) {
  if (!payload) {
    return <div style={styles.previewEmpty}>No image chosen yet.</div>;
  }
  return (
    <div style={styles.preview}>
      <img src={toDataUrl(payload)} alt={`Preview of ${payload.name}`} style={styles.previewImage} />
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
  payload: PngPayload | null;
  error?: string;
  busy: boolean;
  onFile: (file: File) => void;
  onDemo: () => void;
};

function ImageField({ id, label, help, payload, error, busy, onFile, onDemo }: ImageFieldProps) {
  const helpId = `${id}-help`;
  const errorId = `${id}-error`;
  return (
    <div style={styles.field}>
      <label htmlFor={id} style={styles.label}>
        {label}
      </label>
      <p id={helpId} style={styles.help}>
        {help}
      </p>
      <input
        id={id}
        className="sr-only"
        type="file"
        accept="image/png,.png"
        disabled={busy}
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? `${helpId} ${errorId}` : helpId}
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
          Choose PNG file
        </label>
        <button
          type="button"
          className="button-secondary button-small"
          onClick={onDemo}
          disabled={busy}
        >
          Use MOCK / DEMO sample
        </button>
      </div>
      <FieldError id={errorId} message={error} />
      <ImagePreview payload={payload} />
    </div>
  );
}

export function DocumentIntake({ profile, onInspection }: DocumentIntakeProps) {
  const mode = (profile?.mode ?? "IMAGE_TO_RECORD") as InspectionMode;
  const [single, setSingle] = useState<PngPayload | null>(null);
  const [invoice, setInvoice] = useState<PngPayload | null>(null);
  const [purchaseOrder, setPurchaseOrder] = useState<PngPayload | null>(null);
  const [contractNo, setContractNo] = useState("");
  const [fixtureId, setFixtureId] = useState(fixtureOptions[mode][0]?.value ?? "matching");
  const [nextCapture, setNextCapture] = useState<"invoice" | "purchase_order">("invoice");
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
    setInvoice(null);
    setPurchaseOrder(null);
    setContractNo("");
    setFixtureId(fixtureOptions[nextMode][0]?.value ?? "matching");
    setNextCapture("invoice");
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

  const applyPayload = (slot: Slot, payload: PngPayload) => {
    if (slot === "single") {
      setSingle(payload);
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
      const payload = await readPngFile(file);
      applyPayload(slot, payload);
    } catch (error) {
      const message =
        error instanceof PngFileError
          ? error.message
          : `${file.name} could not be read. Choose a PNG image and try again.`;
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
      setFormError("The demo sample image could not be built in this browser. Choose a PNG file instead.");
    }
  };

  const startCamera = async () => {
    setCameraError(null);
    if (!navigator.mediaDevices?.getUserMedia) {
      setCameraError(
        "This browser or device offers no camera. PNG upload still works without it.",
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
        "The camera was denied or is unavailable. Choose a PNG file instead; the rest of the form still works.",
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
      setCameraError("The camera has no picture yet. Wait a moment, then capture again.");
      return;
    }
    const canvas = document.createElement("canvas");
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    const context = canvas.getContext("2d");
    if (!context) {
      setCameraError("The camera picture could not be drawn in this browser. Choose a PNG file instead.");
      return;
    }
    context.drawImage(video, 0, 0, canvas.width, canvas.height);
    const blob = await new Promise<Blob | null>((resolve) => {
      canvas.toBlob(resolve, "image/png");
    });
    if (!blob) {
      setCameraError("The camera picture could not be encoded as PNG. Capture again or choose a file.");
      return;
    }
    try {
      const payload = await readPngBlob(blob, `camera-capture-${mode.toLowerCase()}.png`);
      if (showsPair) {
        applyPayload(nextCapture, payload);
        setNextCapture(nextCapture === "invoice" ? "purchase_order" : "invoice");
      } else {
        applyPayload("single", payload);
      }
      setCameraError(null);
    } catch {
      setCameraError("The camera picture was not a usable PNG. Capture again or choose a file.");
    }
  };

  const validate = (): Record<string, string> => {
    const errors: Record<string, string> = {};
    if (showsPair) {
      if (!invoice) {
        errors.invoice = "Add the invoice PNG before running the comparison.";
      }
      if (!purchaseOrder) {
        errors.purchase_order = "Add the purchase order PNG before running the comparison.";
      }
    } else if (!single) {
      errors.single = "Add one PNG document image before running the inspection.";
    }
    if (showsContract && contractNo.trim().length === 0) {
      errors.contract_no = "Enter the contract number this return form belongs to.";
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
      if (mode === "IMAGE_VS_IMAGE" && invoice && purchaseOrder) {
        result = await inspectImageVsImage({ invoice, purchaseOrder, fixtureId }, controller.signal);
      } else if (mode === "IMAGE_VS_API" && single) {
        result = await inspectImageVsApi({ image: single, contractNo, fixtureId }, controller.signal);
      } else if (single) {
        result = await inspectImageToRecord(single, controller.signal);
      } else {
        throw new Error("Add a PNG document image before running the inspection.");
      }
      stopCamera();
      onInspection(result);
    } catch (error) {
      const message =
        error instanceof Error && error.message.trim().length > 0
          ? error.message
          : "The inspection did not run. Check the mock backend and try again.";
      setFormError(message);
    } finally {
      requestRef.current = null;
      setBusy(false);
    }
  };

  const captureLabel = showsPair
    ? nextCapture === "invoice"
      ? "Capture invoice image (step 1)"
      : "Capture purchase order image (step 2)"
    : "Capture document image";

  return (
    <form style={styles.body} onSubmit={submit} noValidate>
      <div style={styles.fieldGrid}>
        {showsPair ? (
          <>
            <ImageField
              id="invoice"
              label="Invoice image (PNG)"
              help="Step 1 of 2: the invoice side of the comparison."
              payload={invoice}
              error={fieldErrors.invoice}
              busy={busy}
              onFile={(file) => void handleFile("invoice", file)}
              onDemo={() => void handleDemo("invoice")}
            />
            <ImageField
              id="purchase_order"
              label="Purchase order image (PNG)"
              help="Step 2 of 2: the purchase order the invoice is checked against."
              payload={purchaseOrder}
              error={fieldErrors.purchase_order}
              busy={busy}
              onFile={(file) => void handleFile("purchase_order", file)}
              onDemo={() => void handleDemo("purchase_order")}
            />
          </>
        ) : (
          <ImageField
            id="single"
            label={showsContract ? "Return form image (PNG)" : "Document image (PNG)"}
            help={
              showsContract
                ? "The scanned return form compared against the contract reference."
                : "One PNG file read by the mock OCR service."
            }
            payload={single}
            error={fieldErrors.single}
            busy={busy}
            onFile={(file) => void handleFile("single", file)}
            onDemo={() => void handleDemo("single")}
          />
        )}

        <div style={styles.field}>
          <h3 style={styles.label}>Camera capture</h3>
          <p style={styles.help}>
            {showsPair
              ? "Two shots in order: invoice first, then the purchase order. A missing camera never blocks PNG upload."
              : "One shot from this device's camera. A missing camera never blocks PNG upload."}
          </p>
          <div style={styles.cameraBox}>
            <video
              ref={videoRef}
              playsInline
              muted
              aria-label="Live camera preview"
              style={{ ...styles.video, display: cameraState === "live" ? "block" : "none" }}
            />
            {cameraState !== "live" ? (
              <p style={styles.cameraPlaceholder}>
                {cameraState === "starting" ? "Waiting for the camera…" : "The camera is off."}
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
                  Stop camera
                </button>
              </>
            ) : (
              <button
                type="button"
                className="button-secondary button-small"
                onClick={() => void startCamera()}
                disabled={cameraState === "starting" || busy}
              >
                Start camera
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
          <label htmlFor="contract_no" style={styles.label}>
            Contract number
          </label>
          <p id="contract_no-help" style={styles.help}>
            The mock reference lookup compares the return form against the contract with this number.
          </p>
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
            aria-describedby={
              fieldErrors.contract_no ? "contract_no-help contract_no-error" : "contract_no-help"
            }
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
            <label htmlFor="fixture_id" style={styles.label}>
              Sample scenario
            </label>
            <span className="badge badge--neutral">MOCK / DEMO</span>
          </div>
          <p id="fixture_id-help" style={styles.help}>
            Chooses which synthetic fixture the mock services return. No real system is read.
          </p>
          <select
            id="fixture_id"
            value={fixtureId}
            disabled={busy}
            style={styles.input}
            aria-describedby="fixture_id-help"
            onChange={(event) => setFixtureId(event.target.value)}
          >
            {fixtureOptions[mode].map((option) => (
              <option value={option.value} key={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </div>
      ) : null}

      <div style={styles.submitRow}>
        <button type="submit" className="button-primary" disabled={busy}>
          {busy ? "Running inspection…" : "Run inspection"}
        </button>
        <p style={styles.busyText} role="status" aria-live="polite">
          {busy
            ? "Sending the PNG to the mock backend and waiting for the result…"
            : "The result is staged for a person to review; nothing is confirmed here."}
        </p>
      </div>

      {formError ? (
        <div style={styles.formError} role="alert">
          <span style={styles.formErrorIcon} aria-hidden="true">
            <AlertIcon />
          </span>
          <div>
            <p style={styles.formErrorTitle}>The inspection did not run</p>
            <p style={styles.formErrorText}>{formError}</p>
          </div>
        </div>
      ) : null}
    </form>
  );
}
