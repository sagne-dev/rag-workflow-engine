/** A parameter given more than once is treated as missing. */
export function single(value: string | string[] | undefined): string | undefined {
  return typeof value === "string" ? value : undefined;
}

const LAST_PAGE = 100_000;

/** A page number from the address. Anything unusual means the first page. */
export function pageNumber(value: string | string[] | undefined): number {
  const text = single(value) ?? "";
  const page = /^[1-9]\d{0,5}$/.test(text) ? Number(text) : 1;
  return Math.min(page, LAST_PAGE);
}
