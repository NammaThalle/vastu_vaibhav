"use client"

import * as React from "react"
import Link from "next/link"
import { Search, X } from "lucide-react"

import { Empty, ErrorMessage, Loading, PageHeader } from "@/components/common"
import { DevtaWheel, supplyOf, type Supply } from "@/components/wheel/DevtaWheel"
import { Input } from "@/components/ui/input"
import type { DevtaPosition } from "@/lib/api/client"
import { rupees } from "@/lib/format"
import { useDevtas } from "@/lib/queries"
import { cn } from "@/lib/utils"

const SUPPLY_TEXT: Record<Supply, { label: string; dot: string }> = {
    ok: { label: "In stock", dot: "bg-emerald-500" },
    low: { label: "Running low", dot: "bg-amber-500" },
    out: { label: "Out of stock", dot: "bg-rose-500" },
    none: { label: "Not in the catalog", dot: "border border-dashed border-muted-foreground" },
}

const RING_TEXT = { centre: "At the centre", inner: "Inner ring, around Brahma", outer: "Outer ring, entrance position" }

const degrees = (n: number) => `${Number.isInteger(n) ? n : n.toFixed(2).replace(/0$/, "")}°`

function Detail({ position }: { position: DevtaPosition }) {
    return (
        <div className="glass-card p-4">
            <div className="flex items-baseline gap-2">
                <h2 className="text-xl font-bold tracking-tight">{position.name}</h2>
                {position.code && <span className="rounded-md bg-primary/10 px-1.5 py-0.5 text-sm font-semibold text-primary">{position.code}</span>}
            </div>
            <p className="mt-1 text-sm text-muted-foreground">
                {position.direction}
                {position.ring === "outer" && `, ${degrees(position.start)} to ${degrees(position.end)}`}
            </p>
            <p className="text-xs text-muted-foreground">{RING_TEXT[position.ring as keyof typeof RING_TEXT]}</p>
            <div className="mt-3 border-t pt-3">
                {position.items.length === 0 ? (
                    <p className="text-sm text-muted-foreground">
                        No remedy for this Devta in the catalog yet. <Link href="/catalog" className="text-primary underline-offset-2 hover:underline">Add it in Catalog</Link>.
                    </p>
                ) : (
                    <ul className="space-y-2">
                        {position.items.map((item) => {
                            const state = item.in_stock <= 0 ? "out" : item.low ? "low" : "ok"
                            return (
                                <li key={item.catalog_item_id} className="flex items-center gap-3">
                                    <span className={cn("h-2.5 w-2.5 shrink-0 rounded-full", SUPPLY_TEXT[state].dot)} />
                                    <div className="min-w-0 flex-1">
                                        <div className="truncate text-sm font-medium">{item.name}{item.size_ml ? ` (${item.size_ml}ml)` : ""}</div>
                                        <div className="text-xs text-muted-foreground">
                                            {SUPPLY_TEXT[state].label}{item.in_stock > 0 ? `: ${item.in_stock}` : ""}
                                        </div>
                                    </div>
                                    <div className="text-sm font-medium tabular-nums">{rupees(item.unit_price)}</div>
                                </li>
                            )
                        })}
                    </ul>
                )}
            </div>
        </div>
    )
}

function Legend({ positions }: { positions: DevtaPosition[] }) {
    const counts = { ok: 0, low: 0, out: 0, none: 0 } as Record<Supply, number>
    for (const p of positions) counts[supplyOf(p)] += 1
    return (
        <div className="glass-card p-4">
            <p className="text-sm text-muted-foreground">
                Tap a position on the wheel, or search by Devta, code (E2) or direction. Each position is tinted by the stock of its remedy.
            </p>
            <ul className="mt-3 grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
                {(Object.keys(SUPPLY_TEXT) as Supply[]).map((key) => (
                    <li key={key} className="flex items-center gap-2">
                        <span className={cn("h-3 w-3 shrink-0 rounded-sm", SUPPLY_TEXT[key].dot)} />
                        <span>{SUPPLY_TEXT[key].label}</span>
                        <span className="ml-auto tabular-nums text-muted-foreground">{counts[key]}</span>
                    </li>
                ))}
            </ul>
        </div>
    )
}

export default function WheelPage() {
    const devtas = useDevtas()
    const [query, setQuery] = React.useState("")
    const [selected, setSelected] = React.useState<string | null>(null)

    if (devtas.isPending) return <Loading />
    if (devtas.isError) return <ErrorMessage error={devtas.error} />
    const positions = devtas.data

    const terms = query.toLowerCase().split(/\s+/).filter(Boolean)
    const found = terms.length
        ? positions.filter((p) => {
            const text = `${p.name} ${p.code ?? ""} ${p.key} ${p.direction}`.toLowerCase()
            return terms.every((t) => text.includes(t))
        })
        : null
    const matches = found ? new Set(found.map((p) => p.key)) : null
    const current = positions.find((p) => p.key === selected) ?? null
    const choose = (key: string) => setSelected(key === selected ? null : key)

    return (
        <>
            <PageHeader title="Vastu wheel" subtitle="The 45 Devtas of the main-door chart, with the remedy and stock for each." />
            <div className="relative mb-4 max-w-xl">
                <Search className="absolute left-3 top-3 h-4 w-4 text-muted-foreground" />
                <Input className="pl-9 pr-9" placeholder="Search Devta, code or direction" value={query}
                    onChange={(e) => setQuery(e.target.value)}
                    onKeyDown={(e) => { if (e.key === "Enter" && found?.length) setSelected(found[0].key) }} />
                {query && (
                    <button className="absolute right-3 top-3 text-muted-foreground" aria-label="Clear search" onClick={() => setQuery("")}>
                        <X className="h-4 w-4" />
                    </button>
                )}
            </div>
            <div className="grid gap-5 lg:grid-cols-[minmax(0,1.7fr)_minmax(0,1fr)] lg:items-center">
                <DevtaWheel positions={positions} selected={selected} matches={matches} onSelect={choose} />
                <div className="space-y-3">
                    {found && (
                        found.length === 0 ? <Empty>{`Nothing matches "${query.trim()}".`}</Empty> : (
                            <ul className="flex flex-wrap gap-1.5">
                                {found.slice(0, 12).map((p) => (
                                    <li key={p.key}>
                                        <button onClick={() => setSelected(p.key)}
                                            className={cn("press rounded-full border px-2.5 py-1 text-sm", p.key === selected ? "border-primary bg-primary/10 text-primary" : "border-border")}>
                                            {p.name}{p.code ? ` ${p.code}` : ""}
                                        </button>
                                    </li>
                                ))}
                                {found.length > 12 && <li className="px-1 py-1 text-sm text-muted-foreground">and {found.length - 12} more</li>}
                            </ul>
                        )
                    )}
                    {current ? <Detail position={current} /> : <Legend positions={positions} />}
                </div>
            </div>
        </>
    )
}
