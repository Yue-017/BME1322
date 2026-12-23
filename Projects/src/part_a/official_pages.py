"""Read public admissions pages from the catalog's university domain."""

import os
import re
import ssl
from html.parser import HTMLParser
from urllib.parse import urldefrag, urljoin, urlsplit
from urllib.request import HTTPSHandler, HTTPRedirectHandler, Request, build_opener


def official_url(url, domain):
    try:
        parts = urlsplit(url)
        host = parts.hostname or ""
        return (
            parts.scheme == "https" and parts.username is None and parts.password is None
            and parts.port in (None, 443) and (host == domain or host.endswith("." + domain))
        )
    except (ValueError, TypeError):
        return False


class UniversityRedirect(HTTPRedirectHandler):
    def __init__(self, domain):
        self.domain = domain

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not official_url(newurl, self.domain):
            raise OSError("重定向离开了目标学校域名")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class PageText(HTMLParser):
    skipped = {"script", "style", "noscript", "svg", "footer", "nav", "template"}
    blocks = {"article", "blockquote", "br", "div", "h1", "h2", "h3", "h4", "li", "p", "section", "td", "th", "tr"}

    def __init__(self):
        super().__init__()
        self.ignore = []
        self.parts = []
        self.main_parts = []
        self.main_tag = None
        self.main_depth = 0
        self.links = []
        self.anchor = None

    def append_text(self, value):
        self.parts.append(value)
        if self.main_depth:
            self.main_parts.append(value)

    def handle_starttag(self, tag, attrs):
        if tag in self.skipped:
            self.ignore.append(tag)
        if not self.ignore:
            if self.main_tag == tag:
                self.main_depth += 1
            elif not self.main_depth and (tag == "main" or dict(attrs).get("role") == "main"):
                self.main_tag, self.main_depth = tag, 1
        if tag == "a" and not self.ignore and len(self.links) < 300:
            href = dict(attrs).get("href")
            if href:
                self.anchor = (href, [])
        if not self.ignore and tag in self.blocks:
            self.append_text("\n")

    def handle_endtag(self, tag):
        if tag == "a" and self.anchor:
            href, words = self.anchor
            self.links.append((href, "".join(words)))
            self.anchor = None
        if self.ignore:
            if self.ignore[-1] == tag:
                self.ignore.pop()
        else:
            if tag in self.blocks:
                self.append_text("\n")
            if tag == self.main_tag:
                self.main_depth -= 1
                if not self.main_depth:
                    self.main_tag = None

    def handle_data(self, data):
        if not self.ignore:
            self.append_text(data)
            if self.anchor:
                self.anchor[1].append(data)


def official_opener(domain):
    redirect = UniversityRedirect(domain)
    if os.name == "nt":
        try:
            import truststore
        except ImportError:
            pass
        else:
            return build_opener(redirect, HTTPSHandler(context=truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)))
    return build_opener(redirect)


def evidence_excerpt(text):
    """Keep a contiguous head plus labeled windows, with explicit gaps instead of fake adjacency."""
    if len(text) <= 32000:
        return text
    pattern = re.compile(r"deadlines?|closing date|apply by|referee reports?|recommendation|letters? of reference|截止日期|申[请請]截止|推[荐薦]信",re.I)
    windows = []
    for hit in pattern.finditer(text, 22000):
        start, end = max(22000,hit.start()-420),min(len(text),hit.end()+650)
        if windows and start<=windows[-1][1]:
            windows[-1][1] = end
        else:
            windows.append([start,end])
        if sum(b-a for a,b in windows)>9600:
            break
    if not windows:
        return text[:32000]
    return "\n[…]\n".join([text[:22000],*(text[a:b] for a,b in windows)])[:32000]


def read_page(url, domain):
    if not official_url(url, domain):
        raise ValueError("链接超出目标学校域名")
    opener = official_opener(domain)
    request = Request(url, headers={"User-Agent": "MSCompass/1.0 (academic admissions research)", "Accept": "text/html,text/plain"})
    with opener.open(request, timeout=10) as response:
        content_type = response.headers.get_content_type()
        if content_type not in {"text/html", "text/plain", "application/xhtml+xml"}:
            raise ValueError("页面不是 HTML 或文本")
        try:
            text = response.read(1_200_000).decode(response.headers.get_content_charset() or "utf-8", errors="replace")
        except LookupError:
            text = ""
        links = {}
        final_url = response.geturl()
        if content_type != "text/plain":
            parser = PageText()
            parser.feed(text)
            main = "".join(parser.main_parts)
            text = main if len(main.strip()) >= 500 else "".join(parser.parts)
            for href, label in parser.links:
                try:
                    candidate = urldefrag(urljoin(final_url, href))[0]
                except ValueError:
                    continue
                if candidate != final_url and official_url(candidate, domain):
                    links.setdefault(candidate, " ".join(label.split())[:180])
        lines = [re.sub(r"\s+", " ", line).strip() for line in text.splitlines()]
        clean = "\n".join(line for line in lines if line)
        if not clean:
            raise ValueError("页面没有可读正文")
        if len(clean) < 1000 and "request unsuccessful. incapsula incident id:" in clean.casefold():
            raise ValueError("官网返回访问拦截页")
        return {"url": final_url, "text": evidence_excerpt(clean), "truncated": len(clean) > 32000, "links": links}
