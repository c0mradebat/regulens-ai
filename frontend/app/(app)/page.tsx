import { Suspense } from "react";
import { Overview } from "@/features/overview";

export const metadata = { title: "Overview" };
export default function Page() {
  return <Suspense><Overview /></Suspense>;
}
