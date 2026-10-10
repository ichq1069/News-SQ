// 轻量设备指纹：用于访问计数去重，不做身份识别
const STORAGE_KEY = 'stb_device_fp';

const fnv1a = (str: string) => {
  let h = 0x811c9dc5;
  for (let i = 0; i < str.length; i++) {
    h ^= str.charCodeAt(i);
    h = Math.imul(h, 0x01000193);
  }
  return (h >>> 0).toString(16).padStart(8, '0');
};

const canvasSignature = () => {
  try {
    const canvas = document.createElement('canvas');
    canvas.width = 160;
    canvas.height = 40;
    const ctx = canvas.getContext('2d');
    if (!ctx) return 'no2d';
    ctx.textBaseline = 'top';
    ctx.font = '14px Arial';
    ctx.fillStyle = '#f60';
    ctx.fillRect(0, 0, 160, 40);
    ctx.fillStyle = '#069';
    ctx.fillText('stb-fp', 2, 12);
    return canvas.toDataURL().slice(-48);
  } catch {
    return 'err';
  }
};

export const getFingerprint = () => {
  try {
    const cached = localStorage.getItem(STORAGE_KEY);
    if (cached) return cached;
  } catch {
    // 无痕模式降级为即时计算
  }

  const parts = [
    navigator.userAgent || '',
    `${screen?.width || 0}x${screen?.height || 0}`,
    screen?.colorDepth || 0,
    navigator.language || '',
    new Date().getTimezoneOffset(),
    navigator.hardwareConcurrency || 0,
    window.devicePixelRatio || 0,
    canvasSignature()
  ];
  let fp = '';
  for (const p of parts) fp += fnv1a(String(p));
  fp = fp.slice(0, 32);

  try {
    localStorage.setItem(STORAGE_KEY, fp);
  } catch {
    // 忽略
  }
  return fp;
};
