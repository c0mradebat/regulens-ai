import { Suspense } from "react";
import { DocumentDetail } from "@/features/document-detail";

export const metadata = { title: "Document" };
export default function Page() {
  return <Suspense><DocumentDetail /></Suspense>;
}
