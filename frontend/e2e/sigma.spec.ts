import { expect, test } from "@playwright/test";

test("SIGMA full browser E2E: signup, outlets, ingestion, SKU match, intelligence, procurement, GRN, and tenant isolation", async ({
  page,
}) => {
  const ts = Date.now();
  const emailA = `e2e_a_${ts}@example.com`;
  const emailB = `e2e_b_${ts}@example.com`;

  // 1. Signup Tenant A
  await page.goto("/signup");
  await page.getByPlaceholder("FreshMart Retail").fill(`E2E Mart ${ts}`);
  await page.getByPlaceholder("Rajesh Kumar").fill("E2E Owner");
  await page.getByPlaceholder("rajesh@freshmart.com").fill(emailA);
  await page.locator('input[type="password"]').fill("StrongPass123!");
  await page.getByPlaceholder("Outlet Name").fill("Main Store");
  await page.getByPlaceholder("Code (e.g. STR-01)").fill("E2E-01");
  await page.getByPlaceholder("City").fill("Mumbai");
  await page.getByRole("button", { name: "Create Workspace" }).click();

  await expect(page.getByText("Retail Operations Overview")).toBeVisible();

  // 2. Create 2nd Outlet
  await page.getByRole("link", { name: "Outlets", exact: true }).click();
  await page.getByRole("button", { name: "Add Outlet" }).click();
  await page.getByPlaceholder("Outlet Name *").fill("Branch Store");
  await page.getByPlaceholder("Outlet Code (e.g. STR-02) *").fill("E2E-02");
  await page.getByRole("button", { name: "Save Outlet" }).click();
  await expect(page.getByText("E2E-02")).toBeVisible();

  // 3. Import Product Master CSV in Data Centre
  await page.getByRole("link", { name: "Data Centre" }).click();
  await page.getByRole("button", { name: "Continue to Upload" }).click();

  const pmCsv = "sku,product_name,unit_of_measure,selling_price,cost_price\nE2E-SKU-1,Test Milk 1L,l,65,50\n";
  await page.locator('input[type="file"]').setInputFiles({
    name: "pm.csv",
    mimeType: "text/csv",
    buffer: Buffer.from(pmCsv, "utf-8"),
  });
  await page.getByRole("button", { name: "Upload & Preview" }).click();
  await expect(page.getByText(/Map Source Columns/i)).toBeVisible();
  await page.getByRole("button", { name: "Run Validation" }).click();
  await page.getByRole("button", { name: "Confirm & Import" }).click();
  await expect(page.getByText("Import Complete")).toBeVisible();

  // 4. Import Historical Sales CSV (10 days + 1 unmatched SKU)
  await page.getByRole("button", { name: "Import Another File" }).click();
  await page.getByText("Historical Sales").click();
  await page.getByRole("button", { name: "Continue to Upload" }).click();

  const salesRows = ["transaction_id,transaction_timestamp,sku_or_barcode,quantity,unit_price,outlet_code"];
  for (let d = 1; d <= 10; d++) {
    const day = String(d).padStart(2, "0");
    salesRows.push(`TX-${d},2026-12-${day}T10:00:00Z,E2E-SKU-1,8,65,E2E-01`);
  }
  salesRows.push("TX-UNM,2026-12-10T10:00:00Z,OLD-MILK-1L,2,65,E2E-01");
  await page.locator('input[type="file"]').setInputFiles({
    name: "sales.csv",
    mimeType: "text/csv",
    buffer: Buffer.from(salesRows.join("\n"), "utf-8"),
  });
  await page.getByRole("button", { name: "Upload & Preview" }).click();
  await page.getByRole("button", { name: "Run Validation" }).click();
  await page.getByRole("button", { name: "Confirm & Import" }).click();
  await expect(page.getByText("Import Complete")).toBeVisible();

  // 5. Import Current Inventory CSV (low stock = 4)
  await page.getByRole("button", { name: "Import Another File" }).click();
  await page.getByText("Current Inventory").click();
  await page.getByRole("button", { name: "Continue to Upload" }).click();
  const invCsv = "sku,outlet_code,quantity_on_hand,snapshot_timestamp\nE2E-SKU-1,E2E-01,4,2026-12-11T10:00:00Z\n";
  await page.locator('input[type="file"]').setInputFiles({
    name: "inv.csv",
    mimeType: "text/csv",
    buffer: Buffer.from(invCsv, "utf-8"),
  });
  await page.getByRole("button", { name: "Upload & Preview" }).click();
  await page.getByRole("button", { name: "Run Validation" }).click();
  await page.getByRole("button", { name: "Confirm & Import" }).click();
  await expect(page.getByText("Import Complete")).toBeVisible();

  // 6. Resolve Unmatched SKU in SKU Matching
  await page.getByRole("link", { name: "SKU Matching" }).click();
  await expect(page.getByText("OLD-MILK-1L")).toBeVisible();
  const select = page.locator("select").first();
  const options = await select.locator("option").all();
  if (options.length > 1) {
    const val = await options[1].getAttribute("value");
    if (val) await select.selectOption(val);
  }
  await page.getByRole("button", { name: "Approve" }).first().click();
  await expect(page.getByText("approved")).toBeVisible();

  // 7. Create Supplier & Map Product
  await page.getByRole("link", { name: "Suppliers" }).click();
  await page.getByRole("button", { name: "Add Supplier" }).click();
  await page.getByPlaceholder("Supplier Name *").fill("E2E Dairy Corp");
  await page.getByPlaceholder("Code (e.g. SUP-01) *").fill("SUP-E2E");
  await page.getByRole("button", { name: "Save Supplier" }).click();
  await expect(page.getByText("E2E Dairy Corp")).toBeVisible();

  await page.getByRole("button", { name: "Map Product" }).first().click();
  const mapSelect = page.locator("select").first();
  const mapOpts = await mapSelect.locator("option").all();
  if (mapOpts.length > 1) {
    const v = await mapOpts[1].getAttribute("value");
    if (v) await mapSelect.selectOption(v);
  }
  await page.getByPlaceholder("Unit Cost").fill("50");
  await page.locator("form").getByRole("button", { name: "Map Product" }).click();
  await expect(page.getByText("E2E-SKU-1 @ 50")).toBeVisible();

  // 8. Run Intelligence Engine -> Query AI Copilot & BI -> Approve Replenishment -> Create Draft PO
  await page.getByRole("link", { name: "Intelligence", exact: true }).click();
  await page.getByRole("button", { name: "Run Intelligence Engine" }).click();
  await expect(page.getByText(/Intelligence cycle completed/i)).toBeVisible();

  await page.getByRole("link", { name: "AI Copilot" }).click();
  await page.getByRole("button", { name: "Which products are at risk of stockout?" }).click();
  await expect(page.getByText(/SIGMA Copilot/i)).toBeVisible();

  await page.getByRole("link", { name: "Business Intelligence" }).click();
  await expect(page.getByText(/Daily Business Summary/i).first()).toBeVisible();

  await page.getByRole("link", { name: "Replenishment" }).click();
  await page.getByRole("button", { name: "Approve" }).first().click();
  await page.getByRole("button", { name: "Create Draft PO" }).first().click();

  // 9. Procurement: Submit -> Approve -> Receive Goods (GRN) -> Verify Movement Ledger
  await expect(page.getByText("Procurement & Store Receiving")).toBeVisible();
  await page.getByRole("button", { name: "Submit for Approval" }).first().click();
  await page.getByRole("button", { name: "Approve" }).first().click();
  await page.getByRole("button", { name: "Receive Goods (GRN)" }).first().click();
  await page.getByRole("button", { name: "Confirm Goods Receipt" }).click();
  await expect(page.getByText("completed").first()).toBeVisible();
  await expect(page.getByText("grn_receipt").first()).toBeVisible();

  // 10. Sign out & verify Tenant B isolation
  await page.getByRole("button", { name: "Sign out" }).click();
  await page.goto("/signup");
  await page.getByPlaceholder("FreshMart Retail").fill(`Tenant B ${ts}`);
  await page.getByPlaceholder("Rajesh Kumar").fill("Owner B");
  await page.getByPlaceholder("rajesh@freshmart.com").fill(emailB);
  await page.locator('input[type="password"]').fill("StrongPass123!");
  await page.getByRole("button", { name: "Create Workspace" }).click();

  await expect(page.getByText("Your workspace is ready for retail data")).toBeVisible();
  await page.getByRole("link", { name: "Procurement" }).click();
  await expect(page.getByText(/No purchase orders yet/i)).toBeVisible();
});
