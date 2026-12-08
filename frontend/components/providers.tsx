"use client";
import { MutationCache, QueryCache, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useState } from "react";
import { CircleAlert, CircleCheck, X } from "lucide-react";
import { ApiError } from "@/lib/api";

type Toast = { id: number; text: string; bad?: boolean };
const Ctx = createContext<(text: string, bad?: boolean) => void>(() => {});
export const useToast = () => useContext(Ctx);

export function Providers({ children }: { children: React.ReactNode }) {
  const [toasts, set] = useState<Toast[]>([]);
  const push = useCallback((text: string, bad = false) => {
    const id = Date.now() + Math.random();
    set((t) => [...t.slice(-3), { id, text, bad }]);
    setTimeout(() => set((t) => t.filter((x) => x.id !== id)), bad ? 8000 : 4000);
  }, []);
  const [client] = useState(() => {
    const onAuth = (e: unknown) => {
      if (e instanceof ApiError && e.status === 401 && location.pathname !== "/login") location.assign(`/login?next=${encodeURIComponent(location.pathname)}`);
    };
    return new QueryClient({
      queryCache: new QueryCache({ onError: onAuth }),
      mutationCache: new MutationCache({ onError: (e) => { onAuth(e); push(e.message, true); } }),
      defaultOptions: { queries: { staleTime: 15_000, retry: (n, e) => n < 2 && !(e instanceof ApiError && e.status >= 400 && e.status < 500) } },
    });
  });
  return (
    <QueryClientProvider client={client}>
      <Ctx.Provider value={push}>
        {children}
        <div aria-live="polite" className="fixed right-4 bottom-4 z-[100] flex w-[min(360px,calc(100vw-2rem))] flex-col gap-2">
          {toasts.map((t) => (
            <div key={t.id} role="status" className="flex items-start gap-2.5 rounded-md border bg-elevated px-3.5 py-3 text-[13px] shadow-xl">
              {t.bad ? <CircleAlert className="mt-0.5 size-4 shrink-0 text-danger" /> : <CircleCheck className="mt-0.5 size-4 shrink-0 text-success" />}
              <span className="flex-1">{t.text}</span>
              <button aria-label="Dismiss" onClick={() => set((x) => x.filter((y) => y.id !== t.id))}><X className="size-3.5 text-ink-2" /></button>
            </div>
          ))}
        </div>
      </Ctx.Provider>
    </QueryClientProvider>
  );
}
