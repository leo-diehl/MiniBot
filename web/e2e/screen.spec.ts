import { type Page } from "@playwright/test"
import { expect, open, state, test } from "./open"

const soul = (page: Page) => state(page, (s) => s.areas.soul!)

test("draw, move and resize a frame", async ({ page }) => {
  await open(page, "now", "blocked")
  await page.getByRole("button", { name: "Select it" }).first().click()
  await page.getByRole("button", { name: "Draw the frame" }).click()
  const picture = page.getByRole("application")
  const box = (await picture.boundingBox())!
  const z = Math.min(box.width / 1728, box.height / 1084)
  const at = (x: number, y: number) =>
    [
      box.x + (box.width - 1728 * z) / 2 + x * z,
      box.y + (box.height - 1084 * z) / 2 + y * z,
    ] as const
  await page.mouse.move(...at(1586, 259))
  await page.mouse.down()
  await page.mouse.move(...at(1620, 278), { steps: 5 })
  await page.mouse.up()
  await expect(page.locator("aside").getByText("Reads 100")).toBeVisible()

  const { x, w } = await soul(page)
  await picture.focus()
  await page.keyboard.press("ArrowLeft")
  expect((await soul(page)).x).toBe(x - 1)
  await page.keyboard.press("Meta+z")
  expect((await soul(page)).x).toBe(x)

  const handle = (await page
    .locator('rect[style*="cursor: ew-resize"]')
    .last()
    .boundingBox())!
  await page.mouse.move(handle.x + 4, handle.y + 4)
  await page.mouse.down()
  await page.mouse.move(handle.x + 44, handle.y + 4, { steps: 4 })
  await page.mouse.up()
  expect((await soul(page)).w).toBeGreaterThan(w)

  await page.getByRole("button", { name: /^Next: / }).click()
  await expect.poll(() => state(page, (s) => s.sub)).toBe("capacity")
})

test("a new window size: good guesses are confirmed, a bad one is not offered", async ({
  page,
}) => {
  await open(page, "screen", "newsize")
  await page.getByRole("button", { name: "Do them one by one" }).click()
  const left = () =>
    state(page, (s) =>
      Object.entries(s.areas)
        .filter(([id, a]) => a?.guess && !id.startsWith("food"))
        .map(([id]) => id)
    )
  const yes = page.getByRole("button", { name: "Yes, use it" })
  while ((await left()).length) {
    const id = await state(page, (s) => s.sub)
    if (id === "soul") {
      await expect(yes).toHaveCount(0)
      await page.getByRole("application").focus()
      for (let i = 0; i < 9; i++) await page.keyboard.press("ArrowLeft")
      await expect(page.locator("aside").getByText(/^Reads/)).toBeVisible()
      await page.getByRole("button", { name: /^Next: / }).click()
    } else await yes.click()
    await expect.poll(left).not.toContain(id)
  }
})

test("teach the missing digits of the food numbers", async ({ page }) => {
  await open(page, "screen/food_f1", "ready")
  await expect(page.getByText("Still to teach: 4, 7")).toBeVisible()
  await page.getByLabel("What does it say?").fill("34")
  await page.getByRole("button", { name: "Teach" }).click()
  await expect(page.getByText("Still to teach: 7")).toBeVisible()
  await expect(page.locator("aside").getByText("Reads 34")).toBeVisible()
})

test("a test that uses the mouse counts down first", async ({ page }) => {
  await open(page, "screen/containers", "ready")
  await page.getByRole("button", { name: "Move one stack" }).click()
  await expect(page.getByText(/The test starts in/)).toBeVisible()
  await expect(page.getByText("Moved one stack from")).toBeVisible({
    timeout: 8000,
  })
})
