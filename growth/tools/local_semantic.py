#!/usr/bin/env python3
"""Local-only semantic search over an explicitly supplied JSONL snapshot.
No external services, no note writeback, no cloud sync. Python 3.10+.
Input each line: {"id":"stable-id","title":"...","text":"...","source":"optional local locator"}
"""
import argparse, hashlib, json, math, os, sqlite3, sys
from pathlib import Path
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler
from urllib.error import URLError

ENDPOINT = "http://127.0.0.1:11434/api/embed"

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

OPENER = build_opener(ProxyHandler({}), NoRedirect())

def embed(text, model):
    req = Request(ENDPOINT, data=json.dumps({"model": model, "input": text, "truncate": False}).encode(), headers={"Content-Type":"application/json"})
    with OPENER.open(req, timeout=180) as r:
        vector = json.load(r)["embeddings"][0]
    norm = math.sqrt(sum(x*x for x in vector))
    if not norm or not math.isfinite(norm):
        raise ValueError("invalid embedding")
    return [x/norm for x in vector]

def database(path):
    path = Path(path).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE IF NOT EXISTS chunks (id TEXT, part INTEGER, title TEXT, source TEXT, body TEXT, digest TEXT, model TEXT, vector TEXT, PRIMARY KEY(id,part,model))")
    return db

def pieces(text, size=1000, overlap=150):
    for start in range(0,len(text),size-overlap):
        yield text[start:start+size]
        if start+size>=len(text):
            break

def index(args):
    db = database(args.db)
    count = skipped = failed = 0
    with Path(args.input).expanduser().open(encoding="utf-8") as f:
        for line_no, line in enumerate(f, 1):
            if not line.strip():
                continue
            try:
                note=json.loads(line)
                nid=note["id"]; title=note["title"]; body=note["text"]; source=note.get("source","")
                if not all(isinstance(v,str) for v in (nid,title,body,source)) or not nid.strip() or not body.strip():
                    raise ValueError("invalid note fields")
                parts=list(pieces(body))
                existing={row[0]:row[1] for row in db.execute("SELECT part,digest FROM chunks WHERE id=? AND model=?",(nid,args.model))}
                with db:
                    for i,part in enumerate(parts):
                        digest=hashlib.sha256(json.dumps([title,source,part],ensure_ascii=False).encode()).hexdigest()
                        if existing.get(i)==digest:
                            skipped+=1
                            continue
                        vector=embed(title+"\n"+part,args.model)
                        db.execute("INSERT OR REPLACE INTO chunks VALUES(?,?,?,?,?,?,?,?)",(nid,i,title,source,part,digest,args.model,json.dumps(vector)))
                        count+=1
                    db.execute("DELETE FROM chunks WHERE id=? AND model=? AND part>=?",(nid,args.model,len(parts)))
            except (URLError,TimeoutError) as e:
                print("Local Ollama unavailable; stopped without uploading data.",file=sys.stderr)
                return 2
            except (ValueError,KeyError,TypeError,IndexError) as e:
                failed+=1
                print(f"Skipped input line {line_no}: invalid content or embedding",file=sys.stderr)
    print(f"New/updated chunks: {count}; unchanged chunks: {skipped}; invalid records: {failed}")
    print("Incremental index: deleted source notes are not automatically removed. Use a fresh DB to rebuild a complete snapshot.")
    return 1 if failed else 0

def search(args):
    db=database(args.db)
    v=embed(args.query,args.model)
    scored=[]
    for nid,part,title,source,body,raw in db.execute("SELECT id,part,title,source,body,vector FROM chunks WHERE model=?",(args.model,)):
        x=json.loads(raw)
        if len(x)!=len(v): continue
        score=sum(a*b for a,b in zip(v,x))
        scored.append((score,nid,part,title,source,body))
    seen=set(); results=[]
    for score,nid,part,title,source,body in sorted(scored,reverse=True):
        if nid in seen: continue
        seen.add(nid)
        results.append({"id":nid,"title":title,"source":source,"part":part,"similarity":round(score,4),"excerpt":body[:400]})
        if len(results)>=args.top: break
    print(json.dumps(results,ensure_ascii=False,indent=2))
    if not results:
        print("No indexed notes for this embedding model.",file=sys.stderr)
    return 0

def main():
    os.umask(0o077)
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",default=str(Path.home()/".local/share/private-brain/index.sqlite3"))
    p.add_argument("--model",default="qwen3-embedding:0.6b")
    sub=p.add_subparsers(dest="cmd",required=True)
    i=sub.add_parser("index");i.add_argument("input")
    s=sub.add_parser("search");s.add_argument("query");s.add_argument("--top",type=int,default=5)
    args=p.parse_args()
    if args.cmd=="search" and not 1<=args.top<=30:
        p.error("--top must be 1..30")
    try:
        return index(args) if args.cmd=="index" else search(args)
    except (URLError,TimeoutError) as e:
        print("Local Ollama unavailable. Start it and confirm the embedding model is installed.",file=sys.stderr)
        return 2

if __name__=="__main__":
    raise SystemExit(main())
