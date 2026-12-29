// Both local and hosted sessions default to five minutes. Overrides are per process.
export function intervalSeconds(configured) {
  if (configured == null || configured === '') return 300
  if (!/^[1-9][0-9]*$/.test(configured) || Number(configured) < 60 || Number(configured) > 86400)
    throw new RangeError('MARKET_LAB_INTERVAL must be 60 to 86400 whole seconds')
  return Number(configured)
}

// A slow or suspended process skips missed slots. Never queue a catch-up burst.
export function nextSlot(previous, now, seconds) {
  const period = seconds * 1000
  return previous + Math.max(1, Math.ceil((now - previous) / period)) * period
}
