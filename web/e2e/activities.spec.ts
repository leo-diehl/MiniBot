import { choose, expect, open, state, test } from "./open"

test("add, edit and delete a spell", async ({ page }) => {
  await open(page, "activities/cast", "ready")
  const main = page.getByRole("main")
  await page.getByRole("button", { name: "Add spell" }).click()
  await page.getByLabel("Spell name").fill("Strong haste")
  await page.getByRole("button", { name: /^Strong haste: / }).click()
  await page.keyboard.press("F5")
  await expect(
    page.getByText("Also used by Sudden death").first()
  ).toBeVisible()
  await choose(page, "When to cast", "on a timer, every")
  expect(
    await state(page, (s) => [
      s.spells[2].hotkey,
      s.spells[2].every,
      s.spells[2].mana,
    ])
  ).toEqual(["F5", 30, null])
  await main.getByRole("button", { name: "Delete" }).click()
  await expect.poll(() => state(page, (s) => s.spells.length)).toBe(2)
  await page.getByRole("button", { name: "Undo" }).click()
  await expect.poll(() => state(page, (s) => s.spells.length)).toBe(3)
})

test("a spell in use can't be deleted", async ({ page }) => {
  await open(page, "activities/cast", "ready")
  const main = page.getByRole("main")
  await main
    .getByRole("button", { name: /^Invisible/ })
    .first()
    .click()
  await expect(page.getByLabel("Spell name")).toBeVisible()
  await expect(main.getByRole("button", { name: "Delete" })).toHaveCount(0)
})

test("foods change order by drag and by keyboard", async ({ page }) => {
  await open(page, "activities/food", "ready")
  const names = () => state(page, (s) => s.setup.foods.map((f) => f.name))
  const [a, b] = await names()
  const grips = page.getByRole("button", { name: /^Move / })
  const first = (await grips.nth(0).boundingBox())!
  const second = (await grips.nth(1).boundingBox())!
  await page.mouse.move(first.x + 8, first.y + 8)
  await page.mouse.down()
  await page.mouse.move(first.x + 8, second.y + 18, { steps: 8 })
  await page.mouse.up()
  await expect.poll(names).toEqual([b, a])
  await grips.nth(1).focus()
  await page.keyboard.press("Alt+ArrowUp")
  await expect.poll(names).toEqual([a, b])
})

test("a real spell is refused as a message", async ({ page }) => {
  await open(page, "activities/chat", "ready")
  await page.getByLabel("Messages, one per line").fill("hi\nexura vita")
  await expect(page.getByText(/Line 2/)).toBeVisible()
})
