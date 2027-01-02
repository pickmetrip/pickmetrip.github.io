#!/usr/bin/env python3
"""인포크 공개 페이지의 새 링크를 links.json에 추가한다.

- 인포크 공개 페이지(https://link.inpock.co.kr/pickmetrip)의 __NEXT_DATA__ JSON에서
  링크 블록(번호·제목·URL·썸네일·블록 id)을 읽는다.
- links.json에 이미 있는 링크(id 또는 URL 기준)는 건드리지 않는다.
  카테고리·수동 수정이 그대로 보존된다.
- 인포크에서 지운 링크도 홈페이지에서 지우지 않는다(삭제 없음).
- 새 링크는 카테고리 없이 추가된다. 관리자 페이지에서 분류를 골라야
  카테고리 목록에 나오고, 그 전에도 번호·이름 검색으로는 나온다.
- 새 링크가 없으면 links.json을 수정하지 않는다.

사용법:
  python3 scripts/inpock-sync.py [--links links.json] [--dry-run]
                                 [--url https://link.inpock.co.kr/pickmetrip]
                                 [--html-file 저장한페이지.html]
표준 라이브러리만 사용한다. 비밀 정보는 필요 없다.
"""

import argparse
import json
import re
import sys
import urllib.request

DEFAULT_URL = "https://link.inpock.co.kr/pickmetrip"

ID_KEYS = ("id", "block_id", "blockId", "link_id", "linkId")
TITLE_KEYS = ("title", "name", "text", "label")
URL_KEYS = ("url", "link", "href", "link_url", "linkUrl", "target_url", "targetUrl")
IMG_KEYS = (
    "thumbnail", "thumbnail_url", "thumbnailUrl", "image", "image_url",
    "imageUrl", "img", "src", "photo", "photo_url", "photoUrl",
)


def fetch_html(url):
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (compatible; pickmetrip-inpock-sync/1.0; "
                "+https://pickmetrip.github.io/)"
            ),
            "Accept-Language": "ko-KR,ko;q=0.9",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        charset = resp.headers.get_content_charset() or "utf-8"
        return resp.read().decode(charset, errors="replace")


def extract_next_data(html):
    m = re.search(
        r'<script[^>]*id="__NEXT_DATA__"[^>]*>(.*?)</script>',
        html,
        re.DOTALL,
    )
    if not m:
        raise ValueError("__NEXT_DATA__를 찾지 못했어요. 인포크 페이지 구조가 바뀐 것 같아요.")
    return json.loads(m.group(1))


def first_value(obj, keys):
    for k in keys:
        v = obj.get(k)
        if v is not None and v != "":
            return v
    return None


def as_int_id(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, int):
        return v
    if isinstance(v, str) and v.strip().isdigit():
        return int(v.strip())
    return None


def img_url(v):
    if isinstance(v, str) and v.startswith("http"):
        return v
    if isinstance(v, dict):
        for k in ("url", "src", "href"):
            u = v.get(k)
            if isinstance(u, str) and u.startswith("http"):
                return u
    return None


def parse_number(title):
    """제목 앞의 번호(예: '110.', '001.')를 뽑는다. 없으면 None."""
    m = re.match(r"\s*0*(\d{1,4})\s*[.\-)]", title or "")
    return int(m.group(1)) if m else None


def collect_candidates(node, out, seen_ids):
    """JSON을 재귀 탐색해 링크 블록처럼 생긴 dict를 모은다."""
