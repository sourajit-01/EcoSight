"""Build geospatial products for a private, bounded analysis job."""
from pathlib import Path

import numpy as np

from geospatial.catalog import SENTINEL, item, scene_metadata
from geospatial.demodata import export_labels
from geospatial.indices import indices, summary
from geospatial.visuals import CLASS_NAMES, render
from ml.change_detection.change import residual_offset, semantic_change, spectral_change
from ml.preprocessing.raster import make_grid, scene_stack, write_cog


def analyze(payload: dict, output: Path, checkpoint: Path):
    grid = make_grid(payload["bounds"], payload["resolution"])
    polygon = {"type":"Polygon","coordinates":[payload["points"]+[payload["points"][0]]]} if payload["points"] else None
    ids=[payload["id"]] + ([payload["compare_id"]] if payload.get("compare_id") else [])
    scenes=sorted((item(payload["collection"],id_) for id_ in ids),key=lambda s:s["properties"]["datetime"])
    output.mkdir(parents=True,exist_ok=True)
    products=[produce(scene,grid,polygon,output,checkpoint,key,payload["resolution"],i==len(scenes)-1)
              for i,(scene,key) in enumerate(zip(scenes,["observation"] if len(scenes)==1 else ["earlier","observation"]))]
    result, stack, valid, labels, values = products[-1]
    result.update(regionBounds=payload["bounds"],regionPoints=payload["points"])
    if len(products)==2:
        previous, first, first_valid, first_labels, first_values = products[0]
        pixel_area=abs(grid.transform.a*grid.transform.e)/1e6
        delta,changed,metadata=spectral_change(first_values["NDVI"],values["NDVI"],pixel_area)
        both=valid & first_valid
        if not both.any():
            raise ValueError("The scenes have no overlapping clear pixels in this region")
        render(output/"change.webp",np.where(changed,delta,0),both,grid,"greenness")
        write_cog(output/"ndvi-delta.tif",delta,grid,np.nan,{"threshold":"0.2","kind":"NDVI difference"})
        result.update(previous=previous,change=metadata,registrationDiagnostic=residual_offset(first[2],stack[2],both))
        if labels is not None and first_labels is not None:
            matched,transitions,areas=semantic_change(first_labels,labels,pixel_area)
            for key,mask in transitions.items():
                render(output/(key+".webp"),mask.astype("uint8"),matched,grid,"change")
            result["semanticChanges"]=areas
    return result


def produce(reference,grid,polygon,output,checkpoint,key,resolution,is_latest):
    stack, valid = scene_stack(reference,grid,polygon)
    if not valid.any():
        raise ValueError("The selected scene has no clear pixels within this region")
    coords = render(output/(key+".webp"), stack[[2,1,0]], valid, grid)
    values = indices(stack)
    tags={"scene":reference["id"],"collection":reference["collection"]}
    for name,raster in values.items():
        render(output/(key+"-"+name+".webp"),raster,valid,grid,name)
    write_cog(output/(key+"-indices.tif"),np.stack(list(values.values())),grid,np.nan,tags,descriptions=list(values))
    result = dict(scene_metadata(reference), key=key, coordinates=coords, gridResolution=resolution,
                  stats={name:summary(index) for name,index in values.items()},
                  validPercent=float(valid.mean()*100), landCover=False)
    labels=None
    if reference["collection"] == SENTINEL and checkpoint.is_file() and resolution == 35:
        from ml.inference.sliding import predict_checkpoint
        labels,confidence,performance=predict_checkpoint(stack, valid, checkpoint)
        if not is_latest:
            return result,stack,valid,labels,values
        render(output/"land-cover.webp",labels,valid,grid,"classes")
        render(output/"confidence.webp",confidence,valid,grid,"NDVI")
        write_cog(output/"land-cover.tif",labels,grid,255,tags,categorical=True)
        write_cog(output/"confidence.tif",confidence,grid,np.nan,tags)
        pixel_area=abs(grid.transform.a*grid.transform.e)/1e6
        result.update(landCover=True,cover=[{"id":i,"name":name,"percent":float((labels==i).sum()*100/valid.sum()),
                                            "area":float((labels==i).sum()*pixel_area)}
                                           for i,name in enumerate(CLASS_NAMES)], inference=performance)
        try:
            export_labels(output/"land-cover.geojson",labels,grid,valid,"EcoSight U-Net")
        except ValueError:
            result["landCoverGeojson"]=False
        else:
            result["landCoverGeojson"]=True
    return result,stack,valid,labels,values
