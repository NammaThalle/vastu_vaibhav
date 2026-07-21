"use client"

import * as React from "react"

import { Field } from "@/components/common"
import { FormDialog } from "@/components/FormDialog"
import { Input } from "@/components/ui/input"
import { api, unwrap, type CatalogItem } from "@/lib/api/client"
import { todayIso } from "@/lib/format"
import { useAction } from "@/lib/queries"

/** Pieces taken for use at home. They leave stock and are valued at cost, but are never a sale,
 *  so they stay out of earnings and client records. */
export function HomeUseDialog({ item, onOpenChange }: { item: CatalogItem; onOpenChange: (o: boolean) => void }) {
    const [quantity, setQuantity] = React.useState("1")
    const [day, setDay] = React.useState(todayIso())
    const [note, setNote] = React.useState("")
    const save = useAction(
        () => unwrap(api.POST("/api/v1/stock/adjustments", {
            body: { catalog_item_id: item.id, kind: "home", quantity: Number(quantity), adjusted_on: day, reason: note.trim() || null },
        })),
        "Recorded as used at home",
    )
    return (
        <FormDialog open onOpenChange={onOpenChange} title="Used at home"
            description={`${item.name}${item.size_ml ? ` ${item.size_ml}ml` : ""} taken for your own use. It leaves stock at cost and is not a sale.`}
            submitLabel="Save" disabled={!(Number(quantity) > 0)} busy={save.isPending} onSubmit={() => save.mutateAsync(undefined)}>
            <div className="grid grid-cols-2 gap-3">
                <Field label="How many">
                    <Input type="number" inputMode="numeric" min={1} step={1} required autoFocus value={quantity} onChange={(e) => setQuantity(e.target.value)} />
                </Field>
                <Field label="On">
                    <Input type="date" required value={day} onChange={(e) => setDay(e.target.value)} />
                </Field>
            </div>
            <Field label="Note" hint="Where it went, if you like">
                <Input value={note} maxLength={300} onChange={(e) => setNote(e.target.value)} />
            </Field>
        </FormDialog>
    )
}
