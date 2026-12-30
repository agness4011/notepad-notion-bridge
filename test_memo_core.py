import unittest
from unittest.mock import patch
from memo_core import *

SCHEMA={"id":"11111111-1111-4111-8111-111111111111","properties":{
 "제목":{"type":"title","title":{}},
 "분류":{"type":"select","select":{"options":[{"name":x} for x in ["Projects","University","Career","Knowledge","Ideas","Finance","Daily","Archive","Inbox"]]}},
 "상태":{"type":"status","status":{"options":[{"name":"미분류"},{"name":"정리 완료"}]}},
 "출처":{"type":"rich_text","rich_text":{}},
 "기록 일시":{"type":"date","date":{}},
 "태그":{"type":"multi_select","multi_select":{"options":[{"name":"Sample Project"}]}}
}}
class Tests(unittest.TestCase):
 def test_categories(self):
    cases={"프로젝트 배포 Jira 티켓 스프린트":"프로젝트","운영체제 시험 자료구조 과제":"학업","프론트엔드 인턴 면접 포트폴리오":"커리어","AWS CloudFront VPC 서브넷":"지식","신규 기능 아이디어 서비스 구상":"아이디어","구독료 결제 지출 예산":"재정","오늘 장보기 약속 일정":"일상","아카이브 보관용":"보관","아무 힌트 없음":"미분류"}
    for note, expected in cases.items(): self.assertEqual(classify(note)[1],expected,note)
 def test_local_rules(self):
    import tempfile
    from pathlib import Path
    with tempfile.TemporaryDirectory() as d,patch.dict(PROJECTS,{},clear=True):
      p=Path(d)/"rules.local.json"
      p.write_text('{"projects":{"Example project":["example project"]}}',encoding="utf-8")
      load_custom_rules(p)
      self.assertEqual(classify("Example project sprint")[2],["Example project"])
 def test_sensitive(self):
    for note in ["password: example123", "api key = 1234", "test@example.com","010-0000-0000","123456-1234567","1234-5678-1234-5678","ghp_abcdefghijklmnopqrst","-----BEGIN PRIVATE KEY-----"]:
        self.assertTrue(sensitive(note),note)
    self.assertFalse(sensitive("AWS API 서버 설계와 React 컴포넌트 구조"))
 def test_payload(self):
    body="프로젝트 QA\n운영 메모\n"+"안녕😀"*4000
    result,warnings=build_payload(SCHEMA,"QA","프로젝트",["Sample Project"],body)
    self.assertEqual(result["parent"]["data_source_id"],SCHEMA["id"])
    self.assertEqual(result["properties"]["분류"]["select"]["name"],"Projects")
    self.assertEqual(result["properties"]["태그"]["multi_select"],[{"name":"Sample Project"}])
    rebuilt="".join(x["text"]["content"] for b in result["children"][1:] for x in b["paragraph"]["rich_text"])
    self.assertEqual(rebuilt,body);self.assertFalse(warnings)
    for b in result["children"]:
      self.assertTrue(all(len(r["text"]["content"].encode("utf-16-le"))//2<=1800 for r in b["paragraph"]["rich_text"]))
 def test_unknown_option(self):
    s={"id":SCHEMA["id"],"properties":{"Name":{"type":"title"},"구분":{"type":"select","select":{"options":[{"name":"개인테스트"}]}}}}
    p,w=build_payload(s,"노트","학업",[],"시험 공부")
    self.assertTrue(w);self.assertNotIn("구분",p["properties"])
    p,w=build_payload(s,"노트","학업",[],"시험 공부","개인테스트")
    self.assertEqual(p["properties"]["구분"]["select"]["name"],"개인테스트")
 def test_secret_block(self):
    with self.assertRaises(ValueError): build_payload(SCHEMA,"메모","일상",[],"비밀번호: abc123")
 def test_id(self):
    self.assertEqual(validate_id("https://www.notion.so/example-11111111111141118111111111111111"),SCHEMA["id"])
    self.assertEqual(DEFAULT_DB,"")
    with self.assertRaises(ValueError):validate_id("invalid")
 def test_discovery(self):
    client=Notion("fake")
    with patch.object(client,"request",side_effect=[{"data_sources":[{"id":SCHEMA["id"]}]},SCHEMA]) as mock:
       self.assertEqual(client.schema(SCHEMA["id"]),SCHEMA)
       self.assertEqual(mock.call_count,2)
 def test_dedupe(self):
    self.assertEqual(note_id("  hello\r\nworld  "),note_id("hello\nworld"))
if __name__=="__main__":unittest.main()
