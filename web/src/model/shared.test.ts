/** The same examples as tests/test_routine.py: the bot and the interface must decide them alike. */
import { expect, test } from "vitest"
import shared from "../../../tests/shared/flows.json"
import sensors from "../../../tests/shared/sensors.json"
import { type Flow, SENSORS, type Spell, problemsOf } from "./flow"
import { type Readings, nextRule } from "./session"

test("knows the same sensors as the bot", () => {
  expect(SENSORS).toEqual(sensors)
})

test.each(shared.problems)("can it run: $name", ({ flow, spells, ok }) => {
  const found = problemsOf(flow as Flow, spells as Spell[]).map((p) => p.text)
  // One fault per example, so it is also reported once.
  expect(found).toHaveLength(ok ? 0 : 1)
})

test.each(shared.runs)("which rule: $name", ({ flow: raw, steps, ...rest }) => {
  const flow = raw as Flow
  const off: string[] = rest.off
  const on = {
    cast: !off.includes("rune"),
    restock: !off.includes("restock"),
    boots: !off.includes("boots"),
  }
  let [phase, enteredAt] = [flow.initial, 0]
  let held: Record<string, number> = {}
  for (const { at, readings, phase: expected } of steps) {
    const now = at * 1000
    const next = nextRule(
      flow,
      phase,
      readings as Readings,
      held,
      now,
      enteredAt,
      on
    )
    held = next.held
    if (next.rule) [phase, enteredAt, held] = [next.rule.to!, now, {}]
    expect(phase, `at ${at} s`).toBe(expected)
  }
})
