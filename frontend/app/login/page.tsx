import { Suspense } from "react";
import { Login } from "@/features/login";

export const metadata = { title: "Sign in" };
export default function Page() {
  return <Suspense><Login /></Suspense>;
}
