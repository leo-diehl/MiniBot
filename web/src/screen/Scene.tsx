import { memo } from "react"
import { type Size, USUAL_SIZE, areasOf, placeIn } from "@/model/screen"
import type { Setup } from "@/model/setup"

const INK = "#c9ced0"

/** A made-up game window in plain shapes, with the numbers in the places the bot reads. */
export const Scene = memo(function Scene({
  size,
  setup,
  mana,
  soul,
  capacity,
}: {
  size: Size
  setup: Setup
  mana: number
  soul: number
  capacity: number
}) {
  const dx = size.w - USUAL_SIZE.w
  const side = size.w - 190
  const values: Record<string, string> = {
    mana: String(mana),
    soul: String(soul),
    capacity: String(capacity),
  }
  const bag = (y: number, title: string, rows: number, fill: string) => (
    <g key={title}>
      <rect x={side + 8} y={y} width={170} height={18} fill="#3a3f45" />
      <text x={side + 14} y={y + 13} fontSize={10} fill={INK}>
        {title}
      </text>
      {Array.from({ length: rows * 4 }, (_, i) => (
        <rect
          key={i}
          x={side + 12 + (i % 4) * 41}
          y={y + 22 + Math.floor(i / 4) * 38}
          width={34}
          height={34}
          fill={i < rows * 4 - 3 ? fill : "#1d2023"}
          stroke="#4a5057"
        />
      ))}
    </g>
  )
  return (
    <g fontFamily="var(--font-mono)" shapeRendering="crispEdges">
      <rect width={size.w} height={size.h} fill="#26292d" />
      {/* the world */}
      <rect
        x={190}
        y={40}
        width={side - 200}
        height={size.h - 290}
        fill="#1b221d"
      />
      {Array.from({ length: 70 }, (_, i) => (
        <rect
          key={i}
          x={200 + ((i * 7) % 20) * 64}
          y={46 + ((i * 11) % 12) * 64}
          width={64}
          height={64}
          fill={["#1f2721", "#222b24", "#1d241f"][i % 3]}
        />
      ))}
      <g
        transform={`translate(${Math.round(dx / 2)} ${Math.round((size.h - USUAL_SIZE.h) / 2)})`}
      >
        <rect x={782} y={436} width={60} height={60} fill="#5b4632" />
        <rect x={788} y={440} width={48} height={18} fill="#cfc7b4" />
        <rect x={788} y={460} width={48} height={32} fill="#7d3f3a" />
        <circle cx={880} cy={466} r={17} fill="#8fa3b8" />
        <text x={850} y={440} fontSize={11} fill="#7fd08a">
          Orla Venn
        </text>
      </g>
      {/* chat */}
      <rect
        x={190}
        y={size.h - 240}
        width={side - 200}
        height={180}
        fill="#15181b"
      />
      {[
        "14:02 Orla Venn: brb",
        "14:26 Orla Venn: hm",
        "14:31 You gained 3 runes.",
      ].map((t, i) => (
        <text
          key={t}
          x={204}
          y={size.h - 214 + i * 18}
          fontSize={12}
          fill="#b7b08a"
        >
          {t}
        </text>
      ))}
      {/* the buttons with the foods */}
      {Array.from({ length: 36 }, (_, i) => (
        <rect
          key={i}
          x={194 + i * 36 + 4}
          y={size.h - 50}
          width={32}
          height={40}
          fill="#1d2023"
          stroke="#4a5057"
        />
      ))}
      {setup.foods.map((f, i) => (
        <ellipse
          key={f.id}
          cx={1406 + i * 36}
          cy={size.h - 38}
          rx={9}
          ry={6}
          fill={i % 2 ? "#a8584a" : "#b39a6b"}
        />
      ))}
      {/* the side panel */}
      <rect x={side} width={190} height={size.h} fill="#2d3136" />
      <rect x={side + 8} y={20} width={174} height={110} fill="#1b221d" />
      <text x={side + 12} y={161} fontSize={11} fill={INK}>
        Mana
      </text>
      <rect x={side + 12} y={166} width={166} height={7} fill="#15181b" />
      <rect
        x={side + 12}
        y={166}
        width={Math.min(1, mana / 2310) * 166}
        height={7}
        fill="#4d6fb3"
      />
      <text x={side + 12} y={273} fontSize={10} fill={INK}>
        Soul
      </text>
      <text x={side + 12} y={293} fontSize={10} fill={INK}>
        Cap
      </text>
      {[
        [0, 0],
        [1, 0],
        [2, 0],
        [0, 1],
        [2, 1],
        [0, 2],
        [1, 2],
        [2, 2],
      ].map(([c, r]) => (
        <rect
          key={`${c}${r}`}
          x={side + 18 + c * 36}
          y={330 + r * 36}
          width={32}
          height={32}
          fill="#1d2023"
          stroke="#4a5057"
        />
      ))}
      <circle
        cx={side + 34}
        cy={346}
        r={8}
        fill="none"
        stroke="#d9b65c"
        strokeWidth={4}
      />
      <path d={`M${side + 62} 372h8v14h10v8h-18z`} fill="#7d6aa8" />
      {bag(462, "Backpack", 2, "#4c5a63")}
      {bag(570, "Chest", 2, "#6a4a58")}
      {bag(678, "Blank box", 2, "#4c5a63")}
      {bag(786, "Parcel", 1, "#1d2023")}
      {/* the numbers, exactly as wide as the frames expect */}
      {areasOf(setup)
        .filter((a) => a.kind === "number")
        .map((a) => {
          const t = placeIn(a, size)
          const text = a.food
            ? String(setup.foods.find((f) => f.id === a.food)?.left ?? 27)
            : values[a.id]
          return (
            <text
              key={a.id}
              x={t.x + t.w}
              y={t.y + t.h}
              fontSize={t.h * 1.35}
              textAnchor="end"
              fill="#fff"
            >
              {text}
            </text>
          )
        })}
    </g>
  )
})
