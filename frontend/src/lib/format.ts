export function duration(seconds: number): string {
  const minutes = Math.round(seconds / 60);
  return `${Math.floor(minutes / 60)}h ${String(minutes % 60).padStart(2, "0")}m`;
}

/** A weather reading. Extra decimals appear only when the server kept them (see `displayed` in risk.py). */
export const reading = (value: number, decimals: number) =>
  value.toLocaleString("en-US", { minimumFractionDigits: decimals, maximumFractionDigits: 6 });

export const miles = (value: number) => `${Math.round(value).toLocaleString("en-US")} mi`;

/** "Tue 3:40 PM CST", in the given time zone, or the browser's when omitted. */
export const clock = (time: string | number, timeZone?: string) =>
  new Date(time).toLocaleString("en-US", {
    weekday: "short",
    hour: "numeric",
    minute: "2-digit",
    timeZone,
    timeZoneName: "short",
  });

/** Value for a datetime-local input, in the browser's time zone. */
export function toInputValue(date: Date): string {
  const local = new Date(date.getTime() - date.getTimezoneOffset() * 60_000);
  return local.toISOString().slice(0, 16);
}

export const browserZone = () =>
  new Intl.DateTimeFormat("en-US", { timeZoneName: "short" })
    .formatToParts(new Date())
    .find((part) => part.type === "timeZoneName")?.value ?? "local time";
