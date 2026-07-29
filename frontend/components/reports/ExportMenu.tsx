"use client"

import { ChevronDown, Download, FileText, Table2 } from "lucide-react"

import { Button } from "@/components/ui/button"
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu"

/** One Export button for a report: a PDF to read, print or share, or a CSV for a spreadsheet. */
export function ExportMenu({ name, from, to }: { name: string; from: string; to: string }) {
    const link = (format: "pdf" | "csv") => `/api/v1/reports/${name}?from=${from}&to=${to}&format=${format}`
    return (
        <DropdownMenu>
            <DropdownMenuTrigger asChild>
                <Button size="sm" variant="outline"><Download className="mr-1.5 h-4 w-4" /> Export <ChevronDown className="ml-1 h-3.5 w-3.5" /></Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end">
                <DropdownMenuItem asChild>
                    <a href={link("pdf")} target="_blank" rel="noreferrer"><FileText className="mr-2 h-4 w-4" /> PDF, to read or share</a>
                </DropdownMenuItem>
                <DropdownMenuItem asChild>
                    <a href={link("csv")} download><Table2 className="mr-2 h-4 w-4" /> CSV, for a spreadsheet</a>
                </DropdownMenuItem>
            </DropdownMenuContent>
        </DropdownMenu>
    )
}
