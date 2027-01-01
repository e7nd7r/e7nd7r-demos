'use client'

import { ChatWindow } from 'chat-window'
import { usePathname } from 'next/navigation'
import type { ReactNode } from 'react'

type Props = { url: string; siteKey: string; children: ReactNode }

export function Chat({ url, siteKey, children }: Props) {
  return (
    <ChatWindow chatUrl={url} page={usePathname()} siteKey={siteKey}>
      {children}
    </ChatWindow>
  )
}
