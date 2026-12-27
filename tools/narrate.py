"""낭독 연출 run의 directions.json을 배역별 목소리의 오디오 파일로 합성한다.

직접 부르지 말고 `python -m novel_harness voice <RUN_ID>`로 실행한다.

합성은 이 PC 안에서만 돌아간다. 원고는 외부로 나가지 않고, 첫 실행 때 모델만 내려받는다.
지문은 Supertonic(빠름), 대사는 연기 지시를 받는 Qwen3-TTS(CPU에서는 느림)로 읽는다.
읽는 글자는 exports/의 승인 원고에서 가져오고, directions.json에서는 화자와 연기 지시만 쓴다.
한 번 합성한 대사는 audio/.cache에 남겨, 지시나 목소리를 고친 대사만 다시 만든다.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import tomllib
from pathlib import Path

import numpy as np
import soundfile as sf
from supertonic import TTS

QWEN_MODEL = "Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice"
DESIGN_MODEL = "Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign"
# config.toml의 [audiobook]에 없는 값의 기본값. 대사 화자는 Qwen3-TTS, 지문은 Supertonic 목소리다.
# 목소리 값이 문자열이면 Qwen3-TTS 기본 화자, {design = "..."}이면 그 묘사로 빚은 목소리다.
DEFAULTS = {
    "narrator_voice": "M1",
    "narrator_speed": 1.05,
    "voices": {"philip": "Aiden", "claude": "Sohee", "gemini": "Ono_Anna", "codex": "Vivian"},
}
PARAGRAPH_GAP = 0.55  # 문단 사이 무음(초)
TARGET_RMS = 0.08  # 두 엔진의 음량을 맞춘다


def spoken(paragraph: str) -> str:
    """기호만 걷어낸다. 낱말은 바꾸지 않는다."""
    return re.sub(r"\s+", " ", re.sub(r"[“”\[\]□]", " ", paragraph)).strip()


def leveled(wav: np.ndarray) -> np.ndarray:
    wav = np.asarray(wav, dtype=np.float32).reshape(-1)
    rms = float(np.sqrt(np.mean(wav**2))) or 1.0
    wav = wav * (TARGET_RMS / rms)
    peak = float(np.max(np.abs(wav))) or 1.0
    return wav / peak * 0.98 if peak > 0.98 else wav


def casting(cast: list[dict], settings: dict) -> dict[str, str | dict]:
    """배역마다 목소리 하나. 설정에 없는 인물은 낭독 연출이 쓴 인물 묘사로 목소리를 빚는다."""
    gender = {"female": "여성", "male": "남성"}
    return {
        member["speaker"]: settings["voices"].get(
            member["speaker"], {"design": f"한국인 {gender[member['voice']]}. {member['base']}"}
        )
        for member in cast
    }


class Actor:
    """대사 한 줄을 연기 지시와 함께 합성한다. 모델은 처음 필요할 때만 올린다."""

    def __init__(self, cache: Path, rate: int):
        self.cache, self.rate, self.models = cache, rate, {}
        cache.mkdir(parents=True, exist_ok=True)

    def model(self, name: str):
        if name not in self.models:
            import torch
            from qwen_tts import Qwen3TTSModel

            self.models[name] = Qwen3TTSModel.from_pretrained(name, device_map="cpu", dtype=torch.float32)
        return self.models[name]

    def speak(self, text: str, voice: str | dict, base: str, instruct: str) -> np.ndarray:
        # 묘사로 빚는 목소리는 묘사가 곧 음색이라, 연출이 쓴 기본 말투(base) 대신 묘사를 앞에 둔다.
        designed = isinstance(voice, dict)
        name, who = (DESIGN_MODEL, voice["design"]) if designed else (QWEN_MODEL, voice)
        prompt = f"{who} {instruct}" if designed else f"{base} {instruct}"
        key = hashlib.sha256("\0".join([name, who, prompt, text]).encode()).hexdigest()[:24]
        path = self.cache / f"{key}.flac"
        if path.exists():
            return sf.read(str(path), dtype="float32")[0]
        if designed:
            wavs, rate = self.model(name).generate_voice_design(text=text, language="Korean", instruct=prompt)
        else:
            wavs, rate = self.model(name).generate_custom_voice(text=text, language="Korean", speaker=who, instruct=prompt)
        wav = np.asarray(wavs[0], dtype=np.float32)
        if rate != self.rate:
            import librosa

            wav = librosa.resample(wav, orig_sr=rate, target_sr=self.rate)
        sf.write(str(path), wav, self.rate)
        return wav


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("run_dir", type=Path)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--steps", type=int, default=10, help="지문 합성 품질 5~12")
    parser.add_argument("--limit", type=int, help="앞에서 N문단만 (시험용)")
    parser.add_argument("--out", type=Path, help="출력 폴더 (기본: <root>/audio)")
    args = parser.parse_args()
    root, out = args.root, args.out or args.root / "audio"

    directions = json.loads((args.run_dir / "directions.json").read_text(encoding="utf-8"))
    if directions["mode"] != "live":
        print("mock 연출은 테스트용 응답이라 합성하지 않는다.", file=sys.stderr)
        return 1
    source = root / "exports" / directions["export"]
    body = source.read_text(encoding="utf-8-sig")
    paragraphs = [p.strip() for p in body.split("\n") if p.strip()]
    if (
        hashlib.sha256(body.encode("utf-8")).hexdigest() != directions["draft_sha256"]
        or paragraphs != [p["text"] for p in directions["paragraphs"]]
    ):
        print("승인 원고와 directions.json의 본문이 다르다. 연출 run을 새로 만든다.", file=sys.stderr)
        return 1

    config = tomllib.loads((root / "config.toml").read_text(encoding="utf-8-sig")).get("audiobook", {})
    settings = {**DEFAULTS, **config, "voices": {**DEFAULTS["voices"], **config.get("voices", {})}}
    voices = casting(directions["cast"], settings)
    base = {member["speaker"]: member["base"] for member in directions["cast"]}
    plan = directions["paragraphs"][: args.limit] if args.limit else directions["paragraphs"]

    tts = TTS(auto_download=True)
    narrator = tts.get_voice_style(voice_name=settings["narrator_voice"])
    actor = Actor(out / ".cache", tts.sample_rate)
    gap = np.zeros(int(PARAGRAPH_GAP * tts.sample_rate), dtype=np.float32)

    pieces: list[np.ndarray] = []
    for item in plan:
        speaker = item["speaker"]
        if speaker == "narrator":
            wav, _ = tts.synthesize(
                text=spoken(item["text"]),
                voice_style=narrator,
                total_steps=args.steps,
                speed=settings["narrator_speed"],
                lang="ko",
            )
        else:
            wav = actor.speak(spoken(item["text"]), voices[speaker], base[speaker], item["instruct"])
        pieces += [leveled(wav), gap]
        print(f"[{item['n']}/{len(plan)}] {speaker}", flush=True)

    out.mkdir(parents=True, exist_ok=True)
    audio = np.concatenate(pieces)
    # 시험 합성이 완성본을 덮어쓰지 않게 이름을 달리한다.
    target = out / (f"{source.stem}.first{args.limit}.mp3" if args.limit else f"{source.stem}.mp3")
    sf.write(str(target), audio, tts.sample_rate, format="MP3")
    print(f"{target} ({len(audio) / tts.sample_rate / 60:.1f}분)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
