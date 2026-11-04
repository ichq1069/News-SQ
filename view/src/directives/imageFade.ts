import type { App, Directive } from 'vue';

const MARK = '__imgFadeBound';

function bind(el: HTMLImageElement) {
  const tagged = el as HTMLImageElement & Record<string, unknown>;
  if (tagged[MARK]) return;
  tagged[MARK] = true;
  el.addEventListener('load', () => finish(el));
  el.addEventListener('error', () => finish(el));
}

function finish(el: HTMLImageElement) {
  el.classList.add('is-loaded');
}

function prepare(el: HTMLImageElement, blur: boolean) {
  if (el.tagName !== 'IMG') return;
  el.classList.add('img-fade');
  el.classList.toggle('img-fade-blur', blur);
  bind(el);
}

/**
 * v-img-fade        模糊 + 轻微放大后渐显（照片默认效果）
 * v-img-fade.plain  仅透明度渐显（图标、封面等）
 */
export const vImgFade: Directive<HTMLImageElement> = {
  mounted(el, binding) {
    prepare(el, !binding.modifiers.plain);
    if (el.complete && el.naturalWidth > 0) finish(el);
  },
  updated(el, binding) {
    prepare(el, !binding.modifiers.plain);
    if (!el.getAttribute('src')) return;
    if (el.complete && el.naturalWidth > 0) {
      finish(el);
      return;
    }
    el.classList.remove('is-loaded');
  }
};

export function setupImageFade(app: App) {
  app.directive('img-fade', vImgFade);
}
