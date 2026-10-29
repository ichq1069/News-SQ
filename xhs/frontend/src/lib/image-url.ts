const WEIBO_SIZE_SEGMENT = /\/(?:oslarge|large|mw\d+|orj\d+|thumb\w*|woriginal)\//i;

export function weiboThumbUrl(url: string, size = "orj360"): string {
  if (!url) return url;
  if (!/sinaimg\.cn|weibo\.com|weibocdn\.com|mwfb\.cn/i.test(url)) return url;
  return WEIBO_SIZE_SEGMENT.test(url) ? url.replace(WEIBO_SIZE_SEGMENT, `/${size}/`) : url;
}

const WECHAT_IMAGE_HOST = /(?:^|\.)qpic\.cn$|(?:^|\.)qlogo\.cn$|(?:^|\.)weixin\.qq\.com$/i;

export function wechatImageUrl(url: string): string {
  if (!url) return url;
  if (!/^http:\/\//i.test(url)) return url;
  let host = "";
  try {
    host = new URL(url).hostname;
  } catch {
    return url;
  }
  return WECHAT_IMAGE_HOST.test(host) ? url.replace(/^http:\/\//i, "https://") : url;
}
