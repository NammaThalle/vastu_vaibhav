"use client"

import { rupees } from "@/lib/format"

type Row = { month: string; net: number; collected: number }

const compact = (n: number) =>
    n >= 10_000_000 ? `${(n / 10_000_000).toFixed(1)}Cr` : n >= 100_000 ? `${(n / 100_000).toFixed(1)}L` : n >= 1000 ? `${Math.round(n / 1000)}k` : String(n)

const monthName = (month: string) => new Date(Number(month.slice(0, 4)), Number(month.slice(5)) - 1, 1).toLocaleDateString("en-IN", { month: "short" })

/** Net sales and collections for each month, as paired bars. */
export function MonthlyChart({ rows }: { rows: Row[] }) {
    const top = Math.max(1, ...rows.flatMap((r) => [r.net, r.collected]))
    const ticks = [1, 0.5, 0]
    return (
        <div>
            <div className="mb-3 flex items-center gap-4 text-xs text-muted-foreground">
                <span className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-sm bg-primary" /> Sales</span>
                <span className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-sm bg-emerald-500" /> Money received</span>
            </div>
            <div className="flex gap-2">
                <div className="flex h-40 flex-col justify-between pb-0 text-right text-[10px] tabular-nums text-muted-foreground">
                    {ticks.map((t) => <span key={t}>{compact(Math.round(top * t))}</span>)}
                </div>
                <div className="relative flex-1">
                    <div aria-hidden className="absolute inset-x-0 top-0 flex h-40 flex-col justify-between">
                        {ticks.map((t) => <div key={t} className="border-t border-dashed border-amber-900/10 dark:border-white/10" />)}
                    </div>
                    <div className="relative flex h-40 items-end gap-1.5">
                        {rows.map((r) => (
                            <div key={r.month} className="flex h-full flex-1 items-end justify-center gap-0.5"
                                title={`${monthName(r.month)}: sales ${rupees(r.net)}, money received ${rupees(r.collected)}`}>
                                <div className="w-full max-w-4 rounded-t bg-primary" style={{ height: `${(Math.max(r.net, 0) / top) * 100}%` }} />
                                <div className="w-full max-w-4 rounded-t bg-emerald-500" style={{ height: `${(r.collected / top) * 100}%` }} />
                            </div>
                        ))}
                    </div>
                    <div className="mt-1.5 flex gap-1.5">
                        {rows.map((r) => <span key={r.month} className="flex-1 text-center text-[10px] text-muted-foreground">{monthName(r.month)}</span>)}
                    </div>
                </div>
            </div>
        </div>
    )
}
