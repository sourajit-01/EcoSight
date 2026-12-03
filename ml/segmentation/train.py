"""Train on geospatial chips with location-level splits and held-out evaluation."""
import argparse
from contextlib import nullcontext
import json
from pathlib import Path
import random

import numpy as np
from PIL import Image
import torch
from torch.utils.data import DataLoader, Dataset
import yaml

from geospatial.visuals import CLASS_COLORS, CLASS_NAMES
from ml.evaluation.segmentation import score
from ml.inference.sliding import predict
from ml.segmentation.models import build_model, hybrid_loss, normalize


class Windows(Dataset):
    def __init__(self, files, size, stride, training):
        self.windows = []
        self.training = training
        self.size = size
        self.sites = {}
        for file in files:
            with np.load(file) as data:
                image, labels = data["image"],data["labels"]
            self.sites[file.stem] = image,labels
            h,w=labels.shape
            for y in range(0,h-size+1,stride):
                for x in range(0,w-size+1,stride):
                    if (labels[y:y+size,x:x+size] != 255).mean()>.75:
                        self.windows.append((file.stem,y,x))
        if not self.windows:
            raise ValueError("No clear, labeled chips in this split")

    def __len__(self):
        return len(self.windows)

    def __getitem__(self,index):
        site,y,x=self.windows[index]
        pixels,labels=self.sites[site]
        s=self.size
        sample=normalize(pixels[:,y:y+s,x:x+s])
        label=labels[y:y+s,x:x+s].astype("int64")
        if self.training:
            flips=random.choice([(),(-1,),(-2,),(-1,-2)])
            sample=np.flip(sample,axis=flips)*random.uniform(.96,1.04)
            label=np.flip(label,axis=flips)
        return np.ascontiguousarray(sample,dtype="float32"),np.ascontiguousarray(label)


def train(config, data, output, device, tracking=None):
    options=yaml.safe_load(config.read_text(encoding="utf-8"))
    seed=options["seed"]
    torch.manual_seed(seed)
    torch.set_num_threads(options.get("cpu_threads",4))
    random.seed(seed)
    np.random.seed(seed)
    output.mkdir(parents=True,exist_ok=True)
    manifest=json.loads((data/"manifest.json").read_text(encoding="utf-8"))
    rows=manifest["sites"]
    if len({row["site"] for row in rows}) != len(rows):
        raise ValueError("Each site must appear in one geographic partition")
    files={split:[data/row["file"] for row in rows if row["split"]==split] for split in ("train","validation","test")}
    size=options["chip_size"]
    training=Windows(files["train"],size,options["stride"],True)
    validation=Windows(files["validation"],size,size,False)
    counts=np.zeros(256)
    for _,mask in training.sites.values():
        counts+=np.bincount(mask.ravel(),minlength=256)
    counts=counts[:len(CLASS_NAMES)]
    smooth=np.sqrt(np.maximum(1,counts.max())/np.maximum(1,counts))
    weights=torch.tensor(np.where(counts>0,np.minimum(6,smooth),0),dtype=torch.float32,device=device)
    architecture=options["architecture"]
    model=build_model(architecture,len(CLASS_NAMES)).to(device)
    optimizer=torch.optim.AdamW(model.parameters(),lr=options["learning_rate"])
    scheduler=torch.optim.lr_scheduler.ReduceLROnPlateau(optimizer,patience=2,factor=.5)
    mixed=device.startswith("cuda")
    scaler=torch.amp.GradScaler("cuda",enabled=mixed)
    loaders=[DataLoader(dataset,batch_size=options["batch_size"],shuffle=i==0) for i,dataset in enumerate((training,validation))]
    history,best,patience=[],float("inf"),0
    checkpoint=output/"unet.pt"
    if tracking:
        import mlflow
        mlflow.set_tracking_uri(tracking)
        mlflow.set_experiment("EcoSight segmentation")
        run=mlflow.start_run()
    else:
        run=nullcontext()
    with run:
        if tracking:
            mlflow.log_params(options)
        for epoch in range(options["epochs"]):
            losses=[]
            for i,loader in enumerate(loaders):
                fitting=i==0
                model.train(fitting)
                total=0
                for image,label in loader:
                    image,label=image.to(device),label.to(device)
                    if fitting:
                        optimizer.zero_grad(set_to_none=True)
                    with torch.set_grad_enabled(fitting),torch.autocast(device_type="cuda",enabled=mixed):
                        loss=hybrid_loss(model(image),label,weights)
                    if fitting:
                        scaler.scale(loss).backward()
                        scaler.step(optimizer)
                        scaler.update()
                    total+=float(loss.detach())*len(image)
                losses.append(total/len(loader.dataset))
            row={"epoch":epoch+1,"train_loss":losses[0],"val_loss":losses[1]}
            history.append(row)
            print(json.dumps(row),flush=True)
            if tracking:
                mlflow.log_metrics({"train_loss":losses[0],"val_loss":losses[1]},step=epoch+1)
            scheduler.step(losses[1])
            if losses[1]<best:
                best,patience=losses[1],0
                torch.save({"architecture":architecture,"classes":len(CLASS_NAMES),"model":model.state_dict()},checkpoint)
            else:
                patience+=1
                if patience>=options["patience"]:
                    break
        model.load_state_dict(torch.load(checkpoint,map_location=device,weights_only=True)["model"])
        result={"architecture":architecture,"train_chips":len(training),"validation_chips":len(validation),
                "config":options,"history":history,"provenance":manifest,"tests":[]}
        for file in files["test"]:
            with np.load(file) as chip:
                sample,truth=chip["image"],chip["labels"]
            predicted,confidence,latency=predict(model,sample,np.isfinite(sample).all(0),len(CLASS_NAMES),device=device)
            result["tests"].append(dict(score(predicted,truth,CLASS_NAMES,.001225),site=file.stem,latency=latency))
            colors=np.zeros((256,3),dtype="uint8")
            for j,color in enumerate(CLASS_COLORS):
                colors[j]=tuple(bytes.fromhex(color[1:]))
            Image.fromarray(np.concatenate((colors[truth],colors[predicted]),axis=1)).save(output/(file.stem+"-reference-and-prediction.png"))
        result["mean_iou"]=float(np.mean([x["mean_iou"] for x in result["tests"]]))
        result["mean_dice"]=float(np.mean([x["mean_dice"] for x in result["tests"]]))
        (output/"segmentation-metrics.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
        if tracking:
            mlflow.log_metrics({k:result[k] for k in ("mean_iou","mean_dice")})
            mlflow.log_artifact(checkpoint)
            mlflow.log_artifact(output/"segmentation-metrics.json")


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("config",type=Path)
    cli.add_argument("data",type=Path)
    cli.add_argument("output",type=Path)
    cli.add_argument("--device",default="cpu")
    cli.add_argument("--tracking")
    train(**vars(cli.parse_args()))
