import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Axis MF Assistant",
  description:
    "Facts-only assistant for four Axis Mutual Fund Direct Plan – Growth schemes, grounded in official Axis MF, SEBI and AMFI sources.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="antialiased">{children}</body>
    </html>
  );
}
