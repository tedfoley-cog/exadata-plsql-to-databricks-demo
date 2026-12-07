import { expect, type APIRequestContext, type Page } from "@playwright/test";

export async function clearDecisions(request: APIRequestContext) {
  const res = await request.get("/api/decisions");
  for (const d of (await res.json()) as { assetKey: string }[]) {
    await request.delete(`/api/decisions/${encodeURIComponent(d.assetKey)}`);
  }
}

export async function openNav(page: Page, label: string) {
  await page.getByTestId(`nav-${label}`).click();
  await expect(page.getByTestId(`page-${label}`)).toBeVisible();
}
