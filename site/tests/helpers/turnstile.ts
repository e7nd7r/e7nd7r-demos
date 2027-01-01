import type { BrowserContext } from '@playwright/test'

/** The one that the site under test gives to its chat. */
export const siteKey = 'site-key-of-the-tests'

/** What the tests need of Cloudflare's script. Each token has the site key and its number. */
const script = `{
  const widgets = []
  window.turnstile = {
    render(container, options) {
      container.textContent = 'Turnstile'
      const token = options.sitekey + ' ' + widgets.push(container)
      setTimeout(() => options.callback(token))
      return String(widgets.length - 1)
    },
    remove: (id) => widgets[id].replaceChildren(),
  }
}`

/** Answers in place of Cloudflare, which accepts every visitor. */
export function addTurnstile(context: BrowserContext) {
  return context.route('https://challenges.cloudflare.com/**', (route) =>
    route.fulfill({ contentType: 'text/javascript', body: script }),
  )
}
