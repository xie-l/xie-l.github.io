"""Render the public homepage and a self-contained email from the same snapshot."""
import json
import re
import sys
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html import escape
from pathlib import Path
from urllib.parse import urlsplit

CST = timezone(timedelta(hours=8))
HOME = "https://xie-l.github.io/"


def headlines(feeds, today):
    seen = set()
    for key, label in [('hydrogen', '氢能'), ('energy_cn', '国内能源'), ('energy_intl', '国际能源')]:
        choices = []
        for row in feeds.get(key, {}).get('items', []):
            try:
                url = row['link'].strip()
                title = (row.get('title_cn') or row['title']).strip()
                stamp = row['pubDate']
                published = (date.fromisoformat(stamp) if len(stamp) == 10 else
                             parsedate_to_datetime(stamp).astimezone(CST).date())
                host = urlsplit(url).hostname
                if (host and url.startswith('https://') and title and
                        not seen.intersection([url, title]) and
                        0 <= (today - published).days <= 7):
                    choices.append((published, title, url, host))
            except (ValueError, TypeError, KeyError, AttributeError, OverflowError):
                continue
        if choices:
            published, title, url, host = max(choices)
            seen.update([title, url])
            yield (f'<p style="margin:14px 0"><small style="color:#526779">'
                   f'{label} · {published} · {escape(host)}</small><br>'
                   f'<a href="{escape(url)}">{escape(title)}</a></p>')


def build(out, today):
    source = (out / 'growth/daily-open.js').read_text(encoding='utf8')
    lessons, _ = json.JSONDecoder().raw_decode(source.split('const data=', 1)[1])
    item = lessons[(today - date(2026, 11, 30)).days % len(lessons)]
    x = {k: escape(v) for k, v in item.items() if isinstance(v, str)}
    assert x['url'].startswith('https://') and x['principle'] and x['title']
    lesson = f"""<section class="fallback" id="daily-lesson-slot">
<small>每日一课 · {today} · {x['topic']}</small>
<h2>{x['title']}</h2>
<p style="padding:12px 16px;border-left:4px solid #17766b;background:#edf7f5;color:#143e3c"><strong>{x['principle']}</strong></p>
<h3>如何理解</h3><p>{x['example']}</p>
<h3>适用边界</h3><p>{x['boundary']}</p>
<h3>动手练习</h3><p>{x['practice']}</p>
<h3>{x['question']}</h3><p>{x['answer']}</p>
<p><a href="{x['url']}">{x['source']}</a></p>
</section>"""
    feeds = json.loads((out / 'data/news.json').read_text(encoding='utf8'))
    links = ''.join(headlines(feeds, today))
    news = ('<section id="brief-news" class="more"><h2>行业速览</h2>' + links +
            '</section>') if links else ''
    body = lesson + '\n' + news
    page = out / 'index.html'
    html = page.read_text(encoding='utf8')
    html, count = re.subn(r'<!-- brief:start -->.*?<!-- brief:end -->',
                          lambda _: '<!-- brief:start -->' + body + '<!-- brief:end -->',
                          html, flags=re.S)
    if count != 1:
        raise ValueError('Missing or duplicate homepage brief')
    page.write_text(html, encoding='utf8')
    mail = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>个人主页晨报｜{today} · {x['title']}</title></head>
<body style="margin:0;background:#f3f6f8">
<main style="max-width:620px;margin:auto;background:white;padding:24px;color:#183347;font:16px/1.7 system-ui,sans-serif;overflow-wrap:anywhere">
<p style="margin:0 0 16px;color:#146a65;font-weight:bold;border-bottom:2px solid #146a65;padding-bottom:10px">求索　/　个人主页晨报</p>
{body}
<p style="border-top:1px solid #dde6eb;padding-top:16px"><a href="{HOME}">打开主页</a>　<a href="{HOME}growth/#curated">专业知识库</a></p>
<small>课程按北京时间轮换，资讯日期取自订阅源。</small>
</main></body></html>"""
    (out / 'morning.html').write_text(mail, encoding='utf8')


if __name__ == '__main__':
    build(Path(sys.argv[1]), datetime.now(CST).date())
