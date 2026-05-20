# ECG+PPG 公开数据集血压预测算法开发方案

> 目标是做出一条可以直接启动研发、且尽量逼近临床级误差门槛的技术路线，而不是只复现一个论文数字。

## 1. 目标定义

建议把目标拆成两层，否则项目中后期很容易“指标看起来很好，但评测口径站不住”。

- 研究目标: `SBP/DBP 的 MAE <= 5 mmHg`，`RMSE < 8 mmHg`
- 标准化验证目标: 在 AAMI 风格测试集上满足 `|ME| <= 5 mmHg` 且 `SDE <= 8 mmHg`

注意: AAMI 常用的是 `ME/SDE`，不是 `MAE/RMSE`。很多论文会同时报 `MAE/RMSE`，但如果你的最终目标是对外展示、论文投稿或后续产品化，建议两套指标都报。

## 2. 先说结论

如果你的目标是:

- 完全校准自由
- 严格按受试者划分
- 还要跨数据集泛化
- 并且 SBP/DBP 都达到 `MAE <= 5`、`RMSE < 8`

那么这是一个高风险目标，尤其是 SBP。公开数据上很多非常漂亮的数字，往往来自以下问题:

- 片段级随机切分，造成同一受试者泄漏到训练和测试
- 把 record 当 subject，仍然发生泄漏
- 使用了隐式或显式个体校准，但结论被表述得像 calibration-free
- 直接在 MIMIC 上做 ECG-PPG 时延类特征，但源数据跨信号对齐并不可靠

因此，本方案的总策略是:

1. 先用 `PulseDB` 做统一基准
2. 把“形态学建模”和“ECG-PPG 时延建模”分开设计
3. 先冲 `受试者独立 + 同域测试`
4. 再做 `AAMI 测试`
5. 最后单独做 `外部数据集泛化`

## 3. 数据集策略

### 3.1 主数据集: PulseDB v2_0

推荐把 `PulseDB v2_0` 作为主战场。

原因:

- 官方就是为 cuff-less BP benchmarking 设计的
- 含 `ECG + PPG + ABP`
- 有受试者信息、人口学信息、特征点信息
- 提供训练集、calibration-based 测试集、calibration-free 测试集、AAMI 测试集
- `v2_0` 还提供了未归一化原始幅值字段，便于做更稳健的建模

关键事实:

- 来自 5,361 名受试者
- 含 5,245,454 个高质量 10 秒片段
- 数据源来自 `MIMIC-III matched subset + VitalDB`

建议用法:

- `全量 PulseDB`: 用于主模型训练
- `PulseDB supplementary Vital-only subsets`: 用于 PAT/PTT 等依赖精确对齐的分析和 AAMI 评测

### 3.2 第二数据集: VitalDB 原始数据

`VitalDB` 适合作为你们“数据工程真值场”。

推荐用途:

- 验证你们自己的预处理、对齐、标签生成流程是否正确
- 重建一个完全可控的小型 raw pipeline
- 做 timing-sensitive 分析，如 ECG R 峰到 PPG foot 的 PAT/PTT 类特征

关键事实:

- 6,388 例手术患者
- 波形采样率 500 Hz
- 可直接筛出包含 `ECG_II + PLETH + ART` 的病例

### 3.3 第三数据集: MIMIC-III Waveform Database Matched Subset

这个数据集适合做“大规模形态学预训练”，但不建议把它作为 PAT/PTT 主战场。

推荐用途:

- 训练 ECG/PPG 波形编码器
- 增强模型对 ICU 噪声、伪迹、异常节律的鲁棒性
- 用于不依赖精确跨信号同步的任务

不建议直接把它用于 ECG-PPG 时延特征主建模，原因是 PulseDB 论文明确指出:

- MIMIC-III 中 ECG、PPG、ABP 之间可能存在不确定且不一致的错位
- 对齐误差可高达 500 ms
- 这会直接破坏 PAT/PTT 一类特征

### 3.4 可选外部测试集

建议至少保留一个外部集，只做最终泛化验证，不参与模型选择。

优先顺序建议:

1. `UCI Cuff-Less Blood Pressure Estimation`
2. `MIMIC-IV Waveform Database`

其中:

- `UCI` 适合做快速外部 sanity check，但不要把它当主要证据
- `MIMIC-IV waveform` 可做额外 raw 外部测试，但当前公开版本规模较小

## 4. 数据使用原则

这是这个项目最容易出问题的地方。

### 4.1 先按 subject 划分，再切片

必须遵守:

- 先按受试者划分训练/验证/测试
- 再在各自集合内切 8 秒或 10 秒窗口

绝对不要:

- 先切出几十万片段再随机划分
- 把同一 subject 的不同 record 分到不同集合

### 4.2 明确区分两条评测线

必须从一开始就分开记录:

- `Calibration-free`
- `Calibration-light` 或 `Calibration-based`

原因很简单:

- 这两类问题的难度不是一个量级
- 你的最终目标要冲 `MAE <= 5 / RMSE < 8`，最现实的路径通常是先在 `轻校准` 条件下打穿

### 4.3 外部集只做最后验证

建议:

- 不要用外部集调参
- 不要看到外部集掉点后回灌测试数据
- 外部集只做一次或少数几次冻结权重评测

## 5. 预处理和质控流程

建议把预处理做成一个可复现的数据流水线，而不是 notebook 里的临时脚本。

### 5.1 统一信号表示

推荐:

- 原始输入窗口长度: `8 s`
- 辅助实验窗口长度: `10 s`
- 深度模型主输入采样率: `125 Hz`
- timing 特征提取: 保留原始采样率，做亚采样点 refinement

理由:

- 125 Hz 足够支撑主干 1D 模型训练，显著降低算力压力
- 时延特征对采样精度更敏感，因此不要简单在低采样率上直接做 PAT

### 5.2 滤波建议

- ECG: `0.5-35 Hz` 带通
- PPG: `0.5-12 Hz` 带通
- 必要时加 `50/60 Hz notch`

### 5.3 片段级质控规则

每个窗口都应输出一个 `quality flag`，并保留被剔除原因。

建议剔除条件:

- 缺失比例过高
- 平坦段或饱和段
- ECG 无法稳定检出 R 峰
- PPG 无法稳定检出 pulse foot / peak
- 心率超出生理范围，如 `< 35` 或 `> 180 bpm`
- ABP 不满足基础生理约束，如:
  - `SBP < 70` 或 `SBP > 220`
  - `DBP < 40` 或 `DBP > 130`
  - `Pulse Pressure < 20` 或明显异常
- 同一窗口内 beat 间差异极端离散

注意:

- 不要把血压范围裁得太狠，否则 AAMI 分布会被破坏
- 过滤规则要写进配置文件，不能靠人工改代码

### 5.4 标签生成策略

如果直接用 PulseDB 的 segment label，可直接读取官方字段。

如果你们从 raw VitalDB 自己重建:

- 每个 beat 从 ABP 中提取 systolic peak 和 diastolic valley
- 窗口级 `SBP/DBP` 用窗口内 beat 的中位数
- 同时计算 `MAP = DBP + (SBP - DBP) / 3`

中位数优先于均值，因为更抗异常 beat。

### 5.5 三类输入并行保留

建议同时保留三种输入视图:

1. 原始波形视图
   - `ECG[8s]`
   - `PPG[8s]`

2. beat/fiducial 视图
   - R peak
   - PPG foot
   - PPG peak
   - upstroke time
   - beat interval

3. 手工特征视图
   - PAT
   - RR interval / HRV
   - PPG 上升时间
   - 峰谷幅值
   - 宽度、面积、斜率
   - 一阶/二阶导数特征
   - demographics

## 6. 建模路线

## 6.1 基线 1: 传统特征模型

第一周就应该做出来。

输入:

- PAT / HR / RR
- PPG 形态学特征
- ECG 节律特征
- demographics

模型:

- `LightGBM`
- `XGBoost`
- `CatBoost`

目标:

- 建立一条可解释、可快速迭代的基线
- 确认哪些特征在你们的数据划分下真正有效
- 作为后续深度模型的 sanity floor

## 6.2 基线 2: 双分支 1D 深度回归

推荐结构:

- ECG branch: `1D ResNet`
- PPG branch: `1D ResNet + dilated TCN`
- 融合: `cross-attention` 或 `late fusion + MLP`
- 输出: `SBP, DBP, MAP`

这是最稳妥的第一版端到端模型。

## 6.3 主模型: 原始波形 + 时延特征 + 多任务学习

推荐作为最终主线的结构如下。

### 输入层

- `ECG raw window`
- `PPG raw window`
- `handcrafted timing/morphology feature vector`
- `age, sex, BMI/height/weight, domain id`

### 编码层

- ECG 编码器: 轻量 1D ResNet
- PPG 编码器: 1D ResNet 或 ConvNeXt1D + TCN
- 特征向量编码器: 2 层 MLP

### 融合层

- 先做单模态编码
- 再做跨模态注意力融合
- 最后拼接人口学和 domain embedding

### 输出头

建议至少 3 个头:

1. `Regression head`
   - 输出 `SBP, DBP, MAP`

2. `ABP waveform reconstruction head`
   - 用于从 ECG+PPG 重建 ABP 波形或其低维表示

3. `Signal quality / fiducial consistency head`
   - 预测当前窗口是否适合做 BP 估计

可选第 4 个头:

4. `BP stage classification head`
   - 正常 / 升高 / 高血压等分级

### 为什么要加 ABP 重建辅助任务

因为单纯回归 `SBP/DBP` 很容易学到数据集偏置，而不是血流动力学规律。

ABP 重建辅助任务有三个好处:

- 强迫模型学习更完整的血流动力学形态
- 对 SBP/DBP/MAP 三者形成共同约束
- 更方便做错误诊断，知道模型到底错在峰值、谷值还是整段波形形态

## 7. 损失函数设计

建议从简单到复杂，不要一上来堆太多 trick。

第一版推荐:

- `L_reg = Huber(SBP, DBP, MAP)`
- `L_abp = L1(ABP_waveform)`
- `L_diff = L1(d/dt predicted_ABP, d/dt true_ABP)`
- `L_cls = CrossEntropy(BP_stage)` 可选

总损失:

`L_total = 1.0 * L_reg + 0.4 * L_abp + 0.2 * L_diff + 0.1 * L_cls`

后续再用不确定性加权或动态 loss weighting 自动调系数。

## 8. 训练策略

### 8.1 三阶段训练

推荐按下面顺序推进:

#### 阶段 A: 全量形态学预训练

数据:

- `PulseDB 全量`
- `MIMIC-III matched subset` 可作为额外形态学预训练源

目标:

- 让模型先学会 ECG/PPG 到 BP 的粗映射
- 此阶段不强调 PAT/PTT 精度

#### 阶段 B: Vital-only 对齐增强

数据:

- `PulseDB supplementary Vital-only subsets`
- `VitalDB raw reconstructed subset`

目标:

- 引入高可信的 ECG-PPG 时延特征
- 重点提升 SBP

#### 阶段 C: 轻校准分支

目标:

- 为每个 subject 提供 1-3 个 cuff 参考值
- 训练一个极轻量的 subject adaptation 模块

推荐形式:

- 仅学习输出层 bias/scale
- 或使用一个 `calibration token`

如果你的最终 KPI 必须打到 `MAE <= 5 / RMSE < 8`，这一步大概率是最有效的。

### 8.2 样本采样策略

建议做 `BP bin balanced sampling`。

原因:

- 数据里通常正常血压样本占多数
- SBP 高值、低值样本不足时，模型很容易在均值附近表现不错，但极值区间崩掉

采样分箱建议:

- SBP: `<100`, `100-120`, `120-140`, `140-160`, `>=160`
- DBP: `<60`, `60-80`, `80-90`, `90-100`, `>=100`

### 8.3 数据增强

只做“生理合理”的增强。

建议:

- 小幅高斯噪声
- baseline shift
- 轻微 amplitude scaling
- 局部时间遮挡
- 轻微 time warp

不建议:

- 大幅时序拉伸
- 任意通道打乱
- 破坏 ECG-PPG 相对关系的增强

## 9. 校准策略设计

为了让结果更有解释性，建议从项目一开始就并行维护两套模型。

### 9.1 Calibration-free

定义:

- 推理时不使用该受试者任何 cuff BP

用途:

- 论文主结果
- 泛化能力证明

### 9.2 Calibration-light

定义:

- 推理前允许使用 `1-3` 个 cuff BP 样本

用途:

- 冲最终绝对误差门槛
- 更贴近真实产品落地路径

推荐校准方法:

- 输出层 affine 校准
- subject embedding 初始化
- test-time adaptation，仅更新最后一层

## 10. 评测设计

## 10.1 必报指标

每次实验必须同时报告:

- `ME`
- `SDE`
- `MAE`
- `RMSE`
- `Pearson r`
- `R^2`
- `Bland-Altman`

## 10.2 必做的三层评测

### 评测一: PulseDB calibration-free subject-wise

用途:

- 主比较基准
- 观察真正的个体外泛化能力

### 评测二: PulseDB AAMI test

用途:

- 判断是否接近标准化门槛

要求:

- 每个 segment 只输出一对 `SBP/DBP`
- 单独报告 SBP 和 DBP
- 单独报告 calibration-free 和 calibration-light

### 评测三: 外部数据集测试

用途:

- 看 domain shift 后掉多少

建议:

- 不要求外部集也达到最终门槛
- 但要量化 drop，并解释原因

## 10.3 分组误差分析

强烈建议每次大实验后都出以下分组报表:

- 按 SBP 区间
- 按 DBP 区间
- 按年龄
- 按性别
- 按 BMI
- 按 HR
- 按 signal quality
- 按数据域 `MIMIC / VitalDB`

很多模型总体 MAE 不错，但高血压区间误差非常差，这在血压任务里是硬伤。

## 11. 里程碑和验收门槛

这里给你一组实际可执行的门槛，而不是“最后直接冲 5/8”。

### M1: 数据工程通过

- 能稳定下载、解压、索引 PulseDB
- 能从 VitalDB 自动筛出 `ECG_II + PLETH + ART`
- 质控脚本输出可复现日志

### M2: 特征基线通过

- 在 subject-wise 内部测试上，DBP 明显优于简单均值预测
- 能确认 PAT、PPG 形态、HR、demographics 的边际贡献

### M3: 双分支深度模型通过

建议门槛:

- `DBP MAE <= 4.5`
- `SBP MAE <= 6.5`

如果达不到，优先排查:

- 数据泄漏是否被堵住后性能“恢复真实值”
- 标签噪声
- 时延特征是否失真

### M4: 多任务模型通过

建议门槛:

- `DBP MAE <= 4.0`
- `SBP MAE <= 6.0`
- AAMI 风格测试中 `ME/SDE` 明显收敛

### M5: 轻校准模型冲线

最终重点门槛:

- `SBP/DBP 的 MAE <= 5`
- `SBP/DBP 的 RMSE < 8`
- 同时看 `|ME| <= 5` 与 `SDE <= 8`

这是最有希望打到你目标的阶段。

### M6: Calibration-free 冲刺

如果最终要在 calibration-free 上也达成同样目标:

- 把它定义成 `stretch goal`
- 不要把项目是否成功完全绑定在这一条上

## 12. 10 周执行排期

### 第 1 周

- 搭数据目录和索引
- 下载 PulseDB 主子集和 Vital-only 子集
- 跑通 VitalDB 读取和病例筛选

### 第 2 周

- 完成滤波、beat 检测、标签生成、质控
- 固化 subject-wise split
- 生成训练清单和实验元数据表

### 第 3 周

- 做 LightGBM/XGBoost 特征基线
- 输出第一版特征重要性

### 第 4 周

- 做双分支 1D CNN/ResNet 回归基线
- 固化训练框架、日志、可视化

### 第 5 周

- 加入 MAP 联合预测
- 加入 ABP 辅助重建头

### 第 6 周

- 在 Vital-only 子集上接入 PAT/PTT 及高精度时延特征
- 做时延分支消融

### 第 7 周

- 接入 demographics
- 接入 domain id
- 做 bin-balanced sampling

### 第 8 周

- 做 calibration-light 分支
- 测 1-point / 2-point / 3-point 校准效果

### 第 9 周

- 做外部数据集冻结评测
- 完成误差分层与 Bland-Altman 分析

### 第 10 周

- 定版最优模型
- 整理 ablation table
- 准备论文或项目汇报材料

## 13. 工程实现建议

推荐技术栈:

- `Python`
- `PyTorch`
- `wfdb`
- `vitaldb`
- `numpy / pandas / polars`
- `scipy`
- `lightgbm`
- `xgboost`
- `neurokit2` 或 `biosppy`
- `wandb` 或 `mlflow`

数据组织建议:

- 原始数据层 `raw/`
- 预处理层 `processed/`
- 片段索引层 `manifests/`
- 实验配置层 `configs/`
- 结果层 `reports/`

不要把“切片后的 numpy 文件满地都是”作为长期方案。优先考虑:

- `parquet + manifest`
- `hdf5`
- `zarr`
- `webdataset`

## 14. 这个目标最关键的 5 个风险

### 风险 1: 数据泄漏

这是公开数据 BP 任务里最常见的问题。

应对:

- 只做 subject-wise split
- 代码层面校验 subject 不交叉

### 风险 2: ECG-PPG 错位

这会直接打废 PAT/PTT。

应对:

- timing 分析优先使用 VitalDB 或 PulseDB Vital-only 子集

### 风险 3: ABP 标签噪声

导管波形也会有伪迹。

应对:

- 独立做 ABP 质量判别
- 用中位数标签，不用单点极值

### 风险 4: ICU/手术域偏差

公开数据多来自 ICU 或手术室，不等于日常 wearable 场景。

应对:

- 分域训练和分域报告
- 保留外部测试

### 风险 5: SBP 难于 DBP

这是常态，不是你模型写错了。

应对:

- 重点做高压区 oversampling
- 加 ABP 波形辅助任务
- 在 Vital 对齐子集上强化 timing 分支

## 15. 最终推荐路线

如果你要我只给一条最务实的路线，我建议你直接这么做:

1. 用 `PulseDB v2_0` 做主训练和主评测
2. 用 `PulseDB supplementary Vital-only subsets` 做 timing-aware 分支和 AAMI 评测
3. 主模型采用 `双分支 1D 编码器 + 手工时延特征 + 多任务 ABP 重建`
4. 始终并行维护 `calibration-free` 与 `calibration-light`
5. 先把 `轻校准` 打到 `MAE <= 5 / RMSE < 8`
6. 再把 `calibration-free` 当冲刺目标

如果只押一个单点判断:

- `想在公开 ECG+PPG 数据上稳定达到你的目标，最现实的落地路径是 “强约束数据划分 + Vital 对齐分支 + 多任务学习 + 轻校准”`。

## 16. 关键参考

- PulseDB 论文: https://www.frontiersin.org/journals/digital-health/articles/10.3389/fdgth.2022.1090854/full
- PulseDB 仓库: https://github.com/pulselabteam/PulseDB
- VitalDB 文档: https://vitaldb.net/docs/?documentId=13qqajnNZzkN7NZ9aXnaQ-47NWy7kx-a6gbrcEsi-gak
- VitalDB 数据集 API 示例: https://vitaldb.net/dataset/?documentId=1j702xfDef7RNhfZANQQt7tkzzbin2FVe9GAnleDSyzI&query=lib&sectionId=h.nf1opzz2wvhj
- MIMIC-III Waveform Database Matched Subset: https://physionet.org/content/mimic3wdb-matched/1.0/
- MIMIC-IV Waveform Database: https://physionet.org/content/mimic4wdb/
- UCI Cuff-Less Blood Pressure Estimation: https://archive-beta.ics.uci.edu/dataset/340/cuff+less+blood+pressure+estimation
- 数据泄漏问题论文入口: https://keio.elsevierpure.com/en/publications/investigation-of-data-leakage-in-deep-learning-based-blood-pressu
- PPG 基准研究: https://pubmed.ncbi.nlm.nih.gov/36944668/
