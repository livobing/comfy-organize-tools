# -*- coding: utf-8 -*-
"""
comfyui-organized-output
========================
保存即归档: 图片保存时自动按  年-月/图片/工作流名/  落盘子目录。

节点:
  SaveImageOrganized  保存图片(自动归档) —— 保存瞬间从工作流数据(prompt)中
                      识别模型家族(Z-Image / Qwen-Image / Flux / SDXL ...),
                      写入 输出目录/年-月/图片/工作流名/xxx.png,
                      并在 PNG 元数据中附加 workflow_family 字段。
  GetWorkflowName     获取工作流名称 —— 输出识别出的工作流名(STRING),
                      可接到视频/音频等任意支持文件名前缀的保存节点上。
  Archive3DModel      归档3D模型(自动归档) —— 接 Hunyuan3D/TRELLIS 等 3D
                      生成节点输出的文件路径, 自动移动到
                      输出目录/年-月/3D模型/工作流名/ 下。
"""

import json
import re
import shutil
import time
from pathlib import Path

from nodes import SaveImage

# (家族名, 关键词) —— 对工作流中所有模型/加载器文件名做小写子串匹配, 顺序优先
WORKFLOW_RULES = [
    ("Z-Image",     ["z_image", "zimage", "zit/"]),
    ("Qwen-Image",  ["qwen"]),
    ("Flux",        ["flux"]),
    ("Ideogram",    ["ideogram"]),
    ("SDXL",        ["sd_xl", "sdxl"]),
    ("SD1.5",       ["sd1.5", "sd1_5", "v1-5"]),
    ("WAN",         ["wan2", "wan_"]),
    ("LTX",         ["ltx"]),
    ("Hunyuan",     ["hunyuan"]),
    ("MiniMax",     ["minimax"]),
    ("AnimateDiff", ["animatediff"]),
    ("Krea",        ["krea"]),
]

# prompt 节点 inputs 中表示模型文件路径的字段名
META_KEYS = (
    "ckpt_name", "unet_name", "model_name", "lora_name",
    "model_path", "gguf_name", "model_file", "checkpoint",
)

CATEGORY = "整理输出"
UNKNOWN = "未识别"

# 3D 生成节点 class_type 关键词 (小写子串匹配)
CLASS_HINTS_3D = [
    ("Hunyuan3D",    ["hy3d", "hunyuan3d"]),
    ("TRELLIS",      ["trellis"]),
    ("TripoSR",      ["triposr", "tripo"]),
    ("Zero123",      ["zero123"]),
    ("StableFast3D", ["stablefast3d", "sf3d"]),
    ("InstantMesh",  ["instantmesh"]),
    ("Unique3D",     ["unique3d"]),
    ("LGM",          ["lgm3d", "large_multiview"]),
    ("Meshy",        ["meshy"]),
]

# 归档子目录中 3D 文件的属性名
MEDIA_TYPE_3D = "3D模型"


def _sanitize(name: str) -> str:
    name = re.sub(r'[\\/:*?"<>|]+', "_", str(name)).strip(" .")
    return name or UNKNOWN


def detect_workflow(prompt) -> str:
    """从当前工作流的 prompt 数据中识别模型家族。prompt: {node_id: {class_type, inputs}}"""
    if not isinstance(prompt, dict):
        return ""
    names = []
    for node in prompt.values():
        if not isinstance(node, dict):
            continue
        inputs = node.get("inputs")
        if not isinstance(inputs, dict):
            continue
        for key in META_KEYS:
            val = inputs.get(key)
            if isinstance(val, str):
                names.append(val.lower())
    if not names:
        return ""
    blob = " ".join(names)
    for family, keywords in WORKFLOW_RULES:
        if any(k in blob for k in keywords):
            return family
    # 兜底: 取第一个模型文件名(去扩展名)作为工作流名, 便于人工归类
    first = names[0].rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    stem = re.sub(r"\.(safetensors|gguf|ckpt|pt|bin)$", "", first)
    return _sanitize(stem)[:40] if stem else ""


def detect_workflow_3d(prompt) -> str:
    """识别 3D 生成工作流: 先按节点 class_type 判断(Hy3D/TRELLIS/TripoSR...),
    命中不了再退回普通模型名识别。"""
    if isinstance(prompt, dict):
        class_types = []
        for node in prompt.values():
            if isinstance(node, dict):
                class_types.append(str(node.get("class_type", "")))
        blob = " ".join(class_types).lower()
        if blob:
            for family, keywords in CLASS_HINTS_3D:
                if any(k in blob for k in keywords):
                    return family
    return detect_workflow(prompt)


class SaveImageOrganized(SaveImage):
    """保存图片并自动归档到 年-月/图片/工作流名/ 子目录。"""

    @classmethod
    def INPUT_TYPES(s):
        return {
            "required": {
                "images": ("IMAGE", {"tooltip": "要保存的图片。"}),
                "filename_prefix": ("STRING", {
                    "default": "ComfyUI",
                    "tooltip": "文件名前缀(不含目录部分)。",
                }),
                "workflow_name": ("STRING", {
                    "default": "",
                    "tooltip": "工作流/目录名。留空=自动识别(读取本工作流加载的模型名, 如 Z-Image、Qwen-Image、Flux 等)。",
                }),
            },
            "hidden": {
                "prompt": "PROMPT", "extra_pnginfo": "EXTRA_PNGINFO",
            },
        }

    RETURN_TYPES = ("IMAGE",)
    RETURN_NAMES = ("images",)
    FUNCTION = "save_images"
    OUTPUT_NODE = True
    CATEGORY = CATEGORY
    DESCRIPTION = (
        "保存图片并自动归档: 按 年-月/图片/工作流名 三级子目录落盘, "
        "工作流名自动从本工作流加载的模型中识别。"
    )
    SEARCH_ALIASES = ["save", "save image", "归档保存", "自动归档", "整理输出", "organized save"]

    def save_images(self, images, filename_prefix="ComfyUI", workflow_name="",
                    prompt=None, extra_pnginfo=None):
        wf = str(workflow_name or "").strip()
        if not wf:
            wf = detect_workflow(prompt) or UNKNOWN
        sub_dir = "{}/图片/{}".format(time.strftime("%Y-%m"), _sanitize(wf))
        new_prefix = "{}/{}".format(sub_dir, filename_prefix)

        # 在 PNG 元数据中附加工作流家族标记, 便于外部工具二次整理
        extra = dict(extra_pnginfo) if isinstance(extra_pnginfo, dict) else {}
        extra["workflow_family"] = wf

        results = super().save_images(
            images, new_prefix, prompt=prompt, extra_pnginfo=extra
        )
        # 在界面预览的子目录信息前加上完整相对路径, 方便确认落盘位置
        return results


class GetWorkflowName:
    """输出当前工作流识别出的模型家族名(STRING), 可接到任意保存节点的文件名前缀上。"""

    @classmethod
    def INPUT_TYPES(s):
        return {
            "required": {},
            "hidden": {"prompt": "PROMPT"},
        }

    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("workflow_name",)
    FUNCTION = "get_name"
    CATEGORY = CATEGORY
    DESCRIPTION = "自动识别当前工作流使用的模型家族(Z-Image/Qwen-Image/Flux等), 输出为字符串。"
    SEARCH_ALIASES = ["workflow name", "工作流名", "模型识别", "model family"]

    def get_name(self, prompt=None):
        return (detect_workflow(prompt) or UNKNOWN,)


class Archive3DModel:
    """把 3D 生成节点输出的模型文件(glb/obj/ply...)自动归档到 年-月/3D模型/工作流名/ 下。

    用法: 将 Hunyuan3D 的 Hy3DExportMesh 等节点输出的 glb_path(STRING) 接到本节点
    的 file_path 输入即可; 相对路径按 ComfyUI 输出目录解析。
    """

    @classmethod
    def INPUT_TYPES(s):
        return {
            "required": {
                "file_path": ("STRING", {
                    "tooltip": "3D 模型文件路径。接 Hy3DExportMesh 等节点的路径输出; 相对路径按输出目录解析。",
                }),
                "delete_original": ("BOOLEAN", {
                    "default": True,
                    "tooltip": "True=移动(原文件删除); False=复制(保留原文件)。",
                }),
                "workflow_name": ("STRING", {
                    "default": "",
                    "tooltip": "工作流/目录名。留空=自动识别(按节点类型判断 Hunyuan3D/TRELLIS/TripoSR 等)。",
                }),
            },
            "hidden": {"prompt": "PROMPT"},
        }

    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("file_path",)
    FUNCTION = "archive"
    OUTPUT_NODE = True
    CATEGORY = CATEGORY
    DESCRIPTION = (
        "归档3D模型: 把 3D 生成节点(Hunyuan3D/TRELLIS 等)输出的 glb/obj/ply 文件"
        "自动移动到 年-月/3D模型/工作流名/ 子目录, 工作流名自动识别。"
    )
    SEARCH_ALIASES = ["3d", "glb", "mesh", "归档3d", "3d模型", "mesh archive"]

    def archive(self, file_path, delete_original=True, workflow_name="", prompt=None):
        import folder_paths

        raw = str(file_path or "").strip().strip('"')
        if not raw:
            return ("",)
        path = Path(raw)
        if not path.is_absolute():
            path = Path(folder_paths.get_output_directory()) / path
        if not path.is_file():
            # 找不到文件时不报错中断, 原样返回路径
            return (raw,)

        wf = str(workflow_name or "").strip()
        if not wf:
            wf = detect_workflow_3d(prompt) or UNKNOWN
        wf = _sanitize(wf)

        sub_dir = Path(folder_paths.get_output_directory()) / time.strftime("%Y-%m") / MEDIA_TYPE_3D / wf
        sub_dir.mkdir(parents=True, exist_ok=True)
        dest = sub_dir / path.name
        if dest.exists():
            dest = sub_dir / "{}_{}{}".format(path.stem, int(time.time() * 1000) % 1000000, path.suffix)

        if delete_original:
            shutil.move(str(path), str(dest))
        else:
            shutil.copy2(str(path), str(dest))

        rel = Path(time.strftime("%Y-%m")) / MEDIA_TYPE_3D / wf / dest.name
        return (str(rel).replace("\\", "/"),)


NODE_CLASS_MAPPINGS = {
    "SaveImageOrganized": SaveImageOrganized,
    "GetWorkflowName": GetWorkflowName,
    "Archive3DModel": Archive3DModel,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "SaveImageOrganized": "保存图片(自动归档)",
    "GetWorkflowName": "获取工作流名(自动识别)",
    "Archive3DModel": "归档3D模型(自动归档)",
}
