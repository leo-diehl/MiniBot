import { addBlock, choose, expect, open, state, test } from "./open"

test.use({ viewport: { width: 1728, height: 1000 } })

test("add a phase, lead to it, apply", async ({ page }) => {
  await open(page, "flow", "working")
  await page.getByRole("button", { name: "Add phase" }).click()
  await expect(page.getByLabel("Phase name")).toBeFocused()
  await page.keyboard.type("Long rest")
  await expect
    .poll(() => state(page, (s) => s.draft.phases.map((p) => p.label)))
    .toContain("Long rest")
  await expect(
    page.getByRole("button", { name: /Fix 1 problem first/ })
  ).toBeDisabled()
  await page.getByRole("button", { name: "Add a rule to it" }).first().click()
  await page.getByLabel("Value for soul").fill("30")
  await page.keyboard.press("Enter")
  const apply = page.getByRole("button", { name: "Apply", exact: true })
  await expect(apply).toBeEnabled()
  expect(await state(page, (s) => s.inUse.phases.length)).toBe(6)
  await apply.click()
  await expect.poll(() => state(page, (s) => s.inUse.phases.length)).toBe(7)
})

test("quick choices write the flow, and ask before ending the session", async ({
  page,
}) => {
  await open(page, "flow", "working")
  await page.getByLabel("Back to runes at soul").fill("80")
  await page.keyboard.press("Enter")
  await expect(page.locator('[data-item="low_soul"]')).toContainText(
    "soul at least 80"
  )
  await page.getByLabel("End after min").fill("60")
  await page.keyboard.press("Enter")
  await expect(page.getByText("With 60 it ends now")).toBeVisible()
  await page.getByRole("button", { name: "Keep 240" }).click()
  expect(
    await state(
      page,
      (s) => s.inUse.rules.find((r) => r.mark === "session_end")!.when[0].value
    )
  ).toBe(240)
})

test("ending at once without boots leaves a flow that can run", async ({
  page,
}) => {
  await open(page, "now", "ready")
  await choose(page, "Out of soft boots, then", "End the session at once")
  await expect(
    page.getByRole("heading", { name: "Ready to start" })
  ).toBeVisible()
})

test("delete with the keyboard, undo", async ({ page }) => {
  await open(page, "flow", "working")
  const card = page.locator('[data-item="no_blanks"]')
  await card.click({ position: { x: 60, y: 12 } })
  await card.focus()
  await page.keyboard.press("Delete")
  await expect(page.getByText("Deleted Out of blanks")).toBeVisible()
  await page.keyboard.press("Meta+z")
  await expect(page.getByText("Deleted Out of blanks")).toHaveCount(0)
  expect(await state(page, (s) => s.draft === s.inUse)).toBe(true)
})

test("pull a line to another phase", async ({ page }) => {
  await open(page, "flow", "working")
  const from = (await page
    .locator('[data-id="winding_down"] .react-flow__handle.source')
    .boundingBox())!
  const to = (await page
    .locator('.react-flow__node[data-id="low_soul"]')
    .boundingBox())!
  await page.mouse.move(from.x + 3, from.y + 3)
  await page.mouse.down()
  await page.mouse.move(to.x + 50, to.y + 30, { steps: 8 })
  await page.mouse.up()
  await expect
    .poll(() =>
      state(
        page,
        (s) => `${s.draft.rules.at(-1)!.from} ${s.draft.rules.at(-1)!.to}`
      )
    )
    .toBe("winding_down low_soul")
})

test("reorder rules by dragging", async ({ page }) => {
  await open(page, "flow/phase/no_blanks", "working")
  const grips = page.getByRole("button", { name: "Drag to change the order" })
  const first = (await grips.nth(0).boundingBox())!
  const third = (await grips.nth(2).boundingBox())!
  await page.mouse.move(first.x + 8, first.y + 8)
  await page.mouse.down()
  await page.mouse.move(first.x + 8, third.y + 14, { steps: 10 })
  await page.mouse.up()
  await expect
    .poll(() =>
      state(page, (s) => s.draft.rules.find((r) => r.from === "no_blanks")!.id)
    )
    .not.toBe("blanks_back")
})

test("a phase can make its own spell, and become an ending", async ({
  page,
}) => {
  await open(page, "flow/phase/low_soul", "ready")
  await choose(page, "Spell", "New spell…")
  await expect(page.getByLabel("Spell name")).toBeVisible()
  await addBlock(page, "End the session")
  await expect(page.getByText("only notifications run")).toBeVisible()
  await expect(page.getByRole("region", { name: "Food" })).toHaveCount(0)
})

test("blocks go in and out of a phase, and into every phase", async ({
  page,
}) => {
  await open(page, "flow/phase/restocking", "ready")
  const blocks = async (id: string) =>
    (await state(page, (s) => s.draft.phases))
      .find((p) => p.id === id)!
      .blocks.map((b) => b.kind)
      .join(" ")
  expect(await blocks("restocking")).toBe("restock ring boots food")
  await addBlock(page, "Cast")
  await expect(
    page.getByText("Restocking: choose the spell to cast.").first()
  ).toBeVisible()
  await choose(page, "Spell", "Invisible")
  await expect
    .poll(() => blocks("restocking"))
    .toBe("restock cast ring boots food")
  await page.getByRole("button", { name: "More for Ring" }).click()
  await page.getByRole("menuitem", { name: "Remove" }).click()
  await expect.poll(() => blocks("restocking")).toBe("restock cast boots food")
  await addBlock(page, "Text")
  await page.getByRole("button", { name: "More for Text" }).click()
  await page.getByRole("menuitem", { name: "Only in this phase" }).click()
  await expect
    .poll(() => blocks("runemaking"))
    .toBe("cast ring boots food dance")
})

test("two endings keep their own bed and sleep", async ({ page }) => {
  await open(page, "flow/phase/winding_down", "ready")
  await addBlock(page, "End the session")
  await page.getByRole("switch", { name: "Put the Mac to sleep" }).click()
  await expect
    .poll(() =>
      state(page, (s) =>
        s.draft.phases
          .flatMap((p) => p.blocks.map((b) => ({ ...b, id: p.id })))
          .filter((b) => b.kind === "end")
          .map((b) => [b.id, !!b.bed, !!b.sleep])
      )
    )
    .toEqual([
      ["winding_down", false, true],
      ["end", true, false],
    ])
})

test("a rule can lead back to the phase before", async ({ page }) => {
  await open(page, "flow/rule/soul_back", "working")
  await choose(page, "Go to", "Back to the previous phase")
  await expect
    .poll(() =>
      state(page, (s) => s.draft.rules.find((r) => r.id === "soul_back")!.to)
    )
    .toBe("<")
  await expect(page.locator('[data-item="low_soul"]')).toContainText(
    "the previous phase"
  )
  await expect(
    page.getByRole("button", { name: "Apply", exact: true })
  ).toBeEnabled()
})

test("two ways from any phase that would take turns are noticed, and mended", async ({
  page,
}) => {
  await open(page, "flow", "ready")
  await page.evaluate(() => {
    const { edit } = window.bot!.getState()
    edit("another way", (f) => ({
      ...f,
      phases: [...f.phases, { id: "talk", label: "Talking", blocks: [] }],
      rules: [
        ...f.rules,
        {
          id: "wrote",
          from: "*",
          to: "talk",
          when: [{ sensor: "written_to", op: "is", value: true }],
        },
      ],
    }))
  })
  await page.getByRole("button", { name: "1 problem" }).click()
  await expect(
    page.getByText("Winding down and Talking would take turns", {
      exact: false,
    })
  ).toBeVisible()
  await page
    .getByRole("button", { name: /Let only its own rules lead out of/ })
    .click()
  await expect(page.getByRole("button", { name: "1 problem" })).toHaveCount(0)
})
