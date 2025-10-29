import React from 'react'
import scaleSrc from '@/public/images/4.jpg'
import Hero from '@/components/hero'

export default function ScalePage() {
  return (
    <Hero imageUrl={scaleSrc} altTxt="Scale" content="Scale" />
  )
}
