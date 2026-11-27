// Run in an authenticated Earth Engine Code Editor project.
var region = ee.Geometry.Rectangle(
  [790320, 1430160, 791280, 1431120], 'EPSG:32643', false
);
var dem = ee.ImageCollection('COPERNICUS/DEM/GLO30_2024_1')
  .filterBounds(region)
  .select('DEM');
var elevation = dem.mosaic()
  .setDefaultProjection(ee.Image(dem.first()).projection())
  .resample('bilinear')
  .rename('surface_elevation_m');

Map.centerObject(region, 14);
Map.addLayer(elevation.clip(region), {min: 850, max: 920}, 'GLO-30 pilot elevation');
Export.image.toDrive({
  image: elevation.toFloat().unmask(-9999),
  description: 'tethys_ecospace_pilot_gee',
  region: region,
  crs: 'EPSG:32643',
  crsTransform: [30, 0, 790320, 0, -30, 1431120],
  fileFormat: 'GeoTIFF',
  formatOptions: {cloudOptimized: true, noData: -9999}
});
