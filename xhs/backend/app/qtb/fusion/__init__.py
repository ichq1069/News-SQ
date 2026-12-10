"""QTB 融合层（P2）。

目标：把原先「SQ → STB HTTP」的跨进程调用改为进程内 service 调用，并在切换前
以影子模式旁路记录差异，建设期不影响既有 legacy 行为。

模块：
- ``state``       运行模式读取（legacy / shadow / primary）
- ``media_base``  统一媒体基址与去重键（兼容旧 URL）
- ``shadow``      影子记录写入与差异聚合（落 ``fusion_shadow_logs``）
- ``client``      进程内 STB service 调用封装（推送 / 相册列表 / 统计）
"""
