"""Deterministic extraction: no summarization and no execution of article commands."""
from __future__ import annotations
from dataclasses import asdict, dataclass, field
import hashlib
import ipaddress
import logging
import socket
from urllib.parse import urljoin, urlsplit
import requests
from bs4 import BeautifulSoup, NavigableString, Tag
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

LOG = logging.getLogger(__name__)
MAX_HTML_BYTES = 10 * 1024 * 1024

@dataclass
class Slide:
    section_title: str
    bullet_points: list[str] = field(default_factory=list)
    code_block: str | None = None
    narration_text: str = ""
    source_id: int = -1
    source_text: str = ""
    kind: str = "text"

@dataclass
class Article:
    title: str
    source_url: str
    slides: list[Slide]
    extraction_selector: str
    warnings: list[str] = field(default_factory=list)
    def to_dict(self):
        return asdict(self)

def validate_public_url(url):
    """Basic CLI guard, NOT DNS-pinned SSRF protection for a public service."""
    parsed = urlsplit(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("URL must use http:// or https:// and have a hostname")
    if parsed.username or parsed.password:
        raise ValueError("Credentials in URLs are not supported")
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    addresses = socket.getaddrinfo(parsed.hostname, port, type=socket.SOCK_STREAM)
    if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses):
        raise ValueError("Refusing a non-public destination; use --html for local input")

def fetch_html(url):
    session = requests.Session()
    retry = Retry(total=3, backoff_factor=1, status_forcelist=(429,500,502,503,504),
                  allowed_methods=frozenset(("GET",)), respect_retry_after_header=False)
    session.mount("https://", HTTPAdapter(max_retries=retry))
    session.mount("http://", HTTPAdapter(max_retries=retry))
    session.headers["User-Agent"] = "blog2video/1.0 (article-to-tutorial CLI)"
    try:
        for _ in range(6):
            validate_public_url(url)
            with session.get(url, timeout=(10,45), stream=True, allow_redirects=False) as r:
                if r.status_code in (301,302,303,307,308):
                    location = r.headers.get("Location")
                    if not location:
                        raise ValueError("Redirect has no Location header")
                    url = urljoin(url, location)
                    continue
                r.raise_for_status()
                if "html" not in r.headers.get("Content-Type", "").lower():
                    raise ValueError("Expected an HTML response")
                data = bytearray()
                for chunk in r.iter_content(65536):
                    data.extend(chunk)
                    if len(data) > MAX_HTML_BYTES:
                        raise ValueError("HTML exceeds 10 MiB; refusing to truncate it")
                return bytes(data), url
        raise ValueError("Too many redirects")
    finally:
        session.close()

def spoken_code(text):
    # Preserve raw source elsewhere; make common operators audible.
    names = {"|":" pipe ", "&":" ampersand ", ">":" greater than ",
             "<":" less than ", "$":" dollar ", "\\":" backslash ",
             "#":" hash ", "=":" equals ", "{":" open brace ", "}":" close brace ",
             "[":" open bracket ", "]":" close bracket "}
    names[chr(96)] = " backtick "
    return "Command or configuration, read literally. " + "".join(names.get(c,c) for c in text)

def _prose(node):
    for br in node.find_all("br"):
        br.replace_with("\n")
    return node.get_text("",strip=False).strip()

def parse_html(html, source_url="local HTML", selector=None):
    soup = BeautifulSoup(html,"html.parser")
    root, selected = None, ""
    if selector:
        root, selected = soup.select_one(selector), selector
        if root is None:
            raise ValueError(f"Article selector not found: {selector}")
    else:
        for candidate in ("article .entry-content", ".entry-content", "article", "main"):
            root = soup.select_one(candidate)
            if root is not None:
                selected = candidate
                break
    if root is None:
        raise ValueError("No article/main content found; supply --selector or --html")
    title_node = soup.select_one("article h1") or soup.find("h1") or soup.find("title")
    title = title_node.get_text(" ",strip=True) if title_node else "Technical tutorial"
    warnings = ["Only selected server-rendered article content is captured. Review article.json against the source; JavaScript content, images, video and mathematical notation may require manual treatment."]
    for junk in root.select("script,style,nav,aside,footer,button,form,.sharedaddy,.share-buttons,.social-share,.post-navigation,.related-posts,.entry-meta"):
        junk.decompose()
    original_code = [pre.get_text("",strip=False) for pre in root.find_all("pre")]
    slides, section = [], "Introduction"
    def add(text,kind="text"):
        if not text and kind != "code":
            return
        narration = spoken_code(text) if kind == "code" else text
        if kind == "code" and not text.strip():
            narration = "This code block is empty."
            warnings.append("Empty code block retained in the extraction audit")
        slides.append(Slide(section, [] if kind=="code" else [text],
                            text if kind=="code" else None,narration,len(slides),text,kind))
    def walk(node):
        nonlocal section
        for child in list(node.children):
            if isinstance(child,NavigableString):
                if str(child).strip(): add(str(child).strip())
                continue
            if not isinstance(child,Tag): continue
            name = child.name
            if name in ("h1","h2","h3","h4","h5","h6"):
                heading = _prose(child)
                if name=="h1" and heading==title: continue
                section = heading or section
                add(heading,"heading")
            elif name in ("pre","code"):
                # Never strip, expand tabs or normalize source code here.
                add(child.get_text("",strip=False),"code")
            elif name in ("p","figcaption","dt","dd"):
                add(_prose(child))
            elif name in ("ul","ol"):
                start = int(child.get("start",1)) if str(child.get("start","1")).isdigit() else 1
                for i,li in enumerate(child.find_all("li",recursive=False),start):
                    label = f"{i}. " if name=="ol" else "• "
                    direct = BeautifulSoup(str(li),"html.parser").find("li")
                    for nested in direct.find_all(["ul","ol","pre"]): nested.decompose()
                    text = _prose(direct)
                    if text: add(label+text,"list")
                    for nested in li.find_all(["ul","ol","pre"],recursive=False):
                        if nested.name=="pre": add(nested.get_text("",strip=False),"code")
                        else:
                            wrapper = soup.new_tag("div")
                            wrapper.append(BeautifulSoup(str(nested),"html.parser"))
                            walk(wrapper)
            elif name=="table":
                for row in child.find_all("tr"):
                    add(" | ".join(_prose(c) for c in row.find_all(["th","td"],recursive=False)),"table")
            elif name=="img":
                alt = child.get("alt","").strip()
                if alt: add("Illustration description: "+alt,"image-alt")
                warnings.append("Original image pixels are not included; only nonempty alt text is narrated")
            elif name in ("iframe","video","audio","canvas","svg","math"):
                warnings.append(f"Embedded {name} requires manual review; not silently described as captured")
            else: walk(child)
    add(title,"heading")
    walk(root)
    extracted_code = [s.code_block for s in slides if s.code_block is not None]
    if original_code and extracted_code != original_code:
        raise ValueError("Nested code extraction mismatch; refusing partial code")
    if len(slides)<2:
        raise ValueError("Article selection contains no readable content")
    LOG.info("Extracted %d blocks with %s",len(slides),selected)
    return Article(title,source_url,slides,selected,list(dict.fromkeys(warnings)))

def verify_preservation(article,rendered):
    result = {"passed":True,"blocks":[],"scope":"selected extracted blocks, not the entire website"}
    if [s.source_id for s in rendered] != sorted(s.source_id for s in rendered):
        raise ValueError("Source order changed during pagination")
    valid_ids = set(range(len(article.slides)))
    if any(s.source_id not in valid_ids for s in rendered):
        raise ValueError("Unexpected source ID in rendered slides")
    for original in article.slides:
        fragments = [s for s in rendered if s.source_id==original.source_id]
        reconstructed = "".join(s.source_text for s in fragments)
        if not fragments or reconstructed != original.source_text:
            raise ValueError(f"Content preservation failed for block {original.source_id}")
        result["blocks"].append({"source_id":original.source_id,"kind":original.kind,
            "characters":len(reconstructed),"parts":len(fragments),
            "sha256":hashlib.sha256(reconstructed.encode("utf-8")).hexdigest()})
    return result
