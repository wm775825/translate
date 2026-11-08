# 第十五卷地图2、3原图保存及英文标签技术核验

本记录仅核验原书物理77、79页的地图源图、可逆提取和英文标签，不是翻译、中文校订或全卷地图学复审。不改变原PDF、译文、翻译进度或历史报告。源PDF为 `15 中华人民共和国下册（英文原书·缺第1章）.pdf`，SHA256为 `786f8b295c7c1984d8ab08e90ab83e1bb69dec938c70464731e5537bfbb26b53`。

## 原压缩流及正式源图

两页的 `/Im0` 均为 `/CCITTFaxDecode`、`/DeviceGray`、1 bit，`/K=-1`；不是JPEG。保存为TIFF容器：仅由 `pypdf.filters.CCITTFaxDecode.decode` 添加头部，不重采样、不重新压缩，也不转换为JPEG。用Pillow重新打开，核对尺寸、黑白像素、压缩标签4和实际StripOffsets/StripByteCounts，并从TIFF切出strip与源XObject的 `_data` 逐字节比较。两幅均完全相同。

|项目|地图2|地图3|
|---|---|---|
|源PDF物理页|77|79|
|目录定位|154|156|
|书中位置范围|154—155|156—157|
|图像内实际可见页码|52、53|54、55|
|像素尺寸|3379×2711|3335×2697|
|TIFF字节数|45442|45085|
|原压缩流字节数|45334|44977|
|原压缩流及TIFF strip SHA256|86bc74eb3c449796f83a6874dee1617d673fea16791be8ad9dad66c030e951ef|3be4ec33b0128cb8007306f50034e3c1709c1087fa8632729bea80e719848d20|
|TIFF SHA256|43fb194ac3f85a441fa4d740ac79958a8528d070205b5ef6f78c8e6149d20c07|60647d0074725f12ecfce7d361b41b088c147fec45c87743cf7939ba72263abb|

正式源图为 `第十五卷/assets/map-02-source-p077.tiff` 和 `第十五卷/assets/map-03-source-p079.tiff`。来源清单分别为 `data/volume15/map-02-source.json`、`data/volume15/map-03-source.json`。新脚本 `scripts/extract_volume15_maps23.py` 遇到已有且字节不同的输出会拒绝覆盖。物理76、78是地图前的空白占位：图像流各339字节，提取文本仅版权页脚；本轮没有把它们作为地图正文处理。

图像内的页码已经查看底部原像素裁片确认，与目录定位分开记录。不能将52、53、54、55静默改为154—157，也不能据这些图内页码推导整卷偏移。差异原因在本轮未作推测。

## 英文标签与源图异常

清晰英文标签记录在 `data/volume15/map-02-english-labels.json`、`data/volume15/map-03-english-labels.json`，未翻译中文。仅合并字母间距和显示换行；保留图2 `Ching-`／`kang-shan`、图3 `Jing-`／`gangshan` 的可见连字符。没有查外部资料，没有用今名或另一幅地图反向补字。

地图2所列标签未发现必须保留为不确定的项；这不等于宣称原图本身没有地图学或拼写问题。

地图3下列字形由本代理及另一技术复核代理分别实际查看原像素裁片后记录为可见残片或待核，不列作已逐字读清的完整名称：

- 主图城市仅见 `Chengd`；图例另有完整、清楚的 `Chengdu`。
- 下方省名只见 `SICHAN`，未见H与A间的U。
- `Guiyang` 下方省名近 `SUIZHOU`，首字形异常；未替换成地理上预期的拼写。
- `Hanoi`、`Haiphong` 上方国名只清楚见 `IETNAM`，未补首字。
- `Ulan Bator` 下方国名中G后的字母与G贴近、近D形，以 `MONG?LIA` 留待核。
- `NINGXIA-HUI` 主体可辨，旁边自治区域缩写与边界／城标重叠，未补为完整清晰的A.R.。

`Xian` 无可见撇号，`Luda` 无可见变音符，保留图面拼写。`Lhasa`、`Kunming` 后黑块是独立城标。

## 实际视觉范围

已经实际查看既有完整页渲染 `tmp/volume15/main-visual/p-77.png`、`p-79.png`，以及本轮两幅图各NW、NE、SW、SE四张原像素裁片和各一张底部页码裁片。还实际查看图3三张较小原像素裁片：`map-03-ningxia-inner-mongolia-native-crop.png`、`map-03-source-label-anomalies-native-crop.png`、`map-03-mongolia-native-crop.png`。裁片均在同目录，均不重采样；查看工具对较大裁片的显示可能缩小，较小裁片用于字形确认。

TIFF本体已由Pillow重新打开并进行尺寸、像素及strip核验；本记录不把程序打开等同于整图人工看图。实际看图文件路径完整列在两个英文标签JSON的 `actually_viewed` 字段。
