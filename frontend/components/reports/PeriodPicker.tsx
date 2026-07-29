"use client"

import * as React from "react"
import { CalendarRange, ChevronDown } from "lucide-react"

import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { shortDate } from "@/lib/format"
import type { Period } from "@/lib/periods"
import { cn } from "@/lib/utils"

type Range = { from: string; to: string }

const segment = (active: boolean) =>
    cn("press shrink-0 rounded-full px-3.5 py-1.5 text-sm font-medium transition-colors",
        active ? "bg-background text-foreground shadow-sm ring-1 ring-primary/20" : "text-muted-foreground hover:text-foreground")

/** The period a report covers: this month, last month, this or last financial year, or a chosen range.
 *  The range opens in a small panel under its button. */
export function PeriodPicker({ choices, choice, custom, onChoice, onCustom }: {
    choices: Period[]; choice: string; custom: Range; onChoice: (id: string) => void; onCustom: (range: Range) => void
}) {
    const [open, setOpen] = React.useState(false)
    const [draft, setDraft] = React.useState(custom)
    const box = React.useRef<HTMLDivElement>(null)

    React.useEffect(() => {
        if (!open) return
        const away = (e: MouseEvent) => !box.current?.contains(e.target as Node) && setOpen(false)
        const escape = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false)
        document.addEventListener("mousedown", away)
        document.addEventListener("keydown", escape)
        return () => { document.removeEventListener("mousedown", away); document.removeEventListener("keydown", escape) }
    }, [open])

    const ready = draft.from !== "" && draft.to !== "" && draft.from <= draft.to
    const isCustom = choice === "custom"

    return (
        <div className="-mx-4 overflow-x-auto px-4 pb-1 sm:mx-0 sm:overflow-visible sm:p-0">
            <div className="inline-flex items-center gap-0.5 rounded-full border border-white/70 bg-secondary/80 p-1 dark:border-white/[0.08]">
                {choices.map((c) => (
                    <button key={c.id} onClick={() => { onChoice(c.id); setOpen(false) }} aria-pressed={choice === c.id} title={c.name} className={segment(choice === c.id)}>
                        {c.label}
                    </button>
                ))}
                <div ref={box} className="relative">
                    <button onClick={() => { setDraft(custom); setOpen(!open) }} aria-expanded={open} aria-pressed={isCustom}
                        className={cn(segment(isCustom), "flex items-center gap-1.5")}>
                        <CalendarRange className="h-3.5 w-3.5" />
                        {isCustom ? `${shortDate(custom.from)} to ${shortDate(custom.to)}` : "Custom"}
                        <ChevronDown className={cn("h-3.5 w-3.5 transition-transform", open && "rotate-180")} />
                    </button>
                    {open && (
                        <div role="dialog" aria-label="Choose dates"
                            className="glass-card absolute right-0 top-full z-40 mt-2 w-72 space-y-3 p-4 shadow-xl sm:w-80">
                            <div className="grid grid-cols-2 gap-3">
                                <label className="space-y-1 text-xs font-medium text-muted-foreground">From
                                    <Input type="date" value={draft.from} onChange={(e) => setDraft({ ...draft, from: e.target.value })} />
                                </label>
                                <label className="space-y-1 text-xs font-medium text-muted-foreground">To
                                    <Input type="date" value={draft.to} onChange={(e) => setDraft({ ...draft, to: e.target.value })} />
                                </label>
                            </div>
                            {draft.from !== "" && draft.to !== "" && draft.from > draft.to && (
                                <p className="text-xs text-rose-600 dark:text-rose-300">The end date is before the start date.</p>
                            )}
                            <div className="flex justify-end gap-2">
                                <Button size="sm" variant="ghost" onClick={() => setOpen(false)}>Cancel</Button>
                                <Button size="sm" disabled={!ready} onClick={() => { onCustom(draft); onChoice("custom"); setOpen(false) }}>Show</Button>
                            </div>
                        </div>
                    )}
                </div>
            </div>
        </div>
    )
}
