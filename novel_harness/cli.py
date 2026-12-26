"""Command-line entry point."""
from __future__ import annotations
import argparse
import shutil
import subprocess
import sys
from pathlib import Path
from .engine import (
    HarnessError, config_read, new_run, new_reader_run, new_revision_run, new_audiobook_run, execute, get_run,
    json_read, approve, timestamp,
)
from .providers import ROLES, executable

def parser():
    p=argparse.ArgumentParser(prog="python -m novel_harness",description="Three-provider light-novel co-writing harness")
    p.add_argument("--root",type=Path,default=Path.cwd(),help="Project directory (default: cwd)")
    sub=p.add_subparsers(dest="command",required=True)
    sub.add_parser("doctor",help="Inspect CLI availability, without invoking AI")
    for name,helptext in [("profiles","Generate independent character-profile proposals"),("run","Execute an entire chapter workflow")]:
        s=sub.add_parser(name,help=helptext)
        group=s.add_mutually_exclusive_group(required=True)
        group.add_argument("--live",action="store_true",help="Call real provider CLIs; model usage may be charged")
        group.add_argument("--mock",action="store_true",help="Use deterministic test fixtures, never publishable")
        if name=="run":
            s.add_argument("--brief",required=True,type=Path,help="Director scene brief JSON")
    s=sub.add_parser("resume",help="Resume completed steps without re-calling providers")
    s.add_argument("run_id")
    s=sub.add_parser("read",help="Send an existing run's reviewed draft to the readers only (advisory)")
    s.add_argument("run_id")
    s=sub.add_parser("revise",help="Narrator rewrites narration once from reader reports; dialogue is kept exactly")
    s.add_argument("run_id")
    s.add_argument("--readers",metavar="RUN_ID",help="Run holding readers.json for the same draft (default: the source run)")
    s=sub.add_parser("audiobook",help="Voice director writes acting directions for an approved chapter (no audio yet)")
    s.add_argument("chapter",type=int,help="Chapter number of an approved export")
    group=s.add_mutually_exclusive_group(required=True)
    group.add_argument("--live",action="store_true",help="Call the real provider CLI; model usage may be charged")
    group.add_argument("--mock",action="store_true",help="Use a deterministic test fixture, never synthesized")
    s=sub.add_parser("voice",help="Synthesize an audiobook run's directions to audio/ on this computer (slow on CPU)")
    s.add_argument("run_id")
    s.add_argument("--limit",type=int,help="Only the first N paragraphs, for a quick listen")
    sub.add_parser("list",help="List saved runs")
    s=sub.add_parser("status",help="Print state and review decision")
    s.add_argument("run_id")
    s=sub.add_parser("approve",help="Approve real reviewed draft and export .txt (does not publish)")
    s.add_argument("run_id")
    s.add_argument("--yes",action="store_true",help="Confirm you reviewed the original draft and report")
    s.add_argument("--override-review",action="store_true",help="Explicitly accept outstanding semantic review issues")
    return p


def main(argv=None):
    args=parser().parse_args(argv)
    root=args.root.resolve()
    try:
        if args.command=="doctor":
            cfg=config_read(root)
            print(f"Project: {root}\nPython: {sys.version.split()[0]}")
            print("CLI availability (authentication is not tested):")
            missing=[]
            for p in ROLES:
                path=executable(p,cfg["providers"])
                print(f"  {p:7} {'FOUND' if path else 'MISSING'}"+(f" — {path}" if path else ""))
                if not path:missing.append(p)
            print("Mock mode works without model accounts. Live mode requires each CLI to be installed and authenticated.")
            return 2 if missing else 0
        if args.command in ("profiles","run"):
            mode="live" if args.live else "mock"
            brief=None
            if args.command=="run":
                brief=args.brief if args.brief.is_absolute() else root/args.brief
            path=new_run(root,mode,"profiles" if args.command=="profiles" else "chapter",brief)
            print(f"Run ID: {path.name}\nMode: {mode.upper()}\n",flush=True)
            try:state=execute(path)
            except (HarnessError,KeyboardInterrupt):
                print(f"Resume after fixing the issue: python -m novel_harness resume {path.name}",file=sys.stderr)
                raise
            print(f"Status: {state['status']}\nArtifacts: {path}")
            if mode=="mock":print("MOCK TEST ONLY — no real AI calls were made; approval disabled.")
            if args.command=="run":
                if mode=="live":print("Review draft.txt, review.json and readers.json (advisory), then approve explicitly.")
                else:print("Inspect transcript.json, draft.txt, review.json and readers.json (TEST).")
            else:print("Review profile-proposals.json. Canon has not been edited.")
            return 0
        if args.command=="resume":
            path=get_run(root,args.run_id)
            state=execute(path)
            print(f"Status: {state['status']}\nArtifacts: {path}")
            return 0
        if args.command=="read":
            path=new_reader_run(root,get_run(root,args.run_id))
            print(f"Run ID: {path.name}\nSource: {args.run_id}\n",flush=True)
            try:state=execute(path)
            except (HarnessError,KeyboardInterrupt):
                print(f"Resume after fixing the issue: python -m novel_harness resume {path.name}",file=sys.stderr)
                raise
            print(f"Status: {state['status']}\nArtifacts: {path}\nReader reports are advisory: see readers.json.")
            return 0
        if args.command=="revise":
            path=new_revision_run(root,get_run(root,args.run_id),get_run(root,args.readers) if args.readers else None)
            print(f"Run ID: {path.name}\nSource: {args.run_id}\n",flush=True)
            try:state=execute(path)
            except (HarnessError,KeyboardInterrupt):
                print(f"Resume after fixing the issue: python -m novel_harness resume {path.name}",file=sys.stderr)
                raise
            print(f"Status: {state['status']}\nArtifacts: {path}\nCompare draft.txt with the source, read revision-changes.json, review.json and readers.json, then approve explicitly.")
            return 0
        if args.command=="audiobook":
            path=new_audiobook_run(root,args.chapter,"live" if args.live else "mock")
            print(f"Run ID: {path.name}\nChapter: {args.chapter}\n",flush=True)
            try:state=execute(path)
            except (HarnessError,KeyboardInterrupt):
                print(f"Resume after fixing the issue: python -m novel_harness resume {path.name}",file=sys.stderr)
                raise
            print(f"Status: {state['status']}\nArtifacts: {path}")
            if args.mock:print("MOCK TEST ONLY — no real AI calls were made; synthesis disabled.")
            else:print(f"Read directions.json (edit any instruct you disagree with), then: python -m novel_harness voice {path.name}")
            return 0
        if args.command=="voice":
            path=get_run(root,args.run_id)
            state=json_read(path/"state.json")
            if state.get("workflow")!="audiobook" or state.get("status")!="directions_ready":
                raise HarnessError("Voice needs a finished audiobook run. Run 'audiobook CHAPTER --live' first.")
            if state["mode"]!="live":
                raise HarnessError("Mock directions are test fixtures and are not synthesized.")
            uv=shutil.which("uv")
            if not uv:
                raise HarnessError("uv not found. Synthesis needs uv to install the local speech models' Python packages.")
            script=Path(__file__).resolve().parent.parent/"tools"/"narrate.py"
            cmd=[uv,"run","--no-project","--python","3.12","--with","supertonic","--with","qwen-tts","python",str(script),str(path),"--root",str(root)]
            if args.limit:cmd+=["--limit",str(args.limit)]
            return subprocess.run(cmd,check=False).returncode
        if args.command=="list":
            runs=root/"runs"
            paths=sorted((p for p in runs.iterdir() if p.is_dir()),reverse=True) if runs.is_dir() else []
            if not paths:print("No runs yet.")
            for p in paths:
                state=json_read(p/"state.json")
                print(f"{state['run_id']}  {state['workflow']:8} {state['status']}")
            return 0
        if args.command=="status":
            state=json_read(get_run(root,args.run_id)/"state.json")
            print(f"{state['run_id']}\nmode={state['mode']}\nworkflow={state['workflow']}\nstatus={state['status']}\ncompleted={len(state['completed_steps'])}\nreview={state['review_decision']}")
            if state.get("readers"):print("readers="+", ".join(f"{k}:{v}" for k,v in state["readers"].items()))
            return 0
        if args.command=="approve":
            path=get_run(root,args.run_id)
            out=approve(root,path,yes=args.yes,allow_revision=args.override_review)
            print(f"Approved export: {out}\nNot yet published. Upload this .txt through the site's 작가 스튜디오.")
            return 0
    except HarnessError as e:
        print("ERROR:",e,file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Interrupted. Completed step outputs were preserved.",file=sys.stderr)
        return 130
    return 1
