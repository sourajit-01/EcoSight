"""Train and evaluate a 13-band ResNet-18 or Vision Transformer on the baseline split."""
import argparse
import json
from pathlib import Path
from time import perf_counter

import numpy as np
from PIL import Image
import rasterio
from sklearn.metrics import classification_report, confusion_matrix, f1_score
import torch
from torch import nn
from torch.nn import functional as F
from torch.utils.data import DataLoader, Dataset
from torchvision import models


class EuroSAT(Dataset):
    def __init__(self,rows,root,names,training):
        self.rows=rows
        self.root=root
        self.names=names
        self.training=training

    def __len__(self):
        return len(self.rows)

    def __getitem__(self,index):
        row=self.rows[index]
        with rasterio.open(self.root/row["image"]) as source:
            image=torch.from_numpy(source.read().astype("float32")/10_000)
        image=torch.clamp(image*4-0.5,-1,2)
        if self.training and torch.rand(())<.5:
            image=image.flip(-1)
        return image,self.names.index(row["label"])


def expand_channels(original):
    layer=nn.Conv2d(13,original.out_channels,original.kernel_size,stride=original.stride,
                    padding=original.padding,bias=original.bias is not None)
    with torch.no_grad():
        weight=original.weight.clone()
        layer.weight.copy_(weight.mean(1,keepdim=True).expand(-1,13,-1,-1)*3/13)
        layer.weight[:,[3,2,1]]=weight*3/13
        if original.bias is not None:
            layer.bias.copy_(original.bias)
    return layer


def classifier(name,classes,pretrained):
    if name=="resnet18":
        model=models.resnet18(weights=models.ResNet18_Weights.DEFAULT if pretrained else None)
        model.conv1=expand_channels(model.conv1)
        model.fc=nn.Linear(model.fc.in_features,classes)
        return model
    model=models.vit_b_16(weights=models.ViT_B_16_Weights.DEFAULT if pretrained else None)
    model.conv_proj=expand_channels(model.conv_proj)
    model.heads.head=nn.Linear(model.heads.head.in_features,classes)
    return nn.Sequential(nn.Upsample(size=(224,224),mode="bilinear",align_corners=False),model)


def grad_cam(model,image):
    activations=[]
    hook=model.layer4.register_forward_hook(lambda _module,_inputs,result: activations.append(result))
    try:
        model.eval()
        output=model(image[None])
        label=output[0].argmax()
        gradient=torch.autograd.grad(output[0,label],activations[0])[0]
        activation=(gradient.mean((-2,-1),keepdim=True)*activations[0]).sum(1,keepdim=True).relu()
        activation=F.interpolate(activation,size=image.shape[-2:],mode="bilinear",align_corners=False).detach().squeeze()
        return (activation/activation.max().clamp_min(1e-7)).cpu().numpy()
    finally:
        hook.remove()


def train(manifest,data,output,architecture,epochs,pretrained,device,seed):
    torch.manual_seed(seed)
    torch.set_num_threads(4)
    dataset=json.loads(manifest.read_text(encoding="utf-8"))
    rows=dataset["items"]
    names=sorted({row["label"] for row in rows})
    sets={split:EuroSAT([r for r in rows if r["split"]==split],data,names,split=="train")
          for split in ("train","validation","test")}
    loaders={key:DataLoader(value,batch_size=12 if architecture=="resnet18" else 4,shuffle=key=="train")
             for key,value in sets.items()}
    model=classifier(architecture,len(names),pretrained).to(device)
    optimizer=torch.optim.AdamW(model.parameters(),lr=.0007 if pretrained else .001)
    output.mkdir(parents=True,exist_ok=True)
    checkpoint=output/(architecture+".pt")
    history=[]
    best=-1
    for run in range(epochs):
        model.train()
        loss_total=0
        for image,target in loaders["train"]:
            image,target=image.to(device),target.to(device)
            optimizer.zero_grad(set_to_none=True)
            loss=F.cross_entropy(model(image),target)
            loss.backward()
            optimizer.step()
            loss_total+=loss.detach().item()*len(target)
        model.eval()
        truth,predicted=[],[]
        with torch.inference_mode():
            for image,target in loaders["validation"]:
                truth.extend(target.tolist())
                predicted.extend(model(image.to(device)).argmax(1).cpu().tolist())
        macro=float(f1_score(truth,predicted,average="macro",zero_division=0))
        result={"epoch":run+1,"val_macro_f1":macro,"train_loss":loss_total/len(sets["train"])}
        print(json.dumps(result),flush=True)
        history.append(result)
        if macro>best:
            best=macro
            torch.save({"model":model.state_dict(),"classes":names,"pretrained":pretrained},checkpoint)
    model.load_state_dict(torch.load(checkpoint,map_location=device,weights_only=True)["model"])
    truth,predicted,elapsed=[],[],0
    with torch.inference_mode():
        for image,target in loaders["test"]:
            image=image.to(device)
            start=perf_counter()
            guessed=model(image).argmax(1).cpu()
            elapsed+=perf_counter()-start
            truth.extend(target.tolist())
            predicted.extend(guessed.tolist())
    stats=classification_report(truth,predicted,labels=list(range(len(names))),target_names=names,
                                output_dict=True,zero_division=0)
    report={"model":architecture,"dataset":"EuroSAT-MS","pretrained":pretrained,"seed":seed,
            "accuracy":stats["accuracy"],"macroF1":stats["macro avg"]["f1-score"],"labels":names,"classification":stats,
            "counts":{key:len(value) for key,value in sets.items()},"validation":history,
            "confusion":confusion_matrix(truth,predicted,labels=list(range(len(names)))).tolist(),
            "milliseconds_per_patch":elapsed*1000/len(truth)}
    (output/(architecture+"-metrics.json")).write_text(json.dumps(report,indent=2),encoding="utf-8")
    if architecture=="resnet18":
        image,_=sets["test"][0]
        heat=grad_cam(model,image.to(device))
        rgb=np.moveaxis(np.clip(image[[3,2,1]].numpy()+.5,0,1),0,-1)
        overlay=(.7*rgb+.3*np.stack((heat,np.zeros_like(heat),1-heat),axis=-1))*255
        Image.fromarray(overlay.astype("uint8")).resize((256,256)).save(output/"resnet18-grad-cam.png")
    print(json.dumps({key:report[key] for key in ("accuracy","macroF1","counts")}),flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ("manifest","data","output"):
        parser.add_argument(key,type=Path)
    parser.add_argument("--architecture",choices=["resnet18","vit"],default="resnet18")
    parser.add_argument("--epochs",type=int,default=4)
    parser.add_argument("--pretrained",action="store_true")
    parser.add_argument("--device",default="cpu")
    parser.add_argument("--seed",type=int,default=42)
    train(**vars(parser.parse_args()))
