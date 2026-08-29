# -*- coding: utf-8 -*-
"""
ComfyUI 输出目录自动整理工具
=============================
按「日期 / 文件属性(图片视频音频) / 工作流」三级结构整理散落在根目录的文件。

规则:
  1. 只处理 COMFY-output 根目录下的【散落文件】，绝不触碰已有的子目录（WAN、audio 等）。
  2. 日期取文件修改时间 -> 2026-08
  3. 文件属性按扩展名 -> 图片 / 视频 / 音频 / 3D模型 / 压缩包 / 其他
  4. 工作流: PNG 从内嵌元数据(prompt)中读取模型名归类; MP4 尝试用同名 PNG 的元数据;
     3D 模型(glb/obj 等)按文件名关键词(Hy3D/TRELLIS/TripoSR 等)归类;
     都没有则按文件名关键词(AnimateDiff 等)猜测, 仍无法判断归入「未识别」。
  5. 默认 DRY-RUN 只预览; 加 --execute 才真正移动。
  6. 每次执行写入 move_log_*.csv, 支持 --undo 回滚。

用法:
  python comfy_organize.py            # 预览(dry-run)
  python comfy_organize.py --execute  # 实际移动
  python comfy_organize.py --undo <日志文件>  # 按日志回滚
"""

import argparse
import csv
import json
import re
import shutil
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(r"F:\COMFY\COMFY-output")
TARGET = ROOT / "_归档"
LOG_DIR = ROOT / "_整理日志"

# ---------------- 类型规则 ----------------
TYPE_BY_EXT = [
    ("图片", {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}),
    ("视频", {".mp4", ".webm", ".mkv", ".mov", ".avi", ".gif"}),
    ("音频", {".mp3", ".wav", ".flac", ".ogg", ".m4a"}),
    ("3D模型", {".glb", ".gltf", ".obj", ".ply", ".stl", ".3mf", ".dae", ".fbx",
                ".usd", ".usda", ".usdc", ".usdz", ".splat", ".ksplat"}),
    ("压缩包", {".7z", ".zip", ".rar", ".tar", ".gz"}),
]

# ---------------- 工作流识别规则 ----------------
# (家族名, 关键词列表) —— 对元数据中所有模型/加载器文件名做小写子串匹配, 按顺序取第一个命中
WORKFLOW_RULES = [
    ("Z-Image",       ["z_image", "zimage", "zit/", "zit\\"]),
    ("Qwen-Image",    ["qwen"]),
    ("Flux",          ["flux"]),
    ("Ideogram",      ["ideogram"]),
    ("SDXL",          ["sd_xl", "sdxl"]),
    ("SD1.5",         ["sd1.5", "sd1_5", "v1-5"]),
    ("WAN",           ["wan2", "wan_"]),
    ("LTX",           ["ltx"]),
    ("Hunyuan",       ["hunyuan"]),
    ("MiniMax",       ["minimax"]),
    ("AnimateDiff",   ["animatediff"]),
    ("Krea",          ["krea"]),
]

# 文件名关键词兜底（无元数据时）
NAME_HINTS = [
    ("Hunyuan3D", "hy3d"),
    ("Hunyuan3D", "hunyuan3d"),
    ("TRELLIS", "trellis"),
    ("TripoSR", "tripo"),
    ("AnimateDiff", "animatediff"),
    ("MiniMax", "minimax"),
    ("WAN", "wan"),
    ("LTX", "ltx"),
]

META_KEYS = ("ckpt_name", "unet_name", "model_name", "lora_name", "model_path")


def classify_type(path: Path) -> str:
    ext = path.suffix.lower()
    for name, exts in TYPE_BY_EXT:
        if ext in exts:
            return name
    return "其他"


def extract_workflow_from_png(path: Path) -> str:
    """从 PNG 内嵌的 ComfyUI prompt 元数据中识别工作流家族。"""
    try:
        from PIL import Image
        img = Image.open(path)
        text = getattr(img, "text", None)
        if not text or "prompt" not in text:
            img.close()
            return ""
        prompt = json.loads(text["prompt"])
        img.close()
        names = []
        for node in prompt.values():
            if not isinstance(node, dict):
                continue
            inputs = node.get("inputs", {}) or {}
            for key in META_KEYS:
                if key in inputs and isinstance(inputs[key], str):
                    names.append(inputs[key].lower())
        blob = " ".join(names)
        for family, keywords in WORKFLOW_RULES:
            if any(k in blob for k in keywords):
                return family
        return ""
    except Exception:
        return ""


def classify_workflow(path: Path) -> str:
    """图片读元数据; 其他文件先找同名 png 借用其分类, 再退回文件名猜测。"""
    if path.suffix.lower() == ".png":
        wf = extract_workflow_from_png(path)
        if wf:
            return wf
    # 视频等: 尝试同名 png
    stem = path.stem
    for png_ext in (".png",):
        sibling = path.with_name(stem + png_ext)
        if sibling.exists():
            wf = extract_workflow_from_png(sibling)
            if wf:
                return wf
        # AnimateDiff_00002-audio.mp4 -> AnimateDiff_00002
        m = re.match(r"^(.*)-\d+$", stem)
        if m and path.with_name(m.group(1) + png_ext).exists():
            wf = extract_workflow_from_png(path.with_name(m.group(1) + png_ext))
            if wf:
                return wf
    lower = path.name.lower()
    for family, kw in NAME_HINTS:
        if kw in lower:
            return family
    return "未识别"


def sanitize(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|]+', "_", name).strip(" .") or "_"


def plan_moves():
    """生成 (源文件, 目标文件, 日期, 类型, 工作流) 列表。"""
    plans = []
    for path in sorted(ROOT.iterdir()):
        if not path.is_file():
            continue  # 跳过子目录
        if path.name.startswith(("move_log", "comfy_organize")):
            continue
        mtime = datetime.fromtimestamp(path.stat().st_mtime)
        date_dir = mtime.strftime("%Y-%m")
        ftype = classify_type(path)
        need_wf = ftype in ("图片", "视频", "3D模型")
        workflow = classify_workflow(path) if need_wf else "未识别"
        dest_dir = TARGET / date_dir / ftype / sanitize(workflow) if workflow != "未识别" \
            else TARGET / date_dir / ftype
        dest = dest_dir / path.name
        # 重名冲突处理
        if dest.exists():
            dest = dest_dir / f"{path.stem}_{mtime.strftime('%Y%m%d%H%M%S')}{path.suffix}"
        plans.append((path, dest, date_dir, ftype, workflow))
    return plans


def unique_dest(dest: Path) -> Path:
    """执行时再次兜底防覆盖。"""
    if not dest.exists():
        return dest
    i = 1
    while True:
        cand = dest.with_name(f"{dest.stem}_{i}{dest.suffix}")
        if not cand.exists():
            return cand
        i += 1


def run(dry_run: bool):
    plans = plan_moves()
    if not plans:
        print("根目录没有需要整理的散落文件。")
        return

    stats = Counter()
    for _, _, date_dir, ftype, wf in plans:
        stats[f"{date_dir}/{ftype}/{wf}"] += 1

    print(f"共 {len(plans)} 个文件待整理，目标结构: _归档/年-月/属性/工作流/\n")
    for key in sorted(stats):
        print(f"  {stats[key]:>5}  {key}")

    if dry_run:
        print("\n[DRY-RUN 预览模式] 未移动任何文件。确认无误后执行:")
        print("  python comfy_organize.py --execute")
        return

    # 实际执行
    LOG_DIR.mkdir(exist_ok=True)
    log_file = LOG_DIR / f"move_log_{datetime.now():%Y%m%d_%H%M%S}.csv"
    done = 0
    with open(log_file, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(["src", "dst"])
        for src, dest, *_ in plans:
            try:
                dest_final = unique_dest(dest)
                dest_final.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(src), str(dest_final))
                writer.writerow([str(src), str(dest_final)])
                done += 1
            except Exception as e:
                print(f"  失败: {src.name} -> {e}", file=sys.stderr)
    print(f"\n完成: 移动 {done}/{len(plans)} 个文件。日志: {log_file}")
    print(f"回滚命令: python comfy_organize.py --undo \"{log_file}\"")


def undo(log_file: str):
    """按日志反向移动，回滚上次整理。"""
    log = Path(log_file)
    if not log.exists():
        print(f"日志不存在: {log}")
        return
    n = 0
    with open(log, encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    for row in reversed(rows):
        src, dst = Path(row["dst"]), Path(row["src"])
        try:
            if src.exists():
                src.parent.parent  # noqa
                ROOT.mkdir(parents=True, exist_ok=True)
                if dst.exists():
                    print(f"  跳过(原位置已有同名): {dst.name}")
                    continue
                shutil.move(str(src), str(dst))
                n += 1
        except Exception as e:
            print(f"  回滚失败: {src} -> {e}", file=sys.stderr)
    print(f"回滚完成: {n}/{len(rows)}。")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="ComfyUI 输出目录整理工具")
    ap.add_argument("--execute", action="store_true", help="实际移动文件(默认仅预览)")
    ap.add_argument("--undo", metavar="LOG", help="按日志文件回滚")
    args = ap.parse_args()
    if args.undo:
        undo(args.undo)
    else:
        run(dry_run=not args.execute)
