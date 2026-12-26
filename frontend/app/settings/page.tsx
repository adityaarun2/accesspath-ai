import type { Metadata } from "next";
import { Settings } from "@/components/Settings";

export const metadata: Metadata = { title: "Accessibility settings" };
export default function Page() {
  return <Settings />;
}
