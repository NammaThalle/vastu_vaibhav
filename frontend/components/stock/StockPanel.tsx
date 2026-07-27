"use client"

import * as React from "react"
import Link from "next/link"
import { ClipboardPaste, ListChecks, PackageSearch, RefreshCw, Truck } from "lucide-react"

import { PasteOrderDialog } from "@/components/stock/PasteOrderDialog"
import { Button } from "@/components/ui/button"
import { api, unwrap, type StockOverview } from "@/lib/api/client"
import { useAction, useMe } from "@/lib/queries"
import { cn } from "@/lib/utils"

function ago(iso: string): string {
    const minutes = Math.round((Date.now() - new Date(iso).getTime()) / 60000)
    if (minutes < 2) return "just now"
    if (minutes < 60) return `${minutes} minutes ago`
    const hours = Math.round(minutes / 60)
    if (hours < 36) return `${hours} hour${hours === 1 ? "" : "s"} ago`
    return `${Math.round(hours / 24)} days ago`
}

/** A running sync: signing in and listing orders first, then a bar that fills as each order is read. */
function SyncProgress({ toRead, read }: { toRead: number | null; read: number }) {
    if (toRead === null) return <span className="text-muted-foreground">Signing in to the supplier and listing orders...</span>
    if (toRead === 0) return <span className="text-muted-foreground">No new orders. Finishing up...</span>
    const percent = Math.round((Math.min(read, toRead) / toRead) * 100)
    return (
        <span className="block w-full">
            <span className="flex justify-between gap-3 text-muted-foreground">
                <span>Reading order {Math.min(read + 1, toRead)} of {toRead}</span>
                <span className="tabular-nums">{percent}%</span>
            </span>
            <span className="mt-2 block h-2 w-full overflow-hidden rounded-full bg-black/5 dark:bg-white/10"
                role="progressbar" aria-valuemin={0} aria-valuemax={toRead} aria-valuenow={read} aria-label="Supplier orders read">
                <span className="block h-full rounded-full bg-gradient-to-r from-amber-400 via-orange-500 to-rose-500 transition-[width] duration-700 ease-out"
                    style={{ width: `${Math.max(percent, 3)}%` }} />
            </span>
        </span>
    )
}

/** Stock at a glance on the Catalog screen: sync status, what needs attention, and the actions. */
/** Remedies promised on approved quotes, against the shelf and orders on the way. Ones still to
 *  order come first; covered ones fold away, since a big quote can need dozens of remedies. */
function ToOrderList({ items }: { items: StockOverview["to_order"] }) {
    const [showCovered, setShowCovered] = React.useState(false)
    const short = items.filter((i) => i.to_order > 0)
    const covered = items.filter((i) => i.to_order === 0)
    const shown = showCovered ? [...short, ...covered] : short
    return (
        <div className="mt-3 rounded-2xl border border-sky-500/20 bg-sky-400/[0.06] p-3">
            <div className="mb-1.5 text-xs font-semibold uppercase tracking-[0.14em] text-muted-foreground">
                For approved quotes {short.length === 0 ? "· all covered" : `· ${short.length} to order`}
            </div>
            {shown.length > 0 && (
                <ul className="space-y-1 text-sm">
                    {shown.map((i) => (
                        <li key={i.catalog_item_id} className="flex items-baseline gap-2">
                            <span className="min-w-0 flex-1 truncate">{i.name}{i.size_ml ? ` ${i.size_ml}ml` : ""}</span>
                            <span className="shrink-0 text-xs text-muted-foreground tabular-nums">
                                need {i.needed} · have {Math.max(0, i.in_stock)}{i.on_the_way > 0 && ` · coming ${i.on_the_way}`}
                            </span>
                            <span className={cn("w-16 shrink-0 text-right text-xs font-semibold tabular-nums",
                                i.to_order > 0 ? "text-rose-700 dark:text-rose-300" : "text-emerald-700 dark:text-emerald-300")}>
                                {i.to_order > 0 ? `order ${i.to_order}` : "covered"}
                            </span>
                        </li>
                    ))}
                </ul>
            )}
            {covered.length > 0 && (
                <button type="button" className="mt-1.5 text-xs text-primary underline-offset-2 hover:underline" onClick={() => setShowCovered(!showCovered)}>
                    {showCovered ? "Hide covered" : `${covered.length} more covered by stock or orders on the way`}
                </button>
            )}
        </div>
    )
}

export function StockPanel({ overview }: { overview: StockOverview }) {
    const me = useMe()
    const [pasting, setPasting] = React.useState(false)
    const sync = useAction(() => unwrap(api.POST("/api/v1/supplier/sync")), "Fetching orders from the supplier")
    const { sync: status, products_to_match, orders_to_review } = overview
    const counted = overview.items.some((i) => i.counted_on)

    return (
        <section className="glass-card animate-pop-in mb-5 p-4">
            <div className="flex items-start justify-between gap-3">
                <div className="min-w-0 flex-1">
                    <h2 className="text-xs font-semibold uppercase tracking-[0.14em] text-muted-foreground">Stock and supplier</h2>
                    <p className="mt-1 text-sm">
                        {!status.enabled
                            ? "Orders are pasted by hand. Add the supplier login on the server to fetch them every morning."
                            : status.running
                                ? <SyncProgress toRead={status.orders_to_read} read={status.orders_read} />
                                : status.last_run_at
                                    ? <>Last checked {ago(status.last_run_at)}{status.last_ok === false && <span className="text-rose-600 dark:text-rose-300">: {status.last_message}</span>}</>
                                    : "Not fetched yet."}
                    </p>
                </div>
                {status.enabled && me.data?.is_admin && (
                    <Button size="icon" variant="outline" aria-label="Fetch supplier orders now" disabled={status.running || sync.isPending}
                        onClick={() => sync.mutate(undefined)}>
                        <RefreshCw className={cn("h-4 w-4", (status.running || sync.isPending) && "animate-spin")} />
                    </Button>
                )}
            </div>

            {(products_to_match > 0 || orders_to_review > 0 || !counted) && (
                <div className="mt-3 flex flex-wrap gap-2">
                    {products_to_match > 0 && (
                        <Link href="/supplier/match" className="press rounded-full border border-amber-500/30 bg-amber-400/15 px-3 py-1 text-xs font-medium text-amber-800 dark:text-amber-200">
                            {products_to_match} product{products_to_match === 1 ? "" : "s"} to match
                        </Link>
                    )}
                    {orders_to_review > 0 && (
                        <Link href="/supplier" className="press rounded-full border border-sky-500/30 bg-sky-400/15 px-3 py-1 text-xs font-medium text-sky-800 dark:text-sky-200">
                            {orders_to_review} order{orders_to_review === 1 ? "" : "s"} to check
                        </Link>
                    )}
                    {!counted && (
                        <Link href="/stock/count" className="press rounded-full border border-rose-500/30 bg-rose-400/15 px-3 py-1 text-xs font-medium text-rose-800 dark:text-rose-200">
                            Count your stock once to start
                        </Link>
                    )}
                </div>
            )}

            {overview.to_order.length > 0 && <ToOrderList items={overview.to_order} />}

            <div className="mt-3 grid grid-cols-3 gap-2">
                <Button variant="outline" className="h-12 flex-col gap-0.5 rounded-2xl text-xs" onClick={() => setPasting(true)}>
                    <ClipboardPaste className="h-4 w-4" /> Paste order
                </Button>
                <Button asChild variant="outline" className="h-12 flex-col gap-0.5 rounded-2xl text-xs">
                    <Link href="/stock/count"><ListChecks className="h-4 w-4" /> Count stock</Link>
                </Button>
                <Button asChild variant="outline" className="h-12 flex-col gap-0.5 rounded-2xl text-xs">
                    <Link href="/supplier"><Truck className="h-4 w-4" /> Purchases</Link>
                </Button>
            </div>
            {pasting && <PasteOrderDialog onOpenChange={setPasting} />}
        </section>
    )
}

export function StockBadge({ inStock, low, counted }: { inStock: number; low: boolean; counted: boolean }) {
    if (!counted) return <span className="text-xs text-muted-foreground"><PackageSearch className="mr-1 inline h-3 w-3" />not counted</span>
    return (
        <span className={cn("rounded-full px-2 py-0.5 text-xs font-semibold tabular-nums",
            inStock <= 0 ? "bg-rose-500/15 text-rose-700 dark:text-rose-300"
                : low ? "bg-amber-500/15 text-amber-800 dark:text-amber-200"
                    : "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300")}>
            {inStock} in stock
        </span>
    )
}
