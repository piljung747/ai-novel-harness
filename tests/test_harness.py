import json
import shutil
import tempfile
import unittest
from pathlib import Path
from novel_harness.engine import (
    new_run,execute,json_read,approve,HarnessError,model_prompt,compose,
    validate_output,parse_object,fake_response
)
from novel_harness.providers import decode_output,ProviderError,command
ROOT=Path(__file__).resolve().parents[1]

class HarnessTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        for directory in ("canon","agents","characters","briefs"):
            shutil.copytree(ROOT/directory,self.root/directory)
        shutil.copy2(ROOT/"config.toml",self.root/"config.toml")
        self.brief=self.root/"briefs"/"001-royal-aftercare.json"
    def tearDown(self):
        self.tmp.cleanup()
    def test_provider_output_wrappers(self):
        self.assertEqual(decode_output("claude",'{"result":"hello"}'),"hello")
        self.assertEqual(decode_output("gemini",'{"response":"hello"}'),"hello")
        self.assertEqual(decode_output("codex","hello\n"),"hello")
        with self.assertRaises(ProviderError):decode_output("claude",'{"is_error":true}')
        with self.assertRaises(ProviderError):decode_output("gemini","not JSON")
        self.assertEqual(command("codex","codex")[-1],"-")
        self.assertIn("read-only",command("codex","codex"))
    def test_strict_schema(self):
        with self.assertRaises(HarnessError):
            parse_object("Some prose")
        self.assertEqual(parse_object('```json\n{"ok":true}\n```'),{"ok":True})
        with self.assertRaises(HarnessError):
            validate_output("actor",{"character":"gemini","action":"a","dialogue":["b"],"continuity_notes":[]},"claude")
    def test_mock_pipeline_and_provenance(self):
        p=new_run(self.root,"mock","chapter",self.brief)
        s=execute(p)
        self.assertEqual(s["status"],"review_ready")
        self.assertEqual(len(s["completed_steps"]),8)
        tr=json_read(p/"transcript.json")
        self.assertEqual([x["character"] for x in tr["turns"]],["claude","gemini","codex"]*2)
        self.assertEqual(tr["mode"],"mock")
        body=(p/"draft.txt").read_text(encoding="utf-8")
        self.assertIn("MOCK TEST",body)
        for turn in tr["turns"]:
            for line in turn["dialogue"]:self.assertIn("“"+line+"”",body)
        record=json_read(p/"steps"/"r01-claude.json")
        self.assertEqual(record["mode"],"mock")
        self.assertEqual(record["provider"],"claude")
        self.assertIn("raw_output",record)
        with self.assertRaises(HarnessError):approve(self.root,p,yes=True)
    def test_later_agents_see_prior_turns(self):
        p=new_run(self.root,"mock","chapter",self.brief)
        received=[]
        def spy(stage,provider,extra):
            if stage=="actor":received.append((provider,list(extra["prior_turns"])))
            return fake_response(stage,provider,extra)
        execute(p,mocker=spy)
        self.assertEqual([name for name,_ in received],["claude","gemini","codex"]*2)
        self.assertEqual([len(turns) for _,turns in received],list(range(6)))
        self.assertEqual(received[1][1][0]["character"],"claude")
    def test_resume_no_repeated_completed_steps(self):
        p=new_run(self.root,"mock","chapter",self.brief)
        fired=False
        def fail_once(stage,provider,extra):
            nonlocal fired
            if provider=="gemini" and stage=="actor" and not fired:
                fired=True
                raise HarnessError("simulated interruption")
            return fake_response(stage,provider,extra)
        with self.assertRaises(HarnessError):execute(p,mocker=fail_once)
        self.assertEqual(json_read(p/"state.json")["completed_steps"],["r01-claude"])
        calls=[]
        def after(stage,provider,extra):
            calls.append((stage,provider))
            return fake_response(stage,provider,extra)
        result=execute(p,mocker=after)
        self.assertEqual(result["status"],"review_ready")
        self.assertEqual(len(calls),7)
        self.assertEqual(calls[0],("actor","gemini"))
    def test_profile_proposals_no_canon_changes(self):
        p=new_run(self.root,"mock","profiles",None)
        initial=(self.root/"characters"/"claude.md").read_bytes()
        result=execute(p)
        self.assertEqual(result["status"],"profiles_ready")
        self.assertEqual(len(json_read(p/"profile-proposals.json")["profiles"]),3)
        self.assertEqual((self.root/"characters"/"claude.md").read_bytes(),initial)
    def test_private_director_files_excluded(self):
        private=self.root/"director-private"
        private.mkdir();(private/"secret.md").write_text("DO_NOT_SEND_PRIVATE_DIRECTOR_SECRET")
        p=new_run(self.root,"mock","chapter",self.brief)
        ctx=json_read(p/"context.json")
        self.assertNotIn("DO_NOT_SEND_PRIVATE_DIRECTOR_SECRET",model_prompt(ctx,"actor","claude",{}))
        self.assertNotIn("알렉산도르비치",model_prompt(ctx,"actor","claude",{}))
    def test_context_tamper_blocks_resume(self):
        p=new_run(self.root,"mock","chapter",self.brief)
        f=p/"context.json";f.write_text(f.read_text(encoding="utf-8")+" ",encoding="utf-8")
        with self.assertRaises(HarnessError):execute(p)
    def test_wrong_narration_order_rejected(self):
        with self.assertRaises(HarnessError):
            validate_output("narrator",{"opening":"","closing":"","beats":[{"turn_id":"b","before":"","after":""},{"turn_id":"a","before":"","after":""}]},"codex",["a","b"])
    def test_reviewer_ready_issues_become_notes(self):
        v=validate_output("reviewer",{"decision":"ready","issues":["minor"],"notes":["check"],"summary":"ok"},"claude")
        self.assertEqual((v["issues"],v["notes"]),([],["check","minor"]))
        self.assertEqual(validate_output("reviewer",{"decision":"ready","issues":[],"summary":"ok"},"claude")["notes"],[])
        with self.assertRaises(HarnessError):
            validate_output("reviewer",{"decision":"revise","issues":[],"summary":"bad"},"claude")
        with self.assertRaises(HarnessError):
            validate_output("reviewer",{"decision":"ready","issues":[],"notes":"x","summary":"ok"},"claude")

if __name__=="__main__":unittest.main()
