/** Settings with some values replaced. Objects are combined, everything else (also lists) is taken over. */
export function merge<T>(base: T, over: unknown): T {
  if (over === undefined) return base;
  if (base === null || over === null || typeof base !== "object" || typeof over !== "object" || Array.isArray(base) || Array.isArray(over)) return over as T;
  const out = { ...base } as Record<string, unknown>;
  for (const [k, v] of Object.entries(over)) out[k] = merge(out[k], v);
  return out as T;
}
