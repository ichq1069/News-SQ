// 统一拼接站点地址与资源路径：绝对 URL 原样返回，避免 site.url 被错误加到完整链接前
export const resolveImageUrl = (base: string | undefined | null, url: string | undefined | null) => {
  if (!url) return '';
  const value = String(url).trim();
  if (/^https?:\/\//i.test(value)) return value;
  // 浏览器序列化后曾出现丢失协议冒号的 https//host/path 形态，修复后返回
  if (/^(https?)(\/\/)/i.test(value)) return value.replace(/^(https?)(\/\/)/i, '$1://');
  // 协议相对 //host/path
  if (/^\/\//.test(value)) return `https:${value}`;
  const origin = String(base || '').replace(/\/+$/, '');
  const path = value.replace(/^\/+/, '');
  if (!origin) return `/${path}`;
  return `${origin}/${path}`;
};

// 相册短链：24 位十六进制 ObjectId → 16 字符 base64url，分享链接从 /user/{uid}/album/{aid} 缩到 /a/{code}
export const encodeAlbumId = (id: string | undefined | null) => {
  const hex = String(id || '');
  if (!/^[0-9a-fA-F]{24}$/.test(hex)) return hex;
  const bytes = hex.match(/.{2}/g)!.map(h => parseInt(h, 16));
  let bin = '';
  bytes.forEach(b => {
    bin += String.fromCharCode(b);
  });
  return btoa(bin).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
};

// 短码解回 ObjectId；非法输入返回空串
export const decodeAlbumId = (code: string | undefined | null) => {
  try {
    let s = String(code || '').replace(/-/g, '+').replace(/_/g, '/');
    while (s.length % 4) s += '=';
    const bin = atob(s);
    if (bin.length !== 12) return '';
    let hex = '';
    for (let i = 0; i < bin.length; i++) {
      hex += bin.charCodeAt(i).toString(16).padStart(2, '0');
    }
    return /^[0-9a-f]{24}$/.test(hex) ? hex : '';
  } catch {
    return '';
  }
};
