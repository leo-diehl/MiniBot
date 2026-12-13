import { type Page, expect, test as base } from "@playwright/test"
import type { useStore } from "../src/state/store"

type Store = ReturnType<typeof useStore.getState>

/** A test fails when the page logs an error or a warning, whatever else it checks. */
export const test = base.extend<{ quietPage: void }>({
  quietPage: [
    async ({ page }, use) => {
      const said: string[] = []
      page.on("console", (m) => {
        // Chrome also logs it when the bot says no, which is an ordinary answer.
        if (["error", "warning"].includes(m.type()) && !/409/.test(m.text()))
          said.push(m.text())
      })
      page.on("pageerror", (e) => said.push(e.message))
      await use()
      expect(said).toEqual([])
    },
    { auto: true },
  ],
})
export { expect }

export async function open(page: Page, place: string, scenario: string) {
  await page.goto(`/?scenario=${scenario}#${place}`)
  await page.waitForFunction(() => !!window.bot)
  // The diagram measures its cards first.
  if (place.startsWith("flow")) await page.waitForTimeout(500)
}

/** Reads something from the state; retried by expect.poll. */
export const state = <T>(page: Page, read: (s: Store) => T): Promise<T> =>
  page.evaluate(
    // The function is sent as text, so it may only use its argument.
    (text) => (0, eval)(`(${text})`)(window.bot!.getState()) as never,
    read.toString()
  ) as Promise<T>

export async function choose(page: Page, label: string, option: string) {
  await page.getByLabel(label, { exact: true }).click()
  await page.getByRole("option", { name: option, exact: true }).click()
  await expect(page.getByRole("listbox")).toBeHidden()
}

/** In the panel of the phase that is open. */
export async function addBlock(page: Page, name: string) {
  await page.getByRole("button", { name: "Add block" }).click()
  await page.getByRole("menuitem", { name }).click()
}
