export const tokens = {
  color: {
    canvas: "#F8FAFC",
    surface: "#FFFFFF",
    border: "#E2E8F0",
    strip: "#F1F5F9",
    ink: "#0F172A",
    inkSecondary: "#334155",
    status: {
      success: { background: "#ECFDF5", foreground: "#065F46" },
      info: { background: "#EFF6FF", foreground: "#1E40AF" },
      warning: { background: "#FFFBEB", foreground: "#92400E" },
      danger: { background: "#FEF2F2", foreground: "#991B1B" },
      neutral: { background: "#F1F5F9", foreground: "#334155" },
    },
  },
  type: {
    pageTitle: { size: "24px", weight: 700, lineHeight: 1.4 },
    sectionTitle: { size: "18px", weight: 600, lineHeight: 1.5 },
    body: { size: "15px", weight: 400, lineHeight: 1.65 },
    caption: { size: "13px", weight: 500, lineHeight: 1.5 },
  },
  space: {
    x1: "4px",
    x2: "8px",
    x3: "12px",
    x4: "16px",
    x6: "24px",
    x8: "32px",
  },
  size: {
    iconSmall: "13px",
    iconMedium: "18px",
  },
  control: {
    height: "44px",
    compactHeight: "32px",
  },
  layout: {
    maxWidth: "1200px",
    desktopGutter: "24px",
    mobileGutter: "16px",
  },
  radius: {
    card: "12px",
    control: "8px",
    pill: "999px",
  },
} as const;
