import { Suspense } from "react";
import { Sources } from "@/features/sources";

export const metadata = { title: "Data Sources" };
export default function Page() {
  return <Suspense><Sources /></Suspense>;
}
