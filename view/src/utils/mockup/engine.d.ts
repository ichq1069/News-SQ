export interface MockupDevice {
  key: string;
  label: string;
  kind: string;
  w: number;
  h: number;
  bezel: number;
  screenRadius: number;
  bodyRadius: number;
  notch?: string;
  islandW?: number;
  crease?: boolean;
  baseH?: number;
  baseWiden?: number;
  baseNotch?: boolean;
  stand?: boolean;
  band?: boolean;
  buttons?: { side: string; from: number; h: number }[];
}

export interface MockupOption {
  key: string;
  label: string;
}

export interface MockupWidget {
  text: string;
}

export interface MockupConfig {
  device: string;
  mode: string;
  wallpaper: { fit: string; scale: number; offsetX: number; offsetY: number };
  background: {
    blur: boolean;
    blurRadius: number;
    color: string;
    overlay: { enabled: boolean; color: string; opacity: number };
  };
  colors: { auto: boolean; system: string; custom: string; customSet: boolean };
  lock: {
    showDate: boolean;
    dateStyle: string;
    dateText: string;
    time: { text: string; bold: boolean; padZero: boolean; style: string; size: number };
    widgets: MockupWidget[];
    notify: { enabled: boolean; app: string; title: string; body: string };
    carrier: string;
    deviceName: string;
    foreground: boolean;
  };
  export: { scale: number; name: string };
}

export interface MockupPhotoTemplate {
  key: string;
  label: string;
  kind: string;
  image: string;
  w: number;
  h: number;
  quad: [number, number][];
  screenW: number;
  screenH: number;
  screenRadius: number;
}

export interface MockupAssets {
  wallpaper?: HTMLImageElement | null;
  foreground?: HTMLImageElement | null;
  template?: HTMLImageElement | null;
}

export interface MockupDeps {
  createOffscreen?: (w: number, h: number) => HTMLCanvasElement;
}

export const MODES: MockupOption[];
export const TIME_STYLES: MockupOption[];
export const DATE_STYLES: MockupOption[];
export const DEVICES: Record<string, MockupDevice>;
export const PHOTO_TEMPLATES: Record<string, MockupPhotoTemplate>;
export const DEVICE_LIST: (MockupDevice | MockupPhotoTemplate)[];
export const PHOTO_DEVICE_LIST: MockupPhotoTemplate[];
export const DEFAULT_CONFIG: MockupConfig;

export function createDefaultConfig(): MockupConfig;
export function mergeConfig(stored: unknown): MockupConfig;
export function designSize(deviceKey: string): { w: number; h: number };
export function formatDate(style: string, date?: Date, customText?: string): string;
export function formatTime(cfg: { text?: string; padZero?: boolean }, date?: Date): string;
export function sampleColor(image: HTMLImageElement | null, deps?: MockupDeps): string | null;
export function isPhotoDevice(key: string): boolean;
export function getDevice(key: string): MockupDevice | MockupPhotoTemplate;
export function render(
  ctx: CanvasRenderingContext2D,
  config: MockupConfig,
  assets: MockupAssets,
  size: { w: number; h: number },
  deps?: MockupDeps,
  sampledColor?: string | null
): void;
