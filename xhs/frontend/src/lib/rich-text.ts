const ALLOWED_TAGS = new Set([
  "p",
  "div",
  "span",
  "br",
  "strong",
  "b",
  "em",
  "i",
  "u",
  "s",
  "del",
  "blockquote",
  "ul",
  "ol",
  "li",
  "h1",
  "h2",
  "h3",
  "h4",
  "a",
  "code",
  "img",
]);

// UEditor 常见内联样式：只放行对小程序 rich-text 生效的安全子集
const ALLOWED_STYLES = new Set([
  "text-align",
  "color",
  "background-color",
  "font-size",
  "font-weight",
  "font-style",
  "text-decoration",
  "line-height",
  "margin-left",
  "padding-left",
  "width",
  "height",
]);

function sanitizeStyle(raw: string): string {
  const parts: string[] = [];
  for (const chunk of raw.split(";")) {
    const index = chunk.indexOf(":");
    if (index <= 0) continue;
    const name = chunk.slice(0, index).trim().toLowerCase();
    const value = chunk.slice(index + 1).trim();
    if (!ALLOWED_STYLES.has(name) || !value) continue;
    if (/expression|javascript:|url\(/i.test(value)) continue;
    parts.push(`${name}:${value}`);
  }
  return parts.join(";");
}

const DROP_TAGS = new Set([
  "script",
  "style",
  "iframe",
  "object",
  "embed",
  "form",
  "input",
  "textarea",
  "select",
  "button",
  "link",
  "meta",
  "svg",
  "math",
]);

const CODE_BLOCK_STYLE = [
  "font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace",
  "background:#f6f8fa",
  "color:#24292f",
  "padding:12px",
  "border-radius:8px",
  "font-size:13px",
  "line-height:1.6",
  "white-space:pre-wrap",
  "word-break:break-word",
  "overflow-x:auto",
].join(";");

const INLINE_CODE_STYLE = [
  "font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace",
  "background:#f2f3f5",
  "color:#24292f",
  "padding:2px 6px",
  "border-radius:4px",
  "font-size:0.92em",
].join(";");

function safeHref(raw: string): string {
  const value = (raw || "").trim();
  if (!value) return "";
  if (/^https?:\/\//i.test(value)) return value;
  if (value.startsWith("/")) return value;
  return "";
}

function cleanNode(parent: Element): void {
  for (const node of Array.from(parent.childNodes)) {
    if (node.nodeType === Node.TEXT_NODE) continue;
    if (node.nodeType !== Node.ELEMENT_NODE) {
      node.remove();
      continue;
    }
    const element = node as Element;
    const tag = element.tagName.toLowerCase();
    if (DROP_TAGS.has(tag)) {
      element.remove();
      continue;
    }
    if (tag === "pre") {
      const block = document.createElement("div");
      block.setAttribute("style", CODE_BLOCK_STYLE);
      block.textContent = element.textContent || "";
      element.replaceWith(block);
      continue;
    }
    cleanNode(element);
    if (!ALLOWED_TAGS.has(tag)) {
      const parentNode = element.parentNode;
      if (!parentNode) continue;
      while (element.firstChild) {
        parentNode.insertBefore(element.firstChild, element);
      }
      element.remove();
      continue;
    }
    const href = tag === "a" ? safeHref(element.getAttribute("href") || "") : "";
    const src = tag === "img" ? safeHref(element.getAttribute("src") || "") : "";
    const alt = tag === "img" ? element.getAttribute("alt") || "" : "";
    const rawWidth = tag === "img" ? element.getAttribute("width") || "" : "";
    const rawHeight = tag === "img" ? element.getAttribute("height") || "" : "";
    const style = sanitizeStyle(element.getAttribute("style") || "");
    for (const attr of Array.from(element.attributes)) {
      element.removeAttribute(attr.name);
    }
    if (href) element.setAttribute("href", href);
    if (style) element.setAttribute("style", style);
    if (tag === "img") {
      if (!src) {
        element.remove();
        continue;
      }
      element.setAttribute("src", src);
      if (alt) element.setAttribute("alt", alt);
      if (/^\d+$/.test(rawWidth)) element.setAttribute("width", rawWidth);
      if (/^\d+$/.test(rawHeight)) element.setAttribute("height", rawHeight);
      if (!style) element.setAttribute("style", "max-width:100%;height:auto;");
    }
    if (tag === "code") {
      element.setAttribute("style", INLINE_CODE_STYLE);
    }
  }
}

export function sanitizeRichHtml(input: string): string {
  if (!input || typeof document === "undefined") return input || "";
  const doc = new DOMParser().parseFromString(`<body>${input}</body>`, "text/html");
  cleanNode(doc.body);
  return doc.body.innerHTML;
}
