import type { BallEvent } from '../../types/match'

export interface DeliveryBadge {
  label: string
  className: string
}

export function getDeliveryBadge(ball: BallEvent): DeliveryBadge {
  if (ball.isWicket) {
    return {
      label: 'W',
      className: 'bg-[#EF4444] text-[#F1F5F9] border-[#EF4444]',
    }
  }
  if (ball.extraType === 'wide') {
    return {
      label: ball.extraRuns > 1 ? `Wd+${ball.extraRuns - 1}` : 'Wd',
      className: 'bg-amber-500/20 text-amber-300 border-amber-400/50',
    }
  }
  if (ball.extraType === 'noball') {
    return {
      label: ball.runsOffBat > 0 ? `Nb+${ball.runsOffBat}` : 'Nb',
      className: 'bg-amber-500/20 text-amber-300 border-amber-400/50',
    }
  }
  if (ball.extraType === 'bye') {
    return {
      label: `${ball.extraRuns}B`,
      className: 'bg-sky-500/15 text-sky-300 border-sky-400/40',
    }
  }
  if (ball.extraType === 'legbye') {
    return {
      label: `${ball.extraRuns}Lb`,
      className: 'bg-sky-500/15 text-sky-300 border-sky-400/40',
    }
  }
  if (ball.runsOffBat === 6) {
    return {
      label: '6',
      className: 'bg-[#B6F34A] text-[#0B111E] border-[#B6F34A] font-extrabold',
    }
  }
  if (ball.runsOffBat === 4) {
    return {
      label: '4',
      className: 'bg-[#B6F34A]/20 text-[#B6F34A] border-[#B6F34A]/60 font-bold',
    }
  }
  if (ball.runsOffBat === 0) {
    return {
      label: '•',
      className: 'bg-[#0B111E] text-[#94A3B8] border-[#24324B]',
    }
  }
  return {
    label: String(ball.runsOffBat),
    className: 'bg-[#1C2940] text-[#F1F5F9] border-[#24324B]',
  }
}
