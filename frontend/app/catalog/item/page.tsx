"use client"

import * as React from "react"
import Link from "next/link"
import { useSearchParams } from "next/navigation"
import { ChevronLeft, ChevronRight, Home, X } from "lucide-react"

import { Empty, ErrorMessage, Loading, PageHeader, Section } from "@/components/common"
import { FormDialog } from "@/components/FormDialog"
import { HomeUseDialog } from "@/components/stock/HomeUseDialog"
import { Button } from "@/components/ui/button"
import { api, unwrap, type ItemUsage, type ItemUse } from "@/lib/api/client"
import { rupees, shortDate } from "@/lib/format"
import { useAction, useItemUsage } from "@/lib/queries"
import { cn } from "@/lib/utils"

type HomeUse = ItemUsage["home_uses"][number]

/** Charges grouped by property, keeping the newest-first order of the first charge in each. */
function byProperty(uses: ItemUse[]): ItemUse[][] {
    const groups = new Map<string, ItemUse[]>()
    for (const use of uses) groups.set(use.property_id, [...(groups.get(use.property_id) ?? []), use])
    return [...groups.values()]
}

function UseLine({ use }: { use: ItemUse }) {
    return (
        <li className={cn("flex items-baseline gap-3 text-sm", use.voided && "text-muted-foreground line-through")}>
            <span className="w-24 shrink-0 text-xs text-muted-foreground">{shortDate(use.charge_date)}</span>
            <span className="min-w-0 flex-1">
                {use.note ? <span className="font-medium">{use.note}</span> : <span className="text-muted-foreground">No note</span>}
                {use.voided && <span className="ml-2 text-xs no-underline">voided</span>}
            </span>
            <span className="shrink-0 text-right tabular-nums">
                {use.quantity} x {rupees(use.unit_price)}
                {use.earned != null && (
                    <span className={cn("block text-xs", use.earned < 0 ? "text-rose-600 dark:text-rose-300" : "text-emerald-700 dark:text-emerald-300")}
                        title="Price minus the cost on this date">earned {rupees(use.earned)}</span>
                )}
            </span>
        </li>
    )
}

function HomeLine({ use }: { use: HomeUse }) {
    const [confirming, setConfirming] = React.useState(false)
    const takeBack = useAction(
        () => unwrap(api.DELETE("/api/v1/stock/adjustments/{adjustment_id}", { params: { path: { adjustment_id: use.adjustment_id } } })),
        "Taken back",
    )
    return (
        <li className="flex items-center gap-3 text-sm">
            <span className="w-24 shrink-0 text-xs text-muted-foreground">{shortDate(use.adjusted_on)}</span>
            <span className="min-w-0 flex-1">{use.note ? <span className="font-medium">{use.note}</span> : <span className="text-muted-foreground">No note</span>}</span>
            <span className="shrink-0 text-right tabular-nums">
                {use.quantity}
                {use.cost != null && <span className="block text-xs text-muted-foreground">cost {rupees(use.cost)}</span>}
            </span>
            <Button size="icon" variant="ghost" aria-label="Take back this entry" onClick={() => setConfirming(true)}><X className="h-4 w-4" /></Button>
            <FormDialog open={confirming} onOpenChange={setConfirming} destructive submitLabel="Take back" busy={takeBack.isPending}
                title="Take back this entry?" description={`${use.quantity} used at home on ${shortDate(use.adjusted_on)} goes back into stock.`}
                onSubmit={() => takeBack.mutateAsync(undefined)}>
                {null}
            </FormDialog>
        </li>
    )
}

function UsageView({ id }: { id: string }) {
    const usage = useItemUsage(id)
    const [recording, setRecording] = React.useState(false)
    if (usage.isPending) return <Loading />
    if (usage.isError) return <ErrorMessage error={usage.error} />
    const { item, uses, total_quantity, property_count, home_uses } = usage.data
    const title = `${item.name}${item.size_ml ? ` ${item.size_ml}ml` : ""}`
    const atHome = home_uses.reduce((sum, use) => sum + use.quantity, 0)

    return (
        <>
            <Link href="/catalog" className="mb-2 inline-flex items-center text-sm text-muted-foreground"><ChevronLeft className="h-4 w-4" /> Catalog</Link>
            <PageHeader
                title={title}
                subtitle={(uses.length === 0
                    ? `${rupees(item.unit_price)} · not used on any property yet`
                    : `${rupees(item.unit_price)} · ${total_quantity} used across ${property_count} propert${property_count === 1 ? "y" : "ies"}`)
                    + (atHome > 0 ? ` · ${atHome} at home` : "")}
                action={item.kind === "remedy" && (
                    <Button variant="outline" onClick={() => setRecording(true)}><Home className="mr-1 h-4 w-4" /> Used at home</Button>
                )}
            />
            <Section title="Where it went">
                {uses.length === 0 ? (
                    <Empty>Not charged to anyone yet. It shows up here once it is on a property's bill.</Empty>
                ) : (
                    <ul className="space-y-3">
                        {byProperty(uses).map((group) => (
                            <li key={group[0].property_id} className="glass-card animate-pop-in p-3">
                                <Link href={`/property?id=${group[0].property_id}`} className="press mb-2 flex items-center gap-2">
                                    <span className="min-w-0 flex-1">
                                        <span className="block truncate font-medium">{group[0].client_name}</span>
                                        <span className="block truncate text-xs text-muted-foreground">{group[0].property_label}</span>
                                    </span>
                                    <ChevronRight className="h-4 w-4 shrink-0 text-muted-foreground" />
                                </Link>
                                <ul className="space-y-1.5 border-t border-amber-900/5 pt-2 dark:border-white/[0.06]">
                                    {group.map((use) => <UseLine key={use.charge_id} use={use} />)}
                                </ul>
                            </li>
                        ))}
                    </ul>
                )}
            </Section>
            {home_uses.length > 0 && (
                <Section title="Used at home">
                    <ul className="glass-card space-y-1.5 p-3">
                        {home_uses.map((use) => <HomeLine key={use.adjustment_id} use={use} />)}
                    </ul>
                </Section>
            )}
            {recording && <HomeUseDialog item={item} onOpenChange={setRecording} />}
        </>
    )
}

function Inner() {
    return <UsageView id={useSearchParams().get("id") ?? ""} />
}

export default function CatalogItemPage() {
    return <React.Suspense fallback={<Loading />}><Inner /></React.Suspense>
}
