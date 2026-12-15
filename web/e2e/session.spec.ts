import { choose, expect, open, state, test } from "./open"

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

test("somebody who writes is at the top until you answer", async ({ page }) => {
  await open(page, "flow", "working")
  const hear = (name: string, mine: boolean) =>
    page.evaluate(
      ([name, mine]) =>
        window.bot!.getState().hear({ name, mine, text: "hi", private: false }),
      [name, mine] as const
    )
  await hear("Tarn Hollis", false)
  await hear("Wick Amber", false)
  await page
    .getByRole("button", { name: "Tarn Hollis and Wick Amber are waiting" })
    .click()
  const talk = page.getByRole("region", { name: "Conversation" })
  await talk.getByRole("button", { name: "Ignore Tarn Hollis" }).click()
  await expect(talk.getByRole("heading")).toHaveText("Wick Amber is waiting")
  await page.getByRole("button", { name: "Undo" }).click()
  await expect(talk.getByRole("heading")).toContainText("are waiting")
  await hear("Orla Venn", true)
  await expect(talk.getByRole("heading")).toHaveText("You answered")
  await expect(page.getByRole("button", { name: /waiting/ })).toHaveCount(0)
})

test("someone writes: the bot waits, counts down and goes on", async ({
  page,
}) => {
  await open(page, "now", "talking")
  const talk = page.getByRole("region", { name: "Conversation" })
  await expect(talk).toContainText(/Without an answer it logs out in 1:\d\d/)
  await expect(
    page.getByRole("heading", { name: "Someone is talking" })
  ).toBeVisible()
  await page.evaluate(() =>
    window.bot!.getState().hear({
      name: "Orla Venn",
      text: "yes, hi",
      mine: true,
      private: false,
    })
  )
  await expect(talk).toContainText(/goes on in [45]:\d\d, if nobody writes/)
  // Sent the way the message came: nearby.
  await expect(talk.getByLabel("Answer to")).toContainText("Everybody nearby")
  const box = talk.getByLabel("Your answer")
  await box.fill("what's up?")
  await page.keyboard.press("Enter")
  await expect(talk.getByRole("button", { name: "Sending…" })).toBeVisible()
  await expect(talk).toContainText("what's up?")
  await expect(box).toHaveValue("")
  await page.evaluate(() => window.bot!.getState().setSpeed(60))
  await expect
    .poll(() => state(page, (s) => s.session.phase), { timeout: 15_000 })
    .toBe("runemaking")
})

test("when someone writes: chosen, changed and told on the phone", async ({
  page,
}) => {
  await open(page, "activities/listen", "ready")
  const part = page.getByRole("group", {
    name: "When someone writes to you",
  })
  await expect(part.getByText("Log out without")).toHaveCount(0)
  await choose(page, "When someone writes, the bot", "stops and waits for you")
  await part.getByLabel("Log out without an answer after min").fill("3")
  await page.keyboard.press("Enter")
  await part.getByRole("switch", { name: "Tell me on my phone" }).click()
  await expect(
    part.getByRole("button", { name: "Someone writes" })
  ).toBeVisible()
  const seen = await state(page, (s) => ({
    phase: s.inUse.phases.find((p) => p.mark === "talking"),
    when: s.inUse.rules.find((r) => r.mark === "not_answered")!.when,
    own: s.own[0].id,
  }))
  expect(seen.phase!.blocks).toEqual([{ kind: "notify", own: seen.own }])
  expect(seen.when[0].value).toBe(3)
  await choose(page, "When someone writes, the bot", "goes on working")
  await expect(part.getByText("Log out without")).toHaveCount(0)
})

test("a conversation can be ended at once, either way", async ({ page }) => {
  await open(page, "now", "talking")
  await page.getByRole("button", { name: "Go on now" }).click()
  await expect
    .poll(() => state(page, (s) => s.session.phase))
    .toBe("runemaking")
  await expect(page.getByRole("region", { name: "Conversation" })).toHaveCount(
    0
  )
  await page.evaluate(() => window.bot!.getState().load("talking"))
  await page.getByRole("button", { name: "Log out…" }).click()
  await page.getByRole("button", { name: "Cancel" }).click()
  await page.getByRole("button", { name: "Log out…" }).click()
  await page.getByRole("button", { name: "Log out", exact: true }).click()
  await expect(
    page.getByRole("heading", { name: "You ended it" })
  ).toBeVisible()
})

test("out of the game: log in now, or restart Tibia", async ({ page }) => {
  await open(page, "now", "away")
  const away = () => state(page, (s) => s.session.away?.text ?? null)
  await page.getByRole("button", { name: "Restart Tibia" }).click()
  await expect.poll(away).toBe("Restarting Tibia")
  await page.getByRole("button", { name: "Log in now" }).click()
  await expect.poll(away).toBe("Logging in")
  await expect.poll(away, { timeout: 8000 }).toBe(null)
  await expect(page.getByRole("button", { name: "Log in now" })).toHaveCount(0)
})
