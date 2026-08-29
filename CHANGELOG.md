# 变更日志 (Changelog)

本项目所有重要变更都记录在此文件中。
格式基于 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，版本号遵循 [语义化版本](https://semver.org/lang/zh-CN/)。

## [1.1.0] - 2026-08-29

### 新增

- **插件新节点「归档3D模型(自动归档)」**（comfyui-organized-output 包，分类：整理输出）
  - 接收 3D 导出节点（如 Hunyuan3DWrapper 的 `Hy3DExportMesh`）输出的文件路径，自动归档至 `年-月/3D模型/工作流名/`
  - 3D 工作流识别规则：按节点类型判断（Hy3D→Hunyuan3D、Trellis→TRELLIS、TripoSR 等 9 个家族），识别失败时退回通用模型名识别
  - `delete_original` 开关：默认移动文件，设为 False 则复制
  - 容错设计：文件不存在时不报错、不中断工作流
- **整理脚本支持 3D 模型文件归类**
  - 新增 14 种 3D 扩展名识别：glb / gltf / obj / ply / stl / 3mf / dae / fbx / usd / usdz / usda / usdc / usdc / abc
  - 文件名关键词兜底：Hy3D / TRELLIS / TripoSR / Hunyuan3D 等

### 变更

- 插件识别函数重构：新增 `detect_workflow_3d()`，与原 `detect_workflow()` 分工明确（3D 节点优先、图片工作流退回模型识别）

## [1.0.1] - 2026-08-23

### 变更

- `comfy_organize.bat` 通用化：改用 PATH 中的 python 和相对路径，去除硬编码的本机绝对路径，其他用户开箱即用

## [1.0.0] - 2026-08-23

### 首次发布

- **批量归档脚本 `comfy_organize.py`**
  - 扫描 ComfyUI 输出目录根目录散落文件，按 `年-月/文件属性/工作流名/` 三级结构归档
  - 图片工作流识别：直接读取 PNG 内嵌元数据（prompt），按模型名归类（Z-Image / Qwen-Image / Flux / SDXL / SD1.5 / WAN / MiniMax 等，识别率约 90%）
  - MP4 自动借用同名 PNG 的元数据配对归类
  - 三种运行模式：预览（默认，不动文件）/ 执行（`--execute`）/ 回滚（`--undo 日志文件`）
  - 安全设计：只处理根目录散落文件、跳过所有子目录；重名自动加时间戳后缀绝不覆盖；每次移动写入 CSV 日志，可完整撤销
- **图片归档插件 `comfyui-organized-output`**（V1 API）
  - 节点「保存图片(自动归档)」：替代原版 SaveImage，保存瞬间从工作流数据（隐藏输入 PROMPT）自动识别模型家族，直接落盘 `年-月/图片/工作流名/`，并在 PNG 元数据附加 `workflow_family` 字段
  - 节点「获取工作流名(自动识别)」：输出识别到的模型家族名，可接到任意支持文件名前缀的保存节点上
  - 零第三方依赖，纯标准库
- **视频/音频归档插件 `comfyui-organized-output-media`**（V3 API，独立包）
  - 节点「保存视频(自动归档)」：子类化内置 SaveVideo，完整继承格式/编码器选项，归档至 `年-月/视频/工作流名/`
  - 节点「保存音频(自动归档)」：MP3 保存（V0 / 128k / 320k），归档至 `年-月/音频/工作流名/`
- 项目基础设施：README.md（完整双语使用说明）、MIT LICENSE、.gitignore

---

## 版本说明

- **主版本号**：节点 API 发生不兼容变更
- **次版本号**：新增节点或新增文件类型支持（向下兼容）
- **修订号**：Bug 修复、脚本调整等不影响功能面的变更
