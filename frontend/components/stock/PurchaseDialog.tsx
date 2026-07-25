"use client"

import * as React from "react"
import { useRouter } from "next/navigation"
import { Plus, X } from "lucide-react"

import { Field, NativeSelect } from "@/components/common"
import { FormDialog } from "@/components/FormDialog"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { api, unwrap } from "@/lib/api/client"
import { todayIso } from "@/lib/format"
import { bySection } from "@/lib/catalog-groups"
import { useAction, useCatalog, useCatalogGroups } from "@/lib/queries"

type Line = { catalog_item_id: string; quantity: string; unit_cost: string }
const emptyLine: Line = { catalog_item_id: "", quantity: "1", unit_cost: "" }

/** A purchase from a vendor outside the supplier sync (a Surya Pratima, say). It is saved as a
 *  received order, so the pieces go into stock and the item gets a dated cost. */
export function PurchaseDialog({ vendors, onOpenChange }: { vendors: string[]; onOpenChange: (o: boolean) => void }) {
    const router = useRouter()
    const remedies = (useCatalog().data ?? []).filter((i) => i.kind === "remedy")
    const sections = bySection(remedies, useCatalogGroups().data ?? [])
    const [vendor, setVendor] = React.useState("")
    const [purchasedOn, setPurchasedOn] = React.useState(todayIso())
    const [reference, setReference] = React.useState("")
    const [lines, setLines] = React.useState<Line[]>([emptyLine])
    const setLine = (index: number, change: Partial<Line>) => setLines(lines.map((l, i) => (i === index ? { ...l, ...change } : l)))

    const save = useAction(
        () => unwrap(api.POST("/api/v1/supplier/purchases", {
            body: {
                vendor, purchased_on: purchasedOn, reference: reference.trim() || null,
                lines: lines.map((l) => ({ catalog_item_id: l.catalog_item_id, quantity: Number(l.quantity), unit_cost: Number(l.unit_cost) })),
            },
        })),
        "Purchase recorded",
    )
    const ready = vendor.trim() !== "" && lines.every((l) => l.catalog_item_id && Number(l.quantity) > 0 && l.unit_cost !== "")

    return (
        <FormDialog open onOpenChange={onOpenChange} title="Record a purchase"
            description="Remedies bought from another vendor. They go into stock on the day bought, and the price paid becomes their cost."
            submitLabel="Save purchase" disabled={!ready} busy={save.isPending}
            onSubmit={async () => { const order = await save.mutateAsync(undefined); router.push(`/supplier/order?id=${order.id}`) }}>
            <Field label="Vendor">
                <Input list="vendors" required autoFocus value={vendor} onChange={(e) => setVendor(e.target.value)} placeholder="Who you bought from" />
                <datalist id="vendors">{vendors.map((name) => <option key={name} value={name} />)}</datalist>
            </Field>
            <div className="grid grid-cols-2 gap-3">
                <Field label="Bought on">
                    <Input type="date" required value={purchasedOn} onChange={(e) => setPurchasedOn(e.target.value)} />
                </Field>
                <Field label="Bill number" hint="If there is one">
                    <Input value={reference} onChange={(e) => setReference(e.target.value)} />
                </Field>
            </div>
            {lines.map((line, index) => (
                <div key={index} className="space-y-2 rounded-2xl border border-amber-900/10 p-3 dark:border-white/10">
                    <div className="flex items-center gap-2">
                        <NativeSelect required aria-label="Remedy" value={line.catalog_item_id} onChange={(e) => setLine(index, { catalog_item_id: e.target.value })}>
                            <option value="">Choose a remedy</option>
                            {sections.map((section) => (
                                <optgroup key={section.group?.id ?? "none"} label={section.group?.name ?? "No group"}>
                                    {section.items.map((item) => (
                                        <option key={item.id} value={item.id}>{item.name}{item.size_ml ? ` ${item.size_ml}ml` : ""}</option>
                                    ))}
                                </optgroup>
                            ))}
                        </NativeSelect>
                        {lines.length > 1 && (
                            <Button type="button" size="icon" variant="ghost" aria-label="Remove this line"
                                onClick={() => setLines(lines.filter((_, i) => i !== index))}><X className="h-4 w-4" /></Button>
                        )}
                    </div>
                    <div className="grid grid-cols-2 gap-2">
                        <Field label="How many">
                            <Input type="number" inputMode="numeric" min={1} step={1} required value={line.quantity} onChange={(e) => setLine(index, { quantity: e.target.value })} />
                        </Field>
                        <Field label="Price of one">
                            <Input type="number" inputMode="numeric" min={0} step={1} required value={line.unit_cost} onChange={(e) => setLine(index, { unit_cost: e.target.value })} />
                        </Field>
                    </div>
                </div>
            ))}
            <Button type="button" variant="outline" className="w-full" onClick={() => setLines([...lines, emptyLine])}>
                <Plus className="mr-1 h-4 w-4" /> Another remedy
            </Button>
        </FormDialog>
    )
}
