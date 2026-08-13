Figurechange 2.9.0 - Windows / macOS 双平台 SVG、PDF 矢量颜色、自由拼图、渐变、文字与线宽编辑器

重要说明
- 2.9.0 仍然是 Python 版本，不是免 Python 独立程序。
- 必须先完整解压发布 ZIP，再运行解压后 Figurechange 文件夹内的启动器。不要在压缩包预览窗口中直接双击。
- 首次启动会在本文件夹建立 .figurechange-venv，只供 Figurechange 使用，不修改系统 Python。
- PyMuPDF 已按 Windows x64 和 macOS Apple Silicon 随包提供，安装全程离线，不访问 PyPI。
- 2.9.0 已移除 Windows/macOS 静默启动与后台 App，只保留会显示诊断信息的启动窗口。
- 与 2.7.0 相比，编辑器及源代码总体积只增加约 0.2 MiB；发布包体积主要来自四个 PyMuPDF 离线轮子。

Windows 启动
1. 安装 python.org 官方标准 GIL 版 64 位 CPython 3.8-3.14。
2. 完整解压 Figurechange 发布 ZIP。
3. 双击“Start_Figurechange.cmd”，并在编辑期间保留命令窗口。浏览器会自动打开。
4. 首次运行会自动建立本地环境；安装问题查看 figurechange_install.log，启动问题查看窗口或 figurechange_start.log。
5. 中文文件名“启动Figurechange.cmd”和“安装PDF支持依赖.cmd”仍可使用，它们会转到同一套 ASCII 入口。

macOS 启动
1. 安装 python.org 官方或 Homebrew 的标准 GIL 版 64 位 CPython 3.8-3.14。
2. 请先完整解压 Figurechange 发布 ZIP，不要在压缩包预览中直接运行。
3. 双击“Start_Figurechange_macOS.command”，并在编辑期间保留 Terminal 窗口。浏览器会自动打开。
4. 首次运行会自动建立本地环境；安装问题查看 figurechange_install.log，启动问题查看窗口或 figurechange_start.log。
5. 若 macOS 首次阻止脚本，请按住 Control 点击并选择“打开”。若通过不保留权限的方式传输文件，可重新解压原始 ZIP。

系统要求
- Windows 10/11 x64：标准 GIL 版 64 位 CPython 3.8-3.14；PDF 渐变或嵌入字体导出建议安装 Chrome、Edge、Brave 或 Chromium。
- macOS 仅支持 Apple Silicon arm64：CPython 3.8-3.14；支持 Google Chrome、Microsoft Edge、Chromium 或 Brave Browser。macOS Intel x86_64 不在发布范围内。
- 只支持标准 GIL 版 CPython 3.8-3.14。Python 3.7 及更早版本、自由线程 3.13t/3.14t、调试版 Python、ArcGIS、嵌入式软件或其它程序私带且缺少 venv/ensurepip 的 python.exe 会被主动跳过，不再向其中安装依赖。
- Python 3.8/3.9 已结束官方安全维护，仅为兼容旧电脑而支持；新安装仍推荐 Python 3.10-3.14。
- 安装器按版本离线选择依赖：Python 3.8/3.9 使用 PyMuPDF 1.24.11，Python 3.10-3.14 使用 PyMuPDF 1.27.2.3。
- 若机器上有多个 Python，可设置环境变量 FIGURECHANGE_PYTHON 为希望使用的 python.exe 或 python3 完整路径。
- 若浏览器安装在便携目录或未被自动发现，可设置环境变量 FIGURECHANGE_CHROMIUM 为 Chrome、Edge、Brave 或 Chromium 可执行文件的完整路径。
- 推荐通过启动器打开。若本机服务已经运行，直接打开 figure_palette_mapper.html 也会扫描 8768-8787，并自动连接同版本服务；不会误连旧版端口。
- 启动器默认打开 localhost 地址；服务仍只监听本机回环接口，外部电脑无法访问。内部健康检查和停止命令会绕过 HTTP/HTTPS_PROXY，避免 VPN、代理软件或单位网络策略把本机请求错误转发到代理服务器。

安装与故障日志
- 安装器使用 requirements.txt 的精确版本和 SHA-256，并以 --no-index 从 offline_wheels 安装，不需要网络。
- 安装详情写入 figurechange_install.log。启动服务异常时另写 figurechange_start.log。
- PYTHON_NOT_FOUND_OR_UNSUPPORTED：没有找到合格的标准 GIL 版 64 位 CPython 3.8-3.14，或当前 Python 缺少 venv/ensurepip。Python Launcher 输出的“-3.9-64”等版本列表不会被误当成命令；安装器只接受探测成功后返回的真实解释器路径。
- PACKAGE_INCOMPLETE：发布包没有完整解压，或 requirements.txt、runtime、offline_wheels 等文件缺失。
- PACKAGE_NOT_WRITABLE：当前目录不可写；请移到用户有写权限的文件夹后再运行。
- PACKAGE_PATH_UNSUPPORTED：Windows 文件夹路径过长；请把 Figurechange 移到更靠近磁盘根目录的位置。
- PACKAGE_STORAGE_INSUFFICIENT：可用空间不足 256 MB。
- OFFLINE_WHEEL_MISSING / OFFLINE_WHEEL_HASH_MISMATCH：离线轮子缺失、传输损坏或文件被改动，请重新完整解压。
- VENV_CREATE_FAILED / PIP_BOOTSTRAP_FAILED：Python 安装不完整；请安装 python.org 或 Homebrew 官方 CPython。
- OFFLINE_INSTALL_FAILED：当前系统/架构与离线轮子不匹配，或安全软件拦截安装。
- RUNTIME_VERIFY_FAILED：PyMuPDF 导入或本地 PDF 冒烟测试失败。安装器修复失败时会恢复原来的 .figurechange-venv。
- SETUP_ALREADY_RUNNING：已有另一个安装器进程；等待它结束后重试。
- APP_RUNNING：编辑器仍在使用需要修复的私有环境；先关闭启动器窗口再安装。
- 不要手动运行“python -m pip install -r requirements.txt”；2.9.0 的安装器会选择正确 Python 并完成离线安装。
- 服务锁会通过实例 ID、进程 ID 和健康端点共同验证；重复双击、异常退出残留锁和 Windows PID 复用不会再误报“Figurechange is already running”。
- 启动信息会同时显示在启动窗口并追加写入 figurechange_start.log，便于远程排错。
- “Local service self-check passed”表示 Python 服务本身可用；若默认浏览器没有到达，启动器会自动打开一个临时隔离且不使用代理的 Chromium 本地编辑器窗口。该窗口只加载受 CSP 限制的本机页面，不修改默认浏览器或系统代理；仍失败时会输出 BROWSER_LOOPBACK_UNREACHABLE，并打印 localhost 与 127.0.0.1 两个手动地址。
- 2.9.0 将 HTTP 访问日志改为异步写入；即使启动窗口乱码、终端写入缓慢或安全软件暂时卡住日志文件，请求线程仍会先返回健康检查和编辑器页面。
- LOCAL_SERVICE_SELF_TEST_FAILED 会附带 tcpConnect 与 httpProbe：tcpConnect=false 表示系统或安全软件阻止了 Python 回环连接；tcpConnect=true 但 httpProbe 超时表示连接已建立而 HTTP 处理仍受阻。请把这一整行和 figurechange_start.log 一并反馈。

PDF 文字导入
- 每次导入 PDF 都会选择“嵌入原字体”或“系统字体兼容”。
- 两种模式都保留真实 SVG <text>/<tspan> 文字对象，不把文字转换为路径或轮廓。
- “嵌入原字体”优先提取并内嵌 PDF 中可用的 TrueType/OpenType/Web 字体，适合保持原图外观；未嵌入字体仍保留为文字并使用本机回退字体。
- “系统字体兼容”保留原字体名元数据，并映射到 Arial、Times New Roman、Arial Narrow、宋体等本机字体族，便于 Illustrator 等软件继续编辑。
- ArialMT、Arial-BoldMT、Arial-ItalicMT、Arial-BoldItalicMT 和带六位 PDF 子集前缀的对应名称会统一显示为 Arial；粗体与斜体拆分为独立属性。原 PostScript 名称仍保存在 data-figurechange-pdf-font-family 中，不改文字内容或坐标。
- PDF 已经在源文件中转曲的文字没有字符信息，无法自动还原；本功能保证 Figurechange 不再对仍有字符信息的文字执行转曲。

文字格式编辑
- 点击 A 区中的真实 SVG <text> 或 <tspan> 后，文字工具栏会自动启用；选中标记仅用于屏幕提示，不会写入导出文件。
- 字体可切换为 Arial、Times New Roman、Helvetica、Calibri、Arial Narrow、Microsoft YaHei 或 SimSun，也可恢复导入时的原字体。
- 字号支持小数和键盘输入；输入停顿、回车或失焦后自动应用。
- 调整字号时会同步缩放 PDF/SVG 逐字定位文本的字符坐标、字距和相关文字长度属性，避免放大后字符挤在一起或缩小后间距异常；各行与各段的起始位置保持不变。
- B / I 按钮分别控制粗体和斜体。
- 点击四向移动按钮后，可直接拖动 A 区中的文字对象；按住 Shift 拖动可锁定到单一坐标轴，再次点击按钮可退出移动模式。
- 拖动 PDF/SVG 文字时按其父级矢量坐标计算位移，因此页面缩放、嵌套分组和旋转文字均保持鼠标同步；文字仍保留为可编辑 <text>/<tspan>，不会转曲。
- 每次拖动仅产生一条历史记录，支持撤销和重做；拖回原位或按 Esc 取消不会产生记录。移动只作用于当前拖动的完整 <text> 对象，不受“同字体文字/全部文字”格式范围影响。
- 修改范围可选择“当前文字”“同字体文字”或“全部文字”；PDF 文字内部的 <tspan> 分段会随所属 <text> 标签整体修改，避免只改到标签的一部分。
- “恢复原文字格式”可恢复当前范围的字体、字号、粗体、斜体和原始字符间距；所有文字操作都支持撤销和重做。
- 已转曲为 path 的文字不是文字对象，不能通过文字工具栏修改。

线条粗细编辑
- 点击“线条”进入线条选择模式，再点击 A 区中的 path、line、polyline、polygon、rect、circle、ellipse 或 use 矢量描边对象。
- 可直接输入 0-1000 的 SVG 用户单位线宽，或用加减按钮按 0.1 微调；只修改 stroke-width，不改变描边颜色、透明度、虚线、端点、连接方式、箭头或几何路径。
- 修改范围可选“当前线条”“同线条组”“当前图层”或“全部线条”。L001、L002 等稳定线条组按导入图层和原始线型建立，不会仅因后续线宽数值相同而自动合并。
- “当前线条”或“当前图层”只覆盖原组部分成员时会自动拆分新线条组，避免下一次修改牵连其它面板。
- 原始 stroke-width 属性、父级继承和 CSS 保持不动；编辑器以独立内联覆盖实现修改，“恢复原线宽”会移除覆盖并恢复原线条组。
- 线宽修改、局部分组和恢复均进入同一条撤销/重做历史；屏幕选中高亮不会写入导出文件。
- 本版编辑 SVG 的局部矢量线宽，不会自动加入 vector-effect="non-scaling-stroke"，因此线条仍按原图规则随图层缩放。

自由拼图与图层调整
- 点击 A 区“拼图”进入图层选择模式；首次进入时，当前整张图会无损成为一个可移动图层，不改变其矢量、文字、颜色或渐变内容。
- 点击“添加图”可连续加入一个或多个 SVG/PDF。原“导入”按钮仍用于打开并替换当前文档；拼图模式中拖入文件会作为新图层添加，普通模式中拖入文件仍为打开。
- 多页 PDF 添加时可输入目标页码；使用当前保存的 PDF 文字导入模式，保留可编辑 <text>/<tspan>，不会转曲。
- 直接拖动图层移动；拖动八个圆形手柄缩放，角点默认等比例缩放，按 Shift 可自由改变宽高；拖动上方圆形旋转手柄可自由旋转，按 Shift 吸附到 15°。
- Shift、Ctrl 或 Command 点击可多选。支持复制、删除、旋转 90°、置顶/置底、上移/下移一层、六向对齐、水平/垂直等距分布。
- “画布”按钮会让画布适应全部图层；新加入且尺寸过大的图会自动等比例缩小到当前画布内，不会因原图尺寸大于画布而丢失。
- 快捷键同时兼容 Windows/macOS：Ctrl/Cmd+D 复制，Ctrl/Cmd+A 全选图层，Delete/Backspace 删除，方向键微调，Shift+方向键大步移动，Esc 取消拖动或清除选择。
- 每个图层仍是可编辑 SVG 结构。加入多张图时会自动隔离重复的渐变、裁剪路径、遮罩和符号 ID，避免不同图之间串色；所有图层操作支持撤销/重做。

颜色功能
- 导入 SVG 或 PDF，自动提取矢量填充色、描边色、渐变色标和可编辑渐变。
- A 区放图，B1 以圆形色块显示当前图中的源颜色/渐变，B2 提供 20 套五级目标色板。
- B1 中每个纯色都带稳定的 C001、C002 等颜色组编号。不同组即使被改成同一 HEX，也不会自动合并；悬停色块可高亮 A 区对应对象。
- 纯色可替换填充、描边、渐变色标或全部同色属性。
- 替换范围包含“单对象”“当前组”“当前图层”“全图同色”。默认的“当前组”只改选中身份；“全图同色”是兼容旧版的按当前 HEX 全局替换。
- “单对象”或“当前图层”只修改组内局部成员时，系统会自动分出新颜色组，以后不会再和原组联动。
- 当目标色已被其它颜色组使用时，界面会提示“同色但保持独立”，撤销/重做会同步恢复颜色和组身份。
- B2 每套色板最左侧“整组”圆可将整条渐变映射到五级色板。
- 支持当前对象、全部引用、撤销/重做、自定义颜色、搜索和分页。

PDF shading 修复
- PDF 中的线性或简单径向 shading 常被转换器拆成颜色 PNG 与灰度遮罩 PNG。2.4.0 会自动识别并还原为可编辑 SVG linearGradient / radialGradient。
- PDF 中由大量相邻微小矩形模拟的连续色带会保守合并为一条可编辑 linearGradient；二维热图、离散图例和跳变色块保持原样。
- 若色带旁存在使用同一采样色阶、空间连续成块的实色矩形，导入时会建立精确关联；点击 B2“整组”后，色带与这些热图/数据色块按原数值位置同步映射。
- 关联只使用原始采样色、相同矢量变换、色带轴向重叠和空间连通四重条件，不会按“相似蓝色”等模糊规则改动其他面板；B1 会显示关联色块数量。
- 导入完成提示中的“分段色带”和“关联数据色块”数量用于确认此类色带及其数据矩形已经进入联动编辑。
- 透明遮罩会继续保留为矢量渐变，但不会混入 B1 源色库。
- fig2z.pdf 的 G 区系统发育树背景渐变已通过真实文件回归：可点击、可整组映射，导出的 PDF 不含栅格图像。
- 通过 PDF pattern 间接引用的单一渐变也可从 A 区点选；为保护图案几何，此类对象固定替换全部引用。
- 复杂网格、纹理或真实照片仍会保留为位图；点击时会明确提示不能单独替换内部颜色。

标准渐变功能
- 支持 linearGradient、radialGradient、href / xlink:href 继承。
- 保留 stop offset、stop opacity、gradientUnits、gradientTransform、spreadMethod 和几何参数。
- “当前对象”会复制并实体化渐变，只修改所选对象；“全部引用”修改共享定义。
- B1 的遮罩内部渐变不会显示，避免误改透明度结构。

导出
- 当前页面可导出为可编辑 SVG、PDF 或 Figurechange 项目（.fcproj）。
- SVG 会保留颜色组与线条组元数据；但 Illustrator 二次导出或 PDF 格式可能丢弃自定义元数据。需要可靠地继续编辑时，请同时保存 .fcproj。
- .fcproj 保留当前页的 SVG 结构、可编辑文字、渐变、拼图图层、颜色组与线条组身份；重新打开后撤销历史从新会话开始。
- 拼图的图层结构和文字会保留在 SVG/PDF 中；屏幕选择框、圆形手柄和选中标记不会进入导出文件。
- PDF 导入时保留原页面 pt 尺寸，避免浏览器导出缩小到 75%。
- 含渐变或嵌入字体的 PDF 使用本机 Chromium 内核浏览器生成；没有兼容浏览器时仍可导出 SVG。
- 启动时会预检 PDF 导出浏览器；未找到时只影响含渐变或嵌入字体的 PDF 导出，不影响 SVG 编辑与导出。
- 可导出包含 A 图、B1 源色/渐变和 B2 目标色板的 Illustrator SVG 色板板。

文件说明
- figure_palette_mapper.html：编辑器界面。
- figure_palette_mapper_server.py：本地 PDF 转换服务，仅监听 127.0.0.1。
- *.fcproj：Figurechange 项目文件，用于可靠保留颜色组和编辑结构。
- Start_Figurechange.cmd / Install_Figurechange.cmd：推荐的 Windows ASCII 入口。
- Start_Figurechange_macOS.command / Install_Figurechange_macOS.command：推荐的 macOS ASCII 入口。
- 中文启动器：兼容旧文件名的轻量转发入口。
- runtime：跨平台 Python 探测、完整性检查、私有虚拟环境建立与验证逻辑。
- offline_wheels：PyMuPDF 1.24.11 与 1.27.2.3 的 Windows x64 和 macOS Apple Silicon 官方离线轮子及 SHA-256。
- licenses / THIRD_PARTY_NOTICES.txt：PyMuPDF 的第三方许可与来源说明。
- outputs：Illustrator 色板板、空白模板和预览图。
- src：可重新构建编辑器的源文件。
- tests：自动化测试、渐变测试图和文字格式测试图。
- validation：测试结果、浏览器截图和 SHA-256 清单。

安全与限制
- 允许内部 #id 和 data: 嵌入资源；阻止 file://、http://、https:// 和相对路径外部资源。
- PDF 文件只在本机处理，不上传到外部服务器。
- 单个 PDF 上限 150 MB；最多缓存 3 个文档，总缓存上限 300 MB。
- 暂不支持密码保护 PDF；多页 PDF 按页编辑和导出。
- 无颜色组元数据的旧 SVG/PDF 在首次导入时会按原始显示色建立初始组；已在外部文件中丢失的历史分组无法完全反推。

自动检验
- Windows：.\.figurechange-venv\Scripts\python.exe tests\run_figurechange_tests.py
- macOS：./.figurechange-venv/bin/python3 tests/run_figurechange_tests.py
- 发布检验覆盖：两级 PyMuPDF 选择、Windows Python Launcher 的“-3.9-64”诊断输出、多 Python 选择和空格路径、Windows 可见启动与双写启动日志、重复启动竞态、活动 PID 残留锁、损坏锁和实例身份验证、安装竞态和异常 ABI 拒绝、macOS Apple Silicon shell 入口结构与权限、四个离线轮子 CRC/SHA-256、14 组标准 CPython stable ABI 解析、4 组自由线程 ABI 负向解析、Intel Mac 明确拒绝、单线程 PyMuPDF 并发压力、真实 PDF 转换和原有编辑功能回归。Apple Silicon 的 Python 3.8/3.9 仍需在真实 Mac 上做最终运行确认。

第三方许可
- 离线 PDF 支持使用 PyMuPDF 1.24.11（Python 3.8/3.9）或 1.27.2.3（Python 3.10-3.14）。PyMuPDF/MuPDF 采用 AGPL-3.0 或 Artifex 商业许可双重授权。
- 再分发 Figurechange 时请阅读 THIRD_PARTY_NOTICES.txt 和 licenses 文件夹，并自行确认适用的许可义务或商业授权。

停止服务
- 关闭启动器打开的命令行/Terminal 窗口，或在窗口中按 Ctrl+C。
