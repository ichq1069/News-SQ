import { useEffect, useState } from "react";
import { refreshImageUrl } from "../lib/api";

type Props = {
  src: string;
  alt?: string;
  width?: number | string;
  height?: number | string;
  style?: React.CSSProperties;
  className?: string;
  referrerPolicy?: "no-referrer" | "origin" | "unsafe-url";
  onClick?: () => void;
  title?: string;
  onRefreshed?: (url: string) => void;
};

/** 过期 CDN 图自动按 URL 刷新（命中 NoteAsset/Draft/Publish 同链）后替换。 */
export function RefreshableImg({
  src,
  alt,
  width,
  height,
  style,
  className,
  referrerPolicy = "no-referrer",
  onClick,
  title,
  onRefreshed,
}: Props) {
  const [cur, setCur] = useState(src);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    setCur(src);
    setBusy(false);
  }, [src]);

  async function handleOnError() {
    if (busy || !cur) return;
    if (cur.startsWith("data:") || cur.startsWith("blob:")) return;
    setBusy(true);
    try {
      const r = await refreshImageUrl(cur);
      if (r.ok && r.url && r.url !== cur) {
        setCur(r.url);
        onRefreshed?.(r.url);
      }
    } catch {
      /* ignore */
    } finally {
      setBusy(false);
    }
  }

  return (
    <img
      src={cur}
      alt={alt || ""}
      width={width}
      height={height}
      style={style}
      className={className}
      referrerPolicy={referrerPolicy}
      title={busy ? "刷新图片链接中…" : title}
      onClick={onClick}
      onError={() => void handleOnError()}
    />
  );
}

export default RefreshableImg;
