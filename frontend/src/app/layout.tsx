import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "TrustWise — Zero-Cloud Trust ERP & Wi-Fi File Mesh",
  description: "SuperWiser Family: Zero-cloud Trust document vault & local Wi-Fi P2P mesh",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-screen antialiased">{children}</body>
    </html>
  );
}

