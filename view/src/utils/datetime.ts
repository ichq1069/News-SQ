import dayjs from 'dayjs';
import type { Dayjs } from 'dayjs';
import timezone from 'dayjs/plugin/timezone';
import utc from 'dayjs/plugin/utc';

dayjs.extend(utc);
dayjs.extend(timezone);

/** 全站展示统一使用的时区 */
export const SHANGHAI_TIMEZONE = 'Asia/Shanghai';

/** 空值或非法时间的统一占位符 */
export const EMPTY_DATETIME = '—';

/** 字符串末尾带 Z 或 ±HH:MM 偏移时，按绝对时刻解析 */
const OFFSET_PATTERN = /(?:Z|[+-]\d{2}:?\d{2})$/i;

/** 秒级时间戳换算为毫秒，毫秒级保持原值 */
function normalizeTimestamp(value: number): number {
  return value < 1e12 ? value * 1000 : value;
}

function toShanghai(value: Dayjs): Dayjs | null {
  if (!value.isValid()) return null;
  return value.tz(SHANGHAI_TIMEZONE);
}

function parseString(value: string): Dayjs | null {
  const trimmed = value.trim();
  if (!trimmed) return null;

  if (/^-?\d+(?:\.\d+)?$/.test(trimmed)) {
    return toShanghai(dayjs(normalizeTimestamp(Number(trimmed))));
  }

  // 无时区后缀的字符串按北京时间解析，避免跟随浏览器本地时区
  const parsed = OFFSET_PATTERN.test(trimmed) ? dayjs(trimmed) : dayjs.tz(trimmed, SHANGHAI_TIMEZONE);
  return toShanghai(parsed);
}

/**
 * 将任意时间入参解析为北京时间 dayjs 实例。
 *
 * 支持 ISO 字符串（含 `Z` / `+08:00`）、秒或毫秒时间戳、`Date`。
 * 空值、非法值返回 `null`，不抛错。
 */
export function parseShanghaiDate(value: unknown): Dayjs | null {
  if (value === null || value === undefined) return null;

  if (value instanceof Date) {
    return Number.isNaN(value.getTime()) ? null : toShanghai(dayjs(value));
  }

  if (typeof value === 'number') {
    return Number.isFinite(value) ? toShanghai(dayjs(normalizeTimestamp(value))) : null;
  }

  if (typeof value === 'string') return parseString(value);

  return null;
}

function formatWith(value: unknown, pattern: string): string {
  const parsed = parseShanghaiDate(value);
  return parsed ? parsed.format(pattern) : EMPTY_DATETIME;
}

/** `YYYY-MM-DD HH:mm:ss` */
export function formatDateTime(value: unknown): string {
  return formatWith(value, 'YYYY-MM-DD HH:mm:ss');
}

/** `YYYY-MM-DD HH:mm` */
export function formatDateTimeMinute(value: unknown): string {
  return formatWith(value, 'YYYY-MM-DD HH:mm');
}

/** `YYYY-MM-DD` */
export function formatDate(value: unknown): string {
  return formatWith(value, 'YYYY-MM-DD');
}

/** `HH:mm` */
export function formatTime(value: unknown): string {
  return formatWith(value, 'HH:mm');
}

/** `YYYY-MM-DD`，用于按自然日分组 */
export function formatDayKey(value: unknown): string {
  return formatWith(value, 'YYYY-MM-DD');
}

/** `YYYY年M月D日` */
export function formatDayLabel(value: unknown): string {
  return formatWith(value, 'YYYY年M月D日');
}

/** `M月D日 HH:mm` */
export function formatMonthDayTime(value: unknown): string {
  return formatWith(value, 'M月D日 HH:mm');
}

/** `YYYY` */
export function formatYear(value: unknown): string {
  return formatWith(value, 'YYYY');
}

/** 两个时间是否落在同一个北京时间自然日 */
export function isSameShanghaiDay(left: unknown, right: unknown): boolean {
  const parsedLeft = parseShanghaiDate(left);
  const parsedRight = parseShanghaiDate(right);
  if (!parsedLeft || !parsedRight) return false;
  return parsedLeft.isSame(parsedRight, 'day');
}

/**
 * 相对当前时间的展示文本：`刚刚` / `N 分钟前` / `N 小时前` / `N 天前`，
 * 超过 30 天回落为北京时间日期。
 */
export function relativeFromNow(value: unknown): string {
  const parsed = parseShanghaiDate(value);
  if (!parsed) return EMPTY_DATETIME;

  const diff = Date.now() - parsed.valueOf();
  if (diff < 60 * 1000) return '刚刚';
  if (diff < 60 * 60 * 1000) return `${Math.floor(diff / 60000)} 分钟前`;
  if (diff < 24 * 60 * 60 * 1000) return `${Math.floor(diff / 3600000)} 小时前`;
  if (diff < 30 * 24 * 60 * 60 * 1000) return `${Math.floor(diff / 86400000)} 天前`;

  return parsed.format('YYYY-MM-DD');
}
