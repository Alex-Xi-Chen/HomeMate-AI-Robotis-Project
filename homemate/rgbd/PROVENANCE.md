# PointNet++ 的来源与迁移

本模块移植自 Alex-Xi-Chen 的 [3D Point Cloud Classification with Deep Learning · PointNet Optimization](https://github.com/Alex-Xi-Chen/3D-Point-Cloud-Classification-with-Deep-Learning-PointNet-Optimization/tree/cd6f08cd84c186c03db5ac2505e02cb4c9ada485)。固定版本为 `cd6f08cd84c186c03db5ac2505e02cb4c9ada485`。沿用上游的 [MIT 许可及版权声明](LICENSE-PointNet.txt)，原文件见 [MSG/LICENSE](https://github.com/Alex-Xi-Chen/3D-Point-Cloud-Classification-with-Deep-Learning-PointNet-Optimization/blob/cd6f08cd84c186c03db5ac2505e02cb4c9ada485/MSG/LICENSE)。

| 上游源码 | HomeMate 中的用途 |
| --- | --- |
| [MSG/models/pointnet2_utils.py](https://github.com/Alex-Xi-Chen/3D-Point-Cloud-Classification-with-Deep-Learning-PointNet-Optimization/blob/cd6f08cd84c186c03db5ac2505e02cb4c9ada485/MSG/models/pointnet2_utils.py) | [abstraction.py](abstraction.py) 中的多尺度球查询、分支特征提取和聚合 |
| [SSG/models/pointnet2_utils.py](https://github.com/Alex-Xi-Chen/3D-Point-Cloud-Classification-with-Deep-Learning-PointNet-Optimization/blob/cd6f08cd84c186c03db5ac2505e02cb4c9ada485/SSG/models/pointnet2_utils.py) | 共用采样与索引、单尺度和全局抽象层 |
| [MSG/models](https://github.com/Alex-Xi-Chen/3D-Point-Cloud-Classification-with-Deep-Learning-PointNet-Optimization/tree/cd6f08cd84c186c03db5ac2505e02cb4c9ada485/MSG/models) 与 [SSG/models](https://github.com/Alex-Xi-Chen/3D-Point-Cloud-Classification-with-Deep-Learning-PointNet-Optimization/tree/cd6f08cd84c186c03db5ac2505e02cb4c9ada485/SSG/models) | [pointnet.py](pointnet.py) 重新配置两级局部抽象、全局池化和分类头，SSG 保留跨层残差路径 |

采样起点固定，最远点采样增量更新距离，球内邻居按距离截取。为在 CPU 上处理单视角残缺点云，输入改成 256 个 XYZ 点，采样中心数调整为 40 和 10，缩减通道数并改为三分类。保留未归一化的坐标用于估计米制位姿。

[MSG 与 SSG 权重](weights/)均由 HomeMate 在 [MuJoCo 可见表面数据](../../docs/rgbd/training/visible.npz) 上从头训练，未使用上游检查点。原项目的分类精度与本项目的抓取率使用不同任务和数据，不能直接比较。详见[训练与对照实验](../../docs/rgbd/README.md)。
