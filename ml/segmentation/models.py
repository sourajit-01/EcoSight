"""Compact multispectral segmentation models."""
import torch
from torch import nn
from torch.nn import functional as F


def double_conv(source, target):
    return nn.Sequential(nn.Conv2d(source, target, 3, padding=1, bias=False), nn.BatchNorm2d(target), nn.ReLU(True),
                         nn.Conv2d(target, target, 3, padding=1, bias=False), nn.BatchNorm2d(target), nn.ReLU(True))


class UNet(nn.Module):
    def __init__(self, channels=6, classes=11, width=12):
        super().__init__()
        self.first = double_conv(channels, width)
        self.second = double_conv(width, width*2)
        self.third = double_conv(width*2, width*4)
        self.center = double_conv(width*4, width*8)
        self.decode3 = double_conv(width*12, width*4)
        self.decode2 = double_conv(width*6, width*2)
        self.decode1 = double_conv(width*3, width)
        self.head = nn.Conv2d(width, classes, 1)

    @staticmethod
    def up(inputs, skip):
        return torch.cat((F.interpolate(inputs, size=skip.shape[-2:], mode="bilinear", align_corners=False), skip), 1)

    def features(self, inputs):
        first = self.first(inputs)
        second = self.second(F.max_pool2d(first, 2))
        third = self.third(F.max_pool2d(second, 2))
        center = self.center(F.max_pool2d(third, 2))
        third = self.decode3(self.up(center, third))
        second = self.decode2(self.up(third, second))
        return self.decode1(self.up(second, first))

    def forward(self, inputs):
        return self.head(self.features(inputs))


def build_model(name, classes):
    if name == "unet":
        return UNet(classes=classes)
    import segmentation_models_pytorch as smp
    if name == "deeplabv3plus":
        return smp.DeepLabV3Plus(encoder_name="resnet34", encoder_weights=None, in_channels=6, classes=classes)
    if name == "segformer":
        return smp.Segformer(encoder_name="mit_b0", encoder_weights=None, in_channels=6, classes=classes)
    raise ValueError(f"Unsupported segmentation architecture: {name}")


def normalize(data):
    import numpy as np
    return np.nan_to_num(np.clip(data / .45, -.25, 2), nan=0).astype("float32")


def hybrid_loss(logits, target, weights):
    ce = F.cross_entropy(logits, target, weight=weights, ignore_index=255)
    mask = target != 255
    probability = logits.softmax(1) * mask[:, None]
    labels = F.one_hot(target.masked_fill(~mask, 0), logits.shape[1]).permute(0, 3, 1, 2) * mask[:, None]
    sums = (0, 2, 3)
    intersection = (probability * labels).sum(sums)
    count = labels.sum(sums)
    dice = (2 * intersection + 1) / (probability.sum(sums) + count + 1)
    return ce + .5 * (1 - dice[count > 0].mean())
