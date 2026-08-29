# ComfyUI Output Organizer / ComfyUI 输出目录自动整理工具

一套针对 ComfyUI 输出目录的「源头归档 + 事后兜底」整理方案：

1. **自定义节点插件**：保存图片/视频/音频的瞬间，自动按 `年-月/属性/工作流名/` 归档落盘（治本）
2. **归档脚本**：把已经散落在输出目录根目录的历史文件批量归档，支持预览、执行、回滚（治标，兜底）

两者使用同一套工作流识别规则（从 ComfyUI 元数据中的模型名判断模型家族），归档结果完全一致。

## 目录结构

```
comfy-organize-tools/
├── comfy_organize.py                  # 手动/定时归档脚本（无需 ComfyUI 运行）
├── comfy_organize.bat                 # Windows 一键执行包装
├── comfyui-organized-output/          # 插件：图片归档保存节点（经典 API）
├── comfyui-organized-output-media/    # 插件：视频/音频归档保存节点（V3 API）
├── README.md
└── LICENSE
```

## 归档后的输出目录结构

```
输出目录/
├── 2026-08/
│   ├── 图片/
│   │   ├── Z-Image/…
│   │   ├── Qwen-Image/…
│   │   └── Flux/…
│   ├── 视频/
│   │   └── WAN/…
│   ├── 音频/
│   │   └── MiniMax/…
│   └── 3D模型/
│       └── Hunyuan3D/…
└── _归档/          # 脚本归档的历史散落文件（同样结构）
    └── 2026-08/…
```

## 插件安装

把 `comfyui-organized-output` 和 `comfyui-organized-output-media` 两个文件夹复制到你的 ComfyUI 安装目录：

```
ComfyUI/custom_nodes/
├── comfyui-organized-output/
└── comfyui-organized-output-media/
```

重启 ComfyUI 即可。无任何第三方依赖（脚本读 PNG 元数据需要 Pillow）。

## 插件节点（分类：整理输出）

| 节点名称 | 作用 | 归档位置 |
|---|---|---|
| 保存图片(自动归档) | 替代原版 SaveImage | `年-月/图片/工作流名/` |
| 保存视频(自动归档) | 替代内置 SaveVideo（继承全部格式/编码选项） | `年-月/视频/工作流名/` |
| 保存音频(自动归档) | MP3 保存（V0/128k/320k） | `年-月/音频/工作流名/` |
| 归档3D模型(自动归档) | 接 3D 生成节点输出的文件路径（glb/obj/ply…），自动移动归档 | `年-月/3D模型/工作流名/` |
| 获取工作流名(自动识别) | 输出当前工作流识别到的模型家族名 | — |

### 3D 模型归档

「归档3D模型(自动归档)」用于 Hunyuan3D / TRELLIS / TripoSR 等 3D 生成工作流：

1. 3D 生成节点正常导出文件（如 Hunyuan3DWrapper 的 `Hy3DExportMesh`，输出 `glb_path`）
2. 把 `glb_path` 接到本节点的 `file_path` 输入
3. 运行时自动把文件移动到 `年-月/3D模型/工作流名/`，并返回新路径（可继续接下游节点）

工作流名按节点类型自动识别（Hy3D 节点 → Hunyuan3D，Trellis → TRELLIS 等），留空即可；`delete_original` 设为 False 则改为复制保留原文件。文件不存在时不报错、原样返回路径，不会中断工作流。

归档脚本同样支持 3D：glb/gltf/obj/ply/stl/3mf/dae/fbx/usd/usdz 等扩展名归入「3D模型」类，按文件名关键词（Hy3D/TRELLIS/TripoSR）识别工作流。

工作流识别全自动：节点从 ComfyUI 注入的 `PROMPT` 数据中读取 Checkpoint/UNET/LoRA 等模型加载节点的模型文件名，按关键词规则表（`WORKFLOW_RULES`）匹配模型家族。也可在节点上手动指定工作流名，留空即自动识别。

支持识别的模型家族（节选）：Z-Image、Qwen-Image、Flux、SDXL、SD1.5、SD3/3.5、WAN、LTXV、MiniMax、AnimateDiff、HunyuanVideo、CogVideoX、Ideogram 等。新模型只需在 `nodes.py` 的 `WORKFLOW_RULES` 中加一行 `("家族名", ["模型文件名关键词"])`。

## 归档脚本使用

```bash
# 预览（默认，不移动任何文件）
python comfy_organize.py

# 实际执行归档
python comfy_organize.py --execute

# 回滚某次执行（日志在 _归档/_整理日志/ 下）
python comfy_organize.py --undo 归档日志.csv
```

脚本特性：

- 只处理输出目录**根目录**的散落文件，已有的子目录一律不碰
- 归档目标为 `_归档/年-月/属性/工作流/`
- 每次执行写入 CSV 移动日志，可完整回滚
- 重名文件自动加时间戳后缀，绝不覆盖
- PNG 从内嵌元数据识别工作流；MP4 自动借用同名 PNG 的元数据配对归类
- 需要依赖：`pip install Pillow`

定时执行（Windows）：把 `comfy_organize.bat` 放入启动文件夹（`Win+R` → `shell:startup`），或注册任务计划程序，命令参考 bat 内注释。

## 已验证环境

- ComfyUI 0.33.1（Windows）
- Python 3.13 + Pillow

## License

MIT
