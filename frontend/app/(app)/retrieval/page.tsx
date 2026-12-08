import { Suspense } from "react";
import { RetrievalLab } from "@/features/retrieval";

export const metadata = { title: "Retrieval Lab" };
export default function Page() {
  return <Suspense><RetrievalLab /></Suspense>;
}
