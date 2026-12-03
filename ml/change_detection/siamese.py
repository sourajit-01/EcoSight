"""Siamese change model for paired and independently labeled observations."""
import torch
from torch import nn

from ml.segmentation.models import UNet


class SiameseChange(nn.Module):
    def __init__(self,channels=6,width=12):
        super().__init__()
        self.shared=UNet(channels=channels,classes=width,width=width)
        self.head=nn.Sequential(nn.Conv2d(width*3,width,3,padding=1),nn.ReLU(),nn.Conv2d(width,2,1))

    def forward(self,inputs):
        before,after=inputs.chunk(2,dim=1)
        first,second=self.shared.features(before),self.shared.features(after)
        return self.head(torch.cat((first,second,(second-first).abs()),dim=1))
