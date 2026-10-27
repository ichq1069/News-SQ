const SHANGHAI_TIME_ZONE = "Asia/Shanghai";

export type DateTimeInput = string | number | Date | null | undefined;

export type DateTimeFormatOptions = {
  seconds?: boolean;
  fallback?: string;
};

const shanghaiPartsFormatter = new Intl.DateTimeFormat("en-CA", {
  timeZone: SHANGHAI_TIME_ZONE,
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  second: "2-digit",
  hourCycle: "h23",
});

function normalizeDateTimeText(value: string): string {
  let text = value.trim();
  if (/^\d{4}-\d{2}-\d{2}$/.test(text)) {
    text = `${text}T00:00:00`;
  }
  if (text.includes(" ") && !text.includes("T")) {
    text = text.replace(" ", "T");
  }
  // JS Date 对超过 3 位的小数秒兼容性不一致，统一截断。
  return text.replace(/(\.\d{3})\d+/, "$1");
}

function toDate(value: DateTimeInput): Date | null {
  if (value === null || value === undefined || value === "") {
    return null;
  }
  if (value instanceof Date) {
    return Number.isNaN(value.getTime()) ? null : value;
  }
  if (typeof value === "number") {
    if (!Number.isFinite(value) || value <= 0) {
      return null;
    }
    // 兼容秒级与毫秒级时间戳。
    const milliseconds = value > 1_000_000_000_000 ? value : value * 1000;
    const date = new Date(milliseconds);
    return Number.isNaN(date.getTime()) ? null : date;
  }
  const text = value.trim();
  if (!text) {
    return null;
  }
  if (/^\d+$/.test(text)) {
    return toDate(Number(text));
  }
  const normalized = normalizeDateTimeText(text);
  if (!normalized) {
    return null;
  }
  const hasTimeZone = /(?:z|[+-]\d{2}:?\d{2})$/i.test(normalized);
  // SQ 后端存北京 naive datetime，无时区标记时按 Asia/Shanghai 解释。
  const date = new Date(hasTimeZone ? normalized : `${normalized}+08:00`);
  return Number.isNaN(date.getTime()) ? null : date;
}

function partsOf(date: Date): Record<string, string> {
  const parts: Record<string, string> = {};
  for (const part of shanghaiPartsFormatter.formatToParts(date)) {
    if (part.type !== "literal") {
      parts[part.type] = part.value;
    }
  }
  return parts;
}

export function formatDateTime(value: DateTimeInput, options: DateTimeFormatOptions = {}): string {
  const fallback = options.fallback ?? "-";
  const date = toDate(value);
  if (!date) {
    return fallback;
  }
  const parts = partsOf(date);
  const time = options.seconds === false
    ? `${parts.hour}:${parts.minute}`
    : `${parts.hour}:${parts.minute}:${parts.second}`;
  return `${parts.year}-${parts.month}-${parts.day} ${time}`;
}

export function formatDate(value: DateTimeInput, fallback = "-"): string {
  const date = toDate(value);
  if (!date) {
    return fallback;
  }
  const parts = partsOf(date);
  return `${parts.year}-${parts.month}-${parts.day}`;
}

export function formatTime(value: DateTimeInput, fallback = "-"): string {
  const date = toDate(value);
  if (!date) {
    return fallback;
  }
  const parts = partsOf(date);
  return `${parts.hour}:${parts.minute}:${parts.second}`;
}

export const SHANGHAI_TIME_ZONE_NAME = SHANGHAI_TIME_ZONE;
