#!/bin/bash
set -e
cd /opt/stb

STATE_FILE=/opt/stb/.deploy_state
mark() { echo "$1" >> "$STATE_FILE" 2>/dev/null || true; }
has() { grep -qxF "$1" "$STATE_FILE" 2>/dev/null; }

echo "=== [0] ssh rate-limit diagnosis ==="
grep -iE "^(MaxStartups|MaxAuthTries|AllowUsers|AllowGroups|LoginGraceTime)" /etc/ssh/sshd_config || true
echo "--- hosts.deny ---"
grep -vE "^\s*#|^\s*$" /etc/hosts.deny 2>/dev/null | head -8 || true
echo "--- hosts.allow ---"
grep -vE "^\s*#|^\s*$" /etc/hosts.allow 2>/dev/null | head -8 || true
if command -v fail2ban-client >/dev/null 2>&1; then
  echo "--- fail2ban jails ---"
  fail2ban-client status 2>/dev/null || true
  fail2ban-client status sshd 2>/dev/null || true
  ls /etc/fail2ban/jail.d/ 2>/dev/null || true
  grep -rE "^(bantime|findtime|maxretry)" /etc/fail2ban/jail.d/ /etc/fail2ban/jail.conf 2>/dev/null | head -12 || true
else
  echo "fail2ban not installed"
fi
echo "--- iptables recent/drop on 22 ---"
iptables -S 2>/dev/null | grep -iE "recent|dport 22|SSH" | head -8 || true
echo "--- end diagnosis ==="

echo "=== [0.5] generate build version ==="
GIT_SHORT=$(cut -d- -f1 /opt/stb/.buildver 2>/dev/null || echo dev)
if [ -z "$GIT_SHORT" ]; then GIT_SHORT=dev; fi
BUILD_VERSION="${GIT_SHORT}-$(TZ=Asia/Shanghai date +%y%m%d%H%M)"
printf "export const APP_VERSION = '%s'\n" "$BUILD_VERSION" > /opt/stb/view/src/version.js
printf "export const APP_VERSION = '%s'\n" "$BUILD_VERSION" > /opt/stb/server/src/version.js
echo "BUILD_VERSION=${BUILD_VERSION}"

# ===== Phase 1: 构建镜像（可续跑：已完成则跳过）=====
if has "phase1_built"; then
  echo "=== [1] skip docker build (already built) ==="
else
  echo "=== [1] docker compose build ==="
  docker compose build app 2>&1
  mark "phase1_built"
fi

# ===== Phase 2: 启动容器（可续跑：已完成则跳过）=====
if has "phase2_up"; then
  echo "=== [2] skip compose up (already up) ==="
else
  echo "=== [2] compose up -d ==="
  docker compose up -d
  mark "phase2_up"
fi

echo "=== [3] wait for config endpoint ==="
code=000
for i in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18; do
  code=$(curl -s -o /dev/null -w '%{http_code}' -X POST http://127.0.0.1:25519/api/auth/config -H 'Content-Type: application/json' -d '{}' || true)
  if [ "$code" = "200" ]; then break; fi
  sleep 5
done
echo "local_config=$code"

echo "=== [4] listeners ==="
ss -tlnp | grep -E '25519|27017' | head -6 || true

echo "=== [5] batch endpoints smoke (expect 400) ==="
ATK=$(curl -s -X POST http://127.0.0.1:25519/api/auth/login -H 'Content-Type: application/json' -d '{"username":"boy","password":"949389"}' | python3 -c "import sys,json;print(json.load(sys.stdin).get('token',''))" 2>/dev/null || true)
echo "token_len=${#ATK}"
curl -s -o /dev/null -w 'public_batch_empty=%{http_code}\n' -X PATCH http://127.0.0.1:25519/api/auth/images/public/batch -H "Authorization: Bearer $ATK" -H 'Content-Type: application/json' -d '{"imageIds":[],"isPublic":true}'
curl -s -o /dev/null -w 'delete_batch_invalid=%{http_code}\n' -X POST http://127.0.0.1:25519/api/auth/images/delete/batch -H "Authorization: Bearer $ATK" -H 'Content-Type: application/json' -d '{"imageIds":["xx"]}'
curl -s -o /dev/null -w 'telegram_socks5=%{http_code}\n' -X POST http://127.0.0.1:25519/api/admin/storage/test -H "Authorization: Bearer $ATK" -H 'Content-Type: application/json' -d '{"source":{"type":"telegram","telegram":{"botToken":"1:1","chatId":"1","proxy":"socks5://127.0.0.1:1"}}}' | head -c 300
echo

echo "=== [6] domain checks ==="
curl -s -o /dev/null -w 'domain_config=%{http_code}\n' -X POST https://stb.wo58.cn/api/auth/config -H 'Content-Type: application/json' -d '{}'
curl -s -o /dev/null -w 'domain_share=%{http_code}\n' -X POST https://stb.wo58.cn/api/public/albums/6ac25e3e85708f62570de511/images -H 'Content-Type: application/json' -d '{"page":1,"limit":20}'
IDX=$(curl -s https://stb.wo58.cn/ | grep -oE 'assets/(js/)?index-[^"]*\.js' | head -1)
echo "bundle=$IDX"
curl -s "https://stb.wo58.cn/$IDX" | grep -o "SOY_\|管理图片\|链接解析\|存入所选\|本地代理" | sort | uniq -c

echo "=== [7] new feature endpoints ==="
echo -n "parse_config="; curl -s https://stb.wo58.cn/api/parse/config
echo
curl -s -o /dev/null -w 'proxy_config=%{http_code}\n' http://127.0.0.1:25519/api/admin/proxy-config -H "Authorization: Bearer $ATK"
curl -s -o /dev/null -w 'parse_unauth=%{http_code}\n' -X POST https://stb.wo58.cn/api/parse -H 'Content-Type: application/json' -d '{"url":"https://v.douyin.com/x/"}'
curl -s "https://stb.wo58.cn/$IDX" | grep -o "动态" | head -1

echo "=== [8] done ==="

echo "=== [8.5] fix legacy garbled chinese filenames ==="
docker exec -w /app/server stb-app-1 node -e "
  const m=require('mongoose');
  const RX='['+String.fromCharCode(128)+'-'+String.fromCharCode(255)+']';
  const fix=(s)=>{if(typeof s!=='string'||!s)return s;if(s.charCodeAt(0)>0xff||!new RegExp(RX).test(s))return s;const d=Buffer.from(s,'latin1').toString('utf8');return d&&d!==s&&!d.includes('\uFFFD')?d:s};
  (async()=>{
    await m.connect(process.env.MONGODB_URI);
    const db=m.connection.db;
    let n=0;
    for await (const doc of db.collection('images').find({name:new RegExp(RX)},{projection:{name:1}})) {
      const fixed=fix(doc.name);
      if(fixed!==doc.name){await db.collection('images').updateOne({_id:doc._id},{\$set:{name:fixed}});n++;console.log('img:',JSON.stringify(doc.name),'->',JSON.stringify(fixed));}
    }
    let l=0;
    for await (const doc of db.collection('uploadlogs').find({originalName:new RegExp(RX)},{projection:{originalName:1}})) {
      const fixed=fix(doc.originalName);
      if(fixed!==doc.originalName){await db.collection('uploadlogs').updateOne({_id:doc._id},{\$set:{originalName:fixed}});l++;}
    }
    console.log('images_fixed=',n,'logs_fixed=',l);
    await m.disconnect();
  })().catch(e=>{console.error('FIXERR',e.message);process.exit(1)})
  " || echo "filename fix failed"

echo "=== [9] batch verify ==="
echo -n "xhs_parse="; curl -s -X POST https://stb.wo58.cn/api/parse -H 'Content-Type: application/json' -d '{"url":"https://www.xiaohongshu.com/explore/1040g3k0325rtcp4q4c2g4a5secup5gu5drns4so"}' | head -c 400
echo
curl -s "https://stb.wo58.cn/$IDX" | grep -o "解析设置\|文件直链代理\|存储源" | sort | uniq -c
echo -n "info="; curl -s -X POST https://stb.wo58.cn/api/auth/info -H 'Content-Type: application/json' -d '{}' -H "Authorization: Bearer $ATK" | head -c 200
echo
echo "=== [10] batch done ==="

echo "=== [10] db diagnosis ==="
docker exec -w /app/server stb-app-1 node -e "
  const m=require('mongoose');
  (async()=>{
    await m.connect(process.env.MONGODB_URI);
    const db=m.connection.db;
    const u=await db.collection('users').findOne({username:'boy'},{projection:{username:1,role:1,storageGroupId:1}});
    console.log('boy=',JSON.stringify(u));
    const gs=await db.collection('storagegroups').find({}).toArray();
    console.log('groups=',JSON.stringify(gs.map(g=>({id:String(g._id),name:g.name,enabled:g.enabled,storageSourceId:g.storageSourceId}))));
    const c=await db.collection('configs').findOne({},{projection:{'storage.defaultSourceId':1,'storage.type':1,'storage.sources':1}});
    const s=(c&&c.storage)||{};
    console.log('defaultSourceId=',s.defaultSourceId,'type=',s.type);
    console.log('sources=',JSON.stringify((s.sources||[]).map(x=>({id:x.id,name:x.name,type:x.type,enabled:x.enabled}))));
    const img=await db.collection('images').findOne({url:/api\.telegram\.org\/file\/bot/},{projection:{url:1,thumb:1,type:1,storageSourceId:1,filename:1}});
    console.log('tg_img=',JSON.stringify(img));
    await m.disconnect();
  })().catch(e=>{console.error('DBERR',e.message);process.exit(1)})
  " || echo "db diagnosis failed"
echo "=== [11] all done ==="

echo "=== [12] xhs parse as boy ==="
TOK=$(curl -s -X POST http://127.0.0.1:25519/api/auth/login -H 'Content-Type: application/json' -d '{"username":"boy","password":"949389"}' | python3 -c "import sys,json;print(json.load(sys.stdin).get('token',''))")
echo "tok_len=${#TOK}"
curl -s -X POST http://127.0.0.1:25519/api/parse -H "Authorization: Bearer $TOK" -H 'Content-Type: application/json' -d '{"url":"https://www.xiaohongshu.com/explore/1040g3k0325rtcp4q4c2g4a5secup5gu5drns4so"}' | head -c 500
echo

echo "=== [13] share album telegram image url ==="
curl -s -X POST http://127.0.0.1:25519/api/public/albums/6ac25e3e85708f62570de511/images -H 'Content-Type: application/json' -d '{"page":1,"limit":5}' | python3 -c "
import sys,json
d=json.load(sys.stdin)
imgs=d.get('images') or d.get('data') or []
for i in imgs[:5]:
    print(i.get('filename'),'->',str(i.get('url',''))[:120])
" 2>/dev/null || echo "share api parse failed"
echo "=== [14] final done ==="

echo "=== [15] xhs text-extract + ci transform ==="
TOK=$(curl -s -X POST http://127.0.0.1:25519/api/auth/login -H 'Content-Type: application/json' -d '{"username":"boy","password":"949389"}' | python3 -c "import sys,json;print(json.load(sys.stdin).get('token',''))")
curl -s -X POST http://127.0.0.1:25519/api/parse -H "Authorization: Bearer $TOK" -H 'Content-Type: application/json' -d '{"url":"这腹肌，谁看了不迷糊！ 旧房间里... https://example.com/other 查看详情 https://www.xiaohongshu.com/explore/1040g3k0325rtcp4q4c2g4a5secup5gu5drns4so"}' | head -c 600
echo
echo "=== [16] really final done ==="

echo "=== [17] parse diagnosis ==="
docker exec stb-app-1 node -e "console.log('PARSE_BASE_URL=',process.env.PARSE_BASE_URL);console.log('XHS_PARSE_API=',process.env.XHS_PARSE_API)" || true
docker exec -w /app/server stb-app-1 node -e "
  const m=require('mongoose');
  (async()=>{await m.connect(process.env.MONGODB_URI);const c=await m.connection.db.collection('configs').findOne({},{projection:{parse:1,proxy:1}});console.log('config.parse=',JSON.stringify(c&&c.parse));console.log('config.proxy=',JSON.stringify(c&&c.proxy));await m.disconnect()})().catch(e=>console.error('CFGERR',e.message))
  " || true
docker exec stb-app-1 node -e "
  const UA='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36';
  const u='https://jxapi.wo58.cn/xhs?url='+encodeURIComponent('https://www.xiaohongshu.com/explore/1040g3k0325rtcp4q4c2g4a5secup5gu5drns4so');
  fetch(u,{headers:{'User-Agent':UA},signal:AbortSignal.timeout(25000)}).then(async r=>{console.log('jxapi_get_status=',r.status);console.log('jxapi_get_body=',(await r.text()).slice(0,300))}).catch(e=>console.log('jxapi_err=',e.name,e.message))
  " || true
echo "=== [18] parse diagnosis done ==="
echo "=== [19] follow migration (idempotent) ==="
docker exec -w /app/server stb-app-1 node scripts/migrate_follow.js 2>&1

# 全部完成，清除续跑状态以便下次部署
rm -f "$STATE_FILE"
echo "=== [20] deploy complete ==="
echo "RD_EXIT=0"