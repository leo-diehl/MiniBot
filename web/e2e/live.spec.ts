import { type Page } from "@playwright/test"
import { choose, expect, test } from "./open"

/** The page as the real App serves it, with a drawn game (tests/fake_bot.py). One bot, so one test after the other. */
test.use({ baseURL: "http://localhost:5197" })
test.describe.configure({ mode: "default" })

const answer = async (page: Page) =>
  (await page.request.get("http://localhost:5197/api/state")).json()
const tell = (page: Page, what: string, data: object = {}) =>
  page.request.post(`http://localhost:5197/api/${what}`, {
    headers: { "X-MiniBot": "1" },
    data,
  })
type Own = { hotkey: string }
type Issue = { text: string }
const GAME = { mana: 700, soul: 112, focused: true, refuses: false }

async function run(page: Page, game: object = {}) {
  await tell(page, "game", { ...GAME, ...game })
  await page.goto("/")
  await page.getByRole("button", { name: "Start" }).first().click()
  await expect(page.getByText(/Starting in/).first()).toBeVisible()
  await expect(page.getByRole("heading", { name: "Making runes" })).toBeVisible(
    { timeout: 10_000 }
  )
}

test.beforeEach(async ({ page }) => {
  await expect
    .poll(async () => (await tell(page, "reset")).status(), { timeout: 8000 })
    .toBe(200)
})

test("Start, a cast, low soul and Stop all come from the bot", async ({
  page,
}) => {
  await run(page, { mana: 1000, soul: 6 })
  await expect(page.getByText(/3 runes · 985 mana/)).toBeVisible()
  await expect(page.getByRole("heading", { name: "Low soul" })).toBeVisible()
  await expect(page.getByText("Making runes → Low soul").first()).toBeVisible()
  await page.getByRole("button", { name: "Stop" }).click()
  await expect(
    page.getByRole("heading", { name: "You stopped it" })
  ).toBeVisible()
  await page.getByRole("button", { name: "Done" }).click()
  await expect(
    page.getByRole("heading", { name: "Ready to start" })
  ).toBeVisible()
})

test("a countdown can be stopped", async ({ page }) => {
  await page.goto("/")
  await page.getByRole("button", { name: "Start" }).first().click()
  await page.getByRole("button", { name: "Stop" }).first().click()
  await expect(
    page.getByRole("heading", { name: "Ready to start" })
  ).toBeVisible()
})

test("Tibia behind another window: the page waits and can bring it back", async ({
  page,
}) => {
  await run(page)
  await tell(page, "game", { focused: false })
  await expect(page.getByText("Goes on when Tibia is in front")).toBeVisible()
  await page.getByRole("button", { name: "Switch to Tibia" }).first().click()
  await expect(page.getByText("Goes on when Tibia is in front")).toBeHidden()
})

test("a refused cast is told, with the next try", async ({ page }) => {
  await run(page, { mana: 1000, refuses: true })
  await expect(page.getByText("The game refused the cast").first()).toBeVisible(
    { timeout: 15_000 }
  )
  await expect(page.getByText(/Next try in/).first()).toBeVisible()
})

test("soul that can't be read is shown as such", async ({ page }) => {
  await run(page)
  await expect(page.getByText("112", { exact: true }).first()).toBeVisible()
  await tell(page, "game", { soul: null })
  await expect(page.getByText("Can't read")).toBeVisible()
  await expect(page.getByText(/last 112/)).toBeVisible()
})

test("a switch reaches the settings and survives a reload", async ({
  page,
}) => {
  await page.goto("/")
  const food = page.getByRole("switch", { name: "Food" })
  await expect(food).toBeChecked()
  await food.click()
  await expect(food).not.toBeChecked()
  await page.reload()
  await expect(food).not.toBeChecked()
  await food.click()
  await expect(food).toBeChecked()
})

test("nothing made up is shown beside the real bot", async ({ page }) => {
  await page.goto("/")
  await expect(
    page.getByRole("heading", { name: "Ready to start" })
  ).toBeVisible()
  for (const text of ["Prototype", "Last session", "Read just now"])
    await expect(page.getByText(text)).toHaveCount(0)
  await page.goto("/#history")
  await expect(page.getByText("No sessions yet")).toBeVisible()
})

// --- edits reach the bot

test("a quick choice and a flow edit are saved, and undo takes them back", async ({
  page,
}) => {
  await page.goto("/#flow/phase/low_soul")
  const name = page.getByLabel("Name").first()
  await name.fill("Resting a bit")
  await name.blur()
  const label = async () => (await answer(page)).flow.phases[1].label
  await expect.poll(label).toBe("Resting a bit")
  await page.reload()
  await expect(page.getByLabel("Name").first()).toHaveValue("Resting a bit")

  await page.goto("/#now")
  const limit = page.getByLabel("End after min")
  await limit.fill("90")
  await limit.press("Enter")
  const minutes = async () =>
    (await answer(page)).flow.rules.find(
      (r: { mark: string }) => r.mark === "session_end"
    ).when[0].value
  await expect.poll(minutes).toBe(90)
  await page.getByRole("navigation").getByText("Flow").click()
  await page.getByRole("button", { name: "Undo" }).click()
  await expect.poll(minutes).toBe(245)
})

test("while a session runs, flow edits wait for Apply", async ({ page }) => {
  await run(page)
  await page.goto("/#flow/phase/runemaking")
  const name = page.getByLabel("Name").first()
  await name.fill("Casting")
  await name.blur()
  await expect
    .poll(async () => (await answer(page)).draft?.phases[0].label)
    .toBe("Casting")
  expect((await answer(page)).flow.phases[0].label).toBe("Making runes")
  await page.reload()
  await page.getByRole("button", { name: /^Apply/ }).click()
  await expect
    .poll(async () => (await answer(page)).flow.phases[0].label)
    .toBe("Casting")
  expect((await answer(page)).draft).toBeNull()
  await page.goto("/#now")
  await expect(page.getByRole("heading", { name: "Casting" })).toBeVisible()
})

test("what is typed is not overwritten by the bot's answers", async ({
  page,
}) => {
  await page.goto("/#activities/chat")
  const text = page.getByLabel("Messages, one per line")
  await text.fill("")
  await text.pressSequentially("hello there\nbrb\nexura\nalmost done", {
    delay: 90,
  })
  await expect(text).toHaveValue("hello there\nbrb\nexura\nalmost done")
  await expect(page.getByText(/^Line 3: .*real spell/)).toBeVisible()
  expect((await answer(page)).setup.messages).toContain("almost done")
})

test("a save that is refused is told, and the bot's value comes back", async ({
  page,
}) => {
  await page.goto("/#activities/ring")
  await expect(page.getByRole("heading", { name: "Ring" })).toBeVisible()
  await page.route("**/api/save", (route) =>
    route.fulfill({ status: 409, json: { error: "Not saved: no" } })
  )
  const minutes = page.getByLabel("Stop replacing after minutes without a rune")
  const before = await minutes.inputValue()
  await minutes.fill("9")
  await minutes.press("Enter")
  await expect(page.getByText("Not saved: no")).toBeVisible()
  await expect(minutes).toHaveValue(before)
})

test("edits made while the bot is away arrive when it is back", async ({
  page,
}) => {
  await page.goto("/#activities/ring")
  await expect(page.getByRole("heading", { name: "Ring" })).toBeVisible()
  await page.route("**/api/**", (route) =>
    route.fulfill({ body: "not the bot" })
  )
  const minutes = page.getByLabel("Stop replacing after minutes without a rune")
  await minutes.fill("9")
  await minutes.press("Enter")
  await expect(page.getByRole("alert")).toContainText("hasn't answered")
  await page.unroute("**/api/**")
  await expect
    .poll(async () => (await answer(page)).setup.ringStall, { timeout: 8000 })
    .toBe(9)
  await expect(minutes).toHaveValue("9")
})

test("Start uses what was typed just before", async ({ page }) => {
  await page.goto("/#activities/cast")
  await page
    .getByRole("button", { name: /Sudden death/ })
    .first()
    .click()
  await page.getByRole("button", { name: /^Sudden death: / }).click()
  await page.keyboard.press("Shift+F5")
  await page.keyboard.press("Meta+Shift+Enter")
  await expect(page.getByText(/Starting in/).first()).toBeVisible()
  expect((await answer(page)).spells[0].hotkey).toBe("Shift+F5")
})

test("spells and foods can be added", async ({ page }) => {
  await page.goto("/#activities/cast")
  await page.getByRole("button", { name: "Add spell" }).click()
  await page.getByLabel("Spell name").fill("Haste")
  await expect
    .poll(async () => (await answer(page)).spells.at(-1).name)
    .toBe("Haste")
  await page.goto("/#activities/food")
  await page.getByRole("button", { name: "Add food" }).click()
  await page.getByLabel("Food name").last().fill("Ham")
  await expect
    .poll(async () => (await answer(page)).setup.foods.at(-1).name)
    .toBe("Ham")
})

test("a potion made in a phase is drunk by the bot", async ({ page }) => {
  await page.goto("/#flow/phase/runemaking")
  await page.getByRole("button", { name: "Add block" }).click()
  await page.getByRole("menuitem", { name: /New hotkey block/ }).click()
  const block = page.getByRole("region", { name: "Mana potion" })
  await block.getByRole("button", { name: /^Mana potion: / }).click()
  await page.keyboard.press("F5")
  await block.getByLabel("Value for mana").fill("600")
  await page.keyboard.press("Enter")
  await expect(block).toContainText("F5, when mana below 600")
  await expect
    .poll(async () => (await answer(page)).own.map((o: Own) => o.hotkey))
    .toEqual(["F5"])
  await run(page, { mana: 200 })
  await page.goto("/#activities")
  await expect(page.getByText(/When mana < 600/).first()).toBeVisible()
  await expect
    .poll(async () => (await answer(page)).session.mana, { timeout: 8000 })
    .toBeGreaterThanOrEqual(600)
})

test("an amulet slot is chosen on the screen, and put on", async ({ page }) => {
  await page.goto("/#activities")
  await page.getByRole("button", { name: "Equipment slot" }).click()
  await page.getByRole("button", { name: /^Amulet: / }).click()
  await page.keyboard.press("F6")
  await page.getByRole("button", { name: "Add to every phase" }).click()
  await expect
    .poll(async () => (await answer(page)).issues.map((i: Issue) => i.text))
    .toEqual(["Select the Amulet slot area."])
  await page.getByRole("button", { name: "Select", exact: true }).click()
  await expect(page.getByRole("heading", { name: "Amulet slot" })).toBeVisible()
  await page.getByRole("button", { name: "Draw the frame" }).click()
  const at = await onPicture(page)
  await page.mouse.move(...at(820, 120))
  await page.mouse.down()
  await page.mouse.move(...at(852, 152), { steps: 5 })
  await page.mouse.up()
  await page.getByRole("button", { name: "Keep this picture" }).click()
  await expect(
    page.locator("aside").getByText("The slot is empty", { exact: true })
  ).toBeVisible()
  await run(page, { mana: 100 })
  await expect
    .poll(
      async () =>
        (await answer(page)).session.events.map(
          (e: { text: string }) => e.text
        ),
      { timeout: 8000 }
    )
    .toContain("Amulet: equip attempt 1/3, pressed F6")
})

test("what somebody writes in the game shows under Listening", async ({
  page,
}) => {
  await tell(page, "switch", { name: "listen", on: true })
  await page.goto("/#activities/listen")
  await expect(page.getByText("Nobody wrote to you")).toBeVisible()
  await tell(page, "start")
  await expect
    .poll(async () => (await answer(page)).activities.listen.text, {
      timeout: 15_000, // after the countdown
    })
    .toBe("Nobody wrote to you")
  await tell(page, "game", { written: ["Tarn Hollis", "are you there?", true] })
  const messages = page.getByRole("list", { name: "Messages" })
  await expect(messages).toContainText("are you there?")
  // From any page to the conversation, and done with it.
  await page.getByRole("button", { name: "Tarn Hollis is waiting" }).click()
  const talk = page.getByRole("region", { name: "Conversation" })
  await expect(talk).toContainText("are you there?")
  await talk.getByRole("button", { name: "No answer needed" }).click()
  await expect(talk).toBeHidden()
  expect((await answer(page)).session.unanswered).toBeNull()
  await tell(page, "game", { written: ["Tarn Hollis", "hello?", false] })
  await talk.getByRole("button", { name: "Ignore Tarn Hollis" }).click()
  await expect(talk).toBeHidden()
  await expect
    .poll(async () => (await answer(page)).session.unanswered)
    .toBeNull()
  expect((await answer(page)).setup.ignoreNames).toBe("Tarn Hollis")
  await page.goto("/#activities/listen")
  await expect(page.getByLabel("Ignored names")).toHaveValue("Tarn Hollis")
  // It stays with the session.
  await tell(page, "stop")
  await page.goto("/#history")
  await page.getByRole("row").nth(1).click()
  await page.getByRole("button", { name: "Messages" }).click()
  await expect(messages).toContainText("are you there?")
})

test("the bot stops when someone writes, and goes nowhere until you are done", async ({
  page,
}) => {
  await tell(page, "switch", { name: "listen", on: true })
  await page.goto("/#activities/listen")
  await choose(page, "When someone writes, the bot", "stops and waits for you")
  await expect
    .poll(async () =>
      (await answer(page)).flow.phases.some(
        (p: { mark?: string }) => p.mark === "talking"
      )
    )
    .toBe(true)
  // First in a made-up game.
  await page.goto("/#flow")
  await page.getByRole("button", { name: "Dry run" }).click()
  const dialog = page.getByRole("dialog")
  await dialog.getByLabel("Someone writes after").fill("10")
  await page.keyboard.press("Tab")
  await dialog.getByRole("button", { name: "Run", exact: true }).click()
  await expect(dialog.getByRole("region", { name: "Result" })).toContainText(
    "Ends after 12 min",
    { timeout: 30_000 }
  )
  await page.keyboard.press("Escape")
  // Then in the real one.
  await tell(page, "start")
  await expect
    .poll(async () => (await answer(page)).activities.listen.text, {
      timeout: 15_000,
    })
    .toBe("Nobody wrote to you")
  await tell(page, "game", { written: ["Tarn Hollis", "are you there?", true] })
  await page.goto("/#now")
  const talk = page.getByRole("region", { name: "Conversation" })
  await expect(talk).toContainText(/Without an answer it logs out in 1:\d\d/)
  expect((await answer(page)).session.phase).toBe("talking")
  // Half-typed text of yours is in the way.
  await tell(page, "game", { draft: "selling bl" })
  await expect(talk.getByLabel("Answer to")).toContainText("Only Tarn Hollis")
  await talk.getByLabel("Your answer").fill("yes, it’s me")
  await talk.getByRole("button", { name: "Send" }).click()
  await expect(talk.getByRole("alert")).toContainText("selling bl")
  await talk.getByRole("button", { name: "Erase it and send mine" }).click()
  await expect(talk.getByLabel("Your answer")).toHaveValue("", {
    timeout: 15_000,
  })
  await expect(talk).toContainText("yes, it's me")
  await expect(talk).toContainText(/goes on in [45]:\d\d, if nobody writes/)
  await talk.getByRole("button", { name: "Go on now" }).click()
  await expect
    .poll(async () => (await answer(page)).session.phase)
    .toBe("runemaking")
  await tell(page, "stop")
})

test("a notification needs your keys, and can be tried", async ({ page }) => {
  await tell(page, "game", { keys: false })
  await page.goto("/#activities")
  await page.getByRole("button", { name: "Notification", exact: true }).click()
  const setup = page.getByRole("region", { name: "Set up Pushover" })
  await expect(setup).toContainText("-a token -w")
  await page.getByRole("button", { name: "Send a test" }).click()
  await expect(page.getByText(/keys are not in the Keychain/)).toBeVisible()
  await tell(page, "game", { keys: true })
  await expect(setup).toBeHidden()
  await page.getByRole("button", { name: "Send a test" }).click()
  await expect(page.getByText("Sent. Is it on your phone?")).toBeVisible()
})

test("a dry run shows how the session would go", async ({ page }) => {
  await page.goto("/#flow")
  await page.getByRole("button", { name: "Dry run" }).click()
  const dialog = page.getByRole("dialog")
  await dialog.getByLabel("Soul", { exact: true }).fill("20")
  await page.keyboard.press("Tab")
  await dialog.getByRole("button", { name: "Run", exact: true }).click()
  const result = dialog.getByRole("region", { name: "Result" })
  await expect(result).toContainText("Ends after 4 h 5 min", {
    timeout: 30_000,
  })
  await expect(result.getByRole("listitem").nth(1)).toContainText("Low soul")
  await expect(result.getByRole("listitem").last()).toContainText(
    "Session time reached"
  )
  // Nothing of it reached the game, the log or the session.
  const { session } = await answer(page)
  expect(session.mode).toBe("idle")
})

// --- the screen

test.describe("on a phone", () => {
  test.use({ viewport: { width: 390, height: 844 }, hasTouch: true })
  test("control: tap, hold, keep Cmd held, and type", async ({ page }) => {
    await page.goto("/#screen")
    const game = page.getByRole("region", { name: "Tibia" })
    const picture = game.getByRole("img", { name: "Tibia" })
    await expect(picture).toBeVisible()
    const told = async () =>
      (await (await tell(page, "told")).json()) as {
        clicks: [number, number, string, string[]][]
        pressed: string[]
        draft: string
      }
    await picture.tap({ position: { x: 100, y: 100 } })
    expect((await told()).clicks).toEqual([]) // only watching

    await game.getByRole("button", { name: "Control" }).click()
    await game.getByRole("button", { name: "Leave full screen" }).click()
    await game.getByRole("button", { name: "Zoom out" }).click()
    const box = (await picture.boundingBox())!
    const middle = { x: box.width / 2, y: box.height / 4 }
    await picture.tap({ position: middle })
    await expect.poll(async () => (await told()).clicks.length).toBe(1)
    const [x, y, button, held] = (await told()).clicks[0]
    expect(Math.abs(x - 500)).toBeLessThan(5)
    expect(Math.abs(y - 175)).toBeLessThan(5)
    expect([button, held]).toEqual(["left", []])

    const cmd = game.getByRole("button", { name: "⌘ Cmd" })
    await cmd.click()
    await expect(cmd).toHaveAttribute("aria-pressed", "true")
    const touch = await page.context().newCDPSession(page)
    const finger = { x: box.x + middle.x, y: box.y + middle.y }
    await touch.send("Input.dispatchTouchEvent", {
      type: "touchStart",
      touchPoints: [finger],
    })
    await page.waitForTimeout(700)
    await touch.send("Input.dispatchTouchEvent", {
      type: "touchEnd",
      touchPoints: [],
    })
    await page.waitForTimeout(300)
    const { clicks } = await told()
    expect(clicks.map((c) => c.slice(2))).toEqual([
      ["left", []],
      ["right", ["command"]],
    ])
    await game.getByRole("button", { name: "Left", exact: true }).click()
    await game.getByRole("button", { name: "Up", exact: true }).click()
    await cmd.click()
    await game.getByRole("button", { name: "Down", exact: true }).click()
    await expect
      .poll(async () => (await told()).pressed)
      .toEqual(["command+left", "command+up", "down"])

    const text = game.getByLabel("Text for the game")
    await text.fill("hi there")
    await game.getByRole("button", { name: "Type" }).click()
    await expect(text).toHaveValue("")
    expect((await told()).draft).toBe("hi there")
    await page.screenshot({ path: "test-results/control-phone.png" })
  })

  test("control like a mobile game: on its side, with two thumbs", async ({
    page,
  }) => {
    await page.goto("/#screen")
    const game = page.getByRole("region", { name: "Tibia" })
    const picture = game.getByRole("img", { name: "Tibia" })
    await expect(picture).toBeVisible()
    await game.getByRole("button", { name: "Control" }).click()
    const told = async () =>
      (await (await tell(page, "told")).json()) as {
        clicks: [number, number, string, string[]][]
        pressed: string[]
        draft: string
      }
    const key = (name: string) =>
      game.getByRole("button", { name, exact: true })
    const middle = async (what: ReturnType<typeof key>) => {
      const b = (await what.boundingBox())!
      return { x: b.x + b.width / 2, y: b.y + b.height / 2 }
    }
    const touch = await page.context().newCDPSession(page)
    type Finger = { x: number; y: number; id: number }
    const fingers = (type: string, touchPoints: Finger[]) =>
      touch.send("Input.dispatchTouchEvent", {
        type: type as "touchStart",
        touchPoints,
      })

    // Upright: drawn on its side, and a tap still lands where it should.
    await expect
      .poll(async () => {
        const b = (await picture.boundingBox())!
        return b.height > b.width && b.width > 380
      })
      .toBe(true)
    await page.screenshot({ path: "test-results/pad-turned.png" })
    let b = (await picture.boundingBox())!
    await page.touchscreen.tap(b.x + b.width * 0.6, b.y + b.height * 0.5)
    await expect.poll(async () => (await told()).clicks.length).toBe(1)
    const [x, y] = (await told()).clicks[0]
    expect(Math.abs(x - 500)).toBeLessThan(5)
    expect(Math.abs(y - 280)).toBeLessThan(5)

    await page.setViewportSize({ width: 844, height: 390 })
    await expect
      .poll(async () => Math.round((await picture.boundingBox())!.height))
      .toBe(390)
    await page.screenshot({ path: "test-results/pad.png" })

    // The right thumb stays on Cmd while the left one turns and taps.
    const cmd = { ...(await middle(key("⌘ Cmd"))), id: 1 }
    const left = { ...(await middle(key("Left"))), id: 2 }
    b = (await picture.boundingBox())!
    const spot = { x: b.x + b.width / 2, y: b.y + b.height / 2, id: 2 }
    await fingers("touchStart", [cmd])
    await fingers("touchStart", [cmd, left])
    await fingers("touchEnd", [left]) // the finger that is lifted
    await page.waitForTimeout(400)
    await fingers("touchStart", [cmd, spot])
    await fingers("touchEnd", [spot])
    await expect.poll(async () => (await told()).clicks.length).toBe(2)
    await expect(key("⌘ Cmd")).toHaveAttribute("aria-pressed", "true")
    await fingers("touchEnd", [])
    await expect(key("⌘ Cmd")).toHaveAttribute("aria-pressed", "false")
    expect((await told()).pressed).toEqual(["command+left"])
    expect((await told()).clicks[1]).toEqual([500, 350, "left", ["command"]])

    // A tap keeps it held; an arrow goes on while the finger is on it, and stops with it.
    await key("⌘ Cmd").tap()
    await expect(key("⌘ Cmd")).toHaveAttribute("aria-pressed", "true")
    await key("⌘ Cmd").tap()
    await expect(key("⌘ Cmd")).toHaveAttribute("aria-pressed", "false")
    await fingers("touchStart", [left])
    await page.waitForTimeout(1000)
    await fingers("touchEnd", [])
    await page.waitForTimeout(200)
    const steps = (await told()).pressed.length
    expect(steps).toBeGreaterThan(3)
    expect((await told()).pressed.slice(1).every((k) => k === "left")).toBe(
      true
    )
    await page.waitForTimeout(400)
    expect((await told()).pressed.length).toBe(steps)

    await key("Write").tap()
    const text = game.getByLabel("Text for the game")
    await expect(text).toBeFocused()
    await page.keyboard.type("hello")
    await page.screenshot({ path: "test-results/pad-writing.png" })
    await page.keyboard.press("Enter")
    await expect(text).toHaveValue("")
    expect((await told()).draft).toBe("hello")

    await key("Hide the keys").tap()
    await expect(key("Left")).toHaveCount(0)
    await key("Leave full screen").tap()
    await expect(key("Full screen")).toBeVisible()
  })

  test("the game is watched, swiped over and made to fill the screen", async ({
    page,
  }) => {
    await page.goto("/#screen")
    const game = page.getByRole("region", { name: "Tibia" })
    const picture = game.getByRole("img", { name: "Tibia" })
    await expect(picture).toBeVisible()
    await expect(game.getByText(/Live/)).toBeVisible()
    const first = await picture.getAttribute("src")
    await expect(picture).not.toHaveAttribute("src", first!, { timeout: 8000 })
    const box = game.getByLabel(/Swipe to move/)
    const reach = () => box.evaluate((e) => e.scrollWidth - e.clientWidth)
    expect(await reach()).toBeGreaterThan(100)
    await box.evaluate((e) => e.scrollTo(150, 0))
    await page.waitForTimeout(2500)
    expect(await box.evaluate((e) => e.scrollLeft)).toBe(150) // a new picture does not move it
    await game.getByRole("button", { name: "Zoom out" }).click()
    await expect.poll(reach).toBe(0)
    await game.getByRole("button", { name: "Full screen" }).click()
    await expect.poll(async () => (await game.boundingBox())!.height).toBe(844)
    await game.getByRole("button", { name: "Leave full screen" }).click()
    await game.getByRole("button", { name: "Pause" }).click()
    await expect(game.getByText(/Paused/)).toBeVisible()
    await page.getByRole("button", { name: /^Empty ring slot/ }).click()
    await expect(
      page.getByRole("button", { name: "New picture" })
    ).toBeVisible()
  })
})

/** Where a point of the game window is on the page. */
async function onPicture(page: Page) {
  const box = (await page.getByRole("application").boundingBox())!
  const z = Math.min(box.width / 1000, box.height / 700)
  return (x: number, y: number) =>
    [
      box.x + (box.width - 1000 * z) / 2 + x * z,
      box.y + (box.height - 700 * z) / 2 + y * z,
    ] as const
}

test("select an area on the real picture, and move it", async ({ page }) => {
  await page.goto("/#screen")
  await expect(page.getByText("Reads 112")).toBeVisible()
  await page.getByRole("button", { name: /^Free capacity/ }).click()
  await page.getByRole("button", { name: "Draw the frame" }).click()
  const at = await onPicture(page)
  await page.mouse.move(...at(870, 98))
  await page.mouse.down()
  await page.mouse.move(...at(903, 115), { steps: 5 })
  await page.mouse.up()
  const panel = page.locator("aside")
  await expect(panel.getByText("Reads 400")).toBeVisible()
  await page.getByRole("application").focus()
  for (let i = 0; i < 12; i++) await page.keyboard.press("ArrowRight")
  await expect(panel.getByText("Reads 400")).toHaveCount(0)
  const { x } = (await answer(page)).screen.areas.capacity
  expect(x).toBeGreaterThan(878)
  for (let i = 0; i < 12; i++) await page.keyboard.press("Meta+z")
  await expect(panel.getByText("Reads 400")).toBeVisible()
})

test("what blocks Start leads to its fix: the ring slot", async ({ page }) => {
  await tell(page, "switch", { name: "ring", on: true })
  await page.goto("/")
  await expect(
    page.getByRole("heading", { name: "1 thing to fix before you can start" })
  ).toBeVisible()
  await page.getByRole("button", { name: "Select it" }).click()
  await page.getByRole("button", { name: "Draw the frame" }).click()
  const at = await onPicture(page)
  await page.mouse.move(...at(860, 120))
  await page.mouse.down()
  await page.mouse.move(...at(892, 152), { steps: 4 })
  await page.mouse.up()
  await expect(
    page.getByText("Keep a picture of the empty slot here").first()
  ).toBeVisible()
  await page.getByRole("button", { name: "Keep this picture" }).click()
  await expect(
    page.locator("aside").getByText("The slot is empty")
  ).toBeVisible()
  await page.getByRole("navigation").getByText("Now").click()
  await expect(
    page.getByRole("heading", { name: "Ready to start" })
  ).toBeVisible()
})

test("rings that did not go on can be tried again at once", async ({
  page,
}) => {
  test.setTimeout(60_000)
  await tell(page, "picture")
  await tell(page, "area", {
    id: "ring",
    area: { x: 860, y: 120, w: 32, h: 32 },
  })
  await tell(page, "keep", { id: "ring" })
  await tell(page, "switch", { name: "ring", on: true })
  await run(page, { rings: false })
  await page.goto("/#activities/ring")
  const again = page.getByRole("button", { name: "Try now" })
  await expect(again).toBeVisible({ timeout: 40_000 })
  await tell(page, "game", { rings: true })
  await again.click()
  await expect(again).toBeHidden({ timeout: 15_000 })
})

test("digits are taught from the picture", async ({ page }) => {
  await tell(page, "game", { food: 47 })
  await tell(page, "picture")
  await tell(page, "area", {
    id: "food_food1",
    area: { x: 20, y: 660, w: 20, h: 12 },
  })
  await page.goto("/#screen/food_food1")
  await expect(page.getByText(/^Still to teach/)).toBeVisible()
  await page.getByLabel("What does it say?").fill("4")
  await page.getByRole("button", { name: "Teach" }).click()
  await expect(page.getByText(/2 digits to see/)).toBeVisible()
  await page.getByLabel("What does it say?").fill("47")
  await page.getByRole("button", { name: "Teach" }).click()
  await expect(page.locator("aside").getByText("Reads 47")).toBeVisible()
})

test("containers get their roles, and one stack is moved as a test", async ({
  page,
}) => {
  await tell(page, "picture")
  await tell(page, "area", {
    id: "capacity",
    area: { x: 872, y: 100, w: 28, h: 12 },
  })
  await page.goto("/#screen/containers")
  await choose(page, "Role of Container 1", "Deposit")
  await choose(page, "Role of Container 2", "Supply")
  await expect(page.getByText("Still needed: a work bag").first()).toBeVisible()
  await choose(page, "Role of Container 3", "Work bag")
  await page.getByRole("button", { name: "Move one stack" }).click()
  await expect(page.getByText(/The test starts in/)).toBeVisible()
  await expect(page.getByText(/and it arrived/)).toBeVisible({
    timeout: 12_000,
  })
})

test("another window size: the old areas are offered and confirmed", async ({
  page,
}) => {
  await page.goto("/")
  await tell(page, "game", { size: [1200, 800] })
  await page.goto("/")
  await expect(page.getByText("Check where the mana is now.")).toBeVisible({
    timeout: 15_000,
  })
  await expect(
    page.getByText("Your areas for 1000 × 700 are kept")
  ).toBeVisible()
  await expect(
    page.getByRole("heading", { name: /^2 things to fix/ })
  ).toBeVisible({
    timeout: 12_000,
  })
  await page.getByRole("navigation").getByText("Screen").click()
  const guesses = async () =>
    Object.values((await answer(page)).screen.areas).filter(
      (a) => (a as { guess?: boolean } | null)?.guess
    ).length
  await expect.poll(guesses).toBeGreaterThan(0) // with the first picture
  await page.getByRole("button", { name: "Do them one by one" }).click()
  while (await guesses()) {
    const before = await guesses()
    await page.getByRole("button", { name: "Yes, use it" }).click()
    await expect.poll(guesses).toBe(before - 1)
  }
  expect((await answer(page)).issues).toEqual([])
})

test("without Tibia there is no picture, but a way to try again", async ({
  page,
}) => {
  await tell(page, "game", { open: false })
  await page.goto("/#screen")
  await expect(page.getByText(/Tibia is not open/)).toBeVisible()
  await tell(page, "game", { open: true })
  await page.getByRole("button", { name: "Try again" }).click()
  await expect(page.getByText("Reads 112")).toBeVisible()
})

// --- history

test("a session and its incident are in History, with log and picture", async ({
  page,
}) => {
  await page.goto("/")
  await expect(
    page.getByRole("heading", { name: "Ready to start" })
  ).toBeVisible()
  await run(page, { mana: 1000 })
  await expect(page.getByText(/3 runes/).first()).toBeVisible()
  await tell(page, "incident", {
    kind: "rings_paused",
    title: "Rings paused: no ring arrived",
  })
  await page.getByRole("button", { name: "Stop" }).click()
  await page.getByRole("button", { name: "Done" }).click()
  await expect(page.getByText(/^Last session: Today/)).toBeVisible()
  const history = page.getByRole("navigation").getByText("History")
  await expect(page.getByText("new incidents")).toHaveCount(1)
  await history.click()
  await page.getByRole("button", { name: /^Today/ }).click()
  await expect(
    page.getByRole("heading", { name: "You stopped it" })
  ).toBeVisible()
  await page.getByRole("button", { name: "Log", exact: true }).click()
  await expect(page.getByRole("log")).toContainText("Runes: pressed F11")
  await page.goto("/#history/incidents")
  await page.getByRole("button", { name: /Rings paused/ }).click()
  await expect(page.getByText(/Three tries to put a ring on/)).toBeVisible()
  const shot = page.getByAltText("The game window at that moment")
  await expect
    .poll(() => shot.evaluate((i: HTMLImageElement) => i.naturalWidth))
    .toBe(1000)
  await page.getByRole("button", { name: "Show the session" }).click()
  await expect(
    page.getByRole("heading", { name: "You stopped it" })
  ).toBeVisible()
  await page.reload()
  await expect(page.getByText("new incidents")).toHaveCount(0)
})

test("a bot that went away is said, and it goes on when it is back", async ({
  page,
}) => {
  await page.goto("/")
  await expect(
    page.getByRole("heading", { name: "Ready to start" })
  ).toBeVisible()
  await page.route("**/api/state", (route) =>
    route.fulfill({ body: "not the bot" })
  )
  await expect(page.getByRole("alert")).toContainText("hasn't answered")
  await page.unroute("**/api/state")
  await expect(page.getByRole("alert")).toHaveCount(0)
})

test("nothing switched on is told, with the place to fix it", async ({
  page,
}) => {
  await tell(page, "reset", { rune_enabled: false, food_enabled: false })
  await page.goto("/")
  await expect(page.getByText("Switch on at least one activity.")).toBeVisible()
  await page.getByRole("button", { name: "Start" }).first().click()
  await expect(page.getByText(/Starting in/)).toHaveCount(0)
  await page
    .getByRole("main")
    .getByRole("button", { name: "Show" })
    .last()
    .click()
  await page.getByRole("switch", { name: "Casting" }).first().click()
  await page.getByRole("navigation").getByText("Now").click()
  await expect(
    page.getByRole("heading", { name: "Ready to start" })
  ).toBeVisible()
})

test("control with a mouse and a keyboard", async ({ page }) => {
  await page.goto("/#screen")
  await page.getByRole("button", { name: "Live game" }).click()
  const game = page.getByRole("region", { name: "Tibia" })
  const picture = game.getByRole("img", { name: "Tibia" })
  await game.getByRole("button", { name: "Control" }).click()
  await picture.click({ button: "right", modifiers: ["Meta"] })
  await picture.click()
  await page.keyboard.press("Meta+ArrowLeft")
  await page.keyboard.press("Escape")
  const told = async () => (await tell(page, "told")).json()
  // Several pictures a second while you control it, and only then.
  let asked = 0
  page.on("request", (r) => r.url().includes("/api/view") && asked++)
  await page.waitForTimeout(2000)
  expect(asked).toBeGreaterThan(6)
  await game.getByRole("button", { name: "Control" }).click()
  await page.waitForTimeout(500)
  asked = 0
  await page.waitForTimeout(3000)
  expect(asked).toBeLessThan(3)
  await game.getByRole("button", { name: "Control" }).click()
  await expect
    .poll(async () => (await told()).pressed)
    .toEqual(["command+left", "escape"])
  expect((await told()).clicks.map((c: unknown[]) => c.slice(2))).toEqual([
    ["right", ["command"]],
    ["left", []],
  ])
  await page.screenshot({ path: "test-results/control-desktop.png" })
  await tell(page, "game", { focused: false })
  await page.getByRole("button", { name: "Set areas" }).click()
  await expect(page.getByRole("button", { name: "Live game" })).toBeVisible()
})
