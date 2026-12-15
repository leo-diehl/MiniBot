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

test("a block of your own: made, used, switched off, removed, deleted", async ({
  page,
}) => {
  await open(page, "activities", "ready")
  await page.getByRole("button", { name: "Hotkey", exact: true }).click()
  await page.getByLabel("Block name").fill("Utamo")
  await choose(page, "When to press it", "on a timer, every")
  await page.getByLabel("Seconds between presses").fill("180")
  await page.keyboard.press("Enter")
  await page.getByRole("button", { name: "Add to every phase" }).click()
  await expect(page.getByText(/Remove it there/)).toBeVisible()
  await expect
    .poll(() =>
      state(page, (s) => s.draft.phases.map((p) => p.blocks.some((b) => b.own)))
    )
    .toEqual([true, true, true, true, true, false])
  await page.getByRole("switch", { name: "Utamo" }).first().click()
  await expect.poll(() => state(page, (s) => s.own[0].off)).toBe(true)
  await page
    .getByRole("link", { name: "Flow" })
    .or(page.getByRole("button", { name: "Flow", exact: true }))
    .first()
    .click()
  await page
    .locator('[data-item="low_soul"]')
    .click({ position: { x: 60, y: 12 } })
  await expect(page.getByRole("region", { name: "Utamo" })).toContainText(
    "off everywhere"
  )
  for (let i = 0; i < 5; i++) await page.keyboard.press("Meta+z")
  await expect
    .poll(() =>
      state(page, (s) =>
        s.draft.phases.some((p) => p.blocks.some((b) => b.own))
      )
    )
    .toBe(false)
})

test("a notification: made, set, and also at the end of the session", async ({
  page,
}) => {
  await open(page, "activities", "ready")
  await page.getByRole("button", { name: "Notification", exact: true }).click()
  await expect(page.getByLabel("What it says")).toHaveValue(
    "Someone is talking to you"
  )
  await page.getByLabel("Block name").fill("Over")
  await page.getByLabel("What it says").fill("The session is over")
  await choose(page, "When to send it", "when the phase begins")
  await page.getByRole("switch", { name: "Urgent" }).click()
  await expect
    .poll(() => state(page, (s) => s.own[0]))
    .toMatchObject({ kind: "notify", when: [], urgent: false })
})

test("an ending takes a notification and nothing else", async ({ page }) => {
  await open(page, "flow/phase/end", "ready")
  await page.getByRole("button", { name: "Add block" }).click()
  await expect(page.getByRole("menuitem")).toHaveCount(1)
  await page.getByRole("menuitem", { name: /New notification/ }).click()
  const block = page.getByRole("region", { name: "Someone writes" })
  await expect(block).toContainText("when the session ends")
  // What follows the logout leaves it alone.
  await page.getByRole("switch", { name: "Train in bed" }).click()
  await expect
    .poll(() =>
      state(page, (s) =>
        s.draft.phases.find((p) => p.id === "end")!.blocks.map((b) => b.kind)
      )
    )
    .toEqual(["end", "notify"])
})

test("told on the phone when the character stays out of the game", async ({
  page,
}) => {
  await open(page, "activities/relog", "ready")
  const part = page.getByRole("group", {
    name: "When the character stays out of the game",
  })
  const minutes = part.getByLabel(/Minutes out of the game/)
  await expect(minutes).toBeDisabled()
  await part.getByRole("switch", { name: /Tell me on my phone/ }).click()
  await expect(minutes).toHaveValue("20")
  await minutes.fill("30")
  await page.keyboard.press("Enter")
  const seen = await state(page, (s) => ({
    own: s.own[0],
    phases: s.inUse.phases.map((p) => [
      p.blocks.some((b) => b.kind === "end"),
      p.blocks.some((b) => b.kind === "notify" && b.own === s.own[0].id),
    ]),
  }))
  expect(seen.own).toMatchObject({
    kind: "notify",
    name: "Out of the game",
    when: [{ sensor: "out_minutes", op: ">=", value: 30 }],
  })
  // In every phase, but an ending: once logged out on purpose, it's over.
  for (const [ends, told] of seen.phases) expect(told).toBe(!ends)
  await part.getByRole("switch", { name: /Tell me on my phone/ }).click()
  await expect
    .poll(() =>
      state(page, (s) =>
        s.inUse.phases.some((p) => p.blocks.some((b) => b.kind === "notify"))
      )
    )
    .toBe(false)
})
