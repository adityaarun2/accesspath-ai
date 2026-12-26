import type { Metadata, Viewport } from "next";
import "@fontsource-variable/manrope";
import "@fontsource/instrument-serif";
import "./globals.css";
import { Shell } from "@/components/Shell";

const base = process.env.NEXT_PUBLIC_BASE_PATH ?? "";

export const metadata: Metadata = {
  title: { default: "AccessPath AI: check step-free access before you go", template: "%s · AccessPath AI" },
  description:
    "Check elevator outages, closures and step-free access for Columbia's Morningside campus and the New York City subway.",
  icons: { icon: `${base}/icon.svg` },
};
export const viewport: Viewport = { themeColor: "#f8f9f6", width: "device-width", initialScale: 1 };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <Shell>{children}</Shell>
      </body>
    </html>
  );
}
