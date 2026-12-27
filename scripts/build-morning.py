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


def library(out, lessons):
    cards = []
    topics = sorted({x['topic'] for x in lessons})
    options = ''.join(f'<option>{escape(t)}</option>' for t in topics)
    seen = set()
    for i, item in enumerate(lessons, 1):
        key = item['id']
        if key in seen or not re.fullmatch('[a-z0-9-]+', key) or not item['url'].startswith('https://'):
            raise ValueError('Invalid course ID or URL')
        seen.add(key)
        x = {k: escape(v) for k, v in item.items() if isinstance(v, str)}
        cards.append(f"""<details class="course" id="{key}" data-topic="{x['topic']}">
<summary><small>{i:02}　{x['topic']}</small><strong>{x['title']}</strong></summary>
<div class="body"><p class="core">{x['principle']}</p>
<h3>如何理解</h3><p>{x['example']}</p><h3>适用边界</h3><p>{x['boundary']}</p>
<h3>自己试一试</h3><p>{x['practice']}</p><p>{x['question']}</p>
<details class="answer"><summary>查看答案</summary><p>{x['answer']}</p></details>
<p><a href="{x['url']}">{x['source']}</a></p>
<a href="#{key}">本课固定链接</a>　<a href="#top">返回目录</a></div></details>""")
    page = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>求索 · 工程与科研课程目录</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;background:#f5f7f5;color:#183337;font:16px/1.7 system-ui,sans-serif}}
main{{max-width:800px;margin:auto;padding:28px 18px 72px}}a,small{{color:#116958}}a{{text-underline-offset:4px}}
h1{{font-size:clamp(26px,5vw,36px);margin:22px 0 4px}}h3{{font-size:16px;margin:18px 0 0}}p{{margin:4px 0 14px}}
form:not([hidden]){{display:flex;flex-wrap:wrap;gap:8px;margin:24px 0 10px}}input,select,button{{font:inherit;padding:9px 12px;background:white;border:1px solid #aebfba;border-radius:8px;color:inherit}}
input{{flex:1 1 230px;min-width:0}}select{{flex:1 1 130px}}button{{cursor:pointer}}#count{{color:#516760;font-size:14px}}
.course{{border:1px solid #d5e1dc;background:white;border-radius:12px;margin:10px 0;scroll-margin-top:12px}}
.course:target{{border-color:#17766b}}summary{{cursor:pointer}}.course>summary{{padding:15px 20px;list-style:none}}
.course>summary::-webkit-details-marker{{display:none}}.course>summary:before{{content:'＋';float:right;color:#17766b;font-size:21px}}
.course[open]>summary:before{{content:'−'}}strong{{display:block;font-size:18px}}.body{{padding:0 20px 18px;overflow-wrap:anywhere}}
.core,.answer{{padding:12px 16px;background:#edf7f4;border-radius:6px}}.answer{{margin-bottom:18px}}.answer p{{margin:8px 0 0}}
</style></head><body><main id="top"><a href="/">求索 · 返回今日晨读</a>
<h1>工程与科研课程目录</h1><p>{len(lessons)} 节课 · {len(topics)} 个主题　展开课程，先做练习再看答案。</p>
<form hidden role="search"><input type="search" aria-label="搜索课程" placeholder="搜索标题、原理或算例">
<select aria-label="按主题筛选"><option value="">全部主题</option>{options}</select><button type="reset">清空</button></form>
<p id="count" role="status"></p>
{''.join(cards)}</main>""" + """
<script>
const form=document.querySelector('form'), [query,topic]=form.elements;
const courses=Array.from(document.querySelectorAll('.course'));
function filter(){
  const term=query.value.trim().toLowerCase();
  let n=0;
  for(const c of courses){
    c.hidden=!!((topic.value && topic.value!==c.dataset.topic)||!c.textContent.toLowerCase().includes(term));
    if(!c.hidden)n++;
  }
  document.getElementById('count').textContent=n?'显示 '+n+' 节课':'没有匹配的课程，试试清空筛选。';
}
function jump(){
  const c=courses.find(el=>'#'+el.id===location.hash);
  if(!c)return;
  query.value=topic.value='';filter();c.open=true;c.scrollIntoView();
}
form.hidden=false;form.oninput=filter;form.onsubmit=e=>e.preventDefault();
form.onreset=()=>setTimeout(filter,0);window.addEventListener('hashchange',jump);
filter();jump();
</script></body></html>"""
    (out / 'growth/lessons.html').write_text(page, encoding='utf8')


def build(out, today):
    source = (out / 'growth/daily-open.js').read_text(encoding='utf8')
    lessons, _ = json.JSONDecoder().raw_decode(source.split('const data=', 1)[1])
    library(out, lessons)
    item = lessons[(today - date(2026, 11, 30)).days % len(lessons)]
    x = {k: escape(v) for k, v in item.items() if isinstance(v, str)}
    assert x['url'].startswith('https://') and x['principle'] and x['title']
    lesson = f"""<section class="fallback" id="daily-lesson-slot" data-lesson="{x['id']}">
<small>每日一课 · {today} · {x['topic']}</small>
<h2>{x['title']}</h2>
<p style="padding:12px 16px;border-left:4px solid #17766b;background:#edf7f5;color:#143e3c"><strong>{x['principle']}</strong></p>
<h3>如何理解</h3><p>{x['example']}</p>
<h3>适用边界</h3><p>{x['boundary']}</p>
<h3>动手练习</h3><p>{x['practice']}</p>
<h3>{x['question']}</h3><p>{x['answer']}</p>
<p><a href="{x['url']}">{x['source']}</a></p>
<p><a href="{HOME}growth/lessons.html#{x['id']}">复习本课</a>　<a href="{HOME}growth/lessons.html">全部课程</a></p>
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
