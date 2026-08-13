Figurechange 2.9.0 构建说明

在 Figurechange 文件夹中运行：

python src\build_figure_palette_mapper.py 输入图.svg figure_palette_mapper.html outputs\输入图_AI_palette_board.svg --blank-board outputs\AI_palette_board_template.svg --blank-start

说明
- --blank-start 让编辑器启动时保持空白，不把输入图嵌入 HTML。
- 输入图仅用于生成对应的 Illustrator 静态色板板。
- PDF shading 的线性/简单径向 PNG 还原逻辑位于 figure_palette_mapper_server.py。
- PDF 分段矢量色带只在至少 24 个同样式微矩形连续、狭长且颜色平滑变化时合并；不得把二维热图或离散图例误判为渐变。
- 分段色带只关联同时满足精确采样色匹配、相同 preserved_attributes、轴向重叠且从色带邻边连续可达的矩形；关联对象必须保存 link group、offset 和 original color，整组映射与撤销/重做必须同步处理。
- PDF 页面始终以 text_as_path=False 导入；“嵌入原字体”和“系统字体兼容”两种模式都保留 <text>/<tspan>，不得改回文字转曲。
- A 区文字工具栏通过内联 CSS 属性编辑 font-family、font-size、font-weight 和 font-style；原始内联值与逐字定位属性由 WeakMap 保存，字号变化时按独立文字行/段同步缩放 x、多值 y、dx、dy、textLength、letter-spacing 和 word-spacing，撤销与重置必须同时恢复文字几何；导出前必须清除 data-figurechange-text-selected。
- PDF/PostScript 字体别名只按明确白名单规范化；ArialMT 系列显示为 Arial，粗斜体拆成 font-weight/font-style，同时保留 data-figurechange-pdf-font-family。嵌入字体模式必须为标准名写入指向同一字体数据的 @font-face，不能因改名替换字形或改变文字坐标。
- 文字移动模式使用父元素 getScreenCTM() 的逆矩阵将屏幕指针映射到父级 SVG 坐标，并在 <text> 的现有 transform 前添加 translate；松手时才通过 attribute 历史记录提交，Esc、pointercancel 和零位移必须还原预览值。
- 线宽工具只编辑有可见 stroke 的 path/rect/circle/ellipse/polygon/polyline/line/use，通过 data-figurechange-line-group 持久保存线条组；局部修改必须拆分组号，stroke-width 覆盖与组号变更进入同一条历史。不得联动修改 stroke、dasharray、linecap、linejoin、marker、vector-effect 或路径几何；导出前仅清除 data-figurechange-stroke-selected。
- 拼图模式把每个输入文件包装为带 data-figurechange-object 的顶层 <g>，使用中心点平移、旋转和双轴缩放状态；导入到同一画布的 SVG 必须重映射内部 id 及 url(#id)/href 引用，避免渐变、clipPath、mask 和 use 冲突。
- 拼图选择框和圆形控制柄位于 HTML 覆盖层，不得写入 SVG；导出可保留图层元数据以便重新导入继续编辑，但必须清除 data-figurechange-root、data-figurechange-object-selected 和文字选中属性。
- “添加图”同时支持 SVG 与 PDF 页面。PDF 使用现有本机服务和 text_as_path=False 转换，不得为了拼图功能把文字或整页栅格化。
- 纯色元素必须按 fill/stroke/stop 分别保存 data-figurechange-*-group；扫描 B1 时以组号为身份、HEX 仅作为当前显示色，不得因两组同色而合并。
- 单对象/当前图层只覆盖组内子集时必须分配新组号，颜色样式和组号 attribute 变更必须进入同一条撤销/重做历史。
- cleanClone 只清理屏幕高亮和选中属性，不得清理颜色组元数据；.fcproj schemaVersion=1 必须保存完整 SVG 和编辑设置。
- file:// 页面通过同版本服务发现和 Origin: null CORS 连接本机服务；启动器会扫描 8768-8787 复用已有同版本实例。
- runtime/figurechange_setup.py 负责标准 GIL 版 CPython 3.8-3.14 探测、异常 ABI 拒绝、安装进程锁、私有 venv、分版本离线轮子哈希校验、安装与 PDF 冒烟测试；不得改回裸 PATH python 或在线 pip 安装。
- 所有 PyMuPDF 调用必须进入单一专用工作线程，不能从 ThreadingHTTPServer 的请求线程直接并发调用。
- 服务锁必须用 instanceId、serverPid 和健康端点共同验证；只看到同 PID 不得认定 Figurechange 正在运行。
- 服务自身的健康检查与停止请求必须使用 http.client 直连 127.0.0.1，不得继承 HTTP_PROXY/HTTPS_PROXY；浏览器入口优先使用 localhost，并在服务自检通过后再打开。若默认浏览器未到达，使用临时 user-data-dir 和 --proxy-server=direct:// 启动隔离 Chromium app 窗口；页面 CSP 必须保持仅允许 self/blob/data，不得访问外网。服务退出时终止该兜底进程并清理临时 profile。
- 当前版本锁对应的进程与端口仍存活但健康检查无响应时，必须明确报错并保留锁，不得静默启动到下一个端口。
- PaletteMapperHandler.log_message 不得同步写 sys.stderr、控制台或日志文件；访问日志必须先进入有界队列，由 daemon worker 异步落盘，且 token 查询参数必须脱敏。健康端点在 stderr 永久阻塞的测试条件下仍须于 1 秒内返回 200。
- LOCAL_SERVICE_SELF_TEST_FAILED 必须同时报告 raw TCP connect 与独立 HTTP probe 结果，便于区分 socket 拦截和请求处理阻塞。
- requirements.txt 按 Python 版本固定 PyMuPDF：3.8/3.9 使用 1.24.11，3.10-3.14 使用 1.27.2.3；offline_wheels 必须同时包含两组 win_amd64 和 macOS arm64 官方 stable-ABI 轮子及其 SHA-256。macOS x86_64 不再发布。
- Windows 发布入口必须使用 ASCII、CRLF；macOS 发布入口必须使用 ASCII、LF，并在 ZIP 中保存 0755 权限。
- 中文入口只负责转发到 ASCII 核心入口，避免非中文系统或解压软件处理文件名时影响启动。
- 重新生成后运行：python tests\run_figurechange_tests.py
- 检验通过后更新 validation\manifest_sha256.txt。
