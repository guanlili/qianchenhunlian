"""官网落地页 (site/) 的静态完整性检查。

落地页是零构建的纯静态站, 没有打包器替我们校验引用, 这里用测试代替, 随
`scripts/verify.sh` 一起跑。覆盖三类会让线上「悄悄出问题」的情况:

1. 站内链接、锚点、资源引用指向不存在的文件或 id;
2. 页面必备要素缺失 (标题、描述、canonical、图片 alt), 或出现内联 style / <script>
   —— nginx 的 CSP 是按「只有本站样式表、没有脚本」收到最严的, 出现即线上失效;
3. nginx 的旧后台深链 301 规则没跟上后台新增的路由 —— 漏了的话, 已发出的重置密码
   链接和门店书签会落到落地页而不是后台。
"""

from __future__ import annotations

import posixpath
import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

import pytest

REPO = Path(__file__).resolve().parents[2]
PUBLIC = REPO / "site" / "public"
ORIGIN = "https://www.qianyuan.website"
# 后台域名: nginx 的旧后台深链 301 目标与页面里的「工作人员入口」都必须是它
ADMIN_ORIGIN = "https://dashboard.qianyuan.website"
# 不给搜索引擎看的页面: 不要求 description 和 canonical
NOINDEX_PAGES = {"404.html"}
# 后台文件路由里不构成一级路径的文件
NON_ROUTE_FILES = {"__root", "_layout", "index"}


class Page(HTMLParser):
    """一个 HTML 页面的结构摘要: id、链接与资源引用、必备要素。"""

    def __init__(self, path: Path) -> None:
        super().__init__(convert_charrefs=True)
        self.path = path
        self.ids: set[str] = set()
        self.refs: list[str] = []
        self.meta: set[str] = set()
        self.lang = ""
        self.title = ""
        self.canonical: str | None = None
        self.imgs_without_alt: list[str] = []
        self.styled_tags: list[str] = []
        self.script_tags: list[str] = []
        self._in_title = False

    @classmethod
    def parse(cls, path: Path) -> Page:
        page = cls(path)
        page.feed(path.read_text(encoding="utf-8"))
        return page

    @property
    def url(self) -> str:
        """页面对外地址: 目录下的 index.html 就是目录地址。"""
        rel = self.path.relative_to(PUBLIC).as_posix()
        if rel.endswith("index.html"):
            return f"/{rel[: -len('index.html')]}"
        return f"/{rel}"

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = dict(attrs)
        element_id = a.get("id")
        if element_id:
            self.ids.add(element_id)
        if tag == "html":
            self.lang = a.get("lang") or ""
        if tag == "title":
            self._in_title = True
        for key in ("href", "src"):
            value = a.get(key)
            if value:
                self.refs.append(value)
        if tag == "link" and a.get("rel") == "canonical":
            self.canonical = a.get("href")
        if tag == "meta":
            name = a.get("name") or a.get("property")
            if name:
                self.meta.add(name)
        if tag == "img" and "alt" not in a:
            self.imgs_without_alt.append(a.get("src") or "(无 src)")
        if "style" in a:
            self.styled_tags.append(tag)
        if tag == "script":
            self.script_tags.append(a.get("src") or "(内联)")

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title += data


def _resolve(page: Page, ref: str) -> tuple[Path, str] | None:
    """站内引用 → (public 下的目标文件, 锚点)。

    站外引用返回 None: 后台域名、工信部、tel: / mailto: 都不归本站校验。
    """
    parts = urlsplit(ref)
    if (parts.scheme or parts.netloc) and f"{parts.scheme}://{parts.netloc}" != ORIGIN:
        return None
    path = unquote(parts.path)
    if not path.startswith("/"):
        path = posixpath.join(posixpath.dirname(page.url), path)
    target = PUBLIC / posixpath.normpath(path).lstrip("/")
    if target.is_dir():
        target = target / "index.html"
    return target, parts.fragment


def _redirected_admin_paths() -> set[str]:
    conf = (REPO / "site" / "nginx.conf").read_text(encoding="utf-8")
    m = re.search(r"location ~ \^/\(([^)]+)\)\(/\|\$\)", conf)
    assert m, "site/nginx.conf 里找不到旧后台深链的 301 规则"
    assert (
        f"return 301 {ADMIN_ORIGIN}$request_uri;" in conf
    ), "301 必须落到后台新域名并保留 path 与 query"
    return set(m.group(1).split("|"))


def _admin_route_segments() -> set[str]:
    routes = REPO / "admin" / "src" / "routes"
    files = [*routes.glob("*.tsx"), *(routes / "_layout").glob("*.tsx")]
    return {f.stem.split(".")[0] for f in files} - NON_ROUTE_FILES


@pytest.fixture(scope="module")
def pages() -> dict[Path, Page]:
    return {path: Page.parse(path) for path in sorted(PUBLIC.rglob("*.html"))}


def test_internal_links_and_anchors_resolve(pages: dict[Path, Page]) -> None:
    assert pages, f"{PUBLIC} 下没有找到任何 HTML 页面"
    broken: list[str] = []
    for page in pages.values():
        for ref in page.refs:
            resolved = _resolve(page, ref)
            if resolved is None:
                continue
            target, fragment = resolved
            if not target.is_file():
                broken.append(f"{page.url} → {ref}: 文件不存在")
            elif fragment and target in pages and fragment not in pages[target].ids:
                broken.append(f"{page.url} → {ref}: 锚点不存在")
    assert not broken, "\n".join(broken)


def test_every_page_has_seo_and_a11y_basics(pages: dict[Path, Page]) -> None:
    problems: list[str] = []
    for path, page in pages.items():
        if page.lang != "zh-CN":
            problems.append(f'{page.url}: <html> 缺少 lang="zh-CN"')
        if not page.title.strip():
            problems.append(f"{page.url}: 缺少 <title>")
        if page.imgs_without_alt:
            problems.append(f"{page.url}: <img> 缺少 alt: {page.imgs_without_alt}")
        if path.name in NOINDEX_PAGES:
            continue
        if "description" not in page.meta:
            problems.append(f"{page.url}: 缺少 meta description")
        if page.canonical != ORIGIN + page.url:
            problems.append(
                f"{page.url}: canonical 应为 {ORIGIN}{page.url}, 实为 {page.canonical}"
            )
    assert not problems, "\n".join(problems)


def test_no_inline_style_or_script(pages: dict[Path, Page]) -> None:
    """nginx 的 CSP 只放行本站样式表、不放行任何脚本, 页面里出现内联写法线上即失效。"""
    offenders = [
        f"{page.url}: 带内联 style 的标签 {page.styled_tags}"
        for page in pages.values()
        if page.styled_tags
    ]
    offenders += [
        f"{page.url}: 出现 <script> {page.script_tags}"
        for page in pages.values()
        if page.script_tags
    ]
    assert not offenders, "\n".join(offenders)


def test_cached_assets_are_versioned(pages: dict[Path, Page]) -> None:
    """/assets/ 被 nginx 长缓存 30 天: 引用必须带 ?v=, 且全站同一个版本号。"""
    versions: set[str] = set()
    unversioned: list[str] = []
    for page in pages.values():
        for ref in page.refs:
            if not ref.startswith("/assets/"):
                continue
            m = re.search(r"\?v=([\w-]+)$", ref)
            if m:
                versions.add(m.group(1))
            else:
                unversioned.append(f"{page.url} → {ref}")
    assert not unversioned, "\n".join(unversioned)
    assert len(versions) == 1, f"资源版本号不统一: {sorted(versions)}"


def test_stylesheet_references_resolve() -> None:
    css = (PUBLIC / "assets" / "styles.css").read_text(encoding="utf-8")
    assert "@import" not in css, "样式不使用 @import, 统一条 <link> 引入"
    missing = [
        url
        for url in re.findall(r"url\(\s*['\"]?([^'\")]+)['\"]?\s*\)", css)
        if not url.startswith("data:") and not (PUBLIC / "assets" / url).is_file()
    ]
    assert not missing, f"styles.css 引用了不存在的文件: {missing}"


def _page_for(loc: str, pages: dict[Path, Page]) -> bool:
    """sitemap 里的地址是否对应 public 下的一个 HTML 页面。"""
    if not loc.startswith(ORIGIN):
        return False
    target = PUBLIC / unquote(urlsplit(loc).path).lstrip("/")
    return (target if target.is_file() else target / "index.html") in pages


def test_sitemap_and_robots_point_at_real_pages(pages: dict[Path, Page]) -> None:
    locs = re.findall(
        r"<loc>([^<]+)</loc>", (PUBLIC / "sitemap.xml").read_text(encoding="utf-8")
    )
    assert f"{ORIGIN}/" in locs, "sitemap 必须包含首页"
    unknown = [loc for loc in locs if not _page_for(loc, pages)]
    assert not unknown, f"sitemap 里有不是本站 HTML 页面的地址: {unknown}"
    robots = (PUBLIC / "robots.txt").read_text(encoding="utf-8")
    assert f"Sitemap: {ORIGIN}/sitemap.xml" in robots


def test_nginx_redirects_every_admin_route() -> None:
    """www 让给官网后, 后台的每个一级路径都必须 301 到新后台域名。"""
    segments = _admin_route_segments()
    assert len(segments) > 5, "没读到 admin/src/routes 下的路由文件, 检查路径"
    missing = segments - _redirected_admin_paths()
    assert not missing, (
        f"后台新增了路由 {sorted(missing)}, 但 site/nginx.conf 的 301 规则没跟上: "
        "旧书签和重置密码链接会落到落地页"
    )


def test_site_pages_do_not_share_a_path_with_admin_routes(
    pages: dict[Path, Page],
) -> None:
    """站内页面的一级路径不能和被 301 的后台路径同名, 否则 nginx 会把它劫持到后台。"""
    covered = _redirected_admin_paths()
    clash = [
        page.url
        for page in pages.values()
        if page.url.strip("/").split("/")[0] in covered
    ]
    assert not clash, f"这些站内页面会被 301 规则抢走: {clash}"


def test_no_placeholder_left() -> None:
    """占位素材 (小程序码、备案号等) 必须在上线前换掉, 这里兜底, 防止带占位符的页面被部署出去。"""
    markers = ("待补", "待替换", "占位")
    left = [
        f"{path.relative_to(PUBLIC)}: {marker}"
        for path in sorted(PUBLIC.rglob("*"))
        if path.is_file() and path.suffix in {".html", ".css", ".svg", ".txt", ".xml"}
        for marker in markers
        if marker in path.read_text(encoding="utf-8")
    ]
    assert not left, "\n".join(left)


def test_admin_links_match_nginx_redirect_target(pages: dict[Path, Page]) -> None:
    """页面里指向后台的链接, 必须和 nginx 旧后台深链的 301 目标是同一个域名。

    换后台域名时容易只改一处 (比如只改了 nginx 没改页脚), 这里把两边钉在一起。
    """
    stray = [
        f"{page.url} → {ref}"
        for page in pages.values()
        for ref in page.refs
        if ref.startswith("https://")
        and ".qianyuan.website" in ref
        and not ref.startswith(ORIGIN)
        and not ref.startswith(ADMIN_ORIGIN)
    ]
    assert not stray, f"这些链接指向了别的子域, 而后台域名是 {ADMIN_ORIGIN}: {stray}"
