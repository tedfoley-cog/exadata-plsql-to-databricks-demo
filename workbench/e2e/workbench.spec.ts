import { expect, test } from "@playwright/test";
import { clearDecisions, openNav } from "./helpers";

const PARITY = process.env.EXPECT_PARITY === "1";

test.beforeEach(async ({ request }) => clearDecisions(request));

test("golden path: review queue → recursive package → flagged line → validated decision → progress everywhere", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByTestId("step-rationalize")).toContainText("0 of 13");
  const item = page.getByTestId("review-item").filter({ hasText: "pkg_mrp" });
  await expect(item).toContainText("RECURSION");
  await expect(item).toContainText("OPEN");
  await item.getByRole("link").click();

  const drawer = page.getByTestId("drawer");
  await expect(drawer).toContainText("oracle/packages/pkg_mrp.sql");
  await expect(page.getByTestId("drawer-target")).toContainText("gold_material_requirements");
  await expect(page.getByTestId("drawer-subprograms")).toContainText("EXPLODE_NODE");
  await expect(page.getByTestId("drawer-subprograms")).toContainText("RECURSIVE");
  await page.getByTestId("drawer-flags").getByTestId("flag-line").first().click();
  await expect(page.getByTestId("source").locator(".src-line.focus")).toContainText("explode_node");
  await page.getByTestId("drawer-decide").click();

  await expect(page).toHaveURL(/\/decisions\?asset=package(:|%3A)PKG_MRP/);
  await expect(page.getByTestId("asset-context")).toContainText("CONVERT");
  await page.getByTestId("field-owner").fill("planning.lead@gmail.com");
  await page.getByTestId("field-date").fill("2026-11-01");
  await page.getByTestId("field-justification").fill("too short");
  await page.getByTestId("submit-decision").click();
  await expect(page.getByTestId("error-owner")).toBeVisible();
  await expect(page.getByTestId("error-targetDate")).toContainText("2026-11-30");
  await expect(page.getByTestId("error-justification")).toBeVisible();
  await expect(page.getByTestId("error-reviewedFlags")).toBeVisible();
  await expect(page.getByTestId("decision-count")).toHaveText("0");

  await page.getByTestId("field-owner").fill("planning.lead@kcv.example");
  await page.getByTestId("field-date").fill("2027-02-01");
  await page.getByTestId("field-justification").fill("Recursive CTE over bronze BOM; keep EFF_TO exclusive and phantom blow-through.");
  await page.getByTestId("field-reviewed").check();
  await page.getByTestId("submit-decision").click();
  await expect(page.getByTestId("save-ok")).toContainText("pkg_mrp");
  await expect(page.getByTestId("decision-count")).toHaveText("1");
  await page.reload();
  await expect(page.getByTestId("decision-row")).toContainText("planning.lead@kcv.example");

  await openNav(page, "overview");
  await expect(page.getByTestId("step-rationalize")).toContainText("1 of 13");
  await expect(page.getByTestId("review-item").filter({ hasText: "pkg_mrp" })).toContainText("DECIDED · CONVERT");
  await page.goto("/inventory?open=package%3APKG_MRP");
  await expect(page.getByTestId("drawer-decision")).toContainText("planning.lead@kcv.example");
});

test("server rejects a decision the UI would reject", async ({ request }) => {
  const res = await request.post("/api/decisions", {
    data: { assetKey: "package:PKG_MRP", assetName: "pkg_mrp", disposition: "CONVERT", owner: "x@kcv.example", targetDate: "2027-01-01",
      justification: "Long enough justification text.", reviewedFlags: false },
  });
  expect(res.status()).toBe(422);
  expect((await res.json()).errors).toHaveProperty("reviewedFlags");
});

test("inventory: tabs, filters, search, sort and drawers", async ({ page }) => {
  await page.goto("/inventory");
  await expect(page.getByTestId("asset-table-count")).toHaveText("11 of 11");
  await page.getByTestId("filter-flagged").check();
  await expect(page.getByTestId("asset-table-row").filter({ hasText: "pkg_dealer_extract" })).toHaveCount(1);
  await page.getByTestId("filter-disposition").selectOption("RETIRE");
  await expect(page.getByTestId("asset-table-row")).toHaveCount(1);
  await page.getByTestId("filter-disposition").selectOption("ALL");
  await page.getByTestId("filter-flagged").uncheck();
  await page.getByTestId("asset-table-search").fill("FX_RATES");
  await expect(page.getByTestId("asset-table-row")).toHaveCount(1);
  await expect(page.getByTestId("asset-table-row")).toContainText("pkg_fx");
  await page.getByTestId("asset-table-search").fill("");
  await page.getByTestId("sort-lines").click();
  await page.getByTestId("sort-lines").click();
  const first = Number(await page.getByTestId("asset-table-row").first().locator("td").nth(3).innerText());
  const last = Number(await page.getByTestId("asset-table-row").last().locator("td").nth(3).innerText());
  expect(first).toBeGreaterThanOrEqual(last);

  await page.getByTestId("tab-jobs").click();
  await expect(page.getByTestId("asset-table-count")).toHaveText("3 of 3");
  await page.getByTestId("asset-table-row").filter({ hasText: "KCV_DEALER_STATEMENTS" }).click();
  await expect(page.getByTestId("drawer")).toContainText("RETIRE");
  await expect(page.getByTestId("drawer-runs")).toContainText("0 runs in 90 days");
  await expect(page.getByTestId("drawer")).toContainText("ORA-29283");
  await page.keyboard.press("Escape");
  await expect(page.getByTestId("drawer")).toHaveCount(0);

  await page.getByTestId("tab-powercenter").click();
  await page.getByTestId("asset-table-row").filter({ hasText: "m_DLR_CLAIMS_STG" }).click();
  await expect(page.getByTestId("drawer-flags")).toContainText("LOCALE_PARSE");
  await expect(page.getByTestId("drawer")).toContainText("RTR_VALID");
  await page.getByTestId("drawer-close").click();

  await page.getByTestId("tab-tables").click();
  await page.getByTestId("asset-table-row").filter({ hasText: "WARRANTY_CLAIMS" }).first().click();
  await expect(page.getByTestId("drawer-consumers")).toContainText("Dealer portal claim status API");
});

test("lineage: impact of a table change reaches downstream consumers; nodes re-centre", async ({ page }) => {
  await page.goto("/lineage?focus=table%3AWARRANTY_CLAIMS");
  await expect(page.getByTestId("impact")).toContainText("Quality Council");
  await expect(page.getByTestId("impact-consumer").first()).toBeVisible();
  await page.locator('[data-node="mview:MV_MODEL_QUALITY"]').click();
  await expect(page).toHaveURL(/focus=mview(:|%3A)MV_MODEL_QUALITY/);
  await expect(page.getByTestId("lineage-focus")).toHaveValue("mview:MV_MODEL_QUALITY");
  await page.getByTestId("lineage-depth").selectOption("1");
  await expect(page.locator('[data-node="file:DLR_CLAIMS_20261130.csv"]')).toHaveCount(0);
  await page.getByTestId("lineage-open").click();
  await expect(page.getByTestId("drawer")).toContainText("mv_model_quality");
});

test("lineage: unknown focus falls back to the default; consumer focus stays in sync with the selector", async ({ page }) => {
  await page.goto("/lineage?focus=NOT_A_NODE");
  await expect(page.getByTestId("lineage-focus")).toHaveValue("table:WARRANTY_CLAIMS");
  await expect(page.getByTestId("impact")).not.toContainText("NOT_A_NODE");
  await page.locator('[data-node^="consumer:"]').first().click();
  await expect(page.getByTestId("lineage-focus")).toHaveValue(/^consumer:/);
});

test("nightly close: chain detail, run calendars and incidents", async ({ page }) => {
  await page.goto("/close");
  await expect(page.getByTestId("chain-detail")).toContainText("no dependency is enforced");
  await page.locator('[data-node="step:SHIFT_KPI"]').click();
  await expect(page.getByTestId("chain-detail")).toContainText("pkg_mes.build_shift_kpi(p_run_date - 2, p_run_date - 1)");
  await expect(page.getByTestId("cal-close").getByTestId("cal-day")).toHaveCount(90);
  await expect(page.getByTestId("cal-close").locator(".cal-day.fail")).toHaveCount(1);
  await expect(page.getByTestId("cal-wf").getByTestId("cal-day")).toHaveCount(90);
  await expect(page.getByTestId("incidents")).toContainText("ORA-20010");
  await expect(page.getByTestId("incidents")).toContainText("Trailer count mismatch");
});

test("conversion: legacy source beside the target; landing files keep their raw format", async ({ page }) => {
  await page.goto("/conversion?asset=package%3APKG_WARRANTY");
  await expect(page.getByTestId("legacy-source")).toContainText("ADD_MONTHS");
  if (!PARITY) await expect(page.getByTestId("conversion-empty")).toContainText("Nothing converted yet");
  else await expect(page.getByTestId("target-source")).toContainText("gold_warranty_claims");
  await page.getByTestId("asset-select").selectOption("mapping:m_DLR_CLAIMS_STG");
  await expect(page.getByTestId("legacy-source")).toContainText("DD.MM.YYYY");
  await page.getByTestId("view-landing").click();
  await expect(page.getByTestId("landing")).toContainText("DLR_CLAIMS_20261130.csv");
  await expect(page.getByTestId("landing")).toContainText("TRL;262;20261130");
  await expect(page.getByTestId("landing")).toContainText("14.013,16");
});

test("reconciliation: summary filter, run from the UI, drill into an output", async ({ page }) => {
  test.setTimeout(240_000);
  await page.goto("/reconciliation");
  await page.getByTestId("run-reconcile").click();
  await expect(page.getByTestId("run-status")).toContainText("exit", { timeout: 120_000 });
  await expect(page.getByTestId("recon-row")).toHaveCount(7);
  const expected = PARITY ? { pass: "7", pending: "0" } : { pass: "0", pending: "7" };
  await expect(page.getByTestId("summary-pass")).toContainText(expected.pass);
  await expect(page.getByTestId("summary-pending")).toContainText(expected.pending);
  await page.getByTestId("summary-fail").click();
  await expect(page.getByTestId("recon-row")).toHaveCount(0);
  await page.getByTestId("summary-fail").click();
  await page.getByTestId("recon-row").filter({ hasText: "gold_material_requirements" }).click();
  await expect(page.getByTestId("drawer")).toContainText(PARITY ? "Row-for-row match" : "not built yet");
  await page.keyboard.press("Escape");
  await openNav(page, "overview");
  await expect(page.getByTestId("step-reconcile")).toContainText(`${expected.pass}/7`);
});
