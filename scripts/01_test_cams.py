import cdsapi

dataset = "cams-solar-radiation-timeseries"
request = {
    "sky_type": "observed_cloud",
    "location": {"longitude": -5.8, "latitude": 35.77},
    "altitude": ["-999"],
    "date": ["2024-01-01/2024-01-31"],
    "time_step": "1day",
    "time_reference": "universal_time",
    "data_format": "csv"
}

client = cdsapi.Client()
client.retrieve(dataset, request).download("data/raw/satellite/cams/test_tanger_2024-01.csv")
print("Téléchargement terminé")