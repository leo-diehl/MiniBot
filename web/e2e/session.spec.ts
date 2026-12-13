import { expect, open, state, test } from "./open"

test("Start counts down, then runs", async ({ page }) => {
  await open(page, "now", "ready")
  await page.getByRole("button", { name: "Start" }).first().click()
  await expect(page.getByText(/Starting in/).first()).toBeVisible()
  await expect
    .poll(() => state(page, (s) => s.session.mode), { timeout: 10_000 })
    .toBe("running")
})

test("Start leads to the first thing to fix", async ({ page }) => {
  await open(page, "now", "blocked")
  await page.getByRole("button", { name: "Start" }).first().click()
  await expect(
    page.getByRole("button", { name: "Select it" }).first()
  ).toBeFocused()
})

test("Cmd . stops", async ({ page }) => {
  await open(page, "now", "working")
  await page.keyboard.press("Meta+.")
  await expect(
    page.getByRole("heading", { name: "You stopped it" })
  ).toBeVisible()
})

test("a session follows its flow and ends by itself", async ({ page }) => {
  await open(page, "now", "working")
  const phases = await page.evaluate(() => {
    const { setSpeed, tick } = window.bot!.getState()
    setSpeed(0)
    for (let i = 0; i < 9000; i++) tick()
    return window.bot!.getState().session.track.map((t) => t.label)
  })
  expect(phases).toContain("Low soul")
  expect(phases).toContain("Restocking")
  await expect(
    page.getByRole("heading", { name: "Session time reached" })
  ).toBeVisible()
})

test("a timer spell is cast every so often, without needing mana", async ({
  page,
}) => {
  await open(page, "now", "working")
  const casts = await page.evaluate(() => {
    const bot = window.bot!.getState()
    bot.setSpeed(0)
    bot.setSpell("sd", { mana: null, every: 60, soul: 0 })
    const before = window.bot!.getState().session.casts
    for (let i = 0; i < 601; i++) bot.tick()
    return window.bot!.getState().session.casts - before
  })
  expect(casts).toBeGreaterThanOrEqual(10)
  expect(casts).toBeLessThanOrEqual(11)
  await expect(page.getByText(/Next cast in/)).toBeVisible()
})

test("Back goes to the page before", async ({ page }) => {
  await open(page, "now", "working")
  await page.keyboard.press("Meta+k")
  await expect(
    page.getByPlaceholder("Find a page, phase or rule")
  ).toBeFocused()
  await page.keyboard.type("soul area")
  await page.keyboard.press("Enter")
  await expect.poll(() => state(page, (s) => s.page)).toBe("screen")
  await page.goBack()
  await expect.poll(() => state(page, (s) => s.page)).toBe("now")
})
