import { useEffect, useMemo, useState } from "react";

type GuideMeta = {
  mini_version: string;
  updated_at: string;
  mini_link: string;
};

const stepsInWechat = [
  "在微信对话里点击相册链接。",
  "按页面提示完成微信授权，或输入公众号回复的 6 位验证码。",
  "验证通过后直接进入相册；若页面提示浏览器打开，请继续看第 4 节。",
];

const stepsInBrowser = [
  "在浏览器地址栏粘贴相册链接并打开。",
  "输入公众号回复的 6 位验证码，或使用页面上的小程序解锁入口。",
  "验证通过后进入相册，链接仅限本人使用。",
];

const faqs = [
  ["链接提示已过期怎么办？", "回到公众号重新发送相册关键词，获取新的链接。已打开的链接不能延期。"],
  ["验证码无效怎么办？", "确认输入的是公众号最新回复的 6 位数字；验证码一次有效，过期后请重新获取。"],
  ["可以在电脑上看吗？", "可以。把链接复制到电脑浏览器，按页面提示输入验证码或扫码解锁。"],
  ["为什么提示在浏览器打开？", "微信内置浏览器对部分页面能力有限，按右上角菜单选择「在浏览器打开」即可。"],
  ["转发给朋友能打开吗？", "链接通常绑定获取者的微信身份，转发后对方可能无权限。请让对方在自己的公众号对话里获取链接。"],
];

function formatUpdated(value: string): string {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  return date.toLocaleString("zh-CN", {
    timeZone: "Asia/Shanghai",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function WechatGuidePage() {
  const [meta, setMeta] = useState<GuideMeta | null>(null);
  const [failed, setFailed] = useState(false);
  const inWechat = useMemo(() => /MicroMessenger/i.test(navigator.userAgent), []);
  const steps = inWechat ? stepsInWechat : stepsInBrowser;
  const updated = formatUpdated(meta?.updated_at || "");

  useEffect(() => {
    let active = true;
    fetch("/api/wechat/public/guide", { credentials: "omit" })
      .then((response) => (response.ok ? response.json() : Promise.reject(new Error("meta"))))
      .then((data: GuideMeta) => {
        if (active) setMeta(data);
      })
      .catch(() => {
        if (active) setFailed(true);
      });
    return () => {
      active = false;
    };
  }, []);

  return (
    <div className="guide-root">
      <style>{`
        .guide-root { min-height: 100vh; background: #f5f6f8; color: #1f2329; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif; padding: 20px 16px 48px; }
        .guide-wrap { width: 100%; max-width: 720px; margin: 0 auto; }
        .guide-hero { background: linear-gradient(135deg, #1677ff, #4f46e5); color: #fff; border-radius: 18px; padding: 24px 20px; }
        .guide-hero h1 { margin: 0 0 8px; font-size: 22px; line-height: 1.35; }
        .guide-hero p { margin: 0; font-size: 14px; line-height: 1.7; opacity: .92; }
        .guide-card { background: #fff; border-radius: 16px; padding: 20px; margin-top: 14px; box-shadow: 0 8px 28px rgba(15, 23, 42, .06); }
        .guide-card h2 { margin: 0 0 12px; font-size: 17px; }
        .guide-card p { margin: 0 0 10px; font-size: 14px; line-height: 1.75; color: #4b5563; word-break: break-word; }
        .guide-card ol, .guide-card ul { margin: 0; padding-left: 20px; color: #4b5563; font-size: 14px; line-height: 1.85; }
        .guide-card li + li { margin-top: 4px; }
        .guide-actions { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 14px; }
        .guide-actions a, .guide-actions button { flex: 1 1 180px; border: 0; border-radius: 12px; padding: 13px 16px; font-size: 15px; font-weight: 600; text-align: center; text-decoration: none; cursor: pointer; background: #1677ff; color: #fff; }
        .guide-actions button.secondary { background: #eef2ff; color: #3730a3; }
        .guide-meta { margin-top: 12px; font-size: 12px; color: #8a919f; }
        .guide-tip { border-radius: 12px; background: #f3f6fb; padding: 12px 14px; font-size: 13px; line-height: 1.7; color: #4b5563; margin-top: 12px; }
        .guide-faq { margin-top: 14px; }
        .guide-faq details { background: #fff; border-radius: 14px; padding: 14px 16px; margin-top: 10px; }
        .guide-faq summary { cursor: pointer; font-size: 14px; font-weight: 600; }
        .guide-faq p { margin: 10px 0 0; font-size: 13px; line-height: 1.7; color: #4b5563; }
        @media (prefers-color-scheme: dark) {
          .guide-root { background: #111318; color: #f3f4f6; }
          .guide-card, .guide-faq details { background: #1b1e25; box-shadow: none; }
          .guide-card p, .guide-card ol, .guide-card ul, .guide-faq p { color: #b8bdc7; }
          .guide-tip { background: #232833; color: #c3c8d1; }
          .guide-actions button.secondary { background: #262b3a; color: #c7d2fe; }
          .guide-meta { color: #8b93a1; }
        }
        @media (max-width: 480px) {
          .guide-hero { padding: 20px 16px; }
          .guide-card { padding: 16px; }
        }
      `}</style>
      <main className="guide-wrap">
        <section className="guide-hero">
          <h1>相册访问手册</h1>
          <p>按步骤操作即可查看相册。建议在手机微信内打开链接。</p>
        </section>

        <section className="guide-card">
          <h2>访问步骤</h2>
          <ol>
            {steps.map((step) => (
              <li key={step}>{step}</li>
            ))}
          </ol>
          <div className="guide-actions">
            {meta?.mini_link ? (
              <a href={meta.mini_link}>打开小程序</a>
            ) : null}
            <button
              type="button"
              className="secondary"
              onClick={() => {
                void navigator.clipboard.writeText(window.location.origin + "/wechat/guide");
              }}
            >
              复制手册链接
            </button>
          </div>
          {failed ? <p className="guide-meta">版本信息暂时不可用，不影响按步骤访问相册。</p> : null}
          {meta?.mini_version ? (
            <p className="guide-meta">
              小程序版本 {meta.mini_version}
              {updated ? ` · 更新于 ${updated}` : ""}
            </p>
          ) : null}
        </section>

        <section className="guide-card">
          <h2>链接有效期</h2>
          <p>相册链接有有效期，过期后需要回到公众号重新发送关键词获取。已打开的链接无法延期，请及时查看。</p>
        </section>

        <section className="guide-card">
          <h2>微信内打开</h2>
          <p>在公众号对话中点击链接后，按提示完成微信授权。服务号通常会直接授权；订阅号会回复 6 位验证码。</p>
          <p>若页面提示在浏览器打开，请点击右上角「···」，选择「在浏览器打开」。</p>
        </section>

        <section className="guide-card">
          <h2>小程序解锁</h2>
          <p>页面提供「打开小程序」按钮时，可在小程序内观看激励视频完成解锁。解锁成功后：</p>
          <ul>
            <li>配置为「小程序内网页」时，直接进入小程序相册页。</li>
            <li>配置为「复制链接到浏览器」时，链接会复制到剪贴板，请粘贴到手机浏览器打开。</li>
          </ul>
        </section>

        <section className="guide-card">
          <h2>验证码</h2>
          <p>订阅号会回复 6 位数字验证码，请在页面输入框中填写。验证码一次有效，过期后重新发送关键词即可。</p>
          <div className="guide-tip">连续输错会触发锁定，请确认数字无误后再提交。</div>
        </section>

        <section className="guide-card">
          <h2>隐私与转发</h2>
          <p>链接可能绑定获取者的微信身份，请勿转发给他人。页面不会展示 OpenID、访问令牌或相册私有直链。</p>
        </section>

        <section className="guide-faq">
          <h2>常见问题</h2>
          {faqs.map(([question, answer]) => (
            <details key={question}>
              <summary>{question}</summary>
              <p>{answer}</p>
            </details>
          ))}
        </section>
      </main>
    </div>
  );
}
