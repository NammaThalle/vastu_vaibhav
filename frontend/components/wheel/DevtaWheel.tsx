"use client"

import * as React from "react"

import type { DevtaPosition } from "@/lib/api/client"
import { cn } from "@/lib/utils"

/** How well a position can be supplied: its remedy is not in the catalog, is out, is running low, or is in stock. */
export type Supply = "none" | "out" | "low" | "ok"

export function supplyOf(position: DevtaPosition): Supply {
    if (position.items.length === 0) return "none"
    if (position.items.every((item) => item.in_stock <= 0)) return "out"
    if (position.items.every((item) => item.low)) return "low"
    return "ok"
}

const SUPPLY_FILL: Record<Supply, string> = {
    ok: "fill-emerald-500/25 dark:fill-emerald-400/20",
    low: "fill-amber-500/35 dark:fill-amber-400/25",
    out: "fill-rose-500/35 dark:fill-rose-400/25",
    none: "fill-transparent",
}

const COMPASS = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"]

const C = 200
const rad = (deg: number) => (deg * Math.PI) / 180
const point = (r: number, deg: number) => `${(C + r * Math.sin(rad(deg))).toFixed(2)} ${(C - r * Math.cos(rad(deg))).toFixed(2)}`

/** A ring segment from bearing a0 to a1 (clockwise from North), between radii r0 and r1. */
function sector(r0: number, r1: number, a0: number, a1: number) {
    const end = a1 <= a0 ? a1 + 360 : a1
    const large = end - a0 > 180 ? 1 : 0
    return `M ${point(r1, a0)} A ${r1} ${r1} 0 ${large} 1 ${point(r1, end)} L ${point(r0, end)} A ${r0} ${r0} 0 ${large} 0 ${point(r0, a0)} Z`
}

const middle = (p: DevtaPosition) => (p.end <= p.start ? (p.start + p.end + 360) / 2 : (p.start + p.end) / 2) % 360

/** Name along the radius, turned over on the lower half so it always reads left to right. */
function radialLabel(r: number, deg: number) {
    const flip = deg > 90 && deg < 270
    return `translate(${point(r, deg)}) rotate(${flip ? deg + 90 : deg - 90})`
}

export function DevtaWheel({ positions, selected, matches, onSelect }: {
    positions: DevtaPosition[]
    selected: string | null
    matches: Set<string> | null   // null when nothing is being searched
    onSelect: (key: string) => void
}) {
    const picked = positions.find((p) => p.key === selected)
    const pickedCompass = picked && picked.ring === "outer" ? Math.round(middle(picked) / 22.5) % 16 : null

    const piece = (p: DevtaPosition, r0: number, r1: number) => {
        const supply = supplyOf(p)
        const dim = matches !== null && !matches.has(p.key)
        const isSelected = selected === p.key
        const deg = middle(p)
        const label = p.ring === "outer" ? p.code! : p.name
        return (
            <g key={p.key} role="button" tabIndex={0} aria-label={`${p.name}, ${p.direction}`} aria-pressed={isSelected}
                className={cn("cursor-pointer outline-none transition-opacity duration-200 [&:focus-visible>path]:stroke-primary [&:focus-visible>path]:stroke-[2.5]", dim && "opacity-25")}
                onClick={() => onSelect(p.key)}
                onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onSelect(p.key) } }}>
                <path d={sector(r0, r1, p.start, p.end)}
                    className={cn("transition-colors duration-150 hover:brightness-110", SUPPLY_FILL[supply],
                        isSelected ? "stroke-primary stroke-[3]" : cn("stroke-foreground/25 stroke-[0.7]", supply === "none" && "[stroke-dasharray:2_2]"),
                        matches?.has(p.key) && !isSelected && "stroke-primary stroke-[1.8]")} />
                <text transform={p.ring === "outer" ? `translate(${point((r0 + r1) / 2, deg)})` : radialLabel((r0 + r1) / 2, deg)}
                    textAnchor="middle" dominantBaseline="central"
                    className={cn("pointer-events-none select-none fill-foreground", p.ring === "outer" ? "text-[8.5px] font-semibold" : "text-[6.6px] font-medium",
                        supply === "none" && "fill-muted-foreground")}>
                    {label}
                </text>
            </g>
        )
    }

    const centre = positions.find((p) => p.ring === "centre")
    return (
        <svg viewBox="0 0 400 400" className="mx-auto w-full max-w-[600px]" role="group" aria-label="Vastu wheel">
            <circle cx={C} cy={C} r={197} className="fill-background/40 stroke-foreground/20" strokeWidth={1} />
            {COMPASS.map((name, i) => (
                <text key={name} transform={`translate(${point(183, i * 22.5)})`} textAnchor="middle" dominantBaseline="central"
                    className={cn("pointer-events-none select-none text-[7.5px] font-medium", i % 4 === 0 ? "fill-foreground" : "fill-muted-foreground",
                        pickedCompass === i && "fill-primary text-[9px] font-bold")}>
                    {name}
                </text>
            ))}
            <circle cx={C} cy={C} r={170} className="fill-none stroke-foreground/15" strokeWidth={0.6} />
            {positions.filter((p) => p.ring === "outer").map((p) => piece(p, 113, 167))}
            {positions.filter((p) => p.ring === "inner").map((p) => piece(p, 36, 109))}
            {centre && (
                <g role="button" tabIndex={0} aria-label="Brahma, centre" aria-pressed={selected === centre.key}
                    className={cn("cursor-pointer outline-none transition-opacity duration-200 [&:focus-visible>circle]:stroke-primary", matches !== null && !matches.has(centre.key) && "opacity-25")}
                    onClick={() => onSelect(centre.key)}
                    onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onSelect(centre.key) } }}>
                    <circle cx={C} cy={C} r={33} className={cn(SUPPLY_FILL[supplyOf(centre)], selected === centre.key ? "stroke-primary stroke-[3]" : "stroke-foreground/25 stroke-[0.7]")} />
                    <text x={C} y={C} textAnchor="middle" dominantBaseline="central" className="pointer-events-none select-none fill-foreground text-[8px] font-semibold">Brahma</text>
                </g>
            )}
        </svg>
    )
}
