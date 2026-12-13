import {
  type AreaInfo,
  type Needed,
  type Verdict,
  ROLE_WORDS,
  look,
  missingRoles,
  shownIn,
} from "@/model/screen"
import { refusedMessages } from "@/model/setup"
import { useStore } from "./store"

type Store = ReturnType<typeof useStore.getState>

/** What the bot sees in an area: told by the real bot, worked out from the made-up window in the prototype. */
export function seenIn(s: Store, info: AreaInfo): Verdict {
  const area = s.areas[info.id]
  if (!s.bot)
    return look(
      info,
      area,
      s.size,
      shownIn(info.id, s.session, s.setup.foods),
      s.missingDigits.food
    )
  if (!area) return { ok: false, text: "Not selected" }
  return (
    s.bot.seen[info.id] ?? {
      ok: true,
      text: s.bot.picture ? "Looking…" : "Selected",
    }
  )
}

const listed = (words: string[]) =>
  words.join(", ").replace(/, ([^,]*)$/, " and $1")

/** "a deposit and a supply": the containers that still have to be chosen; "" when there are all. */
export const neededBags = (s: Store): string =>
  listed(
    (s.bot ? s.bot.missingRoles : missingRoles(s.bags)).map(
      (role: Needed) => ROLE_WORDS[role]
    )
  )

export const refusedLines = (s: Store) =>
  s.bot ? s.bot.refused : refusedMessages(s.setup.messages)

/** The digits still to teach for the numbers of one area. */
export const digitsMissing = (s: Store, info: AreaInfo): string[] =>
  s.missingDigits[info.food ? "food" : info.id] ?? []
