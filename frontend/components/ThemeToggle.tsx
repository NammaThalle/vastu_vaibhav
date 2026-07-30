"use client"

import * as React from "react"
import { Moon, Sun } from "lucide-react"
import { useTheme } from "next-themes"

import { cn } from "@/lib/utils"

const SLIDE_MS = 800
const SLIDE = "cubic-bezier(0.65, 0, 0.35, 1)"

/** Light and dark only. Each tap glides the icon up and the next mode rises into its place, while the
 *  page colours fade over the same time. The strip is sun, moon, sun: after the second step it snaps
 *  back to the start unseen, so the motion is always upward. */
export function ThemeToggle() {
    const { theme, setTheme } = useTheme()
    const [mounted, setMounted] = React.useState(false)
    const [step, setStep] = React.useState(0)          // 0 sun, 1 moon, 2 sun again
    const [instant, setInstant] = React.useState(true) // no animation for the first paint and the snap back
    const [busy, setBusy] = React.useState(false)
    const dark = mounted && theme === "dark"

    React.useEffect(() => {
        setMounted(true)
        if (theme === "system") setTheme("light") // a choice saved before this button existed
    }, [theme, setTheme])

    // Show the mode the page is in when it loads, without a slide.
    React.useEffect(() => {
        if (mounted && !busy) setStep(theme === "dark" ? 1 : 0)
    }, [mounted, theme, busy])

    function toggle() {
        if (busy) return
        const root = document.documentElement
        root.classList.add("theme-fade")
        setBusy(true)
        setInstant(false)
        setStep((s) => s + 1)
        setTheme(dark ? "light" : "dark")
        window.setTimeout(() => {
            root.classList.remove("theme-fade")
            setInstant(true)
            setStep((s) => (s >= 2 ? 0 : s))
            setBusy(false)
        }, SLIDE_MS + 50)
    }

    const cell = "flex h-9 w-9 shrink-0 items-center justify-center"
    return (
        <button type="button" onClick={toggle} aria-label={dark ? "Switch to light mode" : "Switch to dark mode"}
            title={dark ? "Light mode" : "Dark mode"}
            className="press relative h-9 w-9 shrink-0 overflow-hidden rounded-full text-muted-foreground transition-colors hover:bg-white/60 hover:text-foreground dark:hover:bg-white/[0.08]">
            <span data-no-fade className={cn("flex flex-col will-change-transform", mounted ? "opacity-100" : "opacity-0")}
                style={{ transform: `translateY(${-step * 2.25}rem)`, transition: instant ? "none" : `transform ${SLIDE_MS}ms ${SLIDE}` }}>
                <span className={cell}><Sun className="h-[18px] w-[18px]" /></span>
                <span className={cell}><Moon className="h-[18px] w-[18px]" /></span>
                <span className={cell}><Sun className="h-[18px] w-[18px]" /></span>
            </span>
        </button>
    )
}
