import { expect, open, state, test } from "./open"

test("incidents: mark as seen, read one, go to the next", async ({ page }) => {
  await open(page, "history/incidents", "needs")
  await page.getByRole("button", { name: "Mark all as seen" }).click()
  await page.getByRole("main").locator("li button").first().click()
  await expect(page.getByText("What it means")).toBeVisible()
  const first = await state(page, (s) => s.sub)
  await page.keyboard.press("j")
  await expect.poll(() => state(page, (s) => s.sub)).not.toBe(first)
})

test("search the log", async ({ page }) => {
  await open(page, "history/dec10", "working")
  await page.getByText("Log", { exact: true }).click()
  const lines = page.getByRole("log").locator("div")
  expect(await lines.count()).toBeGreaterThan(100)
  await page.getByLabel("Search the log").fill("restock")
  await expect(lines).toHaveCount(2)
})
