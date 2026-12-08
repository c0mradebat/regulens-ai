import { Suspense } from "react";
import { GraphExplorer } from "@/features/graph";

export const metadata = { title: "Knowledge Graph" };
export default function Page() {
  return <Suspense><GraphExplorer /></Suspense>;
}
