import { type Page } from "@playwright/test"
import { expect, test } from "./open"

/** The page as a real BotRunner serves it, with a simulated game (tests/fake_bot.py). One bot, so one test after the other. */
test.use({ baseURL: "http://localhost:5197" })
test.describe.configure({ mode: "default" })

const tell = (page: Page, what: string, data: object = {}) =>
  page.request.post(`http://localhost:5197/api/${what}`, {
    headers: { "X-MiniBot": "1" },
    data,
  })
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
  await tell(page, "stop")
  await tell(page, "done")
  await tell(page, "game", GAME)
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
  for (const name of ["Activities", "Screen", "History"]) {
    await page.getByRole("navigation").getByText(name).click()
    await expect(
      page.getByRole("heading", { name: `${name} isn't connected yet` })
    ).toBeVisible()
  }
})

test("the flow is the bot's and cannot be edited yet", async ({ page }) => {
  await page.goto("/#flow")
  await expect(page.getByText("Only to look at for now")).toBeVisible()
  await expect(page.getByRole("button", { name: "Add phase" })).toBeDisabled()
  await page.locator('[data-item="low_soul"]').first().click()
  await expect(page.getByLabel("Name").first()).toBeDisabled()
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

test("what blocks Start is listed", async ({ page }) => {
  const switches = (on: boolean) =>
    tell(page, "settings", {
      rune_enabled: on,
      food_enabled: on,
      timer_enabled: on,
    })
  await switches(false)
  await page.goto("/")
  await expect(
    page.getByRole("heading", { name: "1 thing to fix before you can start" })
  ).toBeVisible({ timeout: 8000 })
  await switches(true)
})
