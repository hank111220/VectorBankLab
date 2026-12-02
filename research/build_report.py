"""Build bilingual research reports directly from the recorded experiment."""
import html
import json
import re
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,LongTable,TableStyle,Image,KeepTogether

ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'research/结果';DOC=ROOT/'research/历史研究报告'
DOC.mkdir(exist_ok=True)
data=json.loads((OUT/'results.json').read_text());diag=json.loads((OUT/'diagnostics.json').read_text())
pruning=json.loads((OUT/'pruning.json').read_text());verify=json.loads((OUT/'verification.json').read_text())
primary={r['method']:r for r in data['summary'] if r['epochs']==8}
pct=lambda x:f'{x*100:.2f}%'
speed=f"{pruning['median_runtime_ratio_full_over_pruned']:.2f}"
refs='''[1] SCALE-Sim v3 paper: https://arxiv.org/abs/2504.15377

[2] Pinned upstream source and layout documentation: https://github.com/scalesim-project/scale-sim-v3/tree/f79d7bc39a80a21fc35bc667967b76a15b311f49

[3] NIST Harwell-Boeing collection: https://math.nist.gov/MatrixMarket/data/Harwell-Boeing/

[4] Configurable XOR hash functions for banked scratchpad memories in GPUs: https://research.tue.nl/en/publications/configurable-xor-hash-functions-for-banked-scratchpad-memories-in/

[5] An access pattern based adaptive mapping function for GPGPU scratchpad memory: https://www.jstage.jst.go.jp/article/elex/14/12/14_14.20170373/_article
'''
reports={
'中文版':f'''# VectorBankLab 0.4.0 研究报告

## SRAM 映射选择的收益边界与精确评估剪枝

作者：Hongkun Du。版本：0.4.0-research。日期：2026 年 11 月 11 日。用途：私有研究与工程审核。

## 摘要

本研究检查公开稀疏矩阵衍生的读取序列在驻留 SRAM 读缓冲模型中的存储体冲突。工作包括七种静态映射的比较，以及根据访问前缀选择映射的方法。新增结构剪枝跳过可证明不会冲突的批次。实验覆盖 28 个公开矩阵，其中 10 个用于开发，18 个用于测试；24 组硬件模型配置构成参数扫描。数据来自公开文件，访问时序由实验程序生成。

主要结果是成本约束。重复同一轨迹八次，带前缀一致性检查的方法在忽略开销时平均减少 {pct(primary['no_overhead']['mean_reduction'])} 的模型服务周期；计入协议指定的串行分析和迁移成本后，平均变化为 {pct(primary['prefix_guarded']['mean_reduction'])}，负值表示退化。精确剪枝跳过 {pct(pruning['skipped_fraction'])} 的批次，在本机五轮交替计时中得到 {speed} 倍评估程序加速。两类结果衡量不同对象。

## 问题、贡献与已有研究

研究问题包括：固定 XOR 映射为何可能增加冲突；前缀选择的收益是否足以覆盖分析成本；哪些批次可以在保持精确结果的前提下跳过。SCALE-Sim v3 提供上游缓冲与布局模型 [1–2]。可配置 XOR 映射和基于访问模式的自适应映射已有研究 [4–5]，本项目不主张发明这些技术。

本次贡献限于一个可检查的模型集成、完整的成本比较和精确结构剪枝实现。剪枝条件的推导属于本模型内的简单性质，尚未通过完整文献检索证明具有首创性。它仍提供了可以验证的工程优化。文献中的 GPU 性能数据不能转用为本项目结果。

## 数据、划分与实验协议

原版本五个矩阵全部归入开发组。协议列出新增输入并在首次新数据实验前写入本地文件；没有进行第三方预注册，也没有可信时间戳。测试组包括结构工程与化工矩阵，另有 LANPRO 和 PORES 两个开发组未覆盖的来源系列。相同系列的矩阵存在相关性，18 个测试文件不能视为独立行业样本。

解析器展开对称元素，按行和列排序；每个非零元素产生一次对向量列地址的独立读取。矩阵数值保留在源文件中，但本模型不完成稀疏矩阵向量乘法。矩阵列序列来自公开数据；每批到达时序和轨迹重复次数是实验假设。数据目录记录下载地址和 SHA-256。实验没有使用生成的矩阵作为性能测试数据。

## 模型与七种映射

配置为 4 或 8 个存储体，16 或 32 个元素一行，每批 2、4 或 8 次读取，每个存储体 1 或 2 个端口，共 24 组。向量全部驻留，排除需求期预取。每批周期数为 max(1, ceil(maximum distinct lines per bank / ports))；额外冲突周期为该值减一。正文服务周期包含每批一个基础周期，但不包含完整计算流水线、DRAM 和硬件初始化延迟。

基线 original 用行内位置分组。xor0 至 xor3 在基线索引上异或右移后的行索引位。lowbits 使用行内位置的低位；lowbits_xor 再结合行索引。两次请求映射到相同存储体和相同行时合并，遵循选定上游组件的统计语义；该语义不能不经验证推广到任意物理 SRAM。

## 前缀选择与成本公式

固定主分析使用前 25% 的批次。naive 方法按整个前缀的周期总和选映射；guarded 方法在前半段选候选，并要求后半段也改善，且外推收益大于迁移成本。映射在后续轨迹中固定。选择函数不读取后缀的冲突结果，但使用已知轨迹长度。10% 和 50% 前缀属于协议中的敏感性分析。

一次 profiling 为每个前缀批次检查七种映射，按每周期一个候选批次计费。即使最终选择基线，分析费用也计入。更换映射的迁移费用为 ceil(columns / 16)。分析成本是明确的串行成本假设，未校准到处理器或硬件选择器；它也不等于本机 Python 计时。主实验重复次数为 1、8 和 32，重复的是同一轨迹，研究的是复用机会。

令 B 为基线完整一轮服务周期，C 为选中映射完整一轮服务周期，P0 与 Pc 为前缀在两种映射下的周期，H 为分析加迁移费用。重复 R 轮的适配总成本为 R*C + (P0-Pc) + H。净收益为 R*(B-C) - (P0-Pc) - H。后验回本次数由完整轨迹计算，只用于解释结果，不能作为无需观察未来即可部署的预测器。

## 精确结构剪枝及证明

一批请求涉及 D 条不同存储行，每个存储体有 P 个端口。任一存储体接收的不同存储行数量最多为 D。如果 D 不大于 P，所有映射下每批服务周期均为一。因此可以共享一次行去重检查，跳过这些批次的七种映射评估；其余批次继续执行原算法。填充值不算读取，最后一个不满批次单独保留有效地址。

该条件充分但不必要：D 大于 P 的批次也可能在某种映射下无冲突。实现仅跳过充分条件命中的批次。对于两次读取且每个存储体一个端口的情况，发生冲突当且仅当两次读取属于不同存储行且映射到同一存储体；同一行的异或掩码相同，可以直接检查这种碰撞条件。

剪枝在主实验结果之后加入，并检查所有完整公开轨迹上的一致性。它是精确评估程序优化，不构成一次新的盲测。最终主实验通过剪枝路径重新执行，输出数值与完整路径一致。

## 主要结果与负面证据

下表按矩阵等权汇总，每个矩阵先对 24 组配置求平均。区间通过矩阵级自助重采样生成，共 2,000 次，随机种子固定。它描述这批文件中的重采样变化，不是行业总体的置信保证。

{{RESULTS}}

![不同方法的八轮复用结果](../图表/固定基线与选择方法.png)

![逐矩阵的改善与退化](../图表/逐矩阵收益与退化.png)

guarded 方法在八轮复用且计入开销后，18 个测试矩阵的平均结果均退化。静态映射离线最优值使用完整轨迹选取，属于不可部署的比较上限。即使这个上限也只支持有限的潜在改善空间；不能据此声称已得到相同的实际收益。

## 重复使用、迁移和来源系列

在 432 个测试矩阵与配置组合中，{diag['finite_break_even_scenarios']} 个组合有有限的后验回本次数，这些有限值的中位数为 {diag['finite_break_even_median']:.0f} 轮。其余组合在本模型和所选映射下没有正的逐轮收益。该统计按场景计数，不能当作 432 个独立数据集。

![重复次数与计费结果](../图表/重复次数与成本.png)

![后验回本分布](../图表/回本次数分布.png)

![分析吞吐假设的敏感性](../图表/分析成本敏感性.png)

分析吞吐为 4、16 和 64 的曲线是看到主结果后增加的成本反事实，保持选中的映射不变；这些值不是测得的硬件能力。完整前缀比例扫描保存在 results.csv。按来源系列的结果保存在 diagnostics.json，保留各系列退化情况。

## 运行效率与正确性验证

完整模型与逐批集合计算通过 {data['scalar_vector_checks']} 组检查。研究派生的 SCALE-Sim 读缓冲路径通过 {verify['upstream_comparisons']} 组配置、映射与输入比较，覆盖公开前缀、固定随机测试和重复地址。另对每种映射检查 4,096 个地址对，验证后缀变化不影响前缀选择，以及回退仍计费。随机输入仅用于程序正确性测试。

剪枝与未剪枝路径另有 {pruning['full_trace_mapping_comparisons']} 组完整轨迹比较。五次计时交替执行两种路径，记录原始秒数、平台及 Python/NumPy 版本。中位时间比为 {speed}。输入解析不计入这项评估内核计时，冷启动与其他机器不保证相同收益。共 24 项单元测试通过，新主实验 JSON 和 CSV 的完整重放逐字节一致。

## 限制与可支持的结论

排序序列不等于真实处理器轨迹，相关矩阵也不是独立应用采样。当前模型不覆盖缺页或替换，不含计算依赖，也没有端到端硬件测量。向量在候选映射下的迁移仅按显式预算处理，未实现真实物理搬移。旧版本跨平台测试不能证明本研究版在 Windows 或 Linux 上已实测。

现有证据支持精确评估剪枝和一个带成本的映射比较工具，支持对选择收益边界的分析。它尚未证明一种普遍优于基线的存储体映射方法。优秀硕士项目的最终判断仍需考察研究贡献、文献比较及答辩解释，文件数量和页面长度不提供这种保证。

## 数据清单

{{DATASETS}}

## 复现与代码对应

vectorbanklab/research.py 实现批次模型、前缀选择和实验汇总。research/protocol.json 固定主分析范围。research/fetch_data.py 获取数据；已包含的文件可离线使用。research/build_extension.py 从原有本地上游副本生成独立派生文件，research/verify.py 检查组件服务路径。research/verify_pruning.py 验证精确剪枝并计时。research/analyze.py 生成回本表与图。

工程命令见同包的操作验收说明。输入与主结果有哈希检查，重放会重新计算全部结果。预备材料不代表外部评审或发表。日期为本次实际工作日期，没有补造历史。

## 参考文献

{refs}
''',
'English':f'''# VectorBankLab 0.4.0 Research Report

## Cost boundaries of SRAM mapping selection and exact evaluation pruning

Author: Hongkun Du. Version: 0.4.0-research. Date: 11 November 2026. Private engineering and research review.

## Abstract

This study compares seven bank mappings and prefix-only mapping selection in a resident SRAM read-buffer model derived from SCALE-Sim. It evaluates 28 public matrices, with 10 development and 18 test inputs, under 24 configurations. Exact structural pruning omits batches that cannot conflict under any candidate mapping. The test traces derive from public matrix coordinates; timing is constructed by the experiment.

At eight repeated trace epochs, guarded prefix selection reduces mean service cycles by {pct(primary['no_overhead']['mean_reduction'])} if selection overhead is omitted. Under the stated serial profiling and migration budget, the mean reduction is {pct(primary['prefix_guarded']['mean_reduction'])}; negative values denote regression. Exact pruning skips {pct(pruning['skipped_fraction'])} of batches and accelerates the Python evaluation kernel by {speed} times in five alternating local timing repetitions. Evaluation runtime and modeled device service cycles are separate outcomes.

## Research questions and prior work

The questions concern when fixed XOR mappings regress, whether prefix selection pays for its overhead, and which batches admit exact pruning. SCALE-Sim supplies the buffer and layout model [1–2]. Configurable XOR functions and access-pattern-based adaptive mapping precede this project [4–5]. Neither XOR banking nor adaptive selection is claimed as an invention here.

The contribution is a reproducible component integration, explicit cost accounting, and a structurally pruned exact evaluator. The pruning condition is an elementary property of this model; a complete novelty search has not established priority. Published GPU results in related work cannot be attributed to this software model.

## Data and protocol

All five historical inputs are development data. The local protocol was written before the first new-data experiment; it was not independently preregistered or timestamped. The test set includes four source families, including LANPRO and PORES, which do not occur in development. Related matrices remain correlated, so 18 files are not a random sample of applications.

Symmetric entries are expanded and sorted by row and column. Each nonzero induces an independent vector-column read. The numerical coefficients are preserved in source files, but this experiment does not execute complete SpMV. Arrival batches and repeated identical epochs are modeling assumptions. No generated matrix is used as performance-test data. Source URLs and SHA-256 values are pinned in the research catalog.

## Model and mappings

The factorial design uses 4/8 banks, 16/32 elements per line, 2/4/8 requests per batch and 1/2 ports per bank: 24 configurations. The vector is resident and demand-time prefetch is prohibited. A batch requires max(1, ceil(maximum distinct lines per bank / ports)) service cycles. This measure includes one baseline cycle per batch but excludes full compute-pipeline, DRAM and physical initialization latency.

The original mapping groups positions within a line. xor0 to xor3 combine that bank index with shifted line bits. lowbits uses low position bits and lowbits_xor also XORs line bits. Multiple requests to the same line and bank are coalesced according to the selected upstream component semantics. This convention requires validation before being treated as a physical SRAM model.

## Selection and cost accounting

The primary prefix is the first 25% of batches. Naive selection minimizes total prefix service cycles. Guarded selection chooses on the first prefix half and requires an improvement on the second half plus extrapolated savings exceeding migration cost. It then holds the mapping fixed. Selection does not observe suffix conflict outcomes, but knows the trace length. The 10% and 50% prefix settings are protocol-specified sensitivity analyses.

Profiling charges one candidate-batch evaluation per cycle for all seven mappings. The charge remains when the selector falls back to the baseline. A mapping change costs ceil(columns / 16) migration cycles. These are analytical assumptions, not calibrated hardware or Python timing. Identical trace reuse is evaluated at 1, 8 and 32 epochs.

Let B and C be the baseline and selected complete-epoch service costs, P0 and Pc their prefix costs, and H profiling plus migration cost. Adaptation over R epochs costs R*C + (P0-Pc) + H. Net savings are R*(B-C) - (P0-Pc) - H. Retrospective break-even counts use complete-trace costs and are explanatory diagnostics, not deployable forecasts of unseen future traffic.

## Exact structural pruning

Suppose a batch touches D distinct lines and each bank has P ports. The distinct-line demand of every bank is bounded by D. If D is no greater than P, every mapping serves the batch in one cycle. The evaluator therefore shares a line-deduplication pass across candidates and skips mapping evaluation for those batches. All other batches use the original computation. Padding is excluded from reads, including in a final partial batch.

The condition is sufficient, not necessary: a batch with more than P lines may still avoid conflicts. For two requests and one port, a conflict occurs exactly when distinct lines map to the same bank. A line-wise XOR applies the same mask to positions within one line. These statements explain the pruning test and the exhaustive-pair checks; they do not establish a new general hardware theorem.

Pruning was added after the primary outcomes were observed. It is an exact evaluator optimization rather than new blind performance validation. The final primary experiment was rerun through the pruned implementation, retaining exact numerical agreement with the unpruned path.

## Primary outcomes

Each matrix receives equal weight after averaging its 24 configurations. Intervals use 2,000 matrix-level bootstrap resamples with a fixed seed. They describe resampling variation in these files, not guaranteed coverage of an application population.

{{RESULTS}}

![Eight-epoch comparison](../图表/固定基线与选择方法.png)

![Matrix-level outcomes](../图表/逐矩阵收益与退化.png)

With overhead included, guarded selection regresses on the averaged result of all 18 test matrices at eight epochs. The offline oracle observes complete traces and is an unattainable deployment reference. Its limited headroom constrains the potential value of selecting among these seven mappings under the present trace construction.

## Reuse and cost sensitivity

Of 432 test matrix-configuration scenarios, {diag['finite_break_even_scenarios']} have finite retrospective break-even counts; their median is {diag['finite_break_even_median']:.0f} epochs. The other scenarios have no positive recurring saving under the selected mapping and model. These scenarios are not independent datasets.

![Reuse and overhead](../图表/重复次数与成本.png)

![Retrospective break-even](../图表/回本次数分布.png)

![Profiling cost counterfactual](../图表/分析成本敏感性.png)

Profiling throughput values of 4, 16 and 64 candidate batches per cycle are post-protocol counterfactuals with selected mappings held fixed, not measured hardware capabilities. Full prefix sensitivity is retained in results.csv; source-family summaries remain in diagnostics.json, including unfavorable outcomes.

## Verification and evaluator efficiency

The vectorized and set-based models pass {data['scalar_vector_checks']} checks. The SCALE-Sim-derived service path passes {verify['upstream_comparisons']} mapping, configuration and input comparisons using public prefixes, fixed random fixtures and repeated addresses. Each mapping also receives 4,096 exhaustive address-pair checks. Suffix invariance and fallback charging are checked. Random fixtures test code behavior only.

Exact pruning passes {pruning['full_trace_mapping_comparisons']} complete public-trace mapping comparisons. Five timing repetitions alternate evaluation order, record raw seconds and retain platform, Python and NumPy versions. The median full/pruned runtime ratio is {speed}. This kernel benchmark excludes input parsing and is local to this machine. It does not establish device speedup. Twenty-four unit tests pass and full primary JSON/CSV replay matches byte for byte.

## Limitations and supported conclusions

Sorted matrix coordinates are not recorded processor traces. Related source files are not independent application samples. The experiment omits replacement, compute dependencies and end-to-end hardware measurement. Mapping migration is a budget rather than physical data movement. Historical cross-platform results do not certify this research extension on Windows or Linux.

The evidence supports a faster exact evaluation kernel and a cost-aware account of mapping-selection limits. It does not establish a generally superior banking scheme. Academic assessment still requires judging contribution, literature coverage and the ability to explain and defend the work.

## Dataset inventory

{{DATASETS}}

## Code correspondence and reproduction

vectorbanklab/research.py implements the batch model, pruning, selection and aggregation. research/protocol.json fixes the primary design. fetch_data.py fetches the pinned benchmark, already bundled for offline use. build_extension.py builds an isolated derivative without rewriting historical upstream files. verify.py checks the buffer service path; verify_pruning.py checks exactness and times kernels. analyze.py generates figures and retrospective diagnostics.

Use the accompanying engineer guide. Source and output hashes identify the artifact revision. The date is the actual work date. No external review, publication or hardware adoption is implied.

## References

{refs}
'''}

acceptance_path=ROOT/'research/平台验收.json'
if acceptance_path.exists():
    acceptance=json.loads(acceptance_path.read_text(encoding='utf-8'))
    assert acceptance['status']=='PASS' and len(acceptance['jobs'])==4
    assert acceptance['research_source_sha256']==data['source_sha256']
    reports['中文版']=reports['中文版'].replace('旧版本跨平台测试不能证明本研究版在 Windows 或 Linux 上已实测。', '本研究版已在 GitHub 托管的 Windows 与 Linux 环境分别通过 Python 3.11 和 3.12 验收。四组主实验 JSON 和 CSV 与交付证据逐字节一致。测试核心提交为 '+acceptance['tested_commit']+'，完整记录见 research/平台验收.json。')
    reports['English']=reports['English'].replace('Historical cross-platform results do not certify this research extension on Windows or Linux.', 'This research extension passed clean-archive acceptance on GitHub-hosted Windows and Linux under Python 3.11 and 3.12. Primary JSON and CSV outputs match the shipped evidence byte for byte in all four environments. Tested core commit: '+acceptance['tested_commit']+'. See research/平台验收.json for run provenance.')

pdfmetrics.registerFont(UnicodeCIDFont('STSong-Light'))
for lang,body in reports.items():
    table='| Method | Mean reduction | Bootstrap 95% interval | Winning / regressing matrices |\n| --- | --- | --- | --- |\n'
    for name,r in primary.items():
        low,high=r['matrix_cluster_bootstrap_95']
        table+=f"| {name} | {pct(r['mean_reduction'])} | {pct(low)} to {pct(high)} | {r['winning_matrices']} / {r['regressing_matrices']} |\n"
    inventory='| Dataset | Split | Family | Shape | Reads |\n| --- | --- | --- | --- | --- |\n'
    for m in data['inputs']:inventory+=f"| {m['name']} | {m['split']} | {m['family']} | {m['rows']} x {m['columns']} | {m['reads']} |\n"
    body=body.replace('{RESULTS}',table).replace('{DATASETS}',inventory)
    path=DOC/f'研究白皮书_{lang}_0.4.0.md';path.write_text(body,encoding='utf-8',newline='\n')
    font='STSong-Light' if lang=='中文版' else 'Helvetica'
    style=ParagraphStyle('body',fontName=font,fontSize=10,leading=15,spaceAfter=7,wordWrap='CJK' if lang=='中文版' else None)
    heading=ParagraphStyle('heading',parent=style,fontSize=15,leading=21,spaceBefore=12,spaceAfter=8,textColor=colors.HexColor('#0C635D'),keepWithNext=True)
    cell=ParagraphStyle('cell',parent=style,fontSize=7.6,leading=11,spaceAfter=0)
    def esc(s):return html.escape(s)
    flow=[];lines=body.strip().splitlines();i=0
    while i<len(lines):
        s=lines[i].strip();i+=1
        if not s:continue
        if s.startswith('|'):
            block=[]
            while True:
                cells=[x.strip() for x in s.strip('|').split('|')]
                if not all(re.fullmatch(r':?-+:?',x) for x in cells):block.append([Paragraph(esc(x),cell) for x in cells])
                if i>=len(lines) or not lines[i].startswith('|'):break
                s=lines[i];i+=1
            t=LongTable(block,colWidths=[499/len(block[0])]*len(block[0]),repeatRows=1)
            t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#DDEDE9')),('GRID',(0,0),(-1,-1),.3,colors.HexColor('#B2C7C1')),('VALIGN',(0,0),(-1,-1),'TOP'),('TOPPADDING',(0,0),(-1,-1),4),('BOTTOMPADDING',(0,0),(-1,-1),4)]));flow.extend([t,Spacer(1,8)])
        elif s.startswith('!['):
            img=Image(str((DOC/re.search(r'\]\((.*?)\)',s).group(1)).resolve()));scale=min(490/img.imageWidth,260/img.imageHeight)
            img.drawWidth=img.imageWidth*scale;img.drawHeight=img.imageHeight*scale;flow.extend([img,Spacer(1,8)])
        else:flow.append(Paragraph(esc(s.lstrip('# ')),heading if s.startswith('#') else style))
    def footer(c,doc):
        c.setStrokeColor(colors.HexColor('#0C635D'));c.line(48,38,547,38);c.setFont('Helvetica',8)
        c.drawString(48,25,'VectorBankLab | 0.4.0-research | Private review');c.drawRightString(547,25,str(doc.page))
    SimpleDocTemplate(str(path.with_suffix('.pdf')),pagesize=A4,leftMargin=48,rightMargin=48,topMargin=42,bottomMargin=52,title='VectorBankLab 0.4.0 research report',author='Hongkun Du').build(flow,onFirstPage=footer,onLaterPages=footer)
    print(path.with_suffix('.pdf'))
