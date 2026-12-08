import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { Me } from "@/types";

export function useSession() {
  const q = useQuery({ queryKey: ["me"], queryFn: () => api<Me>("/auth/me"), staleTime: 300_000 });
  const role = q.data?.role;
  return { ...q, me: q.data, canEdit: role === "analyst" || role === "admin", isAdmin: role === "admin" };
}
