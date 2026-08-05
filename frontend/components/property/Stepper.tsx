"use client"

import { Minus, Plus } from "lucide-react"

import { Button } from "@/components/ui/button"

/** A minus, a count and a plus, for choosing how many pieces. */
export function Stepper({ value, onChange }: { value: number; onChange: (n: number) => void }) {
    return (
        <div className="flex items-center gap-1">
            <Button type="button" size="icon" variant="outline" className="h-9 w-9" disabled={value === 0} onClick={() => onChange(value - 1)} aria-label="Less">
                <Minus className="h-4 w-4" />
            </Button>
            <span className="w-7 text-center font-semibold tabular-nums">{value}</span>
            <Button type="button" size="icon" variant="outline" className="h-9 w-9" onClick={() => onChange(value + 1)} aria-label="More">
                <Plus className="h-4 w-4" />
            </Button>
        </div>
    )
}
