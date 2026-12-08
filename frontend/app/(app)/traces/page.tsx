import { Suspense } from "react";
import { Traces } from "@/features/traces";

export const metadata = { title: "Decision Traces" };
export default function Page() {
  return <Suspense><Traces /></Suspense>;
}
