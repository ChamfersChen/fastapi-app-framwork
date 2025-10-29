"use client"

import Link from 'next/link'
import { usePathname } from 'next/navigation'
import React from 'react'

const links = [
  { href: '/performance', label: 'Performance' },
  { href: '/reliability', label: 'Reliability' },
  { href: '/scale', label: 'Scale' },
]

export default function Header() {
    const pathname = usePathname()
  return (
      <div className="absolute w-full z-10">
        <div className="flex justify-between container mx-auto text-white p-8">
          <Link href="/" className="text-3xl font-bold">Home</Link>
          <div className="text-2xl space-x-4">
            {
              links.map((link) => (
                <Link key={link.href} className={pathname === link.href ? 'text-purple-500' : ''} href={link.href}>
                    {link.label}
                </Link>
              )
            )
            }
          </div>
        </div>
      </div>
  )
}
