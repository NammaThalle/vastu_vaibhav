"use client"

import * as React from "react"
import { ClipboardList, FilePlus2, FileText, Minus, MoreVertical, Plus } from "lucide-react"

import { Field, Section } from "@/components/common"
import { FormDialog } from "@/components/FormDialog"
import { SummaryDialog, VoidDialog, type VoidTarget } from "@/components/property/dialogs"
import { DocumentDialog, type DocumentRequest } from "@/components/property/DocumentDialog"
import { ItemsDialog } from "@/components/property/ItemsDialog"
import { Button } from "@/components/ui/button"
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu"
import { Input } from "@/components/ui/input"
import { api, unwrap, type Bill, type PropertyDetail, type Quote } from "@/lib/api/client"
import { rupees, shortDate, todayIso } from "@/lib/format"
import { useAction } from "@/lib/queries"
import { cn } from "@/lib/utils"

type Open =
    | { kind: "bill" }
    | { kind: "quote" }
    | { kind: "editQuote"; quote: Quote }
    | { kind: "approve"; quote: Quote }
    | { kind: "accept"; quote: Quote }
    | { kind: "summary" }
    | { kind: "void"; target: VoidTarget }
    | null

export const billPdf = (bill: Bill, clientName: string): DocumentRequest => ({
    title: `Bill ${bill.bill_no}`,
    path: `/api/v1/bills/${bill.id}/pdf`,
    shareText: `Bill ${bill.bill_no} for ${clientName}`,
})

const quotePdf = (quote: Quote): DocumentRequest => ({ title: `Quote ${quote.quote_no}`, path: `/api/v1/quotes/${quote.id}/pdf` })

/** Every item by its own name, with where it goes: for the installer, not the client. */
const detailed = (request: DocumentRequest): DocumentRequest => ({
    title: `${request.title}, detailed`, path: `${request.path}?detail=true`, shareText: request.shareText && `${request.shareText} (detailed)`,
})

function Menu({ items }: { items: { label: string; onSelect: () => void; destructive?: boolean }[] }) {
    return (
        <DropdownMenu>
            <DropdownMenuTrigger asChild>
                <Button variant="ghost" size="icon" className="h-8 w-8 shrink-0" aria-label="Document options">
                    <MoreVertical className="h-4 w-4" />
                </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end">
                {items.map((item) => (
                    <DropdownMenuItem key={item.label} onSelect={item.onSelect} className={cn(item.destructive && "text-destructive")}>
                        {item.label}
                    </DropdownMenuItem>
                ))}
            </DropdownMenuContent>
        </DropdownMenu>
    )
}

/** Issuing a bill uses up a number for good, so it asks first. */
function NewBillDialog({ property, onDone, onOpenChange }: { property: PropertyDetail; onDone: (bill: Bill) => void; onOpenChange: (o: boolean) => void }) {
    const [date, setDate] = React.useState(todayIso())
    const make = useAction(
        () => unwrap(api.POST("/api/v1/properties/{property_id}/bills", { params: { path: { property_id: property.id } }, body: { issued_on: date } })),
        "Bill made",
    )
    const { billed, paid, balance } = property.summary
    return (
        <FormDialog open onOpenChange={onOpenChange} title="Make a bill"
            description={`Lists every charge so far: ${rupees(billed)} billed, ${rupees(paid)} paid, ${rupees(balance)} ${balance < 0 ? "advance" : "due"}. It gets the next bill number, which is kept even if the bill is cancelled.`}
            submitLabel="Make bill" busy={make.isPending}
            onSubmit={async () => onDone(await make.mutateAsync(undefined))}>
            <Field label="Bill date">
                <Input type="date" required value={date} onChange={(e) => setDate(e.target.value)} />
            </Field>
        </FormDialog>
    )
}

/** The client said yes. Its remedies count as needed (the Catalog lists what to order) until it
 *  goes on the bill on the installation day. An advance is recorded with Payment as usual. */
function ApproveQuoteDialog({ quote, onOpenChange }: { quote: Quote; onOpenChange: (o: boolean) => void }) {
    const [date, setDate] = React.useState(todayIso())
    const approve = useAction(
        () => unwrap(api.POST("/api/v1/quotes/{quote_id}/approve", { params: { path: { quote_id: quote.id } }, body: { approved_on: date } })),
        "Marked approved",
    )
    return (
        <FormDialog open onOpenChange={onOpenChange} title={`Quote ${quote.quote_no} approved?`}
            description="Nothing is due yet. Its remedies show under To order in the Catalog until you add it to the bill on the installation day. Record any advance with Payment."
            submitLabel="Mark approved" busy={approve.isPending} onSubmit={() => approve.mutateAsync(undefined)}>
            <Field label="Approved on">
                <Input type="date" required value={date} onChange={(e) => setDate(e.target.value)} />
            </Field>
        </FormDialog>
    )
}

/** One visit's installation: pick what went in (all that is left, to start with). The quote's
 *  discount is shared in proportion to the value of this visit, and the last visit takes the rest. */
function AcceptQuoteDialog({ quote, onOpenChange }: { quote: Quote; onOpenChange: (o: boolean) => void }) {
    const [date, setDate] = React.useState(todayIso())
    const items = quote.lines.filter((l) => l.kind === "charge")
    const left = items.filter((l) => l.left_to_bill > 0)
    const [picked, setPicked] = React.useState<Record<string, number>>(Object.fromEntries(left.map((l) => [l.id, l.left_to_bill])))
    const pick = (id: string, n: number, max: number) => setPicked({ ...picked, [id]: Math.max(0, Math.min(max, n)) })

    const itemsTotal = items.reduce((sum, l) => sum + l.amount, 0)
    const thisVisit = left.reduce((sum, l) => sum + (picked[l.id] ?? 0) * l.unit_price, 0)
    const completes = left.every((l) => (picked[l.id] ?? 0) === l.left_to_bill)
    const discount = quote.lines.filter((l) => l.kind === "discount").reduce((sum, d) => sum + (completes || !itemsTotal
        ? d.left_to_bill : Math.min(d.left_to_bill, Math.round(d.amount * thisVisit / itemsTotal))), 0)
    const pieces = Object.values(picked).reduce((sum, n) => sum + n, 0)

    const accept = useAction(
        () => unwrap(api.POST("/api/v1/quotes/{quote_id}/accept", {
            params: { path: { quote_id: quote.id } },
            body: { charge_date: date, lines: left.filter((l) => picked[l.id] > 0).map((l) => ({ quote_line_id: l.id, quantity: picked[l.id] })) },
        })),
        completes ? "Quote fully on the bill" : "This visit added to the bill",
    )
    return (
        <FormDialog open onOpenChange={onOpenChange} title={`Installed from quote ${quote.quote_no}`}
            description="What went in on this visit goes on the bill and leaves stock. The rest stays on the quote for the next visit."
            submitLabel={pieces ? `Add to bill: ${rupees(thisVisit - discount)}` : "Add to bill"} disabled={pieces === 0}
            busy={accept.isPending} onSubmit={() => accept.mutateAsync(undefined)}>
            <Field label="Visit date">
                <Input type="date" required value={date} onChange={(e) => setDate(e.target.value)} />
            </Field>
            <div className="flex items-center justify-between text-xs">
                <span className="text-muted-foreground">{left.length} item{left.length === 1 ? "" : "s"} left to install</span>
                <span className="space-x-3">
                    <button type="button" className="text-primary" onClick={() => setPicked(Object.fromEntries(left.map((l) => [l.id, l.left_to_bill])))}>All</button>
                    <button type="button" className="text-primary" onClick={() => setPicked({})}>None</button>
                </span>
            </div>
            <ul className="max-h-[40dvh] divide-y divide-amber-900/5 overflow-y-auto rounded-2xl border border-white/70 bg-white/50 dark:divide-white/[0.06] dark:border-white/[0.08] dark:bg-white/[0.03]">
                {left.map((line) => (
                    <li key={line.id} className="flex items-center gap-2 px-3 py-2">
                        <span className="min-w-0 flex-1 text-sm">
                            <span className="block truncate">{line.description}</span>
                            <span className="block text-xs text-muted-foreground">
                                {line.billed_quantity > 0 ? `${line.billed_quantity} of ${line.quantity} already in · ` : ""}{rupees(line.unit_price)} each{line.note ? ` · ${line.note}` : ""}
                            </span>
                        </span>
                        <Button type="button" size="icon" variant="outline" className="h-8 w-8" aria-label={`One less ${line.description}`}
                            onClick={() => pick(line.id, (picked[line.id] ?? 0) - 1, line.left_to_bill)}><Minus className="h-3 w-3" /></Button>
                        <span className="w-10 text-center text-sm tabular-nums">{picked[line.id] ?? 0}/{line.left_to_bill}</span>
                        <Button type="button" size="icon" variant="outline" className="h-8 w-8" aria-label={`One more ${line.description}`}
                            onClick={() => pick(line.id, (picked[line.id] ?? 0) + 1, line.left_to_bill)}><Plus className="h-3 w-3" /></Button>
                    </li>
                ))}
            </ul>
            {discount > 0 && (
                <p className="text-xs text-muted-foreground">
                    {rupees(thisVisit)} of items, less {rupees(discount)} of the quote's discount
                    {completes ? " (the rest of it, as this finishes the quote)." : " (its share for this visit)."}
                </p>
            )}
        </FormDialog>
    )
}

const QUOTE_STATUS: Record<Quote["status"], { label: string; className: string }> = {
    open: { label: "Sent", className: "bg-amber-100 text-amber-800 dark:bg-amber-500/15 dark:text-amber-300" },
    approved: { label: "Approved", className: "bg-sky-100 text-sky-800 dark:bg-sky-500/15 dark:text-sky-300" },
    part_billed: { label: "Part installed", className: "bg-violet-100 text-violet-800 dark:bg-violet-500/15 dark:text-violet-300" },
    accepted: { label: "On the bill", className: "bg-emerald-100 text-emerald-800 dark:bg-emerald-500/15 dark:text-emerald-300" },
    declined: { label: "Declined", className: "bg-secondary text-muted-foreground" },
}

export function Documents({ property, showDocument }: { property: PropertyDetail; showDocument: (r: DocumentRequest) => void }) {
    const [open, setOpen] = React.useState<Open>(null)
    const unapprove = useAction(
        (quote: Quote) => unwrap(api.POST("/api/v1/quotes/{quote_id}/approve", { params: { path: { quote_id: quote.id } }, body: { approved_on: null } })),
        "Back to sent",
    )
    const close = (o: boolean) => !o && setOpen(null)
    const report: DocumentRequest = {
        title: "Consultation report",
        path: `/api/v1/properties/${property.id}/report.pdf`,
        shareText: `Vastu consultation report for ${property.label}`,
    }
    const hasCharges = property.charges.some((c) => !c.voided_at)

    return (
        <Section title="Documents">
            <div className="grid grid-cols-3 gap-2">
                <Button variant="outline" className="h-12 flex-col gap-0.5 text-xs sm:flex-row sm:gap-2 sm:text-sm" disabled={!hasCharges} onClick={() => setOpen({ kind: "bill" })}>
                    <FileText className="h-4 w-4" /> Make bill
                </Button>
                <Button variant="outline" className="h-12 flex-col gap-0.5 text-xs sm:flex-row sm:gap-2 sm:text-sm" onClick={() => setOpen({ kind: "quote" })}>
                    <FilePlus2 className="h-4 w-4" /> Quote
                </Button>
                <Button variant="outline" className="h-12 flex-col gap-0.5 text-xs sm:flex-row sm:gap-2 sm:text-sm" onClick={() => showDocument(report)}>
                    <ClipboardList className="h-4 w-4" /> Report
                </Button>
            </div>

            <button className="press mt-2 w-full rounded-2xl border border-dashed border-amber-500/30 bg-white/30 p-3 backdrop-blur dark:border-white/10 dark:bg-white/[0.02] text-left text-sm" onClick={() => setOpen({ kind: "summary" })}>
                <span className="block text-xs text-muted-foreground">Report summary {property.recommendations ? "(tap to edit)" : ""}</span>
                <span className={cn("line-clamp-2 whitespace-pre-line", !property.recommendations && "text-muted-foreground")}>
                    {property.recommendations || "Not written yet. Tap to write the findings and recommendations."}
                </span>
            </button>

            {(property.bills.length > 0 || property.quotes.length > 0) && (
                <ul className="mt-2 divide-y divide-amber-900/5 glass-card dark:divide-white/[0.06]">
                    {property.bills.map((bill) => (
                        <li key={bill.id} className={cn("flex items-center gap-2 px-3 py-2", bill.voided_at && "opacity-50")}>
                            <button className="min-w-0 flex-1 text-left" onClick={() => showDocument(billPdf(bill, property.client.name))}>
                                <div className={cn("text-sm font-medium", bill.voided_at && "line-through")}>Bill {bill.bill_no}</div>
                                <div className="text-xs text-muted-foreground">
                                    {shortDate(bill.issued_on)} · total {rupees(bill.total)} · {bill.balance > 0 ? `due ${rupees(bill.balance)}` : "paid"}
                                    {bill.voided_at && ` · Cancelled: ${bill.void_reason}`}
                                </div>
                            </button>
                            <Menu items={[
                                { label: "Share or print", onSelect: () => showDocument(billPdf(bill, property.client.name)) },
                                { label: "Detailed list (for installing)", onSelect: () => showDocument(detailed(billPdf(bill, property.client.name))) },
                                ...(bill.voided_at ? [] : [{ label: "Cancel this bill", destructive: true, onSelect: () => setOpen({ kind: "void", target: { kind: "bill", item: bill } }) }]),
                            ]} />
                        </li>
                    ))}
                    {property.quotes.map((quote) => (
                        <li key={quote.id} className="flex items-center gap-2 px-3 py-2">
                            <button className="min-w-0 flex-1 text-left" onClick={() => showDocument(quotePdf(quote))}>
                                <div className="flex items-center gap-2 text-sm font-medium">
                                    Quote {quote.quote_no}
                                    <span className={cn("rounded-full px-2 py-0.5 text-xs font-normal", QUOTE_STATUS[quote.status].className)}>
                                        {QUOTE_STATUS[quote.status].label}
                                    </span>
                                </div>
                                <div className="text-xs text-muted-foreground">
                                    {shortDate(quote.issued_on)} · {rupees(quote.total)}
                                    {quote.status === "approved" && quote.approved_on && ` · approved ${shortDate(quote.approved_on)}`}
                                    {quote.void_reason && ` · ${quote.void_reason}`}
                                </div>
                                {["open", "approved", "part_billed"].includes(quote.status) && (
                                    <div className={cn("text-xs", quote.due_now > 0 ? "text-amber-600 dark:text-amber-400" : "text-emerald-600 dark:text-emerald-400")}>
                                        {quote.received > 0 ? `${rupees(quote.received)} received` : "No advance received"}
                                        {quote.due_now > 0 ? ` · ${rupees(quote.due_now)} due: ${quote.due_label}` : " · nothing due yet"}
                                    </div>
                                )}
                            </button>
                            <Menu items={[
                                { label: "Share or print", onSelect: () => showDocument(quotePdf(quote)) },
                                { label: "Detailed list (for installing)", onSelect: () => showDocument(detailed(quotePdf(quote))) },
                                ...(["open", "approved"].includes(quote.status) ? [{ label: "Edit", onSelect: () => setOpen({ kind: "editQuote", quote }) }] : []),
                                ...(quote.status === "open" ? [{ label: "Mark approved", onSelect: () => setOpen({ kind: "approve", quote }) }] : []),
                                ...(["open", "approved", "part_billed"].includes(quote.status) ? [
                                    { label: "Installed: add to bill", onSelect: () => setOpen({ kind: "accept", quote }) },
                                ] : []),
                                ...(quote.status === "approved" ? [{ label: "Not approved after all", onSelect: () => unapprove.mutate(quote) }] : []),
                                ...(["open", "approved", "part_billed"].includes(quote.status) ? [
                                    { label: quote.status === "part_billed" ? "Rest not going ahead" : "Decline", destructive: true, onSelect: () => setOpen({ kind: "void", target: { kind: "quote", item: quote } }) },
                                ] : []),
                            ]} />
                        </li>
                    ))}
                </ul>
            )}

            {open?.kind === "bill" && (
                <NewBillDialog property={property} onOpenChange={close}
                    onDone={(bill) => showDocument(billPdf(bill, property.client.name))} />
            )}
            {open?.kind === "quote" && <ItemsDialog open onOpenChange={close} propertyId={property.id} mode="quote" />}
            {open?.kind === "editQuote" && <ItemsDialog open onOpenChange={close} propertyId={property.id} editing={open.quote} />}
            {open?.kind === "approve" && <ApproveQuoteDialog quote={open.quote} onOpenChange={close} />}
            {open?.kind === "accept" && <AcceptQuoteDialog quote={open.quote} onOpenChange={close} />}
            {open?.kind === "summary" && <SummaryDialog open onOpenChange={close} property={property} />}
            {open?.kind === "void" && <VoidDialog open onOpenChange={close} target={open.target} />}
        </Section>
    )
}
