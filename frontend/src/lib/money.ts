// Price levels and what a visit cost.

export const PRICE_LEVELS = [1, 2, 3, 4] as const;

export const priceSign = (level: number) => '€'.repeat(level);

/** Offered in the form; one that is already stored is added to them. */
export const CURRENCIES = ['EUR', 'USD', 'GBP', 'CHF', 'JPY', 'TWD', 'DKK', 'SEK', 'NOK', 'PLN', 'CZK', 'HUF', 'TRY', 'THB', 'KRW', 'CNY', 'SGD', 'CAD', 'AUD'];

const CURRENCY_KEY = 'places.currency';

/** On a trip, the next bill is likely in the currency of the last one. */
export function lastCurrency(): string {
  try {
    const stored = localStorage.getItem(CURRENCY_KEY) ?? '';
    return /^[A-Z]{3}$/.test(stored) ? stored : 'EUR';
  } catch {
    return 'EUR';
  }
}

export function rememberCurrency(currency: string): void {
  try {
    localStorage.setItem(CURRENCY_KEY, currency);
  } catch {
    // Storage is blocked; the next form then starts with euros.
  }
}

/** Reads "84,50" and "84.50". Null is empty; undefined can't be read, such as "1.200", which has two meanings. */
export function parseAmount(text: string): number | null | undefined {
  const compact = text.replace(/\s/g, '');
  if (!compact) return null;
  return /^\d{1,9}([.,]\d{1,2})?$/.test(compact) ? Number(compact.replace(',', '.')) : undefined;
}

export function formatMoney(amount: number, currency: string): string {
  const whole = Number.isInteger(amount) ? { minimumFractionDigits: 0 } : {};
  return new Intl.NumberFormat('en-GB', { style: 'currency', currency, ...whole }).format(amount);
}
