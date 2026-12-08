"use client";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useSearchParams } from "next/navigation";
import { useState } from "react";
import { Logo } from "@/components/shell";
import { Button, Field, Input } from "@/components/ui";
import { api } from "@/lib/api";

const TREE = [[0, "Air Quality Permit Amendment AQ-2217-01", ""], [1, "2. Existing Operations", ""], [1, "3. Proposed Modification", ""], [2, "3.1 Production Capacity", "85,000 → 120,000 tons per year"], [2, "3.3 Emission Limits", "NOx 42.0 → 38.5 tons per year"], [1, "4. Regulatory Conditions", ""]] as const;

export function Login() {
  const next = useSearchParams().get("next");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const cfg = useQuery({ queryKey: ["auth-config"], queryFn: () => api<{ demo_mode: boolean }>("/auth/config") });
  const done = () => location.assign(next?.startsWith("/") && !next.startsWith("//") && !next.includes("\\") ? next : "/");
  const login = useMutation({ mutationFn: () => api("/auth/login", { method: "POST", json: { email, password } }), onSuccess: done });
  const demo = useMutation({ mutationFn: (role: string) => api(`/auth/demo?role=${role}`, { method: "POST" }), onSuccess: done });
  return (
    <div className="grid min-h-screen lg:grid-cols-[1fr_minmax(420px,38%)]">
      <div className="hidden flex-col justify-between border-r p-12 lg:flex">
        <Logo />
        <div className="max-w-xl">
          <h1 className="text-[40px] leading-[1.1] font-semibold tracking-[-0.025em]">From regulatory documents to actionable business intelligence.</h1>
          <p className="mt-5 max-w-[52ch] text-base text-ink-2">Every finding keeps its place in the document, and every claim links to the page that supports it.</p>
          <div className="mt-10 rounded-lg border bg-surface p-5 font-mono text-[12.5px]" aria-label="Example of a semantic document tree">
            {TREE.map(([d, h, v]) => <div key={h} className="flex items-baseline gap-3 py-1" style={{ paddingLeft: d * 22 }}><span className={v ? "text-ink" : "text-ink-2"}>{d > 0 && <span className="mr-2 text-line">└</span>}{h}</span>{v && <span className="text-accent">{v}</span>}</div>)}
          </div>
        </div>
        <p className="max-w-[70ch] text-xs text-ink-2">An independent project. REGULENS AI supports analysis and does not provide legal advice.</p>
      </div>
      <div className="flex items-center justify-center bg-surface p-8">
        <div className="w-full max-w-sm">
          <div className="mb-10 lg:hidden"><Logo /></div>
          <h2 className="text-xl font-semibold">Sign in</h2>
          {cfg.data?.demo_mode && (
            <div className="mt-6">
              <Button variant="primary" className="h-10 w-full" loading={demo.isPending} onClick={() => demo.mutate("admin")}>Open the demo workspace</Button>
              <p className="mt-2.5 text-xs text-ink-2">No account needed. Or open it as <button className="text-accent hover:underline" onClick={() => demo.mutate("analyst")}>an analyst</button> or <button className="text-accent hover:underline" onClick={() => demo.mutate("viewer")}>a viewer</button>.</p>
              <div className="my-7 border-t" />
            </div>
          )}
          <form className="mt-6 space-y-4" onSubmit={(e) => { e.preventDefault(); login.mutate(); }}>
            <Field label="Email"><Input type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} /></Field>
            <Field label="Password"><Input type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} /></Field>
            {login.error && <p role="alert" className="text-[13px] text-danger">{login.error.message}</p>}
            <Button type="submit" className="w-full" loading={login.isPending}>Sign in</Button>
          </form>
        </div>
      </div>
    </div>
  );
}
