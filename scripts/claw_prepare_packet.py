#!/usr/bin/env python
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

from storage_profile import get_storage_profile


PROJECT_ROOT = Path(__file__).resolve().parents[1]
_STORAGE_PROFILE = get_storage_profile()
INBOX_ROOT = Path(_STORAGE_PROFILE["inbox_root"])
WORKDIR_ROOT = PROJECT_ROOT / "workdir"
PACKET_ROOT = PROJECT_ROOT / "claw_packets"
CONFIG_PATH = PROJECT_ROOT / "configs" / "claw_subtitle_config.json"


def configure_storage(profile_name: str | None = None) -> dict[str, Any]:
    global _STORAGE_PROFILE, INBOX_ROOT
    _STORAGE_PROFILE = get_storage_profile(profile_name)
    INBOX_ROOT = Path(_STORAGE_PROFILE["inbox_root"])
    return _STORAGE_PROFILE


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else {}


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def parse_episode_number(path: Path) -> int:
    match = re.search(r"第\s*(\d+)\s*集", path.stem)
    if match:
        return int(match.group(1))
    if "_" in path.stem:
        tail = path.stem.rsplit("_", 1)[1]
        if tail.isdigit():
            return int(tail)
    numbers = re.findall(r"\d+", path.stem)
    if numbers:
        return int(numbers[-1])
    raise ValueError(f"Invalid MP4 filename, cannot parse episode number: {path.name}")


def parse_about(path: Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    link_match = re.search(r"https?://\S+", text)
    title = ""
    outline_lines: list[str] = []
    current = ""
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        lower = line.lower()
        if lower.startswith(("title", "drama", "name")) or line.startswith(("鍓у悕", "鍔囧悕")):
            title = re.sub(r"^[^:锛歖*[:锛歖\s*", "", line).strip()
            current = "title"
        elif lower.startswith(("summary", "outline", "story")) or line.startswith(("鍓ф儏", "鍔囨儏")):
            content = re.sub(r"^[^:锛歖*[:锛歖\s*", "", line).strip()
            if content:
                outline_lines.append(content)
            current = "outline"
        elif current == "outline":
            outline_lines.append(line)
    if not title:
        for raw in text.splitlines():
            line = raw.strip()
            if line and "http://" not in line and "https://" not in line:
                title = re.sub(r"^[^:锛歖*[:锛歖\s*", "", line).strip()
                break
    return {
        "drama_name": title,
        "tracking_link": link_match.group(0).strip() if link_match else "",
        "about_text": text,
        "outline": "\n".join(outline_lines).strip(),
    }


def parse_about(path: Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    link_match = re.search(r"https?://\S+", text)
    title = ""
    outline_lines: list[str] = []
    current = ""
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        lower = line.lower()
        if lower.startswith(("title", "drama", "name")):
            title = re.sub(r"^[^:：]*[:：]\s*", "", line).strip()
            current = "title"
        elif lower.startswith(("summary", "outline", "story", "description", "about")):
            content = re.sub(r"^[^:：]*[:：]\s*", "", line).strip()
            if content:
                outline_lines.append(content)
            current = "outline"
        elif current == "outline":
            outline_lines.append(line)
    if not title:
        for raw in text.splitlines():
            line = raw.strip()
            if line and "http://" not in line and "https://" not in line:
                title = re.sub(r"^[^:：]*[:：]\s*", "", line).strip()
                break
    return {
        "drama_name": title,
        "tracking_link": link_match.group(0).strip() if link_match else "",
        "about_text": text,
        "outline": "\n".join(outline_lines).strip(),
    }


def seconds_to_srt(value: float) -> str:
    value = max(0.0, value)
    hours = int(value // 3600)
    minutes = int((value % 3600) // 60)
    seconds = int(value % 60)
    millis = int(round((value - int(value)) * 1000))
    if millis >= 1000:
        seconds += 1
        millis -= 1000
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{millis:03d}"


def srt_to_seconds(value: str) -> float:
    hours, minutes, rest = value.replace(",", ".").split(":")
    return int(hours) * 3600 + int(minutes) * 60 + float(rest)


def media_duration_seconds(path: Path) -> float:
    try:
        import av  # type: ignore

        with av.open(str(path)) as container:
            if container.duration:
                return float(container.duration) / 1_000_000.0
    except Exception:
        pass
    return 0.0


def parse_srt(path: Path) -> list[dict[str, Any]]:
    text = path.read_text(encoding="utf-8-sig", errors="replace").strip()
    if not text:
        return []
    pattern = re.compile(r"(\d{2}:\d{2}:\d{2}[,.]\d{3})\s*-->\s*(\d{2}:\d{2}:\d{2}[,.]\d{3})")
    blocks = re.split(r"\n\s*\n", text.replace("\r\n", "\n"))
    segments: list[dict[str, Any]] = []
    for block in blocks:
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        time_index = next((i for i, line in enumerate(lines) if pattern.search(line)), -1)
        if time_index < 0:
            continue
        match = pattern.search(lines[time_index])
        if not match:
            continue
        segments.append(
            {
                "start_seconds": srt_to_seconds(match.group(1)),
                "end_seconds": srt_to_seconds(match.group(2)),
                "text": " ".join(lines[time_index + 1 :]).strip(),
            }
        )
    return segments


def write_srt(path: Path, segments: list[dict[str, Any]]) -> None:
    blocks = []
    for index, item in enumerate(segments, 1):
        text = str(item.get("text", "")).strip()
        if not text:
            continue
        blocks.append(
            "\n".join(
                [
                    str(index),
                    f"{seconds_to_srt(float(item['start']))} --> {seconds_to_srt(float(item['end']))}",
                    text,
                ]
            )
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n\n".join(blocks) + ("\n" if blocks else ""), encoding="utf-8")


def normalize_word_text(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def split_transcript_words(raw_segments: list[Any], config: dict[str, Any]) -> list[dict[str, Any]]:
    rules = config.get("subtitle_segmentation", {})
    soft_gap = float(rules.get("soft_word_gap_seconds", 0.55))
    hard_gap = float(rules.get("hard_sentence_gap_seconds", 0.8))
    transition_gap = float(rules.get("transition_gap_seconds", 1.2))
    max_duration = float(rules.get("max_segment_duration_seconds", 2.6))
    max_words = int(rules.get("max_words_per_segment", 10))
    min_duration = float(rules.get("min_segment_duration_seconds", 0.35))
    sentence_end = re.compile(r"[.!?]$")
    soft_break_words = {"but", "and", "because", "then", "so", "tonight"}

    words: list[dict[str, Any]] = []
    for segment in raw_segments:
        segment_words = getattr(segment, "words", None) or []
        if segment_words:
            for word in segment_words:
                text = normalize_word_text(getattr(word, "word", ""))
                if text:
                    words.append({"start": float(word.start), "end": float(word.end), "text": text})
        else:
            text = normalize_word_text(getattr(segment, "text", ""))
            if text:
                words.append({"start": float(segment.start), "end": float(segment.end), "text": text})

    output: list[dict[str, Any]] = []
    current: list[dict[str, Any]] = []

    def flush() -> None:
        nonlocal current
        if not current:
            return
        start = float(current[0]["start"])
        end = max(float(current[-1]["end"]), start + min_duration)
        text = normalize_word_text(" ".join(str(item["text"]).strip() for item in current))
        text = re.sub(r"\s+([,.!?;:])", r"\1", text)
        if text:
            output.append({"start": round(start, 3), "end": round(end, 3), "text": text})
        current = []

    for word in words:
        if current:
            prev = current[-1]
            gap = float(word["start"]) - float(prev["end"])
            duration_if_added = float(word["end"]) - float(current[0]["start"])
            word_count_if_added = len(current) + 1
            prev_text = str(prev["text"]).strip()
            next_text = str(word["text"]).strip().lower().strip(',.!?;:"\'')
            must_break = False
            if gap >= transition_gap:
                must_break = True
            elif gap >= hard_gap:
                must_break = True
            elif gap >= soft_gap and (sentence_end.search(prev_text) or word_count_if_added >= 5):
                must_break = True
            elif sentence_end.search(prev_text):
                must_break = True
            elif duration_if_added > max_duration or word_count_if_added > max_words:
                must_break = True
            elif next_text in soft_break_words and gap >= 0.35 and len(current) >= 4:
                must_break = True
            if must_break:
                flush()
        current.append(word)
    flush()

    cleaned: list[dict[str, Any]] = []
    for index, item in enumerate(output):
        start = max(0.0, float(item["start"]))
        end = max(start + min_duration, float(item["end"]))
        if index + 1 < len(output):
            next_start = float(output[index + 1]["start"])
            end = min(end, max(start + min_duration, next_start - 0.04))
        cleaned.append({"start": round(start, 3), "end": round(end, 3), "text": item["text"]})
    return cleaned


def transcribe_mp4(mp4: Path, config: dict[str, Any]) -> list[dict[str, Any]]:
    try:
        from faster_whisper import WhisperModel  # type: ignore
    except Exception as exc:
        raise RuntimeError("No subtitle engine available") from exc

    model = WhisperModel(
        config.get("model_size", "tiny"),
        device=config.get("device", "cpu"),
        compute_type=config.get("compute_type", "int8"),
    )
    segments, _info = model.transcribe(
        str(mp4),
        language=config.get("language", "en"),
        beam_size=5,
        vad_filter=bool(config.get("vad_filter", True)),
        word_timestamps=bool(config.get("word_timestamps", False)),
        condition_on_previous_text=bool(config.get("condition_on_previous_text", False)),
    )
    raw_segments = list(segments)
    if config.get("word_timestamps", False) or config.get("subtitle_segmentation", {}).get("enabled", False):
        return split_transcript_words(raw_segments, config)
    return [{"start": item.start, "end": item.end, "text": item.text.strip()} for item in raw_segments if item.text.strip()]


def find_source_image(drama_dir: Path) -> Path | None:
    for suffix in ("*.webp", "*.jpg", "*.jpeg", "*.png"):
        matches = sorted(drama_dir.glob(suffix))
        if matches:
            return matches[0]
    return None


def build_combined(
    drama_name: str,
    tracking_link: str,
    drama_dir: Path,
    episodes: list[dict[str, Any]],
    workdir: Path,
) -> tuple[Path, Path, float, int]:
    combined_blocks: list[str] = []
    json_segments: list[dict[str, Any]] = []
    json_episodes: list[dict[str, Any]] = []
    global_offset = 0.0
    counter = 1
    for episode in episodes:
        srt_path = episode["srt_path"]
        mp4 = episode["source_file"]
        duration = media_duration_seconds(mp4)
        episode_start = global_offset
        episode_end = episode_start + duration
        json_episodes.append(
            {
                "episode_id": episode["episode_id"],
                "episode_number": episode["episode_number"],
                "source_file": str(mp4).replace("\\", "/"),
                "duration_seconds": round(duration, 3),
                "global_start_seconds": round(episode_start, 3),
                "global_end_seconds": round(episode_end, 3),
            }
        )
        for item in parse_srt(srt_path):
            global_start = episode_start + item["start_seconds"]
            global_end = episode_start + item["end_seconds"]
            combined_blocks.append(
                "\n".join(
                    [
                        str(counter),
                        f"{seconds_to_srt(global_start)} --> {seconds_to_srt(global_end)}",
                        item["text"],
                    ]
                )
            )
            json_segments.append(
                {
                    "index": counter,
                    "episode_id": episode["episode_id"],
                    "source_file": str(mp4).replace("\\", "/"),
                    "global_start_seconds": round(global_start, 3),
                    "global_end_seconds": round(global_end, 3),
                    "text": item["text"],
                }
            )
            counter += 1
        global_offset = episode_end + 0.2

    srt_path = workdir / "combined_story.srt"
    json_path = workdir / "combined_story.json"
    srt_path.write_text("\n\n".join(combined_blocks) + ("\n" if combined_blocks else ""), encoding="utf-8")
    write_json(
        json_path,
        {
            "drama_name": drama_name,
            "tracking_link": tracking_link,
            "source_drama_path": str(drama_dir).replace("\\", "/"),
            "episodes": json_episodes,
            "subtitle_segments": json_segments,
        },
    )
    return srt_path, json_path, round(global_offset, 3), len(json_segments)


def write_report(workdir: Path, payload: dict[str, Any]) -> None:
    write_json(workdir / "claw_prepare_report.json", payload)


def main() -> int:
    parser = argparse.ArgumentParser(description="Prepare Claw-to-Codex input packet from inbox materials.")
    parser.add_argument("--drama", required=True, help="Drama folder name under inbox.")
    parser.add_argument("--limit-episodes", type=int, default=None)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--reuse", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--storage-profile", choices=["d_drive"], help="Override active storage profile for this run.")
    args = parser.parse_args()
    configure_storage(args.storage_profile)

    config = load_json(CONFIG_PATH)
    if config.get("engine") != "faster_whisper":
        raise RuntimeError("No subtitle engine available")
    try:
        import faster_whisper  # noqa: F401
    except Exception as exc:
        raise RuntimeError("No subtitle engine available") from exc

    drama_dir = INBOX_ROOT / args.drama
    workdir = WORKDIR_ROOT / args.drama
    packet_dir = PACKET_ROOT / args.drama
    subtitle_dir = workdir / "subtitles"
    about_path = drama_dir / "about.txt"
    image_path = find_source_image(drama_dir) if drama_dir.exists() else None
    mp4s = sorted(drama_dir.glob("*.mp4"), key=parse_episode_number) if drama_dir.exists() else []
    if args.limit_episodes is not None:
        mp4s = mp4s[: args.limit_episodes]

    about = parse_about(about_path) if about_path.exists() else {"drama_name": "", "tracking_link": "", "about_text": "", "outline": ""}
    plan = {
        "drama_dir_exists": drama_dir.exists(),
        "about_txt_exists": about_path.exists(),
        "parsed_drama_name": about.get("drama_name") or args.drama,
        "parsed_tracking_link": about.get("tracking_link", ""),
        "mp4_count": len(mp4s),
        "episode_list": [{"episode_id": f"EP{i:02d}", "file": str(p).replace("\\", "/")} for i, p in enumerate(mp4s, 1)],
        "source_image_path": str(image_path).replace("\\", "/") if image_path else "",
        "planned_workdir": str(workdir).replace("\\", "/"),
        "planned_packet_dir": str(packet_dir).replace("\\", "/"),
        "dry_run": args.dry_run,
    }

    if args.dry_run:
        print(json.dumps(plan, ensure_ascii=False, indent=2))
        return 0

    errors = []
    if not drama_dir.exists():
        errors.append(f"Drama directory not found: {drama_dir}")
    if not about_path.exists():
        errors.append(f"about.txt not found: {about_path}")
    if not about.get("drama_name") and not args.drama:
        errors.append("Drama name missing")
    if not about.get("tracking_link"):
        errors.append("Tracking link missing")
    if not mp4s:
        errors.append("No MP4 files found")
    if errors:
        workdir.mkdir(parents=True, exist_ok=True)
        write_report(workdir, {**plan, "final_status": "failed", "errors": errors})
        print("\n".join(errors), file=sys.stderr)
        return 1

    subtitle_dir.mkdir(parents=True, exist_ok=True)
    processed = []
    failed = []
    episodes = []
    for index, mp4 in enumerate(mp4s, 1):
        episode_number = parse_episode_number(mp4)
        episode_id = f"EP{index:02d}"
        target = subtitle_dir / f"{episode_id}.srt"
        try:
            if target.exists() and args.reuse and not args.force:
                pass
            else:
                segments = transcribe_mp4(mp4, config)
                if not segments:
                    raise RuntimeError("No subtitle segments produced")
                write_srt(target, segments)
            processed.append(episode_id)
            episodes.append({"episode_id": episode_id, "episode_number": episode_number, "source_file": mp4, "srt_path": target})
        except Exception as exc:
            failed.append({"episode_id": episode_id, "source_file": str(mp4).replace("\\", "/"), "error": str(exc)})

    if failed:
        write_report(
            workdir,
            {
                **plan,
                "subtitle_engine": config.get("engine"),
                "processed_episodes": processed,
                "failed_episodes": failed,
                "combined_story_srt_exists": False,
                "combined_story_json_exists": False,
                "codex_input_packet_exists": False,
                "final_status": "failed",
            },
        )
        return 1

    if args.limit_episodes is not None:
        write_report(
            workdir,
            {
                **plan,
                "subtitle_engine": config.get("engine"),
                "processed_episodes": processed,
                "failed_episodes": failed,
                "combined_story_srt_exists": (workdir / "combined_story.srt").exists(),
                "combined_story_json_exists": (workdir / "combined_story.json").exists(),
                "codex_input_packet_exists": (packet_dir / "codex_input_packet.json").exists(),
                "final_status": "success_limited_subtitles_only",
            },
        )
        print(f"claw_prepare_packet: success_limited_subtitles_only {processed}")
        return 0

    combined_srt, combined_json, total_duration, segment_count = build_combined(
        about.get("drama_name") or args.drama,
        about["tracking_link"],
        drama_dir,
        episodes,
        workdir,
    )
    write_json(
        workdir / "subtitle_status.json",
        {
            "status": "success",
            "subtitle_engine": config.get("engine"),
            "subtitle_model": config.get("model_size"),
            "processed_episodes": processed,
            "segment_count": segment_count,
        },
    )
    packet_dir.mkdir(parents=True, exist_ok=True)
    packet_path = packet_dir / "codex_input_packet.json"
    write_json(
        packet_path,
        {
            "packet_type": "claw_to_codex_input",
            "status": "ready_for_codex_planning",
            "drama_name": about.get("drama_name") or args.drama,
            "tracking_link": about["tracking_link"],
            "about_text": about["about_text"],
            "outline": about["outline"],
            "source_image_path": str(image_path).replace("\\", "/") if image_path else "",
            "inbox_drama_path": str(drama_dir).replace("\\", "/"),
            "combined_story_srt_path": str(combined_srt).replace("\\", "/"),
            "combined_story_json_path": str(combined_json).replace("\\", "/"),
            "episode_files": [str(p).replace("\\", "/") for p in mp4s],
            "total_duration_seconds": total_duration,
            "subtitle_language": config.get("language", "en"),
            "subtitle_engine": config.get("engine"),
            "subtitle_model": config.get("model_size"),
            "created_by": "claw_prepare_packet.py",
        },
    )
    write_report(
        workdir,
        {
            **plan,
            "drama_name": about.get("drama_name") or args.drama,
            "tracking_link": about["tracking_link"],
            "mp4_count": len(mp4s),
            "subtitle_engine": config.get("engine"),
            "processed_episodes": processed,
            "failed_episodes": failed,
            "combined_story_srt_exists": combined_srt.exists(),
            "combined_story_json_exists": combined_json.exists(),
            "codex_input_packet_exists": packet_path.exists(),
            "final_status": "success",
        },
    )
    print("claw_prepare_packet: success")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(1)




