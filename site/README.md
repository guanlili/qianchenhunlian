# site/ — 官网落地页

`qianyuan.website` / `www.qianyuan.website` 对外的官方页面。纯静态 HTML + CSS，
**零构建、零依赖、没有一行 JavaScript**，由一个 nginx 容器托管。

规划、切换步骤与待办见 issue #168。

## 目录

```
site/
├── public/        web 根目录: 首页 / 协议页 / 404 / robots.txt / sitemap.xml / assets
├── nginx.conf     站点 nginx 配置
└── Dockerfile     FROM nginx:1 (与 admin 同一个基础镜像)
```

## 本地预览

```bash
# 走 docker compose (dev override 把 public/ 挂进容器, 改完刷新即见)
docker compose up -d --build site     # http://localhost:8090

# 只跑静态完整性检查
bash scripts/verify.sh --site
```

## 几条约束（`tests/site/test_static.py` 会拦）

- **不写内联 style，不引入 `<script>`**。nginx 的 CSP 是按「只有本站样式表、没有脚本」
  收到最严的，出现内联写法线上即失效。要交互优先用 CSS（`<details>`、锚点）。
- **`public/assets/` 下的资源用 `?v=版本号` 引用，全站同一个版本号**（nginx 长缓存 30 天）。
  改了 assets 里任何文件，把所有页面里的版本号一起换掉。
- **新增后台路由要同步 `nginx.conf` 的 301 规则**。`www` 让给官网后，后台的一级路径
  （`/login`、`/reset-password`、`/stores` 等）靠这条规则跳到后台域名 `dashboard.qianyuan.website`，
  否则已发出的重置密码链接和门店书签会落到落地页。
- **换后台域名要一次改全**。以后要启用别的后台域名（比如 `admin.qianyuan.website`），需同时改
  `nginx.conf` 的 301 目标、首页与协议页页脚的「工作人员入口」、404 页的后台按钮，以及
  `tests/site/test_static.py` 的 `ADMIN_ORIGIN`；漏改任何一处，
  `test_admin_links_match_nginx_redirect_target` 会报错。
- 站内页面的一级路径不能和被 301 的后台路径同名，否则会被规则抢走。

## 文案口径

- 只写小程序里**已上线**的功能，并与小程序内的《用户协议》《隐私政策》保持同一口径：
  平台做线上信息展示、报名建档和门店对接；线下实名认证、相亲对接由入驻门店完成；
  资料公开标示「已认证 / 未认证」。
- 不用绝对化用语，不承诺结果，不标价格（会员开通在门店办理）。
- `public/legal/` 下两份协议是小程序内文案的网页版，原文在
  `miniprogram/pages/agreement/agreement.wxml` 和 `miniprogram/pages/privacy/privacy.wxml`。
  小程序改了协议，这里要同步搬运（逐条照搬，不改写）。
- 主体信息、地址、电话与小程序首页页脚（`miniprogram/pages/index/index.wxml` 的
  `icp-footer`）保持一致。

## 小程序码

`public/assets/mp-code.jpg` 是微信公众平台下载的正式小程序码，首页首屏与底部行动区各用一次。
它是白底 JPG，页面上用白色圆角底板承托。

换源图时保持文件名不变，并全站换 `?v=` 版本号。页面按 220 CSS 像素显示，高清屏会放大到
440～660 物理像素，源图分辨率最好不低于 430px；**当前源图只有 258px，能扫，但偏软**，
拿到更大尺寸的下载件后替换。

## 备案号

页脚挂的是**网站**的备案号 `鲁ICP备2026034161号-2`（小程序那个带 `-3X` 后缀的号不要用在这里），
链接到工信部备案系统，首页与两份协议页各有一份，变更时三处一起改。备案号所在的小字块整体居中，
对应备案要求里「首页底部居中位置标明」的口径。
