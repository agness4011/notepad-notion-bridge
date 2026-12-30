"""Pure local logic; no network requests until the Notion client is called."""
import re
import json
import hashlib
import unicodedata
import datetime as dt
import urllib.request
import urllib.error
import uuid
from pathlib import Path

VERSION = "2026-12-01"
DEFAULT_DB = ""
CATEGORIES = {
    "프로젝트": ("project", "projects", "프로젝트", "개발 프로젝트"),
    "학업": ("university", "학업", "학교", "대학", "수업", "공부"),
    "커리어": ("career", "커리어", "취업", "진로", "인턴", "포트폴리오"),
    "지식": ("knowledge", "resources", "지식", "학습", "기술", "개발", "기술 자료"),
    "아이디어": ("ideas", "idea", "아이디어", "기획"),
    "재정": ("finance", "재정", "금융", "지출", "구독"),
    "일상": ("daily", "일상", "일정", "개인", "할 일", "생활"),
    "보관": ("archive", "보관", "아카이브", "완료"),
    "미분류": ("inbox", "수집", "미분류", "기타"),
}
RULES = {
    "프로젝트": ["프로젝트","jira","티켓","스프린트","배포","pr 리뷰","project","sprint","ticket","deployment","code review","pull request","release"],
    "학업": ["대학교","강의","과제","시험","학점","수강","교수님","기말","중간고사","레포트","운영체제","자료구조","university","lecture","assignment","exam","semester","coursework"],
    "커리어": ["인턴","채용","면접","이력서","자소서","자기소개서","포트폴리오","지원서","커피챗","취준","intern","hiring","interview","resume","portfolio","job application"],
    "지식": ["aws","cloudfront","vpc","서브넷","react","typescript","javascript","next.js","sentry","lighthouse","알고리즘","기술 블로그","til","공부","학습","knowledge","tutorial","documentation","algorithm","learning"],
    "아이디어": ["아이디어","서비스 구상","기획안","신규 기능","만들고 싶","해보고 싶","브레인스토밍","mvp","idea","brainstorm","concept","new feature"],
    "재정": ["장학금","지출","예산","구독료","결제","등록금","월세","비용","가계부","finance","budget","expense","payment","subscription","invoice","rent"],
    "일상": ["약속","병원","오늘","내일","일정","장보기","할 일","할일","todo","회고","운동","daily","appointment","grocery","today","tomorrow","schedule","workout","errand"],
    "보관": ["기록 보관","아카이브","종료된","보관용","archive","archived","completed project"],
}
PROJECTS = {}

def load_custom_rules(path):
    """Append validated local-only keyword/project aliases from an optional JSON file."""
    try:
        data=json.loads(Path(path).read_text(encoding="utf-8"))
        if not isinstance(data,dict): return
    except (OSError,ValueError): return
    def words(v):
        return [unicodedata.normalize("NFKC",w).casefold().strip() for w in v if isinstance(w,str) and w.strip()] if isinstance(v,list) else []
    categories=data.get("categories",{})
    if isinstance(categories,dict):
        for k,v in categories.items():
            for key,aliases in CATEGORIES.items():
                if k==key or k.casefold() in aliases:
                    RULES.setdefault(key,[]).extend(words(v))
                    break
    projects=data.get("projects",{})
    if isinstance(projects,dict):
        for name,v in projects.items():
            if name.strip() and words(v): PROJECTS[name.strip()]=words(v)

load_custom_rules(Path(__file__).resolve().parent/"rules.local.json")
SECRET_RULES = {
    "인증키/토큰": r"(?i)\b(?:AKIA|ASIA)[A-Z0-9]{16}\b|\b(?:gh[pousr]_[a-z0-9_]{15,}|github_pat_[a-z0-9_]{15,}|(?:sk|ntn|secret)_[a-z0-9_-]{12,}|sk-[a-z0-9_-]{12,}|xox[baprs]-[a-z0-9-]{12,})\b|-----BEGIN [A-Z ]*PRIVATE KEY-----|\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b",
    "비밀번호/계정 정보": r"(?im)(?:비밀번호|패스워드|password|passwd|pw|api[ _-]?key|access[ _-]?token|refresh[ _-]?token|client[ _-]?secret|secret[ _-]?key|복구[ _-]?코드|인증번호|otp|주민등록번호|계좌번호|카드번호)\s*(?:[:=：]|은\s|는\s)\s*\S",
    "주민등록번호 형태": r"(?<!\d)\d{6}[ -]?[1-8]\d{6}(?!\d)",
    "카드번호 형태": r"(?<!\d)(?:\d{4}[- ]){3}\d{4}(?!\d)",
    "개인 연락처": r"(?<!\d)01[016789][- ]?\d{3,4}[- ]?\d{4}(?!\d)",
    "주소/계좌 정보": r"(?im)(?:주소|거주지|계좌|신분증|여권번호|운전면허번호)\s*[:=：]\s*\S",
    "이메일 주소": r"(?i)\b[A-Z0-9._%+\-]+@[A-Z0-9.\-]+\.[A-Z]{2,}\b",
}
def sensitive(text):
    return [name for name, pattern in SECRET_RULES.items() if re.search(pattern, text)]
def canon(v):
    v = unicodedata.normalize("NFKC", v).casefold()
    v = re.sub(r"^\s*\d+[.\s_-]+", "", v)
    return re.sub(r"[^\w가-힣]", "", v)
def note_id(v):
    return hashlib.sha256(unicodedata.normalize("NFC", v).replace("\r\n","\n").strip().encode()).hexdigest()
def classify(text):
    low = unicodedata.normalize("NFKC",text).casefold()
    scores = {k:sum(2 if len(w)>=5 else 1 for w in terms if w in low) for k,terms in RULES.items()}
    projects = [name for name,terms in PROJECTS.items() if any(w in low for w in terms)]
    if projects and max(scores.values(),default=0) <= scores["프로젝트"]+2:
        category = "프로젝트"
    else:
        best=max(scores.values(),default=0)
        leaders=[k for k,s in scores.items() if s==best and s>0]
        category=leaders[0] if len(leaders)==1 else "미분류"
    first=next((re.sub(r"^[\s#*\->•]+","",line).strip() for line in text.splitlines() if line.strip()),"새 메모")
    title=(first[:80] or "새 메모")
    return title,category,projects
def matching_category(category, options):
    vals = CATEGORIES.get(category,(category,))
    cset = {canon(x) for x in vals}
    for v in options:
        if canon(v) in cset:
            return v
    return None
def validate_id(link):
    ids=re.findall(r"(?i)(?<![0-9a-f])(?:[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}|[0-9a-f]{32})(?![0-9a-f])",link.split("?")[0])
    if not ids: raise ValueError("올바른 Notion 데이터베이스 링크 또는 ID를 입력하세요.")
    return str(uuid.UUID(ids[-1]))
class NotionError(Exception): pass
class Notion:
    def __init__(self, token): self.token=token
    def request(self, path, payload=None):
        req=urllib.request.Request("https://api.notion.com/v1/"+path,method="POST" if payload is not None else "GET",
            data=json.dumps(payload,ensure_ascii=False).encode("utf-8") if payload is not None else None,
            headers={"Authorization":"Bearer "+self.token,"Notion-Version":VERSION,"Content-Type":"application/json"})
        try:
            with urllib.request.urlopen(req,timeout=20) as res: return json.load(res)
        except urllib.error.HTTPError as e:
            messages={400:"데이터 형식이 맞지 않습니다.",401:"토큰이 유효하지 않습니다.",403:"해당 데이터베이스에 쓰기 권한이 없습니다.",404:"데이터베이스를 찾지 못했거나 연결에 공유되지 않았습니다.",429:"잠시 후 다시 시도하세요."}
            raise NotionError(f"Notion HTTP {e.code}: "+messages.get(e.code,"요청 결과를 Inbox에서 확인한 후 재시도하세요.")) from None
        except (OSError,ValueError) as e:
            raise NotionError("연결에 실패했거나 응답을 확인할 수 없습니다. 이미 등록됐을 수 있으니 Inbox 확인 후 재시도하세요.") from None
    def schema(self, link):
        i=validate_id(link)
        try:
            db=self.request("databases/"+i)
        except NotionError as e:
            if "404" not in str(e): raise
            ds=self.request("data_sources/"+i)
            if not ds.get("properties"): raise NotionError("데이터 소스 속성을 확인할 수 없습니다.")
            return ds
        sources=db.get("data_sources",[])
        if len(sources)!=1: raise NotionError("데이터 소스가 여러 개이거나 없습니다. 원하는 data_source ID를 입력하세요.")
        ds=self.request("data_sources/"+validate_id(sources[0]["id"]))
        if not ds.get("properties"): raise NotionError("데이터 소스 속성을 확인할 수 없습니다.")
        return ds
def find_prop(schema, names, types):
    props=schema.get("properties",{})
    for name in names:
        for k,p in props.items():
            if canon(k)==canon(name) and p.get("type") in types: return k,p
    return None,None
def options(p):
    if not p: return []
    return [o["name"] for o in p.get(p["type"],{}).get("options",[]) if o.get("name")]
def category_prop(schema):
    return find_prop(schema,["분류","카테고리","category","categories","영역","area","type","유형","구분"],["select","multi_select","status","rich_text"])
def rt(v):
    return [{"type":"text","text":{"content":v[i:i+900]}} for i in range(0,len(v),900)] or []
def block(v): return {"object":"block","type":"paragraph","paragraph":{"rich_text":rt(v)}}
def build_payload(schema,title,category,projects,body,explicit_category=None):
    if not body.strip() or not title.strip(): raise ValueError("제목과 내용을 입력하세요.")
    if len(body)>70000: raise ValueError("메모가 너무 깁니다. 70,000자 이하로 나누어 등록하세요.")
    bad=sensitive(title+"\n"+body)
    if bad: raise ValueError("민감정보 의심: "+", ".join(bad)+". 해당 내용을 제거한 뒤 다시 등록하세요.")
    props=schema.get("properties",{})
    titles=[k for k,v in props.items() if v.get("type")=="title"]
    if len(titles)!=1: raise ValueError("Notion 제목 속성을 확인하지 못했습니다.")
    data={titles[0]:{"title":rt(title[:200])}}
    warnings=[]
    key,p=category_prop(schema)
    if p:
        t=p["type"]
        allopts=options(p)
        choice=explicit_category if explicit_category in allopts else matching_category(category,allopts)
        if t=="rich_text":
            data[key]={"rich_text":rt(category)}
        elif choice:
            data[key]={t: ([{"name":choice}] if t=="multi_select" else {"name":choice})}
        else:
            warnings.append("기존 분류 옵션과 일치하지 않아 본문에 분류를 기록합니다.")
    else: warnings.append("분류 속성을 발견하지 못해 본문에 분류를 기록합니다.")
    key,p=find_prop(schema,["상태","status"],["select","status"])
    if p and key not in data:
        done={"정리완료","classified","organized","분류완료"}
        pending={"미분류","inbox","수집","unprocessed","정리대기","new","todo"}
        actual=next((v for v in options(p) if canon(v) in done),None) if category!="미분류" and not warnings else None
        if not actual: actual=next((v for v in options(p) if canon(v) in pending),None)
        if actual: data[key]={p["type"]:{"name":actual}}
    key,p=find_prop(schema,["출처","source"],["rich_text","select"])
    if p:
        if p["type"]=="rich_text": data[key]={"rich_text":rt("Windows 메모장")}
        else:
            val=next((v for v in options(p) if canon(v) in {"windows메모장","notepad","메모장","windowsnotepad"}),None)
            if val: data[key]={"select":{"name":val}}
    key,p=find_prop(schema,["기록 일시","기록일","날짜","date","기록일시"],["date"])
    if p: data[key]={"date":{"start":dt.datetime.now().astimezone().isoformat(timespec="seconds")}}
    key,p=find_prop(schema,["태그","tags","tag"],["multi_select"])
    if p and projects:
        matches=[x for x in options(p) if canon(x) in {canon(y) for y in projects}]
        if matches: data[key]={"multi_select":[{"name":x} for x in matches]}
    # Keep the original text in page content, not formatted as Markdown.
    meta="분류: "+(explicit_category or category)+" | 출처: Windows 메모장"
    if projects: meta+=" | 관련 프로젝트: "+", ".join(projects)
    # Split into reasonably sized paragraphs to stay below Notion rich text limits.
    children=[block(meta)]+[block(body[i:i+9000]) for i in range(0,len(body),9000)]
    payload={"parent":{"type":"data_source_id","data_source_id":validate_id(schema["id"])},"properties":data,"children":children}
    return payload,warnings
