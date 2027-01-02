import { useEffect, useRef } from 'react'

declare global {
  interface Window {
    turnstile: {
      render(
        container: HTMLElement,
        options: { sitekey: string; callback: (token: string) => void },
      ): string
      remove(widget: string): void
    }
  }
}

let script: Promise<void> | undefined

function loadScript() {
  script ??= new Promise((resolve) => {
    const element = document.createElement('script')
    element.src = 'https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit'
    element.onload = () => resolve()
    document.head.append(element)
  })
  return script
}

type Props = {
  siteKey: string
  /** Called again when a token expires, with the next one. */
  onToken: (token: string) => void
}

/** Cloudflare's check that the visitor is not a bot. It gives a token, which works only once. */
export function Turnstile({ siteKey, onToken }: Props) {
  const container = useRef<HTMLDivElement>(null)

  useEffect(() => {
    let widget: string | undefined
    let removed = false
    loadScript().then(() => {
      if (removed || !container.current) return
      widget = window.turnstile.render(container.current, { sitekey: siteKey, callback: onToken })
    })
    return () => {
      removed = true
      if (widget !== undefined) window.turnstile.remove(widget)
    }
  }, [siteKey, onToken])

  return <div ref={container} />
}
