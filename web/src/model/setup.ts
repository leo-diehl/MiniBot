/** Everything set on the Activities page, apart from the spells. */

export interface Food {
  id: string
  hotkey: string
  name: string
  /** What the count under the hotkey shows; null when no area is selected. */
  left: number | null
}
export interface Range {
  from: number
  to: number | null
}
export interface Setup {
  foods: Food[]
  /** Minutes, but seconds for `tab`. */
  every: { food: Range; tab: Range; dance: Range; chat: Range }
  skipEmpty: boolean
  ringOn: string
  ringOff: string
  ringStall: number
  spareFirst: boolean
  messages: string
}

export const sampleSetup = (): Setup => ({
  foods: [
    { id: "f1", hotkey: "F9", name: "Mushrooms", left: 34 },
    { id: "f2", hotkey: "F10", name: "Ham", left: null },
  ],
  every: {
    food: { from: 4, to: 5 },
    tab: { from: 30, to: null },
    dance: { from: 4, to: 7 },
    chat: { from: 15, to: 30 },
  },
  skipEmpty: false,
  ringOn: "F8",
  ringOff: "F11",
  ringStall: 4,
  spareFirst: true,
  messages: "hm\nbrb\nalmost done",
})

export const rangeWords = (r: Range, unit: string) =>
  r.to ? `every ${r.from} to ${r.to} ${unit}` : `every ${r.from} ${unit}`

const WORDS_OF_SPELLS = ["exura", "utani", "adori", "exori", "utevo", "adura"]
/** Lines the bot must not type, with the reason. */
export function refusedMessages(text: string): { line: number; why: string }[] {
  return text.split("\n").flatMap((raw, i) => {
    const t = raw.trim().toLowerCase()
    const spell = WORDS_OF_SPELLS.find((w) => t.split(" ")[0] === w)
    if (spell) return [{ line: i + 1, why: `"${spell}" is a real spell` }]
    if (t.length > 60) return [{ line: i + 1, why: "longer than 60 letters" }]
    return []
  })
}
