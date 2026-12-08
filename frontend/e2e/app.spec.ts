import path from "node:path";
import { expect, test as base, type Page } from "@playwright/test";

// Every test fails on a console error or a server error.
const test = base.extend<{ app: Page }>({
  app: async ({ page }, use) => {
    const bad: string[] = [];
    page.on("console", (m) => m.type() === "error" && bad.push(m.text()));
    page.on("pageerror", (e) => bad.push(String(e)));
    page.on("response", (r) => r.status() >= 500 && bad.push(`${r.status()} ${r.url()}`));
    await page.request.post("/api/v1/auth/demo?role=admin");
    await use(page);
    expect(bad).toEqual([]);
  },
});

test("signed-out visitors go to sign in, and the demo opens", async ({ page }) => {
  await page.goto("/signals");
  await expect(page).toHaveURL(/\/login\?next=%2Fsignals/);
  await page.getByRole("button", { name: "Open the demo workspace" }).click();
  await expect(page.getByRole("heading", { name: "Signal Intelligence" })).toBeVisible();
});

for (const [route, heading] of [["/", "Regulatory Intelligence"], ["/signals", "Signal Intelligence"], ["/documents", "Documents"], ["/graph", "Knowledge Graph"], ["/retrieval", "Retrieval Lab"], ["/evaluation", "Evaluation"], ["/traces", "Decision Traces"], ["/sources", "Data Sources"], ["/settings", "Settings"]] as const)
  test(`route ${route}`, async ({ app }) => {
    await app.goto(route);
    await expect(app.getByRole("heading", { name: heading, level: 1 })).toBeVisible();
    await app.waitForLoadState("networkidle");
    await expect(app.getByRole("alert").filter({ hasText: /./ })).toHaveCount(0);
  });

test("the page body never scrolls sideways", async ({ app }) => {
  for (const width of [1440, 820, 390]) {
    await app.setViewportSize({ width, height: 850 });
    for (const r of ["/", "/signals", "/documents", "/research", "/graph", "/retrieval", "/evaluation", "/sources", "/settings"]) {
      await app.goto(r);
      await app.waitForLoadState("networkidle");
      expect(await app.evaluate(() => document.documentElement.scrollWidth - innerWidth), `${r} at ${width}`).toBeLessThanOrEqual(0);
    }
  }
});

test("investigate a signal: evidence, highlight, edit, approve, audit", async ({ app }) => {
  await app.goto("/signals?q=85,000");
  await app.getByRole("link", { name: /85,000 to 120,000/ }).click();
  await expect(app.getByTestId("page-number")).toHaveText("Page 2 of 3");
  await expect(app.getByTestId("highlight").first()).toBeVisible();
  if (await app.getByRole("button", { name: "Reopen" }).isVisible()) await app.getByRole("button", { name: "Reopen" }).click();
  await app.getByRole("button", { name: "Edit" }).click();
  const score = app.getByLabel("Impact score (0–100)");
  const next = (await score.inputValue()) === "75" ? "76" : "75";
  await score.fill(next);
  await expect(app.getByRole("button", { name: "Save correction" })).toBeDisabled();
  await app.getByLabel(/Reason for the change/).fill("Operator confirmed the start date");
  await app.getByRole("button", { name: "Save correction" }).click();
  await expect(app.getByText("Adjusted by a reviewer").first()).toBeVisible();
  await app.getByRole("button", { name: "Approve" }).click();
  await expect(app.getByRole("button", { name: "Reopen" })).toBeVisible();
  await expect(app.getByText("Operator confirmed the start date").first()).toBeVisible();
  await app.getByRole("button", { name: "Reopen" }).click();
  await app.getByRole("button", { name: "Reject" }).click();
  await expect(app.getByRole("dialog").getByRole("button", { name: "Reject" })).toBeDisabled();
});

test("upload a document and reach a verified signal", async ({ app }) => {
  const stamp = Date.now();
  await app.goto("/documents");
  await app.getByRole("button", { name: "Add documents" }).click();
  await app.getByTestId("file-input").setInputFiles({ name: `e2e-${stamp}.md`, mimeType: "text/markdown", buffer: Buffer.from(
    `# E2E Permit ${stamp}\n\nFacility Name: E2E Test Plant\n\n## 1. Modification\n\nThe permitted production capacity is increased from 10,000 tons per year to 15,000 tons per year.\n`) });
  await expect(app.getByRole("dialog").getByText("Processing", { exact: true })).toBeVisible();
  await app.getByTestId("file-input").setInputFiles(path.resolve(__dirname, "../../data/sample_documents/port-linden-air-permit-2024.pdf"));
  await expect(app.getByText("Already in the library")).toBeVisible();
  await app.getByRole("button", { name: "Done" }).click();
  await app.getByRole("link", { name: `E2E Permit ${stamp}` }).click({ timeout: 30_000 });
  await expect(app.getByText(/increased from 10,000 to 15,000/).first()).toBeVisible({ timeout: 30_000 });
  await app.getByRole("button", { name: /increased from 10,000 to 15,000/ }).click();
  await expect(app.locator("mark")).toContainText("10,000 tons per year to 15,000");
  await app.getByRole("button", { name: "Delete document" }).click();
  await app.getByRole("dialog").getByRole("button", { name: "Delete document" }).click();
  await expect(app).toHaveURL(/\/documents$/);
  await expect(app.getByText(`E2E Permit ${stamp}`)).toHaveCount(0);
});

test("the semantic tree moves the viewer", async ({ app }) => {
  await app.goto("/documents");
  await app.getByRole("link", { name: "Air Quality Permit Amendment AQ-2217-01" }).click();
  await app.getByRole("button", { name: /^4.2 Reporting/ }).click();
  await expect(app.getByTestId("page-number")).toHaveText("Page 3 of 3");
  await expect(app.getByTestId("highlight").first()).toBeVisible();
});

test("research cites evidence, and abstains without it", async ({ app }) => {
  await app.goto("/research");
  await app.getByRole("button", { name: "Which facilities have recorded repeated violations?" }).click();
  await expect(app.getByTestId("answer").last()).toContainText("Brackwater Coatings Works");
  await app.getByRole("button", { name: "Show evidence 1" }).click();
  await expect(app.getByRole("complementary", { name: "Evidence" })).toContainText("Page 1");
  await app.getByLabel("Research question").fill("Who is the chief executive of Corvane Chemical?");
  await app.keyboard.press("Enter");
  await expect(app.getByTestId("answer").last()).toContainText("do not contain enough evidence");
  await app.getByRole("complementary", { name: "Evidence" }).scrollIntoViewIfNeeded();
});

test("retrieval lab compares three approaches", async ({ app }) => {
  await app.goto("/retrieval");
  await app.getByRole("button", { name: "Compare", exact: true }).click();
  for (const c of ["vector", "vectorless", "hybrid"]) await expect(app.getByTestId(`col-${c}`).getByText("3.1 Production Capacity").first()).toBeVisible();
  await app.getByTestId("col-vectorless").getByText("Why this section").first().click();
  await expect(app.getByTestId("col-vectorless").getByText(/Matched because/).first()).toBeVisible();
});

test("graph search, selection and evidence", async ({ app }) => {
  await app.goto("/graph");
  await app.getByLabel("Search the graph").fill("Port Linden Polymers");
  await app.waitForTimeout(900);
  await app.locator(".react-flow__node").filter({ hasText: "Port Linden Polymers Plant" }).first().click();
  await expect(app.getByRole("complementary", { name: "Entity details" })).toContainText("Halvorsen Materials Group");
  await app.getByRole("button", { name: "Expand neighbors" }).click();
  await expect(app.getByRole("button", { name: "Show everything" })).toBeVisible();
});

test("run an evaluation", async ({ app }) => {
  test.setTimeout(180_000);
  await app.goto("/evaluation");
  await app.getByRole("button", { name: "Run evaluation" }).click();
  await expect(app.getByRole("button", { name: "Running" })).toBeVisible();
  await expect(app.getByRole("button", { name: "Run evaluation" })).toBeVisible({ timeout: 150_000 });
  await expect(app.getByRole("heading", { name: "Retrieval quality" })).toBeVisible();
});

test("taxonomy editing is versioned", async ({ app }) => {
  await app.goto("/settings");
  await app.getByRole("tab", { name: "Taxonomy" }).click();
  await expect(app.getByRole("button", { name: "Save new version" })).toBeDisabled();
  await app.getByLabel(/^Synonyms/).fill("production rate\nmaximum rate");
  await expect(app.getByText("1 category has unsaved edits")).toBeVisible();
  await app.getByRole("button", { name: "Discard" }).click();
  await expect(app.getByRole("button", { name: "Save new version" })).toBeDisabled();
});

test("viewers cannot change anything", async ({ app }) => {
  await app.request.post("/api/v1/auth/demo?role=viewer");
  await app.goto("/signals");
  await app.getByRole("link", { name: /85,000 to 120,000/ }).click();
  await expect(app.getByRole("heading", { name: "Evidence", exact: true })).toBeVisible();
  await expect(app.getByRole("button", { name: "Approve" })).toHaveCount(0);
  await expect(app.getByRole("button", { name: "Edit" })).toHaveCount(0);
});
