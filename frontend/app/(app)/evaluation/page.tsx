import { Suspense } from "react";
import { Evaluation } from "@/features/evaluation";

export const metadata = { title: "Evaluation" };
export default function Page() {
  return <Suspense><Evaluation /></Suspense>;
}
