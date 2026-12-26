import type { Metadata } from "next";
import { Plans } from "@/components/Plans";

export const metadata: Metadata = { title: "My plans" };
export default function Page() {
  return <Plans />;
}
