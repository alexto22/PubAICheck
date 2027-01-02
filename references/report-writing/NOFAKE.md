# NoFake reference excerpts

From [LagouSage/NoFake, PubPeer guide, lines 36–70](https://github.com/LagouSage/NoFake/blob/8b16d823d00d1d2a0130602b74bf0444f703d7e1/调查流程/PubPeer/评论与上传.md#L36-L70), distributed with the [MIT license](NOFAKE-LICENSE.txt). These are style references only. The examples are fictional. They supply no evidence, access or permission to publish. In PubAICheck, keep questions for authors in private follow-up. Use the local [writing rules](GUIDE.md) when adapting the examples.

## 二、把问题讲清楚

像给同领域同事指出原文中的具体一处。第一句直接说哪两处有何关系，顺手交代读者需要的实验背景。接着给能验证的范围、一个有代表性的例子或一处形态细节。最后一句写直接影响，确需作者补充信息时再问一个具体问题。读者无需先通读整篇论文。

不复述标题和作者履历，不列调查编号，不反复用 “Could the authors…” 开头。去掉夸张形容、泛泛的诚信宣言、催促调查和成串索要原始资料的句子。不推断动机，不把“数列可由某规则重建”改写为“作者用这条规则造假”。删掉套话后保留必要限定，尤其是局部重叠、例外、可比范围和版本。

下面三段是虚构的写法示例，不能当作任何论文的实证或套用到下一篇。

**原始记录**

> Figure 2b reports six mice in the treated group. In the source sheet for that panel, columns D and G have the same reading at every time point, including the brief drop at 38 s. The six columns contain only five distinct traces. Which trace belongs to each mouse?
>
> 图 2b 的处理组标了 6 只小鼠。对应原表的 D 列和 G 列逐点相同，连第 38 秒的短暂下降也一致。6 列里只有 5 条不同的曲线。每只小鼠对应哪条曲线？

**图片复用**

> The left panel of Fig. 3c is labelled “vehicle” and the right panel “drug”. After rotating the right panel by 180°, the forked vessel and the three nuclei beside it line up with those in the lower left of the vehicle image. The marked areas show the same field under two treatment labels.
>
> 图 3c 左图标为溶剂对照，右图标为给药。把右图旋转 180°，分叉的血管和旁边三个细胞核都与左图左下角重合。两种处理标签下的标记区域来自同一视野。

**计算研究**

> Table 2 describes the test set as patients the model had not seen during training. In the archived split files for fold 3, 12 of the 80 test patients also appear in the training file. Their scans have different filenames, but the patient IDs match. The reported score for this fold therefore includes patients seen during training.
>
> 表 2 说测试集中的患者都没参与训练。归档的第 3 折名单显示，80 名测试患者中有 12 名也出现在训练名单里。两边扫描文件名不同，患者编号相同。因此，这一折的成绩包含了训练时见过的患者。

实际稿件补上可定位的表名、行列、代码版本或链接。只使用公开且适合展示的材料，避免展示患者身份信息。把正文读一遍，确认每个数字和方位都能从对应证据找到依据。

## 三、配图只回答同一个问题

通常一项一张图。原件与标记放在一起，单张看不清关键细节才拆图。图片紧随对应段落。语言解释保留为可编辑文字，图中只放必要标签、箭头和短注。尺寸与两版对应按交付标准（原文引用，本文档的版式请参阅本地 [SLIDES.md](../SLIDES.md)）。

- 原表保留表名、列头、行号和足以说明组别的原值。长序列可展示局部，注明完整核对范围及例外。不要用重绘柱图代替原始记录。
- 图片复用要能看到两边原图、对应标签和关键位置。若需旋转、镜像或裁剪，另示实际变换和对齐结果。只框相符区域，保留周围结构。
- 代码或样本划分问题保留仓库版本、有关行与实际输入输出。图中用小段原始上下文，正文给可追溯的链接。不要只截一条报错。
