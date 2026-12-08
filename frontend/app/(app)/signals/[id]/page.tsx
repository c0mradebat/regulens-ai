import { Suspense } from "react";
import { SignalDetailView } from "@/features/signal-detail";

export const metadata = { title: "Signal" };
export default function Page() {
  return <Suspense><SignalDetailView /></Suspense>;
}
