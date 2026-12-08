// Capture README screenshots from a running app:  cd frontend && node ../scripts/screenshots.mjs
import { createRequire } from "node:module";
import path from "node:path";
const { chromium } = createRequire(path.join(process.cwd(), "package.json"))("@playwright/test");
const out = path.resolve(process.cwd(), "../docs/screenshots");
const base = process.env.BASE_URL ?? "http://localhost:3000";
const b = await chromium.launch({ channel: "chrome" });
const p = await (await b.newContext({ viewport: { width: 1440, height: 900 }, baseURL: base })).newPage();
const shot = async (n) => { await p.waitForLoadState("networkidle"); await p.waitForTimeout(700); await p.screenshot({ path: `${out}/${n}.png` }); };
await p.goto("/login"); await shot("login");
await p.request.post("/api/v1/auth/demo?role=admin");
const get = async (u) => (await p.request.get(`/api/v1${u}`)).json();
for (const [n, u] of [["overview", "/"], ["signals", "/signals?sort=impact"], ["documents", "/documents"], ["evaluation", "/evaluation"], ["sources", "/sources"], ["traces", "/traces"]]) { await p.goto(u); await shot(n); }
const sig = (await get("/signals?q=85,000")).items[0];
await p.goto(`/signals/${sig.id}`); await shot("signal-detail");
await p.goto(`/documents/${sig.document_id}?signal=${sig.id}`); await p.waitForLoadState("networkidle");
await p.getByRole("button", { name: /^3.1 Production Capacity/ }).click(); await shot("document-detail");
await p.goto(`/traces/${(await get(`/signals/${sig.id}`)).trace_id}`); await p.getByRole("button", { name: /^Retrieval/ }).click(); await shot("trace-detail");
await p.goto("/research"); await p.getByRole("button", { name: "Compare the last two permits for Port Linden." }).click(); await p.getByTestId("answer").waitFor(); await shot("research");
await p.goto("/graph"); await p.waitForTimeout(800); await p.locator(".react-flow__node").filter({ hasText: "Port Linden Polymers Plant" }).first().click(); await shot("graph");
await p.goto("/retrieval"); await p.getByRole("button", { name: "Compare", exact: true }).click(); await p.getByTestId("col-hybrid").getByText("Why this section").first().waitFor(); await shot("retrieval");
await p.goto("/settings"); await p.getByRole("tab", { name: "Taxonomy" }).click(); await shot("taxonomy");
await p.setViewportSize({ width: 390, height: 844 }); await p.goto("/"); await shot("mobile");
await b.close();
