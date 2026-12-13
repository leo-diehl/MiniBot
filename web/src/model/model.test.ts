import { hear, ignoring, talkOf, unansweredBy } from "./chat"
import { idle } from "./scenarios"
import { second } from "./session"
import { describe, expect, test } from "vitest"
import * as edits from "@/flow/edits"
import {
  type Flow,
  type Own,
  SENSORS,
  differences,
  has,
  hintsOf,
  phaseOf,
  problemsOf,
  ringOf,
  withBlock,
  withoutBlock,
} from "./flow"
import {
  type QuickNumber,
  QUICK,
  addBack,
  makeSimple,
  readNoBoots,
  readQuick,
  readTalk,
  secondsUntil,
  switchQuick,
  toldBy,
  writeNoBoots,
  writeQuick,
  writeTalk,
} from "./quick"
import { SPELLS, editedFlow, largeFlow, usualFlow, withTalk } from "./samples"
import { refusedMessages, sampleSetup } from "./setup"

const on = {
  cast: true,
  restock: true,
  boots: true,
  ring: true,
  food: true,
  listen: true,
}
const keys = Object.keys(QUICK) as QuickNumber[]
const fine = (flow: Flow) => expect(problemsOf(flow, SPELLS)).toEqual([])

test("the sample flows can run", () => {
  for (const flow of [
    usualFlow(),
    editedFlow(),
    largeFlow(),
    withTalk(usualFlow()),
  ])
    fine(flow)
})

describe("quick choices", () => {
  test.each(keys)("%s: write, switch off and on again", (key) => {
    const changed = writeQuick(withTalk(usualFlow()), key, 42)
    expect(readQuick(changed, key)).toMatchObject({ value: 42, on: true })
    const off = switchQuick(changed, key, false)
    expect(readQuick(off, key)).toMatchObject({ value: 42, on: false })
    expect(switchQuick(off, key, true)).toEqual(changed)
  })

  test.each(keys)("%s: a deleted rule can be put back", (key) => {
    const marks = QUICK[key].marks
    const usual = withTalk(usualFlow())
    const without = {
      ...usual,
      rules: usual.rules.filter((r) => !marks.includes(r.mark!)),
    }
    expect(readQuick(without, key).state).toBe("missing")
    expect(readQuick(addBack(without, key), key).state).toBe("in_step")
    fine(addBack(without, key))
  })

  test("a deleted phase comes back with a way out", () => {
    const without = edits.deletePhase(usualFlow(), "low_soul")
    const back = addBack(without, "rest_below")
    fine(back)
    const low = back.phases.find((p) => p.mark === "low_soul")!
    expect(back.rules.some((r) => r.from === low.id)).toBe(true)
  })

  test("a rule with more conditions is left alone until made simple", () => {
    const own = edits.setRule(usualFlow(), "soul_back", {
      when: [
        { sensor: "soul", op: ">=", value: 70 },
        { sensor: "mana", op: ">=", value: 900 },
      ],
    })
    expect(readQuick(own, "recover_at").state).toBe("own")
    expect(writeQuick(own, "recover_at", 50)).toEqual(own)
    expect(
      readQuick(makeSimple(own, "recover_at"), "recover_at")
    ).toMatchObject({ state: "in_step", value: 70 })
  })

  test("two different numbers are shown as two", () => {
    const flow = edits.setRule(usualFlow(), "wind_soul", {
      when: [{ sensor: "soul", op: ">=", value: 150 }],
    })
    expect(readQuick(flow, "wait_soul").state).toBe("two_values")
  })

  test("out of boots: end at once, and back to winding down", () => {
    const ends = writeNoBoots(usualFlow(), "end")
    expect(readNoBoots(ends)).toBe("end")
    fine(ends)
    expect(hintsOf(ends, on).map((h) => h.text)).toEqual([
      "Not used right now: Winding down.",
    ])
    expect(writeNoBoots(ends, "wind_down")).toEqual(usualFlow())
  })
})

describe("blocks", () => {
  const eat = { kind: "food" } as const
  test("go in by kind, in the order the bot runs them, and come out again", () => {
    const start = phaseOf(usualFlow(), "runemaking")!
    const without = withoutBlock(start, "food")
    expect(has(without, "food")).toBe(false)
    expect(withBlock(without, eat)).toEqual(start)
    const off = withBlock(start, { kind: "ring", keep: "off" })
    expect(off.blocks.map((b) => b.kind)).toEqual(
      start.blocks.map((b) => b.kind)
    )
    expect(ringOf(off)).toBe("off")
    expect(ringOf(withoutBlock(off, "ring"))).toBe("alone")
  })

  test("only here, and everywhere but the endings", () => {
    const only = edits.onlyIn(usualFlow(), "low_soul", eat)
    const eating = (f: Flow) =>
      f.phases.filter((p) => has(p, "food")).map((p) => p.id)
    expect(eating(only)).toEqual(["low_soul"])
    expect(edits.inEvery(only, eat)).toEqual(usualFlow())
    fine(only)
  })

  test("a cast block without a spell keeps the bot from starting", () => {
    const flow = edits.setBlock(usualFlow(), "low_soul", {
      kind: "cast",
      spell: null,
    })
    expect(problemsOf(flow, SPELLS).map((p) => p.text)).toEqual([
      "Low soul: choose the spell to cast.",
    ])
  })

  test("the changes are told in words", () => {
    let flow = edits.removeBlock(usualFlow(), "low_soul", eat)
    flow = edits.setBlock(flow, "low_soul", { kind: "ring", keep: "on" })
    expect(differences(usualFlow(), flow, SPELLS).map((d) => d.text)).toEqual([
      "Low soul: ring always on, no longer eats",
    ])
  })
})

describe("edits", () => {
  test("deleting a phase takes its rules along", () => {
    const flow = edits.deletePhase(usualFlow(), "low_soul")
    expect(
      flow.rules.filter((r) => [r.from, r.to].includes("low_soul"))
    ).toEqual([])
  })

  test("an ending casts nothing and leads nowhere", () => {
    const flow = edits.makeEnding(usualFlow(), "no_blanks")
    expect(phaseOf(flow, "no_blanks")!.blocks).toEqual([{ kind: "end" }])
    expect(flow.rules.filter((r) => r.from === "no_blanks")).toEqual([])
    fine(flow)
  })

  test("a copy gets its own name and rules, and quick choices ignore it", () => {
    const flow = edits.duplicatePhase(usualFlow(), "low_soul", "copy")
    const copy = phaseOf(flow, "copy")!
    expect(copy.label).toBe("Low soul 2")
    expect(copy.mark).toBeUndefined()
    expect(readQuick(flow, "recover_at").state).toBe("in_step")
    const ids = flow.rules.map((r) => r.id)
    expect(new Set(ids).size).toBe(ids.length)
  })

  test("rules move only among those of their own phase", () => {
    const flow = edits.placeRule(usualFlow(), "blanks_unread", 0)
    const of = (f: Flow, from: string) =>
      f.rules.filter((r) => r.from === from).map((r) => r.id)
    expect(of(flow, "no_blanks")[0]).toBe("blanks_unread")
    expect(of(flow, "no_blanks")).toHaveLength(4)
    for (const other of ["*", "runemaking", "winding_down"])
      expect(of(flow, other)).toEqual(of(usualFlow(), other))
  })

  test("another sensor gets a condition that fits it", () => {
    const number = { sensor: "soul", op: ">=", value: 5 } as const
    expect(edits.conditionFor("boots_out", number)).toMatchObject({
      op: "is",
      value: true,
    })
    const unreadable = {
      sensor: "soul",
      op: "unreadable",
      value: null,
    } as const
    expect(SENSORS.phase_minutes.readable).toBeFalsy()
    expect(edits.conditionFor("phase_minutes", unreadable).op).toBe(">=")
  })
})

test("messages that are spells or too long are refused", () => {
  expect(
    refusedMessages(`hi\nExura vita\n${"a".repeat(61)}`).map((r) => r.line)
  ).toEqual([2, 3])
})

test("who waits, and which messages belong to the talk that is on", () => {
  const at = (minutes: number, s = idle()) => ({
    ...s,
    mode: "running" as const,
    now: minutes * 60_000,
  })
  const say = (name: string, mine = false) => ({
    name,
    text: "hi",
    mine,
    private: false,
  })
  let s = hear(at(1), say("Tarn Hollis"))
  s = hear(at(2, s), say("Wick Amber"))
  expect(unansweredBy(s, "")).toEqual({
    names: ["Tarn Hollis", "Wick Amber"],
    since: 60_000,
  })
  expect(unansweredBy(s, "tarn hollis, Wick")?.names).toEqual(["Wick Amber"])
  expect(unansweredBy(s, ignoring("Tarn Hollis\n", "Wick Amber"))).toBeNull()
  s = hear(at(3, s), say("Orla Venn", true))
  expect(unansweredBy(s, "")).toBeNull()
  expect(talkOf(s)).toHaveLength(3)
  s = hear(at(30, s), say("Tarn Hollis"))
  expect(talkOf(s)).toHaveLength(1)
  expect(unansweredBy({ ...s, mode: "ended" }, "")).toBeNull()
})

describe("when someone writes", () => {
  const notice: Own = {
    id: "o1",
    kind: "notify",
    name: "Someone writes",
    hotkey: "",
    text: "x",
    when: [{ sensor: "written_to", op: "is", value: true }],
    every: null,
  }

  test("waiting for you is added, switched off and on again", () => {
    expect(readTalk(usualFlow())).toBe("show")
    expect(writeTalk(usualFlow(), "show", [])).toEqual(usualFlow())
    const waits = writeTalk(usualFlow(), "wait", [])
    expect(readTalk(waits)).toBe("wait")
    fine(waits)
    expect(waits.phases.map((p) => p.mark)).toEqual(
      withTalk(usualFlow()).phases.map((p) => p.mark)
    )
    const changed = writeQuick(waits, "no_answer", 7)
    const off = writeTalk(changed, "show", [])
    expect(readTalk(off)).toBe("show")
    fine(off)
    expect(hintsOf(off, on).map((h) => h.text)).toEqual([
      "Not used right now: Someone is talking.",
    ])
    expect(writeTalk(off, "wait", [])).toEqual(changed)
  })

  test("a notification about it comes along", () => {
    const other = { ...notice, id: "o2", when: [] }
    const waits = writeTalk(usualFlow(), "wait", [other, notice])
    expect(toldBy(waits, [other, notice])).toEqual([notice])
    expect(toldBy(waits, [{ ...notice, off: true }])).toEqual([])
    expect(problemsOf(waits, SPELLS, [other, notice])).toEqual([])
  })

  test("the rule back keeps that nobody may be waiting", () => {
    const flow = writeQuick(withTalk(usualFlow()), "quiet", 9)
    expect(flow.rules.find((r) => r.mark === "talk_over")!.when).toEqual([
      { sensor: "written_to", op: "is", value: false },
      { sensor: "quiet_minutes", op: ">=", value: 9 },
    ])
    expect(makeSimple(flow, "quiet")).toEqual(flow)
    expect(secondsUntil(flow, "quiet", 8)).toBe(60)
    expect(secondsUntil(flow, "quiet", undefined)).toBeNull()
    expect(
      secondsUntil(switchQuick(flow, "no_answer", false), "no_answer", 1)
    ).toBeNull()
  })

  const said = (mine: boolean) => ({
    name: mine ? "Orla Venn" : "Tarn Hollis",
    text: "hi",
    mine,
    private: false,
  })
  const flow = withTalk(usualFlow())
  const go = (s: ReturnType<typeof idle>, seconds: number) => {
    for (let i = 0; i < seconds; i++)
      s = second(s, flow, SPELLS, on, sampleSetup().every)
    return s
  }
  const start = { ...idle(), mode: "running" as const }

  test("the fake bot waits, and goes on after your answer", () => {
    let s = go(hear(go(start, 60), said(false)), 100)
    expect(s.phase).toBe("talking")
    s = go(hear(s, said(true)), 290)
    expect(s.phase).toBe("talking")
    expect(go(s, 15).phase).toBe("runemaking")
  })

  test("the fake bot logs out when you don't answer", () => {
    const s = go(hear(go(start, 60), said(false)), 125)
    expect([s.mode, s.ended?.title]).toEqual(["ended", "Nobody answered"])
  })
})
