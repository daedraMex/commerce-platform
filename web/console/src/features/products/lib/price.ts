const PRICE_FORMATTER = new Intl.NumberFormat("es-MX", {
  style: "currency",
  currency: "MXN",
});

export function formatPrice(price: string): string {
  const value = Number(price);
  return Number.isFinite(value) ? PRICE_FORMATTER.format(value) : price;
}
