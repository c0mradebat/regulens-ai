import { Suspense } from "react";
import { TraceDetail } from "@/features/trace-detail";

export const metadata = { title: "Decision Trace" };
export default function Page() {
  return <Suspense><TraceDetail /></Suspense>;
}
