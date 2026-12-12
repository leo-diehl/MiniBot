import {
  DndContext,
  KeyboardSensor,
  PointerSensor,
  closestCenter,
  useSensor,
  useSensors,
} from "@dnd-kit/core"
import {
  SortableContext,
  sortableKeyboardCoordinates,
  useSortable,
  verticalListSortingStrategy,
} from "@dnd-kit/sortable"
import { CSS } from "@dnd-kit/utilities"
import { GripVertical } from "lucide-react"
import { type Rule, rulesFrom } from "@/model/flow"
import { useStore } from "@/state/store"
import { placeRule } from "./edits"
import { RuleRow } from "./PhaseCard"
import { useShown } from "./useShown"

function Sortable({ rule, fixed }: { rule: Rule; fixed: boolean }) {
  const {
    setNodeRef,
    transform,
    transition,
    attributes,
    listeners,
    setActivatorNodeRef,
    isDragging,
  } = useSortable({ id: rule.id, disabled: fixed })
  return (
    <li
      ref={setNodeRef}
      style={{ transform: CSS.Translate.toString(transform), transition }}
      className={
        isDragging
          ? "relative z-10 bg-muted"
          : "border-b border-border last:border-0"
      }
    >
      <RuleRow
        rule={rule}
        showTarget
        grip={
          !fixed && (
            <button
              type="button"
              ref={setActivatorNodeRef}
              {...attributes}
              {...listeners}
              aria-label="Drag to change the order"
              className="flex w-6 shrink-0 cursor-grab! touch-none items-center justify-center text-faint hover:text-foreground"
            >
              <GripVertical className="size-3.5" aria-hidden />
            </button>
          )
        }
      />
    </li>
  )
}

/** The rules of one phase, or of any phase, in the order the bot checks them. Drag to change it. */
export function SortableRules({ from }: { from: string }) {
  const { flow, readOnly } = useShown()
  const edit = useStore((s) => s.edit)
  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 4 } }),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates })
  )
  const rules = rulesFrom(flow, from)
  if (!rules.length) return null
  return (
    <DndContext
      sensors={sensors}
      collisionDetection={closestCenter}
      onDragEnd={({ active, over }) => {
        if (over && over.id !== active.id)
          edit("change the order of the rules", (f) =>
            placeRule(
              f,
              String(active.id),
              rules.findIndex((r) => r.id === over.id)
            )
          )
      }}
    >
      <SortableContext
        items={rules.map((r) => r.id)}
        strategy={verticalListSortingStrategy}
      >
        <ol className="@container border-y border-border">
          {rules.map((r) => (
            <Sortable
              key={r.id}
              rule={r}
              fixed={readOnly || rules.length < 2}
            />
          ))}
        </ol>
      </SortableContext>
    </DndContext>
  )
}
