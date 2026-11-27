import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";

import "./globals.css";
import { LanguageProvider } from "@/lib/i18n";
import { tokens } from "@/styles/tokens";

export const metadata: Metadata = {
  title: "Doc Inspection — sample workspace",
  description: "Sample document inspection workspace that uses mock services only.",
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: tokens.color.canvas,
};

export default function RootLayout({ children }: Readonly<{ children: ReactNode }>) {
  return (
    <html lang="en">
      <body>
        <LanguageProvider>{children}</LanguageProvider>
      </body>
    </html>
  );
}
