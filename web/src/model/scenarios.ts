/** Sample sessions (spec 11.3). All numbers fit together. */

import { hear } from "./chat"
import type { Flow } from "./flow"
import { editedFlow, largeFlow, usualFlow, withTalk } from "./samples"
import type { Happened, Segment, Session } from "./session"

const on = (day: number) => (time: string) => {
  const [h, m, s = 0] = time.split(":").map(Number)
  return new Date(2026, 11, day, h, m, s).getTime()
}
const LABELS: Record<string, string> = Object.fromEntries([
  ...usualFlow().phases.map((p) => [p.id, p.label]),
  ["away", "Logged out"],
])
const track = (
  at: (t: string) => number,
  parts: [string, string, string | null][]
): Segment[] =>
  parts.map(([phase, from, to]) => ({
    phase,
    label: LABELS[phase],
    from: at(from),
    to: to ? at(to) : null,
  }))
const happened = (
  at: (t: string) => number,
  parts: [string, string, Happened["kind"]?][]
): Happened[] =>
  parts.map(([t, text, kind = "info"]) => ({ at: at(t), text, kind }))

const today = on(12)
const base = (now: number): Session => ({
  mode: "running",
  count: 0,
  now,
  startedAt: today("13:05:00"),
  phase: "runemaking",
  enteredAt: now,
  reason: "since the start",
  held: {},
  front: true,
  away: null,
  trouble: null,
  soulReadable: true,
  soulSeen: null,
  mana: 642,
  soul: 44,
  blanks: 12,
  finished: 144,
  capacity: 412,
  bootsOut: false,
  castAt: now - 31_000,
  next: { food: now + 110_000, dance: now + 180_000, chat: now + 540_000 },
  track: [],
  events: [],
  casts: 0,
  runes: 0,
  manaSpent: 0,
  ended: null,
})

const earlier = happened(today, [
  ["13:51:10", "Ring and soft boots taken off"],
  ["13:51:04", "Making runes → Low soul: soul is low (4)", "phase"],
  ["13:38:10", "Restocking → Making runes: took 60 blank runes", "phase"],
  ["13:37:00", "Making runes → Restocking: out of blank runes", "phase"],
  ["13:20:31", "A pop-up was closed", "incident"],
  ["13:05:00", "Session started"],
])
const afternoon: [string, string, string | null][] = [
  ["runemaking", "13:05:00", "13:37:00"],
  ["restocking", "13:37:00", "13:38:10"],
  ["runemaking", "13:38:10", "13:51:04"],
]

const working = (): Session => ({
  ...base(today("14:41:12")),
  enteredAt: today("14:15:04"),
  reason: "soul recovered",
  track: track(today, [
    ...afternoon,
    ["low_soul", "13:51:04", "14:15:04"],
    ["runemaking", "14:15:04", null],
  ]),
  events: [
    ...happened(today, [
      ["14:15:12", "Ring and soft boots put on"],
      ["14:15:04", "Low soul → Making runes: soul recovered (100)", "phase"],
    ]),
    ...earlier,
  ],
  casts: 88,
  runes: 264,
  manaSpent: 112_280,
})
const resting = (now: string): Session => ({
  ...base(today(now)),
  phase: "low_soul",
  enteredAt: today("13:51:04"),
  reason: "soul is low",
  castAt: today(now) - 9_000,
  blanks: 47,
  finished: 36,
  track: track(today, [...afternoon, ["low_soul", "13:51:04", null]]),
  events: earlier,
  casts: 56,
  runes: 168,
  manaSpent: 55_160,
})

export interface Scenario {
  id: string
  name: string
  session: Session
  inUse: Flow
  draft: Flow
}

export const SCENARIOS: {
  id: string
  name: string
  build: () => Omit<Scenario, "id" | "name">
}[] = [
  {
    id: "working",
    name: "Working",
    build: () => ({
      session: working(),
      inUse: usualFlow(),
      draft: usualFlow(),
    }),
  },
  {
    id: "waiting",
    name: "Waiting: Tibia not in front",
    build: () => ({
      session: {
        ...resting("14:03:20"),
        soul: 53,
        mana: 1680,
        front: false,
        castAt: today("14:01:49"),
      },
      inUse: usualFlow(),
      draft: usualFlow(),
    }),
  },
  {
    id: "needs",
    name: "Needs you: cast refused",
    build: () => {
      const at = on(11),
        now = at("22:22:30")
      return {
        inUse: usualFlow(),
        draft: usualFlow(),
        session: {
          ...base(now),
          startedAt: at("20:10:00"),
          enteredAt: at("22:12:50"),
          reason: "restocked",
          castAt: at("22:16:50"),
          mana: 2310,
          soul: 104,
          blanks: 23,
          finished: 15,
          capacity: 3,
          casts: 125,
          runes: 375,
          manaSpent: 149_125,
          trouble: {
            title: "The game refused the cast 3 times",
            since: at("22:17:43"),
            nextTry: at("22:24:57"),
            tries: 3,
            check: [
              {
                text: "Free capacity is 3. New runes may not fit.",
                suspect: true,
              },
              { text: "Blank runes: 23, fine" },
              { text: "Rune spell hotkey: F5" },
            ],
          },
          track: track(at, [
            ["runemaking", "20:10:00", "20:58:00"],
            ["restocking", "20:58:00", "20:59:15"],
            ["runemaking", "20:59:15", "21:40:51"],
            ["low_soul", "21:40:51", "22:05:06"],
            ["runemaking", "22:05:06", "22:11:30"],
            ["restocking", "22:11:30", "22:12:50"],
            ["runemaking", "22:12:50", null],
          ]),
          events: happened(at, [
            [
              "22:20:57",
              "The game refused the cast. Next try after 4 min",
              "incident",
            ],
            ["22:20:50", "No rune for 4 min", "incident"],
            [
              "22:18:50",
              "The game refused the cast. Next try after 2 min",
              "incident",
            ],
            [
              "22:17:43",
              "The game refused the cast. Next try after 1 min",
              "incident",
            ],
            ["22:12:50", "Restocking → Making runes: restocked", "phase"],
            [
              "22:11:30",
              "Making runes → Restocking: out of blank runes",
              "phase",
            ],
            ["22:05:06", "Low soul → Making runes: soul recovered", "phase"],
            ["20:10:00", "Session started"],
          ]),
        },
      }
    },
  },
  {
    id: "wrote",
    name: "Someone writes to you",
    build: () => {
      const s = working()
      const said = { name: "Tarn Hollis", mine: false, private: true }
      const ago = (seconds: number, text: string) =>
        [
          { ...s, now: s.now - seconds * 1000 },
          { ...said, text },
        ] as const
      const [first, hello] = ago(84, "hello")
      const [second, there] = ago(61, "are you there?")
      const heard = hear(first, hello)
      return {
        inUse: usualFlow(),
        draft: usualFlow(),
        session: {
          ...hear({ ...heard, now: second.now }, there),
          now: s.now,
        },
      }
    },
  },
  {
    id: "talking",
    name: "Someone writes: the bot waits",
    build: () => {
      const s = working()
      const flow = withTalk(usualFlow())
      const heard = hear(
        { ...s, now: s.now - 48_000 },
        {
          name: "Tarn Hollis",
          mine: false,
          private: false,
          text: "hi, are you there?",
        }
      )
      const since = heard.now
      return {
        inUse: flow,
        draft: flow,
        session: {
          ...heard,
          now: s.now,
          phase: "talking",
          path: ["runemaking"],
          enteredAt: since,
          reason: "someone wrote to you",
          track: [
            ...s.track.slice(0, -1),
            { ...s.track.at(-1)!, to: since },
            {
              phase: "talking",
              label: "Someone is talking",
              from: since,
              to: null,
            },
          ],
          events: [
            {
              at: since,
              text: "Making runes → Someone is talking: someone wrote to you",
              kind: "phase",
            },
            ...heard.events,
          ],
        },
      }
    },
  },
  {
    id: "unreadable",
    name: "Soul can't be read",
    build: () => {
      const s = working(),
        now = today("16:02:10")
      return {
        inUse: usualFlow(),
        draft: usualFlow(),
        session: {
          ...s,
          now,
          phase: "winding_down",
          enteredAt: today("15:38:00"),
          reason: "out of soft boots",
          bootsOut: true,
          soulReadable: false,
          soulSeen: { value: 112, at: today("15:59:06") },
          soul: 124,
          mana: 310,
          castAt: now - 5000,
          held: {
            "wind_unread:0": today("15:59:06"),
            "any_boots:0": today("15:38:00"),
          },
          next: {
            food: now + 95_000,
            dance: now + 60_000,
            chat: now + 300_000,
          },
          track: [
            ...s.track.slice(0, -1),
            { ...s.track.at(-1)!, to: today("15:38:00") },
            {
              phase: "winding_down",
              label: "Winding down",
              from: today("15:38:00"),
              to: null,
            },
          ],
          events: [
            ...happened(today, [
              ["15:59:08", "Soul can't be read", "incident"],
              [
                "15:38:00",
                "Making runes → Winding down: out of soft boots",
                "phase",
              ],
            ]),
            ...s.events,
          ],
          casts: 136,
          runes: 408,
          manaSpent: 181_560,
        },
      }
    },
  },
  {
    id: "away",
    name: "Logged out for server save",
    build: () => {
      const at = on(12),
        now = at("10:03:00")
      return {
        inUse: usualFlow(),
        draft: usualFlow(),
        session: {
          ...base(now),
          startedAt: at("08:20:00"),
          enteredAt: at("09:49:30"),
          reason: "restocked",
          away: {
            until: at("10:15:48"),
            text: "Server save. Back in at 10:15",
          },
          soul: 91,
          mana: 420,
          blanks: 53,
          finished: 21,
          castAt: at("09:54:40"),
          casts: 84,
          runes: 252,
          manaSpent: 92_340,
          track: track(at, [
            ["runemaking", "08:20:00", "09:20:48"],
            ["low_soul", "09:20:48", "09:45:03"],
            ["runemaking", "09:45:03", "09:48:15"],
            ["restocking", "09:48:15", "09:49:30"],
            ["runemaking", "09:49:30", null],
          ]),
          events: happened(at, [
            ["09:55:01", "Logged out for the server save"],
            ["09:49:30", "Restocking → Making runes: restocked", "phase"],
            ["09:45:03", "Low soul → Making runes: soul recovered", "phase"],
            ["08:20:00", "Session started"],
          ]),
        },
      }
    },
  },
  {
    id: "edits",
    name: "Flow edits not in use",
    build: () => ({
      session: { ...resting("13:55:10"), soul: 20, mana: 210 },
      inUse: usualFlow(),
      draft: editedFlow(),
    }),
  },
  {
    id: "large",
    name: "Large flow (10 phases)",
    build: () => ({
      session: working(),
      inUse: largeFlow(),
      draft: largeFlow(),
    }),
  },
  {
    id: "ended",
    name: "Ended",
    build: () => {
      const at = on(10),
        end = at("11:37:17")
      return {
        inUse: usualFlow(),
        draft: usualFlow(),
        session: {
          ...base(end),
          mode: "ended",
          startedAt: at("08:20:00"),
          phase: "end",
          enteredAt: at("10:49:32"),
          bootsOut: true,
          soul: 200,
          ended: {
            title: "Out of soft boots, and soul is back at 200",
            character: "Logged out.",
          },
          casts: 129,
          runes: 387,
          manaSpent: 204_665,
          track: track(at, [
            ["runemaking", "08:20:00", "09:20:48"],
            ["low_soul", "09:20:48", "09:45:03"],
            ["runemaking", "09:45:03", "09:48:15"],
            ["restocking", "09:48:15", "09:49:30"],
            ["runemaking", "09:49:30", "09:55:00"],
            ["away", "09:55:00", "10:15:48"],
            ["runemaking", "10:15:48", "10:49:32"],
            ["winding_down", "10:49:32", "11:37:17"],
          ]),
          events: happened(at, [
            ["11:37:30", "Training in bed did not start", "incident"],
            [
              "11:37:17",
              "Winding down → End of session: soul is back at 200",
              "phase",
            ],
            ["10:49:32", "Boots worn out", "incident"],
            ["10:15:48", "Back in the game"],
            ["09:55:00", "Logged out for the server save"],
            ["08:47:12", "A pop-up was closed", "incident"],
            ["08:20:00", "Session started"],
          ]),
        },
      }
    },
  },
  {
    id: "ready",
    name: "Ready to start",
    build: () => ({
      session: idle(),
      inUse: usualFlow(),
      draft: usualFlow(),
    }),
  },
  {
    id: "blocked",
    name: "Can't start yet",
    build: () => ({
      session: idle(),
      inUse: usualFlow(),
      draft: usualFlow(),
    }),
  },
  {
    id: "newsize",
    name: "New window size",
    build: () => ({ session: idle(), inUse: usualFlow(), draft: usualFlow() }),
  },
]

export const idle = (now = today("12:58:00")): Session => ({
  ...base(now),
  mode: "idle",
  startedAt: now,
  mana: 1240,
  soul: 100,
  blanks: 40,
  finished: 0,
  castAt: null,
})
