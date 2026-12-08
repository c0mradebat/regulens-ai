import { Suspense } from "react";
import { Signals } from "@/features/signals";

export const metadata = { title: "Signal Intelligence" };
export default function Page() {
  return <Suspense><Signals /></Suspense>;
}
