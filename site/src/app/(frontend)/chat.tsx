'use client'

import { ChatWindow } from 'chat-window'
import { usePathname } from 'next/navigation'

export function Chat({ url }: { url: string }) {
  return <ChatWindow chatUrl={url} page={usePathname()} />
}
