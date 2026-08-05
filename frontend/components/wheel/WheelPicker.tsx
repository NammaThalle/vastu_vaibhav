"use client"

import * as React from "react"

import { Stepper } from "@/components/property/Stepper"
import { DevtaWheel } from "@/components/wheel/DevtaWheel"
import { findPositions } from "@/components/wheel/search"
import { Input } from "@/components/ui/input"
import type { DevtaPosition } from "@/lib/api/client"
import { rupees } from "@/lib/format"
import { cn } from "@/lib/utils"

/** The one remedy a tap adds: the 5ml where there is one, else the first. */
const usual = (position: DevtaPosition) => position.items.find((item) => item.size_ml === 5) ?? position.items[0]

/**
 * The wheel as a way to choose Devta remedies: tap a position to add one, tap again to take it off.
 * It edits the same quantities and notes as the list beside it, so the two stay in step.
 */
export function WheelPicker({ positions, query, quantities, setQuantity, notes, setNote }: {
    positions: DevtaPosition[]
    query: string
    quantities: Map<string, number>
    setQuantity: (itemId: string, qty: number) => void
    notes: Map<string, string>
    setNote: (itemId: string, note: string) => void
}) {
    const [selected, setSelected] = React.useState<string | null>(null)

    const marks = new Map(positions.map((p) => [p.key, p.items.reduce((sum, item) => sum + (quantities.get(item.catalog_item_id) ?? 0), 0)]))
    const found = findPositions(positions, query)
    const matches = found ? new Set(found.map((p) => p.key)) : null
    const current = positions.find((p) => p.key === selected) ?? null

    function tap(key: string) {
        setSelected(key)
        const position = positions.find((p) => p.key === key)
        if (!position || position.items.length === 0) return
        if ((marks.get(key) ?? 0) > 0) {
            for (const item of position.items) setQuantity(item.catalog_item_id, 0)
        } else {
            setQuantity(usual(position).catalog_item_id, 1)
        }
    }

    return (
        <div className="space-y-3 p-3">
            <DevtaWheel compact positions={positions} selected={selected} matches={matches} marks={marks} onSelect={tap} />
            {current ? (
                <div className="rounded-2xl border border-white/70 bg-white/50 p-3 dark:border-white/[0.08] dark:bg-white/[0.03]">
                    <div className="flex items-baseline gap-2">
                        <span className="font-semibold">{current.name}</span>
                        {current.code && <span className="rounded-md bg-primary/10 px-1.5 py-0.5 text-xs font-semibold text-primary">{current.code}</span>}
                    </div>
                    <p className="text-xs text-muted-foreground">{current.direction}</p>
                    {current.items.length === 0 ? (
                        <p className="mt-2 text-sm text-muted-foreground">No remedy for this Devta in the catalog yet. Add it in Catalog first.</p>
                    ) : (
                        <ul className="mt-2 space-y-2">
                            {current.items.map((item) => {
                                const qty = quantities.get(item.catalog_item_id) ?? 0
                                const stock = item.in_stock <= 0 ? "Out of stock, order needed" : item.low ? `Running low: ${item.in_stock}` : `In stock: ${item.in_stock}`
                                return (
                                    <li key={item.catalog_item_id}>
                                        <div className="flex items-center gap-3">
                                            <div className="min-w-0 flex-1">
                                                <div className="truncate text-sm font-medium">{item.name}{item.size_ml ? ` (${item.size_ml}ml)` : ""}</div>
                                                <div className={cn("text-xs", item.in_stock <= 0 ? "text-rose-600 dark:text-rose-300" : "text-muted-foreground")}>
                                                    {rupees(item.unit_price)} · {stock}
                                                </div>
                                            </div>
                                            <Stepper value={qty} onChange={(n) => setQuantity(item.catalog_item_id, n)} />
                                        </div>
                                        {qty > 0 && (
                                            <Input className="mt-2 h-9 text-sm" aria-label={`Where the ${current.name} goes`} placeholder="Where? Shutter, main door, main gate"
                                                value={notes.get(item.catalog_item_id) ?? ""} onChange={(e) => setNote(item.catalog_item_id, e.target.value)} />
                                        )}
                                    </li>
                                )
                            })}
                        </ul>
                    )}
                </div>
            ) : (
                <p className="text-center text-sm text-muted-foreground">Tap a position to add its remedy. Tap again to take it off.</p>
            )}
        </div>
    )
}
