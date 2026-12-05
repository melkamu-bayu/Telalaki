import type { Metadata } from "next";
import "./globals.css";

// Fonts: Noto Sans + Noto Sans Ethiopic are self-hosted with the first real pages (DOC-14 §4);
// no font is fetched from third parties at build or run time.
export const metadata: Metadata = {
  title: "Telalaki Admin",
  description: "Telalaki operations portal",
  robots: { index: false, follow: false },
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className="h-full antialiased">
      <body className="min-h-full flex flex-col">{children}</body>
    </html>
  );
}
