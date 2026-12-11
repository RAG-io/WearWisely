// "Why this suits you" labels for product cards.

// "ectomorph: horizontal stripes" -> "horizontal stripes"; duplicates removed; at most `max` labels.
export function reasonLabels(item, max = 3) {
  const seen = new Set();
  const out = [];
  for (const w of item.why || []) {
    const label = w.includes(": ") ? w.split(": ").slice(1).join(": ") : w;
    if (!seen.has(label)) {
      seen.add(label);
      out.push(label);
    }
  }
  return out.slice(0, max);
}
