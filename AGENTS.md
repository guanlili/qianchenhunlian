# AGENTS.md — 乾缘婚恋项目工作手册

> 此文件为 AI 编码助手的**权威**上下文。所有约定视为 hard rule。
> （历史上的 PR 评审机器人管线 `.github/pr-review/` 已于 2026-09 退役省分钟数;
>  GitHub Actions 全部 workflow 已于 2026-09-21 因额度耗尽手动禁用——合并不自动部署、
>  无在线 CI，验证靠本地全量检查，部署靠 `scripts/manual-deploy.sh`。
>  本文件继续作为编码约定与 review checklist 的唯一来源。）

## 项目概览

- **产品**：乾缘婚恋（面向山东地区的相亲小程序 + 后台 + 官网落地页）
- **架构**：
  - `backend/` — FastAPI + SQLModel + PostgreSQL（生产）/ SQLite（测试）+ Alembic
  - `admin/` — React 19 + Vite + TanStack Router + shadcn/ui + OpenAPI-generated client
  - `miniprogram/` — 微信原生小程序（无 Taro/Uniapp 中间层）
  - `site/` — 官网落地页（纯静态 HTML/CSS + nginx，零构建零脚本；规范见「Site 特定」，说明见 `site/README.md`）
  - `deploy` — Docker Compose，生产由 1Panel OpenResty 反代；发布走 `scripts/manual-deploy.sh`（GitHub Actions 已停用）

## 强制约定（hard rules）

### 通用

1. **所有代码注释、文案、错误信息用中文**（面向中国用户 + 中国团队）
2. **禁止密钥入库**：`.env.production`、任何 `secrets`、`API_KEY` 值都不允许出现在 commit 里
3. **业务改动附测试**：backend PR 必须带 pytest；admin PR 至少验证 tsc + biome + build 通过；site 改动必过 `bash scripts/verify.sh --site`（静态完整性检查）
4. **分支与发布流程**：所有变更走 `feat/*`、`fix/*`、`docs/*` 等分支 → 向 `main` 提 PR → **本地全量验证代替 CI**（Actions 已停用，无在线检查），结果写进 PR 描述：backend 过 `ruff check` + `ruff format --check` + `mypy app`（strict）+ pytest 全量；admin 过 biome + `tsc -p tsconfig.build.json` + vitest + build；site 过 `verify.sh --site`；miniprogram 本地走查受影响页面 → **用 merge commit 方式合并**（`gh pr merge --merge`，禁 rebase/squash）→ **手动部署**：本地跑 `bash scripts/manual-deploy.sh`（归档校验 → PG 备份 → rsync → 服务器 `deploy.sh build`，健康检查失败自动回滚 `:prev`）。合并**不会**自动部署。`main` 禁止直接 push（含管理员）；紧急修复同样走 PR（小步、只含修复），生产问题优先用服务器 `./deploy.sh` 的 `:prev` 镜像回滚而非改代码

### Backend 特定

1. **鉴权链**：`get_current_user`（小程序业务）/ `get_current_actor`（后台）— **禁止**新增绕过 token type 校验的端点
2. **JWT `type` 字段**：老 token 无此字段默认 `access`（向后兼容）；新签发的 refresh token 必须显式 `type=refresh`
3. **UGC 内容审核**：任何用户输入文本（昵称、描述、留言、反馈）在**落库/扣额度前**必须调 `assert_text_safe(text, openid, scene=...)`，**fail-closed**
4. **地域限制**：所有对外资料读接口必须并入 `_shandong_clause()`（PG 正则）—— 非山东资料对外 404。SQLite 单测跑不了这个，需要 PG 环境手动验证
5. **限流**：业务读接口按 `user_id` 维度限流（`ApiReadLimited` 60/min，`ApiDetailLimited` 30/min）；敏感操作（登录、密码找回、refresh）按 IP 限流
6. **原子写**：涉及余额/额度扣减必须用 `UPDATE ... WHERE balance >= 1 ... balance = balance - 1` 原子模式，禁 read-modify-write
7. **软删 vs 硬删**：用户资料、订单类**软删**（设 status/deleted_at）；日志、审计**不允许删**
8. **mypy strict 零报错**：`type: ignore` 必须带精确 code（如 `[arg-type]`、`[attr-defined]`），不允许裸 `# type: ignore`
9. **测试隔离**：pytest 里 `login_limiter._hits.clear()` + `api_limiter._hits.clear()` 已在 conftest 处理，新加的内存计数器要跟进
10. **BigInteger 主键在 SQLite**：用 `@compiles(BigInteger, "sqlite")` 改写为 INTEGER 才能自增

### Admin 特定

1. **OpenAPI 生成客户端**：`admin/src/client/` 是**自动生成**的，禁止手改。改后端后跑 `npm run generate-client`
2. **JWT 解码**：浏览器解 JWT payload 必须用 base64url decode（先 `replace(-→+, _→/)` 补 `=` padding），**禁用**原生 `atob` 直接解
3. **鉴权守卫**：路由必须走 `_layout.beforeLoad`，不能只判 `localStorage.getItem("access_token")` 存在性
4. **shadcn/ui 组件**：优先用 `@/components/ui/*`，禁止直接引 Radix / 手写 primitive
5. **状态管理**：TanStack Query for server state，React Context / useState for local，**禁用** Redux / Zustand（约定单一栈）

### Site 特定（官网落地页）

1. **纯静态零依赖**：不引入构建工具、前端框架和任何 JavaScript；**禁止**内联 `style` 与 `<script>`——nginx 的 CSP 按此收到最严，出现即线上失效（交互用 CSS：锚点、`<details>`）
2. **文案口径**：只写小程序**已上线**的功能，并与小程序内《用户协议》《隐私政策》同一口径（平台做线上展示、建档与门店对接；线下实名认证由入驻门店完成；资料公开标示「已认证 / 未认证」）；不用绝对化用语、不承诺结果、不标价格
3. **资源版本号**：`site/public/assets/` 的引用统一带 `?v=`（nginx 长缓存 30 天），改内容必须全站同步换版本号
4. **后台深链兼容**：新增 `admin/src/routes` 路由时同步 `site/nginx.conf` 的 301 规则——`www` 让给官网后，后台路径靠它跳到后台域名（现为 `dashboard.qianyuan.website`），漏了旧书签和重置密码链接会落到落地页。换后台域名要一次改全：nginx 的 301 目标、首页与协议页页脚的「工作人员入口」、404 页的后台按钮、`tests/site/test_static.py` 的 `ADMIN_ORIGIN`（两边不一致测试会报）
5. **基础镜像固定 `nginx:1`**：与 admin 相同，生产服务器拉不动 Docker Hub，换基础镜像会让部署卡在拉取

### Miniprogram 特定

1. **无云开发遗留**：`wx.cloud.*`、`cloudfunctions/`、`sales` 集合等**全部已迁除**，PR 不允许重新引入
2. **401 静默重登**：access token 过期由 `wx.login` 静默换 openid 兜底，**不接** refresh token 机制（简化端上逻辑）
3. **request 合法域名**：只允许 HTTPS 主域，改动需通过微信小程序管理台手动配置（每月限 5 次改动）

## 命名与代码风格

- Python：`ruff format` 默认配置，命名 snake_case，类 PascalCase，测试文件 `test_*.py`
- TypeScript：`biome` 默认，命名 camelCase / PascalCase，一律 double quote，末尾无分号
- 中文注释使用**全角标点**（，。：；），英文注释用半角
- 提交消息用 [Conventional Commits](https://www.conventionalcommits.org/)：`feat(backend): ...` / `fix(admin): ...` / `chore: ...` / `docs: ...`

## 目录约定

```
backend/app/
  api/routes/      # 每个业务领域一个文件, 平铺不嵌套
  api/deps.py      # 所有 Depends (鉴权、限流、Session)
  core/            # 无外部依赖的纯基础模块 (config, security, ratelimit, wechat)
  crud/            # 数据访问层, 只做 CRUD, 不含业务逻辑
  models.py        # 单文件放所有 SQLModel table
admin/src/
  routes/          # TanStack Router 文件路由
  hooks/           # 自定义 React hooks
  components/      # UI 组件 (小写-连字符命名文件)
  client/          # 自动生成, 禁改
miniprogram/
  pages/{feature}/ # 每页一个目录 (js/wxml/wxss/json 四件套)
  utils/           # 纯函数 + 请求封装
site/
  public/          # web 根目录 (首页 / legal/ 协议页 / 404 / robots / sitemap / assets)
  nginx.conf       # 站点 nginx 配置 (CSP、缓存、旧后台深链 301 规则)
  Dockerfile       # FROM nginx:1, 无构建步骤
```

## 上线前 checklist（PR 描述必须涵盖）

> CI 已停用（Actions 无额度），以下检查在**本地**执行，实际结果写进 PR 描述——「应该能过」不算验证。

- [ ] 涉及后端接口改动：pytest 通过（含新增 case）
- [ ] 涉及 UGC/权限/鉴权：说明手动验证步骤（哪个环境、什么账号、复现路径）
- [ ] 涉及数据库结构：附 Alembic migration，能 `upgrade head` + `downgrade -1`
- [ ] 涉及前端路由/鉴权：admin 本地登录跑通，检查 Network 面板无 4xx
- [ ] 涉及地域/限流/内容审核：明确写出灰度计划（能否分阶段回滚）
- [ ] 涉及官网（`site/`）：`verify.sh --site` 通过；手机 360/375/414px 与桌面走查无横向滚动；`docker compose up -d --build site` 后 8090 可访问

## 已知踩坑集锦（AI reviewer 请重点关注这些历史高发问题）

1. **JWT base64url decode**：admin `atob` bug 已修，但类似 SPA 别处涉及 JWT payload 解析要复查（见 PR#13 review）
2. **`_shandong_clause` PG 正则**：SQLite 单测跑不了这个，任何依赖它的路径都需要标注「需 PG 手动验证」
3. **`msg_sec_check` fail-closed 粒度**：网络抖 == 用户被 400，考虑区分「业务违规」和「通信失败」
4. **watcher 泄漏**：Vue watcher / React useEffect 返 handle 未 cleanup，历史高发
5. **rowcount type 检查**：SQLAlchemy `result.rowcount` 是 `Any`, mypy strict 下要 `# type: ignore[attr-defined]`
6. **N+1 隐患**：`.get()` 循环里查表、`for` 里 `session.exec()` 都要警惕
7. **异步任务不 await**：`fire-and-forget` 是有意为之的话请写注释解释
8. **主域名深链**：`www` 让给官网后，后台路径靠 `site/nginx.conf` 的 301 规则跳转；新增后台路由不同步规则，旧书签和已发出的重置密码链接会落到落地页而不是后台

## 反面示例（PR 里出现即拒）

- 硬编码 `SECRET_KEY = "changethis"` 之外的任何 secret 字面量
- `except Exception: pass` 无日志无 re-raise
- 新加的 SQL 不走 ORM 直接拼字符串
- admin 路由不加 `beforeLoad` 直接暴露内部页面
- miniprogram 引入 `wx.cloud.*`
- backend 端点未加 Depends 鉴权直接暴露 CurrentUser 数据

---

## 项目管理记账（devledger，硬性纪律）

任何 AI 会话（Codex / Claude Code / Cursor 等）完成一个可交付单元后、结束会话前**必须记账**——不可跳过、不可「下次一起补」，没记账的工作等于没做。主账本：GitHub Project `#22`（工具与方法论：本机 `~/.agents/skills/devledger`）。

记账三步：

1. 当轮 commits 聚类成可交付单元（甲方可感知的主题，一次 commit ≠ 一条）；commit message 末尾带 issue 号 `(#N)` 自动关联
2. 按模板建 issue（`.github/ISSUE_TEMPLATE/需求.md`：来源[含甲方原话]/描述[为什么现在做·否决方案·做了什么]/交付物/验证/工时，label=类型；决策上下文记录时写全，事后不可补），关闭之，`gh project item-add 22 --owner "@me" --url <issue url>`
3. 设 6 字段：类型（需求/缺陷/优化/交付线/文档，与 label 同名）、来源（甲方/内部）、需求人（提需求的人；内部可空）、工时(h)（AI 评估：人类等价工作量，从宽、宁多勿漏，依据写进 issue）、开始、结束；Status=已完成

**issue 是唯一工作真相源**：字段与任何汇总均为派生视图。已知坑与扩展工具见 `~/.agents/skills/devledger/SKILL.md`。

---

> 📌 修改本文件请开独立 PR，AI reviewer 会在合入后自动加载新版本上下文。
