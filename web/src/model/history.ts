/** Past sessions and incidents (spec 11.5). */

import { type Flow, phaseOf } from "./flow"
import type { Heard } from "./chat"
import type { Happened, Segment, Session } from "./session"
import { SCENARIOS } from "./scenarios"
import { clock, span } from "./words"

export interface Past {
  id: string
  start: number
  end: number | null
  runes: number
  casts: number
  mana: number
  why: string
  character: string
  track: Segment[]
  events: Happened[]
  /** What people wrote to you. Sessions from before Listening have none. */
  chat?: Heard[]
}

const LABELS: Record<string, string> = {
  runemaking: "Making runes",
  low_soul: "Low soul",
  restocking: "Restocking",
  no_blanks: "Out of blanks",
  winding_down: "Winding down",
}
/** A track from lengths in minutes. */
function tracked(
  day: number,
  time: string,
  parts: [string, number][]
): Segment[] {
  const [h, m] = time.split(":").map(Number)
  let at = new Date(2026, 11, day, h, m).getTime()
  return parts.map(([phase, minutes]) => {
    const from = at
    at += minutes * 60_000
    return { phase, label: LABELS[phase], from, to: at }
  })
}
function past(
  id: string,
  track: Segment[],
  runes: number,
  why: string,
  incidents: [number, string][]
): Past {
  const start = track[0].from
  const end = track.at(-1)!.to!
  const events: Happened[] = [
    { at: start, text: "Session started", kind: "info" as const },
    ...track.slice(1).map((t, i) => ({
      at: t.from,
      text: `${track[i].label} → ${t.label}`,
      kind: "phase" as const,
    })),
    ...incidents.map(([minutes, text]) => ({
      at: start + minutes * 60_000,
      text,
      kind: "incident" as const,
    })),
    { at: end, text: why, kind: "info" as const },
  ].sort((a, b) => b.at - a.at)
  const casts = runes / 3
  return {
    id,
    start,
    end,
    runes,
    casts,
    mana: casts * 985,
    why,
    character:
      why === "You stopped it"
        ? "Your character was still logged in."
        : "Logged out.",
    track,
    events,
  }
}

/** The sample sessions start in the middle, so the changes before that come from the track. */
function withChanges(s: Session): Happened[] {
  const missing = s.track.flatMap((t, i): Happened[] =>
    s.events.some((e) => e.kind === "phase" && Math.abs(e.at - t.from) < 90_000)
      ? []
      : i === 0
        ? s.events.some((e) => e.text === "Session started")
          ? []
          : [{ at: t.from, text: "Session started", kind: "info" }]
        : [
            {
              at: t.from,
              text: `${s.track[i - 1].label} → ${t.label}`,
              kind: "phase",
            },
          ]
  )
  return [...s.events, ...missing].sort((a, b) => b.at - a.at)
}

export function pastOf(s: Session, id: string): Past {
  return {
    id,
    start: s.track[0].from,
    end: s.mode === "ended" ? (s.track.at(-1)!.to ?? s.now) : null,
    runes: s.runes,
    casts: s.casts,
    mana: s.manaSpent,
    why: s.ended?.title ?? "",
    character: s.ended?.character ?? "",
    track: s.track,
    events: withChanges(s),
    chat: s.heard,
  }
}

const built = (id: string) =>
  SCENARIOS.find((s) => s.id === id)!.build().session
function stoppedOn11(): Past {
  const s = built("needs")
  const end = s.now
  return {
    ...pastOf(s, "dec11"),
    end,
    why: "You stopped it",
    character: "Your character was still logged in.",
    track: s.track.map((t) => ({ ...t, to: t.to ?? end })),
    events: [
      { at: end, text: "You stopped it", kind: "info" },
      ...withChanges(s),
    ],
  }
}

export const PAST: Past[] = [
  stoppedOn11(),
  pastOf(built("ended"), "dec10"),
  past(
    "dec9",
    tracked(9, "19:00", [
      ["runemaking", 62],
      ["low_soul", 24],
      ["restocking", 1],
      ["runemaking", 70],
      ["restocking", 1],
      ["low_soul", 24],
      ["runemaking", 58],
    ]),
    630,
    "Session time reached",
    [[101, "Logging in takes long"]]
  ),
  past(
    "dec8",
    tracked(8, "21:30", [["runemaking", 47]]),
    174,
    "You stopped it",
    [[31, "A pop-up was closed"]]
  ),
  past(
    "dec7",
    tracked(7, "14:10", [
      ["runemaking", 70],
      ["low_soul", 24],
      ["runemaking", 58],
      ["restocking", 2],
      ["no_blanks", 52],
    ]),
    480,
    "Out of blank runes, and soul is back at 200",
    [
      [53, "The ring did not go on"],
      [154, "Restocking failed: the supply is empty"],
    ]
  ),
]

export interface Incident {
  id: string
  at: number
  title: string
  phase: string
  session: string
  soul: number | null
  mana: number | null
  /** The real bot keeps a picture of the game with most of them. */
  picture?: boolean
  means: string
  todo: string
  outcome: string
}

const KINDS: [RegExp, string, string, string][] = [
  [
    /refused the cast/,
    "The bot pressed the hotkey, but mana did not drop. Usually there are no blank runes, or the new runes don't fit.",
    "Check blank runes, free capacity and the spell's hotkey.",
    "Tried again by itself",
  ],
  [
    /No rune for/,
    "Nothing was cast for a while, so the ring was no longer replaced.",
    "Look at what happened just before. It goes away with the next rune.",
    "Fixed itself",
  ],
  [
    /pop-up/,
    "A pop-up took the keyboard away from the game. The bot pressed Escape while you were not using the Mac.",
    "Nothing to do.",
    "Fixed itself after 5 s",
  ],
  [
    /Soul can't be read/,
    "The number in the soul area could not be understood. Spells that use soul wait until it can.",
    "Is something covering it, or did the game window move? Test the soul area.",
    "Fixes itself when soul can be read again",
  ],
  [
    /Boots worn out/,
    "The boots slot looked like your picture of worn boots, and there was no spare pair.",
    "Get new boots before the next session.",
    "Went on as your flow says",
  ],
  [
    /Logging in takes long/,
    "The world did not let the character in for over 30 minutes. The bot keeps trying every 10 minutes.",
    "Is the server down? Is the password in the Keychain right?",
    "Fixed itself after 34 min",
  ],
  [
    /ring did not go on/,
    "Three tries to put a ring on did not fill the slot.",
    "Are there rings in the backpack? Is the hotkey right?",
    "Fixed itself after 2 min",
  ],
  [
    /Restocking failed/,
    "The bot looked in every supply container and found no blank runes.",
    "Fill the supply and leave it open. The flow looks again by itself.",
    "Went on as your flow says",
  ],
  [
    /bed/,
    "The training dialog did not open, so the bot logged out normally.",
    "Test the bed point on the Screen page.",
    "Logged out instead",
  ],
]

export function incidentsOf(p: Past): Incident[] {
  return p.events
    .filter((e) => e.kind === "incident")
    .map((e, i) => {
      const kind = KINDS.find(([test]) => test.test(e.text))
      return {
        id: `${p.id}-${e.at}-${i}`,
        at: e.at,
        title: e.text,
        phase: p.track.findLast((t) => t.from <= e.at)?.label ?? "",
        session: p.id,
        soul: Math.floor(5 + ((e.at / 60_000) % 90)),
        mana: 2310,
        means: kind?.[1] ?? "",
        todo: kind?.[2] ?? "",
        outcome: kind?.[3] ?? "",
      }
    })
}

/** What the bot's own kinds of incident mean (`kind` in src/managers/bot_runner.py and src/app.py). */
const TOLD: Record<string, [string, string]> = {
  spells_paused: [KINDS[0][1], KINDS[0][2]],
  rune_stall: [KINDS[1][1], KINDS[1][2]],
  popup: [KINDS[2][1], KINDS[2][2]],
  soul_unreadable: [KINDS[3][1], KINDS[3][2]],
  boots_worn: [KINDS[4][1], KINDS[4][2]],
  relog_slow: [KINDS[5][1], KINDS[5][2]],
  rings_paused: [KINDS[6][1], KINDS[6][2]],
  restock_failed: [
    "The bot could not finish moving runes, so it went on as your flow says.",
    "Look at the picture: are the containers open, is there a supply left, and is there room for the runes?",
  ],
  bed_failed: [KINDS[8][1], KINDS[8][2]],
  notify_failed: [
    "The notification for your phone could not be sent, not even after a few tries.",
    "Was the Mac online? Open the notification on the Activities page and press Send a test.",
  ],
  written_to: [
    "Somebody wrote to you in the game. Your flow decides what the bot does then.",
    "Answer them if you want to. The Listening activity can ignore people.",
  ],
  session_timer: [
    "Your flow ended the session at the time you set.",
    "Nothing to do.",
  ],
  out_of_blanks: [
    "There were no blank runes left and soul was restored, so your flow ended the session.",
    "Fill the supply before the next session.",
  ],
  flow_end: ["A rule of your flow ended the session.", "Nothing to do."],
  logout_failed: [
    "The bot pressed the logout hotkey, but your character stayed in the game. The game refuses it in a fight.",
    "Check that your character is logged out.",
  ],
  relog_no_focus: [
    "The bot could not log back in, because another window was in front of Tibia.",
    "Bring Tibia to the front, and leave it there when you go away.",
  ],
  relog_gave_up: [
    "After the server save, the character was still not back in the game at 12:15, so the bot stopped trying.",
    "Log in by hand. Is the server down? Is the password in the Keychain right?",
  ],
  client_restart: [
    "Logging back in did not work for a while, so the bot restarted Tibia through its launcher. The launcher installs an update first: a new client often comes with the server save.",
    "Nothing to do if it got back in. The picture shows how Tibia looked before.",
  ],
  client_restart_failed: [
    "The bot tried to restart Tibia, but it did not quit, or did not open again.",
    "Open Tibia by hand and log in.",
  ],
  reconnect_gave_up: [
    "Logging back in failed too many times, so the bot stopped trying.",
    "Log in by hand. Is the server down? Is the password in the Keychain right?",
  ],
  game_lost: [
    "Your character left the game: logged out, kicked, or the connection was lost. Or Tibia itself was closed.",
    "With Reconnect on, the bot logs back in by itself. Otherwise log in by hand.",
  ],
  bot_crash: [
    "Something in MiniBot itself failed, so the bot stopped. Your character stayed as it was.",
    "Start again. The details are in the log of the session.",
  ],
  frozen: [
    "MiniBot stood still for a while. Usually the Mac was asleep or very busy.",
    "Nothing to do if it went on. Otherwise restart MiniBot.",
  ],
}
const UNKNOWN: [string, string] = [
  "One activity failed. The others went on.",
  "Look at the log of the session around this time. It tries again by itself.",
]

/** An incident as the bot tells it. */
export interface ToldIncident {
  id: string
  at: number
  title: string
  kind: string
  phase: string
  mana: number | null
  soul: number | null
  picture: boolean
}
export function explained(told: ToldIncident, sessions: Past[]): Incident {
  const { kind, ...rest } = told
  const [means, todo] = TOLD[kind] ?? UNKNOWN
  return {
    ...rest,
    means,
    todo,
    outcome: "",
    // Reports are named after the second, so they can be just before the start.
    session:
      sessions.find(
        (p) =>
          p.start - 2000 <= rest.at && rest.at <= (p.end ?? Infinity) + 5000
      )?.id ?? "",
  }
}

export interface Line {
  at: number
  text: string
  kind: "routine" | Happened["kind"]
}
/** The full log: what happened, with every routine step in between. Oldest first. */
export function logOf(p: Past, flow: Flow, now: number): Line[] {
  const lines: Line[] = p.events.map((e) => ({
    at: e.at,
    text: e.text,
    kind: e.kind,
  }))
  for (const t of p.track) {
    const to = t.to ?? now
    const making =
      phaseOf(flow, t.phase)?.mark === "start" || t.phase === "runemaking"
    if (t.phase === "away" || t.phase === "restocking") continue
    for (let at = t.from + 12_000; at < to; at += making ? 48_000 : 21_000)
      lines.push({
        at,
        text: making ? "Sudden death: pressed F5" : "Invisible: pressed F7",
        kind: "routine",
      })
    for (let at = t.from + 60_000; at < to; at += 271_000)
      lines.push({ at, text: "Food: pressed F9", kind: "routine" })
  }
  return lines.sort((a, b) => a.at - b.at)
}

export const lengthOf = (p: Past, now: number) =>
  span(((p.end ?? now) - p.start) / 1000)
const DAYS = [
  "Sunday",
  "Monday",
  "Tuesday",
  "Wednesday",
  "Thursday",
  "Friday",
  "Saturday",
]
const MONTHS = [
  "Jan",
  "Feb",
  "Mar",
  "Apr",
  "May",
  "Jun",
  "Jul",
  "Aug",
  "Sep",
  "Oct",
  "Nov",
  "Dec",
]
export function dayWords(ms: number, now: number): string {
  const day = (t: number) => new Date(t).setHours(0, 0, 0, 0)
  const ago = Math.round((day(now) - day(ms)) / 86_400_000)
  const d = new Date(ms)
  return ago === 0
    ? "Today"
    : ago === 1
      ? "Yesterday"
      : `${DAYS[d.getDay()]} ${d.getDate()} ${MONTHS[d.getMonth()]}`
}
export const whenWords = (ms: number, now: number) =>
  `${dayWords(ms, now)} ${clock(ms)}`
