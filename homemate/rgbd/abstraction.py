"""HomeMate port of Alex-Xi-Chen's PointNet++ MSG/SSG set abstraction layers.

Source cd6f08cd84c186c03db5ac2505e02cb4c9ada485, MSG and SSG/models/pointnet2_utils.py.
MIT, Copyright (c) 2019 benny. See LICENSE-PointNet.txt and PROVENANCE.md.
"""

import torch
import torch.nn.functional as F
from torch import nn


def index_points(points, idx):
    """

    Input:
        points: input points data, [B, N, C]
        idx: sample index data, [B, S]
    Return:
        new_points:, indexed points data, [B, S, C]
    """
    device = points.device
    B = points.shape[0]
    view_shape = list(idx.shape)
    view_shape[1:] = [1] * (len(view_shape) - 1)
    repeat_shape = list(idx.shape)
    repeat_shape[0] = 1
    batch_indices = (
        torch.arange(B, dtype=torch.long)
        .to(device)
        .view(view_shape)
        .repeat(repeat_shape)
    )
    new_points = points[batch_indices, idx, :]
    return new_points


def farthest_point_sample(xyz, npoint):
    """
    Input:
        xyz: pointcloud data, [B, N, 3]
        npoint: number of samples
    Return:
        centroids: sampled pointcloud index, [B, npoint]
    """
    device = xyz.device
    B, N, _C = xyz.shape
    centroids = torch.zeros(B, npoint, dtype=torch.long).to(device)
    distance = torch.ones(B, N).to(device) * 1e10
    farthest = (xyz - xyz.mean(1, keepdim=True)).square().sum(-1).argmax(-1)
    batch_indices = torch.arange(B, dtype=torch.long).to(device)
    for i in range(npoint):
        centroids[:, i] = farthest
        centroid = xyz[batch_indices, farthest, :].view(B, 1, 3)
        dist = torch.sum((xyz - centroid) ** 2, -1)
        distance = torch.minimum(distance, dist)
        farthest = torch.max(distance, -1)[1]
    return centroids


def query_ball_point(radius, nsample, xyz, new_xyz):
    """
    Input:
        radius: local region radius
        nsample: max sample number in local region
        xyz: all points, [B, N, 3]
        new_xyz: query points, [B, S, 3]
    Return:
        group_idx: grouped points index, [B, S, nsample]
    """
    # Nearest K inside the ball, repeat the centre for short neighbourhoods.
    dist, idx = torch.cdist(new_xyz, xyz).topk(nsample, largest=False, sorted=True)
    return torch.where(dist <= radius, idx, idx[:, :, :1])


def sample_and_group(npoint, radius, nsample, xyz, points, returnfps=False):
    """
    Input:
        npoint:
        radius:
        nsample:
        xyz: input points position data, [B, N, 3]
        points: input points data, [B, N, D]
    Return:
        new_xyz: sampled points position data, [B, npoint, nsample, 3]
        new_points: sampled points data, [B, npoint, nsample, 3+D]
    """
    B, _N, C = xyz.shape
    S = npoint
    fps_idx = farthest_point_sample(xyz, npoint)  # [B, npoint, C]
    new_xyz = index_points(xyz, fps_idx)
    idx = query_ball_point(radius, nsample, xyz, new_xyz)
    grouped_xyz = index_points(xyz, idx)  # [B, npoint, nsample, C]
    grouped_xyz_norm = grouped_xyz - new_xyz.view(B, S, 1, C)

    if points is not None:
        grouped_points = index_points(points, idx)
        new_points = torch.cat(
            [grouped_xyz_norm, grouped_points], dim=-1
        )  # [B, npoint, nsample, C+D]
    else:
        new_points = grouped_xyz_norm
    if returnfps:
        return new_xyz, new_points, grouped_xyz, fps_idx
    else:
        return new_xyz, new_points


def sample_and_group_all(xyz, points):
    """
    Input:
        xyz: input points position data, [B, N, 3]
        points: input points data, [B, N, D]
    Return:
        new_xyz: sampled points position data, [B, 1, 3]
        new_points: sampled points data, [B, 1, N, 3+D]
    """
    device = xyz.device
    B, N, C = xyz.shape
    new_xyz = torch.zeros(B, 1, C).to(device)
    grouped_xyz = xyz.view(B, 1, N, C)
    if points is not None:
        new_points = torch.cat([grouped_xyz, points.view(B, 1, N, -1)], dim=-1)
    else:
        new_points = grouped_xyz
    return new_xyz, new_points


class PointNetSetAbstraction(nn.Module):
    def __init__(
        self,
        npoint,
        radius,
        nsample,
        in_channel,
        mlp,
        group_all,
        deepen: int = 0,
        widen: float = 1.0,
        residual: bool = False,
    ):
        super().__init__()
        self.npoint = npoint
        self.radius = radius
        self.nsample = nsample
        self.group_all = group_all

        # --- our modification: Kaiwen ---
        self.deepen = deepen
        self.widen = widen
        self.residual = residual

        # process MLP widths for deepening / widening
        orig_mlp = list(mlp)
        proc_mlp = [round(c * widen) for c in orig_mlp]  # widen
        if deepen > 0:
            proc_mlp = proc_mlp + [proc_mlp[-1]] * deepen  # deepen

        # First layer is factored out as an explicit 1x1 conv
        first_out = proc_mlp[0]

        # NEW: explicit 1x1 conv before the MLP
        self.conv1x1 = nn.Conv2d(in_channel, first_out, 1)
        self.bn1x1 = nn.BatchNorm2d(first_out)

        # Remaining MLP layers
        self.mlp_convs = nn.ModuleList()
        self.mlp_bns = nn.ModuleList()
        last_channel = first_out

        for out_channel in proc_mlp[1:]:
            self.mlp_convs.append(nn.Conv2d(last_channel, out_channel, 1))
            self.mlp_bns.append(nn.BatchNorm2d(out_channel))
            last_channel = out_channel
        self.out_channels = last_channel

        # --- NEW: residual projection (if needed) from conv1x1 output → final channels ---
        if residual:
            if first_out != last_channel:
                self.res_proj = nn.Sequential(
                    nn.Conv2d(first_out, last_channel, 1), nn.BatchNorm2d(last_channel)
                )
            else:
                self.res_proj = nn.Identity()
            self.out_channels = last_channel
        else:
            self.res_proj = None
            self.out_channels = last_channel

    def forward(self, xyz, points):
        """
        Input:
            xyz: input points position data, [B, C, N]
            points: input points data, [B, D, N]
        Return:
            new_xyz: sampled points position data, [B, C, S]
            new_points_concat: sample points feature data, [B, D', S]
        """

        xyz = xyz.permute(0, 2, 1)
        if points is not None:
            points = points.permute(0, 2, 1)

        if self.group_all:
            new_xyz, new_points = sample_and_group_all(xyz, points)
        else:
            new_xyz, new_points = sample_and_group(
                self.npoint, self.radius, self.nsample, xyz, points
            )
        # new_xyz: sampled points position data, [B, npoint, C]
        # new_points: sampled points data, [B, npoint, nsample, C+D]
        new_points = new_points.permute(0, 3, 2, 1)  # [B, C+D, nsample,npoint]

        # --- NEW: explicit 1×1 conv before MLP ---
        x = F.relu(self.bn1x1(self.conv1x1(new_points)))
        x0 = x  # for residual

        # --- MLP stack ---
        for conv, bn in zip(self.mlp_convs, self.mlp_bns):
            x = F.relu(bn(conv(x)))

        # --- intra-SA residual (if you defined self.res_proj in __init__) ---
        if hasattr(self, "res_proj") and self.res_proj is not None:
            x = F.relu(self.res_proj(x0) + x)

        new_points = torch.max(x, 2)[0]
        new_xyz = new_xyz.permute(0, 2, 1)
        return new_xyz, new_points


class PointNetSetAbstractionMsg(nn.Module):
    def __init__(
        self,
        npoint,
        radius_list,
        nsample_list,
        in_channel,
        mlp_list,
        deepen=1,
        widen=1.5,
        residual=True,
    ):
        super().__init__()
        self.npoint = npoint
        self.radius_list = radius_list
        self.nsample_list = nsample_list
        # Options for deepening, widening and residual connections
        self.deepen = deepen
        self.widen = widen
        self.residual = residual

        # conv1x1_blocks: 1x1 conv before branch MLPs for each scale
        self.conv1x1_blocks = nn.ModuleList()
        # conv_blocks/bn_blocks hold the remaining MLP conv layers (starting from processed mlp_list[i][1:])
        self.conv_blocks = nn.ModuleList()
        self.bn_blocks = nn.ModuleList()
        # residual projection if needed per branch
        self.residual_projs = nn.ModuleList() if residual else None

        for i in range(len(mlp_list)):
            # process mlp_list for widening and deepening
            orig_branch = mlp_list[i]
            # widen channels
            proc_branch = [round(c * widen) for c in orig_branch]
            # deepen by appending copies of last channel
            if deepen > 0:
                proc_branch = proc_branch + [proc_branch[-1]] * deepen

            # first_out is the output channel of 1x1 conv
            first_out = proc_branch[0]
            conv1x1 = nn.Conv2d(in_channel + 3, first_out, 1)
            bn1x1 = nn.BatchNorm2d(first_out)
            self.conv1x1_blocks.append(nn.Sequential(conv1x1, bn1x1))

            convs = nn.ModuleList()
            bns = nn.ModuleList()
            last_channel = first_out
            # remaining mlp layers (if any)
            for out_channel in proc_branch[1:]:
                convs.append(nn.Conv2d(last_channel, out_channel, 1))
                bns.append(nn.BatchNorm2d(out_channel))
                last_channel = out_channel
            self.conv_blocks.append(convs)
            self.bn_blocks.append(bns)

            # setup residual projection if requested
            if residual:
                final_ch = last_channel
                if first_out != final_ch:
                    proj = nn.Sequential(
                        nn.Conv2d(first_out, final_ch, 1), nn.BatchNorm2d(final_ch)
                    )
                else:
                    proj = nn.Identity()
                self.residual_projs.append(proj)

    def forward(self, xyz, points):
        """
        Input:
            xyz: input points position data, [B, C, N]
            points: input points data, [B, D, N]
        Return:
            new_xyz: sampled points position data, [B, C, S]
            new_points_concat: sample points feature data, [B, D', S]
        """
        xyz = xyz.permute(0, 2, 1)
        if points is not None:
            points = points.permute(0, 2, 1)

        B, _N, C = xyz.shape
        S = self.npoint
        new_xyz = index_points(xyz, farthest_point_sample(xyz, S))
        new_points_list = []
        for i, radius in enumerate(self.radius_list):
            K = self.nsample_list[i]
            group_idx = query_ball_point(radius, K, xyz, new_xyz)
            grouped_xyz = index_points(xyz, group_idx)
            grouped_xyz -= new_xyz.view(B, S, 1, C)
            if points is not None:
                grouped_points = index_points(points, group_idx)
                grouped_points = torch.cat([grouped_points, grouped_xyz], dim=-1)
            else:
                grouped_points = grouped_xyz

            grouped_points = grouped_points.permute(0, 3, 2, 1)  # [B, D, K, S]

            # apply 1x1 conv (BN + ReLU) to enrich local features before branch MLPs
            conv1x1 = self.conv1x1_blocks[i]
            x = F.relu(conv1x1(grouped_points))
            x0 = x

            # apply remaining conv layers (if any)
            for j in range(len(self.conv_blocks[i])):
                conv = self.conv_blocks[i][j]
                bn = self.bn_blocks[i][j]
                x = F.relu(bn(conv(x)))

            # residual connection: add projection of x0 if enabled
            if self.residual:
                proj = self.residual_projs[i]
                res = proj(x0) if not isinstance(proj, nn.Identity) else x0
                x = F.relu(x + res)

            new_points = torch.max(x, 2)[0]  # [B, D', S]
            new_points_list.append(new_points)

        new_xyz = new_xyz.permute(0, 2, 1)
        new_points_concat = torch.cat(new_points_list, dim=1)
        return new_xyz, new_points_concat
