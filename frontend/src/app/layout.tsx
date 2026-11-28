import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";

import "./globals.css";
import { LanguageProvider } from "@/lib/i18n";
import { tokens } from "@/styles/tokens";

export const metadata: Metadata = {
  title: "ตรวจเอกสาร — พื้นที่ทำงานตัวอย่าง",
  description: "พื้นที่ทำงานตรวจเอกสารตัวอย่างที่ใช้ข้อมูลตัวอย่างและบริการจำลองเท่านั้น",
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: tokens.color.canvas,
};

export default function RootLayout({ children }: Readonly<{ children: ReactNode }>) {
  return (
    <html lang="th">
      <body>
        <LanguageProvider>{children}</LanguageProvider>
      </body>
    </html>
  );
}
