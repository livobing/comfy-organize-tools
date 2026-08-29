# -*- coding: utf-8 -*-
"""
comfyui-organized-output-media
==============================
保存即归档(视频/音频): 保存瞬间自动按  年-月/视频|音频/工作流名/  落盘子目录。

节点(V3 API):
  SaveVideoOrganized  保存视频(自动归档) —— 存入 输出目录/年-月/视频/工作流名/
  SaveAudioOrganized  保存音频(自动归档) —— 存入 输出目录/年-月/音频/工作流名/ (MP3)
工作流名自动从当前工作流加载的模型中识别(与图片版插件、comfy_organize.py 规则一致),
也可手动指定。
"""

import re
import time

from comfy_api.latest import ComfyExtension, io, ui, Input, Types
from comfy_extras.nodes_video import SaveVideo
from comfy_extras.nodes_audio import SaveAudioMP3

# (家族名, 关键词) —— 与 comfyui-organized-output / comfy_organize.py 保持一致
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

META_KEYS = (
    "ckpt_name", "unet_name", "model_name", "lora_name",
    "model_path", "gguf_name", "model_file", "checkpoint",
)

CATEGORY = "整理输出"
UNKNOWN = "未识别"


def _sanitize(name: str) -> str:
    name = re.sub(r'[\\/:*?"<>|]+', "_", str(name)).strip(" .")
    return name or UNKNOWN


def detect_workflow(prompt) -> str:
    """从当前工作流的 prompt 数据中识别模型家族。"""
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
    first = names[0].rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    stem = re.sub(r"\.(safetensors|gguf|ckpt|pt|bin)$", "", first)
    return _sanitize(stem)[:40] if stem else ""


class SaveVideoOrganized(SaveVideo):
    """保存视频并自动归档到 年-月/视频/工作流名/ 子目录。"""

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="SaveVideoOrganized",
            search_aliases=["save video organized", "视频归档", "整理输出", "自动归档"],
            display_name="保存视频(自动归档)",
            category=CATEGORY,
            description=(
                "保存视频并自动归档: 按 年-月/视频/工作流名 三级子目录落盘, "
                "工作流名自动从本工作流加载的模型中识别。"
            ),
            inputs=[
                io.Video.Input("video", tooltip="要保存的视频。"),
                io.String.Input(
                    "filename_prefix", default="ComfyUI",
                    tooltip="文件名前缀(不含目录部分)。",
                ),
                io.String.Input(
                    "workflow_name", default="",
                    tooltip="工作流/目录名。留空=自动识别(读取本工作流加载的模型名)。",
                ),
                io.Combo.Input(
                    "format", options=Types.VideoContainer.as_input(), default="auto",
                    tooltip="保存的视频容器格式。",
                ),
                io.DynamicCombo.Input(
                    "codec",
                    options=[
                        io.DynamicCombo.Option("auto", []),
                        io.DynamicCombo.Option(
                            "h264",
                            [
                                io.DynamicCombo.Input(
                                    "encoding",
                                    display_name="encoding mode",
                                    options=[
                                        io.DynamicCombo.Option("auto", []),
                                        io.DynamicCombo.Option(
                                            "re-encode",
                                            [io.Float.Input(
                                                "crf", default=23.0, min=0.0, max=51.0, step=1.0,
                                                tooltip="Lower values produce higher quality and larger files.",
                                            )],
                                        ),
                                    ],
                                    optional=True,
                                    tooltip="Automatic preserves compatible H.264 streams. Re-encode applies a custom CRF.",
                                ),
                            ],
                        ),
                    ],
                    tooltip="The codec to use for the video.",
                ),
            ],
            hidden=[io.Hidden.prompt, io.Hidden.extra_pnginfo],
            is_output_node=True,
            outputs=[io.Video.Output("video")],
        )

    @classmethod
    def execute(cls, video: Input.Video, filename_prefix: str, workflow_name: str,
                format: str, codec: io.DynamicCombo.Type) -> io.NodeOutput:
        wf = str(workflow_name or "").strip()
        if not wf:
            wf = detect_workflow(getattr(cls.hidden, "prompt", None)) or UNKNOWN
        new_prefix = "{}/视频/{}/{}".format(
            time.strftime("%Y-%m"), _sanitize(wf), filename_prefix
        )
        return super().execute(
            video=video, filename_prefix=new_prefix, format=format, codec=codec
        )


class SaveAudioOrganized(SaveAudioMP3):
    """保存音频(MP3)并自动归档到 年-月/音频/工作流名/ 子目录。"""

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="SaveAudioOrganized",
            search_aliases=["save audio organized", "音频归档", "整理输出", "自动归档"],
            display_name="保存音频(自动归档)",
            category=CATEGORY,
            description=(
                "保存音频(MP3)并自动归档: 按 年-月/音频/工作流名 三级子目录落盘, "
                "工作流名自动从本工作流加载的模型中识别。"
            ),
            inputs=[
                io.Audio.Input("audio", tooltip="要保存的音频。"),
                io.String.Input(
                    "filename_prefix", default="ComfyUI",
                    tooltip="文件名前缀(不含目录部分)。",
                ),
                io.String.Input(
                    "workflow_name", default="",
                    tooltip="工作流/目录名。留空=自动识别(读取本工作流加载的模型名)。",
                ),
                io.Combo.Input("quality", options=["V0", "128k", "320k"], default="V0"),
            ],
            hidden=[io.Hidden.prompt, io.Hidden.extra_pnginfo],
            is_output_node=True,
            outputs=[io.Audio.Output("audio")],
        )

    @classmethod
    def execute(cls, audio, filename_prefix="ComfyUI", workflow_name="", quality="V0") -> io.NodeOutput:
        if audio is None:
            raise ValueError("SaveAudioOrganized: input audio is None (source video may have no audio track).")
        wf = str(workflow_name or "").strip()
        if not wf:
            wf = detect_workflow(getattr(cls.hidden, "prompt", None)) or UNKNOWN
        new_prefix = "{}/音频/{}/{}".format(
            time.strftime("%Y-%m"), _sanitize(wf), filename_prefix
        )
        return super().execute(
            audio=audio, filename_prefix=new_prefix, quality=quality
        )


class OrganizedOutputMediaExtension(ComfyExtension):
    async def get_node_list(self):
        return [SaveVideoOrganized, SaveAudioOrganized]


def comfy_entrypoint():
    return OrganizedOutputMediaExtension()
