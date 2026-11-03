export type DraftBlockType =
  | "text"
  | "image"
  | "concatenated"
  | "sliding"
  | "grid"
  | "big_multi"
  | "divider"
  | "spacer"
  | "raw_html";

export type DraftImage = {
  mediaId: string;
  url: string;
  caption?: string;
};

export type DraftBlock = {
  id: string;
  type: DraftBlockType;
  text?: string;
  html?: string;
  images?: DraftImage[];
  columns?: number;
  height?: number;
};

export const BLOCK_LABELS: Record<DraftBlockType, string> = {
  text: "文字",
  image: "单图",
  concatenated: "无缝拼接",
  sliding: "左右滑动",
  grid: "宫格",
  big_multi: "大多图",
  divider: "分割线",
  spacer: "空白",
  raw_html: "原始 HTML",
};

function newId(): string {
  return `block_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`;
}

export function createBlock(type: DraftBlockType): DraftBlock {
  const base = { id: newId(), type };
  if (type === "text") return { ...base, text: "" };
  if (type === "divider") return base;
  if (type === "spacer") return { ...base, height: 24 };
  if (type === "raw_html") return { ...base, html: "" };
  if (type === "grid") return { ...base, images: [], columns: 3 };
  return { ...base, images: [] };
}

function escapeHtml(value: string): string {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function imageTag(image: DraftImage, style = "max-width:100%;"): string {
  return `<img src="${escapeHtml(image.url)}" style="${style}" />`;
}

function tableImages(images: DraftImage[], columns: number): string {
  const cols = Math.min(4, Math.max(2, columns || 3));
  const rows: DraftImage[][] = [];
  for (let index = 0; index < images.length; index += cols) {
    rows.push(images.slice(index, index + cols));
  }
  const body = rows
    .map(
      (row) =>
        `<tr>${row
          .map(
            (image) =>
              `<td style="padding:2px;width:${Math.floor(100 / cols)}%;vertical-align:top;">${imageTag(image, "width:100%;display:block;")}</td>`,
          )
          .join("")}</tr>`,
    )
    .join("");
  return `<table style="width:100%;border-collapse:collapse;table-layout:fixed;">${body}</table>`;
}

function squareGrid(images: DraftImage[], columns = 3, maxRows = 3): string {
  const cols = Math.max(1, columns);
  const chunkSize = cols * Math.max(1, maxRows);
  const tables: string[] = [];
  for (let start = 0; start < images.length; start += chunkSize) {
    const chunk = images.slice(start, start + chunkSize);
    const rows: DraftImage[][] = [];
    for (let index = 0; index < chunk.length; index += cols) {
      rows.push(chunk.slice(index, index + cols));
    }
    const body = rows
      .map(
        (row) =>
          `<tr>${row
            .map(
              (image) =>
                `<td style="padding:2px;width:${Math.floor(100 / cols)}%;vertical-align:top;"><img src="${escapeHtml(image.url)}" width="300" height="300" style="width:100%;height:auto;display:block;object-fit:cover;" /></td>`,
            )
            .join("")}</tr>`,
      )
      .join("");
    tables.push(`<table style="width:100%;border-collapse:collapse;table-layout:fixed;">${body}</table>`);
  }
  return tables.join("");
}

export function blocksToHtml(blocks: DraftBlock[]): string {
  return blocks
    .map((block) => {
      const images = (block.images || []).filter((image) => image.url);
      switch (block.type) {
        case "text": {
          const text = (block.text || "").trim();
          if (!text) return "";
          return `<p style="line-height:1.8;margin:0 0 16px;">${escapeHtml(text).replace(/\n/g, "<br/>")}</p>`;
        }
        case "image": {
          const image = images[0];
          if (!image) return "";
          const caption = image.caption
            ? `<p style="text-align:center;color:#888;font-size:14px;margin:8px 0 16px;">${escapeHtml(image.caption)}</p>`
            : "";
          return `<p style="text-align:center;margin:0;">${imageTag(image)}</p>${caption}`;
        }
        case "concatenated": {
          if (!images.length) return "";
          const width = Math.floor(100 / images.length);
          return `<table style="width:100%;border-collapse:collapse;table-layout:fixed;"><tr>${images
            .map(
              (image) =>
                `<td style="padding:0;width:${width}%;vertical-align:top;">${imageTag(image, "width:100%;display:block;")}</td>`,
            )
            .join("")}</tr></table>`;
        }
        case "sliding": {
          if (!images.length) return "";
          return `<section style="white-space:nowrap;overflow-x:auto;margin:0 0 16px;">${images
            .map((image) => imageTag(image, "display:inline-block;width:72%;margin-right:8px;vertical-align:top;"))
            .join("")}</section>`;
        }
        case "grid":
          return images.length ? tableImages(images, block.columns || 3) : "";
        case "big_multi": {
          if (!images.length) return "";
          const first = images[0];
          const rest = images.slice(1);
          const hidden = rest.length
            ? `<div style="display:none!important;width:0;height:0;overflow:hidden;visibility:hidden;">${rest
                .map(
                  (image, index) =>
                    `<img src="${escapeHtml(image.url)}" width="1" height="1" style="display:none!important;" alt="图片" _width="1px" data-report-img-idx="${index + 1}" data-fail="0" />`,
                )
                .join("")}</div>`
            : "";
          return `<p style="text-align:center;margin:0;">${imageTag(first)}</p>${hidden}`;
        }
        case "divider":
          return `<hr style="border:none;border-top:1px solid #e5e7eb;margin:24px 0;" />`;
        case "spacer":
          return `<p style="height:${Math.max(4, Math.min(200, block.height || 24))}px;margin:0;"></p>`;
        case "raw_html":
          return block.html || "";
        default:
          return "";
      }
    })
    .join("");
}

export function htmlToBlocks(html: string): DraftBlock[] {
  const value = (html || "").trim();
  if (!value) return [];
  return [{ id: newId(), type: "raw_html", html: value }];
}

export function singleMultiHtml(images: DraftImage[], description = ""): string {
  const valid = images.filter((image) => image.url);
  if (!valid.length) return "";
  const parts: string[] = [];
  const text = description.trim();
  if (text) {
    parts.push(`<p style="margin:0 0 16px;line-height:1.8;">${escapeHtml(text).replace(/\n/g, "<br/>")}</p>`);
  }
  parts.push(`<p style="text-align:center;margin:0;">${imageTag(valid[0])}</p>`);
  const rest = valid.slice(1);
  if (rest.length) {
    parts.push(`<div style="margin-top:8px;">${squareGrid(rest, 3)}</div>`);
  }
  return parts.join("");
}
