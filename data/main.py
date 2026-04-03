from fastapi import FastAPI
from pydantic import BaseModel
import joblib
import pandas as pd
import requests  # Dodato za preuzimanje distance!

app = FastAPI(title="Smart City Taxi API")

# --- UČITAVANJE MODELA ---
model_baksis = joblib.load('baksis_prediktor.pkl')
kolone_baksis = joblib.load('kolone_za_model.pkl')

model_guzva = joblib.load('guzva_prediktor.pkl')
kolone_guzva = joblib.load('kolone_guzva.pkl')

model_cena = joblib.load('cena_prediktor.pkl')


# --- ŠTA REACT ŠALJE ---
class VoznjaBaksis(BaseModel):
    trip_distance: float
    hour: int
    passenger_count: int


# ⚠️ OBRISALI SMO TRIP_DISTANCE OVDJE! React to više ne šalje.
class VoznjaGuzva(BaseModel):
    pickup_longitude: float
    pickup_latitude: float
    dropoff_longitude: float
    dropoff_latitude: float
    hour: int
    day: str


# --- ENDPOINT ZA BAKŠIŠ ---
@app.post("/predvidi-baksis")
def predvidi_baksis(voznja: VoznjaBaksis):
    ulaz_df = pd.DataFrame(columns=kolone_baksis)
    ulaz_df.loc[0] = 0
    ulaz_df['trip_distance'] = voznja.trip_distance
    ulaz_df['hour'] = voznja.hour
    ulaz_df['passenger_count'] = voznja.passenger_count

    rezultat = model_baksis.predict(ulaz_df)[0]
    poruka = "Verovatno daje bakšiš" if rezultat == 1 else "Verovatno NE daje bakšiš"
    return {"predikcija": int(rezultat), "poruka": poruka}


# --- PAMETNI ENDPOINT ZA PROCENU (SADA SAM RAČUNA DISTANCU) ---
@app.post("/procena-voznje")
def procena_voznje(voznja: VoznjaGuzva):
    # 1. MAGIJA: PITAMO OSRM ZA DISTANCU PO PUTU
    # OSRM očekuje format: lon,lat;lon,lat
    osrm_url = f"http://router.project-osrm.org/route/v1/driving/{voznja.pickup_longitude},{voznja.pickup_latitude};{voznja.dropoff_longitude},{voznja.dropoff_latitude}?overview=false"

    try:
        odgovor = requests.get(osrm_url).json()
        distanca_metri = odgovor['routes'][0]['distance']
        # Pretvaramo metre u milje jer modeli očekuju milje!
        kalkulisana_distanca = distanca_metri / 1609.344
    except Exception as e:
        # Ako OSRM slučajno pukne (jer je besplatan public API), stavljamo neku default vrednost
        kalkulisana_distanca = 5.0

        # 2. PRIPREMA PODATAKA ZA MODELE
    ulaz_df = pd.DataFrame(columns=kolone_guzva)
    ulaz_df.loc[0] = 0

    ulaz_df['pickup_longitude'] = voznja.pickup_longitude
    ulaz_df['pickup_latitude'] = voznja.pickup_latitude
    ulaz_df['dropoff_longitude'] = voznja.dropoff_longitude
    ulaz_df['dropoff_latitude'] = voznja.dropoff_latitude
    ulaz_df['trip_distance'] = kalkulisana_distanca  # Ubacujemo našu izračunatu distancu!
    ulaz_df['hour'] = voznja.hour

    dan_kolona = f'day_{voznja.day}'
    if dan_kolona in ulaz_df.columns:
        ulaz_df[dan_kolona] = 1

    # 3. PREDIKCIJA
    ocekivano_minuta = model_guzva.predict(ulaz_df)[0]
    ocekivana_cena = model_cena.predict(ulaz_df)[0]

    # --- NOVA PAMETNA LOGIKA ZA SEMAFOR ---
    # Pravimo fiktivnu "idealnu" vožnju (Ista ruta, ali u 3 ujutru!)
    ulaz_df_idealno = ulaz_df.copy()
    ulaz_df_idealno['hour'] = 3

    # Pitamo model koliko bi ova ista ruta trajala u 3 ujutru
    idealan_put_min = model_guzva.predict(ulaz_df_idealno)[0]

    # Sada poredimo stvarnu predikciju sa "noćnom" predikcijom
    if ocekivano_minuta > idealan_put_min * 1.5:
        stanje = "CRVENO: Velika gužva na ruti!"
    elif ocekivano_minuta > idealan_put_min * 1.2:
        stanje = "ŽUTO: Usporen saobraćaj."
    else:
        stanje = "ZELENO: Čist put."

    # 4. VRAĆANJE ODGOVORA (Šaljemo i izračunatu distancu da se nađe Reactu)
    return {
        "kalkulisana_distanca_milje": round(kalkulisana_distanca, 2),
        "procenjeno_vreme_minuta": round(ocekivano_minuta, 1),
        "procenjena_cena_usd": round(ocekivana_cena, 2),
        "indikator_guzve": stanje
    }