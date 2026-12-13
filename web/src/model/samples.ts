/** Sample flows and spells (spec 11.1, 11.2). */

import {
  type BlockKind,
  type Condition,
  type Flow,
  type Mark,
  type Phase,
  type Ring,
  type Rule,
  type Spell,
  ANY,
  BACK,
  isEnd,
} from "./flow"

export const SPELLS: Spell[] = [
  {
    id: "sd",
    name: "Sudden death",
    hotkey: "F5",
    mana: 985,
    every: null,
    soul: 5,
    makesRune: true,
  },
  {
    id: "invisible",
    name: "Invisible",
    hotkey: "F7",
    mana: 440,
    every: null,
    soul: 0,
    makesRune: false,
  },
]

/** A phase as a form: what is not said is as usual. */
const phase = (
  id: string,
  label: string,
  {
    mark,
    minStay,
    spell,
    ring = "with_runes",
    boots = "on",
    without = [],
    restock,
  }: {
    mark?: Mark
    minStay?: number
    spell?: string
    ring?: Ring
    boots?: "on" | "off"
    without?: BlockKind[]
    restock?: boolean
  } = {}
): Phase => ({
  id,
  label,
  ...(mark && { mark }),
  ...(minStay && { minStay }),
  blocks: [
    ...(restock ? [{ kind: "restock" } as const] : []),
    ...(spell ? [{ kind: "cast", spell } as const] : []),
    ...(ring === "alone" ? [] : [{ kind: "ring", keep: ring } as const]),
    { kind: "boots", keep: boots } as const,
    ...(["food", "dance", "chat"] as const)
      .filter((kind) => !without.includes(kind))
      .map((kind) => ({ kind })),
  ],
})
const below = (sensor: Condition["sensor"], value: number): Condition => ({
  sensor,
  op: "<",
  value,
})
const least = (sensor: Condition["sensor"], value: number): Condition => ({
  sensor,
  op: ">=",
  value,
})
const yes = (sensor: Condition["sensor"]): Condition => ({
  sensor,
  op: "is",
  value: true,
})
const unreadable = (
  sensor: Condition["sensor"],
  forSeconds: number
): Condition => ({ sensor, op: "unreadable", value: null, forSeconds })
const rule = (
  id: string,
  from: string,
  to: string,
  when: Condition[],
  mark?: Mark
): Rule => ({ id, from, to, when, mark })

export const usualFlow = (): Flow => ({
  initial: "runemaking",
  phases: [
    phase("runemaking", "Making runes", {
      mark: "start",
      spell: "sd",
    }),
    phase("low_soul", "Low soul", {
      mark: "low_soul",
      spell: "invisible",
      ring: "off",
      boots: "off",
    }),
    phase("restocking", "Restocking", {
      mark: "restocking",
      restock: true,
      without: ["dance", "chat"],
    }),
    phase("no_blanks", "Out of blanks", {
      mark: "no_blanks",
      spell: "invisible",
      ring: "off",
    }),
    phase("winding_down", "Winding down", {
      mark: "winding_down",
      spell: "invisible",
      ring: "off",
    }),
    {
      id: "end",
      label: "End of session",
      mark: "end",
      blocks: [{ kind: "end", bed: true }],
    },
  ],
  rules: [
    rule("any_boots", ANY, "winding_down", [yes("boots_out")], "boots_out"),
    rule(
      "any_time",
      ANY,
      "end",
      [least("session_minutes", 240)],
      "session_end"
    ),
    rule("rune_soul", "runemaking", "low_soul", [below("soul", 5)], "rest"),
    rule(
      "rune_blanks",
      "runemaking",
      "restocking",
      [below("blanks", 1)],
      "out_of_blanks"
    ),
    rule(
      "soul_back",
      "low_soul",
      "runemaking",
      [least("soul", 100)],
      "recover"
    ),
    rule(
      "restocked",
      "restocking",
      "runemaking",
      [yes("restocked")],
      "restocked"
    ),
    rule(
      "restock_failed",
      "restocking",
      "no_blanks",
      [yes("restock_failed")],
      "restock_failed"
    ),
    rule(
      "blanks_back",
      "no_blanks",
      "runemaking",
      [least("blanks", 1)],
      "blanks_back"
    ),
    rule(
      "look_again",
      "no_blanks",
      "restocking",
      [least("phase_minutes", 15)],
      "look_again"
    ),
    rule("blanks_soul", "no_blanks", "end", [least("soul", 200)], "blanks_end"),
    rule(
      "blanks_unread",
      "no_blanks",
      "end",
      [unreadable("soul", 600)],
      "blanks_end_unreadable"
    ),
    rule(
      "wind_soul",
      "winding_down",
      "end",
      [least("soul", 200)],
      "wound_down"
    ),
    rule(
      "wind_unread",
      "winding_down",
      "end",
      [unreadable("soul", 600)],
      "wound_down_unreadable"
    ),
  ],
})

/** What "When someone writes" adds to a flow: stand still, and wait for your answer. */
export const withTalk = (flow: Flow): Flow => ({
  ...flow,
  phases: [
    ...flow.phases.filter((p) => !isEnd(p)),
    {
      id: "talking",
      label: "Someone is talking",
      mark: "talking",
      ownRules: true,
      blocks: [],
    },
    ...flow.phases.filter((p) => isEnd(p)),
  ],
  rules: [
    ...flow.rules,
    rule("any_wrote", ANY, "talking", [yes("written_to")], "wrote"),
    rule(
      "talk_unanswered",
      "talking",
      "end",
      [least("unanswered_minutes", 2)],
      "not_answered"
    ),
    rule(
      "talk_over",
      "talking",
      BACK,
      [
        { sensor: "written_to", op: "is", value: false },
        least("quiet_minutes", 5),
      ],
      "talk_over"
    ),
    rule(
      "talk_unheard",
      "talking",
      BACK,
      [{ ...yes("chat_unheard"), forSeconds: 600 }],
      "not_heard"
    ),
  ],
})

/** Journey 6: resting takes long, so spend the rest of it in a phase of its own. */
export const editedFlow = (): Flow => {
  const flow = usualFlow()
  return {
    ...flow,
    phases: [
      ...flow.phases.slice(0, 5),
      phase("quiet", "Long rest", {
        ring: "off",
        boots: "off",
        without: ["dance"],
      }),
      flow.phases[5],
    ],
    rules: [
      ...flow.rules,
      rule("soul_long", "low_soul", "quiet", [least("phase_minutes", 10)]),
      rule("quiet_back", "quiet", "runemaking", [least("soul", 100)]),
    ],
  }
}

/** 10 phases, 20 rules, to test that it stays readable. */
export const largeFlow = (): Flow => {
  const flow = usualFlow()
  return {
    ...flow,
    phases: [
      // Two of the four ways from any phase end in one that keeps to its own rules, so they never take turns.
      ...flow.phases
        .slice(0, 5)
        .map((p) =>
          ["restocking", "winding_down"].includes(p.id)
            ? { ...p, ownRules: true }
            : p
        ),
      phase("resting", "Resting", { ring: "off", boots: "off" }),
      phase("training", "Training", { spell: "invisible", ring: "off" }),
      phase("mana", "Wait for mana", { ring: "alone" }),
      phase("quiet", "Quiet time", {
        spell: "invisible",
        ring: "off",
        without: ["dance", "chat"],
        minStay: 60,
      }),
      flow.phases[5],
    ],
    rules: [
      ...flow.rules.slice(0, 2),
      rule("any_norune", ANY, "quiet", [least("minutes_since_rune", 45)]),
      rule("any_cap", ANY, "restocking", [
        below("capacity", 5),
        least("finished_runes", 100),
      ]),
      ...flow.rules.slice(2),
      rule("rune_mana", "runemaking", "mana", [below("mana", 100)]),
      rule("mana_back", "mana", "runemaking", [least("mana", 985)]),
      rule("soul_rest", "low_soul", "resting", [least("phase_minutes", 10)]),
      rule("rest_back", "resting", "training", [least("mana", 1600)]),
      rule("train_back", "training", "runemaking", [least("soul", 100)]),
    ],
  }
}
