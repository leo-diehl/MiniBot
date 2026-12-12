import { expect, open, test } from "./open"

const places = [
  ["now", "working"],
  ["now", "blocked"],
  ["now", "unreadable"],
  ["flow", "working"],
  ["flow/phase/low_soul", "ready"],
  ["activities", "working"],
  ["activities/cast", "ready"],
  ["activities/food", "working"],
  ["screen", "newsize"],
  ["screen/soul", "ready"],
  ["history", "working"],
  ["history/dec7", "working"],
  ["history/incidents", "needs"],
]
for (const width of [420, 1000, 1440])
  test(`nothing is wider than a ${width} point window`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 })
    for (const [place, scenario] of places) {
      await open(page, place, scenario)
      expect(
        await page.evaluate(
          () => document.documentElement.scrollWidth - innerWidth
        ),
        `${place}, ${scenario}`
      ).toBe(0)
    }
  })

test.describe("on a phone-wide window", () => {
  test.use({ viewport: { width: 420, height: 900 } })
  test("edit a rule, and a spell", async ({ page }) => {
    await open(page, "flow", "ready")
    await page.locator('[data-item="soul_back"]').click()
    await page.getByLabel("Value for soul").fill("90")
    await page.keyboard.press("Enter")
    await expect(page.getByLabel("Value for soul")).toHaveValue("90")
    await open(page, "activities", "ready")
    await page.getByRole("button", { name: /^Casting/ }).click()
    await page.getByRole("button", { name: /^Sudden death/ }).click()
    await page.getByLabel("Mana to cast at").fill("900")
    await page.keyboard.press("Enter")
    await expect(page.getByText("at 900 mana").first()).toBeVisible()
  })
})
