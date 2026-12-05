import type { Metadata } from "next";
import { NextIntlClientProvider } from "next-intl";
import { connection } from "next/server";
import "./globals.css";

// Fonts: Noto Sans + Noto Sans Ethiopic are self-hosted with the first real pages (DOC-14 §4);
// no font is fetched from third parties at build or run time.
export const metadata: Metadata = {
  title: "Telalaki Admin",
  description: "Telalaki operations portal",
  robots: { index: false, follow: false },
};

export default async function RootLayout({ children }: LayoutProps<"/">) {
  // Every page renders per request so the CSP nonce from src/proxy.ts applies (DOC-18 §5).
  await connection();
  return (
    <html lang="en" className="h-full antialiased">
      <body className="min-h-full flex flex-col">
        <NextIntlClientProvider>{children}</NextIntlClientProvider>
      </body>
    </html>
  );
}
