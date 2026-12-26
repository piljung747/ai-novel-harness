import json
import shutil
import tempfile
import unittest
from pathlib import Path
from novel_harness.engine import (
    new_run,new_reader_run,new_revision_run,new_audiobook_run,hash_text,spoken_lines,execute,json_read,approve,HarnessError,model_prompt,compose,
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
        self.assertEqual(len(s["completed_steps"]),11)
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
        self.assertEqual(len(calls),10)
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
    def test_readers_see_only_published_text(self):
        exports=self.root/"exports";exports.mkdir()
        (exports/"000-old.txt").write_text("EARLIER_APPROVED_TEXT",encoding="utf-8")
        (exports/"000-old.json").write_text(json.dumps({"chapter_number":0,"title":"old"}),encoding="utf-8")
        (exports/"009-later.txt").write_text("LATER_CHAPTER_TEXT",encoding="utf-8")
        (exports/"009-later.json").write_text(json.dumps({"chapter_number":9,"title":"later"}),encoding="utf-8")
        p=new_run(self.root,"mock","chapter",self.brief)
        ctx=json_read(p/"context.json")
        chapter={"chapter_number":1,"title":"t","text":"DRAFT_BODY"}
        prompts={k:model_prompt(ctx,"reader","claude",{"reader":k,"chapter":chapter}) for k in ("first","serial","layperson")}
        for prompt in prompts.values():
            self.assertIn("DRAFT_BODY",prompt)
            self.assertNotIn(ctx["brief"]["target_ending"],prompt)
            self.assertNotIn(ctx["canon"]["world.md"],prompt)
            self.assertNotIn(ctx["characters"]["claude"],prompt)
            self.assertNotIn("LATER_CHAPTER_TEXT",prompt)
        self.assertIn("EARLIER_APPROVED_TEXT",prompts["serial"])
        self.assertNotIn("EARLIER_APPROVED_TEXT",prompts["first"])
        self.assertNotIn("EARLIER_APPROVED_TEXT",prompts["layperson"])
    def test_reader_reports_are_advisory(self):
        p=new_run(self.root,"mock","chapter",self.brief)
        def flaky(stage,provider,extra):
            if stage=="reader" and extra["reader"]=="serial":raise HarnessError("simulated reader failure")
            return fake_response(stage,provider,extra)
        s=execute(p,mocker=flaky)
        self.assertEqual(s["status"],"review_ready")
        self.assertEqual(s["readers"],{"first":"ok","serial":"failed","layperson":"ok"})
        report=json_read(p/"readers.json")
        self.assertTrue(report["advisory"])
        self.assertTrue(report["readers"][0]["confusions"][0]["quote_found"])
        self.assertTrue(report["readers"][0]["highlights"][0]["quote_found"])
        self.assertEqual(execute(p)["readers"]["serial"],"ok")
        self.assertEqual(json_read(p/"readers.json")["readers"][1]["versus_previous"],"same")
    def test_reader_only_run_reuses_draft(self):
        src=new_run(self.root,"mock","chapter",self.brief)
        execute(src)
        calls=[]
        def spy(stage,provider,extra):
            calls.append(stage)
            return fake_response(stage,provider,extra)
        p=new_reader_run(self.root,src)
        s=execute(p,mocker=spy)
        self.assertEqual((s["status"],s["source_run"],calls),("readers_ready",src.name,["reader"]*3))
        self.assertEqual((p/"draft.txt").read_bytes(),(src/"draft.txt").read_bytes())
        self.assertEqual(len(json_read(p/"readers.json")["readers"]),3)
        with self.assertRaises(HarnessError):approve(self.root,p,yes=True)
        (src/"draft.txt").write_text("tampered",encoding="utf-8")
        with self.assertRaises(HarnessError):new_reader_run(self.root,src)
    def test_revision_keeps_dialogue(self):
        src=new_run(self.root,"mock","chapter",self.brief)
        execute(src)
        before=(src/"draft.txt").read_text(encoding="utf-8")
        calls=[]
        def spy(stage,provider,extra):
            calls.append(stage)
            if stage=="reviser":self.assertEqual(len(extra["reader_feedback"]),3)
            return fake_response(stage,provider,extra)
        p=new_revision_run(self.root,src)
        s=execute(p,mocker=spy)
        self.assertEqual((s["status"],calls),("review_ready",["reviser","reviewer"]+["reader"]*3))
        self.assertEqual(spoken_lines((p/"draft.txt").read_text(encoding="utf-8")),spoken_lines(before))
        self.assertTrue(json_read(p/"revision-changes.json")["changes"])
        bad=new_revision_run(self.root,src)
        def tamper(stage,provider,extra):
            r=fake_response(stage,provider,extra)
            if stage!="reviser":return r
            v=json.loads(r.text);v["opening"]+="\n\n“새로 지어낸 대사.”"
            t=json.dumps(v,ensure_ascii=False)
            return type(r)(r.provider,None,t,t,0)
        with self.assertRaises(HarnessError):execute(bad,mocker=tamper)
        self.assertFalse((bad/"draft.txt").exists())
        self.assertTrue((bad/"failed"/"reviser-dialogue-changed.json").exists())
        self.assertEqual(execute(bad)["status"],"review_ready")
    def test_audiobook_directions_keep_text_and_confirmed_speakers(self):
        src=new_run(self.root,"mock","chapter",self.brief)
        execute(src)
        # Approval refuses mock runs, so stand in an approved export by hand.
        body=(src/"draft.txt").read_text(encoding="utf-8")+"\n“본문에만 있는 대사.”\n"
        exports=self.root/"exports";exports.mkdir()
        (exports/"001-t.txt").write_text(body,encoding="utf-8",newline="\n")
        (exports/"001-t.json").write_text(json.dumps({"chapter_number":1,"title":"t","run_id":src.name,"draft_sha256":hash_text(body)}),encoding="utf-8")
        calls=[]
        def spy(stage,provider,extra):
            calls.append(stage)
            return fake_response(stage,provider,extra)
        p=new_audiobook_run(self.root,1,"mock")
        s=execute(p,mocker=spy)
        self.assertEqual((s["status"],calls),("directions_ready",["voice-director"]))
        d=json_read(p/"directions.json")
        self.assertEqual([x["text"] for x in d["paragraphs"]],[x.strip() for x in body.split("\n") if x.strip()])
        spoken=[x for x in d["paragraphs"] if x["speaker"]!="narrator"]
        self.assertEqual([x["speaker"] for x in spoken],["claude","gemini","codex"]*2+["philip"])
        self.assertTrue(all(x["instruct"] for x in spoken))
        self.assertTrue(all(not x["instruct"] for x in d["paragraphs"] if x["speaker"]=="narrator"))
        self.assertEqual(sorted(c["speaker"] for c in d["cast"]),["claude","codex","gemini","philip"])
        def altered(change):
            def mocker(stage,provider,extra):
                v=json.loads(fake_response(stage,provider,extra).text);change(v)
                t=json.dumps(v,ensure_ascii=False)
                return type(fake_response(stage,provider,extra))(provider,None,t,t,0)
            return mocker
        def swap(v):v["lines"][0]["speaker"]="gemini"
        def steal(v):v["lines"][-1]["speaker"]="codex"
        def drop(v):v["lines"].pop()
        def blank(v):v["lines"][0]["instruct"]=" "
        for change in (swap,steal,drop,blank):
            with self.assertRaises(HarnessError):execute(new_audiobook_run(self.root,1,"mock"),mocker=altered(change))
        (exports/"001-t.txt").write_text(body+"tampered",encoding="utf-8",newline="\n")
        with self.assertRaises(HarnessError):new_audiobook_run(self.root,1,"mock")
    def test_reader_schema(self):
        good={"reader":"first","retelling":"r","confusions":[{"quote":"q","reason":"w"}],"unknown_terms":[],"lost_interest":[],"questions":[]}
        validate_output("reader",dict(good),"gemini",("first",))
        with self.assertRaises(HarnessError):validate_output("reader",dict(good),"gemini",("serial",))
        with self.assertRaises(HarnessError):validate_output("reader",{**good,"confusions":["q"]},"gemini",("first",))
        with self.assertRaises(HarnessError):validate_output("reader",dict(good),"gemini",("first","interest"))
        full={**good,"highlights":[{"quote":"q","reason":"w"}],"weakest":"x","next_chapter":"yes","next_chapter_reason":"y","pitch":"z"}
        validate_output("reader",dict(full),"gemini",("first","interest"))
        with self.assertRaises(HarnessError):validate_output("reader",{**full,"next_chapter":"maybe"},"gemini",("first","interest"))
        with self.assertRaises(HarnessError):validate_output("reader",{**full,"highlights":[]},"gemini",("first","interest"))
        with self.assertRaises(HarnessError):validate_output("reader",{**full,"reader":"serial"},"codex",("serial","interest"))
        validate_output("reader",{**full,"reader":"serial","versus_previous":"worse","versus_previous_reason":"r"},"codex",("serial","interest"))

if __name__=="__main__":unittest.main()
