import numpy as np
import rasterio
from rasterio.transform import from_origin

from geospatial.indices import indices, summary
from ml.change_detection.change import residual_offset, semantic_change, spectral_change
from ml.classification.baseline import block_split
from ml.evaluation.segmentation import score
from ml.preprocessing.raster import Grid, make_grid, warp_band, write_cog


def test_spectral_indices_preserve_nodata():
    bands=np.array([[.1,np.nan],[.2,np.nan],[.3,np.nan],[.7,np.nan],[.9,np.nan],[.4,np.nan]],dtype="float32")[:,None]
    result=indices(bands)
    assert np.isclose(result["NDVI"][0,0],.4)
    assert np.isclose(result["NDWI"][0,0],-.5/.9)
    assert np.isclose(result["NDBI"][0,0],.2/1.6)
    assert np.isclose(result["NBR"][0,0],.3/1.1)
    assert np.isclose(result["EVI"][0,0],1/(.7+1.8-.75+1))
    assert all(np.isnan(values[0,1]) for values in result.values())
    assert summary(result["NDVI"])["pixels"]==1


def test_reprojection_cog_metadata(tmp_path):
    grid=Grid("EPSG:32645",from_origin(500000,2440000,35,35),32,32)
    data=np.arange(grid.width*grid.height,dtype="float32").reshape(grid.height,grid.width)
    data[0,0]=np.nan
    path=tmp_path/"reflectance.tif"
    write_cog(path,data,grid,np.nan,{"source":"test raster"},descriptions=["red"])
    with rasterio.open(path) as dataset:
        assert dataset.crs.to_epsg()==32645
        assert dataset.transform==grid.transform
        assert dataset.tags(ns="IMAGE_STRUCTURE")["LAYOUT"]=="COG"
        assert dataset.descriptions==("red",)
        assert dataset.tags()["source"]=="test raster"
    assert np.allclose(warp_band(str(path),grid),data,equal_nan=True)
    assert make_grid([88.54,21.84,88.87,22.12],35).crs=="EPSG:32645"


def test_change_statistics_intersect_clear_pixels_and_apply_area():
    before=np.array([[-.5,.6,np.nan],[0.,.4,.6]])
    after=np.array([[.7,.2,.1],[.2,np.nan,.5]])
    _,changed,metadata=spectral_change(before,after,.001225)
    assert changed.sum()==3
    assert np.isclose(metadata["area"],.003675)
    assert np.isclose(metadata["increaseArea"],.00245)
    assert np.isclose(metadata["decreaseArea"],.001225)
    assert np.isclose(metadata["coverage"],100*4/6)
    valid,classes,areas=semantic_change(np.array([9,1,255,2,3]),np.array([0,1,4,4,5]),1)
    assert valid.sum()==4 and areas["water-gain"]==1
    assert classes["forest-loss"][0] and areas["urban-gain"]==1 and areas["crop-conversion"]==1


def test_registration_reports_known_translation():
    original=np.random.default_rng(42).normal(size=(80,80))
    shifted=np.roll(original,(2,-3),axis=(0,1))
    result=residual_offset(original,shifted,np.ones(original.shape,dtype=bool))
    assert (result["row"],result["column"])==(-2,3)


def test_geographic_split_and_overlap_buffer():
    assert block_split(5000,5000)==block_split(95000,95000)
    assert block_split(97001,95000)[1]=="buffer"
    assert block_split(300000,10)[1]=="buffer"


def test_segmentation_area_error_and_confusion():
    result=score(np.array([0,1,0,255]),np.array([0,0,1,255]),["water","trees"],.04)
    assert result["confusion"]==[[1,1],[1,0]]
    assert result["class_metrics"]["trees"]["area_error_km2"]==0
    assert result["valid_pixels"]==3
