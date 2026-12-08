import { Suspense } from "react";
import { Research } from "@/features/research";

export const metadata = { title: "Regulatory Research" };
export default function Page() {
  return <Suspense><Research /></Suspense>;
}
